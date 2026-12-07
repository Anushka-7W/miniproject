import secrets
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Optional, List, Dict, Any


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# INTERNAL property record - the complete record. Never sent to a client.
# ---------------------------------------------------------------------------
@dataclass
class Property:
    number: str
    apartment: str
    bedrooms: int
    bathrooms: int
    rent: int
    negotiable: bool
    location: str
    deposit: int
    pet_friendly: bool
    furnished: str
    property_type: str = ""
    area_sqft: int = 0
    floor: Optional[int] = None
    parking: str = "None"                  # None | Bike | Car | Car & Bike
    amenities: List[str] = field(default_factory=list)
    availability: str = "Available"
    nearest_metro: str = ""
    metro_distance_km: Optional[float] = None
    owner_ref: str = ""
    data_source: str = ""
    internal_notes: str = ""
    agent_id: str = ""
    extras: Dict[str, str] = field(default_factory=dict)   # unmapped CSV columns (internal only)

    @property
    def car_parking(self) -> bool:
        return self.parking in ("Car", "Car & Bike")

    @property
    def bike_parking(self) -> bool:
        return self.parking in ("Bike", "Car & Bike")

    @property
    def has_parking(self) -> bool:
        return self.parking != "None"


# ---------------------------------------------------------------------------
# Client selections
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Criterion:
    """Deterministic filter on a Property attribute.
    op: 'eq' | 'in' | 'max' (<=) | 'min' (>=) | 'is_true' | 'contains' (list membership)."""
    key: str
    op: str
    value: Any = None


@dataclass
class Answer:
    key: str
    topic: str
    question: str
    label: str
    criterion: Optional[Criterion] = None          # None => "No preference"
    chosen_by: str = "rules"                       # who picked this question: "llm" or "rules"
    candidates_before: int = 0
    candidates_after: int = 0
    options_shown: List[Dict[str, Any]] = field(default_factory=list)
    excluded: List[str] = field(default_factory=list)   # property numbers removed by this answer (internal)
    asked_at: str = ""

    @property
    def skipped(self) -> bool:
        return self.criterion is None


@dataclass
class Requirements:
    """Summary of the client's menu selections (messages and staff log)."""
    location: Optional[str] = None
    bedrooms: Optional[int] = None
    budget_max: Optional[int] = None
    bathrooms_min: Optional[int] = None
    pet_friendly: Optional[bool] = None
    furnished: Optional[str] = None
    max_deposit: Optional[int] = None
    property_type: Optional[str] = None
    parking: Optional[str] = None
    amenities: Optional[List[str]] = None
    metro_km: Optional[float] = None

    def update(self, data: Dict[str, Any]) -> None:
        for key, value in data.items():
            if value is not None and hasattr(self, key):
                setattr(self, key, value)

    def to_dict(self) -> Dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}

    def summary(self) -> str:
        parts = []
        if self.bedrooms is not None:
            parts.append(f"{self.bedrooms} BHK")
        if self.property_type:
            parts.append(self.property_type)
        if self.location:
            parts.append(f"in {self.location}")
        if self.budget_max is not None:
            parts.append(f"budget up to Rs.{self.budget_max:,}/month")
        if self.pet_friendly:
            parts.append("pet friendly")
        if self.furnished:
            parts.append(self.furnished)
        if self.bathrooms_min:
            parts.append(f"{self.bathrooms_min}+ bathrooms")
        if self.parking:
            parts.append(self.parking)
        if self.amenities:
            parts.append("amenities: " + ", ".join(self.amenities))
        if self.metro_km:
            parts.append(f"within {self.metro_km:g} km of a metro")
        if self.max_deposit:
            parts.append(f"deposit <= Rs.{self.max_deposit:,}")
        return ", ".join(parts) if parts else "(no specific preferences)"


@dataclass
class Match:
    property: Property                                     # INTERNAL record
    rank: int
    highlights: List[str] = field(default_factory=list)    # client-safe reasons it fits
    tradeoffs: List[str] = field(default_factory=list)     # client-safe differences
    soft_hits: List[str] = field(default_factory=list)
    unmet: List[str] = field(default_factory=list)
    stretch: bool = False
    why: str = ""                                          # INTERNAL ranking explanation


class CardRegistry:
    """Maps opaque per-session card ids to internal property numbers (server-side only)."""

    def __init__(self) -> None:
        self._to_internal: Dict[str, str] = {}

    def issue(self, property_number: str) -> str:
        while True:
            card_id = "c_" + secrets.token_hex(4)
            if card_id not in self._to_internal:
                break
        self._to_internal[card_id] = property_number
        return card_id

    def resolve(self, card_id: str) -> Optional[str]:
        return self._to_internal.get(card_id)


@dataclass
class Customer:
    name: str
    phone: str


@dataclass
class LeadState:
    customer: Customer
    session_ref: str = field(default_factory=lambda: "s_" + secrets.token_hex(4))
    created_at: str = field(default_factory=now_iso)
    answers: List[Answer] = field(default_factory=list)
    requirements: Requirements = field(default_factory=Requirements)
    comment_text: str = ""                                   # exactly as submitted
    comment_analysis: Optional[Dict[str, Any]] = None
    comments_done: bool = False
    candidate_count: int = 0
    matches: List[Match] = field(default_factory=list)       # INTERNAL
    registry: CardRegistry = field(default_factory=CardRegistry)
    search_report: Dict[str, Any] = field(default_factory=dict)   # INTERNAL
    recommendations: Optional[Dict[str, Any]] = None         # CLIENT-SAFE payload
    preferences_done: bool = False
    searched: bool = False
    presented: bool = False
    agent: Optional[Dict[str, Any]] = None
    assignment_reason: str = ""
    brief: Optional[str] = None
    approved: Optional[bool] = None
    notified: bool = False
    escalated: bool = False
    llm_log: List[Dict[str, Any]] = field(default_factory=list)
    events: List[Dict[str, str]] = field(default_factory=list)

    def log(self, event: str, detail: str = "") -> None:
        self.events.append({"at": now_iso(), "event": event, "detail": detail})