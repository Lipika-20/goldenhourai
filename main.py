from typing import Optional
from fastapi import FastAPI
from fastapi.responses import FileResponse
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

@app.get("/cities")
def cities(): return {"all": CITY_NAMES, "demo": {c: CITIES[c]["areas"] for c in CITIES}}

@app.post("/chat")
def chat(c: Chat): return handle(c.message, c.zone, c.session_id, c.lat, c.lon, c.place, c.city, c.area, c.street)

app.mount("/static", StaticFiles(directory="static"), name="static")
@app.get("/")
def index(): return FileResponse("static/index.html")
