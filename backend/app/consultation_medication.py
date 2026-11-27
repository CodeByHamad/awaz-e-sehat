from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from functools import lru_cache
import json
import os
import re
import time
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, Field

from .otc_catalog import candidates, display, safety_gate
from .ai_provider import grounded_urls, provider_failure, structured

SELLERS = {"dawaai.pk": "Dawaai", "www.dvago.pk": "DVAGO", "ailaaj.com": "Ailaaj", "medlife.pk": "Medlife"}
QUERIES = {
    "saline": '"sodium chloride" "0.65%" "nasal spray"',
    "paracetamol": 'paracetamol 500 mg single ingredient tablets Panadol regular',
    "cetirizine": 'cetirizine 10 mg tablets single ingredient',
    "loratadine": 'loratadine 10 mg tablets single ingredient Lorin NSA',
    "alginate": 'Gaviscon sodium alginate sodium bicarbonate syrup 120 ml',
    "ors": 'Osmolar oral rehydration salts powder sachet',
    "lactulose": 'Duphalac lactulose 66.7 g/100 ml syrup 120 ml',
}
KNOWN_PRODUCTS = {
    "paracetamol": ("https://www.dvago.pk/p/panadol-500mg-tablets",
                    "https://ailaaj.com/product/panadol-tab-500mg-10-s",
                    "https://medlife.pk/product/panadol-tablets-500mg-1-strip-10-tablets/"),
    "loratadine": ("https://www.dvago.pk/p/lorin-nsa-10mg-tablets-30s",),
    "alginate": ("https://www.dvago.pk/p/gaviscon-liquid-120-ml",
                 "https://medlife.pk/product/gaviscon-syrup-120ml/"),
    "ors": ("https://www.dvago.pk/p/osmolar-powd-20s",),
    "lactulose": ("https://www.dvago.pk/p/duphalac-susp-120-ml", "https://ailaaj.com/product/duphalac-syp-120ml"),
}
EXACT_PACKS = {
    KNOWN_PRODUCTS["paracetamol"][1]: ("paracetamol", r"\bpanadol tab 500\s*mg 10['’]s\b", "10 tablets"),
    KNOWN_PRODUCTS["alginate"][1]: ("alginate", r"\bgaviscon syrup 120\s*ml\b", "120 mL bottle"),
    KNOWN_PRODUCTS["lactulose"][1]: ("lactulose", r"\bduphalac syp 120\s*ml\b", "120 mL bottle"),
}
TITLE_PACKS = {
    "alginate": (r"\bgaviscon syrup 120\s*ml\b", "120 mL bottle", r"Per pc"),
    "ors": (r"\bosmolar ors sachet powder\b", "1 sachet", r"Per Sachet"),
    "lactulose": (r"\bduphalac 120\s*ml syrup 66\.7\s*g/100\s*ml\b", "120 mL bottle", r"Per pc"),
}
SUPPORT = {
    "reflux": "Smaller meals and avoiding lying down soon after eating may help.",
    "diarrhoea": "Take small sips of fluid. Seek care if you cannot keep fluids down or pass blood.",
    "constipation": "If suitable for you, drink fluids, gradually increase fibre, and stay active.",
    "rhinitis": "Try to limit exposure to the allergen that appears to trigger symptoms.",
    "cold": "Rest, drink fluids and monitor changes in symptoms.",
}


def guidance(assessment, context, medicines):
    age = context.get("age")
    result = {"age": age, "options": [], "checks": [], "status": "not_appropriate",
              "message": "Ask a clinician or pharmacist about suitable treatment.",
              "supportive_care": SUPPORT.get(assessment.get("condition_key"), "")}
    if not assessment["available_actions"]["medications"]:
        return {**result, "message": "Prioritize urgent medical care or complete the assessment first."}
    if assessment.get("condition_key") == "tb_evaluation":
        return {**result, "status": "clinician_authorization", "message": "Discuss testing and clinician-directed treatment at the respiratory checkup."}
    if assessment["urgency"] not in {"routine", "review"}:
        return result
    for option in candidates(assessment):
        state, reason = safety_gate(option, age, context, medicines)
        if state == "appropriate_otc":
            result["options"].append(display(option))
        else:
            result["checks"].append({"name": option.name, "status": state, "reason": reason})
    if result["options"]:
        result["status"] = "appropriate_otc"
        result["message"] = "These OTC options may relieve the reported symptoms. Ask a pharmacist to confirm suitability."
    elif any(item["status"] == "needs_information" for item in result["checks"]):
        result["status"] = "needs_information"
        result["message"] = "Add the missing details to your profile and check again."
    elif result["checks"]:
        result["status"] = "pharmacist_review"
        result["message"] = "The checks below explain why an OTC option was withheld."
    return result


class MedicationOrder(BaseModel):
    option_ids: list[str] = Field(max_length=6)


def prioritize(result, findings):
    options = {option["id"]: option for option in result["options"]}
    if len(options) < 2:
        return result
    try:
        order = structured(
            "Order the already-cleared OTC option IDs by relevance to the reported symptoms. "
            "Only return option_ids. Do not add medicines, dosages or medical instructions.",
            {"option_ids": list(options), "findings": findings}, MedicationOrder)
    except Exception as error:
        return {**result, "ai_notice": provider_failure("medication_order", error)}
    if not order:
        return result
    keys = dict.fromkeys([key for key in order.option_ids if key in options] + list(options))
    return {**result, "options": [options[key] for key in keys]}


def product_price(url, ingredient):
    parsed = urlsplit(url)
    if parsed.scheme == "https" and parsed.netloc == "vertexaisearch.cloud.google.com" and parsed.path.startswith("/grounding-api-redirect/"):
        try:
            redirect = httpx.get(url, timeout=5, follow_redirects=False)
            url = redirect.headers.get("location", "")
            parsed = urlsplit(url)
        except httpx.HTTPError:
            return None
    if parsed.scheme != "https" or parsed.netloc not in SELLERS or not parsed.path.startswith(("/medicine/", "/p/", "/product/")):
        return None
    try:
        with httpx.stream("GET", url, timeout=5, follow_redirects=False) as response:
            response.raise_for_status()
            content = bytearray()
            for chunk in response.iter_bytes():
                content.extend(chunk)
                if len(content) > 3_000_000:
                    return None
        markup = content.decode("utf-8", "replace")
        page_text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", markup))
        if re.search(r"Requires\s*Prescription\s*(?:\(YES/NO\)|YESNO)?\s+Yes\b", page_text, re.I):
            return None
        scripts = re.findall(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', markup, re.I | re.S)
        for script in scripts:
            try:
                data = json.loads(script)
            except ValueError:
                continue
            rows = data.get("@graph", [data]) if isinstance(data, dict) else data
            for item in rows if isinstance(rows, list) else []:
                if not isinstance(item, dict) or item.get("@type") != "Product":
                    continue
                name = str(item.get("name", "")).split(" - Medlife - ", 1)[0]
                pack_label = None
                verified = EXACT_PACKS.get(url)
                if verified:
                    expected_ingredient, pattern, unit_label = verified
                    if ingredient == expected_ingredient and re.search(pattern, name, re.I):
                        pack_label = unit_label
                elif ingredient in TITLE_PACKS:
                    # These exact products have a verified retail unit. Never derive a
                    # per-box price from the count in a per-sachet product title.
                    if url not in KNOWN_PRODUCTS.get(ingredient, ()):
                        continue
                    pattern, unit_label, price_unit = TITLE_PACKS[ingredient]
                    if re.search(pattern, name, re.I) and re.search(r">\s*" + price_unit + r"\s*<", markup, re.I):
                        pack_label = unit_label
                elif ingredient == "saline":
                    pack = re.search(r"\b(\d+(?:\.\d+)?)\s*ml\b", name, re.I)
                    matches = re.search(r"\bnasal spray\b", name, re.I) and re.search(r"\b0\.65\s*%", name) and re.search(r"\b(?:sodium chloride|plain saline)\b", name, re.I)
                    if pack and matches:
                        pack_label = pack[1] + " mL"
                elif ingredient in {"paracetamol", "cetirizine", "loratadine"}:
                    pack = re.search(r"(?:=\s*|\b)(\d+)\s*tablets?\b", name, re.I)
                    pattern = {
                        "paracetamol": r"\b(?:paracetamol|panadol(?: regular)?)\s+(?:tablets?\s+)?500\s*mg\b",
                        "cetirizine": r"\bcetirizine\s+(?:tablets?\s+)?10\s*mg\b",
                        "loratadine": r"\b(?:loratadine|lorin-nsa)\s+(?:tablets?\s+)?10\s*mg\b",
                    }[ingredient]
                    matches = re.search(pattern, name, re.I) and re.search(r"\btablets?\b", name, re.I)
                    if pack and matches:
                        pack_label = pack[1] + " tablets"
                if not pack_label or re.search(r"[+&]|oxymetazoline|xylometazoline|phenylephrine|decongestant|extra|extend|cold|night", name, re.I):
                    continue
                offer = item.get("offers")
                if not isinstance(offer, dict):
                    continue
                price = Decimal(str(offer.get("price")))
                if not price.is_finite() or not 0 < price < 1_000_000:
                    continue
                if offer.get("priceCurrency") != "PKR":
                    if offer.get("priceCurrency") or parsed.netloc != "www.dvago.pk":
                        continue
                    displayed = re.findall(r">\s*Rs\.?\s*(?:<!--\s*-->)?\s*([\d,]+(?:\.\d{1,2})?)\s*</h2>", markup, re.I)
                    if not displayed or Decimal(displayed[0].replace(",", "")) != price:
                        continue
                availability = str(offer.get("availability", "")).rsplit("/", 1)[-1]
                brand = item.get("brand")
                image = item.get("image")
                image_host = urlsplit(image).netloc if isinstance(image, str) and image.startswith("https://") else ""
                return {"name": name, "ingredient": ingredient, "seller": SELLERS[parsed.netloc], "price": str(price),
                        "brand": brand.get("name") if isinstance(brand, dict) else brand if isinstance(brand, str) else None,
                        "pack": pack_label, "url": url, "verified_at": datetime.now(timezone.utc).isoformat(),
                        "image": image if image_host in {"dvago-assets.s3.ap-southeast-1.amazonaws.com", "product.dawaai.pk"} else None,
                        "availability": {"InStock": "Listed in stock", "OutOfStock": "Listed out of stock"}.get(availability)}
    except (httpx.HTTPError, ValueError, InvalidOperation):
        return None
    return None


@lru_cache(maxsize=18)
def cached_prices(ingredient, window):
    if ingredient not in QUERIES:
        return [], None
    provider = os.getenv("SEARCH_PROVIDER", "").lower()
    key = os.getenv("SEARCH_API_KEY")
    query = QUERIES[ingredient] + " Pakistan (site:dawaai.pk OR site:dvago.pk OR site:ailaaj.com OR site:medlife.pk)"
    urls = list(KNOWN_PRODUCTS.get(ingredient, ()))
    issue = None
    try:
        if provider == "gemini" and os.getenv("GEMINI_API_KEY") and os.getenv("GEMINI_MODEL"):
            urls.extend(grounded_urls("Find pharmacy product pages for " + query))
        elif provider == "brave" and key:
            response = httpx.get("https://api.search.brave.com/res/v1/web/search", timeout=5,
                                 headers={"X-Subscription-Token": key}, params={"q": query, "count": 8})
            response.raise_for_status()
            urls.extend(item.get("url", "") for item in response.json().get("web", {}).get("results", []))
    except Exception as error:
        issue = provider_failure("pharmacy_search", error)
    with ThreadPoolExecutor(max_workers=3) as executor:
        verified = [item for item in executor.map(lambda url: product_price(url, ingredient), dict.fromkeys(urls[:6])) if item]
    return verified[:3], issue


def price_lookup(refresh=False, ingredients=("saline",)):
    if refresh:
        cached_prices.cache_clear()
    window = int(time.time()) // 300
    with ThreadPoolExecutor(max_workers=3) as executor:
        results = list(executor.map(lambda ingredient: cached_prices(ingredient, window), ingredients))
    return [item for rows, _ in results for item in rows], next((issue for _, issue in results if issue), None)
