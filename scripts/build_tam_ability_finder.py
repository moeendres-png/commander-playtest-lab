"""Generate an offline printed-ability finder from a scoped Oracle card JSONL snapshot."""

import argparse
import base64
import hashlib
import json
import re
from datetime import date
from html import escape
from pathlib import Path

_LOYALTY = re.compile(r"^(0|[+\N{MINUS SIGN}-](?:[0-9]+|X)):")
_STYLE = """
:root { color-scheme: light dark; font: 1rem/1.5 system-ui, sans-serif; }
body { margin: 0 auto; max-width: 62rem; padding: 1rem; }
h1 { margin-block-end: .25rem; line-height: 1.15; }
.scope { margin-block-start: 0; }
details { margin-block: 1rem; }
code { overflow-wrap: anywhere; }
fieldset { display: flex; flex-wrap: wrap; align-items: end; gap: .75rem; border-radius: .5rem; }
fieldset label { display: grid; gap: .25rem; }
fieldset label:first-of-type { flex: 1 1 15rem; }
input, select { font: inherit; padding: .35rem; min-width: 0; }
[hidden] { display: none !important; }
table { width: 100%; border-collapse: collapse; table-layout: fixed; }
th, td { padding: .5rem; text-align: start; vertical-align: top; overflow-wrap: anywhere; }
thead { border-block-end: 2px solid GrayText; }
thead th:first-child { width: 30%; }
tbody tr:nth-child(odd) { background: color-mix(in srgb, CanvasText 6%, Canvas); }
[data-text] { white-space: pre-wrap; }
"""
_SCRIPT = """
(() => {
  const panel = document.getElementById("finder");
  const search = document.getElementById("ability-search");
  const prefix = document.getElementById("ability-prefix");
  const status = document.getElementById("ability-count");
  const empty = document.getElementById("ability-empty");
  const rows = Array.from(document.querySelectorAll("tbody tr"), row => ({
    row,
    name: row.querySelector("th").textContent.toLowerCase(),
    text: row.querySelector("td").textContent.toLowerCase(),
  }));
  function filter() {
    const phrase = search.value.trim().toLowerCase();
    let matches = 0;
    for (const {row, name, text} of rows) {
      const shown = (!prefix.value || row.dataset.prefix === prefix.value)
        && (name.includes(phrase) || text.includes(phrase));
      row.hidden = !shown;
      if (shown) matches += 1;
    }
    status.textContent = matches + " of " + rows.length + " indexed ability lines";
    empty.hidden = matches !== 0;
  }
  search.addEventListener("input", filter);
  prefix.addEventListener("change", filter);
  panel.hidden = false;
  filter();
})();
"""


def _text(record: dict[str, object], key: str, *, empty: bool = False) -> str:
    value = record.get(key)
    if (
        not isinstance(value, str)
        or (not value.strip() and not empty)
        or "\0" in value
        or "\r" in value
    ):
        raise ValueError(f"{key} must be a valid string")
    return value


def _unique_pairs(pairs: list[tuple[str, object]]) -> dict[str, object]:
    record: dict[str, object] = {}
    for key, value in pairs:
        if key in record:
            raise ValueError("duplicate JSON field")
        record[key] = value
    return record


def _reject_constant(_value: str) -> object:
    raise ValueError("non-JSON value")


def _read_cards(raw: bytes) -> tuple[int, int, list[tuple[str, str, str]]]:
    seen: set[str] = set()
    rows: list[tuple[str, str, str]] = []
    face_count = 0
    for line_number, line in enumerate(raw.decode("utf-8").removesuffix("\n").split("\n"), 1):
        try:
            card = json.loads(
                line, object_pairs_hook=_unique_pairs, parse_constant=_reject_constant
            )
            if not isinstance(card, dict) or card.get("object") != "card":
                raise ValueError("expected an Oracle card object")
            oracle_id = _text(card, "oracle_id")
            if oracle_id in seen:
                raise ValueError("duplicate Oracle ID")
            seen.add(oracle_id)
            _text(card, "name")
            top_type = _text(card, "type_line")
            faces = card.get("card_faces", [card])
            if (
                not isinstance(faces, list)
                or not faces
                or ("//" in top_type and "card_faces" not in card)
            ):
                raise ValueError("expected individual card faces")
            for face in faces:
                if not isinstance(face, dict):
                    raise ValueError("expected a card face object")
                name = _text(face, "name")
                card_type = _text(face, "type_line")
                if "Planeswalker" not in card_type.partition("—")[0].split():
                    continue
                text = _text(face, "oracle_text", empty=True)
                face_count += 1
                for ability in text.split("\n"):
                    match = _LOYALTY.match(ability)
                    if match:
                        sign = match[1][0]
                        prefix = {"+": "plus", "0": "zero"}.get(sign, "minus")
                        rows.append((name, prefix, ability))
        except (ValueError, RecursionError) as error:
            reason = str(error) if type(error) is ValueError else "invalid JSON"
            raise ValueError(f"line {line_number}: {reason}") from None
    return len(seen), face_count, sorted(rows, key=lambda row: row[0].casefold())


def _csp_hash(text: str) -> str:
    return base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode("ascii")


def _page(raw: bytes, stamp: date | None) -> str:
    cards, faces, abilities = _read_cards(raw)
    rows = "\n".join(
        f'<tr data-prefix="{prefix}"><th scope="row">{escape(name)}</th>'
        f"<td data-text>{escape(text)}</td></tr>"
        for name, prefix, text in abilities
    )
    hidden_empty = " hidden" if abilities else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{_csp_hash(_SCRIPT)}'; style-src 'sha256-{_csp_hash(_STYLE)}'; base-uri 'none'; form-action 'none'">
<title>TAM Planeswalker Ability Finder</title>
<style>{_STYLE}</style>
</head>
<body>
<main>
<h1>TAM Planeswalker Ability Finder</h1>
<p class="scope">Search printed loyalty ability lines by Planeswalker face. This offline snapshot is
not a complete card catalog. A nonmatch is not evidence that an ability does not exist. Text only:
no playability or legality checks.</p>
<details>
<summary>Source and scope</summary>
<p>Caller-provided Oracle JSONL. Snapshot date: {stamp or "not supplied"}.
{faces} Planeswalker faces in {cards} input card records.
SHA-256 of input: <code>{hashlib.sha256(raw).hexdigest()}</code>.</p>
</details>
<fieldset id="finder" hidden>
<legend>Filter abilities</legend>
<label for="ability-search">Face name or ability text
<input type="search" id="ability-search" placeholder="e.g. draw a card"></label>
<label for="ability-prefix">Printed loyalty prefix
<select id="ability-prefix">
<option value="">Any prefix</option>
<option value="plus">Starts with +</option>
<option value="minus">Starts with &#8722; or -</option>
<option value="zero">0</option>
</select></label>
</fieldset>
<noscript><p>Filters require JavaScript. All indexed ability lines are shown below.</p></noscript>
<p id="ability-count" role="status" aria-live="polite" aria-atomic="true">{len(abilities)} of {len(abilities)} indexed ability lines</p>
<p id="ability-empty"{hidden_empty}>No matching ability lines.</p>
<table aria-label="Printed loyalty abilities"><thead><tr>
<th scope="col">Planeswalker face</th><th scope="col">Printed ability</th>
</tr></thead><tbody>
{rows}
</tbody></table>
</main>
<script>{_SCRIPT}</script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="scoped Oracle cards JSONL (UTF-8)")
    parser.add_argument("output", type=Path, help="new standalone HTML file")
    parser.add_argument("--snapshot-date", type=date.fromisoformat, help="source date (YYYY-MM-DD)")
    args = parser.parse_args()
    try:
        page = _page(args.input.read_bytes(), args.snapshot_date).encode("utf-8")
        with args.output.open("xb") as target:
            target.write(page)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    main()
