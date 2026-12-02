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

DELAY_PROMPTS = {
    "fr": (
        "Pour quand souhaitez-vous ce rendez-vous (tout de suite, dans les 5 heures, "
        "dans la journée, ou un créneau précis) ?"
    ),
    "en": (
        "When would you like this appointment (right away, within 5 hours, today, "
        "or at a specific time)?"
    ),
    "es": (
        "¿Para cuándo desea esta cita (ahora mismo, dentro de 5 horas, durante el día "
        "o en un horario concreto)?"
    ),
    "it": (
        "Per quando desidera questo appuntamento (subito, entro 5 ore, in giornata "
        "o in una fascia oraria precisa)?"
    ),
    "pt": (
        "Para quando deseja esta consulta (imediatamente, dentro de 5 horas, durante "
        "o dia ou num horário específico)?"
    ),
}
DELAY_QUICK_REPLIES = {
    "fr": ["Tout de suite (< 1h)", "Dans les 5 heures", "Dans la journée", "Demain"],
    "en": ["Right away (< 1h)", "Within 5 hours", "Today", "Tomorrow"],
    "es": ["Ahora mismo (< 1 h)", "Dentro de 5 horas", "Durante el día", "Mañana"],
    "it": ["Subito (< 1 ora)", "Entro 5 ore", "In giornata", "Domani"],
    "pt": ["Imediatamente (< 1 h)", "Dentro de 5 horas", "Durante o dia", "Amanhã"],
}


def _message_language(message: str) -> str:
    """Devine la langue de conversation pour adapter les réponses rapides."""
    value = normalize(message)
    if any(
        term in value
        for term in ("english", "we speak", "i speak", "for my", "my child")
    ):
        return "en"
    if any(term in value for term in ("espanol", "spanish", "hablamos", "hablo")):
        return "es"
    if any(term in value for term in ("italiano", "italian", "parliamo", "parlo")):
        return "it"
    if any(term in value for term in ("portugues", "portuguese", "falamos", "falo")):
        return "pt"
    return "fr"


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

    def find_destination(self, message: str) -> tuple[str | None, str | None]:
        """Retourne la première ville reconnue dans le message courant."""
        value = normalize(message)
        for city, details in load_cities().items():
            aliases = [normalize(city), *[normalize(alias) for alias in details["aliases"]]]
            if any(alias in value for alias in aliases):
                return city, details["country"]
        return None, None

    def detect_relation(self, message: str) -> str | None:
        """Normalise une relation explicite pour la gouvernance du changement de ville."""
        value = normalize(message)
        if any(
            term in value
            for term in (
                "pour mon fils",
                "for my son",
                "for my child",
                "pour mon enfant",
                "pour ma fille",
                "pour mon bebe",
            )
        ):
            return "child"
        if any(term in value for term in ("proche", "relative", "family", "famille")):
            return "relative"
        if any(term in value for term in ("pour quelqu", "for someone", "for another person")):
            return "other"
        return None

    async def process(
        self,
        message: str,
        previous: IntakeResult | None = None,
        reset: bool = False,
        gps_verified: bool | None = None,
        gps_coords: dict[str, float] | None = None,
    ) -> tuple[IntakeResult, list[str], dict[str, Any]]:
        """Exécute garde-fou, fournisseur puis normalisation par les référentiels."""
        start = time.perf_counter()
        if reset:
            previous = None

        if previous and previous.security_blocked:
            result = previous.model_copy(
                update={
                    "status": "security_blocked",
                    "security_blocked": True,
                    "gps_verified": False,
                    "missing_fields": [],
                }
            )
            observability = self._observability(start)
            observability.update(
                {
                    "status": "security_blocked",
                    "action": None,
                    "quick_replies": [],
                    "chat_message": (
                        "Demande non validée : changement de position non vérifié. "
                        "Cliquez sur « Nouvelle demande » pour recommencer."
                    ),
                    "results_status_message": (
                        "Demande non validée : changement de position non vérifié. "
                        "Cliquez sur « Nouvelle demande » pour recommencer."
                    ),
                    "practitioners": [],
                }
            )
            log_intake_event(observability)
            return result, [], observability

        if gps_verified is False:
            result = (previous or IntakeResult()).model_copy(
                update={
                    "status": "security_blocked",
                    "security_blocked": True,
                    "gps_verified": False,
                    "gps_coords": None,
                    "pending_location": None,
                    "pending_country": None,
                    "missing_fields": [],
                }
            )
            observability = self._observability(start)
            observability.update(
                {
                    "is_emergency": True,
                    "practitioners": [],
                }
            )
            observability.update(
                {
                    "status": "security_blocked",
                    "action": None,
                    "quick_replies": [],
                    "chat_message": (
                        "Demande non validée : changement de position non vérifié. "
                        "Cliquez sur « Nouvelle demande » pour recommencer."
                    ),
                    "results_status_message": (
                        "Demande non validée : changement de position non vérifié. "
                        "Cliquez sur « Nouvelle demande » pour recommencer."
                    ),
                    "practitioners": [],
                }
            )
            log_intake_event(observability)
            return result, [], observability

        if gps_verified is True and previous and previous.pending_location:
            result = previous.model_copy(
                update={
                    "location": previous.pending_location,
                    "country": previous.pending_country,
                    "status": "active",
                    "security_blocked": False,
                    "gps_verified": True,
                    "gps_coords": gps_coords,
                    "pending_location": None,
                    "pending_country": None,
                    "missing_fields": [],
                }
            )
            observability = self._observability(start)
            observability.update(
                {
                    "status": "active",
                    "action": None,
                    "quick_replies": [],
                    "practitioners": [],
                }
            )
            log_intake_event(observability)
            return result, [], observability

        normalized_message = normalize(message)
        if previous and previous.status == "pending_context_switch":
            if (
                "oui" in normalized_message
                or "yes" in normalized_message
                or "proche" in normalized_message
            ):
                result = previous.model_copy(
                    update={
                        "location": previous.pending_location,
                        "country": previous.pending_country,
                        "patient_relation": "relative",
                        "status": "active",
                        "pending_location": None,
                        "pending_country": None,
                        "emergency": False,
                        "missing_fields": [],
                    }
                )
                observability = self._observability(start)
                observability.update(
                    {
                        "status": "context_switch_resolved",
                        "action": "extract_and_match",
                        "quick_replies": [],
                        "practitioners": [],
                    }
                )
                log_intake_event(observability)
                return result, [], observability

            if (
                "non" in normalized_message
                or "no" in normalized_message
                or "pour moi" in normalized_message
            ):
                observability = self._observability(start)
                observability.update(
                    {
                        "status": "pending_context_switch",
                        "action": "trigger_native_gps",
                        "quick_replies": [],
                        "practitioners": [],
                    }
                )
                log_intake_event(observability)
                return previous, [], observability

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
            observability.update(
                {
                    "is_emergency": True,
                    "practitioners": [],
                    "quick_replies": [],
                    "action": None,
                }
            )
            log_intake_event(observability)
            return result, emergency_numbers, observability

        destination, destination_country = self.find_destination(message)
        if destination and previous and previous.location and previous.location != destination:
            relation = previous.patient_relation or self.detect_relation(message)
            if relation in {"child", "relative", "other"}:
                result = previous.model_copy(
                    update={
                        "location": destination,
                        "country": destination_country,
                        "patient_relation": relation,
                        "status": "active",
                        "pending_location": None,
                        "pending_country": None,
                        "emergency": False,
                    }
                )
                observability = self._observability(start)
                observability.update(
                    {
                        "status": "context_switch_resolved",
                        "action": "extract_and_match",
                        "quick_replies": [],
                        "practitioners": [],
                    }
                )
                log_intake_event(observability)
                return result, [], observability

            result = previous.model_copy(
                update={
                    "status": "pending_context_switch",
                    "pending_location": destination,
                    "pending_country": destination_country,
                }
            )
            observability = self._observability(start)
            observability.update(
                {
                    "status": "pending_context_switch",
                    "action": None,
                    "quick_replies": [
                        "Oui, c'est pour un proche",
                        "Non, c'est pour moi",
                    ],
                    "chat_message": (
                        f"You already had an active search for {previous.location}. "
                        f"Is this new request in {destination} for a relative on site?"
                        if any(
                            term in normalized_message
                            for term in (" for ", " you ", " speak ", " english ")
                        )
                        else (
                            f"Vous aviez une recherche en cours pour {previous.location}. "
                            f"Cette nouvelle demande à {destination} "
                            "concerne-t-elle un proche sur place ?"
                        )
                    ),
                    "practitioners": [],
                }
            )
            log_intake_event(observability)
            return result, [], observability

        language_labels = {
            "fr": "Français",
            "en": "Anglais",
            "es": "Espagnol",
            "it": "Italien",
            "pt": "Portugais",
        }
        if previous and previous.status == "active":
            for language_code, language_label in language_labels.items():
                if (
                    normalize(language_label) in normalized_message
                    or normalized_message.strip() == normalize(language_label)
                ):
                    previous = previous.model_copy(
                        update={
                            "language": language_code,
                            "language_confirmed": True,
                        }
                    )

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
        if not result.language_confirmed and not result.language:
            missing.append("language")
        result.missing_fields = missing
        observability = self._observability(start)
        if "delay" in missing:
            message_language = _message_language(message)
            observability.update(
                {
                    "status": "delay_confirmation",
                    "action": None,
                    "quick_replies": DELAY_QUICK_REPLIES[message_language],
                    "chat_message": DELAY_PROMPTS[message_language],
                }
            )
        elif "language" in missing:
            message_language = _message_language(message)
            country_to_language = {
                "Espagne": "es",
                "Portugal": "pt",
                "Italie": "it",
                "Allemagne": "de",
                "Royaume-Uni": "en",
                "France": "fr",
                "Qatar": "ar",
            }
            local_language_code = country_to_language.get(result.country or "")
            ordered_codes: list[str] = []
            for code in (
                message_language,
                local_language_code,
                "fr",
                "en",
                "es",
                "it",
                "pt",
                "de",
            ):
                if code and code in language_labels and code not in ordered_codes:
                    ordered_codes.append(code)
            quick_replies = [language_labels[code] for code in ordered_codes]

            destination_name = result.location or "la destination"
            detected_label = language_labels[message_language]
            local_label = (
                language_labels[local_language_code]
                if local_language_code in language_labels
                else None
            )
            if local_label:
                chat_message = (
                    f"Souhaitez-vous un praticien parlant {detected_label} "
                    f"(langue de votre message), {local_label} "
                    f"(langue locale à {destination_name}), ou une autre langue ?"
                )
            else:
                chat_message = (
                    f"Souhaitez-vous un praticien parlant {detected_label} "
                    "(langue de votre message), ou préférez-vous une autre langue ?"
                )
            observability.update(
                {
                    "status": "language_confirmation",
                    "action": None,
                    "quick_replies": quick_replies,
                    "chat_message": chat_message,
                }
            )
        else:
            observability.setdefault("status", "active")
            observability.setdefault("action", None)
            observability.setdefault("quick_replies", [])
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
