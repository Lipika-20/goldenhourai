"""CO1: the agent - understands the message, keeps context, decides the next action."""
import os, re, sys
from data import HOSPITALS, CITIES, ZONE_CITY
from triage import triage
from logic import RULES, NEEDS, query, holds
from routing import astar
from planner import make_plan, drive_first, SPECIALIST
from privacy import mask
import live, time, voice, doctors, roster, difflib
from cities import CITY_CENTRES

SYMPTOMS = {
    "chest_pain": ["chest pain", "chest tight", "pain in chest", "pain in the chest", "heart attack"],
    "sweating": ["sweat"], "unconscious": ["unconscious", "unresponsive", "not responding", "passed out", "fainted and"],
    "not_breathing": ["not breathing", "stopped breathing", "no pulse"],
    "severe_bleeding": ["bleeding heavily", "severe bleeding", "lot of blood", "bleeding a lot", "not stopping", "won't stop", "wont stop", "will not stop", "profusely", "blood everywhere", "heavy bleeding", "bleeding badly", "bleeding too much", "lots of blood", "too much blood",
                        "losing blood", "blood loss", "covered in blood", "blood is coming", "blood coming out", "blood is flowing"],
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
# danger words are also searched in the speech recogniser's other guesses (idea from US 11,607,182: lower threshold for danger words)
# speech and typing mistakes in the words that matter most (checked, not guessed: a fixed list plus a strict spelling match)
TYPO_FIX = {"blooding": "bleeding", "bleading": "bleeding", "bleedin": "bleeding", "bleding": "bleeding", "breething": "breathing",
            "breating": "breathing", "unconcious": "unconscious", "unconsious": "unconscious", "acident": "accident", "accidant": "accident",
            "axident": "accident", "sweeting": "sweating", "swetting": "sweating", "seizer": "seizure", "siezure": "seizure",
            "vomitting": "vomiting", "chestpain": "chest pain"}
FUZZY_WORDS = ["bleeding", "breathing", "unconscious", "seizure", "accident", "sweating", "vomiting", "fainted", "choking", "drooping", "slurred"]
NOT_TYPOS = {"feeding", "heading", "reading", "leading", "building", "breeding", "speeding", "seeding", "needing", "wedding", "breathe", "breath", "breathless", "bleed"}

def fix_typos(text):
    def fix(m):
        w, lw = m.group(0), m.group(0).lower()
        if lw in TYPO_FIX: return TYPO_FIX[lw]
        if len(lw) >= 6 and lw not in FUZZY_WORDS and lw not in NOT_TYPOS:
            c = difflib.get_close_matches(lw, FUZZY_WORDS, n=1, cutoff=0.85)
            if c and c[0][0] == lw[0]: return c[0]
        return w
    return re.sub(r"[A-Za-z']+", fix, text)

DANGER_WORDS = {"unconscious", "not_breathing", "severe_bleeding", "seizure", "chest_pain"}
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

def prefer_decision(severity, is_capable, gap):
    """Should the user's preferred hospital replace the system's top pick? Safety first for serious cases."""
    if severity in ("minor", "unknown"): return True, ""
    if not is_capable: return False, "it is not confirmed to treat this kind of case"
    limit = 10 if severity == "critical" else 15
    if gap > limit: return False, f"it would take about {round(gap)} minutes longer"
    return True, ""

def route_live(loc, route_cat, severity, prefer="", when=None):
    hs = live.find_hospitals(loc["lat"], loc["lon"])
    if not hs: return None
    facts = list(NEEDS) + [("HasSpecialty", h["id"], sp) for h in hs for sp in h["specialties"]]
    capable = set(query(("CanTreat", "?h", route_cat), "?h", facts, RULES))   # backward chaining again
    cands = live.shortlist(hs, loc["lat"], loc["lon"], capable, severity)
    pref_hs = live.match_name(hs, prefer, loc["lat"], loc["lon"]) if prefer.strip() else []
    cands += [h for h in pref_hs if h["id"] not in {c["id"] for c in cands}]
    try: times, est = live.drive_minutes(loc["lat"], loc["lon"], cands), False
    except Exception:
        times = {h["id"]: live.haversine_km(loc["lat"], loc["lon"], h["lat"], h["lon"]) * 2.0 for h in cands}; est = True
    ranked = live.rank(cands, times, capable, route_cat, severity, when)
    if not ranked: return None
    info = None
    if prefer.strip():
        info = {"query": prefer.strip(), "status": "not_found"}
        pref = next((h for h in ranked if h["id"] in {p["id"] for p in pref_hs}), None)
        if pref:
            best = ranked[0]
            info["hospital"] = pref
            if pref is best: info["status"] = "same"
            else:
                ok, why = prefer_decision(severity, pref["id"] in capable, pref["score"] - best["score"])
                if ok:
                    ranked.remove(pref); ranked.insert(0, pref)
                    info.update(status="chosen", replaced=best)
                else: info.update(status="not_chosen", reason=why, best=best)
    return {"ranked": ranked, "nearest_id": min(times, key=times.get), "estimated": est, "prefer": info,
            "capable_names": sorted(h["name"] for h in hs if h["id"] in capable),
            "backup": live.backup_options(hs, loc["lat"], loc["lon"], ranked[0])}

def find_backup(live_res, best, dcity, zone):
    """Backup hospital in case the patient gets worse on the way (idea from US 6,944,536: facilities along a travel route).
    1) a hospital on or near the route, 2) else the nearest other emergency hospital, 3) else say plainly that none was found."""
    if live_res:
        b = live_res.get("backup")
        if b: return {"name": b["name"], "kind": "on_route", "off_route_km": b.get("off_route_km")}
        if len(live_res["ranked"]) > 1:
            x = live_res["ranked"][1]
            return {"name": x["name"], "kind": "alternative", "eta": x["eta_min"]}
        return {"kind": "none"}
    if best:
        for n in best["path"][1:-1]:
            if n in HOSPITALS and HOSPITALS[n]["beds"] >= 2: return {"name": HOSPITALS[n]["name"], "kind": "on_route"}
        options = []
        for h2 in CITIES[dcity]["hospitals"]:
            if h2 != best["hospital"] and HOSPITALS[h2]["beds"] >= 2:
                b = astar(dcity, zone, {h2: 0})
                if b: options.append((b["minutes"], h2))
        if options:
            m, h2 = min(options)
            return {"name": HOSPITALS[h2]["name"], "kind": "alternative", "eta": round(m, 1)}
    return {"kind": "none"}

def build_doctor(route_cat, hospital, live_res, best, dcity, zone, capable_ids, now):
    """Doctor to consult at the chosen hospital, alternatives, and a faster hospital if nobody is on duty (see doctors.py)."""
    spec = live.NEED_MAP.get(route_cat, "general")
    chosen = hospital["name"]
    if live_res:
        docs = roster.all_docs(chosen)
        others = [{"name": x["name"], "eta": x["eta_min"], "docs": roster.all_docs(x["name"])} for x in live_res["ranked"][1:4]]
        return doctors.advise(chosen, spec, now, docs, others, "roster" if docs else None)
    hid = best["hospital"]
    others = []
    for h2 in capable_ids:
        if h2 == hid or HOSPITALS[h2]["beds"] <= 0: continue
        b = astar(ZONE_CITY[zone], zone, {h2: 0})
        if b: others.append({"name": HOSPITALS[h2]["name"], "eta": round(b["minutes"], 1), "docs": doctors.demo_docs(h2)})
    others.sort(key=lambda o: o["eta"])
    return doctors.advise(chosen, spec, now, doctors.demo_docs(hid), others, "demo")

def handle(message, zone="", session_id="default", lat=None, lon=None, place="", city="", area="", street="", prefer="", lang="en", when="now", alts=None):
    ctx = SESSIONS.setdefault(session_id, {"symptoms": set(), "age": None, "text": "", "n": 0})
    ctx["n"] = ctx.get("n", 0) + 1
    zone = zone if zone in ZONE_CITY else None         # never guess the location
    loc, loc_error, loc_detail = resolve_location(ctx, city, area, street, place, lat, lon)
    message_en = fix_typos(voice.to_english(message, lang))        # Hindi, Kannada, Tamil, Telugu, Malayalam words -> English phrases
    syms, age, assumed = extract(message_en)
    alt_added = []
    for alt in (alts or []):
        for s in extract(fix_typos(voice.to_english(alt, lang)))[0]:
            if s in DANGER_WORDS and s not in syms: syms.append(s); alt_added.append(s)
    ctx["symptoms"] |= set(syms)                       # keep context across turns
    ctx["age"] = age or ctx["age"]
    ctx["text"] += " " + message_en.lower()               # triage sees the whole conversation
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
    clarify = assumed_serious = False
    if uncertain:
        if not ctx.get("asked"):
            ctx["asked"] = clarify = True                # first time: ask what happened, age, awake and breathing
        else:
            assumed_serious, severity, cat = True, "urgent", "other"   # still unclear: treat as serious and say so

    # Routing: live map if a real location was given, else the offline demo map
    hospital = best = nearest = live_res = prefer_info = None
    capable_names = []; capable_ids = []; dcity = None
    label = zone
    route_cat = "other" if severity in ("minor", "unknown") or cat == "mild" else cat
    if loc and not clarify:
        label = loc["label"]
        try: live_res = route_live(loc, route_cat, severity, prefer, doctors.resolve_when(when))
        except live.LiveError as e: loc_error, loc_detail = "network", str(e)
        except Exception as e: loc_error, loc_detail = "network", f"{type(e).__name__}: {e}"
        if live_res is None and not loc_error: loc_error = "nohospital"
        if loc_error: print("[live mode]", loc_error, loc_detail, file=sys.stderr)
    if live_res:
        hospital = live_res["ranked"][0]
        capable_names = live_res["capable_names"]
    elif zone and not clarify:
        dcity = ZONE_CITY[zone]; label = f"{zone}, {dcity}"
        hids = CITIES[dcity]["hospitals"]
        sim_facts = list(NEEDS) + [("HasSpecialty", h, sp) for h in hids for sp in HOSPITALS[h]["specialties"]]
        capable = query(("CanTreat", "?h", route_cat), "?h", sim_facts, RULES)    # backward chaining
        capable_names = [HOSPITALS[h]["name"] for h in capable]
        capable_ids = list(capable)
        if severity in ("minor", "unknown"):
            goals = {h: 0 for h in capable}                                       # a clinic visit needs no free bed
        else:
            goals = {h: (6 if HOSPITALS[h]["beds"] <= 2 else 0) for h in capable if HOSPITALS[h]["beds"] > 0}
        best = astar(dcity, zone, goals)                                          # CO3
        if best:   # keep the crowding penalty in the decision (cost) but show the true travel time
            best["cost"] = best["minutes"]; best["minutes"] = round(best["minutes"] - goals.get(best["hospital"], 0), 1)
        nearest = astar(dcity, zone, {h: 0 for h in hids})
        if prefer.strip():                                                         # preferred hospital (offline map)
            pid = next((h for h in hids if live.name_matches(prefer, HOSPITALS[h]["name"])), None)
            prefer_info = {"query": prefer.strip(), "status": "not_found"}
            if pid:
                easy = severity in ("minor", "unknown")
                pen = 0 if easy else (6 if HOSPITALS[pid]["beds"] <= 2 else 0)
                pb = astar(dcity, zone, {pid: pen}) if (easy or HOSPITALS[pid]["beds"] > 0) else None
                if pb: pb["cost"] = pb["minutes"]; pb["minutes"] = round(pb["minutes"] - pen, 1)
                prefer_info["hospital"] = {"name": HOSPITALS[pid]["name"], "eta_min": pb["minutes"] if pb else None, "phone": ""}
                if pb and best and pb["hospital"] == best["hospital"]: prefer_info["status"] = "same"
                elif pb:
                    ok, why = prefer_decision(severity, pid in capable, pb["cost"] - (best["cost"] if best else pb["cost"]))
                    if ok:
                        prefer_info.update(status="chosen", replaced=HOSPITALS[best["hospital"]] if best else None); best = pb
                    else: prefer_info.update(status="not_chosen", reason=why, best=HOSPITALS[best["hospital"]] if best else None)
                else: prefer_info.update(status="not_chosen", reason="it has no free beds", best=HOSPITALS[best["hospital"]] if best else None)
        hospital = HOSPITALS[best["hospital"]] if best else None
    eta = live_res["ranked"][0]["eta_min"] if live_res else (best["minutes"] if best else "?")
    sy = ctx["symptoms"]
    must_call = bool(sy & {"unconscious", "not_breathing", "seizure"}) or ("head_injury" in sy and bool(sy & {"vomiting", "confusion"}))
    must_call = must_call or cat not in ("cardiac", "stroke")   # accidents, burns, breathing, unknown: paramedics needed on scene
    drive = drive_first(severity, must_call, hospital, eta)
    plan = make_plan(cat, severity, hospital, label, eta, must_call)
    now = doctors.resolve_when(when)
    doctor = backup = None
    if hospital and not clarify and severity != "unknown":
        doctor = build_doctor(route_cat, hospital, live_res, best, dcity, zone, capable_ids, now)
        if severity in ("critical", "urgent"):    # idea from US 6,944,536: a facility along the route, kept only if it can take emergencies
            backup = find_backup(live_res, best, dcity, zone)

    # ---- evidence for each course outcome (shown in the page and by show_cos.py) ----
    nearest_name = None
    if live_res: nearest_name = next((h["name"] for h in live_res["ranked"] if h["id"] == live_res["nearest_id"]), None)
    elif nearest: nearest_name = HOSPITALS[nearest["hospital"]]["name"]
    chosen = hospital["name"] if hospital else None
    fired = (["RedFlag(p)"] if red_flag else []) + [f"Suspect(p, {c})" for c in suspects] + (["Critical(p)"] if critical else [])
    fact_txt = [f"{f[0]}({', '.join(f[1:])})" for f in facts if f[0] in ("Symptom", "AgeOver40")]
    transport = {"critical": ("go to hospital now, another adult driving (108 as backup)" if drive else
                              "call 108" if must_call else "call 108, or drive if someone else can"),
                 "urgent": "go to hospital now, someone else driving", "minor": "see a doctor, no ambulance"}.get(
                 severity, "unsure: call 108 or see a doctor")
    cap_txt = ", ".join(capable_names[:6]) + (f" (+{len(capable_names) - 6} more)" if len(capable_names) > 6 else "") if capable_names else "none found"
    trace = [
        {"co": "CO1", "title": "Intelligent agent", "where": "agent.py: extract(), handle(), session context",
         "lines": [f"Symptoms understood so far: {', '.join(sorted(ctx['symptoms'])) or 'none'}",
                   f"Age: {ctx['age'] if ctx['age'] else 'not given'}" + (" (assumed from the word used)" if assumed else ""),
                   f"Messages remembered in this session: {ctx['n']}"]},
        {"co": "CO2", "title": "BFS and DFS search", "where": "triage.py: bfs_category(), dfs_leaf()",
         "lines": ["Path in the triage tree: " + " > ".join(tree["path"]), f"Severity from the tree: {tree['severity']}"]},
        {"co": "CO3", "title": "A* heuristic search", "where": "routing.py: astar(); live.py: shortlist(), rank()",
         "lines": ["Method: " + ("straight-line shortlist, then real road times, ranked by time plus penalties" if live_res
                                else "A* on the demo road graph, f(n) = g(n) + h(n)"),
                   f"Chosen: {chosen} (~{eta} min)" if chosen else "No hospital chosen (location missing or map unavailable)",
                   ("The nearest hospital was " + nearest_name + (", but it was not chosen (capability or capacity)" if nearest_name != chosen
                                                                   else ", and it is also the chosen one")) if nearest_name else "Nearest hospital: unknown"]},
        {"co": "CO4", "title": "First-order logic", "where": "logic.py: RULES, unify()",
         "lines": ["Facts: " + (", ".join(fact_txt) or "none"), "Rules that fired: " + (", ".join(fired) or "none (no danger sign or suspected condition)")]},
        {"co": "CO5", "title": "Reasoning and planning", "where": "logic.py: prove(); planner.py: make_plan()",
         "lines": [f"Backward chaining, CanTreat(h, {route_cat}), proved these hospitals: {cap_txt}",
                   f"Planner built {len(plan)} steps. Transport advice: {transport}"]},
    ]

    result = {
        "category": cat, "severity": severity, "uncertain": uncertain, "override": red_flag,
        "needs_ambulance": severity == "critical" and not drive, "must_call": must_call, "drive_first": drive, "location_known": bool(hospital or zone or loc),
        "loc_error": None if hospital else loc_error, "loc_detail": loc_detail, "live": bool(live_res), "precision": loc.get("precision") if loc else None,
        "source": live.LAST_SOURCE if live_res else None,
        "precision": (loc or {}).get("precision"),
        "specialist": SPECIALIST["mild"] if severity == "minor" else SPECIALIST.get(cat, SPECIALIST["other"]),
        "age_assumed": assumed, "symptoms": sorted(ctx["symptoms"]), "triage_path": tree["path"],
        "hospital": (hospital if live_res else ({"id": best["hospital"], **hospital, "eta_min": best["minutes"], "route": best["path"]} if best else None)),
        "alternatives": live_res["ranked"][1:3] if live_res else [], "estimated": bool(live_res and live_res["estimated"]),
        "prefer": (live_res.get("prefer") if live_res else prefer_info),
        "nearest_id": live_res["nearest_id"] if live_res else (nearest["hospital"] if nearest else None), "plan": plan, "trace": trace,
        "alt_alarm": alt_added, "clarify": clarify, "demo_map": bool(zone and not live_res and hospital), "assumed_serious": assumed_serious, "doctor": doctor, "backup": backup,
        "when_label": doctors.when_label(when, now), "lang": lang,
    }
    result["reply"] = compose_reply(message, result)
    result["spoken"] = voice.spoken_summary(lang, result)
    result["reply_local"] = voice.gpt_translate(result["reply"], lang)   # only if an OpenAI key is set
    return result

def doctor_lines(r):
    d = r.get("doctor")
    if not d: return []
    when = f" (simulated time {r['when_label']})" if r.get("when_label") else ""
    if not d["roster"]:
        return [f"I do not have a verified doctor roster for {d['hospital']}. Ask the casualty desk for the on-duty {d['spec_title']}."
                + (" It is night: go to the casualty (emergency) department, where duty doctors treat emergencies, and confirm by phone." if d["night"] else "")]
    out = []
    if d.get("sample"):
        out.append("SAMPLE ROSTER: the doctor names and shifts below are fictional, entered only to demonstrate the feature. They are not this hospital's real staff.")
    p = d["primary"]
    out.append(f"Doctor to consult{when}: {p['name']}, {d['spec_title']} at {d['hospital']}, {p['status']}." if p
               else f"Doctor availability{when}: no {d['spec_title']} is on duty at {d['hospital']} right now.")
    if d["alternatives"]:
        out.append("If that doctor is not available: " + "; ".join(f"{a['name']} ({a['status']})" for a in d["alternatives"]) + ".")
    if d["backup"]:
        b = d["backup"]
        out.append(f"Faster option: {b['hospital']} (~{b['eta']} min) has {b['name']}, {d['spec_title']}, on duty now.")
    if d["source"] == "demo":
        out.append("These schedules are simulated demo data, so confirm by phone before relying on them.")
    elif d.get("sample"):
        out.append("To find out who is really on duty, phone the hospital's casualty desk.")
    else:
        out.append(f"Roster entered by the hospital or the team, last updated {d.get('ago') or 'at an unknown time'}"
                   + (": it may be OUTDATED, so confirm by phone." if d.get("stale") else ". Please still confirm by phone."))
    return out

def compose_reply(message, r):
    if r.get("clarify"):
        return ("I want to get this right. Please tell me what happened, the patient's age, and whether the patient is awake and "
                "breathing normally. If this may be life-threatening, call 108 now.\n\n"
                "GoldenHour AI supports triage only. It does not replace a doctor or 108.")
    sev, lines = r["severity"], []
    if sev == "critical":
        if r["drive_first"]:
            lines.append("This looks CRITICAL. Get the patient to the hospital now: another adult should drive. "
                         "Call 108 instead if no one can drive or they get worse.")
        elif r["must_call"]:
            lines.append("This looks CRITICAL. Call 108 immediately.")
        else:
            lines.append("This looks CRITICAL. Call 108 now, or leave for the hospital at once if another adult can drive.")
    elif sev == "urgent" and r.get("assumed_serious"):
        lines.append("I could not tell what is wrong, so to be safe I am treating this as serious. I assumed the patient is an adult; "
                     "tell me if that is wrong. Get to a hospital now, or call 108.")
    elif sev == "urgent":
        lines.append(f"This looks urgent (suspected: {r['category']}). Get to a hospital now. Call 108 if they cannot travel safely or get worse.")
    elif sev == "minor":
        lines.append("This does not look like an emergency that needs an ambulance, but please get it checked by a doctor today.")
    else:
        lines.append("I'm not confident I understood this. If there's any doubt, call 108 now or speak to a doctor.")
    if r.get("alt_alarm"):
        lines.append("Voice check: a danger word (" + ", ".join(x.replace("_", " ") for x in r["alt_alarm"])
                     + ") was heard in another interpretation of your speech, so I treated this as more serious to be safe.")
    if r["hospital"]:
        h = r["hospital"]
        label = "Place to see a doctor" if sev in ("minor", "unknown") else "Best hospital"
        bits = [f"~{h['eta_min']} min drive" + (" (estimated)" if r["estimated"] else "")]
        if "beds" in h:
            bits.append(f"{h['beds']} bed" + ("" if h["beds"] == 1 else "s") + f", can treat {r['category']}")
        txt = f"{label}: {h['name']} ({', '.join(bits)})"
        if h.get("note"): txt += f" - {h['note']}"
        if sev in ("critical", "urgent") and r["nearest_id"] and r["nearest_id"] != h["id"]:
            txt += ". Chosen over a closer hospital because " + ("it is better suited to this emergency (capability or emergency department)" if r["live"] else "that one cannot treat this case or has no free beds")
        lines.append(txt + ".")
        if live.phone_link(h.get("phone", "")): lines.append(f"Phone: {h['phone']} (tel:{live.phone_link(h['phone'])})")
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
    lines += doctor_lines(r)
    b = r.get("backup")
    if b and b["kind"] == "on_route":
        lines.append(f"Backup on the way: {b['name']}" + (f" (about {b['off_route_km']} km from your route)" if b.get("off_route_km") is not None else ", on the same route")
                     + ". If the patient gets worse during the journey, stop there.")
    elif b and b["kind"] == "alternative":
        lines.append(f"Backup hospital: {b['name']} (~{b['eta']} min from you, not on the direct route). If the patient gets worse, go there or call 108.")
    elif b and b["kind"] == "none":
        lines.append("No other hospital with an emergency department was found near your route, so if the patient gets worse, call 108.")
    p = r.get("prefer")
    if p and r["hospital"]:
        ph = p.get("hospital") or {}
        pn = ph.get("name", p["query"])
        eta = f" (~{ph['eta_min']} min)" if ph.get("eta_min") is not None else ""
        if p["status"] == "not_found":
            lines.append(f"You asked for '{p['query']}', but I could not find a hospital with that name near this location.")
        elif p["status"] == "same":
            lines.append(f"You asked for {p['query']}: {pn}{eta} is also the best choice.")
        elif p["status"] == "chosen":
            was = (p.get("replaced") or {}).get("name")
            lines.append(f"You asked for {p['query']}, so I recommended {pn}{eta}." + (f" The system's own top pick was {was}." if was else ""))
        else:
            bn = (p.get("best") or {}).get("name", "the recommended hospital")
            lines.append(f"You asked for {p['query']} ({pn}{eta}). I kept {bn} as the main recommendation because {p['reason']}. "
                         f"If you still prefer {pn}, call them first and ask whether they can handle this case right now.")
            if live.phone_link(ph.get("phone", "")):
                lines.append(f"Phone for {pn}: {ph['phone']} (tel:{live.phone_link(ph['phone'])})")
    if sev == "minor":
        lines.append("Want to talk to a doctor first? The Government of India's free eSanjeevani service offers online consultations: "
                     "https://services.india.gov.in/service/detail/esanjeevani-national-telemedicine-service\n"
                     "I cannot book appointments or connect you to a doctor myself.")
    if r["live"] and r["source"] == "cache":
        lines.append("Note: the online hospital service was unreachable, so this uses hospital data saved from an earlier lookup of this area.")
    lines.append("What to do now:\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(r["plan"], 1)))
    if r["age_assumed"]: lines.append("(I assumed the patient is over 40. Tell me the actual age.)")
    lines.append("GoldenHour AI supports triage only. It does not replace a doctor or 108.")
    if r.get("demo_map"):
        lines.insert(0, "DEMO MAP: the hospitals, beds and doctors on this offline map are invented for demonstration. For real hospitals, enter the city, area and street above.")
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