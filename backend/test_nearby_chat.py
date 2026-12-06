from types import SimpleNamespace

from fastapi.testclient import TestClient

import main


def test_cuisine_follow_up_passes_all_filters_to_search(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GOOGLE_MAPS_API_KEY", "test-key")

    def fake_completion(**request):
        system_message, user_message = request["messages"]
        assert '"cuisine":"korean"' in system_message["content"]
        assert '"max_walk_minutes":20' in system_message["content"]
        assert '"min_rating":4.3' in system_message["content"]
        assert user_message["content"] == "Make it Japanese."

        call = SimpleNamespace(
            type="function",
            function=SimpleNamespace(
                name="search_near_ohio_union",
                arguments=(
                    '{"intent":"search","max_walk_minutes":20,'
                    '"cuisine":"japanese","min_rating":4.3}'
                ),
            ),
        )
        return SimpleNamespace(
            model="test-model",
            choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[call]))],
        )

    def fake_openai(**kwargs):
        return SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(create=fake_completion),
            ),
        )

    def fake_nearby_search(*, max_walk_minutes, cuisine, min_rating):
        assert (max_walk_minutes, cuisine, min_rating) == (20, "japanese", 4.3)
        return {
            "origin": "Ohio Union",
            "max_walk_minutes": max_walk_minutes,
            "candidate_count": 0,
            "unknown_route_count": 0,
            "restaurants": [],
        }

    monkeypatch.setattr(main, "OpenAI", fake_openai)
    monkeypatch.setattr(main, "nearby_restaurants", fake_nearby_search)

    with TestClient(main.app) as client:
        response = client.post(
            "/api/agent/nearby-restaurants",
            json={
                "message": "Make it Japanese.",
                "previous_filters": {
                    "max_walk_minutes": 20,
                    "cuisine": "korean",
                    "min_rating": 4.3,
                },
            },
        )

    assert response.status_code == 200
    assert response.json()["applied_filters"] == {
        "max_walk_minutes": 20,
        "cuisine": "japanese",
        "min_rating": 4.3,
    }