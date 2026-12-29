"""
Finds Nairobi businesses that have a phone number but NO website, using OpenStreetMap
(Overpass API). OSM data is open (ODbL), so this is legal and free, unlike scraping Google Maps.
"""
from .common import http_get, normalize_ke_phone

OVERPASS_URLS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

QUERY = """
[out:json][timeout:90];
area["name"="Nairobi"]["boundary"="administrative"]->.a;
(
  nwr["amenity"~"^(restaurant|cafe|clinic|dentist|pharmacy|school|kindergarten|bar|veterinary)$"]["name"](area.a);
  nwr["shop"]["name"](area.a);
  nwr["tourism"~"^(hotel|guest_house|hostel)$"]["name"](area.a);
  nwr["office"~"^(lawyer|estate_agent|accountant|insurance|company)$"]["name"](area.a);
  nwr["craft"]["name"](area.a);
);
out center tags 1500;
"""

# Higher = businesses that typically pay for a website and benefit most from one.
CATEGORY_WEIGHT = {
    "clinic": 25, "dentist": 25, "veterinary": 20, "school": 22, "kindergarten": 18,
    "hotel": 25, "guest_house": 22, "hostel": 18, "lawyer": 25, "estate_agent": 25,
    "accountant": 22, "insurance": 20, "restaurant": 18, "cafe": 15, "pharmacy": 15,
    "bar": 10, "beauty": 15, "hairdresser": 15, "car_repair": 15, "hardware": 12,
}


def _category(tags):
    for key in ("amenity", "shop", "tourism", "office", "craft"):
        if tags.get(key):
            return tags[key].replace("_", " ")
    return "business"


def parse_elements(elements):
    """Turn raw Overpass elements into lead dicts. Pure function, easy to test."""
    leads = []
    for el in elements:
        tags = el.get("tags") or {}
        name = (tags.get("name") or "").strip()
        if not name:
            continue
        website = tags.get("website") or tags.get("contact:website") or tags.get("url") or ""
        if website:
            continue                                  # already has a site, not a lead
        raw_phone = tags.get("phone") or tags.get("contact:phone") or tags.get("contact:mobile") or ""
        phone = normalize_ke_phone(raw_phone)
        email = tags.get("email") or tags.get("contact:email") or ""
        if not phone and not email:
            continue                                  # no way to reach them
        cat_raw = next((tags[k] for k in ("amenity", "shop", "tourism", "office", "craft") if tags.get(k)), "")
        center = el.get("center") or {}
        lat = el.get("lat", center.get("lat"))
        lon = el.get("lon", center.get("lon"))
        score = 30 + CATEGORY_WEIGHT.get(cat_raw, 8)
        score += 20 if phone else 0
        score += 10 if email else 0
        score += 10 if tags.get("opening_hours") else 0
        score += 5 if tags.get("addr:street") else 0
        score += 5 if (tags.get("facebook") or tags.get("contact:facebook") or tags.get("contact:instagram")) else 0
        leads.append({
            "source": "osm",
            "source_id": f'{el.get("type", "x")}/{el.get("id")}',
            "name": name[:200],
            "category": _category(tags),
            "area": (tags.get("addr:suburb") or tags.get("addr:neighbourhood") or tags.get("addr:city") or "Nairobi")[:120],
            "address": ", ".join(x for x in (tags.get("addr:housenumber"), tags.get("addr:street")) if x)[:300],
            "phone": phone,
            "email": email[:200],
            "lat": lat,
            "lon": lon,
            "score": min(score, 100),
        })
    return leads


def fetch_leads():
    last = None
    for url in OVERPASS_URLS:
        try:
            r = http_get(url, params={"data": QUERY})
            return parse_elements(r.json().get("elements", []))
        except Exception as exc:  # try the mirror
            last = exc
    raise RuntimeError(f"Overpass unavailable: {last}")
