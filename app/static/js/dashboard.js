/**
 * Main controller for the Rappi Availability Dashboard.
 */
(() => {
  const state = {
    dailyPayload: { daily: [], weekdays: [] },
    dailyMode: "date",
    table: null,
  };

  const els = {
    startDate: document.getElementById("startDate"),
    endDate: document.getElementById("endDate"),
    metricSelect: document.getElementById("metricSelect"),
    granularitySelect: document.getElementById("granularitySelect"),
    filterForm: document.getElementById("filterForm"),
    resetBtn: document.getElementById("resetFiltersBtn"),
    connectionBadge: document.getElementById("connectionBadge"),
    connectionText: document.getElementById("connectionText"),
    lastUpdateText: document.getElementById("lastUpdateText"),
    kpiLatest: document.getElementById("kpiLatest"),
    kpiLatestTime: document.getElementById("kpiLatestTime"),
    kpiAvg: document.getElementById("kpiAvg"),
    kpiMedian: document.getElementById("kpiMedian"),
    kpiMax: document.getElementById("kpiMax"),
    kpiMin: document.getElementById("kpiMin"),
    kpiAbsChange: document.getElementById("kpiAbsChange"),
    kpiPctChange: document.getElementById("kpiPctChange"),
    kpiCount: document.getElementById("kpiCount"),
    kpiAnomaliesBadge: document.getElementById("kpiAnomaliesBadge"),
    anomalySummaryPill: document.getElementById("anomalySummaryPill"),
    dailyModeDateBtn: document.getElementById("dailyModeDateBtn"),
    dailyModeWeekdayBtn: document.getElementById("dailyModeWeekdayBtn"),
    tableSearchInput: document.getElementById("tableSearchInput"),
    exportCsvBtn: document.getElementById("exportCsvBtn"),
  };

  function getFilterParams() {
    const params = new URLSearchParams();
    if (els.metricSelect.value) params.set("metric", els.metricSelect.value);
    if (els.startDate.value) params.set("start_date", els.startDate.value);
    if (els.endDate.value) params.set("end_date", els.endDate.value);
    if (els.granularitySelect.value) params.set("granularity", els.granularitySelect.value);
    return params;
  }

  async function fetchJson(url) {
    const res = await fetch(url);
    if (!res.ok) {
      const errBody = await res.json().catch(() => ({}));
      throw new Error(errBody.message || `HTTP ${res.status}`);
    }
    return res.json();
  }

  function updateKpis(summary, anomaliesData) {
    const fmt = RappiCharts.fmtNumber;
    els.kpiLatest.textContent = fmt(summary.latest_value);
    els.kpiLatestTime.textContent = summary.latest_at
      ? RappiCharts.fmtTimestampShort(summary.latest_at)
      : "--";
    els.kpiAvg.textContent = fmt(summary.avg);
    els.kpiMedian.textContent = `Mediana: ${fmt(summary.median)}`;
    els.kpiMax.textContent = fmt(summary.max);
    els.kpiMin.textContent = fmt(summary.min);

    if (summary.absolute_change !== null && summary.absolute_change !== undefined) {
      const sign = summary.absolute_change > 0 ? "+" : "";
      els.kpiAbsChange.textContent = `${sign}${fmt(summary.absolute_change)}`;
      els.kpiAbsChange.style.color =
        summary.absolute_change >= 0 ? "#12B76A" : "#F04438";
    } else {
      els.kpiAbsChange.textContent = "--";
    }

    if (summary.pct_change !== null && summary.pct_change !== undefined) {
      const sign = summary.pct_change > 0 ? "+" : "";
      els.kpiPctChange.textContent = `${sign}${summary.pct_change}%`;
      els.kpiPctChange.style.color = summary.pct_change >= 0 ? "#12B76A" : "#F04438";
    } else {
      els.kpiPctChange.textContent = "N/D (base 0)";
      els.kpiPctChange.style.color = "#6C727F";
    }

    els.kpiCount.textContent = fmt(summary.count);
    const anomalyCount = anomaliesData ? anomaliesData.anomaly_count : 0;
    els.kpiAnomaliesBadge.textContent = `Anomalías: ${anomalyCount} (${
      anomaliesData ? anomaliesData.anomaly_rate_pct : 0
    }%)`;
  }

  function renderAnomaliesPanel(data) {
    if (els.anomalySummaryPill) {
      els.anomalySummaryPill.textContent = `${data.anomaly_count} anomalías (${data.anomaly_rate_pct}%)`;
    }
  }

  function initOrReloadTable() {
    const buildAjaxUrl = (url, config, params) => {
      const qs = getFilterParams();
      if (params.page) qs.set("page", params.page);
      if (params.size) qs.set("page_size", params.size);
      if (els.tableSearchInput.value.trim()) {
        qs.set("search", els.tableSearchInput.value.trim());
      }
      if (params.sort && params.sort.length > 0) {
        qs.set("sort_by", params.sort[0].field);
        qs.set("sort_dir", params.sort[0].dir);
      }
      return `${url}?${qs.toString()}`;
    };

    if (state.table) {
      state.table.setData("/api/records");
      return;
    }

    state.table = new Tabulator("#recordsTable", {
      layout: "fitColumns",
      pagination: true,
      paginationMode: "remote",
      paginationSize: 15,
      paginationSizeSelector: [15, 25, 50, 100],
      sortMode: "remote",
      ajaxURL: "/api/records",
      ajaxURLGenerator: buildAjaxUrl,
      ajaxResponse: (url, params, response) => ({
        last_page: response.total_pages,
        data: response.items,
      }),
      placeholder: "Sin observaciones para los filtros seleccionados",
      columns: [
        {
          title: "Fecha y hora (Bogotá)",
          field: "observed_at",
          minWidth: 170,
          formatter: (cell) => RappiCharts.fmtTimestampShort(cell.getValue()),
        },
        { title: "Métrica", field: "metric_name", minWidth: 180 },
        {
          title: "Valor",
          field: "value",
          hozAlign: "right",
          width: 130,
          formatter: (cell) => RappiCharts.fmtNumber(cell.getValue()),
        },
        { title: "Archivo de origen", field: "source_file", minWidth: 170 },
      ],
    });
  }

  async function loadDashboardData() {
    const qs = getFilterParams().toString();
    try {
      const [summary, timeseries, hourly, daily, distribution, anomalies] = await Promise.all([
        fetchJson(`/api/summary?${qs}`),
        fetchJson(`/api/timeseries?${qs}`),
        fetchJson(`/api/hourly-patterns?${qs}`),
        fetchJson(`/api/daily-patterns?${qs}`),
        fetchJson(`/api/distribution?${qs}`),
        fetchJson(`/api/anomalies?${qs}`),
      ]);

      updateKpis(summary, anomalies);
      RappiCharts.renderTimeseries(timeseries.points, anomalies.anomalies);
      RappiCharts.renderHourly(hourly.hourly);
      RappiCharts.renderHeatmap(hourly.heatmap);

      state.dailyPayload = daily;
      RappiCharts.renderDaily(
        state.dailyMode === "weekday" ? daily.weekdays : daily.daily,
        state.dailyMode
      );

      RappiCharts.renderDistribution(distribution);
      renderAnomaliesPanel(anomalies);
      initOrReloadTable();
    } catch (err) {
      console.error("Error cargando dashboard:", err);
    }
  }

  async function bootstrap() {
    try {
      const health = await fetchJson("/api/health");
      els.connectionBadge.className = "status-pill status-ok";
      els.connectionText.textContent = `PostgreSQL (${RappiCharts.fmtNumber(health.total_rows)} reg.)`;
      els.lastUpdateText.textContent = health.max_observed_at
        ? RappiCharts.fmtTimestampShort(health.max_observed_at)
        : "Sin datos";

      if (health.metrics && health.metrics.length > 0) {
        els.metricSelect.innerHTML = health.metrics
          .map((m) => `<option value="${m}">${m}</option>`)
          .join("");
      }

      if (health.min_observed_at && !els.startDate.value) {
        els.startDate.value = health.min_observed_at.slice(0, 10);
      }
      if (health.max_observed_at && !els.endDate.value) {
        els.endDate.value = health.max_observed_at.slice(0, 10);
      }
    } catch (err) {
      els.connectionBadge.className = "status-pill status-error";
      els.connectionText.textContent = "Error de conexión";
      console.error("Health check failed:", err);
    }

    await loadDashboardData();
  }

  els.filterForm.addEventListener("submit", (e) => {
    e.preventDefault();
    loadDashboardData();
  });

  els.resetBtn.addEventListener("click", () => {
    els.granularitySelect.value = "15m";
    els.tableSearchInput.value = "";
    bootstrap();
  });

  els.dailyModeDateBtn.addEventListener("click", () => {
    state.dailyMode = "date";
    els.dailyModeDateBtn.classList.add("active");
    els.dailyModeWeekdayBtn.classList.remove("active");
    RappiCharts.renderDaily(state.dailyPayload.daily, "date");
  });

  els.dailyModeWeekdayBtn.addEventListener("click", () => {
    state.dailyMode = "weekday";
    els.dailyModeWeekdayBtn.classList.add("active");
    els.dailyModeDateBtn.classList.remove("active");
    RappiCharts.renderDaily(state.dailyPayload.weekdays, "weekday");
  });

  let searchTimer = null;
  els.tableSearchInput.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      if (state.table) state.table.setData("/api/records");
    }, 350);
  });

  els.exportCsvBtn.addEventListener("click", () => {
    const qs = getFilterParams();
    if (els.tableSearchInput.value.trim()) {
      qs.set("search", els.tableSearchInput.value.trim());
    }
    window.location.href = `/api/records/export?${qs.toString()}`;
  });

  document.addEventListener("DOMContentLoaded", bootstrap);
})();
