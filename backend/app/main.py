from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from . import control, operations, reports, schemas
from .db import database, settings
from .domain import data
from .models import Gym, Owner
from .security import audit, current_owner, hash_password, login_limit, token, verify_password

app = FastAPI(title="Form & Force Gym Management")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins.split(","),
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"])
DUMMY_HASH = hash_password("invalid-sign-in-placeholder")


@app.exception_handler(IntegrityError)
def database_conflict(_, exc):
    return JSONResponse(status_code=409, content={"detail": "A conflicting record already exists"})


def identity(db, user):
    gym = db.get(Gym, user.gym_id) if user.gym_id else None
    return {**data(user, ("password", "token_version")), "gym": gym.name if gym else None,
            "timezone": gym.timezone if gym else None, "demo": settings.demo_mode}


@app.get("/api/health")
def health(db=Depends(database)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "demo": settings.demo_mode}


@app.post("/api/auth/login", dependencies=[Depends(login_limit)])
def login(payload: schemas.Login, db=Depends(database)):
    user = db.scalar(select(Owner).where(Owner.email == payload.email))
    valid = verify_password(payload.password, user.password if user else DUMMY_HASH)
    if not valid or not user or (not settings.demo_mode and user.email == "owner@formforce.demo"):
        raise HTTPException(401, "Email or password is incorrect")
    audit(db, user, "auth.login", user.id)
    db.commit()
    return {"access_token": token(user), "user": identity(db, user)}


@app.get("/api/auth/me")
def me(user=Depends(current_owner), db=Depends(database)):
    return identity(db, user)


for router in (operations.router, control.router, reports.router):
    app.include_router(router, prefix="/api")
