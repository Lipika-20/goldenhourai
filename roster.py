"""Duty roster entered by hospital staff (idea from US 8,751,255: on-call data entered by facility administrators).
Weak point of that idea: entered data goes out of date. Here every entry is time-stamped, and an old roster is flagged
('may be OUTDATED, confirm by phone') instead of being trusted. Names are only ever what the hospital entered: nothing is invented."""
import os, sqlite3
from datetime import datetime
from doctors import SPEC_TITLE, csv_docs, _days, _mins, DAYS

DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "roster.db")

def _conn():
    c = sqlite3.connect(DB)
    c.execute("""create table if not exists duty (id integer primary key autoincrement, hospital text, doctor text, specialty text,
                 days text, start text, end text, shift text, source text, updated text, sample integer default 0)""")
    try: c.execute("alter table duty add column sample integer default 0")     # older roster.db files
    except sqlite3.OperationalError: pass
    return c

def add(hospital, doctor, specialty, days, start, end, shift="", source="", sample=False):
    hospital, doctor, specialty = hospital.strip(), doctor.strip(), specialty.strip().lower()
    if not hospital or not doctor: raise ValueError("Hospital and doctor are required.")
    if specialty not in SPEC_TITLE: raise ValueError("Specialty must be one of: " + ", ".join(sorted(SPEC_TITLE)))
    if not _days(days): raise ValueError("Days must look like Mon-Sat, Mon,Wed,Fri or daily.")
    try: _mins(start), _mins(end)
    except (ValueError, AttributeError): raise ValueError("Start and end must be 24-hour times like 22:00.")
    with _conn() as c:
        cur = c.execute("insert into duty (hospital,doctor,specialty,days,start,end,shift,source,updated,sample) values (?,?,?,?,?,?,?,?,?,?)",
                        (hospital, doctor, specialty, days.strip(), start.strip(), end.strip(), shift.strip(), source.strip(),
                         datetime.now().isoformat(timespec="minutes"), 1 if sample else 0))
        return cur.lastrowid

def delete(rid):
    with _conn() as c: c.execute("delete from duty where id=?", (rid,))

def list_all():
    with _conn() as c:
        rows = c.execute("select id,hospital,doctor,specialty,days,start,end,shift,source,updated,sample from duty order by hospital,specialty,start").fetchall()
    return [dict(zip(["id", "hospital", "doctor", "specialty", "days", "start", "end", "shift", "source", "updated", "sample"], r)) for r in rows]

def docs_for(hospital_name):
    """Entries whose hospital name is part of the map name (or the other way round), in the format doctors.advise() uses."""
    out = []
    for r in list_all():
        a, b = r["hospital"].lower(), hospital_name.lower()
        if a in b or b in a:
            out.append(dict(hospital=hospital_name, specialty=r["specialty"], name=r["doctor"], days=_days(r["days"]), start=_mins(r["start"]),
                            end=_mins(r["end"]), shift=r["shift"] or "scheduled", updated=datetime.fromisoformat(r["updated"]), sample=bool(r["sample"])))
    return out

def add_sample(hospital):
    """Replace this hospital's sample entries by a fresh FICTIONAL roster (real entries are never touched)."""
    from doctors import sample_roster, SAMPLE_SOURCE
    with _conn() as c: c.execute("delete from duty where sample=1 and lower(hospital)=lower(?)", (hospital.strip(),))
    for r in sample_roster(hospital.strip()): add(hospital=hospital, source=SAMPLE_SOURCE, sample=True, **r)
    return len(sample_roster(hospital.strip()))

def delete_samples():
    with _conn() as c: return c.execute("delete from duty where sample=1").rowcount

def all_docs(hospital_name):
    """Roster page entries plus doctors.csv entries."""
    return docs_for(hospital_name) + csv_docs(hospital_name)