(() => {
  const state = document.getElementById("monitor-state");
  const observed = document.getElementById("monitor-observed");
  const events = document.getElementById("monitor-events");
  const empty = document.getElementById("monitor-empty");
  const stages = Array.from(document.querySelectorAll("[data-check]"));
  const statuses = new Set(["PASS", "FAIL", "SKIP", "INDETERMINATE", "HEALED"]);
  const validTime = (value) => typeof value === "string" && Number.isFinite(Date.parse(value));
  const displayTime = (value) => new Date(value).toLocaleString();
  let latest = null;
  let interval = 8;

  function mark(label, tone, message) {
    state.textContent = label;
    state.className = "status " + tone;
    observed.textContent = message;
  }

  if (!["http:", "https:"].includes(location.protocol)) {
    mark("OFFLINE", "unrun", "Opened as a local file. Use the loopback dashboard to connect to the monitor.");
    empty.textContent = "Live events are available on the loopback dashboard.";
    return;
  }
  mark("CONNECTING", "unrun", "Looking for the same-origin monitor.");

  function render(data) {
    if (!data || !validTime(data.observed_at) ||
        !Number.isFinite(data.interval_seconds) || data.interval_seconds <= 0 ||
        !Array.isArray(data.checks) || !Array.isArray(data.events)) {
      throw new Error("Invalid monitor observation");
    }
    const checks = new Map(data.checks.map((entry) => [entry.id, entry]));
    if (data.checks.length !== stages.length || stages.some((stage) => {
      const entry = checks.get(stage.dataset.check);
      return !entry || !statuses.has(entry.status) || typeof entry.detail !== "string";
    })) {
      throw new Error("Incomplete monitor checks");
    }
    interval = Math.max(2, Math.min(60, data.interval_seconds));
    latest = data.observed_at;
    for (const stage of stages) {
      const entry = checks.get(stage.dataset.check);
      const badge = stage.querySelector("[data-status]");
      const detail = stage.querySelector("[data-detail]");
      badge.className = "status " + entry.status.toLowerCase();
      badge.textContent = entry.status;
      detail.textContent = entry.detail;
      detail.hidden = !entry.detail;
    }
    const visibleEvents = data.events.slice().reverse().filter((entry) =>
      entry && validTime(entry.at) && typeof entry.chain === "string" &&
      statuses.has(entry.status) && typeof entry.detail === "string"
    ).slice(0, 8);
    events.replaceChildren();
    for (const entry of visibleEvents) {
      const item = document.createElement("li");
      const time = document.createElement("time");
      const badge = document.createElement("span");
      const detail = document.createElement("p");
      time.dateTime = entry.at;
      time.textContent = displayTime(entry.at);
      badge.className = "status " + entry.status.toLowerCase();
      badge.textContent = entry.status;
      detail.textContent = entry.chain + " · " + entry.detail;
      item.append(time, badge, detail);
      events.append(item);
    }
    empty.hidden = visibleEvents.length > 0;
    empty.textContent = "No events recorded in this observation.";
    const age = Date.now() - Date.parse(latest);
    if (age > Math.max(25000, 3 * interval * 1000)) {
      mark("STALE", "pending", "The monitor returned an older observation from " + displayTime(latest) + ".");
    } else {
      mark("LIVE", "pass", "Observed " + displayTime(latest) + ". Refreshing every " + interval + " seconds.");
    }
  }

  async function poll() {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 5000);
    try {
      const response = await fetch("/api/status", {
        cache: "no-store",
        mode: "same-origin",
        signal: controller.signal,
      });
      if (!response.ok) throw new Error("Monitor unavailable");
      render(await response.json());
    } catch {
      if (latest) {
        mark("DISCONNECTED", "pending", "Monitor unavailable. Showing the last observation from " + displayTime(latest) + ".");
      } else {
        mark("DISCONNECTED", "unrun", "No local monitor response. Recorded scientific results remain available.");
        empty.textContent = "No live events are available.";
      }
    } finally {
      clearTimeout(timeout);
      setTimeout(poll, interval * 1000);
    }
  }

  poll();
})();
