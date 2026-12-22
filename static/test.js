(() => {
  const page = document.querySelector("#test-page");
  if (!page) return;

  const interval = Number(page.dataset.pollInterval);
  const progressFill = document.querySelector("#progress-fill");
  const progressLabel = document.querySelector("#progress-label");
  const progressTrack = document.querySelector("#progress-track");
  const summary = document.querySelector("#test-summary");
  const modeBadge = document.querySelector("#test-mode");
  let polling = true;

  function displayNumber(value, digits = 1) {
    return Number.isFinite(value) ? value.toFixed(digits) : "—";
  }

  function updateSteps(steps) {
    for (const step of steps || []) {
      const row = document.querySelector(`[data-step-id="${step.id}"]`);
      if (!row) continue;

      row.dataset.state = step.state;
      row.querySelector(".step-icon").textContent = {
        completed: "✓",
        failed: "!",
        skipped: "–",
        running: "…",
        waiting: "·",
      }[step.state] || "·";

      const details = step.details || {};
      let detail = step.state[0].toUpperCase() + step.state.slice(1);
      if (details.gateway) detail = details.gateway;
      if (details.ip) detail = `${details.host}: ${details.ip}`;
      if (details.latency_ms != null) {
        detail = `${displayNumber(details.latency_ms)} ms average`;
      }
      if (details.download_mbps != null) {
        detail = `${displayNumber(details.download_mbps)} Mbps`;
      }
      if (details.upload_mbps != null) {
        detail = `${displayNumber(details.upload_mbps)} Mbps`;
      }
      if (details.success === false && details.error) detail = details.error;
      if (details.error && !["completed", "failed"].includes(step.state)) {
        detail = details.error;
      }
      row.querySelector(".step-detail").textContent = detail;
    }
  }

  function updateResults(result) {
    if (!result) return;
    document.querySelector("#metric-download").textContent =
      displayNumber(result.download_mbps);
    document.querySelector("#metric-upload").textContent =
      displayNumber(result.upload_mbps);
    document.querySelector("#metric-latency").textContent =
      displayNumber(result.latency_ms);
    document.querySelector("#metric-jitter").textContent =
      displayNumber(result.jitter_ms);
    document.querySelector("#metric-loss").textContent =
      displayNumber(result.packet_loss_pct);
    document.querySelector("#metric-gateway").textContent =
      result.gateway || "Not found";

    const list = document.querySelector("#diagnosis-list");
    list.replaceChildren();
    for (const finding of result.diagnostics || []) {
      const article = document.createElement("article");
      article.className = `finding finding-${finding.severity}`;
      const heading = document.createElement("h3");
      heading.textContent = finding.title;
      const detail = document.createElement("p");
      detail.textContent = finding.detail;
      const suggestion = document.createElement("p");
      suggestion.textContent = `Try this: ${finding.suggestion}`;
      article.append(heading, detail, suggestion);
      list.append(article);
    }
  }

  async function pollStatus() {
    if (!polling) return;
    try {
      const response = await fetch("/api/test/status", {
        headers: { Accept: "application/json" },
        cache: "no-store",
      });
      if (!response.ok) throw new Error(`Status request failed (${response.status}).`);

      const status = await response.json();
      const progress = Math.max(0, Math.min(100, Number(status.progress) || 0));
      progressFill.style.width = `${progress}%`;
      progressLabel.textContent = `${progress}%`;
      progressTrack.setAttribute("aria-valuenow", String(progress));
      updateSteps(status.steps);
      updateResults(status.result);
      if (status.mode || status.result?.mode) {
        const mode = status.mode || status.result.mode;
        modeBadge.hidden = false;
        modeBadge.textContent = mode === "simulation"
          ? `DEMO SIMULATION · ${status.result?.scenario_label || "sample data"}`
          : "LIVE MEASUREMENTS · this server’s network";
        modeBadge.dataset.mode = mode;
      }

      if (status.state === "completed") {
        summary.textContent = status.mode === "simulation"
          ? "Simulation complete. These sample results are saved in history."
          : "Network check complete. Your results are saved in history.";
        polling = false;
        return;
      }
      if (status.state === "failed") {
        summary.textContent = status.error || "The network check failed.";
        polling = false;
        return;
      }
      if (status.state === "idle") {
        summary.textContent = "No test is currently running. Start one from the home page.";
        polling = false;
        return;
      }
      summary.textContent = "The test is running. This page updates as each check finishes.";
    } catch (error) {
      summary.textContent = error.message || "Could not read the test status.";
    }

    window.setTimeout(pollStatus, interval);
  }

  pollStatus();
})();
