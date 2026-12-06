from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120, pattern=r"^[^\x00-\x1f\x7f]+$")]
Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+?[0-9]{8,15}$")]
Money = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
PositiveMoney = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]
Channel = Literal["whatsapp", "sms", "email"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Login(Input):
    email: Email
    password: str = Field(min_length=1, max_length=128)


class MemberInput(Input):
    name: Name
    phone: Phone
    whatsapp: Phone | None = None
    email: Email | None = None
    birth_date: date | None = None
    joined: date | None = None
    state: Literal["active", "inactive", "suspended"] = "active"
    notes: str | None = Field(default=None, max_length=4000)
    consent: list[Channel] = Field(default_factory=list, max_length=3)


class Renewal(Input):
    plan_id: int
    start: date | None = None
    expiry: date | None = None
    due_on: date | None = None
    fee: Money | None = None


class MembershipEdit(Input):
    start: date
    expiry: date
    due_on: date
    fee: Money


class Registration(MemberInput):
    membership: Renewal | None = None


class PlanInput(Input):
    name: Name
    days: int = Field(ge=1, le=3652059)
    price: Money
    active: bool = True


class PaymentInput(Input):
    membership_id: int
    amount: PositiveMoney
    mode: Literal["cash", "upi", "bank", "online"]
    paid_on: date | None = None
    reference: str | None = Field(default=None, min_length=1, max_length=100)


class RefundInput(Input):
    amount: PositiveMoney
    reference: str = Field(min_length=1, max_length=100)


class VisitInput(Input):
    code: str = Field(min_length=1, max_length=64)
    method: Literal["manual", "member_id"] = "manual"
    action: Literal["entry", "exit"] = "entry"


class SettingsInput(Input):
    active: bool
    channels: list[Channel] = Field(max_length=3)
    sms_fallback: bool
    birthdays: bool
    payment_messages: bool
    welcome_messages: bool
    renewal_messages: bool
    retries: int = Field(ge=0, le=8)
    send_hour: int = Field(ge=0, le=23)
    send_minute: int = Field(ge=0, le=59)
    expiry_messages: bool

    @field_validator("channels")
    @classmethod
    def unique_channels(cls, value):
        return list(dict.fromkeys(value))


class RuleInput(Input):
    label: str = Field(min_length=2, max_length=100)
    offset: int = Field(ge=-90, le=90)
    enabled: bool = True
    event: Literal["expiry", "expiry_5", "expiry_3", "expiry_1", "expiry_today", "renewal_due", "final_due", "due"] = "expiry"


class TemplateInput(Input):
    body: str = Field(min_length=1, max_length=4000)
    provider_template: str | None = Field(default=None, max_length=140)
    language: str = Field(default="en", max_length=12)
    variables: list[str] = Field(default_factory=list, max_length=25)


class MessageInput(Input):
    member_id: int
    channel: Channel
    event: Literal["expiry", "expiry_5", "expiry_3", "expiry_1", "expiry_today", "renewal_due", "final_due", "due", "announcement", "birthday", "payment", "renewal", "welcome"] = "announcement"
    body: str | None = Field(default=None, min_length=1, max_length=4000)


class OwnerSettings(Input):
    name: Name
    email: Email
    gym_name: Name


class PasswordChange(Input):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)
