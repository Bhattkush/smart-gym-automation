from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from app import automation
from app.db import transaction
from app.models import Gym, GymSettings, Member, Notification
from app.providers import DeliveryError

from test_owner import add_member

TZ = ZoneInfo("Asia/Kolkata")


def schedule(today, hour=9, minute=0):
    with transaction() as db:
        return automation.schedule_gym(db, db.get(Gym, 1), datetime.combine(today, time(hour, minute), TZ))


def find_events(event):
    with transaction() as db:
        return list(db.scalars(select(Notification).where(Notification.event == event)))


def drain():
    while (ident := automation.claim_next()) is not None:
        automation.dispatch(ident)


def test_scheduling_respects_time_and_prevents_duplicate_reminders(client, headers, today):
    add_member(client, headers, today, expiry=today + timedelta(days=5), due_on=today + timedelta(days=5))
    with transaction() as db:
        config = db.scalar(select(GymSettings))
        config.send_hour, config.send_minute = 9, 15
    assert schedule(today, 9, 14) == 0
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(lambda _: schedule(today, 9, 15), range(2))) == 2
    assert schedule(today, 11) == 0
    reminders = find_events("expiry_5")
    assert len(reminders) == 1 and "Rahul Patel" in reminders[0].body
    assert len(find_events("birthday")) == 1
    drain()
    assert find_events("expiry_5")[0].status == "simulated"
    response = client.get("/api/notifications?group=successful&channel=whatsapp", headers=headers)
    assert any(row["event"] == "expiry_5" and row["sent_at"] for row in response.json())


def test_renewal_and_successful_payment_cancel_queued_messages(client, headers, today):
    expiry = today - timedelta(days=5)
    member, plan = add_member(client, headers, expiry, expiry=expiry + timedelta(days=5), due_on=today)
    mid = member["membership"]["id"]
    assert schedule(today) >= 1
    assert find_events("expiry_today")
    paid = client.post("/api/payments", headers=headers, json={"membership_id":mid,"amount":"800","mode":"cash"})
    assert paid.status_code == 201, paid.text
    renewed = client.post(f"/api/members/{member['id']}/renew", headers=headers, json={"plan_id":plan["id"]})
    assert renewed.status_code == 200
    drain()
    assert find_events("expiry_today")[0].status == "cancelled"
    assert find_events("payment")[0].status == "simulated"


def test_paid_membership_suppresses_queued_final_fee_reminder(client, headers, today):
    member, _ = add_member(client, headers, today - timedelta(days=20), expiry=today - timedelta(days=5))
    assert schedule(today) >= 1
    assert find_events("final_due")
    response = client.post("/api/payments", headers=headers, json={
        "membership_id":member["membership"]["id"],"amount":"800","mode":"upi"})
    assert response.status_code == 201, response.text
    drain()
    assert find_events("final_due")[0].status == "cancelled"
    assert find_events("payment")[0].status == "simulated"


def test_consent_revocation_and_pause(client, headers, today):
    member, _ = add_member(client, headers, today, expiry=today + timedelta(days=5), consent=[])
    assert schedule(today) == 0
    assert client.post("/api/automation/send", headers=headers, json={
        "member_id":member["id"],"channel":"whatsapp","event":"announcement"}).status_code == 422
    with transaction() as db:
        db.get(Member, member["id"]).consent = ["whatsapp"]
        db.scalar(select(GymSettings)).active = False
    assert schedule(today) == 0
    with transaction() as db:
        db.scalar(select(GymSettings)).active = True
    assert schedule(today) > 0
    with transaction() as db:
        db.get(Member, member["id"]).consent = []
    drain()
    assert find_events("expiry_5")[0].status == "cancelled"


def test_temporary_and_ambiguous_provider_failures(client, headers, today, monkeypatch):
    add_member(client, headers, today, expiry=today + timedelta(days=5))
    schedule(today)

    def temporary(*args):
        raise DeliveryError("Rate limited", retry=True, delay=120)

    monkeypatch.setattr(automation, "deliver", temporary)
    drain()
    notice = find_events("expiry_5")[0]
    assert notice.status == "retry" and notice.attempts == 1 and notice.failure_reason == "Rate limited"
    with transaction() as db:
        db.get(Notification, notice.id).next_attempt = automation.now() - timedelta(seconds=1)

    def ambiguous(*args):
        raise DeliveryError("No provider acknowledgement", uncertain=True)

    monkeypatch.setattr(automation, "deliver", ambiguous)
    drain()
    assert find_events("expiry_5")[0].status == "uncertain"
    assert client.post(f"/api/notifications/{notice.id}/retry", headers=headers).status_code == 409
