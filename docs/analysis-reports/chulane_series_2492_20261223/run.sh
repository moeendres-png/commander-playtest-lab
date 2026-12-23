#!/bin/bash
# Repeat the series. $1 = checkout (main f68332f80, bridge built), $2 = empty output folder.
# COMMANDER_LAB_XMAGE_FULL_GAME_BRIDGE_CMD must name the bridge JAR, java 17 on PATH.
set -e
cd "$1"; P=data/decks/precons; H=docs/analysis-reports/chulane_series_2492_20261223
V=${VARIANT:-$H/variant.json}
PYTHONPATH=src python -m commander_lab.studio --data "$2" compare-decks \
  --base-deck data/decks/deckbau/chulane_current.json --variant-deck "$V" \
  --opponent $P/2026_lorehold_spirit.json --opponent $P/2024_animated_army.json \
  --opponent $P/2022_token_triumph.json --pairs 200 --look-every 20 --base-seed 61000 \
  --rotate-seats --workers 4 --series-id s-real --out "$2/result.json"
