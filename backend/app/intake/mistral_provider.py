"""Client Mistral AI asynchrone avec fallback silencieux vers le parseur local."""

import json
import unicodedata
from pathlib import Path
from typing import Any

import httpx
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from app.intake.mock_provider import MockProvider
from app.practitioner_store import load_practitioners
from app.referentials import (
    load_cities,
    load_languages,
    load_motif_specialties,
    resolve_covered_location,
)
from app.schemas import IntakeResult

BACKEND_DIR = Path(__file__).resolve().parents[2]
SCHEMA_PATH = BACKEND_DIR / "schemas" / "intake.schema.json"


def normalize(text: str) -> str:
    """Normalise accents et casse pour les alias naturels Mistral."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()

SYSTEM_PROMPT = """You are a strict travel-care intake extractor, never a doctor.
Extract the request fields according to the supplied JSON schema.
Detect detected_language from the patient's current message, independently of any
previous request, preferred practitioner language, or interface language. Return
its ISO 639-1 code where available (for example fr, en, es, it, pt, de, ar).
Write clarification_question, every quick_replies item, and information_message
exclusively in the exact language of the patient's current message. Do not mix
languages. If a clarification is needed, ask one concise question, preferring delay when
missing, then destination, then practitioner language. When delay is missing, offer exactly four
concrete choices: immediately (under one hour), within five hours, today, and
tomorrow. When asking about practitioner language, offer choices only from
available_languages. Set information_message to a concise localized explanation to show when
no practitioners match, or when the requested destination is not in covered_cities.
Use null for unused clarification_question and [] for unused quick replies.
Use the previous request only to preserve facts the patient did not change.
The covered_cities in the user context are the only supported destinations. If the
requested destination is not covered, explain that clearly in information_message
in the patient's message language.
Normalize specialty to pediatrics/general_practice/ent/dermatology/cardiology/dentist.
Normalize pediatric requests (child, baby, son, daughter) to pediatrics and dental
pain to dentist. Accept typos and natural reformulations.
Never invent a practitioner, city, diagnosis, or medical advice. Set absent intake
values to null, and keep emergency boolean. Set emergency true only for explicit
emergency signals.
"""


class MistralProvider:
    """Extrait via Mistral puis retourne systématiquement une sortie locale sûre."""

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout_seconds: float,
        fallback: MockProvider | None = None,
        client: httpx.AsyncClient | None = None,
        base_url: str = "https://api.mistral.ai/v1",
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.base_url = base_url.rstrip("/")
        self.fallback = fallback or MockProvider()
        self.client = client
        self.schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))

    async def extract(
        self,
        message: str,
        previous: IntakeResult | None = None,
    ) -> IntakeResult:
        """Essaie Mistral; toute erreur réseau, quota ou JSON conduit au mock."""
        if not self.api_key:
            return await self.fallback.extract(message, previous)

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "patient_message": message,
                            "previous_request": (
                                previous.model_dump(
                                    include={
                                        "location",
                                        "country",
                                        "language",
                                        "for_who",
                                        "age",
                                        "motive",
                                        "specialty",
                                        "delay",
                                        "emergency",
                                        "missing_fields",
                                        "patient_relation",
                                        "language_confirmed",
                                        "pending_location",
                                        "pending_country",
                                        "preferred_language",
                                        "detected_language",
                                    }
                                )
                                if previous
                                else None
                            ),
                            "covered_cities": sorted(
                                {
                                    practitioner.city
                                    for practitioner in load_practitioners()
                                    if practitioner.active
                                }
                            ),
                            "available_languages": load_languages(),
                        },
                        ensure_ascii=False,
                    ),
                },
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0,
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        try:
            if self.client is None:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    response = await client.post(
                        f"{self.base_url}/chat/completions",
                        headers=headers,
                        json=payload,
                    )
            else:
                response = await self.client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                )

            if response.status_code >= 400:
                return await self.fallback.extract(message, previous)

            body = response.json()
            content = body["choices"][0]["message"]["content"]
            raw = json.loads(content)
            return self._validate_deterministically(raw, message, previous)
        except (
            httpx.HTTPError,
            httpx.TimeoutException,
            KeyError,
            json.JSONDecodeError,
            ValidationError,
            ValueError,
        ):
            # L'échec fournisseur bascule sur le mock local sans exposer
            # l'erreur technique à l'utilisateur.
            return await self.fallback.extract(message, previous)

    def _validate_deterministically(
        self,
        raw: dict[str, Any],
        message: str,
        previous: IntakeResult | None,
    ) -> IntakeResult:
        """Valide strictement JSON Schema, puis corrige les valeurs avec les référentiels locaux."""
        Draft202012Validator(self.schema).validate(raw)
        result = IntakeResult.model_validate(raw)
        detected_language = raw.get("detected_language")
        if isinstance(detected_language, str):
            detected_language = detected_language.strip().lower()
            if not detected_language.isalpha() or not 2 <= len(detected_language) <= 3:
                detected_language = None
        else:
            detected_language = None

        cities = load_cities()
        value = message.lower()
        location = result.location
        country = result.country
        for city, details in cities.items():
            aliases = [city.lower(), *[str(alias).lower() for alias in details["aliases"]]]
            if any(alias in value for alias in aliases):
                location = city
                country = details["country"]
                break
        if location:
            location, country, _ = resolve_covered_location(location, country, message)

        if location not in cities:
            candidate = str(location).strip() if location else ""
            if candidate and normalize(candidate) in normalize(message):
                country = None
            else:
                location = None
                country = None

        language = result.language
        language_aliases = {
            "fr": {
                "fr",
                "français",
                "francais",
                "french",
                "we speak francais",
                "on parle français",
                "parlant français",
            },
            "en": {"en", "anglais", "english"},
            "es": {"es", "espagnol", "espanol", "spanish"},
            "it": {"it", "italien", "italiano", "italian"},
            "pt": {"pt", "portugais", "portugues", "portuguese"},
            "de": {"de", "allemand", "deutsch", "german", "alemán", "alemao"},
            "ar": {"ar", "arabe", "arabic", "árabe", "عربي", "العربية"},
        }
        language_value = str(language).lower() if language else ""
        language = next(
            (code for code, aliases in language_aliases.items() if language_value in aliases),
            None,
        )

        specialty = result.specialty
        valid_specialties = {
            "pediatrics",
            "general_practice",
            "ent",
            "dermatology",
            "cardiology",
            "dentist",
        }
        message_normalized = normalize(message)
        dermatology_aliases = (
            "dermato",
            "dermatologue",
            "dermatologist",
            "peau",
            "skin",
        )
        if any(alias in message_normalized for alias in dermatology_aliases):
            specialty = "dermatology"
        if specialty not in valid_specialties:
            specialty = None

        motive_specialties = load_motif_specialties()
        if result.motive in motive_specialties and not specialty:
            specialty = motive_specialties[result.motive][0]
        if result.age is not None and result.age < 18:
            specialty = "pediatrics"

        delay_value = normalize(message)
        if any(
            alias in delay_value
            for alias in (
                "tout de suite",
                "right away",
                "right now",
                "ahora mismo",
                "subito",
                "imediatamente",
            )
        ):
            result.delay = "1h"
        elif any(alias in delay_value for alias in ("5 heu", "5h", "5 heures")):
            result.delay = "5h"
        elif any(
            alias in delay_value
            for alias in ("demain", "tomorrow", "mañana", "domani", "amanhã")
        ):
            result.delay = "demain"

        result.location = location
        result.country = country
        result.language = language
        result.detected_language = detected_language
        if language:
            result.language_confirmed = True
            result.preferred_language = language
        result.specialty = specialty
        result.emergency = False
        normalized_message = message.lower()
        if any(
            term in normalized_message
            for term in (
                "for my son",
                "pour mon fils",
                "pour mon enfant",
                "pour ma fille",
                "my child",
            )
        ):
            result.patient_relation = "child"
        return result
