#!/usr/bin/env python3
# ruff: noqa -- provenance script pinned as delivered in manifest-v2c.json; not production code, absolute local input paths are part of the record
# fmt: off
"""Corrected provisional V2 ratings (4-8P) from existing single-rater waves.

Honest scope: NOT a fresh blind rating of 7978 cards and NOT calibrated.
Base H/components are preserved with provenance; this layer fixes documented
semantic statements, rates the 7 former HOLD_RULES rows individually from
rule facts, and adds a transparent 4-8P table-context correction/sensitivity.
No usage, price or simulation data is used. Unknown is never encoded as 0:
every row is either rated with confidence/uncertainty or would stay null.
"""
import json, glob, re, math, hashlib, collections, zipfile, statistics, os, shutil

BASE = "/home/hatch/workspace/projects/bewertung-v2-run-2026-12-12"
OUT = "/home/hatch/workspace/projects/bewertung-v2-korrektur-2026-12-12"
os.makedirs(f"{OUT}/waves", exist_ok=True)
os.makedirs(f"{OUT}/reports", exist_ok=True)

cards = {}
for p in glob.glob(BASE + "/compact/*.json"):
    d = json.load(open(p))
    for c in d["cards"]:
        cards[(d["deck"], c["oracle_id"])] = c

# --- audit decisions (212) + second review overrides (88) ---
audit = {}
with zipfile.ZipFile("/home/hatch/workspace/projects/v2-freeze-audit-paket-2026-12-12.zip") as f:
    for l in f.read("v2-freeze-2026-12-12/semantik/entscheidungen.jsonl").decode().splitlines():
        if l.strip():
            r = json.loads(l)
            audit[(r["deck"], r["oracle_id"])] = {
                "verdict": r["verdict"], "code": r.get("class_code"),
                "note": r.get("note"), "source": "semantik-entscheidungen-212"}
with zipfile.ZipFile("/home/hatch/workspace/projects/v2-vollaudit-fix-paket-2026-12-12.zip") as f:
    for l in f.read("semantik/zweitpruefung.jsonl").decode().splitlines():
        if l.strip():
            r = json.loads(l)
            prev = audit.get((r["deck"], r["oracle_id"]), {})
            audit[(r["deck"], r["oracle_id"])] = {
                "verdict": r["new_mechanic_rationale_verdict"], "code": r.get("new_code"),
                "note": prev.get("note"), "source": "zweitpruefung-88",
                "score_plausibility": r.get("score_plausibility")}

# --- individual ratings for the 7 former HOLD_RULES rows (rule facts now known) ---
# components K1,K2,K3,K4; judged from oracle text + RF-EMPOWER-JACE/RF-AIRBEND/
# RF-EARTHBEND and prepared-copy costs as printed on the spell face.
HOLD_RATINGS = {
    ("tam", "Fatehold Charm"): dict(
        role="interaction", role2="advantage", comp=(65, 70, 20, 55),
        reason="Modal für {W}{U}: Karte ziehen plus Empower Jace 2 (erzeugt Jace-Token nur, falls keiner kontrolliert wird, sonst +2 Loyalty), Spruch/Kreatur bouncen oder Team +1/+2. Flexibel, kein Modus allein premium.",
        notes={"K1": "drei Modi, Draw+Empower", "K2": "{W}{U} Instant", "K3": "Jace-Typ/Loyalty für Tam", "K4": "ohne Tam solider Modalspell"},
        claims=[{"basis": "card", "quote": "Draw a card. Empower Jace 2.", "claim": "Draw plus Empower im ersten Modus"}]),
    ("tam", "Studious First-Year // Rampant Growth"): dict(
        role="ramp", role2="other", comp=(55, 65, 5, 50),
        reason="1/1 für {G}, betritt prepared; die Rampant-Growth-Kopie kostet {1}{G} und sucht ein Basic getappt. Zwei Zahlungen, dafür Körper plus Ramp/Fixing.",
        notes={"K1": "Körper plus Basic-Ramp", "K2": "{G} plus {1}{G} Kopie", "K3": "Basic-Wahl hilft WUBRG", "K4": "generisch ok"},
        claims=[{"basis": "card", "quote": "This creature enters prepared.", "claim": "Prepared beim Eintritt, Kopie zu gedruckten Kosten"}]),
    ("chulane", "Carnivorous Cultivator // Enroot"): dict(
        role="ramp", role2="landfall", comp=(50, 60, 15, 40),
        reason="2/3 Deathtouch für {1}{G}, prepared mit Enroot-Kopie für {G} (Land in den Friedhof suchen); Kampfschaden holt ein Land aus dem Friedhof auf die Hand für erneuten Landdrop/Landfall. Kampfabhängig.",
        notes={"K1": "Land-Setup plus Rückholung", "K2": "{1}{G} plus {G} Kopie", "K3": "Cast-Trigger, Landdrop/Landfall", "K4": "braucht Kampfschaden"},
        claims=[{"basis": "card", "quote": "return target land card from your graveyard to your hand", "claim": "Land-Rückholung bei Kampfschaden"}]),
    ("chulane", "Airbender Ascension"): dict(
        role="creature_replay", role2="protection_recovery", comp=(65, 70, 15, 55),
        reason="{1}{W}: ETB airbendet bis zu eine Kreatur (eigene für {2} erneut wirken mit Chulane-Cast-Trigger, gegnerische nur verzögert); Quest-Counter bei Kreaturen-ETBs, ab vier Blink eigener Kreatur im End Step (ETB, kein Cast-Trigger).",
        notes={"K1": "Airbend plus wiederholter Blink", "K2": "{1}{W}, Recast {2}", "K3": "Recast triggert Chulane, Blink nicht", "K4": "braucht Kreaturen-ETBs"},
        claims=[{"basis": "card", "quote": "airbend up to one target creature", "claim": "Airbend beim Eintritt"}]),
    ("chulane", "Earthbender Ascension"): dict(
        role="landfall", role2="ramp", comp=(65, 55, 25, 55),
        reason="{2}{G}: ETB earthbendet ein eigenes Land (0/0-Haste-Landkreatur plus zwei +1/+1-Counter, Rückkehr getappt nach Tod/Exil) und sucht ein Basic getappt; Landfall sammelt Quest-Counter, ab vier Counter plus Trample. Direkter Landfall/Ramp-Plan.",
        notes={"K1": "Earthbend plus Basic-Suche", "K2": "{2}{G}", "K3": "Landfall-Engine, Ramp", "K4": "Land wird angreifbar"},
        claims=[{"basis": "card", "quote": "earthbend 2. Then search your library for a basic land card", "claim": "Earthbend plus Basic-Suche beim Eintritt"}]),
    ("chulane", "Emeritus of Abundance // Regrowth"): dict(
        role="protection_recovery", role2="advantage", comp=(65, 55, 15, 60),
        reason="3/4 Vigilance für {2}{G}, prepared mit Regrowth-Kopie für {1}{G}; Angriff mit acht oder mehr Ländern bereitet erneut vor. Recursion passt zum Landplan, braucht aber Board/Länder.",
        notes={"K1": "Körper plus Regrowth-Kopie", "K2": "{2}{G} plus {1}{G} Kopie", "K3": "Cast-Trigger, 8-Länder-Bedingung planpassend", "K4": "auch ohne Chulane solide"},
        claims=[{"basis": "card", "quote": "if you control eight or more lands, this creature becomes prepared", "claim": "Erneut prepared bei acht Ländern"}]),
    ("chulane", "Emeritus of Ideation // Ancestral Recall"): dict(
        role="advantage", role2="other", comp=(75, 45, 15, 65),
        reason="5/5 Flying Ward {2} für {3}{U}{U}, prepared mit Ancestral-Recall-Kopie für {U} (drei Karten); erneutes Vorbereiten kostet Angriff plus acht Friedhofskarten exilieren. Starke Karten, teurer Körper.",
        notes={"K1": "Draw drei plus Flieger", "K2": "{3}{U}{U} plus {U} Kopie", "K3": "Cast-Trigger, Hand für Landdrops", "K4": "ohne Chulane stark, teuer"},
        claims=[{"basis": "card", "quote": "Target player draws three cards.", "claim": "Ancestral-Recall-Kopie zieht drei"}]),
}

# semantic score adjudications (only where the wrong statement was central to a component)
SEMANTIC_DELTA = {
    ("chulane", "Kinnan, Bonder Prodigy"): (-5, "K1 'Mana-Verdopplung' falsch: +1 Mana je Nichtland-Tap (Sol Ring 3 statt 4); H 90->85."),
    ("chulane", "Final Showdown"): (-5, "K2 Kostenbereich falsch: Basis {W} plus Spree-Modi, Minimum 2, alle Modi 8 (nicht 1-7); H 80->75."),
    ("tam", "Plan for All Outcomes"): (-5, "Zone falsch: Permanent auf Ober-/Unterseite der Bibliothek statt Bounce auf die Hand, zudem nur erster Nichtkreatur-Spruch und 'up to one other'; H 70->65."),
}

def oracle(r):
    c = cards[(r["deck"], r["oracle_id"])]
    return "\n".join(f.get("oracle_text") or "" for f in c["faces"])

def text_of(r):
    return " ".join([r.get("reason") or ""] + [v or "" for v in (r.get("notes") or {}).values()])

def band(h):
    return "S" if h >= 90 else "A" if h >= 75 else "B" if h >= 60 else "C" if h >= 45 else "D" if h >= 25 else "F"

def formula(deck, c):
    x = (.5*c["K1"]+.25*c["K2"]+.25*c["K4"]+.25*c["K3"]) if deck == "tam" else \
        (.45*c["K1"]+.25*c["K2"]+.30*c["K4"]+.375*c["K3"])
    return 5*math.floor((max(0, min(100, x))+2.5)/5)

def semantic_fixes(r):
    """Return (corrected_reason, corrected_notes, corrections list)."""
    o, t = oracle(r), text_of(r)
    reason = r.get("reason") or ""
    notes = dict(r.get("notes") or {})
    corr = []
    # S1: unconditional untapped claim for type/any-land search target
    if (re.search(r"ungetappt|untapped", t, re.I)
            and re.search(r"search your library for [^.]*\b(land|forest|island|plains|swamp|mountain) card", o, re.I)
            and not re.search(r"search your library for (up to \w+ )?basic", o, re.I)
            and "battlefield tapped" not in o.lower()):
        reason = re.sub(r"[Uu]ngetappt\w*", "nicht durch den Effekt getappt (Eintrittseffekt des Ziels bleibt maßgeblich)", reason)
        reason = re.sub(r"\buntapped\b", "nicht durch den Effekt getappt (Ziel-Eintritt maßgeblich)", reason, flags=re.I)
        for k in notes:
            if notes[k]:
                notes[k] = re.sub(r"[Uu]ngetappt\w*", "Ziel-Eintritt bedingt", notes[k])
                notes[k] = re.sub(r"\buntapped\b", "Ziel-Eintritt bedingt", notes[k], flags=re.I)
        corr.append({"code": "S1_ENTRY_CONDITION",
                     "fix": "Ungetappt-Zusage korrigiert: Effekt schreibt keinen getappten Eintritt vor, Eintritts-Ersatzeffekt des Ziels (Shock-Zahlung, Surveil-/Triom-Dual, Reveal-Bedingung) bleibt maßgeblich."})
    # S2: +1 mana called doubling
    if re.search(r"verdoppl", t, re.I) and "mana" in o.lower() and "twice" not in o.lower() \
            and not re.search(r"double the amount", o, re.I):
        reason = re.sub(r"[Vv]erdoppelt", "Gibt +1 Mana (keine Verdopplung) bei", reason)
        reason = re.sub(r"[Vv]erdopplung", "+1 Mana, keine Verdopplung", reason)
        reason = re.sub(r"[Vv]erdoppler", "+1-Mana-Effekt", reason)
        for k in notes:
            if notes[k]:
                notes[k] = re.sub(r"[Vv]erdopplung", "+1 Mana (keine Verdopplung)", notes[k])
                notes[k] = re.sub(r"[Vv]erdoppelt", "+1 Mana", notes[k])
        corr.append({"code": "S2_QUANTIFICATION",
                     "fix": "'+1 Mana' statt Verdopplung: nur bei Quelle mit genau 1 Mana äquivalent, bei Mehr-Mana-Quellen falsch."})
    # S5: empower unconditional token creation
    if "empower" in o.lower():
        cond = bool(re.search(r"notfalls|oder verstärkt|erzeugt oder|falls|wenn kein|bedingt|verstärkt|stärkt", reason, re.I))
        uncond = bool(re.search(r"(erzeugt|macht|schafft)[^.]*Jace-Token", reason, re.I)) or \
            bool(re.search(r"neuer Walker|neue.*Typ|erzeugt.*Typ", notes.get("K3") or "", re.I))
        if uncond and not cond:
            reason = reason.rstrip(". ") + ". Empower erzeugt den Jace-Token nur, falls keiner kontrolliert wird; sonst nur Loyalty-Counter auf vorhandenem Token."
            corr.append({"code": "S5_CONDITION_DROPPED",
                         "fix": "Empower-Bedingung ergänzt: Token-Erzeugung nur ohne vorhandenen Jace-Token, sonst +N Loyalty; Nicht-Token-Jace erhält nichts."})
    # S4: squad copy cost amount missing
    m = re.search(r"Squad (\{[^}]+\}(?:\{[^}]+\})*)", o)
    if m and m.group(1).replace("{", "").replace("}", "") not in t and \
            not re.search(r"squad (extra|gegen zusatzmana|kopien)", t, re.I) is None:
        pass
    if m and not re.search(r"squad[^.]*(\d|zwei|drei|\{)", t, re.I):
        corr.append({"code": "S4_COST_OMISSION",
                     "fix": f"Squad-Kopiekosten {m.group(1)} je Kopie ergänzt (Zusatzkosten, Token-Kopien sind keine Casts)."})
        notes["K2"] = ((notes.get("K2") or "") + f", Squad {m.group(1)}/Kopie").strip(", ")
    # S4: mandatory additional cost omitted (Mask of the Mimic pattern)
    if re.search(r"as an additional cost to cast this spell, sacrifice a creature\.", o, re.I) \
            and not re.search(r"opfer|sacrifice", t, re.I):
        reason = reason.rstrip(". ") + ". Pflicht-Zusatzkosten: eine Kreatur opfern; Ziel darf gegnerische Nichttoken-Kreatur sein."
        notes["K2"] = ((notes.get("K2") or "") + " plus Kreaturenopfer").strip()
        corr.append({"code": "S4_COST_OMISSION",
                     "fix": "Pflicht-Zusatzkosten 'sacrifice a creature' ergänzt; ohne zahlbares Opfer nicht wirkbar."})
    if (r["deck"], r.get("name")) in {("chulane","Arid Mesa"),("chulane","Flood Plain"),("chulane","Wooded Foothills")}:
        reason = reason.rstrip(". ") + ". Suchtyp ist nicht produziertes Mana: Plains-/Forest-/Island-Duals mit dem gesuchten Typ sind zulässige Ziele, Farbzugang also breiter als ursprünglich angegeben."
        corr.append({"code":"S3_SCOPE","fix":"Fetch-Farbzugang korrigiert: Typ-Duals (z.B. Temple Garden, Hallowed Fountain) sind Ziele; 'kein Grün/Blau' bzw. 'nur kein Plains/Island' war falsch."})
    # audited rows: attach audit verdict/note
    a = audit.get((r["deck"], r["oracle_id"]))
    if a and a["verdict"] not in ("PASS", None):
        corr.append({"code": a.get("code") or a["verdict"], "audit_verdict": a["verdict"],
                     "audit_source": a["source"], "fix": a.get("note") or "Siehe Semantik-Audit."})
    return reason, notes, corr

def table_context(r):
    """4-8P correction. Base contexts: TAM rated at 4P, Chulane at 6-8P (ref 7).
    Central corrected H targets the 4-8P range (ref ~6P). Only clear oracle
    scaling/dilution classes move H, by one 5-point step; everything else gets
    a sensitivity direction without a score move. No usage/price/simulation."""
    o = oracle(r)
    opp_scaling = bool(re.search(
        r"for each opponent|each opponent (loses|discards|sacrifices|exiles|mills|reveals|takes)|"
        r"whenever an opponent|whenever a player casts|each other player|"
        r"whenever an opponent plays a land|number of opponents", o, re.I))
    symmetric_scaling = bool(re.search(r"whenever a player taps|each player (draws|loses|sacrifices)", o, re.I))
    single_target = bool(r.get("primary_role") == "interaction"
                         and re.search(r"target (creature|permanent|spell|artifact|enchantment|planeswalker)", o, re.I)
                         and not re.search(r"\ball\b|\beach\b", o, re.I))
    wipe = bool(re.search(r"destroy all|exile all|return all|all creatures get -", o, re.I))
    delta, why = 0, "kein klarer Tischgrößen-Hebel im Oracle-Text; H bleibt Zentralwert für 4-8P"
    if r["deck"] == "tam":  # base 4P -> range centre ~6P
        if opp_scaling and not symmetric_scaling:
            delta, why = 5, "skaliert mit Gegnerzahl (Basis war 4P, Zentrum 4-8P höher)"
        elif single_target:
            delta, why = -5, "Einzelziel-Interaktion verwässert bei 5-7 Gegnern (Basis war 4P)"
    else:  # chulane base 6-8P ref7 -> range incl. 4P
        if opp_scaling and not symmetric_scaling:
            delta, why = -5, "skaliert mit Gegnerzahl; 4P-Ende des Bereichs zieht Zentralwert gegenüber 6-8P-Basis herunter"
    if symmetric_scaling:
        why = "symmetrischer Effekt skaliert für alle Spieler; kein Netto-Delta, Risiko steigt mit Tischgröße"
    # sensitivity direction 4P vs 8P (indicative, not a second score)
    if opp_scaling and not symmetric_scaling:
        sens = ("up_with_table", -5, 5, "4P schwächer, 8P stärker (mehr Gegner = mehr Trigger/Ziele)")
    elif single_target:
        sens = ("down_with_table", 5, -5, "4P stärker, 8P schwächer (Einzelziel gegen mehr Gegner/Boards)")
    elif wipe:
        sens = ("up_with_table", 0, 5, "8P mehr Boards zu resetten, aber mehr Nachfolge-Bedrohungen")
    elif r["deck"] == "tam" and r.get("primary_role") in ("walker_value", "loyalty_engine"):
        sens = ("down_with_table", 0, -5, "8P mehr Angreifer gegen Planeswalker, Verteidigung schwerer")
    elif r["deck"] == "chulane" and r.get("primary_role") in ("landfall", "ramp", "advantage"):
        sens = ("flat", 0, 0, "Landfall/Ramp/Advantage-Kernplan weitgehend tischgrößenunabhängig")
    else:
        sens = ("flat", 0, 0, "keine klare Tischgrößen-Sensitivität aus dem Oracle-Text")
    return delta, why, sens

all_rows, corrections_log = [], []
for deck in ["tam", "chulane"]:
    for line in open(f"{BASE}/reports/{deck}-provisional-v2.jsonl"):
        r = json.loads(line)
        c = cards[(deck, r["oracle_id"])]
        key = (deck, r["name"])
        flags, delta_sem, sem_why = [], 0, None
        if r["status"] != "RATED":
            h = HOLD_RATINGS[key]
            comp = dict(zip(["K1", "K2", "K3", "K4"], h["comp"]))
            H_base = formula(deck, comp)
            reason, notes, claims = h["reason"], h["notes"], h["claims"]
            role, role2 = h["role"], h["role2"]
            confidence, uncertainty = "medium", "ehemals HOLD_RULES; jetzt mit Regelfakt (Empower/Airbend/Earthbend/Prepared-Kopiekosten) einzeln bewertet, nicht kalibriert"
            flags.append("FORMER_HOLD_RULES_RATED_WITH_RULE_FACT")
            corrections_log.append({"deck": deck, "name": r["name"], "oracle_id": r["oracle_id"],
                                    "type": "HOLD_RATED", "H": H_base, "components": comp})
        else:
            comp, H_base = r["components"], r["H"]
            reason, notes, corr = semantic_fixes(r)
            claims, role, role2 = r["rule_claims"], r["primary_role"], r["secondary_role"]
            confidence, uncertainty = r["confidence"], r["uncertainty"]
            for x in corr:
                corrections_log.append({"deck": deck, "name": r["name"], "oracle_id": r["oracle_id"],
                                        "type": "SEMANTIC_TEXT_FIX", **x})
            if corr:
                flags.append("SEMANTIC_TEXT_CORRECTED")
            if key in SEMANTIC_DELTA:
                delta_sem, sem_why = SEMANTIC_DELTA[key]
                flags.append("SEMANTIC_SCORE_ADJUDICATED")
                corrections_log.append({"deck": deck, "name": r["name"], "oracle_id": r["oracle_id"],
                                        "type": "SEMANTIC_SCORE_DELTA", "delta": delta_sem, "fix": sem_why})
        a = audit.get((deck, r["oracle_id"]))
        if a:
            flags.append(f"AUDIT_{a['verdict']}")
            if a.get("score_plausibility") == "QUESTION_UNPROVEN":
                flags.append("SCORE_CLASS_QUESTION_UNPROVEN_NO_CORRECTION")
        # Chulane plan emphasis / infinite-loop guard (flags only, no score from combo potential)
        o = oracle(r)
        if deck == "chulane" and re.search(r"landfall", o, re.I):
            flags.append("CHULANE_LANDFALL")
        if H_base == 0:
            flags.append("KNOWN_DEAD_NO_LEGAL_TARGET_NOT_UNKNOWN")
        if re.search(r"infinite|unendlich", text_of(r), re.I):
            flags.append("INFINITE_LOOP_NOT_CREDITED_AS_WIN_PLAN")
        tmp = dict(r); tmp["primary_role"] = role
        delta_table, table_why, sens = table_context(tmp)
        H = max(0, min(100, H_base + delta_sem + delta_table))
        if delta_table:
            flags.append("TABLE_CONTEXT_DELTA_4TO8P")
            corrections_log.append({"deck": deck, "name": r["name"], "oracle_id": r["oracle_id"],
                                    "type": "TABLE_CONTEXT_DELTA", "delta": delta_table, "fix": table_why})
        out = {
            "deck": deck, "name": r["name"], "oracle_id": r["oracle_id"],
            "oracle_digest": r["oracle_digest"], "wave": r["wave"],
            "model_id": "TAM-FUNCTION-B3-4TO8P-V2C" if deck == "tam" else "CHULANE-LANDVALUE-B3-4TO8P-V2C",
            "base_model_id": r["model_id"],
            "base_context": "B3 4P" if deck == "tam" else "B3 6-8P ref7",
            "context": "B3 4-8P, Zentralwert ref~6P",
            "status": "RATED", "primary_role": role, "secondary_role": role2,
            "reason": reason, "notes": notes, "rule_claims": claims,
            "confidence": confidence, "uncertainty": uncertainty,
            "components": comp, "holistic_base": r.get("holistic"),
            "H_base": H_base, "delta_semantic": delta_sem, "delta_table_context": delta_table,
            "H": H, "band": band(H),
            "risk": r.get("risk") if deck == "chulane" else None,
            "table_sensitivity": {
                "direction": sens[0], "delta_4p_vs_central": sens[1], "delta_8p_vs_central": sens[2],
                "four": f"4P: {sens[3]}", "six": "6P: nahe Zentralwert H",
                "eight": f"8P: {sens[3]}", "basis": table_why},
            "flags": sorted(set(flags)),
            "provisional_status": "PROVISIONAL_SINGLE_FAMILY_NOT_CALIBRATED",
            "usable_for": "provisorische Rangfolge/Slot-Vergleich innerhalb des Decks (4-8P-Zentralwert), Unsicherheit ±10",
            "not_usable_for": "Produktions-Import, kalibrierte Stärke, Cross-Deck-Vergleich, Tierliste/Stärke-Index",
        }
        if deck == "tam":
            out["risk"] = {"severity": "unknown", "reason": "im Basis-Lauf nicht erhoben (null); unbekannt ist nicht 0/niedrig"}
        all_rows.append(out)

# --- write waves (same wave ids, checkpoint per wave) + reports ---
by_wave = collections.defaultdict(list)
for r in all_rows:
    by_wave[r["wave"]].append(r)
manifest = []
for wave in sorted(by_wave):
    p = f"{OUT}/waves/{wave}.jsonl"
    with open(p, "w") as f:
        for r in by_wave[wave]:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    manifest.append((hashlib.sha256(open(p, "rb").read()).hexdigest(), f"waves/{wave}.jsonl"))
for deck in ["tam", "chulane"]:
    p = f"{OUT}/reports/{deck}-provisional-v2c-4to8p.jsonl"
    with open(p, "w") as f:
        for r in all_rows:
            if r["deck"] == deck:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    manifest.append((hashlib.sha256(open(p, "rb").read()).hexdigest(), f"reports/{deck}-provisional-v2c-4to8p.jsonl"))
with open(f"{OUT}/reports/corrections.jsonl", "w") as f:
    for x in corrections_log:
        f.write(json.dumps(x, ensure_ascii=False) + "\n")
manifest.append((hashlib.sha256(open(f"{OUT}/reports/corrections.jsonl", "rb").read()).hexdigest(), "reports/corrections.jsonl"))
with open(f"{OUT}/reports/MANIFEST.sha256", "w") as f:
    for h, p in manifest:
        f.write(f"{h}  {p}\n")

summary = {}
for deck in ["tam", "chulane"]:
    rows = [r for r in all_rows if r["deck"] == deck]
    summary[deck] = {
        "rows": len(rows), "rated": sum(r["status"] == "RATED" for r in rows),
        "hold": sum(r["status"] != "RATED" for r in rows),
        "bands": dict(collections.Counter(r["band"] for r in rows)),
        "mean_H": round(statistics.mean(r["H"] for r in rows), 2),
        "median_H": statistics.median(r["H"] for r in rows),
        "min_H": min(r["H"] for r in rows), "max_H": max(r["H"] for r in rows),
        "delta_table_nonzero": sum(1 for r in rows if r["delta_table_context"]),
        "delta_semantic_nonzero": sum(1 for r in rows if r["delta_semantic"]),
        "semantic_text_corrected": sum(1 for r in rows if "SEMANTIC_TEXT_CORRECTED" in r["flags"]),
        "confidence": dict(collections.Counter(r["confidence"] for r in rows)),
    }
summary["total"] = {"rows": len(all_rows), "corrections_log_entries": len(corrections_log),
                    "waves": len(by_wave)}
json.dump(summary, open(f"{OUT}/reports/summary.json", "w"), indent=1, ensure_ascii=False)
print(json.dumps(summary, indent=1, ensure_ascii=False))
# fmt: on
