"""Service applicatif de garde-fou, extraction et normalisation."""

import time
import unicodedata
from pathlib import Path
from typing import Any

import yaml

from app.intake.provider import LLMProvider
from app.observability import log_intake_event
from app.referentials import load_cities, load_languages, load_specialties
from app.schemas import IntakeResult

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"


def normalize(text: str) -> str:
    """Retire accents et normalise la casse pour les comparaisons configurées."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()


class IntakeService:
    """Orchestre les garde-fous avant toute opération de matching."""

    def __init__(self, provider: LLMProvider) -> None:
        self.provider = provider
        with (CONFIG_DIR / "emergency_signals.yaml").open("r", encoding="utf-8") as source:
            self.emergency_signals: dict[str, list[str]] = yaml.safe_load(source)
        self.calls = 0

    def detect_emergency(self, message: str) -> bool:
        """Détecte uniquement des signaux explicites listés dans la configuration."""
        value = normalize(message)
        return any(
            normalize(signal) in value
            for signals in self.emergency_signals.values()
            for signal in signals
        )

    async def process(
        self,
        message: str,
        previous: IntakeResult | None = None,
        reset: bool = False,
    ) -> tuple[IntakeResult, list[str], dict[str, Any]]:
        """Exécute garde-fou, fournisseur puis normalisation par les référentiels."""
        start = time.perf_counter()
        if reset:
            previous = None

        emergency = self.detect_emergency(message)
        if emergency:
            base = previous or IntakeResult()
            cities = load_cities()
            city = base.location
            country = base.country
            if not city:
                value = normalize(message)
                for candidate, details in cities.items():
                    if any(normalize(alias) in value for alias in details["aliases"]):
                        city = candidate
                        country = details["country"]
                        break
            if city:
                country = cities.get(city, {}).get("country", country)
            emergency_numbers = cities.get(city, {}).get("emergency_numbers", []) if city else []
            if not emergency_numbers and country:
                emergency_numbers = next(
                    (
                        details["emergency_numbers"]
                        for details in cities.values()
                        if details["country"] == country
                    ),
                    [],
                )
            result = base.model_copy(
                update={
                    "emergency": True,
                    "missing_fields": [],
                }
            )
            observability = self._observability(start)
            log_intake_event(observability)
            return result, emergency_numbers, observability

        self.calls += 1
        result = await self.provider.extract(message, previous)

        if result.language not in load_languages():
            result.language = None
        if result.specialty not in load_specialties():
            result.specialty = None

        missing: list[str] = []
        if not result.location:
            missing.append("location")
        if not result.delay:
            missing.append("delay")
        result.missing_fields = missing
        observability = self._observability(start)
        log_intake_event(observability)
        return result, [], observability

    def _observability(self, start: float) -> dict[str, Any]:
        """Retourne des métadonnées techniques sans aucun texte utilisateur brut."""
        return {
            "provider": type(self.provider).__name__,
            "model": (
                "deterministic-mock"
                if type(self.provider).__name__ == "MockProvider"
                else "unknown"
            ),
            "duration_ms": round((time.perf_counter() - start) * 1000, 3),
            "prompt_version": "intake-v1",
            "call_count": self.calls,
        }
