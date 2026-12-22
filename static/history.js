(() => {
  const page = document.querySelector("#history-page");
  if (!page) return;

  const message = document.querySelector("#history-message");
  const rows = document.querySelector("#history-rows");
  const clearButton = document.querySelector("#clear-history");
  const modeFilter = document.querySelector("#history-mode");
  let charts = [];
  let savedResults = [];

  function formatValue(value, unit = "", digits = 1) {
    return Number.isFinite(value) ? `${value.toFixed(digits)}${unit}` : "—";
  }

  function makeCell(text) {
    const cell = document.createElement("td");
    cell.textContent = text;
    return cell;
  }

  function svgElement(name, attributes = {}, text = "") {
    const element = document.createElementNS("http://www.w3.org/2000/svg", name);
    for (const [key, value] of Object.entries(attributes)) {
      element.setAttribute(key, value);
    }
    if (text) element.textContent = text;
    return element;
  }

  function drawFallbackChart(canvasId, labels, datasets, separateScales = false) {
    const canvas = document.querySelector(`#${canvasId}`);
    const wrapper = canvas.parentElement;
    canvas.hidden = true;
    let svg = wrapper.querySelector(`[data-fallback-for="${canvasId}"]`);
    if (!svg) {
      svg = svgElement("svg", {
        "data-fallback-for": canvasId,
        viewBox: "0 0 640 260",
        role: "img",
        class: "fallback-chart",
      });
      wrapper.append(svg);
    }
    svg.setAttribute(
      "aria-label",
      `${datasets.map((dataset) => dataset.label).join(" and ")} over time`,
    );
    svg.replaceChildren();

    const left = 54;
    const right = 54;
    const top = 18;
    const bottom = 58;
    const width = 640 - left - right;
    const height = 260 - top - bottom;
    const values = datasets.map((dataset) =>
      dataset.values.filter(Number.isFinite),
    );
    const maxima = values.map((series) => Math.max(0, ...series) || 1);
    const sharedMaximum = Math.max(...maxima);

    for (let tick = 0; tick <= 2; tick += 1) {
      const ratio = tick / 2;
      const y = top + height * ratio;
      svg.append(
        svgElement("line", {
          x1: left,
          x2: 640 - right,
          y1: y,
          y2: y,
          stroke: "rgba(187, 211, 242, 0.16)",
        }),
      );
      const leftMaximum = separateScales ? maxima[0] : sharedMaximum;
      svg.append(
        svgElement(
          "text",
          { x: left - 8, y: y + 4, "text-anchor": "end", class: "chart-axis-label" },
          (leftMaximum * (1 - ratio)).toFixed(0),
        ),
      );
      if (separateScales && maxima[1] !== undefined) {
        svg.append(
          svgElement(
            "text",
            { x: 640 - right + 8, y: y + 4, "text-anchor": "start", class: "chart-axis-label" },
            (maxima[1] * (1 - ratio)).toFixed(0),
          ),
        );
      }
    }

    datasets.forEach((dataset, datasetIndex) => {
      const maximum = separateScales ? maxima[datasetIndex] : sharedMaximum;
      let path = "";
      let hasPreviousPoint = false;
      dataset.values.forEach((value, index) => {
        if (!Number.isFinite(value)) {
          hasPreviousPoint = false;
          return;
        }
        const x = left + (labels.length > 1 ? (index / (labels.length - 1)) * width : width / 2);
        const y = top + height - (value / maximum) * height;
        path += `${hasPreviousPoint ? " L" : " M"} ${x} ${y}`;
        hasPreviousPoint = true;
        svg.append(
          svgElement("circle", {
            cx: x,
            cy: y,
            r: 3.5,
            fill: dataset.color,
          }),
        );
      });
      if (path) {
        svg.append(
          svgElement("path", {
            d: path,
            fill: "none",
            stroke: dataset.color,
            "stroke-width": 2.5,
          }),
        );
      }
    });

    const labelStep = Math.max(1, Math.ceil(labels.length / 4));
    labels.forEach((label, index) => {
      if (index % labelStep !== 0 && index !== labels.length - 1) return;
      const x = left + (labels.length > 1 ? (index / (labels.length - 1)) * width : width / 2);
      svg.append(
        svgElement(
          "text",
          { x, y: 260 - bottom + 18, "text-anchor": "middle", class: "chart-axis-label" },
          label,
        ),
      );
    });

    let legendX = left;
    const legendY = 250;
    for (const dataset of datasets) {
      svg.append(
        svgElement("line", {
          x1: legendX,
          x2: legendX + 16,
          y1: legendY,
          y2: legendY,
          stroke: dataset.color,
          "stroke-width": 3,
        }),
        svgElement(
          "text",
          { x: legendX + 22, y: legendY + 4, class: "chart-legend-label" },
          dataset.label,
        ),
      );
      legendX += 190;
    }
  }

  function renderTable(results) {
    rows.replaceChildren();
    if (!results.length) {
      const row = document.createElement("tr");
      const cell = makeCell("No test results yet. Run a network check to begin.");
      cell.colSpan = 7;
      cell.className = "empty-row";
      row.append(cell);
      rows.append(row);
      return;
    }

    for (const result of results) {
      const row = document.createElement("tr");
      const mainFinding = result.diagnostics?.[0]?.title || result.status;
      const createdAt = new Date(result.created_at);
      row.append(
        makeCell(createdAt.toLocaleString(undefined, { timeZone: "UTC" })),
        makeCell(formatValue(result.download_mbps, " Mbps")),
        makeCell(formatValue(result.upload_mbps, " Mbps")),
        makeCell(formatValue(result.latency_ms, " ms")),
        makeCell(formatValue(result.packet_loss_pct, "%")),
        makeCell(result.results?.mode === "simulation" ? "Demo" : "Live"),
        makeCell(mainFinding),
      );
      rows.append(row);
    }
  }

  function renderCharts(results) {
    for (const chart of charts) chart.destroy();
    charts = [];
    const ordered = [...results].reverse();
    const labels = ordered.map((result) =>
      new Date(result.created_at).toLocaleString(undefined, {
        month: "numeric",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        timeZone: "UTC",
      }),
    );
    const speedDatasets = [
      {
        label: "Download (Mbps)",
        values: ordered.map((result) => result.download_mbps),
        color: "#57d6c1",
      },
      {
        label: "Upload (Mbps)",
        values: ordered.map((result) => result.upload_mbps),
        color: "#70a8ff",
      },
    ];
    const latencyDatasets = [
      {
        label: "Latency (ms)",
        values: ordered.map((result) => result.latency_ms),
        color: "#ffbd69",
      },
      {
        label: "Packet loss (%)",
        values: ordered.map((result) => result.packet_loss_pct),
        color: "#ff7a7a",
      },
    ];
    if (typeof Chart === "undefined") {
      drawFallbackChart("speed-chart", labels, speedDatasets);
      drawFallbackChart("latency-chart", labels, latencyDatasets, true);
      return " Chart.js unavailable; built-in line graphs are shown.";
    }

    const common = {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { labels: { color: "#c5d3e4" } },
      },
      scales: {
        x: {
          ticks: { color: "#91a8c6", maxRotation: 45, minRotation: 0 },
          grid: { color: "rgba(187, 211, 242, 0.08)" },
        },
        y: {
          beginAtZero: true,
          ticks: { color: "#91a8c6" },
          grid: { color: "rgba(187, 211, 242, 0.08)" },
        },
      },
    };

    charts.push(new Chart(document.querySelector("#speed-chart"), {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label: speedDatasets[0].label,
            data: speedDatasets[0].values,
            borderColor: speedDatasets[0].color,
            backgroundColor: "rgba(87, 214, 193, 0.15)",
            spanGaps: true,
            tension: 0.25,
          },
          {
            label: speedDatasets[1].label,
            data: speedDatasets[1].values,
            borderColor: speedDatasets[1].color,
            backgroundColor: "rgba(112, 168, 255, 0.12)",
            spanGaps: true,
            tension: 0.25,
          },
        ],
      },
      options: common,
    }));

    const latencyOptions = {
      ...common,
      scales: {
        ...common.scales,
        y: {
          ...common.scales.y,
          title: { display: true, text: "Latency (ms)", color: "#91a8c6" },
        },
        y1: {
          beginAtZero: true,
          position: "right",
          title: { display: true, text: "Packet loss (%)", color: "#91a8c6" },
          ticks: { color: "#91a8c6" },
          grid: { drawOnChartArea: false },
        },
      },
    };
    charts.push(new Chart(document.querySelector("#latency-chart"), {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label: latencyDatasets[0].label,
            data: latencyDatasets[0].values,
            borderColor: latencyDatasets[0].color,
            spanGaps: true,
            tension: 0.25,
            yAxisID: "y",
          },
          {
            label: latencyDatasets[1].label,
            data: latencyDatasets[1].values,
            borderColor: latencyDatasets[1].color,
            spanGaps: true,
            tension: 0.25,
            yAxisID: "y1",
          },
        ],
      },
      options: latencyOptions,
    }));
    return "";
  }

  function renderHistory() {
    const mode = modeFilter.value;
    const filtered = savedResults.filter((result) =>
      mode === "all" || (result.results?.mode || "live") === mode,
    );
    renderTable(filtered);
    let chartMessage = "";
    try {
      chartMessage = renderCharts(filtered);
    } catch {
      chartMessage = " Charts could not be drawn; the table is still shown.";
    }
    const scope = mode === "all" ? "saved" : mode === "live" ? "live" : "demo";
    message.textContent =
      `${filtered.length} ${scope} test(s) shown (${savedResults.length} total).${chartMessage}`;
  }

  async function loadHistory() {
    try {
      const response = await fetch("/api/history", {
        headers: { Accept: "application/json" },
        cache: "no-store",
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || "Could not load history.");

      savedResults = payload.results;
      renderHistory();
    } catch (error) {
      message.textContent = error.message || "Could not load history.";
      rows.replaceChildren();
      const row = document.createElement("tr");
      const cell = makeCell(message.textContent);
      cell.colSpan = 7;
      cell.className = "empty-row";
      row.append(cell);
      rows.append(row);
    }
  }

  modeFilter.addEventListener("change", renderHistory);

  clearButton.addEventListener("click", async () => {
    if (!window.confirm("Delete all saved NetWatch test results? This cannot be undone.")) {
      return;
    }
    clearButton.disabled = true;
    try {
      const response = await fetch("/api/history", { method: "DELETE" });
      const payload = await response.json();
      if (!response.ok) throw new Error(payload.error || "Could not clear history.");
      message.textContent = `${payload.deleted} saved test(s) deleted.`;
      await loadHistory();
    } catch (error) {
      message.textContent = error.message || "Could not clear history.";
    } finally {
      clearButton.disabled = false;
    }
  });

  loadHistory();
})();
