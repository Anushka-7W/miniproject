"""Client API. Public, but returns ONLY sanitised data (client_view) and never any admin,
agent, owner or internal-id information. A client holds a random per-session token and can
only ever reach that one session. There is no way to list sessions."""
import threading
import time
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field

import config
from app import comment_analysis, filtering, intake, pipeline, recorder
from app.models import Customer, LeadState
from app.question_planner import Question, plan_next_question

import secrets

router = APIRouter(prefix="/api/client", tags=["client"])

_SESSIONS: Dict[str, "Session"] = {}
_LOCK = threading.Lock()
_STARTS: Dict[str, List[float]] = {}
MAX_SESSIONS = 5000
MAX_STARTS_PER_HOUR = 30


class Session:
    def __init__(self, state: LeadState):
        self.state = state
        self.question: Optional[Question] = None
        self.last = time.time()
        self.lock = threading.RLock()


class StartIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    phone: str = Field(pattern=r"^[0-9+()\-\s]{7,20}$")


class AnswerIn(BaseModel):
    action: Literal["choose", "skip", "back"]
    option_index: Optional[int] = Field(default=None, ge=0, le=500)


class CommentIn(BaseModel):
    text: str = Field(default="", max_length=config.MAX_COMMENT_CHARS)   # optional


# ------------------------------------------------------------------ plumbing
def _purge() -> None:
    cutoff = time.time() - config.CLIENT_SESSION_TTL_MINUTES * 60
    for t in [t for t, s in _SESSIONS.items() if s.last < cutoff]:
        del _SESSIONS[t]


def get_session(x_client_session: str = Header(default="", max_length=128)) -> Session:
    with _LOCK:
        _purge()
        sess = _SESSIONS.get(x_client_session)
        if sess is None:
            raise HTTPException(401, "Session not found or expired")
        sess.last = time.time()
        return sess


def _next_question(sess: Session, pool) -> Optional[Question]:
    s = sess.state
    if s.preferences_done:
        return None
    if sess.question is None:
        candidates = filtering.filter_by_answers(pool, s.answers)
        q = plan_next_question(candidates, s.answers)
        if q is None:
            s.preferences_done = True
            s.log("preferences_done")
            recorder.save(s)
        sess.question = q
    return sess.question


def _question_payload(sess: Session, pool) -> Dict[str, Any]:
    s = sess.state
    q = _next_question(sess, pool)
    answered = [{"topic": a.topic, "answer": a.label} for a in s.answers]
    matching = len(filtering.filter_by_answers(pool, s.answers))
    if q is None:
        return {"done": True, "next_step": "comments", "answered": answered, "matching_properties": matching}
    return {
        "done": False,
        "question": {
            "key": q.key, "topic": q.topic, "text": q.text,
            "options": [{"index": i, "label": o.label, "count": o.count} for i, o in enumerate(q.options)],
            "can_skip": True, "can_go_back": bool(s.answers),
            "searchable": len(q.options) > config.SEARCH_THRESHOLD,
        },
        "answered": answered,
        "matching_properties": matching,
    }


# ------------------------------------------------------------------ routes
@router.post("/sessions")
def start(body: StartIn, request: Request):
    ip = request.client.host if request.client else "?"
    now = time.time()
    with _LOCK:
        _purge()
        recent = [t for t in _STARTS.get(ip, []) if t > now - 3600]
        if len(recent) >= MAX_STARTS_PER_HOUR or len(_SESSIONS) >= MAX_SESSIONS:
            raise HTTPException(429, "Too many requests. Please try again later.")
        _STARTS[ip] = recent + [now]
        state = LeadState(customer=Customer(body.name.strip(), body.phone.strip()))
        state.log("session_started", "client api")
        token = secrets.token_urlsafe(32)
        sess = Session(state)
        _SESSIONS[token] = sess
    recorder.save(state)
    payload = _question_payload(sess, request.app.state.pool)
    return {"session_token": token, "expires_in_minutes": config.CLIENT_SESSION_TTL_MINUTES, **payload}


@router.get("/question")
def current_question(request: Request, sess: Session = Depends(get_session)):
    with sess.lock:
        return _question_payload(sess, request.app.state.pool)


@router.post("/answer")
def answer(body: AnswerIn, request: Request, sess: Session = Depends(get_session)):
    pool = request.app.state.pool
    with sess.lock:
        s = sess.state
        if s.preferences_done:
            raise HTTPException(409, "Preference questions are finished")
        q = _next_question(sess, pool)
        if q is None:
            raise HTTPException(409, "Preference questions are finished")
        if body.action == "choose":
            if body.option_index is None or body.option_index >= len(q.options):
                raise HTTPException(400, "Invalid option")
            intake.apply_choice(pool, s.answers, q, q.options[body.option_index])
        elif body.action == "skip":
            intake.apply_choice(pool, s.answers, q, intake.SKIP)
        else:
            if not s.answers:
                raise HTTPException(400, "Nothing to go back to")
            intake.apply_choice(pool, s.answers, q, intake.BACK)
        sess.question = None
        recorder.save(s)
        return _question_payload(sess, pool)


@router.post("/comments")
def comments(body: CommentIn, request: Request, sess: Session = Depends(get_session)):
    """Optional. An empty text means 'skip'. Can be submitted only once, so the original is never overwritten."""
    pool = request.app.state.pool
    if "\x00" in body.text:
        raise HTTPException(400, "Invalid characters in comment")
    with sess.lock:
        s = sess.state
        _next_question(sess, pool)
        if not s.preferences_done:
            raise HTTPException(409, "Please finish the preference questions first")
        if s.comments_done:
            raise HTTPException(409, "Comments were already submitted")
        pipeline.analyse_comment(s, body.text, request.app.state.catalog)
        recorder.save(s)
        return {"ok": True, "understood": comment_analysis.client_notes(s.comment_analysis)}


@router.post("/recommendations")
def recommendations(request: Request, sess: Session = Depends(get_session)):
    pool = request.app.state.pool
    with sess.lock:
        s = sess.state
        if not s.comments_done:
            raise HTTPException(409, "Submit or skip the comments step first")
        if s.presented:
            return s.recommendations
        pipeline.search(s, pool)
        pipeline.present(s)
        try:                                   # staff-side steps; results are never returned to the client
            pipeline.propose_agent(s)
            s.brief = pipeline.make_brief(s)
        except RuntimeError:
            s.escalated = True
            s.log("escalated", "no agent available")
        recorder.save(s)
        return s.recommendations


@router.get("/state")
def state(sess: Session = Depends(get_session)):
    s = sess.state
    return {"preferences_done": s.preferences_done, "comments_done": s.comments_done,
            "presented": s.presented, "answered": [{"topic": a.topic, "answer": a.label} for a in s.answers]}