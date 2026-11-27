import io
import logging
import os
import html
import json
import math
import re
from functools import lru_cache
from time import time
from xml.sax.saxutils import escape

import httpx
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate
from .public_directory import approximate_city, nearby_osm
from .specialties import SPECIALTIES

log = logging.getLogger(__name__)

MEALS = [
    ("Oats with banana", "Masoor dal and roti", "Mixed vegetables and rice", ["oats", "banana", "lentil", "wheat", "rice"]),
    ("Besan chilla", "Chana and cucumber salad", "Moong dal and roti", ["chickpea", "cucumber", "lentil", "wheat"]),
    ("Plain yogurt and apple", "Vegetable pulao", "Chickpea stew", ["milk", "apple", "rice", "chickpea"]),
    ("Vegetable omelette", "Bhindi and roti", "Masoor dal with spinach", ["egg", "okra", "wheat", "lentil"]),
    ("Chickpeas and sliced tomato", "Potato and pea curry", "Spinach with rice", ["chickpea", "tomato", "potato", "pea", "rice"]),
    ("Fruit and plain yogurt", "Mixed bean salad", "Vegetable soup and roti", ["milk", "fruit", "bean", "wheat"]),
    ("Oats and pear", "Moong dal with rice", "Mixed vegetable stew", ["oats", "pear", "lentil", "rice"]),
]


def meal_plan(allergies, vegetarian):
    reported = allergies.lower()
    aliases = {"milk": ("milk", "dairy", "lactose"), "wheat": ("wheat", "gluten"),
               "egg": ("egg",), "chickpea": ("chickpea", "gram", "chana"),
               "lentil": ("lentil", "dal")}
    rows = [meal for meal in MEALS if not (vegetarian and "egg" in meal[3])
            and not any(any(term in reported for term in aliases.get(item, (item,))) for item in meal[3])]
    if not rows:
        return {"days": [], "shopping": [], "note": "No template matches the recorded restrictions."}
    return {"days": [dict(day=i+1, breakfast=row[0], lunch=row[1], dinner=row[2])
                     for i in range(7) for row in [rows[i % len(rows)]]],
            "shopping": sorted({ingredient for row in rows for ingredient in row[3]}),
            "note": "Meal ideas only. Check ingredients against all restrictions and consult a dietitian for condition-specific advice."}


def medication_check(name, allergies, medications):
    candidate = name.strip().lower()
    penicillins = {"amoxicillin", "ampicillin", "penicillin", "co-amoxiclav", "augmentin"}
    alerts = []
    if candidate and (candidate in allergies.lower() or ("penicillin" in allergies.lower() and candidate in penicillins)):
        alerts.append("Possible match to a recorded allergy. Ask a pharmacist or clinician before taking it.")
    aliases = {"acetaminophen": "paracetamol", "panadol": "paracetamol"}
    ingredient = aliases.get(candidate, candidate)
    if any(aliases.get(item.strip().lower(), item.strip().lower()) == ingredient for item in medications):
        alerts.append("Possible duplicate ingredient in the medication list.")
    return {"alerts": alerts, "note": "Limited screening. Ask a pharmacist about interactions, contraindications and safe use."}


def marham_doctors(city, specialty):
    try:
        return cached_marham(city, specialty, int(time()) // 300)
    except httpx.HTTPError as error:
        log.warning("directory_provider_error provider=marham error_type=%s", type(error).__name__)
        return []


@lru_cache(maxsize=48)
def cached_marham(city, specialty, _window):
    slug = SPECIALTIES[specialty][2]
    city_slug = re.sub(r"[^a-z0-9]+", "-", (city or "").lower()).strip("-")
    if not city_slug or not slug:
        return []
    path = f"/doctors/{city_slug}/{slug}"
    origin = "https://www.marham.pk"
    with httpx.stream("GET", origin + path, timeout=8) as response:
        response.raise_for_status()
        content = bytearray()
        for chunk in response.iter_bytes():
            content.extend(chunk)
            if len(content) > 8_000_000:
                return []
    return parse_marham(content.decode("utf-8", "replace"), origin, path)


def parse_marham(markup, origin, path):
    profile_pattern = re.escape(path) + r"/[a-z0-9-]+"
    pattern = r'<a\b[^>]*href="(?:' + re.escape(origin) + r')?(' + profile_pattern + r')"[^>]*>\s*(?:<h3[^>]*>\s*)?([^<]+)'
    matches = {}
    for script in re.findall(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', markup, re.I | re.S):
        try:
            entry = json.loads(script)
        except ValueError:
            continue
        if not isinstance(entry, dict) or entry.get("@type") != "Physician":
            continue
        url, name = entry.get("url"), entry.get("name")
        if isinstance(url, str) and isinstance(name, str) and re.fullmatch(re.escape(origin)+profile_pattern, url, re.I):
            matches[url] = {"displayName": {"text": name}, "profileUrl": url}
    for url, name in re.findall(pattern, markup, re.I):
        label = html.unescape(name).strip()
        if label:
            matches.setdefault(origin+url, {"displayName": {"text": label}, "profileUrl": origin+url})
    return list(matches.values())


def doctors(city, specialty, location=None, *, radius=10, area=""):
    key = os.getenv("GOOGLE_PLACES_API_KEY")
    directory_city = (approximate_city(location) if location else "") or city
    if not key:
        places = marham_doctors(directory_city, specialty)
        if places:
            return {"status": "live", "source": "Marham", "places": places, "directoryCity": directory_city,
                    "message": "City directory results. Distance and area ranking are unavailable."}
        if location and specialty != "Pharmacy":
            return nearby_osm(location, specialty, radius)
        return {"status": "no directory results" if city else "unconfigured", "places": []}
    service = SPECIALTIES[specialty][1]
    region = ", ".join(value for value in (area, city, "Pakistan") if value)
    payload = {"textQuery": f"{service} in {region}" if city and not location else service, "pageSize": 10}
    if location:
        latitude, longitude = location
        payload["locationBias"] = {"circle": {"center": {"latitude": latitude, "longitude": longitude}, "radius": radius*1000}}
    try:
        response = httpx.post("https://places.googleapis.com/v1/places:searchText", timeout=8,
                              headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": "places.displayName,places.formattedAddress,places.googleMapsUri,places.nationalPhoneNumber,places.location,places.rating,places.websiteUri,places.regularOpeningHours"},
                              json=payload)
        response.raise_for_status()
        places = response.json().get("places", [])
        if location:
            for place in places:
                point = place.get("location")
                if point and "latitude" in point and "longitude" in point:
                    lat1, lat2 = math.radians(latitude), math.radians(point["latitude"])
                    delta = math.radians(point["longitude"] - longitude)
                    a = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(delta/2)**2
                    place["distanceKm"] = round(12742 * math.asin(min(1, math.sqrt(a))), 1)
            places = [p for p in places if p.get("distanceKm", math.inf) <= radius]
        if places:
            return {"status": "live", "source": "Google Places", "places": places}
    except (httpx.HTTPError, ValueError) as error:
        log.warning("directory_provider_error provider=google_places error_type=%s", type(error).__name__)
    if location and specialty != "Pharmacy":
        local = nearby_osm(location, specialty, radius)
        if local["places"]:
            return local
    places = marham_doctors(directory_city, specialty)
    if places:
        return {"status": "live", "source": "Marham", "places": places, "directoryCity": directory_city,
                "message": "City directory results. Distance and area ranking are unavailable."}
    return {"status": "provider unavailable", "places": []}


def pdf_report(name, records, synthetic):
    buffer = io.BytesIO()
    styles = getSampleStyleSheet()
    blocks = [Paragraph("SehatPulse AI | Health summary", styles["Title"])]
    if synthetic:
        blocks.append(Paragraph("Synthetic demonstration record", styles["Heading2"]))
    blocks.append(Paragraph(escape(name), styles["Heading2"]))
    for record in records[:30]:
        data = record["data"]
        value = data.get("symptoms") or data.get("note") or data.get("name")
        if value:
            blocks.append(Paragraph(escape(f'{record["kind"].title()}: {value}'), styles["BodyText"]))
        if record["kind"] == "consultation" and data.get("consultation_id"):
            fields = [
                ("Age at consultation", data.get("age_at_consultation")),
                ("Possible conditions", " / ".join(data.get("conditions", []))),
                ("Urgency", data.get("urgency")),
                ("Next step", data.get("next_step")),
                ("Suggested service", ", ".join(data.get("recommended_specialties", []))),
                ("Tests to discuss", ", ".join(test["name"] for test in data.get("tests", []))),
                ("Assessment limitations", data.get("limitations")),
            ]
            for label, detail in fields:
                if detail is not None and detail != "":
                    blocks.append(Paragraph(escape(f"{label}: {detail}"), styles["BodyText"]))
    SimpleDocTemplate(buffer).build(blocks)
    return buffer.getvalue()

