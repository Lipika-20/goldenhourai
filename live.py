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

def _geocode_online(text):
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

# ---- facilities that are not suitable for an emergency ----
NON_ER = re.compile(r"\beyes?\b|netra|nethra|optical|dental|dentist|\bdent\w*|skin|derma|fertility|\bivf\b|physio|ayurved|homeo|cosmetic|\bhair\b|\bent\b|maternity|women|diagnostic|laborator")
POLY = re.compile(r"poly ?clinic|\bclinic\b|nursing home|dispensary|health ?centre")

def unsuitable(h, severity):
    """Eye, dental, fertility, skin... hospitals are never suggested; clinics and nursing homes are not suggested for critical or urgent cases."""
    n = (h.get("name") or "").lower()
    if NON_ER.search(n) and "multi" not in n: return True
    return severity in ("critical", "urgent") and bool(POLY.search(n))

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
    broad = bool(re.search(BROAD, name)) and not NON_ER.search(name)   # an eye hospital is not a multispecialty hospital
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
                    "emergency": tags.get("emergency", ""), "phone": tags.get("phone") or tags.get("contact:phone", ""), "hours": tags.get("opening_hours", ""),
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

def name_matches(query, name):
    """True if every word of the query appears in the hospital name (case-insensitive, ignores any bracketed note)."""
    words = [w for w in re.split(r"\W+", (query or "").lower()) if len(w) > 1]
    name = re.sub(r"\(demo\)", "", (name or "").lower())
    return bool(words) and all(w in name for w in words)

def match_name(hs, query, lat, lon, limit=3):
    out = [h for h in hs if name_matches(query, h["name"])]
    return sorted(out, key=lambda h: haversine_km(lat, lon, h["lat"], h["lon"]))[:limit]

def phone_link(phone):
    """Digits for a tel: link, taken only from the map data. Empty string if the number looks unusable."""
    first = re.split(r"[;,/]", phone or "")[0].strip()
    digits = re.sub(r"\D", "", first)
    return (("+" if first.startswith("+") else "") + digits) if len(digits) >= 6 else ""

def shortlist(hs, lat, lon, capable, severity=None):
    srt = sorted([h for h in hs if not unsuitable(h, severity)] or hs, key=lambda h: haversine_km(lat, lon, h["lat"], h["lon"]))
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

_D = ["mo", "tu", "we", "th", "fr", "sa", "su"]

def _dayset(s):
    out = set()
    for part in s.split(","):
        part = part.strip()
        if "-" in part:
            a, b = (x.strip()[:2] for x in part.split("-", 1))
            if a in _D and b in _D:
                i = _D.index(a)
                while True:
                    out.add(i)
                    if i == _D.index(b): break
                    i = (i + 1) % 7
        elif part[:2] in _D: out.add(_D.index(part[:2]))
    return out

def is_24h(hours):
    return (hours or "").strip().lower().replace(" ", "") in ("24/7", "mo-su00:00-24:00", "mo-su00:00-23:59")

def open_state(hours, dt):
    """True / False / None (unknown) from an OpenStreetMap opening_hours text. Only simple forms are understood."""
    h = (hours or "").strip().lower()
    if not h: return None
    if is_24h(h): return True
    d, t = dt.weekday(), dt.hour * 60 + dt.minute
    state, parsed = None, False
    for rule in h.split(";"):
        rule = rule.strip()
        if not rule: continue
        m = re.match(r"^((?:[a-z]{2}(?:\s*-\s*[a-z]{2})?\s*,?\s*)*)\s*(off|closed|[\d:,\s\-]+)$", rule)
        if not m: return None                     # holidays, months, anything else: do not guess
        if any(tk not in _D for tk in re.findall(r"[a-z]{2}", m.group(1))): return None   # 'PH' (public holiday) etc.: do not guess
        days = _dayset(m.group(1)) if m.group(1).strip() else set(range(7))
        body = m.group(2).strip()
        parsed = True
        if d not in days: continue
        if body in ("off", "closed"): state = False; continue
        ok = False
        for iv in body.split(","):
            mm = re.match(r"^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*$", iv)
            if not mm: return None
            s, e = int(mm[1]) * 60 + int(mm[2]), int(mm[3]) * 60 + int(mm[4])
            if (s <= t < e) or (s > e and (t >= s or t < e)): ok = True
        state = ok
    return state if state is not None else (False if parsed else None)

def rank(cands, times, capable, cat, severity, when=None):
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
        if severity in ("critical", "urgent") and when is not None:      # night-aware: use the hospital's real opening hours
            st = open_state(h.get("hours"), when)
            if st is False: score += 30; note = "; ".join(x for x in (note, "closed at this time per map data, confirm by phone") if x)
            elif st is True: note = "; ".join(x for x in (note, "open 24 hours per map data" if is_24h(h.get("hours")) else "open now per map data") if x)
        out.append({**h, "eta_min": round(t, 1), "score": round(score, 1), "note": note})
    return sorted(out, key=lambda x: x["score"])


def _segment(lat0, lon0, lat1, lon1, lat, lon):
    """Distance (km) of a point from the straight route, and how far along the route it lies (0 = start, 1 = destination)."""
    kx, ky = 111.32 * math.cos(math.radians(lat0)), 110.57
    ax, ay, bx, by, px, py = 0, 0, (lon1 - lon0) * kx, (lat1 - lat0) * ky, (lon - lon0) * kx, (lat - lat0) * ky
    L2 = bx * bx + by * by
    f = 0 if L2 == 0 else max(0.0, min(1.0, (px * bx + py * by) / L2))
    return math.hypot(px - f * bx, py - f * by), f

def backup_options(hs, lat, lon, dest):
    """Closest-to-the-patient hospital along the route; the corridor is widened (1.5, 3, 5 km) until one is found."""
    for km in (1.5, 3.0, 5.0):
        found = en_route(hs, lat, lon, dest, km)
        if found: return found[0]
    return None

def en_route(hs, lat, lon, dest, max_km=1.5):
    """Backup hospitals close to the route to the chosen hospital, nearest to the patient first.
    The patent only lists facilities along a route; here a facility is kept only if it is not marked as having no emergency department."""
    out = []
    for h in hs:
        if h["id"] == dest["id"] or h.get("emergency") == "no" or unsuitable(h, "critical"): continue
        d, f = _segment(lat, lon, dest["lat"], dest["lon"], h["lat"], h["lon"])
        if d <= max_km and 0.05 <= f <= 0.95: out.append((f, d, h))
    return [dict(h, off_route_km=round(d, 1)) for f, d, h in sorted(out, key=lambda x: x[0])]


GEO_CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "geocode_cache.json")

def _geo_load():
    try:
        with open(GEO_CACHE, encoding="utf-8") as f: return json.load(f)
    except Exception: return {}

def geocode(text):
    """Place lookup. Every successful lookup is saved, so a place used before still works when the internet fails."""
    key = text.strip().lower()
    try:
        g = _geocode_online(text)
    except LiveError:
        saved = _geo_load().get(key)
        if saved: return saved
        raise
    if g:
        d = _geo_load(); d[key] = g
        try:
            with open(GEO_CACHE, "w", encoding="utf-8") as f: json.dump(d, f)
        except OSError: pass
    return g