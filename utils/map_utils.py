"""
map_utils.py
------------
Folium interactive GIS map helpers for RAILINSIGHT INDIA.

Strict GIS Principle:
- Railway connections are NEVER drawn as imaginary straight lines between
  city pairs. We render actual GeoJSON MultiLineString / LineString track
  geometries (either from OpenStreetMap Overpass extracts or verified
  station-by-station corridor geometries).
"""

from __future__ import annotations

from typing import Dict, Any, List, Optional
import pandas as pd

try:
    import folium
    from folium.plugins import MarkerCluster
except ImportError:
    folium = None
    MarkerCluster = None


REGION_CENTERS: Dict[str, tuple[float, float, int]] = {
    "All Focus Regions": (18.5, 78.5, 5),
    "Karnataka": (14.8, 75.8, 7),
    "Andhra Pradesh": (15.9, 80.1, 7),
    "Tamil Nadu": (11.1, 78.6, 7),
    "Delhi (NCT)": (28.64, 77.22, 11),
}

CORRIDOR_COLORS: Dict[str, str] = {
    "South Western Railway (SWR)": "#0B4F6C",
    "Southern Railway (SR)": "#C84B31",
    "South Central / SCoR": "#2E7D32",
    "Northern Railway (NR)": "#D97706",
    "Trunk / Cross-Region": "#6D28D9",
}


def build_railway_map(
    stations_df: pd.DataFrame,
    tracks_geojson: Dict[str, Any],
    selected_region: str = "All Focus Regions",
    selected_district: Optional[str] = None,
    highlight_station_code: Optional[str] = None,
    shortest_path_codes: Optional[List[str]] = None,
    show_tracks: bool = True,
    cluster_stations: bool = False,
):
    """
    Construct an interactive Folium map with:
    - Region / district zoom
    - Colour-coded railway track GeoJSON lines
    - Distinct markers for Major Junctions vs Regular Stations
    - Clickable station popups & optional highlighted station/path
    """
    if folium is None:
        raise ImportError(
            "Folium is required for interactive maps. Install with: pip install folium streamlit-folium"
        )

    center_lat, center_lon, zoom = REGION_CENTERS.get(
        selected_region, REGION_CENTERS["All Focus Regions"]
    )

    # If a specific district is selected and has stations, zoom to its centroid
    filtered_stations = stations_df.copy()
    if selected_region != "All Focus Regions" and not filtered_stations.empty:
        filtered_stations = filtered_stations[filtered_stations["state"] == selected_region]

    if selected_district and selected_district != "All Districts" and not filtered_stations.empty:
        dist_df = filtered_stations[filtered_stations["district"] == selected_district]
        if not dist_df.empty:
            center_lat = float(dist_df["latitude"].mean())
            center_lon = float(dist_df["longitude"].mean())
            zoom = 10
            filtered_stations = dist_df

    # If user searched for a specific station, center on it
    if highlight_station_code and not stations_df.empty:
        match = stations_df[stations_df["station_code"] == highlight_station_code]
        if not match.empty:
            center_lat = float(match.iloc[0]["latitude"])
            center_lon = float(match.iloc[0]["longitude"])
            zoom = 11

    m = folium.Map(
        location=[center_lat, center_lon],
        zoom_start=zoom,
        tiles="CartoDB positron",
        control_scale=True,
    )

    # 1. Add actual railway track GeoJSON layer
    if show_tracks and tracks_geojson and tracks_geojson.get("features"):
        tracks_layer = folium.FeatureGroup(name="Railway Tracks & Corridors")
        for feat in tracks_geojson["features"]:
            props = feat.get("properties", {})
            feat_state = props.get("state", "All")
            if (
                selected_region != "All Focus Regions"
                and feat_state != "Cross-Region"
                and feat_state != selected_region
            ):
                continue

            corridor_group = props.get("corridor_group", "Trunk / Cross-Region")
            color = CORRIDOR_COLORS.get(corridor_group, "#334155")
            corridor_name = props.get("name", "Railway Track")
            electrified = props.get("electrified", "Unknown")

            folium.GeoJson(
                feat,
                style_function=lambda _, c=color: {
                    "color": c,
                    "weight": 3.5,
                    "opacity": 0.8,
                },
                tooltip=f"{corridor_name} | Electrified: {electrified}",
            ).add_to(tracks_layer)
        tracks_layer.add_to(m)

    # 2. Optional shortest-path highlight (following track nodes sequentially)
    if shortest_path_codes and len(shortest_path_codes) >= 2:
        code_to_coord = {
            row["station_code"]: (float(row["latitude"]), float(row["longitude"]))
            for _, row in stations_df.iterrows()
        }
        path_coords = [
            code_to_coord[c] for c in shortest_path_codes if c in code_to_coord
        ]
        if len(path_coords) >= 2:
            folium.PolyLine(
                locations=path_coords,
                color="#DC2626",
                weight=5,
                dash_array="8, 6",
                tooltip="Shortest Infrastructure Graph Path (Node-to-Node)",
            ).add_to(m)

    # 3. Station & Junction markers
    junction_group = folium.FeatureGroup(name="Major Railway Junctions")
    station_group = (
        MarkerCluster(name="Railway Stations")
        if cluster_stations and MarkerCluster is not None
        else folium.FeatureGroup(name="Railway Stations")
    )

    for _, row in filtered_stations.iterrows():
        code = row["station_code"]
        name = row["station_name"]
        state = row["state"]
        district = row.get("district", "Unspecified")
        zone = row.get("zone", "UNKNOWN")
        is_junc = bool(row.get("is_junction", False))
        elev = row.get("elevation_m", "N/A")
        electrified = row.get("electrified", "Yes")

        popup_html = f"""
        <div style="font-family: sans-serif; min-width: 200px;">
            <h4 style="margin:0 0 6px 0; color:#0B4F6C;">{name} ({code})</h4>
            <b>Type:</b> {"Major Junction" if is_junc else "Station"}<br>
            <b>State/UT:</b> {state}<br>
            <b>District:</b> {district}<br>
            <b>Zone:</b> {zone}<br>
            <b>Electrified:</b> {electrified}<br>
            <b>Elevation:</b> {elev} m
        </div>
        """

        is_highlighted = highlight_station_code and code == highlight_station_code
        if is_highlighted:
            folium.Marker(
                location=[row["latitude"], row["longitude"]],
                popup=folium.Popup(popup_html, max_width=280),
                tooltip=f"Selected: {name} ({code})",
                icon=folium.Icon(color="red", icon="star", prefix="fa"),
            ).add_to(m)
        elif is_junc:
            folium.CircleMarker(
                location=[row["latitude"], row["longitude"]],
                radius=7,
                color="#991B1B",
                weight=2,
                fill=True,
                fill_color="#EF4444",
                fill_opacity=0.9,
                popup=folium.Popup(popup_html, max_width=280),
                tooltip=f"Junction: {name} ({code})",
            ).add_to(junction_group)
        else:
            folium.CircleMarker(
                location=[row["latitude"], row["longitude"]],
                radius=4.5,
                color="#0B4F6C",
                weight=1.5,
                fill=True,
                fill_color="#38BDF8",
                fill_opacity=0.85,
                popup=folium.Popup(popup_html, max_width=280),
                tooltip=f"{name} ({code})",
            ).add_to(station_group)

    junction_group.add_to(m)
    station_group.add_to(m)
    folium.LayerControl(collapsed=False).add_to(m)
    return m
