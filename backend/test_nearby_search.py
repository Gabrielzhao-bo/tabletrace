import httpx
from fastapi.testclient import TestClient

import main

client = TestClient(main.app)


def test_nearby_search_enforces_the_five_minute_boundary(monkeypatch):
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "test-key")

    def fake_google_search(url, *, headers, json, timeout):
        assert url == "https://places.googleapis.com/v1/places:searchNearby"
        assert json["routingParameters"]["travelMode"] == "WALK"
        assert "routingSummaries" in headers["X-Goog-FieldMask"]

        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "places": [
                    {"displayName": {"text": "At the limit"}},
                    {"displayName": {"text": "Two seconds over"}},
                    {"displayName": {"text": "No walking route"}},
                    {"displayName": {"text": "Closest restaurant"}},
                ],
                "routingSummaries": [
                    {"legs": [{"duration": "300s"}]},
                    {"legs": [{"duration": "302s"}]},
                    {},
                    {"legs": [{"duration": "150s"}]},
                ],
            },
        )

    monkeypatch.setattr(main.httpx, "post", fake_google_search)

    response = client.get(
        "/api/nearby-restaurants",
        params={"max_walk_minutes": 5},
    )

    assert response.status_code == 200
    result = response.json()

    assert result["candidate_count"] == 4
    assert result["unknown_route_count"] == 1
    assert [
        (restaurant["name"], restaurant["walk_seconds"])
        for restaurant in result["restaurants"]
    ] == [
        ("Closest restaurant", 150),
        ("At the limit", 300),
    ]