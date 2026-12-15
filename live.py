"""Live mode: real location -> real hospitals -> real driving time (OpenStreetMap services, no API key).
  Nominatim  : place / street -> coordinates (also a backup source of hospitals)
  Overpass   : hospitals around a point (3 public servers are tried)
  OSRM       : driving time over the real road network
Straight-line (haversine) distance shortlists candidates first, the same admissible-heuristic idea as A*."""
import json, math, os, re, time, urllib.parse, urllib.request
from logic import NEEDS

UA = {"User-Agent": "GoldenHourAI-student-project/1.0 (college project)"}
TIMEOUT = 20
COUNTRY = "in"
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
            "https://overpass.private.coffee/api/interpreter"]
NEED_MAP = {n[1]: n[2] for n in NEEDS}
LAST_SOURCE = "online"   # "online" or "cache"; set by find_hospitals
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hospital_cache.json")

class LiveError(Exception):
    """A map service could not be reached. The message says which one and why."""

def _get(url, data=None, tries=2):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers=UA)
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            last = e
            if i < tries - 1: time.sleep(1.5)
    raise LiveError(f"{urllib.parse.urlparse(url).netloc}: {type(last).__name__}: {last}")

_last_call = [0.0]
def _nominatim(params):
    wait = 1.1 - (time.time() - _last_call[0])          # Nominatim allows 1 request per second
    if wait > 0: time.sleep(wait)
    _last_call[0] = time.time()
    return _get("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(params))

def haversine_km(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = math.sin((lat2 - lat1) * p / 2) ** 2 + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2
    return 12742 * math.asin(math.sqrt(a))

def geocode(text):
    """{lat, lon} / None if the place does not exist / LiveError if no geocoder could be reached or understood."""
    errors = []
    try:
        res = _nominatim({"q": text, "format": "json", "limit": 1, "countrycodes": COUNTRY})
        if isinstance(res, list):
            return {"lat": float(res[0]["lat"]), "lon": float(res[0]["lon"])} if res else None
        errors.append(f"nominatim.openstreetmap.org: unexpected reply: {str(res)[:120]}")   # e.g. an error object
    except LiveError as e: errors.append(str(e))
    except (KeyError, IndexError, TypeError, ValueError) as e:
        errors.append(f"nominatim.openstreetmap.org: bad reply ({type(e).__name__}: {e})")
    try:
        d = _get("https://photon.komoot.io/api/?" + urllib.parse.urlencode({"q": text, "limit": 1}))
        if isinstance(d, dict):
            f = d.get("features", [])
            if f:
                lon, lat = f[0]["geometry"]["coordinates"]
                return {"lat": float(lat), "lon": float(lon)}
            return None
        errors.append("photon.komoot.io: unexpected reply")
    except LiveError as e: errors.append(str(e))
    except (KeyError, IndexError, TypeError, ValueError) as e:
        errors.append(f"photon.komoot.io: bad reply ({type(e).__name__}: {e})")
    raise LiveError(" | ".join(errors))

# ---- capability inference from OSM tags and hospital names ----
NAME_KEYS = {"cardiology": r"heart|cardi", "neurology": r"neuro|brain|stroke", "trauma": r"trauma|ortho|accident",
             "burns": r"burn|plastic", "respiratory": r"chest|lung|pulmo|respir", "pediatrics": r"child|paed|pedia"}
TAG_MAP = {"cardiology": "cardiology", "neurology": "neurology", "trauma": "trauma", "orthopaedics": "trauma",
           "orthopedics": "trauma", "emergency": "trauma", "pulmonology": "respiratory", "paediatrics": "pediatrics",
           "pediatrics": "pediatrics", "plastic_surgery": "burns"}
BROAD = r"multi.?speciali|super.?speciali|medical college|general hospital|district hospital|government hospital|institute of medical"
BROAD_SET = {"cardiology", "neurology", "trauma", "respiratory"}

def infer_specialties(tags):
    name = (tags.get("name") or "").lower()
    explicit = {s for s, rx in NAME_KEYS.items() if re.search(rx, name)}
    for v in re.split(r"[;,]", tags.get("healthcare:speciality", "")):
        if v.strip() in TAG_MAP: explicit.add(TAG_MAP[v.strip()])
    broad = bool(re.search(BROAD, name))
    return explicit, broad, explicit | {"general"} | (BROAD_SET if broad else set())

def parse_hospitals(elements):
    seen, out = set(), []
    for e in elements:
        tags = e.get("tags", {})
        name = tags.get("name")
        lat = e.get("lat") or e.get("center", {}).get("lat")
        lon = e.get("lon") or e.get("center", {}).get("lon")
        if not name or lat is None or name.lower() in seen: continue
        seen.add(name.lower())
        explicit, broad, specs = infer_specialties(tags)
        out.append({"id": f"{e['type'][0]}{e['id']}", "name": name, "lat": lat, "lon": lon,
                    "emergency": tags.get("emergency", ""), "phone": tags.get("phone") or tags.get("contact:phone", ""),
                    "explicit": explicit, "broad": broad, "specialties": specs})
    return out

def overpass_hospitals(lat, lon, radius, url):
    q = f'[out:json][timeout:25];nwr["amenity"="hospital"](around:{radius},{lat},{lon});out center tags;'
    return parse_hospitals(_get(url, urllib.parse.urlencode({"data": q}).encode(), tries=1).get("elements", []))

def nominatim_hospitals(lat, lon, d=0.12):
    """Backup source (same server that geocodes): hospitals inside a ~13 km box."""
    res = _nominatim({"q": "hospital", "format": "jsonv2", "limit": 40, "bounded": 1, "extratags": 1,
                      "countrycodes": COUNTRY, "viewbox": f"{lon - d},{lat + d},{lon + d},{lat - d}"})
    els = []
    for r in res:
        if r.get("type") != "hospital": continue
        tags = dict(r.get("extratags") or {})
        tags["name"] = r.get("name") or r.get("display_name", "").split(",")[0]
        els.append({"type": r.get("osm_type", "node"), "id": r.get("osm_id"), "lat": float(r["lat"]),
                    "lon": float(r["lon"]), "tags": tags})
    return parse_hospitals(els)

def _key(lat, lon): return f"{lat:.2f},{lon:.2f}"

def _cache_load():
    try:
        with open(CACHE, encoding="utf-8") as f: return json.load(f)
    except Exception: return {}

def _cache_save(key, hs):
    c = _cache_load()
    c[key] = [{**h, "explicit": sorted(h["explicit"]), "specialties": sorted(h["specialties"])} for h in hs]
    try:
        with open(CACHE, "w", encoding="utf-8") as f: json.dump(c, f)
    except Exception: pass

def find_hospitals(lat, lon):
    """Real hospitals near a point: Overpass mirrors, then Nominatim as backup, then data saved from an
    earlier successful lookup of the same area. Raises LiveError only if every source failed."""
    global LAST_SOURCE
    LAST_SOURCE, errors, hs = "online", [], []
    for radius in (6000, 15000):
        got = None
        for url in OVERPASS:
            try: got = overpass_hospitals(lat, lon, radius, url); break
            except LiveError as e: errors.append(str(e))
        if got is None: break
        hs = got
        if len(hs) >= 3: break
    if not hs:
        try: hs = nominatim_hospitals(lat, lon)
        except LiveError as e: errors.append(str(e))
    if hs:
        _cache_save(_key(lat, lon), hs)
        return hs
    c = _cache_load().get(_key(lat, lon))
    if c:
        LAST_SOURCE = "cache"
        return [{**h, "explicit": set(h["explicit"]), "specialties": set(h["specialties"])} for h in c]
    if errors: raise LiveError(" | ".join(errors[-3:]))
    return []

def shortlist(hs, lat, lon, capable):
    srt = sorted(hs, key=lambda h: haversine_km(lat, lon, h["lat"], h["lon"]))
    pick = srt[:6] + [h for h in srt if h["id"] in capable][:6]
    seen, out = set(), []
    for h in pick:
        if h["id"] not in seen: seen.add(h["id"]); out.append(h)
    return out

def drive_minutes(lat, lon, cands):
    coords = ";".join([f"{lon},{lat}"] + [f"{h['lon']},{h['lat']}" for h in cands])
    d = _get(f"https://router.project-osrm.org/table/v1/driving/{coords}?sources=0&annotations=duration")
    row = d["durations"][0][1:]
    return {h["id"]: s / 60 for h, s in zip(cands, row) if s is not None}

def rank(cands, times, capable, cat, severity):
    """Lower score is better: drive time plus penalties for unconfirmed capability / no emergency department."""
    need = NEED_MAP.get(cat, "general")
    out = []
    for h in cands:
        t = times.get(h["id"])
        if t is None: continue
        score, note = t, ""
        if need != "general":
            if need in h["explicit"]: pass
            elif h["id"] in capable and h["broad"]: score += 4; note = "multispecialty hospital - confirm by phone"
            else: score += 25; note = "specialty not confirmed - call ahead"
        if severity in ("critical", "urgent"):
            if h["emergency"] == "no": score += 20
            elif h["emergency"] != "yes": score += 3
        out.append({**h, "eta_min": round(t, 1), "score": round(score, 1), "note": note})
    return sorted(out, key=lambda x: x["score"])
