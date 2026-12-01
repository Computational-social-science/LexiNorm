"use strict";

(() => {
  const replayData = document.getElementById("replay-data");
  const explorer = document.getElementById("replay-explorer");
  if (!replayData || !explorer) return;
  let records;
  try {
    records = JSON.parse(replayData.textContent);
  } catch {
    return;
  }
  if (!records || typeof records !== "object" || Array.isArray(records)) return;
  const replays = Object.fromEntries(Object.entries(records).filter(([, replay]) => usableReplay(replay)));
  if (!Object.keys(replays).length) return;

  function usableReplay(replay) {
    if (!replay || typeof replay.label !== "string" || typeof replay.scope !== "string"
        || typeof replay.record !== "string" || !replay.arms
        || typeof replay.arms !== "object" || Array.isArray(replay.arms)
        || !Array.isArray(replay.rows) || !replay.rows.length) return false;
    const arms = Object.keys(replay.arms);
    if (arms.length < 2 || !arms.every((arm) => typeof replay.arms[arm] === "string")) return false;
    try {
      const { protocol } = new URL(replay.record, document.baseURI);
      if (!["http:", "https:", "file:"].includes(protocol)) return false;
    } catch {
      return false;
    }
    return replay.rows.every((row) => row && typeof row.kind === "string"
      && row.outcomes && typeof row.outcomes === "object" && !Array.isArray(row.outcomes)
      && arms.every((arm) => {
        const pair = row.outcomes[arm];
        return pair == null || (Array.isArray(pair) && pair.length === 2
          && pair.every((value) => value === null || typeof value === "boolean"));
      }));
  }
  const controls = explorer.querySelector("form");
  const study = controls.elements.study;
  const metric = controls.elements.metric;
  const baseline = controls.elements.baseline;
  const candidate = controls.elements.candidate;
  const message = document.getElementById("plot-message");
  const rowsView = document.getElementById("plot-rows");
  const counts = document.getElementById("discordance");
  const axis = document.getElementById("plot-axis");
  const presetButtons = Array.from(explorer.querySelectorAll("[data-example]"));
  const presets = {
    boundary: ["combined", "boundary", "historical", "candidate"],
    clean: ["combined", "clean", "lightweight", "candidate"],
    veto: ["veto", "split", "unique", "positive-phrase"],
  };

  const measures = {
    exact: { label: "Exact correction", field: 0, strata: null },
    boundary: { label: "Exact boundary correction", field: 0, strata: ["boundary", "split", "merge"] },
    split: { label: "Exact splits", field: 0, strata: ["split"] },
    merge: { label: "Exact merges", field: 0, strata: ["merge"] },
    clean: { label: "Changes to corrected text", field: 1, strata: null },
  };

  function elem(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  function setOptions(select, choices, initial) {
    select.replaceChildren(...choices.map(([key, text]) => new Option(text, key)));
    if (initial) select.value = initial;
  }

  function chooseArms() {
    const replay = replays[study.value];
    const arms = Object.entries(replay.arms);
    const keys = Object.keys(replay.arms);
    const reference = keys.includes(replay.default?.[0]) ? replay.default[0] : keys[0];
    const comparison = keys.includes(replay.default?.[1]) && replay.default[1] !== reference
      ? replay.default[1] : keys.find((key) => key !== reference);
    setOptions(baseline, arms, reference);
    setOptions(candidate, arms, comparison);
  }

  function plotRows(arms, measured, measure) {
    return Object.entries(arms).map(([key, text]) => {
      const outcomes = measured.map(({ outcomes }) => outcomes[key]?.[measure.field] ?? null);
      const answered = outcomes.filter((value) => value !== null).length;
      const value = outcomes.filter(Boolean).length;
      const row = elem("div", undefined, "plot-row");
      const type = key === candidate.value ? "candidate" : key === baseline.value ? "baseline" : "other";
      row.dataset.arm = type;
      const label = elem("span", text, "arm-name");
      const bar = elem("meter");
      bar.max = answered || 1;
      bar.value = value;
      bar.setAttribute("aria-hidden", "true");
      if (type !== "other") label.append(elem("small", type === "baseline" ? "Baseline" : "Comparison"));
      const ratio = elem("strong", answered ? `${value}/${answered}` : "—", "ratio");
      if (answered < measured.length) {
        ratio.title = `${answered} of ${measured.length} cases observed`;
        ratio.setAttribute("aria-label", `${value} counted, ${ratio.title}`);
      }
      if (!answered) bar.hidden = true;
      row.append(label, bar, ratio);
      return row;
    });
  }

  function comparePairs(measured, field) {
    const matrix = [0, 0, 0, 0];
    let missing = 0;
    for (const { outcomes } of measured) {
      const left = outcomes[baseline.value]?.[field];
      const right = outcomes[candidate.value]?.[field];
      if (typeof left !== "boolean" || typeof right !== "boolean") {
        missing += 1;
        continue;
      }
      matrix[Number(left) * 2 + Number(right)] += 1;
    }
    return { matrix, missing };
  }

  function render() {
    const replay = replays[study.value];
    const measure = measures[metric.value];
    const measured = replay.rows.filter((row) => !measure.strata || measure.strata.includes(row.kind));
    const unavailable = measured.length === 0;
    const selection = [study.value, metric.value, baseline.value, candidate.value].join("|");
    for (const button of presetButtons) {
      const preset = presets[button.dataset.example];
      button.setAttribute("aria-pressed", String(preset?.join("|") === selection));
    }
    document.getElementById("scope-note").textContent = replay.scope;
    document.getElementById("plate-evidence").href = replay.record;
    document.getElementById("metric-title").textContent = measure.label;
    axis.hidden = unavailable;
    rowsView.hidden = unavailable;
    counts.hidden = unavailable;
    if (unavailable) {
      rowsView.replaceChildren();
      message.textContent = study.value === "holbrook"
        ? "The Holbrook record groups boundary edits together. Separate split and merge counts are unavailable."
        : "This stratum has no cases in the selected replay. No rate can be calculated.";
      return;
    }
    const { matrix, missing } = comparePairs(measured, measure.field);
    const [neither, candidateOnly, baselineOnly, both] = matrix;
    message.textContent = `${measured.length} cases in this measure. ${measure.field === 1 ? "Fewer changes is better." : "More exact matches is better."}`;
    rowsView.replaceChildren(...plotRows(replay.arms, measured, measure));
    const [positive, negative] = measure.field === 1 ? ["Changed", "Preserved"] : ["Exact", "Not exact"];
    document.getElementById("pair-caption").textContent =
      `${replay.arms[baseline.value]} × ${replay.arms[candidate.value]}`;
    document.getElementById("pair-gains").textContent = measure.field === 1
      ? `${baselineOnly} prevented changes · ${candidateOnly} added changes`
      : `${candidateOnly} gained exact matches · ${baselineOnly} lost exact matches`;
    document.getElementById("pair-missing").textContent =
      `${measured.length - missing} complete pairs · ${missing} missing`;
    for (const [id, text] of Object.entries({
      "base-no": negative, "base-yes": positive, "candidate-no": negative, "candidate-yes": positive,
      "neither": neither, "candidate-only": candidateOnly, "base-only": baselineOnly, "both": both,
    })) {
      document.getElementById(id).textContent = text;
    }
    document.getElementById("candidate-only").dataset.direction = measure.field === 1 ? "loss" : "gain";
    document.getElementById("base-only").dataset.direction = measure.field === 1 ? "gain" : "loss";
  }

  const initialReplay = Object.hasOwn(replays, "combined") ? "combined" : Object.keys(replays)[0];
  setOptions(study, Object.entries(replays).map(([key, value]) => [key, value.label]), initialReplay);
  setOptions(metric, Object.entries(measures).map(([key, value]) => [key, value.label]), "boundary");
  chooseArms();
  controls.addEventListener("submit", (event) => event.preventDefault());
  controls.addEventListener("change", (event) => {
    if (event.target === study) chooseArms();
    if (baseline.value === candidate.value) {
      if (event.target === baseline) {
        candidate.value = [...candidate.options].find((option) => option.value !== baseline.value).value;
      } else {
        baseline.value = [...baseline.options].find((option) => option.value !== candidate.value).value;
      }
    }
    render();
  });
  for (const button of presetButtons) {
    const preset = presets[button.dataset.example];
    const replay = preset && replays[preset[0]];
    if (!replay || !Object.hasOwn(replay.arms, preset[2]) || !Object.hasOwn(replay.arms, preset[3])) {
      button.hidden = true;
      continue;
    }
    button.addEventListener("click", () => {
      const [replay, measure, reference, comparison] = presets[button.dataset.example];
      study.value = replay;
      metric.value = measure;
      chooseArms();
      baseline.value = reference;
      candidate.value = comparison;
      render();
    });
  }
  render();
  explorer.hidden = false;
  const fallback = document.getElementById("replay-fallback");
  if (fallback) fallback.hidden = true;

  const gateButtons = Array.from(document.querySelectorAll("[data-gate]"));
  const gateOutput = document.getElementById("gate-verdict");
  const completeScenario = { observed: 72, keepPrevented: 1, splitBase: 23, splitCandidate: 23, splitLost: 0 };
  const scenarios = {
    retained: completeScenario,
    loss: { ...completeScenario, splitLost: 1 },
    missing: { ...completeScenario, observed: 71 },
  };

  function showGate(name) {
    const sample = scenarios[name];
    const complete = sample.observed === 72;
    const retained = sample.splitLost === 0;
    const [verdict, tone, detail] = !complete
      ? ["INDETERMINATE", "unknown", " The complete reference and outcomes are required."]
      : !retained
        ? ["FAIL", "loss", " One baseline-exact split was lost even though the split total stayed the same."]
        : ["PASS", "gain", " At least one false edit is prevented and every baseline repair is retained."];
    gateOutput.dataset.tone = tone;
    gateOutput.replaceChildren(elem("strong", verdict), document.createTextNode(detail));
    document.getElementById("gate-observations").textContent = `${sample.observed}/72`;
    document.getElementById("gate-keeps").textContent = String(sample.keepPrevented);
    document.getElementById("gate-splits").textContent = `${sample.splitBase} → ${sample.splitCandidate}`;
    document.getElementById("gate-losses").textContent = String(sample.splitLost);
    for (const button of gateButtons) {
      button.setAttribute("aria-pressed", String(button.dataset.gate === name));
    }
  }
  for (const button of gateOutput ? gateButtons : []) {
    button.addEventListener("click", () => showGate(button.dataset.gate));
  }
  if (gateOutput && gateButtons.length) showGate("retained");
})();
