from datetime import time, timedelta
from time import time as timestamp
import hashlib
import json
import re
from typing import Literal

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

from .ai_provider import configured, provider_failure, structured
from .assessment import FLAGS
from .cycle import DB, cycle_alert, cycle_context, latest, local_day, records, router, save
from .patients import age_fields
from .store import owns


EXERCISES = {
    "walk": {"name": "Easy walk", "category": "Cardio", "equipment": "none", "muscles": "Legs",
             "instructions": "Walk on level ground at a pace that lets you talk comfortably.", "demo": "https://www.nhs.uk/live-well/exercise/walking-for-health/"},
    "wall": {"name": "Wall push-up", "category": "Strength", "equipment": "none", "muscles": "Chest and arms",
             "instructions": "Place hands on a wall at shoulder height. Bend your elbows slowly, then press back.", "demo": "https://www.nhs.uk/live-well/exercise/strength-exercises/"},
    "curl": {"name": "Biceps curl", "category": "Strength", "equipment": "dumbbells", "muscles": "Upper arms",
             "instructions": "Keep elbows near your sides. Raise a light dumbbell slowly, then lower it with control.", "demo": "https://www.nhs.uk/live-well/exercise/strength-exercises/"},
    "shoulder": {"name": "Seated chest stretch", "category": "Mobility", "equipment": "none", "muscles": "Chest and shoulders",
                 "instructions": "Sit upright on a stable chair. Draw the shoulders back gently without forcing the stretch.", "demo": "https://www.nhs.uk/live-well/exercise/sitting-exercises/"},
    "turn": {"name": "Gentle seated upper-body turn", "category": "Mobility", "equipment": "none", "muscles": "Upper back",
             "instructions": "Sit on a stable chair. Turn your upper body gently to each side within a comfortable range.", "demo": "https://www.nhs.uk/live-well/exercise/sitting-exercises/"},
}


class Slot(BaseModel):
    busy_start: time | None = None
    busy_end: time | None = None
    start: time = time(18)
    minutes: int = Field(default=25, ge=0, le=60)
    rest: bool = False


class Fitness(BaseModel):
    goals: list[str] = Field(min_length=1, max_length=12)
    level: Literal["Beginner", "Intermediate", "Advanced"]
    location: Literal["Home", "Gym", "Outdoors", "Office", "Campus", "Mixed"]
    equipment: list[str] = Field(default_factory=list, max_length=10)
    limitations: str = Field(default="", max_length=500)
    occupation: str = Field(default="", max_length=80)
    commute: int = Field(default=0, ge=0, le=180)
    sleep: time = time(23)
    wake: time = time(7)
    schedule: list[Slot] = Field(min_length=7, max_length=7)
    timezone: str = Field(default="Asia/Karachi", max_length=100)


class Choice(BaseModel):
    exercise: Literal["walk", "wall", "curl", "shoulder", "turn", "rest"]
    reason: str = Field(max_length=140)


class Week(BaseModel):
    days: list[Choice] = Field(min_length=7, max_length=7)


class Readiness(BaseModel):
    energy: int = Field(ge=0, le=10)
    sleep: int = Field(ge=0, le=10)
    pain: int = Field(ge=0, le=10)
    minutes: int = Field(ge=0, le=60)
    sick: bool = False
    emergency: bool = False
    symptoms: str = Field(default="", max_length=500)


class SessionLog(BaseModel):
    date: str
    status: Literal["completed", "missed"]
    minutes: int = Field(ge=0, le=60)
    difficulty: int = Field(ge=0, le=10)
    pain: bool = False
    sets: int = Field(default=0, ge=0, le=20)
    repetitions: int = Field(default=0, ge=0, le=300)
    exercise: str | None = None


def minute(value):
    return value.hour * 60 + value.minute


def windows(start, end):
    return [(start, end)] if start <= end else [(start, 1440), (0, end)]


def available_slot(slot, fitness, weekday=None):
    start = minute(slot.start)
    if slot.rest or slot.minutes < 5:
        return start, 0
    blocked = windows(minute(fitness.sleep), minute(fitness.wake))
    schedules = [(0, slot)] if weekday is None else [
        (offset, fitness.schedule[(weekday+offset) % 7]) for offset in (-1, 0, 1)]
    for offset, scheduled in schedules:
        if scheduled.busy_start is None or scheduled.busy_end is None:
            continue
        a = minute(scheduled.busy_start)
        b = minute(scheduled.busy_end)
        duration = (b-a) % 1440
        lower = offset*1440+a-fitness.commute
        upper = offset*1440+a+duration+fitness.commute
        if duration and lower < 1440 and upper > 0:
            blocked.append((max(0, lower), min(1440, upper)))
    for candidate in sorted({start, *(b for _, b in blocked if b > start)}):
        if any(a <= candidate < b for a, b in blocked):
            continue
        end = min([1440, candidate+slot.minutes, *(a for a, _ in blocked if a > candidate)])
        if end-candidate >= 5:
            return candidate, end-candidate
    return start, 0


def stated_limitations(value):
    # Remove only complete negative statements. Keep affirmative clauses and mixed reports.
    text = str(value or "").replace("\u2019", "'").replace("\u2018", "'")
    category = r"(?:pain|(?:past )?injur(?:y|ies)|(?:exercise )?restrictions?|(?:physical )?limitations?)"
    prefix = r"(?:no\s+|without\s+|(?:no,?\s+)?i\s+(?:do not|don't)\s+have\s+(?:any\s+)?|i\s+have\s+no\s+)"
    absent = rf"(?:none|n/a|{prefix}(?:current\s+)?{category}(?:\s*(?:,|and|or)\s*(?:any\s+)?{category})*)"
    return " ".join(part for part in re.split(r"[.;!\n]+", text) if not re.fullmatch(absent, part.strip(), re.I))


def safety(db, profile, fitness, readiness=None, *, daily=True):
    cycle = cycle_context(db, profile) if daily else {}
    alert = cycle_alert(cycle)
    if alert:
        return "rest", alert
    reduced = False
    if readiness:
        if readiness.emergency or any(re.search(pattern, readiness.symptoms, re.I) for pattern in FLAGS.values()):
            return "rest", "Do not exercise. Seek emergency medical help for these symptoms."
        if re.search(r"chest pain|dizz|faint|shortness of breath", readiness.symptoms, re.I):
            return "rest", "Pause exercise and seek prompt medical assessment for your new symptoms."
        if readiness.sick or readiness.pain >= 5:
            return "rest", "Rest today because you reported illness or pain."
        if min(readiness.energy, readiness.sleep) <= 3 or readiness.pain or readiness.symptoms:
            reduced = True
    recent = latest(db, profile, "consultation")
    if recent and recent.created >= timestamp()-2*86400 and recent.data.get("urgency") in {"emergency", "same_day"}:
        return "rest", "Follow the care instructions from your recent assessment before exercising."
    limits = stated_limitations(fitness.limitations if fitness else "")
    details = profile.details
    risk = " ".join(stated_limitations(details.get(key)) for key in ("confirmed_conditions", "conditions", "clinician_instructions"))
    type_two = r"\btype\s*2\s+diabet(?:es|ic)\b"
    recorded_type_two = bool(re.search(type_two, risk, re.I))
    higher_risk = re.sub(type_two, "", risk, flags=re.I)
    if re.search(r"surger|injur|restriction|pain|asthma|diabet|cardia|heart|hypertension|blood pressure|hypoglyc|uncontrolled|foot ulcer|neuropath|retinopath|ketoacidosis|avoid exercise|no exercise", limits+" "+higher_risk, re.I) or details.get("pregnancy")=="pregnant":
        return "rest", "Review your recorded conditions or restrictions with a clinician before starting this plan."
    if recorded_type_two:
        return "gentle", "Type 2 diabetes is recorded. Use gentle activity only if it fits your care plan, and follow your glucose-monitoring and exercise instructions."
    if reduced:
        return "gentle", "Choose a short, gentle session if comfortable because you reported low readiness."
    if cycle.get("pain", 0) or cycle.get("fatigue", 0) >= 5:
        return "gentle", "Gentle options are available based on your reported symptoms."
    return "normal", "Stay within a comfortable effort and stop if symptoms develop."


def data_for(db, profile):
    fitness = latest(db, profile, "fitness profile")
    return fitness.data if fitness else None


def fingerprint(db, profile, fitness):
    cycle = cycle_context(db, profile)
    consult = latest(db, profile, "consultation")
    bits = [3, fitness, profile.details, cycle, consult.id if consult else None,
            [row.data.get("name") for row in records(db, profile, "medication")],
            [row.data for row in records(db, profile, "exercise log")[:7]],
            (latest(db, profile, "exercise readiness").data if latest(db, profile, "exercise readiness") else None)]
    return hashlib.sha256(json.dumps(bits, sort_keys=True).encode()).hexdigest()


@router.get("/fitness/profile")
def get_fitness(profile_id: int, request: Request, db: DB):
    return data_for(db, owns(db, request, profile_id))


@router.put("/fitness/profile")
def put_fitness(profile_id: int, body: Fitness, request: Request, db: DB):
    profile = owns(db, request, profile_id)
    if body.sleep == body.wake:
        raise HTTPException(422, "Sleep and wake times must differ.")
    if any((slot.busy_start is None) != (slot.busy_end is None) or
           (slot.busy_start is not None and slot.busy_start == slot.busy_end) for slot in body.schedule):
        raise HTTPException(422, "Enter distinct start and end times for work or class, or leave both blank.")
    return save(db, profile, "fitness profile", body.model_dump(mode="json"), latest(db, profile, "fitness profile"))


@router.get("/exercise/current")
def current_plan(profile_id: int, request: Request, db: DB):
    profile = owns(db, request, profile_id)
    data = data_for(db, profile)
    plan = latest(db, profile, "exercise plan")
    today = local_day(data or {})
    return {"fitness": data, "plan": plan.data if plan else None, "provider_available": configured(), "today": today.isoformat(), "catalog": EXERCISES,
            "stale": bool(plan and (plan.data["week_end"] < today.isoformat() or plan.data["signature"] != fingerprint(db, profile, data))),
            "logs": [row.data for row in records(db, profile, "exercise log")]}


def local_choices(fitness, slots, allowed):
    goals = set(fitness.goals)
    category = ("Strength" if goals & {"Strength", "Muscle building", "Healthy weight gain"}
                else "Mobility" if goals & {"Mobility", "Flexibility", "Posture", "Recovery after illness"}
                else "Cardio")
    preferred = sorted(allowed, key=lambda key: EXERCISES[key]["category"] != category)
    choices = []
    for day in slots:
        options = [key for key in preferred if key in day["allowed"]]
        if not day["minutes"] or not options:
            choices.append(Choice(exercise="rest", reason="Rest day or no suitable time in your schedule."))
            continue
        index = sum(item.exercise != "rest" for item in choices)
        primary = [key for key in options if EXERCISES[key]["category"] == category]
        secondary = [key for key in options if key not in primary]
        pool = secondary if secondary and index % 3 == 2 else primary or options
        key = pool[index % len(pool)]
        choices.append(Choice(exercise=key, reason=f"Fits the {day['minutes']}-minute slot and available equipment."))
    return choices


@router.post("/exercise/generate")
def generate(profile_id: int, request: Request, db: DB, refresh: bool = False):
    profile = owns(db, request, profile_id)
    data = data_for(db, profile)
    if not data:
        raise HTTPException(409, "Save your fitness profile and schedule first.")
    fitness = Fitness.model_validate(data)
    today = local_day(data)
    dates = [today+timedelta(days=index) for index in range(7)]
    signature = fingerprint(db, profile, data)
    previous = latest(db, profile, "exercise plan")
    old = previous.data if previous else {}
    if (not refresh and old.get("signature")==signature and old.get("week_start")==today.isoformat()
            and not (configured() and old.get("source", "").startswith("Local plan"))):
        return old
    readiness = latest(db, profile, "exercise readiness")
    today_check = Readiness.model_validate(readiness.data) if readiness and readiness.data["date"]==today.isoformat() else None
    mode, reason = safety(db, profile, fitness, daily=False)
    today_mode, today_reason = safety(db, profile, fitness, today_check)
    allowed = [key for key, exercise in EXERCISES.items() if exercise["equipment"]=="none" or exercise["equipment"] in fitness.equipment]
    if mode=="gentle":
        allowed = [key for key in allowed if EXERCISES[key]["category"]!="Strength"]
    slots = []
    for index, day in enumerate(dates):
        weekday = day.weekday()
        start, free = available_slot(fitness.schedule[weekday], fitness, weekday)
        day_mode = today_mode if index == 0 else mode
        limit = {"rest": 0, "gentle": 10, "normal": 45}[day_mode]
        if fitness.level == "Beginner":
            limit = min(limit, 30)
        if index == 0 and today_check:
            limit = min(limit, today_check.minutes)
        minutes = min(limit, free)
        slots.append({"date": day.isoformat(), "time": f"{start//60:02d}:{start%60:02d}",
                      "minutes": minutes if minutes >= 5 else 0,
                      "allowed": [key for key in allowed if day_mode != "gentle" or EXERCISES[key]["category"] != "Strength"]})
    completed = {row.data["date"] for row in records(db, profile, "exercise log") if row.data["status"]=="completed"}
    retained = {row["date"]: row for row in old.get("days", []) if row["date"] in completed}
    age = age_fields(profile)["age"]
    details = profile.details
    context = {"age": age if age is not None else details.get("reported_age"), "goals": fitness.goals, "level": fitness.level,
               "location": fitness.location, "equipment": [item for item in fitness.equipment if item in {"dumbbells", "resistance bands", "exercise mat", "treadmill", "exercise bicycle", "pull-up bar", "gym equipment"}],
               "days": slots, "catalog": {key: {"name": EXERCISES[key]["name"], "category": EXERCISES[key]["category"]} for key in allowed},
               "physical_limitations_recorded": bool(fitness.limitations.strip()),
               "clinician_instructions_recorded": bool(details.get("clinician_instructions")),
               "cycle": cycle_context(db, profile, provider=True), "intensity": mode}
    if age is not None and age >= 18 and details.get("weight_kg") and details.get("height_cm"):
        context["bmi"] = round(details["weight_kg"]/(details["height_cm"]/100)**2, 1)
    context["recent_completed_minutes"] = [
        row.data["minutes"] for row in records(db, profile, "exercise log")[:7] if row.data["status"]=="completed"]
    choice = None
    has_workouts = any(day["minutes"] for day in slots)
    if has_workouts and configured():
        try:
            choice = structured("For each of the seven supplied dates in order, choose one exercise from that day's allowed IDs or rest. "
                                "Respect zero-minute days, include recovery days, and match fitness goals and experience. "
                                "Keep reasons short and avoid diagnoses or medical claims.", context, Week)
            if choice and (any(item.exercise != "rest" and (item.exercise not in slot["allowed"] or not slot["minutes"])
                               for item, slot in zip(choice.days, slots)) or all(item.exercise=="rest" for item in choice.days)):
                raise ValueError("Invalid exercise selection")
        except Exception as error:
            choice = None
            provider_failure("exercise", error)
    choices = choice.days if choice else local_choices(fitness, slots, allowed)
    days = []
    training = sum(slot["date"] in retained and bool(retained[slot["date"]]["minutes"]) for slot in slots)
    for index, (slot, item) in enumerate(zip(slots, choices)):
        day = slot["date"]
        if day in retained:
            days.append(retained[day])
            continue
        exercise = item.exercise if training < 5 and slot["minutes"] else "rest"
        training += exercise != "rest"
        reason_for_day = (today_reason if index == 0 and today_mode != "normal" else reason if mode != "normal"
                          else "Rest day or no suitable time in your schedule." if exercise == "rest" else item.reason)
        days.append({"date": day, "time": slot["time"], "exercise": exercise,
                     "minutes": slot["minutes"] if exercise != "rest" else 0, "reason": reason_for_day,
                     "alternatives": [key for key in slot["allowed"] if key != exercise] if exercise != "rest" else []})
    source = ("Configured AI with schedule and safety checks" if choice else
              "Local plan using your goals, schedule and safety checks" if has_workouts else "Safety and schedule checks")
    return save(db, profile, "exercise plan", {"week_start": today.isoformat(), "week_end": dates[-1].isoformat(),
                "days": days, "signature": signature, "version": old.get("version", 0)+1,
                "source": source,
                "adjustment_reason": (reason if mode != "normal" else
                                      "No usable workout slots were found. Check your available minutes, rest days, and work and sleep times."
                                      if not has_workouts else "Fitness, schedule and recent health information reviewed.")})


@router.post("/exercise/readiness")
def readiness_check(profile_id: int, body: Readiness, request: Request, db: DB):
    profile = owns(db, request, profile_id)
    data = data_for(db, profile)
    if not data:
        raise HTTPException(409, "Save your fitness profile first.")
    state, reason = safety(db, profile, Fitness.model_validate(data), body)
    day = local_day(data).isoformat()
    return save(db, profile, "exercise readiness", {**body.model_dump(), "date": day, "recommendation": state,
                "reason": reason, "limit": min(body.minutes, 10 if state=="gentle" else 60) if state!="rest" else 0},
                next((row for row in records(db, profile, "exercise readiness") if row.data["date"]==day), None))


class StartWorkout(BaseModel):
    date: str
    exercise: str


@router.post("/exercise/start")
def start_workout(profile_id: int, body: StartWorkout, request: Request, db: DB):
    profile = owns(db, request, profile_id)
    fitness_data = data_for(db, profile)
    today = local_day(fitness_data or {}).isoformat()
    plan = latest(db, profile, "exercise plan")
    day = next((day for day in plan.data["days"] if day["date"] == today and day["minutes"]), None) if plan else None
    check = latest(db, profile, "exercise readiness")
    if body.date != today or not day or not check or check.data["date"] != today:
        raise HTTPException(409, "Complete today's readiness check for a scheduled workout first.")
    mode, reason = safety(db, profile, Fitness.model_validate(fitness_data), Readiness.model_validate(check.data))
    if mode == "rest" or not check.data["limit"]:
        raise HTTPException(409, reason)
    if body.exercise not in [day["exercise"], *day["alternatives"]]:
        raise HTTPException(422, "Choose a planned exercise or one of its listed alternatives.")
    exercise = body.exercise
    if mode == "gentle" and EXERCISES[exercise]["category"] == "Strength":
        exercise = "shoulder"
    minutes = min(check.data["limit"], day["minutes"], 10 if mode=="gentle" else 60)
    return {"exercise": exercise, "minutes": minutes, "reason": reason}


@router.post("/exercise/complete")
def workout_log(profile_id: int, body: SessionLog, request: Request, db: DB):
    profile = owns(db, request, profile_id)
    plan = latest(db, profile, "exercise plan")
    if not plan or not any(day["date"]==body.date and day["minutes"] for day in plan.data["days"]) or body.date>local_day(data_for(db, profile) or {}).isoformat():
        raise HTTPException(422, "Choose a scheduled session today or earlier.")
    row = next((item for item in records(db, profile, "exercise log") if item.data["date"]==body.date), None)
    if row and row.data["status"]=="completed":
        return row.data
    if body.exercise and body.exercise not in EXERCISES:
        raise HTTPException(422, "Unsupported exercise.")
    return save(db, profile, "exercise log", body.model_dump(), row)
