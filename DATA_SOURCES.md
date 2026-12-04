# DATA_SOURCES.md — RAILINSIGHT INDIA

Every dataset in **RAILINSIGHT INDIA** is documented below with its exact source URL, reference year, schema, geographical coverage, limitations, and cleaning steps.

---

## 1. Verified Official Datasets

### 1.1 State-Wise Railway Route Kilometres (`data/state_infrastructure.csv`)
- **Source:** Press Information Bureau (PIB), Ministry of Railways, Government of India — *Statewise Length of Railway Lines and Survey For New Railway Lines*
- **Source URL:** https://www.pib.gov.in/newsite/printrelease.aspx?relid=155019
- **Reference Date:** As on 31 March 2016 (`2016-03-31`)
- **Format & Columns:** CSV (`state`, `state_code`, `region_type`, `route_km`, `route_km_ref_year`, `area_sqkm`, `total_districts_official`, `primary_zones`, `data_status`)
- **Geographical Coverage:** Karnataka (`3,281.36 km`), Andhra Pradesh (`3,703.25 km`), Tamil Nadu (`4,027.08 km`), Delhi NCT (`183.23 km`).
- **Limitations:** Latest complete public PIB Lok Sabha state-wise table retrieved in this session is 2016. Newer state-level route additions (2017–2025) are not included in this 2016 baseline, so the reference year is explicitly tagged and never mixed silently.

### 1.2 State-Wise Railway Electrification Percentage (`data/state_infrastructure.csv`)
- **Source:** Press Information Bureau (PIB), Ministry of Railways — *Indian Railways Electrification Cuts Diesel Consumption*
- **Source URL:** https://www.pib.gov.in/PressReleasePage.aspx?PRID=2226551
- **Reference Date:** 11 February 2026 (`2026-02-11`)
- **Values:** Andhra Pradesh (`100%`), Delhi (`100%`), Tamil Nadu (`97%`), Karnataka (`97%`).

### 1.3 All-India Historical Railway Infrastructure (`data/historical_infrastructure.csv`)
- **Source:** Indian Railways Year Books 2023–24 & 2024–25
- **Source URLs:**
  - https://www.scribd.com/document/900979178/IR-Year-Book-2023-24-English
  - https://www.scribd.com/document/1037207452/Indian-Railways-Year-Book-2024-25
- **Reference Years:** `2022-23`, `2023-24`, `2024-25`
- **Columns:** `year`, `total_route_km`, `bg_route_km`, `mg_route_km`, `ng_route_km`, `running_track_km`, `total_track_km`, `electrified_route_km`, `scope`, `source`, `source_url`
- **Limitations:** Covers All-India totals (not disaggregated by state).

### 1.4 Passenger Fare Rationalisation & Ancillary Charges (`analysis/fare_analysis.py`)
- **Source:** PIB Press Release (*Railways Rationalises Basic Fare for Passenger Train Services w.e.f. 1st July 2025*) & eRail / IRCA component rules
- **Source URLs:**
  - https://www.pib.gov.in/PressReleasePage.aspx?PRID=2140857
  - https://erail.in/info/train-fare-general/401
- **Reference Date:** Effective 01 July 2025
- **Limitations:** Official per-km distance-slab lookup tables vary by train type, dynamic pricing, and catering. Therefore, `data/railway_fares.csv` is explicitly labeled **`Demo Component Estimate (Not Official Booking Price)`** and the UI includes a **CSV Upload** feature for verified IRCTC/eRail fare tables.

### 1.5 Cross-Region Corridor Distances & Representative Services (`data/cross_region_corridors.csv`)
- **Source URLs:**
  - Bengaluru–Chennai (`~356 km`): https://tickets.paytm.com/trains/ksr-bengaluru-to-mgr-chennai-central-trains
  - Bengaluru–New Delhi (`2,392 km`, Karnataka Express 12627): https://en.wikipedia.org/wiki/Karnataka_Express
  - Chennai–New Delhi (`2,181 km`, Tamil Nadu Express 12622): https://www.railyatri.in/trains/route-12622-tamil%20nadu%20express
  - Vijayawada–New Delhi (`1,751 km`, AP Express 20805/20806): https://www.railyatri.in/m/time-table/20806
  - Chennai–Vijayawada (`431 km`): https://www.railyatri.in/trains/route-12621-tamil-nadu-expres

---

## 2. Starter / Demonstration Datasets & Full Local Download Instructions

### 2.1 Stations, Routes & Track Geometry (`data/stations.csv`, `data/railway_routes.csv`, `data/railway_tracks_sample.geojson`)
- **Included Starter Set:** 56 major stations & junctions with real coordinates across KA, AP, TN, and Delhi NCT, plus 61 physical corridor segments.
- **Full Community & GIS Sources:**
  - **DataMeet Indian Railways (`stations.json`, `trains.json`, `schedules.json`):** https://github.com/datameet/railways
  - **OpenStreetMap Overpass API:** https://overpass-api.de/api/interpreter
- **How to Download Full Data Locally:**
  Run from inside `RAILINSIGHT_INDIA/`:
  ```bash
  python scripts/fetch_osm_and_datameet.py
  python backend/build_frontend_data.py
  ```
  This downloads `data/datameet_stations.json` and queries Overpass API for `data/osm_railway_tracks.geojson`.

### 2.2 District Connectivity (`data/districts.csv`)
- **Status:** `Sample Starter District Set` (30 key districts across KA, AP, TN, and Delhi NCT).
- **Limitations:** Does not include all 106 districts across the four regions; users can expand `data/districts.csv` with full Census/OSM station-district counts and re-run `python backend/build_frontend_data.py`.

---

## 3. Data Cleaning Performed (`analysis/data_cleaning.py`)
1. **Station Name & State Standardisation:** Normalises whitespace, case, `JUNCTION` -> `JN`, and aliases (e.g., `Bangalore City` -> `KSR BENGALURU`, `NCT of Delhi` -> `Delhi (NCT)`).
2. **Coordinate Validation:** Drops rows with missing coordinates or coordinates outside India's bounding box (`lat: 6.5–37.5`, `lon: 68.0–97.5`).
3. **Deduplication:** Removes duplicate `station_code` entries and deduplicates undirected railway edges (`A–B` == `B–A`) while removing self-loops (`A–A`).
4. **Numeric Type Coercion:** Safely converts distances, fares, and coordinates using `pd.to_numeric(..., errors="coerce")`.
