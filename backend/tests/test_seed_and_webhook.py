import os
from datetime import datetime, timedelta, timezone

# Use SQLite for tests before importing the app
os.environ["DATABASE_URL"] = "sqlite:///./test.db"

from fastapi.testclient import TestClient

from app.main import app  # noqa: E402
from app import models  # noqa: E402
from app.db import engine, SessionLocal  # noqa: E402


def setup_module(module):
    models.Base.metadata.create_all(bind=engine)


def test_seed_endpoint():
    with TestClient(app) as client:
        r = client.post("/api/seed")
        assert r.status_code == 200
        data = r.json()
        group_names = {g["name"] for g in data["groups"]}
        assert {"Marketing", "Clientes Beta", "Soporte"}.issubset(group_names)
        assert len(data["contacts"]) >= 5


def test_webhook_updates_recipient_and_message_status():
    with TestClient(app) as client:
        # Create minimal data
        contact = client.post(
            "/api/contacts",
            json={"name": "Webhook User", "phone_e164": "+19995550124"},
        ).json()
        group = client.post(
            "/api/groups",
            json={"name": "Webhook Group", "contact_ids": [contact["id"]]},
        ).json()
        send_at_local = (datetime.now(timezone.utc) + timedelta(minutes=2)).replace(microsecond=0).isoformat()
        schedule = client.post(
            "/api/schedules",
            json={
                "content": "Webhook test",
                "send_at_local": send_at_local,
                "timezone": "UTC",
                "group_ids": [group["id"]],
            },
        ).json()

        # Assign a wa_message_id to the only recipient
        rec_id = schedule["recipients"][0]["id"]
        db = SessionLocal()
        try:
            rec = db.query(models.ScheduledMessageRecipient).get(rec_id)
            rec.wa_message_id = "mock_msg_123"
            rec.status = "pending"
            db.add(rec)
            db.commit()
        finally:
            db.close()

        # Simulate webhook status update to "delivered"
        payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "test",
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "messaging_product": "whatsapp",
                                "statuses": [
                                    {
                                        "id": "mock_msg_123",
                                        "status": "delivered",
                                        "timestamp": "1700000000",
                                        "recipient_id": contact["phone_e164"],
                                    }
                                ],
                            },
                        }
                    ],
                }
            ],
        }
        r = client.post("/api/webhook/whatsapp", json=payload)
        assert r.status_code == 200

        # Verify DB statuses
        db = SessionLocal()
        try:
            rec = db.query(models.ScheduledMessageRecipient).get(rec_id)
            assert rec.status == "delivered"
            sm = db.query(models.ScheduledMessage).get(rec.scheduled_message_id)
            # With single recipient delivered, aggregate should be marked as sent
            assert sm.status == "sent"
        finally:
            db.close()

