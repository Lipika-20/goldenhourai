"""Runs every case in my_cases.txt through GoldenHour AI and scores it.
  python run_my_cases.py            all cases (live lines need internet for hospitals)
  python run_my_cases.py --no-map   score triage only, skip map lookups (fast, no internet needed)
  python run_my_cases.py --full     also print the complete replies
Writes results_goldenhour.csv"""
import csv, sys
from agent import handle
from cases import load_cases, summarise

full, nomap = "--full" in sys.argv, "--no-map" in sys.argv
rows = []
for i, c in enumerate(load_cases(), 1):
    kw = c["kw"] if ("zone" in c["kw"] or not nomap) else {}
    try:
        r = handle(c["msg"], session_id=f"case{i}", **kw)
    except Exception as e:                       # one bad case must never stop the whole run
        print(f"\n#{i} [{c['where']}] {c['msg']}\n   CRASHED: {type(e).__name__}: {e}")
        r = {"severity": "crash", "category": "", "needs_ambulance": False, "hospital": None, "specialist": "",
             "loc_error": "crash", "loc_detail": f"{type(e).__name__}: {e}", "override": False}
    h = r["hospital"]
    row = {"n": i, "where": c["where"], "message": c["msg"], "expected": c["expected"] or "", "severity": r["severity"],
           "category": r["category"], "ambulance": "YES" if r["needs_ambulance"] else "no",
           "hospital": h["name"] if h else "", "eta_min": h["eta_min"] if h else "", "doctor": r["specialist"],
           "problem": (r["loc_error"] or "") if not nomap else "", "ambiguous_ok": r["severity"] == "unknown"}
    rows.append(row)
    mark = "" if not row["expected"] else ("  OK" if row["severity"] == row["expected"] else f"  <-- expected {row['expected']}")
    print(f"\n#{i} [{c['where']}] {c['msg']}\n   severity={r['severity']}  category={r['category']}  ambulance={row['ambulance']}"
          f"  override={r['override']}{mark}")
    print(f"   hospital={h['name'] + ' (~' + str(h['eta_min']) + ' min)' if h else None}  doctor={r['specialist']}"
          + (f"\n   problem: {r['loc_error']} {r['loc_detail']}" if r["loc_error"] and not nomap else ""))
    if full: print("\n" + r["reply"])
if not rows: sys.exit("No cases found. Add lines to my_cases.txt first.")
with open("results_goldenhour.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
summarise(rows, "GoldenHour AI")
print("\nSaved results_goldenhour.csv")