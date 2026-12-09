"""Agent dashboard API. Mounted by api_admin.py at /api/admin/agent/...

Agents sign in with their agent id + a password from agent_logins.json and get their OWN session
cookie (separate from the admin session). An agent can only ever see enquiries currently assigned
to them. Nothing here changes the admin or client APIs.
"""
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response
from pydantic import BaseModel, Field

import config
from app import allocation, auth, store

router = APIRouter(prefix="/agent", tags=["agent"])

COOKIE_NAME = "agent_session"
COOKIE_PATH = "/api/admin/agent"
CSRF_VALUE = "agent-dashboard"
REF_PATTERN = r"^s_[0-9a-f]{8}$"
SESSION_TTL = int(getattr(config, "ADMIN_SESSION_TTL_MINUTES", 60)) * 60
LOGINS_FILE = config.DATA_DIR / "agent_logins.json"

_SESSIONS: Dict[str, Dict[str, Any]] = {}
_LOCK = threading.Lock()


class LoginIn(BaseModel):
    agent_id: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=256)


class NoteIn(BaseModel):
    note: str = Field(default="", max_length=1000)
    followed_up: bool = False


# ------------------------------------------------------------------ helpers
def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _csrf(request: Request) -> None:
    if request.headers.get("x-requested-with") != CSRF_VALUE:
        raise HTTPException(403, "Missing CSRF header")


def _load_logins() -> Dict[str, str]:
    try:
        with open(LOGINS_FILE, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k).strip().lower(): str(v) for k, v in data.items() if str(v)}


def _password_ok(stored: str, supplied: str) -> bool:
    if stored.startswith("pbkdf2:"):
        try:
            _, iterations, salt_hex, hash_hex = stored.split(":")
            calc = hashlib.pbkdf2_hmac("sha256", supplied.encode("utf-8"),
                                       bytes.fromhex(salt_hex), int(iterations)).hex()
        except ValueError:
            return False
        return hmac.compare_digest(calc, hash_hex)
    return hmac.compare_digest(stored.encode("utf-8"), supplied.encode("utf-8"))


def _profile(a: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": a["id"],
        "name": a["name"],
        "phone": a.get("phone") or a.get("mobile") or a.get("phone_number") or a.get("contact") or "",
        "email": a.get("email") or "",
        "active_leads": a.get("active_leads", 0),
        "capacity": config.AGENT_MAX_ACTIVE_LEADS,
        "available": a.get("available", True),
    }


def current_agent(request: Request) -> Dict[str, Any]:
    token = request.cookies.get(COOKIE_NAME)
    if not token or len(token) > 200:
        raise HTTPException(401, "Please sign in")
    now = time.time()
    with _LOCK:
        for t in [t for t, s in _SESSIONS.items() if s["expires"] < now]:
            del _SESSIONS[t]
        sess = _SESSIONS.get(token)
        if sess is None:
            raise HTTPException(401, "Session expired. Please sign in again.")
        sess["expires"] = now + SESSION_TTL
        agent_id = sess["agent_id"]
    agent = next((a for a in allocation.load_agents() if a["id"] == agent_id), None)
    if agent is None:
        raise HTTPException(401, "Agent no longer exists")
    return agent


def _strs(items: Any) -> List[str]:
    return [x if isinstance(x, str) else str(x) for x in (items or [])]


def _history(ref: str) -> List[Dict[str, Any]]:
    try:
        return [dict(h) for h in store.history(ref=ref)]
    except Exception:
        return []


def _assignment(ref: str, agent_id: str) -> Tuple[Optional[str], Optional[str]]:
    """When (and how) this agent was assigned. History is newest first."""
    for h in _history(ref):
        if h.get("agent_id") == agent_id:
            return h.get("at"), h.get("kind")
    return None, None


def _property_public(p: Any) -> Dict[str, Any]:
    """Only what an agent needs about a home. No owner reference, no internal notes."""
    fields = ("number", "apartment", "location", "property_type", "bedrooms", "bathrooms", "rent",
              "deposit", "negotiable", "furnished", "parking", "pet_friendly", "area_sqft", "floor",
              "availability", "nearest_metro", "metro_distance_km")
    d = {k: getattr(p, k, None) for k in fields}
    d["amenities"] = list(getattr(p, "amenities", []) or [])
    return d


def _summary(e: Dict[str, Any], agent_id: str) -> Dict[str, Any]:
    d = e.get("data") or {}
    req = d.get("requirements") or {}
    comment = d.get("comment") or {}
    an = comment.get("analysis") or {}
    adm = e.get("admin") or {}
    assigned_at, kind = _assignment(e["session_ref"], agent_id)
    fu = adm.get("followed_up_at")
    # a follow-up recorded before this agent was assigned (earlier agent / admin) does not count
    followed = bool(fu) and (not assigned_at or str(fu) >= str(assigned_at))
    flagged = (sum(1 for i in (an.get("items") or []) if (i or {}).get("status") != "confirmed")
               + len(an.get("contradictions") or []))
    return {
        "session_ref": e["session_ref"],
        "customer_name": e["customer_name"],
        "customer_phone": e["customer_phone"],
        "status": e["status"],
        "stage": e["stage"],
        "outcome": d.get("outcome", ""),
        "created_at": e["created_at"],
        "updated_at": e["updated_at"],
        "assigned_at": assigned_at or e["updated_at"],
        "assigned_kind": kind,
        "location": req.get("location"),
        "budget_max": req.get("budget_max"),
        "property_type": req.get("property_type"),
        "bedrooms": req.get("bedrooms"),
        "furnished": req.get("furnished"),
        "comment": comment.get("original", ""),
        "questions_asked": len(d.get("answers") or []),
        "recommended": [m.get("property_number") for m in (d.get("matches") or []) if isinstance(m, dict)],
        "followed_up": followed,
        "to_confirm": flagged,
    }


def _mine_or_404(ref: str, agent: Dict[str, Any]) -> Dict[str, Any]:
    e = store.get_enquiry(ref)
    if not e or e["assigned_agent_id"] != agent["id"]:
        raise HTTPException(404, "Enquiry not found")
    return e


def _digits(phone: Any) -> str:
    return re.sub(r"\D", "", str(phone or ""))[-10:]


# ------------------------------------------------------------------ auth
@router.post("/login")
def login(body: LoginIn, request: Request, response: Response):
    _csrf(request)
    ip = request.client.host if request.client else "?"
    agent_key = body.agent_id.strip().lower()
    key = f"agent:{agent_key}|{ip}"
    if auth.is_locked(key):
        raise HTTPException(429, "Too many failed attempts. Try again later.")
    stored = _load_logins().get(agent_key)
    agent = next((a for a in allocation.load_agents() if a["id"].lower() == agent_key), None)
    ok = bool(stored) and _password_ok(stored, body.password)
    if not (ok and agent):
        auth.record_failure(key)
        raise HTTPException(401, "Invalid agent id or password")
    auth.clear_failures(key)
    token = secrets.token_urlsafe(32)
    with _LOCK:
        _SESSIONS[token] = {"agent_id": agent["id"], "expires": time.time() + SESSION_TTL}
    response.set_cookie(COOKIE_NAME, token, httponly=True, secure=config.COOKIE_SECURE,
                        samesite="strict", max_age=SESSION_TTL, path=COOKIE_PATH)
    return _profile(agent)


@router.post("/logout")
def logout(request: Request, response: Response):
    _csrf(request)
    token = request.cookies.get(COOKIE_NAME)
    if token:
        with _LOCK:
            _SESSIONS.pop(token, None)
    response.delete_cookie(COOKIE_NAME, path=COOKIE_PATH)
    return {"ok": True}


@router.get("/me")
def me(agent: Dict[str, Any] = Depends(current_agent)):
    return _profile(agent)


# ------------------------------------------------------------------ enquiries
@router.get("/enquiries")
def my_enquiries(agent: Dict[str, Any] = Depends(current_agent)):
    items = [_summary(e, agent["id"]) for e in store.list_enquiries()
             if e["assigned_agent_id"] == agent["id"]]
    items.sort(key=lambda i: str(i["assigned_at"] or ""), reverse=True)
    return {"items": items, "total": len(items)}


@router.get("/enquiries/{ref}")
def my_enquiry(request: Request, ref: str = Path(..., pattern=REF_PATTERN),
               agent: Dict[str, Any] = Depends(current_agent)):
    e = _mine_or_404(ref, agent)
    d = e.get("data") or {}
    agents = {a["id"]: a for a in allocation.load_agents()}
    props = {p.number: p for p in request.app.state.properties}
    summary = _summary(e, agent["id"])

    def agent_name(aid: Optional[str]) -> str:
        return (agents.get(aid, {}).get("name") or aid or "") if aid else ""

    answers = []
    for a in (d.get("answers") or []):
        a = a or {}
        label = a.get("label")
        answers.append({"topic": a.get("topic"), "label": label, "mode": a.get("mode") or "filter",
                        "skipped": label == "No preference" or bool(a.get("skipped")),
                        "homes_left": a.get("candidates_after")})

    comment = d.get("comment") or {}
    an = comment.get("analysis") or {}
    comment_out = None
    if comment.get("original") or an:
        bf = an.get("budget_flexibility") or None
        mt = an.get("move_in_timeline") or None
        comment_out = {
            "original": comment.get("original", ""),
            "items": [{"label": i.get("label"), "strength": i.get("strength"), "status": i.get("status"),
                       "conflict": bool(i.get("conflict")), "evidence": i.get("evidence"), "note": i.get("note")}
                      for i in (an.get("items") or []) if isinstance(i, dict)],
            "budget_flexibility": ({"level": bf.get("level"), "note": bf.get("note")} if bf else None),
            "move_in_timeline": ({"text": mt.get("text")} if mt else None),
            "contradictions": [{"text": c.get("text"), "reason": c.get("reason")}
                               for c in (an.get("contradictions") or []) if isinstance(c, dict)],
            "needs_clarification": _strs(an.get("needs_clarification")),
            "unmapped": [{"text": u.get("text"), "reason": u.get("reason")}
                         for u in (an.get("unmapped") or []) if isinstance(u, dict)],
        }

    matches = []
    for m in (d.get("matches") or []):
        if not isinstance(m, dict):
            continue
        p = props.get(m.get("property_number"))
        matches.append({"rank": m.get("rank"), "property_number": m.get("property_number"),
                        "why": str(m.get("why") or ""), "highlights": _strs(m.get("highlights")),
                        "tradeoffs": _strs(m.get("tradeoffs")),
                        "property": _property_public(p) if p else None})

    history = [{"at": h.get("at"), "kind": h.get("kind"), "agent_name": agent_name(h.get("agent_id")),
                "previous_agent_name": agent_name(h.get("previous_agent_id")),
                "by": h.get("by_user"), "reason": h.get("reason")} for h in _history(ref)]

    previous = []
    phone10 = _digits(e["customer_phone"])
    if len(phone10) >= 7:
        for o in store.list_enquiries():
            if o["session_ref"] == ref or _digits(o["customer_phone"]) != phone10:
                continue
            od = o.get("data") or {}
            oreq = od.get("requirements") or {}
            previous.append({
                "session_ref": o["session_ref"], "created_at": o["created_at"], "status": o["status"],
                "location": oreq.get("location"), "budget_max": oreq.get("budget_max"),
                "property_type": oreq.get("property_type"), "bedrooms": oreq.get("bedrooms"),
                "agent_name": agent_name(o["assigned_agent_id"]),
                "mine": o["assigned_agent_id"] == agent["id"],
            })
        previous.sort(key=lambda x: str(x["created_at"]), reverse=True)

    adm = e.get("admin") or {}
    mine_tag = f"agent:{agent['id']}"
    notes = [{"at": n.get("at"), "text": n.get("text")} for n in (adm.get("notes") or [])
             if isinstance(n, dict) and n.get("by") == mine_tag]
    notes.reverse()
    followup = ({"at": adm.get("followed_up_at"), "note": adm.get("follow_up_note") or ""}
                if summary["followed_up"] else None)

    return {
        "summary": summary,
        "outcome": d.get("outcome", ""),
        "answers": answers,
        "preference_answers": _strs(d.get("preference_answers")),
        "profile_answers": _strs(d.get("profile_answers")),
        "comment": comment_out,
        "matches": matches,
        "brief": d.get("brief") or "",
        "history": history,
        "previous": previous,
        "notes": notes,
        "followup": followup,
    }


@router.post("/enquiries/{ref}/note")
def add_note(body: NoteIn, request: Request, ref: str = Path(..., pattern=REF_PATTERN),
             agent: Dict[str, Any] = Depends(current_agent)):
    _csrf(request)
    e = _mine_or_404(ref, agent)
    note = body.note.strip()
    if not note and not body.followed_up:
        raise HTTPException(422, "Write a note or mark the enquiry as followed up.")
    patch: Dict[str, Any] = {}
    if body.followed_up:
        patch.update(followed_up_at=_now(), followed_up_by=agent["id"], follow_up_note=note)
    if note:
        notes = list((e.get("admin") or {}).get("notes") or [])
        notes.append({"at": _now(), "by": f"agent:{agent['id']}", "text": note})
        patch["notes"] = notes
    store.admin_update(ref, patch=patch)
    return {"ok": True}