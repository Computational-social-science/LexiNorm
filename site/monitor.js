(() => {
  const state = document.getElementById("monitor-state");
  const observed = document.getElementById("monitor-observed");
  const events = document.getElementById("monitor-events");
  const empty = document.getElementById("monitor-empty");
  const refresh = document.getElementById("monitor-refresh");
  const filter = document.getElementById("monitor-filter");
  const filterWrap = document.getElementById("monitor-filter-wrap");
  const logTitle = document.getElementById("monitor-log-title");
  const stageLinks = document.querySelectorAll("[data-event-stage]");
  const stages = Array.from(document.querySelectorAll("[data-check]"));
  const labels = new Map(Array.from(filter.options, (option) => [option.value, option.textContent]));
  const statuses = new Set(["PASS", "FAIL", "SKIP", "INDETERMINATE", "HEALED"]);
  const validTime = (value) => typeof value === "string" && Number.isFinite(Date.parse(value));
  const displayTime = (value) => new Date(value).toLocaleString();
  let latest = null;
  let interval = 8;
  let history = [];
  let timer;
  let polling = false;

  function mark(label, tone, message) {
    if (state.textContent === label && observed.textContent === message) return;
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
  refresh.hidden = false;
  refresh.addEventListener("click", poll);
  filter.addEventListener("change", renderEvents);
  for (const link of stageLinks) {
    link.addEventListener("click", (event) => {
      event.preventDefault();
      filter.value = link.dataset.eventStage;
      renderEvents();
      logTitle.focus();
    });
  }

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
    history = data.events.filter((entry) =>
      entry && validTime(entry.at) && labels.has(entry.chain) &&
      statuses.has(entry.status) && typeof entry.detail === "string"
    );
    filterWrap.hidden = false;
    for (const link of stageLinks) link.hidden = false;
    renderEvents();
    const age = Date.now() - Date.parse(latest);
    if (age > Math.max(25000, 3 * interval * 1000)) {
      mark("STALE", "pending", "Showing an older observation from " + displayTime(latest) + ".");
    } else {
      mark("LIVE", "pass", "Observed " + displayTime(latest) + ". Refreshing every " + interval + " seconds.");
    }
  }

  function renderEvents() {
    const visibleEvents = history.filter((entry) => !filter.value || entry.chain === filter.value).slice(-8);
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
      detail.textContent = labels.get(entry.chain) + " · " + entry.detail;
      item.append(time, badge, detail);
      events.append(item);
    }
    empty.hidden = visibleEvents.length > 0;
    empty.textContent = filter.value
      ? "No recorded events for this stage."
      : "No events recorded in this observation.";
  }

  async function poll() {
    if (polling) return;
    clearTimeout(timer);
    polling = true;
    refresh.setAttribute("aria-disabled", "true");
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 5000);
    try {
      const response = await fetch("/api/status", {
        cache: "no-store",
        mode: "same-origin",
        signal: controller.signal,
      });
      if (!response.ok) throw new Error("Monitor unavailable");
      const data = await response.json();
      if (!latest && data && data.observed_at === null) {
        mark("CONNECTING", "unrun", "Monitor connected. Waiting for the first completed observation.");
      } else {
        render(data);
      }
    } catch {
      if (latest) {
        mark("DISCONNECTED", "pending", "Monitor unavailable. Showing the last observation from " + displayTime(latest) + ".");
      } else {
        mark("DISCONNECTED", "unrun", "No local monitor response. Recorded scientific results remain available.");
        empty.textContent = "No live events are available.";
      }
    } finally {
      clearTimeout(timeout);
      polling = false;
      refresh.removeAttribute("aria-disabled");
      timer = setTimeout(poll, interval * 1000);
    }
  }

  poll();
})();
