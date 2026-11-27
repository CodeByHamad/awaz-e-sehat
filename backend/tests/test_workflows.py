import time
import io
import wave

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from backend.app import care, main, store
from backend.app.assessment import assess
from backend.app.care import meal_plan
from backend.app.patients import age_on


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("DEMO_MODE", "true")
    isolated = create_engine("sqlite:///" + (tmp_path / "testing.db").as_posix())
    with isolated.connect() as connection:
        connection.exec_driver_sql("PRAGMA foreign_keys=ON")
    monkeypatch.setattr(main, "engine", isolated)
    monkeypatch.setattr(store, "engine", isolated)
    main.attempts.clear()
    with TestClient(main.app) as api:
        yield api
    isolated.dispose()


def login(client, role):
    return client.post("/api/v1/auth/login", json={
        "email": f"{role}@demo.sehatpulse.test", "password": "SehatDemo2026!"
    })


def api(client, path, method="GET", **kwargs):
    return client.request(method, "/api/v1" + path, **kwargs)


def test_guest_and_emergency(client):
    response = api(client, "/consultations", "POST", json={"symptoms": "Mujhe khansi aur bukhar hai"})
    assert response.status_code == 200
    assert response.json()["data"]["findings"] == ["Cough", "Fever"]
    assert "id" not in response.json()
    response = api(client, "/consultations", "POST", json={"symptoms": "I can't breathe", "consent": True})
    assert response.json()["data"]["urgency"] == "emergency"
    assert not response.json()["data"]["questions"]
    assert not assess("No severe chest pain. Cough today.", [], [])["emergency_flags"]
    assert not assess("Last year I had severe chest pain.", [], [])["emergency_flags"]
    assert assess("No fever but I have severe chest pain.", [], [])["emergency_flags"]


def test_memory_and_clinician_permissions(client):
    assert login(client, "patient").status_code == 200
    pid = api(client, "/profiles").json()[0]["id"]
    response = api(client, "/consultations", "POST",
                   json={"profile_id": pid, "symptoms": "Cough again this week", "save": True})
    assert response.json()["data"]["prior_cough_visits"] == 3
    assert api(client, "/doctor/review-queue").status_code == 403
    rid = api(client, f"/referrals?profile_id={pid}", "POST").json()["id"]
    assert login(client, "doctor").status_code == 200
    assert api(client, f"/history?profile_id={pid}").status_code == 404
    assert [row["id"] for row in api(client, "/doctor/review-queue").json()] == [rid]
    assert api(client, f"/doctor/reviews/{rid}", "POST",
               json={"note": "Synthetic note", "synthetic_prescription": "Synthetic exercise"}).status_code == 200
    assert api(client, f"/doctor/reviews/{rid}", "POST", json={"note": "Second review"}).status_code == 404
    assert login(client, "patient").status_code == 200
    timeline = api(client, f"/history?profile_id={pid}").json()
    assert any(row["kind"] == "clinical review" for row in timeline)


def test_medication_diet_followup_and_pdf(client):
    login(client, "patient")
    pid = api(client, "/profiles").json()[0]["id"]
    check = api(client, f"/medications/check-safety?profile_id={pid}", "POST", json={"name": "amoxicillin"})
    assert "allergy" in check.json()["alerts"][0]
    duplicated = api(client, f"/medications/check-safety?profile_id={pid}", "POST", json={"name": "metformin"})
    assert "duplicate" in duplicated.json()["alerts"][0]
    plan = api(client, f"/diet/generate?profile_id={pid}", "POST").json()
    assert len(plan["data"]["days"]) == 7
    plan_path = f'/diet/{plan["id"]}'
    meal_query = f"?profile_id={pid}&day=1&meal=breakfast"
    swapped = api(client, plan_path + "/swap-meal" + meal_query, "POST").json()
    assert swapped["data"]["days"][0]["breakfast"] != plan["data"]["days"][0]["breakfast"]
    assert api(client, plan_path + "/log-meal" + meal_query, "POST").json()["kind"] == "meal log"
    assert "milk" not in meal_plan("milk", False)["shopping"]
    check_in = api(client, f"/recovery/check-in?profile_id={pid}", "POST", json={"severity": 3})
    assert check_in.status_code == 200
    follow = api(client, f"/followups?profile_id={pid}&days=2", "POST").json()
    assert follow["data"]["due"] > time.time()
    assert api(client, f'/followups/{follow["id"]}?profile_id={pid}', "PATCH").json()["data"]["status"] == "complete"
    assert api(client, f"/reports/{pid}/pdf").content.startswith(b"%PDF")


def test_family_ownership_export_and_deletion(client):
    login(client, "patient")
    other = api(client, "/profiles").json()[0]["id"]
    credentials = {"name": "Sample user", "email": "tester@example.test", "password": "LocalTestingOnly!"}
    assert api(client, "/auth/register", "POST", json=credentials).status_code == 422
    assert api(client, "/auth/register", "POST", json={**credentials, "date_of_birth": "2099-01-01"}).status_code == 422
    credentials["date_of_birth"] = "2000-03-15"
    assert api(client, "/auth/register", "POST", json=credentials).status_code == 200
    self_profile = api(client, "/profiles").json()[0]
    assert self_profile["date_of_birth"] == "2000-03-15"
    assert self_profile["age"] == age_on("2000-03-15")
    assert api(client, f"/profiles/{other}").status_code == 404
    pid = api(client, "/profiles", "POST", json={"name": "Synthetic relative"}).json()["id"]
    shared = api(client, f"/sharing/create?profile_id={pid}", "POST").json()
    token = shared["token"]
    assert api(client, f"/sharing/public/{token}").json()["name"] == "Synthetic relative"
    assert api(client, f"/sharing/qr/{token}").content.startswith(b"\x89PNG")
    assert api(client, '/sharing/'+shared["id"], "DELETE").status_code == 200
    assert api(client, f"/sharing/public/{token}").status_code == 404
    assert any(p["id"] == pid for p in api(client, "/privacy/export").json()["profiles"])
    assert api(client, "/privacy/account", "DELETE").status_code == 200
    assert api(client, "/profiles").status_code == 401
    assert api(client, "/auth/login", "POST", json=credentials).status_code == 401


def test_provider_failure_and_origin_validation(client, monkeypatch):
    monkeypatch.setattr(care, "marham_doctors", lambda *_: [])
    for name in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL", "GOOGLE_PLACES_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    assert api(client, "/doctors/search?city=Lahore").json()["status"] == "no directory results"
    assert api(client, "/consultations", "POST", json={"symptoms": "Fever", "consent": True}).json()["data"]["source"] == "Limited symptom rules"
    rejected = api(client, "/consultations", "POST", headers={"Origin": "https://unknown.example"}, json={"symptoms": "Fever"})
    assert rejected.status_code == 403


def test_respiratory_referral_and_retired_audio_endpoint(client, monkeypatch):
    result = assess("I have had a cough for three weeks and night sweats.", [], [])
    assert result["specialty"] == "Respiratory"
    assert result["urgency"] == "prompt" and "molecular" in result["tests"][0]["name"]
    assert "Tuberculosis" in result["conditions"][0]
    assert "testing" in result["medicine_guidance"]["message"]
    cold = assess("I have a cough and runny nose.", [], [])
    assert "saline" in cold["medicine_guidance"]["message"]
    assert "CBC" in assess("Fatigue and pale skin", [], [])["tests"][0]["name"]
    emergency = assess("I cannot breathe and have a persistent cough.", [], [])
    assert not emergency["conditions"] and emergency["medicine_guidance"] is None
    monkeypatch.delenv("GOOGLE_PLACES_API_KEY", raising=False)
    monkeypatch.setattr(care, "nearby_osm", lambda *_: {"status": "live", "places": []})
    assert api(client, "/doctors/search?lat=31.5&lon=74.3&specialty=Respiratory").status_code == 200
    assert api(client, "/doctors/search?lat=31.5").status_code == 422
    assert api(client, "/cough/quality", "POST").status_code in {404, 405}


def test_model_output_flows_into_screening(monkeypatch):
    from backend.app import assessment

    monkeypatch.setattr(assessment, "ai_intake", lambda *_: {
        "symptoms": ["Cough", "Pale skin", "Unsupported diagnosis"],
        "prolonged_cough": True, "questions": ["When did it start?"],
    })
    result = assess("I have been hacking for a fortnight. No pale skin.", [], [], consent=True)
    assert result["findings"] == ["Cough"]
    assert result["specialty"] == "Respiratory" and result["urgency"] == "prompt"


def test_marham_markup_and_coordinate_city_fallback(monkeypatch):
    origin = "https://www.marham.pk"
    path = "/doctors/lahore/pulmonologist"
    markup = f'<a href="{origin}{path}/test-one"><h3>Dr. Synthetic</h3></a>'
    assert care.parse_marham(markup, origin, path)[0]["displayName"]["text"] == "Dr. Synthetic"
    monkeypatch.delenv("GOOGLE_PLACES_API_KEY", raising=False)
    monkeypatch.setattr(care, "marham_doctors", lambda city, specialty:
                        [{"displayName": {"text": "Test only"}}] if (city, specialty) == ("Lahore", "Respiratory") else [])
    result = care.doctors("", "Respiratory", (31.52, 74.35))
    assert result["directoryCity"] == "Lahore"
    assert result["source"] == "Marham"


def test_voice_transcription_rejects_invalid_and_silent_files(client):
    bad = api(client, "/voice/transcribe", "POST", files={"file": ("bad.wav", b"not audio")})
    assert bad.status_code == 422
    audio = io.BytesIO()
    with wave.open(audio, "wb") as clip:
        clip.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        clip.writeframes(bytes(32000))
    silence = api(client, "/voice/transcribe", "POST", files={"file": ("quiet.wav", audio.getvalue())})
    assert silence.status_code == 422
    assert "No clear audio" in silence.json()["detail"]


def test_diet_varies_with_history_and_explicit_preference(client):
    login(client, "patient")
    pid = api(client, "/profiles").json()[0]["id"]
    def generate(vegetarian):
        result = api(client, f"/diet/generate?profile_id={pid}&vegetarian={vegetarian}", "POST")
        assert result.status_code == 200
        return result.json()

    first, second = generate("true"), generate("true")
    assert second["data"]["previous_plan_id"] == first["id"]
    assert first["data"]["days"] != second["data"]["days"]
    assert second["data"]["reference"].startswith("https://diabetes.org/")
    assert not {"chicken", "fish", "beef", "egg"}.intersection(second["data"]["shopping"])
    mixed = generate("false")
    assert mixed["data"]["vegetarian"] is False
    assert {"chicken", "fish", "beef"}.intersection(mixed["data"]["shopping"])


def test_diet_ai_uses_a_safe_catalog_and_prior_week(monkeypatch):
    from backend.app import nutrition

    profile = {"food_allergies": "milk", "confirmed_conditions": "Type 2 diabetes"}
    baseline = nutrition.plan_meals(profile, True, [], {})
    monkeypatch.setattr(nutrition, "configured", lambda: True)
    def provider(_prompt, payload, schema):
        assert payload["previous_week"]
        assert payload["health_preferences"]["diabetes_recorded"]
        assert {"b-apple", "b-yogurt", "d-paneer"}.isdisjoint(row["id"] for row in payload["eligible_meals"])
        return schema.model_validate({"days": payload["baseline"]})

    monkeypatch.setattr(nutrition, "structured", provider)
    next_week = nutrition.plan_meals(profile, True, [baseline], {}, use_ai=True)
    assert next_week["source"] == "AI-assisted meal selection"
    assert next_week["days"] != baseline["days"]
    assert "milk" not in next_week["shopping"]
    def unsafe(_prompt, payload, schema):
        days = payload["baseline"]
        days[0]["breakfast"] = "b-yogurt"
        return schema.model_validate({"days": days})

    monkeypatch.setattr(nutrition, "structured", unsafe)
    blocked = nutrition.plan_meals(profile, True, [baseline], {}, use_ai=True)
    assert blocked["source"] == "Profile and previous-plan matching"
    assert "milk" not in blocked["shopping"]


def test_directory_specialty_filter(client, monkeypatch):
    monkeypatch.setattr(main, "doctors", lambda city, specialty, coords: {"specialty": specialty})
    options = {option["id"]: option for option in api(client, "/doctors/specialties").json()}
    for specialty, slug in [("Physiotherapy", "physiotherapist"), ("Dermatology", "dermatologist"), ("Cardiology", "cardiologist")]:
        assert options[specialty]["selectable"]
        assert options[specialty]["marham"] == slug
        response = api(client, f"/doctors/search?city=Lahore&specialty={specialty}")
        assert response.json()["specialty"] == specialty
    assert api(client, "/doctors/search?city=Lahore&specialty=Unknown").status_code == 422
