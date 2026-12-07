import asyncio

import pytest

from app.intake.mock_provider import MockProvider
from app.intake.service import IntakeService, detect_message_language
from app.schemas import IntakeResult


def test_emergency_guard_blocks_matching() -> None:
    service = IntakeService(MockProvider())
    request, emergency_numbers, observability = asyncio.run(
        service.process("Douleur thoracique forte à Paris")
    )
    assert request.emergency is True
    assert "112" in emergency_numbers
    assert "message" not in observability


@pytest.mark.parametrize(
    ("city", "message"),
    [
        ("Pontoise", "Je cherche un médecin à Pontoise"),
        ("Cergy", "Je cherche un médecin à Cergy"),
        ("Saint-Denis", "Je cherche un médecin à Saint-Denis, France"),
    ],
)
def test_french_suburb_uses_paris_coverage_without_reasking_city(
    city: str,
    message: str,
) -> None:
    service = IntakeService(MockProvider())
    request, _, observability = asyncio.run(
        service.process(message)
    )

    assert request.location == "Paris"
    assert request.country == "France"
    assert "location" not in request.missing_fields
    assert observability.get("service_area") == f"{city} / Paris"


def test_detected_gps_city_and_country_are_applied_before_missing_fields() -> None:
    service = IntakeService(MockProvider())
    request, _, observability = asyncio.run(
        service.process(
            "Paris",
            detected_city="Pontoise",
            detected_country="France",
            detected_address="Pontoise, Île-de-France, France",
        )
    )

    assert request.location == "Paris"
    assert request.country == "France"
    assert "location" not in request.missing_fields
    assert observability["service_area"] == "Pontoise / Paris"


def test_missing_location_and_delay_add_questions() -> None:
    service = IntakeService(MockProvider())
    request, emergency_numbers, _ = asyncio.run(
        service.process("Mon fils de 4 ans a de la fièvre")
    )
    assert emergency_numbers == []
    assert "location" in request.missing_fields
    assert "delay" in request.missing_fields
    assert request.specialty == "pediatrics"


def test_missing_city_is_requested_before_other_fields_with_gps_actions() -> None:
    service = IntakeService(MockProvider())
    request, _, metadata = asyncio.run(service.process("Mon enfant a de la fièvre"))

    assert metadata["status"] == "location_confirmation"
    assert metadata["chat_message"] == "Où vous trouvez-vous actuellement ?"
    assert metadata["quick_replies"] == [
        "📍 Détecter ma position",
        "✍️ Saisir ma ville",
    ]
    assert metadata["quick_reply_actions"] == ["detect_location", "enter_location"]


def test_language_reply_acknowledges_language_while_city_is_missing() -> None:
    service = IntakeService(MockProvider())
    initial, _, _ = asyncio.run(service.process("My child has a fever"))
    updated, _, metadata = asyncio.run(service.process("Français", initial))

    assert updated.preferred_language == "fr"
    assert metadata["chat_message"] == (
        "Noted: French. Where are you currently located?"
    )
    assert metadata["quick_reply_actions"] == ["detect_location", "enter_location"]


@pytest.mark.parametrize(
    ("message", "language"),
    [
        ("Je cherche un médecin à Paris", "fr"),
        ("I am in Lisbon now and need a doctor", "en"),
        ("Estoy en Madrid y necesito un médico", "es"),
        ("Sono a Roma e cerco un medico", "it"),
        ("Estou em Lisboa e preciso de um médico", "pt"),
        ("Ich bin in Berlin und brauche einen Arzt", "de"),
        ("أحتاج إلى طبيب في الدوحة", "ar"),
    ],
)
def test_detects_user_message_language(message: str, language: str) -> None:
    assert detect_message_language(message) == language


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


def test_destination_switch_allowed_for_child() -> None:
    service = IntakeService(MockProvider())
    previous = IntakeResult(
        location="Lisbonne",
        country="Portugal",
        specialty="pediatrics",
        patient_relation="child",
    )
    result, _, metadata = asyncio.run(
        service.process("Je cherche un pédiatre à Madrid", previous)
    )
    assert result.location == "Madrid"
    assert result.country == "Espagne"
    assert metadata["action"] == "extract_and_match"


def test_destination_switch_pending_then_gps_success() -> None:
    service = IntakeService(MockProvider())
    previous = IntakeResult(
        location="Lisbonne",
        country="Portugal",
        specialty="pediatrics",
    )
    pending, _, pending_metadata = asyncio.run(
        service.process("Je cherche un médecin à Madrid", previous)
    )
    assert pending.status == "pending_context_switch"
    assert "Oui, c'est pour un proche" in pending_metadata["quick_replies"]

    gps_result, _, gps_metadata = asyncio.run(
        service.process(
            "Validation GPS",
            pending,
            gps_verified=True,
            gps_coords={"lat": 40.4168, "lon": -3.7038},
        )
    )
    assert gps_result.status == "active"
    assert gps_result.location == "Madrid"
    assert gps_result.gps_verified is True
    assert gps_metadata["status"] == "active"


def test_typed_no_for_pending_switch_requires_native_gps() -> None:
    service = IntakeService(MockProvider())
    pending = IntakeResult(
        location="Lisbonne",
        country="Portugal",
        status="pending_context_switch",
        pending_location="Doha",
        pending_country="Qatar",
    )

    result, _, metadata = asyncio.run(service.process("Non", pending))

    assert result.status == "pending_context_switch"
    assert result.location == "Lisbonne"
    assert metadata["action"] == "trigger_native_gps"
    assert metadata["quick_replies"] == []


def test_gps_refusal_security_blocks_destination_switch() -> None:
    service = IntakeService(MockProvider())
    previous = IntakeResult(
        location="Lisbonne",
        country="Portugal",
        status="pending_context_switch",
        pending_location="Doha",
        pending_country="Qatar",
    )
    blocked, _, metadata = asyncio.run(
        service.process(
            "Refus GPS",
            previous,
            gps_verified=False,
        )
    )
    assert blocked.status == "security_blocked"
    assert blocked.gps_verified is False
    assert metadata["practitioners"] == []
    assert "Nouvelle demande" in metadata["results_status_message"]


def test_delay_confirmation_precedes_language_confirmation() -> None:
    service = IntakeService(MockProvider())
    result, _, metadata = asyncio.run(
        service.process("Je cherche un médecin à Lisbonne")
    )
    assert "language" in result.missing_fields
    assert "delay" in result.missing_fields
    assert metadata["quick_replies"] == [
        "Tout de suite (< 1h)",
        "Dans les 5 heures",
        "Dans la journée",
        "Demain",
    ]

    result, _, metadata = asyncio.run(service.process("Tout de suite (< 1h)", result))
    assert metadata["quick_replies"][:2] == ["Français", "Portugais"]

    confirmed, _, _ = asyncio.run(service.process("Anglais", result))
    assert confirmed.language == "en"
    assert confirmed.language_confirmed is True


@pytest.mark.parametrize(
    ("message", "expected_replies"),
    [
        (
            "I speak English",
            ["Right away (< 1h)", "Within 5 hours", "Today", "Tomorrow"],
        ),
        (
            "Hablo español",
            ["Ahora mismo (< 1 h)", "Dentro de 5 horas", "Durante el día", "Mañana"],
        ),
        (
            "Parlo italiano",
            ["Subito (< 1 ora)", "Entro 5 ore", "In giornata", "Domani"],
        ),
        (
            "Falo português",
            ["Imediatamente (< 1 h)", "Dentro de 5 horas", "Durante o dia", "Amanhã"],
        ),
    ],
)
def test_delay_quick_replies_follow_conversation_language(
    message: str,
    expected_replies: list[str],
) -> None:
    service = IntakeService(MockProvider())
    previous = IntakeResult(location="Lisbonne", country="Portugal")
    _, _, metadata = asyncio.run(service.process(message, previous))
    assert metadata["quick_replies"] == expected_replies


def test_rome_chest_pain_emergency() -> None:
    service = IntakeService(MockProvider())
    result, emergency_numbers, metadata = asyncio.run(
        service.process(
            "Je suis à Rome, j'ai une forte douleur dans la poitrine "
            "et du mal à respirer."
        )
    )
    assert result.emergency is True
    assert metadata["is_emergency"] is True
    assert "112" in emergency_numbers
    assert metadata["practitioners"] == []


def test_madrid_throat_fever_french_5_hours() -> None:
    service = IntakeService(MockProvider())
    result, _, _ = asyncio.run(
        service.process(
            "Hello, je suis a Madrid, gros mal de gorge et fievre, "
            "we speak francais, dans les 5 heu"
        )
    )
    assert result.specialty == "general_practice"
    assert result.preferred_language == "fr"
    assert result.delay == "5h"


def test_immediate_delay_is_normalized_to_one_hour() -> None:
    service = IntakeService(MockProvider())
    result, _, _ = asyncio.run(
        service.process("Je suis à Lisbonne, tout de suite (< 1h)")
    )
    assert result.delay == "1h"


def test_barcelona_dermatology_for_tomorrow() -> None:
    service = IntakeService(MockProvider())
    result, _, _ = asyncio.run(
        service.process("je suis à Barcelone j'ai besoin d'un dermato pour demain")
    )
    assert result.specialty == "dermatology"
    assert result.delay == "demain"


def test_unsupported_destination_change_requires_context_confirmation_first() -> None:
    service = IntakeService(MockProvider())
    previous = IntakeResult(
        location="Lisbonne",
        country="Portugal",
        specialty="pediatrics",
    )
    result, _, metadata = asyncio.run(
        service.process("I am in Doha now, I want to see a nurse today.", previous)
    )
    assert result.status == "pending_context_switch"
    assert result.location == "Lisbonne"
    assert result.pending_location == "Doha"
    assert result.detected_language == "en"
    assert metadata["quick_replies"] == [
        "Yes, it's for a relative",
        "No, it's for me",
    ]
    assert metadata["practitioners"] == []


def test_english_message_gets_english_questions_independent_of_ui_locale() -> None:
    service = IntakeService(MockProvider())
    result, _, metadata = asyncio.run(
        service.process("I am in Lisbon now, I want to see a nurse today.")
    )
    assert result.detected_language == "en"
    assert metadata["status"] == "language_confirmation"
    assert metadata["chat_message"].startswith(
        "Would you like a practitioner who speaks English (the language of your message)"
    )
    assert metadata["quick_replies"][0] == "English"


def test_consultation_language_does_not_change_french_conversation_language() -> None:
    service = IntakeService(MockProvider())
    initial, _, _ = asyncio.run(
        service.process("Je suis à Lisbonne et je cherche un médecin.")
    )
    updated, _, metadata = asyncio.run(service.process("Portugais", initial))

    assert updated.language == "pt"
    assert updated.preferred_language == "pt"
    assert updated.detected_language == "fr"
    assert metadata["status"] == "delay_confirmation"
    assert metadata["chat_message"].startswith("Pour quand souhaitez-vous")


def test_explicit_interface_language_overrides_message_language_detection() -> None:
    service = IntakeService(MockProvider())
    result, _, metadata = asyncio.run(
        service.process(
            "I am in Lisbon and need a doctor today.",
            interface_language="fr",
        )
    )

    assert result.detected_language == "fr"
    assert metadata["status"] == "language_confirmation"
    assert metadata["chat_message"].startswith("Souhaitez-vous un praticien")


@pytest.mark.parametrize("message", ["anglais", "english", "je veux l'anglais"])
def test_user_language_correction_updates_preference_without_blocking(
    message: str,
) -> None:
    service = IntakeService(MockProvider())
    initial, _, _ = asyncio.run(service.process("I am in Lisbon now, I need a nurse today."))
    corrected, _, _ = asyncio.run(service.process(message, initial))
    assert corrected.language == "en"
    assert corrected.preferred_language == "en"
    assert corrected.language_confirmed is True
    assert "language" not in corrected.missing_fields


def test_barcelona_language_replies_are_prioritized() -> None:
    service = IntakeService(MockProvider())
    result, _, metadata = asyncio.run(
        service.process(
            "Je suis à Barcelone, j'ai besoin d'un dermato pour demain",
        )
    )
    assert result.location == "Barcelone"
    assert metadata["quick_replies"][:2] == ["Français", "Espagnol"]
    assert len(metadata["quick_replies"]) == len(set(metadata["quick_replies"]))
    assert "Espagnol (langue locale à Barcelone)" in metadata["chat_message"]


def test_security_blocked_session_ignores_next_message() -> None:
    service = IntakeService(MockProvider())
    blocked = IntakeResult(
        location="Lisbonne",
        country="Portugal",
        status="security_blocked",
        security_blocked=True,
    )
    result, _, metadata = asyncio.run(
        service.process("Je cherche quand même un médecin", blocked)
    )
    assert result.security_blocked is True
    assert result.status == "security_blocked"
    assert metadata["practitioners"] == []
    assert "Cliquez sur « Nouvelle demande »" in metadata["chat_message"]
