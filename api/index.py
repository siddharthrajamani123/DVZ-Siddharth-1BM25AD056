from pathlib import Path
import sys

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

FRONTEND_DIR = PROJECT_ROOT / "frontend"

app = FastAPI(title="RAILINSIGHT INDIA")

app.mount("/css", StaticFiles(directory=FRONTEND_DIR / "css"), name="css")
app.mount("/js", StaticFiles(directory=FRONTEND_DIR / "js"), name="js")
app.mount("/data", StaticFiles(directory=FRONTEND_DIR / "data"), name="data")

_CACHE = {}


def get_cached_state():
    if "graph" not in _CACHE:
        from utils.data_loader import load_all_datasets
        from analysis.graph_analysis import build_railway_graph

        datasets = load_all_datasets()
        graph = build_railway_graph(datasets["stations"], datasets["routes"])
        _CACHE["graph"] = graph
        _CACHE["stations"] = datasets["stations"].to_dict(orient="records")
    return _CACHE


@app.get("/")
def index():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/api/health")
def health():
    state = get_cached_state()
    return {"status": "ok", "app": "RAILINSIGHT INDIA", "stations_count": len(state["stations"])}


@app.get("/api/stations")
def stations(q: str = "", state: str = "", junctions: bool = False):
    rows = get_cached_state()["stations"]
    q = q.strip().upper()[:40]

    if state and state != "All":
        rows = [row for row in rows if row.get("state") == state]
    if junctions:
        rows = [row for row in rows if row.get("is_junction")]
    if q:
        rows = [
            row for row in rows
            if q in str(row.get("station_code", "")).upper()
            or q in str(row.get("station_name", "")).upper()
            or q in str(row.get("district", "")).upper()
        ]

    return {"count": len(rows), "stations": rows[:100]}


@app.get("/api/shortest-path")
def shortest_path(origin: str = "SBC", dest: str = "MAS"):
    import re
    from analysis.graph_analysis import find_shortest_infrastructure_path

    origin = origin.strip().upper()
    dest = dest.strip().upper()
    pattern = re.compile(r"^[A-Z0-9]{1,8}$")
    if not pattern.match(origin) or not pattern.match(dest):
        raise HTTPException(status_code=400, detail="Invalid station code format.")

    graph = get_cached_state()["graph"]
    path, total_km, exists = find_shortest_infrastructure_path(graph, origin, dest)
    return {
        "origin": origin,
        "destination": dest,
        "path": path,
        "total_distance_km": total_km,
        "path_exists": exists,
    }


@app.get("/api/estimate-fare")
def estimate_fare(distance_km: float = 356, travel_class: str = "3A", is_superfast: bool = True,
                  dynamic_surge_pct: float = 0, concession_pct: float = 0):
    from analysis.fare_analysis import DEMO_BASE_RATE_PER_KM, estimate_fare_breakdown

    if not 1 <= distance_km <= 10000:
        raise HTTPException(status_code=400, detail="distance_km must be between 1 and 10000.")
    if not 0 <= dynamic_surge_pct <= 100 or not 0 <= concession_pct <= 100:
        raise HTTPException(status_code=400, detail="Percentages must be between 0 and 100.")

    travel_class = travel_class.strip().upper()
    if travel_class not in DEMO_BASE_RATE_PER_KM:
        raise HTTPException(status_code=400, detail=f"Unsupported travel_class: {travel_class}")

    return estimate_fare_breakdown(distance_km, travel_class, is_superfast, dynamic_surge_pct, concession_pct)
