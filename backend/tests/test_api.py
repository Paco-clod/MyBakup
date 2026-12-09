import asyncio
from datetime import datetime

import httpx
import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.main import app, available_appointment_slots
from app.schemas import Practitioner

client = TestClient(app)


def _booking_payload(practitioner: dict[str, object]) -> dict[str, object]:
    slots = available_appointment_slots(Practitioner.model_validate(practitioner))
    return {
        "practitioner_id": practitioner["id"],
        "slot_start": slots[0].starts_at.isoformat(),
        "request": {
            "location": practitioner["city"],
            "country": practitioner["country"],
            "language": practitioner["languages"][0],
            "specialty": practitioner["specialty"],
            "delay": "Demain",
            "missing_fields": [],
        },
    }


def test_health_and_practitioner_routes() -> None:
    assert client.get("/health").json() == {"status": "ok"}
    response = client.get("/api/practitioners")
    assert response.status_code == 200
    assert len(response.json()) >= 80
    assert all(
        -90 <= practitioner["latitude"] <= 90
        and -180 <= practitioner["longitude"] <= 180
        for practitioner in response.json()
    )


def test_covered_city_practitioner_coordinates_are_near_city_centers() -> None:
    from app.matching.engine import haversine_km
    from app.referentials import load_cities

    covered_cities = {
        "Paris",
        "Lisbonne",
        "Madrid",
        "Barcelone",
        "Rome",
        "Berlin",
        "Londres",
    }
    cities = load_cities()
    practitioners = client.get("/api/practitioners").json()
    for city in covered_cities:
        city_practitioners = [
            item for item in practitioners if item["city"] == city
        ]
        assert city_practitioners
        center = cities[city]
        assert all(
            haversine_km(
                center["latitude"],
                center["longitude"],
                item["latitude"],
                item["longitude"],
            )
            < 15
            for item in city_practitioners
        )


def test_intake_and_chat_expose_geojson_for_city_and_recommendations() -> None:
    request = {
        "location": "Lisbonne",
        "country": "Portugal",
        "language": "Français",
        "preferred_language": "fr",
        "language_confirmed": True,
        "delay": "Dans la journée",
        "specialty": "general_practice",
        "missing_fields": [],
        "detected_language": "fr",
    }

    for path in ("/api/intake", "/api/chat"):
        response = client.post(
            path,
            json={
                "message": "Je confirme ma demande",
                "request": request,
            },
        )
        assert response.status_code == 200
        body = response.json()
        patient = body["patient_location_geojson"]
        assert patient["type"] == "Feature"
        assert patient["geometry"] == {
            "type": "Point",
            "coordinates": [-9.1393, 38.7223],
        }
        assert patient["properties"] == {
            "city": "Lisbonne",
            "source": "city_center",
        }
        collection = body["practitioners_geojson"]
        assert collection["type"] == "FeatureCollection"
        assert collection["features"]
        properties = collection["features"][0]["properties"]
        assert {"name", "specialty", "score", "language"} <= properties.keys()
        assert collection["features"][0]["geometry"]["type"] == "Point"


def test_match_geojson_uses_gps_coordinates_when_available() -> None:
    response = client.post(
        "/api/match",
        json={
            "request": {
                "location": "Lisbonne",
                "country": "Portugal",
                "language": "Français",
                "delay": "Dans la journée",
                "specialty": "general_practice",
                "missing_fields": [],
                "gps_coords": {"lat": 38.72, "lon": -9.14},
                "location_source": "gps",
            }
        },
    )
    assert response.status_code == 200
    patient = response.json()["patient_location_geojson"]
    assert patient["geometry"]["coordinates"] == [-9.14, 38.72]
    assert patient["properties"]["source"] == "gps"


def test_intake_geojson_uses_consented_reverse_geocode_coordinates() -> None:
    response = client.post(
        "/api/intake",
        json={
            "message": "Je cherche un médecin à Lisbonne",
            "detected_city": "Lisbonne",
            "detected_country": "Portugal",
            "coords": {"lat": 38.71, "lon": -9.13},
        },
    )
    assert response.status_code == 200
    patient = response.json()["patient_location_geojson"]
    assert patient["geometry"]["coordinates"] == [-9.13, 38.71]
    assert patient["properties"]["source"] == "gps"


def test_intake_location_question_exposes_localized_quick_action_ids() -> None:
    response = client.post(
        "/api/intake",
        json={"message": "My child has a fever and needs a doctor."},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "location_confirmation"
    assert body["quick_replies"] == [
        "📍 Detect my location",
        "✍️ Enter my city",
    ]
    assert body["quick_reply_actions"] == ["detect_location", "enter_location"]


def test_reverse_geocode_uses_nearest_local_city_when_nominatim_is_offline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class OfflineClient:
        def __init__(self, **_: object) -> None:
            pass

        async def __aenter__(self) -> "OfflineClient":
            return self

        async def __aexit__(self, *_: object) -> None:
            return None

        async def get(self, *_: object, **__: object) -> None:
            raise httpx.ConnectError("offline")

    monkeypatch.setattr(main_module.httpx, "AsyncClient", OfflineClient)
    location = asyncio.run(main_module.reverse_geocode_location(51.5074, -0.1278))

    assert location == {
        "city": "Londres",
        "detected_city": "Londres",
        "address": "Londres",
        "country": "Royaume-Uni",
        "detected_country": "Royaume-Uni",
        "service_area": "",
        "fallback": "true",
    }


def test_reverse_geocode_normalizes_nominatim_city_to_referential_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class NominatimResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {
                "display_name": "Barcelona, Spain",
                "address": {"city": "Barcelona", "country": "Spain"},
            }

    class NominatimClient:
        def __init__(self, **_: object) -> None:
            pass

        async def __aenter__(self) -> "NominatimClient":
            return self

        async def __aexit__(self, *_: object) -> None:
            return None

        async def get(self, *_: object, **__: object) -> NominatimResponse:
            return NominatimResponse()

    monkeypatch.setattr(main_module.httpx, "AsyncClient", NominatimClient)
    location = asyncio.run(main_module.reverse_geocode_location(41.3874, 2.1686))

    assert location == {
        "city": "Barcelone",
        "detected_city": "Barcelona",
        "address": "Barcelona, Spain",
        "country": "Spain",
        "detected_country": "Spain",
        "service_area": "",
        "fallback": "false",
    }


def test_reverse_geocode_maps_french_suburb_to_paris_coverage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class NominatimResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, object]:
            return {
                "display_name": "Pontoise, Val-d'Oise, Île-de-France, France",
                "address": {
                    "city": "Pontoise",
                    "state": "Île-de-France",
                    "country": "France",
                },
            }

    class NominatimClient:
        def __init__(self, **_: object) -> None:
            pass

        async def __aenter__(self) -> "NominatimClient":
            return self

        async def __aexit__(self, *_: object) -> None:
            return None

        async def get(self, *_: object, **__: object) -> NominatimResponse:
            return NominatimResponse()

    monkeypatch.setattr(main_module.httpx, "AsyncClient", NominatimClient)
    location = asyncio.run(main_module.reverse_geocode_location(49.05, 2.1))

    assert location["city"] == "Paris"
    assert location["detected_city"] == "Pontoise"
    assert location["address"] == "Pontoise, Val-d'Oise, Île-de-France, France"
    assert location["country"] == "France"
    assert location["service_area"] == "Pontoise / Paris"


def test_intake_receives_reverse_geocoded_city_metadata() -> None:
    response = client.post(
        "/api/intake",
        json={
            "message": "Paris",
            "detected_city": "Pontoise",
            "detected_country": "France",
            "detected_address": "Pontoise, Île-de-France, France",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intake"]["location"] == "Paris"
    assert body["intake"]["country"] == "France"
    assert body["service_area"] == "Pontoise / Paris"


def test_primary_and_secondary_demo_practitioners_have_configured_phones() -> None:
    practitioners = {item["id"]: item for item in client.get("/api/practitioners").json()}

    assert practitioners["pt-1"]["phone"] == "+33605837368"
    assert practitioners["pt-2"]["phone"] == "+33605514194"


def test_static_page_is_served_with_gzip_compression() -> None:
    response = client.get("/", headers={"Accept-Encoding": "gzip"})

    assert response.status_code == 200
    assert response.headers["content-encoding"] == "gzip"


def test_match_returns_two_timezone_aware_demo_appointment_slots() -> None:
    practitioner = client.get("/api/practitioners").json()[0]
    request = {
        "location": practitioner["city"],
        "country": practitioner["country"],
        "language": practitioner["languages"][0],
        "specialty": practitioner["specialty"],
        "delay": "Demain",
    }

    response = client.post("/api/match", json={"request": request})

    assert response.status_code == 200
    result = next(
        item
        for item in response.json()["results"]
        if item["praticien"]["id"] == practitioner["id"]
    )
    assert len(result["available_slots"]) == 2
    assert all(
        slot["timezone"]
        and datetime.fromisoformat(slot["starts_at"]).utcoffset() is not None
        for slot in result["available_slots"]
    )


def test_eco_intake_uses_local_provider(monkeypatch) -> None:
    from app import main as main_module

    def fail_if_shared_provider_is_used(*_args, **_kwargs):
        raise AssertionError("Eco mode must not use the shared provider")

    monkeypatch.setattr(
        main_module.intake_service,
        "process",
        fail_if_shared_provider_is_used,
    )
    response = client.post(
        "/api/intake",
        json={"message": "I need a doctor in Lisbon today", "eco_mode": True},
    )

    assert response.status_code == 200
    assert response.json()["intake"]["location"] == "Lisbonne"


def test_emergency_intake_returns_numbers_without_matching() -> None:
    response = client.post(
        "/api/intake",
        json={"message": "Douleur thoracique à Paris"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["intake"]["emergency"] is True
    assert "112" in body["emergency_numbers"]


def test_german_and_arabic_emergency_quick_starts_are_detected() -> None:
    for message in (
        "Ich habe einen medizinischen Notfall und brauche sofort Hilfe.",
        "لدي حالة طبية طارئة وأحتاج إلى مساعدة فورية.",
    ):
        response = client.post("/api/intake", json={"message": message})

        assert response.status_code == 200
        assert response.json()["intake"]["emergency"] is True


def test_lea_scenario_top_pediatrician_after_delay_answer() -> None:
    first_response = client.post(
        "/api/intake",
        json={
            "message": (
                "Lisbonne : mon fils de 4 ans a de la fièvre, "
                "je parle français"
            )
        },
    ).json()
    first = first_response["intake"]
    assert "delay" in first["missing_fields"]
    assert first_response["quick_replies"] == [
        "Tout de suite (< 1h)",
        "Dans les 5 heures",
        "Dans la journée",
        "Demain",
    ]
    assert first_response["chat_message"] == (
        "Pour quand souhaitez-vous ce rendez-vous (tout de suite, dans les 5 heures, "
        "dans la journée, ou un créneau précis) ?"
    )

    completed = client.post(
        "/api/intake",
        json={
            "message": "Dans la journée",
            "request": first,
        },
    ).json()["intake"]
    assert completed["location"] == "Lisbonne"
    assert completed["language"] == "fr"
    response = client.post("/api/match", json={"request": completed})
    assert response.status_code == 200
    body = response.json()
    assert body["results"]
    assert body["results"][0]["praticien"]["specialty"] in {
        "pediatrics",
        "Pédiatre",
    }
    assert any(
        language in {"fr", "Français"}
        for language in body["results"][0]["praticien"]["languages"]
    )


def test_unavailable_barcelona_dermatology_returns_no_practitioners() -> None:
    response = client.post(
        "/api/match",
        json={
            "request": {
                "location": "Barcelone",
                "country": "Espagne",
                "language": "fr",
                "specialty": "dermatology",
                "delay": "Standard (moins de 24 h)",
            }
        },
    )

    assert response.status_code == 200
    assert response.json()["results"] == []
    assert response.json()["chat_message"] == (
        "Votre demande est complète, mais aucun praticien local ne correspond "
        "exactement à ces critères pour le moment."
    )


def test_typed_no_context_switch_returns_gps_action_and_reply_buttons() -> None:
    response = client.post(
        "/api/intake",
        json={
            "message": "Non",
            "request": {
                "location": "Lisbonne",
                "country": "Portugal",
                "status": "pending_context_switch",
                "pending_location": "Doha",
                "pending_country": "Qatar",
            },
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["action"] == "trigger_native_gps"
    assert body["quick_replies"] == []
    assert body["intake"]["location"] == "Lisbonne"


def test_destination_switch_question_returns_quick_replies() -> None:
    response = client.post(
        "/api/intake",
        json={
            "message": "Je cherche un médecin à Madrid",
            "request": {
                "location": "Lisbonne",
                "country": "Portugal",
            },
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "pending_context_switch"
    assert body["quick_replies"] == [
        "Oui, c'est pour un proche",
        "Non, c'est pour moi",
    ]


def test_unsupported_destination_change_is_confirmed_before_coverage_check() -> None:
    response = client.post(
        "/api/intake",
        json={
            "message": "Je cherche un médecin à Doha",
            "request": {"location": "Lisbonne", "country": "Portugal"},
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "pending_context_switch"
    assert body["intake"]["pending_location"] == "Doha"
    assert body["quick_replies"] == [
        "Oui, c'est pour un proche",
        "Non, c'est pour moi",
    ]


def test_gps_coordinates_must_match_the_pending_destination() -> None:
    response = client.post(
        "/api/intake",
        json={
            "message": "Validation de la position",
            "request": {
                "location": "Lisbonne",
                "country": "Portugal",
                "status": "pending_context_switch",
                "pending_location": "Doha",
                "pending_country": "Qatar",
            },
            "gps_verified": True,
            "coords": {"lat": 38.7223, "lon": -9.1393},
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "security_blocked"
    assert body["intake"]["security_blocked"] is True
    assert body["practitioners"] == []


def test_confirmed_unsupported_destination_returns_no_results() -> None:
    response = client.post(
        "/api/intake",
        json={
            "message": "Oui, c'est pour un proche",
            "request": {
                "location": "Lisbonne",
                "country": "Portugal",
                "status": "pending_context_switch",
                "pending_location": "Doha",
                "pending_country": "Qatar",
            },
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "destination_unavailable"
    assert body["practitioners"] == []


def test_booking_confirmation_and_sla_escalation_never_charge_before_acceptance() -> None:
    practitioner = client.get("/api/practitioners").json()[0]
    created = client.post(
        "/api/bookings",
        json=_booking_payload(practitioner),
    )

    assert created.status_code == 201
    booking = created.json()
    assert booking["status"] == "pending"
    assert booking["sla_minutes"] == 10
    assert booking["payment_due"] is False
    assert booking["dispatch_mode"] == "demo_simulation"
    assert [event["type"] for event in booking["automation_events"]] == [
        "push_email",
        "sla_scheduled",
    ]

    escalated = client.post(f"/api/bookings/{booking['id']}/escalate")
    assert escalated.status_code == 200
    assert escalated.json()["escalated"] is True
    assert escalated.json()["payment_due"] is False
    assert escalated.json()["contact_phone"] == practitioner["phone"]
    assert escalated.json()["dispatch_mode"] == "demo_simulation"
    assert [event["type"] for event in escalated.json()["automation_events"]] == [
        "push_email",
        "sla_scheduled",
        "whatsapp_business",
        "automated_voice_call",
    ]
    assert all(
        event["status"] == "simulated"
        for event in escalated.json()["automation_events"]
        if event["type"] in {"push_email", "whatsapp_business", "automated_voice_call"}
    )
    refreshed = client.get(f"/api/bookings/{booking['id']}")
    assert refreshed.status_code == 200
    assert refreshed.json()["automation_events"] == escalated.json()["automation_events"]
    assert client.post(f"/api/bookings/{booking['id']}/escalate").status_code == 409

    accepted = client.post(
        f"/api/bookings/{booking['id']}/response",
        json={"decision": "accepted"},
    )
    assert accepted.status_code == 200
    assert accepted.json()["status"] == "accepted"
    assert accepted.json()["payment_due"] is False


def test_declined_booking_can_be_simulated_without_payment() -> None:
    practitioner = client.get("/api/practitioners").json()[0]
    created = client.post(
        "/api/bookings",
        json=_booking_payload(practitioner),
    ).json()

    declined = client.post(
        f"/api/bookings/{created['id']}/response",
        json={"decision": "declined"},
    )

    assert declined.status_code == 200
    assert declined.json()["status"] == "declined"
    assert declined.json()["payment_due"] is False
    assert client.post(
        f"/api/bookings/{created['id']}/response",
        json={"decision": "accepted"},
    ).status_code == 409


def test_booking_rejects_slots_not_currently_offered() -> None:
    practitioner = client.get("/api/practitioners").json()[0]
    payload = _booking_payload(practitioner)
    payload["slot_start"] = "2000-01-01T14:30:00+00:00"

    response = client.post("/api/bookings", json=payload)

    assert response.status_code == 409


def test_gps_blocked_request_cannot_create_booking() -> None:
    practitioner = client.get("/api/practitioners").json()[0]
    payload = _booking_payload(practitioner)
    payload["request"]["security_blocked"] = True
    payload["request"]["status"] = "security_blocked"

    response = client.post("/api/bookings", json=payload)

    assert response.status_code == 409


def test_language_question_always_has_quick_replies() -> None:
    response = client.post(
        "/api/intake",
        json={"message": "Je cherche un médecin à Barcelone"},
    )

    assert response.status_code == 200
    assert response.json()["quick_replies"]


def test_english_intake_questions_follow_message_language() -> None:
    response = client.post(
        "/api/intake",
        json={"message": "I am in Lisbon now, I want to see a nurse today."},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["detected_language"] == "en"
    assert body["intake"]["detected_language"] == "en"
    assert body["chat_message"].startswith("Would you like a practitioner who speaks English")
    assert body["missing_questions"][0]["question"].startswith(
        "Would you like a practitioner who speaks English"
    )


def test_explicit_header_language_controls_bot_interface_language() -> None:
    response = client.post(
        "/api/intake",
        json={
            "message": "I am in Lisbon and need a doctor.",
            "interface_language": "fr",
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["detected_language"] == "fr"
    assert body["status"] == "delay_confirmation"
    assert body["chat_message"].startswith("Pour quand souhaitez-vous")


def test_unsupported_city_is_reported_in_user_language_on_first_turn() -> None:
    response = client.post(
        "/api/intake",
        json={"message": "I am in Doha now, I want to see a nurse today."},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "destination_unavailable"
    assert body["intake"]["missing_fields"] == []
    assert body["missing_questions"] == []
    assert body["chat_message"] == (
        "Sorry, Doha is not yet covered by our local practitioner network."
    )

    unlisted_city = client.post(
        "/api/intake",
        json={"message": "I am in Tokyo now and need a doctor."},
    ).json()
    assert unlisted_city["status"] == "destination_unavailable"
    assert unlisted_city["intake"]["location"] == "Tokyo"
    assert unlisted_city["missing_questions"] == []


def test_unsupported_destinations_use_the_detected_message_language() -> None:
    cases = [
        ("Estoy en Doha y necesito un médico hoy.", "Lo sentimos"),
        ("Ich bin in Doha und brauche heute einen Arzt.", "Leider"),
        ("أنا في Doha وأحتاج إلى طبيب", "عذرًا"),
    ]
    for message, expected_prefix in cases:
        body = client.post("/api/intake", json={"message": message}).json()
        assert body["status"] == "destination_unavailable"
        assert body["chat_message"].startswith(expected_prefix)
        assert body["practitioners"] == []
        assert body["missing_questions"] == []


def test_match_route_never_returns_practitioners_for_a_gps_blocked_request() -> None:
    response = client.post(
        "/api/match",
        json={
            "request": {
                "location": "Lisbonne",
                "security_blocked": True,
                "status": "security_blocked",
                "detected_language": "en",
            }
        },
    )

    assert response.status_code == 200
    assert response.json()["results"] == []
    assert response.json()["practitioners"] == []
    assert response.json()["status"] == "security_blocked"
    assert response.json()["chat_message"].startswith("Request not validated")


def test_gps_success_accepts_coords_payload_key() -> None:
    response = client.post(
        "/api/intake",
        json={
            "message": "Validation de la position",
            "request": {
                "location": "Lisbonne",
                "country": "Portugal",
                "status": "pending_context_switch",
                "pending_location": "Doha",
                "pending_country": "Qatar",
            },
            "gps_verified": True,
            "coords": {"lat": 25.2854, "lon": 51.531},
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["intake"]["location"] == "Doha"
    assert body["intake"]["gps_verified"] is True
