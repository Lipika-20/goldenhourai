"""Run this on your laptop (with internet) to see exactly which map service works:  python check_live.py"""
import time, live
def step(name, fn):
    t = time.time()
    try: print(f"OK      {name}: {fn()}  ({time.time() - t:.1f}s)")
    except Exception as e: print(f"FAILED  {name}: {e}")
g = {}
step("1 Nominatim geocode 'Bellandur, Bengaluru'", lambda: g.update(live.geocode("Bellandur, Bengaluru")) or g)
lat, lon = g.get("lat", 12.9304), g.get("lon", 77.6784)
for u in live.OVERPASS:
    step(f"2 Overpass {u.split('/')[2]}", lambda u=u: f"{len(live.overpass_hospitals(lat, lon, 6000, u))} hospitals")
step("3 Nominatim hospital search (backup)", lambda: f"{len(live.nominatim_hospitals(lat, lon))} hospitals")
step("4 OSRM driving time", lambda: live.drive_minutes(lat, lon, [{"id": "x", "lat": lat + 0.02, "lon": lon + 0.02}]))
print("\nIf everything fails: check internet, VPN/proxy or college firewall. If only some fail, the app uses the backups.")
