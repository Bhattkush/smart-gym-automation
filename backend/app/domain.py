import secrets
from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import func, inspect, select

from .models import Gym, GymSettings, Member, Membership, Payment, Plan, Rule, Template, now

CHANNELS = ("whatsapp", "sms", "email")
DEFAULT_RULES = [
    (-5, "First reminder", "expiry_5"), (-3, "Second reminder", "expiry_3"),
    (-1, "Final expiry reminder", "expiry_1"), (0, "Membership expires today", "expiry_today"),
    (1, "Pending renewal", "renewal_due"), (5, "Final payment reminder", "final_due"),
]
MESSAGES = {
    "expiry": "Hi {{member_name}}! Your {{plan_name}} membership at {{gym_name}} expires on {{expiry_date}}. Please renew to keep training with us.",
    "expiry_5": "Hello {{member_name}}! Your {{plan_name}} membership at {{gym_name}} expires in {{days_until_expiry}} days, on {{expiry_date}}. Renewal fee: ₹{{renewal_fee}}.",
    "expiry_3": "Hi {{member_name}}! Your membership at {{gym_name}} expires on {{expiry_date}}. Please renew on time.",
    "expiry_1": "Reminder for {{member_name}}: your membership at {{gym_name}} expires on {{expiry_date}}. Renew to continue your workouts.",
    "expiry_today": "Hello {{member_name}}! Your membership at {{gym_name}} expires today, {{expiry_date}}. Please renew to continue training.",
    "renewal_due": "Hi {{member_name}}! Your gym membership at {{gym_name}} ended on {{expiry_date}}. Please contact us to renew.",
    "final_due": "Hi {{member_name}}! Your membership at {{gym_name}} has ended and ₹{{amount}} is still outstanding. Please contact the gym to clear your balance.",
    "due": "Hi {{member_name}}! Your payment of ₹{{amount}} at {{gym_name}} is due on {{due_date}}. Please contact us to clear your balance.",
    "welcome": "Welcome to {{gym_name}}, {{member_name}}! We’re excited to train with you.",
    "renewal": "Hi {{member_name}}! Your membership at {{gym_name}} has been renewed through {{expiry_date}}.",
    "payment": "Thanks, {{member_name}}! {{gym_name}} recorded your payment of ₹{{payment_amount}}.",
    "birthday": "Happy birthday, {{member_name}}! Wishing you a healthy, strong year ahead. — {{gym_name}}",
    "announcement": "Hi {{member_name}}! Here’s an update from {{gym_name}}.",
}


def local_now(gym):
    return now().astimezone(ZoneInfo(gym.timezone))


def scoped(model, gym_id):
    return select(model).where(model.gym_id == gym_id)


def get(db, model, gym_id, ident, lock=False):
    stmt = scoped(model, gym_id).where(model.id == ident)
    row = db.scalar(stmt.with_for_update() if lock else stmt)
    if row is None:
        raise HTTPException(404, "Record not found")
    return row


def data(row, exclude=()):
    return {column.key: getattr(row, column.key) for column in inspect(type(row)).column_attrs
            if column.key not in ("gym_id", *exclude)}


def create_gym(db, name, timezone="Asia/Kolkata", *, active=False):
    gym = Gym(id=1, name=name, timezone=timezone)
    db.add(gym)
    db.flush()
    db.add(GymSettings(gym_id=gym.id, active=active))
    db.add_all([Rule(gym_id=gym.id, offset=offset, label=label, event=event)
                for offset, label, event in DEFAULT_RULES])
    db.add_all([Template(gym_id=gym.id, event=event, channel=channel, body=body)
                for event, body in MESSAGES.items() for channel in CHANNELS])
    return gym


def latest(db, member):
    return db.scalar(scoped(Membership, member.gym_id).where(Membership.member_id == member.id)
                     .order_by(Membership.id.desc()).limit(1))


def balance(db, membership):
    paid = db.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(
        Payment.membership_id == membership.id, Payment.gym_id == membership.gym_id))
    return max(Decimal("0.00"), membership.fee - paid)


def fee_state(amount, fee, due_on, today):
    if not amount:
        return "paid"
    if due_on < today:
        return "overdue"
    return "partial" if amount < fee else "pending"


def membership_data(db, membership, today):
    amount = balance(db, membership)
    plan = db.get(Plan, membership.plan_id)
    state = membership.state
    if state == "current":
        if membership.expiry < today:
            state = "expired"
        else:
            state = "upcoming" if membership.start > today else "active"
    return {**data(membership), "state": state, "plan": plan.name,
            "balance": amount, "payment_status": fee_state(amount, membership.fee, membership.due_on, today)}


def member_data(db, member, today):
    current = latest(db, member)
    membership = membership_data(db, current, today) if current else None
    state = member.state
    if state == "active":
        state = membership["state"] if membership else "inactive"
        if state == "upcoming" and eligible_membership(db, member, today):
            state = "active"
    return {**data(member, ("state",)), "status": state,
            "state": member.state, "membership": membership}


def new_member(db, gym_id, fields):
    member = Member(gym_id=gym_id, code="GM-" + secrets.token_hex(4).upper(),
                    **fields)
    db.add(member)
    db.flush()
    return member


def renew(db, member, plan, today, start=None, expiry=None, fee=None, due_on=None):
    if member.state == "archived":
        raise HTTPException(409, "This member was archived")
    previous = latest(db, member)
    if previous and previous.state == "frozen":
        raise HTTPException(409, "Resume the frozen membership before renewing")
    if not plan.active:
        raise HTTPException(422, "Choose an active membership plan")
    if start is None:
        start = max(today, previous.expiry + timedelta(days=1)) if previous and previous.state == "current" else today
    if previous and previous.state == "current" and start <= previous.expiry:
        raise HTTPException(422, "Renewal must start after the current membership ends")
    try:
        expiry = expiry or start + timedelta(days=plan.days - 1)
    except OverflowError:
        raise HTTPException(422, "Membership duration exceeds the supported date range") from None
    if expiry < start:
        raise HTTPException(422, "Expiry must be on or after the start date")
    if previous and previous.state == "current":
        previous.state = "renewed"
        db.flush()
    membership = Membership(gym_id=member.gym_id, member_id=member.id, plan_id=plan.id,
                            start=start, expiry=expiry, fee=plan.price if fee is None else fee,
                            due_on=due_on or start)
    member.state = "active"
    db.add(membership)
    db.flush()
    return membership


def eligible_membership(db, member, today):
    return db.scalar(scoped(Membership, member.gym_id).where(
        Membership.member_id == member.id, Membership.state.in_(["current", "renewed"]),
        Membership.start <= today, Membership.expiry >= today,
    ).order_by(Membership.start.desc()).limit(1))
