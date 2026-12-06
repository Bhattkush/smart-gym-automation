"""Create repeatable demonstration data or bootstrap the gym owner."""

import argparse
import os
import random
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from .automation import log, queue
from .db import settings, transaction
from .domain import create_gym, local_now, new_member, renew
from .models import Attendance, Membership, Notification, Payment, Plan, Owner
from .security import hash_password

NAMES = (
    "Aarav Sharma,Diya Patel,Kabir Mehta,Aisha Khan,Rohan Gupta,Ananya Rao,Vikram Singh,"
    "Meera Iyer,Rahul Patel,Priya Desai,Arjun Nair,Neha Verma,Siddharth Jain,Sana Ali,Karan Shah,"
    "Ishita Das,Dev Malhotra,Pooja Joshi,Aditya Reddy,Riya Soni,Aryan Kapoor,Kavya Shah,"
    "Nikhil Roy,Sneha Kulkarni,Varun Sethi,Simran Kaur,Om Bhat,Tanvi Jain,Manav Shah,"
    "Ira Rao,Neil Sinha,Kiara Bose,Jay Menon,Tara Sen,Vir Khanna,Aanya Bose,"
    "Ishan Roy,Avni Kumar,Veer Malik,Noor Saxena,Yash Lal,Anvi Modi,Reyansh Shah,Anaya Nair,"
    "Daksh Arora,Nisha Vyas,Mihir Dave,Sia Suri"
).split(",")


def seed():
    if not settings.demo_mode:
        raise SystemExit("Demo seed requires DEMO_MODE=true")
    with transaction() as db:
        if db.scalar(select(Owner)):
            return
        gym = create_gym(db, "Form & Force Studio", active=True)
        today = local_now(gym).date()
        rng = random.Random(34)
        tz = ZoneInfo(gym.timezone)
        plans = [Plan(gym_id=gym.id, name=name, days=days, price=price)
                 for name, days, price in [("Monthly", 30, 800), ("Quarterly", 90, 2000),
                                          ("Half-yearly", 180, 3500), ("Annual", 365, 6000)]]
        db.add_all(plans)
        db.flush()
        roster = []
        for i, name in enumerate(reversed(NAMES)):
            offset = (i % 25) - 5
            if i >= len(NAMES) - 7:
                offset = [13, 8, 3, 12, 0, 4, -2][i - (len(NAMES) - 7)]
            plan = rng.choices(plans, [5, 3, 2, 1])[0]
            end = today + timedelta(days=offset)
            start = end - timedelta(days=plan.days - 1)
            joined = min(start, today - timedelta(days=i % 7)) if i < 41 else today - timedelta(days=(47-i) // 2)
            birth = today.replace(year=1996)
            member = new_member(db, gym.id, {
                "name": name, "joined": joined, "phone": f"+91900000{i:04d}",
                "email": name.lower().replace(" ", ".") + "@example.com",
                "birth_date": birth if i == 10 else birth - timedelta(days=i + 10),
                "notes": "Prefers morning visits." if i % 8 == 0 else None,
                "consent": ["whatsapp", "sms", "email"],
            })
            if i % 3 != 0:
                for month_back in range(1, 6):
                    if (i + month_back) % (month_back + 3) == 0:
                        continue
                    month_index = today.year * 12 + today.month - 1 - month_back
                    old_start = today.replace(year=month_index // 12, month=month_index % 12 + 1, day=3 + i % 18)
                    history = Membership(gym_id=gym.id, member_id=member.id, plan_id=plans[0].id,
                                         start=old_start, expiry=old_start + timedelta(days=29),
                                         due_on=old_start, fee=800, state="renewed")
                    db.add(history)
                    db.flush()
                    db.add(Payment(gym_id=gym.id, membership_id=history.id, paid_on=old_start, amount=800,
                                   mode="upi", reference=f"HISTORY-{i:03d}-{month_back}"))
            due = today if i == 44 else end
            current = renew(db, member, plan, today, start=start, expiry=end, due_on=due)
            roster.append((member, current))
            if i % 9 not in (0, 1) and i != 44:
                db.add(Payment(gym_id=gym.id, membership_id=current.id,
                               paid_on=today if i in (7, 12, 17, 22, 47) else min(today, start),
                               amount=plan.price, mode=["upi", "cash", "bank"][i % 3], reference=f"DEMO-{i:03d}"))
            if i < 36:
                for day in range(7):
                    if (i + day * 3) % 7 > (4 if day < 2 else 3):
                        continue
                    entered = datetime.combine(today - timedelta(days=day), time(6 + i % 7, i % 60), tz)
                    db.add(Attendance(gym_id=gym.id, member_id=member.id, entered_at=entered,
                                      exited_at=entered + timedelta(minutes=55) if day or i % 4 else None,
                                      method=["member_id", "manual"][i % 2]))
        password = hash_password("DemoStudio2026!")
        db.add(Owner(id=1, gym_id=gym.id, name="Alex Morgan", email="owner@formforce.demo", password=password))
        for index, (member, membership) in enumerate(roster[-4:]):
            queue(db, gym, member, membership, "announcement", f"demo:announcement:{index}", channels=["whatsapp"])
        db.flush()
        for index, item in enumerate(db.scalars(select(Notification).where(Notification.gym_id == gym.id))):
            log(db, item, "failed" if index == 1 else "simulated", "Sample notification history")


def bootstrap():
    email = os.environ["BOOTSTRAP_OWNER_EMAIL"].strip().lower()
    password = os.environ["BOOTSTRAP_OWNER_PASSWORD"]
    if len(password) < 12 or len(password) > 128 or "@" not in email:
        raise SystemExit("Set a valid owner email and a password of 12 to 128 characters")
    if not settings.demo_mode and email == "owner@formforce.demo":
        raise SystemExit("Use a live owner email for this installation")
    with transaction() as db:
        if db.scalar(select(Owner)):
            raise SystemExit("The owner account already exists")
        gym = create_gym(db, os.environ.get("BOOTSTRAP_GYM_NAME", "My Gym"))
        db.add(Owner(id=1, gym_id=gym.id, name=os.environ.get("BOOTSTRAP_OWNER_NAME", "Gym Owner"),
                     email=email, password=hash_password(password)))



if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bootstrap-owner", action="store_true")
    args = parser.parse_args()
    bootstrap() if args.bootstrap_owner else seed()
