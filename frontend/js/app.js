(function () {
  "use strict";

  const DATA = window.RAILINSIGHT_DATA || {};
  const STATIONS = DATA.stations || [];
  const ROUTES = DATA.routes || [];
  let FARES = DATA.fares || [];
  const STATE_COMP = DATA.state_comparison || [];
  const ZONES = DATA.zones || [];
  const DISTRICTS = DATA.districts || [];
  const HISTORICAL = DATA.historical || [];
  const CORRIDORS = DATA.corridors || [];
  const GRAPH_SUMMARY = DATA.graph_summary || {};
  const CENTRALITY = DATA.centrality || [];

  const STATION_BY_CODE = new Map();
  STATIONS.forEach((s) => STATION_BY_CODE.set(s.station_code, s));

  // Build fast adjacency list once for local routing & neighbour lookup
  const ADJ = new Map();
  STATIONS.forEach((s) => ADJ.set(s.station_code, []));
  ROUTES.forEach((r) => {
    const u = r.from_station_code;
    const v = r.to_station_code;
    if (ADJ.has(u) && ADJ.has(v)) {
      const w = Number(r.distance_km) || 0;
      const elec = String(r.electrified || "Yes").toLowerCase() !== "no";
      ADJ.get(u).push({ node: v, w, corridor: r.corridor_name || "", electrified: elec });
      ADJ.get(v).push({ node: u, w, corridor: r.corridor_name || "", electrified: elec });
    }
  });

  // Escape HTML to prevent XSS in popups and dynamic tables
  function esc(val) {
    return String(val == null ? "" : val)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function $(id) {
    return document.getElementById(id);
  }

  function debounce(fn, ms) {
    let t = null;
    return function (...args) {
      clearTimeout(t);
      t = setTimeout(() => fn.apply(this, args), ms);
    };
  }

  let toastTimer = null;
  function showToast(msg) {
    const el = $("toast");
    if (!el) return;
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), 3500);
  }

  // Chart registry for clean updates
  const CHARTS = {};
  function renderChart(canvasId, config) {
    if (typeof Chart === "undefined") return;
    const canvas = $(canvasId);
    if (!canvas) return;
    if (CHARTS[canvasId]) {
      CHARTS[canvasId].destroy();
    }
    CHARTS[canvasId] = new Chart(canvas, config);
  }

  // =========================================================
  // NAVIGATION & TAB LAZY RENDERING
  // =========================================================
  let activeTab = "overview";
  const renderedTabs = new Set();

  function switchTab(tabId) {
    activeTab = tabId;
    document.querySelectorAll(".nav-tab").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabId);
    });
    document.querySelectorAll(".tab-panel").forEach((sec) => {
      sec.classList.toggle("active", sec.id === "tab-" + tabId);
    });

    if (tabId === "overview") {
      if (!renderedTabs.has("overview")) {
        renderOverviewMap();
        renderOverviewChart();
        renderedTabs.add("overview");
      } else if (overviewMap) {
        setTimeout(() => overviewMap.invalidateSize(), 60);
      }
    } else if (tabId === "map") {
      renderMainMap();
      setTimeout(() => mainMap && mainMap.invalidateSize(), 60);
    } else if (tabId === "directory" && !renderedTabs.has("directory")) {
      renderDirectoryTable();
      renderedTabs.add("directory");
    } else if (tabId === "routes" && !renderedTabs.has("routes")) {
      computeAndRenderRoute();
      renderCentralityChart();
      renderedTabs.add("routes");
    } else if (tabId === "states" && !renderedTabs.has("states")) {
      renderStateCharts();
      renderDistrictChart();
      renderedTabs.add("states");
    } else if (tabId === "fares" && !renderedTabs.has("fares")) {
      calculateFare();
      renderFareCharts();
      renderedTabs.add("fares");
    } else if (tabId === "infra" && !renderedTabs.has("infra")) {
      renderInfraCharts();
      renderedTabs.add("infra");
    }
  }

  document.querySelectorAll(".nav-tab").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  $("brandLink").addEventListener("click", (e) => {
    e.preventDefault();
    switchTab("overview");
  });

  // =========================================================
  // GLOBAL HEADER SEARCH (ALL 249+ CITIES & TOWNS)
  // =========================================================
  const globalInput = $("globalSearchInput");
  const globalResults = $("globalSearchResults");

  function runGlobalSearch() {
    const q = globalInput.value.trim().toUpperCase();
    globalResults.innerHTML = "";
    if (!q) {
      globalResults.classList.remove("open");
      return;
    }
    const matches = STATIONS.filter(
      (s) =>
        s.station_code.toUpperCase().includes(q) ||
        s.station_name.toUpperCase().includes(q) ||
        (s.district && s.district.toUpperCase().includes(q)) ||
        (s.state && s.state.toUpperCase().includes(q))
    ).slice(0, 12);

    if (!matches.length) {
      const empty = document.createElement("div");
      empty.className = "search-item";
      empty.textContent = "No matching city or station found";
      globalResults.appendChild(empty);
      globalResults.classList.add("open");
      return;
    }

    matches.forEach((st) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "search-item";
      const left = document.createElement("span");
      left.innerHTML = `<strong>${esc(st.station_code)}</strong> — ${esc(st.station_name)}`;
      const right = document.createElement("span");
      right.style.color = "#52606d";
      right.style.fontSize = "0.75rem";
      right.textContent = `${st.district}, ${st.state}`;
      btn.appendChild(left);
      btn.appendChild(right);
      btn.addEventListener("click", () => {
        globalResults.classList.remove("open");
        globalInput.value = `${st.station_name} (${st.station_code})`;
        switchTab("map");
        focusStationOnMap(st);
      });
      globalResults.appendChild(btn);
    });
    globalResults.classList.add("open");
  }

  globalInput.addEventListener("input", debounce(runGlobalSearch, 120));
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".global-search")) {
      globalResults.classList.remove("open");
    }
  });

  // =========================================================
  // TAB 1: OVERVIEW
  // =========================================================
  function initOverview() {
    const uniqueStates = new Set(STATIONS.map((s) => s.state));
    const totalJunc = STATIONS.filter((s) => !!s.is_junction).length;
    const totalKm = STATE_COMP.reduce((a, s) => a + (Number(s.route_km) || 0), 0);
    const avgElec = STATE_COMP.length
      ? (STATE_COMP.reduce((a, s) => a + (Number(s.electrification_pct) || 0), 0) / STATE_COMP.length).toFixed(1)
      : "0.0";

    $("kpiStations").textContent = STATIONS.length.toLocaleString("en-IN");
    $("kpiStatesSub").textContent = `Across ${uniqueStates.size} States / UTs`;
    $("kpiEdges").textContent = ROUTES.length.toLocaleString("en-IN");
    $("kpiJunctions").textContent = totalJunc.toLocaleString("en-IN");
    $("kpiRouteKm").textContent = totalKm.toLocaleString("en-IN", { maximumFractionDigits: 0 });
    $("kpiElec").textContent = `${avgElec}%`;

    const zBody = $("zonesTableBody");
    zBody.innerHTML = ZONES.map(
      (z) =>
        `<tr>
          <td><strong>${esc(z.zone_code)}</strong></td>
          <td>${esc(z.zone_name)}</td>
          <td>${esc(z.headquarters)}</td>
          <td class="num">${esc(z.established_year)}</td>
          <td>${esc(z.focus_regions_served)}</td>
          <td>${esc(z.electrification_note)}</td>
        </tr>`
    ).join("");
  }

  let overviewMap = null;
  function renderOverviewMap() {
    if (typeof L === "undefined" || !$("overviewMap")) return;
    if (!overviewMap) {
      overviewMap = L.map("overviewMap", { preferCanvas: true }).setView([20.5, 78.9], 4);
      L.tileLayer(
        "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        { attribution: "Tiles &copy; Esri", maxZoom: 16 }
      ).addTo(overviewMap);

      ROUTES.forEach((r) => {
        const a = STATION_BY_CODE.get(r.from_station_code);
        const b = STATION_BY_CODE.get(r.to_station_code);
        if (a && b) {
          L.polyline(
            [
              [a.latitude, a.longitude],
              [b.latitude, b.longitude],
            ],
            { color: "#102a43", weight: 1.5, opacity: 0.45 }
          ).addTo(overviewMap);
        }
      });

      STATIONS.forEach((st) => {
        if (st.is_junction) {
          L.circleMarker([st.latitude, st.longitude], {
            radius: 3.5,
            color: "#7f1d1d",
            fillColor: "#b83227",
            fillOpacity: 0.85,
            weight: 1,
          })
            .bindTooltip(`${st.station_name} (${st.station_code})`)
            .addTo(overviewMap);
        }
      });
    }
    setTimeout(() => overviewMap.invalidateSize(), 100);
  }

  function renderOverviewChart() {
    renderChart("overviewStateChart", {
      type: "bar",
      data: {
        labels: STATE_COMP.map((s) => s.state),
        datasets: [
          {
            label: "Route KM (PIB 2016)",
            data: STATE_COMP.map((s) => s.route_km),
            backgroundColor: ["#102a43", "#1f6f50", "#b83227", "#b45309"],
            borderRadius: 4,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true } },
      },
    });
  }

  // =========================================================
  // TAB 2: INTERACTIVE NETWORK MAP
  // =========================================================
  let mainMap = null;
  let tracksLayer = null;
  let stationsLayer = null;

  function populateMapFilters() {
    const states = Array.from(new Set(STATIONS.map((s) => s.state))).sort();
    const stateSel = $("mapStateSelect");
    stateSel.innerHTML = `<option value="All">All States &amp; UTs (${STATIONS.length})</option>` +
      states.map((st) => `<option value="${esc(st)}">${esc(st)}</option>`).join("");
    updateMapDistricts();
  }

  function updateMapDistricts() {
    const selState = $("mapStateSelect").value;
    const dists = Array.from(
      new Set(
        STATIONS.filter((s) => selState === "All" || s.state === selState).map((s) => s.district)
      )
    ).sort();
    $("mapDistrictSelect").innerHTML =
      `<option value="All">All Districts</option>` +
      dists.map((d) => `<option value="${esc(d)}">${esc(d)}</option>`).join("");
  }

  function showSelectedStation(st) {
    const box = $("selectedStationBox");
    const neighbours = (ADJ.get(st.station_code) || [])
      .map((e) => {
        const nb = STATION_BY_CODE.get(e.node);
        return nb ? `${nb.station_name} (${e.node}, ${e.w} km)` : e.node;
      })
      .slice(0, 6);

    box.innerHTML = `
      <div style="font-weight:700;color:#102a43;font-size:0.95rem;margin-bottom:4px;">${esc(st.station_name)} (${esc(st.station_code)})</div>
      <div><strong>Type:</strong> ${st.is_junction ? "Major Junction" : "City / Town Station"}</div>
      <div><strong>State / UT:</strong> ${esc(st.state)}</div>
      <div><strong>District:</strong> ${esc(st.district)}</div>
      <div><strong>Zone:</strong> ${esc(st.zone)}</div>
      <div><strong>Electrified:</strong> ${esc(st.electrified)} | <strong>Elev:</strong> ${esc(st.elevation_m)} m</div>
      <div><strong>Coords:</strong> ${esc(st.latitude)}, ${esc(st.longitude)}</div>
      ${neighbours.length ? `<div style="margin-top:6px;"><strong>Direct Rail Links:</strong><br>${neighbours.map(esc).join("<br>")}</div>` : ""}
    `;
  }

  function focusStationOnMap(st) {
    showSelectedStation(st);
    if (mainMap) {
      mainMap.setView([st.latitude, st.longitude], 10, { animate: true });
    }
  }

  function renderMainMap() {
    if (typeof L === "undefined" || !$("mainRailwayMap")) return;
    if (!mainMap) {
      mainMap = L.map("mainRailwayMap", { preferCanvas: true }).setView([20.5, 78.9], 5);
      L.tileLayer(
        "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}",
        { attribution: "Tiles &copy; Esri", maxZoom: 16 }
      ).addTo(mainMap);
      tracksLayer = L.layerGroup().addTo(mainMap);
      stationsLayer = L.layerGroup().addTo(mainMap);
    }

    tracksLayer.clearLayers();
    stationsLayer.clearLayers();

    const stateVal = $("mapStateSelect").value;
    const distVal = $("mapDistrictSelect").value;
    const q = $("mapSearchInput").value.trim().toUpperCase();
    const showTracks = $("mapShowTracks").checked;
    const juncOnly = $("mapJunctionsOnly").checked;

    const filtered = STATIONS.filter((s) => {
      if (stateVal !== "All" && s.state !== stateVal) return false;
      if (distVal !== "All" && s.district !== distVal) return false;
      if (juncOnly && !s.is_junction) return false;
      if (
        q &&
        !s.station_code.toUpperCase().includes(q) &&
        !s.station_name.toUpperCase().includes(q) &&
        !s.district.toUpperCase().includes(q)
      ) {
        return false;
      }
      return true;
    });

    const visibleCodes = new Set(filtered.map((s) => s.station_code));

    if (showTracks) {
      ROUTES.forEach((r) => {
        if (
          stateVal === "All" ||
          visibleCodes.has(r.from_station_code) ||
          visibleCodes.has(r.to_station_code)
        ) {
          const a = STATION_BY_CODE.get(r.from_station_code);
          const b = STATION_BY_CODE.get(r.to_station_code);
          if (a && b) {
            const isElec = String(r.electrified || "Yes").toLowerCase() === "yes";
            L.polyline(
              [
                [a.latitude, a.longitude],
                [b.latitude, b.longitude],
              ],
              {
                color: isElec ? "#102a43" : "#b45309",
                weight: 2,
                opacity: 0.65,
              }
            )
              .bindTooltip(`${r.from_station_code} - ${r.to_station_code} (${r.distance_km} km)`)
              .addTo(tracksLayer);
          }
        }
      });
    }

    filtered.forEach((st) => {
      const isJ = !!st.is_junction;
      const marker = L.circleMarker([st.latitude, st.longitude], {
        radius: isJ ? 6 : 4,
        color: isJ ? "#7f1d1d" : "#102a43",
        weight: isJ ? 1.5 : 1,
        fillColor: isJ ? "#b83227" : "#0284c7",
        fillOpacity: 0.9,
      });
      marker.bindTooltip(`${st.station_name} (${st.station_code})`);
      marker.on("click", () => showSelectedStation(st));
      marker.addTo(stationsLayer);
    });

    if (filtered.length > 0 && (stateVal !== "All" || distVal !== "All" || q)) {
      const bounds = L.latLngBounds(filtered.map((s) => [s.latitude, s.longitude]));
      mainMap.fitBounds(bounds, { padding: [30, 30], maxZoom: 11 });
    } else if (stateVal === "All" && distVal === "All" && !q) {
      mainMap.setView([20.5, 78.9], 5);
    }
  }

  $("mapStateSelect").addEventListener("change", () => {
    updateMapDistricts();
    renderMainMap();
  });
  $("mapDistrictSelect").addEventListener("change", renderMainMap);
  $("mapSearchInput").addEventListener("input", debounce(renderMainMap, 150));
  $("mapShowTracks").addEventListener("change", renderMainMap);
  $("mapJunctionsOnly").addEventListener("change", renderMainMap);
  $("resetMapBtn").addEventListener("click", () => {
    $("mapStateSelect").value = "All";
    updateMapDistricts();
    $("mapSearchInput").value = "";
    $("mapShowTracks").checked = true;
    $("mapJunctionsOnly").checked = false;
    renderMainMap();
  });

  // =========================================================
  // TAB 3: CITIES & TOWNS DIRECTORY (PAGINATED)
  // =========================================================
  let dirPage = 1;
  const DIR_PAGE_SIZE = 25;

  function populateDirectoryFilters() {
    const states = Array.from(new Set(STATIONS.map((s) => s.state))).sort();
    const zones = Array.from(new Set(STATIONS.map((s) => s.zone))).sort();
    $("dirStateSelect").innerHTML =
      `<option value="All">All States &amp; UTs</option>` +
      states.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join("");
    $("dirZoneSelect").innerHTML =
      `<option value="All">All Zones</option>` +
      zones.map((z) => `<option value="${esc(z)}">${esc(z)}</option>`).join("");
    $("dirSummaryText").textContent = `Browse all ${STATIONS.length} mapped cities, towns, and railway junctions across ${states.length} States/UTs`;
  }

  function renderDirectoryTable() {
    const q = $("dirSearchInput").value.trim().toUpperCase();
    const stVal = $("dirStateSelect").value;
    const znVal = $("dirZoneSelect").value;
    const juncOnly = $("dirJunctionsOnly").checked;

    const filtered = STATIONS.filter((s) => {
      if (stVal !== "All" && s.state !== stVal) return false;
      if (znVal !== "All" && s.zone !== znVal) return false;
      if (juncOnly && !s.is_junction) return false;
      if (
        q &&
        !s.station_code.toUpperCase().includes(q) &&
        !s.station_name.toUpperCase().includes(q) &&
        !s.district.toUpperCase().includes(q)
      ) {
        return false;
      }
      return true;
    });

    const totalPages = Math.max(1, Math.ceil(filtered.length / DIR_PAGE_SIZE));
    if (dirPage > totalPages) dirPage = totalPages;
    const start = (dirPage - 1) * DIR_PAGE_SIZE;
    const slice = filtered.slice(start, start + DIR_PAGE_SIZE);

    const tbody = $("dirTableBody");
    tbody.innerHTML = "";
    slice.forEach((s) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><strong>${esc(s.station_code)}</strong></td>
        <td>${esc(s.station_name)}</td>
        <td>${esc(s.state)}</td>
        <td>${esc(s.district)}</td>
        <td>${esc(s.zone)}</td>
        <td><span class="tag ${s.is_junction ? "tag-jnc" : "tag-stn"}">${s.is_junction ? "Junction" : "Station"}</span></td>
        <td>${esc(s.electrified)}</td>
        <td class="num">${esc(s.elevation_m)} m</td>
        <td></td>
      `;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn";
      btn.style.padding = "3px 9px";
      btn.style.fontSize = "0.75rem";
      btn.textContent = "View on Map";
      btn.addEventListener("click", () => {
        switchTab("map");
        focusStationOnMap(s);
      });
      tr.lastElementChild.appendChild(btn);
      tbody.appendChild(tr);
    });

    $("dirPageInfo").textContent = filtered.length
      ? `Showing ${start + 1}–${Math.min(start + DIR_PAGE_SIZE, filtered.length)} of ${filtered.length} stations (Page ${dirPage} of ${totalPages})`
      : "No stations match the current filters";
    $("dirPrevBtn").disabled = dirPage <= 1;
    $("dirNextBtn").disabled = dirPage >= totalPages;
  }

  $("dirSearchInput").addEventListener("input", debounce(() => { dirPage = 1; renderDirectoryTable(); }, 150));
  $("dirStateSelect").addEventListener("change", () => { dirPage = 1; renderDirectoryTable(); });
  $("dirZoneSelect").addEventListener("change", () => { dirPage = 1; renderDirectoryTable(); });
  $("dirJunctionsOnly").addEventListener("change", () => { dirPage = 1; renderDirectoryTable(); });
  $("dirPrevBtn").addEventListener("click", () => { if (dirPage > 1) { dirPage--; renderDirectoryTable(); } });
  $("dirNextBtn").addEventListener("click", () => { dirPage++; renderDirectoryTable(); });

  // =========================================================
  // TAB 4: ROUTE FINDER (DIJKSTRA + GRAPH METRICS)
  // =========================================================
  function localShortestPath(start, end) {
    if (!ADJ.has(start) || !ADJ.has(end)) return { exists: false, path: [], totalKm: 0 };
    if (start === end) return { exists: true, path: [start], totalKm: 0 };

    const dist = new Map();
    const prev = new Map();
    const visited = new Set();
    STATIONS.forEach((s) => dist.set(s.station_code, Infinity));
    dist.set(start, 0);

    while (true) {
      let u = null;
      let best = Infinity;
      for (const [k, d] of dist.entries()) {
        if (!visited.has(k) && d < best) {
          best = d;
          u = k;
        }
      }
      if (u === null || u === end) break;
      visited.add(u);
      for (const edge of ADJ.get(u) || []) {
        const alt = best + edge.w;
        if (alt < dist.get(edge.node)) {
          dist.set(edge.node, alt);
          prev.set(edge.node, u);
        }
      }
    }

    const total = dist.get(end);
    if (!isFinite(total)) return { exists: false, path: [], totalKm: 0 };
    const path = [];
    let curr = end;
    while (curr) {
      path.unshift(curr);
      curr = prev.get(curr);
    }
    return { exists: true, path, totalKm: Math.round(total * 10) / 10 };
  }

  function populateRouteSelects() {
    const sorted = STATIONS.slice().sort((a, b) => a.station_name.localeCompare(b.station_name));
    const opts = sorted
      .map((s) => `<option value="${esc(s.station_code)}">${esc(s.station_name)} (${esc(s.station_code)}) — ${esc(s.state)}</option>`)
      .join("");
    $("routeOriginSelect").innerHTML = opts;
    $("routeDestSelect").innerHTML = opts;
    $("routeOriginSelect").value = "SBC";
    $("routeDestSelect").value = "NDLS";

    $("graphNodes").textContent = GRAPH_SUMMARY.nodes || STATIONS.length;
    $("graphEdges").textContent = GRAPH_SUMMARY.edges || ROUTES.length;
    $("graphComponents").textContent = GRAPH_SUMMARY.connected_components || 1;
    $("graphAvgDeg").textContent = GRAPH_SUMMARY.avg_degree || "—";
  }

  function computeAndRenderRoute() {
    const origin = $("routeOriginSelect").value;
    const dest = $("routeDestSelect").value;
    const res = localShortestPath(origin, dest);

    const summaryEl = $("routeResultSummary");
    const chipsEl = $("routePathChips");
    const legsBody = $("routeLegsBody");

    chipsEl.innerHTML = "";
    legsBody.innerHTML = "";

    if (!res.exists) {
      summaryEl.innerHTML = `<span style="color:var(--red);font-weight:600;">No physical rail path found between ${esc(origin)} and ${esc(dest)}.</span>`;
      return;
    }

    const oName = (STATION_BY_CODE.get(origin) || {}).station_name || origin;
    const dName = (STATION_BY_CODE.get(dest) || {}).station_name || dest;
    summaryEl.innerHTML = `
      <strong>${esc(oName)} (${esc(origin)}) &rarr; ${esc(dName)} (${esc(dest)})</strong><br>
      Total Infrastructure Distance: <strong class="num" style="color:var(--red);">${esc(res.totalKm)} km</strong> across <strong>${Math.max(0, res.path.length - 1)}</strong> track segments (${res.path.length} stations).
    `;

    res.path.forEach((code, idx) => {
      const chip = document.createElement("span");
      chip.className = "path-chip";
      const st = STATION_BY_CODE.get(code);
      chip.textContent = st ? `${st.station_name} (${code})` : code;
      chipsEl.appendChild(chip);
      if (idx < res.path.length - 1) {
        const arr = document.createElement("span");
        arr.className = "path-arrow";
        arr.textContent = "→";
        chipsEl.appendChild(arr);
      }
    });

    for (let i = 0; i < res.path.length - 1; i++) {
      const u = res.path[i];
      const v = res.path[i + 1];
      const edge = (ADJ.get(u) || []).find((e) => e.node === v);
      const uName = (STATION_BY_CODE.get(u) || {}).station_name || u;
      const vName = (STATION_BY_CODE.get(v) || {}).station_name || v;
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td class="num">${i + 1}</td>
        <td>${esc(uName)} (${esc(u)})</td>
        <td>${esc(vName)} (${esc(v)})</td>
        <td>${esc(edge ? edge.corridor : "Rail Link")}</td>
        <td class="num">${edge ? esc(edge.w) : "—"} km</td>
      `;
      legsBody.appendChild(tr);
    }
  }

  function renderCentralityChart() {
    const top12 = CENTRALITY.slice(0, 12);
    renderChart("centralityChart", {
      type: "bar",
      data: {
        labels: top12.map((c) => `${c.station_code}`),
        datasets: [
          {
            label: "Betweenness Centrality",
            data: top12.map((c) => c.betweenness_centrality),
            backgroundColor: "#b83227",
            borderRadius: 3,
          },
          {
            label: "Degree Centrality",
            data: top12.map((c) => c.degree_centrality),
            backgroundColor: "#102a43",
            borderRadius: 3,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true } },
      },
    });
  }

  $("routeOriginSelect").addEventListener("change", computeAndRenderRoute);
  $("routeDestSelect").addEventListener("change", computeAndRenderRoute);
  $("swapRouteBtn").addEventListener("click", () => {
    const a = $("routeOriginSelect").value;
    $("routeOriginSelect").value = $("routeDestSelect").value;
    $("routeDestSelect").value = a;
    computeAndRenderRoute();
  });

  // =========================================================
  // TAB 5: STATES & DISTRICTS
  // =========================================================
  function initStateTable() {
    $("stateTableBody").innerHTML = STATE_COMP.map(
      (s) => `
      <tr>
        <td><strong>${esc(s.state)}</strong></td>
        <td class="num">${Number(s.route_km).toLocaleString("en-IN", { minimumFractionDigits: 2 })}</td>
        <td class="num">${Number(s.area_sqkm).toLocaleString("en-IN")}</td>
        <td class="num">${esc(s.route_density_per_1000_sqkm)}</td>
        <td class="num">${esc(s.electrification_pct)}%</td>
        <td class="num">${esc(s.mapped_stations)}</td>
        <td class="num">${esc(s.mapped_junctions)}</td>
      </tr>`
    ).join("");
  }

  function renderStateCharts() {
    const metric = $("stateMetricSelect").value;
    renderChart("stateMetricChart", {
      type: "bar",
      data: {
        labels: STATE_COMP.map((s) => s.state),
        datasets: [
          {
            label: $("stateMetricSelect").selectedOptions[0].textContent,
            data: STATE_COMP.map((s) => Number(s[metric] || 0)),
            backgroundColor: ["#102a43", "#1f6f50", "#b83227", "#b45309"],
            borderRadius: 4,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true } },
      },
    });

    renderChart("stateGroupedChart", {
      type: "bar",
      data: {
        labels: STATE_COMP.map((s) => s.state),
        datasets: [
          {
            label: "Mapped Cities & Stations",
            data: STATE_COMP.map((s) => s.mapped_stations),
            backgroundColor: "#102a43",
            borderRadius: 3,
          },
          {
            label: "Major Junctions",
            data: STATE_COMP.map((s) => s.mapped_junctions),
            backgroundColor: "#b83227",
            borderRadius: 3,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true } },
      },
    });
  }

  function renderDistrictChart() {
    const st = $("districtStateSelect").value;
    const exNct = $("districtExcludeNct").checked;
    const list = DISTRICTS.filter((d) => {
      if (exNct && d.state === "Delhi (NCT)") return false;
      if (st !== "All" && d.state !== st) return false;
      return true;
    })
      .slice()
      .sort((a, b) => b.stations_per_1000_sqkm - a.stations_per_1000_sqkm)
      .slice(0, 20)
      .reverse();

    renderChart("districtDensityChart", {
      type: "bar",
      data: {
        labels: list.map((d) => `${d.district} (${d.state.slice(0, 2).toUpperCase()})`),
        datasets: [
          {
            label: "Stations / 1,000 sq km",
            data: list.map((d) => d.stations_per_1000_sqkm),
            backgroundColor: "#0284c7",
            borderRadius: 3,
          },
        ],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { x: { beginAtZero: true } },
      },
    });
  }

  $("stateMetricSelect").addEventListener("change", renderStateCharts);
  $("districtStateSelect").addEventListener("change", renderDistrictChart);
  $("districtExcludeNct").addEventListener("change", renderDistrictChart);

  // =========================================================
  // TAB 6: FARE ESTIMATOR & CSV UPLOAD
  // =========================================================
  const RESERVATION_FEE = { SL: 20, "3E": 40, "3A": 40, "2A": 50, "1A": 60, CC: 40, EC: 60, "2S": 15 };
  const SUPERFAST_FEE = { SL: 30, "3E": 45, "3A": 45, "2A": 45, "1A": 75, CC: 45, EC: 75, "2S": 15 };
  const DEMO_RATE_KM = { "2S": 0.35, SL: 0.52, "3E": 1.25, "3A": 1.38, "2A": 1.98, "1A": 3.35, CC: 1.45, EC: 2.95 };
  const AC_CLASSES = new Set(["3E", "3A", "2A", "1A", "CC", "EC"]);

  function populateSimCities() {
    const sorted = STATIONS.slice().sort((a, b) => a.station_name.localeCompare(b.station_name));
    const opts = `<option value="">Manual Distance</option>` +
      sorted.map((s) => `<option value="${esc(s.station_code)}">${esc(s.station_name)} (${esc(s.station_code)})</option>`).join("");
    $("simOriginSelect").innerHTML = opts;
    $("simDestSelect").innerHTML = opts;
  }

  function updateSimDistanceFromCities() {
    const o = $("simOriginSelect").value;
    const d = $("simDestSelect").value;
    if (o && d && o !== d) {
      const res = localShortestPath(o, d);
      if (res.exists && res.totalKm > 0) {
        $("simDistInput").value = Math.round(res.totalKm);
      }
    }
    calculateFare();
  }

  function calculateFare() {
    const d = Math.max(1, Math.min(Number($("simDistInput").value) || 356, 10000));
    const cls = $("simClassSelect").value;
    const surge = Math.max(0, Math.min(Number($("simSurgeInput").value) || 0, 100));
    const conc = Math.max(0, Math.min(Number($("simConcInput").value) || 0, 100));
    const isSf = $("simSuperfastCheck").checked;

    const rawBase = Math.max(d * (DEMO_RATE_KM[cls] || 1.0), 30);
    const discBase = rawBase * (1 - conc / 100);
    const dynCharge = discBase * (surge / 100);
    const resFee = RESERVATION_FEE[cls] || 20;
    const sfFee = isSf ? SUPERFAST_FEE[cls] || 30 : 0;
    const subtotal = discBase + dynCharge + resFee + sfFee;
    const gst = AC_CLASSES.has(cls) ? subtotal * 0.05 : 0;
    const total = 5 * Math.round((subtotal + gst) / 5);

    $("simBase").textContent = `₹${discBase.toFixed(0)}`;
    $("simDynamic").textContent = `₹${dynCharge.toFixed(0)}`;
    $("simRes").textContent = `₹${resFee}`;
    $("simSf").textContent = `₹${sfFee}`;
    $("simGst").textContent = `₹${gst.toFixed(2)}`;
    $("simTotal").textContent = `₹${total.toLocaleString("en-IN")}`;
    $("simPerKm").textContent = `₹${(total / d).toFixed(2)} / km (${d} km)`;
  }

  function renderFareCharts() {
    const clsFilter = $("fareClassFilter").value;
    const rows = FARES.filter((f) => clsFilter === "ALL" || f.travel_class === clsFilter);

    const byClass = {};
    rows.forEach((r) => {
      if (!byClass[r.travel_class]) byClass[r.travel_class] = [];
      byClass[r.travel_class].push(r);
    });

    const palette = { SL: "#102a43", "3A": "#0284c7", "2A": "#1f6f50", "1A": "#b83227", CC: "#b45309" };
    const scatterDatasets = Object.keys(byClass).map((cls) => ({
      label: cls,
      data: byClass[cls].map((r) => ({ x: Number(r.distance_km), y: Number(r.total_fare_inr) })),
      backgroundColor: palette[cls] || "#475569",
      pointRadius: 5,
    }));

    renderChart("fareScatterChart", {
      type: "scatter",
      data: { datasets: scatterDatasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          x: { title: { display: true, text: "Distance (km)" } },
          y: { title: { display: true, text: "Total Fare (INR)" }, beginAtZero: true },
        },
      },
    });

    const labels = Object.keys(byClass);
    const avgs = labels.map((cls) => {
      const arr = byClass[cls];
      return Number(
        (arr.reduce((a, b) => a + Number(b.fare_per_km_inr || 0), 0) / arr.length).toFixed(2)
      );
    });

    renderChart("fareBarChart", {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            label: "Avg INR / km",
            data: avgs,
            backgroundColor: labels.map((c) => palette[c] || "#102a43"),
            borderRadius: 4,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: { y: { beginAtZero: true } },
      },
    });
  }

  $("simOriginSelect").addEventListener("change", updateSimDistanceFromCities);
  $("simDestSelect").addEventListener("change", updateSimDistanceFromCities);
  ["simDistInput", "simClassSelect", "simSurgeInput", "simConcInput", "simSuperfastCheck"].forEach((id) => {
    $(id).addEventListener("input", calculateFare);
    $(id).addEventListener("change", calculateFare);
  });
  $("fareClassFilter").addEventListener("change", renderFareCharts);

  // Hardened CSV upload (max 2MB, formula-injection stripping, strict numeric check)
  $("fareCsvInput").addEventListener("change", (ev) => {
    const file = ev.target.files && ev.target.files[0];
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) {
      showToast("CSV file exceeds 2 MB limit.");
      return;
    }
    const reader = new FileReader();
    reader.onload = (e) => {
      const text = String(e.target.result || "");
      const lines = text.trim().split(/\r?\n/);
      if (lines.length < 2) {
        showToast("Uploaded CSV has no data rows.");
        return;
      }
      const headers = lines[0].split(",").map((h) => h.trim().toLowerCase().replace(/\s+/g, "_"));
      const required = ["origin_code", "destination_code", "distance_km", "travel_class", "total_fare_inr"];
      const missing = required.filter((r) => !headers.includes(r));
      if (missing.length) {
        showToast("Missing required columns: " + missing.join(", "));
        return;
      }
      const parsed = [];
      for (let i = 1; i < lines.length && parsed.length < 5000; i++) {
        const cols = lines[i].split(",");
        if (cols.length < headers.length) continue;
        const row = {};
        headers.forEach((h, idx) => {
          let val = (cols[idx] || "").trim();
          if (/^[=+\-@]/.test(val)) val = val.slice(1);
          row[h] = val;
        });
        row.distance_km = Number(row.distance_km);
        row.total_fare_inr = Number(row.total_fare_inr);
        if (Number.isFinite(row.distance_km) && row.distance_km > 0 && Number.isFinite(row.total_fare_inr) && row.total_fare_inr > 0) {
          row.fare_per_km_inr = Math.round((row.total_fare_inr / row.distance_km) * 100) / 100;
          parsed.push(row);
        }
      }
      FARES = parsed;
      $("fareSourceSubtitle").textContent = `Loaded ${parsed.length} verified rows from ${file.name}`;
      showToast(`Loaded ${parsed.length} fare rows from ${file.name}`);
      renderFareCharts();
    };
    reader.readAsText(file);
  });

  // =========================================================
  // TAB 7: INFRASTRUCTURE & CORRIDORS
  // =========================================================
  function initCorridorsTable() {
    $("corridorsTableBody").innerHTML = CORRIDORS.map(
      (c) => `
      <tr>
        <td><strong>${esc(c.origin_name)} (${esc(c.origin_code)}) &rarr; ${esc(c.destination_name)} (${esc(c.destination_code)})</strong></td>
        <td class="num">${esc(c.railway_distance_km)} km</td>
        <td>${esc(c.representative_train_no)} — ${esc(c.representative_train_name)}</td>
        <td>${esc(c.avg_travel_time)}</td>
        <td>${esc(c.intermediate_major_stops)}</td>
        <td>${esc(c.classes_available)}</td>
      </tr>`
    ).join("");
  }

  function renderInfraCharts() {
    const yrs = HISTORICAL.map((h) => h.year);
    renderChart("infraTrendChart", {
      type: "line",
      data: {
        labels: yrs,
        datasets: [
          {
            label: "Total Route KM",
            data: HISTORICAL.map((h) => h.total_route_km),
            borderColor: "#102a43",
            backgroundColor: "rgba(16,42,67,0.08)",
            tension: 0.2,
          },
          {
            label: "Electrified Route KM",
            data: HISTORICAL.map((h) => h.electrified_route_km),
            borderColor: "#1f6f50",
            backgroundColor: "rgba(31,111,80,0.12)",
            fill: true,
            tension: 0.2,
          },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false },
    });

    renderChart("infraTrackChart", {
      type: "bar",
      data: {
        labels: yrs,
        datasets: [
          {
            label: "Running Track KM",
            data: HISTORICAL.map((h) => h.running_track_km),
            backgroundColor: "#0284c7",
            borderRadius: 3,
          },
          {
            label: "Total Track KM",
            data: HISTORICAL.map((h) => h.total_track_km),
            backgroundColor: "#b45309",
            borderRadius: 3,
          },
        ],
      },
      options: { responsive: true, maintainAspectRatio: false },
    });
  }

  // =========================================================
  // BOOTSTRAP
  // =========================================================
  initOverview();
  populateMapFilters();
  populateDirectoryFilters();
  populateRouteSelects();
  initStateTable();
  populateSimCities();
  initCorridorsTable();
  switchTab("overview");
})();
