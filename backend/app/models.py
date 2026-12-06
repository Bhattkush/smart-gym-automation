from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, CheckConstraint, Column, Date, DateTime, ForeignKey, ForeignKeyConstraint,
    Index, Integer, JSON, Numeric, String, Text, UniqueConstraint, text,
)

from .db import Base


def now():
    return datetime.now(timezone.utc)


class Record:
    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime(timezone=True), default=now, nullable=False)


class TenantRecord(Record):
    gym_id = Column(ForeignKey("gyms.id"), nullable=False, index=True)


def tenant_link(column, table):
    return ForeignKeyConstraint([column, "gym_id"], [f"{table}.id", f"{table}.gym_id"])


class Gym(Record, Base):
    __tablename__ = "gyms"
    __table_args__ = (CheckConstraint("id = 1", name="ck_gym_singleton"),)
    name = Column(String(120), nullable=False)
    timezone = Column(String(80), default="Asia/Kolkata", nullable=False)


class GymSettings(TenantRecord, Base):
    __tablename__ = "gym_settings"
    __table_args__ = (UniqueConstraint("gym_id"),)
    active = Column(Boolean, default=True, nullable=False)
    channels = Column(JSON, default=lambda: ["whatsapp"], nullable=False)
    sms_fallback = Column(Boolean, default=False, nullable=False)
    birthdays = Column(Boolean, default=True, nullable=False)
    payment_messages = Column(Boolean, default=True, nullable=False)
    welcome_messages = Column(Boolean, default=True, nullable=False)
    renewal_messages = Column(Boolean, default=True, nullable=False)
    retries = Column(Integer, default=3, nullable=False)
    send_hour = Column(Integer, default=9, nullable=False)
    send_minute = Column(Integer, default=0, nullable=False)
    expiry_messages = Column(Boolean, default=True, nullable=False)
    last_scan_date = Column(Date)


class Plan(TenantRecord, Base):
    __tablename__ = "membership_plans"
    __table_args__ = (UniqueConstraint("id", "gym_id"), UniqueConstraint("gym_id", "name"),
                      CheckConstraint("days > 0", name="ck_plan_days"), CheckConstraint("price >= 0", name="ck_plan_price"))
    name = Column(String(120), nullable=False)
    days = Column(Integer, nullable=False)
    price = Column(Numeric(12, 2), nullable=False)
    active = Column(Boolean, default=True, nullable=False)


class Member(TenantRecord, Base):
    __tablename__ = "members"
    __table_args__ = (
        UniqueConstraint("id", "gym_id"), UniqueConstraint("gym_id", "code"),
    )
    code = Column(String(32), nullable=False)
    name = Column(String(120), nullable=False, index=True)
    phone = Column(String(24), nullable=False, index=True)
    whatsapp = Column(String(24))
    email = Column(String(254))
    birth_date = Column(Date)
    joined = Column(Date, nullable=False)
    state = Column(String(16), default="active", nullable=False)
    consent = Column(JSON, default=list, nullable=False)
    notes = Column(Text)


class Owner(Record, Base):
    __tablename__ = "owner"
    __table_args__ = (CheckConstraint("id = 1", name="ck_owner_singleton"),)
    gym_id = Column(ForeignKey("gyms.id"), nullable=False)
    email = Column(String(254), nullable=False, unique=True)
    password = Column(String(250), nullable=False)
    name = Column(String(120), nullable=False)
    token_version = Column(Integer, default=0, nullable=False)


class Membership(TenantRecord, Base):
    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint("id", "gym_id"), tenant_link("member_id", "members"),
        tenant_link("plan_id", "membership_plans"),
        Index("ix_membership_expiry", "gym_id", "expiry"),
        Index("ix_membership_current", "gym_id", "member_id", unique=True,
              postgresql_where=text("state IN ('current', 'frozen')"),
              sqlite_where=text("state IN ('current', 'frozen')")),
    )
    member_id = Column(Integer, nullable=False)
    plan_id = Column(Integer, nullable=False)
    start = Column(Date, nullable=False)
    expiry = Column(Date, nullable=False)
    due_on = Column(Date, nullable=False)
    fee = Column(Numeric(12, 2), nullable=False)
    state = Column(String(16), default="current", nullable=False)
    frozen_on = Column(Date)


class Payment(TenantRecord, Base):
    __tablename__ = "payments"
    __table_args__ = (
        tenant_link("membership_id", "memberships"),
        UniqueConstraint("gym_id", "reference"),
        CheckConstraint("amount <> 0"),
    )
    membership_id = Column(Integer, nullable=False, index=True)
    amount = Column(Numeric(12, 2), nullable=False)
    mode = Column(String(16), nullable=False)
    paid_on = Column(Date, nullable=False, index=True)
    reference = Column(String(100))
    refund_of = Column(ForeignKey("payments.id"))


class Attendance(TenantRecord, Base):
    __tablename__ = "attendance"
    __table_args__ = (
        tenant_link("member_id", "members"),
        Index("ix_attendance_open", "gym_id", "member_id", unique=True,
              postgresql_where=text("exited_at IS NULL"), sqlite_where=text("exited_at IS NULL")),
    )
    member_id = Column(Integer, nullable=False)
    entered_at = Column(DateTime(timezone=True), default=now, nullable=False, index=True)
    exited_at = Column(DateTime(timezone=True))
    method = Column(String(16), nullable=False)


class Rule(TenantRecord, Base):
    __tablename__ = "automation_rules"
    __table_args__ = (UniqueConstraint("gym_id", "offset"),)
    label = Column(String(100), nullable=False)
    offset = Column(Integer, nullable=False)
    event = Column(String(40), default="expiry", nullable=False)
    enabled = Column(Boolean, default=True, nullable=False)


class Template(TenantRecord, Base):
    __tablename__ = "notification_templates"
    __table_args__ = (UniqueConstraint("gym_id", "event", "channel"),)
    event = Column(String(40), nullable=False)
    channel = Column(String(16), nullable=False)
    body = Column(Text, nullable=False)
    provider_template = Column(String(140))
    language = Column(String(12), default="en", nullable=False)
    variables = Column(JSON, default=list, nullable=False)


class Notification(TenantRecord, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("id", "gym_id"), UniqueConstraint("gym_id", "event_key", "channel"),
        tenant_link("member_id", "members"), tenant_link("membership_id", "memberships"),
        Index("ix_notification_queue", "status", "next_attempt"),
    )
    member_id = Column(Integer, nullable=False)
    membership_id = Column(Integer)
    event_key = Column(String(160), nullable=False)
    event = Column(String(40), nullable=False)
    channel = Column(String(16), nullable=False)
    body = Column(Text, nullable=False)
    variables = Column(JSON, default=dict, nullable=False)
    status = Column(String(20), default="queued", nullable=False)
    attempts = Column(Integer, default=0, nullable=False)
    next_attempt = Column(DateTime(timezone=True), default=now, nullable=False)
    provider_id = Column(String(200), index=True)
    sent_at = Column(DateTime(timezone=True))
    failure_reason = Column(String(500))
    manual = Column(Boolean, default=False, nullable=False)


class NotificationLog(TenantRecord, Base):
    __tablename__ = "notification_logs"
    __table_args__ = (tenant_link("notification_id", "notifications"),)
    notification_id = Column(Integer, nullable=False)
    status = Column(String(20), nullable=False)
    detail = Column(String(500))


class AuditLog(Record, Base):
    __tablename__ = "audit_logs"
    gym_id = Column(ForeignKey("gyms.id"), index=True)
    user_id = Column(ForeignKey("owner.id"))
    action = Column(String(120), nullable=False)
    resource = Column(String(100), nullable=False)


class RateLimit(Base):
    __tablename__ = "rate_limits"
    key = Column(String(64), primary_key=True)
    window = Column(Integer, primary_key=True)
    attempts = Column(Integer, default=1, nullable=False)
