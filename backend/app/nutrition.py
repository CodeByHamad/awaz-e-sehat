from collections import Counter
from dataclasses import dataclass
import re

from pydantic import BaseModel, Field

from .ai_provider import configured, provider_failure, structured

SLOTS = ("breakfast", "lunch", "dinner")
DIABETES_REFERENCE = "https://diabetes.org/food-nutrition/eating-healthy"


@dataclass(frozen=True)
class Meal:
    id: str
    slot: str
    name: str
    ingredients: tuple[str, ...]
    budget: bool = True

    @property
    def contains_meat(self):
        return bool({"chicken", "fish", "beef"} & set(self.ingredients))


MEALS = (
    Meal("b-oats", "breakfast", "Oats with banana", ("oats", "banana")),
    Meal("b-chilla", "breakfast", "Besan chilla", ("chickpea flour", "tomato", "onion")),
    Meal("b-apple", "breakfast", "Plain yogurt and apple", ("milk", "apple")),
    Meal("b-omelette", "breakfast", "Vegetable omelette", ("egg", "tomato", "spinach")),
    Meal("b-chana", "breakfast", "Chickpeas and sliced tomato", ("chickpeas", "tomato", "lemon")),
    Meal("b-yogurt", "breakfast", "Fruit and plain yogurt", ("apple", "pear", "milk")),
    Meal("b-pear", "breakfast", "Oats and pear", ("oats", "pear")),
    Meal("b-moong", "breakfast", "Moong dal chilla with cucumber", ("lentils", "cucumber", "onion")),
    Meal("b-potato", "breakfast", "Potato and spinach breakfast bowl", ("potato", "spinach", "onion")),
    Meal("b-roti", "breakfast", "Whole-wheat roti with egg bhurji", ("wheat", "egg", "tomato", "onion")),
    Meal("b-corn", "breakfast", "Warm corn with tomato and lemon", ("corn", "tomato", "lemon")),
    Meal("b-tofu", "breakfast", "Tofu and bell-pepper scramble", ("soy", "bell pepper", "onion"), False),
    Meal("l-masoor", "lunch", "Masoor dal and roti", ("lentils", "wheat", "tomato", "onion")),
    Meal("l-chana", "lunch", "Chana and cucumber salad", ("chickpeas", "cucumber", "tomato", "lemon")),
    Meal("l-pulao", "lunch", "Vegetable pulao", ("rice", "peas", "carrot", "onion")),
    Meal("l-bhindi", "lunch", "Bhindi and roti", ("okra", "wheat", "tomato", "onion")),
    Meal("l-potato", "lunch", "Potato and pea curry", ("potato", "peas", "tomato", "onion")),
    Meal("l-bean", "lunch", "Mixed bean salad", ("kidney beans", "chickpeas", "cucumber", "lemon")),
    Meal("l-moong", "lunch", "Moong dal with rice", ("lentils", "rice", "onion")),
    Meal("l-lauki", "lunch", "Lauki and chana dal with roti", ("bottle gourd", "chickpeas", "wheat", "tomato")),
    Meal("l-tofu", "lunch", "Tofu with cabbage and rice", ("soy", "cabbage", "rice", "onion"), False),
    Meal("l-egg", "lunch", "Egg curry with chickpea salad", ("egg", "chickpeas", "tomato", "onion")),
    Meal("l-chicken", "lunch", "Grilled chicken, roti and cucumber salad", ("chicken", "wheat", "cucumber", "lemon")),
    Meal("l-fish", "lunch", "Baked fish with rice and green beans", ("fish", "rice", "green beans", "lemon"), False),
    Meal("l-keema", "lunch", "Lean beef keema with peas and roti", ("beef", "peas", "wheat", "tomato"), False),
    Meal("l-chicken-dal", "lunch", "Chicken and masoor dal bowl", ("chicken", "lentils", "spinach", "tomato")),
    Meal("d-rice", "dinner", "Mixed vegetables and rice", ("rice", "cabbage", "carrot", "peas")),
    Meal("d-moong", "dinner", "Moong dal and roti", ("lentils", "wheat", "tomato", "onion")),
    Meal("d-chickpea", "dinner", "Chickpea stew", ("chickpeas", "tomato", "carrot", "onion")),
    Meal("d-spinach", "dinner", "Masoor dal with spinach", ("lentils", "spinach", "onion")),
    Meal("d-palak", "dinner", "Spinach with rice", ("spinach", "rice", "onion")),
    Meal("d-soup", "dinner", "Vegetable soup and roti", ("carrot", "potato", "cabbage", "wheat")),
    Meal("d-stew", "dinner", "Mixed vegetable stew", ("bottle gourd", "carrot", "peas", "tomato")),
    Meal("d-rajma", "dinner", "Rajma with cucumber and brown rice", ("kidney beans", "cucumber", "brown rice", "tomato")),
    Meal("d-khichri", "dinner", "Moong khichri with green beans", ("lentils", "rice", "green beans", "carrot")),
    Meal("d-paneer", "dinner", "Palak paneer with whole-wheat roti", ("milk", "spinach", "wheat", "onion"), False),
    Meal("d-chicken", "dinner", "Chicken tikka with green beans and roti", ("chicken", "green beans", "wheat", "lemon")),
    Meal("d-fish", "dinner", "Fish and spinach with brown rice", ("fish", "spinach", "brown rice", "lemon"), False),
    Meal("d-vegetable-chicken", "dinner", "Chicken and vegetable stew", ("chicken", "carrot", "peas", "onion")),
    Meal("d-beef", "dinner", "Lean beef and cabbage with rice", ("beef", "cabbage", "rice", "onion"), False),
    Meal("d-chicken-bottle", "dinner", "Chicken and lauki with roti", ("chicken", "bottle gourd", "wheat", "tomato")),
    Meal("d-fish-vegetable", "dinner", "Baked fish with carrots and potatoes", ("fish", "carrot", "potato", "lemon"), False),
)
BY_ID = {meal.id: meal for meal in MEALS}
BY_NAME = {meal.name: meal for meal in MEALS}
GROUPS = {
    "milk|dairy|lactose|yog[uh]+rt|paneer|cheese|doodh": {"milk"},
    "eggs?|anda": {"egg"},
    "wheat|gluten|atta|gandum|celiac|coeliac": {"wheat", "oats"},
    "oats?|jau": {"oats"},
    "soya?|tofu": {"soy"},
    "fish|seafood|shellfish|machli|prawns?|shrimps?": {"fish"},
    "chicken|murgh": {"chicken"},
    "beef|red meat": {"beef"},
    "chickpeas?|chana|besan|gram flour": {"chickpeas", "chickpea flour"},
    "lentils?|masoor|moong": {"lentils"},
    "legumes?|pulses?|beans?": {"chickpeas", "chickpea flour", "lentils", "kidney beans", "green beans", "soy", "peas"},
    "peanuts?|tree nuts?|almonds?|walnuts?|cashews?|sesame|til|mustard": set(),
}
GROUPS.update({re.escape(item): {item} for meal in MEALS for item in meal.ingredients if item != "milk"})
NO_ALLERGIES = re.compile(r"^(?:none|no(?: known)?(?: food)? allerg(?:y|ies)|n/?a|nil|no)[.!]?$", re.I)

VEGETABLES = {"cabbage", "carrot", "cucumber", "spinach", "okra", "bottle gourd", "green beans", "tomato", "bell pepper"}
PROTEINS = {"chicken", "fish", "egg", "soy", "lentils", "chickpeas", "kidney beans", "chickpea flour"}
STARCHES = {"rice", "brown rice", "wheat", "potato", "corn", "oats"}


def exclusions(profile):
    blocked = set()
    unknown = False
    for key in ("allergies", "food_allergies"):
        value = str(profile.get(key) or "").strip()
        if not value or NO_ALLERGIES.fullmatch(value):
            continue
        for part in re.split(r"[,;/\n]|\band\b", value.lower()):
            part = part.strip()
            if not part or NO_ALLERGIES.fullmatch(part):
                continue
            recognised = False
            for term, foods in GROUPS.items():
                if re.search(r"\b(?:" + term + r")\b", part):
                    recognised = True
                    blocked.update(foods)
            unknown |= key == "food_allergies" and not recognised
    return blocked, unknown


def nutrition_context(profile, context):
    conditions = f'{profile.get("confirmed_conditions") or ""} {profile.get("conditions") or ""}'.lower()
    symptoms = set(context.get("recent_symptoms", []))
    return {
        "diabetes_recorded": bool(re.search(r"\b(?:diabetes|diabetic|prediabetes)\b", conditions)),
        "budget_conscious": bool(re.search(r"\b(?:low|tight|budget|cheap|affordable)\b", str(profile.get("dietary_budget") or ""), re.I)),
        "soft_texture_preference": "Sore throat" in symptoms,
        "clinical_diet_review": bool(re.search(r"\b(?:ckd|dialysis|renal diet|kidney disease)\b", conditions)),
        "clinician_instructions_on_file": bool(profile.get("clinician_instructions")),
        "cycle_comfort_meals": bool(set(context.get("local_cycle_preferences", {}).get("symptoms", [])) & {"bloating", "nausea"}),
        "planned_activity_minutes": context.get("planned_activity_minutes", 0),
    }


def eligible_meals(profile, vegetarian):
    blocked, unknown = exclusions(profile)
    if vegetarian and str(profile.get("diet") or "").lower().startswith("vegan"):
        blocked.add("milk")
    return [meal for meal in MEALS if (not vegetarian or (not meal.contains_meat and "egg" not in meal.ingredients))
            and not blocked.intersection(meal.ingredients)] if not unknown else []


def shopping_for(days):
    return sorted({ingredient for day in days for slot in SLOTS
                   if day.get(slot) in BY_NAME for ingredient in BY_NAME[day[slot]].ingredients})


def counts_for(prior_plans):
    return Counter(day.get(slot) for plan in prior_plans for day in plan.get("days", []) for slot in SLOTS)


def preference(meal, health):
    ingredients = set(meal.ingredients)
    score = 0
    if health["diabetes_recorded"]:
        score += 3*bool(ingredients & VEGETABLES) + 2*bool(ingredients & PROTEINS)
        score -= 3*bool(ingredients & STARCHES and not ingredients & PROTEINS)
    if health["budget_conscious"] and meal.budget:
        score += 2
    if (health["soft_texture_preference"] or health["cycle_comfort_meals"]) and re.search(r"\b(?:soup|stew|khichri|oats|dal)\b", meal.name, re.I):
        score += 1
    return score


class PlannedDay(BaseModel):
    breakfast: str
    lunch: str
    dinner: str


class AIWeek(BaseModel):
    days: list[PlannedDay] = Field(min_length=7, max_length=7)


def plan_meals(profile, vegetarian, prior_plans, context, use_ai=False):
    health = nutrition_context(profile, context)
    _, unknown_allergy = exclusions(profile)
    catalog = eligible_meals(profile, vegetarian)
    buckets = {slot: [entry for entry in catalog if entry.slot == slot] for slot in SLOTS}
    recent = prior_plans[0].get("days", []) if prior_plans else []
    counts = counts_for(prior_plans[:3])
    notes = []
    empty = {"days": [], "shopping": [], "source": "Profile review", "notes": notes,
             "note": "Check labels and ingredients, especially for food allergies."}
    if unknown_allergy:
        notes.append("A food allergy in this profile could not be matched. Review the exact ingredient with a clinician or dietitian before relying on a plan.")
        return empty
    if health["clinical_diet_review"]:
        notes.append("The recorded kidney condition can change dietary needs. Ask your renal care team for a plan tailored to your results and treatment.")
        return empty
    if not all(buckets.values()):
        notes.append("There are too few meal ideas that fit the current food restrictions to build a full week.")
        return empty

    used = Counter()
    days = []
    for day in range(7):
        chosen = {"day": day+1}
        for slot in SLOTS:
            pool = buckets[slot]
            if not vegetarian and (slot == "dinner" if day % 2 == 0 else slot == "lunch"):
                pool = [meal for meal in pool if meal.contains_meat] or pool
            previous = recent[day].get(slot) if day < len(recent) else None
            meal = min(pool, key=lambda m: (
                used[m.name], m.name == previous, counts[m.name]-preference(m, health), m.id
            ))
            chosen[slot] = meal.name
            used[meal.name] += 1
        days.append(chosen)

    source = "Profile and previous-plan matching"
    if use_ai and configured():
        try:
            result = structured(
                "Select seven days of meals from the supplied eligible IDs. Return only JSON days with breakfast, lunch and dinner IDs. "
                "Respect each slot, avoid repeats in the previous week, favour variety, and consider the health preferences. "
                "Use the proposed plan as your baseline. Do not add meals, prescribe a diet, or change the requested diet type.",
                {"vegetarian": vegetarian, "health_preferences": {key: value for key, value in health.items() if key != "cycle_comfort_meals"},
                 "opted_in_cycle_preferences": context.get("cycle_preferences", {}),
                 "previous_week": [{slot: BY_NAME[row[slot]].id for slot in SLOTS if row.get(slot) in BY_NAME}
                                   for row in recent],
                 "eligible_meals": [{"id": meal.id, "slot": meal.slot, "name": meal.name} for meal in catalog],
                 "baseline": [{slot: BY_NAME[row[slot]].id for slot in SLOTS} for row in days]}, AIWeek)
            if result:
                allowed = {meal.id for meal in catalog}
                selected = [{slot: BY_ID.get(getattr(row, slot)) for slot in SLOTS} for row in result.days]
                if all(m and m.id in allowed and m.slot == slot
                       for row in selected for slot, m in row.items()):
                    proposed = [{"day": i+1, **{slot: meal.name for slot, meal in row.items()}}
                                for i, row in enumerate(selected)]
                    distinct = lambda rows: sum(len({row[slot] for row in rows}) for slot in SLOTS)
                    overlap = lambda rows: sum(row[slot] == old.get(slot) for row, old in zip(rows, recent) for slot in SLOTS)
                    meat_days = lambda rows: sum(any(BY_NAME[row[slot]].contains_meat for slot in SLOTS) for row in rows)
                    if (distinct(proposed) >= distinct(days) and overlap(proposed) <= overlap(days)
                            and meat_days(proposed) >= meat_days(days)):
                        days, source = proposed, "AI-assisted meal selection"
            if source != "AI-assisted meal selection":
                notes.append("The AI suggestions could not be used. This week was prepared using eligible meals and your plan history.")
        except Exception as error:
            notes.append(provider_failure("diet_planner", error) + " Your week was prepared locally.")
    elif use_ai:
        notes.append("AI meal selection is not configured. Your week was prepared from your profile and saved plans.")
    if health["diabetes_recorded"]:
        notes.append("For the recorded diabetes history, use a balanced plate with non-starchy vegetables, protein and a portion of carbohydrates. Follow your own care team's advice.")
    if health["cycle_comfort_meals"]:
        notes.append("Your symptom journal was considered when ranking simpler, familiar meals. Choose foods you tolerate comfortably.")
    if health["clinician_instructions_on_file"]:
        notes.append("Follow the clinician instructions in your profile when choosing portions or substitutions.")
    if not vegetarian and not any(meal.contains_meat for meal in catalog):
        notes.append("The eligible catalog contains no meat or fish options for the recorded restrictions.")
    return {"days": days, "shopping": shopping_for(days), "source": source, "notes": notes,
            "note": empty["note"], "reference": DIABETES_REFERENCE if health["diabetes_recorded"] else None}
