import os
import re
import secrets
import time
from datetime import datetime
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from .assessment import FLAGS, SYMPTOMS, assess, detected
from .care import doctors, pdf_report
from .consultation_medication import guidance, price_lookup, prioritize
from .cycle import cycle_context
from .patients import PKT, age_fields, age_on
from .store import ConsultationDraft, Entry, current, entries, hash_token, owns, require_user, session, view

router = APIRouter(prefix="/consultations", tags=["Consultation workflow"])
DB = Annotated[Session, Depends(session)]
COOKIE = "sehat_consultation"
TTL = 7200
DURATION = re.compile(r"\b(?:\d+|one|two|three|four|five|six|seven|do|teen|char|paanch)\s+(?:hours?|days?|weeks?|months?|din|haft(?:e|ay|on))\b|\b(?:today|yesterday|a fortnight)\b", re.I)
SEVERITY = re.compile(r"\b(mild|moderate|severe|halka|shadeed)\b|ہلکی|شدید", re.I)
PRECAUTIONS = {
    "cold": ["Rest and monitor changes in symptoms.", "Seek care if symptoms worsen or improve and then return."],
    "rhinitis": ["Notice whether symptoms follow exposure to pollen, pets or dust."],
    "tb_evaluation": ["Arrange a clinical checkup for the persistent cough and discuss testing."],
}
ALTERNATIVES = {
    "cold": ["Other respiratory viruses, including influenza or COVID-19"],
    "rhinitis": ["A viral respiratory infection"],
    "tb_evaluation": ["Other respiratory infections or causes of prolonged cough"],
    "anaemia": ["Other causes of fatigue, such as sleep or thyroid problems"],
}
CONDITIONS = {
    "cold": ("Common cold", ["Runny or stuffy nose", "Sneezing", "Sore throat", "Cough"], "Respiratory viruses"),
    "rhinitis": ("Allergic rhinitis", ["Itchy or watery eyes", "Sneezing", "Runny nose"], "Pollen, dust mites or other allergens"),
    "tb_evaluation": ("Pulmonary tuberculosis to evaluate", ["Persistent cough", "Night sweats", "Weight loss", "Fever"], "TB bacteria can cause lung disease. Testing helps distinguish TB from other causes of cough."),
    "respiratory_infection": ("Respiratory infection", ["Fever", "Cough"], "Respiratory viruses and other infections can produce similar symptoms."),
    "anaemia": ("Anaemia", ["Fatigue", "Pale skin"], "Blood loss, nutritional deficiencies and other conditions can cause anaemia."),
    "reflux": ("Possible acid reflux", ["Heartburn"], "Stomach contents can rise into the oesophagus, often after a meal."),
    "diarrhoea": ("Possible short-term bowel illness", ["Diarrhoea"], "Infections and other causes can produce loose stools."),
    "constipation": ("Possible constipation", ["Constipation"], "Changes in routine, fluid intake or medicines can contribute."),
}


class Message(BaseModel):
    profile_id: int | None = None
    symptoms: str = Field(min_length=3, max_length=2400)
    flags: list[str] = Field(default_factory=list, max_length=8)
    regions: list[str] = Field(default_factory=list, max_length=12)
    answers: str = Field(default="", max_length=1000)
    duration: str = Field(default="", max_length=60)
    severity: Literal["", "mild", "moderate", "severe", "unknown"] = ""
    language: Literal["en", "ur"] = "en"
    consent: bool = False


def patient_context(db, profile):
    if not profile:
        return {}, [], []
    recent = list(db.scalars(select(Entry).where(Entry.profile == profile.id,
        Entry.kind.in_(["consultation", "medication", "clinical review"]))
        .order_by(Entry.created.desc(), Entry.id.desc()).limit(40)))
    past = [e.data for e in recent if e.kind == "consultation" and e.created >= time.time()-42*86400]
    medicines = [str(e.data["name"]) for e in db.scalars(select(Entry).where(
        Entry.profile == profile.id, Entry.kind == "medication")) if e.data.get("name")]
    return {**profile.details, **age_fields(profile)}, past, medicines


def evaluate(body, db, profile):
    profile_context, past, medicines = patient_context(db, profile)
    text = ". ".join(part for part in (body.symptoms, body.answers, body.duration, body.severity) if part)
    duration_match, severity_match = DURATION.search(text), SEVERITY.search(text)
    duration = body.duration or (duration_match[0] if duration_match else "")
    severity = body.severity or (severity_match[0] if severity_match else "")
    known_flags = ("diabetes", "asthma", "kidney", "liver", "hypertension")
    conditions = " ".join(str(profile_context.get(key, "")).lower() for key in ("conditions", "confirmed_conditions"))
    context = {"age": profile_context.get("age"), "duration": duration, "severity": severity,
               "recent_symptoms": sorted({f for item in past for f in item.get("findings", []) if isinstance(f, str)})[:16],
               "known_chronic_condition": bool(profile_context.get("conditions") or profile_context.get("confirmed_conditions")),
               "chronic_condition_categories": [label for label in known_flags if label in conditions],
               "recorded_allergy": bool(profile_context.get("allergies")), "recorded_medicine_count": len(medicines),
               "family_history_recorded": bool(profile_context.get("family_history"))}
    if profile and body.consent:
        cycle = cycle_context(db, profile, provider=True)
        if cycle:
            context["voluntarily_shared_cycle_context"] = cycle
    outcome = assess(text, [flag for flag in body.flags if flag in FLAGS], past,
                     consent=body.consent, language=body.language, context=context)
    emergency = outcome["urgency"] == "emergency"
    risk = context["chronic_condition_categories"]
    age = context["age"]
    if not emergency and "Fever" in outcome["findings"] and (
            age == 0 or ("Cough" in outcome["findings"] and (risk or (age is not None and age >= 65)))):
        outcome["urgency"] = "same_day"
        outcome["next_step"] = ("آج ہی ڈاکٹر سے رابطہ کریں۔" if body.language == "ur"
                                else "Contact a clinician today. Age or medical history can affect which tests and treatments are appropriate.")
    asks = []
    if not emergency and not duration:
        asks.append({"field": "duration", "question": "علامات کب شروع ہوئیں؟" if body.language == "ur" else "When did these symptoms start?"})
    if not emergency and not severity:
        asks.append({"field": "severity", "question": "علامات کتنی شدید ہیں؟" if body.language == "ur" else "How severe are the symptoms?"})
    if outcome["urgency"] in {"prompt", "same_day"}:
        asks = []
    condition = outcome.get("condition_key")
    info = CONDITIONS.get(condition)
    history = []
    for key, label in (("age", "Current age"), ("conditions", "Reported conditions"), ("confirmed_conditions", "Confirmed conditions"),
                       ("allergies", "Recorded allergies"), ("family_history", "Family history")):
        if profile_context.get(key) is not None and profile_context.get(key) != "":
            history.append(label)
    if medicines:
        history.append("Current medication list")
    if profile_context.get("height_cm") or profile_context.get("weight_kg"):
        history.append("Recorded height and weight")
    if past:
        history.append("Recent consultations")
    if profile and profile_context.get("birth_date_needed"):
        history.append("Date of birth needed to calculate current age")
    actions = {"medications": not emergency and not asks and outcome["urgency"] != "same_day",
               "find_doctors": not asks, "save_history": not asks}
    return {
        **outcome, "medicine_guidance": None, "status": "followup_required" if asks else "assessment_complete",
        "followup": asks, "patient_age": profile_context.get("age"),
        "age_at_consultation": profile_context.get("age"), "symptom_duration": duration,
        "symptom_severity": severity, "symptoms": body.symptoms, "answers": body.answers,
        "regions": body.regions, "language": body.language, "consent": body.consent,
        "medical_history_used": history, "alternative_conditions": ALTERNATIVES.get(condition, []),
        "precautions": [] if emergency else PRECAUTIONS.get(condition, []),
        "red_flags": outcome["emergency_flags"] or ["Severe difficulty breathing", "Severe chest pain", "Sudden weakness or difficulty speaking"],
        "recommended_specialties": ["Emergency" if emergency else "Urgent care" if outcome["urgency"] == "same_day" else outcome["specialty"]],
        "available_actions": actions,
        "limitations": "Possible conditions are based on reported information. A clinician can examine you and confirm the cause.",
        "primary_possible_condition": None if emergency or not info else {
            "name": info[0], "common_symptoms": info[1], "causes": info[2],
            "description": outcome["conditions"][0],
            "supporting_symptoms": [value for value in outcome["findings"] if value in info[1]
                                    or (value == "Cough" and "Persistent cough" in info[1])],
            "uncertainties": ["Symptoms can overlap with other conditions."]},
        "references": list(dict.fromkeys(
            [test["url"] for test in outcome.get("tests", [])]
            + ([outcome["medicine_guidance"]["url"]] if outcome.get("medicine_guidance", {}) and outcome["medicine_guidance"].get("url") else []))),
        "assessment_at": int(time.time()),
    }


def get_draft(db, request, cid):
    draft = db.get(ConsultationDraft, cid)
    if not draft or (not draft.saved_entry and draft.expires <= time.time()):
        raise HTTPException(404, "Consultation unavailable or expired.")
    if draft.profile is not None:
        owns(db, request, draft.profile)
    else:
        token = request.cookies.get(COOKIE)
        if not token or not secrets.compare_digest(hash_token(token), draft.guest_key or ""):
            raise HTTPException(404, "Consultation unavailable.")
    return draft


def expose(draft):
    return {"consultation_id": draft.id, "saved": bool(draft.saved_entry),
            "saved_entry": draft.saved_entry, **draft.data}


def lock_draft(db, draft):
    # Serialize save and medication updates on the same draft, including on SQLite.
    db.execute(update(ConsultationDraft).where(ConsultationDraft.id == draft.id)
               .values(expires=ConsultationDraft.expires))
    db.refresh(draft)


@router.post("/start")
def start(body: Message, request: Request, response: Response, db: DB):
    profile = owns(db, request, body.profile_id) if body.profile_id is not None else None
    result = evaluate(body, db, profile)
    now = int(time.time())
    db.execute(delete(ConsultationDraft).where(ConsultationDraft.expires <= now, ConsultationDraft.saved_entry.is_(None)))
    guest = None
    if not profile:
        guest = request.cookies.get(COOKIE) or secrets.token_urlsafe(32)
        response.set_cookie(COOKIE, guest, max_age=TTL, httponly=True, samesite="strict", path="/api",
                            secure=os.getenv("COOKIE_SECURE", "").lower() == "true")
    draft = ConsultationDraft(id=str(uuid4()), profile=profile.id if profile else None,
                              guest_key=hash_token(guest) if guest else None, expires=now+TTL, data=result)
    db.add(draft)
    db.commit()
    return expose(draft)


@router.post("/{cid}/message")
def message(cid: str, body: Message, request: Request, db: DB):
    draft = get_draft(db, request, cid)
    if draft.saved_entry or body.profile_id != draft.profile:
        raise HTTPException(409, "Start a new consultation to change this assessment.")
    profile = owns(db, request, draft.profile) if draft.profile else None
    result = evaluate(body, db, profile)
    changed = db.execute(update(ConsultationDraft).where(ConsultationDraft.id == cid,
        ConsultationDraft.saved_entry.is_(None)).values(data=result, expires=int(time.time())+TTL))
    if not changed.rowcount:
        db.rollback()
        raise HTTPException(409, "This assessment has already been saved.")
    db.commit()
    return expose(draft)


@router.get("/{cid}")
def retrieve(cid: str, request: Request, db: DB):
    return expose(get_draft(db, request, cid))


class Save(BaseModel):
    profile_id: int


@router.post("/{cid}/save")
def save(cid: str, body: Save, request: Request, db: DB):
    profile = owns(db, request, body.profile_id)
    draft = get_draft(db, request, cid)
    lock_draft(db, draft)
    if draft.profile is not None and draft.profile != profile.id:
        raise HTTPException(404, "Consultation unavailable.")
    if not draft.data["available_actions"]["save_history"]:
        raise HTTPException(409, "Complete the follow-up first.")
    if draft.saved_entry:
        return expose(draft)
    data = {**draft.data, "consultation_id": cid}
    if draft.profile is None:
        data["profile_linked_after_assessment"] = True
        assessment_day = datetime.fromtimestamp(data["assessment_at"], PKT).date()
        data["age_at_consultation"] = age_on(profile.details.get("date_of_birth"), assessment_day)
    entry = Entry(profile=profile.id, kind="consultation", data=data)
    db.add(entry)
    db.flush()
    updated = db.execute(update(ConsultationDraft).where(ConsultationDraft.id == cid,
        ConsultationDraft.saved_entry.is_(None)).values(profile=profile.id, guest_key=None, saved_entry=entry.id, data=data))
    if not updated.rowcount:
        db.rollback()
        return expose(get_draft(db, request, cid))
    db.commit()
    return expose(draft)


@router.get("/{cid}/nearby-doctors")
def nearby(cid: str, request: Request, db: DB, city: str = Query(default="", max_length=100),
           area: str = Query(default="", max_length=100), radius: int = Query(default=10),
           lat: float | None = Query(default=None, ge=-90, le=90), lon: float | None = Query(default=None, ge=-180, le=180)):
    draft = get_draft(db, request, cid)
    if not draft.data["available_actions"]["find_doctors"]:
        raise HTTPException(409, "Complete the follow-up first.")
    if (lat is None) != (lon is None) or (lat is None and not city.strip()):
        raise HTTPException(422, "Enter a city or allow browser location.")
    if radius not in {2, 5, 10, 20}:
        raise HTTPException(422, "Choose a 2, 5, 10 or 20 km radius.")
    specialty = draft.data["recommended_specialties"][0]
    return doctors(city.strip(), specialty, (lat, lon) if lat is not None else None, radius=radius, area=area.strip())


def medication_result(db, request, draft, profile_id=None):
    if draft.profile and profile_id is not None and draft.profile != profile_id:
        raise HTTPException(404, "Consultation unavailable.")
    target = draft.profile or profile_id
    profile = owns(db, request, target) if target is not None else None
    context, _, medicines = patient_context(db, profile)
    result = guidance(draft.data, context, medicines)
    if profile and draft.data["available_actions"]["medications"]:
        current_symptoms = set(draft.data["findings"])
        matches = []
        for entry in entries(db, profile.id, "medication experience"):
            overlap = sorted(current_symptoms.intersection(detected(entry.data["symptoms"], SYMPTOMS)))
            if overlap:
                matches.append({"id": entry.id, "name": entry.data["name"], "matched_symptoms": overlap,
                                "relief": entry.data["relief"]})
        matches.sort(key=lambda item: len(item["matched_symptoms"]), reverse=True)
        # History stays separate from the current medication options and their pricing.
        result["past_relief"] = matches[:5]
    return result


@router.post("/{cid}/medications")
def medication(cid: str, request: Request, db: DB, profile_id: int | None = None):
    draft = get_draft(db, request, cid)
    lock_draft(db, draft)
    result = medication_result(db, request, draft, profile_id)
    consent, findings = draft.data.get("consent"), draft.data["findings"]
    if draft.data["available_actions"]["medications"] and draft.profile is not None:
        draft.data = {**draft.data, "reviewed_medications": result}
        if draft.saved_entry:
            entry = db.get(Entry, draft.saved_entry)
            entry.data = {**entry.data, "reviewed_medications": result}
        db.commit()
    result = prioritize(result, findings) if consent else result
    previous_names = {item["name"].casefold() for item in result.get("past_relief", [])}
    result["options"] = sorted(result["options"], key=lambda option: option["name"].casefold() not in previous_names)
    return result


@router.get("/{cid}/medication-prices")
def prices(cid: str, request: Request, db: DB, refresh: bool = False, profile_id: int | None = None):
    draft = get_draft(db, request, cid)
    options = medication_result(db, request, draft, profile_id)["options"]
    if not options:
        return {"listings": [], "status": "ineligible"}
    ingredients = tuple(option["id"] for option in options if option["price_search_supported"])
    listings, issue = price_lookup(refresh, ingredients)
    return {"listings": listings, "status": "live" if listings else "unavailable",
            "message": issue if not listings else None}


@router.get("/{cid}/summary.pdf")
def summary(cid: str, request: Request, db: DB):
    draft = get_draft(db, request, cid)
    user = require_user(db, request)
    if not draft.saved_entry:
        raise HTTPException(409, "Save the consultation first.")
    profile = owns(db, request, draft.profile)
    entry = db.get(Entry, draft.saved_entry)
    return Response(pdf_report(profile.name, [view(entry)], user.synthetic), media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="consultation-summary.pdf"'})
