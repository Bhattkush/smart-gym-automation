import logging
import re
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .db import transaction
from .domain import MESSAGES, balance, latest, local_now, scoped
from .models import Gym, GymSettings, Member, Membership, Notification, NotificationLog, Plan, Rule, Template, now
from .providers import DeliveryError, deliver

logger = logging.getLogger(__name__)
VARIABLES = {"member_name", "gym_name", "expiry_date", "due_date", "plan_name", "amount", "payment_amount", "renewal_fee", "days_until_expiry"}
FEE_EVENTS = {"due", "final_due"}
EXPIRY_EVENTS = {"expiry", "expiry_5", "expiry_3", "expiry_1", "expiry_today", "renewal_due", "final_due"}
FIELDS = re.compile(r"{{\s*(\w+)\s*}}")


def render(template, values):
    return FIELDS.sub(lambda match: str(values.get(match[1], "")), template)


def template_for(db, gym_id, event, channel):
    return db.scalar(scoped(Template, gym_id).where(Template.event == event, Template.channel == channel))


def automation_settings(db, gym_id):
    return db.scalar(scoped(GymSettings, gym_id))


def context(db, gym, member, membership, amount=None):
    return {
        "member_name": member.name, "gym_name": gym.name,
        "expiry_date": membership.expiry.isoformat() if membership else "",
        "due_date": membership.due_on.isoformat() if membership else "",
        "plan_name": db.get(Plan, membership.plan_id).name if membership else "",
        "amount": str(balance(db, membership)) if membership else "",
        "renewal_fee": str(db.get(Plan, membership.plan_id).price) if membership else "",
        "days_until_expiry": str((membership.expiry - local_now(gym).date()).days) if membership else "",
        "payment_amount": str(amount) if amount is not None else "",
    }


def opt_in(member, channel):
    return channel in member.consent and (channel != "email" or bool(member.email))


def log(db, notification, status, detail=None):
    notification.status = status
    if status in {"accepted", "sent", "delivered", "read", "simulated"}:
        notification.sent_at = notification.sent_at or now()
        notification.failure_reason = None
    elif status in {"failed", "uncertain", "retry"}:
        notification.failure_reason = detail
    db.add(NotificationLog(gym_id=notification.gym_id, notification_id=notification.id,
                           status=status, detail=detail))


def queue(db, gym, member, membership, event, event_key, *, channels=None, manual=False,
          body=None, amount=None, extra=None):
    config = automation_settings(db, gym.id)
    if channels is None:
        channels = [channel for channel in config.channels if channel != "sms" or
                    not config.sms_fallback or "whatsapp" not in config.channels or not opt_in(member, "whatsapp")]
    values = context(db, gym, member, membership, amount)
    values.update(extra or {})
    queued = 0
    for channel in channels:
        if channel not in config.channels or not opt_in(member, channel):
            continue
        template = template_for(db, gym.id, event, channel)
        insert = pg_insert if db.bind.dialect.name == "postgresql" else sqlite_insert
        statement = insert(Notification).values(
            gym_id=gym.id, member_id=member.id, membership_id=membership.id if membership else None,
            event=event, event_key=event_key, channel=channel, manual=manual, variables=values,
            body=render(body or (template.body if template else MESSAGES[event]), values),
        ).on_conflict_do_nothing(index_elements=["gym_id", "event_key", "channel"])
        ident = db.execute(statement.returning(Notification.id)).scalar()
        if ident is not None:
            queued += 1
            db.add(NotificationLog(gym_id=gym.id, notification_id=ident, status="queued"))
    return queued


def schedule_gym(db, gym, moment):
    config = automation_settings(db, gym.id)
    if not config or not config.active or (moment.hour, moment.minute) < (config.send_hour, config.send_minute):
        return 0
    today = moment.date()
    rules = list(db.scalars(scoped(Rule, gym.id).where(Rule.enabled.is_(True))))
    queued = 0
    candidates = db.execute(select(Membership, Member).join(
        Member, (Member.id == Membership.member_id) & (Member.gym_id == Membership.gym_id)
    ).where(Membership.gym_id == gym.id, Member.state == "active",
            Membership.state.in_(["current", "renewed"]))).all()
    for membership, member in candidates:
        due = balance(db, membership)
        for rule in rules:
            if (config.expiry_messages and membership.state == "current" and
                    (today - membership.expiry).days == rule.offset and
                    (rule.event not in FEE_EVENTS or due)):
                queued += queue(db, gym, member, membership, rule.event,
                                f"expiry:{membership.id}:{membership.expiry}:{rule.offset}",
                                extra={"schedule": "expiry", "anchor": membership.expiry.isoformat(),
                                       "rule_offset": str(rule.offset), "scheduled_for": today.isoformat()})
        if due and membership.due_on != membership.expiry and membership.due_on == today:
            queued += queue(db, gym, member, membership, "due", f"fee:{membership.id}:{membership.due_on}",
                            extra={"schedule": "due_on", "anchor": membership.due_on.isoformat(),
                                   "scheduled_for": today.isoformat()})
    if config.birthdays:
        for member in db.scalars(scoped(Member, gym.id).where(Member.state == "active", Member.birth_date.is_not(None))):
            if (member.birth_date.month, member.birth_date.day) == (today.month, today.day):
                queued += queue(db, gym, member, latest(db, member), "birthday",
                               f"birthday:{member.id}:{today.year}", extra={"scheduled_for": today.isoformat()})
    return queued


def scan():
    with transaction() as db:
        gym = db.get(Gym, 1)
        if not gym:
            return
        config = db.scalar(scoped(GymSettings, gym.id).with_for_update())
        moment = local_now(gym)
        if (config.active and config.last_scan_date != moment.date() and
                (moment.hour, moment.minute) >= (config.send_hour, config.send_minute)):
            schedule_gym(db, gym, moment)
            config.last_scan_date = moment.date()


def fallback(db, gym, member, notification):
    config = automation_settings(db, gym.id)
    if notification.channel != "whatsapp" or not config.sms_fallback:
        return
    membership = db.get(Membership, notification.membership_id) if notification.membership_id else None
    queue(db, gym, member, membership, notification.event, notification.event_key,
          channels=["sms"], manual=notification.manual,
          extra=notification.variables)


def claim_next():
    with transaction() as db:
        notification = db.scalar(select(Notification).where(
            Notification.status.in_(["queued", "retry"]), Notification.next_attempt <= now()
        ).order_by(Notification.next_attempt, Notification.id).limit(1).with_for_update(skip_locked=True))
        if not notification:
            return None
        notification.next_attempt = now() + timedelta(minutes=10)
        log(db, notification, "sending")
        return notification.id


def dispatch(ident):
    with transaction() as db:
        notification = db.scalar(select(Notification).where(Notification.id == ident).with_for_update())
        if notification.status != "sending":
            return
        gym = db.get(Gym, notification.gym_id)
        member = db.scalar(select(Member).where(Member.id == notification.member_id).with_for_update())
        membership = db.scalar(select(Membership).where(
            Membership.id == notification.membership_id).with_for_update()) if notification.membership_id else None
        config = automation_settings(db, gym.id)
        channel = notification.channel
        schedule = notification.variables.get("schedule")
        anchor = notification.variables.get("anchor")
        scheduled_for = notification.variables.get("scheduled_for")
        invalid_day = False
        if scheduled_for:
            date_sensitive = notification.event in EXPIRY_EVENTS - FEE_EVENTS or notification.event == "birthday"
            grace_days = 0 if date_sensitive else 1
            invalid_day = local_now(gym).date() > date.fromisoformat(scheduled_for) + timedelta(days=grace_days)
        offset = notification.variables.get("rule_offset")
        disabled_rule = offset is not None and db.scalar(scoped(Rule, gym.id).where(
            Rule.offset == int(offset), Rule.event == notification.event, Rule.enabled.is_(True))
        ) is None
        invalid_cycle = bool(schedule and (
            not membership or membership.state in ("frozen", "cancelled") or
            (schedule == "expiry" and membership.state != "current") or
            (membership.expiry if schedule == "expiry" else membership.due_on).isoformat() != anchor
        ))
        if (not opt_in(member, channel) or channel not in config.channels or member.state != "active" or
                invalid_cycle or invalid_day or disabled_rule or (notification.event in FEE_EVENTS and (not membership or not balance(db, membership))) or
                (notification.event in EXPIRY_EVENTS and (not membership or membership.state != "current")) or
                (schedule == "expiry" and not config.expiry_messages) or
                (notification.event == "birthday" and not config.birthdays and not notification.manual) or
                (notification.event == "payment" and not config.payment_messages and not notification.manual)):
            log(db, notification, "cancelled", "Consent, schedule, balance or membership eligibility changed")
            return
        if not config.active and not notification.manual:
            notification.next_attempt = now() + timedelta(minutes=5)
            log(db, notification, "queued", "Automation paused")
            return
        notification.attempts += 1
        template = template_for(db, gym.id, notification.event, channel)
        try:
            status, notification.provider_id = deliver(notification, member, template)
        except DeliveryError as exc:
            if exc.uncertain:
                log(db, notification, "uncertain", str(exc))
            elif exc.retry and notification.attempts <= config.retries:
                notification.next_attempt = now() + timedelta(seconds=max(exc.delay, 60 * 2 ** (notification.attempts - 1)))
                log(db, notification, "retry", str(exc))
            else:
                log(db, notification, "failed", str(exc))
                fallback(db, gym, member, notification)
        else:
            log(db, notification, status)


def tick():
    with transaction() as db:
        stale = db.scalars(select(Notification).where(
            Notification.status == "sending", Notification.next_attempt < now()
        ).with_for_update(skip_locked=True))
        for notification in stale:
            log(db, notification, "uncertain", "Worker stopped before recording acceptance")
    try:
        scan()
    except Exception:
        logger.exception("Could not scan today’s scheduled reminders")
    for _ in range(50):
        ident = claim_next()
        if ident is None:
            break
        try:
            dispatch(ident)
        except Exception:
            logger.exception("Could not record delivery for notification %s", ident)
