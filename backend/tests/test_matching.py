from app.matching.engine import MatchingEngine, haversine_km
from app.schemas import IntakeResult, Practitioner


def practitioner(
    id: str,
    *,
    language: str = "Français",
    specialty: str = "Pédiatre",
    today: bool = True,
) -> Practitioner:
    return Practitioner(
        id=id,
        name=f"Praticien {id}",
        specialty=specialty,
        languages=[language],
        city="Lisbonne",
        country="Portugal",
        address="Adresse fictive",
        latitude=38.728,
        longitude=-9.148,
        availability="Aujourd'hui" if today else "Demain",
        experienceYears=14,
        availableToday=today,
    )


def test_filters_and_weighted_explanation() -> None:
    engine = MatchingEngine()
    request = IntakeResult(
        location="Lisbonne",
        country="Portugal",
        language="Français",
        specialty="Pédiatre",
        delay="Standard (moins de 24 h)",
    )
    result, expanded = engine.rank(request, [practitioner("pt-1")], (38.7223, -9.1393))
    assert expanded is False
    assert result[0].score == 97.0
    assert result[0].details["language"].points == 30
    assert "Pédiatre" in result[0].explanation


def test_country_filter_eliminates_foreign_practitioner() -> None:
    engine = MatchingEngine()
    foreign = practitioner("fr-1")
    foreign.country = "France"
    request = IntakeResult(country="Portugal", language="Français")
    result, _ = engine.rank(request, [foreign], (38.7223, -9.1393))
    assert result == []


def test_language_expansion_is_signaled() -> None:
    engine = MatchingEngine()
    request = IntakeResult(country="Portugal", language="Français", specialty="Pédiatre")
    only_english = practitioner("pt-2", language="Anglais")
    result, expanded = engine.rank(request, [only_english], (38.7223, -9.1393))
    assert expanded is True
    assert len(result) == 1


def test_haversine_distance() -> None:
    assert round(haversine_km(38.7223, -9.1393, 38.7280, -9.1480), 1) == 1.0
