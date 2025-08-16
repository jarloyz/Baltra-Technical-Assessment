import os
import json
from datetime import datetime, timedelta, timezone

# Use a local SQLite file DB for tests before importing the app
os.environ["DATABASE_URL"] = "sqlite:///./test.db"

from fastapi.testclient import TestClient

from app.main import app  # noqa: E402
from app import models  # noqa: E402
from app.db import engine  # noqa: E402


def setup_module(module):
    # Ensure tables exist in the SQLite test DB
    models.Base.metadata.create_all(bind=engine)


def test_health():
    with TestClient(app) as client:
        resp = client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


def test_contacts_groups_and_schedule(monkeypatch):
    # Patch scheduler.add_job to avoid real scheduling
    import app.routes.schedules as schedules_module

    calls = []

    class DummyScheduler:
        def add_job(self, *args, **kwargs):
            calls.append((args, kwargs))

    schedules_module.scheduler = DummyScheduler()

    with TestClient(app) as client:
        # Create contact
        contact_payload = {"name": "Test User", "phone_e164": "+19995550123"}
        r = client.post("/api/contacts", json=contact_payload)
        assert r.status_code == 201
        contact = r.json()
        assert contact["name"] == "Test User"
        assert contact["phone_e164"].startswith("+")

        # Create group with the contact
        group_payload = {"name": "Test Group", "contact_ids": [contact["id"]]}
        r = client.post("/api/groups", json=group_payload)
        assert r.status_code == 201
        group = r.json()
        assert group["name"] == "Test Group"
        assert len(group.get("contacts", [])) == 1

        # Schedule a message 2 minutes in the future (UTC)
        send_at_local = (datetime.now(timezone.utc) + timedelta(minutes=2)).replace(microsecond=0).isoformat()
        schedule_payload = {
            "content": "Hello from tests",
            "send_at_local": send_at_local,
            "timezone": "UTC",
            "group_ids": [group["id"]],
        }
        r = client.post("/api/schedules", json=schedule_payload)
        assert r.status_code == 201
        schedule = r.json()
        assert schedule["content"] == "Hello from tests"
        assert schedule["status"] == "scheduled"
        assert len(schedule.get("recipients", [])) == 1

        # Our dummy scheduler should have recorded one job
        assert len(calls) == 1

        # Basic GET lists
        r = client.get("/api/contacts")
        assert r.status_code == 200
        assert len(r.json()) >= 1

        r = client.get("/api/groups?include=contacts")
        assert r.status_code == 200
        groups = r.json()
        assert any(g["name"] == "Test Group" for g in groups)

        r = client.get("/api/schedules")
        assert r.status_code == 200
        assert len(r.json()) >= 1

