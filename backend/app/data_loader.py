import csv
import re
from typing import Any, Dict, List, Optional, Tuple

from app.models import Property

KNOWN_COLUMNS = {
    "Property Number", "Apartment #", "Property Type", "Bedrooms", "Bathrooms", "Area Sqft", "Floor",
    "Rent", "Negotiable?", "Location", "Deposit", "Pet Friendly", "Furnished", "Parking", "Amenities",
    "Availability", "Nearest Metro", "Metro Distance Km", "Owner Ref", "Data Source",
    "Internal Notes", "Agent ID",
}

_FURNISHED = {
    "furnished": "Furnished", "fully furnished": "Furnished", "fully-furnished": "Furnished",
    "semi-furnished": "Semi-Furnished", "semi furnished": "Semi-Furnished", "semifurnished": "Semi-Furnished",
    "unfurnished": "Unfurnished", "un-furnished": "Unfurnished",
}
_PARKING = {
    "": "None", "none": "None", "no": "None", "bike": "Bike", "two wheeler": "Bike", "car": "Car",
    "car & bike": "Car & Bike", "car and bike": "Car & Bike", "car+bike": "Car & Bike",
}
_AVAILABILITY = {"available": "Available", "available soon": "Available Soon", "occupied": "Occupied"}


def _num(value) -> int:
    cleaned = re.sub(r"[^\d.]", "", str(value or ""))
    try:
        return int(float(cleaned)) if cleaned else 0
    except ValueError:
        return 0


def _opt_float(value) -> Optional[float]:
    try:
        return float(str(value).strip()) if str(value or "").strip() else None
    except ValueError:
        return None


def _opt_floor(value) -> Optional[int]:
    v = str(value or "").strip().lower()
    if v in ("ground", "g"):
        return 0
    return int(v) if v.isdigit() else None


def _has_number(value) -> bool:
    return bool(re.search(r"\d", str(value or "")))


def _yes(value) -> bool:
    return str(value).strip().lower() in ("yes", "y", "true", "1")


def _clean_text(value: str) -> str:
    return " ".join((value or "").split())


def load_properties(path) -> Tuple[List[Property], List[str]]:
    """Returns (properties, warnings). Rows missing location, rent or bedrooms, and duplicate
    property numbers, are skipped."""
    properties: List[Property] = []
    warnings: List[str] = []
    seen = set()
    with open(path, newline="", encoding="utf-8-sig") as f:
        for line_no, raw in enumerate(csv.DictReader(f), start=2):
            row = {k.strip(): (v or "").strip() for k, v in raw.items() if k}
            if not any(row.values()):
                continue
            location = _clean_text(row.get("Location", ""))
            rent = _num(row.get("Rent"))
            if not location or rent <= 0 or not _has_number(row.get("Bedrooms")):
                warnings.append(f"Row {line_no} skipped: missing location, rent or bedrooms.")
                continue
            number = row.get("Property Number", "")
            if number in seen:
                warnings.append(f"Row {line_no} skipped: duplicate property number {number}.")
                continue
            seen.add(number)

            furnished_raw = _clean_text(row.get("Furnished", ""))
            parking_raw = _clean_text(row.get("Parking", "")).lower()
            avail_raw = _clean_text(row.get("Availability", "")) or "Available"
            properties.append(Property(
                number=number,
                apartment=row.get("Apartment #", ""),
                bedrooms=_num(row.get("Bedrooms")),
                bathrooms=_num(row.get("Bathrooms")),
                rent=rent,
                negotiable=_yes(row.get("Negotiable?")),
                location=location,
                deposit=_num(row.get("Deposit")),
                pet_friendly=_yes(row.get("Pet Friendly")),
                furnished=_FURNISHED.get(furnished_raw.lower(), furnished_raw),
                property_type=_clean_text(row.get("Property Type", "")),
                area_sqft=_num(row.get("Area Sqft")),
                floor=_opt_floor(row.get("Floor")),
                parking=_PARKING.get(parking_raw, "None"),
                amenities=[_clean_text(a) for a in row.get("Amenities", "").split("|") if a.strip()],
                availability=_AVAILABILITY.get(avail_raw.lower(), avail_raw),
                nearest_metro=_clean_text(row.get("Nearest Metro", "")),
                metro_distance_km=_opt_float(row.get("Metro Distance Km")),
                owner_ref=row.get("Owner Ref", ""),
                data_source=row.get("Data Source", ""),
                internal_notes=row.get("Internal Notes", ""),
                agent_id=row.get("Agent ID", ""),
                extras={k: v for k, v in row.items() if k not in KNOWN_COLUMNS and v},
            ))
    return properties, warnings


def build_catalog(properties: List[Property]) -> Dict[str, Any]:
    """Dataset vocabulary used to validate anything extracted from free text."""
    return {
        "locations": sorted({p.location for p in properties}),
        "property_types": sorted({p.property_type for p in properties if p.property_type}),
        "amenities": sorted({a for p in properties for a in p.amenities}),
        "stations": sorted({p.nearest_metro for p in properties if p.nearest_metro}),
    }