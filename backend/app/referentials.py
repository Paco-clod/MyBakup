"""Chargement centralisé des référentiels YAML."""

from pathlib import Path
from typing import Any

import yaml

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "referentials"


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
