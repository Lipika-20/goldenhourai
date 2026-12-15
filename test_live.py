"""Offline test of live-mode logic using fake OpenStreetMap-style responses.
(Run `python test_live_online.py`-style checks yourself with internet for the real services.)"""
import live, agent

ELEMENTS = [  # same shape as Overpass output
 {"type": "node", "id": 1, "lat": 12.9700, "lon": 77.7500, "tags": {"name": "Sri Heart Care Hospital", "emergency": "yes", "phone": "+91 80 1111 1111"}},
 {"type": "way", "id": 2, "center": {"lat": 12.9720, "lon": 77.7480}, "tags": {"name": "Whitefield Multispeciality Hospital", "emergency": "yes"}},
 {"type": "node", "id": 3, "lat": 12.9690, "lon": 77.7510, "tags": {"name": "Rao Nursing Home"}},
 {"type": "node", "id": 4, "lat": 12.9800, "lon": 77.7600, "tags": {"name": "City Neuro and Brain Institute", "emergency": "yes"}},
 {"type": "node", "id": 5, "lat": 12.9650, "lon": 77.7400, "tags": {"name": "Ortho and Trauma Centre", "emergency": "yes"}},
 {"type": "node", "id": 6, "lat": 12.9660, "lon": 77.7450, "tags": {"name": "Sunrise Children's Hospital"}},
]
HS = live.parse_hospitals(ELEMENTS)
TIMES = {"n1": 9.0, "w2": 6.0, "n3": 3.0, "n4": 14.0, "n5": 7.0, "n6": 5.0}   # minutes by road

live.find_hospitals = lambda lat, lon: HS
live.drive_minutes = lambda lat, lon, cands: {h["id"]: TIMES[h["id"]] for h in cands}
live.geocode = lambda text: {"lat": 12.97, "lon": 77.75, "label": text}

CASES = [
 "my father has chest pain and is sweating",
 "my mother has facial droop and slurred speech",
 "bike accident, he is bleeding heavily",
 "my son has a burn on his arm from hot oil",
 "my head hurts a little",
]
for i, m in enumerate(CASES):
    r = agent.handle(m, place="Whitefield, Bengaluru", session_id=f"l{i}")
    h = r["hospital"]
    print(f"> {m}\n  sev={r['severity']} -> {h['name']} ({h['eta_min']} min) | note: {h['note'] or '-'} | doctor: {r['specialist']}")
print("\n--- full reply for the cardiac case ---")
print(agent.handle(CASES[0], place="Whitefield, Bengaluru", session_id="full")["reply"])
print("\n--- unknown place / no location ---")
live.geocode = lambda text: None
print(agent.handle("my father has chest pain and is sweating", place="asdfgh", session_id="e1")["reply"].split("\n\n")[1])
