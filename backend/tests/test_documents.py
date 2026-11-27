from datetime import datetime, timedelta, timezone

from backend.app import documents
from backend.tests.test_workflows import api, client, login


def test_document_review_and_thirty_minute_reminders(client, monkeypatch):
    assert login(client, "patient").status_code == 200
    profile = api(client, "/profiles").json()[0]["id"]
    query = "?profile_id=" + str(profile)
    report = api(client, "/documents/analyze" + query, "POST", json={
        "kind": "report", "text": "Example analyte: 12 mg/L 4-10",
    })
    assert report.status_code == 200
    assert "above" in report.json()["findings"][0]["explanation"]
    prescription = api(client, "/documents/analyze" + query, "POST", json={
        "kind": "prescription", "text": "Synthetic medicine | 1 tablet | As written each morning",
    }).json()
    assert prescription["medicines"][0]["dose"] == "1 tablet"
    due = (datetime.now(timezone.utc) + timedelta(minutes=2)).replace(second=0, microsecond=0)
    timestamp = int(due.timestamp())
    day = due.date().isoformat()
    saved = api(client, "/documents/confirm" + query, "POST", json={
        "kind": "prescription", "text": "Synthetic only", "timezone": "UTC",
        "medicines": [{**prescription["medicines"][0], "times": [due.strftime("%H:%M")], "start": day, "end": day}],
    })
    assert saved.status_code == 200, saved.text
    document_id = saved.json()["id"]
    now = timestamp - 1
    monkeypatch.setattr(documents, "now_timestamp", lambda: now)
    check = lambda: api(client, "/documents/reminders/check" + query, "POST").json()
    assert check() == []
    now = timestamp
    assert check()[0]["notify"] is True
    assert check()[0]["notify"] is False
    now += 1799
    assert check()[0]["notify"] is False
    now += 1
    assert check()[0]["notify"] is True
    assert api(client, f"/documents/reminders/{document_id}/0/{timestamp}/done" + query, "POST").status_code == 200
    now += 1800
    assert check() == []
    assert login(client, "doctor").status_code == 200
    assert api(client, f"/documents/{document_id}/prices" + query).status_code == 404


def test_document_ai_opt_in_and_prescription_prices(client, monkeypatch):
    assert login(client, "patient").status_code == 200
    profile = api(client, "/profiles").json()[0]["id"]
    query = "?profile_id=" + str(profile)
    calls = []

    def analyze_with_ai(prompt, data, schema):
        calls.append(data)
        return schema(medicines=[{"name": "Panadol", "dose": "1 tablet", "timing": "Morning"}])

    monkeypatch.setattr(documents, "configured", lambda: True)
    monkeypatch.setattr(documents, "structured", analyze_with_ai)
    body = {"kind": "prescription", "text": "Synthetic prescription only"}
    assert api(client, "/documents/analyze"+query, "POST", json=body).json()["source"] == "Local document review"
    assert not calls
    analysis = api(client, "/documents/analyze"+query, "POST", json={**body, "use_ai": True}).json()
    assert analysis["source"] == "AI-assisted document review"
    assert calls == [{"document": body["text"]}]
    saved = api(client, "/documents/confirm"+query, "POST", json={**body, "medicines": analysis["medicines"]}).json()
    monkeypatch.setattr(documents, "price_lookup", lambda *, ingredients: (
        [{"ingredient": ingredients[0], "seller": "Synthetic pharmacy", "price": "100", "availability": "Listed in stock"}], None))
    result = api(client, f"/documents/{saved['id']}/prices"+query).json()
    assert result["items"] == {"Panadol": "paracetamol"}
    assert result["listings"][0]["availability"] == "Listed in stock"


def test_prescription_upload_returns_only_medicine_fields(client):
    from io import BytesIO
    from reportlab.pdfgen import canvas

    assert login(client, "patient").status_code == 200
    profile = api(client, "/profiles").json()[0]["id"]
    query = "?profile_id=" + str(profile)
    content = BytesIO()
    pdf = canvas.Canvas(content)
    pdf.drawString(70, 700, "Patient: synthetic identity")
    pdf.drawString(70, 675, "Example Medicine 1 tablet every morning")
    pdf.save()
    response = api(client, "/documents/prescription/extract"+query, "POST",
                   files={"file": ("prescription.pdf", content.getvalue(), "application/pdf")})
    assert response.status_code == 200, response.text
    assert response.json()["medicines"] == [{"name": "Example Medicine", "dose": "1 tablet", "timing": "every morning"}]
    assert "synthetic identity" not in response.text
    saved = api(client, "/documents/confirm"+query, "POST", json={
        "kind": "prescription", "medicines": response.json()["medicines"],
    })
    assert saved.status_code == 200
    assert saved.json()["data"]["note"] == ""


def test_report_reads_layout_columns_threshold_flags_and_missing_ranges():
    report = documents.local_report(
        "Patient: 42 years\nHemoglobin | 12.3 | 13.0 to 17.0 | g/dL\n"
        "LDL Cholesterol 120 mg/dL <100\nPlatelet count 173 cells\n"
        "Glucose:145 High mg/dL\nCreatinine 1.0 mg/dL 0.5-1.5 mmol/L"
    )
    rows = {line.test: line for line in report.findings}
    assert "Patient" not in rows
    assert "below" in rows["Hemoglobin"].explanation
    assert "outside" in rows["LDL Cholesterol"].explanation
    assert rows["Platelet count"].reference == ""
    assert "flags this result as high" in rows["Glucose"].explanation
    assert "within" not in rows["Creatinine"].explanation


def test_image_layout_combines_columns_on_the_same_row():
    from types import SimpleNamespace

    result = SimpleNamespace(txts=("Value", "Test", "12", "Hemoglobin", "13-17"),
                             boxes=[[(x,y),(x+10,y),(x+10,y+10),(x,y+10)]
                                    for x,y in [(100,10),(10,11),(100,40),(10,39),(200,41)]])
    assert documents.ocr_lines(result) == "Test\tValue\nHemoglobin\t12\t13-17"


def test_prescription_reader_handles_common_printed_formats():
    result = documents.local_prescription(
        "Patient: Example\n1. Tab. Examplemed 500 mg 1-0-1 for 5 days\n"
        "2. Cap Othermed 250 mg\n1 capsule twice daily\n"
        "Example inhaler 2 puffs at 08:00\n"
        "Diagnosis: Example\n"
    ).model_dump()
    assert result["medicines"] == [
        {"name": "Examplemed 500 mg", "dose": "", "timing": "1-0-1 for 5 days"},
        {"name": "Othermed 250 mg", "dose": "1 capsule", "timing": "twice daily"},
        {"name": "Example inhaler", "dose": "2 puffs", "timing": "at 08:00"},
    ]


def test_bilingual_prescription_table_preserves_six_rows():
    from io import BytesIO
    from reportlab.pdfgen import canvas

    header = ["MEDICINE", "DOSE", "ROUTE", "FREQUENCY", "INSTRUCTION"]
    names = ["ALPHAMED 75 MG TAB", "BETAMED 10 MG TAB", "GAMMAMED 5MG TAB",
             "DELTAMED 75 MG CAP", "EPSILONMED 25 MG TAB", "ZETAMED 40 MG TAB"]
    content = BytesIO()
    pdf = canvas.Canvas(content)
    for index, cell in enumerate(header):
        pdf.drawString((70, 250, 330, 400, 500)[index], 700, cell)
    for index, name in enumerate(names):
        pdf.drawString(70, 680 - index*18, name)
        pdf.drawString(330, 680 - index*18, "PO")
    pdf.save()
    text = documents.read_document(content.getvalue(), column_layout=True)
    rows = documents.local_prescription(text).medicines
    assert [row.name for row in rows] == [name.rsplit(" ", 1)[0] for name in names]
    assert all(not row.dose and not row.timing for row in rows)

    urdu_dose = "\u0627\u06cc\u06a9 \u06af\u0648\u0644\u06cc"
    urdu_timing = "\u0635\u0628\u062d"
    row = documents.local_prescription(
        f"MEDICINE\tDOSE\tROUTE\tFREQUENCY\nALPHAMED 75 MG TAB\t{urdu_dose}\tPO\t{urdu_timing}"
    ).medicines[0]
    assert (row.dose, row.timing) == (urdu_dose, urdu_timing)


def test_prescriptions_appear_in_health_history_without_other_documents(client):
    assert login(client, "patient").status_code == 200
    profile = api(client, "/profiles").json()[0]["id"]
    query = "?profile_id=" + str(profile)
    saved = api(client, "/documents/confirm"+query, "POST", json={
        "kind": "prescription", "medicines": [{"name": "Example medicine", "dose": "1 tablet", "timing": "Morning"}],
    })
    assert saved.status_code == 200
    private_report = api(client, "/documents/confirm"+query, "POST", json={"kind": "report", "text": "Synthetic test"})
    assert private_report.status_code == 200
    history = {entry["id"]:entry for entry in api(client, "/history"+query).json()}
    assert history[saved.json()["id"]]["data"]["medicines"][0]["timing"] == "Morning"
    assert private_report.json()["id"] not in history
    assert login(client, "doctor").status_code == 200
    assert api(client, "/history"+query).status_code == 404


def test_retrying_prescription_save_does_not_create_duplicate(client):
    from uuid import uuid4

    assert login(client, "patient").status_code == 200
    profile = api(client, "/profiles").json()[0]["id"]
    query = "?profile_id=" + str(profile)
    payload = {"request_id": str(uuid4()), "kind": "prescription", "medicines": [
        {"name": "Synthetic prescription", "dose": "1 tablet", "timing": "Morning"},
    ]}
    first = api(client, "/documents/confirm"+query, "POST", json=payload)
    retry = api(client, "/documents/confirm"+query, "POST", json=payload)
    assert first.status_code == retry.status_code == 200
    assert first.json()["id"] == retry.json()["id"]
    assert len(api(client, "/documents"+query).json()) == 1
    payload["medicines"][0]["timing"] = "Evening"
    assert api(client, "/documents/confirm"+query, "POST", json=payload).status_code == 409
