"""Stockage éphémère des demandes de confirmation de démonstration."""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from threading import Lock
from uuid import uuid4

from app.schemas import Practitioner


@dataclass
class Booking:
    id: str
    practitioner: Practitioner
    slot_start: datetime
    status: str = "pending"
    escalated: bool = False
    automation_events: list[dict[str, object]] = field(default_factory=list)


def _automation_event(
    event_type: str,
    offset_minutes: int,
    status: str,
    phone: str | None = None,
) -> dict[str, object]:
    event: dict[str, object] = {
        "type": event_type,
        "offset_minutes": offset_minutes,
        "status": status,
        "created_at": datetime.now(UTC).isoformat(),
    }
    if phone:
        event["phone"] = phone
    return event


_bookings: dict[str, Booking] = {}
_bookings_lock = Lock()


def create_booking(practitioner: Practitioner, slot_start: datetime) -> Booking:
    """Crée une demande éphémère; aucune information patient n'est conservée."""
    booking = Booking(
        id=uuid4().hex,
        practitioner=practitioner,
        slot_start=slot_start,
        automation_events=[
            _automation_event("push_email", 0, "simulated"),
            _automation_event("sla_scheduled", 10, "scheduled"),
        ],
    )
    with _bookings_lock:
        _bookings[booking.id] = booking
    return booking


def get_booking(booking_id: str) -> Booking | None:
    with _bookings_lock:
        return _bookings.get(booking_id)


def escalate_booking(booking_id: str) -> Booking | None:
    with _bookings_lock:
        booking = _bookings.get(booking_id)
        if (
            booking is None
            or booking.status != "pending"
            or booking.escalated
        ):
            return None
        booking.escalated = True
        booking.automation_events.extend(
            [
                _automation_event(
                    "whatsapp_business",
                    10,
                    "simulated",
                    booking.practitioner.phone,
                ),
                _automation_event(
                    "automated_voice_call",
                    10,
                    "simulated",
                    booking.practitioner.phone,
                ),
            ]
        )
        return booking


def respond_to_booking(booking_id: str, decision: str) -> Booking | None:
    with _bookings_lock:
        booking = _bookings.get(booking_id)
        if booking is None or booking.status != "pending":
            return None
        booking.status = decision
        return booking
