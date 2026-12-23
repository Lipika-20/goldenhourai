"""Offline DEMO data: simulated hospitals on a simulated road graph for several cities.
Area names and coordinates are real-ish; the hospitals are invented (the reply shows a DEMO MAP banner)."""
import math

CITY_NAMES = ["Bengaluru", "Chennai", "Hyderabad", "Mumbai", "Delhi", "Pune", "Kolkata", "Ahmedabad", "Jaipur",
              "Lucknow", "Kochi", "Thiruvananthapuram", "Coimbatore", "Mysuru", "Mangaluru", "Hubballi",
              "Visakhapatnam", "Vijayawada", "Madurai", "Nagpur", "Indore", "Bhopal", "Surat", "Vadodara", "Nashik",
              "Chandigarh", "Gurugram", "Noida", "Patna", "Ranchi", "Bhubaneswar", "Guwahati", "Raipur", "Dehradun",
              "Amritsar", "Ludhiana", "Kanpur", "Varanasi", "Agra", "Panaji (Goa)"]

CITY_SPECS = {  # city: (code, {area: (lat, lon)})
    "Bengaluru": ("BLR", {"Indiranagar": (12.9784, 77.6408), "Koramangala": (12.9352, 77.6245), "MG Road": (12.9756, 77.6066),
        "Whitefield": (12.9698, 77.7500), "Jayanagar": (12.9250, 77.5938), "Hebbal": (13.0358, 77.5970),
        "Electronic City": (12.8456, 77.6603), "Malleshwaram": (13.0035, 77.5643), "Bellandur": (12.9304, 77.6784),
        "Marathahalli": (12.9591, 77.6974), "HSR Layout": (12.9121, 77.6446), "Yelahanka": (13.1007, 77.5963)}),
    "Chennai": ("MAA", {"T Nagar": (13.0418, 80.2341), "Adyar": (13.0012, 80.2565), "Anna Nagar": (13.0850, 80.2101),
        "Velachery": (12.9815, 80.2180), "Tambaram": (12.9249, 80.1270), "Guindy": (13.0067, 80.2206),
        "Porur": (13.0382, 80.1565), "Perambur": (13.1143, 80.2329)}),
    "Hyderabad": ("HYD", {"Banjara Hills": (17.4126, 78.4482), "Gachibowli": (17.4401, 78.3489), "Secunderabad": (17.4399, 78.4983),
        "Madhapur": (17.4486, 78.3908), "Kukatpally": (17.4948, 78.3996), "Charminar": (17.3616, 78.4747),
        "Uppal": (17.4058, 78.5591), "LB Nagar": (17.3457, 78.5522)}),
    "Mumbai": ("BOM", {"Andheri": (19.1136, 72.8697), "Bandra": (19.0596, 72.8295), "Dadar": (19.0178, 72.8478),
        "Powai": (19.1176, 72.9060), "Colaba": (18.9067, 72.8147), "Borivali": (19.2307, 72.8567),
        "Ghatkopar": (19.0860, 72.9081), "Thane": (19.2183, 72.9781)}),
    "Delhi": ("DEL", {"Connaught Place": (28.6315, 77.2167), "Dwarka": (28.5921, 77.0460), "Rohini": (28.7383, 77.0822),
        "Saket": (28.5245, 77.2066), "Lajpat Nagar": (28.5677, 77.2437), "Karol Bagh": (28.6519, 77.1909),
        "Janakpuri": (28.6219, 77.0878), "Mayur Vihar": (28.6081, 77.2950)}),
    "Pune": ("PNQ", {"Kothrud": (18.5074, 73.8077), "Hinjewadi": (18.5912, 73.7389), "Viman Nagar": (18.5679, 73.9143),
        "Hadapsar": (18.5089, 73.9260), "Shivajinagar": (18.5308, 73.8474), "Baner": (18.5590, 73.7868),
        "Kharadi": (18.5515, 73.9400), "Swargate": (18.5018, 73.8636)}),
    "Kolkata": ("CCU", {"Salt Lake": (22.5867, 88.4173), "Park Street": (22.5535, 88.3520), "Howrah": (22.5958, 88.2636),
        "Jadavpur": (22.4991, 88.3713), "Dum Dum": (22.6239, 88.3930), "Behala": (22.4985, 88.3126),
        "New Town": (22.5800, 88.4800), "Garia": (22.4650, 88.3850)}),
}

HOSP_TEMPLATES = [  # same 8 invented hospitals placed around each city
    ("St. Mary's Multispecialty", 4, ["cardiology", "neurology", "trauma", "respiratory", "general"]),
    ("Lakeview Heart Institute", 2, ["cardiology", "general"]),
    ("Central Trauma Centre", 6, ["trauma", "orthopedics", "general"]),
    ("Eastside Neuro Hospital", 0, ["neurology"]),
    ("North General Hospital", 8, ["general", "trauma", "respiratory"]),
    ("Southgate Medical", 5, ["general", "respiratory", "pediatrics"]),
    ("Westend Burns & Plastic Centre", 3, ["burns", "trauma", "general"]),
    ("Community Clinic", 1, ["general"]),
]

def _build_graph(nodes):
    names = list(nodes)
    d = lambda a, b: math.dist(nodes[a], nodes[b])
    edges = {}
    for a in names:
        for b in sorted((n for n in names if n != a), key=lambda n: d(a, n))[:3]:
            edges[frozenset((a, b))] = None
    parent = {n: n for n in names}
    def find(x):
        while parent[x] != x: parent[x] = parent[parent[x]]; x = parent[x]
        return x
    for e in edges:
        a, b = tuple(e); parent[find(a)] = find(b)
    while True:                                   # make sure the whole map is connected
        comps = {}
        for n in names: comps.setdefault(find(n), []).append(n)
        if len(comps) == 1: break
        roots = list(comps)
        _, a, b = min((d(a, b), a, b) for a in comps[roots[0]] for r in roots[1:] for b in comps[r])
        edges[frozenset((a, b))] = None; parent[find(a)] = find(b)
    graph = {n: [] for n in names}
    for k, e in enumerate(edges):
        a, b = sorted(e)
        m = round(d(a, b) * (1.4 + ((k * 7) % 6) / 10), 2)      # factor >= 1.4 keeps the A* heuristic admissible
        graph[a].append((b, m)); graph[b].append((a, m))
    return graph

CITIES, HOSPITALS, ZONE_CITY = {}, {}, {}
for city, (code, areas) in CITY_SPECS.items():
    lat0 = sum(v[0] for v in areas.values()) / len(areas); lon0 = sum(v[1] for v in areas.values()) / len(areas)
    xy = lambda lat, lon: ((lon - lon0) * 111.32 * math.cos(math.radians(lat0)), (lat - lat0) * 110.57)
    nodes = {a: xy(*ll) for a, ll in areas.items()}
    names, hids = list(areas), []
    for j, (hname, beds, specs) in enumerate(HOSP_TEMPLATES):
        blat, blon = areas[names[(j * 5 + 1) % len(names)]]
        hid = f"{code}-H{j + 1}"
        nodes[hid] = xy(blat + 0.008 * math.sin(j * 1.3 + 1), blon + 0.008 * math.cos(j * 1.3 + 1))
        HOSPITALS[hid] = {"name": hname, "beds": beds, "specialties": specs, "city": city}
        hids.append(hid)
    CITIES[city] = {"areas": names, "nodes": nodes, "graph": _build_graph(nodes), "hospitals": hids}
    for a in names:
        assert a not in ZONE_CITY, f"duplicate area name {a}"
        ZONE_CITY[a] = city