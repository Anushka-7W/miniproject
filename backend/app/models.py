from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any

REQUIRED_FIELDS = ["location", "bedrooms", "budget_max"]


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


@dataclass
class Requirements:
    location: Optional[str] = None
    bedrooms: Optional[int] = None
    budget_min: Optional[int] = None
    budget_max: Optional[int] = None      # monthly rent in INR
    bathrooms_min: Optional[int] = None
    pet_friendly: Optional[bool] = None
    furnished: Optional[str] = None       # Furnished / Semi-Furnished / Unfurnished
    max_deposit: Optional[int] = None

    def update(self, data: Dict[str, Any]) -> None:
        for key, value in data.items():
            if value is not None and hasattr(self, key):
                setattr(self, key, value)

    def missing(self) -> List[str]:
        return [f for f in REQUIRED_FIELDS if getattr(self, f) is None]

    def to_dict(self) -> Dict[str, Any]:
        return {k: v for k, v in asdict(self).items() if v is not None}

    def summary(self) -> str:
        parts = []
        if self.bedrooms is not None:
            parts.append(f"{self.bedrooms} BHK")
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
        return ", ".join(parts) if parts else "(nothing captured yet)"


@dataclass
class Match:
    property: Property
    score: float
    reasons: List[str] = field(default_factory=list)
    tradeoffs: List[str] = field(default_factory=list)


@dataclass
class Customer:
    name: str
    phone: str


@dataclass
class LeadState:
    customer: Customer
    requirements: Requirements = field(default_factory=Requirements)
    matches: List[Match] = field(default_factory=list)
    searched: bool = False
    agent: Optional[Dict[str, Any]] = None
    brief: Optional[str] = None
    approved: Optional[bool] = None
    notified: bool = False
    questions_asked: int = 0
    escalated: bool = False
    trace: List[str] = field(default_factory=list)