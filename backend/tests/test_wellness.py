from datetime import date

from backend.app.cycle import CycleSettings, prediction, reminder_for
from backend.app import fitness
from backend.tests.test_workflows import api, client, login


def test_calendar_boundaries_and_late_period():
    config = CycleSettings(enabled=True, usual_length=28, bleeding_days=5).model_dump()
    periods = [{"start": "2026-11-12", "end": None}]
    forecast = prediction(periods, config)
    assert (forecast["start"], forecast["end"]) == ("2026-12-10", "2026-12-14")
    for day, stage in [(7, None), (8, "two-days"), (9, "tomorrow"), (10, "today"), (14, "late"), (15, None)]:
        reminder = reminder_for(forecast, config, date(2026, 12, day))
        assert (reminder["stage"] if reminder else None) == stage
    assert periods[0]["end"] is None
    assert reminder_for(forecast, {**config, "enabled": False}, date(2026, 12, 10)) is None
    assert reminder_for(forecast, {**config, "dismissed": forecast["start"]}, date(2026, 12, 10)) is None


def test_irregular_cycles_get_wider_range():
    starts = ["2026-01-01", "2026-01-26", "2026-03-02", "2026-03-29"]
    config = CycleSettings(enabled=True, usual_length=28, irregular=True).model_dump()
    estimate = prediction([{"start": value} for value in starts], config)
    assert estimate["start"] == "2026-04-25"
    assert estimate["earliest"] == "2026-04-15"
    assert estimate["latest"] == "2026-05-05"


def test_cycle_and_exercise_api(client, monkeypatch):
    assert login(client, "patient").status_code == 200
    profile = api(client, "/profiles").json()[0]["id"]
    monkeypatch.setattr(fitness, "local_day", lambda _: date(2026, 12, 7))
    monkeypatch.setattr("backend.app.cycle.local_day", lambda _: date(2026, 12, 7))
    query = f"?profile_id={profile}"
    assert api(client, "/cycle/profile"+query, "PATCH", json={"enabled": True, "usual_length": 28}).status_code == 200
    assert api(client, "/cycle/period"+query, "PUT", json={"start": "2026-12-08"}).status_code == 422
    assert api(client, "/cycle/period"+query, "PUT", json={"start": "2026-11-12", "end": "2026-11-16"}).status_code == 200
    assert api(client, "/cycle"+query).json()["prediction"]["start"] == "2026-12-10"
    monkeypatch.setattr(fitness, "configured", lambda: True)
    monkeypatch.setattr(fitness, "structured", lambda *args: fitness.Week(days=[
        {"exercise": "curl", "reason": "Matched to strength goals"} for _ in range(5)
    ]+ [{"exercise": "rest", "reason": "Rest"}]*2))
    fitness_profile = {"goals": ["Strength"], "level": "Beginner", "location": "Home", "equipment": ["dumbbells"],
                       "schedule": [{"busy_start": "09:00", "busy_end": "17:00", "start": "18:00", "minutes": 30}]*7}
    assert api(client, "/fitness/profile"+query, "PUT", json=fitness_profile).status_code == 200
    # Isolate historical demo medical flags from the workout planning branch.
    original_safety = fitness.safety
    monkeypatch.setattr(fitness, "safety", lambda *args, **kwargs: ("normal", "Test"))
    plan = api(client, "/exercise/generate"+query, "POST")
    assert plan.status_code == 200, plan.text
    assert len(plan.json()["days"]) == 7
    assert plan.json()["days"][0]["exercise"] == "curl"
    assert api(client, "/exercise/generate"+query, "POST").json()["version"] == plan.json()["version"]
    exercise = {"date": "2026-12-07", "exercise": "curl"}
    assert api(client, "/exercise/start"+query, "POST", json=exercise).status_code == 409
    assert api(client, "/exercise/readiness"+query, "POST", json={"energy": 8, "sleep": 8, "pain": 0, "minutes": 20}).status_code == 200
    assert api(client, "/exercise/start"+query, "POST", json=exercise).json()["minutes"] == 20
    assert api(client, "/exercise/complete"+query, "POST", json={**exercise, "status": "completed", "minutes": 15, "difficulty": 4}).status_code == 200
    revised = api(client, "/exercise/generate"+query+"&refresh=true", "POST").json()
    assert revised["days"][0] == plan.json()["days"][0]
    assert api(client, "/exercise/current"+query).json()["logs"][0]["minutes"] == 15
    monkeypatch.setattr(fitness, "safety", original_safety)
    assert api(client, "/cycle/symptoms"+query, "PUT", json={"date": "2026-12-07", "pain": 9, "bleeding": "unusually heavy", "fatigue": 8, "dizziness": True}).status_code == 200
    ready = api(client, "/exercise/readiness"+query, "POST", json={"energy": 9, "sleep": 8, "pain": 0, "minutes": 30}).json()
    assert ready["limit"] == 0
    assert "urgent" in ready["reason"]
    assert api(client, "/diet/generate"+query, "POST").status_code == 409
    assert api(client, "/cycle/profile"+query, "PATCH", json={"enabled": False}).status_code == 200
    assert api(client, "/dashboard/reminders"+query).json() is None
    assert api(client, "/cycle"+query).json()["periods"]
    assert login(client, "doctor").status_code == 200
    assert api(client, "/cycle"+query).status_code == 404


def test_schedule_rejects_conflicting_time():
    slot = fitness.Slot(busy_start="09:00", busy_end="18:00", start="16:00", minutes=30)
    profile = fitness.Fitness(goals=["Fitness"], level="Beginner", location="Home", schedule=[slot]*7)
    assert fitness.available_slot(slot, profile) == (18*60, 30)
    assert fitness.available_slot(fitness.Slot(start="02:00"), profile) == (7*60, 25)


def test_yesterday_night_shift_cannot_overlap_today_workout():
    night = fitness.Slot(busy_start="22:00", busy_end="06:00")
    morning = fitness.Slot(start="05:00")
    schedule = [night, morning] + [fitness.Slot() for _ in range(5)]
    profile = fitness.Fitness(goals=["Fitness"], level="Beginner", location="Home",
                              sleep="08:00", wake="15:00", commute=30, schedule=schedule)
    assert fitness.available_slot(morning, profile, weekday=1) == (390, 25)


def test_adaptive_meals_preserve_logged_slots(client):
    response = api(client, "/auth/register", "POST", json={
        "name": "Synthetic Meal Test", "email": "adaptive@example.test",
        "password": "SyntheticOnly123!", "age": 26, "gender": "female", "has_allergies": False,
    })
    assert response.status_code == 200
    query = "?profile_id=" + str(api(client, "/profiles").json()[0]["id"])
    original = api(client, "/diet/generate"+query+"&vegetarian=true", "POST").json()
    logged = api(client, f"/diet/{original['id']}/log-meal"+query+"&day=1&meal=lunch", "POST")
    assert logged.status_code == 200
    cycle = api(client, "/cycle/profile"+query, "PATCH", json={"enabled": True}).json()
    assert api(client, "/cycle/symptoms"+query, "PUT", json={
        "date": cycle["today"], "pain": 2, "fatigue": 3, "bleeding": "light", "symptoms": ["nausea"],
    }).status_code == 200
    adapted = api(client, "/diet/generate"+query+"&adapt=true", "POST").json()
    assert adapted["data"]["vegetarian"]
    assert adapted["data"]["days"][0]["lunch"] == original["data"]["days"][0]["lunch"]
    assert api(client, "/diet/generate"+query+"&adapt=true", "POST").json()["id"] == adapted["id"]


def test_one_period_start_has_provisional_dashboard_reminder():
    config = CycleSettings(enabled=True).model_dump()
    estimate = prediction([{"start": "2026-11-12", "end": None}], config)
    assert estimate["assumed_length"]
    assert estimate["start"] == "2026-12-10"
    assert reminder_for(estimate, config, date(2026, 12, 7)) is None
    assert reminder_for(estimate, config, date(2026, 12, 8)) == {
        "id": "2026-12-10", "stage": "two-days", "discreet": False, "provisional": True,
    }


def test_completed_cycle_schedules_next_monthly_check_in(client, monkeypatch):
    assert login(client, "patient").status_code == 200
    query = "?profile_id=" + str(api(client, "/profiles").json()[0]["id"])
    day = date(2026, 11, 18)
    monkeypatch.setattr("backend.app.cycle.local_day", lambda _: day)
    assert api(client, "/cycle/profile"+query, "PATCH", json={"enabled": True}).status_code == 200
    summary = {"pain": 3, "fatigue": 4, "bleeding": "moderate", "symptoms": ["cramps"]}
    first = api(client, "/cycle/period"+query, "PUT", json={
        "start": "2026-11-12", "end": "2026-11-16", "summary": summary,
    }).json()
    assert first["periods"][0]["summary"]["pain"] == 3
    assert first["review"] is None
    assert first["projections"][0] == {"start": "2026-12-10", "end": "2026-12-14", "reminder_start": "2026-12-08"}
    assert first["projections"][1] == {"start": "2027-01-07", "end": "2027-01-11", "reminder_start": "2027-01-05"}
    day = date(2026, 12, 14)
    assert api(client, "/cycle"+query).json()["review"] is None
    day = date(2026, 12, 15)
    assert api(client, "/dashboard/reminders"+query).json()["stage"] == "review"
    updated = api(client, "/cycle/period"+query, "PUT", json={
        "start": "2026-12-11", "end": "2026-12-15", "summary": {**summary, "pain": 2},
    }).json()
    assert len(updated["periods"]) == 2
    assert updated["review"] is None
    assert updated["prediction"]["start"] == "2027-01-09"
    assert updated["periods"][0]["summary"]["pain"] == 2
    assert updated["periods"][1]["summary"]["pain"] == 3


def test_period_ranges_include_the_next_month():
    from backend.app.cycle import period_on_day, projected_periods

    config = CycleSettings(enabled=True, usual_length=31).model_dump()
    confirmed = {"start": "2026-11-28", "end": "2026-12-03"}
    assert period_on_day([confirmed], date(2026, 12, 1), 6) == confirmed
    assert period_on_day([confirmed], date(2026, 12, 3), 6) == confirmed
    assert period_on_day([confirmed], date(2026, 12, 4), 6) is None
    estimate = prediction([confirmed], config)
    assert estimate["bleeding_days"] == 6
    assert projected_periods(estimate)[0] == {
        "start": "2026-12-29", "end": "2027-01-03", "reminder_start": "2026-12-27",
    }


def test_profile_estimate_and_stale_open_period(client, monkeypatch):
    assert login(client, "patient").status_code == 200
    profile = api(client, "/profiles").json()[0]
    query = "?profile_id=" + str(profile["id"])
    day = date(2026, 12, 8)
    monkeypatch.setattr("backend.app.cycle.local_day", lambda _: day)
    patched = api(client, "/profiles/"+str(profile["id"]), "PATCH", json={
        "name": profile["name"], "gender": "female", "has_periods": True, "expected_period_date": "2026-12-10",
    })
    assert patched.status_code == 200
    assert api(client, "/cycle/profile"+query, "PATCH", json={"enabled": True}).status_code == 200
    state = api(client, "/cycle"+query).json()
    assert state["periods"] == []
    assert state["projections"] == [{"start": "2026-12-10", "end": "2026-12-14", "reminder_start": "2026-12-08"}]
    assert state["reminder"]["stage"] == "two-days"
    day = date(2026, 12, 10)
    assert api(client, "/cycle/period"+query, "PUT", json={"start": "2026-12-10"}).json()["current_period"]
    day = date(2026, 12, 17)
    stale = api(client, "/cycle"+query).json()
    assert stale["current_period"] is None
    assert stale["active"]["end"] is None
    assert stale["reminder"]["stage"] == "review"


def test_adjusted_november_range_does_not_mark_december_first(client, monkeypatch):
    assert login(client, "patient").status_code == 200
    query = "?profile_id=" + str(api(client, "/profiles").json()[0]["id"])
    monkeypatch.setattr("backend.app.cycle.local_day", lambda _: date(2026, 11, 23))
    assert api(client, "/cycle/profile"+query, "PATCH", json={"enabled": True}).status_code == 200
    original = api(client, "/cycle/period"+query, "PUT", json={
        "start": "2026-10-29", "end": "2026-11-03",
    }).json()
    assert original["projections"][0]["end"] == "2026-12-01"
    changed = api(client, "/cycle/expected-range"+query, "PUT", json={
        "start": "2026-11-24", "end": "2026-11-30",
    }).json()
    assert changed["projections"][0] == {"start": "2026-11-24", "end": "2026-11-30", "reminder_start": "2026-11-22"}
    assert not any(row["start"] <= "2026-12-01" <= row["end"] for row in changed["projections"])
    assert changed["periods"] == original["periods"]
    assert changed["reminder"]["stage"] == "tomorrow"
    reverted = api(client, "/cycle/expected-range"+query, "PUT").json()
    assert reverted["projections"] == original["projections"]


def test_seven_day_plan_starts_today_and_respects_weekday_routine(client, monkeypatch):
    registered = api(client, "/auth/register", "POST", json={
        "name": "Synthetic Exercise Test", "email": "fitness@example.test",
        "password": "SyntheticOnly123!", "age": 26, "gender": "male", "has_allergies": False,
    })
    assert registered.status_code == 200
    profile = api(client, "/profiles").json()[0]
    query = "?profile_id=" + str(profile["id"])
    monkeypatch.setattr(fitness, "local_day", lambda _: date(2026, 12, 4))
    monkeypatch.setattr(fitness, "configured", lambda: False)
    schedule = [{"start": "18:00", "minutes": 25} for _ in range(7)]
    schedule[4] = {"start": "16:00", "busy_start": "08:00", "busy_end": "18:00", "minutes": 20}
    schedule[5] = {"rest": True}
    data = {"goals": ["Strength"], "level": "Beginner", "location": "Home", "schedule": schedule}
    assert api(client, "/fitness/profile"+query, "PUT", json=data).status_code == 200
    plan = api(client, "/exercise/generate"+query, "POST").json()
    assert plan["source"].startswith("Local plan")
    assert len(plan["days"]) == 7
    assert (plan["week_start"], plan["week_end"]) == ("2026-12-04", "2026-12-10")
    assert (plan["days"][0]["time"], plan["days"][0]["minutes"], plan["days"][0]["exercise"]) == ("18:00", 20, "wall")
    assert plan["days"][1]["exercise"] == "rest"
    assert any(day["minutes"] for day in plan["days"][2:])
    updated = api(client, "/profiles/"+str(profile["id"]), "PATCH", json={
        "name": profile["name"], "confirmed_conditions": "Recent knee injury",
    })
    assert updated.status_code == 200
    restricted = api(client, "/exercise/generate"+query, "POST").json()
    assert all(day["minutes"] == 0 for day in restricted["days"])


def test_exercise_safety_does_not_treat_negative_answers_as_injuries(client, monkeypatch):
    assert login(client, "patient").status_code == 200
    profile = api(client, "/profiles").json()[0]
    query = "?profile_id=" + str(profile["id"])
    monkeypatch.setattr(fitness, "configured", lambda: False)
    data = {
        "goals": ["Strength"], "level": "Beginner", "location": "Home",
        "limitations": "No, I don't have any injuries.", "schedule": [{"minutes": 25}]*7,
    }
    assert api(client, "/fitness/profile"+query, "PUT", json=data).status_code == 200
    plan = api(client, "/exercise/generate"+query, "POST").json()
    days = [day for day in plan["days"] if day["minutes"]]
    assert days
    assert all(day["minutes"] <= 10 and day["exercise"] not in {"wall", "curl"} for day in days)
    assert "Type 2 diabetes" in plan["adjustment_reason"]
    data["limitations"] = "No, I don't have any restrictions. Recent knee injury."
    assert api(client, "/fitness/profile"+query, "PUT", json=data).status_code == 200
    restricted = api(client, "/exercise/generate"+query, "POST").json()
    assert all(day["minutes"] == 0 for day in restricted["days"])
