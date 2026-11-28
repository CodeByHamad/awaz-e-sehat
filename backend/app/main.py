from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import date
import hashlib
import json
import io
import os
import secrets
import time
from pathlib import Path
from typing import Annotated, Literal

import qrcode
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, BeforeValidator, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import fitness
from .account_auth import app_origin, router as account_router
from .documents import router as document_router
from .deployment import production, railway_origin, secure_cookies
from .cycle import cycle_context, cycle_alert, local_day, latest as latest_wellness, router as wellness_router
from .assessment import FLAGS, assess
from .ai_provider import configured
from .care import doctors, medication_check, pdf_report
from .nutrition import eligible_meals, nutrition_context, plan_meals, shopping_for
from .specialties import CONSULTATION_ONLY, SPECIALTIES, directory_options
from .consultations import router as consultation_router
from .voice import gemini_available, model_path as voice_model_path, router as voice_router
from .patients import age_fields, validate_birth_date
from .store import Base, Entry, Login, Profile, Share, User, add, current, engine, entries
from .store import hash_token, owns, passwords, require_user, seed, session, sign_in, view


def allowed_origins():
    default = railway_origin() or "http://localhost:5173,http://127.0.0.1:5173,http://127.0.0.1:8000"
    return {value.strip() for value in os.getenv("ALLOWED_ORIGINS", default).split(",") if value.strip()}


def validate_production():
    if not production():
        return
    origin = app_origin()
    if not origin.startswith("https://") or origin not in allowed_origins():
        raise RuntimeError("Production requires an HTTPS PUBLIC_APP_URL included in ALLOWED_ORIGINS.")
    if not secure_cookies():
        raise RuntimeError("Production requires COOKIE_SECURE=true.")
    if not (Path(__file__).resolve().parents[2] / "frontend/dist/index.html").is_file():
        raise RuntimeError("Build the frontend before starting production.")


@asynccontextmanager
async def lifespan(_):
    validate_production()
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        seed(db)
    yield


app = FastAPI(title="SehatPulse AI API", version="1.0", lifespan=lifespan,
              openapi_url=None if production() else "/openapi.json")
api = APIRouter(prefix="/api/v1")
DB = Annotated[Session, Depends(session)]
attempts = defaultdict(deque)


@app.middleware("http")
async def access_controls(request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        allowed = allowed_origins()
        apple_callback = (request.url.path == "/api/v1/auth/social/apple/callback"
                          and origin == "https://appleid.apple.com")
        if origin and origin not in allowed and not apple_callback:
            return Response("Origin denied", status_code=403)
    response = await call_next(request)
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready(db: DB):
    db.execute(select(1))
    return {"status": "ready"}


BirthDate = Annotated[date | None, BeforeValidator(validate_birth_date)]


class AllergyProfileFields(BaseModel):
    gender: Literal["male", "female", "other", "undisclosed"] | None = None
    has_allergies: bool | None = None
    allergies: str = Field(default="", max_length=1000)
    food_allergies: str = Field(default="", max_length=1000)


def profile_details(previous, changes):
    details = {**previous, **changes}
    if changes.get("has_allergies") is False:
        details.update(allergies="", food_allergies="")
    elif any(key in changes for key in ("allergies", "food_allergies", "has_allergies")):
        reported = bool(details.get("allergies", "").strip() or details.get("food_allergies", "").strip())
        if changes.get("has_allergies") is True and not reported:
            raise HTTPException(422, "Enter allergy details when you select Yes.")
        if reported:
            details["has_allergies"] = True
        elif details.get("has_allergies") is True:
            details["has_allergies"] = None
    if details.get("gender") != "female":
        details.update(has_periods=None, breastfeeding=None)
    if details.get("marital_status") != "married":
        details["breastfeeding"] = None
    if details.get("has_periods") is not True:
        details["expected_period_date"] = None
    return details


class Credentials(AllergyProfileFields):
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=10, max_length=128)
    name: str = Field(default="", max_length=100)
    date_of_birth: BirthDate = None
    age: int | None = Field(default=None, ge=0, le=120)


def user_view(user):
    return dict(id=user.id, name=user.name, role=user.role, synthetic=user.synthetic)


@api.post("/auth/{action}")
def authenticate(action: Literal["register", "login", "refresh", "logout"],
                 request: Request, response: Response, db: DB, body: Credentials | None = None):
    raw = request.cookies.get("sehat_session")
    if action in {"refresh", "logout"}:
        user = require_user(db, request) if action == "refresh" else None
        login = db.get(Login, hash_token(raw)) if raw else None
        if login:
            db.delete(login)
            db.commit()
        response.delete_cookie("sehat_session", path="/api")
        if user:
            sign_in(db, user, response)
            return user_view(user)
        return {"ok": True}
    if not body:
        raise HTTPException(422, "Credentials required.")
    key = request.client.host if request.client else "local"
    queue = attempts[key]
    now = time.monotonic()
    while queue and queue[0] < now - 60:
        queue.popleft()
    if len(queue) >= 12:
        raise HTTPException(429, "Too many attempts. Wait one minute.")
    queue.append(now)
    email = body.email.lower()
    if action == "register":
        if not body.name.strip() or email.endswith("@demo.sehatpulse.test"):
            raise HTTPException(422, "Enter a name and a non-demo email address.")
        if body.date_of_birth is None and body.age is None:
            raise HTTPException(422, "Select your age to create an account.")
        details = profile_details(
            {"relationship": "Self", "date_of_birth": body.date_of_birth.isoformat() if body.date_of_birth else None, "reported_age": body.age},
            body.model_dump(include={"gender", "has_allergies", "allergies", "food_allergies"}, exclude_unset=True),
        )
        user = User(name=body.name.strip(), email=email, password=passwords.hash(body.password))
        db.add(user)
        try:
            db.flush()
            db.add(Profile(owner=user.id, name=user.name, details=details))
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "Email already registered.")
    else:
        user = db.scalar(select(User).where(User.email == email))
        try:
            if (not user or (user.synthetic and not config()["demo"])
                    or not passwords.verify(user.password, body.password)):
                raise VerificationError()
        except VerificationError:
            raise HTTPException(401, "Invalid credentials.")
    sign_in(db, user, response)
    return user_view(user)


@api.get("/auth/me")
def me(request: Request, db: DB):
    user = current(db, request)
    return user_view(user) if user else None


@api.get("/config")
def config():
    return {"demo": os.getenv("DEMO_MODE", "false").lower() == "true",
            "ocr": bool(os.getenv("TESSERACT_COMMAND")),
            "ai": configured(), "google_places": bool(os.getenv("GOOGLE_PLACES_API_KEY")),
            "voice": "local" if voice_model_path() else "gemini" if gemini_available() else "unconfigured",
            "grounded_search": (os.getenv("SEARCH_PROVIDER", "").lower() == "gemini"
                                and bool(os.getenv("GEMINI_API_KEY") and os.getenv("GEMINI_MODEL")))}


class ProfileData(AllergyProfileFields):
    name: str = Field(min_length=1, max_length=100)
    relationship: str = Field(default="Self", max_length=80)
    city: str = Field(default="", max_length=100)
    conditions: str = Field(default="", max_length=1000)
    diet: str = Field(default="", max_length=250)
    language: Literal["en", "ur"] = "en"
    date_of_birth: BirthDate = None
    marital_status: Literal["single", "married", "divorced", "separated", "widowed", "undisclosed"] | None = None
    breastfeeding: bool | None = None
    has_periods: bool | None = None
    expected_period_date: date | None = None
    height_cm: float | None = Field(default=None, gt=0, le=300)
    weight_kg: float | None = Field(default=None, gt=0, le=600)
    confirmed_conditions: str = Field(default="", max_length=1000)
    family_history: str = Field(default="", max_length=1000)
    pregnancy: Literal["unknown", "not_applicable", "pregnant", "not_pregnant"] = "unknown"
    dietary_budget: str = Field(default="", max_length=100)
    clinician_instructions: str = Field(default="", max_length=1500)

def profile_view(profile):
    details = profile.details
    reported = bool(details.get("allergies", "").strip() or details.get("food_allergies", "").strip())
    return {**details, **age_fields(profile), "id": profile.id, "name": profile.name,
            "has_allergies": True if reported else details.get("has_allergies")}


@api.get("/profiles")
def profiles(request: Request, db: DB):
    user = require_user(db, request)
    return [profile_view(p) for p in db.scalars(select(Profile).where(Profile.owner == user.id).order_by(Profile.id))]


@api.post("/profiles")
def create_profile(body: ProfileData, request: Request, db: DB):
    user = require_user(db, request)
    details = profile_details({}, body.model_dump(mode="json", exclude={"name"}))
    p = Profile(owner=user.id, name=body.name, details=details)
    db.add(p)
    db.commit()
    return profile_view(p)


@api.get("/profiles/{pid}")
def get_profile(pid: int, request: Request, db: DB):
    return profile_view(owns(db, request, pid))


@api.patch("/profiles/{pid}")
def update_profile(pid: int, body: ProfileData, request: Request, db: DB):
    p = owns(db, request, pid)
    p.name = body.name
    p.details = profile_details(p.details, body.model_dump(mode="json", exclude={"name"}, exclude_unset=True))
    db.commit()
    return profile_view(p)


@api.delete("/profiles/{pid}")
def delete_profile(pid: int, request: Request, db: DB):
    db.delete(owns(db, request, pid))
    db.commit()
    return {"ok": True}


class Consultation(BaseModel):
    profile_id: int | None = None
    symptoms: str = Field(min_length=3, max_length=2400)
    flags: list[str] = Field(default_factory=list, max_length=4)
    regions: list[str] = Field(default_factory=list, max_length=12)
    answers: str = Field(default="", max_length=1000)
    language: Literal["en", "ur"] = "en"
    consent: bool = False
    save: bool = False


@api.post("/consultations")
def consultation(body: Consultation, request: Request, db: DB):
    profile = owns(db, request, body.profile_id) if body.profile_id is not None else None
    prior = [e.data for e in entries(db, profile.id, "consultation") if e.created >= time.time()-42*86400] if profile else []
    outcome = assess(f"{body.symptoms}. {body.answers}", [f for f in body.flags if f in FLAGS],
                     prior, consent=body.consent, language=body.language)
    if profile and body.consent and not outcome["emergency_flags"]:
        add(db, profile.id, "consent", {"purpose": "external AI intake", "version": 1})
    if profile and body.save:
        return add(db, profile.id, "consultation", {
            **outcome, "symptoms": body.symptoms, "answers": body.answers, "regions": body.regions,
            "age_at_consultation": age_fields(profile)["age"],
        })
    return {"kind": "consultation", "data": outcome}


@api.get("/history")
def history(profile_id: int, request: Request, db: DB):
    owns(db, request, profile_id)
    return [view(e) for e in entries(db, profile_id) if not e.kind.startswith("cycle ")
            and (e.kind != "document" or e.data.get("kind") == "prescription")]


@api.get("/profiles/{pid}/consultation-summary")
def consultation_summary(pid: int, request: Request, db: DB):
    profile = owns(db, request, pid)
    recent = list(db.scalars(select(Entry).where(Entry.profile == pid, Entry.kind == "consultation")
                            .order_by(Entry.created.desc(), Entry.id.desc()).limit(10)))
    return {"current_age": age_fields(profile)["age"],
            "recent_findings": sorted({symptom for entry in recent for symptom in entry.data.get("findings", [])}),
            "encounters": [{"id": item.id, "created": item.created, "urgency": item.data.get("urgency"),
                            "findings": item.data.get("findings", [])} for item in recent]}


class Medication(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    schedule: str = Field(default="", max_length=300)


class MedicationExperience(BaseModel):
    symptoms: str = Field(min_length=2, max_length=1000)
    name: str = Field(min_length=1, max_length=150)
    relief: Literal["some", "full"]


@api.post("/medications/experience")
def save_medication_experience(profile_id: int, body: MedicationExperience, request: Request, db: DB):
    owns(db, request, profile_id)
    symptoms, name = body.symptoms.strip(), body.name.strip()
    if len(symptoms) < 2 or not name:
        raise HTTPException(422, "Enter the symptoms you had and the medicine you took.")
    return add(db, profile_id, "medication experience", {"symptoms": symptoms, "name": name, "relief": body.relief})


@api.post("/medications/check-safety")
def check_medication(profile_id: int, body: Medication, request: Request, db: DB):
    profile = owns(db, request, profile_id)
    names = [e.data["name"] for e in entries(db, profile_id, "medication")]
    return medication_check(body.name, profile.details.get("allergies", ""), names)


@api.post("/medications")
def save_medication(profile_id: int, body: Medication, request: Request, db: DB):
    owns(db, request, profile_id)
    return add(db, profile_id, "medication", body.model_dump())


def owned_entry(db, request, profile_id, entry_id, kind):
    owns(db, request, profile_id)
    entry = db.get(Entry, entry_id)
    if not entry or entry.profile != profile_id or entry.kind != kind:
        raise HTTPException(404, "Record not found.")
    return entry


@api.patch("/medications/{mid}")
def edit_medication(profile_id: int, mid: int, body: Medication, request: Request, db: DB):
    medicine = owned_entry(db, request, profile_id, mid, "medication")
    medicine.data = body.model_dump()
    db.commit()
    return view(medicine)


@api.post("/medications/{mid}/log")
def log_medication(profile_id: int, mid: int, status: Literal["taken", "skipped"],
                   request: Request, db: DB):
    medicine = owned_entry(db, request, profile_id, mid, "medication")
    return add(db, profile_id, "medication log", {"name": medicine.data["name"], "status": status})


@api.post("/diet/generate")
def diet(profile_id: int, request: Request, db: DB, vegetarian: bool | None = None, ai: bool = False, adapt: bool = False):
    profile = owns(db, request, profile_id)
    if vegetarian is None:
        preference = profile.details.get("diet", "").strip().lower()
        vegetarian = preference.startswith(("vegetarian", "vegan"))
    recent = next(iter(entries(db, profile_id, "consultation")), None)
    context = {key: profile.details.get(key) for key in (
        "confirmed_conditions", "height_cm", "weight_kg", "dietary_budget", "clinician_instructions", "food_allergies")}
    context.update(age=age_fields(profile)["age"],
                   recent_symptoms=recent.data.get("findings", []) if recent else [],
                   medications=[e.data["name"] for e in entries(db, profile_id, "medication") if e.data.get("name")])
    cycle = cycle_context(db, profile)
    alert = cycle_alert(cycle)
    if alert:
        raise HTTPException(409, alert)
    context["local_cycle_preferences"] = cycle
    context["cycle_preferences"] = cycle_context(db, profile, provider=True)
    exercise = next(iter(entries(db, profile_id, "exercise plan")), None)
    if exercise:
        context["planned_activity_minutes"] = sum(day["minutes"] for day in exercise.data["days"])
    previous = [entry for entry in entries(db, profile_id, "diet") if entry.data.get("days")][:3]
    prefs = latest_wellness(db, profile, "cycle settings")
    today = local_day(prefs.data if prefs else {})
    previous_plan = previous[0] if previous else None
    if adapt and not previous_plan:
        raise HTTPException(409, "Save a meal plan before adapting it.")
    signature = hashlib.sha256(json.dumps(
        [cycle, context.get("planned_activity_minutes"), profile.details.get("confirmed_conditions"),
         profile.details.get("food_allergies"), recent.id if recent else None], sort_keys=True).encode()).hexdigest()
    start = today
    if adapt:
        data = previous_plan.data
        start = date.fromisoformat(data["start_date"]) if data.get("start_date") else today
        if data.get("wellness_signature") == signature:
            return view(previous_plan)
        if not 0 <= (today-start).days < 7:
            raise HTTPException(409, "This meal plan has ended. Generate a new weekly plan.")
        vegetarian = bool(data.get("vegetarian"))
    proposed = plan_meals(profile.details, vegetarian, [entry.data for entry in previous], context, use_ai=ai)
    metadata = {"start_date": start.isoformat(), "wellness_signature": signature}
    if adapt:
        if not proposed["days"]:
            raise HTTPException(409, proposed["notes"][0] if proposed["notes"] else "The existing plan needs review.")
        lineage = {*previous_plan.data.get("wellness_lineage", []), previous_plan.id}
        logged = {(entry.data["day"], entry.data["meal"]) for entry in entries(db, profile_id, "meal log")
                  if entry.data.get("plan_id") in lineage}
        for original, update in zip(previous_plan.data["days"], proposed["days"]):
            for slot in ("breakfast", "lunch", "dinner"):
                if original["day"] <= (today-start).days or (original["day"], slot) in logged:
                    update[slot] = original[slot]
        if proposed["days"] == previous_plan.data["days"]:
            previous_plan.data = {**previous_plan.data, **metadata}
            db.commit()
            return view(previous_plan)
        proposed["shopping"] = shopping_for(proposed["days"])
        proposed["notes"].append("Upcoming unlogged meals were reviewed using your current wellness information.")
        metadata["wellness_lineage"] = sorted(lineage)
    return add(db, profile_id, "diet", {
        **proposed, **metadata,
        "vegetarian": vegetarian, "health_context": {key: value for key, value in context.items() if key not in {"cycle_preferences", "local_cycle_preferences"}},
        "previous_plan_id": previous_plan.id if previous_plan else None,
    })


Meal = Literal["breakfast", "lunch", "dinner"]


@api.post("/diet/{plan_id}/swap-meal")
def swap_meal(profile_id: int, plan_id: int, day: Annotated[int, Query(ge=1, le=7)], meal: Meal,
              request: Request, db: DB):
    plan = owned_entry(db, request, profile_id, plan_id, "diet")
    profile = db.get(Profile, profile_id)
    if not plan.data["days"]:
        raise HTTPException(409, "Generate a meal plan first.")
    vegetarian = bool(plan.data.get("vegetarian"))
    context = plan.data.get("health_context", {})
    catalog = eligible_meals(profile.details, vegetarian)
    if nutrition_context(profile.details, context)["clinical_diet_review"] or not catalog:
        raise HTTPException(409, "No alternative matches the current profile.")
    updated = [dict(row) for row in plan.data["days"]]
    current_meal = updated[day-1][meal]
    allowed = {entry.name for entry in catalog}
    if any(row[field] not in allowed for row in updated for field in ("breakfast", "lunch", "dinner")):
        raise HTTPException(409, "Generate a new plan to apply your current restrictions.")
    choices = [entry for entry in catalog if entry.slot == meal and entry.name != current_meal]
    if not vegetarian and any(entry.name == current_meal and entry.contains_meat for entry in catalog):
        choices = [entry for entry in choices if entry.contains_meat] or choices
    alternatives = [entry.name for entry in choices]
    if not alternatives:
        raise HTTPException(409, "No alternative matches the current profile.")
    used = {row[meal] for row in updated}
    updated[day-1][meal] = next((candidate for candidate in alternatives if candidate not in used), alternatives[0])
    plan.data = {**plan.data, "days": updated, "shopping": shopping_for(updated)}
    db.commit()
    return view(plan)


@api.post("/diet/{plan_id}/log-meal")
def log_meal(profile_id: int, plan_id: int, day: Annotated[int, Query(ge=1, le=7)], meal: Meal,
             request: Request, db: DB):
    plan = owned_entry(db, request, profile_id, plan_id, "diet")
    if not plan.data["days"]:
        raise HTTPException(409, "Generate a meal plan first.")
    return add(db, profile_id, "meal log", {
        "plan_id": plan_id, "day": day, "meal": meal, "name": plan.data["days"][day-1][meal],
    })


@api.get("/doctors/specialties")
def doctor_specialties():
    return directory_options()


@api.get("/doctors/search")
def find_doctors(city: Annotated[str, Query(min_length=2, max_length=100)] | None = None,
                 specialty: Annotated[str, Query(max_length=40)] = "Primary care",
                 lat: Annotated[float, Query(ge=-90, le=90)] | None = None,
                 lon: Annotated[float, Query(ge=-180, le=180)] | None = None):
    if (lat is None) != (lon is None) or (not city and lat is None):
        raise HTTPException(422, "Provide a city or both coordinates.")
    if specialty not in SPECIALTIES or specialty in CONSULTATION_ONLY:
        raise HTTPException(422, "Choose a specialty from the directory.")
    return doctors(city, specialty, (lat, lon) if lat is not None else None)


class Recovery(BaseModel):
    severity: int = Field(ge=0, le=10)
    note: str = Field(default="", max_length=1000)


@api.post("/recovery/check-in")
def recovery(profile_id: int, body: Recovery, request: Request, db: DB):
    owns(db, request, profile_id)
    outcome = assess(body.note, [], [])
    return add(db, profile_id, "recovery", {**body.model_dump(), **(
        {"urgency": "emergency", "next_step": outcome["next_step"]} if outcome["emergency_flags"] else {})})


@api.post("/followups")
def schedule(profile_id: int, request: Request, db: DB, days: Annotated[int, Query(ge=1, le=30)] = 3):
    owns(db, request, profile_id)
    return add(db, profile_id, "followup", {"status": "pending", "due": int(time.time())+days*86400})


@api.patch("/followups/{fid}")
def complete_followup(profile_id: int, fid: int, request: Request, db: DB):
    owns(db, request, profile_id)
    entry = db.get(Entry, fid)
    if not entry or entry.profile != profile_id or entry.kind != "followup":
        raise HTTPException(404, "Follow-up not found.")
    entry.data = {**entry.data, "status": "complete"}
    db.commit()
    return view(entry)


@api.post("/referrals")
def referral(profile_id: int, request: Request, db: DB):
    profile = owns(db, request, profile_id)
    user = require_user(db, request)
    if not user.synthetic:
        raise HTTPException(403, "Clinician review is available for synthetic demo records.")
    last = next(iter(entries(db, profile_id, "consultation")), None)
    if not last or last.data.get("urgency") == "emergency":
        raise HTTPException(400, "Save a non-emergency consultation first.")
    return add(db, profile.id, "referral", {"note": last.data["symptoms"], "status": "pending"})


def demo_doctor(db, request):
    user = require_user(db, request)
    if user.role != "doctor" or not user.synthetic:
        raise HTTPException(403, "Clinician access required.")
    return user


@api.get("/doctor/review-queue")
def queue(request: Request, db: DB):
    demo_doctor(db, request)
    query = select(Entry).join(Profile, Entry.profile == Profile.id).join(User, Profile.owner == User.id)
    return [view(e) for e in db.scalars(query.where(User.synthetic.is_(True), Entry.kind == "referral"))
            if e.data.get("status") == "pending"]


class Review(BaseModel):
    note: str = Field(min_length=1, max_length=1500)
    synthetic_prescription: str = Field(default="", max_length=500)


@api.post("/doctor/reviews/{rid}")
def review(rid: int, body: Review, request: Request, db: DB):
    clinician = demo_doctor(db, request)
    entry = db.get(Entry, rid)
    if not entry or entry.kind != "referral" or entry.data.get("status") != "pending":
        raise HTTPException(404, "Pending referral not found.")
    profile = db.get(Profile, entry.profile)
    if not db.get(User, profile.owner).synthetic:
        raise HTTPException(403, "Only synthetic records may be reviewed.")
    entry.data = {**entry.data, "status": "reviewed"}
    return add(db, profile.id, "clinical review", {**body.model_dump(), "clinician": clinician.name, "synthetic": True})


@api.get("/reports/{pid}/pdf")
def report(pid: int, request: Request, db: DB):
    profile = owns(db, request, pid)
    user = require_user(db, request)
    return Response(pdf_report(profile.name, [view(e) for e in entries(db, pid) if e.kind != "document" and not e.kind.startswith("cycle ")], user.synthetic),
                    media_type="application/pdf", headers={"Content-Disposition": 'attachment; filename="sehatpulse-summary.pdf"'})


@api.post("/sharing/create")
def create_share(profile_id: int, request: Request, db: DB):
    profile = owns(db, request, profile_id)
    token = secrets.token_urlsafe(32)
    sid = hash_token(token)
    summary = {key: profile.details.get(key, "") for key in ("conditions", "allergies")}
    summary["name"] = profile.name
    summary["synthetic"] = require_user(db, request).synthetic
    db.add(Share(id=sid, profile=profile_id, expires=int(time.time())+3600, summary=summary))
    db.commit()
    return {"id": sid, "token": token}


def get_share(db, token):
    share = db.get(Share, hash_token(token))
    if not share or share.expires <= time.time():
        raise HTTPException(404, "Share expired or unavailable.")
    return share


@api.get("/sharing/public/{token}")
def public_share(token: str, db: DB):
    return get_share(db, token).summary


@api.get("/sharing")
def active_shares(profile_id: int, request: Request, db: DB):
    owns(db, request, profile_id)
    return [{"id": share.id, "expires": share.expires}
            for share in db.scalars(select(Share).where(
                Share.profile == profile_id, Share.expires > time.time()).order_by(Share.expires.desc()))]


@api.get("/sharing/qr/{token}")
def share_qr(token: str, request: Request, db: DB):
    get_share(db, token)
    base = (app_origin() or str(request.base_url)).rstrip("/")
    output = io.BytesIO()
    qrcode.make(f"{base}/#share={token}").save(output, format="PNG")
    return Response(output.getvalue(), media_type="image/png")


@api.delete("/sharing/{sid}")
def revoke(sid: str, request: Request, db: DB):
    share = db.get(Share, sid)
    if not share:
        raise HTTPException(404, "Share not found.")
    owns(db, request, share.profile)
    db.delete(share)
    db.commit()
    return {"ok": True}


@api.get("/privacy/export")
def export(request: Request, db: DB):
    user = require_user(db, request)
    return {"user": user_view(user), "profiles": [
        {**p, "entries": [view(e) for e in entries(db, p["id"])]} for p in profiles(request, db)
    ]}


@api.get("/privacy/consents")
def consents(profile_id: int, request: Request, db: DB):
    owns(db, request, profile_id)
    return [view(e) for e in entries(db, profile_id, "consent")]


@api.delete("/privacy/account")
def delete_account(request: Request, response: Response, db: DB):
    user = require_user(db, request)
    if user.synthetic:
        raise HTTPException(403, "Shared demo accounts cannot be deleted.")
    db.delete(user)
    db.commit()
    response.delete_cookie("sehat_session", path="/api")
    return {"ok": True}


api.include_router(consultation_router)
api.include_router(voice_router)
api.include_router(wellness_router)
api.include_router(document_router)
api.include_router(account_router)
app.include_router(api)
frontend = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if frontend.is_dir():
    app.mount("/", StaticFiles(directory=frontend, html=True))

