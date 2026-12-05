import csv
import re
from typing import List

from app.models import Property


def _num(value) -> int:
    cleaned = re.sub(r"[^\d.]", "", str(value))
    return int(float(cleaned)) if cleaned else 0


def _yes(value) -> bool:
    return str(value).strip().lower() in ("yes", "y", "true", "1")


def load_properties(path) -> List[Property]:
    properties: List[Property] = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for raw in csv.DictReader(f):
            row = {k.strip(): (v or "").strip() for k, v in raw.items() if k}
            properties.append(Property(
                number=row.get("Property Number", ""),
                apartment=row.get("Apartment #", ""),
                bedrooms=_num(row.get("Bedrooms")),
                bathrooms=_num(row.get("Bathrooms")),
                rent=_num(row.get("Rent")),
                negotiable=_yes(row.get("Negotiable?")),
                location=row.get("Location", ""),
                deposit=_num(row.get("Deposit")),
                pet_friendly=_yes(row.get("Pet Friendly")),
                furnished=row.get("Furnished", ""),
            ))
    return properties


def known_locations(properties: List[Property]) -> List[str]:
    return sorted({p.location for p in properties if p.location})