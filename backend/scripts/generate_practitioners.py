"""Génère un jeu fictif reproductible de praticiens à partir d'une graine fixe."""

import csv
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.referentials import load_cities  # noqa: E402


def main() -> None:
    random.seed(42)
    backend_dir = Path(__file__).resolve().parents[1]
    output = backend_dir / "data" / "practitioners.fake.csv"
    cities = load_cities()
    counts = {
        "Lisbonne": 20,
        "Paris": 15,
        "Barcelone": 10,
        "Rome": 10,
        "Madrid": 8,
        "Berlin": 7,
        "Londres": 6,
        "Porto": 4,
    }
    specialties = [
        "pediatrics",
        "general_practice",
        "ent",
        "dermatology",
        "cardiology",
        "dentist",
    ]
    language_sets = [
        ["Français", "Portugais", "Anglais"],
        ["Portugais", "Anglais"],
        ["Français", "Anglais", "Portugais"],
        ["Anglais", "Espagnol"],
        ["Italien", "Anglais"],
        ["Allemand", "Anglais"],
    ]

    rows: list[dict[str, object]] = [
        {
            "id": "pt-1",
            "name": "Dr. Sofia Martins",
            "specialty": "pediatrics",
            "languages": "Français|Portugais|Anglais",
            "city": "Lisbonne",
            "country": "Portugal",
            "address": "Rua da Esperança, 12",
            "latitude": 38.7280,
            "longitude": -9.1480,
            "availability": "Aujourd'hui",
            "experienceYears": 14,
            "availableToday": "true",
            "active": "true",
        },
        {
            "id": "pt-2",
            "name": "Dr. Miguel Rocha",
            "specialty": "pediatrics",
            "languages": "Portugais|Anglais",
            "city": "Lisbonne",
            "country": "Portugal",
            "address": "Avenida de Roma, 40",
            "latitude": 38.7443,
            "longitude": -9.1356,
            "availability": "Demain",
            "experienceYears": 18,
            "availableToday": "false",
            "active": "true",
        },
        {
            "id": "pt-3",
            "name": "Dr. Léa Bernard",
            "specialty": "general_practice",
            "languages": "Français|Anglais|Portugais",
            "city": "Lisbonne",
            "country": "Portugal",
            "address": "Praça das Flores, 8",
            "latitude": 38.7169,
            "longitude": -9.1496,
            "availability": "Aujourd'hui",
            "experienceYears": 9,
            "availableToday": "true",
            "active": "true",
        },
    ]

    for city, count in counts.items():
        details = cities[city]
        existing = sum(1 for row in rows if row["city"] == city)
        for index in range(count - existing):
            suffix = f"{city[:2].lower()}-{existing + index + 1}"
            offset_lat = random.uniform(-0.04, 0.04)
            offset_lon = random.uniform(-0.05, 0.05)
            available = random.random() > 0.35
            rows.append(
                {
                    "id": suffix,
                    "name": f"Dr. Fictif {suffix}",
                    "specialty": random.choice(specialties),
                    "languages": "|".join(random.choice(language_sets)),
                    "city": city,
                    "country": details["country"],
                    "address": f"Adresse fictive {suffix}",
                    "latitude": round(details["latitude"] + offset_lat, 6),
                    "longitude": round(details["longitude"] + offset_lon, 6),
                    "availability": "Aujourd'hui" if available else "Demain",
                    "experienceYears": random.randint(3, 25),
                    "availableToday": str(available).lower(),
                    "active": "true",
                }
            )

    fieldnames = [
        "id",
        "name",
        "specialty",
        "languages",
        "city",
        "country",
        "address",
        "latitude",
        "longitude",
        "availability",
        "experienceYears",
        "availableToday",
        "active",
    ]
    with output.open("w", encoding="utf-8", newline="") as target:
        writer = csv.DictWriter(target, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    print(output)


if __name__ == "__main__":
    main()
