from datetime import date

from backend.app import assessment, patients, consultations
from backend.tests.test_workflows import api, client, login


def start(client, symptoms, profile_id=None, **extra):
    response = api(client, "/consultations/start", "POST", json={
        "symptoms": symptoms, "profile_id": profile_id, **extra,
    })
    assert response.status_code == 200, response.text
    return response.json()


def test_cold_followup_and_alert_levels(client):
    cold = start(client, "I have a runny nose, sneezing and sore throat for three days.")
    assert cold["status"] == "followup_required"
    assert [row["field"] for row in cold["followup"]] == ["severity"]
    cid = cold["consultation_id"]
    updated = api(client, f"/consultations/{cid}/message", "POST", json={
        "symptoms": cold["symptoms"], "severity": "mild",
    }).json()
    assert updated["status"] == "assessment_complete"
    assert updated["urgency"] == "routine"
    assert updated["condition_key"] == "cold"
    assert updated["recommended_specialties"] == ["Primary care"]
    allergy = start(client, "I have itchy eyes, frequent sneezing and a runny nose when outside for three days. No fever.", severity="mild")
    assert allergy["condition_key"] == "rhinitis" and "Fever" not in allergy["findings"]
    urgent = start(client, "I have been unable to keep fluids down for two days.")
    assert urgent["urgency"] == "same_day" and not urgent["available_actions"]["medications"]


def test_emergency_short_circuits_model_and_shopping(client, monkeypatch):
    def forbidden(*args):
        raise AssertionError("Emergency assessment called a provider")
    monkeypatch.setattr(assessment, "ai_intake", forbidden)
    monkeypatch.setattr(consultations, "price_lookup", forbidden)
    result = start(client, "I have severe chest pain spreading to my left arm, sweating and difficulty breathing.", consent=True)
    assert result["urgency"] == "emergency"
    assert result["recommended_specialties"] == ["Emergency"]
    cid = result["consultation_id"]
    assert api(client, f"/consultations/{cid}/medications", "POST").json()["options"] == []
    assert api(client, f"/consultations/{cid}/medication-prices").json()["status"] == "ineligible"
    stroke = start(client, "Sudden slurred speech and facial droop.")
    assert stroke["urgency"] == "emergency"


def test_saved_age_and_medication_update(client, monkeypatch):
    assert patients.age_on("2000-02-29", date(2026, 2, 28)) == 25
    assert patients.age_on("2000-02-29", date(2026, 3, 1)) == 26
    monkeypatch.setattr(patients, "today", lambda: date(2026, 3, 14))
    login(client, "patient")
    pid = api(client, "/profiles").json()[0]["id"]
    for invalid in ("2099-01-01", "03/15/2000", "2000-02-30"):
        assert api(client, f"/profiles/{pid}", "PATCH", json={"name":"Ali", "date_of_birth":invalid}).status_code == 422
    updated = api(client, f"/profiles/{pid}", "PATCH", json={
        "name": "Ali", "date_of_birth": "2000-03-15", "allergies": "Paracetamol",
        "pregnancy": "not_applicable",
    }).json()
    assert updated["age"] == 25 and updated["city"] == "Lahore"
    result = start(client, "Mild runny nose and sore throat for three days.", pid)
    cid = result["consultation_id"]
    assert result["patient_age"] == 25
    saved = api(client, f"/consultations/{cid}/save", "POST", json={"profile_id":pid}).json()
    again = api(client, f"/consultations/{cid}/save", "POST", json={"profile_id":pid}).json()
    assert again["saved_entry"] == saved["saved_entry"]
    monkeypatch.setattr(patients, "today", lambda: date(2026, 3, 15))
    assert api(client, f"/profiles/{pid}").json()["age"] == 26
    meds = api(client, f"/consultations/{cid}/medications", "POST").json()
    assert meds["age"] == 26 and meds["options"][0]["name"] == "Sodium chloride"
    assert all(option["name"] != "Paracetamol" for option in meds["options"])
    assert api(client, f"/consultations/{cid}/medication-prices").json()["status"] == "unavailable"
    fever = start(client, "Moderate fever and headache for two days.", pid)
    assert not api(client, f'/consultations/{fever["consultation_id"]}/medications', "POST").json()["options"]
    api(client, "/auth/logout", "POST")
    assert api(client, f"/consultations/{cid}").status_code == 401
    login(client, "doctor")
    assert api(client, f"/consultations/{cid}").status_code == 404
    login(client, "patient")
    rows = [row for row in api(client, f"/history?profile_id={pid}").json()
            if row["data"].get("consultation_id") == cid]
    assert len(rows) == 1 and rows[0]["data"]["age_at_consultation"] == 25
    assert rows[0]["data"]["reviewed_medications"]["age"] == 26
    assert api(client, f"/consultations/{cid}/summary.pdf").content.startswith(b"%PDF")
    next_visit = start(client, "Moderate coughing for three weeks with night sweats and unexplained weight loss.", pid)
    assert next_visit["recommended_specialties"] == ["Respiratory"]
    assert "Recent consultations" in next_visit["medical_history_used"]
    assert "molecular" in next_visit["tests"][0]["name"]


def test_guest_claim_and_directory_filters(client, monkeypatch):
    outcome = start(client, "I have mild fatigue and pale skin for two days.")
    cid = outcome["consultation_id"]
    assert "CBC" in outcome["tests"][0]["name"]
    def directory(city, specialty, location, **kwargs):
        assert (city, specialty, location) == ("Lahore", "Primary care", (31.5, 74.3))
        assert kwargs == {"radius": 5, "area": "Gulberg"}
        return {"status": "live", "places": []}
    monkeypatch.setattr(consultations, "doctors", directory)
    assert api(client, f"/consultations/{cid}/nearby-doctors?city=Lahore&lat=31.5&lon=74.3&radius=5&area=Gulberg").status_code == 200
    login(client, "patient")
    pid = api(client, "/profiles").json()[0]["id"]
    assert api(client, f"/consultations/{cid}/save", "POST", json={"profile_id":pid}).json()["saved"]
    api(client, "/auth/logout", "POST")
    assert api(client, f"/consultations/{cid}").status_code == 401


def test_ai_provider_failure_preserves_local_assessment(client, monkeypatch):
    def unavailable(*args):
        raise TimeoutError("provider offline")
    monkeypatch.setattr(assessment, "structured", unavailable)
    outcome = start(client, "Mild runny nose and sore throat for three days.", consent=True)
    assert outcome["status"] == "assessment_complete"
    assert outcome["source"] == "Limited symptom rules"
    assert outcome["primary_possible_condition"]["name"] == "Common cold"


def test_non_emergency_otc_option_and_safety_gates(client, monkeypatch):
    login(client, "patient")
    pid = api(client, "/profiles").json()[0]["id"]
    profile = {"name": "Ali", "date_of_birth": "1995-03-15", "weight_kg": 70, "pregnancy": "not_applicable"}
    assert api(client, f"/profiles/{pid}", "PATCH", json=profile).status_code == 200
    assessment = start(client, "Moderate fever and a headache for two days.", pid)
    cid = assessment["consultation_id"]
    result = api(client, f"/consultations/{cid}/medications", "POST").json()
    assert [item["name"] for item in result["options"]] == ["Paracetamol"]
    monkeypatch.setattr(consultations, "price_lookup", lambda _refresh, ingredients: ([{"ingredient": ingredients[0]}], None))
    assert api(client, f"/consultations/{cid}/medication-prices").json()["listings"] == [{"ingredient": "paracetamol"}]
    api(client, f"/profiles/{pid}", "PATCH", json={**profile, "allergies": "Acetaminophen"})
    assert not api(client, f"/consultations/{cid}/medications", "POST").json()["options"]
    api(client, f"/profiles/{pid}", "PATCH", json={**profile, "allergies": "", "conditions": "Liver disease"})
    assert not api(client, f"/consultations/{cid}/medications", "POST").json()["options"]
    api(client, f"/profiles/{pid}", "PATCH", json={**profile, "allergies": "", "conditions": ""})
    api(client, f"/medications?profile_id={pid}", "POST", json={"name": "Panadol 500 mg"})
    assert not api(client, f"/consultations/{cid}/medications", "POST").json()["options"]


def test_expanded_otc_catalog_and_missing_profile(client):
    assert api(client, "/auth/register", "POST", json={
        "name": "Synthetic adult", "email": "otc@example.test", "password": "SyntheticOnly123",
        "date_of_birth": "1995-03-15",
    }).status_code == 200
    pid = api(client, "/profiles").json()[0]["id"]
    history = {"name": "Ali", "date_of_birth": "1995-03-15", "weight_kg": 70, "conditions": ""}
    api(client, f"/profiles/{pid}", "PATCH", json=history)
    reflux = start(client, "Mild heartburn after meals for two days.", pid)
    endpoint = f'/consultations/{reflux["consultation_id"]}/medications'
    assert api(client, endpoint, "POST").json()["status"] == "needs_information"
    api(client, f"/profiles/{pid}", "PATCH", json={**history, "pregnancy": "not_applicable"})
    for reported, expected in (
        ("Mild heartburn after meals for two days.", "alginate"),
        ("Mild watery stools for one day.", "ors"),
        ("Mild constipation and hard stools for two days.", "macrogol"),
        ("Mild itchy eyes, sneezing and a runny nose for three days. No fever.", "cetirizine"),
    ):
        case = start(client, reported, pid)
        meds = api(client, f'/consultations/{case["consultation_id"]}/medications', "POST").json()
        assert expected in [item["id"] for item in meds["options"]], meds


def test_registration_gender_and_conditional_allergy_details(client):
    registration = {"name": "Synthetic user", "email": "screening@example.test",
                    "password": "SyntheticOnly123", "date_of_birth": "1995-03-15", "gender": "male"}
    assert api(client, "/auth/register", "POST", json={**registration, "has_allergies": True}).status_code == 422
    assert api(client, "/auth/register", "POST", json={**registration, "has_allergies": False}).status_code == 200
    profile = api(client, "/profiles").json()[0]
    assert profile["gender"] == "male" and profile["has_allergies"] is False
    pid = profile["id"]
    endpoint = f"/profiles/{pid}"
    api(client, endpoint, "PATCH", json={"name": profile["name"], "weight_kg": 70})
    assessed = start(client, "Mild fever and headache for two days.", pid)
    meds_url = f'/consultations/{assessed["consultation_id"]}/medications'
    assert api(client, meds_url, "POST").json()["options"][0]["id"] == "paracetamol"
    assert api(client, endpoint, "PATCH", json={"name": profile["name"], "has_allergies": True}).status_code == 422
    assert api(client, endpoint, "PATCH", json={
        "name": profile["name"], "has_allergies": True, "allergies": "Paracetamol",
    }).json()["has_allergies"] is True
    assert api(client, meds_url, "POST").json()["checks"][0]["status"] == "contraindicated"
    profile = api(client, endpoint, "PATCH", json={"name": profile["name"], "has_allergies": False}).json()
    assert profile["has_allergies"] is False and profile["allergies"] == ""
    api(client, endpoint, "PATCH", json={"name": profile["name"], "pregnancy": "pregnant"})
    assert not api(client, meds_url, "POST").json()["options"]


def test_otc_lists_stay_relevant_when_symptoms_overlap(client):
    api(client, "/auth/register", "POST", json={
        "name": "Synthetic patient", "email": "compare@example.test", "password": "SyntheticCompare123!",
        "date_of_birth": "1990-01-01", "gender": "male", "has_allergies": False,
    })
    pid = api(client, "/profiles").json()[0]["id"]
    api(client, f"/profiles/{pid}", "PATCH", json={"name": "Synthetic patient", "weight_kg": 70})
    for symptoms, expected in (
        ("Mild itchy eyes, sneezing, runny nose and headache for three days.",
         {"saline", "cetirizine", "loratadine"}),
        ("Mild constipation with hard stools and a headache for two days.",
         {"macrogol", "ispaghula", "lactulose"}),
        ("Mild heartburn after meals and a headache for two days.", {"alginate"}),
        ("Mild watery stools and a headache for two days.", {"ors"}),
        ("Mild fever for two days.", set()),
        ("Mild fever with a headache for two days.", {"paracetamol"}),
    ):
        result = start(client, symptoms, pid)
        meds = api(client, f'/consultations/{result["consultation_id"]}/medications', "POST")
        assert {row["id"] for row in meds.json()["options"]} == expected


def test_pharmacy_price_uses_the_sellers_retail_unit(monkeypatch):
    from contextlib import contextmanager
    from backend.app import consultation_medication as pharmacy

    page = """
    <script type="application/ld+json">{"@type":"Product","name":"Osmolar ORS Sachet Powder (1 Box = 20 Sachets)",
    "offers":{"price":"19.38"}}</script>
    <h2>Rs. <!-- -->19.38</h2><label>Per Sachet </label>
    """
    prescription = ""

    class Response:
        def raise_for_status(self):
            pass

        def iter_bytes(self):
            yield (page + prescription).encode()

    @contextmanager
    def stream(*args, **kwargs):
        yield Response()

    monkeypatch.setattr(pharmacy.httpx, "stream", stream)
    url = pharmacy.KNOWN_PRODUCTS["ors"][0]
    assert pharmacy.product_price(url, "ors")["pack"] == "1 sachet"
    assert pharmacy.product_price(url, "loratadine") is None
    prescription = "<h3>Requires Prescription (YES/NO)</h3><p>Yes</p>"
    assert pharmacy.product_price(url, "ors") is None


def test_direct_pharmacy_lookup_does_not_require_search_credentials(monkeypatch):
    from backend.app import consultation_medication as pharmacy

    monkeypatch.setenv("SEARCH_PROVIDER", "gemini")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    known_urls = pharmacy.KNOWN_PRODUCTS["paracetamol"]
    monkeypatch.setattr(pharmacy, "product_price", lambda url, ingredient: {"url": url, "ingredient": ingredient})
    try:
        listings, message = pharmacy.price_lookup(refresh=True, ingredients=("paracetamol",))
        assert listings == [{"url": url, "ingredient": "paracetamol"} for url in known_urls]
        assert message is None
    finally:
        pharmacy.cached_prices.cache_clear()


def test_past_medication_relief_matches_symptoms_without_adding_options(client):
    assert login(client, "patient").status_code == 200
    profile = api(client, "/profiles").json()[0]
    pid = profile["id"]
    query = "?profile_id=" + str(pid)
    saved = api(client, "/medications/experience"+query, "POST", json={
        "symptoms": "Sneezing and runny nose", "name": "Synthetic prior medicine", "relief": "some",
    })
    assert saved.status_code == 200
    assert api(client, "/medications/experience"+query, "POST", json={
        "symptoms": "No sneezing. Headache.", "name": "Synthetic unrelated medicine", "relief": "full",
    }).status_code == 200
    matching = start(client, "Mild sneezing and runny nose for three days.", pid)
    result = api(client, f"/consultations/{matching['consultation_id']}/medications", "POST").json()
    assert [item["name"] for item in result["past_relief"]] == ["Synthetic prior medicine"]
    assert result["past_relief"][0]["matched_symptoms"] == ["Runny nose", "Sneezing"]
    assert all(option["name"] != "Synthetic prior medicine" for option in result["options"])
    emergency = start(client, "I cannot breathe and have a runny nose.", pid)
    result = api(client, f"/consultations/{emergency['consultation_id']}/medications", "POST").json()
    assert not result.get("past_relief")
    assert login(client, "doctor").status_code == 200
    assert api(client, "/medications/experience"+query, "POST", json={
        "symptoms": "Sneezing", "name": "Another", "relief": "full",
    }).status_code == 404
