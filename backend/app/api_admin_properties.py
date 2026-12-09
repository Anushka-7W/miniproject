"""Admin: add a property from the dashboard.

  GET  /api/admin/property-options   allowed values for the "add property" form
  POST /api/admin/properties         append to properties.csv and reload in memory

Adding needs the admin role and the CSRF header (same as the other mutating admin routes).
The CSV stays the single source of truth, so added homes survive restarts.
"""
import csv
import io
import json
import os
import re
import tempfile
import threading
from dataclasses import asdict
from datetime import datetime
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

import config
from app import allocation, auth, pipeline
from app.data_loader import build_catalog, load_properties

router = APIRouter(prefix="/api/admin", tags=["admin-properties"])
_WRITE_LOCK = threading.Lock()

PROPERTY_TYPES = ("Apartment", "Builder Floor", "Studio", "Independent House")
FURNISHING = ("Furnished", "Semi-Furnished", "Unfurnished")
PARKING = ("None", "Bike", "Car", "Car & Bike")
AVAILABILITY = ("Available", "Available Soon", "Occupied")
REQUIRED_COLUMNS = ("propertynumber", "propertytype", "bedrooms", "bathrooms", "rent", "location",
                    "deposit", "petfriendly", "furnished")
AUDIT_LOG = config.DATA_DIR / "property_audit.jsonl"


class PropertyIn(BaseModel):
    model_config = {"extra": "forbid"}

    apartment: str = Field(min_length=1, max_length=30)
    property_type: str = Field(min_length=1, max_length=40)
    bedrooms: int = Field(ge=1, le=10)
    bathrooms: int = Field(ge=1, le=10)
    area_sqft: int = Field(ge=50, le=20000)
    floor: int = Field(ge=0, le=100)                    # 0 = ground
    rent: int = Field(ge=1000, le=5_000_000)
    negotiable: bool = False
    location: str = Field(min_length=1, max_length=60)
    deposit: int = Field(ge=0, le=50_000_000)
    pet_friendly: bool = False
    furnished: Literal["Furnished", "Semi-Furnished", "Unfurnished"]
    parking: Literal["None", "Bike", "Car", "Car & Bike"] = "None"
    amenities: List[str] = Field(default_factory=list, max_length=20)
    availability: Literal["Available", "Available Soon", "Occupied"] = "Available"
    nearest_metro: str = Field(default="", max_length=60)
    metro_distance_km: Optional[float] = Field(default=None, ge=0, le=50)
    owner_ref: str = Field(default="", max_length=30)
    internal_notes: str = Field(default="", max_length=300)
    agent_id: str = Field(default="", max_length=20, pattern=r"^[A-Za-z0-9_-]*$")


def _norm(header: str) -> str:
    return re.sub(r"[^a-z0-9]", "", header.lower())


def _clean(value, max_len: int) -> str:
    """Single line, no '|' (the amenity separator), and no leading characters that a
    spreadsheet would treat as a formula."""
    text = " ".join(str(value or "").replace("|", "/").split())
    return text.lstrip("=+-@").strip()[:max_len]


def _write_atomic(path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".properties-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _next_number(numbers) -> str:
    highest = 0
    for n in numbers:
        m = re.fullmatch(r"P(\d+)", str(n).strip(), re.IGNORECASE)
        if m:
            highest = max(highest, int(m.group(1)))
    return f"P{highest + 1:04d}"


@router.get("/property-options")
def property_options(request: Request, user: dict = Depends(auth.current_admin)):
    props = request.app.state.properties
    return {
        "property_types": sorted(set(PROPERTY_TYPES) | {p.property_type for p in props if p.property_type}),
        "furnishing": list(FURNISHING),
        "parking": list(PARKING),
        "availability": list(AVAILABILITY),
        "locations": sorted({p.location for p in props}),
        "metros": sorted({p.nearest_metro for p in props if p.nearest_metro}),
        "amenities": sorted({a for p in props for a in p.amenities}),
        "agents": [{"id": a["id"], "name": a["name"], "areas": a.get("areas", [])}
                   for a in allocation.load_agents()],
        "next_number": _next_number(p.number for p in props),
    }


@router.post("/properties", status_code=201)
def add_property(body: PropertyIn, request: Request, user: dict = Depends(auth.require_admin_role)):
    path = config.PROPERTIES_CSV
    with _WRITE_LOCK:
        with open(path, "r", encoding="utf-8-sig", newline="") as f:
            original = f.read()
        rows = list(csv.reader(io.StringIO(original)))
        if not rows:
            raise HTTPException(500, "properties.csv is empty")
        header = rows[0]
        cols = {_norm(h): i for i, h in enumerate(header)}
        missing = [c for c in REQUIRED_COLUMNS if c not in cols]
        if missing:
            raise HTTPException(500, f"properties.csv header not recognised (missing: {', '.join(missing)})")

        def cell(row, key):
            i = cols.get(key)
            return row[i].strip() if i is not None and i < len(row) else ""

        existing = rows[1:]
        numbers = {cell(r, "propertynumber") for r in existing}
        locations = {cell(r, "location").lower(): cell(r, "location") for r in existing if cell(r, "location")}
        types = {t.lower(): t for t in PROPERTY_TYPES}
        types.update({cell(r, "propertytype").lower(): cell(r, "propertytype")
                      for r in existing if cell(r, "propertytype")})
        known_amenities = {}
        for r in existing:
            for a in cell(r, "amenities").split("|"):
                if a.strip():
                    known_amenities.setdefault(a.strip().lower(), a.strip())

        # ---- validate and normalise
        location_in = _clean(body.location, 60)
        apartment = _clean(body.apartment, 30)
        if not location_in or not apartment:
            raise HTTPException(422, "Locality and apartment number are required.")
        location = locations.get(location_in.lower(), location_in)
        ptype = types.get(_clean(body.property_type, 40).lower())
        if not ptype:
            raise HTTPException(422, f"Unknown property type. Choose one of: {', '.join(sorted(set(types.values())))}.")
        if any(cell(r, "location").lower() == location.lower() and cell(r, "apartment").lower() == apartment.lower()
               for r in existing):
            raise HTTPException(409, f"{apartment} in {location} already exists.")
        metro = _clean(body.nearest_metro, 60)
        if (metro == "") != (body.metro_distance_km is None):
            raise HTTPException(422, "Give both the nearest metro and its distance, or neither.")
        agent_id = _clean(body.agent_id, 20)
        if agent_id and agent_id not in {a["id"] for a in allocation.load_agents()}:
            raise HTTPException(422, "Unknown agent.")
        amenities, seen = [], set()
        for a in body.amenities:
            a = _clean(a, 40)
            if a and a.lower() not in seen:
                seen.add(a.lower())
                amenities.append(known_amenities.get(a.lower(), a))

        number = _next_number(numbers)
        owner_ref = _clean(body.owner_ref, 30) or f"OWN-{1000 + int(number[1:])}"

        values = {
            "propertynumber": number, "apartment": apartment, "propertytype": ptype,
            "bedrooms": body.bedrooms, "bathrooms": body.bathrooms, "areasqft": body.area_sqft,
            "floor": body.floor, "rent": body.rent, "negotiable": "Yes" if body.negotiable else "No",
            "location": location, "deposit": body.deposit,
            "petfriendly": "Yes" if body.pet_friendly else "No", "furnished": body.furnished,
            "parking": body.parking, "amenities": "|".join(amenities), "availability": body.availability,
            "nearestmetro": metro,
            "metrodistancekm": "" if body.metro_distance_km is None else f"{body.metro_distance_km:g}",
            "ownerref": owner_ref, "datasource": f"ADMIN:{user['username']}",
            "internalnotes": _clean(body.internal_notes, 300), "agentid": agent_id,
        }
        out = [""] * len(header)
        for key, val in values.items():
            if key in cols:
                out[cols[key]] = str(val)

        nl = "\r\n" if "\r\n" in original else "\n"
        buf = io.StringIO()
        csv.writer(buf, lineterminator=nl).writerow(out)
        new_text = original + ("" if original.endswith(("\n", "\r")) else nl) + buf.getvalue()

        # ---- write, reload with the normal loader, roll back if the row is rejected
        _write_atomic(path, new_text)
        try:
            properties, warnings = load_properties(path)
            added = next((p for p in properties if p.number == number), None)
        except Exception as e:                                   # loader failed outright
            _write_atomic(path, original)
            raise HTTPException(500, f"Could not reload properties ({type(e).__name__}); nothing was saved.")
        if added is None:
            _write_atomic(path, original)
            related = [str(w) for w in warnings if number in str(w)]
            raise HTTPException(422, "The property data loader rejected this row: "
                                + ("; ".join(related) or "unknown reason") + ". Nothing was saved.")

        request.app.state.properties = properties
        request.app.state.pool = pipeline.recommendable(properties)
        request.app.state.catalog = build_catalog(properties)

        try:
            with open(AUDIT_LOG, "a", encoding="utf-8") as f:
                f.write(json.dumps({"at": datetime.now().isoformat(timespec="seconds"), "by": user["username"],
                                    "action": "add_property", "number": number, "location": location}) + "\n")
        except Exception:
            pass

    return {
        "ok": True,
        "number": number,
        "recommendable": added.availability in config.RECOMMENDABLE_AVAILABILITY,
        "total_properties": len(properties),
        "property": asdict(added),
    }