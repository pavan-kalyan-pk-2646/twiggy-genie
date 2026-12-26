"""Distance and ETA. Deterministic: the same inputs always give the same answer."""
from __future__ import annotations

import math

CITY_CENTRES = {
    "hyderabad": (17.4239, 78.4482), "bengaluru": (12.9716, 77.5946), "mumbai": (19.0596, 72.8411),
    "delhi": (28.6139, 77.2090), "chennai": (13.0604, 80.2496), "pune": (18.5308, 73.8475),
    "kolkata": (22.5448, 88.3426), "ahmedabad": (23.0338, 72.5850), "jaipur": (26.9124, 75.7873),
    "lucknow": (26.8467, 80.9462), "kochi": (9.9816, 76.2999), "chandigarh": (30.7333, 76.7794),
    "gurugram": (28.4595, 77.0266), "noida": (28.5355, 77.3910), "indore": (22.7196, 75.8577),
    "visakhapatnam": (17.7216, 83.3053), "goa": (15.4909, 73.8278),
}
CITY_ALIASES = {
    "bangalore": "Bengaluru", "bengalooru": "Bengaluru", "bombay": "Mumbai", "new delhi": "Delhi", "madras": "Chennai",
    "calcutta": "Kolkata", "gurgaon": "Gurugram", "cochin": "Kochi", "vizag": "Visakhapatnam", "hyd": "Hyderabad",
}
# Well-known localities with approximate centres, so a customer can pick an area without sharing a position.
AREAS: dict[str, dict[str, tuple[float, float]]] = {
    "Hyderabad": {"Banjara Hills": (17.4156, 78.4347), "Jubilee Hills": (17.4326, 78.4071), "Madhapur": (17.4483, 78.3915), "Gachibowli": (17.4401, 78.3489), "Kondapur": (17.4698, 78.3578), "Kukatpally": (17.4948, 78.3996),
                  "Ameerpet": (17.4375, 78.4483), "Begumpet": (17.4447, 78.4664), "Secunderabad": (17.4399, 78.4983), "Charminar": (17.3616, 78.4747), "Dilsukhnagar": (17.3688, 78.5247), "Uppal": (17.4058, 78.5591)},
    "Bengaluru": {"Koramangala": (12.9352, 77.6245), "Indiranagar": (12.9784, 77.6408), "HSR Layout": (12.9116, 77.6474), "Whitefield": (12.9698, 77.7500), "Jayanagar": (12.9308, 77.5838), "JP Nagar": (12.9063, 77.5857),
                  "Malleshwaram": (13.0031, 77.5643), "Hebbal": (13.0358, 77.5970), "Marathahalli": (12.9591, 77.6974), "Electronic City": (12.8399, 77.6770), "Banashankari": (12.9255, 77.5468), "MG Road": (12.9756, 77.6050)},
    "Mumbai": {"Bandra": (19.0596, 72.8295), "Andheri": (19.1136, 72.8697), "Juhu": (19.1075, 72.8263), "Powai": (19.1176, 72.9060), "Dadar": (19.0178, 72.8478), "Lower Parel": (18.9953, 72.8300),
               "Colaba": (18.9067, 72.8147), "Borivali": (19.2307, 72.8567), "Goregaon": (19.1663, 72.8526), "Chembur": (19.0522, 72.9005), "Kurla": (19.0726, 72.8845), "Malad": (19.1874, 72.8484)},
    "Delhi": {"Connaught Place": (28.6315, 77.2167), "Karol Bagh": (28.6514, 77.1907), "Hauz Khas": (28.5494, 77.2001), "Saket": (28.5245, 77.2066), "Lajpat Nagar": (28.5677, 77.2433), "Greater Kailash": (28.5482, 77.2380),
              "Dwarka": (28.5921, 77.0460), "Rohini": (28.7495, 77.0565), "Vasant Kunj": (28.5200, 77.1590), "Chandni Chowk": (28.6506, 77.2303), "Pitampura": (28.7033, 77.1322), "Rajouri Garden": (28.6415, 77.1209)},
    "Chennai": {"T Nagar": (13.0418, 80.2341), "Adyar": (13.0012, 80.2565), "Velachery": (12.9815, 80.2180), "Anna Nagar": (13.0850, 80.2101), "Mylapore": (13.0368, 80.2676), "Nungambakkam": (13.0569, 80.2425),
                "Guindy": (13.0067, 80.2206), "Tambaram": (12.9249, 80.1000), "Porur": (13.0382, 80.1565), "Thiruvanmiyur": (12.9830, 80.2594), "Egmore": (13.0732, 80.2609), "Sholinganallur": (12.9010, 80.2279)},
    "Pune": {"Koregaon Park": (18.5362, 73.8940), "Kothrud": (18.5074, 73.8077), "Viman Nagar": (18.5679, 73.9143), "Hinjewadi": (18.5913, 73.7389), "Baner": (18.5590, 73.7868), "Aundh": (18.5580, 73.8075),
             "Hadapsar": (18.5089, 73.9260), "Shivajinagar": (18.5308, 73.8475), "Wakad": (18.5975, 73.7898), "Kharadi": (18.5515, 73.9348), "Camp": (18.5122, 73.8790), "Swargate": (18.5018, 73.8636)},
}
CITY_REACH_KM = 45.0  # straight line. Further than this from every city centre, no restaurant in the catalogue is local
NEAR_AREA_KM = 4.0
ROAD_FACTOR = 1.3     # straight line -> road distance
RIDER_KMPH = 22.0     # city average including signals
HANDOVER_MINUTES = 4  # pickup plus doorstep
DEFAULT_DISTANCE_KM = 4.0


def canonical_city(name: str) -> str:
    clean = " ".join(name.split())
    return CITY_ALIASES.get(clean.lower(), clean.title() if clean.islower() or clean.isupper() else clean)


def city_centre(city: str) -> tuple[float, float] | None:
    return CITY_CENTRES.get(canonical_city(city).lower())


def area_centre(city: str, area: str) -> tuple[float, float] | None:
    want = " ".join(area.lower().split())
    return next((p for name, p in AREAS.get(canonical_city(city), {}).items() if name.lower() == want), None)


def precision(city: str, area: str, lat: float | None, lng: float | None) -> str:
    if lat is None or lng is None or (lat, lng) == city_centre(city):
        return "city"
    return "area" if (lat, lng) == area_centre(city, area) else "exact"


def find_areas(q: str, city: str | None = None, limit: int = 12) -> list[dict]:
    """Localities whose name or city matches, names starting with the text first."""
    t = " ".join(q.lower().split())
    rows = [(c, a) for c, areas in AREAS.items() for a in areas if (not city or c == canonical_city(city)) and (t in a.lower() or t in c.lower())]
    return [{"city": c, "area": a} for c, a in sorted(rows, key=lambda x: (not x[1].lower().startswith(t), t not in x[1].lower(), x[1]))[:limit]]


def locate(lat: float, lng: float) -> dict:
    """The served city and nearest known area for a position the customer chose to share."""
    here = (lat, lng)
    city = min(AREAS, key=lambda c: _straight_km(here, CITY_CENTRES[c.lower()]))
    away = _straight_km(here, CITY_CENTRES[city.lower()])
    if away > CITY_REACH_KM:
        return {"served": False, "city": city, "area": "", "distance_km": round(away, 1)}
    area = min(AREAS[city], key=lambda a: _straight_km(here, AREAS[city][a]))
    return {"served": True, "city": city, "area": area if _straight_km(here, AREAS[city][area]) <= NEAR_AREA_KM else "", "distance_km": round(away, 1)}


def _straight_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def road_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    return round(_straight_km(a, b) * ROAD_FACTOR, 1)


def travel_minutes(km: float) -> int:
    return math.ceil(km / RIDER_KMPH * 60) + HANDOVER_MINUTES
