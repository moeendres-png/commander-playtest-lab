"""Apply Model A to provisional V2c ratings (7978). Honest coverage:
U: bracket-weighted usage (owner 2026-12-12: B2 weight 0/not loaded, B3 basis
   w=1.0, B4 most important w=2.0, B5 important w=1.5; cohorts computed
   separately, never pooled, min-n gate per bracket unchanged).
   TAM EDHREC capped-list rows B3/B4/B5 (B5 potential_decks=10 -> all
   INSUFFICIENT_N, recorded, no points); Chulane EDHREC inclusion B3/B4 plus
   EDHREC B5 capped-list signal rows. Absence != 0, no signal.
   Role reference = median inclusion of same primary_role within the same
   deck+bracket (qualifying rows), fallback that bracket's median.
P: Playgroup atlas is cast-vs-library = DESCRIPTIVE_ONLY, no points; matched-winrate data absent.
Q: TAM guide votes, >=2 independent sources, context factor 0.25 (4P guides).
Output keeps H, delta, G and components separate. No price/simulation/ownership inputs.
"""
import csv, json, statistics, sys
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from external_evidence import Signal, combine

ROOT = Path.home() / "workspace/projects"
DATA = ROOT / "chatgpt-externe-daten-kuratiert-2026-12-12"
OUT = Path(__file__).parents[1] / "reports"

def load_ratings(deck):
    p = ROOT / f"bewertung-v2-korrektur-2026-12-12/reports/{deck}-provisional-v2c-4to8p.jsonl"
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()]

BRACKETS = (3, 4, 5)  # B2 weight 0: not loaded at all

def usage_map():
    u = {}
    tam = json.loads((DATA / "05-guides-bracket/tam-bracket-signals.json").read_text())
    for r in tam["rows"]:
        if r["bracket"] in BRACKETS:
            u[("tam", r["card"], r["bracket"])] = (r["num_decks"], r["potential_decks"],
                                                   f"edhrec-b{r['bracket']}-capped-list")
    with open(DATA / "06-chulane-signale/chulane_decklist_inclusion_20261112.csv") as f:
        for r in csv.DictReader(f):
            if r["source"] == "edhrec" and int(r["bracket"]) in (3, 4):
                u[("chulane", r["card_name"], int(r["bracket"]))] = (
                    int(r["decks_with_card"]), int(r["universe_decks"]),
                    f"edhrec-b{r['bracket']}-inclusion")
    with open(DATA / "06-chulane-signale/edhrec_bracket_signale_chulane.csv") as f:
        for r in csv.DictReader(f):
            if r["bracket"] == "5":
                u[("chulane", r["card_name"], 5)] = (int(r["num_decks"]),
                                                     int(r["potential_decks"]),
                                                     "edhrec-b5-capped-list")
    return u

def playgroup_map():
    p = {}
    with open(DATA / "07-playgroup/playgroup_card_atlas_signals.csv") as f:
        for r in csv.DictReader(f):
            if r["ci_95_lower_pp"] and r["winrate_when_cast_n"]:
                p[r["card_name"]] = (float(r["ci_95_lower_pp"]), float(r["ci_95_upper_pp"]),
                                     int(float(r["winrate_when_cast_n"])), int(float(r["winrate_when_in_library_n"] or 0)))
    return p

def guide_map():
    g = json.loads((DATA / "05-guides-bracket/guide-evidence-validiert.json").read_text())
    votes = defaultdict(dict)  # card -> source -> vote (one per author/source)
    for r in g["recommendations"]:
        if r["kind"] == "recommended": votes[r["canonical"]][r["source"]] = 1
        elif r["kind"] == "recommended_cut": votes[r["canonical"]][r["source"]] = -1
    return {c: dict(v) for c, v in votes.items()}

def main():
    usage, pg, guides = usage_map(), playgroup_map(), guide_map()
    summary = {}
    for deck in ("tam", "chulane"):
        rows = load_ratings(deck)
        by_role = defaultdict(list)  # (bracket, role) -> inclusions, per bracket
        for r in rows:
            for b in BRACKETS:
                u = usage.get((deck, r["name"], b))
                if u and u[1] >= 100: by_role[(b, r["primary_role"])].append(u[0] / u[1])
        bracket_med = {}
        for b in BRACKETS:
            vals = [x for (bb, _), v in by_role.items() if bb == b for x in v]
            bracket_med[b] = statistics.median(vals) if vals else 0.0
        role_ref = {k: (statistics.median(v) if len(v) >= 20 else bracket_med[k[0]])
                    for k, v in by_role.items()}  # min cohort 20, else bracket median
        out, stats = [], defaultdict(int)
        for r in rows:
            sigs = []
            for b in BRACKETS:
                u = usage.get((deck, r["name"], b))
                if u:
                    sigs.append(Signal("U", u[2], "usage-edhrec", "edhrec-decklists",
                                       payload=dict(n_with=u[0], n_decks=u[1],
                                                    p_role=role_ref.get((b, r["primary_role"]),
                                                                        bracket_med[b])),
                                       context_factor=0.5, cohort=f"B{b}",
                                       evidence_kind="inclusion"))
            p = pg.get(r["name"])
            if p:
                sigs.append(Signal("P", "playgroup-atlas", "playgroup-results", "playgroup-games",
                                   payload=dict(ci_low_pp=p[0], ci_high_pp=p[1], n_cast=p[2], n_library=p[3]),
                                   context_factor=0.25, evidence_kind="cast_vs_library"))
            if deck == "tam" and r["name"] in guides:
                sigs.append(Signal("Q", "tam-guides", "guide-votes", "guide-authors",
                                   payload=dict(votes=guides[r["name"]], table_fit=1.0),
                                   context_factor=0.25, evidence_kind="guide"))
            res = combine(float(r["H"]), sigs)
            for key, c in res["components"].items():
                stats[f"{key.rsplit(':', 1)[0]}_{c['status']}"] += 1
            stats[res["status"]] += 1
            out.append(dict(deck=deck, name=r["name"], oracle_id=r["oracle_id"],
                            primary_role=r["primary_role"], H=res["H"], delta=res["delta"], G=res["G"],
                            status=res["status"], components=res["components"],
                            bracket_weights=res["bracket_weights"],
                            family_aggregates=res["family_aggregates"],
                            qualifying_families=res["qualifying_families"],
                            missing_families=res["missing_families"],
                            calibration=res["calibration"], production=res["production"],
                            dropped_duplicate_sources=res["dropped_duplicate_sources"],
                            model="DECK-FIT-SCORE-RESEARCH-V3",
                            note="H blind unchanged; delta/G separate; provisional, gates NOT PASSED"))
        (OUT / f"{deck}-model-a.jsonl").write_text("\n".join(json.dumps(x) for x in out) + "\n")
        deltas = [x["delta"] for x in out]
        summary[deck] = dict(rows=len(out), stats=dict(stats),
                             delta_nonzero=sum(1 for d in deltas if d != 0),
                             delta_min=min(deltas), delta_max=max(deltas),
                             delta_mean=round(statistics.mean(deltas), 4))
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))

if __name__ == "__main__":
    main()
