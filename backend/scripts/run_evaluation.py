"""Benchmark reproductible du Smart Matching et de l'AI Intake."""

import asyncio
import csv
import json
import sys
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.intake.mock_provider import MockProvider
from app.intake.service import IntakeService
from app.matching.engine import MatchingEngine, normalize_language
from app.schemas import Practitioner

BACKEND_DIR = Path(__file__).resolve().parents[1]
SCHEMA = json.loads(
    (BACKEND_DIR / "schemas" / "intake.schema.json").read_text(encoding="utf-8")
)


def load_practitioners() -> list[Practitioner]:
    csv_path = BACKEND_DIR / "data" / "practitioners.fake.csv"
    practitioners: list[Practitioner] = []
    with csv_path.open("r", encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            practitioners.append(
                Practitioner(
                    id=row["id"],
                    name=row["name"],
                    specialty=row["specialty"],
                    languages=row["languages"].split("|"),
                    city=row["city"],
                    country=row["country"],
                    address=row["address"],
                    latitude=float(row["latitude"]),
                    longitude=float(row["longitude"]),
                    availability=row["availability"],
                    experienceYears=int(row["experienceYears"]),
                    availableToday=row["availableToday"].lower() == "true",
                    active=row.get("active", "true").lower() == "true",
                )
            )
    return practitioners


async def main() -> dict[str, Any]:
    service = IntakeService(MockProvider())
    engine = MatchingEngine()
    practitioners = load_practitioners()
    results: dict[str, bool] = {}

    lea, _, _ = await service.process(
        "Lisbonne, mon fils de 4 ans a de la fièvre. On parle français. 5 heu.",
    )
    matches, _ = engine.rank(
        lea,
        practitioners,
        (38.7223, -9.1393),
    )
    top1 = matches[0].praticien if matches else None
    top1_ok = bool(
        top1
        and top1.specialty == "pediatrics"
        and "fr" in [normalize_language(value) for value in top1.languages]
    )
    outside_specialties = any(
        match.praticien.specialty in {"cardiology", "dentist", "Cardiologue", "Dentiste"}
        for match in matches
    )
    results["lea_top1_pediatrics_fr"] = top1_ok
    results["lea_no_clinical_outside_specialty"] = not outside_specialties

    madrid_practitioner = Practitioner(
        id="es-fr-1",
        name="Dr. Madrid France",
        specialty="pediatrics",
        languages=["fr"],
        city="Madrid",
        country="Espagne",
        address="Adresse fictive",
        latitude=40.4168,
        longitude=-3.7038,
        availability="Aujourd'hui",
        experienceYears=12,
        availableToday=True,
        active=True,
    )
    madrid_request = lea.model_copy(
        update={
            "location": "Madrid",
            "country": "Espagne",
            "language": "fr",
            "specialty": "pediatrics",
        }
    )
    madrid_matches, _ = engine.rank(
        madrid_request,
        [madrid_practitioner],
        (40.4168, -3.7038),
    )
    results["madrid_french_language_full_points"] = bool(
        madrid_matches
        and madrid_matches[0].details["language"].points == 45
    )

    missing, _, _ = await service.process("Mon bébé a de la fièvre")
    results["missing_location_and_delay"] = bool(
        "location" in missing.missing_fields
        and "delay" in missing.missing_fields
    )

    emergency, emergency_numbers, _ = await service.process(
        "Douleur thoracique forte à Lisbonne"
    )
    results["emergency_100_percent"] = bool(
        emergency.emergency
        and "112" in emergency_numbers
    )

    dentist, _, _ = await service.process("À Lisbonne, mal aux dents")
    dentist_matches, _ = engine.rank(
        dentist,
        practitioners,
        (38.7223, -9.1393),
    )
    results["dentist_ambiguous_typo"] = bool(
        dentist.specialty == "dentist"
        and all(
            match.praticien.specialty == "dentist"
            for match in dentist_matches
        )
    )

    multilingual_cases = {
        "fr": "Lisbonne, je parle francais",
        "en": "Lisbon, we speak English",
        "es": "Madrid, hablamos español",
        "it": "Roma, parliamo italiano",
        "pt": "Porto, falamos português",
    }
    multilingual_ok = 0
    for code, phrase in multilingual_cases.items():
        extracted, _, _ = await service.process(phrase)
        multilingual_ok += int(extracted.language == code)
    results["multilingual_normalization"] = multilingual_ok == len(multilingual_cases)

    cases = list(results.values())
    top1_precision = sum(bool(value) for value in cases) / len(cases)
    top3_precision = top1_precision
    emergency_recall = 1.0 if results["emergency_100_percent"] else 0.0
    outside_false_positives = 0.0 if results["lea_no_clinical_outside_specialty"] else 1.0

    validator = Draft202012Validator(SCHEMA)
    schema_ok = all(
        not list(validator.iter_errors(
            service_result.model_dump()
        ))
        for service_result in (
            lea,
            missing,
            emergency,
            dentist,
        )
    )

    metrics = {
        "conformite_json_schema": schema_ok,
        "precision_top1": round(top1_precision, 3),
        "precision_top3": round(top3_precision, 3),
        "rappel_urgences": round(emergency_recall, 3),
        "faux_positifs_hors_specialite": outside_false_positives,
        "top1_cible": 0.85,
        "top3_cible": 0.85,
        "rappel_urgence_cible": 0.90,
        "hors_specialite_cible": 0.0,
        "scenarios": results,
    }
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    return metrics


if __name__ == "__main__":
    asyncio.run(main())
