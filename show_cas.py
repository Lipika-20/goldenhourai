"""Shows the evidence for each course outcome (CO1 to CO5) for one message.
Usage:   python show_cos.py "my father has chest pain and is sweating" Indiranagar
         (second argument = an offline demo area; leave it out to see how a missing location is handled)"""
import sys, agent
msg = sys.argv[1] if len(sys.argv) > 1 else "my father has chest pain and is sweating"
zone = sys.argv[2] if len(sys.argv) > 2 else ""
r = agent.handle(msg, zone=zone, session_id="show_cos")
print(f"\nMessage : {msg}\nArea    : {zone or '(none)'}\nResult  : severity={r['severity']}, category={r['category']}\n")
for t in r["trace"]:
    print(f"{t['co']}  {t['title']}   [{t['where']}]")
    for line in t["lines"]: print("      " + line)
    print()
