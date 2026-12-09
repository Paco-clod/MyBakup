import asyncio
import json

import httpx

from app.intake.mistral_provider import MistralProvider
from app.intake.mock_provider import MockProvider
from app.intake.service import IntakeService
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


def test_mistral_base_url_can_be_overridden() -> None:
    payload = {
        "location": None,
        "country": None,
        "language": None,
        "for_who": None,
        "age": None,
        "motive": None,
        "specialty": None,
        "delay": None,
        "emergency": False,
        "missing_fields": ["location"],
        "confiance": {},
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://mistral-pro.example/v1/chat/completions"
        request_body = json.loads(request.content)
        previous = json.loads(request_body["messages"][1]["content"])["previous_request"]
        assert previous["location"] == "Lisbonne"
        assert "gps_coords" not in previous
        assert "location_source" not in previous
        return mistral_response(payload)

    async def run() -> IntakeResult:
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
        ) as client:
            provider = MistralProvider(
                api_key="test-key",
                model="mistral-small-latest",
                timeout_seconds=1,
                client=client,
                base_url="https://mistral-pro.example/v1/",
            )
            return await provider.extract(
                "I need a doctor",
                IntakeResult(
                    location="Lisbonne",
                    gps_coords={"lat": 38.72, "lon": -9.14},
                    location_source="gps",
                ),
            )

    assert asyncio.run(run()).emergency is False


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


def test_mistral_generates_localized_conversation_copy_and_detects_message_language() -> None:
    payload = {
        "location": "Madrid",
        "country": "Espagne",
        "detected_language": "es",
        "clarification_question": "¿Para cuándo desea la cita?",
        "quick_replies": ["Ahora mismo (< 1 h)", "Dentro de 5 horas", "Hoy", "Mañana"],
        "information_message": "No hay profesionales disponibles para esos criterios.",
        "emergency": False,
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert "exact language of the patient's current message" in body["messages"][0]["content"]
        user_context = json.loads(body["messages"][1]["content"])
        assert user_context["patient_message"] == "Estoy en Madrid"
        assert "Madrid" in user_context["covered_cities"]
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
            return await provider.extract("Estoy en Madrid")

    result = asyncio.run(run())
    assert result.detected_language == "es"
    assert result.clarification_question == payload["clarification_question"]
    assert result.quick_replies == payload["quick_replies"]
    assert result.information_message == payload["information_message"]


def test_intake_uses_mistral_clarification_and_quick_replies() -> None:
    payload = {
        "location": "Madrid",
        "country": "Espagne",
        "detected_language": "es",
        "clarification_question": "¿Para cuándo desea la cita?",
        "quick_replies": ["Ahora mismo (< 1 h)", "Dentro de 5 horas", "Hoy", "Mañana"],
        "emergency": False,
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        return mistral_response(payload)

    async def run() -> tuple[IntakeResult, dict]:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            provider = MistralProvider(
                api_key="test-key",
                model="mistral-small-latest",
                timeout_seconds=1,
                fallback=MockProvider(),
                client=client,
            )
            result, _, observability = await IntakeService(provider).process(
                "Estoy en Madrid"
            )
            return result, observability

    result, observability = asyncio.run(run())
    assert result.detected_language == "es"
    assert observability["chat_message"] == payload["clarification_question"]
    assert observability["quick_replies"] == payload["quick_replies"]
