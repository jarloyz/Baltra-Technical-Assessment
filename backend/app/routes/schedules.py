from fastapi import APIRouter, Depends, HTTPException, status
import logging
from datetime import datetime, timezone
from sqlalchemy.orm import Session, joinedload
from datetime import datetime
from dateutil.tz import gettz
from typing import List, Optional
from .. import models, schemas
from ..db import get_db
from ..scheduler import scheduler
from ..whatsapp import send_text # Changed from send_whatsapp_message

router = APIRouter()

async def send_scheduled_message_job(
    scheduled_message_id: int,
    recipient_id: int,
    content: str,
    phone_e164: str,
    db_url: str # Pass DB URL to create session in worker
):
    # This function runs in the APScheduler worker process
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from ..models import ScheduledMessageRecipient, ScheduledMessage # Import models here for worker context

    engine = create_engine(db_url)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    try:
        # Trace: job is starting
        logging.info(
            "Job start | scheduled_message_id=%s recipient_id=%s to=%s now_utc=%s",
            scheduled_message_id,
            recipient_id,
            phone_e164,
            datetime.now(timezone.utc).isoformat(),
        )
        # Idempotence: if already processed, skip sending
        recipient = db.query(ScheduledMessageRecipient).filter(ScheduledMessageRecipient.id == recipient_id).first()
        if recipient and recipient.status in ("sent", "delivered", "read"):
            print(f"Recipient {recipient_id} already {recipient.status}; skipping send.")
            return

        success, wa_message_id, error = await send_text(phone_e164, content)

        recipient = db.query(ScheduledMessageRecipient).filter(ScheduledMessageRecipient.id == recipient_id).first()
        if recipient:
            if success:
                recipient.status = "sent"
                recipient.wa_message_id = wa_message_id
            else:
                recipient.status = "failed"
                recipient.last_error = error
            db.add(recipient)
            db.commit()
            db.refresh(recipient)

            # Log final outcome for this recipient
            if success:
                logging.info(
                    "Scheduled send OK | scheduled_message_id=%s recipient_id=%s to=%s wa_message_id=%s",
                    scheduled_message_id,
                    recipient_id,
                    phone_e164,
                    wa_message_id,
                )
            else:
                logging.error(
                    "Scheduled send FAILED | scheduled_message_id=%s recipient_id=%s to=%s error=%s",
                    scheduled_message_id,
                    recipient_id,
                    phone_e164,
                    (error or "unknown"),
                )

            # Check if all recipients for this message are processed
            scheduled_message = db.query(ScheduledMessage).filter(ScheduledMessage.id == scheduled_message_id).options(joinedload(ScheduledMessage.recipients)).first()
            if scheduled_message:
                all_processed = all(r.status in ["sent", "delivered", "read", "failed"] for r in scheduled_message.recipients)
                if all_processed:
                    if all(r.status in ["sent", "delivered", "read"] for r in scheduled_message.recipients):
                        scheduled_message.status = "sent"
                    else:
                        # Detect if all failures were user-cancelled
                        all_failed = all(r.status == "failed" for r in scheduled_message.recipients)
                        all_cancelled = all(
                            (r.last_error or "").lower().startswith("cancelled by user") if r.status == "failed" else False
                            for r in scheduled_message.recipients
                        )
                        scheduled_message.status = "cancelled" if all_failed and all_cancelled else "failed"
                    db.add(scheduled_message)
                    db.commit()
    except Exception as e:
        logging.exception(f"Error in send_scheduled_message_job for recipient {recipient_id}: {e}")
        # Optionally update recipient status to failed here as well
    finally:
        db.close()


@router.post("/schedules", response_model=schemas.ScheduledMessageResponse, status_code=status.HTTP_201_CREATED)
async def create_scheduled_message(
    schedule_data: schemas.ScheduledMessageCreate,
    db: Session = Depends(get_db)
):
    # Convert local time + timezone to UTC
    try:
        local_tz = gettz(schedule_data.timezone)
        if local_tz is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid timezone: {schedule_data.timezone}")
        send_at_local_aware = schedule_data.send_at_local.replace(tzinfo=local_tz)
        send_at_utc = send_at_local_aware.astimezone(gettz("UTC"))
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Error processing timezone or time: {e}")

    # Create ScheduledMessage entry
    db_scheduled_message = models.ScheduledMessage(
        content=schedule_data.content,
        send_at_utc=send_at_utc,
        status="scheduled"
    )
    db.add(db_scheduled_message)
    db.flush() # Flush to get db_scheduled_message.id

    # Get unique contacts from the specified groups
    unique_contacts = set()
    for group_id in schedule_data.group_ids:
        group = db.query(models.Group).options(joinedload(models.Group.contacts)).filter(models.Group.id == group_id).first()
        if not group:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Group with ID {group_id} not found")
        for contact in group.contacts:
            unique_contacts.add(contact)

    if not unique_contacts:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No contacts found in the specified groups.")

    # Create ScheduledMessageRecipient entries and schedule jobs
    db_url = db.bind.url.__str__() # Get DB URL from current session
    for contact in unique_contacts:
        db_recipient = models.ScheduledMessageRecipient(
            scheduled_message_id=db_scheduled_message.id,
            contact_id=contact.id,
            status="pending"
        )
        db.add(db_recipient)
        db.flush() # Flush to get db_recipient.id

        # Schedule job for each recipient
        job_id = f"msg_{db_scheduled_message.id}_rec_{db_recipient.id}"
        logging.info(
            "Enqueue job | job_id=%s run_date_utc=%s to=%s",
            job_id,
            send_at_utc.isoformat(),
            contact.phone_e164,
        )
        scheduler.add_job(
            send_scheduled_message_job,
            'date',
            run_date=send_at_utc,
            args=[db_scheduled_message.id, db_recipient.id, db_scheduled_message.content, contact.phone_e164, db_url],
            id=job_id,
            misfire_grace_time=300 # align with defaults
        )

    db.commit()
    db.refresh(db_scheduled_message) # Refresh to load recipients

    return db_scheduled_message

@router.get("/schedules", response_model=List[schemas.ScheduledMessageResponse])
def get_scheduled_messages(
    skip: int = 0,
    limit: int = 100,
    status: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(models.ScheduledMessage).options(joinedload(models.ScheduledMessage.recipients).joinedload(models.ScheduledMessageRecipient.contact))
    if status:
        query = query.filter(models.ScheduledMessage.status == status)
    schedules = query.offset(skip).limit(limit).all()
    return schedules
