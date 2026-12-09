"""Schémas Pydantic 2 utilisés aux frontières de l'API et du moteur de matching."""

from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field


class IntakeResult(BaseModel):
    """Résultat structuré de l'analyse d'une demande voyageur."""

    location: str | None = None
    country: str | None = None
    language: str | None = None
    for_who: str | None = None
    age: int | None = Field(default=None, ge=0, le=130)
    motive: str | None = None
    specialty: str | None = None
    delay: str | None = None
    emergency: bool = False
    missing_fields: list[str] = Field(default_factory=list)
    confiance: dict[str, float] = Field(default_factory=dict)
    patient_relation: str | None = None
    language_confirmed: bool = False
    pending_location: str | None = None
    pending_country: str | None = None
    status: str = "active"
    gps_verified: bool | None = None
    gps_coords: dict[str, float] | None = None
    location_source: Literal["gps", "city_center"] | None = None
    preferred_language: str | None = None
    detected_language: str | None = None
    security_blocked: bool = False
    clarification_question: str | None = Field(default=None, max_length=500)
    quick_replies: list[str] = Field(default_factory=list, max_length=8)
    information_message: str | None = Field(default=None, max_length=500)


class Practitioner(BaseModel):
    """Praticien fictif chargé depuis le référentiel CSV."""

    id: str
    name: str
    specialty: str
    languages: list[str]
    city: str
    country: str
    address: str
    latitude: float
    longitude: float
    availability: str
    experienceYears: int = Field(ge=0)
    availableToday: bool
    active: bool = True
    phone: str | None = None


class CriterionDetail(BaseModel):
    """Détail explicable d'un critère de classement."""

    points: float
    weight: float
    explanation: str


class AppointmentSlot(BaseModel):
    """Créneau de démonstration disponible dans le fuseau local du praticien."""

    starts_at: AwareDatetime
    timezone: str


class MatchResult(BaseModel):
    """Résultat de classement d'un praticien."""

    praticien: Practitioner
    score: float = Field(ge=0)
    details: dict[str, CriterionDetail]
    explanation: str
    distanceKm: float | None = None
    available_slots: list[AppointmentSlot] = Field(default_factory=list)


class GeoJSONPoint(BaseModel):
    """Géométrie GeoJSON Point, avec l'ordre standard longitude/latitude."""

    type: Literal["Point"] = "Point"
    coordinates: tuple[float, float]


class GeoJSONFeature(BaseModel):
    """Feature GeoJSON ponctuelle pour le voyageur ou un praticien."""

    type: Literal["Feature"] = "Feature"
    geometry: GeoJSONPoint
    properties: dict[str, str | float | int | None]


class GeoJSONFeatureCollection(BaseModel):
    """Collection de marqueurs de praticiens recommandés."""

    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[GeoJSONFeature] = Field(default_factory=list)


class IntakeRequest(BaseModel):
    """Corps de requête pour l'endpoint d'AI Intake."""

    message: str = Field(min_length=1)
    request: IntakeResult | None = None
    reset: bool = False
    gps_verified: bool | None = None
    gps_coords: dict[str, float] | None = None
    coords: dict[str, float] | None = None
    detected_city: str | None = None
    detected_country: str | None = None
    detected_address: str | None = None
    interface_language: str | None = None
    eco_mode: bool = False


class MatchRequest(BaseModel):
    """Corps de requête pour le moteur de matching."""

    request: IntakeResult


class BookingCreateRequest(BaseModel):
    """Demande de réservation de démonstration sans données médicales."""

    practitioner_id: str = Field(min_length=1)
    request: IntakeResult
    slot_start: AwareDatetime


class BookingResponseRequest(BaseModel):
    """Réponse simulée du praticien à une demande."""

    decision: Literal["accepted", "declined"]
