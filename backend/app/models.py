import secrets
from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any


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
    extras: Dict[str, str] = field(default_factory=dict)   # any unmapped CSV columns (internal only)


# ---------------------------------------------------------------------------
# Client selections
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Criterion:
    """A deterministic filter. `key` is a Property attribute name.
    op: 'eq' | 'max' (<=) | 'min' (>=) | 'is_true'."""
    key: str
    op: str
    value: Any = None


@dataclass
class Answer:
    key: str                              # attribute key, e.g. "location"
    topic: str                            # e.g. "Location"
    question: str                         # question text that was shown
    label: str                            # what the client picked, e.g. "Whitefield"
    criterion: Optional[Criterion] = None  # None => "No preference" (skipped)

    @property
    def skipped(self) -> bool:
        return self.criterion is None


@dataclass
class Requirements:
    """Summary of the client's active selections (used for messages and the staff log)."""
    location: Optional[str] = None
    bedrooms: Optional[int] = None
    budget_max: Optional[int] = None      # monthly rent in INR
    bathrooms_min: Optional[int] = None
    pet_friendly: Optional[bool] = None
    furnished: Optional[str] = None
    max_deposit: Optional[int] = None
    property_type: Optional[str] = None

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
        if self.max_deposit:
            parts.append(f"deposit <= Rs.{self.max_deposit:,}")
        return ", ".join(parts) if parts else "(no specific preferences)"


@dataclass
class Match:
    property: Property            # INTERNAL record
    rank: int
    highlights: List[str] = field(default_factory=list)   # client-safe reasons it fits


class CardRegistry:
    """Maps opaque, per-session card ids to internal property numbers.
    Lives only on the server inside LeadState; never serialised to the client."""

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
    answers: List[Answer] = field(default_factory=list)
    requirements: Requirements = field(default_factory=Requirements)
    candidate_count: int = 0
    matches: List[Match] = field(default_factory=list)            # INTERNAL
    registry: CardRegistry = field(default_factory=CardRegistry)  # INTERNAL
    recommendations: Optional[Dict[str, Any]] = None              # CLIENT-SAFE payload
    preferences_done: bool = False
    searched: bool = False
    presented: bool = False
    agent: Optional[Dict[str, Any]] = None
    brief: Optional[str] = None
    approved: Optional[bool] = None
    notified: bool = False
    escalated: bool = False