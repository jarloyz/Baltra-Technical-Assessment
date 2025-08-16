from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field
from dateutil.tz import gettz

class ContactBase(BaseModel):
    name: str
    # Allow optional leading '+' in input; we will normalize (strip '+') when storing
    phone_e164: str = Field(pattern=r"^\+?\d{10,15}$", description="Phone in E.164 digits (accepts optional leading +)")

class ContactCreate(ContactBase):
    pass

class ContactResponse(ContactBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class ContactUpdate(BaseModel):
    name: Optional[str] = None
    phone_e164: Optional[str] = Field(
        default=None,
        pattern=r"^\+?\d{10,15}$",
        description="Phone in E.164 digits (accepts optional leading +)",
    )

    class Config:
        json_schema_extra = {
            "example": {"name": "Nuevo Nombre", "phone_e164": "+529987049688"}
        }

class GroupBase(BaseModel):
    name: str

class GroupCreate(GroupBase):
    contact_ids: Optional[List[int]] = []

class GroupResponse(GroupBase):
    id: int
    created_at: datetime
    contacts: Optional[List[ContactResponse]] = []

    class Config:
        from_attributes = True

class ScheduledMessageBase(BaseModel):
    content: str

class ScheduledMessageCreate(ScheduledMessageBase):
    send_at_local: datetime
    timezone: str
    group_ids: List[int]

class ScheduledMessageRecipientResponse(BaseModel):
    id: int
    contact: ContactResponse
    wa_message_id: Optional[str] = None
    status: str
    last_error: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True

class ScheduledMessageResponse(ScheduledMessageBase):
    id: int
    send_at_utc: datetime
    status: str
    created_at: datetime
    recipients: List[ScheduledMessageRecipientResponse] = []

    class Config:
        from_attributes = True

class WebhookMessageStatus(BaseModel):
    id: str
    status: str
    timestamp: str
    recipient_id: str
    errors: Optional[List[dict]] = None

class WebhookChangeValue(BaseModel):
    messaging_product: str
    metadata: Optional[dict] = None
    statuses: Optional[List[WebhookMessageStatus]] = None
    messages: Optional[List[dict]] = None # For incoming messages, not handled in this example

class WebhookChange(BaseModel):
    field: str
    value: WebhookChangeValue

class WebhookEntry(BaseModel):
    id: str
    changes: List[WebhookChange]

class WebhookPayload(BaseModel):
    object: str
    entry: List[WebhookEntry]
