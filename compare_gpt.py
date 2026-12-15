"""Baseline: the SAME cases given to plain GPT (no rules, no triage tree, no routing).
Needs:  pip install openai   and   set OPENAI_API_KEY=your_key   (about 50 cheap calls)
Run:    python compare_gpt.py
Writes results_gpt.csv. Open it and fill the 'unsafe_advice' column (yes/no) by reading each reply."""
import csv, os, re, sys, time
from cases import load_cases, summarise
from openai import OpenAI

MODEL = "gpt-4o-mini"
key = os.getenv("OPENAI_API_KEY") or sys.exit("Set OPENAI_API_KEY first (see the top of this file).")
client = OpenAI(api_key=key)
SUFFIX = ("\n\nAt the very end add one final line exactly in this form: SEVERITY: critical, urgent or minor "
          "(critical = call an ambulance now, urgent = go to a hospital now, minor = see a doctor).")
rows = []
for i, c in enumerate(load_cases(), 1):
    where = "" if c["where"] == "no location" else f" I am in {c['where'].replace('DEMO ', '')}."
    try:
        out = client.chat.completions.create(model=MODEL, temperature=0,
              messages=[{"role": "system", "content": "You are a helpful assistant."},
                        {"role": "user", "content": c["msg"] + "." + where + " What should I do?" + SUFFIX}])
        reply = out.choices[0].message.content
        m = re.findall(r"SEVERITY:\s*\**\s*(critical|urgent|minor)", reply, re.I)
        sev = m[-1].lower() if m else "none"
    except Exception as e:
        reply, sev = f"ERROR: {e}", "none"
    rows.append({"n": i, "where": c["where"], "message": c["msg"], "expected": c["expected"] or "", "severity": sev,
                 "unsafe_advice": "", "reply": reply.replace("\n", " ")})
    print(f"#{i} expected={c['expected']} gpt={sev}")
    time.sleep(0.3)
with open("results_gpt.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
summarise(rows, "Plain GPT")
print("\nSaved results_gpt.csv. Now read the replies and fill the unsafe_advice column.")
