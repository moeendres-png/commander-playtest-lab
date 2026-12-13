#!/usr/bin/env python3
"""Fill a dispatch prompt template for one session from dispatch-queue-57.json.

Usage:
  fill_prompt.py --session-key tam-preflight-cards-B \
      --session-id <coordinator-assigned> --packet-id <id> \
      --packet-sha256 <64-hex> [--variant main|ghol]

Prints the filled prompt text only. Refuses unknown session keys, malformed
packet hashes, and any leftover placeholder. Contains no cards or scores.
"""
import argparse, json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

def extract_prompt(dispatch_text: str, variant: str) -> str:
    heading = "## Sitzungs-Prompt G_hol" if variant == "ghol" else "## Sitzungs-Prompt Hauptlauf"
    start = dispatch_text.index(heading)
    block = dispatch_text.index("```text", start) + len("```text")
    end = dispatch_text.index("```", block)
    return dispatch_text[block:end].strip("\n")

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--session-key", required=True)
    ap.add_argument("--session-id", required=True)
    ap.add_argument("--packet-id", required=True)
    ap.add_argument("--packet-sha256", required=True)
    ap.add_argument("--variant", choices=["main", "ghol"], default=None)
    args = ap.parse_args()
    if not re.fullmatch(r"[0-9a-f]{64}", args.packet_sha256):
        print("ERROR: packet-sha256 must be 64 lowercase hex", file=sys.stderr); return 2
    queue = json.loads((HERE / "dispatch-queue-57.json").read_text(encoding="utf-8"))
    entry = next((s for s in queue["sessions"] if s["session_key"] == args.session_key), None)
    if entry is None:
        print(f"ERROR: unknown session_key {args.session_key}", file=sys.stderr); return 2
    variant = args.variant or entry["prompt_variant"]
    if variant != entry["prompt_variant"]:
        print(f"ERROR: variant {variant} != queue variant {entry['prompt_variant']}", file=sys.stderr); return 2
    text = (HERE / entry["dispatch_file"]).read_text(encoding="utf-8")
    prompt = extract_prompt(text, variant)
    values = {
        "{{SESSION_KEY}}": entry["session_key"], "{{SESSION_ID}}": args.session_id,
        "{{RATER_ID}}": entry["slot"], "{{FAMILY}}": entry["family"],
        "{{PACKET_ID}}": args.packet_id, "{{PACKET_SHA256}}": args.packet_sha256,
        "{{KIND}}": entry["kind"], "{{N_ITEMS}}": str(entry["n_items"]),
    }
    for k, v in values.items():
        prompt = prompt.replace(k, v)
    if "{{" in prompt:
        print("ERROR: unfilled placeholder remains", file=sys.stderr); return 2
    print(prompt)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
