from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_and_practitioner_routes() -> None:
    assert client.get("/health").json() == {"status": "ok"}
    response = client.get("/api/practitioners")
    assert response.status_code == 200
    assert len(response.json()) >= 80


def test_emergency_intake_returns_numbers_without_matching() -> None:
    response = client.post(
        "/api/intake",
        json={"message": "Douleur thoracique à Paris"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["intake"]["emergency"] is True
    assert "112" in body["emergency_numbers"]


def test_lea_scenario_top_pediatrician_after_delay_answer() -> None:
    first = client.post(
        "/api/intake",
        json={
            "message": (
                "Lisbonne : mon fils de 4 ans a de la fièvre, "
                "je parle français"
            )
        },
    ).json()["intake"]
    assert "delay" in first["missing_fields"]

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
