import asyncio

import pytest

from app.intake.mock_provider import MockProvider
from app.intake.service import IntakeService


@pytest.mark.parametrize(
    ("message", "language"),
    [
        ("Lisbonne, on parle français", "fr"),
        ("Lisbon, we speak English", "en"),
        ("Madrid, hablamos español", "es"),
        ("Roma, parliamo italiano", "it"),
        ("Porto, falamos português", "pt"),
    ],
)
def test_multilingual_language_normalization(message: str, language: str) -> None:
    service = IntakeService(MockProvider())
    result, _, _ = asyncio.run(service.process(message))
    assert result.language == language


@pytest.mark.parametrize(
    ("message", "specialty"),
    [
        ("Lisbonne, pour mon enfant", "pediatrics"),
        ("Lisbon, baby fever", "pediatrics"),
        ("Lisbonne, mal aux dents", "dentist"),
    ],
)
def test_clinical_motif_normalization(message: str, specialty: str) -> None:
    service = IntakeService(MockProvider())
    result, _, _ = asyncio.run(service.process(message))
    assert result.specialty == specialty
