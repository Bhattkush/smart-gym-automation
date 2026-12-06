import os
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app import db
from app.domain import create_gym
from app.main import app
from app.models import Owner
from app.security import hash_password

PASSWORD = "Secure-Test-Owner-2026"
EMAIL = "owner@example.com"


@pytest.fixture
def database_engine(request, monkeypatch):
    url = os.environ.get("TEST_DATABASE_URL")
    admin_engine = None
    schema = None
    if url:
        schema = "test_" + uuid.uuid4().hex
        admin_engine = create_engine(make_url(url))
        with admin_engine.begin() as connection:
            connection.exec_driver_sql(f"CREATE SCHEMA {schema}")
        engine = create_engine(make_url(url), connect_args={"options": f"-c search_path={schema}"})
    else:
        tmp_path = request.getfixturevalue('tmp_path')
        engine = create_engine(f"sqlite:///{tmp_path / 'gym-tests.sqlite3'}")

        @event.listens_for(engine, "connect")
        def foreign_keys(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")

    session = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(db, "Session", session)
    monkeypatch.setattr(db.settings, "demo_mode", True)
    db.Base.metadata.create_all(engine)
    with session.begin() as transaction:
        gym = create_gym(transaction, "Test Gym", active=True)
        transaction.add(Owner(id=1, gym_id=gym.id, email=EMAIL, name="Gym Owner",
                              password=hash_password(PASSWORD)))
    yield engine
    engine.dispose()
    if admin_engine:
        with admin_engine.begin() as connection:
            connection.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
        admin_engine.dispose()


@pytest.fixture
def client(database_engine):
    return TestClient(app)


@pytest.fixture
def headers(client):
    response = client.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture
def today():
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()
