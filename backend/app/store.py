import hashlib
import os
import secrets
import time

from argon2 import PasswordHasher
from dotenv import load_dotenv
from fastapi import HTTPException, Request
from sqlalchemy import create_engine, event, ForeignKey, JSON, String, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session

from .deployment import secure_cookies

load_dotenv()
engine = create_engine(os.getenv("DATABASE_URL", "sqlite:///./sehatpulse.db"))
passwords = PasswordHasher()

if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def sqlite_constraints(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password: Mapped[str]
    role: Mapped[str] = mapped_column(default="patient")
    synthetic: Mapped[bool] = mapped_column(default=False)


class Login(Base):
    __tablename__ = "sessions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires: Mapped[int]


class PasswordReset(Base):
    __tablename__ = "password_resets"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires: Mapped[int]


class FederatedIdentity(Base):
    __tablename__ = "federated_identities"
    provider: Mapped[str] = mapped_column(String(20), primary_key=True)
    subject: Mapped[str] = mapped_column(String(255), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class FederatedAttempt(Base):
    __tablename__ = "federated_attempts"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    provider: Mapped[str] = mapped_column(String(20))
    browser: Mapped[str] = mapped_column(String(64))
    nonce: Mapped[str] = mapped_column(String(128))
    verifier: Mapped[str] = mapped_column(String(128))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    linking_session: Mapped[str | None] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"))
    expires: Mapped[int] = mapped_column(index=True)


class Profile(Base):
    __tablename__ = "profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str]
    details: Mapped[dict] = mapped_column(JSON, default=dict)


class Entry(Base):
    __tablename__ = "health_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    profile: Mapped[int] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(32), index=True)
    data: Mapped[dict] = mapped_column(JSON)
    created: Mapped[int] = mapped_column(default=lambda: int(time.time()))


class DocumentSubmission(Base):
    __tablename__ = "document_submissions"
    profile: Mapped[int] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True)
    request_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    document: Mapped[int] = mapped_column(ForeignKey("health_entries.id", ondelete="CASCADE"), unique=True)


class PrescriptionDose(Base):
    __tablename__ = "prescription_doses"
    document: Mapped[int] = mapped_column(ForeignKey("health_entries.id", ondelete="CASCADE"), primary_key=True)
    medicine: Mapped[int] = mapped_column(primary_key=True)
    due: Mapped[int] = mapped_column(primary_key=True)
    next_notice: Mapped[int] = mapped_column(default=0)
    done: Mapped[bool] = mapped_column(default=False)


class Share(Base):
    __tablename__ = "shares"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    profile: Mapped[int] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    expires: Mapped[int]
    summary: Mapped[dict] = mapped_column(JSON)


class ConsultationDraft(Base):
    __tablename__ = "consultation_drafts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile: Mapped[int | None] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"), index=True)
    guest_key: Mapped[str | None] = mapped_column(String(64))
    expires: Mapped[int] = mapped_column(index=True)
    data: Mapped[dict] = mapped_column(JSON)
    saved_entry: Mapped[int | None] = mapped_column(ForeignKey("health_entries.id", ondelete="CASCADE"), unique=True)


def session():
    with Session(engine) as db:
        yield db


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def sign_in(db, user, response):
    raw = secrets.token_urlsafe(32)
    db.add(Login(id=hash_token(raw), user_id=user.id, expires=int(time.time()) + 43200))
    db.commit()
    response.set_cookie("sehat_session", raw, max_age=43200, httponly=True,
                        secure=secure_cookies(),
                        samesite="strict", path="/api")


def current(db, request: Request):
    raw = request.cookies.get("sehat_session")
    login = db.get(Login, hash_token(raw)) if raw else None
    user = db.get(User, login.user_id) if login and login.expires > time.time() else None
    return user if user and (not user.synthetic or os.getenv("DEMO_MODE", "false").lower() == "true") else None


def require_user(db, request):
    user = current(db, request)
    if not user:
        raise HTTPException(401, "Sign in to continue.")
    return user


def owns(db, request, profile_id):
    user = require_user(db, request)
    profile = db.get(Profile, profile_id)
    if not profile or profile.owner != user.id:
        raise HTTPException(404, "Profile not found.")
    return profile


def entries(db, profile, kind=None):
    query = select(Entry).where(Entry.profile == profile)
    if kind:
        query = query.where(Entry.kind == kind)
    return list(db.scalars(query.order_by(Entry.created.desc(), Entry.id.desc())))


def view(entry):
    return dict(id=entry.id, kind=entry.kind, data=entry.data, created=entry.created)


def add(db, profile, kind, data):
    entry = Entry(profile=profile, kind=kind, data=data)
    db.add(entry)
    db.commit()
    return view(entry)


def seed(db):
    if os.getenv("DEMO_MODE", "false").lower() != "true":
        return
    from .care import meal_plan

    for role, name in (("patient", "Ali"), ("doctor", "Dr. Noor")):
        email = f"{role}@demo.sehatpulse.test"
        if db.scalar(select(User.id).where(User.email == email)):
            continue
        user = User(name=name, email=email, password=passwords.hash("SehatDemo2026!"),
                    role=role, synthetic=True)
        db.add(user)
        db.flush()
        if role == "patient":
            profile = Profile(owner=user.id, name=name, details={
                "relationship": "Self", "conditions": "Type 2 diabetes",
                "allergies": "Penicillin", "city": "Lahore", "diet": "Vegetarian"})
            db.add(profile)
            db.flush()
            now = int(time.time())
            for days, severity in ((35, 6), (20, 4), (6, 5)):
                db.add_all([
                    Entry(profile=profile.id, kind="consultation", created=now-days*86400,
                          data={"symptoms": "Cough reported during synthetic visit", "urgency": "review", "findings": ["Cough"]}),
                    Entry(profile=profile.id, kind="recovery", created=now-days*86400,
                          data={"severity": severity, "note": "Synthetic check-in"}),
                ])
            db.add_all([
                Entry(profile=profile.id, kind="medication", data={"name": "Metformin", "schedule": "Recorded demo schedule"}),
                Entry(profile=profile.id, kind="diet", created=now-9*86400,
                      data=meal_plan("Penicillin", True)),
                Entry(profile=profile.id, kind="followup", data={"due": now-3600, "status": "pending"}),
            ])
        db.commit()

