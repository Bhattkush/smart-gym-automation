from datetime import timedelta
from decimal import Decimal
from io import BytesIO

import pytest
from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db import transaction
from app.models import Owner

from conftest import EMAIL, PASSWORD


def add_member(client, headers, today, *, phone="+919876543210", expiry=None, due_on=None, consent=None):
    plan = client.post("/api/plans", headers=headers, json={"name": "30-day plan", "days": 30, "price": "800.00"})
    assert plan.status_code == 201, plan.text
    payload = {
        "name": "Rahul Patel", "phone": phone, "email": "rahul@example.com",
        "birth_date": today.replace(year=1996).isoformat(), "notes": "Morning slot",
        "consent": consent if consent is not None else ["whatsapp"],
        "membership": {"plan_id": plan.json()["id"], "start": today.isoformat(),
                       "expiry": expiry.isoformat() if expiry else None,
                       "due_on": due_on.isoformat() if due_on else None},
    }
    result = client.post("/api/members", headers=headers, json=payload)
    assert result.status_code == 201, result.text
    return result.json(), plan.json()


def test_owner_authentication_and_singleton(client, headers):
    assert client.get("/api/members").status_code == 401
    assert client.post("/api/auth/login", json={"email": EMAIL, "password": "incorrect"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "member@example.com", "password": PASSWORD}).status_code == 401
    assert client.get("/api/accounts", headers=headers).status_code == 404
    assert client.get("/api/platform", headers=headers).status_code == 404
    assert client.get("/api/auth/me", headers=headers).json()["email"] == EMAIL
    with pytest.raises(IntegrityError), transaction() as db:
        db.add(Owner(id=2, gym_id=1, email="other@example.com", name="Other Owner", password="example"))
    with transaction() as db:
        assert db.scalar(select(Owner)).email == EMAIL


def test_password_change_revokes_sessions(client, headers):
    updated = client.put("/api/settings/password", headers=headers,
                         json={"current_password": PASSWORD, "new_password": "Updated-Owner-Password"})
    assert updated.status_code == 200, updated.text
    assert client.get("/api/auth/me", headers=headers).status_code == 401
    replacement = {"Authorization": "Bearer " + updated.json()["access_token"]}
    assert client.get("/api/auth/me", headers=replacement).status_code == 200


def test_member_renewal_keeps_history_and_visit_eligibility(client, headers, today):
    member, plan = add_member(client, headers, today)
    assert member["membership"]["expiry"] == (today + timedelta(days=29)).isoformat()
    renewed = client.post(f"/api/members/{member['id']}/renew", headers=headers, json={"plan_id": plan["id"]})
    assert renewed.status_code == 200, renewed.text
    assert renewed.json()["expiry"] == (today + timedelta(days=59)).isoformat()
    details = client.get(f"/api/members/{member['id']}", headers=headers).json()
    assert [item["state"] for item in details["history"]] == ["upcoming", "renewed"]
    assert details["status"] == "active"
    entry = {"code": member["code"], "method": "manual"}
    assert client.post("/api/attendance", headers=headers, json=entry).status_code == 201
    assert client.post("/api/attendance", headers=headers, json=entry).status_code == 409
    visits = client.get(f"/api/attendance?from_date={today}&to_date={today}", headers=headers).json()
    assert len(visits) == 1 and visits[0]["membership_status"] == "active"
    assert client.post("/api/attendance", headers=headers, json={**entry, "action": "exit"}).status_code == 201
    suspended = {"name": member["name"], "phone": member["phone"], "state": "suspended"}
    assert client.put(f"/api/members/{member['id']}", headers=headers, json=suspended).status_code == 200
    assert client.post("/api/attendance", headers=headers, json=entry).status_code == 201


def test_fees_partial_payment_duplicate_reference_receipt_and_refund(client, headers, today):
    member, _ = add_member(client, headers, today)
    membership = member["membership"]["id"]
    payment = {"membership_id": membership, "amount": "300", "mode": "upi", "reference": "UPI-TEST"}
    response = client.post("/api/payments", headers=headers, json=payment)
    assert response.status_code == 201
    receipt_id = response.json()["id"]
    duplicate = client.post("/api/payments", headers=headers, json=payment)
    assert duplicate.json()["id"] == receipt_id
    view = client.get("/api/balances", headers=headers).json()[0]
    assert view["payment_status"] == "partial" and Decimal(str(view["balance"])) == Decimal("500.00")
    excessive = {**payment, "reference": "TOO-MUCH", "amount": "500.01"}
    assert client.post("/api/payments", headers=headers, json=excessive).status_code == 422
    full = {**payment, "reference": "FINAL-TEST", "amount": "500"}
    assert client.post("/api/payments", headers=headers, json=full).status_code == 201
    assert client.get("/api/balances", headers=headers).json() == []
    receipt = client.get(f"/api/payments/{receipt_id}/receipt", headers=headers)
    assert receipt.headers["content-type"] == "application/pdf" and receipt.content.startswith(b"%PDF")
    refund = client.post(f"/api/payments/{receipt_id}/refund", headers=headers, json={"amount":"100","reference":"REF-TEST"})
    assert refund.status_code == 201
    balance = client.get("/api/balances", headers=headers).json()[0]["balance"]
    assert Decimal(str(balance)) == Decimal("100.00")


def test_archive_search_notes_and_three_report_formats(client, headers, today):
    member, _ = add_member(client, headers, today)
    assert client.get("/api/members?q=Rahul", headers=headers).json()[0]["notes"] == "Morning slot"
    assert client.delete(f"/api/members/{member['id']}", headers=headers).status_code == 200
    assert client.get("/api/members", headers=headers).json() == []
    assert client.get("/api/members?status=archived", headers=headers).json()[0]["id"] == member["id"]
    for ext in ("csv", "xlsx", "pdf"):
        result = client.get(f"/api/reports/members?format={ext}", headers=headers)
        assert result.status_code == 200, result.text
        if ext == "csv":
            assert "Morning slot" in result.text
        elif ext == "xlsx":
            assert load_workbook(BytesIO(result.content)).active["B2"].value == "Rahul Patel"
        else:
            assert result.content.startswith(b"%PDF")
