"""Regression tests for Studio UI polish & migration progress (Refs #2100).

Covers:
- Point 4: Tierliste ``#understanding-hint`` is rendered as a collapsible ``<details>`` collapsed
  by default with a concise one-line ``<summary>`` while preserving full provenance/spread/audit
  text in ``.understanding-hint-body``.
- Point 5: Deckbau workbench mode labels remain visible down to ``1180px`` (not hidden at
  ``1599px``) and the active mode button uses high-contrast ``--accent`` / ``--accent-fg``.
- Point 6: Deck-Browser filter labels do not wrap across lines (``white-space:nowrap`` on
  ``#top label``); Tokens ``.summary-bar`` has flex layout with spacing; Analyse tab rail stacks
  vertically with ``flex-direction: column`` and compact ``.hud-banner`` height cap.
- Point 7: Header ``#brand`` stacks above ``body.build-studio #top`` (``z-index: 40 > 30``) so
  ``#shell-pop`` is never clipped on Deckbau; ``.shell-status`` shows a dropdown caret; and
  ``ui.js`` renders a plain-language ``BRIDGE_AHEAD_OF_QUALIFICATION`` explanation in both DE/EN.
- Point 8: ``StudioStore.open`` prints migration & backup progress lines to ``stderr`` (never
  ``stdout``) when migrating an older schema version, and emits nothing on current/fresh stores.
"""

from __future__ import annotations

import json
import re
import sqlite3
import subprocess
from pathlib import Path

import pytest

import commander_lab.studio  # noqa: F401 - registers mandatory migration backup hook
from commander_lab.studio.store import DATABASE_NAME, SCHEMA_VERSION, StudioStore
from tests.unit.test_studio_static_guards import STATIC, _node_json, _tier_locale_prelude


def _extract_media_block(css: str, query: str) -> str:
    """Return the combined body text of every ``@media (<query>)`` block in ``css``."""
    bodies: list[str] = []
    pattern = re.compile(rf"@media\s*\(\s*{re.escape(query)}\s*\)\s*\{{")
    for match in pattern.finditer(css):
        depth = 1
        index = match.end()
        while index < len(css) and depth > 0:
            if css[index] == "{":
                depth += 1
            elif css[index] == "}":
                depth -= 1
            index += 1
        bodies.append(css[match.end() : index - 1])
    return "\n".join(bodies)


def _node_eval_ui_bridge_status(
    *,
    lang: str,
    status_payload: dict[str, object],
) -> dict[str, object]:
    """Execute real ``ui.js`` ``mountBar`` / ``showBridgeStatus`` in Node against a minimal DOM."""
    ui_js_path = (STATIC / "ui.js").resolve()
    script = f"""
const fs = require("fs");
const vm = require("vm");

class FakeNode {{}}

function makeEl(tag) {{
  const node = Object.assign(new FakeNode(), {{
    nodeType: 1,
    tagName: String(tag).toUpperCase(),
    attrs: {{}},
    className: "",
    id: "",
    title: "",
    hidden: false,
    textContent: "",
    children: [],
    dataset: {{}},
    listeners: {{}},
    classList: {{
      _set: new Set(),
      add(...xs) {{ xs.forEach((x) => this._set.add(x)); }},
      remove(...xs) {{ xs.forEach((x) => this._set.delete(x)); }},
      toggle(x, f) {{ if (f === undefined ? !this._set.has(x) : f) this._set.add(x); else this._set.delete(x); }},
      contains(x) {{ return this._set.has(x); }},
    }},
    setAttribute(k, v) {{
      this.attrs[k] = String(v);
      if (k === "id") this.id = String(v);
      if (k === "class") this.className = String(v);
      if (k === "title") this.title = String(v);
    }},
    getAttribute(k) {{ return Object.prototype.hasOwnProperty.call(this.attrs, k) ? this.attrs[k] : null; }},
    removeAttribute(k) {{ delete this.attrs[k]; }},
    addEventListener(ev, fn) {{ (this.listeners[ev] = this.listeners[ev] || []).push(fn); }},
    append(...items) {{
      for (const item of items) {{
        if (item === null || item === undefined) continue;
        this.children.push(typeof item === "object" ? item : Object.assign(new FakeNode(), {{ nodeType: 3, textContent: String(item) }}));
      }}
    }},
    appendChild(item) {{ this.append(item); return item; }},
    prepend(...items) {{
      const wrapped = items.filter((i) => i !== null && i !== undefined)
        .map((i) => (typeof i === "object" ? i : Object.assign(new FakeNode(), {{ nodeType: 3, textContent: String(i) }})));
      this.children.unshift(...wrapped);
    }},
    replaceChildren(...items) {{
      this.children = [];
      this.append(...items);
    }},
    contains() {{ return false; }},
    focus() {{}},
    querySelectorAll() {{ return []; }},
  }});
  return node;
}}

function findById(root, id) {{
  if (!root || typeof root !== "object") return null;
  if (root.id === id) return root;
  for (const child of root.children || []) {{
    const hit = findById(child, id);
    if (hit) return hit;
  }}
  return null;
}}

function collectText(node) {{
  if (!node) return "";
  if (typeof node === "string") return node;
  if (node.nodeType === 3) return node.textContent || "";
  if (node.children && node.children.length) return node.children.map(collectText).join("");
  return node.textContent || "";
}}

const body = makeEl("body");
const brand = makeEl("div");
brand.setAttribute("id", "brand");
const statusWrap = makeEl("div");
statusWrap.setAttribute("class", "shell-status-wrap");
const statusBtnEl = makeEl("button");
statusBtnEl.setAttribute("id", "shell-status");
const statusTextEl = makeEl("span");
statusTextEl.setAttribute("id", "shell-status-text");
statusBtnEl.append(statusTextEl);
const popEl = makeEl("div");
popEl.setAttribute("id", "shell-pop");
popEl.hidden = true;
const popBridgeText = makeEl("div");
popBridgeText.setAttribute("id", "shell-pop-bridge-text");
popEl.append(popBridgeText);
statusWrap.append(statusBtnEl, popEl);
brand.append(statusWrap);
body.append(brand);

const head = makeEl("head");
const documentElement = makeEl("html");
documentElement.lang = {json.dumps(lang)};
const domListeners = {{}};
const storage = new Map([["studio.lang", {json.dumps(lang)}]]);
const statusPayload = {json.dumps(status_payload)};

const sandbox = {{
  console,
  URLSearchParams,
  Intl,
  setTimeout,
  clearTimeout,
  Node: FakeNode,
  document: {{
    body,
    head,
    documentElement,
    title: "Studio",
    createElement: makeEl,
    createTextNode: (t) => Object.assign(new FakeNode(), {{ nodeType: 3, textContent: String(t) }}),
    getElementById: (id) => findById(body, id),
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener(ev, fn) {{ (domListeners[ev] = domListeners[ev] || []).push(fn); }},
  }},
  window: {{
    location: {{ pathname: "/", search: "", hash: "" }},
    matchMedia: () => ({{ matches: false, addEventListener() {{}} }}),
    addEventListener() {{}},
    dispatchEvent() {{}},
  }},
  localStorage: {{
    getItem: (k) => (storage.has(k) ? storage.get(k) : null),
    setItem: (k, v) => storage.set(k, String(v)),
    removeItem: (k) => storage.delete(k),
  }},
  MutationObserver: class {{ observe() {{}} }},
  CustomEvent: class {{ constructor(type, init) {{ this.type = type; this.detail = init && init.detail; }} }},
  fetch: async () => ({{
    ok: true,
    status: 200,
    headers: {{ get: () => "application/json" }},
    json: async () => statusPayload,
    text: async () => JSON.stringify(statusPayload),
  }}),
}};
sandbox.globalThis = sandbox;
sandbox.location = sandbox.window.location;

const code = fs.readFileSync({json.dumps(str(ui_js_path))}, "utf8");
vm.runInNewContext(code, sandbox);

(async () => {{
  for (const fn of domListeners.DOMContentLoaded || []) fn();
  await new Promise((r) => setTimeout(r, 25));
  const pill = findById(body, "bridge-qualification-pill");
  const detail = findById(body, "shell-pop-bridge-text");
  const statusBtn = findById(body, "shell-status");
  console.log(JSON.stringify({{
    pillTitle: pill ? pill.title : null,
    pillText: pill ? collectText(pill) : null,
    detailText: detail ? collectText(detail) : null,
    tone: statusBtn ? statusBtn.getAttribute("data-tone") : null,
  }}));
}})();
"""
    completed = subprocess.run(
        ["node", "-e", script],
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    )
    return json.loads(completed.stdout)


# ---------- Point 4: Tierliste collapsible understanding hint ----------


def test_tierliste_understanding_hint_renders_collapsed_details_preserving_provenance() -> None:
    """``understandingHint()`` renders a collapsed ``<details>`` with concise ``<summary>`` and
    preserves all provenance/ratings/spread/audit details inside ``.understanding-hint-body``."""
    tierliste_js = (STATIC / "tierliste.js").read_text(encoding="utf-8")
    zahl_js = (STATIC / "zahl.js").read_text(encoding="utf-8")
    const_start = tierliste_js.index("const UNDERSTANDING_NAME =")
    const_end = tierliste_js.index("const SORTS =", const_start)
    fn_start = tierliste_js.index("function understandingField()")
    fn_end = tierliste_js.index("// ---------- pool view", fn_start)
    understanding_block = tierliste_js[const_start:const_end] + "\n" + tierliste_js[fn_start:fn_end]

    script = f"""
const StudioUI = {{
  num: (n, d = 0) => (n === null || n === undefined ? "unbekannt" : Number(n).toFixed(d)),
  numFlex: (n, d = 1) => (n === null || n === undefined ? "unbekannt" : Number(n).toFixed(d)),
}};
const nf = (value) => StudioUI.num(value, 0);
{zahl_js}
const state = {{
  view: "pool",
  strength: {{ status: "ready", result: null }},
}};
function h(tag, attrs, ...children) {{
  return {{
    tag,
    attrs: attrs || {{}},
    children: children.flat().filter((c) => c !== null && c !== undefined && c !== false),
  }};
}}
function textOf(node) {{
  if (typeof node === "string") return node;
  if (!node || !node.children) return "";
  return node.children.map(textOf).join("");
}}
{_tier_locale_prelude(tierliste_js)}
{understanding_block}

// Positive case: available field with full provenance
state.strength.result = {{
  kartenverstaendnis: {{
    verfuegbar: true,
    n_bewertet: 922,
    n_gesamt: 927,
    herkunft: {{}},
    zahlen: [
      {{
        id: "kartenverstaendnis:c1",
        bezeichnung: "Kartenverständnis (H)",
        wert: 72,
        einheit: "Punkte",
        klasse: "URTEIL",
        quelle: "rubric_v2_test_source",
        kohorte: "Chulane-Pool",
      }},
    ],
    streuung: {{
      kurz: "±8",
      text: "mindestens ±8 Punkte (1\u03c3)",
      baender: [{{ ab: 0, bis: 100, kurz: "±8", geschaetzt: false }}],
      quellen: [{{ name: "Drift", kurzname: "Drift", n: 49, N: 922, gemessen: true }}],
    }},
    bewertungen: {{
      verfuegbar: true,
      n_mittel: 300,
      N: 922,
      n_abweichung: 12,
      schwelle_abweichung: 15,
      laeufe: [{{ lauf: "Lauf 1", n: 922, N: 922 }}],
      text: "Mittel aus 2 Läufen",
      quelle: "second_run_source",
    }},
    pruefer_zweifel: {{
      verfuegbar: true,
      n_zugeordnet: 20,
      n_markiert: 22,
      n_im_pool: 19,
      n_unter_rauschgate: 4,
      pruefbasis: {{ n: 200, N: 922, text: "Prüfbasis-Text" }},
      quelle: "audit_source",
    }},
    laender_skala: {{ n_laender: 55, n_t_null: 55, text: "Länder-Skala-Text", quelle: "land_src" }},
  }},
}};
const available = understandingHint();

// Negative control 1: field absent -> empty array
state.strength.result = {{}};
const absent = understandingHint();

// Negative control 2: field unavailable -> plain hint div explaining why
state.strength.result = {{
  kartenverstaendnis: {{ verfuegbar: false, grund: "Datensatz fehlt" }},
}};
const unavailable = understandingHint();

console.log(JSON.stringify({{
  availableCount: available.length,
  tag: available[0].tag,
  id: available[0].attrs.id,
  openAttr: Object.prototype.hasOwnProperty.call(available[0].attrs, "open"),
  summaryTag: available[0].children[0].tag,
  summaryText: textOf(available[0].children[0]),
  bodyTag: available[0].children[1].tag,
  bodyClass: available[0].children[1].attrs.class,
  bodyText: textOf(available[0].children[1]),
  absentCount: absent.length,
  unavailableTag: unavailable[0].tag,
  unavailableText: textOf(unavailable[0]),
}}));
"""
    result = _node_json(script)
    assert result["availableCount"] == 1
    assert result["tag"] == "details"
    assert result["id"] == "understanding-hint"
    assert result["openAttr"] is False  # collapsed by default
    assert result["summaryTag"] == "summary"
    assert "Card Understanding (Model Judgment):" in result["summaryText"]
    assert "922 of 927 cards rated" in result["summaryText"]
    assert "not strength, a tier, or a rank" in result["summaryText"]
    assert result["bodyTag"] == "div"
    assert result["bodyClass"] == "understanding-hint-body"
    assert "Source: rubric_v2_test_source" in result["bodyText"]
    assert "Cohort: Chulane-Pool" in result["bodyText"]
    assert "Spread at least ±8 points" in result["bodyText"]
    assert "Reviewer model uncertainty: 20 of 22 matched" in result["bodyText"]
    assert "Land scale: 55 lands" in result["bodyText"]
    assert "Not validated against game outcomes" in result["bodyText"]
    # Negative controls
    assert result["absentCount"] == 0
    assert result["unavailableTag"] == "div"
    # The UI label is English; the unrecognized archived reason is not rewritten.
    assert (
        result["unavailableText"]
        == "Card Understanding (Model Judgment) unavailable: Datensatz fehlt."
    )

    tierliste_css = (STATIC / "tierliste.css").read_text(encoding="utf-8")
    assert "#understanding-hint>summary{" in tierliste_css
    assert "#understanding-hint .understanding-hint-body{" in tierliste_css


# ---------- Point 5 & 6: CSS workbench clarity and cosmetics ----------


def test_workbench_mode_labels_visible_on_laptop_widths_and_high_contrast_active_pill() -> None:
    """Point 5: mode labels hide only at ``<=1180px``, not ``<=1599px``, and active pill uses
    high-contrast ``--accent`` / ``--accent-fg``."""
    css = (STATIC / "workbench.css").read_text(encoding="utf-8")
    mq_1599 = _extract_media_block(css, "max-width: 1599px")
    mq_1180 = _extract_media_block(css, "max-width: 1180px")

    assert ".wb-modes .wb-label" not in mq_1599
    assert "#quick-add-open kbd" in mq_1599
    assert ".wb-modes .wb-label" in mq_1180

    active_match = re.search(
        r"body\.build-studio\s+\.wb-modes\s+button\.on\s*\{([^}]*)\}",
        css,
        re.DOTALL,
    )
    assert active_match is not None
    active_rule = active_match.group(1)
    assert "background: var(--accent)" in active_rule
    assert "color: var(--accent-fg)" in active_rule


def test_cosmetic_fixes_deck_browser_label_tokens_summary_bar_and_analyze_rail() -> None:
    """Point 6: (6a) filter labels stay single-line on desktop and wrap at <=480px in cascade
    order, (6b) Tokens ``.summary-bar`` has flex spacing, (6c) Analyse rail stacks vertically with
    compact HUD banner, and <=1400px compacts Deckbau ``#top`` after base rules."""
    base_css = (STATIC / "base.css").read_text(encoding="utf-8")
    app_css = (STATIC / "app.css").read_text(encoding="utf-8")
    workbench_css = (STATIC / "workbench.css").read_text(encoding="utf-8")

    # 6a: #top label stays on one line on desktop, wraps on very narrow mobile (<=480px) via a
    # rule placed AFTER the base #top label rule in cascade order; flex-wrap:nowrap at >=1181px is
    # scoped to body.build-studio so multi-filter pages like Deck-Browser wrap cleanly.
    base_label_match = re.search(r"#top label\{[^}]*white-space:nowrap", base_css)
    mobile_label_match = re.search(
        r"@media\s*\(max-width:480px\)\{[^}]*#top label\{white-space:normal\}",
        base_css,
    )
    assert base_label_match is not None
    assert mobile_label_match is not None
    assert mobile_label_match.start() > base_label_match.start()

    mq_1181 = _extract_media_block(app_css, "min-width:1181px")
    assert "body.build-studio #top{flex-wrap:nowrap" in mq_1181
    assert re.search(r"(?<!build-studio )#top\{flex-wrap:nowrap", mq_1181) is None

    # Deckbau <=1400px compaction comes AFTER base #quick-add-open.top-search so 1181-1400px fits
    base_search_match = re.search(
        r"body\.build-studio\s+#quick-add-open\.top-search\s*\{", workbench_css
    )
    compact_1400_match = re.search(
        r"@media\s*\(max-width:\s*1400px\)\s*\{[^}]*body\.build-studio\s+#top\s*\{",
        workbench_css,
        re.DOTALL,
    )
    assert base_search_match is not None and compact_1400_match is not None
    assert compact_1400_match.start() > base_search_match.start()
    mq_1400 = _extract_media_block(workbench_css, "max-width: 1400px")
    assert "min-width: 0" in mq_1400

    # 6b: Tokens summary bar has flex layout and gap
    summary_match = re.search(r"\.summary-bar\{([^}]*)\}", app_css)
    assert summary_match is not None
    assert "display:flex" in summary_match.group(1)
    assert "gap:" in summary_match.group(1)

    # 6c: Analyse #deck-tabs stacks vertically with uniform group width (row on <=900px) and
    # .hud-banner is capped
    tabs_match = re.search(
        r"body\.build-studio\.wb-mode-analyze\s+#deck-tabs\s*\{([^}]*)\}",
        workbench_css,
        re.DOTALL,
    )
    assert tabs_match is not None
    assert "flex-direction: column" in tabs_match.group(1)
    assert "flex-wrap: nowrap" in tabs_match.group(1)
    assert "align-items: stretch" in tabs_match.group(1)

    hud_match = re.search(
        r"body\.build-studio\.wb-mode-analyze\s+#deck-hud\s+\.hud-banner\s*\{([^}]*)\}",
        workbench_css,
        re.DOTALL,
    )
    assert hud_match is not None
    assert "max-height: 148px" in hud_match.group(1)

    mq_900 = _extract_media_block(workbench_css, "max-width: 900px")
    assert "flex-direction: row" in mq_900


# ---------- Point 7: Header status popover stacking, caret & plain-language explanation ----------


def test_shell_header_stacks_above_build_topbar_and_below_modals() -> None:
    """``#brand`` sits above ``body.build-studio #top`` so ``#shell-pop`` is never clipped, while
    remaining strictly below ``#preview`` and ``#modal`` (both base and Tierliste drawer)."""
    base_css = (STATIC / "base.css").read_text(encoding="utf-8")
    app_css = (STATIC / "app.css").read_text(encoding="utf-8")
    tierliste_css = (STATIC / "tierliste.css").read_text(encoding="utf-8")
    workbench_css = (STATIC / "workbench.css").read_text(encoding="utf-8")

    brand_z = re.search(r"#brand\{[^}]*z-index:(\d+)", base_css)
    modal_base_z = re.search(r"#modal\{[^}]*z-index:(\d+)", base_css)
    modal_tier_z = re.search(r"#modal\{[^}]*z-index:(\d+)", tierliste_css)
    preview_z = re.search(r"#preview\{[^}]*z-index:(\d+)", app_css)
    top_z = re.search(
        r"body\.build-studio\s+#top\s*\{[^}]*z-index:\s*(\d+)",
        workbench_css,
        re.DOTALL,
    )
    assert all(m is not None for m in (brand_z, modal_base_z, modal_tier_z, preview_z, top_z))
    assert brand_z and modal_base_z and modal_tier_z and preview_z and top_z
    bz = int(brand_z.group(1))
    assert int(top_z.group(1)) < bz < int(preview_z.group(1))
    assert bz < int(modal_base_z.group(1))
    assert bz < int(modal_tier_z.group(1))
    assert '.shell-status::after{content:"▾"' in base_css


@pytest.mark.parametrize(
    ("lang", "expected_snippet"),
    [
        ("de", "SIMULATED_RESULT"),
        ("de", "versiegelten Qualifikations-Epoche"),
        ("en", "SIMULATED_RESULT"),
        ("en", "ahead of the sealed qualification epoch"),
    ],
)
def test_ui_bridge_ahead_of_qualification_surfaces_plain_language_explanation(
    lang: str, expected_snippet: str
) -> None:
    """``BRIDGE_AHEAD_OF_QUALIFICATION`` renders a plain-language explanation in tooltip and
    popover detail in both German and English."""
    out = _node_eval_ui_bridge_status(
        lang=lang,
        status_payload={
            "bridge_qualification": {
                "status": "BRIDGE_AHEAD_OF_QUALIFICATION",
                "reason": "Bridge JAR differs from sealed epoch",
                "sealed_epoch": "2026-11-15",
            }
        },
    )
    assert out["tone"] == "warn"
    assert expected_snippet in str(out["pillTitle"])
    assert expected_snippet in str(out["detailText"])
    assert "BRIDGE_AHEAD_OF_QUALIFICATION" in str(out["detailText"])


def test_ui_bridge_sealed_epoch_does_not_show_ahead_explanation() -> None:
    """Negative control: ``ALIGNED_WITH_SEALED_EPOCH`` renders good tone without ahead warning."""
    out = _node_eval_ui_bridge_status(
        lang="de",
        status_payload={
            "bridge_qualification": {
                "status": "ALIGNED_WITH_SEALED_EPOCH",
                "reason": "",
                "sealed_epoch": "2026-11-15",
            }
        },
    )
    assert out["tone"] == "good"
    assert "SIMULATED_RESULT" not in str(out["detailText"])
    assert "versiegelt" in str(out["pillText"])


# ---------- Point 8: Schema migration progress output on stderr ----------


def test_schema_migration_emits_stderr_progress_and_keeps_stdout_clean(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Opening an older schema store prints backup + migration progress to ``stderr`` only,
    while fresh, in-memory, or already-current stores emit nothing and a failed backup fails
    closed without printing completion."""
    import commander_lab.studio.store as store_mod

    # Negative control 1: in-memory store produces no migration progress output.
    mem = StudioStore.in_memory()
    mem.close()
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""

    # Negative control 2: brand-new file store produces no migration progress output.
    store_dir = tmp_path / "studio-store"
    fresh = StudioStore.open(store_dir)
    fresh.close()
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""

    # Negative control 3: reopening an already-current store produces no migration progress.
    reopened = StudioStore.open(store_dir)
    reopened.close()
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == ""

    # Downgrade schema_version to SCHEMA_VERSION - 1 to simulate an older Studio store on startup.
    old_version = SCHEMA_VERSION - 1
    db_path = store_dir / DATABASE_NAME
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("UPDATE meta SET value = ? WHERE key = 'schema_version'", (str(old_version),))
        conn.commit()
    finally:
        conn.close()

    # Negative control 4: failing backup fails closed and never emits completion.
    def _boom(_dir: Path, _ver: int) -> None:
        raise OSError("disk full during backup")

    with monkeypatch.context() as mp:
        mp.setattr(store_mod, "_migration_backup", _boom)
        with pytest.raises(OSError, match="disk full during backup"):
            StudioStore.open(store_dir)
    failed_capture = capsys.readouterr()
    assert failed_capture.out == ""
    assert "erstelle Sicherung" in failed_capture.err
    assert "abgeschlossen" not in failed_capture.err

    # Positive case: real backup + migration emits all 3 progress lines on stderr, none on stdout.
    migrated = StudioStore.open(store_dir)
    try:
        row = migrated.connection.execute(
            "SELECT value FROM meta WHERE key = 'schema_version'"
        ).fetchone()
        assert row is not None and int(row["value"]) == SCHEMA_VERSION
    finally:
        migrated.close()

    captured = capsys.readouterr()
    assert captured.out == ""
    lines = [line.strip() for line in captured.err.splitlines() if line.strip()]
    assert len(lines) == 3
    assert f"v{old_version} -> v{SCHEMA_VERSION}" in lines[0]
    assert "erstelle Sicherung" in lines[0]
    assert f"aktualisiere Schema auf v{SCHEMA_VERSION}" in lines[1]
    assert f"v{old_version} -> v{SCHEMA_VERSION} abgeschlossen" in lines[2]
