import csv
import re
from typing import List, Tuple

from app.models import Property

KNOWN_COLUMNS = {
    "Property Number", "Apartment #", "Bedrooms", "Bathrooms", "Rent",
    "Negotiable?", "Location", "Deposit", "Pet Friendly", "Furnished", "Property Type",
}

_FURNISHED = {
    "furnished": "Furnished",
    "fully furnished": "Furnished",
    "fully-furnished": "Furnished",
    "semi-furnished": "Semi-Furnished",
    "semi furnished": "Semi-Furnished",
    "semifurnished": "Semi-Furnished",
    "unfurnished": "Unfurnished",
    "un-furnished": "Unfurnished",
}


def _num(value) -> int:
    cleaned = re.sub(r"[^\d.]", "", str(value or ""))
    try:
        return int(float(cleaned)) if cleaned else 0
    except ValueError:
        return 0


def _has_number(value) -> bool:
    return bool(re.search(r"\d", str(value or "")))


def _yes(value) -> bool:
    return str(value).strip().lower() in ("yes", "y", "true", "1")


def _clean_text(value: str) -> str:
    return " ".join((value or "").split())


def load_properties(path) -> Tuple[List[Property], List[str]]:
    """Returns (properties, warnings). Rows missing location, rent or bedrooms are skipped."""
    properties: List[Property] = []
    warnings: List[str] = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for line_no, raw in enumerate(csv.DictReader(f), start=2):
            row = {k.strip(): (v or "").strip() for k, v in raw.items() if k}
            if not any(row.values()):
                continue

            location = _clean_text(row.get("Location", ""))
            rent = _num(row.get("Rent"))
            if (not location or rent <= 0
                    or not _has_number(row.get("Bedrooms"))):
                warnings.append(f"Row {line_no} skipped: missing location, rent or bedrooms.")
                continue

            furnished_raw = _clean_text(row.get("Furnished", ""))
            furnished = _FURNISHED.get(furnished_raw.lower(), furnished_raw)

            properties.append(Property(
                number=row.get("Property Number", ""),
                apartment=row.get("Apartment #", ""),
                bedrooms=_num(row.get("Bedrooms")),
                bathrooms=_num(row.get("Bathrooms")),
                rent=rent,
                negotiable=_yes(row.get("Negotiable?")),
                location=location,
                deposit=_num(row.get("Deposit")),
                pet_friendly=_yes(row.get("Pet Friendly")),
                furnished=furnished,
                property_type=_clean_text(row.get("Property Type", "")),
                extras={k: v for k, v in row.items() if k not in KNOWN_COLUMNS and v},
            ))
    return properties, warnings