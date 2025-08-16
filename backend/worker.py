import asyncio
import logging
from datetime import datetime, timezone
from apscheduler.events import EVENT_JOB_EXECUTED, EVENT_JOB_ERROR
from app.scheduler import scheduler, job_defaults
from app.db import engine, Base
from app import models # Import models to ensure tables are created if not already
from app.config import settings
from sqlalchemy.orm import sessionmaker, joinedload
from app.routes.schedules import send_scheduled_message_job
from app.logging_config import setup_logging

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Ensure tables are created for APScheduler to use SQLAlchemyJobStore
Base.metadata.create_all(bind=engine)

def _job_listener(event):
    if event.exception:
        logging.error(
            "Job %s failed: %s", getattr(event, 'job_id', 'unknown'), getattr(event, 'exception', 'unknown')
        )
    else:
        logging.info("Job %s executed successfully", getattr(event, 'job_id', 'unknown'))


def sync_jobs_from_db():
    db = SessionLocal()
    try:
        now_utc = datetime.now(timezone.utc)
        logging.info("Sync jobs start | now_utc=%s", now_utc.isoformat())
        messages = (
            db.query(models.ScheduledMessage)
            .options(joinedload(models.ScheduledMessage.recipients).joinedload(models.ScheduledMessageRecipient.contact))
            .filter(models.ScheduledMessage.status == "scheduled")
            .all()
        )
        grace = int(job_defaults.get('misfire_grace_time', 300))
        for sm in messages:
            for rec in sm.recipients:
                if rec.status != "pending":
                    continue
                job_id = f"msg_{sm.id}_rec_{rec.id}"
                existing = scheduler.get_job(job_id)
                # Decide how to handle based on run time
                if sm.send_at_utc is None:
                    logging.warning("Sync skip (no send_at_utc) | job_id=%s", job_id)
                    continue
                delta = (now_utc - sm.send_at_utc).total_seconds()
                if delta < -1:  # future
                    if existing is None:
                        logging.info(
                            "Sync enqueue | job_id=%s run_date_utc=%s to=%s",
                            job_id,
                            sm.send_at_utc.isoformat(),
                            getattr(rec.contact, 'phone_e164', None),
                        )
                        scheduler.add_job(
                            send_scheduled_message_job,
                            "date",
                            run_date=sm.send_at_utc,
                            args=[sm.id, rec.id, sm.content, rec.contact.phone_e164, settings.DATABASE_URL],
                            id=job_id,
                        )
                    else:
                        logging.debug("Sync skip (already scheduled) | job_id=%s", job_id)
                elif 0 <= delta <= grace:
                    # within grace window: catch up now+1s
                    from datetime import timedelta
                    run_at = now_utc + timedelta(seconds=1)
                    logging.info(
                        "Sync catch-up within grace | job_id=%s was=%s now=%s",
                        job_id,
                        sm.send_at_utc.isoformat(),
                        run_at.isoformat(),
                    )
                    try:
                        if existing is not None:
                            scheduler.remove_job(job_id)
                    except Exception:
                        pass
                    scheduler.add_job(
                        send_scheduled_message_job,
                        "date",
                        run_date=run_at,
                        args=[sm.id, rec.id, sm.content, rec.contact.phone_e164, settings.DATABASE_URL],
                        id=job_id,
                        replace_existing=True,
                    )
                else:
                    # missed beyond grace: mark failed to avoid re-enqueue loop
                    rec.status = "failed"
                    rec.last_error = "missed schedule (past run time)"
                    db.add(rec)
                    logging.warning(
                        "Sync mark failed (missed) | job_id=%s sent_at=%s now=%s delta_s=%.0f",
                        job_id,
                        sm.send_at_utc.isoformat(),
                        now_utc.isoformat(),
                        delta,
                    )
            # After processing recipients of this message, update aggregate status if needed
            try:
                sm = (
                    db.query(models.ScheduledMessage)
                    .options(joinedload(models.ScheduledMessage.recipients))
                    .filter(models.ScheduledMessage.id == sm.id)
                    .first()
                )
                if sm:
                    statuses = [r.status for r in sm.recipients]
                    if all(s in ("sent", "delivered", "read") for s in statuses):
                        sm.status = "sent"
                    elif all(s == "failed" for s in statuses):
                        all_cancelled = all(
                            (r.last_error or "").lower().startswith("cancelled by user")
                            for r in sm.recipients
                        )
                        sm.status = "cancelled" if all_cancelled else "failed"
                    db.add(sm)
                db.commit()
            except Exception:
                db.rollback()
    finally:
        db.close()

async def main():
    setup_logging(service="worker")
    print("Starting APScheduler worker...")
    if not scheduler.running:
        # Attach listener for executed/errored jobs
        scheduler.add_listener(_job_listener, EVENT_JOB_EXECUTED | EVENT_JOB_ERROR)
        scheduler.start()
        # Add the periodic sync job
        scheduler.add_job(sync_jobs_from_db, "interval", seconds=10, id="sync_jobs_from_db", replace_existing=True)
    print("APScheduler worker started. Press Ctrl+C to exit.")
    try:
        # Keep the event loop running
        while True:
            await asyncio.sleep(1)
    except (KeyboardInterrupt, SystemExit):
        if scheduler.running:
            scheduler.shutdown()
        print("APScheduler worker shut down.")

if __name__ == "__main__":
    asyncio.run(main())
