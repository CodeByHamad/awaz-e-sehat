from datetime import date, timedelta
from statistics import median
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .ai_provider import configured, provider_failure, structured
from .patients import PKT
from .store import Entry, entries, owns, session

router = APIRouter()
DB = Annotated[Session, Depends(session)]


def records(db, profile, kind):
    return entries(db, profile.id, kind)


def latest(db, profile, kind):
    return next(iter(records(db, profile, kind)), None)


def save(db, profile, kind, data, row=None):
    if row is None:
        row = Entry(profile=profile.id, kind=kind, data=data)
        db.add(row)
    else:
        row.data = data
    db.commit()
    return row.data


class CycleSettings(BaseModel):
    enabled: bool = False
    reminders: bool = True
    discreet: bool = False
    share_with_ai: bool = False
    usual_length: int | None = Field(default=None, ge=15, le=90)
    bleeding_days: int | None = Field(default=None, ge=1, le=21)
    irregular: bool = False
    timezone: str = Field(default="Asia/Karachi", max_length=100)


class CycleSymptoms(BaseModel):
    pain: int = Field(ge=0, le=10)
    bleeding: Literal["none", "light", "moderate", "heavy", "unusually heavy"]
    fatigue: int = Field(ge=0, le=10)
    dizziness: bool = False
    symptoms: list[Literal["cramps", "headache", "back pain", "bloating", "nausea", "mood changes", "sleep disturbance"]] = Field(default_factory=list, max_length=7)
    notes: str = Field(default="", max_length=500)


class Period(BaseModel):
    start: date
    end: date | None = None
    summary: CycleSymptoms | None = None


class Journal(CycleSymptoms):
    date: date


def local_day(settings):
    try:
        zone = ZoneInfo(settings.get("timezone", "Asia/Karachi"))
    except (ZoneInfoNotFoundError, ValueError):
        zone = PKT
    return datetime.now(zone).date()


def prediction(periods, settings):
    if not periods:
        return None
    starts = sorted(date.fromisoformat(item["start"]) for item in periods)
    lengths = [(b-a).days for a, b in zip(starts, starts[1:]) if 15 <= (b-a).days <= 90][-6:]
    usual = settings.get("usual_length")
    length = round(median(lengths)) if lengths else usual or 28
    assumed_length = not lengths and usual is None
    durations = [(date.fromisoformat(item["end"])-date.fromisoformat(item["start"])).days+1
                 for item in sorted(periods, key=lambda row: row["start"]) if item.get("end")][-6:]
    assumed_duration = not durations and settings.get("bleeding_days") is None
    duration = durations[-1] if durations else settings.get("bleeding_days") or 5
    start = starts[-1]+timedelta(days=length)
    spread = max(lengths)-min(lengths) if len(lengths) >= 2 else 0
    margin = max(4 if settings.get("irregular") or assumed_length else 2, spread)
    return {"start": start.isoformat(), "end": (start+timedelta(days=duration-1)).isoformat() if duration else None,
            "earliest": (start-timedelta(days=margin)).isoformat(), "latest": (start+timedelta(days=margin)).isoformat(),
            "length": length, "bleeding_days": duration, "provisional": len(lengths) < 2, "assumed_length": assumed_length, "assumed_duration": assumed_duration}


def apply_expected_range(forecast, settings, periods):
    custom = settings.get("expected_range")
    if not forecast or not custom or custom["previous_start"] != periods[0]["start"]:
        return forecast
    return {**forecast, "start": custom["start"], "end": custom["end"],
            "earliest": custom["start"], "latest": custom["start"],
            "assumed_duration": False, "custom_range": True}


def projected_periods(forecast):
    if not forecast:
        return []
    first = date.fromisoformat(forecast["start"])
    return [
        {"start": (start := first+timedelta(days=index*forecast["length"])).isoformat(),
         "end": forecast["end"] if index == 0 else (start+timedelta(days=forecast["bleeding_days"]-1)).isoformat(),
         "reminder_start": (start-timedelta(days=2)).isoformat()}
        for index in range(12)
    ]


def reminder_for(estimate, settings, day):
    if not estimate or not settings["enabled"] or not settings["reminders"]:
        return None
    start = date.fromisoformat(estimate["start"])
    delta = (day-start).days
    if not -2 <= delta <= 4 or settings.get("dismissed") == estimate["start"]:
        return None
    stage = {-2: "two-days", -1: "tomorrow", 0: "today"}.get(delta, "late")
    return {"id": estimate["start"], "stage": stage, "discreet": settings["discreet"], "provisional": estimate.get("provisional", True)}


def cycle_review(periods, forecast, day):
    if not periods:
        return None
    latest_period = periods[0]
    if latest_period.get("review_due") and not latest_period.get("summary"):
        due = latest_period.get("end") or latest_period["review_due"]
        return {"due": due, "period_id": latest_period["id"]} if day.isoformat() >= due else None
    if not forecast:
        return None
    end = date.fromisoformat(forecast["end"] or forecast["start"])
    due = end+timedelta(days=1)
    if forecast["assumed_duration"]:
        due = max(due, date.fromisoformat(forecast["start"])+timedelta(days=7))
    return {"due": due.isoformat(), "period_id": None} if day >= due else None


def period_on_day(periods, day, duration):
    for period in periods:
        start = date.fromisoformat(period["start"])
        end = date.fromisoformat(period["end"]) if period.get("end") else start+timedelta(days=duration-1)
        if start <= day <= end:
            return period
    return None


def cycle_state(db, profile, day=None):
    row = latest(db, profile, "cycle settings")
    settings = {**CycleSettings().model_dump(), **(row.data if row else {})}
    day = day or local_day(settings)
    periods = sorted(({"id": row.id, **row.data} for row in records(db, profile, "cycle period")),
                     key=lambda item: item["start"], reverse=True)
    forecast = apply_expected_range(prediction(periods, settings), settings, periods) if settings["enabled"] else None
    active = periods[0] if settings["enabled"] and periods and not periods[0].get("end") else None
    # A profile's expected date is a user-entered estimate, never a confirmed start.
    profile_expected = profile.details.get("expected_period_date")
    manual_estimate = {"start": profile_expected, "provisional": True} if profile_expected else None
    reminder = reminder_for(forecast or manual_estimate, settings, day)
    projections = projected_periods(forecast)
    if not forecast and manual_estimate and settings["enabled"]:
        start = date.fromisoformat(profile_expected)
        duration = settings["bleeding_days"] or 5
        projections = [{"start": profile_expected, "end": (start+timedelta(days=duration-1)).isoformat(),
                        "reminder_start": (start-timedelta(days=2)).isoformat()}]
    journal = [{"id": row.id, **row.data} for row in records(db, profile, "cycle journal")]
    review = cycle_review(periods, forecast, day) if settings["enabled"] else None
    current_period = period_on_day(periods, day, forecast["bleeding_days"] if forecast else 5)
    if settings["enabled"] and settings["reminders"] and current_period and settings.get("dismissed") != current_period["start"]:
        reminder = {"id": current_period["start"], "stage": "confirmed", "discreet": settings["discreet"],
                    "provisional": False, "can_end": not current_period.get("end")}
    if not reminder and review and settings["reminders"]:
        reminder = {"id": review["due"], "stage": "review", "discreet": settings["discreet"], "provisional": False}
    return {"settings": settings, "today": day.isoformat(), "periods": periods, "prediction": forecast, "projections": projections,
            "active": active, "current_period": current_period if settings["enabled"] else None, "reminder": reminder, "journal": journal, "review": review,
            "profile_expected_date": profile.details.get("expected_period_date")}


def cycle_context(db, profile, *, provider=False):
    state = cycle_state(db, profile)
    if not state["settings"]["enabled"] or (provider and not state["settings"]["share_with_ai"]):
        return {}
    journal = next((row for row in state["journal"] if row["date"] == state["today"]), {})
    return {"active": bool(state["current_period"]), "approaching": bool(state["reminder"] and state["reminder"]["stage"] in {"two-days", "tomorrow", "today"}),
            **{key: journal[key] for key in ("pain", "bleeding", "fatigue", "dizziness", "symptoms") if key in journal}}


def cycle_alert(context):
    if context.get("bleeding") in {"heavy", "unusually heavy"} and context.get("dizziness"):
        return "Pause exercise and seek urgent medical evaluation now for heavy bleeding with dizziness."
    if context.get("bleeding") == "unusually heavy" or context.get("pain", 0) >= 8 or context.get("dizziness"):
        return "Pause exercise and seek prompt medical assessment for the symptoms you reported."
    return None


CARE_TIPS = {
    "heat": ("For cramps, try a warm bath or a heat pad wrapped in a towel.", "https://www.nhs.uk/symptoms/period-pain/"),
    "movement": ("If you feel well and can exercise comfortably, try a gentle walk.", "https://www.nhs.uk/symptoms/period-pain/"),
    "review": ("If heavy bleeding or severe pain recurs or affects daily life, discuss it with a clinician.", "https://www.nhs.uk/conditions/heavy-periods/"),
    "prep": ("Keep period supplies available around the estimated dates and record what you actually experience.", None),
}


class TipOrder(BaseModel):
    first: Literal["heat", "movement", "review", "prep"]


@router.get("/cycle/guidance")
def guidance(profile_id: int, request: Request, db: DB):
    profile = owns(db, request, profile_id)
    state = cycle_state(db, profile)
    if not state["settings"]["enabled"]:
        return {"tips": [], "source": "Cycle tracking paused"}
    recent = state["periods"][0] if state["periods"] else {}
    summary = recent.get("summary") or next(
        (row for row in sorted(state["journal"], key=lambda row: row["date"], reverse=True)
         if recent and recent["start"] <= row["date"] <= (recent["end"] or state["today"])), {})
    restrictions = bool(profile.details.get("clinician_instructions") or profile.details.get("confirmed_conditions"))
    heavy = summary.get("bleeding") in {"heavy", "unusually heavy"}
    severe = summary.get("pain", 0) >= 8
    keys = ["review"] if heavy or severe else []
    if not severe and (summary.get("pain") or "cramps" in summary.get("symptoms", [])):
        keys.append("heat")
    if not (restrictions or heavy or severe or summary.get("dizziness")):
        keys.append("movement")
    keys.append("prep")
    source = "Based on saved cycle and health information"
    if state["settings"]["share_with_ai"] and configured() and len(keys) > 1 and "review" not in keys:
        try:
            result = structured("Select the most relevant supplied tip ID for period preparation. Only return one supplied ID.",
                                {"available": keys, "cramps": "heat" in keys, "fatigue": summary.get("fatigue"),
                                 "health_restrictions": restrictions}, TipOrder)
            if result and result.first in keys:
                keys.remove(result.first)
                keys.insert(0, result.first)
                source = "AI-prioritized guidance"
        except Exception as error:
            provider_failure("cycle_guidance", error)
    return {"tips": [{"text": CARE_TIPS[key][0], "url": CARE_TIPS[key][1]} for key in keys], "source": source}


@router.get("/cycle")
def get_cycle(profile_id: int, request: Request, db: DB):
    return cycle_state(db, owns(db, request, profile_id))


@router.patch("/cycle/profile")
def update_cycle(profile_id: int, body: CycleSettings, request: Request, db: DB):
    profile = owns(db, request, profile_id)
    row = latest(db, profile, "cycle settings")
    save(db, profile, "cycle settings", {**(row.data if row else {}), **body.model_dump(exclude_unset=True)}, row)
    return cycle_state(db, profile)


class ExpectedRange(BaseModel):
    start: date
    end: date


@router.put("/cycle/expected-range")
def update_expected_range(profile_id: int, request: Request, db: DB, body: ExpectedRange | None = None):
    profile = owns(db, request, profile_id)
    state = cycle_state(db, profile)
    if not state["settings"]["enabled"] or not state["periods"]:
        raise HTTPException(409, "Enable Cycle Care and log a confirmed period first.")
    settings = state["settings"]
    if body is None:
        settings.pop("expected_range", None)
    else:
        previous = state["periods"][0]
        if not 0 <= (body.end-body.start).days < 21 or body.start <= date.fromisoformat(previous["end"] or previous["start"]):
            raise HTTPException(422, "Enter an expected start after the last period and an end within 21 days of that start.")
        settings["expected_range"] = {"start": body.start.isoformat(), "end": body.end.isoformat(),
                                      "previous_start": previous["start"]}
    save(db, profile, "cycle settings", settings, latest(db, profile, "cycle settings"))
    return cycle_state(db, profile)


@router.get("/dashboard/reminders")
def reminders(profile_id: int, request: Request, db: DB):
    return cycle_state(db, owns(db, request, profile_id))["reminder"]


@router.post("/reminders/{reminder_id}/dismiss")
def dismiss(reminder_id: date, profile_id: int, request: Request, db: DB):
    profile = owns(db, request, profile_id)
    state = cycle_state(db, profile)
    if not state["reminder"] or state["reminder"]["stage"] == "review" or state["reminder"]["id"] != reminder_id.isoformat():
        raise HTTPException(404, "Reminder unavailable.")
    return save(db, profile, "cycle settings", {**state["settings"], "dismissed": reminder_id.isoformat()},
                latest(db, profile, "cycle settings"))


@router.put("/cycle/period")
def period(profile_id: int, body: Period, request: Request, db: DB, period_id: int | None = None):
    profile = owns(db, request, profile_id)
    state = cycle_state(db, profile)
    if not state["settings"]["enabled"]:
        raise HTTPException(409, "Enable tracking first.")
    day = date.fromisoformat(state["today"])
    if body.summary is not None and body.end is None:
        raise HTTPException(422, "Enter the last day of bleeding to save the cycle summary.")
    if body.start > day or (body.end and not body.start <= body.end <= day):
        raise HTTPException(422, "Use confirmed dates through today.")
    rows = records(db, profile, "cycle period")
    row = next((r for r in rows if r.id == period_id), None) if period_id else next(
        (r for r in rows if r.data["start"] == body.start.isoformat()), None)
    if period_id and not row:
        raise HTTPException(404, "Period record not found.")
    for other in rows:
        if row and other.id == row.id:
            continue
        if not other.data.get("end") and other.data["start"] < body.start.isoformat():
            continue
        if body.start <= date.fromisoformat(other.data.get("end") or state["today"]) and date.fromisoformat(other.data["start"]) <= (body.end or day):
            raise HTTPException(409, "Dates overlap a logged period. End or correct that record first.")
    data = {**(row.data if row else {}), **body.model_dump(mode="json", exclude_unset=True)}
    data["end"] = body.end.isoformat() if body.end else None
    if body.summary is not None:
        data["summary"] = body.summary.model_dump(mode="json")
    if not row and not body.end:
        data["review_due"] = (body.start+timedelta(days=7)).isoformat()
    save(db, profile, "cycle period", data, row)
    return cycle_state(db, profile)


@router.put("/cycle/symptoms")
def symptoms(profile_id: int, body: Journal, request: Request, db: DB):
    profile = owns(db, request, profile_id)
    state = cycle_state(db, profile)
    if not state["settings"]["enabled"]:
        raise HTTPException(409, "Enable tracking first.")
    if body.date.isoformat() > state["today"]:
        raise HTTPException(422, "Choose today or an earlier date.")
    row = next((row for row in records(db, profile, "cycle journal") if row.data["date"] == body.date.isoformat()), None)
    return save(db, profile, "cycle journal", body.model_dump(mode="json"), row)


@router.delete("/cycle/symptoms/{entry_id}")
def delete_symptoms(entry_id: int, profile_id: int, request: Request, db: DB):
    profile = owns(db, request, profile_id)
    row = db.get(Entry, entry_id)
    if not row or row.profile != profile.id or row.kind != "cycle journal":
        raise HTTPException(404, "Symptom entry not found.")
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.delete("/cycle/history")
def clear_cycle(profile_id: int, request: Request, db: DB):
    profile = owns(db, request, profile_id)
    for kind in ("cycle settings", "cycle period", "cycle journal"):
        for row in records(db, profile, kind):
            db.delete(row)
    db.commit()
    return {"ok": True}
