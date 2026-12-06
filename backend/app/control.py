import hashlib
import hmac
import secrets
from typing import Literal

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import select

from . import schemas as s
from .automation import FIELDS, VARIABLES, automation_settings, context, fallback, log, queue, render, template_for
from .db import database, settings
from .domain import CHANNELS, MESSAGES, data, get, latest, scoped
from .models import Gym, Member, Notification, NotificationLog, Owner, Rule, now
from .operations import owner, save
from .security import audit, hash_password, rate_limit, token, verify_password

router = APIRouter()


def config_view(db, gym_id):
    return {
        "settings": data(automation_settings(db, gym_id), ("last_scan_date",)),
        "rules": [data(r) for r in db.scalars(scoped(Rule, gym_id).order_by(Rule.offset))],
        "templates": [data(t) for event in MESSAGES for channel in CHANNELS
                      if (t := template_for(db, gym_id, event, channel)) is not None],
        "demo": settings.demo_mode,
    }


@router.get("/automation")
def automation(user=Depends(owner), db=Depends(database)):
    return config_view(db, user.gym_id)


@router.put("/automation/settings")
def change_settings(payload: s.SettingsInput, user=Depends(owner), db=Depends(database)):
    record = automation_settings(db, user.gym_id)
    record.last_scan_date = None
    for key, value in payload.model_dump().items():
        setattr(record, key, value)
    save(db, user, "automation.settings", record)
    return data(record, ("last_scan_date",))


@router.post("/automation/rules", status_code=201)
@router.put("/automation/rules/{ident}")
def change_rule(payload: s.RuleInput, ident: int | None = None, user=Depends(owner), db=Depends(database)):
    record = get(db, Rule, user.gym_id, ident) if ident else Rule(gym_id=user.gym_id)
    automation_settings(db, user.gym_id).last_scan_date = None
    for key, value in payload.model_dump().items():
        setattr(record, key, value)
    db.add(record)
    save(db, user, "automation.rule", record)
    return data(record)


@router.delete("/automation/rules/{ident}")
def remove_rule(ident: int, user=Depends(owner), db=Depends(database)):
    record = get(db, Rule, user.gym_id, ident)
    db.delete(record)
    automation_settings(db, user.gym_id).last_scan_date = None
    audit(db, user, "automation.rule.delete", ident)
    db.commit()
    return {"status": "deleted"}


@router.put("/automation/templates/{event}/{channel}")
def change_template(event: str, channel: str, payload: s.TemplateInput, user=Depends(owner), db=Depends(database)):
    record = template_for(db, user.gym_id, event, channel)
    if not record:
        raise HTTPException(404, "Template not found")
    bindings = [binding.partition("=") for binding in payload.variables]
    invalid = any(
        (source if separator else name) not in VARIABLES or
        bool(separator) and (channel != "sms" or not name or not name.replace("_", "").isalnum()
                             or name == "mobiles")
        for name, separator, source in bindings
    )
    if set(FIELDS.findall(payload.body)) - VARIABLES or invalid:
        raise HTTPException(422, "Template contains unknown or invalid variable mappings")
    for key, value in payload.model_dump().items():
        setattr(record, key, value)
    save(db, user, "automation.template", record)
    return data(record)


def message_context(db, user, payload):
    gym = db.get(Gym, user.gym_id)
    member = get(db, Member, gym.id, payload.member_id)
    template = template_for(db, gym.id, payload.event, payload.channel)
    if payload.body and set(FIELDS.findall(payload.body)) - VARIABLES:
        raise HTTPException(422, "Message contains unknown variables")
    if payload.body and payload.channel != "email" and not settings.demo_mode:
        raise HTTPException(422, "Live WhatsApp and SMS require provider-approved templates")
    return gym, member, latest(db, member), template


@router.post("/automation/preview")
def preview(payload: s.MessageInput, user=Depends(owner), db=Depends(database)):
    gym, member, membership, template = message_context(db, user, payload)
    return {"body": render(payload.body or template.body, context(db, gym, member, membership)), "demo": settings.demo_mode}


@router.post("/automation/send", status_code=202)
def send_message(payload: s.MessageInput, user=Depends(owner), db=Depends(database)):
    rate_limit(f"manual:{user.id}", 20, 60)
    gym, member, membership, template = message_context(db, user, payload)
    if member.state != "active":
        raise HTTPException(422, "Choose an active member")
    count = queue(db, gym, member, membership, payload.event, "manual:" + secrets.token_urlsafe(20),
                  channels=[payload.channel], manual=True, body=payload.body)
    if not count:
        raise HTTPException(422, "Channel disabled or recipient consent unavailable")
    audit(db, user, "automation.send", member.id)
    db.commit()
    return {"queued": count, "demo": settings.demo_mode}


@router.get("/notifications")
def notifications(group: Literal["successful", "failed", "pending"] | None = None,
                  channel: s.Channel | None = None, offset: int = 0,
                  user=Depends(owner), db=Depends(database)):
    stmt = select(Notification, Member).join(Member, Notification.member_id == Member.id).where(
        Notification.gym_id == user.gym_id)
    groups = {
        "successful": ["accepted", "sent", "delivered", "read", "simulated"],
        "failed": ["failed", "uncertain"],
        "pending": ["queued", "sending", "retry"],
    }
    if group:
        stmt = stmt.where(Notification.status.in_(groups[group]))
    if channel:
        stmt = stmt.where(Notification.channel == channel)
    return [{**data(row, ("variables", "event_key", "provider_id")), "member": member.name,
             "mobile": (member.whatsapp or member.phone) if row.channel == "whatsapp" else member.phone}
            for row, member in db.execute(stmt.order_by(Notification.id.desc()).offset(max(0, offset)).limit(100))]


@router.get("/notifications/{ident}/logs")
def notification_logs(ident: int, user=Depends(owner), db=Depends(database)):
    get(db, Notification, user.gym_id, ident)
    return [data(row) for row in db.scalars(scoped(NotificationLog, user.gym_id).where(
        NotificationLog.notification_id == ident).order_by(NotificationLog.id.desc()))]


@router.post("/notifications/{ident}/retry", status_code=202)
def retry(ident: int, user=Depends(owner), db=Depends(database)):
    row = get(db, Notification, user.gym_id, ident, lock=True)
    if row.status != "failed":
        raise HTTPException(409, "Only confirmed failures can be retried")
    fallback_status = db.scalar(scoped(Notification, user.gym_id).where(
        Notification.event_key == row.event_key, Notification.channel == "sms"))
    if row.channel == "whatsapp" and fallback_status and fallback_status.status != "failed":
        raise HTTPException(409, "SMS fallback is already in progress or was sent")
    row.next_attempt = now()
    log(db, row, "queued", "Owner requested retry")
    save(db, user, "notification.retry", row)
    return {"queued": 1}


@router.get("/webhooks/whatsapp")
def verify_webhook(request: Request):
    token = request.query_params.get("hub.verify_token", "")
    if (settings.whatsapp_verify_token and hmac.compare_digest(token, settings.whatsapp_verify_token)
            and request.query_params.get("hub.mode") == "subscribe"):
        return PlainTextResponse(request.query_params.get("hub.challenge", ""))
    raise HTTPException(403, "Webhook verification failed")


@router.post("/webhooks/whatsapp")
async def webhook(request: Request, db=Depends(database)):
    body = await request.body()
    expected = "sha256=" + hmac.new(settings.whatsapp_app_secret.encode(), body, hashlib.sha256).hexdigest()
    if not settings.whatsapp_app_secret or not hmac.compare_digest(
            request.headers.get("x-hub-signature-256", ""), expected):
        raise HTTPException(403, "Invalid webhook signature")
    statuses = {"accepted": 0, "sent": 1, "delivered": 2, "read": 3}
    for entry in (await request.json()).get("entry", []):
        for change in entry.get("changes", []):
            for update in change.get("value", {}).get("statuses", []):
                state = update.get("status")
                notification = db.scalar(select(Notification).where(
                    Notification.channel == "whatsapp", Notification.provider_id == update.get("id")
                ).with_for_update()) if update.get("id") else None
                if not notification or notification.status == state:
                    continue
                if state == "failed" and notification.status in ("accepted", "sent"):
                    log(db, notification, "failed", "WhatsApp reported a delivery failure")
                    fallback(db, db.get(Gym, notification.gym_id), db.get(Member, notification.member_id), notification)
                elif state in statuses and statuses[state] > statuses.get(notification.status, 4):
                    log(db, notification, state)
    db.commit()
    return {"received": True}


@router.get("/settings")
def settings_view(user=Depends(owner), db=Depends(database)):
    return {
        "name": user.name, "email": user.email, "gym_name": db.get(Gym, user.gym_id).name,
        "timezone": db.get(Gym, user.gym_id).timezone, "demo": settings.demo_mode,
        "providers": {
            "whatsapp": bool(settings.whatsapp_api_version and settings.whatsapp_token and settings.whatsapp_phone_id),
            "sms": bool(settings.msg91_key),
            "email": bool(settings.smtp_host and settings.smtp_from),
        },
    }


@router.put("/settings")
def update_settings(payload: s.OwnerSettings, user=Depends(owner), db=Depends(database)):
    if not settings.demo_mode and payload.email == "owner@formforce.demo":
        raise HTTPException(422, "Use a live owner email for this installation")
    gym = db.get(Gym, user.gym_id)
    user.name, user.email, gym.name = payload.name, payload.email, payload.gym_name
    save(db, user, "owner.settings", user)
    return settings_view(user, db)


@router.put("/settings/password")
def change_password(payload: s.PasswordChange, user=Depends(owner), db=Depends(database)):
    rate_limit(f"password:{user.id}", 5, 300)
    db.refresh(user, with_for_update=True)
    if not verify_password(payload.current_password, user.password):
        raise HTTPException(400, "Current password is incorrect")
    user.password = hash_password(payload.new_password)
    user.token_version += 1
    save(db, user, "owner.password", user)
    return {"access_token": token(user)}
