"""Chargement centralisé des référentiels YAML."""

import unicodedata
from pathlib import Path
from typing import Any

import yaml

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "referentials"
PARIS_AREA_CITIES = ("Pontoise", "Cergy")


def load_yaml(name: str) -> Any:
    """Charge un fichier YAML et conserve les valeurs métier hors du code Python."""
    with (DATA_DIR / name).open("r", encoding="utf-8") as source:
        return yaml.safe_load(source)


def load_cities() -> dict[str, dict[str, Any]]:
    return load_yaml("cities.yaml")


def load_languages() -> list[str]:
    return load_yaml("languages.yaml")


def load_specialties() -> list[str]:
    return load_yaml("specialties.yaml")


def load_motif_specialties() -> dict[str, list[str]]:
    return load_yaml("motif_specialty.yaml")


def resolve_covered_location(
    city: str | None,
    country: str | None = None,
    context: str = "",
) -> tuple[str | None, str | None, str | None]:
    """Maps nearby French communes to Paris while preserving their display area."""
    if not city:
        return city, country, None

    def normalized(value: str) -> str:
        decomposed = unicodedata.normalize("NFD", value)
        return "".join(char for char in decomposed if not unicodedata.combining(char)).casefold()

    cities = load_cities()
    city_key = normalized(city)
    for covered_city, details in cities.items():
        aliases = [covered_city, *details.get("aliases", [])]
        if city_key in {normalized(alias) for alias in aliases}:
            return covered_city, str(details["country"]), None

    context_normalized = normalized(f"{city} {country or ''} {context}")
    country_is_france = normalized(country or "") in {"france", "fr"}
    is_french_region = (
        "france" in context_normalized
        or "ile de france" in context_normalized
        or "idf" in context_normalized.split()
    )
    suburb = next(
        (name for name in PARIS_AREA_CITIES if normalized(name) == city_key),
        None,
    )
    if suburb or country_is_france or is_french_region:
        paris = next(name for name, details in cities.items() if name == "Paris")
        service_area = f"{suburb or city} / Paris" if (suburb or city_key != "paris") else None
        return paris, str(cities[paris]["country"]), service_area

    return city, country, None
