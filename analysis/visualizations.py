"""
visualizations.py
-----------------
Statistical and network visualization generator for RAILINSIGHT INDIA
using pandas, numpy, matplotlib, and seaborn.

Generates publication-ready PNG charts in `outputs/charts/` from the
cleaned railway datasets.

Usage:
    python analysis/visualizations.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from utils.data_loader import load_all_datasets
from analysis.graph_analysis import build_railway_graph, compute_centrality_metrics
from analysis.railway_statistics import compute_district_connectivity


def generate_all_charts(output_dir: Path | None = None) -> List[Path]:
    """Generate matplotlib + seaborn statistical charts and return file paths."""
    out = output_dir or (PROJECT_ROOT / "outputs" / "charts")
    out.mkdir(parents=True, exist_ok=True)

    sns.set_theme(style="whitegrid", context="notebook")
    datasets = load_all_datasets()
    stations_df = datasets["stations"]
    routes_df = datasets["routes"]
    fares_df = datasets["fares"]
    districts_df = datasets["districts"]

    saved: List[Path] = []

    # 1. State/UT Mapped Station Counts (Seaborn barplot)
    top_states = (
        stations_df["state"]
        .value_counts()
        .head(10)
        .reset_index()
    )
    top_states.columns = ["state", "station_count"]
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=180)
    sns.barplot(
        data=top_states,
        y="state",
        x="station_count",
        hue="state",
        palette="Blues_r",
        legend=False,
        ax=ax,
    )
    ax.set_title("Mapped Cities, Towns & Stations by State/UT (Top 10)", fontweight="bold")
    ax.set_xlabel("Station Count")
    ax.set_ylabel("")
    fig.tight_layout()
    p1 = out / "state_stations_seaborn.png"
    fig.savefig(p1)
    plt.close(fig)
    saved.append(p1)

    # 2. Fare per km by Travel Class (Seaborn boxplot + stripplot)
    if not fares_df.empty and {"travel_class", "fare_per_km_inr"}.issubset(fares_df.columns):
        fig, ax = plt.subplots(figsize=(7.5, 4.5), dpi=180)
        sns.boxplot(
            data=fares_df,
            x="travel_class",
            y="fare_per_km_inr",
            color="#DBEAFE",
            ax=ax,
        )
        sns.stripplot(
            data=fares_df,
            x="travel_class",
            y="fare_per_km_inr",
            color="#102A43",
            size=6,
            ax=ax,
        )
        ax.set_title("Fare per Kilometre Distribution by Travel Class", fontweight="bold")
        ax.set_xlabel("Travel Class")
        ax.set_ylabel("Fare (INR / km)")
        fig.tight_layout()
        p2 = out / "fare_distribution_seaborn.png"
        fig.savefig(p2)
        plt.close(fig)
        saved.append(p2)

    # 3. District Station Density (Matplotlib horizontal bar)
    dist_conn = compute_district_connectivity(districts_df, stations_df, exclude_nct=True)
    top_dist = dist_conn.sort_values("stations_per_1000_sqkm", ascending=False).head(12).iloc[::-1]
    fig, ax = plt.subplots(figsize=(8, 5), dpi=180)
    y_pos = np.arange(len(top_dist))
    ax.barh(y_pos, top_dist["stations_per_1000_sqkm"], color="#1F6F50", height=0.65)
    ax.set_yticks(y_pos)
    ax.set_yticklabels([f"{r['district']} ({r['state'][:2].upper()})" for _, r in top_dist.iterrows()])
    ax.set_title("Top 12 Districts by Railway Station Density (excl. Delhi NCT)", fontweight="bold")
    ax.set_xlabel("Stations per 1,000 sq km")
    fig.tight_layout()
    p3 = out / "district_density_matplotlib.png"
    fig.savefig(p3)
    plt.close(fig)
    saved.append(p3)

    # 4. Graph Centrality Scatter (Degree vs Betweenness via Seaborn)
    G = build_railway_graph(stations_df, routes_df)
    cent_df = compute_centrality_metrics(G)
    if not cent_df.empty:
        fig, ax = plt.subplots(figsize=(7.5, 4.5), dpi=180)
        sns.scatterplot(
            data=cent_df,
            x="degree",
            y="betweenness_centrality",
            hue="is_junction",
            palette={True: "#B83227", False: "#102A43"},
            s=65,
            alpha=0.85,
            ax=ax,
        )
        ax.set_title("Station Degree vs Betweenness Centrality", fontweight="bold")
        ax.set_xlabel("Node Degree (Direct Track Links)")
        ax.set_ylabel("Betweenness Centrality")
        fig.tight_layout()
        p4 = out / "centrality_scatter_seaborn.png"
        fig.savefig(p4)
        plt.close(fig)
        saved.append(p4)

    return saved


if __name__ == "__main__":
    paths = generate_all_charts()
    for p in paths:
        print(f"Generated chart: {p}")
