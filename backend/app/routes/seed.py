from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from ..db import get_db
from .. import models

router = APIRouter()


@router.post("/seed")
def seed_demo_data(db: Session = Depends(get_db)):
    # Contacts (idempotent by phone)
    contacts_data = [
        {"name": "Tomas", "phone_e164": "+16505165164"},
        {"name": "Ana", "phone_e164": "+15550000001"},
        {"name": "Luis", "phone_e164": "+15550000002"},
        {"name": "Marta", "phone_e164": "+15550000003"},
        {"name": "Sofia", "phone_e164": "+15550000004"},
    ]
    created_contacts = []
    for c in contacts_data:
        existing = db.query(models.Contact).filter(models.Contact.phone_e164 == c["phone_e164"]).first()
        if existing:
            created_contacts.append(existing)
        else:
            newc = models.Contact(name=c["name"], phone_e164=c["phone_e164"])
            db.add(newc)
            db.commit()
            db.refresh(newc)
            created_contacts.append(newc)

    # Groups (idempotent by name)
    group_names = ["Marketing", "Clientes Beta", "Soporte"]
    created_groups = []
    for name in group_names:
        g = db.query(models.Group).filter(models.Group.name == name).first()
        if not g:
            g = models.Group(name=name)
            db.add(g)
            db.commit()
            db.refresh(g)
        created_groups.append(g)

    # Assign contacts to groups
    # - Clientes Beta: Tomas + Ana
    # - Marketing: Ana + Luis + Marta
    # - Soporte: Sofia
    by_name = {c.name: c for c in created_contacts}

    mapping = {
        "Clientes Beta": [by_name.get("Tomas"), by_name.get("Ana")],
        "Marketing": [by_name.get("Ana"), by_name.get("Luis"), by_name.get("Marta")],
        "Soporte": [by_name.get("Sofia")],
    }

    for g in created_groups:
        desired = [c for c in mapping.get(g.name, []) if c is not None]
        # Add missing contacts to this group's collection
        current_ids = {c.id for c in g.contacts}
        for c in desired:
            if c.id not in current_ids:
                g.contacts.append(c)
        db.add(g)
        db.commit()
        db.refresh(g)

    return {
        "contacts": [{"id": c.id, "name": c.name, "phone_e164": c.phone_e164} for c in created_contacts],
        "groups": [{"id": g.id, "name": g.name, "contacts": [c.id for c in g.contacts]} for g in created_groups],
    }

