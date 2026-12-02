"""Matching pondéré, filtré et extensible automatiquement."""

import math
from pathlib import Path

import yaml

from app.schemas import CriterionDetail, IntakeResult, MatchResult, Practitioner

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"
URGENT_DELAYS = {
    "1h",
    "urgent (moins de 5 h)",
    "tout de suite",
    "tout de suite (< 1h)",
}


def _is_urgent_delay(delay: str | None) -> bool:
    return bool(delay and delay.strip().casefold() in URGENT_DELAYS)

SPECIALTY_ALIASES = {
    "pediatrics": {"pediatrics", "pediatre", "pédiatre", "ped"},
    "general_practice": {"general_practice", "médecin généraliste", "medecin generaliste"},
    "ent": {"ent", "orl"},
    "dermatology": {"dermatology", "dermatologue"},
    "cardiology": {"cardiology", "cardiologue"},
    "dentist": {"dentist", "dentiste"},
}

LANGUAGE_ALIASES = {
    "fr": {"fr", "français", "francais", "french"},
    "en": {"en", "anglais", "english"},
    "es": {"es", "espagnol", "espanol", "spanish"},
    "it": {"it", "italien", "italiano", "italian"},
    "pt": {"pt", "portugais", "portuguese", "portugues"},
}


def normalize_specialty(value: str) -> str:
    normalized = value.strip().lower()
    for code, aliases in SPECIALTY_ALIASES.items():
        if normalized in aliases:
            return code
    return normalized


def normalize_language(value: str) -> str:
    normalized = value.strip().lower()
    for code, aliases in LANGUAGE_ALIASES.items():
        if normalized in aliases:
            return code
    return normalized


def haversine_km(
    latitude_a: float,
    longitude_a: float,
    latitude_b: float,
    longitude_b: float,
) -> float:
    """Calcule la distance orthodromique en kilomètres avec la formule Haversine."""
    earth_radius_km = 6371.0
    lat_a, lat_b = math.radians(latitude_a), math.radians(latitude_b)
    delta_lat = math.radians(latitude_b - latitude_a)
    delta_lon = math.radians(longitude_b - longitude_a)
    haversine = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat_a) * math.cos(lat_b) * math.sin(delta_lon / 2) ** 2
    )
    return earth_radius_km * 2 * math.atan2(math.sqrt(haversine), math.sqrt(1 - haversine))


class MatchingEngine:
    """Classe les praticiens selon des poids et filtres chargés depuis YAML."""

    def __init__(self) -> None:
        with (CONFIG_DIR / "weights.yaml").open("r", encoding="utf-8") as source:
            self.weights: dict[str, float] = yaml.safe_load(source)
        with (CONFIG_DIR / "filters.yaml").open("r", encoding="utf-8") as source:
            self.filters: dict[str, bool] = yaml.safe_load(source)

    def rank(
        self,
        request: IntakeResult,
        practitioners: list[Practitioner],
        city_coordinates: tuple[float, float],
    ) -> tuple[list[MatchResult], bool]:
        """Filtre strictement, puis classe; signale les élargissements autorisés."""
        candidates = self._filter(request, practitioners)
        expanded = False
        if not candidates and request.language:
            no_language = self._filter(request.model_copy(update={"language": None}), practitioners)
            if no_language:
                expanded = True
                candidates = no_language

        results = [
            self._score(request, practitioner, city_coordinates)
            for practitioner in candidates
        ]
        results.sort(key=lambda item: (-item.score, item.praticien.id))
        return results, expanded

    def _filter(
        self,
        request: IntakeResult,
        practitioners: list[Practitioner],
    ) -> list[Practitioner]:
        candidates = practitioners
        if self.filters.get("require_active", True):
            candidates = [
                practitioner
                for practitioner in candidates
                if getattr(practitioner, "active", True)
            ]
        if self.filters["match_country"] and request.country:
            candidates = [
                practitioner
                for practitioner in candidates
                if practitioner.country == request.country
            ]
        if self.filters.get("match_city", True) and request.location:
            candidates = [
                practitioner
                for practitioner in candidates
                if practitioner.city == request.location
            ]
        if self.filters.get("strict_specialty", True) and request.specialty:
            requested = normalize_specialty(request.specialty)
            exact = [
                practitioner
                for practitioner in candidates
                if normalize_specialty(practitioner.specialty) == requested
            ]
            if exact:
                candidates = exact
            elif (
                requested in {"pediatrics", "general_practice"}
                and self.filters.get("allow_general_practice_fallback", True)
            ):
                candidates = [
                    practitioner
                    for practitioner in candidates
                    if normalize_specialty(practitioner.specialty) == "general_practice"
                ]
            else:
                candidates = []
        if self.filters["require_today_for_urgent"] and _is_urgent_delay(request.delay):
            candidates = [
                practitioner for practitioner in candidates if practitioner.availableToday
            ]
        if request.language:
            candidates = [
                practitioner
                for practitioner in candidates
                if normalize_language(request.language)
                in {
                    normalize_language(language)
                    for language in practitioner.languages
                }
            ]
        return candidates

    def _score(
        self,
        request: IntakeResult,
        practitioner: Practitioner,
        city_coordinates: tuple[float, float],
    ) -> MatchResult:
        details: dict[str, CriterionDetail] = {}

        requested_language = normalize_language(request.language) if request.language else ""
        declared_languages = {
            normalize_language(language)
            for language in practitioner.languages
        }
        language_match = bool(requested_language and requested_language in declared_languages)
        language_points = self.weights["language"] if language_match else 0.0
        details["language"] = CriterionDetail(
            points=language_points,
            weight=self.weights["language"],
            explanation=(
                f"Parle {request.language}"
                if language_match
                else "Langue non correspondante"
            ),
        )

        requested_specialty = normalize_specialty(request.specialty) if request.specialty else ""
        practitioner_specialty = normalize_specialty(practitioner.specialty)
        specialty_match = bool(
            requested_specialty
            and requested_specialty == practitioner_specialty
        )
        general_fallback = bool(
            requested_specialty == "pediatrics"
            and practitioner_specialty == "general_practice"
        )
        specialty_points = self.weights["specialty"] if specialty_match else 0.0
        if general_fallback:
            specialty_points = self.weights["specialty"] * 0.4
        details["specialty"] = CriterionDetail(
            points=specialty_points,
            weight=self.weights["specialty"],
            explanation=(
                (
                    "Repli généraliste explicite : médecin généraliste"
                    if general_fallback
                    else f"Spécialité correspondante : {practitioner.specialty}"
                )
                if specialty_match
                else "Spécialité non correspondante"
            ),
        )

        availability_points = 0.0
        if practitioner.availableToday:
            availability_points = self.weights["availability"]
            availability_text = "Disponible aujourd'hui"
        elif not _is_urgent_delay(request.delay):
            availability_points = self.weights["availability"] * 0.4
            availability_text = "Disponible prochainement"
        else:
            availability_text = "Disponibilité non adaptée à l'urgence"
        details["availability"] = CriterionDetail(
            points=availability_points,
            weight=self.weights["availability"],
            explanation=availability_text,
        )

        distance = haversine_km(
            city_coordinates[0],
            city_coordinates[1],
            practitioner.latitude,
            practitioner.longitude,
        )
        if distance <= 5:
            distance_points = self.weights["location"]
        elif distance <= 15:
            distance_points = self.weights["location"] * 0.5
        else:
            distance_points = 0.0
        details["location"] = CriterionDetail(
            points=distance_points,
            weight=self.weights["location"],
            explanation=f"{distance:.1f} km du lieu demandé",
        )

        experience_points = min(
            self.weights["experience"],
            practitioner.experienceYears / 2,
        )
        details["experience"] = CriterionDetail(
            points=experience_points,
            weight=self.weights["experience"],
            explanation=f"{practitioner.experienceYears} ans d'expérience",
        )

        score = round(sum(detail.points for detail in details.values()), 1)
        explanations = [
            detail.explanation
            for detail in details.values()
            if detail.points > 0
        ]
        sentence = "; ".join(explanations) + "." if explanations else "Aucun critère fort trouvé."
        return MatchResult(
            praticien=practitioner,
            score=score,
            details=details,
            explanation=sentence,
            distanceKm=round(distance, 1),
        )
