"""Fournisseur déterministe reproduisant les règles du prototype Node."""

import re
import unicodedata
from pathlib import Path
from typing import Any

import yaml

from app.intake.provider import LLMProvider
from app.referentials import load_cities, load_motif_specialties
from app.schemas import IntakeResult

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"

LANGUAGE_ALIASES = {
    "fr": (
        "francais",
        "french",
        "français",
        "on parle francais",
        "on parle français",
        "je parle francais",
        "we speak francais",
        "parlant français",
    ),
    "en": ("anglais", "english", "we speak english"),
    "es": ("espagnol", "espanol", "spanish", "hablamos español"),
    "it": ("italien", "italiano", "italian"),
    "pt": ("portugais", "portuguese", "portugues"),
}

SPECIALTY_ALIASES = {
    "pediatrics": (
        "pediatre",
        "pédiatre",
        "pour mon enfant",
        "bebe",
        "bébé",
        "baby",
        "mon fils",
        "mon fils",
    ),
    "dentist": ("dentiste", "mal aux dents", "douleur dentaire", "dent"),
    "ent": ("angine", "mal a la gorge", "sore throat", "garganta"),
    "general_practice": (
        "medecin generaliste",
        "médecin généraliste",
        "mal de gorge",
        "gros mal de gorge",
        "fievre",
        "fièvre",
    ),
    "dermatology": (
        "dermato",
        "dermatologue",
        "dermatologist",
        "peau",
        "skin",
    ),
}


def normalize(text: str) -> str:
    """Uniformise accents et casse pour rendre les règles prévisibles."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(char for char in decomposed if not unicodedata.combining(char)).lower()


class MockProvider(LLMProvider):
    """Implémentation locale sans appel réseau ni texte envoyé à un fournisseur externe."""

    def __init__(self) -> None:
        with (CONFIG_DIR / "intake_terms.yaml").open("r", encoding="utf-8") as source:
            self.terms: dict[str, Any] = yaml.safe_load(source)

    async def extract(
        self,
        message: str,
        previous: IntakeResult | None = None,
    ) -> IntakeResult:
        previous = previous or IntakeResult()
        value = normalize(message)
        cities = load_cities()

        location = previous.location
        country = previous.country
        for city, details in cities.items():
            aliases = [normalize(alias) for alias in details["aliases"]]
            if any(alias in value for alias in aliases):
                location = city
                country = details["country"]
                break

        language = previous.language
        language_confirmed = previous.language_confirmed
        confidence: dict[str, float] = {}
        for label, aliases in LANGUAGE_ALIASES.items():
            if any(normalize(alias) in value for alias in aliases):
                language = label
                language_confirmed = True
                confidence["language"] = 0.9
                break

        motive = previous.motive
        for label, aliases in self.terms["motives"].items():
            if any(normalize(alias) in value for alias in aliases):
                motive = label
                confidence["motive"] = 0.85
                break

        specialty = previous.specialty
        for code, aliases in SPECIALTY_ALIASES.items():
            if any(normalize(alias) in value for alias in aliases):
                specialty = code
                confidence["specialty"] = 0.9
                break

        age = previous.age
        age_match = re.search(
            r"(?:fils|garcon|enfant|child|son).{0,20}?(\d{1,2})\s*(?:ans|years)",
            value,
        )
        if age_match:
            age = int(age_match.group(1))
            confidence["age"] = 0.9

        for_who = previous.for_who
        if re.search(r"\b(fils|garcon|enfant|mineur|child|son)\b", value):
            for_who = f"Mineur, {age} ans" if age is not None else "Enfant"
            confidence["for_who"] = 0.85
        elif re.search(r"\b(moi|je|myself)\b", value):
            for_who = "Adulte"

        patient_relation = previous.patient_relation
        if re.search(r"\b(fils|garcon|enfant|bebe|daughter|son|child)\b", value):
            patient_relation = "child"

        delay = previous.delay
        normalized_delays = {
            "1h": (
                "tout de suite",
                "right away",
                "right now",
                "ahora mismo",
                "subito",
                "imediatamente",
            ),
            "5h": ("5 heu", "5h", "5 heures"),
            "demain": ("demain", "tomorrow", "mañana", "domani", "amanhã"),
        }
        for delay_label, aliases in normalized_delays.items():
            if any(normalize(alias) in value for alias in aliases):
                delay = delay_label
                confidence["delay"] = 0.95
                break

        for label, aliases in self.terms["delays"].items():
            if delay is None and any(normalize(alias) in value for alias in aliases):
                delay = label
                confidence["delay"] = 0.9
                break

        mapping = load_motif_specialties()
        pediatric_terms = (
            "pour mon enfant",
            "pour mon fils",
            "pour ma fille",
            "mon bebe",
            "mon bébé",
            "baby",
            "fils",
            "fille",
            "enfant",
            "bébé",
            "bebe",
        )
        dermatology_requested = any(
            normalize(alias) in value
            for alias in SPECIALTY_ALIASES["dermatology"]
        )
        if dermatology_requested:
            specialty = "dermatology"
        elif any(term in value for term in pediatric_terms):
            specialty = "pediatrics"
        elif (
            previous.specialty == "pediatrics"
            and motive == "Fièvre"
            and not any(
                explicit in value
                for explicit in (
                    "mal aux dents",
                    "dermato",
                    "dermatologue",
                    "mal de gorge",
                    "angine",
                )
            )
        ):
            specialty = "pediatrics"
        elif motive in mapping:
            specialty = mapping[motive][0]

        return IntakeResult(
            location=location,
            country=country,
            language=language,
            for_who=for_who,
            age=age,
            motive=motive,
            specialty=specialty,
            delay=delay,
            emergency=False,
            confiance=confidence,
            patient_relation=patient_relation,
            language_confirmed=language_confirmed,
            preferred_language=language,
        )
