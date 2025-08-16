from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session, joinedload
from typing import List, Optional
from .. import models, schemas
from ..db import get_db

router = APIRouter()

@router.post("/groups", response_model=schemas.GroupResponse, status_code=status.HTTP_201_CREATED)
def create_group(group: schemas.GroupCreate, db: Session = Depends(get_db)):
    db_group = models.Group(name=group.name)
    db.add(db_group)
    db.commit()
    db.refresh(db_group)

    if group.contact_ids:
        contacts = db.query(models.Contact).filter(models.Contact.id.in_(group.contact_ids)).all()
        if len(contacts) != len(group.contact_ids):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="One or more contacts not found")
        db_group.contacts.extend(contacts)
        db.commit()
        db.refresh(db_group)
    return db_group

@router.get("/groups", response_model=List[schemas.GroupResponse])
def get_groups(
    include: Optional[str] = Query(None, alias="include"),
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    query = db.query(models.Group)
    include_contacts = False
    if include is not None:
        include_contacts = include.lower() in {"contacts", "true", "1", "yes"}
    if include_contacts:
        query = query.options(joinedload(models.Group.contacts))
    groups = query.offset(skip).limit(limit).all()
    return groups
