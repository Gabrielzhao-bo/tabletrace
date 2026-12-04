from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_filter_then_rank_excludes_the_23_minute_restaurant():
    response = client.get(
        "/api/compare",
        params={"max_walk_minutes": 15, "vegetarian_only": True},
    )
    assert response.status_code == 200
    result = response.json()

    first_baseline = result["baseline"][0]
    assert first_baseline["name"] == "Juniper Room"
    assert first_baseline["walk_minutes"] == 23
    assert first_baseline["violations"]

    assert [row["name"] for row in result["filtered"]] == [
        "Olive & Oak",
        "Fern Table",
    ]
    assert all(
        row["walk_minutes"] <= 15 and row["vegetarian"]
        for row in result["filtered"]
    )


def test_five_minute_limit_returns_no_matches():
    response = client.get(
        "/api/compare",
        params={"max_walk_minutes": 5, "vegetarian_only": True},
    )
    assert response.status_code == 200
    assert response.json()["filtered"] == []


def test_vegetarian_requirement_changes_results():
    response = client.get(
        "/api/compare",
        params={"max_walk_minutes": 15, "vegetarian_only": False},
    )
    assert response.status_code == 200
    assert "Mercer Kitchen" in [
        row["name"] for row in response.json()["filtered"]
    ]