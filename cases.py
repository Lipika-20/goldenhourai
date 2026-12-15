"""Reads my_cases.txt. Line formats:
  City | Area | Street / landmark | message >> expected
  DEMO: Area | message >> expected
'expected' is optional: critical, urgent, minor or unknown."""
VALID = {"critical", "urgent", "minor", "unknown"}

def load_cases(path="my_cases.txt"):
    cases = []
    for n, line in enumerate(open(path, encoding="utf-8"), 1):
        line = line.strip()
        if not line or line.startswith("#"): continue
        exp = None
        if ">>" in line:
            line, e = line.rsplit(">>", 1)
            exp = e.strip().lower()
            if exp not in VALID: print(f"line {n}: expected must be one of {sorted(VALID)}"); exp = None
        parts = [p.strip() for p in line.split("|")]
        if parts[0].upper().startswith("DEMO:") and len(parts) >= 2:
            zone = parts[0][5:].strip()
            cases.append({"line": n, "kw": {"zone": zone}, "msg": parts[-1], "where": "DEMO " + zone, "expected": exp})
        elif len(parts) >= 4:
            cases.append({"line": n, "kw": {"city": parts[0], "area": parts[1], "street": parts[2]}, "msg": "|".join(parts[3:]),
                          "where": ", ".join(p for p in parts[:3] if p) or "no location", "expected": exp})
        else:
            print(f"line {n}: use  City | Area | Street | message >> expected   (or  DEMO: Area | message >> expected)")
    return cases

RANK = {"minor": 0, "urgent": 1, "unknown": 1, "critical": 2}

def summarise(rows, title):
    graded = [r for r in rows if r["expected"] in ("critical", "urgent", "minor")]
    ok = sum(r["severity"] == r["expected"] for r in graded)
    under = sum(RANK.get(r["severity"], 1) < RANK[r["expected"]] for r in graded)
    over = sum(RANK.get(r["severity"], 1) > RANK[r["expected"]] for r in graded)
    print(f"\n===== {title} =====")
    print(f"Cases graded: {len(graded)}")
    if graded:
        print(f"Triage accuracy : {ok}/{len(graded)} = {100 * ok / len(graded):.0f}%")
        print(f"Under-triage    : {under}  (dangerous: rated less serious than expected)")
        print(f"Over-triage     : {over}  (rated more serious than expected)")
    amb = [r for r in rows if r["expected"] == "unknown"]
    if amb and "ambiguous_ok" in amb[0]:
        print(f"Ambiguous cases handled by asking for help: {sum(r['ambiguous_ok'] for r in amb)}/{len(amb)}")
    bad = [r for r in graded if r["severity"] != r["expected"]]
    if bad:
        print("\nMismatches (check these one by one):")
        for r in bad: print(f"  #{r['n']} expected {r['expected']}, got {r['severity']}: {r['message'][:70]}")
