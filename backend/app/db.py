from contextlib import contextmanager
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env", extra="ignore"
    )
    database_url: str = "postgresql+psycopg://gym:gym_local@localhost:5432/gym"
    jwt_secret: str = "local-demo-only-do-not-use-in-production"
    demo_mode: bool = True
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    whatsapp_api_version: str = ""
    whatsapp_phone_id: str = ""
    whatsapp_token: str = ""
    whatsapp_app_secret: str = ""
    whatsapp_verify_token: str = ""
    msg91_key: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""


settings = Settings()
if not settings.demo_mode and (
    len(settings.jwt_secret) < 32 or
    settings.jwt_secret in {"local-demo-only-do-not-use-in-production",
                            "replace-with-a-random-secret-of-at-least-32-characters"}
):
    raise RuntimeError("Set JWT_SECRET to a random value of at least 32 characters")
engine = create_engine(settings.database_url, pool_pre_ping=True)
if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")


class Base(DeclarativeBase):
    pass


Session = sessionmaker(engine, expire_on_commit=False)


def database():
    with Session() as db:
        try:
            yield db
        finally:
            db.rollback()


@contextmanager
def transaction():
    with Session.begin() as db:
        yield db
