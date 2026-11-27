from datetime import date, datetime, timezone, timedelta

PKT = timezone(timedelta(hours=5))


def today():
    return datetime.now(PKT).date()


def validate_birth_date(value):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Use YYYY-MM-DD.")
    birth = date.fromisoformat(value)
    if value != birth.isoformat() or birth > today():
        raise ValueError("Provide a valid birth date in YYYY-MM-DD.")
    return birth


def age_on(birth, day=None):
    if not birth:
        return None
    day = day or today()
    try:
        birth = date.fromisoformat(birth) if isinstance(birth, str) else birth
        if birth > day:
            return None
        # A leap-day birthday is observed on March 1 in non-leap years.
        return day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day))
    except (ValueError, TypeError):
        return None


def age_fields(profile):
    birth = profile.details.get("date_of_birth") if profile else None
    age = age_on(birth)
    return {"age": age, "birth_date_needed": age is None}
