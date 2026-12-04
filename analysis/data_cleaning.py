"""
data_cleaning.py
----------------
Beginner-friendly, reusable Pandas functions for cleaning Indian Railway
datasets in RAILINSIGHT INDIA.

Handles:
1. Missing values (filling or flagging missing numeric/text fields)
2. Duplicate station codes / names
3. Invalid geographical coordinates (outside India's bounding box)
4. Inconsistent station names & spelling variations
5. Duplicate railway connections (undirected edge deduplication)
6. Reference-year consistency tagging
"""

from __future__ import annotations

import re
from typing import Tuple, Dict, Any
import numpy as np
import pandas as pd


# Approximate geographical bounding box for India (used to catch bad lat/lon)
INDIA_LAT_MIN, INDIA_LAT_MAX = 6.5, 37.5
INDIA_LON_MIN, INDIA_LON_MAX = 68.0, 97.5

# Common spelling / naming normalisations in Indian Railway datasets
STATION_NAME_ALIASES = {
    "BANGALORE CITY": "KSR BENGALURU",
    "BANGALORE": "KSR BENGALURU",
    "SBC": "KSR BENGALURU",
    "CHENNAI CENTRAL": "MGR CHENNAI CENTRAL",
    "MADRAS CENTRAL": "MGR CHENNAI CENTRAL",
    "JHANSI JN": "VEERANGANA LAXMIBAI JHANSI",
    "HUBLI": "HUBBALLI JN",
    "MYSORE": "MYSURU JN",
    "GULBARGA": "KALABURAGI JN",
    "DELHI": "OLD DELHI JN",
    "H NIZAMUDDIN": "HAZRAT NIZAMUDDIN",
}

STATE_NAME_ALIASES = {
    "DELHI": "Delhi (NCT)",
    "NCT OF DELHI": "Delhi (NCT)",
    "NEW DELHI": "Delhi (NCT)",
    "DELHI (NCT)": "Delhi (NCT)",
    "KARNATAKA": "Karnataka",
    "ANDHRA PRADESH": "Andhra Pradesh",
    "TAMIL NADU": "Tamil Nadu",
}


def standardize_station_name(name: Any) -> str:
    """Clean whitespace, uppercase, and normalise common station name variants."""
    if pd.isna(name):
        return "UNKNOWN"
    cleaned = re.sub(r"\s+", " ", str(name).strip()).upper()
    # Replace 'JUNCTION' with 'JN' for consistency
    cleaned = re.sub(r"\bJUNCTION\b", "JN", cleaned)
    return STATION_NAME_ALIASES.get(cleaned, cleaned)


def standardize_state_name(state: Any) -> str:
    """Standardise state/UT names across datasets."""
    if pd.isna(state):
        return "Unknown"
    cleaned = re.sub(r"\s+", " ", str(state).strip()).upper()
    return STATE_NAME_ALIASES.get(cleaned, str(state).strip().title())


def clean_stations_df(df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Clean a railway stations DataFrame and return (cleaned_df, cleaning_report).

    Expected core columns:
        station_code, station_name, state, district, zone,
        latitude, longitude, is_junction
    """
    report: Dict[str, Any] = {
        "initial_rows": len(df),
        "missing_coords_removed": 0,
        "invalid_coords_removed": 0,
        "duplicates_removed": 0,
        "names_standardized": 0,
        "final_rows": 0,
    }

    if df.empty:
        return df.copy(), report

    cleaned = df.copy()
    cleaned.columns = [c.strip().lower().replace(" ", "_") for c in cleaned.columns]

    # 1. Standardise station codes and names
    if "station_code" in cleaned.columns:
        cleaned["station_code"] = (
            cleaned["station_code"].fillna("UNK").astype(str).str.strip().str.upper()
        )
    if "station_name" in cleaned.columns:
        original_names = cleaned["station_name"].astype(str)
        cleaned["station_name"] = cleaned["station_name"].apply(standardize_station_name)
        report["names_standardized"] = int((original_names != cleaned["station_name"]).sum())

    if "state" in cleaned.columns:
        cleaned["state"] = cleaned["state"].apply(standardize_state_name)

    if "district" in cleaned.columns:
        cleaned["district"] = cleaned["district"].fillna("Unspecified").astype(str).str.strip()

    if "zone" in cleaned.columns:
        cleaned["zone"] = cleaned["zone"].fillna("UNKNOWN").astype(str).str.strip().str.upper()

    if "is_junction" in cleaned.columns:
        cleaned["is_junction"] = (
            cleaned["is_junction"]
            .fillna(False)
            .astype(str)
            .str.lower()
            .isin(["true", "1", "yes", "y"])
        )

    # 2. Convert coordinates to numeric and drop missing/invalid coordinates
    for col in ["latitude", "longitude"]:
        if col in cleaned.columns:
            cleaned[col] = pd.to_numeric(cleaned[col], errors="coerce")

    if {"latitude", "longitude"}.issubset(cleaned.columns):
        missing_mask = cleaned["latitude"].isna() | cleaned["longitude"].isna()
        report["missing_coords_removed"] = int(missing_mask.sum())
        cleaned = cleaned[~missing_mask]

        valid_geo = (
            cleaned["latitude"].between(INDIA_LAT_MIN, INDIA_LAT_MAX)
            & cleaned["longitude"].between(INDIA_LON_MIN, INDIA_LON_MAX)
        )
        report["invalid_coords_removed"] = int((~valid_geo).sum())
        cleaned = cleaned[valid_geo]

    # 3. Remove duplicate station codes (keep first non-null record)
    if "station_code" in cleaned.columns:
        before_dedup = len(cleaned)
        cleaned = cleaned.drop_duplicates(subset=["station_code"], keep="first")
        report["duplicates_removed"] = before_dedup - len(cleaned)

    cleaned = cleaned.reset_index(drop=True)
    report["final_rows"] = len(cleaned)
    return cleaned, report


def clean_routes_df(df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Clean railway edge/connection records and remove duplicate undirected edges.
    """
    report: Dict[str, Any] = {
        "initial_rows": len(df),
        "self_loops_removed": 0,
        "duplicate_edges_removed": 0,
        "invalid_distance_fixed": 0,
        "final_rows": 0,
    }

    if df.empty:
        return df.copy(), report

    cleaned = df.copy()
    cleaned.columns = [c.strip().lower().replace(" ", "_") for c in cleaned.columns]

    for col in ["from_station_code", "to_station_code"]:
        if col in cleaned.columns:
            cleaned[col] = cleaned[col].fillna("").astype(str).str.strip().str.upper()

    if {"from_station_code", "to_station_code"}.issubset(cleaned.columns):
        # Drop empty codes or self-loops (A -> A)
        valid_nodes = (cleaned["from_station_code"] != "") & (cleaned["to_station_code"] != "")
        self_loops = cleaned["from_station_code"] == cleaned["to_station_code"]
        report["self_loops_removed"] = int((~valid_nodes | self_loops).sum())
        cleaned = cleaned[valid_nodes & (~self_loops)].copy()

        # Deduplicate undirected pairs (A-B is the same physical track link as B-A)
        cleaned["_edge_pair"] = cleaned.apply(
            lambda r: tuple(sorted([r["from_station_code"], r["to_station_code"]])),
            axis=1,
        )
        before_dedup = len(cleaned)
        cleaned = cleaned.drop_duplicates(subset=["_edge_pair"], keep="first").drop(
            columns=["_edge_pair"]
        )
        report["duplicate_edges_removed"] = before_dedup - len(cleaned)

    if "distance_km" in cleaned.columns:
        cleaned["distance_km"] = pd.to_numeric(cleaned["distance_km"], errors="coerce")
        invalid_dist = cleaned["distance_km"].isna() | (cleaned["distance_km"] <= 0)
        report["invalid_distance_fixed"] = int(invalid_dist.sum())
        if invalid_dist.any():
            median_dist = cleaned.loc[~invalid_dist, "distance_km"].median()
            cleaned.loc[invalid_dist, "distance_km"] = (
                median_dist if not pd.isna(median_dist) else 50.0
            )

    cleaned = cleaned.reset_index(drop=True)
    report["final_rows"] = len(cleaned)
    return cleaned, report


def clean_fares_df(df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Clean passenger fare records, ensuring numeric fares/distances and valid classes.
    """
    report: Dict[str, Any] = {
        "initial_rows": len(df),
        "invalid_rows_removed": 0,
        "final_rows": 0,
    }
    if df.empty:
        return df.copy(), report

    cleaned = df.copy()
    cleaned.columns = [c.strip().lower().replace(" ", "_") for c in cleaned.columns]

    for col in ["origin_code", "destination_code", "travel_class"]:
        if col in cleaned.columns:
            cleaned[col] = cleaned[col].fillna("").astype(str).str.strip().str.upper()

    for num_col in ["distance_km", "base_fare_inr", "reservation_charge_inr", "superfast_charge_inr", "gst_inr", "total_fare_inr"]:
        if num_col in cleaned.columns:
            cleaned[num_col] = pd.to_numeric(cleaned[num_col], errors="coerce")

    if {"distance_km", "total_fare_inr"}.issubset(cleaned.columns):
        invalid = (
            cleaned["distance_km"].isna()
            | (cleaned["distance_km"] <= 0)
            | cleaned["total_fare_inr"].isna()
            | (cleaned["total_fare_inr"] <= 0)
        )
        report["invalid_rows_removed"] = int(invalid.sum())
        cleaned = cleaned[~invalid].copy()
        cleaned["fare_per_km_inr"] = np.round(
            cleaned["total_fare_inr"] / cleaned["distance_km"], 2
        )

    cleaned = cleaned.reset_index(drop=True)
    report["final_rows"] = len(cleaned)
    return cleaned, report
