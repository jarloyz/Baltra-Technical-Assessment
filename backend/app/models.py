from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Table
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from .db import Base

# Association table for Group-Contact many-to-many relationship
group_contacts = Table(
    'group_contacts',
    Base.metadata,
    Column('group_id', Integer, ForeignKey('groups.id'), primary_key=True),
    Column('contact_id', Integer, ForeignKey('contacts.id'), primary_key=True)
)

class Contact(Base):
    __tablename__ = "contacts"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    phone_e164 = Column(String, unique=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    groups = relationship("Group", secondary=group_contacts, back_populates="contacts")
    scheduled_message_recipients = relationship("ScheduledMessageRecipient", back_populates="contact")

class Group(Base):
    __tablename__ = "groups"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    contacts = relationship("Contact", secondary=group_contacts, back_populates="groups")

class ScheduledMessage(Base):
    __tablename__ = "scheduled_messages"

    id = Column(Integer, primary_key=True, index=True)
    content = Column(String)
    send_at_utc = Column(DateTime(timezone=True))
    status = Column(String, default="scheduled") # scheduled, sent, failed
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    recipients = relationship("ScheduledMessageRecipient", back_populates="scheduled_message", cascade="all, delete-orphan")

class ScheduledMessageRecipient(Base):
    __tablename__ = "scheduled_message_recipients"

    id = Column(Integer, primary_key=True, index=True)
    scheduled_message_id = Column(Integer, ForeignKey('scheduled_messages.id'))
    contact_id = Column(Integer, ForeignKey('contacts.id'))
    wa_message_id = Column(String, nullable=True) # WhatsApp message ID
    status = Column(String, default="pending") # pending, sent, delivered, read, failed
    last_error = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    scheduled_message = relationship("ScheduledMessage", back_populates="recipients")
    contact = relationship("Contact", back_populates="scheduled_message_recipients")