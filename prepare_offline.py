"""Run this ONCE, WITH INTERNET, for every place you will show in the demo.
It looks each place up for real and saves the real hospitals and the place coordinates on this laptop, so the same places
still work if the internet fails during the demo (travel times are then estimated from straight-line distance).
  python prepare_offline.py                                    places taken from my_cases.txt
  python prepare_offline.py "Hyderabad|Gachibowli|" "Bengaluru|Hoodi|Whitefield Road"      extra places: City|Area|Street"""
import sys, time, agent
from cases import load_cases

places = []
for a in sys.argv[1:]:
    p = [x.strip() for x in (a.split("|") + ["", "", ""])[:3]]
    places.append(tuple(p))
if not sys.argv[1:]:
    places = [(c["kw"]["city"], c["kw"]["area"], c["kw"]["street"]) for c in load_cases() if "city" in c["kw"]]
places = list(dict.fromkeys(places))
if not places: sys.exit("No places found. Give some, for example:  python prepare_offline.py \"Hyderabad|Gachibowli|\"")

saved = 0
for i, (city, area, street) in enumerate(places, 1):
    r = agent.handle("my father has chest pain and is sweating", city=city, area=area, street=street, session_id=f"warm{i}")
    label = ", ".join(p for p in (street, area, city) if p)
    ok = bool(r["live"] and r["hospital"])
    saved += ok
    print(f"{'SAVED ' if ok else 'FAILED'}  {label}" + (f"  ->  {r['hospital']['name']}" if ok else f"  ({r['loc_error'] or 'no result'}: {(r['loc_detail'] or '')[:80]})"))
    time.sleep(1.2)          # be polite to the free map services
print(f"\n{saved} of {len(places)} places saved. Now switch the Wi-Fi off and try one of them in the chat to check it still answers.")