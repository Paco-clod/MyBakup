import asyncio

from app.intake.mock_provider import MockProvider
from app.intake.service import IntakeService
from app.schemas import IntakeResult


def test_emergency_guard_blocks_matching() -> None:
    service = IntakeService(MockProvider())
    request, emergency_numbers, observability = asyncio.run(
        service.process("Douleur thoracique forte à Paris")
    )
    assert request.emergency is True
    assert "112" in emergency_numbers
    assert "message" not in observability


def test_missing_location_and_delay_add_questions() -> None:
    service = IntakeService(MockProvider())
    request, emergency_numbers, _ = asyncio.run(
        service.process("Mon fils de 4 ans a de la fièvre")
    )
    assert emergency_numbers == []
    assert "location" in request.missing_fields
    assert "delay" in request.missing_fields
    assert request.specialty == "pediatrics"


def test_emergency_resets_for_normal_follow_up() -> None:
    service = IntakeService(MockProvider())
    emergency, _, _ = asyncio.run(
        service.process("Douleur thoracique à Lisbonne")
    )
    assert emergency.emergency is True

    normal, _, _ = asyncio.run(
        service.process(
            "Je cherche une pharmacie à Lisbonne pour demain",
            emergency,
        )
    )
    assert normal.emergency is False


def test_reset_flag_returns_empty_context() -> None:
    service = IntakeService(MockProvider())
    previous = IntakeResult(
        location="Lisbonne",
        emergency=True,
        specialty="Pédiatre",
    )
    normal, _, _ = asyncio.run(
        service.process(
            "Je suis à Paris et je cherche un médecin",
            previous,
            reset=True,
        )
    )
    assert normal.location == "Paris"
    assert normal.emergency is False
