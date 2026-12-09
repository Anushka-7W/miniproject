"""Client-facing API. Returns ONLY sanitised data: no property ids, owner details, agent
workloads, internal notes, enquiry stages or other clients' information.
Every call after POST /sessions must send the token in the X-Client-Session header."""
import re
import secrets
import threading
import time
from typing import Any, Dict, Literal, Optional

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

import config
from app import comment_analysis, filtering, pipeline, recorder
from app.intake import BACK, SKIP, apply_choice
from app.models import Customer, LeadState
from app.question_planner import plan_next_question

router = APIRouter(prefix="/api/client", tags=["client"])

_SESSIONS: Dict[str, Dict[str, Any]] = {}
_LOCK = threading.RLock()
_MAX_SESSIONS = 5000


class SessionIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    phone: str = Field(min_length=7, max_length=20)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("Name is required")
        return v

    @field_validator("phone")
    @classmethod
    def _phone(cls, v: str) -> str:
        v = v.strip()
        if not re.fullmatch(r"\+?[0-9][0-9\s-]{6,18}", v):
            raise ValueError("Enter a valid phone number")
        return v


class AnswerIn(BaseModel):
    action: Literal["choose", "skip", "back"]
    option_index: Optional[int] = Field(default=None, ge=0, le=200)


class CommentIn(BaseModel):
    text: str = Field(default="", max_length=config.MAX_COMMENT_CHARS)


# ------------------------------------------------------------------ sessions
def _purge(now: float) -> None:
    for token in [t for t, e in _SESSIONS.items() if e["expires"] < now]:
        del _SESSIONS[token]


def _entry(token: Optional[str]) -> Dict[str, Any]:
    if not token or len(token) > 100:
        raise HTTPException(401, "Session missing or expired")
    with _LOCK:
        now = time.time()
        _purge(now)
        entry = _SESSIONS.get(token)
        if entry is None:
            raise HTTPException(401, "Session missing or expired")
        entry["expires"] = now + config.CLIENT_SESSION_TTL_MINUTES * 60
        return entry


def _step(s: LeadState) -> str:
    if not s.preferences_done:
        return "questions"
    if not s.comments_done:
        return "comments"
    return "results"


def _answered(s: LeadState):
    """What the client has chosen so far (for the 'What we understood' panel)."""
    return [{"topic": a.topic, "answer": a.label} for a in s.answers if not a.skipped]


def _question_payload(entry: Dict[str, Any], pool) -> Dict[str, Any]:
    s: LeadState = entry["state"]
    candidates = filtering.filter_by_answers(pool, s.answers)
    q = None
    if not s.preferences_done:
        q = entry.get("question")
        if q is None:
            q = plan_next_question(candidates, s.answers, pool)
            if q is None:
                s.preferences_done = True
                s.log("preferences_done", f"{len(s.answers)} questions asked")
                recorder.save(s)
            entry["question"] = q
    return {
        "done": s.preferences_done,
        "step": _step(s),
        "questions_asked": len(s.answers),
        "min_questions": config.MIN_QUESTIONS,
        "remaining_homes": len(candidates),
        "answered": _answered(s),
        "question": None if q is None else {
            "key": q.key,
            "topic": q.topic,
            "text": q.text,
            "mode": q.mode,                     # filter | preference | profile
            "required": q.required,             # location and bedrooms cannot be skipped
            "options": [{"index": i, "label": o.label, "count": o.count} for i, o in enumerate(q.options)],
            "searchable": len(q.options) > config.SEARCH_THRESHOLD,
            "can_skip": not q.required,
            "can_go_back": bool(s.answers),
        },
    }


# ------------------------------------------------------------------ routes
@router.post("/sessions")
def create_session(body: SessionIn, request: Request):
    s = LeadState(customer=Customer(body.name, body.phone))
    s.log("session_started", "web")
    token = secrets.token_urlsafe(32)
    entry = {"state": s, "expires": time.time() + config.CLIENT_SESSION_TTL_MINUTES * 60,
             "question": None, "lock": threading.Lock()}
    with _LOCK:
        _purge(time.time())
        if len(_SESSIONS) >= _MAX_SESSIONS:
            raise HTTPException(503, "Too many active sessions. Please try again shortly.")
        _SESSIONS[token] = entry
    recorder.save(s)
    with entry["lock"]:
        payload = _question_payload(entry, request.app.state.pool)
    return {"session_token": token, "session_ref": s.session_ref,
            "expires_in_minutes": config.CLIENT_SESSION_TTL_MINUTES, **payload}


@router.get("/question")
def get_question(request: Request, x_client_session: Optional[str] = Header(default=None)):
    entry = _entry(x_client_session)
    with entry["lock"]:
        return _question_payload(entry, request.app.state.pool)


@router.post("/answer")
def answer(body: AnswerIn, request: Request, x_client_session: Optional[str] = Header(default=None)):
    entry = _entry(x_client_session)
    pool = request.app.state.pool
    with entry["lock"]:
        s: LeadState = entry["state"]
        if s.searched:
            raise HTTPException(409, "Your recommendations have already been generated.")
        if body.action == "back":
            if not s.answers:
                raise HTTPException(409, "There is no previous question.")
            s.preferences_done = False
            s.comments_done = False
            s.comment_text = ""
            s.comment_analysis = None
            apply_choice(pool, s.answers, None, BACK)
        else:
            if entry.get("question") is None:
                _question_payload(entry, pool)
            q = entry.get("question")
            if s.preferences_done or q is None:
                raise HTTPException(409, "All questions have been answered.")
            if body.action == "skip":
                if q.required:
                    raise HTTPException(409, "This question is required. Please choose an option.")
                apply_choice(pool, s.answers, q, SKIP)
            else:
                if body.option_index is None or body.option_index >= len(q.options):
                    raise HTTPException(422, "Invalid option.")
                apply_choice(pool, s.answers, q, q.options[body.option_index])
        entry["question"] = None
        recorder.save(s)
        return _question_payload(entry, pool)


@router.post("/comments")
def comments(body: CommentIn, request: Request, x_client_session: Optional[str] = Header(default=None)):
    entry = _entry(x_client_session)
    with entry["lock"]:
        s: LeadState = entry["state"]
        if not s.preferences_done:
            raise HTTPException(409, "Please answer the questions first.")
        if s.searched:
            raise HTTPException(409, "Your recommendations have already been generated.")
        pipeline.analyse_comment(s, body.text, request.app.state.catalog)   # original text kept verbatim
        recorder.save(s)
        notes = comment_analysis.client_notes(s.comment_analysis)
        return {"ok": True, "step": _step(s), "noted": notes, "understood": notes}


@router.post("/recommendations")
def recommendations(request: Request, x_client_session: Optional[str] = Header(default=None)):
    entry = _entry(x_client_session)
    with entry["lock"]:
        s: LeadState = entry["state"]
        if not s.preferences_done:
            raise HTTPException(409, "Please answer the questions first.")
        if not s.comments_done:
            pipeline.analyse_comment(s, "", request.app.state.catalog)     # comments are optional
        if not s.searched:
            pipeline.search(s, request.app.state.pool)
            pipeline.present(s)
            recorder.save(s)
            pipeline.auto_assign(s)
        return {**s.recommendations, "assignment": pipeline.client_assignment(s.session_ref)}


@router.get("/assignment")
def assignment(x_client_session: Optional[str] = Header(default=None)):
    """Poll this after recommendations: reflects admin reassignments from the dashboard."""
    entry = _entry(x_client_session)
    s: LeadState = entry["state"]
    if not s.presented:
        return {"outcome": "in_progress", "matched": None, "message": "", "agent": None, "next_steps": "",
                "office": {"label": config.OFFICE_LABEL, "map_url": config.OFFICE_MAP_URL},
                "poll_after_ms": config.CLIENT_POLL_INTERVAL_MS}
    return pipeline.client_assignment(s.session_ref)


@router.get("/state")
def state(x_client_session: Optional[str] = Header(default=None)):
    entry = _entry(x_client_session)
    s: LeadState = entry["state"]
    return {
        "session_ref": s.session_ref,
        "step": _step(s),
        "questions_asked": len(s.answers),
        "min_questions": config.MIN_QUESTIONS,
        "has_recommendations": s.presented,
        "assignment": pipeline.client_assignment(s.session_ref) if s.presented else None,
    }