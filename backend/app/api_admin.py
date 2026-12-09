"""Admin API. EVERY route except /login depends on a server-side session (auth.current_admin).
Mutating routes also require the 'admin' role and the CSRF header.

Response shapes match the React dashboard:
  /agents      -> {items, agents}
  /enquiries/X -> {summary, data, record, admin, agents, assigned_agent, proposed_agent,
                   matched_properties, matches, history, claims, can_assign}
  /catalog     -> locations, property_types, availability, furnished, furnishing, bedrooms, amenities
"""
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from pydantic import BaseModel, Field

import config
from app import allocation, auth, store

router = APIRouter(prefix="/api/admin", tags=["admin"])
REF_PATTERN = r"^s_[0-9a-f]{8}$"
PROP_PATTERN = r"^[A-Za-z0-9_.\-]{1,40}$"


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class AssignIn(BaseModel):
    agent_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,20}$")
    reason: str = Field(default="", max_length=300)


class StatusIn(BaseModel):
    status: Literal["closed", "unassigned", "reopen"]
    reason: str = Field(default="", max_length=300)


class FollowUpIn(BaseModel):
    note: str = Field(default="", max_length=500)


class UpdateIn(BaseModel):
    status: Optional[Literal["recommended", "unassigned", "closed"]] = None
    followed_up: Optional[bool] = None
    note: str = Field(default="", max_length=1000)


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ------------------------------------------------------------------ auth
@router.post("/login")
def login(body: LoginIn, request: Request, response: Response):
    if request.headers.get("x-requested-with") != "admin-dashboard":
        raise HTTPException(403, "Missing CSRF header")
    ip = request.client.host if request.client else "?"
    key = f"{body.username.lower()}|{ip}"
    if auth.is_locked(key):
        raise HTTPException(429, "Too many failed attempts. Try again later.")
    user = auth.authenticate(body.username, body.password)
    if not user:
        auth.record_failure(key)
        raise HTTPException(401, "Invalid username or password")
    auth.clear_failures(key)
    token, _ = auth.create_session(user["username"])
    response.set_cookie(config.ADMIN_COOKIE_NAME, token, httponly=True, secure=config.COOKIE_SECURE,
                        samesite="strict", max_age=config.ADMIN_SESSION_TTL_MINUTES * 60, path="/api/admin")
    return user


@router.post("/logout")
def logout(request: Request, response: Response, user: dict = Depends(auth.current_admin)):
    token = request.cookies.get(config.ADMIN_COOKIE_NAME)
    if token:
        auth.delete_session(token)
    response.delete_cookie(config.ADMIN_COOKIE_NAME, path="/api/admin")
    return {"ok": True}


@router.get("/me")
def me(user: dict = Depends(auth.current_admin)):
    return user


# ------------------------------------------------------------------ helpers
def _claims_map() -> Dict[str, List[Dict[str, Any]]]:
    out: Dict[str, List[Dict[str, Any]]] = {}
    for c in store.active_claims():
        out.setdefault(c["property_number"], []).append(c)
    return out


def _engagement(claims: Optional[List[Dict[str, Any]]], by_id: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    claims = claims or []
    if not claims:
        return {"state": "free", "label": "Not engaged", "active_enquiries": 0, "agents": [], "claims": []}
    ids = sorted({c["agent_id"] for c in claims})
    names = [by_id.get(i, {}).get("name") or i for i in ids]
    n = len(claims)
    if n >= config.PROPERTY_MAX_ACTIVE_CLAIMS:
        state, label = "at_capacity", f"At capacity: {n} active enquiries ({', '.join(names)})"
    elif len(ids) > 1:
        state, label = "shared", f"Shared: {len(ids)} agents are using it ({', '.join(names)})"
    else:
        state, label = "engaged", f"In use by {names[0]} ({n} enquir{'y' if n == 1 else 'ies'})"
    return {"state": state, "label": label, "active_enquiries": n,
            "agents": [{"id": i, "name": by_id.get(i, {}).get("name") or i} for i in ids],
            "claims": [{"session_ref": c["session_ref"], "agent_id": c["agent_id"],
                        "agent_name": by_id.get(c["agent_id"], {}).get("name") or c["agent_id"],
                        "since": c["created_at"]} for c in claims]}


def _property_full(p, claims, by_id) -> Dict[str, Any]:
    d = asdict(p)
    d["engagement"] = _engagement(claims, by_id)
    d["responsible_agent_name"] = by_id.get(p.agent_id, {}).get("name") if p.agent_id else None
    return d


def _summary(e: Dict[str, Any], by_id: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    d = e["data"]
    req = d.get("requirements", {})
    comment = d.get("comment") or {}
    an = comment.get("analysis")
    other = {k: v for k, v in req.items() if k not in ("location", "bedrooms", "budget_max", "furnished", "property_type")}
    return {
        "session_ref": e["session_ref"], "created_at": e["created_at"], "updated_at": e["updated_at"],
        "customer_name": e["customer_name"], "customer_phone": e["customer_phone"],
        "status": e["status"], "stage": e["stage"], "outcome": d.get("outcome", ""),
        "location": req.get("location"), "budget_max": req.get("budget_max"),
        "property_type": req.get("property_type"), "bedrooms": req.get("bedrooms"),
        "furnished": req.get("furnished"), "other_requirements": other,
        "preference_answers": d.get("preference_answers", []),
        "profile_answers": d.get("profile_answers", []),
        "questions_asked": len(d.get("answers", [])),
        "comment": comment.get("original", ""),
        "extracted_count": len(an["items"]) if an else 0,
        "needs_review": bool(an and an.get("needs_admin_review")),
        "agent_id": e["assigned_agent_id"],
        "agent_name": by_id.get(e["assigned_agent_id"], {}).get("name") if e["assigned_agent_id"] else None,
        "recommended": [m["property_number"] for m in d.get("matches", [])],
        "followed_up": bool(e["admin"].get("followed_up_at")),
    }


def _get_enquiry_or_404(ref: str) -> Dict[str, Any]:
    e = store.get_enquiry(ref)
    if not e:
        raise HTTPException(404, "Enquiry not found")
    return e


def _claim_numbers(e: Dict[str, Any]) -> List[str]:
    """Homes an enquiry 'holds'. A no-match enquiry only has alternatives, which are not claimed."""
    if e["data"].get("outcome") == "not_found":
        return []
    return [m["property_number"] for m in e["data"].get("matches", [])]


def _with_note(admin: Dict[str, Any], user: dict, text: str) -> List[Dict[str, str]]:
    notes = list(admin.get("notes") or [])
    if text:
        notes.append({"at": _now(), "by": user["username"], "text": text})
    return notes


# ------------------------------------------------------------------ overview
@router.get("/overview")
def overview(request: Request, user: dict = Depends(auth.current_admin)):
    enq = store.list_enquiries()
    props = request.app.state.properties
    agents = allocation.load_agents()
    claims = _claims_map()
    cutoff = datetime.now() - timedelta(hours=24)
    review = sum(1 for e in enq
                 if ((e["data"].get("comment") or {}).get("analysis") or {}).get("needs_admin_review"))
    return {
        "total_enquiries": len(enq),
        "new_enquiries_24h": sum(1 for e in enq if datetime.fromisoformat(e["created_at"]) >= cutoff),
        "active_clients": sum(1 for e in enq if e["status"] in ("in_progress", "assigned")),
        "completed_sessions": sum(1 for e in enq if e["stage"] in ("agent_assigned", "no_match", "awaiting_agent")
                                  or e["status"] == "closed"),
        "total_properties": len(props),
        "available_properties": sum(1 for p in props if p.availability == "Available"),
        "shortlisted_properties": len(claims),
        "properties_shared_by_multiple_agents": sum(1 for v in claims.values()
                                                    if len({c["agent_id"] for c in v}) > 1),
        "total_agents": len(agents),
        "agents_with_clients": len({e["assigned_agent_id"] for e in enq
                                    if e["status"] == "assigned" and e["assigned_agent_id"]}),
        "unassigned_enquiries": sum(1 for e in enq if e["status"] == "unassigned"),
        "awaiting_follow_up": sum(1 for e in enq if e["status"] == "assigned" and not e["admin"].get("followed_up_at")),
        "needs_review": review,
        "enquiries_needing_comment_review": review,
    }


# ------------------------------------------------------------------ enquiries
@router.get("/enquiries")
def enquiries(status: str = Query("", max_length=30), q: str = Query("", max_length=100),
              user: dict = Depends(auth.current_admin)):
    by_id = {a["id"]: a for a in allocation.load_agents()}
    items = [_summary(e, by_id) for e in store.list_enquiries()]
    if status:
        items = [i for i in items if i["status"] == status]
    if q:
        ql = q.lower()
        items = [i for i in items if any(ql in str(i.get(k) or "").lower() for k in
                                         ("session_ref", "customer_name", "customer_phone", "location", "comment", "agent_name"))]
    return {"items": items, "total": len(items)}


@router.get("/enquiries/{ref}")
def enquiry(request: Request, ref: str = Path(..., pattern=REF_PATTERN), user: dict = Depends(auth.current_admin)):
    e = _get_enquiry_or_404(ref)
    agents = allocation.load_agents()
    by_id = {a["id"]: a for a in agents}
    props = {p.number: p for p in request.app.state.properties}
    claims = _claims_map()

    matches, matched_properties = [], []
    for m in e["data"].get("matches", []):
        p = props.get(m["property_number"])
        cl = claims.get(m["property_number"], [])
        others = [c for c in cl if c["session_ref"] != ref]
        full = _property_full(p, cl, by_id) if p else None
        if full:
            full["is_sample_data"] = str(p.data_source).upper().startswith("SYNTHETIC")
            matched_properties.append(full)
        matches.append({
            **m,
            "property": full,
            "other_enquiries": [{"session_ref": c["session_ref"], "agent_id": c["agent_id"],
                                 "agent_name": by_id.get(c["agent_id"], {}).get("name") or c["agent_id"]} for c in others],
            "shared_with_other_agent": any(c["agent_id"] != e["assigned_agent_id"] for c in others),
        })

    proposed = None
    if not e["assigned_agent_id"]:
        try:
            pick = allocation.pick_agent(agents, {})
            proposed = {"id": pick["id"], "name": pick["name"]}
        except RuntimeError:
            proposed = None

    admin = {**e["admin"], "notes": e["admin"].get("notes") or []}
    return {
        "summary": _summary(e, by_id),
        "data": e["data"],
        "record": e["data"],
        "admin": admin,
        "agents": [{**a, "capacity": config.AGENT_MAX_ACTIVE_LEADS} for a in agents],
        "assigned_agent": by_id.get(e["assigned_agent_id"]) if e["assigned_agent_id"] else None,
        "proposed_agent": proposed,
        "can_assign": True,
        "history": store.history(ref=ref),
        "claims": store.claims_for(ref),
        "matches": matches,
        "matched_properties": matched_properties,
    }


@router.post("/enquiries/{ref}/assign")
def assign(body: AssignIn, ref: str = Path(..., pattern=REF_PATTERN), user: dict = Depends(auth.require_admin_role)):
    e = _get_enquiry_or_404(ref)
    agents = allocation.load_agents()
    target = next((a for a in agents if a["id"] == body.agent_id), None)
    if target is None:
        raise HTTPException(400, "Unknown agent")
    if not target.get("available", True):
        raise HTTPException(409, "This agent is marked unavailable")
    previous = e["assigned_agent_id"]
    if previous == body.agent_id and e["status"] == "assigned":
        return {"ok": True, "unchanged": True}
    warning = None
    if target["active_leads"] >= config.AGENT_MAX_ACTIVE_LEADS:
        warning = f"{target['name']} is at or above the workload cap ({config.AGENT_MAX_ACTIVE_LEADS})."
    reason = body.reason.strip() or "Manual assignment by admin"
    store.admin_update(ref, status="assigned", agent_id=body.agent_id,
                       patch={"last_assigned_by": user["username"], "last_assigned_at": _now()})
    store.set_claims(ref, body.agent_id, _claim_numbers(e))
    store.add_history(ref, "reassign" if previous else "manual", body.agent_id, previous, user["username"], reason)
    allocation.commit_assignment(body.agent_id, {"session_ref": ref, "kind": "manual",
                                                 "previous_agent": previous, "by": user["username"], "reason": reason})
    return {"ok": True, "agent_id": body.agent_id, "previous_agent_id": previous, "warning": warning}


@router.post("/enquiries/{ref}/update")
def update_enquiry(body: UpdateIn, ref: str = Path(..., pattern=REF_PATTERN),
                   user: dict = Depends(auth.require_admin_role)):
    """One call for the dashboard's 'Follow-up and notes' card: status, followed-up flag, note."""
    e = _get_enquiry_or_404(ref)
    agent_id = e["assigned_agent_id"]
    patch: Dict[str, Any] = {}
    status: Optional[str] = None
    extra: Dict[str, Any] = {}

    if body.status == "closed":
        status = "closed"
        patch.update(closed_by=user["username"], closed_at=_now())
        store.release_claims(ref)
    elif body.status == "unassigned":
        status = "unassigned"
        extra["agent_id"] = None
        patch["unassigned_by"] = user["username"]
        store.release_claims(ref)
        if agent_id:
            store.add_history(ref, "unassign", agent_id, agent_id, user["username"], "Unassigned by admin")
    elif body.status == "recommended":
        status = "assigned" if agent_id else "unassigned"
        patch.update(reopened_by=user["username"], reopened_at=_now())
        if agent_id:
            store.set_claims(ref, agent_id, _claim_numbers(e))

    if body.followed_up is True:
        patch.update(followed_up_at=_now(), followed_up_by=user["username"])
    elif body.followed_up is False:
        patch["followed_up_at"] = None

    note = body.note.strip()
    if note:
        patch["notes"] = _with_note(e["admin"], user, note)

    if status is None and not patch:
        return {"ok": True, "unchanged": True}
    store.admin_update(ref, status=status, patch=patch, **extra)
    return {"ok": True}


@router.post("/enquiries/{ref}/status")
def set_status(body: StatusIn, ref: str = Path(..., pattern=REF_PATTERN), user: dict = Depends(auth.require_admin_role)):
    e = _get_enquiry_or_404(ref)
    agent_id = e["assigned_agent_id"]
    reason = body.reason.strip()
    if body.status == "closed":
        store.admin_update(ref, status="closed", patch={"closed_by": user["username"], "closed_at": _now(), "close_reason": reason})
        store.release_claims(ref)
    elif body.status == "unassigned":
        store.admin_update(ref, status="unassigned", agent_id=None, patch={"unassigned_by": user["username"]})
        store.release_claims(ref)
        if agent_id:
            store.add_history(ref, "unassign", agent_id, agent_id, user["username"], reason or "Unassigned by admin")
    else:
        new_status = "assigned" if agent_id else "unassigned"
        store.admin_update(ref, status=new_status, patch={"reopened_by": user["username"], "reopened_at": _now()})
        if agent_id:
            store.set_claims(ref, agent_id, _claim_numbers(e))
    return {"ok": True}


@router.post("/enquiries/{ref}/follow-up")
def follow_up(body: FollowUpIn, ref: str = Path(..., pattern=REF_PATTERN), user: dict = Depends(auth.require_admin_role)):
    e = _get_enquiry_or_404(ref)
    note = body.note.strip()
    patch: Dict[str, Any] = {"followed_up_at": _now(), "followed_up_by": user["username"], "follow_up_note": note}
    if note:
        patch["notes"] = _with_note(e["admin"], user, note)
    store.admin_update(ref, patch=patch)
    return {"ok": True}


# ------------------------------------------------------------------ agents
@router.get("/agents")
def agents(request: Request, user: dict = Depends(auth.current_admin)):
    all_agents = allocation.load_agents()
    enq = store.list_enquiries()
    claims = _claims_map()
    props = request.app.state.properties
    out = []
    for a in all_agents:
        assigned = [{"session_ref": e["session_ref"], "customer_name": e["customer_name"], "created_at": e["created_at"]}
                    for e in enq if e["assigned_agent_id"] == a["id"] and e["status"] == "assigned"]
        engaged = sorted(n for n, cl in claims.items() if any(c["agent_id"] == a["id"] for c in cl))
        shared = [n for n in engaged if len({c["agent_id"] for c in claims[n]}) > 1]
        out.append({**a, "capacity": config.AGENT_MAX_ACTIVE_LEADS,
                    "assigned_in_system": a.get("live_leads", 0),
                    "properties_responsible": sum(1 for p in props if p.agent_id == a["id"]),
                    "assigned_enquiries": assigned, "assigned_count": len(assigned),
                    "properties_engaged": engaged, "properties_shared_with_other_agents": shared,
                    "history": store.history(agent_id=a["id"], limit=20)})
    return {"items": out, "agents": out}


# ------------------------------------------------------------------ properties
@router.get("/catalog")
def catalog(request: Request, user: dict = Depends(auth.current_admin)):
    props = request.app.state.properties
    furnishing = sorted({p.furnished for p in props if p.furnished})
    return {
        "locations": sorted({p.location for p in props}),
        "property_types": sorted({p.property_type for p in props if p.property_type}),
        "availability": sorted({p.availability for p in props}),
        "furnished": furnishing,
        "furnishing": furnishing,
        "bedrooms": sorted({p.bedrooms for p in props}),
        "amenities": sorted({a for p in props for a in p.amenities}),
    }


@router.get("/properties")
def properties(request: Request,
               q: str = Query("", max_length=100),
               location: str = Query("", max_length=80),
               availability: str = Query("", max_length=40),
               property_type: str = Query("", max_length=60),
               furnished: str = Query("", max_length=40),
               amenity: str = Query("", max_length=60),
               bedrooms: Optional[int] = Query(None, ge=0, le=20),
               min_rent: Optional[int] = Query(None, ge=0),
               max_rent: Optional[int] = Query(None, ge=0),
               pet: Optional[bool] = None,
               engagement: str = Query("", pattern=r"^(|free|engaged|shared|at_capacity|any)$"),
               sort: str = Query("number", pattern=r"^(number|rent|-rent)$"),
               page: int = Query(1, ge=1),
               page_size: int = Query(50, ge=1, le=500),
               limit: Optional[int] = Query(None, ge=1, le=500),
               user: dict = Depends(auth.current_admin)):
    size = limit or page_size
    by_id = {a["id"]: a for a in allocation.load_agents()}
    claims = _claims_map()
    rows = []
    ql = q.lower().strip()
    al = amenity.lower().strip()
    for p in request.app.state.properties:
        if location and p.location != location:
            continue
        if availability and p.availability != availability:
            continue
        if property_type and p.property_type != property_type:
            continue
        if furnished and p.furnished != furnished:
            continue
        if bedrooms is not None and p.bedrooms != bedrooms:
            continue
        if min_rent is not None and p.rent < min_rent:
            continue
        if max_rent is not None and p.rent > max_rent:
            continue
        if pet is not None and p.pet_friendly != pet:
            continue
        if al and al not in {a.lower() for a in p.amenities}:
            continue
        if ql and not any(ql in str(x).lower() for x in
                          (p.number, p.apartment, p.location, p.nearest_metro, p.property_type, p.owner_ref,
                           " ".join(p.amenities), p.internal_notes, p.agent_id)):
            continue
        row = _property_full(p, claims.get(p.number), by_id)
        st = row["engagement"]["state"]
        if engagement == "any" and st == "free":
            continue
        if engagement and engagement != "any" and st != engagement:
            continue
        rows.append(row)
    if sort == "rent":
        rows.sort(key=lambda r: r["rent"])
    elif sort == "-rent":
        rows.sort(key=lambda r: -r["rent"])
    else:
        rows.sort(key=lambda r: r["number"])
    start = (page - 1) * size
    return {"total": len(rows), "page": page, "page_size": size, "items": rows[start:start + size]}


@router.get("/properties/{number}")
def property_detail(request: Request, number: str = Path(..., pattern=PROP_PATTERN),
                    user: dict = Depends(auth.current_admin)):
    p = next((x for x in request.app.state.properties if x.number == number), None)
    if p is None:
        raise HTTPException(404, "Property not found")
    by_id = {a["id"]: a for a in allocation.load_agents()}
    data = _property_full(p, _claims_map().get(number), by_id)
    data["recommended_in"] = [
        {"session_ref": e["session_ref"], "customer_name": e["customer_name"], "status": e["status"],
         "agent_id": e["assigned_agent_id"]}
        for e in store.list_enquiries()
        if any(m["property_number"] == number for m in e["data"].get("matches", []))
    ]
    return data


@router.get("/history")
def all_history(limit: int = Query(200, ge=1, le=1000), user: dict = Depends(auth.current_admin)):
    return {"items": store.history(limit=limit)}


# ------------------------------------------------------------------ agent dashboard API
from app.api_agent import router as _agent_router  # noqa: E402
router.include_router(_agent_router)