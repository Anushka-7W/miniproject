"""Admin API. EVERY route except /login depends on a server-side session (auth.current_admin).
Mutating routes also require the 'admin' role and the CSRF header."""
from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from pydantic import BaseModel, Field

import config
from app import allocation, auth, store

router = APIRouter(prefix="/api/admin", tags=["admin"])
REF = Path(pattern=r"^s_[0-9a-f]{8}$")
PROP = Path(pattern=r"^[A-Za-z0-9_-]{1,20}$")
ASSIGNABLE = ("recommended", "pending_approval", "assigned", "unassigned")


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class AssignIn(BaseModel):
    agent_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,20}$")
    reason: str = Field(default="", max_length=300)


class UpdateIn(BaseModel):
    status: Optional[Literal["recommended", "unassigned", "closed"]] = None
    followed_up: Optional[bool] = None
    note: str = Field(default="", max_length=1000)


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
def _summary(e: Dict[str, Any]) -> Dict[str, Any]:
    d = e["data"]
    req = d.get("requirements", {})
    comment = d.get("comment") or {}
    an = comment.get("analysis")
    other = {k: v for k, v in req.items() if k not in ("location", "bedrooms", "budget_max", "furnished", "property_type")}
    return {
        "session_ref": e["session_ref"], "created_at": e["created_at"], "updated_at": e["updated_at"],
        "customer_name": e["customer_name"], "customer_phone": e["customer_phone"],
        "status": e["status"], "stage": e["stage"],
        "location": req.get("location"), "budget_max": req.get("budget_max"),
        "property_type": req.get("property_type"), "bedrooms": req.get("bedrooms"),
        "furnished": req.get("furnished"), "other_requirements": other,
        "comment": comment.get("original", ""),
        "extracted_count": len(an["items"]) if an else 0,
        "needs_review": bool(an and an.get("needs_admin_review")),
        "agent_id": e["assigned_agent_id"], "proposed_agent": (d.get("agent") or {}).get("id"),
        "recommended": [m["property_number"] for m in d.get("matches", [])],
        "followed_up": bool(e["admin"].get("followed_up_at")),
    }


def _agents_by_id() -> Dict[str, Dict[str, Any]]:
    return {a["id"]: a for a in allocation.load_agents()}


def _prop(p, agents: Dict[str, Any]) -> Dict[str, Any]:
    d = asdict(p)
    d["agent_name"] = (agents.get(p.agent_id) or {}).get("name", "")
    d["is_sample_data"] = p.data_source.upper().startswith("SYNTHETIC")
    return d


# ------------------------------------------------------------------ overview
@router.get("/overview")
def overview(request: Request, user: dict = Depends(auth.current_admin)):
    enq = store.list_enquiries()
    props = request.app.state.properties
    agents = allocation.load_agents()
    live = ("in_progress", "recommended", "pending_approval", "assigned")
    done = ("recommended", "pending_approval", "assigned", "unassigned", "closed")
    cutoff = datetime.now() - timedelta(hours=24)
    shortlisted = {m["property_number"] for e in enq if e["status"] in ("recommended", "pending_approval", "assigned")
                   for m in e["data"].get("matches", [])}
    return {
        "total_enquiries": len(enq),
        "new_enquiries_24h": sum(1 for e in enq if datetime.fromisoformat(e["created_at"]) >= cutoff),
        "active_clients": sum(1 for e in enq if e["status"] in live),
        "completed_sessions": sum(1 for e in enq if e["status"] in done),
        "total_properties": len(props),
        "available_properties": sum(1 for p in props if p.availability == "Available"),
        "shortlisted_properties": len(shortlisted),
        "total_agents": len(agents),
        "agents_with_clients": len({e["assigned_agent_id"] for e in enq if e["status"] == "assigned" and e["assigned_agent_id"]}),
        "unassigned_enquiries": sum(1 for e in enq if e["status"] in ("recommended", "pending_approval", "unassigned")),
        "awaiting_follow_up": sum(1 for e in enq if e["status"] == "assigned" and not e["admin"].get("followed_up_at")),
        "enquiries_needing_comment_review": sum(1 for e in enq if _summary(e)["needs_review"]),
    }


# ------------------------------------------------------------------ enquiries
@router.get("/enquiries")
def enquiries(status: Optional[str] = Query(None, max_length=30), q: str = Query("", max_length=100),
              user: dict = Depends(auth.current_admin)):
    items = [_summary(e) for e in store.list_enquiries()]
    if status:
        items = [i for i in items if i["status"] == status]
    if q.strip():
        needle = q.strip().lower()
        items = [i for i in items if needle in " ".join(str(i.get(k) or "") for k in
                 ("session_ref", "customer_name", "customer_phone", "location", "comment")).lower()]
    return {"total": len(items), "items": items}


@router.get("/enquiries/{ref}")
def enquiry_detail(request: Request, ref: str = REF, user: dict = Depends(auth.current_admin)):
    e = store.get_enquiry(ref)
    if not e:
        raise HTTPException(404, "Enquiry not found")
    agents = _agents_by_id()
    by_number = {p.number: p for p in request.app.state.properties}
    d = e["data"]
    return {
        "summary": _summary(e),
        "data": d,
        "admin": e["admin"],
        "assigned_agent": agents.get(e["assigned_agent_id"] or ""),
        "proposed_agent": agents.get((d.get("agent") or {}).get("id", "")),
        "history": store.history(ref=ref),
        "matched_properties": [_prop(by_number[m["property_number"]], agents)
                               for m in d.get("matches", []) if m["property_number"] in by_number],
        "agents": [{"id": a["id"], "name": a["name"], "available": a.get("available", True),
                    "active_leads": a["active_leads"]} for a in agents.values()],
        "can_assign": e["status"] in ASSIGNABLE,
    }


@router.post("/enquiries/{ref}/assign")
def assign(body: AssignIn, ref: str = REF, user: dict = Depends(auth.require_admin_role)):
    e = store.get_enquiry(ref)
    if not e:
        raise HTTPException(404, "Enquiry not found")
    if e["status"] not in ASSIGNABLE:
        raise HTTPException(409, "This enquiry is not ready for assignment (still in progress, or closed).")
    agents = _agents_by_id()
    new = agents.get(body.agent_id)
    if not new:
        raise HTTPException(400, "Unknown agent")
    if not new.get("available", True):
        raise HTTPException(400, "That agent is marked unavailable")
    old = e["assigned_agent_id"]
    if old == body.agent_id:
        raise HTTPException(400, "Already assigned to this agent")
    proposed = (e["data"].get("agent") or {}).get("id")
    kind = "reassign" if old else ("approved_proposal" if proposed == body.agent_id else "manual")
    allocation.adjust_counts(old, body.agent_id)
    store.admin_update(ref, status="assigned", agent_id=body.agent_id)
    store.add_history(ref, kind, body.agent_id, old, user["username"], body.reason.strip())
    return {"ok": True, "kind": kind}


@router.post("/enquiries/{ref}/update")
def update_enquiry(body: UpdateIn, ref: str = REF, user: dict = Depends(auth.require_admin_role)):
    e = store.get_enquiry(ref)
    if not e:
        raise HTTPException(404, "Enquiry not found")
    if e["status"] == "closed" and body.status:
        raise HTTPException(409, "A closed enquiry cannot change status")
    admin = e["admin"]
    patch: Dict[str, Any] = {}
    if body.note.strip():
        notes = list(admin.get("notes", []))
        notes.append({"at": datetime.now().isoformat(timespec="seconds"), "by": user["username"],
                      "text": body.note.strip()})
        patch["notes"] = notes
    if body.followed_up is not None:
        patch["followed_up_at"] = datetime.now().isoformat(timespec="seconds") if body.followed_up else None
    new_status = body.status
    if new_status == "closed" and e["assigned_agent_id"]:
        allocation.adjust_counts(e["assigned_agent_id"], None)      # frees the agent's workload
        store.add_history(ref, "closed", e["assigned_agent_id"], None, user["username"], "Enquiry closed")
    store.admin_update(ref, status=new_status, patch=patch)
    return {"ok": True}


# ------------------------------------------------------------------ agents
@router.get("/agents")
def agents_view(user: dict = Depends(auth.current_admin), request: Request = None):
    enq = store.list_enquiries()
    props = request.app.state.properties
    out = []
    for a in allocation.load_agents():
        mine = [e for e in enq if e["assigned_agent_id"] == a["id"] and e["status"] == "assigned"]
        out.append({
            **a,                                    # includes optional 'areas' / 'specializations' if present in agents.json
            "assigned_in_system": len(mine),
            "assigned_enquiries": [{"session_ref": e["session_ref"], "customer_name": e["customer_name"],
                                    "status": e["status"]} for e in mine],
            "properties_responsible": sum(1 for p in props if p.agent_id == a["id"]),
            "history": store.history(agent_id=a["id"], limit=30),
        })
    return {"items": out}


@router.get("/history")
def history_view(ref: Optional[str] = Query(None, pattern=r"^s_[0-9a-f]{8}$"),
                 agent_id: Optional[str] = Query(None, pattern=r"^[A-Za-z0-9_-]{1,20}$"),
                 user: dict = Depends(auth.current_admin)):
    return {"items": store.history(ref=ref, agent_id=agent_id)}


# ------------------------------------------------------------------ properties
@router.get("/properties/facets")
def property_facets(request: Request, user: dict = Depends(auth.current_admin)):
    props = request.app.state.properties
    rents = [p.rent for p in props]
    return {
        "locations": sorted({p.location for p in props}),
        "property_types": sorted({p.property_type for p in props if p.property_type}),
        "availability": sorted({p.availability for p in props}),
        "furnished": sorted({p.furnished for p in props if p.furnished}),
        "amenities": sorted({a for p in props for a in p.amenities}),
        "bedrooms": sorted({p.bedrooms for p in props}),
        "rent_min": min(rents) if rents else 0, "rent_max": max(rents) if rents else 0,
    }


@router.get("/properties")
def properties(request: Request,
               q: str = Query("", max_length=60), location: str = Query("", max_length=60),
               availability: str = Query("", max_length=30), property_type: str = Query("", max_length=40),
               furnished: str = Query("", max_length=30), parking: str = Query("", max_length=20),
               amenity: str = Query("", max_length=40),
               bedrooms: Optional[int] = Query(None, ge=0, le=20),
               min_rent: Optional[int] = Query(None, ge=0), max_rent: Optional[int] = Query(None, ge=0),
               pet_friendly: Optional[bool] = None,
               page: int = Query(1, ge=1), limit: int = Query(50, ge=1, le=200),
               user: dict = Depends(auth.current_admin)):
    agents = _agents_by_id()
    rows = request.app.state.properties
    needle = q.strip().lower()

    def ok(p) -> bool:
        if needle and needle not in " ".join([p.number, p.apartment, p.location, p.owner_ref, p.nearest_metro,
                                              p.internal_notes]).lower():
            return False
        if location and p.location.lower() != location.lower():
            return False
        if availability and p.availability.lower() != availability.lower():
            return False
        if property_type and p.property_type.lower() != property_type.lower():
            return False
        if furnished and p.furnished.lower() != furnished.lower():
            return False
        if parking and p.parking.lower() != parking.lower():
            return False
        if amenity and amenity not in p.amenities:
            return False
        if bedrooms is not None and p.bedrooms != bedrooms:
            return False
        if min_rent is not None and p.rent < min_rent:
            return False
        if max_rent is not None and p.rent > max_rent:
            return False
        if pet_friendly is not None and p.pet_friendly != pet_friendly:
            return False
        return True

    hits = [p for p in rows if ok(p)]
    start = (page - 1) * limit
    return {"total": len(hits), "page": page, "limit": limit,
            "items": [_prop(p, agents) for p in hits[start:start + limit]]}


@router.get("/properties/{number}")
def property_detail(request: Request, number: str = PROP, user: dict = Depends(auth.current_admin)):
    p = next((x for x in request.app.state.properties if x.number == number), None)
    if not p:
        raise HTTPException(404, "Property not found")
    recommended_in = [e["session_ref"] for e in store.list_enquiries()
                      if any(m["property_number"] == number for m in e["data"].get("matches", []))]
    return {**_prop(p, _agents_by_id()), "recommended_in": recommended_in}