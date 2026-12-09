"""Application FastAPI du backend MyBakup."""

from datetime import datetime, time, timedelta
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.booking_store import (
    create_booking,
    escalate_booking,
    get_booking,
    respond_to_booking,
)
from app.config import settings
from app.intake.mistral_provider import MistralProvider
from app.intake.mock_provider import MOCK_TRANSLATIONS, MockProvider
from app.intake.service import (
    DELAY_PROMPTS,
    LANGUAGE_QUESTIONS,
    LANGUAGE_QUICK_REPLIES,
    LOCATION_QUESTIONS,
    LOCATION_QUICK_REPLIES,
    IntakeService,
)
from app.matching.engine import MatchingEngine
from app.practitioner_store import load_practitioners
from app.referentials import load_cities, resolve_covered_location
from app.schemas import (
    AppointmentSlot,
    BookingCreateRequest,
    BookingResponseRequest,
    GeoJSONFeature,
    GeoJSONFeatureCollection,
    GeoJSONPoint,
    IntakeRequest,
    IntakeResult,
    MatchRequest,
    MatchResult,
    Practitioner,
)

app = FastAPI(title="MyBakup Backend", version="0.1.0")
PUBLIC_DIR = Path(__file__).resolve().parents[2] / "public"
app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

provider_name = settings.intake_provider.lower()
if provider_name == "mistral" and settings.mistral_api_key:
    intake_provider = MistralProvider(
        api_key=settings.mistral_api_key,
        model=settings.mistral_model,
        timeout_seconds=settings.mistral_timeout_seconds,
        base_url=settings.mistral_base_url,
    )
else:
    intake_provider = MockProvider()
intake_service = IntakeService(intake_provider)
matching_engine = MatchingEngine()

COUNTRY_TIMEZONES = {
    "Allemagne": "Europe/Berlin",
    "Espagne": "Europe/Madrid",
    "France": "Europe/Paris",
    "Italie": "Europe/Rome",
    "Portugal": "Europe/Lisbon",
    "Qatar": "Asia/Qatar",
    "Royaume-Uni": "Europe/London",
}


def _canonical_city(value: str) -> str:
    cities = load_cities()
    normalized = value.casefold().strip()
    for city, details in cities.items():
        aliases = [city, *details.get("aliases", [])]
        if normalized in {alias.casefold().strip() for alias in aliases}:
            return city
    return value.strip()


def _nearest_referential_city(latitude: float, longitude: float) -> str:
    cities = load_cities()
    lat1, lon1 = radians(latitude), radians(longitude)

    def distance_km(city: dict[str, object]) -> float:
        lat2 = radians(float(city["latitude"]))
        lon2 = radians(float(city["longitude"]))
        delta_lat, delta_lon = lat2 - lat1, lon2 - lon1
        haversine = (
            sin(delta_lat / 2) ** 2
            + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
        )
        return 6371 * 2 * asin(sqrt(haversine))

    return min(cities, key=lambda city: distance_km(cities[city]))


async def reverse_geocode_location(latitude: float, longitude: float) -> dict[str, str]:
    """Reverse-geocode with Nominatim, using local city data if it is unavailable."""
    try:
        async with httpx.AsyncClient(
            timeout=4.0,
            headers={
                "User-Agent": "MyBakup/0.1 (https://github.com/Paco-clod/MyBakup)",
            },
        ) as client:
            response = await client.get(
                "https://nominatim.openstreetmap.org/reverse",
                params={
                    "format": "jsonv2",
                    "lat": latitude,
                    "lon": longitude,
                    "addressdetails": 1,
                },
            )
            response.raise_for_status()
            payload = response.json()
        if not isinstance(payload, dict):
            payload = {}
        address = payload.get("address", {})
        if not isinstance(address, dict):
            address = {}
        city_name = next(
            (
                address[key]
                for key in ("city", "town", "village", "municipality", "county")
                if address.get(key)
            ),
            None,
        )
        if city_name:
            address_text = str(payload.get("display_name", city_name))
            detected_country = str(address.get("country", ""))
            covered_city, country, service_area = resolve_covered_location(
                str(city_name), detected_country, address_text
            )
            return {
                "city": covered_city or _canonical_city(city_name),
                "detected_city": str(city_name),
                "address": address_text,
                "country": detected_country or country,
                "detected_country": detected_country,
                "service_area": service_area or "",
                "fallback": "false",
            }
    except (httpx.HTTPError, ValueError, TypeError):
        pass

    city = _nearest_referential_city(latitude, longitude)
    city_data = load_cities()[city]
    return {
        "city": city,
        "detected_city": city,
        "address": city,
        "country": str(city_data["country"]),
        "detected_country": str(city_data["country"]),
        "service_area": "",
        "fallback": "true",
    }


def available_appointment_slots(
    practitioner: Practitioner,
) -> list[AppointmentSlot]:
    """Construit deux créneaux fictifs à partir de la disponibilité de démonstration."""
    timezone_name = COUNTRY_TIMEZONES.get(practitioner.country, "UTC")
    try:
        local_now = datetime.now(ZoneInfo(timezone_name))
    except ZoneInfoNotFoundError:
        timezone_name = "UTC"
        local_now = datetime.now(ZoneInfo("UTC"))

    starts: list[datetime] = []
    for day_offset in range(3):
        if day_offset == 0 and not practitioner.availableToday:
            continue
        slot_day = local_now.date() + timedelta(days=day_offset)
        starts.extend(
            datetime.combine(slot_day, slot_time, tzinfo=local_now.tzinfo)
            for slot_time in (time(14, 30), time(16, 15))
            if datetime.combine(
                slot_day,
                slot_time,
                tzinfo=local_now.tzinfo,
            ) > local_now
        )
        if len(starts) >= 2:
            break
    return [
        AppointmentSlot(starts_at=start, timezone=timezone_name)
        for start in starts[:2]
    ]


def _patient_location_feature(request: IntakeResult) -> dict[str, object] | None:
    """Construit le point voyageur, en privilégiant la position GPS consentie."""
    city = request.location
    if not city:
        return None

    coordinates = request.gps_coords if request.location_source == "gps" else None
    source = "gps"
    if coordinates is None or not {"lat", "lon"} <= coordinates.keys():
        city_details = load_cities().get(city)
        if not city_details:
            return None
        coordinates = {
            "lat": float(city_details["latitude"]),
            "lon": float(city_details["longitude"]),
        }
        source = "city_center"

    latitude = float(coordinates["lat"])
    longitude = float(coordinates["lon"])
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
        return None
    return GeoJSONFeature(
        geometry=GeoJSONPoint(coordinates=(longitude, latitude)),
        properties={"city": city, "source": source},
    ).model_dump()


def _practitioner_feature_collection(
    results: list[MatchResult],
) -> dict[str, object]:
    features = []
    for match_result in results:
        practitioner = match_result.praticien
        features.append(
            GeoJSONFeature(
                geometry=GeoJSONPoint(
                    coordinates=(practitioner.longitude, practitioner.latitude)
                ),
                properties={
                    "id": practitioner.id,
                    "name": practitioner.name,
                    "specialty": practitioner.specialty,
                    "score": match_result.score,
                    "language": ", ".join(practitioner.languages),
                    "distanceKm": match_result.distanceKm,
                },
            )
        )
    return GeoJSONFeatureCollection(features=features).model_dump()


def _matching_coordinates(request: IntakeResult) -> tuple[float, float]:
    gps = request.gps_coords if request.location_source == "gps" else None
    if gps and {"lat", "lon"} <= gps.keys():
        latitude, longitude = float(gps["lat"]), float(gps["lon"])
        if -90 <= latitude <= 90 and -180 <= longitude <= 180:
            return latitude, longitude
    city = load_cities().get(request.location or "")
    if city:
        return float(city["latitude"]), float(city["longitude"])
    return 38.7223, -9.1393


def _rank_request(request: IntakeResult) -> tuple[list[MatchResult], bool]:
    results, expanded = matching_engine.rank(
        request,
        load_practitioners(),
        _matching_coordinates(request),
    )
    for result in results:
        result.available_slots = available_appointment_slots(result.praticien)
    return results, expanded


@app.post("/api/intake")
@app.post("/api/chat")
async def intake(payload: IntakeRequest) -> dict[str, object]:
    """Structure la demande et ajoute uniquement les questions non couvertes."""
    service = IntakeService(MockProvider()) if payload.eco_mode else intake_service
    result, emergency_numbers, observability = await service.process(
        payload.message,
        None if payload.reset else payload.request,
        reset=payload.reset,
        gps_verified=payload.gps_verified,
        gps_coords=payload.gps_coords or payload.coords,
        detected_city=payload.detected_city,
        detected_country=payload.detected_country,
        detected_address=payload.detected_address,
        interface_language=payload.interface_language,
    )
    detected_language = result.detected_language or "fr"
    language = (
        detected_language
        if detected_language in LOCATION_QUESTIONS
        else "en"
    )
    questions = {
        "location": LOCATION_QUESTIONS[language],
        "delay": DELAY_PROMPTS[language],
        "language": LANGUAGE_QUESTIONS[language],
    }
    missing_fields = list(result.missing_fields)
    preferred_field = {
        "delay_confirmation": "delay",
        "language_confirmation": "language",
        "location_confirmation": "location",
    }.get(str(observability.get("status", "")))
    if preferred_field is not None and preferred_field in missing_fields:
        missing_fields.remove(preferred_field)
        missing_fields.insert(0, preferred_field)
    missing_questions = [
        {
            "field": field,
            "question": (
                result.clarification_question
                if index == 0 and result.clarification_question
                else questions[field]
            ),
        }
        for index, field in enumerate(missing_fields)
    ]
    quick_replies = observability.get("quick_replies") or []
    if (
        result.status == "pending_context_switch"
        and observability.get("action") != "trigger_native_gps"
        and not quick_replies
    ):
        quick_replies = [
            "Oui, c'est pour un proche",
            "Non, c'est pour moi",
        ]
    elif "language" in result.missing_fields and not quick_replies:
        quick_replies = LANGUAGE_QUICK_REPLIES[language]
    elif "location" in result.missing_fields and not quick_replies:
        quick_replies = LOCATION_QUICK_REPLIES[language]

    recommended: list[MatchResult] = []
    if (
        not result.missing_fields
        and not result.emergency
        and not result.security_blocked
        and observability.get("status")
        not in {"destination_unavailable", "security_blocked", "pending_context_switch"}
    ):
        recommended, _ = _rank_request(result)

    return {
        "intake": result,
        "detected_language": result.detected_language,
        "missing_questions": missing_questions,
        "emergency_numbers": emergency_numbers,
        "observability": observability,
        "status": observability.get("status", "active"),
        "action": observability.get("action"),
        "quick_replies": quick_replies,
        "quick_reply_actions": observability.get("quick_reply_actions", []),
        "service_area": observability.get("service_area"),
        "chat_message": observability.get("chat_message"),
        "results_status_message": observability.get("results_status_message"),
        "practitioners": observability.get("practitioners"),
        "patient_location_geojson": (
            None
            if result.emergency or result.security_blocked
            else _patient_location_feature(result)
        ),
        "practitioners_geojson": _practitioner_feature_collection(recommended),
        "is_emergency": observability.get(
            "is_emergency",
            bool(result.emergency),
        ),
    }


@app.post("/api/match")
def match(payload: MatchRequest) -> dict[str, object]:
    """Classe les praticiens uniquement si la demande ne relève pas d'une urgence."""
    language = payload.request.detected_language or "fr"
    copy = MOCK_TRANSLATIONS.get(language, MOCK_TRANSLATIONS["en"])
    if payload.request.security_blocked or payload.request.status == "security_blocked":
        return {
            "emergency": False,
            "emergency_numbers": [],
            "results": [],
            "practitioners": [],
            "patient_location_geojson": None,
            "practitioners_geojson": _practitioner_feature_collection([]),
            "expanded": False,
            "chat_message": copy["gps_blocked"],
            "status": "security_blocked",
        }
    if payload.request.status == "destination_unavailable":
        return {
            "emergency": False,
            "emergency_numbers": [],
            "results": [],
            "practitioners": [],
            "patient_location_geojson": None,
            "practitioners_geojson": _practitioner_feature_collection([]),
            "expanded": False,
            "chat_message": (
                payload.request.information_message
                or copy["unsupported_destination"].format(
                    city=payload.request.location or ""
                )
            ),
            "status": "destination_unavailable",
        }
    if payload.request.emergency:
        cities = load_cities()
        emergency_numbers: list[str] = []
        if payload.request.location:
            emergency_numbers = cities.get(payload.request.location, {}).get(
                "emergency_numbers",
                [],
            )
        if not emergency_numbers and payload.request.country:
            emergency_numbers = next(
                (
                    details["emergency_numbers"]
                    for details in cities.values()
                    if details["country"] == payload.request.country
                ),
                [],
            )
        return {
            "emergency": True,
            "emergency_numbers": emergency_numbers,
            "results": [],
            "expanded": False,
            "practitioners": [],
            "patient_location_geojson": None,
            "practitioners_geojson": _practitioner_feature_collection([]),
            "is_emergency": True,
        }

    results, expanded = _rank_request(payload.request)
    is_complete = not payload.request.missing_fields
    chat_message = None
    if is_complete and not results:
        chat_message = payload.request.information_message or copy["no_results"]
    return {
        "emergency": False,
        "emergency_numbers": [],
        "results": results,
        "patient_location_geojson": _patient_location_feature(payload.request),
        "practitioners_geojson": _practitioner_feature_collection(results),
        "expanded": expanded,
        "is_complete": is_complete,
        "chat_message": chat_message,
    }


@app.post("/api/bookings", status_code=201)
def request_booking(payload: BookingCreateRequest) -> dict[str, object]:
    """Crée une demande de confirmation; aucun paiement n'est initié."""
    request = payload.request
    if request.security_blocked or request.emergency or request.status in {
        "security_blocked",
        "destination_unavailable",
    }:
        raise HTTPException(status_code=409, detail="This request cannot be booked")
    if request.missing_fields or not request.location:
        raise HTTPException(status_code=422, detail="Request is incomplete")

    practitioner = next(
        (
            item
            for item in load_practitioners()
            if item.id == payload.practitioner_id and item.active
        ),
        None,
    )
    if practitioner is None:
        raise HTTPException(status_code=404, detail="Practitioner not found")
    offered_slots = available_appointment_slots(practitioner)
    if payload.slot_start not in {slot.starts_at for slot in offered_slots}:
        raise HTTPException(status_code=409, detail="Appointment slot is no longer available")
    cities = load_cities()
    coordinates = (38.7223, -9.1393)
    if request.location in cities:
        city = cities[request.location]
        coordinates = (city["latitude"], city["longitude"])
    ranked, _ = matching_engine.rank(
        request,
        load_practitioners(),
        coordinates,
    )
    if not any(item.praticien.id == practitioner.id for item in ranked):
        raise HTTPException(status_code=409, detail="Practitioner is not a match")
    booking = create_booking(practitioner, payload.slot_start)
    return {
        "id": booking.id,
        "status": booking.status,
        "sla_minutes": 10,
        "payment_due": False,
        "practitioner": booking.practitioner,
        "slot_start": booking.slot_start,
        "automation_events": booking.automation_events,
        "dispatch_mode": "demo_simulation",
    }


@app.get("/api/bookings/{booking_id}")
def booking_status(booking_id: str) -> dict[str, object]:
    """Expose l'état et la timeline serveur de la réservation."""
    booking = get_booking(booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    return {
        "id": booking.id,
        "status": booking.status,
        "escalated": booking.escalated,
        "practitioner": booking.practitioner,
        "slot_start": booking.slot_start,
        "contact_phone": booking.practitioner.phone,
        "automation_events": booking.automation_events,
        "dispatch_mode": "demo_simulation",
    }


@app.post("/api/bookings/{booking_id}/escalate")
def escalate_booking_sla(booking_id: str) -> dict[str, object]:
    """Enregistre la relance WhatsApp Business et l'appel automatisé de démonstration."""
    booking = get_booking(booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    if booking.status != "pending" or booking.escalated:
        raise HTTPException(status_code=409, detail="Booking cannot be escalated")
    booking = escalate_booking(booking_id)
    if booking is None:
        raise HTTPException(status_code=409, detail="Booking cannot be escalated")
    return {
        "id": booking.id,
        "status": booking.status,
        "escalated": booking.escalated,
        "payment_due": False,
        "practitioner": booking.practitioner,
        "contact_phone": booking.practitioner.phone,
        "voice_language": booking.practitioner.languages[0]
        if booking.practitioner.languages
        else "en",
        "automation_events": booking.automation_events,
        "dispatch_mode": "demo_simulation",
    }


@app.post("/api/bookings/{booking_id}/response")
def answer_booking(
    booking_id: str,
    payload: BookingResponseRequest,
) -> dict[str, object]:
    """Enregistre la réponse simulée du praticien sans débiter le patient."""
    booking = get_booking(booking_id)
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking not found")
    if booking.status != "pending":
        raise HTTPException(status_code=409, detail="Booking is no longer pending")
    booking = respond_to_booking(booking_id, payload.decision)
    if booking is None:
        raise HTTPException(status_code=409, detail="Booking is no longer pending")
    return {
        "id": booking.id,
        "status": booking.status,
        "payment_due": False,
        "practitioner": booking.practitioner,
    }


@app.post("/api/reset")
def reset() -> dict[str, object]:
    """Réinitialise explicitement le contexte côté utilisateur."""
    return {"intake": IntakeResult(), "emergency": False}


@app.get("/api/practitioners", response_model=list[Practitioner])
def practitioners() -> list[Practitioner]:
    """Liste les données fictives disponibles pour démonstration."""
    return load_practitioners()


@app.get("/health")
def health() -> dict[str, str]:
    """Indique que le processus API répond."""
    return {"status": "ok"}


@app.get("/api/location/reverse-geocode")
async def reverse_geocode(
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
) -> dict[str, str]:
    """Converts browser coordinates to a readable place without storing them."""
    return await reverse_geocode_location(lat, lon)


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    """Expose le logo comme favicon sur les navigateurs qui le demandent."""
    return FileResponse(PUBLIC_DIR / "assets" / "mybakup_logo.png", media_type="image/png")


# Les fichiers statiques sont montés après les routes API afin qu'ils ne masquent aucune API.
app.mount("/", StaticFiles(directory=PUBLIC_DIR, html=True), name="public")
