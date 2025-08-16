from fastapi import APIRouter, Depends, HTTPException
import logging
from sqlalchemy.orm import Session, joinedload
from typing import List, Optional
from datetime import datetime
from dateutil.tz import gettz

from ..db import get_db
from .. import models
from ..scheduler import scheduler
from ..config import settings

router = APIRouter()


def _job_id(scheduled_message_id: int, recipient_id: int) -> str:
    return f"msg_{scheduled_message_id}_rec_{recipient_id}"


@router.get(
    "/jobs",
    summary="List pending jobs",
    description="Lists pending recipients as logical jobs with next run time (if present in scheduler).",
)
def list_pending_jobs(db: Session = Depends(get_db)):
    """List pending recipients as scheduler jobs with metadata."""
    messages = (
        db.query(models.ScheduledMessage)
        .options(
            joinedload(models.ScheduledMessage.recipients).joinedload(
                models.ScheduledMessageRecipient.contact
            )
        )
        .filter(models.ScheduledMessage.status == "scheduled")
        .all()
    )
    results = []
    for sm in messages:
        for rec in sm.recipients:
            if rec.status != "pending":
                continue
            jid = _job_id(sm.id, rec.id)
            job = scheduler.get_job(jid)
            next_run = job.next_run_time.isoformat() if job and job.next_run_time else None
            results.append(
                {
                    "job_id": jid,
                    "scheduled_message_id": sm.id,
                    "recipient_id": rec.id,
                    "contact": {"id": rec.contact.id, "name": rec.contact.name, "phone_e164": rec.contact.phone_e164},
                    "send_at_utc": sm.send_at_utc.isoformat() if sm.send_at_utc else None,
                    "next_run_time": next_run,
                    "in_scheduler": job is not None,
                    "status": rec.status,
                }
            )
    return {"count": len(results), "jobs": results}


@router.delete(
    "/jobs/{scheduled_message_id}/{recipient_id}",
    summary="Cancel a pending recipient",
    description="Cancels a pending recipient job, removes it from the scheduler and marks recipient as failed (cancelled by user).",
)
def cancel_recipient_job(scheduled_message_id: int, recipient_id: int, db: Session = Depends(get_db)):
    rec = (
        db.query(models.ScheduledMessageRecipient)
        .filter(
            models.ScheduledMessageRecipient.id == recipient_id,
            models.ScheduledMessageRecipient.scheduled_message_id == scheduled_message_id,
        )
        .first()
    )
    if not rec:
        raise HTTPException(status_code=404, detail="Recipient not found for this message")

    # Mark as failed-cancelled so sync won't recreate
    rec.status = "failed"
    rec.last_error = "cancelled by user"
    db.add(rec)
    db.commit()

    jid = _job_id(scheduled_message_id, recipient_id)
    try:
        scheduler.remove_job(jid)
        removed = True
    except Exception:
        removed = False
    return {"job_id": jid, "removed": removed, "recipient_status": rec.status}


@router.delete(
    "/jobs/{scheduled_message_id}",
    summary="Cancel all pending recipients of a message",
    description="Cancels all pending recipients in a scheduled message and removes their jobs.",
)
def cancel_all_pending_jobs(scheduled_message_id: int, db: Session = Depends(get_db)):
    """Cancel all pending recipients for a scheduled message and remove their jobs."""
    sm = (
        db.query(models.ScheduledMessage)
        .options(
            joinedload(models.ScheduledMessage.recipients).joinedload(
                models.ScheduledMessageRecipient.contact
            )
        )
        .filter(models.ScheduledMessage.id == scheduled_message_id)
        .first()
    )
    if not sm:
        raise HTTPException(status_code=404, detail="Scheduled message not found")

    cancelled = 0
    for rec in sm.recipients:
        if rec.status != "pending":
            continue
        rec.status = "failed"
        rec.last_error = "cancelled by user"
        db.add(rec)
        jid = _job_id(sm.id, rec.id)
        try:
            scheduler.remove_job(jid)
        except Exception:
            pass
        cancelled += 1
    db.commit()

    # Update aggregate status if everything is now non-pending
    remaining_pending = any(r.status == "pending" for r in sm.recipients)
    if not remaining_pending:
        # If all failed with cancelled marker → mark message cancelled
        all_failed = all(r.status == "failed" for r in sm.recipients)
        all_cancelled = all(
            (r.last_error or "").lower().startswith("cancelled by user") if r.status == "failed" else False
            for r in sm.recipients
        ) if sm.recipients else False
        if all_failed and all_cancelled:
            sm.status = "cancelled"
        elif all_failed:
            sm.status = "failed"
        db.add(sm)
        db.commit()

    return {"scheduled_message_id": sm.id, "cancelled": cancelled}


@router.post("/jobs/{scheduled_message_id}/send_now")
def send_now(scheduled_message_id: int, db: Session = Depends(get_db)):
    """Immediately enqueue jobs (run in a few seconds) for all pending recipients of a scheduled message."""
    from datetime import datetime, timezone, timedelta

    sm = (
        db.query(models.ScheduledMessage)
        .options(
            joinedload(models.ScheduledMessage.recipients).joinedload(
                models.ScheduledMessageRecipient.contact
            )
        )
        .filter(models.ScheduledMessage.id == scheduled_message_id)
        .first()
    )
    if not sm:
        raise HTTPException(status_code=404, detail="Scheduled message not found")

    run_at = datetime.now(timezone.utc) + timedelta(seconds=3)
    enqueued = []
    for rec in sm.recipients:
        if rec.status != "pending":
            continue
        jid = _job_id(sm.id, rec.id)
        try:
            scheduler.remove_job(jid)
        except Exception:
            pass
        logging.info(
            "API send_now enqueue | job_id=%s run_at_utc=%s to=%s",
            jid,
            run_at.isoformat(),
            rec.contact.phone_e164,
        )
        scheduler.add_job(
            "app.routes.schedules:send_scheduled_message_job",
            "date",
            run_date=run_at,
            args=[sm.id, rec.id, sm.content, rec.contact.phone_e164, settings.DATABASE_URL],
            id=jid,
            replace_existing=True,
        )
        enqueued.append(jid)
    if not enqueued:
        logging.info("API send_now noop | scheduled_message_id=%s (no pending recipients)", sm.id)
        raise HTTPException(status_code=400, detail="No pending recipients to send now")
    return {"scheduled_message_id": sm.id, "enqueued": enqueued, "run_at": run_at.isoformat()}


class RescheduleBody:
    send_at_local: Optional[datetime] = None
    timezone: Optional[str] = None
    send_at_utc: Optional[datetime] = None


@router.post("/jobs/{scheduled_message_id}/reschedule")
def reschedule_message(
    scheduled_message_id: int,
    body: dict,
    db: Session = Depends(get_db),
):
    """
    Reschedule a ScheduledMessage to a new time and replace jobs for all pending recipients.
    Body accepts either {send_at_local, timezone} or {send_at_utc}.
    """
    sm = (
        db.query(models.ScheduledMessage)
        .options(
            joinedload(models.ScheduledMessage.recipients).joinedload(
                models.ScheduledMessageRecipient.contact
            )
        )
        .filter(models.ScheduledMessage.id == scheduled_message_id)
        .first()
    )
    if not sm:
        raise HTTPException(status_code=404, detail="Scheduled message not found")

    new_send_at_utc: Optional[datetime] = None
    if body.get("send_at_utc"):
        new_send_at_utc = datetime.fromisoformat(body["send_at_utc"])  # must be ISO with tz or Z
    else:
        if not body.get("send_at_local") or not body.get("timezone"):
            raise HTTPException(status_code=400, detail="Provide send_at_utc or send_at_local + timezone")
        local_tz = gettz(body["timezone"])
        if local_tz is None:
            raise HTTPException(status_code=400, detail=f"Invalid timezone: {body['timezone']}")
        send_at_local = datetime.fromisoformat(body["send_at_local"]).replace(tzinfo=local_tz)
        new_send_at_utc = send_at_local.astimezone(gettz("UTC"))

    # Update message time
    sm.send_at_utc = new_send_at_utc
    db.add(sm)
    db.commit()
    db.refresh(sm)

    # Remove and recreate jobs for pending recipients
    for rec in sm.recipients:
        if rec.status != "pending":
            continue
        jid = _job_id(sm.id, rec.id)
        try:
            scheduler.remove_job(jid)
        except Exception:
            pass
        scheduler.add_job(
            # same function signature as creation
            "app.routes.schedules:send_scheduled_message_job",
            "date",
            run_date=new_send_at_utc,
            args=[sm.id, rec.id, sm.content, rec.contact.phone_e164, settings.DATABASE_URL],
            id=jid,
            replace_existing=True,
        )
    return {
        "scheduled_message_id": sm.id,
        "send_at_utc": sm.send_at_utc.isoformat(),
        "updated_jobs": [
            _job_id(sm.id, rec.id)
            for rec in sm.recipients
            if rec.status == "pending"
        ],
    }
