"""
graph_analysis.py
-----------------
Graph Theory & NetworkX analysis of Indian Railway stations and physical
track/corridor connections.

Uses NetworkX when installed, and includes a pure-Python Dijkstra / Brandes
fallback so all graph endpoints and bundle generation work in any environment.
"""

from __future__ import annotations

import heapq
from collections import defaultdict, deque
from typing import Dict, List, Any, Tuple
import pandas as pd

try:
    import networkx as nx
except ImportError:
    nx = None


class _FallbackGraph:
    """Lightweight NetworkX-compatible undirected weighted graph fallback."""

    def __init__(self) -> None:
        self._nodes: Dict[str, Dict[str, Any]] = {}
        self._adj: Dict[str, Dict[str, Dict[str, Any]]] = defaultdict(dict)

    def add_node(self, node_id: str, **attrs: Any) -> None:
        self._nodes[node_id] = attrs
        if node_id not in self._adj:
            self._adj[node_id] = {}

    def add_edge(self, u: str, v: str, **attrs: Any) -> None:
        if u not in self._nodes:
            self.add_node(u)
        if v not in self._nodes:
            self.add_node(v)
        self._adj[u][v] = attrs
        self._adj[v][u] = attrs

    def number_of_nodes(self) -> int:
        return len(self._nodes)

    def number_of_edges(self) -> int:
        return sum(len(nbrs) for nbrs in self._adj.values()) // 2

    def degree(self, node: str) -> int:
        return len(self._adj.get(node, {}))

    def __contains__(self, node: str) -> bool:
        return node in self._nodes

    @property
    def nodes(self):
        return self._nodes

    @property
    def adj(self):
        return self._adj


def build_railway_graph(
    stations_df: pd.DataFrame,
    routes_df: pd.DataFrame,
):
    """
    Build an undirected weighted graph where:
    - Nodes = railway stations (with attributes: name, state, zone, lat, lon, is_junction)
    - Edges = physical railway connections (weight = distance_km)
    """
    G = nx.Graph() if nx is not None else _FallbackGraph()

    for _, row in stations_df.iterrows():
        code = str(row["station_code"]).strip().upper()
        G.add_node(
            code,
            station_name=row.get("station_name", code),
            state=row.get("state", "Unknown"),
            district=row.get("district", "Unspecified"),
            zone=row.get("zone", "UNKNOWN"),
            latitude=float(row["latitude"]),
            longitude=float(row["longitude"]),
            is_junction=bool(row.get("is_junction", False)),
        )

    for _, row in routes_df.iterrows():
        u = str(row["from_station_code"]).strip().upper()
        v = str(row["to_station_code"]).strip().upper()
        if u in G and v in G and u != v:
            dist = float(row.get("distance_km", 50.0))
            G.add_edge(
                u,
                v,
                distance_km=dist,
                corridor=row.get("corridor_name", "Railway Section"),
                electrified=str(row.get("electrified", "Yes")).lower() in ("true", "yes", "1"),
            )

    return G


def compute_centrality_metrics(G) -> pd.DataFrame:
    """
    Compute Degree Centrality, Betweenness Centrality, and Closeness Centrality
    for every station in the railway graph.
    """
    if G.number_of_nodes() == 0:
        return pd.DataFrame()

    if nx is not None and isinstance(G, nx.Graph):
        deg_cent = nx.degree_centrality(G)
        bet_cent = nx.betweenness_centrality(G, weight="distance_km", normalized=True)
        clo_cent = nx.closeness_centrality(G, distance="distance_km")

        rows: List[Dict[str, Any]] = []
        for node, attrs in G.nodes(data=True):
            rows.append(
                {
                    "station_code": node,
                    "station_name": attrs.get("station_name", node),
                    "state": attrs.get("state", "Unknown"),
                    "zone": attrs.get("zone", "UNKNOWN"),
                    "is_junction": attrs.get("is_junction", False),
                    "degree": G.degree(node),
                    "degree_centrality": round(deg_cent.get(node, 0.0), 4),
                    "betweenness_centrality": round(bet_cent.get(node, 0.0), 4),
                    "closeness_centrality": round(clo_cent.get(node, 0.0), 4),
                }
            )
    else:
        n = G.number_of_nodes()
        all_nodes = list(G.nodes.keys())
        betweenness = defaultdict(float)
        closeness: Dict[str, float] = {}

        for s in all_nodes:
            dist = {s: 0.0}
            preds: Dict[str, List[str]] = defaultdict(list)
            sigma: Dict[str, float] = defaultdict(float)
            sigma[s] = 1.0
            pq = [(0.0, s)]
            stack: List[str] = []

            while pq:
                d_u, u = heapq.heappop(pq)
                if d_u > dist.get(u, float("inf")):
                    continue
                stack.append(u)
                for v, eattrs in G.adj[u].items():
                    w = float(eattrs.get("distance_km", 50.0))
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
            closeness[s] = round(len(reachable) / sum(reachable), 4) if reachable else 0.0

            delta: Dict[str, float] = defaultdict(float)
            while stack:
                w_node = stack.pop()
                for p in preds[w_node]:
                    if sigma[w_node] > 0:
                        delta[p] += (sigma[p] / sigma[w_node]) * (1.0 + delta[w_node])
                if w_node != s:
                    betweenness[w_node] += delta[w_node]

        norm = (n - 1) * (n - 2) if n > 2 else 1.0
        rows = []
        for code, attrs in G.nodes.items():
            deg = G.degree(code)
            rows.append(
                {
                    "station_code": code,
                    "station_name": attrs.get("station_name", code),
                    "state": attrs.get("state", "Unknown"),
                    "zone": attrs.get("zone", "UNKNOWN"),
                    "is_junction": attrs.get("is_junction", False),
                    "degree": deg,
                    "degree_centrality": round(deg / max(n - 1, 1), 4),
                    "betweenness_centrality": round(betweenness[code] / norm, 4),
                    "closeness_centrality": closeness.get(code, 0.0),
                }
            )

    return pd.DataFrame(rows).sort_values(
        by=["betweenness_centrality", "degree"], ascending=False
    ).reset_index(drop=True)


def get_network_summary(G) -> Dict[str, Any]:
    """Return high-level graph topology metrics."""
    if G.number_of_nodes() == 0:
        return {
            "nodes": 0,
            "edges": 0,
            "connected_components": 0,
            "is_connected": False,
            "density": 0.0,
            "avg_degree": 0.0,
        }

    num_nodes = G.number_of_nodes()
    num_edges = G.number_of_edges()

    if nx is not None and isinstance(G, nx.Graph):
        components = nx.number_connected_components(G)
        density = round(nx.density(G), 4)
    else:
        visited = set()
        components = 0
        for node in G.nodes:
            if node not in visited:
                components += 1
                q = deque([node])
                visited.add(node)
                while q:
                    curr = q.popleft()
                    for nxt in G.adj[curr]:
                        if nxt not in visited:
                            visited.add(nxt)
                            q.append(nxt)
        density = round((2 * num_edges) / (num_nodes * (num_nodes - 1)), 4) if num_nodes > 1 else 0.0

    return {
        "nodes": num_nodes,
        "edges": num_edges,
        "connected_components": components,
        "is_connected": components == 1,
        "density": density,
        "avg_degree": round((2 * num_edges) / num_nodes, 2),
    }


def find_shortest_infrastructure_path(
    G, origin_code: str, destination_code: str
) -> Tuple[List[str], float, bool]:
    """
    Find the shortest infrastructure path (by distance_km) between two stations.
    Returns (path_station_codes, total_distance_km, path_exists).
    """
    u = origin_code.strip().upper()
    v = destination_code.strip().upper()
    if u not in G or v not in G:
        return [], 0.0, False
    if u == v:
        return [u], 0.0, True

    if nx is not None and isinstance(G, nx.Graph):
        try:
            path = nx.shortest_path(G, source=u, target=v, weight="distance_km")
            total_dist = nx.shortest_path_length(G, source=u, target=v, weight="distance_km")
            return path, round(float(total_dist), 2), True
        except nx.NetworkXNoPath:
            return [], 0.0, False

    dist: Dict[str, float] = {u: 0.0}
    prev: Dict[str, str] = {}
    pq: List[Tuple[float, str]] = [(0.0, u)]
    visited = set()

    while pq:
        d_curr, curr = heapq.heappop(pq)
        if curr in visited:
            continue
        visited.add(curr)
        if curr == v:
            break
        for nxt, eattrs in G.adj[curr].items():
            w = float(eattrs.get("distance_km", 50.0))
            alt = d_curr + w
            if alt < dist.get(nxt, float("inf")):
                dist[nxt] = alt
                prev[nxt] = curr
                heapq.heappush(pq, (alt, nxt))

    if v not in dist:
        return [], 0.0, False

    path = []
    curr = v
    while curr:
        path.append(curr)
        curr = prev.get(curr, "")
    path.reverse()
    return path, round(float(dist[v]), 2), True
