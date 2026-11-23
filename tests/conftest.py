from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from labops.config import Settings
from labops.main import create_app


@pytest.fixture
def client(tmp_path):
    settings = Settings(database_url="sqlite:///" + (tmp_path / "test.db").as_posix(),
        var_dir=tmp_path, seed_demo=True, auth_secret="test-secret-" * 5, ai_mode="offline")
    with TestClient(create_app(settings)) as client:
        yield client


def login(client, manager=False):
    result = client.post("/api/auth/login", json={"email": "meera@labops.demo" if manager else "aarav@labops.demo", "password": "labops-demo"})
    assert result.status_code == 200
    return {"Authorization": "Bearer " + result.json()["token"]}


def payload(**changes):
    result = {"message": "two microphones for a sheltered outdoor event", "starts_at": "2030-02-01T10:00:00+05:30",
        "ends_at": "2030-02-01T12:00:00+05:30", "items": [{"category": "microphone", "quantity": 2}],
        "environment": "outdoor", "weather": "dry_sheltered", "phantom_power": "unavailable"}
    result.update(changes)
    return result


def propose(client, data=None, key="test-request", headers=None, lab="music"):
    headers = headers or login(client)
    response = client.post("/api/labs/" + lab + "/requests", headers={**headers, "Idempotency-Key": key}, json=data or payload())
    assert response.status_code == 200, response.text
    return response.json()
