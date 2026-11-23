from app.referentials import (
    load_cities,
    load_languages,
    load_motif_specialties,
    load_specialties,
)


def test_referentials_load_from_yaml() -> None:
    cities = load_cities()
    assert "Lisbonne" in cities
    assert cities["Lisbonne"]["country"] == "Portugal"
    assert "Français" in load_languages()
    assert "Pédiatre" in load_specialties()
    assert "Pédiatre" in load_motif_specialties()["Fièvre"]
