# RAILINSIGHT INDIA — Indian Railway Connectivity & Cost Intelligence Explorer

**RAILINSIGHT INDIA** is a modular, beginner-friendly Data Science, GIS, and Graph Analytics web application analysing railway infrastructure and passenger travel costs across **Karnataka**, **Andhra Pradesh**, **Tamil Nadu**, and **Delhi (NCT)**.

**GitHub Repository:** https://github.com/siddharthrajamani123/DVZ-Siddharth-1BM25AD056

---

## 1. Architecture & Technology Stack

- **Backend & Data Science (Python):**
  - `pandas` — tabular data loading, cleaning, grouping, and density calculations
  - `numpy` — numerical rounding and vectorised calculations
  - `networkx` — graph theory modelling (nodes = stations, edges = physical track links), centrality metrics, connected components, and Dijkstra shortest infrastructure paths
  - `matplotlib` & `seaborn` — available for notebook/script statistical plotting
  - `backend/server.py` — lightweight built-in Python HTTP + JSON API server (`http://localhost:8080`)
- **Frontend (HTML / CSS / JavaScript / AngularJS):**
  - **HTML5 & Tailwind CSS + custom `styles.css`** — responsive GIS/analytics dashboard layout
  - **AngularJS 1.8.3 (`app.js`)** — two-way data binding, module navigation, interactive filters, CSV upload parsing, and fare component simulator
  - **Leaflet.js** — interactive GIS railway map with station markers, major junctions, GeoJSON track corridors, region/district zoom, station search, and reset-map button
  - **Plotly.js** — interactive bar charts, grouped bar charts, donut charts, heatmaps, scatter plots, area/line charts, and geo-positioned network graphs

---

## 2. Project Folder Structure

```text
RAILINSIGHT_INDIA/
├── backend/
│   ├── build_frontend_data.py   # Runs Python cleaning, stats & NetworkX -> exports JSON/JS bundle
│   └── server.py                # Local HTTP server + /api/shortest-path & /api/estimate-fare
├── frontend/
│   ├── index.html               # AngularJS 8-module single-page dashboard
│   ├── css/styles.css           # Indian Railways-inspired theme & KPI cards
│   ├── js/app.js                # AngularJS controller, Leaflet map, Plotly charts, Dijkstra, CSV upload
│   └── data/                    # Auto-generated bundle.js & railinsight_bundle.json
├── analysis/
│   ├── data_cleaning.py         # Reusable Pandas cleaning functions
│   ├── railway_statistics.py    # State, district & historical metric aggregations
│   ├── graph_analysis.py        # NetworkX graph builder, centrality & shortest path
│   └── fare_analysis.py         # IRCA/PIB July 2025 fare component calculator
├── utils/
│   ├── data_loader.py           # Safe CSV/GeoJSON loader & uploaded-CSV validator
│   └── map_utils.py             # Folium helper (optional standalone map generation)
├── scripts/
│   └── fetch_osm_and_datameet.py # Optional script to download full DataMeet & OSM Overpass data
├── data/                        # Verified & clearly labeled starter CSV/GeoJSON datasets
├── tests/
│   └── test_railinsight.py      # Automated unit tests
├── DATA_SOURCES.md
├── README.md
└── requirements.txt
```

---

## 3. How to Install & Run on Windows

1. **Open Command Prompt or PowerShell** inside the `RAILINSIGHT_INDIA` folder:
   ```powershell
   cd path\to\RAILINSIGHT_INDIA
   ```
2. **Create and activate a virtual environment (recommended):**
   ```powershell
   python -m venv venv
   venv\Scripts\activate
   ```
3. **Install Python dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```
4. **(Optional) Download full DataMeet & OpenStreetMap track GeoJSON:**
   ```powershell
   python scripts\fetch_osm_and_datameet.py
   ```
5. **Run automated tests:**
   ```powershell
   python -m unittest discover -s tests -v
   ```
6. **Build the data bundle and start the web application:**
   ```powershell
   python backend\server.py
   ```
   Open your browser to **http://localhost:8080**.

### Deploy to Vercel

1. Import the GitHub repository in Vercel.
2. Keep the repository root as the project root.
3. Vercel uses `pyproject.toml` and `api/index.py` as the Python entrypoint.
4. The serverless application serves the dashboard and `/api/*` routes.

---

## 4. Beginner's Guide: How Every Part Works

1. **Data Cleaning (`analysis/data_cleaning.py`):**
   - `standardize_station_name()` trims spaces, uppercases names, and unifies aliases (e.g., `Bangalore City` -> `KSR BENGALURU`).
   - `clean_stations_df()` coerces `latitude`/`longitude` to numbers, drops coordinates outside India (`6.5–37.5°N, 68.0–97.5°E`), and removes duplicate `station_code` rows.
   - `clean_routes_df()` removes self-loops (`A -> A`) and deduplicates undirected track edges (`A-B` and `B-A` are the same physical link).
2. **Graph Theory & NetworkX (`analysis/graph_analysis.py`):**
   - Each station is a **node**, and each physical rail segment is an **edge** weighted by `distance_km`.
   - **Degree Centrality** counts how many direct rail links meet at a station (identifies local hubs).
   - **Betweenness Centrality** measures how often a station lies on the shortest path between other station pairs (identifies critical national/regional junctions like `BZA`, `GTL`, `KJM`, `JTJ`).
   - **Shortest Infrastructure Path** uses Dijkstra's algorithm (`nx.shortest_path`) to find minimum-distance track paths — distinct from scheduled passenger trains, which follow fixed timetables.
3. **Interactive GIS Map (`frontend/js/app.js`):**
   - Uses **Leaflet.js** with ArcGIS basemap tiles.
   - Plots stations (`L.circleMarker`) and multi-point GeoJSON track corridors (`L.geoJSON`), never imaginary straight lines.
4. **Fare Intelligence (`analysis/fare_analysis.py`):**
   - Applies official ancillary charges (Reservation Fee, Superfast Surcharge, 5% GST on AC classes) from PIB/IRCA rules alongside a transparent demo base-rate model, and lets you upload your own verified CSV in the browser.

---

## 5. Limitations & Future Enhancements

- **District & Station Completeness:** The bundled starter set covers 56 major stations and 30 districts; running `scripts/fetch_osm_and_datameet.py` expands this to thousands of stations and full OpenStreetMap track geometries.
- **Live Fares & Schedules:** Real-time IRCTC dynamic pricing and seat availability require official API access; use the built-in CSV uploader for verified fare tables.
- **Future Enhancements:** Add GTFS/timetable-based multi-hop train transfer routing and district-level Choropleth polygons (`GeoJSON` boundaries from DataMeet).
