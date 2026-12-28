from __future__ import annotations

from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def _sample_unit(name: str = "Obsidian Ram", color: str = "#D4AF37") -> dict:
    return {
        "name": name,
        "hp": 70,
        "atk": 14,
        "spd": 6,
        "rng": 1,
        "effect": "knockback",
        "archetype": "warrior",
        "primary_color": color,
    }


def test_health_and_terrain():
    index_res = client.get("/")
    assert index_res.status_code == 200
    assert "EREGION" in index_res.text

    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    t_res = client.get("/terrain?seed=42")
    assert t_res.status_code == 200
    body = t_res.json()
    assert body["seed"] == 42
    assert 2 <= len(body["terrain"]) <= 3


def test_battle_endpoint_and_validation():
    payload = {
        "unit1": _sample_unit("P1 Ram"),
        "unit2": _sample_unit("P2 Golem", "#56B4E9"),
        "p1_start": {"x": 1, "y": 2},
        "p2_start": {"x": 3, "y": 2},
        "seed": 42,
        "terrain": [{"x": 2, "y": 2, "type": "lava"}],
    }
    res = client.post("/battle", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert data["winner"] in ("p1", "p2", "draw")
    assert len(data["frames"]) >= 2

    # Invalid deployment column
    bad_payload = dict(payload, p1_start={"x": 2, "y": 2})
    bad_res = client.post("/battle", json=bad_payload)
    assert bad_res.status_code == 400

    # Pillar spawn rejected
    pillar_payload = dict(payload, terrain=[{"x": 1, "y": 2, "type": "pillar"}])
    pillar_res = client.post("/battle", json=pillar_payload)
    assert pillar_res.status_code == 400


def test_portrait_endpoint_graceful_fallback():
    res = client.post("/portrait", json={"name": "Fallback Test", "prompt": "test_fallback_no_key_or_offline"})
    assert res.status_code == 200
    body = res.json()
    assert "fallback" in body and "portrait_url" in body
