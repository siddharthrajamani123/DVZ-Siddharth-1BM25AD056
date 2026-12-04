"""
data_loader.py
--------------
Centralised data loading utilities for RAILINSIGHT INDIA.
Handles safe CSV/GeoJSON loading, automatic cleaning via `analysis/data_cleaning.py`,
and uploaded-CSV validation so every page stays consistent and error-resilient.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Any, Tuple
import pandas as pd

from analysis.data_cleaning import (
    clean_stations_df,
    clean_routes_df,
    clean_fares_df,
)

# Project root is the parent of utils/
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"


def load_csv_safe(filename: str) -> pd.DataFrame:
    """Load a CSV from the data/ folder, returning an empty DataFrame if missing."""
    path = DATA_DIR / filename
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def load_all_datasets() -> Dict[str, Any]:
    """
    Load and clean all core datasets for RAILINSIGHT INDIA.
    Returns a dictionary containing DataFrames, GeoJSON track data, and
    data-cleaning audit reports.
    """
    raw_stations = load_csv_safe("stations.csv")
    stations_df, stations_report = clean_stations_df(raw_stations)

    raw_routes = load_csv_safe("railway_routes.csv")
    routes_df, routes_report = clean_routes_df(raw_routes)

    raw_fares = load_csv_safe("railway_fares.csv")
    fares_df, fares_report = clean_fares_df(raw_fares)

    state_infra_df = load_csv_safe("state_infrastructure.csv")
    zones_df = load_csv_safe("railway_zones.csv")
    districts_df = load_csv_safe("districts.csv")
    historical_df = load_csv_safe("historical_infrastructure.csv")
    corridors_df = load_csv_safe("cross_region_corridors.csv")

    tracks_geojson = load_tracks_geojson()

    return {
        "stations": stations_df,
        "routes": routes_df,
        "fares": fares_df,
        "state_infra": state_infra_df,
        "zones": zones_df,
        "districts": districts_df,
        "historical": historical_df,
        "corridors": corridors_df,
        "tracks_geojson": tracks_geojson,
        "cleaning_reports": {
            "stations": stations_report,
            "routes": routes_report,
            "fares": fares_report,
        },
    }


def load_tracks_geojson(filename: str = "railway_tracks_sample.geojson") -> Dict[str, Any]:
    """Load railway track GeoJSON (preferring full OSM extract if present)."""
    osm_path = DATA_DIR / "osm_railway_tracks.geojson"
    if osm_path.exists():
        with open(osm_path, "r", encoding="utf-8") as f:
            return json.load(f)

    sample_path = DATA_DIR / filename
    if sample_path.exists():
        with open(sample_path, "r", encoding="utf-8") as f:
            return json.load(f)

    return {"type": "FeatureCollection", "features": []}


def validate_uploaded_csv(
    uploaded_file, required_columns: list[str]
) -> Tuple[pd.DataFrame, list[str]]:
    """
    Read a Streamlit UploadedFile and verify required columns exist.
    Returns (df, missing_columns).
    """
    df = pd.read_csv(uploaded_file)
    df.columns = [c.strip().lower().replace(" ", "_") for c in df.columns]
    missing = [col for col in required_columns if col not in df.columns]
    return df, missing
