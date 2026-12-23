from typing import Optional
from fastapi import FastAPI
import os
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from agent import handle
from data import CITY_NAMES, CITIES

app = FastAPI(title="GoldenHour AI")
class Chat(BaseModel):
    message: str
    session_id: str = "default"
    zone: str = ""          # offline demo map area
    city: str = ""          # live map: city / area / street-lane-cross-landmark
    area: str = ""
    street: str = ""
    place: str = ""
    lat: Optional[float] = None
    lon: Optional[float] = None
    prefer: str = ""        # optional preferred hospital, for example Manipal
    lang: str = "en"        # spoken/typed language: en, hi, kn, ta, te, ml
    when: str = "now"       # now, or a simulated time for the demo: night, evening, sunday
    alts: list[str] = []    # the speech recogniser's other guesses

@app.get("/cities")
def cities(): return {"all": CITY_NAMES, "demo": {c: CITIES[c]["areas"] for c in CITIES}}

@app.post("/chat")
def chat(c: Chat): return handle(c.message, c.zone, c.session_id, c.lat, c.lon, c.place, c.city, c.area, c.street, c.prefer, c.lang, c.when, c.alts)

BASE = os.path.dirname(os.path.abspath(__file__))

def _page(name):
    """Serve a page from the static folder, or explain clearly if the file was not copied there."""
    path = os.path.join(BASE, "static", name)
    if os.path.exists(path): return FileResponse(path)
    return HTMLResponse(f"<h2>File missing: static/{name}</h2><p>Copy <b>{name}</b> into the <b>static</b> folder (next to index.html) "
                        f"inside <code>{BASE}</code>, then refresh this page.</p>", status_code=404)

app.mount("/static", StaticFiles(directory=os.path.join(BASE, "static")), name="static")
@app.get("/")
def index(): return _page("index.html")


# ---- hospital duty roster (hospital staff enter their own on-call doctors; see roster.py) ----
import os
from fastapi import Header, HTTPException
import roster
ADMIN_KEY = os.getenv("ROSTER_ADMIN_KEY", "goldenhour-demo")   # set ROSTER_ADMIN_KEY before any real use

class Hosp(BaseModel):
    hospital: str

@app.post("/admin/sample")
def admin_sample(h: Hosp, x_admin_key: str = Header("")):
    _auth(x_admin_key)
    if not h.hospital.strip(): raise HTTPException(status_code=400, detail="Type the hospital name first.")
    return {"added": roster.add_sample(h.hospital)}

@app.delete("/admin/sample")
def admin_delete_samples(x_admin_key: str = Header("")):
    _auth(x_admin_key); return {"deleted": roster.delete_samples()}

class Duty(BaseModel):
    hospital: str; doctor: str; specialty: str; days: str; start: str; end: str; shift: str = ""; source: str = ""

def _auth(key):
    if key != ADMIN_KEY: raise HTTPException(status_code=401, detail="Wrong admin key")

@app.get("/admin")
def admin_page(): return _page("admin.html")

@app.get("/admin/hospitals")
def admin_hospitals(city: str = "", area: str = "", x_admin_key: str = Header("")):
    """Real hospital names near a place, exactly as the map names them, so a roster entry matches what the chatbot finds."""
    _auth(x_admin_key)
    q = ", ".join(p.strip() for p in (area, city) if p.strip())
    if not q: raise HTTPException(status_code=400, detail="Enter a city and an area first.")
    import live
    try:
        g = live.geocode(q)
        if not g: return {"hospitals": [], "note": "Place not found."}
        return {"hospitals": sorted({h["name"] for h in live.find_hospitals(g["lat"], g["lon"])}), "note": ""}
    except Exception as e:
        return {"hospitals": [], "note": "Could not reach the map service: " + str(e)[:120]}

@app.get("/admin/roster")
def admin_list(x_admin_key: str = Header("")):
    _auth(x_admin_key); return roster.list_all()

@app.post("/admin/roster")
def admin_add(d: Duty, x_admin_key: str = Header("")):
    _auth(x_admin_key)
    try: return {"id": roster.add(**(d.model_dump() if hasattr(d, "model_dump") else d.dict()))}
    except ValueError as e: raise HTTPException(status_code=400, detail=str(e))

@app.delete("/admin/roster/{rid}")
def admin_delete(rid: int, x_admin_key: str = Header("")):
    _auth(x_admin_key); roster.delete(rid); return {"deleted": rid}