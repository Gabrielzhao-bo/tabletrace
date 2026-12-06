from fastapi.testclient import TestClient

import main


def test_saving_same_restaurant_twice_creates_one_record(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "SHORTLIST_DB", tmp_path / "shortlist.sqlite3")
    client = TestClient(main.app)
    payload = {"restaurant_id": "maple-counter"}

    first = client.post("/api/shortlist", json=payload)
    second = client.post("/api/shortlist", json=payload)
    shortlist = client.get("/api/shortlist")

    assert first.status_code == second.status_code == shortlist.status_code == 200
    assert first.json() == {"restaurant_id": "maple-counter", "created": True}
    assert second.json() == {"restaurant_id": "maple-counter", "created": False}
    assert shortlist.json() == {"restaurant_ids": ["maple-counter"]}