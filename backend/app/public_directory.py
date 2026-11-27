import logging
import math
import re
import time
from functools import lru_cache

import httpx
from .specialties import SPECIALTIES

log = logging.getLogger(__name__)
ENDPOINT = "https://overpass.private.coffee/api/interpreter"
# GeoNames city centroids. This fallback identifies an approximate city only.
# https://www.geonames.org/PK/largest-cities-in-pakistan.html
CITIES = {
    "Lahore": (31.558, 74.351), "Karachi": (24.861, 67.010), "Islamabad": (33.721, 73.043),
    "Rawalpindi": (33.597, 73.048), "Peshawar": (34.008, 71.578), "Faisalabad": (31.416, 73.090),
    "Gujranwala": (32.156, 74.187), "Multan": (30.197, 71.478), "Hyderabad": (25.397, 68.377),
    "Quetta": (30.184, 67.001),
}


def distance(point, location):
    lat, lon = point
    lat1, lat2 = math.radians(lat), math.radians(location[0])
    delta = math.radians(location[1] - lon)
    a = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(delta/2)**2
    return round(12742 * math.asin(min(1, math.sqrt(a))), 1)


def approximate_city(location):
    name, km = min(((name, distance(center, location)) for name, center in CITIES.items()), key=lambda row: row[1])
    return name if km <= 22 else ""


@lru_cache(maxsize=64)
def osm_places(lat, lon, radius, window):
    around = f"(around:{radius*1000},{lat:.3f},{lon:.3f})"
    query = ('[out:json][timeout:7];('
             f'nwr{around}["healthcare"~"^(doctor|doctors|clinic|hospital|emergency_ward|physiotherapist|dentist|psychotherapist)$"]["name"];'
             f'nwr{around}["amenity"~"^(doctors|clinic|hospital|dentist)$"]["name"];'
             ');out center 100;')
    try:
        response = httpx.get(ENDPOINT, params={"data": query}, timeout=9,
                             headers={"User-Agent": "SehatPulse local health directory/1.0"})
        response.raise_for_status()
        return response.json().get("elements", [])
    except (httpx.HTTPError, ValueError) as error:
        log.warning("directory_provider_error provider=osm error_type=%s", type(error).__name__)
        raise


def nearby_osm(location, specialty, radius):
    lat, lon = location
    try:
        data = osm_places(round(lat, 3), round(lon, 3), radius, int(time.time()) // 300)
    except (httpx.HTTPError, ValueError):
        return {"status": "provider unavailable", "source": "OpenStreetMap", "places": []}

    match_pattern = SPECIALTIES[specialty][3]
    results = []
    seen = set()
    for item in data:
        tags = item.get("tags", {})
        point = item.get("center", item)
        name = tags.get("name")
        if not name or "lat" not in point or "lon" not in point:
            continue
        if name.casefold() in seen:
            continue
        seen.add(name.casefold())
        kind = tags.get("healthcare") or tags.get("amenity", "")
        searchable = f'{kind} {tags.get("healthcare:speciality", "")} {name}'
        specialist = bool(match_pattern and re.search(match_pattern, searchable, re.I))
        if specialty == "Emergency" and not (tags.get("emergency") == "yes" or kind == "emergency_ward"):
            continue
        if specialty == "Urgent care" and kind not in {"hospital", "clinic", "emergency_ward"}:
            continue
        if match_pattern and not specialist and kind not in {"hospital", "clinic"}:
            continue
        km = distance(location, (point["lat"], point["lon"]))
        if km > radius:
            continue
        results.append((specialist, {
            "displayName": {"text": name}, "facilityType": kind, "specialtyMatch": specialist,
            "distanceKm": km, "location": {"latitude": point["lat"], "longitude": point["lon"]},
            "formattedAddress": tags.get("addr:full") or ", ".join(tags[key] for key in
                ("addr:street", "addr:suburb", "addr:city") if tags.get(key)),
            "nationalPhoneNumber": tags.get("contact:phone") or tags.get("phone"),
            "websiteUri": tags.get("contact:website") or tags.get("website"),
            "profileUrl": f'https://www.openstreetmap.org/{item["type"]}/{item["id"]}',
        }))
    results.sort(key=lambda result: (not result[0], result[1]["distanceKm"]))
    if not results and radius < 10:
        return {**nearby_osm(location, specialty, 10), "searchedRadiusKm": 10}
    return {"status": "live" if results else "no results", "source": "OpenStreetMap",
            "places": [row for _, row in results[:10]]}
