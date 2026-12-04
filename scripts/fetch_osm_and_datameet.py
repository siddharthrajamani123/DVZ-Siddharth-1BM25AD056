"""
fetch_osm_and_datameet.py
-------------------------
Optional helper script for the user to run locally (with internet access)
to download:
1. DataMeet Indian Railways stations.json (https://github.com/datameet/railways)
2. OpenStreetMap railway track GeoJSON via the public Overpass API for
   Karnataka, Andhra Pradesh, Tamil Nadu, and Delhi (NCT).

Usage (from RAILINSIGHT_INDIA/ folder):
    python scripts/fetch_osm_and_datameet.py
"""

from __future__ import annotations

import json
from pathlib import Path
import urllib.request
import urllib.parse

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

DATAMEET_STATIONS_URL = (
    "https://raw.githubusercontent.com/datameet/railways/master/stations.json"
)
OVERPASS_URL = "https://overpass-api.de/api/interpreter"

# Overpass QL query for mainline railway tracks in the 4 focus regions
OVERPASS_QUERY = """
[out:json][timeout:120];
(
  area["name"="Karnataka"]["admin_level"="4"]->.ka;
  area["name"="Andhra Pradesh"]["admin_level"="4"]->.ap;
  area["name"="Tamil Nadu"]["admin_level"="4"]->.tn;
  area["name"="Delhi"]["admin_level"="4"]->.dl;
);
(
  way["railway"="rail"]["usage"="main"](area.ka);
  way["railway"="rail"]["usage"="main"](area.ap);
  way["railway"="rail"]["usage"="main"](area.tn);
  way["railway"="rail"](area.dl);
);
out geom;
"""


def download_datameet_stations() -> None:
    """Download DataMeet stations.json into data/datameet_stations.json."""
    out_path = DATA_DIR / "datameet_stations.json"
    print(f"Downloading DataMeet stations from {DATAMEET_STATIONS_URL} ...")
    urllib.request.urlretrieve(DATAMEET_STATIONS_URL, out_path)
    print(f"Saved to {out_path}")


def download_osm_tracks() -> None:
    """Query Overpass API and convert railway ways to GeoJSON FeatureCollection."""
    out_path = DATA_DIR / "osm_railway_tracks.geojson"
    print("Querying OpenStreetMap Overpass API for railway tracks...")
    data = urllib.parse.urlencode({"data": OVERPASS_QUERY}).encode("utf-8")
    req = urllib.request.Request(OVERPASS_URL, data=data)
    with urllib.request.urlopen(req, timeout=180) as resp:
        raw = json.loads(resp.read().decode("utf-8"))

    features = []
    for elem in raw.get("elements", []):
        if elem.get("type") == "way" and "geometry" in elem:
            coords = [[pt["lon"], pt["lat"]] for pt in elem["geometry"]]
            tags = elem.get("tags", {})
            features.append(
                {
                    "type": "Feature",
                    "geometry": {"type": "LineString", "coordinates": coords},
                    "properties": {
                        "name": tags.get("name", "OSM Railway Track"),
                        "electrified": tags.get("electrified", "unknown"),
                        "gauge": tags.get("gauge", "1676"),
                        "state": "OSM Extract",
                        "corridor_group": "Trunk / Cross-Region",
                    },
                }
            )

    geojson = {"type": "FeatureCollection", "features": features}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(geojson, f)
    print(f"Saved {len(features)} track segments to {out_path}")


if __name__ == "__main__":
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    download_datameet_stations()
    download_osm_tracks()
