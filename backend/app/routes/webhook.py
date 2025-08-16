from fastapi import APIRouter, Request, HTTPException, Response, Query, Depends
import logging
from typing import Optional
from sqlalchemy.orm import Session, joinedload
from ..config import settings
from ..schemas import WebhookPayload
from ..db import get_db
from .. import models

router = APIRouter()

@router.get("/webhook/whatsapp")
async def verify_webhook(
    hub_mode: Optional[str] = Query(None, alias="hub.mode"),
    hub_challenge: Optional[str] = Query(None, alias="hub.challenge"),
    hub_verify_token: Optional[str] = Query(None, alias="hub.verify_token")
):
    if hub_mode == "subscribe" and hub_challenge:
        if hub_verify_token == settings.WA_VERIFY_TOKEN:
            logging.info("Webhook verified")
            return Response(content=hub_challenge, media_type="text/plain")
        else:
            raise HTTPException(status_code=403, detail="Verification token mismatch")
    raise HTTPException(status_code=400, detail="Invalid verification request")

@router.post("/webhook/whatsapp")
async def whatsapp_webhook(payload: WebhookPayload, db: Session = Depends(get_db)):
    # Log raw payload for debugging
    logging.info("Webhook payload: %s", payload.model_dump_json())

    def update_message_aggregate(scheduled_message_id: int):
        sm = (
            db.query(models.ScheduledMessage)
            .options(joinedload(models.ScheduledMessage.recipients))
            .filter(models.ScheduledMessage.id == scheduled_message_id)
            .first()
        )
        if not sm:
            return
        # If any failed -> failed; else if all in sent/delivered/read -> sent; else keep scheduled/sending
        statuses = [r.status for r in sm.recipients]
        if all(s in ("sent", "delivered", "read") for s in statuses):
            sm.status = "sent"
        elif all(s == "failed" for s in statuses):
            # if all failed and all were cancelled-by-user mark message as cancelled
            all_cancelled = all(
                (r.last_error or "").lower().startswith("cancelled by user")
                for r in sm.recipients
            )
            sm.status = "cancelled" if all_cancelled else "failed"
        db.add(sm)
        db.commit()

    # Process statuses (Meta usually sends change.field == "messages", and value.statuses inside)
    for entry in payload.entry:
        for change in entry.changes:
            if change.value.statuses:
                for status_update in change.value.statuses:
                    logging.info(
                        "Webhook status: id=%s status=%s to=%s",
                        status_update.id,
                        status_update.status,
                        status_update.recipient_id,
                    )
                    # Find ScheduledMessageRecipient by wa_message_id and update its status
                    rec = (
                        db.query(models.ScheduledMessageRecipient)
                        .filter(models.ScheduledMessageRecipient.wa_message_id == status_update.id)
                        .first()
                    )
                    if rec:
                        new_status = status_update.status.lower()
                        # Map to our allowed statuses
                        allowed = {"sent", "delivered", "read", "failed"}
                        if new_status not in allowed:
                            # Unknown status: keep previous, continue
                            continue
                        rec.status = new_status
                        if status_update.errors:
                            rec.last_error = str(status_update.errors)
                        db.add(rec)
                        db.commit()
                        update_message_aggregate(rec.scheduled_message_id)
            if change.value.messages:
                # Handle incoming messages (e.g., replies) – optional logging
                for message in change.value.messages:
                    logging.info(
                        "Incoming message from %s: %s",
                        message.get('from'),
                        message.get('text', {}).get('body'),
                    )
    return {"status": "ok"}
