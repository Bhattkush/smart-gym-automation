import csv
import io
from collections import Counter
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Literal
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import select

from .automation import automation_settings
from .db import database, settings
from .domain import get, local_now, member_data, membership_data, scoped
from .models import Attendance, Gym, Member, Membership, Notification, Payment, Plan
from .operations import owner

router = APIRouter()
Report = Literal["daily-collections", "monthly-revenue", "pending-fees", "expired-memberships",
                 "upcoming-expiry", "attendance", "registrations", "members"]


def first_month(today, months_back):
    index = today.year * 12 + today.month - 1 - months_back
    return date(index // 12, index % 12 + 1, 1)


@router.get("/dashboard")
def dashboard(user=Depends(owner), db=Depends(database)):
    gym = db.get(Gym, user.gym_id)
    today = local_now(gym).date()
    members = [member_data(db, item, today) for item in db.scalars(
        scoped(Member, gym.id).where(Member.state != "archived").order_by(Member.id.desc()))]
    payments = list(db.scalars(scoped(Payment, gym.id).where(Payment.paid_on >= first_month(today, 5))))
    this_month = sum((p.amount for p in payments if p.paid_on >= first_month(today, 0)), Decimal("0"))
    day_total = sum((p.amount for p in payments if p.paid_on == today), Decimal("0"))
    cycles = [(row, membership_data(db, cycle, today)) for cycle, row in db.execute(
        select(Membership, Member).join(Member, Membership.member_id == Member.id)
        .where(Membership.gym_id == gym.id))]
    tz = ZoneInfo(gym.timezone)
    midnight = datetime.combine(today, time.min, tz)
    visits = list(db.scalars(scoped(Attendance, gym.id).where(
        (Attendance.entered_at >= midnight - timedelta(days=6)) | Attendance.exited_at.is_(None))))
    active = [member for member in members if member["status"] == "active"]
    revenue = []
    for index in range(5, -1, -1):
        start = first_month(today, index)
        revenue.append({"month": start.strftime("%b"), "amount": sum(
            (p.amount for p in payments if p.paid_on.year == start.year and p.paid_on.month == start.month), Decimal("0"))})
    expiry = sorted(
        [member for member in members if member["status"] in ("active", "upcoming") and
         today <= member["membership"]["expiry"] <= today + timedelta(days=14)],
        key=lambda member: member["membership"]["expiry"])
    actions = []
    for member, cycle in cycles:
        if cycle["balance"] and cycle["due_on"] <= today:
            actions.append({"kind": "overdue" if cycle["due_on"] < today else "due", "name": member.name,
                            "date": cycle["due_on"], "amount": cycle["balance"], "member_id": member.id})
    for member in expiry:
        day = member["membership"]["expiry"]
        actions.append({"kind": "expiring" if day == today else "renewal", "name": member["name"],
                        "date": day, "member_id": member["id"]})
    birthdays = [member for member in members if member["birth_date"] and
                 member["state"] == "active" and
                 (member["birth_date"].month, member["birth_date"].day) == (today.month, today.day)]
    actions.extend({"kind": "birthday", "name": member["name"], "date": today, "member_id": member["id"]}
                   for member in birthdays)
    priority = {"due": 0, "expiring": 1, "birthday": 2, "failed": 3, "overdue": 4, "renewal": 5}
    failed = list(db.scalars(scoped(Notification, gym.id).where(
        Notification.status.in_(["failed", "uncertain"])).order_by(Notification.id.desc()).limit(20)))
    for row in failed:
        actions.append({"kind": "failed", "name": db.get(Member, row.member_id).name,
                        "member_id": row.member_id})
    actions.sort(key=lambda action: (priority[action["kind"]], action.get("date", today)))
    counts = Counter(member["membership"]["plan"] for member in active)
    return {
        "today": today, "gym": gym.name, "members": len(members), "active": len(active),
        "expired": sum(member["status"] == "expired" for member in members),
        "birthdays": len(birthdays), "expiring_soon": len(expiry),
        "registrations": sum(member["joined"] >= first_month(today, 0) for member in members),
        "visits_today": sum(item.entered_at.astimezone(tz).date() == today for item in visits),
        "present": sum(item.exited_at is None for item in visits),
        "collections_today": day_total, "collections_month": this_month,
        "pending": sum((cycle["balance"] for _, cycle in cycles), Decimal("0")),
        "overdue": len({member.id for member, cycle in cycles if cycle["payment_status"] == "overdue"}),
        "revenue": revenue, "recent": members[:7], "upcoming": expiry[:10],
        "distribution": [{"name": name, "value": count} for name, count in counts.most_common()],
        "week": [{"day": day.strftime("%a"), "visits": sum(
            item.entered_at.astimezone(tz).date() == day for item in visits)}
                 for day in (today - timedelta(days=days) for days in range(6, -1, -1))],
        "actions": actions[:30], "action_counts": dict(Counter(action["kind"] for action in actions)),
        "automation_active": automation_settings(db, gym.id).active, "demo": settings.demo_mode,
    }


def safe_cell(value):
    raw = "" if value is None else str(value)
    return "'" + raw if isinstance(value, str) and raw.lstrip().startswith(("=", "+", "-", "@")) else raw


def export_file(title, headers, rows, ext, landscape_view=True):
    if ext == "csv":
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(headers)
        writer.writerows([[safe_cell(cell) for cell in row] for row in rows])
        content, mime = output.getvalue().encode("utf-8-sig"), "text/csv"
    elif ext == "xlsx":
        book = Workbook()
        sheet = book.active
        sheet.title = title[:31]
        sheet.append(headers)
        for row in rows:
            sheet.append([safe_cell(cell) if isinstance(cell, str) or isinstance(cell, datetime) else cell
                          for cell in row])
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        output = io.BytesIO()
        book.save(output)
        content, mime = output.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        output = io.BytesIO()
        doc = SimpleDocTemplate(output, pagesize=landscape(A3 if len(headers) > 9 else A4) if landscape_view else A4,
                                leftMargin=36, rightMargin=36, topMargin=40, bottomMargin=36)
        styles = getSampleStyleSheet()
        header_style = styles["BodyText"].clone("HeaderCell")
        header_style.textColor = colors.white
        table = Table([[Paragraph(escape(header), header_style) for header in headers], *[[Paragraph(escape(str(cell if cell is not None else "—")), styles["BodyText"])
                                   for cell in row] for row in rows]], repeatRows=1,
                      colWidths=[doc.width / len(headers)] * len(headers))
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#24184b")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f4f1fb")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
        ]))
        doc.build([Paragraph(escape(title), styles["Title"]), Spacer(1, 18), table])
        content, mime = output.getvalue(), "application/pdf"
    filename = "".join(ch for ch in title.lower().replace(" ", "-") if ch.isascii() and (ch.isalnum() or ch == "-"))
    return Response(content, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{filename}.{ext}"'})


@router.get("/payments/{ident}/receipt")
def receipt(ident: int, user=Depends(owner), db=Depends(database)):
    payment = get(db, Payment, user.gym_id, ident)
    membership = get(db, Membership, user.gym_id, payment.membership_id)
    title = f"Receipt {ident:06d}"
    plan = db.get(Plan, membership.plan_id)
    member = db.get(Member, membership.member_id)
    gym = db.get(Gym, user.gym_id)
    return export_file(title, ["Item", "Details"], [
        ("Gym", gym.name), ("Member", member.name), ("Member ID", member.code),
        ("Membership", plan.name), ("Date", payment.paid_on), ("Amount", f"INR {abs(payment.amount):,.2f}"),
        ("Method", payment.mode.upper()), ("Reference", payment.reference or f"FF-{payment.id:06d}"),
        ("Status", "Refunded" if payment.amount < 0 else "Payment recorded"),
    ], "pdf", False)


@router.get("/reports/{report}")
def report_export(report: Report, format: Literal["csv", "xlsx", "pdf"] = "csv",
                  from_date: date | None = None, to_date: date | None = None,
                  user=Depends(owner), db=Depends(database)):
    gym = db.get(Gym, user.gym_id)
    today = local_now(gym).date()
    start = from_date or (today if report == "daily-collections" else first_month(today, 0))
    end = to_date or (today + timedelta(days=30) if report == "upcoming-expiry" else today)
    if start > end or end - start > timedelta(days=730):
        raise HTTPException(422, "Choose a valid date range of up to two years")
    members = {row.id: row for row in db.scalars(scoped(Member, gym.id))}
    cycles = {row.id: row for row in db.scalars(scoped(Membership, gym.id))}
    tz = ZoneInfo(gym.timezone)
    visits = list(db.scalars(scoped(Attendance, gym.id).where(
        Attendance.entered_at >= datetime.combine(start, time.min, tz),
        Attendance.entered_at < datetime.combine(end + timedelta(days=1), time.min, tz))))
    rows = []
    if report in ("daily-collections", "monthly-revenue"):
        payments = list(db.scalars(scoped(Payment, gym.id).where(Payment.paid_on.between(start, end))
                                  .order_by(Payment.paid_on)))
        if report == "daily-collections":
            headers = ["Date", "Member", "Amount (INR)", "Mode", "Reference"]
            rows = [(p.paid_on, members[cycles[p.membership_id].member_id].name,
                     p.amount, p.mode, p.reference) for p in payments]
        else:
            headers = ["Month", "Net revenue (INR)"]
            totals = Counter()
            for payment in payments:
                totals[payment.paid_on.strftime("%Y-%m")] += payment.amount
            rows = sorted(totals.items())
    elif report in ("pending-fees", "expired-memberships", "upcoming-expiry"):
        headers = ["Member", "Plan", "Expiry", "Due date", "Balance (INR)", "Payment status"]
        for cycle in cycles.values():
            view = membership_data(db, cycle, today)
            if report == "upcoming-expiry" and (cycle.state != "current" or not max(start, today) <= cycle.expiry <= end):
                continue
            if report == "expired-memberships" and (
                    cycle.state != "current" or cycle.expiry >= today or
                    (from_date and cycle.expiry < start) or (to_date and cycle.expiry > end)):
                continue
            if report == "pending-fees" and (not view["balance"] or
                    (from_date and cycle.due_on < start) or (to_date and cycle.due_on > end)):
                continue
            rows.append((members[cycle.member_id].name, view["plan"], cycle.expiry, cycle.due_on,
                         view["balance"], view["payment_status"]))
    elif report == "attendance":
        headers = ["Member", "Entry", "Exit", "Method"]
        rows = [(members[v.member_id].name, v.entered_at.astimezone(tz),
                 v.exited_at.astimezone(tz) if v.exited_at else None, v.method) for v in visits]
    elif report == "registrations":
        headers = ["Member ID", "Member", "Registration date", "Email"]
        rows = [(m.code, m.name, m.joined, m.email) for m in members.values() if start <= m.joined <= end]
    else:
        headers = ["Member ID", "Name", "Mobile", "WhatsApp", "Email", "Joined", "Birth date",
                   "Plan", "Expiry", "Fee (INR)", "Balance (INR)", "Payment", "Status", "Notes"]
        for member in members.values():
            view = member_data(db, member, today)
            cycle = view["membership"] or {}
            rows.append((member.code, member.name, member.phone, member.whatsapp, member.email,
                         member.joined, member.birth_date, cycle.get("plan"), cycle.get("expiry"),
                         cycle.get("fee"), cycle.get("balance"), cycle.get("payment_status"),
                         view["status"], member.notes))
    return export_file(report.replace("-", " ").title(), headers, rows, format)
