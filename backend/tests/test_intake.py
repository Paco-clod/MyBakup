from app.intake.mock_provider import MockProvider
from app.intake.service import IntakeService


def test_emergency_guard_blocks_matching() -> None:
    service = IntakeService(MockProvider())
    request, emergency_numbers, observability = service.process("Douleur thoracique forte à Paris")
    assert request.emergency is True
    assert "112" in emergency_numbers
    assert "message" not in observability


def test_missing_location_and_delay_add_questions() -> None:
    service = IntakeService(MockProvider())
    request, emergency_numbers, _ = service.process("Mon fils de 4 ans a de la fièvre")
    assert emergency_numbers == []
    assert "location" in request.missing_fields
    assert "delay" in request.missing_fields
    assert request.specialty == "Pédiatre"
