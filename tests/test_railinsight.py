"""
test_railinsight.py
-------------------
Automated unit and integration tests for RAILINSIGHT INDIA covering:
- Data cleaning (duplicates, invalid coordinates, aliases, undirected edges)
- Statistical computations (state densities, district densities, historical growth)
- Fare component calculations & filtering
- Graph connectivity & shortest-path routing (with or without NetworkX)
- Frontend data bundle generation (200+ cities/towns, single connected component)
- HTTP API validation & security headers
"""

import http.client
import json
import sys
import threading
import unittest
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from analysis.data_cleaning import (
    clean_stations_df,
    clean_routes_df,
)
from analysis.fare_analysis import estimate_fare_breakdown
from analysis.graph_analysis import (
    build_railway_graph,
    find_shortest_infrastructure_path,
    get_network_summary,
)
from backend.build_frontend_data import build_bundle
from backend.server import FRONTEND_DIR, RailInsightHandler, get_cached_state
from utils.data_loader import load_all_datasets


class TestRailInsight(unittest.TestCase):
    def test_station_cleaning_and_dedup(self):
        raw = pd.DataFrame(
            [
                {"station_code": "sbc", "station_name": "Bangalore City", "state": "karnataka", "latitude": 12.97, "longitude": 77.57, "is_junction": True},
                {"station_code": "SBC", "station_name": "KSR Bengaluru", "state": "Karnataka", "latitude": 12.97, "longitude": 77.57, "is_junction": True},
                {"station_code": "BAD", "station_name": "Invalid", "state": "Karnataka", "latitude": 99.0, "longitude": 77.57, "is_junction": False},
            ]
        )
        cleaned, report = clean_stations_df(raw)
        self.assertEqual(len(cleaned), 1)
        self.assertEqual(cleaned.iloc[0]["station_name"], "KSR BENGALURU")
        self.assertEqual(report["invalid_coords_removed"], 1)
        self.assertEqual(report["duplicates_removed"], 1)

    def test_route_cleaning_undirected_dedup(self):
        raw = pd.DataFrame(
            [
                {"from_station_code": "SBC", "to_station_code": "MAS", "distance_km": 356},
                {"from_station_code": "MAS", "to_station_code": "SBC", "distance_km": 356},
                {"from_station_code": "SBC", "to_station_code": "SBC", "distance_km": 0},
            ]
        )
        cleaned, report = clean_routes_df(raw)
        self.assertEqual(len(cleaned), 1)
        self.assertEqual(report["self_loops_removed"], 1)
        self.assertEqual(report["duplicate_edges_removed"], 1)

    def test_fare_breakdown_and_gst(self):
        res_ac = estimate_fare_breakdown(356, "3A", is_superfast=True)
        self.assertGreater(res_ac["gst_inr"], 0)
        self.assertFalse(res_ac["is_official_booking_price"])

        res_sl = estimate_fare_breakdown(356, "SL", is_superfast=True)
        self.assertEqual(res_sl["gst_inr"], 0.0)

    def test_expanded_network_and_shortest_path(self):
        datasets = load_all_datasets()
        G = build_railway_graph(datasets["stations"], datasets["routes"])
        summary = get_network_summary(G)
        self.assertGreaterEqual(summary["nodes"], 200)
        self.assertGreaterEqual(summary["edges"], 250)
        self.assertEqual(summary["connected_components"], 1)

        path, dist_km, exists = find_shortest_infrastructure_path(G, "SBC", "NDLS")
        self.assertTrue(exists)
        self.assertGreater(dist_km, 1500)
        self.assertEqual(path[0], "SBC")
        self.assertEqual(path[-1], "NDLS")

    def test_bundle_generation(self):
        bundle_path = build_bundle()
        self.assertTrue(bundle_path.exists())
        with open(bundle_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertGreaterEqual(len(data["stations"]), 200)
        self.assertGreaterEqual(len(data["routes"]), 250)
        self.assertEqual(len(data["state_comparison"]), 4)
        self.assertGreaterEqual(len(data["centrality"]), 200)

    def test_http_api_security_and_validation(self):
        get_cached_state()
        handler = partial(RailInsightHandler, directory=str(FRONTEND_DIR))
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/api/health")
            resp = conn.getresponse()
            body = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(resp.status, 200)
            self.assertEqual(body["status"], "ok")
            self.assertEqual(resp.getheader("X-Content-Type-Options"), "nosniff")
            self.assertEqual(resp.getheader("X-Frame-Options"), "DENY")
            self.assertIsNotNone(resp.getheader("Content-Security-Policy"))

            conn.request("GET", "/api/shortest-path?origin=SBC&dest=MAS")
            resp2 = conn.getresponse()
            sp = json.loads(resp2.read().decode("utf-8"))
            self.assertEqual(resp2.status, 200)
            self.assertTrue(sp["path_exists"])

            conn.request("GET", "/api/estimate-fare?distance_km=999999&travel_class=3A")
            resp3 = conn.getresponse()
            resp3.read()
            self.assertEqual(resp3.status, 400)

            conn.request("GET", "/api/shortest-path?origin=BAD!CODE&dest=MAS")
            resp4 = conn.getresponse()
            resp4.read()
            self.assertEqual(resp4.status, 400)
            conn.close()
        finally:
            server.shutdown()
            server.server_close()


    def test_matplotlib_seaborn_visualizations(self):
        import tempfile
        from analysis.visualizations import generate_all_charts
        with tempfile.TemporaryDirectory() as td:
            charts = generate_all_charts(Path(td))
            self.assertEqual(len(charts), 4)
            for c in charts:
                self.assertTrue(c.exists())
                self.assertGreater(c.stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main()
