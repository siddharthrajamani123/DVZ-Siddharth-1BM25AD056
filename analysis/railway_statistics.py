"""
railway_statistics.py
---------------------
Statistical aggregations for state-wise comparison, district-level
connectivity, and historical infrastructure trends.
"""

from __future__ import annotations

import pandas as pd
import numpy as np


def compute_state_comparison(
    state_infra_df: pd.DataFrame,
    stations_df: pd.DataFrame,
) -> pd.DataFrame:
    """
    Merge official state infrastructure statistics with mapped station counts
    to compute station density, route density, and junction counts.

    Note: Station & junction counts reflect the mapped dataset in `stations_df`,
    while route_km and electrification_pct carry explicit reference years.
    """
    df = state_infra_df.copy()

    if not stations_df.empty and "state" in stations_df.columns:
        agg = (
            stations_df.groupby("state", as_index=False)
            .agg(
                mapped_stations=("station_code", "count"),
                mapped_junctions=("is_junction", "sum"),
                zones_count=("zone", "nunique"),
            )
        )
        df = df.merge(agg, on="state", how="left")
    else:
        df["mapped_stations"] = 0
        df["mapped_junctions"] = 0
        df["zones_count"] = 0

    for col in ["mapped_stations", "mapped_junctions", "zones_count"]:
        df[col] = df[col].fillna(0).astype(int)

    # Density per 1,000 sq km
    df["route_density_per_1000_sqkm"] = np.round(
        (df["route_km"] / df["area_sqkm"]) * 1000.0, 2
    )
    df["mapped_station_density_per_1000_sqkm"] = np.round(
        (df["mapped_stations"] / df["area_sqkm"]) * 1000.0, 2
    )
    return df


def compute_district_connectivity(
    districts_df: pd.DataFrame,
    stations_df: pd.DataFrame,
    exclude_nct: bool = False,
) -> pd.DataFrame:
    """
    Calculate district-level station counts and stations per 1,000 sq km.

    Delhi (NCT) is flagged separately because as a compact National Capital
    Territory its administrative districts are not directly comparable in area
    to large rural/urban districts in Karnataka, Andhra Pradesh, or Tamil Nadu.
    """
    df = districts_df.copy()
    if exclude_nct:
        df = df[df["state"] != "Delhi (NCT)"].copy()

    if not stations_df.empty and {"state", "district"}.issubset(stations_df.columns):
        st_agg = (
            stations_df.groupby(["state", "district"], as_index=False)
            .agg(
                mapped_stations=("station_code", "count"),
                junctions=("is_junction", "sum"),
            )
        )
        df = df.merge(st_agg, on=["state", "district"], how="left")
    else:
        df["mapped_stations"] = 0
        df["junctions"] = 0

    df["mapped_stations"] = df["mapped_stations"].fillna(0).astype(int)
    df["junctions"] = df["junctions"].fillna(0).astype(int)

    # Use official/reference station count if provided, else mapped count
    if "total_stations_ref" in df.columns:
        station_col = df["total_stations_ref"].fillna(df["mapped_stations"])
    else:
        station_col = df["mapped_stations"]

    df["stations_per_1000_sqkm"] = np.round(
        (station_col / df["area_sqkm"]) * 1000.0, 2
    )
    return df


def compute_historical_growth(hist_df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute year-over-year changes and electrification percentage for the
    historical Indian Railways infrastructure series.
    """
    df = hist_df.sort_values("year").copy()
    df["electrification_pct"] = np.round(
        (df["electrified_route_km"] / df["total_route_km"]) * 100.0, 2
    )
    df["route_km_yoy_change"] = df["total_route_km"].diff()
    df["electrified_km_yoy_change"] = df["electrified_route_km"].diff()
    return df
