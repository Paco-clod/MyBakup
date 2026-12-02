import asyncio
import json

import httpx

from app.intake.mistral_provider import MistralProvider
from app.intake.mock_provider import MockProvider
from app.schemas import IntakeResult


def mistral_response(payload: dict) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "choices": [
                {
                    "message": {
                        "content": json.dumps(payload, ensure_ascii=False),
                    }
                }
            ]
        },
    )


def test_mistral_extracts_franglais_with_typo() -> None:
    payload = {
        "location": "Lisbonne",
        "country": "Portugal",
        "language": "fr",
        "for_who": "Mineur, 4 ans",
        "age": 4,
        "motive": "Fièvre",
        "specialty": "pediatrics",
        "delay": "Urgent (moins de 5 h)",
        "emergency": False,
        "missing_fields": [],
        "confiance": {"age": 0.9},
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer test-key"
        assert request.url == "https://api.mistral.ai/v1/chat/completions"
        assert json.loads(request.content)["response_format"] == {"type": "json_object"}
        return mistral_response(payload)

    async def run() -> IntakeResult:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            provider = MistralProvider(
                api_key="test-key",
                model="mistral-small-latest",
                timeout_seconds=1,
                fallback=MockProvider(),
                client=client,
            )
            return await provider.extract(
                "Lisbonne, mon fils de 4 ans. 5 heu, we speak francais",
            )

    result = asyncio.run(run())
    assert result.location == "Lisbonne"
    assert result.language == "fr"
    assert result.specialty == "pediatrics"
    assert result.age == 4
    assert result.emergency is False


def test_mistral_429_falls_back_to_mock() -> None:
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "quota exceeded"})

    async def run() -> IntakeResult:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            provider = MistralProvider(
                api_key="test-key",
                model="mistral-small-latest",
                timeout_seconds=1,
                fallback=MockProvider(),
                client=client,
            )
            return await provider.extract("Mon fils de 4 ans a de la fièvre à Lisbonne")

    result = asyncio.run(run())
    assert result.location == "Lisbonne"
    assert result.specialty == "pediatrics"


def test_mistral_normalizes_immediate_delay_to_one_hour() -> None:
    payload = {
        "location": "Lisbonne",
        "country": "Portugal",
        "language": "fr",
        "delay": None,
        "emergency": False,
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        return mistral_response(payload)

    async def run() -> IntakeResult:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            provider = MistralProvider(
                api_key="test-key",
                model="mistral-small-latest",
                timeout_seconds=1,
                fallback=MockProvider(),
                client=client,
            )
            return await provider.extract("Je suis à Lisbonne, tout de suite (< 1h)")

    result = asyncio.run(run())
    assert result.delay == "1h"
