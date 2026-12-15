"""CO1: the agent - understands the message, keeps context, decides the next action."""
import os, re, sys
from data import HOSPITALS, CITIES, ZONE_CITY
from triage import triage
from logic import RULES, NEEDS, query, holds
from routing import astar
from planner import make_plan, SPECIALIST
from privacy import mask
import live, time
from cities import CITY_CENTRES

SYMPTOMS = {
    "chest_pain": ["chest pain", "chest tight", "pain in chest", "pain in the chest", "heart attack"],
    "sweating": ["sweat"], "unconscious": ["unconscious", "unresponsive", "not responding", "passed out", "fainted and"],
    "not_breathing": ["not breathing", "stopped breathing", "no pulse"],
    "severe_bleeding": ["bleeding heavily", "severe bleeding", "lot of blood", "bleeding a lot", "not stopping", "won't stop", "wont stop", "will not stop", "profusely", "blood everywhere"],
    "vomiting_blood": ["vomited blood", "vomiting blood", "coughing blood", "coughed blood", "blood in vomit"],
    "seizure": ["seizure", "convuls", "fits"], "facial_droop": ["face droop", "facial droop", "face is drooping", "drooping"],
    "slurred_speech": ["slurred", "cannot speak", "can't speak"], "one_sided_weakness": ["one side", "weak arm", "arm weakness"],
    "head_injury": ["hit his head", "hit her head", "hit my head", "hit their head", "hit head", "hit the head",
                    "banged his head", "banged her head", "head injury", "blow to the head"],
    "vomiting": ["vomit", "throwing up"], "confusion": ["confused", "drowsy", "disoriented", "not making sense"],
    "injury": ["accident", "fracture", "broken", "fell", "crash", "head injury", "stab"],
    "burn": ["burn", "scald", "hot oil", "hot water", "hot tea", "hot milk", "boiling"], "breathlessness": ["breathless", "short of breath", "shortness of breath", "can't breathe", "cannot breathe", "wheez", "choking"],
}
ELDERS = ["father", "mother", "grandfather", "grandmother", "grandpa", "grandma", "elderly", "old man", "old woman"]
NEVER_MINOR = ("cardiac", "stroke", "breathing")
SESSIONS = {}

def extract(text):
    t = text.lower()
    found = [s for s, kws in SYMPTOMS.items() if any(k in t for k in kws)]
    age, assumed = None, False
    m = re.search(r"(\d{1,3})\s*[- ]?\s*(?:years?|yrs?|y/o|yo)\b", t) or re.search(r"\bage[d]?\s*(\d{1,3})", t)
    if m: age = int(m.group(1))
    elif any(e in t for e in ELDERS): age, assumed = 60, True
    return found, age, assumed

def resolve_location(ctx, city, area, street, place, lat, lon):
    """Returns (location, error, detail). Tries the most specific address first, then relaxes it."""
    if lat is not None and lon is not None:
        return {"lat": round(lat, 4), "lon": round(lon, 4), "label": "your GPS location", "precision": "gps"}, None, ""
    c, ar, s = (x.strip() for x in (city or "", area or "", street or ""))
    tries = []
    if place and place.strip():
        tries.append((place.strip(), "area"))
    else:
        for q, p in [(", ".join(x for x in (s, ar, c) if x), "street" if s else "area" if ar else "city"),
                     (", ".join(x for x in (ar, c) if x), "area"), (c, "city")]:
            if q and q not in [t[0] for t in tries]: tries.append((q, p))
    if not tries: return None, None, ""
    key = tuple(tries)
    if ctx.get("loc_key") == key and ctx.get("loc"): return ctx["loc"], None, ""
    err = ""
    for i, (q, p) in enumerate(tries):
        try: g = live.geocode(q)
        except Exception as e:                      # any failure here means: treat the map as unreachable
            err = str(e) or type(e).__name__; break
        if g:
            g.update(label=tries[0][0], precision=p)
            ctx["loc_key"], ctx["loc"] = key, g
            return g, None, ""
    if err:                                    # geocoder unreachable: fall back to the city centre if we know it
        if c in CITY_CENTRES:
            lat0, lon0 = CITY_CENTRES[c]
            return {"lat": lat0, "lon": lon0, "label": tries[0][0], "precision": "city"}, None, err
        return None, "network", err
    return None, "notfound", ""

def route_live(loc, route_cat, severity):
    hs = live.find_hospitals(loc["lat"], loc["lon"])
    if not hs: return None
    facts = list(NEEDS) + [("HasSpecialty", h["id"], sp) for h in hs for sp in h["specialties"]]
    capable = set(query(("CanTreat", "?h", route_cat), "?h", facts, RULES))   # backward chaining again
    cands = live.shortlist(hs, loc["lat"], loc["lon"], capable)
    try: times, est = live.drive_minutes(loc["lat"], loc["lon"], cands), False
    except Exception:
        times = {h["id"]: live.haversine_km(loc["lat"], loc["lon"], h["lat"], h["lon"]) * 2.0 for h in cands}; est = True
    ranked = live.rank(cands, times, capable, route_cat, severity)
    if not ranked: return None
    return {"ranked": ranked, "nearest_id": min(times, key=times.get), "estimated": est}

def handle(message, zone="", session_id="default", lat=None, lon=None, place="", city="", area="", street=""):
    ctx = SESSIONS.setdefault(session_id, {"symptoms": set(), "age": None, "text": ""})
    zone = zone if zone in ZONE_CITY else None         # never guess the location
    loc, loc_error, loc_detail = resolve_location(ctx, city, area, street, place, lat, lon)
    syms, age, assumed = extract(message)
    ctx["symptoms"] |= set(syms)                       # keep context across turns
    ctx["age"] = age or ctx["age"]
    ctx["text"] += " " + message.lower()               # triage sees the whole conversation
    text = ctx["text"]

    facts = [("Symptom", "p", s) for s in ctx["symptoms"]] + list(NEEDS)
    if ctx["age"] and ctx["age"] > 40: facts.append(("AgeOver40", "p"))

    tree = triage(text)                                 # CO2
    red_flag = holds(("RedFlag", "p"), facts, RULES)   # safety override
    suspects = query(("Suspect", "p", "?c"), "?c", facts, RULES)
    critical = holds(("Critical", "p"), facts, RULES)

    tree_cat = tree["category"].split("_")[0]
    cat = suspects[0] if suspects else tree_cat
    if cat not in {n[1] for n in NEEDS} | {"mild"}: cat = "other"
    if red_flag or critical:
        severity = "critical"
    else:
        severity = tree["severity"]
        if suspects and suspects[0] != tree_cat and severity in ("minor", "unknown"):
            severity = "urgent"                         # logic found something the tree missed
        if cat in NEVER_MINOR and severity in ("minor", "unknown"):
            severity = "urgent"                         # heart, stroke, breathing are never minor
    uncertain = (not suspects) and tree["category"] == "other" and not red_flag

    # Routing: live map if a real location was given, else the offline demo map
    hospital = best = nearest = live_res = None
    label = zone
    route_cat = "other" if severity in ("minor", "unknown") or cat == "mild" else cat
    if loc:
        label = loc["label"]
        try: live_res = route_live(loc, route_cat, severity)
        except live.LiveError as e: loc_error, loc_detail = "network", str(e)
        except Exception as e: loc_error, loc_detail = "network", f"{type(e).__name__}: {e}"
        if live_res is None and not loc_error: loc_error = "nohospital"
        if loc_error: print("[live mode]", loc_error, loc_detail, file=sys.stderr)
    if live_res:
        hospital = live_res["ranked"][0]
    elif zone:
        dcity = ZONE_CITY[zone]; label = f"{zone}, {dcity}"
        hids = CITIES[dcity]["hospitals"]
        sim_facts = list(NEEDS) + [("HasSpecialty", h, sp) for h in hids for sp in HOSPITALS[h]["specialties"]]
        capable = query(("CanTreat", "?h", route_cat), "?h", sim_facts, RULES)    # backward chaining
        if severity in ("minor", "unknown"):
            goals = {h: 0 for h in capable}                                       # a clinic visit needs no free bed
        else:
            goals = {h: (6 if HOSPITALS[h]["beds"] <= 2 else 0) for h in capable if HOSPITALS[h]["beds"] > 0}
        best = astar(dcity, zone, goals)                                          # CO3
        nearest = astar(dcity, zone, {h: 0 for h in hids})
        hospital = HOSPITALS[best["hospital"]] if best else None
    eta = live_res["ranked"][0]["eta_min"] if live_res else (best["minutes"] if best else "?")
    plan = make_plan(cat, severity, hospital, label, eta)

    result = {
        "category": cat, "severity": severity, "uncertain": uncertain, "override": red_flag,
        "needs_ambulance": severity == "critical", "location_known": bool(hospital or zone or loc),
        "loc_error": None if hospital else loc_error, "loc_detail": loc_detail, "live": bool(live_res), "precision": loc.get("precision") if loc else None,
        "source": live.LAST_SOURCE if live_res else None,
        "precision": (loc or {}).get("precision"),
        "specialist": SPECIALIST["mild"] if severity == "minor" else SPECIALIST.get(cat, SPECIALIST["other"]),
        "age_assumed": assumed, "symptoms": sorted(ctx["symptoms"]), "triage_path": tree["path"],
        "hospital": (hospital if live_res else ({"id": best["hospital"], **hospital, "eta_min": best["minutes"], "route": best["path"]} if best else None)),
        "alternatives": live_res["ranked"][1:3] if live_res else [], "estimated": bool(live_res and live_res["estimated"]),
        "nearest_id": live_res["nearest_id"] if live_res else (nearest["hospital"] if nearest else None), "plan": plan,
    }
    result["reply"] = compose_reply(message, result)
    return result

def compose_reply(message, r):
    sev, lines = r["severity"], []
    if sev == "critical":
        lines.append("This looks CRITICAL. Call 108 immediately.")
    elif sev == "urgent":
        lines.append(f"This looks urgent (suspected: {r['category']}). Get to a hospital now. Call 108 if they cannot travel safely or get worse.")
    elif sev == "minor":
        lines.append("This does not look like an emergency that needs an ambulance, but please get it checked by a doctor today.")
    else:
        lines.append("I'm not confident I understood this. If there's any doubt, call 108 now or speak to a doctor.")
    if r["hospital"]:
        h = r["hospital"]
        label = "Place to see a doctor" if sev in ("minor", "unknown") else "Best hospital"
        bits = [f"~{h['eta_min']} min drive" + (" (estimated)" if r["estimated"] else "")]
        if "beds" in h:
            bits.append(f"{h['beds']} bed" + ("" if h["beds"] == 1 else "s") + f", can treat {r['category']}")
        if h.get("phone"): bits.append("tel " + h["phone"])
        txt = f"{label}: {h['name']} ({', '.join(bits)})"
        if h.get("note"): txt += f" - {h['note']}"
        if sev in ("critical", "urgent") and r["nearest_id"] and r["nearest_id"] != h["id"]:
            txt += ". Chosen over a closer hospital because that one is not confirmed to handle this case" + ("" if r["live"] else " or has no free beds")
        lines.append(txt + ".")
        if r["live"]:
            lines.append(f"Directions: https://www.google.com/maps/dir/?api=1&destination={h['lat']},{h['lon']}&travelmode=driving")
            if r["alternatives"]:
                lines.append("Other options: " + "; ".join(f"{x['name']} (~{x['eta_min']} min)" for x in r["alternatives"]))
            lines.append("Real-time bed availability is not known, so call ahead to confirm.")
            if r["precision"] in ("area", "city"):
                lines.append(f"Note: I could only locate your {r['precision']}, not the exact street, so times are measured from its centre. "
                             "Try adding a nearby landmark or main road for a better result.")
        if sev != "unknown":
            lines.append(f"Type of doctor: {r['specialist']}. The emergency team will see them first.")
    elif r["loc_error"] == "notfound":
        lines.append("I couldn't find that place. Check the spelling, or add a nearby landmark or main road.")
    elif r["loc_error"] == "network":
        lines.append("I couldn't reach the online map service. Call 108, or switch to the offline demo map.\nTechnical detail: " + r["loc_detail"])
    elif r["loc_error"] == "nohospital":
        lines.append("I found your location but no hospitals in the map data nearby. Call 108.")
    elif not r["location_known"]:
        lines.append("I don't know where you are, so I can't pick a hospital yet. Enter your city and area (and lane or cross if you know it), or use GPS, then send your message again.")
    if r["live"] and r["source"] == "cache":
        lines.append("Note: the online hospital service was unreachable, so this uses hospital data saved from an earlier lookup of this area.")
    lines.append("What to do now:\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(r["plan"], 1)))
    if r["age_assumed"]: lines.append("(I assumed the patient is over 40. Tell me the actual age.)")
    lines.append("GoldenHour AI supports triage only. It does not replace a doctor or 108.")
    draft = "\n\n".join(lines)

    key = os.getenv("OPENAI_API_KEY")
    if not key: return draft
    try:  # LLM only rewrites wording; it never changes the decision. Input is privacy-masked.
        from openai import OpenAI
        out = OpenAI(api_key=key).chat.completions.create(
            model="gpt-4o-mini", temperature=0.2,
            messages=[{"role": "system", "content": "Rewrite this emergency guidance in a calm, clear, friendly tone. "
                       "Keep every instruction, the severity, the hospital and any web links exactly as given. Add nothing medical."},
                      {"role": "user", "content": mask(draft)}])
        return out.choices[0].message.content
    except Exception:
        return draft
