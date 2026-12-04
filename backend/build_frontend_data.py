"""
build_frontend_data.py
----------------------
Runs the Python data-cleaning, statistical aggregation, and graph-analysis
modules on `data/` and exports a unified JSON + JS bundle for the AngularJS
frontend (`frontend/data/railinsight_bundle.json` and `frontend/data/bundle.js`).

Usage:
    python backend/build_frontend_data.py
"""

from __future__ import annotations

import json
import sys
from collections import deque, defaultdict
import heapq
from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from utils.data_loader import load_all_datasets
from analysis.railway_statistics import (
    compute_state_comparison,
    compute_district_connectivity,
    compute_historical_growth,
)


def _compute_graph_with_fallback(stations_df: pd.DataFrame, routes_df: pd.DataFrame):
    """
    Use NetworkX when installed (standard local environment), or fall back to
    an exact pure-Python Dijkstra + Brandes-style graph calculator so the bundle
    builds cleanly even without NetworkX.
    """
    try:
        import networkx as nx  # noqa: F401
        from analysis.graph_analysis import (
            build_railway_graph,
            compute_centrality_metrics,
            get_network_summary,
        )

        G = build_railway_graph(stations_df, routes_df)
        summary = get_network_summary(G)
        centrality_df = compute_centrality_metrics(G)
        return summary, centrality_df.to_dict(orient="records")
    except ImportError:
        # Exact pure-Python fallback for environments without NetworkX
        adj = defaultdict(list)
        nodes = {}
        for _, row in stations_df.iterrows():
            code = str(row["station_code"]).strip().upper()
            nodes[code] = {
                "station_code": code,
                "station_name": row.get("station_name", code),
                "state": row.get("state", "Unknown"),
                "zone": row.get("zone", "UNKNOWN"),
                "is_junction": bool(row.get("is_junction", False)),
            }

        edge_count = 0
        for _, row in routes_df.iterrows():
            u = str(row["from_station_code"]).strip().upper()
            v = str(row["to_station_code"]).strip().upper()
            d = float(row.get("distance_km", 50.0))
            if u in nodes and v in nodes and u != v:
                adj[u].append((v, d))
                adj[v].append((u, d))
                edge_count += 1

        n = len(nodes)
        # Connected components
        visited = set()
        components = 0
        for node in nodes:
            if node not in visited:
                components += 1
                q = deque([node])
                visited.add(node)
                while q:
                    curr = q.popleft()
                    for nxt, _ in adj[curr]:
                        if nxt not in visited:
                            visited.add(nxt)
                            q.append(nxt)

        # Shortest-path all-pairs for exact closeness & approximate betweenness
        betweenness = defaultdict(float)
        closeness = {}
        all_nodes = list(nodes.keys())
        for s in all_nodes:
            dist = {s: 0.0}
            preds = defaultdict(list)
            sigma = defaultdict(float)
            sigma[s] = 1.0
            pq = [(0.0, s)]
            stack = []
            while pq:
                d_u, u = heapq.heappop(pq)
                if d_u > dist.get(u, float("inf")):
                    continue
                stack.append(u)
                for v, w in adj[u]:
                    alt = d_u + w
                    if alt < dist.get(v, float("inf")) - 1e-9:
                        dist[v] = alt
                        heapq.heappush(pq, (alt, v))
                        preds[v] = [u]
                        sigma[v] = sigma[u]
                    elif abs(alt - dist.get(v, float("inf"))) <= 1e-9:
                        preds[v].append(u)
                        sigma[v] += sigma[u]

            reachable = [d for k, d in dist.items() if k != s and d > 0]
            if reachable:
                closeness[s] = round(len(reachable) / sum(reachable), 4)
            else:
                closeness[s] = 0.0

            delta = defaultdict(float)
            while stack:
                w_node = stack.pop()
                for p in preds[w_node]:
                    if sigma[w_node] > 0:
                        delta[p] += (sigma[p] / sigma[w_node]) * (1.0 + delta[w_node])
                if w_node != s:
                    betweenness[w_node] += delta[w_node]

        norm = (n - 1) * (n - 2) if n > 2 else 1.0
        centrality_records = []
        for code, attrs in nodes.items():
            deg = len(adj[code])
            centrality_records.append(
                {
                    **attrs,
                    "degree": deg,
                    "degree_centrality": round(deg / max(n - 1, 1), 4),
                    "betweenness_centrality": round(betweenness[code] / norm, 4),
                    "closeness_centrality": closeness.get(code, 0.0),
                }
            )
        centrality_records.sort(
            key=lambda x: (x["betweenness_centrality"], x["degree"]), reverse=True
        )

        summary = {
            "nodes": n,
            "edges": edge_count,
            "connected_components": components,
            "is_connected": components == 1,
            "density": round((2 * edge_count) / (n * (n - 1)), 4) if n > 1 else 0.0,
            "avg_degree": round((2 * edge_count) / max(n, 1), 2),
        }
        return summary, centrality_records


def build_bundle() -> Path:
    """Build and write the JSON + JS data bundle for the frontend."""
    datasets = load_all_datasets()
    stations_df = datasets["stations"]
    routes_df = datasets["routes"]
    fares_df = datasets["fares"]
    state_infra_df = datasets["state_infra"]
    zones_df = datasets["zones"]
    districts_df = datasets["districts"]
    historical_df = datasets["historical"]
    corridors_df = datasets["corridors"]

    state_comp_df = compute_state_comparison(state_infra_df, stations_df)
    district_comp_df = compute_district_connectivity(districts_df, stations_df)
    hist_growth_df = compute_historical_growth(historical_df)
    graph_summary, centrality_records = _compute_graph_with_fallback(
        stations_df, routes_df
    )

    bundle = {
        "metadata": {
            "app_name": "RAILINSIGHT INDIA",
            "subtitle": "Indian Railway Connectivity & Cost Intelligence Explorer",
            "regions": ["Karnataka", "Andhra Pradesh", "Tamil Nadu", "Delhi (NCT)"],
            "cleaning_reports": datasets["cleaning_reports"],
        },
        "stations": stations_df.to_dict(orient="records"),
        "routes": routes_df.to_dict(orient="records"),
        "fares": fares_df.to_dict(orient="records"),
        "state_comparison": state_comp_df.to_dict(orient="records"),
        "zones": zones_df.to_dict(orient="records"),
        "districts": district_comp_df.to_dict(orient="records"),
        "historical": hist_growth_df.fillna(0).to_dict(orient="records"),
        "corridors": corridors_df.to_dict(orient="records"),
        "tracks_geojson": datasets["tracks_geojson"],
        "graph_summary": graph_summary,
        "centrality": centrality_records,
    }

    out_dir = PROJECT_ROOT / "frontend" / "data"
    out_dir.mkdir(parents=True, exist_ok=True)

    json_path = out_dir / "railinsight_bundle.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(bundle, f, indent=2)

    js_path = out_dir / "bundle.js"
    with open(js_path, "w", encoding="utf-8") as f:
        f.write("window.RAILINSIGHT_DATA = ")
        json.dump(bundle, f)
        f.write(";\n")

    print(f"Built frontend data bundle: {json_path} ({len(stations_df)} stations, {len(routes_df)} edges)")
    return json_path


if __name__ == "__main__":
    build_bundle()
