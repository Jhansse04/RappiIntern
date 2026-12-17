/**
 * Apache ECharts visualizations for the Rappi Availability Dashboard.
 */
const RappiCharts = (() => {
  const COLORS = {
    orange: "#FF441F",
    orangeSoft: "rgba(255, 68, 31, 0.14)",
    pink: "#FF2D55",
    teal: "#12B76A",
    amber: "#F79009",
    slate: "#344054",
    grid: "#EAECF0",
    danger: "#F04438",
  };

  const instances = {};

  function getOrInit(id) {
    const el = document.getElementById(id);
    if (!el) return null;
    if (!instances[id]) {
      instances[id] = echarts.init(el);
    }
    return instances[id];
  }

  function fmtNumber(val) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "--";
    return Number(val).toLocaleString("es-CO", { maximumFractionDigits: 2 });
  }

  function fmtTimestampShort(iso) {
    if (!iso) return "";
    const d = new Date(iso);
    return d.toLocaleString("es-CO", {
      timeZone: "America/Bogota",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    });
  }

  function renderTimeseries(points, anomalies) {
    const chart = getOrInit("timeseriesChart");
    if (!chart) return;

    const times = points.map((p) => p.timestamp);
    const avgVals = points.map((p) => p.avg_val);
    const minVals = points.map((p) => p.min_val);
    const maxVals = points.map((p) => p.max_val);

    const anomalyMap = new Map((anomalies || []).map((a) => [a.timestamp, a]));
    const anomalySeriesData = points
      .map((p, idx) => {
        const hit = anomalyMap.get(p.timestamp);
        return hit ? [p.timestamp, p.avg_val, hit.z_score, hit.reason] : null;
      })
      .filter(Boolean);

    chart.setOption(
      {
        tooltip: {
          trigger: "axis",
          formatter: (params) => {
            if (!params || !params.length) return "";
            const ts = params[0].axisValue;
            let html = `<div style="font-weight:700;margin-bottom:4px;">${fmtTimestampShort(ts)}</div>`;
            params.forEach((p) => {
              const val = Array.isArray(p.value) ? p.value[1] : p.value;
              html += `<div>${p.marker} ${p.seriesName}: <b>${fmtNumber(val)}</b></div>`;
            });
            return html;
          },
        },
        legend: {
          top: 0,
          data: ["Promedio", "Mínimo", "Máximo", "Anomalías"],
        },
        grid: { left: 60, right: 24, top: 38, bottom: 70 },
        xAxis: {
          type: "category",
          data: times,
          axisLabel: {
            formatter: (v) => fmtTimestampShort(v),
            color: "#6C727F",
          },
          axisLine: { lineStyle: { color: COLORS.grid } },
        },
        yAxis: {
          type: "value",
          scale: true,
          axisLabel: {
            formatter: (v) => fmtNumber(v),
            color: "#6C727F",
          },
          splitLine: { lineStyle: { color: COLORS.grid, type: "dashed" } },
        },
        dataZoom: [
          { type: "inside", start: 0, end: 100 },
          { type: "slider", height: 24, bottom: 12 },
        ],
        series: [
          {
            name: "Promedio",
            type: "line",
            data: avgVals,
            smooth: 0.2,
            showSymbol: false,
            lineStyle: { color: COLORS.orange, width: 2.5 },
            itemStyle: { color: COLORS.orange },
            areaStyle: { color: COLORS.orangeSoft },
          },
          {
            name: "Máximo",
            type: "line",
            data: maxVals,
            showSymbol: false,
            lineStyle: { color: COLORS.pink, width: 1, type: "dashed", opacity: 0.6 },
            itemStyle: { color: COLORS.pink },
          },
          {
            name: "Mínimo",
            type: "line",
            data: minVals,
            showSymbol: false,
            lineStyle: { color: COLORS.slate, width: 1, type: "dashed", opacity: 0.55 },
            itemStyle: { color: COLORS.slate },
          },
          {
            name: "Anomalías",
            type: "scatter",
            data: anomalySeriesData,
            symbolSize: 10,
            itemStyle: {
              color: COLORS.danger,
              borderColor: "#fff",
              borderWidth: 1.5,
            },
            z: 10,
          },
        ],
      },
      true
    );
  }

  function renderHourly(hourlyData) {
    const chart = getOrInit("hourlyChart");
    if (!chart) return;

    const labels = hourlyData.map((h) => h.label);
    const avgs = hourlyData.map((h) => h.avg_val);

    chart.setOption(
      {
        tooltip: {
          trigger: "axis",
          formatter: (params) => {
            const p = params[0];
            if (!p) return "";
            const row = hourlyData[p.dataIndex];
            return `<b>${row.label} (Bogotá)</b><br/>
              Promedio: <b>${fmtNumber(row.avg_val)}</b><br/>
              Mín: ${fmtNumber(row.min_val)} · Máx: ${fmtNumber(row.max_val)}<br/>
              Muestras: ${fmtNumber(row.sample_count)}`;
          },
        },
        grid: { left: 60, right: 16, top: 20, bottom: 32 },
        xAxis: {
          type: "category",
          data: labels,
          axisLabel: { color: "#6C727F", interval: 2 },
        },
        yAxis: {
          type: "value",
          scale: true,
          axisLabel: { formatter: (v) => fmtNumber(v), color: "#6C727F" },
          splitLine: { lineStyle: { color: COLORS.grid, type: "dashed" } },
        },
        series: [
          {
            name: "Promedio horario",
            type: "bar",
            data: avgs,
            itemStyle: {
              color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                { offset: 0, color: COLORS.orange },
                { offset: 1, color: "#FF8A65" },
              ]),
              borderRadius: [6, 6, 0, 0],
            },
          },
        ],
      },
      true
    );
  }

  function renderHeatmap(heatmapData) {
    const chart = getOrInit("heatmapChart");
    if (!chart) return;

    const days = [...new Set(heatmapData.map((d) => d.day))];
    const hours = Array.from({ length: 24 }, (_, i) => `${String(i).padStart(2, "0")}:00`);
    const dayIndex = new Map(days.map((d, i) => [d, i]));

    const points = heatmapData.map((d) => [d.hour, dayIndex.get(d.day), d.avg_val]);
    const vals = heatmapData.map((d) => d.avg_val);
    const minV = vals.length ? Math.min(...vals) : 0;
    const maxV = vals.length ? Math.max(...vals) : 100;

    chart.setOption(
      {
        tooltip: {
          position: "top",
          formatter: (p) => {
            const [hIdx, dIdx, val] = p.value;
            return `<b>${days[dIdx]} ${hours[hIdx]}</b><br/>Promedio: <b>${fmtNumber(val)}</b>`;
          },
        },
        grid: { left: 90, right: 20, top: 14, bottom: 52 },
        xAxis: {
          type: "category",
          data: hours,
          splitArea: { show: true },
          axisLabel: { color: "#6C727F", interval: 2 },
        },
        yAxis: {
          type: "category",
          data: days,
          splitArea: { show: true },
          axisLabel: { color: "#6C727F" },
        },
        visualMap: {
          min: minV,
          max: maxV === minV ? minV + 1 : maxV,
          calculable: true,
          orient: "horizontal",
          left: "center",
          bottom: 0,
          inRange: {
            color: ["#FFF2EE", "#FFC2B3", "#FF785A", "#FF441F", "#B42318"],
          },
        },
        series: [
          {
            name: "Promedio",
            type: "heatmap",
            data: points,
            emphasis: {
              itemStyle: { shadowBlur: 8, shadowColor: "rgba(0,0,0,0.25)" },
            },
          },
        ],
      },
      true
    );
  }

  function renderDaily(dailyData, mode = "date") {
    const chart = getOrInit("dailyChart");
    if (!chart) return;

    const labels =
      mode === "weekday"
        ? dailyData.map((d) => d.weekday)
        : dailyData.map((d) => d.day);

    chart.setOption(
      {
        tooltip: {
          trigger: "axis",
          formatter: (params) => {
            if (!params || !params.length) return "";
            const idx = params[0].dataIndex;
            const row = dailyData[idx];
            const title = mode === "weekday" ? row.weekday : `${row.day} (${row.weekday})`;
            return `<b>${title}</b><br/>
              Promedio: <b>${fmtNumber(row.avg_val)}</b><br/>
              Máximo: ${fmtNumber(row.max_val)}<br/>
              Mínimo: ${fmtNumber(row.min_val)}`;
          },
        },
        legend: { top: 0, data: ["Promedio", "Máximo", "Mínimo"] },
        grid: { left: 60, right: 20, top: 34, bottom: 32 },
        xAxis: {
          type: "category",
          data: labels,
          axisLabel: { color: "#6C727F" },
        },
        yAxis: {
          type: "value",
          scale: true,
          axisLabel: { formatter: (v) => fmtNumber(v), color: "#6C727F" },
          splitLine: { lineStyle: { color: COLORS.grid, type: "dashed" } },
        },
        series: [
          {
            name: "Promedio",
            type: "bar",
            data: dailyData.map((d) => d.avg_val),
            itemStyle: { color: COLORS.orange, borderRadius: [4, 4, 0, 0] },
          },
          {
            name: "Máximo",
            type: "line",
            data: dailyData.map((d) => d.max_val),
            lineStyle: { color: COLORS.pink, width: 2 },
            itemStyle: { color: COLORS.pink },
          },
          {
            name: "Mínimo",
            type: "line",
            data: dailyData.map((d) => d.min_val),
            lineStyle: { color: COLORS.slate, width: 2 },
            itemStyle: { color: COLORS.slate },
          },
        ],
      },
      true
    );
  }

  function renderDistribution(distData) {
    const chart = getOrInit("distributionChart");
    if (!chart) return;

    const bins = distData.bins || [];
    const labels = bins.map((b) => `${fmtNumber(b.range_start)}`);
    const counts = bins.map((b) => b.count);

    chart.setOption(
      {
        tooltip: {
          trigger: "axis",
          formatter: (params) => {
            const p = params[0];
            if (!p) return "";
            const b = bins[p.dataIndex];
            return `<b>Rango: ${fmtNumber(b.range_start)} – ${fmtNumber(b.range_end)}</b><br/>
              Frecuencia: <b>${fmtNumber(b.count)}</b> observaciones`;
          },
        },
        grid: { left: 55, right: 16, top: 20, bottom: 40 },
        xAxis: {
          type: "category",
          data: labels,
          axisLabel: { color: "#6C727F", rotate: 30 },
        },
        yAxis: {
          type: "value",
          axisLabel: { color: "#6C727F" },
          splitLine: { lineStyle: { color: COLORS.grid, type: "dashed" } },
        },
        series: [
          {
            name: "Frecuencia",
            type: "bar",
            barWidth: "85%",
            data: counts,
            itemStyle: {
              color: COLORS.pink,
              borderRadius: [4, 4, 0, 0],
            },
          },
        ],
      },
      true
    );
  }

  window.addEventListener("resize", () => {
    Object.values(instances).forEach((inst) => inst.resize());
  });

  return {
    renderTimeseries,
    renderHourly,
    renderHeatmap,
    renderDaily,
    renderDistribution,
    fmtNumber,
    fmtTimestampShort,
  };
})();
