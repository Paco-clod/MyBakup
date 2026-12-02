"""Client Mistral AI asynchrone avec fallback silencieux vers le parseur local."""

import json
import unicodedata
from pathlib import Path
from typing import Any

import httpx
from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from app.intake.mock_provider import MockProvider
from app.referentials import load_cities, load_motif_specialties
from app.schemas import IntakeResult

BACKEND_DIR = Path(__file__).resolve().parents[2]
SCHEMA_PATH = BACKEND_DIR / "schemas" / "intake.schema.json"


def normalize(text: str) -> str:
    """Normalise accents et casse pour les alias naturels Mistral."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()

SYSTEM_PROMPT = """Tu es un extracteur strict de demande voyageur, jamais un médecin.
Extrais uniquement les champs conformes au JSON Schema fourni.
Supporte le français, anglais, espagnol, italien, portugais et l'arabe/franglais.
Normalise language en fr/en/es/it/pt/de.
Normalise specialty en pediatrics/general_practice/ent/dermatology/cardiology/dentist.
Normalise les demandes pédiatriques (« pour mon enfant », « bébé »,
« fils », « fille ») en pediatrics.
Normalise les douleurs dentaires en dentist.
Accepte les fautes de frappe, reformulations et abréviations.
Ne jamais inventer de praticien, de ville, de diagnostic ou d'avis médical.
Si une information est absente, mets la valeur à null. La sortie doit être un objet JSON.
Les signaux d'urgence doivent rester booléens.
Le champ emergency ne doit être vrai que pour des signaux explicites.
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
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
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
                {"role": "user", "content": message},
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
                        "https://api.mistral.ai/v1/chat/completions",
                        headers=headers,
                        json=payload,
                    )
            else:
                response = await self.client.post(
                    "https://api.mistral.ai/v1/chat/completions",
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

        if location not in cities:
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
