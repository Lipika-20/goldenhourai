"""Doctor availability with alternatives, by day and time (idea from US 8,751,255: on-call data by specialty and location).
Converted to a working feature, and its weak points handled:
  - that patent relies on hospital staff typing in schedules  -> here: a demo roster, plus doctors.csv for verified real data;
  - the patient must know which specialty to ask for           -> here: the specialty comes from the triage result;
  - no fallback when nobody is on call                         -> here: alternative doctors, then a faster hospital that has one.
Doctor names for real hospitals are never invented: without a verified roster the bot says so."""
import csv, os, re, zlib
from datetime import datetime, timedelta
from data import HOSPITALS

SPEC_TITLE = {"cardiology": "cardiologist", "neurology": "neurologist", "trauma": "trauma surgeon", "orthopedics": "orthopaedic surgeon",
              "burns": "burns and plastic surgeon", "respiratory": "pulmonologist", "pediatrics": "paediatrician", "general": "general physician"}
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
FIRST = ["Asha", "Ravi", "Meera", "Kiran", "Sana", "Arjun", "Neha", "Vikram", "Divya", "Rohan", "Priya", "Imran"]
LAST = ["Rao", "Nair", "Sharma", "Iyer", "Khan", "Reddy", "Patel", "Das", "Menon", "Gupta", "Kulkarni", "Singh"]
STALE_HOURS = 48     # a roster not updated for this long is flagged as possibly outdated
CSV_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "doctors.csv")

def _name(key):
    c = zlib.crc32(key.encode())
    return f"Dr. {FIRST[c % 12]} {LAST[(c // 12) % 12]}"

def _build_demo():
    docs = []
    for hid, h in HOSPITALS.items():
        beds = h["beds"]
        for spec in h["specialties"]:
            off = zlib.crc32(f"{hid}{spec}".encode()) % 6            # weekly day off (Mon..Sat) of the day doctor
            def add(tag, days, s, e, shift):
                docs.append(dict(hospital=hid, specialty=spec, name=_name(f"{hid}{spec}{tag}"), days=set(days), start=s * 60, end=e * 60, shift=shift))
            if beds >= 4:    # large hospital: 24-hour cover, a relief doctor covers the day doctor's day off and Sundays
                add("a", [d for d in range(6) if d != off], 8, 16, "day shift")
                add("d", [off, 6], 8, 16, "relief doctor")
                add("b", range(7), 16, 24, "evening shift")
                add("c", range(7), 0, 8, "night on-call")
            elif beds == 3:  # mid-size: day and evening
                add("a", [d for d in range(6) if d != off], 9, 17, "day shift")
                add("b", range(7), 17, 22, "evening shift")
            else:            # small hospital or clinic: day only, one weekly off, no Sunday, no night
                add("a", [d for d in range(6) if d != off], 10, 16, "day shift")
    return docs

DEMO = _build_demo()
SAMPLE_SPECIALTIES = ["cardiology", "neurology", "trauma", "orthopedics", "respiratory", "general"]
SAMPLE_SOURCE = "SAMPLE - fictional data for demonstration"

def sample_roster(hospital_name):
    """Fictional doctors with 24-hour cover (day, relief on the day off and Sunday, evening, night on-call) for ONE hospital name.
    Used only to demonstrate the feature; every entry is marked as a sample and the reply says so."""
    rows = []
    for spec in SAMPLE_SPECIALTIES:
        off = zlib.crc32(f"{hospital_name}{spec}".encode()) % 6
        working = ",".join(DAYS[d] for d in range(6) if d != off)
        for tag, days, s, e, shift in [("a", working, "08:00", "16:00", "day shift"), ("d", f"{DAYS[off]},Sun", "08:00", "16:00", "relief doctor"),
                                       ("b", "daily", "16:00", "24:00", "evening shift"), ("c", "daily", "00:00", "08:00", "night on-call")]:
            rows.append(dict(doctor=_name(f"{hospital_name}{spec}{tag}"), specialty=spec, days=days, start=s, end=e, shift=shift))
    return rows

def demo_docs(hid): return [d for d in DEMO if d["hospital"] == hid]

def _di(s):
    s = s.strip().lower()[:3]
    names = [d.lower() for d in DAYS]
    return names.index(s) if s in names else None

def _days(text):
    t = (text or "").strip().lower()
    if t in ("daily", "all", "everyday", "every day"): return set(range(7))
    out = set()
    for part in re.split(r"[,;/ ]+", t):
        if "-" in part:
            a, b = (_di(x) for x in part.split("-", 1))
            if a is None or b is None: continue
            i = a
            while True:
                out.add(i)
                if i == b: break
                i = (i + 1) % 7
        elif part and _di(part) is not None:
            out.add(_di(part))
    return out

def _mins(s):
    h, m = s.strip().split(":")
    return int(h) * 60 + int(m)

def csv_docs(hospital_name):
    """Verified roster entered by the team in doctors.csv (matched on part of the hospital name). Empty if none."""
    rows = []
    try:
        upd = datetime.fromtimestamp(os.path.getmtime(CSV_PATH))
        with open(CSV_PATH, encoding="utf-8") as f:
            lines = [l for l in f if l.strip() and not l.lstrip().startswith("#")]
        for r in csv.DictReader(lines):
            key = (r.get("hospital_contains") or "").strip().lower()
            if key and key in hospital_name.lower():
                rows.append(dict(hospital=hospital_name, specialty=r["specialty"].strip().lower(), name=r["doctor"].strip(),
                                 days=_days(r["days"]), start=_mins(r["start"]), end=_mins(r["end"]), shift="scheduled", updated=upd))
    except (OSError, KeyError, ValueError, AttributeError):
        pass
    return rows

def on_duty(doc, dt):
    d, t = dt.weekday(), dt.hour * 60 + dt.minute
    s, e = doc["start"], doc["end"]
    if s < e: return d in doc["days"] and s <= t < e
    return (d in doc["days"] and t >= s) or (((d - 1) % 7) in doc["days"] and t < e)

def next_on_duty(doc, dt):
    t = dt.replace(minute=dt.minute // 15 * 15, second=0, microsecond=0)   # shifts start on the quarter hour
    for _ in range(7 * 24 * 4):
        t += timedelta(minutes=15)
        if on_duty(doc, t): return t
    return None

def _until(doc, dt):
    t = dt.replace(minute=dt.minute // 15 * 15, second=0, microsecond=0)
    for _ in range(24 * 4):
        t += timedelta(minutes=15)
        if not on_duty(doc, t): return t.strftime("%H:%M")
    return "later"

def _when(t, now):
    if t.date() == now.date(): return f"today {t:%H:%M}"
    if t.date() == (now + timedelta(days=1)).date(): return f"tomorrow {t:%H:%M}"
    return f"{DAYS[t.weekday()]} {t:%H:%M}"

def _status(doc, now):
    if on_duty(doc, now):
        label = "on call" if "night" in doc["shift"] else "in OPD (outpatient clinic)" if "opd" in doc["shift"].lower() else "on duty"
        return {"name": doc["name"], "on": True, "status": f"{label} now until {_until(doc, now)}"}
    nxt = next_on_duty(doc, now)
    return {"name": doc["name"], "on": False, "status": f"not on duty now, next {_when(nxt, now)}" if nxt else "no shift this week"}

def resolve_when(token):
    """'now', or a simulated time for the demo: night (02:00), evening (19:00), sunday (11:00)."""
    now = datetime.now().replace(second=0, microsecond=0)
    if token == "night": return now.replace(hour=2, minute=0)
    if token == "evening": return now.replace(hour=19, minute=0)
    if token == "sunday": return (now + timedelta(days=(6 - now.weekday()) % 7)).replace(hour=11, minute=0)
    return now

def when_label(token, dt): return f"{DAYS[dt.weekday()]} {dt:%H:%M}" if token in ("night", "evening", "sunday") else ""

def advise(chosen, spec, now, docs, others, source, severity=None):
    """Primary doctor, alternatives at the same hospital, and (if nobody is on duty) a faster hospital that has one."""
    info = {"hospital": chosen, "spec_title": SPEC_TITLE.get(spec, spec), "roster": False, "source": source, "primary": None,
            "alternatives": [], "backup": None, "sample": False, "stale": False, "ago": None, "night": now.hour >= 22 or now.hour < 6}
    pool = [d for d in docs if d["specialty"] == spec]
    if not pool and spec != "general":
        pool = [d for d in docs if d["specialty"] == "general"]
        if pool: info["spec_title"] = SPEC_TITLE["general"]
    if not pool: return info
    info["roster"] = True
    info["sample"] = any(d.get("sample") for d in pool)
    ups = [d["updated"] for d in pool if d.get("updated")]
    if ups:                                   # how old is the newest entry? (real clock, not the simulated demo time)
        hrs = (datetime.now() - max(ups)).total_seconds() / 3600
        info["stale"] = hrs > STALE_HOURS
        info["ago"] = f"{int(hrs * 60)} minutes ago" if hrs < 1 else f"{int(hrs)} hours ago" if hrs < 48 else f"{int(hrs // 24)} days ago"
    elif source != "demo": info["stale"] = True       # no date recorded: treat as unverified
    st = [(d, _status(d, now)) for d in pool]
    on = [s for d, s in st if s["on"]]
    off = sorted([s for d, s in st if not s["on"]], key=lambda s: s["status"])
    info["primary"] = on[0] if on else None
    info["alternatives"] = (on[1:] + off)[:2]
    if not on:
        for o in others:
            ods = [d for d in o["docs"] if d["specialty"] == spec and on_duty(d, now)]
            if ods: info["backup"] = {"hospital": o["name"], "eta": o["eta"], "name": ods[0]["name"]}; break
    return info