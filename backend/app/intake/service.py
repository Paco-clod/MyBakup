"""Service applicatif de garde-fou, extraction et normalisation."""

import re
import time
import unicodedata
from functools import lru_cache
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
from typing import Any

import yaml

from app.intake.mock_provider import MOCK_TRANSLATIONS
from app.intake.provider import LLMProvider
from app.observability import log_intake_event
from app.practitioner_store import load_practitioners
from app.referentials import (
    load_cities,
    load_languages,
    load_specialties,
    resolve_covered_location,
)
from app.schemas import IntakeResult

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"

DELAY_PROMPTS = {
    language: copy["delay_question"]
    for language, copy in MOCK_TRANSLATIONS.items()
}
DELAY_QUICK_REPLIES = {
    language: copy["delay_replies"]
    for language, copy in MOCK_TRANSLATIONS.items()
}

LANGUAGE_NAMES = {
    "fr": {
        "fr": "Français",
        "en": "Anglais",
        "es": "Espagnol",
        "it": "Italien",
        "pt": "Portugais",
        "de": "Allemand",
        "ar": "Arabe",
    },
    "en": {
        "fr": "French",
        "en": "English",
        "es": "Spanish",
        "it": "Italian",
        "pt": "Portuguese",
        "de": "German",
        "ar": "Arabic",
    },
    "es": {
        "fr": "francés",
        "en": "inglés",
        "es": "español",
        "it": "italiano",
        "pt": "portugués",
        "de": "alemán",
        "ar": "árabe",
    },
    "it": {
        "fr": "francese",
        "en": "inglese",
        "es": "spagnolo",
        "it": "italiano",
        "pt": "portoghese",
        "de": "tedesco",
        "ar": "arabo",
    },
    "pt": {
        "fr": "francês",
        "en": "inglês",
        "es": "espanhol",
        "it": "italiano",
        "pt": "português",
        "de": "alemão",
        "ar": "árabe",
    },
    "de": {
        "fr": "Französisch",
        "en": "Englisch",
        "es": "Spanisch",
        "it": "Italienisch",
        "pt": "Portugiesisch",
        "de": "Deutsch",
        "ar": "Arabisch",
    },
    "ar": {
        "fr": "الفرنسية",
        "en": "الإنجليزية",
        "es": "الإسبانية",
        "it": "الإيطالية",
        "pt": "البرتغالية",
        "de": "الألمانية",
        "ar": "العربية",
    },
}

LANGUAGE_QUICK_REPLIES = {
    "fr": [
        "Français",
        "Anglais",
        "Espagnol",
        "Italien",
        "Portugais",
        "Allemand",
        "Arabe",
    ],
    "en": ["French", "English", "Spanish", "Italian", "Portuguese", "German", "Arabic"],
    "es": ["Francés", "Inglés", "Español", "Italiano", "Portugués", "Alemán", "Árabe"],
    "it": ["Francese", "Inglese", "Spagnolo", "Italiano", "Portoghese", "Tedesco", "Arabo"],
    "pt": ["Francês", "Inglês", "Espanhol", "Italiano", "Português", "Alemão", "Árabe"],
    "de": [
        "Französisch",
        "Englisch",
        "Spanisch",
        "Italienisch",
        "Portugiesisch",
        "Deutsch",
        "Arabisch",
    ],
    "ar": [
        "الفرنسية",
        "الإنجليزية",
        "الإسبانية",
        "الإيطالية",
        "البرتغالية",
        "الألمانية",
        "العربية",
    ],
}

LOCATION_QUESTIONS = {
    "fr": "Où vous trouvez-vous actuellement ?",
    "en": "Where are you currently located?",
    "es": "¿Dónde se encuentra actualmente?",
    "it": "Dove si trova attualmente?",
    "pt": "Onde se encontra atualmente?",
    "de": "Wo befinden Sie sich gerade?",
    "ar": "أين توجد حاليًا؟",
}

LOCATION_QUICK_REPLIES = {
    "fr": ["📍 Détecter ma position", "✍️ Saisir ma ville"],
    "en": ["📍 Detect my location", "✍️ Enter my city"],
    "es": ["📍 Detectar mi ubicación", "✍️ Escribir mi ciudad"],
    "it": ["📍 Rileva la mia posizione", "✍️ Inserisci la città"],
    "pt": ["📍 Detetar a minha localização", "✍️ Introduzir a cidade"],
    "de": ["📍 Meinen Standort ermitteln", "✍️ Stadt eingeben"],
    "ar": ["📍 تحديد موقعي", "✍️ إدخال مدينتي"],
}

LANGUAGE_NAMES_LOCALIZED = {
    "fr": {
        "fr": "français", "en": "anglais", "es": "espagnol", "it": "italien",
        "pt": "portugais", "de": "allemand", "ar": "arabe",
    },
    "en": {
        "fr": "French", "en": "English", "es": "Spanish", "it": "Italian",
        "pt": "Portuguese", "de": "German", "ar": "Arabic",
    },
    "es": {
        "fr": "francés", "en": "inglés", "es": "español", "it": "italiano",
        "pt": "portugués", "de": "alemán", "ar": "árabe",
    },
    "it": {
        "fr": "francese", "en": "inglese", "es": "spagnolo", "it": "italiano",
        "pt": "portoghese", "de": "tedesco", "ar": "arabo",
    },
    "pt": {
        "fr": "francês", "en": "inglês", "es": "espanhol", "it": "italiano",
        "pt": "português", "de": "alemão", "ar": "árabe",
    },
    "de": {
        "fr": "Französisch", "en": "Englisch", "es": "Spanisch", "it": "Italienisch",
        "pt": "Portugiesisch", "de": "Deutsch", "ar": "Arabisch",
    },
    "ar": {
        "fr": "الفرنسية", "en": "الإنجليزية", "es": "الإسبانية", "it": "الإيطالية",
        "pt": "البرتغالية", "de": "الألمانية", "ar": "العربية",
    },
}

LOCATION_ACKNOWLEDGEMENTS = {
    "fr": "C'est noté pour {language}. Où vous trouvez-vous actuellement ?",
    "en": "Noted: {language}. Where are you currently located?",
    "es": "Anotado: {language}. ¿Dónde se encuentra actualmente?",
    "it": "Ho annotato {language}. Dove si trova attualmente?",
    "pt": "Anotado: {language}. Onde se encontra atualmente?",
    "de": "{language} ist notiert. Wo befinden Sie sich gerade?",
    "ar": "تم تسجيل {language}. أين توجد حاليًا؟",
}

LANGUAGE_QUESTIONS = {
    "fr": "Souhaitez-vous confirmer la langue du praticien ?",
    "en": "Would you like to confirm the practitioner's language?",
    "es": "¿Desea confirmar el idioma del profesional?",
    "it": "Desidera confermare la lingua del professionista?",
    "pt": "Deseja confirmar o idioma do profissional?",
    "de": "Möchten Sie die Sprache des Behandlers bestätigen?",
    "ar": "هل ترغب في تأكيد لغة مقدم الرعاية؟",
}

LANGUAGE_PROMPTS = {
    "fr": (
        "Souhaitez-vous un praticien parlant {detected} (langue de votre message)"
        "{local}, ou une autre langue ?"
    ),
    "en": (
        "Would you like a practitioner who speaks {detected} "
        "(the language of your message){local}, or another language?"
    ),
    "es": (
        "¿Desea un profesional que hable {detected} (el idioma de su mensaje)"
        "{local}, u otro idioma?"
    ),
    "it": (
        "Desidera un professionista che parli {detected} (la lingua del suo "
        "messaggio){local}, o un'altra lingua?"
    ),
    "pt": (
        "Deseja um profissional que fale {detected} (o idioma da sua mensagem)"
        "{local}, ou outro idioma?"
    ),
    "de": (
        "Möchten Sie eine Fachkraft, die {detected} spricht (die Sprache Ihrer "
        "Nachricht){local}, oder eine andere Sprache?"
    ),
    "ar": "هل ترغب في مقدم رعاية يتحدث {detected} (لغة رسالتك){local}، أم لغة أخرى؟",
}
LOCAL_LANGUAGE_LABELS = {
    "fr": "langue locale à {city}",
    "en": "local language in {city}",
    "es": "idioma local en {city}",
    "it": "lingua locale a {city}",
    "pt": "idioma local em {city}",
    "de": "lokale Sprache in {city}",
    "ar": "اللغة المحلية في {city}",
}

UNSUPPORTED_DESTINATION_MESSAGES = {
    language: copy["unsupported_destination"]
    for language, copy in MOCK_TRANSLATIONS.items()
}

CONTEXT_SWITCH_PROMPTS = {
    "fr": (
        "Vous aviez une recherche en cours pour {current}. Cette nouvelle demande à "
        "{destination} concerne-t-elle un proche sur place ?"
    ),
    "en": (
        "You already had an active search for {current}. Is this new request in "
        "{destination} for a relative on site?"
    ),
    "es": (
        "Ya tenía una búsqueda activa en {current}. ¿Esta nueva solicitud en "
        "{destination} es para un familiar que está allí?"
    ),
    "it": (
        "Aveva già una ricerca attiva per {current}. Questa nuova richiesta a "
        "{destination} riguarda un familiare sul posto?"
    ),
    "pt": (
        "Já tinha uma pesquisa ativa para {current}. Este novo pedido em "
        "{destination} é para um familiar que está no local?"
    ),
    "de": (
        "Sie hatten bereits eine aktive Suche für {current}. Betrifft diese neue "
        "Anfrage in {destination} einen Angehörigen vor Ort?"
    ),
    "ar": (
        "لديك بالفعل عملية بحث نشطة في {current}. هل هذا الطلب الجديد في {destination} "
        "يخص أحد أقاربك هناك؟"
    ),
}
CONTEXT_SWITCH_REPLIES = {
    "fr": ["Oui, c'est pour un proche", "Non, c'est pour moi"],
    "en": ["Yes, it's for a relative", "No, it's for me"],
    "es": ["Sí, es para un familiar", "No, es para mí"],
    "it": ["Sì, è per un familiare", "No, è per me"],
    "pt": ["Sim, é para um familiar", "Não, é para mim"],
    "de": ["Ja, es ist für einen Angehörigen", "Nein, es ist für mich"],
    "ar": ["نعم، إنه لأحد الأقارب", "لا، إنه لي"],
}
GPS_BLOCKED_MESSAGES = {
    language: copy["gps_blocked"] for language, copy in MOCK_TRANSLATIONS.items()
}

LANGUAGE_ALIASES = {
    "fr": ("français", "francais", "french"),
    "en": (
        "anglais",
        "anglaise",
        "english",
        "inglés",
        "inglese",
        "inglês",
        "englisch",
    ),
    "es": ("espagnol", "español", "espanol", "spanish", "spanisch"),
    "it": ("italien", "italiano", "italian", "italienisch"),
    "pt": (
        "portugais",
        "português",
        "portugues",
        "portuguese",
        "portugiesisch",
    ),
    "de": ("allemand", "deutsch", "german", "alemán", "alemao"),
    "ar": ("arabe", "arabic", "árabe", "عربي", "العربية"),
}

LANGUAGE_MARKERS = {
    "fr": {
        "je",
        "suis",
        "cherche",
        "besoin",
        "médecin",
        "pour",
        "mon",
        "ma",
        "parle",
        "aujourd'hui",
        "ville",
        "voudrais",
        "créneau",
        "enfant",
        "fièvre",
    },
    "en": {
        "i",
        "am",
        "the",
        "and",
        "is",
        "in",
        "now",
        "want",
        "need",
        "see",
        "today",
        "nurse",
        "doctor",
        "my",
        "with",
        "for",
        "speak",
        "looking",
        "appointment",
        "city",
    },
    "es": {
        "estoy",
        "busco",
        "necesito",
        "quiero",
        "médico",
        "hoy",
        "mi",
        "para",
        "una",
        "con",
        "ciudad",
        "hablo",
        "cita",
    },
    "it": {
        "sono",
        "cerco",
        "medico",
        "oggi",
        "voglio",
        "ho",
        "bisogno",
        "mio",
        "mia",
        "per",
        "con",
        "città",
        "appuntamento",
    },
    "pt": {
        "estou",
        "procuro",
        "preciso",
        "médico",
        "hoje",
        "quero",
        "meu",
        "minha",
        "para",
        "com",
        "cidade",
        "consulta",
    },
    "de": {
        "ich",
        "bin",
        "suche",
        "brauche",
        "arzt",
        "ärztin",
        "heute",
        "möchte",
        "mein",
        "meine",
        "für",
        "mit",
        "stadt",
        "termin",
    },
}


@lru_cache(maxsize=1)
def _covered_cities() -> frozenset[str]:
    return frozenset(
        normalize(practitioner.city) for practitioner in load_practitioners() if practitioner.active
    )


def detect_message_language(message: str) -> str | None:
    """Détecte la langue du texte utilisateur sans dépendre de l'interface."""
    if any("\u0600" <= char <= "\u06ff" for char in message):
        return "ar"
    value = normalize(message)
    for language, aliases in LANGUAGE_ALIASES.items():
        if value.strip() in {normalize(alias) for alias in aliases}:
            return language
    words = set(value.split())
    scores = {
        language: len(words & {normalize(marker) for marker in markers})
        for language, markers in LANGUAGE_MARKERS.items()
    }
    best_language = max(scores, key=scores.get)
    if scores[best_language]:
        return best_language
    for language, aliases in LANGUAGE_ALIASES.items():
        if any(normalize(alias) in value for alias in aliases):
            return language
    return None


def _selected_language(message: str) -> str | None:
    value = normalize(message)
    for language, aliases in LANGUAGE_ALIASES.items():
        if any(normalize(alias) in value for alias in aliases):
            return language
    return None


def _is_covered_destination(city: str) -> bool:
    return normalize(city) in _covered_cities()


def _gps_matches_destination(
    city: str,
    coordinates: dict[str, float] | None,
) -> bool:
    """Reject missing, invalid, or distant coordinates for the claimed destination."""
    destination = next(
        (
            details
            for name, details in load_cities().items()
            if normalize(name) == normalize(city)
        ),
        None,
    )
    if destination is None or coordinates is None:
        return False
    latitude = coordinates.get("lat")
    longitude = coordinates.get("lon")
    if (
        latitude is None
        or longitude is None
        or not -90 <= latitude <= 90
        or not -180 <= longitude <= 180
    ):
        return False

    earth_radius_km = 6371
    delta_lat = radians(destination["latitude"] - latitude)
    delta_lon = radians(destination["longitude"] - longitude)
    haversine = (
        sin(delta_lat / 2) ** 2
        + cos(radians(latitude))
        * cos(radians(destination["latitude"]))
        * sin(delta_lon / 2) ** 2
    )
    distance_km = 2 * earth_radius_km * asin(sqrt(min(1.0, haversine)))
    return distance_km <= 250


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
        for suburb in ("Pontoise", "Cergy"):
            if normalize(suburb) in value:
                return "Paris", load_cities()["Paris"]["country"]
        unknown_city = re.search(
            r"\b(?:in|at|to|à|a|en|em|bei|nach)\s+"
            r"([A-ZÀ-ÖØ-Þ][\wÀ-ÿ'’-]*(?:\s+[A-ZÀ-ÖØ-Þ][\wÀ-ÿ'’-]*)?)",
            message,
        )
        if unknown_city:
            city_name = unknown_city.group(1)
            language_terms = {
                normalize(alias) for aliases in LANGUAGE_ALIASES.values() for alias in aliases
            }
            if normalize(city_name) not in language_terms:
                city_name, country, _ = resolve_covered_location(
                    city_name,
                    context=message,
                )
                return city_name, country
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
        detected_city: str | None = None,
        detected_country: str | None = None,
        detected_address: str | None = None,
        interface_language: str | None = None,
    ) -> tuple[IntakeResult, list[str], dict[str, Any]]:
        """Exécute garde-fou, fournisseur puis normalisation par les référentiels."""
        start = time.perf_counter()
        if reset:
            previous = None
        if interface_language in LANGUAGE_NAMES:
            detected_language = interface_language
        elif previous and previous.detected_language in LANGUAGE_NAMES:
            detected_language = previous.detected_language
        else:
            detected_language = detect_message_language(message) or "fr"
        if previous:
            previous = previous.model_copy(update={"detected_language": detected_language})
        gps_blocked_message = GPS_BLOCKED_MESSAGES.get(
            detected_language,
            GPS_BLOCKED_MESSAGES["en"],
        )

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
                    "chat_message": gps_blocked_message,
                    "results_status_message": gps_blocked_message,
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
                    "chat_message": gps_blocked_message,
                    "results_status_message": gps_blocked_message,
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
                    "location_source": "gps",
                    "pending_location": None,
                    "pending_country": None,
                    "missing_fields": [],
                }
            )
            if not _gps_matches_destination(result.location or "", gps_coords):
                result = result.model_copy(
                    update={
                        "status": "security_blocked",
                        "security_blocked": True,
                        "gps_verified": False,
                        "gps_coords": None,
                        "location_source": None,
                    }
                )
                observability = self._observability(start)
                observability.update(
                    {
                        "status": "security_blocked",
                        "action": None,
                        "quick_replies": [],
                        "chat_message": gps_blocked_message,
                        "results_status_message": gps_blocked_message,
                        "practitioners": [],
                    }
                )
                log_intake_event(observability)
                return result, [], observability
            if not _is_covered_destination(result.location or ""):
                return self._unsupported_destination_response(
                    start,
                    result,
                    result.location or "",
                    result.country,
                    detected_language,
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
            if re.search(r"\b(oui|yes|si|sim|ja|نعم)\b", normalized_message) or any(
                term in normalized_message
                for term in ("proche", "relative", "familiar", "familiare", "angehorigen")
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
                if not _is_covered_destination(result.location or ""):
                    return self._unsupported_destination_response(
                        start,
                        result,
                        result.location or "",
                        result.country,
                        detected_language,
                    )
                log_intake_event(observability)
                return result, [], observability

            if re.match(r"^(non|no|nao|nein|لا)\b", normalized_message) or any(
                term in normalized_message
                for term in ("pour moi", "for me", "para mi", "per me", "para mim")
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
                    "location": city or base.location,
                    "country": country or base.country,
                    "missing_fields": [],
                    "detected_language": detected_language,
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
        service_area = None
        if detected_city:
            destination, destination_country, service_area = resolve_covered_location(
                detected_city,
                detected_country,
                detected_address or message,
            )
        elif destination and normalize(destination) == "paris":
            suburb = next(
                (name for name in ("Pontoise", "Cergy") if normalize(name) in normalize(message)),
                None,
            )
            if suburb:
                service_area = f"{suburb} / Paris"
            else:
                mentioned_city = re.search(
                    r"\b(?:in|at|to|à|a|en|em|bei|nach)\s+"
                    r"([A-ZÀ-ÖØ-Þ][\wÀ-ÿ'’-]*(?:\s+[A-ZÀ-ÖØ-Þ][\wÀ-ÿ'’-]*)?)",
                    message,
                )
                if mentioned_city:
                    _, _, service_area = resolve_covered_location(
                        mentioned_city.group(1),
                        context=message,
                    )

        if (
            destination
            and previous
            and previous.location
            and previous.location != destination
        ):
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
                if not _is_covered_destination(destination):
                    return self._unsupported_destination_response(
                        start,
                        result,
                        destination,
                        destination_country,
                        detected_language,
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
                    "quick_replies": CONTEXT_SWITCH_REPLIES[detected_language],
                    "chat_message": CONTEXT_SWITCH_PROMPTS[detected_language].format(
                        current=previous.location,
                        destination=destination,
                    ),
                    "practitioners": [],
                }
            )
            log_intake_event(observability)
            return result, [], observability

        selected_language = _selected_language(message)
        if previous and selected_language:
            previous = previous.model_copy(
                update={
                    "language": selected_language,
                    "preferred_language": selected_language,
                    "language_confirmed": True,
                    "detected_language": detected_language,
                }
            )

        self.calls += 1
        result = await self.provider.extract(message, previous)
        message_language = (
            detected_language if detected_language in LANGUAGE_NAMES else "en"
        )
        result.detected_language = detected_language
        if detected_city:
            result.location = destination
            result.country = destination_country
            if gps_coords:
                result = result.model_copy(
                    update={
                        "gps_coords": gps_coords,
                        "location_source": "gps",
                    }
                )
        if destination and not result.location:
            result.location = destination
            result.country = destination_country
        if destination and result.location_source is None:
            result = result.model_copy(
                update={
                    "location_source": "city_center",
                    "gps_coords": None,
                }
            )
        elif (
            previous
            and result.location != previous.location
            and not gps_coords
        ):
            result = result.model_copy(
                update={
                    "location_source": "city_center",
                    "gps_coords": None,
                    "gps_verified": None,
                }
            )
        if previous and selected_language:
            result = result.model_copy(
                update={
                    "language": selected_language,
                    "preferred_language": selected_language,
                    "language_confirmed": True,
                }
            )

        destination = destination or result.location
        if destination and not _is_covered_destination(destination):
            return self._unsupported_destination_response(
                start,
                result,
                destination,
                destination_country or result.country,
                detected_language,
            )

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
        if service_area:
            observability["service_area"] = service_area
        if "location" in missing:
            chat_message = LOCATION_QUESTIONS[message_language]
            if previous and selected_language:
                localized_name = LANGUAGE_NAMES_LOCALIZED[message_language][
                    selected_language
                ]
                chat_message = LOCATION_ACKNOWLEDGEMENTS[message_language].format(
                    language=localized_name,
                )
            result.clarification_question = chat_message
            quick_replies = LOCATION_QUICK_REPLIES[message_language]
            observability.update(
                {
                    "status": "location_confirmation",
                    "action": None,
                    "quick_replies": quick_replies,
                    "quick_reply_actions": ["detect_location", "enter_location"],
                    "chat_message": chat_message,
                }
            )
        elif "delay" in missing:
            quick_replies = (
                result.quick_replies
                if len(result.quick_replies) == 4
                else DELAY_QUICK_REPLIES[message_language]
            )
            chat_message = (
                result.clarification_question
                or DELAY_PROMPTS[message_language]
            )
            result.quick_replies = quick_replies
            result.clarification_question = chat_message
            observability.update(
                {
                    "status": "delay_confirmation",
                    "action": None,
                    "quick_replies": quick_replies,
                    "chat_message": chat_message,
                }
            )
        elif "language" in missing and "location" not in missing:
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
                if code and code in LANGUAGE_NAMES[message_language] and code not in ordered_codes:
                    ordered_codes.append(code)
            quick_replies = [LANGUAGE_NAMES[message_language][code] for code in ordered_codes]
            if result.quick_replies:
                quick_replies = result.quick_replies
            result.quick_replies = quick_replies

            destination_name = result.location or "la destination"
            detected_label = LANGUAGE_NAMES[message_language][message_language]
            local_clause = ""
            if local_language_code:
                local_name = LANGUAGE_NAMES[message_language][local_language_code]
                local_description = LOCAL_LANGUAGE_LABELS[message_language].format(
                    city=destination_name
                )
                local_clause = f", {local_name} ({local_description})"
            chat_message = LANGUAGE_PROMPTS[message_language].format(
                detected=detected_label,
                local=local_clause,
            )
            observability.update(
                {
                    "status": "language_confirmation",
                    "action": None,
                    "quick_replies": quick_replies,
                    "chat_message": (
                        result.clarification_question or chat_message
                    ),
                }
            )
            result.clarification_question = (
                result.clarification_question or chat_message
            )
        else:
            observability.setdefault("status", "active")
            observability.setdefault("action", None)
            observability.setdefault("quick_replies", [])
        log_intake_event(observability)
        return result, [], observability

    def _unsupported_destination_response(
        self,
        start: float,
        result: IntakeResult,
        destination: str,
        country: str | None,
        detected_language: str,
    ) -> tuple[IntakeResult, list[str], dict[str, Any]]:
        language = detected_language if detected_language in LANGUAGE_NAMES else "en"
        result = result.model_copy(
            update={
                "location": destination,
                "country": country or result.country,
                "status": "destination_unavailable",
                "missing_fields": [],
                "detected_language": detected_language,
            }
        )
        chat_message = result.information_message or (
            UNSUPPORTED_DESTINATION_MESSAGES[language].format(city=destination)
        )
        result.information_message = chat_message
        observability = self._observability(start)
        observability.update(
            {
                "status": "destination_unavailable",
                "action": None,
                "quick_replies": [],
                "chat_message": chat_message,
                "practitioners": [],
            }
        )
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
