"""Application FastAPI du backend MyBakup."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.intake.mock_provider import MockProvider
from app.intake.service import IntakeService
from app.matching.engine import MatchingEngine
from app.practitioner_store import load_practitioners
from app.referentials import load_cities
from app.schemas import IntakeRequest, MatchRequest, Practitioner

app = FastAPI(title="MyBakup Backend", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

intake_service = IntakeService(MockProvider())
matching_engine = MatchingEngine()


@app.post("/api/intake")
def intake(payload: IntakeRequest) -> dict[str, object]:
    """Structure la demande et ajoute uniquement les questions non couvertes."""
    result, emergency_numbers, observability = intake_service.process(
        payload.message,
        payload.request,
    )
    questions = {
        "location": "Dans quelle ville êtes-vous actuellement ?",
        "delay": "Souhaitez-vous un rendez-vous dans les 5 heures ou dans la journée ?",
    }
    missing_questions = [
        {"field": field, "question": questions[field]}
        for field in result.missing_fields
    ]
    return {
        "intake": result,
        "missing_questions": missing_questions,
        "emergency_numbers": emergency_numbers,
        "observability": observability,
    }


@app.post("/api/match")
def match(payload: MatchRequest) -> dict[str, object]:
    """Classe les praticiens uniquement si la demande ne relève pas d'une urgence."""
    if payload.request.emergency:
        cities = load_cities()
        emergency_numbers: list[str] = []
        if payload.request.location:
            emergency_numbers = cities.get(payload.request.location, {}).get(
                "emergency_numbers",
                [],
            )
        if not emergency_numbers and payload.request.country:
            emergency_numbers = next(
                (
                    details["emergency_numbers"]
                    for details in cities.values()
                    if details["country"] == payload.request.country
                ),
                [],
            )
        return {
            "emergency": True,
            "emergency_numbers": emergency_numbers,
            "results": [],
            "expanded": False,
        }

    cities = load_cities()
    coordinates = (38.7223, -9.1393)
    if payload.request.location and payload.request.location in cities:
        details = cities[payload.request.location]
        coordinates = (details["latitude"], details["longitude"])
    results, expanded = matching_engine.rank(
        payload.request,
        load_practitioners(),
        coordinates,
    )
    return {
        "emergency": False,
        "emergency_numbers": [],
        "results": results,
        "expanded": expanded,
    }


@app.get("/api/practitioners", response_model=list[Practitioner])
def practitioners() -> list[Practitioner]:
    """Liste les données fictives disponibles pour démonstration."""
    return load_practitioners()


@app.get("/health")
def health() -> dict[str, str]:
    """Indique que le processus API répond."""
    return {"status": "ok"}


# Les fichiers statiques sont montés après les routes API afin qu'ils ne masquent aucune API.
PUBLIC_DIR = Path(__file__).resolve().parents[2] / "public"
app.mount("/", StaticFiles(directory=PUBLIC_DIR, html=True), name="public")
