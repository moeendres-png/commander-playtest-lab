"use strict";
// SIMULATE history run comparison view and parallel coordinates (#1930).
// Purely comparative (SIMULATED_RESULT): highlights parameter differences, warns
// when runs are not directly comparable (Pilot/Bridge/Policy), and plots
// multi-run axis sweeps as parallel coordinates.

const COMPARE_SVG_NS = "http://www.w3.org/2000/svg";

function cmpText(v) {
  if (v === null || v === undefined || v === "") return "–";
  return String(v);
}

function cmpNum(v, digits) {
  if (typeof v !== "number" || !Number.isFinite(v)) return "–";
  if (typeof StudioUI !== "undefined" && StudioUI && typeof StudioUI.num === "function") {
    return StudioUI.num(v, digits || 0);
  }
  const factor = Math.pow(10, digits || 0);
  return String(Math.round(v * factor) / factor);
}

function cmpPairCount(value) {
  return Number.isSafeInteger(value) && value >= 0 ? value : null;
}

function cmpPairLabel(english, german) {
  return typeof StudioLocale === "undefined" ? german : StudioLocale.text(english, german);
}

function cmpProvenance(value) {
  const values = (Array.isArray(value) ? value : [value]).map(
    v => typeof v === "string" ? v.trim() : ""
  );
  if (!values.length || values.some(v => ["", "–", "—", "?", "unknown", "unbekannt"].includes(v.toLowerCase()))) return null;
  return Array.from(new Set(values)).sort();
}

function extractRunSummary(item) {
  const src = item || {};
  const r = src.result || null;
  const prov = src.provenance || {};
  const plan = src.plan || {};
  const decl = src.method_declaration || {};
  const id = src.series_id || src.experiment_id || cmpPairLabel("unknown", "unbekannt");
  const suppliedMode = src.run_mode || src.seed_plan?.run_mode || decl.mode;
  const mode = ["decide", "estimate", "explore"].includes(suppliedMode) ? suppliedMode : "Unknown";
  const descriptive = decl.shows_significance === false || mode !== "decide";
  // Paired history records store table size separately from the rotation length.
  const seats = [
    src.seed_plan?.player_count,
    src.table?.table_size,
    src.estimate?.table_size,
    src.table_size,
    src.table?.seats,
  ].find((count) => Number.isInteger(count) && count >= 2 && count <= 8) ?? null;
  // Prefer provenance measured in the paired result. Explicit empty sets are unknown,
  // not evidence that the planned or legacy scalar matches the played games.
  const fp = r?.validity_block?.pilot_fingerprint ?? src.validity_block?.pilot_fingerprint
    ?? src.pilot_fingerprint ?? prov.pilot_fingerprint;
  // The backend's set includes only known hashes; a singleton alone is not proof
  // of complete coverage. Pilots can also mix a fingerprint with a legacy identity.
  const warnings = Array.isArray(r?.warnings) ? r.warnings : [];
  const incompleteBridge = warnings.includes("some paired games carry no bridge jar sha256");
  const recordedPilots = Array.isArray(r?.pilots) ? cmpProvenance(r.pilots) : null;
  const mixedPilots = (recordedPilots?.length ?? 0) > 1 || warnings.some(w =>
    typeof w === "string" && w.startsWith("mixed pilot versions pooled: "));
  const identities = {
    policy: cmpProvenance(r?.decision_policies ?? src.policy_version ?? prov.policy_version),
    pilot: cmpProvenance(typeof fp === "string" ? fp.split(",") : null),
    bridge: cmpProvenance(r?.bridge_jar_sha256s ?? (incompleteBridge ? null
      : src.bridge_jar_sha256s ?? src.bridge_jar_sha256 ?? prov.bridge_jar_sha256)),
  };
  const budget = cmpPairCount(src.budget_pairs ?? r?.pairs_planned);
  // The final result records attempted pairs as pairs_played. An interrupted job can
  // report its attempts without any final completed or censored count.
  const attempted = cmpPairCount(r?.pairs_played ?? src.pairs_attempted);
  const n = cmpPairCount(r?.pairs_completed);
  const censored = cmpPairCount(r?.pairs_censored);
  const deltaPp = r && typeof r.difference_pp === "number" && Number.isFinite(r.difference_pp) ? r.difference_pp : null;
  const ci = (r && (descriptive ? r.difference_ci95_pp : r.decision_ci_pp || r.difference_ci95_pp)) || null;
  const stopReason = r && r.stop_reason ? String(r.stop_reason) : "";
  // Paired results use a typed status and answer, not the legacy answered flag.
  const pairedDecision = mode === "decide" && r?.status === "DECIDED"
    && (r.answer === "ABOVE" || r.answer === "NOT_ABOVE");
  const answered = !descriptive && Boolean(
    pairedDecision || src.answered === true ||
    (r && (r.answered === true || stopReason === "threshold" || stopReason === "answered"))
  );
  const lands = src.lands ?? plan.lands ?? null;
  return {
    id: String(id),
    mode: String(mode),
    seats,
    policy: identities.policy?.join(", ") ?? null,
    pilot: identities.pilot?.join(", ") ?? null,
    bridge: identities.bridge?.join(", ") ?? null,
    incomplete_provenance: incompleteBridge ? ["bridge"] : [],
    mixed_provenance: Object.keys(identities).filter(key =>
      identities[key]?.length > 1 || (key === "pilot" && mixedPilots)),
    budget,
    attempted,
    n,
    censored,
    delta_pp: deltaPp,
    ci_pp: ci,
    answered,
    descriptive,
    lands,
  };
}

const COMPARE_PARAM_SPECS = [
  { key: "mode", label: cmpPairLabel("Mode", "Modus"), incompatLabel: null },
  { key: "seats", label: cmpPairLabel("Seats", "Sitze"), incompatLabel: cmpPairLabel("Seats", "Sitze") },
  { key: "policy", label: "Policy", incompatLabel: "Policy" },
  { key: "pilot", label: "Pilot", incompatLabel: "Pilot" },
  { key: "bridge", label: "Bridge", incompatLabel: "Bridge" },
  { key: "budget", label: "Budget", incompatLabel: null },
];

function compareRuns(items) {
  const runs = (items || []).map(extractRunSummary);
  if (runs.length < 2) {
    return {
      runs,
      rows: [],
      differing_params: [],
      incompatible_fields: [],
      unknown_fields: [],
      incomplete_fields: [],
      mixed_fields: [],
      warning: null,
    };
  }
  const differingParams = [];
  const incompatibleFields = [];
  const unknownFields = [];
  const incompleteFields = [];
  const mixedFields = [];
  const rows = COMPARE_PARAM_SPECS.map((spec) => {
    const values = runs.map((run) => run[spec.key]);
    const required = spec.incompatLabel !== null;
    // Missing required evidence gets its own warning, not a match or a measured difference.
    const distinct = new Set((required ? values.filter(v => v !== null) : values).map(cmpText));
    const differs = distinct.size > 1;
    if (differs) {
      differingParams.push(spec.key);
      if (required) incompatibleFields.push(spec.incompatLabel);
    }
    if (required && values.includes(null)) unknownFields.push(spec.incompatLabel);
    if (required && runs.some(run =>
      run[spec.key] !== null && run.incomplete_provenance.includes(spec.key))) {
      incompleteFields.push(spec.incompatLabel);
    }
    if (required && runs.some(run => run.mixed_provenance.includes(spec.key))) {
      mixedFields.push(spec.incompatLabel);
    }
    return {
      key: spec.key,
      label: spec.label,
      values: values.map(v => required && v === null ? cmpPairLabel("Unknown", "Unbekannt") : cmpText(v)),
      differs,
    };
  });
  const reasons = [
    incompatibleFields.join(", "),
    unknownFields.length ? cmpPairLabel(`Unknown: ${unknownFields.join(", ")}`, `Unbekannt: ${unknownFields.join(", ")}`) : "",
    incompleteFields.length ? cmpPairLabel(`Incomplete: ${incompleteFields.join(", ")}`, `Unvollständig: ${incompleteFields.join(", ")}`) : "",
    mixedFields.length ? cmpPairLabel(`Mixed: ${mixedFields.join(", ")}`, `Gemischt: ${mixedFields.join(", ")}`) : "",
  ].filter(Boolean);
  const warning = reasons.length ? cmpPairLabel(`not directly comparable: ${reasons.join(" · ")}`, `nicht ohne Weiteres vergleichbar: ${reasons.join(" · ")}`) : null;
  return {
    runs,
    rows,
    differing_params: differingParams,
    incompatible_fields: incompatibleFields,
    unknown_fields: unknownFields,
    incomplete_fields: incompleteFields,
    mixed_fields: mixedFields,
    warning,
  };
}

const PARALLEL_AXES = [
  { key: "lands", label: "Lands" },
  { key: "seats", label: "Seats" },
  { key: "policy", label: "Policy" },
  { key: "mode", label: "Mode" },
  { key: "budget", label: "Budget" },
  { key: "delta_pp", label: "Delta (pp)" },
];

const NUMERIC_PLOT_AXES = new Set(["lands", "seats", "budget", "delta_pp"]);

function missingPlotAxes(run, axes) {
  return axes.filter((key) => {
    const value = run[key];
    if (NUMERIC_PLOT_AXES.has(key)) return typeof value !== "number" || !Number.isFinite(value);
    if (typeof value === "number") return !Number.isFinite(value);
    if (typeof value !== "string") return true;
    return ["", "–", "—", "unknown", "unbekannt"].includes(value.trim().toLowerCase());
  });
}

function _svgNode(tag, attrs, text, hFallback) {
  if (typeof document !== "undefined" && typeof document.createElementNS === "function") {
    const el = document.createElementNS(COMPARE_SVG_NS, tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v !== null && v !== undefined) el.setAttribute(k, String(v));
      }
    }
    if (text !== undefined && text !== null) el.textContent = String(text);
    return el;
  }
  if (typeof hFallback === "function") {
    return hFallback(tag, attrs || {}, text !== undefined && text !== null ? [String(text)] : []);
  }
  return null;
}

function buildParallelCoords(items, axes, options) {
  const runs = (items || []).map(extractRunSummary);
  const selectedAxes = (axes && axes.length >= 2 ? axes : ["seats", "budget", "delta_pp"]).map((k) => {
    const found = PARALLEL_AXES.find((a) => a.key === k);
    return found || { key: k, label: k };
  });
  // A missing value is not a midpoint or an ordinary category.
  // Keep the run in the table; omit its whole line on the selected axes.
  const plotRuns = runs.filter((run) => missingPlotAxes(run, selectedAxes.map((axis) => axis.key)).length === 0);
  const hFallback = options && options.h;
  const width = 560;
  const height = 180;
  const padX = 48;
  const padY = 26;
  const plotW = width - padX * 2;
  const plotH = height - padY * 2;
  const svg = _svgNode("svg", {
    viewBox: `0 0 ${width} ${height}`,
    class: "compare-parallel-svg",
    role: "img",
    "aria-label": cmpPairLabel("Parallel coordinates of the selected runs", "Parallel-Koordinaten der ausgewählten Läufe"),
  }, null, hFallback);
  if (!svg) return null;

  const appendChild = (parent, child) => {
    if (!child) return;
    if (typeof parent.appendChild === "function") parent.appendChild(child);
    else if (Array.isArray(parent.children)) parent.children.push(child);
  };

  // Compute per-axis scale (numeric or categorical)
  const axisScales = selectedAxes.map((axis, idx) => {
    const x = selectedAxes.length === 1 ? padX : padX + (plotW * idx) / (selectedAxes.length - 1);
    const rawVals = plotRuns.map((r) => r[axis.key]);
    const nums = rawVals.filter((v) => typeof v === "number" && Number.isFinite(v));
    const isNumeric = nums.length > 0 && nums.length === rawVals.filter((v) => v !== null && v !== undefined && v !== "").length;
    if (isNumeric) {
      const minV = Math.min(...nums);
      const maxV = Math.max(...nums);
      const span = maxV - minV;
      return {
        axis,
        x,
        yFor: (v) => {
          const t = span === 0 ? 0.5 : (v - minV) / span;
          return padY + plotH - t * plotH;
        },
      };
    }
    const cats = Array.from(new Set(rawVals.map(cmpText)));
    return {
      axis,
      x,
      yFor: (v) => {
        const i = cats.indexOf(cmpText(v));
        const t = cats.length <= 1 ? 0.5 : i / (cats.length - 1);
        return padY + plotH - t * plotH;
      },
    };
  });

  // SVG geometry uses machine-readable decimal points; visible numbers use cmpNum.
  const svgCoord = (value) => String(Math.round(value * 10) / 10);
  // Draw vertical axes and labels
  for (const sc of axisScales) {
    appendChild(svg, _svgNode("line", {
      x1: svgCoord(sc.x),
      y1: padY,
      x2: svgCoord(sc.x),
      y2: padY + plotH,
      class: "compare-axis-line",
    }, null, hFallback));
    appendChild(svg, _svgNode("text", {
      x: svgCoord(sc.x),
      y: padY - 8,
      "text-anchor": "middle",
      class: "compare-axis-label",
    }, sc.axis.label, hFallback));
  }

  // Draw one polyline per run, colored by CI-adjusted answered/open state
  for (const run of plotRuns) {
    const pts = axisScales
      .map((sc) => `${svgCoord(sc.x)},${svgCoord(sc.yFor(run[sc.axis.key]))}`)
      .join(" ");
    const cls = run.answered ? "compare-line-answered" : "compare-line-open";
    appendChild(svg, _svgNode("polyline", {
      fill: "none",
      points: pts,
      class: cls,
      "data-run-id": run.id,
      "data-answered": run.descriptive ? "Descriptive" : run.answered ? "beantwortet" : "offen",
    }, null, hFallback));
  }
  return svg;
}

function renderComparePanel(h, items, state, onChange) {
  const cmp = compareRuns(items);
  if (cmp.runs.length < 2) {
    return h("p", { class: "muted" }, cmpPairLabel("Select at least two runs to compare parameters and results.", "Mindestens zwei Läufe auswählen, um Parameter und Ergebnisse zu vergleichen."));
  }
  const warningEl = cmp.warning
    ? h("p", { class: "note compare-warning" }, cmp.warning)
    : null;
  const headerCells = [h("th", {}, cmpPairLabel("Parameter / result", "Parameter / Ergebnis")), ...cmp.runs.map((r) => h("th", {}, h("code", {}, r.id)))];
  const paramRows = cmp.rows.map((row) => h("tr", { class: row.differs ? "compare-diff" : "" },
    h("td", {}, row.key === "budget" ? cmpPairLabel("Pairs planned", "Paare geplant") : row.label),
    ...row.values.map((val) => h("td", {}, val))));
  // Match the planned count's ungrouped integers in both languages; the
  // shared SIMULATE formatter otherwise follows the pane's legacy locale.
  const resultCountRows = [
    ["attempted", "Pairs attempted", "Paare versucht"],
    ["n", "Pairs completed", "Paare ausgewertet"],
    ["censored", "Pairs censored", "Paare zensiert"],
  ].map(([key, english, german]) => h("tr", {},
    h("td", {}, cmpPairLabel(english, german)),
    ...cmp.runs.map((r) => h("td", { class: "num" }, cmpText(r[key])))));
  const resultRowDelta = h("tr", {},
    h("td", {}, "Delta (pp) ± CI"),
    ...cmp.runs.map((r) => {
      const d = r.delta_pp !== null ? `${r.delta_pp >= 0 ? "+" : ""}${cmpNum(r.delta_pp, 1)} pp` : "–";
      const ci = Array.isArray(r.ci_pp) && r.ci_pp.length === 2
        ? ` [${cmpNum(r.ci_pp[0], 1)}, ${cmpNum(r.ci_pp[1], 1)}]`
        : "";
      return h("td", { class: "num" }, `${d}${ci}`);
    }));
  const resultRowState = h("tr", {},
    h("td", {}, cmpPairLabel("CI-adjusted", "CI-bereinigt")),
    ...cmp.runs.map((r) => h("td", {}, r.descriptive ? "Descriptive" : r.answered ? cmpPairLabel("answered", "beantwortet") : cmpPairLabel("open", "offen"))));

  const activeAxes = (state && state.axes && state.axes.length >= 2)
    ? state.axes
    : ["seats", "budget", "delta_pp"];
  const axisControls = h("div", { class: "compare-axes-controls" },
    h("span", { class: "muted" }, cmpPairLabel("Axes: ", "Achsen: ")),
    ...PARALLEL_AXES.map((ax) => {
      const checked = activeAxes.includes(ax.key);
      return h("label", { class: "compare-axis-chip" },
        h("input", {
          type: "checkbox",
          checked,
          onchange: (ev) => {
            if (!onChange || !state) return;
            const next = new Set(activeAxes);
            if (ev && ev.target && ev.target.checked) next.add(ax.key);
            else if (next.size > 2) next.delete(ax.key);
            state.axes = PARALLEL_AXES.map((p) => p.key).filter((k) => next.has(k));
            onChange();
          },
        }),
        ` ${ax.label}`);
    }));
  const svg = cmp.runs.length >= 3 || (state && state.showPlot)
    ? buildParallelCoords(items, activeAxes, { h })
    : null;

  const omitted = cmp.runs.map((run) => ({
    id: run.id,
    axes: missingPlotAxes(run, activeAxes),
  })).filter((run) => run.axes.length);
  const plotCoverage = omitted.length
    ? h("p", { class: "note compare-warning" },
      `${cmp.runs.length - omitted.length} of ${cmp.runs.length} runs plotted. Omitted because selected axis values are unknown: `,
      omitted.map((run) => `${run.id} (${run.axes.map((key) => PARALLEL_AXES.find((axis) => axis.key === key)?.label || key).join(", ")})`).join("; "),
      ". The comparison table still includes these runs.")
    : null;

  return h("div", { class: "compare-panel" },
    h("h4", { class: "mt-2" }, cmpPairLabel(`Run comparison (${cmp.runs.length} runs, SIMULATED_RESULT)`, `Lauf-Vergleich (${cmp.runs.length} Läufe, SIMULATED_RESULT)`)),
    ...(warningEl ? [warningEl] : []),
    h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, ...headerCells)),
      h("tbody", {}, ...paramRows, ...resultCountRows, resultRowDelta, resultRowState))),
    ...(svg ? [axisControls, ...(plotCoverage ? [plotCoverage] : []), svg, h("p", { class: "muted" }, "Green lines show answered comparisons. Estimate and Explore show descriptive intervals.")] : []));
}

const StudioRunCompare = {
  extractRunSummary,
  compareRuns,
  buildParallelCoords,
  renderComparePanel,
  PARALLEL_AXES,
};

if (typeof module !== "undefined") {
  module.exports = StudioRunCompare;
}
