"""Checks for the voice, doctor, backup-hospital and clarify features. Run:  python test_features.py"""
import os, tempfile
from datetime import datetime
import agent, doctors, live, voice

def ok(name, cond):
    print(("PASS  " if cond else "FAIL  ") + name); assert cond, name

# 1. spoken words in five languages reach the same rule engine (father + chest pain + sweating -> critical cardiac)
SAY = {"hi": "मेरे पिताजी को सीने में दर्द है और पसीना आ रहा है", "kn": "ನನ್ನ ತಂದೆಗೆ ಎದೆ ನೋವು ಮತ್ತು ಬೆವರು ಇದೆ",
       "ta": "என் அப்பாவுக்கு நெஞ்சு வலி, வியர்க்கிறது", "te": "మా నాన్నకు ఛాతీ నొప్పి, చెమటలు వస్తున్నాయి",
       "ml": "എന്റെ അച്ഛന് നെഞ്ചുവേദനയും വിയർപ്പും ഉണ്ട്"}
for code, sentence in SAY.items():
    r = agent.handle(sentence, zone="Indiranagar", session_id="v" + code, lang=code)
    ok(f"{voice.NAMES[code]} chest pain + sweating -> critical cardiac", r["severity"] == "critical" and r["category"] == "cardiac")
    ok(f"{voice.NAMES[code]} spoken answer mentions 108", "108" in r["spoken"])
r = agent.handle("बहुत खून बह रहा है, एक्सीडेंट हुआ है", zone="Koramangala", session_id="v2", lang="hi")
ok("Hindi accident + heavy bleeding -> critical trauma", r["severity"] == "critical" and r["category"] == "trauma")

# 2. doctor availability by day and time (demo roster)
def at(day, hh, mm=0): return datetime(2026, 12, 20 + (day - 6) % 7 if day != 6 else 20, hh, mm)   # 20 Dec 2026 is a Sunday
SUN, WED = 6, 2
mary, lake = doctors.demo_docs("BLR-H1"), doctors.demo_docs("BLR-H2")
for label, t in [("Sunday 11:00", at(SUN, 11)), ("night 02:00", at(SUN, 2)), ("Sunday 19:00", at(SUN, 19))]:
    a = doctors.advise("St. Mary's", "cardiology", t, mary, [], "demo")
    ok(f"large hospital always has a cardiologist ({label})", a["primary"] is not None)
night = at(SUN, 2)
a = doctors.advise("Lakeview", "cardiology", night, lake, [{"name": "St. Mary's", "eta": 8, "docs": mary}], "demo")
ok("small hospital at night: nobody on duty, faster option found elsewhere", a["primary"] is None and a["backup"] and a["backup"]["hospital"] == "St. Mary's")
a = doctors.advise("St. Mary's", "cardiology", at(SUN, 11), mary, [], "demo")
ok("alternatives are listed with their next shift", len(a["alternatives"]) >= 1 and "next" in a["alternatives"][0]["status"])
ok("shift end time is exact", doctors.advise("St. Mary's", "cardiology", datetime(2026, 12, 20, 11, 7), mary, [], "demo")["primary"]["status"].endswith("16:00."[:-1]))

# 3. real hospitals: names come only from doctors.csv, never invented
tmp = os.path.join(tempfile.mkdtemp(), "d.csv")
open(tmp, "w", encoding="utf-8").write("# test\nhospital_contains,doctor,specialty,days,start,end,source\nTest Hospital,Dr. Test One,cardiology,Mon-Sat,09:00,17:00,test file\n")
doctors.CSV_PATH = tmp
docs = doctors.csv_docs("The Test Hospital Bengaluru")
ok("doctors.csv roster is read", len(docs) == 1 and docs[0]["days"] == set(range(6)))
ok("no roster for an unknown real hospital", doctors.csv_docs("Some Other Hospital") == [])
a = doctors.advise("Some Other Hospital", "cardiology", night, [], [], None)
ok("no verified roster -> no doctor name is made up", a["roster"] is False and a["primary"] is None)

# 4. backup hospital along the route
hs = [{"id": "a", "lat": 12.95, "lon": 77.60, "emergency": ""}, {"id": "far", "lat": 13.2, "lon": 77.9, "emergency": ""},
      {"id": "noer", "lat": 12.96, "lon": 77.65, "emergency": "no"}]
ok("only an emergency-capable hospital close to the route is suggested",
   [h["id"] for h in live.en_route(hs, 12.93, 77.58, {"id": "dest", "lat": 12.99, "lon": 77.70})] == ["a"])

# 5. unclear message: ask first, then assume serious and give a full plan
r1 = agent.handle("she is not feeling good", zone="Indiranagar", session_id="cl")
ok("first unclear message asks for an explanation", r1["clarify"] and r1["severity"] == "unknown" and "awake" in r1["reply"])
r2 = agent.handle("I do not know", zone="Indiranagar", session_id="cl")
ok("second unclear message gives a full plan with the assumption stated",
   r2["assumed_serious"] and r2["severity"] == "urgent" and r2["hospital"] and "assumed" in r2["reply"])

# 6. danger words are also taken from the recogniser's other guesses
r = agent.handle("something happened to him", zone="Indiranagar", session_id="al", alts=["he is not breathing"])
ok("danger word in an alternative guess raises the alarm", r["severity"] == "critical")
print("\nAll feature checks passed.")

# ---- fixes after the first real use ----
print("\nChecks added after real use:")
r = agent.handle("My father got severe accident of the road and his blooding", zone="Koramangala", session_id="fx1")
ok("'severe accident ... blooding' -> critical trauma, ambulance advised", r["severity"] == "critical" and r["category"] == "trauma" and r["must_call"])
ok("typo 'unconcious' and 'breething' are corrected", agent.fix_typos("he is unconcious and not breething") == "he is unconscious and not breathing")
ok("normal words are not 'corrected'", agent.fix_typos("he is feeding the baby and reading") == "he is feeding the baby and reading")
HOSP = [{"id": "e", "name": "Nethradhama Superspeciality Eye Hospital", "lat": 12.97, "lon": 77.59, "emergency": "", "explicit": set(), "broad": False, "specialties": {"general"}},
        {"id": "f", "name": "Sankeerthana Hospital and Fertility Center", "lat": 12.97, "lon": 77.59, "emergency": "", "explicit": set(), "broad": False, "specialties": {"general"}},
        {"id": "p", "name": "Hema Poly Clinic", "lat": 12.97, "lon": 77.59, "emergency": "", "explicit": set(), "broad": False, "specialties": {"general"}},
        {"id": "g", "name": "City General Hospital", "lat": 12.98, "lon": 77.6, "emergency": "yes", "explicit": set(), "broad": True, "specialties": {"general"}}]
ok("accident: eye hospital, fertility centre and polyclinic are not suggested", [h["id"] for h in live.shortlist(HOSP, 12.97, 77.59, {"g"}, "urgent")] == ["g"])
ok("minor illness: polyclinic allowed, eye and fertility still not", sorted(h["id"] for h in live.shortlist(HOSP, 12.97, 77.59, {"g"}, "minor")) == ["g", "p"])
ok("an eye hospital is not treated as a multispecialty hospital", live.infer_specialties({"name": "Nethradhama Superspeciality Eye Hospital"})[1] is False)
ok("no roster: the doctor type stays 'trauma surgeon' (not 'general physician')",
   doctors.advise("X", "trauma", datetime(2026, 12, 20, 11), [], [], None)["spec_title"] == "trauma surgeon")
print("\nAll feature checks passed (including the fixes).")

# ---- night-aware ranking and the hospital roster ----
print("\nChecks for night-aware ranking and the duty roster:")
import tempfile, roster
SUN2AM, MON10 = datetime(2026, 12, 20, 2, 0), datetime(2026, 12, 21, 10, 0)
ok("24/7 hospital is open at 2 AM", live.open_state("24/7", SUN2AM) is True)
ok("'Mo-Sa 09:00-17:00' is closed on Sunday and open on Monday 10:00",
   live.open_state("Mo-Sa 09:00-17:00", SUN2AM) is False and live.open_state("Mo-Sa 09:00-17:00", MON10) is True)
ok("'Mo-Fr 09:00-18:00; Sa 09:00-13:00; Su off' on Sunday is closed", live.open_state("Mo-Fr 09:00-18:00; Sa 09:00-13:00; Su off", MON10.replace(day=20, hour=11)) is False)
ok("unclear hours text is not guessed", live.open_state("Mo-Fr 09:00-18:00; PH off", MON10) is None and live.open_state("", MON10) is None)
base = {"explicit": set(), "broad": False, "specialties": {"general"}, "emergency": "", "lat": 0, "lon": 0}
H2 = [dict(base, id="day", name="Day Hospital", hours="Mo-Sa 09:00-17:00"), dict(base, id="all", name="Always Hospital", hours="24/7")]
rk = live.rank(H2, {"day": 5.0, "all": 12.0}, {"day", "all"}, "other", "critical", SUN2AM)
ok("at night a closed hospital loses to a 24-hour one, even if farther", rk[0]["id"] == "all" and "24 hours" in rk[0]["note"])
rk = live.rank(H2, {"day": 5.0, "all": 12.0}, {"day", "all"}, "other", "critical", MON10)
ok("in the daytime the nearer open hospital wins", rk[0]["id"] == "day")

roster.DB = os.path.join(tempfile.mkdtemp(), "r.db")
doctors.CSV_PATH = os.path.join(tempfile.mkdtemp(), "no_such_file.csv")   # keep the roster tests apart from the earlier CSV test
rid = roster.add("Test Hospital", "Dr. Test Night", "cardiology", "daily", "22:00", "08:00", "night on-call", "phoned the casualty desk")
docs = roster.all_docs("Test Hospital Whitefield")
ok("roster entry from the hospital is read back", len(docs) == 1 and docs[0]["name"] == "Dr. Test Night")
a = doctors.advise("Test Hospital Whitefield", "cardiology", SUN2AM, docs, [], "roster")
ok("night on-call doctor is on duty at 2 AM", a["primary"] and a["primary"]["name"] == "Dr. Test Night" and "on call" in a["primary"]["status"])
ok("a fresh roster is not flagged", a["stale"] is False and a["ago"])
old = dict(docs[0], updated=datetime.now() - timedelta(days=5)) if False else None
from datetime import timedelta
old = dict(docs[0], updated=datetime.now() - timedelta(days=5))
ok("a roster not updated for 5 days is flagged as outdated", doctors.advise("X", "cardiology", SUN2AM, [old], [], "roster")["stale"] is True)
for bad in [dict(specialty="dancing"), dict(days="never"), dict(start="late")]:
    kw = dict(hospital="H", doctor="Dr", specialty="general", days="daily", start="09:00", end="17:00"); kw.update(bad)
    try: roster.add(**kw); good = False
    except ValueError: good = True
    ok(f"bad roster entry is refused ({list(bad)[0]})", good)
roster.delete(rid); ok("entry can be deleted", roster.list_all() == [])

try:
    from fastapi.testclient import TestClient
    import main
    main.roster.DB = roster.DB
    c = TestClient(main.app)
    ok("roster page rejects a wrong key", c.get("/admin/roster", headers={"X-Admin-Key": "nope"}).status_code == 401)
    body = dict(hospital="Test Hospital", doctor="Dr. Api", specialty="general", days="Mon-Sat", start="09:00", end="17:00")
    r1 = c.post("/admin/roster", json=body, headers={"X-Admin-Key": main.ADMIN_KEY})
    ok("hospital staff can add a doctor through the API", r1.status_code == 200 and len(c.get("/admin/roster", headers={"X-Admin-Key": main.ADMIN_KEY}).json()) == 1)
    ok("invalid entry through the API gives a clear error", c.post("/admin/roster", json=dict(body, days="never"), headers={"X-Admin-Key": main.ADMIN_KEY}).status_code == 400)
except ImportError:
    print("SKIP  API checks (install fastapi and httpx to run them)")
print("\nAll roster and night-ranking checks passed.")

# ---- admin page and hospital finder ----
print("\nChecks for the admin page:")
try:
    from fastapi.testclient import TestClient
    import main
    c = TestClient(main.app); K = {"X-Admin-Key": main.ADMIN_KEY}
    r = c.get("/admin"); ok("admin page opens", r.status_code == 200 and "Hospital duty roster" in r.text)
    good_base = main.BASE; main.BASE = tempfile.mkdtemp()
    r = c.get("/admin"); ok("missing admin.html gives a clear message, not a server error", r.status_code == 404 and "static" in r.text and "admin.html" in r.text)
    main.BASE = good_base
    _g0, _f0 = live.geocode, live.find_hospitals          # restored after these checks
    live.geocode = lambda q: {"lat": 12.97, "lon": 77.75}
    live.find_hospitals = lambda lat, lon: [{"name": "Zeta Hospital"}, {"name": "Alpha Hospital"}, {"name": "Alpha Hospital"}]
    r = c.get("/admin/hospitals?city=Bengaluru&area=Whitefield", headers=K)
    ok("hospital finder returns exact map names, sorted, without repeats", r.json()["hospitals"] == ["Alpha Hospital", "Zeta Hospital"])
    ok("hospital finder needs the key and a place", c.get("/admin/hospitals?city=X&area=Y").status_code == 401 and c.get("/admin/hospitals", headers=K).status_code == 400)
    live.geocode, live.find_hospitals = _g0, _f0
except ImportError:
    print("SKIP  admin page checks (install fastapi and httpx)")
opd = dict(hospital="H", specialty="cardiology", name="Dr. Website Listed", days=set(range(6)), start=9 * 60, end=17 * 60, shift="OPD", updated=datetime.now())
ok("outpatient timings are labelled as OPD, not as emergency cover",
   "OPD" in doctors.advise("H", "cardiology", datetime(2026, 12, 21, 11), [opd], [], "roster")["primary"]["status"])
print("\nAll admin page checks passed.")

# ---- fictional sample roster ----
print("\nChecks for the sample roster:")
roster.DB = os.path.join(tempfile.mkdtemp(), "s.db")
n = roster.add_sample("Sample Test Hospital")
ok("sample roster creates 24-hour cover for 6 specialties (24 entries)", n == 24 and len(roster.list_all()) == 24 and all(r["sample"] for r in roster.list_all()))
real_id = roster.add("Sample Test Hospital", "Dr. Real Entry", "cardiology", "daily", "00:00", "24:00", "day", "phoned")
docs = roster.all_docs("Sample Test Hospital Whitefield")
for label, t in [("11:00 Monday", datetime(2026, 12, 21, 11)), ("02:00 Sunday", datetime(2026, 12, 20, 2)), ("Sunday 11:00", datetime(2026, 12, 20, 11)), ("19:00", datetime(2026, 12, 21, 19))]:
    a = doctors.advise("Sample Test Hospital Whitefield", "neurology", t, docs, [], "roster")
    ok(f"sample roster always has a neurologist on duty ({label})", a["primary"] is not None and a["sample"] is True)
ok("a real entry is not marked as sample", doctors.advise("X", "cardiology", datetime(2026, 12, 21, 11), [d for d in docs if d["name"] == "Dr. Real Entry"], [], "roster")["sample"] is False)
roster.add_sample("Sample Test Hospital")
ok("adding the sample again replaces it and never touches real entries", len(roster.list_all()) == 25 and any(r["id"] == real_id for r in roster.list_all()))
roster.delete_samples()
ok("sample entries can all be removed, real ones stay", [r["doctor"] for r in roster.list_all()] == ["Dr. Real Entry"])
roster.add_sample("Sample Test Hospital")
d2 = os.path.join(tempfile.mkdtemp(), "l.json"); live.CACHE = d2; live.GEO_CACHE = d2 + "g"
HS2 = live.parse_hospitals([{"type": "node", "id": 1, "lat": 12.97, "lon": 77.75, "tags": {"name": "Sample Test Hospital Whitefield", "emergency": "yes"}},
                            {"type": "node", "id": 2, "lat": 12.98, "lon": 77.76, "tags": {"name": "Other Hospital"}}, {"type": "node", "id": 3, "lat": 12.99, "lon": 77.74, "tags": {"name": "Third Hospital"}}])
live._geocode_online = lambda t: {"lat": 12.9701, "lon": 77.7501}; live.overpass_hospitals = lambda lat, lon, rad, url: HS2
live.drive_minutes = lambda lat, lon, c: {h["id"]: 5.0 + i for i, h in enumerate(c)}
r = agent.handle("my father has chest pain and is sweating", city="X", area="Y", session_id="smp", when="night")
ok("the reply says the roster is FICTIONAL", "SAMPLE ROSTER" in r["reply"] and "fictional" in r["reply"] and "on call" in r["reply"])
ok("a fictional doctor name is never read aloud", r["doctor"]["sample"] and "Dr." not in r["spoken"])
try:
    c = TestClient(main.app); main.roster.DB = roster.DB; K = {"X-Admin-Key": main.ADMIN_KEY}
    roster.delete_samples()
    ok("admin API adds a sample roster", c.post("/admin/sample", json={"hospital": "Api Hospital"}, headers=K).json()["added"] == 24)
    ok("admin API removes sample entries", c.delete("/admin/sample", headers=K).json()["deleted"] == 24)
    ok("sample roster needs the key and a hospital name", c.post("/admin/sample", json={"hospital": "X"}).status_code == 401 and c.post("/admin/sample", json={"hospital": " "}, headers=K).status_code == 400)
except NameError:
    print("SKIP  admin API sample checks")
print("\nAll sample roster checks passed.")

# ---- backup hospital always gives a complete answer; danger-word check is visible ----
print("\nChecks for the backup hospital and the voice check:")
L = lambda i, name, lat, lon, em="": dict(id=i, name=name, lat=lat, lon=lon, emergency=em)
route_start, dest = (12.93, 77.58), {"id": "dest", "lat": 12.99, "lon": 77.70}
wide = [L("w", "Wide Corridor Hospital", 12.9615, 77.6600 + 0.027)]        # a little over 2 km away from the straight route
ok("corridor widens until a backup is found", live.backup_options(wide, *route_start, dest) is not None and live.backup_options(wide, *route_start, dest)["off_route_km"] > 1.5)
ok("no hospital anywhere near -> no backup (reported plainly)", live.backup_options([L("x", "Far", 14.5, 79.0)], *route_start, dest) is None)
def live_case(hospitals, sid):
    live.CACHE = os.path.join(tempfile.mkdtemp(), "h.json"); live.GEO_CACHE = live.CACHE + "g"
    parsed = live.parse_hospitals([{"type": "node", "id": i, "lat": la, "lon": lo, "tags": {"name": n, "emergency": "yes"}} for i, (n, la, lo) in enumerate(hospitals, 1)])
    live._geocode_online = lambda t: {"lat": 12.93, "lon": 77.58}; live.overpass_hospitals = lambda *a: parsed
    live.nominatim_hospitals = lambda *a: parsed
    live.drive_minutes = lambda la, lo, c: {h["id"]: 8.0 + 2 * i for i, h in enumerate(c)}
    return agent.handle("my father has chest pain and is sweating", city="C", area="A", session_id=sid)
r = live_case([("Main Heart Hospital", 12.99, 77.70), ("Middle Hospital", 12.96, 77.64), ("Third Hospital", 12.80, 77.40)], "bk1")
ok("backup on the route is named", r["backup"]["kind"] == "on_route" and "Backup on the way" in r["reply"])
r = live_case([("Main Heart Hospital", 12.99, 77.70), ("Far Away Hospital", 12.60, 77.20), ("Other Hospital", 12.50, 77.10)], "bk2")
ok("no hospital on the route -> nearest alternative is named", r["backup"]["kind"] == "alternative" and "Backup hospital" in r["reply"])
r = live_case([("Only Hospital", 12.99, 77.70), ("Eye Care Hospital", 12.96, 77.64), ("Fertility Centre", 12.95, 77.62)], "bk3")
ok("nothing suitable -> plain 'call 108' statement, no eye or fertility hospital", r["backup"]["kind"] == "none" and "call 108" in r["reply"] and "Eye Care" not in r["reply"])
n = 0
shown = 0
import data as _d
for z in _d.CITIES["Bengaluru"]["areas"]:
    n += 1; rr = agent.handle("my father has chest pain and is sweating", zone=z, session_id=f"dm{n}")
    shown += bool(rr["backup"] and rr["backup"]["kind"] in ("on_route", "alternative"))
ok("offline demo map: a backup hospital is named in every Bengaluru area", shown == n)
r = agent.handle("something happened to him", zone="Indiranagar", session_id="vc", alts=["he is not breathing"])
ok("voice check line explains the alert", r["alt_alarm"] == ["not_breathing"] and "Voice check" in r["reply"] and r["severity"] == "critical")
print("\nAll backup and voice-check checks passed.")