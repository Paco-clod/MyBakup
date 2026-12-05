"""Chargement typé du jeu de praticiens fictifs depuis le CSV."""

import csv
from pathlib import Path

from app.config import settings
from app.schemas import Practitioner

DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "practitioners.fake.csv"


def load_practitioners() -> list[Practitioner]:
    """Charge les données fictives une fois par appel API sans persistance distante."""
    with DATA_FILE.open("r", encoding="utf-8", newline="") as source:
        rows = csv.DictReader(source)
        return [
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
                phone=(
                    settings.sla_escalation_phone_primary
                    if row["id"] == "pt-1"
                    else settings.sla_escalation_phone_secondary
                    if row["id"] == "pt-2"
                    else row.get("phone") or None
                ),
            )
            for row in rows
        ]
