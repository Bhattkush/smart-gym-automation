from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select

from . import schemas as s
from .automation import automation_settings, queue
from .db import database
from .domain import (balance, data, get, latest, local_now, member_data,
                     membership_data, new_member, renew, scoped)
from .models import Attendance, Gym, Member, Membership, Payment, Plan, now
from .security import current_owner as owner, audit

router = APIRouter()


def today_for(db, user):
    return local_now(db.get(Gym, user.gym_id)).date()


def save(db, user, action, record):
    db.flush()
    audit(db, user, action, f"{record.__tablename__}/{record.id}")
    db.commit()


@router.get("/members")
def members(q: str = Query(default="", max_length=120), limit: int = Query(100, ge=1, le=250),
            offset: int = Query(0, ge=0),
            status: Literal["active", "expired", "inactive", "suspended", "frozen", "cancelled", "upcoming", "archived"] | None = None, user=Depends(owner), db=Depends(database)):
    stmt = scoped(Member, user.gym_id)
    if status == "archived":
        stmt = stmt.where(Member.state == "archived")
    else:
        stmt = stmt.where(Member.state != "archived")
    if q:
        stmt = stmt.where(or_(Member.name.icontains(q, autoescape=True),
                              Member.phone.icontains(q, autoescape=True),
                              Member.code.icontains(q, autoescape=True)))
    today = today_for(db, user)
    if status:
        results = [member_data(db, row, today) for row in db.scalars(stmt.order_by(Member.id.desc()))]
        return [row for row in results if row["status"] == status][offset:offset + limit]
    return [member_data(db, row, today) for row in db.scalars(
        stmt.order_by(Member.id.desc()).offset(offset).limit(limit))]


@router.post("/members", status_code=201)
def register(payload: s.Registration, user=Depends(owner), db=Depends(database)):
    gym = db.get(Gym, user.gym_id)
    today = local_now(gym).date()
    fields = payload.model_dump(exclude={"membership"})
    fields["joined"] = fields["joined"] or today
    if fields["birth_date"] and fields["birth_date"] > today:
        raise HTTPException(422, "Date of birth cannot be in the future")
    member = new_member(db, gym.id, fields)
    membership = None
    if payload.membership:
        plan = get(db, Plan, gym.id, payload.membership.plan_id)
        membership = renew(db, member, plan, today, **payload.membership.model_dump(exclude={"plan_id"}))
        member.state = payload.state
    if automation_settings(db, gym.id).welcome_messages:
        queue(db, gym, member, membership, "welcome", f"welcome:{member.id}")
    save(db, user, "member.register", member)
    return member_data(db, member, today)


@router.get("/members/{ident}")
def detail(ident: int, user=Depends(owner), db=Depends(database)):
    member = get(db, Member, user.gym_id, ident)
    today = today_for(db, user)
    history = [membership_data(db, row, today) for row in db.scalars(
        scoped(Membership, user.gym_id).where(Membership.member_id == ident).order_by(Membership.id.desc()))]
    return {**member_data(db, member, today), "history": history}


@router.put("/members/{ident}")
def edit_member(ident: int, payload: s.MemberInput, user=Depends(owner), db=Depends(database)):
    member = get(db, Member, user.gym_id, ident, lock=True)
    if member.state == "archived":
        raise HTTPException(409, "This member was archived")
    if payload.birth_date and payload.birth_date > today_for(db, user):
        raise HTTPException(422, "Date of birth cannot be in the future")
    for key, value in payload.model_dump().items():
        if key != "joined" or value:
            setattr(member, key, value)
    save(db, user, "member.edit", member)
    return member_data(db, member, today_for(db, user))


@router.delete("/members/{ident}")
def archive_member(ident: int, user=Depends(owner), db=Depends(database)):
    member = get(db, Member, user.gym_id, ident, lock=True)
    member.state = "archived"
    member.consent = []
    visit = db.scalar(scoped(Attendance, user.gym_id).where(
        Attendance.member_id == ident, Attendance.exited_at.is_(None)))
    if visit:
        visit.exited_at = now()
    save(db, user, "member.archive", member)
    return {"status": "archived"}


@router.get("/plans")
def plans(user=Depends(owner), db=Depends(database)):
    stmt = scoped(Plan, user.gym_id).order_by(Plan.days)
    return [data(row) for row in db.scalars(stmt)]


@router.post("/plans", status_code=201)
@router.put("/plans/{ident}")
def save_plan(payload: s.PlanInput, ident: int | None = None, user=Depends(owner), db=Depends(database)):
    record = get(db, Plan, user.gym_id, ident) if ident else Plan(gym_id=user.gym_id)
    for key, value in payload.model_dump().items():
        setattr(record, key, value)
    db.add(record)
    save(db, user, "plan.save", record)
    return data(record)


@router.post("/members/{ident}/renew")
def renew_member(ident: int, payload: s.Renewal, user=Depends(owner), db=Depends(database)):
    gym = db.get(Gym, user.gym_id)
    member = get(db, Member, gym.id, ident, lock=True)
    today = local_now(gym).date()
    plan = get(db, Plan, gym.id, payload.plan_id)
    membership = renew(db, member, plan, today, **payload.model_dump(exclude={"plan_id"}))
    if automation_settings(db, gym.id).renewal_messages:
        queue(db, gym, member, membership, "renewal", f"renewal:{membership.id}")
    save(db, user, "membership.renew", membership)
    return membership_data(db, membership, today)


@router.put("/members/{ident}/membership")
def edit_membership(ident: int, payload: s.MembershipEdit, user=Depends(owner), db=Depends(database)):
    member = get(db, Member, user.gym_id, ident, lock=True)
    record = latest(db, member)
    if member.state == "archived" or not record or record.state not in ("current", "frozen"):
        raise HTTPException(409, "This member has no editable membership")
    db.refresh(record, with_for_update=True)
    if payload.expiry < payload.start:
        raise HTTPException(422, "Expiry must be on or after the start date")
    previous = db.scalar(scoped(Membership, user.gym_id).where(
        Membership.member_id == member.id, Membership.id != record.id,
        Membership.state == "renewed", Membership.start <= payload.expiry,
        Membership.expiry >= payload.start).limit(1))
    if previous and payload.start != record.start:
        raise HTTPException(422, "New dates overlap a previous membership")
    paid = record.fee - balance(db, record)
    if payload.fee < paid:
        raise HTTPException(422, "The fee cannot be lower than the amount paid")
    for key, value in payload.model_dump().items():
        setattr(record, key, value)
    save(db, user, "membership.edit", record)
    return membership_data(db, record, today_for(db, user))


@router.post("/members/{ident}/membership/{action}")
def change_membership(ident: int, action: Literal["freeze", "resume", "cancel"],
                      user=Depends(owner), db=Depends(database)):
    member = get(db, Member, user.gym_id, ident, lock=True)
    record = latest(db, member)
    today = today_for(db, user)
    if member.state == "archived" or not record or record.state not in ("current", "frozen"):
        raise HTTPException(409, "Member has no current membership")
    if action == "freeze":
        if record.state != "current" or record.expiry < today:
            raise HTTPException(409, "Only a current membership can be frozen")
        record.state, record.frozen_on = "frozen", today
    elif action == "resume":
        if record.state != "frozen":
            raise HTTPException(409, "This membership is already running")
        record.expiry += today - record.frozen_on
        record.state, record.frozen_on = "current", None
    else:
        record.state, record.frozen_on = "cancelled", None
    save(db, user, f"membership.{action}", record)
    return membership_data(db, record, today)


@router.get("/payments")
def payments(member_id: int | None = None, user=Depends(owner), db=Depends(database)):
    stmt = select(Payment, Membership, Member).join(
        Membership, Payment.membership_id == Membership.id
    ).join(Member, Membership.member_id == Member.id).where(Payment.gym_id == user.gym_id)
    if member_id:
        stmt = stmt.where(Member.id == member_id)
    return [{**data(pay), "member": member.name, "member_id": member.id,
             "plan": db.get(Plan, membership.plan_id).name} for pay, membership, member in
            db.execute(stmt.order_by(Payment.paid_on.desc(), Payment.id.desc()).limit(250))]


@router.get("/balances")
def balances(user=Depends(owner), db=Depends(database)):
    today = today_for(db, user)
    output = []
    for record, member in db.execute(select(Membership, Member).join(
            Member, Membership.member_id == Member.id
    ).where(Membership.gym_id == user.gym_id)):
        view = membership_data(db, record, today)
        if view["balance"]:
            output.append({**view, "member": member.name, "code": member.code})
    return sorted(output, key=lambda row: row["due_on"])


@router.post("/payments", status_code=201)
def record_payment(payload: s.PaymentInput, user=Depends(owner), db=Depends(database)):
    membership = get(db, Membership, user.gym_id, payload.membership_id)
    member = get(db, Member, user.gym_id, membership.member_id, lock=True)
    db.refresh(membership, with_for_update=True)
    today = today_for(db, user)
    if payload.paid_on and payload.paid_on > today:
        raise HTTPException(422, "Payment date cannot be in the future")
    if payload.reference:
        existing = db.scalar(scoped(Payment, user.gym_id).where(Payment.reference == payload.reference))
        if existing:
            if (existing.membership_id, existing.amount, existing.mode) == (membership.id, payload.amount, payload.mode):
                return data(existing)
            raise HTTPException(409, "Reference is already used for another transaction")
    if payload.amount > balance(db, membership):
        raise HTTPException(422, "Amount exceeds the outstanding balance")
    fields = payload.model_dump()
    fields["paid_on"] = fields["paid_on"] or today
    payment = Payment(gym_id=user.gym_id, **fields)
    db.add(payment)
    db.flush()
    if automation_settings(db, user.gym_id).payment_messages:
        queue(db, db.get(Gym, user.gym_id), member, membership, "payment",
              f"payment:{payment.id}", amount=payment.amount)
    save(db, user, "payment.record", payment)
    return data(payment)


@router.post("/payments/{ident}/refund", status_code=201)
def refund(ident: int, payload: s.RefundInput, user=Depends(owner), db=Depends(database)):
    payment = get(db, Payment, user.gym_id, ident)
    membership = get(db, Membership, user.gym_id, payment.membership_id)
    get(db, Member, user.gym_id, membership.member_id, lock=True)
    db.refresh(membership, with_for_update=True)
    existing = db.scalar(scoped(Payment, user.gym_id).where(Payment.reference == payload.reference))
    if existing:
        if existing.refund_of == ident and existing.amount == -payload.amount:
            return data(existing)
        raise HTTPException(409, "Reference is already used for another transaction")
    refunded = sum(-row.amount for row in db.scalars(scoped(Payment, user.gym_id).where(Payment.refund_of == ident)))
    if payment.amount <= 0 or refunded + payload.amount > payment.amount:
        raise HTTPException(422, "Refund exceeds the original payment")
    row = Payment(gym_id=user.gym_id, membership_id=membership.id, mode=payment.mode,
                  amount=-payload.amount, paid_on=today_for(db, user), reference=payload.reference, refund_of=ident)
    db.add(row)
    save(db, user, "payment.refund", row)
    return data(row)


@router.get("/attendance")
def attendance(member_id: int | None = None, from_date: date | None = None, to_date: date | None = None,
               present: bool = False, q: str = Query(default="", max_length=120), user=Depends(owner),
               db=Depends(database)):
    stmt = select(Attendance, Member).join(Member, Member.id == Attendance.member_id).where(
        Attendance.gym_id == user.gym_id)
    if member_id:
        stmt = stmt.where(Member.id == member_id)
    if q:
        stmt = stmt.where(or_(Member.name.icontains(q, autoescape=True), Member.code.icontains(q, autoescape=True)))
    if present:
        stmt = stmt.where(Attendance.exited_at.is_(None))
    tz = ZoneInfo(db.get(Gym, user.gym_id).timezone)
    if from_date and to_date and from_date > to_date:
        raise HTTPException(422, "End date must follow the start date")
    if from_date:
        stmt = stmt.where(Attendance.entered_at >= datetime.combine(from_date, time.min, tz))
    if to_date:
        stmt = stmt.where(Attendance.entered_at < datetime.combine(to_date + timedelta(days=1), time.min, tz))
    today = today_for(db, user)
    return [{**data(visit), "member": member.name, "code": member.code,
             "membership_status": member_data(db, member, today)["status"]} for visit, member in
            db.execute(stmt.order_by(Attendance.entered_at.desc()).limit(300))]


@router.post("/attendance", status_code=201)
def mark_attendance(payload: s.VisitInput, user=Depends(owner), db=Depends(database)):
    match = Member.code == payload.code.upper()
    member = db.scalar(scoped(Member, user.gym_id).where(match).with_for_update())
    if not member:
        raise HTTPException(404, "Member code not found")
    current = db.scalar(scoped(Attendance, user.gym_id).where(
        Attendance.member_id == member.id, Attendance.exited_at.is_(None)))
    if payload.action == "exit":
        if not current:
            raise HTTPException(409, "This member has already checked out")
        current.exited_at = now()
    else:
        if current:
            raise HTTPException(409, "This member is already checked in")
        if member.state == "archived":
            raise HTTPException(422, "This member was archived")
        current = Attendance(gym_id=user.gym_id, member_id=member.id, method=payload.method)
        db.add(current)
    save(db, user, f"attendance.{payload.action}", current)
    return {**data(current), "member": member.name, "code": member.code}
