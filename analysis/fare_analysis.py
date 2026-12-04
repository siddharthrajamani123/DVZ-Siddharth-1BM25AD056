"""
fare_analysis.py
----------------
Passenger fare analytics and transparent Indian Railways fare-component
calculator.

IMPORTANT TRANSPARENCY NOTE:
- Official IRCA / PIB fare rationalisation rules (effective 01 July 2025,
  PIB PRID=2140857) define ancillary charges (Reservation Fee, Superfast
  Surcharge, 5% GST on AC classes) and per-km rationalisation adjustments.
- Exact train-specific booking fares vary by distance slab, dynamic/flexi-fare
  pricing (Rajdhani/Duronto/Shatabdi), catering charges, and quotas.
- This module NEVER presents an estimated fare as an official booking price;
  it clearly separates verified/uploaded CSV fares from illustrative
  component-based estimates.
"""

from __future__ import annotations

from typing import Dict, Any
import pandas as pd
import numpy as np


# Official ancillary charges (INR) per Indian Railways / IRCA rules
RESERVATION_CHARGES: Dict[str, int] = {
    "SL": 20,
    "3E": 40,
    "3A": 40,
    "2A": 50,
    "1A": 60,
    "CC": 40,
    "EC": 60,
    "2S": 15,
}

SUPERFAST_SURCHARGES: Dict[str, int] = {
    "SL": 30,
    "3E": 45,
    "3A": 45,
    "2A": 45,
    "1A": 75,
    "CC": 45,
    "EC": 75,
    "2S": 15,
}

AC_CLASSES = {"3E", "3A", "2A", "1A", "CC", "EC"}

# Illustrative per-km base rates (INR/km) for educational demonstration only
DEMO_BASE_RATE_PER_KM: Dict[str, float] = {
    "2S": 0.35,
    "SL": 0.52,
    "3E": 1.25,
    "3A": 1.38,
    "2A": 1.98,
    "1A": 3.35,
    "CC": 1.45,
    "EC": 2.95,
}


def estimate_fare_breakdown(
    distance_km: float,
    travel_class: str,
    is_superfast: bool = True,
    dynamic_surge_pct: float = 0.0,
    concession_pct: float = 0.0,
) -> Dict[str, Any]:
    """
    Compute an ILLUSTRATIVE fare breakdown using official ancillary charges
    (Reservation + Superfast + 5% AC GST) and a demonstration base-rate model.
    Not an official IRCTC booking quote.
    """
    cls = travel_class.strip().upper()
    base_rate = DEMO_BASE_RATE_PER_KM.get(cls, 1.0)
    raw_base = max(distance_km * base_rate, 30.0)

    # Apply concession to base fare if applicable
    discounted_base = raw_base * (1.0 - max(0.0, min(concession_pct, 100.0)) / 100.0)
    dynamic_charge = discounted_base * (max(0.0, dynamic_surge_pct) / 100.0)
    reservation = RESERVATION_CHARGES.get(cls, 20)
    superfast = SUPERFAST_SURCHARGES.get(cls, 30) if is_superfast else 0

    subtotal = discounted_base + dynamic_charge + reservation + superfast
    gst = round(subtotal * 0.05, 2) if cls in AC_CLASSES else 0.0
    # Indian Railways typically rounds total ticket fare to nearest ₹5
    total_rounded = int(5 * round((subtotal + gst) / 5.0))

    return {
        "travel_class": cls,
        "distance_km": round(distance_km, 1),
        "base_fare_inr": round(discounted_base, 2),
        "dynamic_charge_inr": round(dynamic_charge, 2),
        "reservation_charge_inr": reservation,
        "superfast_charge_inr": superfast,
        "gst_inr": gst,
        "estimated_total_inr": total_rounded,
        "fare_per_km_inr": round(total_rounded / max(distance_km, 1.0), 2),
        "is_official_booking_price": False,
    }


def filter_fares(
    fares_df: pd.DataFrame,
    origin_code: str | None = None,
    destination_code: str | None = None,
    travel_classes: list[str] | None = None,
    train_categories: list[str] | None = None,
) -> pd.DataFrame:
    """Filter a fare dataset by origin, destination, class, and train category."""
    df = fares_df.copy()
    if origin_code and origin_code != "ALL":
        df = df[df["origin_code"] == origin_code]
    if destination_code and destination_code != "ALL":
        df = df[df["destination_code"] == destination_code]
    if travel_classes:
        df = df[df["travel_class"].isin(travel_classes)]
    if train_categories and "train_category" in df.columns:
        df = df[df["train_category"].isin(train_categories)]
    return df.reset_index(drop=True)
