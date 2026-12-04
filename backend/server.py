"""
server.py
---------
Fast, hardened Python HTTP + JSON API server for RAILINSIGHT INDIA.
Serves the static frontend from `frontend/` and exposes cached,
input-validated endpoints for shortest-path routing, station search,
and fare estimation.

Usage:
    python backend/server.py
Then open: http://localhost:8080
"""

from __future__ import annotations

import json
import re
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict
from urllib.parse import urlparse, parse_qs

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from utils.data_loader import load_all_datasets
from analysis.fare_analysis import (
    DEMO_BASE_RATE_PER_KM,
    estimate_fare_breakdown,
)
from analysis.graph_analysis import (
    build_railway_graph,
    find_shortest_infrastructure_path,
)
from backend.build_frontend_data import build_bundle


FRONTEND_DIR = PROJECT_ROOT / "frontend"
STATION_CODE_RE = re.compile(r"^[A-Z0-9]{1,8}$")
ALLOWED_CLASSES = set(DEMO_BASE_RATE_PER_KM.keys())

CSP_HEADER = (
    "default-src 'self'; "
    "script-src 'self' https://unpkg.com https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://unpkg.com; "
    "img-src 'self' data: https://server.arcgisonline.com https://*.tile.openstreetmap.org; "
    "connect-src 'self'; "
    "font-src 'self' data:; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none';"
)

_CACHE: Dict[str, Any] = {}


def get_cached_state() -> Dict[str, Any]:
    """Load datasets and build the railway graph once in memory."""
    if "graph" not in _CACHE:
        datasets = load_all_datasets()
        G = build_railway_graph(datasets["stations"], datasets["routes"])
        stations_list = datasets["stations"].to_dict(orient="records")
        _CACHE["datasets"] = datasets
        _CACHE["graph"] = G
        _CACHE["stations"] = stations_list
    return _CACHE


class RailInsightHandler(SimpleHTTPRequestHandler):
    """Serves static frontend files and hardened JSON APIs."""

    server_version = "RailInsightHTTP/2.0"

    def end_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        self.send_header("Content-Security-Policy", CSP_HEADER)
        super().end_headers()

    def list_directory(self, path: str):
        """Disable directory browsing for security."""
        self.send_error(403, "Directory listing is disabled")
        return None

    def do_GET(self) -> None:
        parsed = urlparse(self.path)

        if parsed.path == "/api/health":
            state = get_cached_state()
            self._send_json(
                {
                    "status": "ok",
                    "app": "RAILINSIGHT INDIA",
                    "stations_count": len(state["stations"]),
                }
            )
            return

        if parsed.path == "/api/stations":
            qs = parse_qs(parsed.query)
            q = qs.get("q", [""])[0].strip().upper()[:40]
            state_filter = qs.get("state", [""])[0].strip()
            junctions_only = qs.get("junctions", ["false"])[0].lower() == "true"

            rows = get_cached_state()["stations"]
            if state_filter and state_filter != "All":
                rows = [r for r in rows if r.get("state") == state_filter]
            if junctions_only:
                rows = [r for r in rows if r.get("is_junction")]
            if q:
                rows = [
                    r
                    for r in rows
                    if q in str(r.get("station_code", "")).upper()
                    or q in str(r.get("station_name", "")).upper()
                    or q in str(r.get("district", "")).upper()
                ]
            self._send_json({"count": len(rows), "stations": rows[:100]})
            return

        if parsed.path == "/api/estimate-fare":
            qs = parse_qs(parsed.query)
            try:
                dist = float(qs.get("distance_km", ["356"])[0])
                surge = float(qs.get("dynamic_surge_pct", ["0"])[0])
                conc = float(qs.get("concession_pct", ["0"])[0])
            except (ValueError, TypeError):
                self._send_json({"error": "Numeric parameters required for distance, surge, and concession."}, status=400)
                return

            if not (1 <= dist <= 10000):
                self._send_json({"error": "distance_km must be between 1 and 10000."}, status=400)
                return
            if not (0 <= surge <= 100) or not (0 <= conc <= 100):
                self._send_json({"error": "Percentages must be between 0 and 100."}, status=400)
                return

            cls = qs.get("travel_class", ["3A"])[0].strip().upper()
            if cls not in ALLOWED_CLASSES:
                self._send_json({"error": f"Unsupported travel_class: {cls}"}, status=400)
                return

            sf = qs.get("is_superfast", ["true"])[0].lower() == "true"
            result = estimate_fare_breakdown(dist, cls, sf, surge, conc)
            self._send_json(result)
            return

        if parsed.path == "/api/shortest-path":
            qs = parse_qs(parsed.query)
            origin = qs.get("origin", ["SBC"])[0].strip().upper()
            dest = qs.get("dest", ["MAS"])[0].strip().upper()

            if not STATION_CODE_RE.match(origin) or not STATION_CODE_RE.match(dest):
                self._send_json({"error": "Invalid station code format."}, status=400)
                return

            G = get_cached_state()["graph"]
            path, total_km, exists = find_shortest_infrastructure_path(G, origin, dest)
            self._send_json(
                {
                    "origin": origin,
                    "destination": dest,
                    "path": path,
                    "total_distance_km": total_km,
                    "path_exists": exists,
                }
            )
            return

        super().do_GET()

    def _send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run_server(port: int = 8080) -> None:
    build_bundle()
    get_cached_state()
    handler = partial(RailInsightHandler, directory=str(FRONTEND_DIR))
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    print(f"RAILINSIGHT INDIA running at http://localhost:{port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down server...")
        server.shutdown()


if __name__ == "__main__":
    run_server()
