from app.matching.engine import MatchingEngine, haversine_km
from app.schemas import IntakeResult, Practitioner


def practitioner(
    id: str,
    *,
    language: str = "Français",
    specialty: str = "pediatrics",
    today: bool = True,
    country: str = "Portugal",
    city: str = "Lisbonne",
    active: bool = True,
) -> Practitioner:
    return Practitioner(
        id=id,
        name=f"Praticien {id}",
        specialty=specialty,
        languages=[language],
        city=city,
        country=country,
        address="Adresse fictive",
        latitude=38.728,
        longitude=-9.148,
        availability="Aujourd'hui" if today else "Demain",
        experienceYears=14,
        availableToday=today,
        active=active,
    )


def test_filters_and_weighted_explanation() -> None:
    engine = MatchingEngine()
    request = IntakeResult(
        location="Lisbonne",
        country="Portugal",
        language="fr",
        specialty="pediatrics",
        delay="Standard (moins de 24 h)",
    )
    result, expanded = engine.rank(request, [practitioner("pt-1")], (38.7223, -9.1393))
    assert expanded is False
    assert result[0].score == 100.0
    assert result[0].details["language"].points == 45
    assert "Pédiatre" in result[0].explanation or "pediatrics" in result[0].explanation


def test_one_hour_delay_requires_practitioner_available_today() -> None:
    engine = MatchingEngine()
    engine.filters["require_today_for_urgent"] = True
    request = IntakeResult(
        location="Lisbonne",
        country="Portugal",
        language="fr",
        specialty="pediatrics",
        delay="Tout de suite (< 1h)",
    )
    result, _ = engine.rank(
        request,
        [
            practitioner("available-now", today=True),
            practitioner("available-tomorrow", today=False),
        ],
        (38.7223, -9.1393),
    )
    assert [item.praticien.id for item in result] == ["available-now"]


def test_country_filter_eliminates_foreign_practitioner() -> None:
    engine = MatchingEngine()
    foreign = practitioner("fr-1")
    foreign.country = "France"
    request = IntakeResult(country="Portugal", language="fr")
    result, _ = engine.rank(request, [foreign], (38.7223, -9.1393))
    assert result == []


def test_language_expansion_is_signaled() -> None:
    engine = MatchingEngine()
    request = IntakeResult(country="Portugal", language="Français", specialty="Pédiatre")
    only_english = practitioner("pt-2", language="en")
    result, expanded = engine.rank(request, [only_english], (38.7223, -9.1393))
    assert expanded is True
    assert len(result) == 1


def test_haversine_distance() -> None:
    assert round(haversine_km(38.7223, -9.1393, 38.7280, -9.1480), 1) == 1.0


def test_cardio_and_dentist_are_excluded_for_pediatrics() -> None:
    engine = MatchingEngine()
    request = IntakeResult(
        location="Lisbonne",
        country="Portugal",
        language="fr",
        specialty="pediatrics",
    )
    cardiologist = practitioner("cardio", specialty="cardiology")
    dentist = practitioner("dentist", specialty="dentist")
    pediatrician = practitioner("ped", specialty="pediatrics")
    result, _ = engine.rank(
        request,
        [cardiologist, dentist, pediatrician],
        (38.7223, -9.1393),
    )
    assert [item.praticien.id for item in result] == ["ped"]


def test_dermatology_does_not_fall_back_to_general_practice() -> None:
    engine = MatchingEngine()
    request = IntakeResult(
        location="Barcelone",
        country="Espagne",
        language="fr",
        specialty="dermatology",
    )
    local_general_practitioner = practitioner(
        "barcelona-gp",
        specialty="general_practice",
        country="Espagne",
        city="Barcelone",
    )

    result, expanded = engine.rank(
        request,
        [local_general_practitioner],
        (41.3874, 2.1686),
    )

    assert result == []
    assert expanded is False


def test_french_language_scores_full_in_spain() -> None:
    engine = MatchingEngine()
    request = IntakeResult(
        location="Madrid",
        country="Espagne",
        language="fr",
        specialty="pediatrics",
    )
    spanish_pediatrician = practitioner(
        "es-1",
        language="fr",
        specialty="pediatrics",
        country="Espagne",
        city="Madrid",
    )
    spanish_pediatrician.latitude = 40.4168
    spanish_pediatrician.longitude = -3.7038
    result, _ = engine.rank(
        request,
        [spanish_pediatrician],
        (40.4168, -3.7038),
    )
    assert result[0].details["language"].points == 45


def test_inactive_practitioner_is_excluded() -> None:
    engine = MatchingEngine()
    request = IntakeResult(location="Lisbonne", country="Portugal", specialty="pediatrics")
    result, _ = engine.rank(
        request,
        [practitioner("inactive", specialty="pediatrics", active=False)],
        (38.7223, -9.1393),
    )
    assert result == []
