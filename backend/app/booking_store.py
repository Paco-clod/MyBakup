"""Stockage éphémère des demandes de confirmation de démonstration."""

from dataclasses import dataclass
from datetime import datetime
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


_bookings: dict[str, Booking] = {}
_bookings_lock = Lock()


def create_booking(practitioner: Practitioner, slot_start: datetime) -> Booking:
    """Crée une demande éphémère; aucune information patient n'est conservée."""
    booking = Booking(
        id=uuid4().hex,
        practitioner=practitioner,
        slot_start=slot_start,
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
        return booking


def respond_to_booking(booking_id: str, decision: str) -> Booking | None:
    with _bookings_lock:
        booking = _bookings.get(booking_id)
        if booking is None or booking.status != "pending":
            return None
        booking.status = decision
        return booking
