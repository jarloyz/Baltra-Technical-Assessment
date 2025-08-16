from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional
from .. import models, schemas
from ..db import get_db


def normalize_phone(phone: str) -> str:
    """Strip leading '+' and all non-digits; return digits-only E.164 without plus."""
    digits = ''.join(ch for ch in phone if ch.isdigit())
    if not (10 <= len(digits) <= 15):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid phone length; expected 10-15 digits")
    return digits

router = APIRouter()

@router.post(
    "/contacts",
    response_model=schemas.ContactResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create contact",
    description="Creates a contact. Phone accepts optional '+' but will be stored normalized (digits only).",
)
def create_contact(contact: schemas.ContactCreate, db: Session = Depends(get_db)):
    phone = normalize_phone(contact.phone_e164)
    # Enforce uniqueness on normalized phone
    existing = db.query(models.Contact).filter(models.Contact.phone_e164 == phone).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Phone already exists")
    db_contact = models.Contact(name=contact.name, phone_e164=phone)
    db.add(db_contact)
    db.commit()
    db.refresh(db_contact)
    return db_contact

@router.get(
    "/contacts",
    response_model=List[schemas.ContactResponse],
    summary="List contacts",
)
def get_contacts(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    contacts = db.query(models.Contact).offset(skip).limit(limit).all()
    return contacts


@router.put(
    "/contacts/{contact_id}",
    response_model=schemas.ContactResponse,
    summary="Update contact (replace)",
    description="Replaces name and phone. Phone is normalized to digits-only and must be unique.",
)
def update_contact(contact_id: int, contact: schemas.ContactCreate, db: Session = Depends(get_db)):
    db_contact = db.query(models.Contact).filter(models.Contact.id == contact_id).first()
    if not db_contact:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found")
    phone = normalize_phone(contact.phone_e164)
    # Check uniqueness for other contacts
    exists = db.query(models.Contact).filter(models.Contact.phone_e164 == phone, models.Contact.id != contact_id).first()
    if exists:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Phone already in use by another contact")
    db_contact.name = contact.name
    db_contact.phone_e164 = phone
    db.add(db_contact)
    db.commit()
    db.refresh(db_contact)
    return db_contact


@router.patch(
    "/contacts/{contact_id}",
    response_model=schemas.ContactResponse,
    summary="Update contact (partial)",
    description="Updates name and/or phone via JSON body. Phone is normalized to digits-only and must be unique.",
)
def patch_contact(contact_id: int, payload: schemas.ContactUpdate, db: Session = Depends(get_db)):
    db_contact = db.query(models.Contact).filter(models.Contact.id == contact_id).first()
    if not db_contact:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Contact not found")
    if payload.name is not None:
        db_contact.name = payload.name
    if payload.phone_e164 is not None:
        phone = normalize_phone(payload.phone_e164)
        exists = db.query(models.Contact).filter(models.Contact.phone_e164 == phone, models.Contact.id != contact_id).first()
        if exists:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Phone already in use by another contact")
        db_contact.phone_e164 = phone
    db.add(db_contact)
    db.commit()
    db.refresh(db_contact)
    return db_contact
