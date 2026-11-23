from app.schemas import IntakeResult, MatchResult, Practitioner


def test_intake_result_schema_round_trip() -> None:
    result = IntakeResult(location="Lisbonne", country="Portugal", emergency=False)
    assert IntakeResult.model_validate(result.model_dump()).location == "Lisbonne"


def test_practitioner_and_match_models() -> None:
    practitioner = Practitioner(
        id="pt-1",
        name="Dr. Sofia Martins",
        specialty="Pédiatre",
        languages=["Français", "Portugais"],
        city="Lisbonne",
        country="Portugal",
        address="Rue fictive",
        latitude=38.728,
        longitude=-9.148,
        availability="Aujourd'hui",
        experienceYears=14,
        availableToday=True,
    )
    match = MatchResult(
        praticien=practitioner,
        score=100,
        details={},
        explanation="Correspondance basée sur les critères configurés.",
    )
    assert match.praticien.id == "pt-1"
