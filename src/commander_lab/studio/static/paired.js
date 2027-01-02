"use strict";
// Paired overnight A-vs-B comparison series (#1404 op. 6) and C-3 simulator readiness audit.
// DOM creation uses only h() and textContent; zero innerHTML, zero eval, zero inline styles.

// The one measured rate (#1251): 541 games/hour for a WHOLE batch series with 6 workers. The time
// at that rate is shown as a floor ("mindestens"), never as a maximum; paired series throughput is
// unmeasured. #1513's 540/h per worker is an unmeasured assumption and not used for the duration
// (paired_series.MEASURED_BATCH_GAMES_PER_HOUR, assumed_games_per_hour_unmeasured).
const PAIRED_MEASURED_BATCH_GAMES_PER_HOUR = 541.2;
const PAIRED_MEASURED_BATCH_WORKERS = 6;
// Table sizes of a series (#1702, #1672): two to eight seats. PAIRED_RELEASED_SEATS mirrors the SIMULATE
// seat lock (launch.MAX_RELEASED_SEATS, now eight: E18, seven and eight seats for simulations only); a size
// above it can be planned here but not started, and the server refuses it too. PLAY has its own lock
// (launch.MAX_RELEASED_PLAY_SEATS, six, partie.js), not this one.
const PAIRED_MIN_SEATS = 2;
const PAIRED_MAX_SEATS = 8;
const PAIRED_RELEASED_SEATS = 8;
const PAIRED_DEFAULT_SEATS = 4;
// The one table size the rate above was measured at; for any other size the duration is UNKNOWN.
const PAIRED_MEASURED_TABLE_SEATS = 4;
const PAIRED_LEGACY_BUDGETS = [20, 40, 60, 100, 200];

function pairedTableOptions() {
  const sizes = [];
  for (let seats = PAIRED_MIN_SEATS; seats <= PAIRED_MAX_SEATS; seats += 1) {
    sizes.push({ seats, locked: seats > PAIRED_RELEASED_SEATS, label: pairedCopy(`${seats} seats${seats > PAIRED_RELEASED_SEATS ? " (not released)" : ""}`, `${seats} Sitze${seats > PAIRED_RELEASED_SEATS ? " (nicht freigegeben)" : ""}`) });
  }
  return sizes;
}

function pairedLockNote() {
  if (PAIRED_RELEASED_SEATS >= PAIRED_MAX_SEATS) return "";
  if (PAIRED_RELEASED_SEATS + 1 === PAIRED_MAX_SEATS) return pairedCopy(`${PAIRED_MAX_SEATS} seats are not released (Owner decision, E15 Q5): you can plan them here but not start them; the server refuses them.`, `${PAIRED_MAX_SEATS} Sitze sind nicht freigegeben (Owner-Entscheid, E15 Q5): Sie lassen sich hier planen, aber nicht starten; der Server lehnt sie ab.`);
  return pairedCopy(`${PAIRED_RELEASED_SEATS + 1} ${PAIRED_RELEASED_SEATS + 2 === PAIRED_MAX_SEATS ? "and" : "to"} ${PAIRED_MAX_SEATS} seats are not released (Owner decision, E15 Q5): you can plan them here but not start them; the server refuses them.`, `${PAIRED_RELEASED_SEATS + 1} ${PAIRED_RELEASED_SEATS + 2 === PAIRED_MAX_SEATS ? "und" : "bis"} ${PAIRED_MAX_SEATS} Sitze sind nicht freigegeben (Owner-Entscheid, E15 Q5): Sie lassen sich hier planen, aber nicht starten; der Server lehnt sie ab.`);
}

// Pairs of one block: every combination of starting seat (seed mod seats) and tested seat once.
function pairedBlockPairs(seats, rotate) {
  return rotate ? seats * seats : seats;
}

// The budgets offered at a table size: the usual ones plus whole blocks. A whole block is a
// complete rotation only with seat rotation; with a fixed test seat it is a complete block
// of starting seats at that one seat, never a rotation (#2226).
function pairedBudgetOptions(seats, rotate) {
  const block = pairedBlockPairs(seats, rotate);
  const values = new Set(PAIRED_LEGACY_BUDGETS);
  for (const k of [1, 2, 4]) values.add(k * block);
  return [...values].sort((a, b) => a - b).map((pairs) => {
    const blocks = pairs % block === 0 ? pairs / block : null;
    const tail = blocks === null ? "" : pairedCopy(` · ${StudioUI.num(blocks, 0)} ${blocks === 1 ? "block" : "blocks"}, ${rotate ? "full rotation" : "full block, fixed test seat"}`, ` · ${StudioUI.num(blocks, 0)} ${blocks === 1 ? "Block" : "Blöcke"}, ${rotate ? "vollständige Rotation" : "vollständiger Block, fester Testsitz"}`);
    return { value: pairs, label: pairedCopy(`${StudioUI.num(pairs, 0)} pairs (up to ${StudioUI.num(2 * pairs, 0)} games${tail})`, `${StudioUI.num(pairs, 0)} Paare (bis ${StudioUI.num(2 * pairs, 0)} Partien${tail})`) };
  });
}

// The default budget: the long-standing 40 at four seats, else one whole block.
function pairedDefaultBudget(seats, rotate) {
  return seats === PAIRED_DEFAULT_SEATS ? 40 : pairedBlockPairs(seats, rotate);
}

// What the backend plan (paired_series.table_plan) says about the table, in words. The page
// computes none of it: counts, rotation and the lock come from the server.
function pairedTableLines(table) {
  const n = StudioUI.num;
  const lines = [];
  const tested = (table.tested_seats || []).length;
  const rotate = table.rotate_seats !== false && table.seat_mode !== "fixed_test_seat";
  lines.push(rotate
    ? pairedCopy(`Table with ${n(table.table_size, 0)} seats: ${n(table.seeds_planned, 0)} seeds times ${n(tested, 0)} tested seat(s). One block is ${n(table.pairs_per_block, 0)} pairs, so ${n(table.games_per_arm_per_block, 0)} games per arm: every combination of starting seat (seed mod ${n(table.table_size, 0)}) and tested seat once.`, `Tisch mit ${n(table.table_size, 0)} Sitzen: ${n(table.seeds_planned, 0)} Seeds mal ${n(tested, 0)} getestete(r) Sitz(e). Ein Block sind ${n(table.pairs_per_block, 0)} Paare, also ${n(table.games_per_arm_per_block, 0)} Partien je Arm: jede Kombination aus Startsitz (Seed mod ${n(table.table_size, 0)}) und getestetem Sitz einmal.`)
    : pairedCopy(`Table with ${n(table.table_size, 0)} seats, fixed test seat (no seat rotation): ${n(table.seeds_planned, 0)} seeds times 1 tested seat. One block is ${n(table.pairs_per_block, 0)} pairs, so ${n(table.games_per_arm_per_block, 0)} games per arm: every starting seat (seed mod ${n(table.table_size, 0)}) once against the fixed test seat.`, `Tisch mit ${n(table.table_size, 0)} Sitzen, fester Testsitz (keine Sitzrotation): ${n(table.seeds_planned, 0)} Seeds mal 1 getesteter Sitz. Ein Block sind ${n(table.pairs_per_block, 0)} Paare, also ${n(table.games_per_arm_per_block, 0)} Partien je Arm: jeder Startsitz (Seed mod ${n(table.table_size, 0)}) einmal am festen Testsitz.`));
  if (!rotate) {
    lines.push(table.block_complete
      ? pairedCopy(`Block complete: ${n(table.full_blocks, 0)} ${table.full_blocks === 1 ? "block" : "blocks"} at the fixed test seat, every starting seat ${n(table.cells_min_pairs, 0)} time(s).`, `Block vollständig: ${n(table.full_blocks, 0)} ${table.full_blocks === 1 ? "Block" : "Blöcke"} am festen Testsitz, jeder Startsitz ${n(table.cells_min_pairs, 0)}-mal.`)
      : pairedCopy(`Block incomplete: ${n(table.full_blocks, 0)} full blocks plus ${n(table.remainder_pairs, 0)} pairs at the fixed test seat; ${n(table.cells_missing, 0)} of ${n(table.cells_total, 0)} starting seats never occur, the others ${n(table.cells_min_pairs, 0)} to ${n(table.cells_max_pairs, 0)} time(s). A multiple of ${n(table.pairs_per_block, 0)} pairs completes the block.`, `Block unvollständig: ${n(table.full_blocks, 0)} volle Blöcke plus ${n(table.remainder_pairs, 0)} Paare am festen Testsitz; ${n(table.cells_missing, 0)} von ${n(table.cells_total, 0)} Startsitzen kommen nie vor, die übrigen ${n(table.cells_min_pairs, 0)} bis ${n(table.cells_max_pairs, 0)}-mal. Ein Vielfaches von ${n(table.pairs_per_block, 0)} Paaren schließt den Block.`));
  } else if (table.rotation_complete) {
    lines.push(pairedCopy(`Rotation complete: ${n(table.full_blocks, 0)} ${table.full_blocks === 1 ? "block" : "blocks"}, every combination ${n(table.cells_min_pairs, 0)} time(s).`, `Rotation vollständig: ${n(table.full_blocks, 0)} ${table.full_blocks === 1 ? "Block" : "Blöcke"}, jede Kombination ${n(table.cells_min_pairs, 0)}-mal.`));
  } else {
    lines.push(pairedCopy(`Rotation incomplete: ${n(table.full_blocks, 0)} full blocks plus ${n(table.remainder_pairs, 0)} pairs; ${n(table.cells_missing, 0)} of ${n(table.cells_total, 0)} combinations never occur, the others ${n(table.cells_min_pairs, 0)} to ${n(table.cells_max_pairs, 0)} time(s). A multiple of ${n(table.pairs_per_block, 0)} pairs completes the rotation.`, `Rotation unvollständig: ${n(table.full_blocks, 0)} volle Blöcke plus ${n(table.remainder_pairs, 0)} Paare; ${n(table.cells_missing, 0)} von ${n(table.cells_total, 0)} Kombinationen kommen nie vor, die übrigen ${n(table.cells_min_pairs, 0)} bis ${n(table.cells_max_pairs, 0)}-mal. Ein Vielfaches von ${n(table.pairs_per_block, 0)} Paaren schließt die Rotation.`));
  }
  lines.push(pairedCopy(`Effort: up to ${n(table.max_games, 0)} games (${n(table.games_per_arm, 0)} per arm).`, `Aufwand: bis zu ${n(table.max_games, 0)} Partien (${n(table.games_per_arm, 0)} je Arm).`));
  if (Array.isArray(table.opponent_ids) && table.opponent_ids.length) {
    lines.push(pairedCopy(`Opponents (seats 2 to ${n(table.table_size, 0)}): ${table.opponent_ids.join(", ")}.`, `Gegner (Sitz 2 bis ${n(table.table_size, 0)}): ${table.opponent_ids.join(", ")}.`));
  }
  if (table.locked_text) lines.push(pairedServer(table.locked_text));
  return lines;
}

// Five and six seats (#1661, part B, F6): the four-seat batch rate divided by the ratio of the
// wall-time medians of table A only (seeds 1-10, one JVM per game, n = 10/10 games per seat count).
// A ratio of one table's medians is neither floor nor forecast: the text says "grobe Orientierung aus
// Tisch A", never "mindestens", and names the spread (seed-pair median, table B) and the measured pool
// series of part B with its own n/N (paired_series.WALL_RATIO_VS_FOUR_SEATS,
// WALL_RATIO_SEED_PAIR_MEDIAN, WALL_RATIO_TABLE_B_VS_A4, POOL_REFERENCE_PART_B; a test holds them equal).
const PAIRED_WALL_RATIO_VS_FOUR_SEATS = { 5: 1.56, 6: 2.23 }; // 20,18 / 12,91 and 28,73 / 12,91 = 2,2254
const PAIRED_WALL_RATIO_SPREAD = { 5: [1.63, 1.43], 6: [2.63, 1.68] };
const PAIRED_POOL_REFERENCE_PART_B = { 5: [607.3, 50, 50], 6: [379.2, 72, 72] };
// Seven and eight seats (#1672): no Owner-PC throughput, the duration stays UNKNOWN. The warning names
// one game per JVM in the container of the feasibility run (paired_series.SINGLE_GAME_REFERENCE_7_8; a
// test holds them equal): [median wall s, min s, max s, RSS median MiB, RSS max MiB, decisions median,
// games, planned, second median s, second max s, second games, second planned, RSS of a JVM with 8 games (two runs)].
// Memory at 16 games per JVM is unknown (n = 0).
const PAIRED_SINGLE_GAME_REFERENCE_7_8 = { 7: [87.0, 46.1, 102.3, 955, 1343, 9760, 6, 6, 114.4, 140.9, 8, 8, 1231, 883], 8: [98.8, 65.7, 121.9, 945, 1006, 10314, 6, 6, 143.8, 189.0, 8, 8, 1255, 1255] };

function pairedSingleGameReferenceText(tableSeats) {
  const ref = PAIRED_SINGLE_GAME_REFERENCE_7_8[Number(tableSeats)];
  if (ref === undefined) return "";
  const [wall, low, high, rss, rssMax, decisions, games, planned, secondWall, secondMax, secondGames, secondPlanned, batchA, batchB] = ref;
  return pairedCopy(` Note for ${StudioUI.num(tableSeats, 0)} seats: one game took a median of ${StudioUI.num(wall, 1)} s (${StudioUI.num(low, 1)} to ${StudioUI.num(high, 1)} s) at about ${StudioUI.num(decisions, 0)} decisions; peak engine memory (RSS) median ${StudioUI.num(rss, 0)} MiB, at most ${StudioUI.num(rssMax, 0)} MiB (n = ${StudioUI.num(games, 0)}/${StudioUI.num(planned, 0)} games; feasibility run #1672 in a cloud container, one JVM per game, SIMULATED_RESULT, not an Owner PC value). Second measurement (gates #1672, two tables in parallel, other load): median ${StudioUI.num(secondWall, 1)} s, up to ${StudioUI.num(secondMax, 1)} s (n = ${StudioUI.num(secondGames, 0)}/${StudioUI.num(secondPlanned, 0)} games); peak memory of a JVM with 8 games ${StudioUI.num(batchA, 0)} and ${StudioUI.num(batchB, 0)} MiB (2 runs). At 16 games per JVM (Studio default) memory is unknown (n = 0): choose few workers and check free memory (one JVM per worker with up to 3 GB heap).`, ` Hinweis ${StudioUI.num(tableSeats, 0)} Sitze: eine Partie dauerte im Median ${StudioUI.num(wall, 1)} s (${StudioUI.num(low, 1)} bis ${StudioUI.num(high, 1)} s) bei etwa ${StudioUI.num(decisions, 0)} Entscheidungen, Spitzen-Speicher der Engine (RSS) im Median ${StudioUI.num(rss, 0)} MiB, höchstens ${StudioUI.num(rssMax, 0)} MiB (n = ${StudioUI.num(games, 0)}/${StudioUI.num(planned, 0)} Partien; Machbarkeitsversuch #1672 im Cloud-Container, eine JVM je Partie, SIMULATED_RESULT, kein Owner-PC-Wert). Zweite Messung (Gates #1672, zwei Tische parallel, Fremdlast): Median ${StudioUI.num(secondWall, 1)} s, bis ${StudioUI.num(secondMax, 1)} s (n = ${StudioUI.num(secondGames, 0)}/${StudioUI.num(secondPlanned, 0)} Partien); Spitzen-Speicher einer JVM mit 8 Partien ${StudioUI.num(batchA, 0)} und ${StudioUI.num(batchB, 0)} MiB (2 Läufe). Bei 16 Partien je JVM (Studio-Standard) ist der Speicher unbekannt (n = 0): wenige Worker wählen und den freien Arbeitsspeicher prüfen (je Worker eine JVM mit bis zu 3 GB Heap).`);
}

function estimatePairedText(budgetPairs, workers = 4, tableSeats = PAIRED_MEASURED_TABLE_SEATS) {
  const pairs = Math.max(0, Number(budgetPairs) || 0);
  const ratio = PAIRED_WALL_RATIO_VS_FOUR_SEATS[Number(tableSeats)];
  if (ratio !== undefined) {
    const games = pairs * 2;
    const rate = PAIRED_MEASURED_BATCH_GAMES_PER_HOUR / ratio;
    const seconds = Math.round(games * (3600.0 / rate));
    const [poolRate, poolN, poolPlanned] = PAIRED_POOL_REFERENCE_PART_B[Number(tableSeats)];
    const [seedPair, tableB] = PAIRED_WALL_RATIO_SPREAD[Number(tableSeats)];
    return pairedCopy(`Duration: rough orientation ~${StudioUI.num(seconds / 60.0, 1)} min for up to ${StudioUI.num(games, 0)} games, from table A (neither a floor nor a forecast): the four-seat batch rate of 541 games/h (whole batch series, 6 workers, 8 games per JVM, #1251) divided by the ratio of the wall-time medians ${StudioUI.num(ratio, 2)} at ${StudioUI.num(tableSeats, 0)} seats (#1661 part B: table A only, seeds 1–10, n = 10/10 games per seat count), so about ${StudioUI.num(rate, 0)} games/h. The ratio varies: median of the seed-pair ratios ${StudioUI.num(seedPair, 2)}, table B against table A with 4 seats about ${StudioUI.num(tableB, 2)}. The paired series measured in the pool with 3 workers ran at ${StudioUI.num(poolRate, 0)} games/h (n = ${StudioUI.num(poolN, 0)}/${StudioUI.num(poolPlanned, 0)} games), ${poolRate > rate ? "faster" : "slower"} than this value: the duration can be clearly shorter or longer. An early stop is possible, depending on the look.`, `Dauer: grobe Orientierung ~${StudioUI.num(seconds / 60.0, 1)} min für bis zu ${StudioUI.num(games, 0)} Partien, aus Tisch A (weder Untergrenze noch Prognose): die Batch-Rate des Vierertischs von 541 Partien/h (ganze Batch-Serie, 6 Worker, 8 Partien je JVM, #1251) geteilt durch das Verhältnis der Wandzeit-Mediane ${StudioUI.num(ratio, 2)} bei ${StudioUI.num(tableSeats, 0)} Sitzen (#1661 Teil B: nur Tisch A, Seeds 1–10, n = 10/10 Partien je Sitzzahl), also etwa ${StudioUI.num(rate, 0)} Partien/h. Das Verhältnis streut: Median der Seed-Paar-Verhältnisse ${StudioUI.num(seedPair, 2)}, Tisch B gegen Tisch A mit 4 Sitzen etwa ${StudioUI.num(tableB, 2)}. Gemessen ist die gepaarte Serie im Pool mit 3 Workern mit ${StudioUI.num(poolRate, 0)} Partien/h (n = ${StudioUI.num(poolN, 0)}/${StudioUI.num(poolPlanned, 0)} Partien), ${poolRate > rate ? "schneller" : "langsamer"} als dieser Wert: die Dauer kann deutlich kürzer oder länger sein. Früher Stopp je nach Look möglich.`);
  }
  if (Number(tableSeats) !== PAIRED_MEASURED_TABLE_SEATS) {
    return pairedCopy(`Duration: unknown (UNKNOWN). No throughput is measured for a table with ${StudioUI.num(tableSeats, 0)} seats (n = 0 games); only four-seat tables are measured (541 games/h, whole batch series with 6 workers, #1251; the number of games behind this measurement is not recorded in the repository) and the wall-time ratio for 5 and 6 seats (#1661 part B). Effort: up to ${StudioUI.num(pairs * 2, 0)} games (${StudioUI.num(pairs, 0)} per arm).${pairedSingleGameReferenceText(tableSeats)}`, `Dauer: unbekannt (UNKNOWN). Für einen Tisch mit ${StudioUI.num(tableSeats, 0)} Sitzen ist kein Durchsatz gemessen (n = 0 Partien); gemessen sind nur Vierertische (541 Partien/h, ganze Batch-Serie mit 6 Workern, #1251; die Zahl der Partien dieser Messung ist im Repository nicht belegt) und das Wandzeit-Verhältnis für 5 und 6 Sitze (#1661 Teil B). Aufwand: bis zu ${StudioUI.num(pairs * 2, 0)} Partien (${StudioUI.num(pairs, 0)} je Arm).${pairedSingleGameReferenceText(tableSeats)}`);
  }
  const usedWorkers = Math.max(1, Math.min(16, Math.round(Number(workers) || 1)));
  const maxGames = pairs * 2;
  const seconds = Math.round(maxGames * (3600.0 / PAIRED_MEASURED_BATCH_GAMES_PER_HOUR));
  const minutes = StudioUI.num(seconds / 60.0, 1);
  const floorNote = usedWorkers > PAIRED_MEASURED_BATCH_WORKERS ? pairedCopy(" With more than 6 workers this is not a safe floor.", " Mit mehr als 6 Workern ist das keine sichere Untergrenze.") : "";
  return pairedCopy(`Duration: at least ~${minutes} min for up to ${StudioUI.num(maxGames, 0)} games, computed with the 541 games/h that are measured only for a whole batch series with 6 workers (#1251). Throughput of paired series is not measured; the duration is probably clearly longer.${floorNote} An early stop is possible, depending on the look.`, `Dauer: mindestens ~${minutes} min für bis zu ${StudioUI.num(maxGames, 0)} Partien, gerechnet mit den 541 Partien/h, die nur für eine ganze Batch-Serie mit 6 Workern gemessen sind (#1251). Für gepaarte Serien ist der Durchsatz ungemessen; die Dauer ist vermutlich deutlich länger.${floorNote} Früher Stopp je nach Look möglich.`);
}

// The pre-run plan comes from the backend (paired_series.planned_detectable_difference_pp via
// GET /api/simulations/paired-plan): one computation, with the Student-t quantiles at
// (seeds - 1) degrees of freedom that the evaluation uses. This only formats it.
// The reference sentence of the plan (#1661, #1757): at two, three, and five to eight seats the
// server's base win rate 1/N and the games a single win share needs for +-20 % (Wilson); at four
// seats the long-standing reference at 25 %. Nothing is computed here.
function planPairedReference(plan) {
  const b = plan.baseline;
  if (!b || !b.applies_to_plan) return pairedCopy("Reference: a single win rate share needs about 800 games at 25% for ±3 pp.", "Referenz: ein einzelner Siegrate-Anteil braucht bei 25 % rund 800 Partien für ±3 pp.");
  const pct = (v) => StudioUI.num(v, Number.isInteger(v) ? 0 : Math.abs(v * 10 - Math.round(v * 10)) < 1e-9 ? 1 : 2);
  return pairedCopy(`Reference: chance baseline 1/${StudioUI.num(b.table_size, 0)} = ${pct(b.win_rate_pct)}% with ${StudioUI.num(b.table_size, 0)} equally strong seats; a single win rate share needs ${StudioUI.num(b.games_needed_wilson, 0)} games for ±${pct(b.half_width_pp)} pp (±20% relative, 95% Wilson interval).`, `Referenz: Zufallsbasis 1/${StudioUI.num(b.table_size, 0)} = ${pct(b.win_rate_pct)} % bei ${StudioUI.num(b.table_size, 0)} gleich starken Plätzen; ein einzelner Siegrate-Anteil braucht ${StudioUI.num(b.games_needed_wilson, 0)} Partien für ±${pct(b.half_width_pp)} pp (±20 % relativ, 95-%-Wilson-Intervall).`);
}

function planPairedLines(plan, thresholdPp) {
  const range = (a, b, digits) => (a === b ? StudioUI.num(a, digits) : pairedCopy(`${StudioUI.num(a, digits)} to ${StudioUI.num(b, digits)}`, `${StudioUI.num(a, digits)} bis ${StudioUI.num(b, digits)}`));
  const a = plan.assumptions || {};
  const sdRate = a.pair_sd_win_rate_pct === undefined || a.pair_sd_win_rate_pct === null ? 25 : Number(a.pair_sd_win_rate_pct);
  const sdBase = plan.baseline && plan.baseline.applies_to_plan ? pairedCopy(` = chance baseline 1/${StudioUI.num(plan.baseline.table_size, 0)}`, ` = Zufallsbasis 1/${StudioUI.num(plan.baseline.table_size, 0)}`) : "";
  const threshold = Number(thresholdPp) || 0;
  const unknown = plan.detectable_pp_low === null || plan.detectable_pp_low === undefined;
  const first = unknown
    ? pairedCopy(`Detectable difference with ${StudioUI.num(plan.budget_pairs, 0)} pairs: unknown (only one seed: no spread between seeds, so the evaluation gives no interval).`, `Nachweisbare Differenz mit ${StudioUI.num(plan.budget_pairs, 0)} Paaren: unbekannt (nur ein Seed: keine Streuung zwischen Seeds, die Auswertung gibt dann kein Intervall).`)
    : threshold === 0
    ? pairedCopy(`Detectable with ${StudioUI.num(plan.budget_pairs, 0)} pairs: only differences from about ${range(plan.detectable_pp_low, plan.detectable_pp_high, 1)} percentage points (95%, power 80%). Smaller effects stay “no difference detectable”, which never means that a card does not matter.`, `Nachweisbar mit ${StudioUI.num(plan.budget_pairs, 0)} Paaren: erst Unterschiede ab etwa ${range(plan.detectable_pp_low, plan.detectable_pp_high, 1)} Prozentpunkten (95 %, Power 80 %). Kleinere Effekte bleiben „kein Unterschied nachweisbar“ – das heißt nie, dass eine Karte egal ist.`)
    : pairedCopy(`Decidable with ${StudioUI.num(plan.budget_pairs, 0)} pairs: only distances to the threshold of ${StudioUI.num(threshold, 1)} pp from about ${range(plan.detectable_pp_low, plan.detectable_pp_high, 1)} percentage points (95%, power 80%).`, `Mit ${StudioUI.num(plan.budget_pairs, 0)} Paaren entscheidbar: erst Abstände zur Schwelle von ${StudioUI.num(threshold, 1)} pp ab etwa ${range(plan.detectable_pp_low, plan.detectable_pp_high, 1)} Prozentpunkten (95 %, Power 80 %).`);
  const lines = [
    first,
    pairedCopy(`${StudioUI.num(plan.reference_effect_pp, 0)} pp would need about ${range(plan.pairs_needed_low, plan.pairs_needed_high, 0)} pairs. ${planPairedReference(plan)}`, `Für ${StudioUI.num(plan.reference_effect_pp, 0)} pp bräuchte es etwa ${range(plan.pairs_needed_low, plan.pairs_needed_high, 0)} Paare. ${planPairedReference(plan)}`),
    pairedCopy(`Assumptions: pair spread ${StudioUI.num(a.pair_sd, 2)} as a cautious planning value (exactly ${StudioUI.num(a.pair_sd_independent_exact, 3)} for independent games with a ${StudioUI.num(sdRate, Number.isInteger(sdRate) ? 0 : 1)}% win rate${sdBase}; paired: correlation not measured); Student t with ${StudioUI.num(a.degrees_of_freedom, 0)} degrees of freedom (seeds − 1) as in the evaluation${a.seats_per_seed > 1 ? `; seat rotation with ${StudioUI.num(a.seats_per_seed, 0)} seats per seed up to design effect ${StudioUI.num(a.design_effect, 2)} (block correlation ${StudioUI.num(a.block_correlation_assumed, 2)} assumed)` : ""}; interim looks not included. A plan, not a measurement.`, `Annahmen: Paar-Streuung ${StudioUI.num(a.pair_sd, 2)} als vorsichtiger Planungswert (exakt ${StudioUI.num(a.pair_sd_independent_exact, 3)} für unabhängige Partien mit ${StudioUI.num(sdRate, Number.isInteger(sdRate) ? 0 : 1)} % Siegrate${sdBase}; gepaart: Korrelation ungemessen); Student-t mit ${StudioUI.num(a.degrees_of_freedom, 0)} Freiheitsgraden (Seeds − 1) wie in der Auswertung${a.seats_per_seed > 1 ? `; Sitzrotation mit ${StudioUI.num(a.seats_per_seed, 0)} Sitzen je Seed bis Design-Effekt ${StudioUI.num(a.design_effect, 2)} (Blockkorrelation ${StudioUI.num(a.block_correlation_assumed, 2)} angenommen)` : ""}; Zwischenblicke nicht eingerechnet. Ein Plan, keine Messung.`),
  ];
  const band = plan.measured_spread_band;
  if (band && band.available) {
    const samples = Array.isArray(band.samples) ? band.samples : [];
    const detKnown = band.detectable_pp_min !== null && band.detectable_pp_min !== undefined && band.detectable_pp_max !== null && band.detectable_pp_max !== undefined;
    const detText = detKnown
      ? pairedCopy(`from about ${range(band.detectable_pp_min, band.detectable_pp_max, 1)} pp`, `ab etwa ${range(band.detectable_pp_min, band.detectable_pp_max, 1)} pp`)
      : pairedCopy("unknown (only one seed)", "unbekannt (nur ein Seed)");
    const sdText = band.sd_pair_min === band.sd_pair_max
      ? StudioUI.num(band.sd_pair_min, 4)
      : `${StudioUI.num(band.sd_pair_min, 4)}–${StudioUI.num(band.sd_pair_max, 4)}`;
    const sampleDesc = samples.map((s) => {
      const clusterPart = s.clusters === null || s.clusters === undefined ? pairedCopy("unclustered", "ungeclustert") : pairedCopy(`k = ${StudioUI.num(s.clusters, 0)} seed clusters`, `k = ${StudioUI.num(s.clusters, 0)} Seed-Cluster`);
      return `${pairedServer(s.label)} (${pairedServer(s.source)}, n = ${StudioUI.num(s.pairs, 0)}/${StudioUI.num(s.planned, 0)}, ${clusterPart}, DEFF ${StudioUI.num(s.deff, 3)})`;
    }).join("; ");
    lines.push(
      pairedCopy(`Measured pair spread (SIMULATED_RESULT, range from ${StudioUI.num(samples.length, 0)} ${samples.length === 1 ? "sample" : "samples"}): detectable ${detText}, for ${StudioUI.num(plan.reference_effect_pp, 0)} pp about ${range(band.pairs_needed_min, band.pairs_needed_max, 0)} pairs (sd_pair ${sdText}${sampleDesc ? `; ${sampleDesc}` : ""}); not a guaranteed value, does not replace the conservative planning value.`, `Gemessene Paar-Streuung (SIMULATED_RESULT, Bandbreite aus ${StudioUI.num(samples.length, 0)} ${samples.length === 1 ? "Stichprobe" : "Stichproben"}): nachweisbar ${detText}, für ${StudioUI.num(plan.reference_effect_pp, 0)} pp etwa ${range(band.pairs_needed_min, band.pairs_needed_max, 0)} Paare (sd_pair ${sdText}${sampleDesc ? `; ${sampleDesc}` : ""}); kein Garantiewert, ersetzt nicht den konservativen Planungswert.`)
    );
  } else if (band && !band.available) {
    lines.push(pairedCopy("Measured pair spread: unknown (n = 0 pairs for this table size).", "Gemessene Paar-Streuung: unbekannt (n = 0 Paare für diese Tischgröße)."));
  }
  return lines;
}

// The plan of a table (also a locked one): the usual plan lines and the table block of the backend.
// A refusal (a preset with too few decks) is not caught here: the dialog shows its text.
async function loadPairedTablePlan(api, budgetPairs, table, thresholdPp, targetPp) {
  const query = [`budget_pairs=${encodeURIComponent(budgetPairs)}`, `table_size=${encodeURIComponent(table.seats)}`, `rotate_seats=${table.rotate ? "true" : "false"}`];
  if (table.pod) query.push(`pod=${encodeURIComponent(table.pod)}`);
  if (targetPp !== undefined && targetPp !== null) query.push(`target_pp=${encodeURIComponent(targetPp)}`);
  const plan = await api(`/api/simulations/paired-plan?${query.join("&")}`);
  return { lines: planPairedLines(plan, thresholdPp), table: plan.table || null, cost: plan.cost_table || null };
}

// The target difference of the cost table (pp): the server accepts 1 to 100, default 5.
function pairedTargetPp(raw) {
  const value = parseFloat(raw);
  return Number.isFinite(value) ? Math.min(100, Math.max(1, value)) : 5;
}
// The default is not sent: the server's default is the same 5 pp (one URL as before).
function pairedTargetQuery(raw) {
  const value = pairedTargetPp(raw);
  return value === 5 ? undefined : value;
}

function notDecidedText(res) {
  const n = StudioUI.num(res.pairs_completed ?? 0, 0);
  const mde = res.detectable_difference_pp;
  const threshold = Number(res.question && res.question.threshold_pp) || 0;
  const mdeText = mde === null || mde === undefined
    ? pairedCopy("the detectable difference is unknown", "die nachweisbare Differenz ist unbekannt")
    : pairedCopy(`at least ${StudioUI.num(mde, 1)} pp would be detectable (95%, power 80%, from the measured pair spread)`, `nachweisbar wären mindestens ${StudioUI.num(mde, 1)} pp (95 %, Power 80 %, aus der gemessenen Paar-Streuung)`);
  if (threshold !== 0) {
    return pairedCopy(`Question “greater than ${StudioUI.num(threshold, 1)} pp?” not decided at n = ${n} pairs; ${mdeText}.`, `Frage „größer als ${StudioUI.num(threshold, 1)} pp?“ nicht entschieden bei n = ${n} Paaren; ${mdeText}.`);
  }
  return pairedCopy(`No difference detectable at n = ${n} pairs; ${mdeText}. This does not mean that the card does not matter.`, `Kein Unterschied nachweisbar bei n = ${n} Paaren; ${mdeText}. Das heißt nicht, dass die Karte egal ist.`);
}

function fmtShare(val) {
  return val === null || val === undefined ? pairedCopy("unknown", "unbekannt") : StudioUI.num(Number(val), 2);
}

// Library slots of the variant (slot_alignment of the series). A series without the field was
// played before the alignment existed: not aligned, never pooled with aligned series.
function pairedAlignmentText(sa) {
  if (!sa) return pairedCopy("not aligned (older series)", "nicht ausgerichtet (ältere Serie)");
  const extra = (Number(sa.appended) || 0) + (Number(sa.dropped) || 0);
  const text = pairedCopy(`aligned to base: ${StudioUI.num(sa.swapped_slots, 0)} swapped, ${StudioUI.num(sa.appended, 0)} appended, ${StudioUI.num(sa.dropped, 0)} dropped`, `an Basis ausgerichtet: ${StudioUI.num(sa.swapped_slots, 0)} getauscht, ${StudioUI.num(sa.appended, 0)} angehängt, ${StudioUI.num(sa.dropped, 0)} entfallen`);
  return extra > 0 ? pairedCopy(`${text} – not congruent (different card count)`, `${text} – nicht deckungsgleich (Kartenzahl verschieden)`) : text;
}

function pairedAlignmentShort(sa) {
  if (!sa) return pairedCopy("not aligned (older)", "nicht ausgerichtet (älter)");
  return (Number(sa.appended) || 0) + (Number(sa.dropped) || 0) > 0 ? pairedCopy("not congruent", "nicht deckungsgleich") : pairedCopy("aligned", "ausgerichtet");
}

// The threshold of the question ("is B greater than A by more than x pp?"); 0 when the result
// carries none. A result with a threshold other than 0 answers that question, not "B beats A".
function pairedThresholdPp(res) {
  const raw = res && (res.question ? res.question.threshold_pp : res.threshold_pp);
  return raw !== null && raw !== undefined && raw !== "" && Number.isFinite(Number(raw)) ? Number(raw) : 0;
}

function pairedLocaleCopy(english, german) {
  return typeof StudioLocale !== "undefined" && StudioLocale.language === "de" ? german : english;
}

function pairedMethodLabel(mode) {
  if (mode === "decide") return pairedLocaleCopy("Decide", "Entscheiden");
  if (mode === "estimate") return pairedLocaleCopy("Estimate", "Schätzen");
  if (mode === "explore") return pairedLocaleCopy("Explore", "Erkunden");
  return pairedLocaleCopy("Unknown", "Unbekannt");
}

function pairedMethodIsDescriptive(mode) {
  return mode !== "decide";
}

function pairedStopText(reason, job, mode) {
  if (!reason) return "";
  if (reason === "BUDGET_EXHAUSTED") return pairedLocaleCopy("Pair budget reached", "Paar-Budget erreicht");
  if (reason === "FUTILITY") return pairedLocaleCopy("Stopped early: a decision within the budget had become unlikely", "Vorzeitig beendet: Entscheid im Budget unwahrscheinlich");
  if (reason === "CENSORING_LIMIT") return pairedCopy("Stopped without decision: too many failed or censored pairs", "Ohne Entscheid beendet: zu viele fehlgeschlagene oder zensierte Paare");
  if (reason === "ASYMMETRIC_CENSORING") return pairedCopy("Stopped without decision: failures uneven between base and variant", "Ohne Entscheid beendet: Ausfälle zwischen Basis und Variante ungleich verteilt");
  if (reason === "NO_PAIRS") return pairedCopy("No completed valid pairs to evaluate", "Keine abgeschlossenen gültigen Paare zur Auswertung");
  if (reason === "SINGLE_LOOK") return pairedCopy("Evaluated in a single pass", "In einem Durchgang ausgewertet");
  if (typeof reason === "string" && /^DECIDED(?:_|$)/.test(reason)) {
    if (!pairedMethodIsDescriptive(mode)) {
      if (reason === "DECIDED_ABOVE") {
        return pairedCopy("Stopped at a planned look: variant B above threshold", "Am geplanten Look beendet: Variante B über der Schwelle");
      }
      if (reason === "DECIDED_NOT_ABOVE") {
        return pairedCopy("Stopped at a planned look: variant B not above threshold", "Am geplanten Look beendet: Variante B nicht über der Schwelle");
      }
      return pairedCopy("Stopped at a planned look: decision reached", "Am geplanten Look beendet: Entscheid erreicht");
    }
    if (mode !== "estimate" && mode !== "explore") {
      return pairedLocaleCopy("Recorded stopping rule reached (method unknown)", "Gespeicherte Stoppregel erreicht (Methode unbekannt)");
    }
    return job && job.pairs_attempted >= job.budget_pairs
      ? pairedLocaleCopy("Pair budget reached", "Paar-Budget erreicht")
      : pairedLocaleCopy("Planned stopping rule reached", "Geplante Stoppregel erreicht");
  }
  return pairedServer(String(reason));
}

function pairedVerdictInfo(res, mode) {
  if (!res) return null;
  if (mode === "estimate") return ["", pairedLocaleCopy("Fixed-budget estimate", "Schätzung mit festem Budget")];
  if (mode === "explore") return ["warn", pairedLocaleCopy("Exploratory result", "Erkundungsergebnis")];
  if (mode !== "decide") return ["warn", pairedLocaleCopy("Method unknown (descriptive result)", "Methode unbekannt (beschreibendes Ergebnis)")];
  const threshold = pairedThresholdPp(res);
  const question = pairedCopy(`“greater than ${StudioUI.num(threshold, 1)} pp?”`, `„größer als ${StudioUI.num(threshold, 1)} pp?“`);
  if (res.status === "DECIDED" && res.answer === "ABOVE") {
    return ["good", threshold === 0 ? pairedCopy("Decided: variant B beats base A", "Entschieden: Variante B übertrifft Basis A") : pairedCopy(`Decided: question ${question} answered yes`, `Entschieden: Frage ${question} mit ja beantwortet`)];
  }
  if (res.status === "DECIDED" && res.answer === "NOT_ABOVE") {
    return ["bad", threshold === 0 ? pairedCopy("Decided: variant B is not above base A", "Entschieden: Variante B liegt nicht über Basis A") : pairedCopy(`Decided: question ${question} answered no`, `Entschieden: Frage ${question} mit nein beantwortet`)];
  }
  if (res.status === "NOT_DECIDED") {
    if (PAIRED_BLOCKER_WORDS[res.stop_reason]) return ["warn", pairedCopy("No decision because of censoring", "Kein Entscheid wegen Zensierung")];
    if (res.stop_reason === "FUTILITY") return ["warn", pairedCopy("Ended early: a decision within the budget was unlikely", "Vorzeitig beendet: Entscheid im Budget unwahrscheinlich")];
    if (res.stop_reason !== "BUDGET_EXHAUSTED") return ["warn", pairedCopy("Not decided", "Nicht entschieden")];
    return ["warn", threshold === 0 ? pairedCopy("Budget used up: no clear difference", "Budget erschöpft: kein eindeutiger Unterschied") : pairedCopy(`Budget used up: question ${question} not decided`, `Budget erschöpft: Frage ${question} nicht entschieden`)];
  }
  return ["warn", pairedCopy("No evaluable pairs", "Keine auswertbaren Paare")];
}

function pairedCanonicalVerdict(res, job) {
  if (!res) return null;
  const v = res.verdict && typeof res.verdict === "object" ? res.verdict : null;
  const n = pairedKnown(v?.pairs_completed) ? Number(v.pairs_completed) : (pairedKnown(res.pairs_completed) ? Number(res.pairs_completed) : null);
  const budget = pairedKnown(v?.budget_pairs) ? Number(v.budget_pairs) : (pairedKnown(job?.budget_pairs) ? Number(job.budget_pairs) : null);
  const diff = pairedKnown(v?.difference_pp) ? Number(v.difference_pp) : (pairedKnown(res.difference_pp) ? Number(res.difference_pp) : null);
  const ci95 = Array.isArray(v?.difference_ci95_pp) && v.difference_ci95_pp.length === 2
    ? v.difference_ci95_pp
    : (Array.isArray(res.difference_ci95_pp) && res.difference_ci95_pp.length === 2 ? res.difference_ci95_pp : null);
  const decisionCi = Array.isArray(res.decision_ci_pp) && res.decision_ci_pp.length === 2 ? res.decision_ci_pp : null;
  const effCi = decisionCi || ci95;
  const alpha = pairedKnown(res.decision_alpha) ? Number(res.decision_alpha) : 0.05;
  const pVal = pairedKnown(v?.p_value)
    ? Number(v.p_value)
    : (pairedKnown(res.decision_sign_test_p_value)
      ? Number(res.decision_sign_test_p_value)
      : (pairedKnown(res.sign_test_p_value) ? Number(res.sign_test_p_value) : null));
  const yPp = pairedKnown(v?.y_pp) ? Number(v.y_pp) : (pairedKnown(res.detectable_difference_pp) ? Number(res.detectable_difference_pp) : null);
  let key = v && typeof v.key === "string" ? v.key : null;
  if (!key) {
    if (n === null || n === 0 || PAIRED_BLOCKER_WORDS[res.stop_reason]) key = "NOT_EVALUABLE";
    else if (pVal !== null && effCi && effCi[0] > 0 && ci95 && ci95[0] > 0 && (res.variant_only_wins ?? 0) > (res.baseline_only_wins ?? 0) && pVal < alpha) key = "BETTER";
    else if (pVal !== null && effCi && effCi[1] < 0 && ci95 && ci95[1] < 0 && (res.baseline_only_wins ?? 0) > (res.variant_only_wins ?? 0) && pVal < alpha) key = "WORSE";
    else key = "NOT_DECIDABLE";
  }
  const fallbackLabels = {
    BETTER: ["Better (variant beats base)", "Besser (Variante schlägt Basis)"],
    WORSE: ["Worse (variant trails base)", "Schlechter (Variante hinter Basis)"],
    NOT_DECIDABLE: ["Not decidable (inconclusive)", "Nicht entscheidbar (offen)"],
    NOT_EVALUABLE: ["Not evaluable", "Nicht auswertbar"],
  };
  const fb = fallbackLabels[key] || fallbackLabels.NOT_EVALUABLE;
  const label = pairedCopy(v?.label_en || fb[0], v?.label_de || fb[1]);
  const tone = { BETTER: "good", WORSE: "bad", NOT_DECIDABLE: "warn", NOT_EVALUABLE: "warn" }[key] || "warn";
  const countPart = pairedCopy(
    `${n !== null ? StudioUI.num(n, 0) : "unknown"} / ${budget !== null ? StudioUI.num(budget, 0) : "?"} pairs completed`,
    `${n !== null ? StudioUI.num(n, 0) : "unbekannt"} / ${budget !== null ? StudioUI.num(budget, 0) : "?"} Paare abgeschlossen`,
  );
  const parts = [countPart];
  if (diff !== null) parts.push(`Δ ${fmtPp(diff)}`);
  if (ci95 !== null) parts.push(pairedCopy(`95% CI ${fmtCiPp(ci95)}`, `95-%-KI ${fmtCiPp(ci95)}`));
  if (pVal !== null && key !== "NOT_EVALUABLE") parts.push(pairedSignProbability(pVal));
  if (yPp !== null && yPp > 0) {
    parts.push(pairedCopy(`detectable ≥ ${StudioUI.num(yPp, 1)} pp`, `erkennbar ab ${StudioUI.num(yPp, 1)} pp`));
  }
  return { key, tone, label, detail: parts.join(" · "), n, budget, diff, ci95, pVal, yPp };
}

function renderPairedVerdictBanner(h, res, job) {
  const mode = job?.seed_plan?.run_mode;
  if (pairedMethodIsDescriptive(mode) || job?.summary_partial === true) return null;
  const verdict = pairedCanonicalVerdict(res, job);
  if (!verdict) return null;
  return h("div", { class: `paired-verdict-banner verdict-${verdict.key.toLowerCase()}`, id: "paired-verdict-banner", "data-verdict": verdict.key },
    h("span", { class: `pill ${verdict.tone}`, id: "paired-verdict-pill" }, verdict.label),
    " ",
    h("span", { class: "muted", id: "paired-verdict-detail" }, verdict.detail));
}

// Decision aid (#2491): what adopting or keeping costs on average. Read from the series, never a verdict.
function renderDecisionAid(h, aid) {
  if (!aid) return null;
  const head = h("h5", { class: "mt-0" }, pairedCopy("Decision aid", "Entscheidungshilfe"));
  if (!aid.available) {
    return h("div", { class: "sim-box", id: "paired-decision-aid" }, head,
      h("p", { class: "note" }, pairedCopy(`Unknown: ${pairedServer(aid.reason) || "reason not recorded"}.`, `Unbekannt: ${aid.reason || "Grund nicht vermerkt"}.`)));
  }
  const pp = (value) => `${StudioUI.num(value, 2)} pp`;
  const ppSigned = (value) => `${Number(value) >= 0 ? "+" : ""}${StudioUI.num(value, 2)} pp`;
  const cell = (label, value) => h("div", {}, h("span", { class: "muted" }, `${label}: `), h("b", {}, value));
  return h("div", { class: "sim-box", id: "paired-decision-aid" }, head,
    h("p", {}, pairedServer(aid.reading_text)),
    h("div", { class: "sim-grid" },
      cell(pairedCopy("Chance that the variant is better", "Chance, dass die Variante besser ist"), fmtRatePct(aid.chance_variant_better)),
      cell(pairedCopy("Average loss if adopted", "Mittlerer Verlust beim Übernehmen"), pp(aid.expected_loss_adopt_pp)),
      cell(pairedCopy("Average loss if kept", "Mittlerer Verlust beim Behalten"), pp(aid.expected_loss_keep_pp)),
      cell(pairedCopy("95% interval rules out", "95 %-Intervall schließt aus"), pairedCopy(`below ${ppSigned(aid.ruled_out_below_pp)} and above ${ppSigned(aid.ruled_out_above_pp)}`, `unter ${ppSigned(aid.ruled_out_below_pp)} und über ${ppSigned(aid.ruled_out_above_pp)}`)),
      cell(pairedCopy("Based on", "Grundlage"), pairedCopy(`${StudioUI.num(aid.pairs, 0)} pairs, ${StudioUI.num(aid.seeds, 0)} seeds`, `${StudioUI.num(aid.pairs, 0)} Paare, ${StudioUI.num(aid.seeds, 0)} Seeds`))),
    h("p", { class: "note note-compact" }, pairedCopy(`${pairedServer(aid.model_text)} Not a series decision.`, `${aid.model_text} Kein Serienentscheid.`)));
}

function fmtPp(val) {
  if (val === null || val === undefined) return "–";
  const num = Number(val);
  return `${num >= 0 ? "+" : ""}${StudioUI.num(num, 1)} pp`;
}

function fmtCiPp(ci) {
  if (!Array.isArray(ci) || ci.length !== 2) return "–";
  return `[${fmtPp(ci[0])}; ${fmtPp(ci[1])}]`;
}

function fmtRatePct(rate) {
  if (rate === null || rate === undefined) return "–";
  return `${StudioUI.num(100 * Number(rate), 1)} %`;
}

async function loadPairedOptions(deps) {
  const options = [];
  try {
    const baseResp = await deps.api(`/api/diff-baselines?${deps.commanderQuery}`);
    for (const item of baseResp.baselines || []) {
      options.push({ ref: item.revision_id, label: pairedServer(item.label) });
    }
  } catch (error) { /* optional repo baseline */ }
  for (const deck of deps.decks() || []) {
    for (const br of deck.branches || []) {
      options.push({
        ref: br.revision_id,
        label: pairedCopy(`${deck.name || deck.deck_id} · ${br.branch} (${StudioUI.num(br.cards, 0)} cards)`, `${deck.name || deck.deck_id} · ${br.branch} (${StudioUI.num(br.cards, 0)} K.)`),
      });
    }
  }
  const curDeckId = deps.currentDeckId();
  if (curDeckId) {
    try {
      const hist = await deps.api(`/api/decks/${encodeURIComponent(curDeckId)}/history`);
      for (const row of (hist || []).slice(0, 12)) {
        const ts = row.created_at ? row.created_at.slice(0, 16).replace("T", " ") : "";
        options.push({
          ref: row.revision_id,
          label: pairedCopy(`History ${row.branch || "main"} ${ts}${row.note ? " – " + (StudioUI.displayDeckNote?.(row.note) || row.note) : ""}`, `Verlauf ${row.branch || "main"} ${ts}${row.note ? " – " + row.note : ""}`),
        });
      }
    } catch (error) { /* optional history */ }
  }
  const seen = new Set();
  return options.filter((opt) => opt.ref && !seen.has(opt.ref) && seen.add(opt.ref));
}

// Progress per game, as far as the backend knows it. "gespielt" means the engine has played the game
// to its end; the result of a game only exists once the engine process has ended ("abgeschlossen").
// A record without the figure (an older series) says "unbekannt", never 0; a planned maximum is
// worded as a maximum, because a paired series may stop early.
function seriesPlayedText(played, planned, closed, atMost, running) {
  const known = (v) => v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v));
  if (!known(played)) return pairedCopy("Played: unknown (older series without a count per game).", "Gespielt: unbekannt (ältere Serie ohne Zählung je Partie).");
  const of = known(planned) ? `${atMost ? pairedCopy("of at most", "von höchstens") : pairedCopy("of", "von")} ${StudioUI.num(planned, 0)}` : pairedCopy("of an unknown number of", "von unbekannt vielen");
  const tail = known(closed) ? pairedCopy(` · completed: ${StudioUI.num(closed, 0)}`, ` · abgeschlossen: ${StudioUI.num(closed, 0)}`) : "";
  // Both batch and paired series now show a descriptive interim summary below while running (#1828).
  const note = !running ? ""
    : atMost ? pairedCopy(" The preliminary interim state of the completed pairs is shown below (no decision).", " Der vorläufige Zwischenstand der abgeschlossenen Paare steht darunter (kein Entscheid).")
      : pairedCopy(" The interim state of the completed games is shown below.", " Der Zwischenstand der abgeschlossenen Partien steht darunter.");
  return pairedCopy(`Played: ${StudioUI.num(played, 0)} ${of} games${tail}.${note}`, `Gespielt: ${StudioUI.num(played, 0)} ${of} Partien${tail}.${note}`);
}

function pairedDurationText(seconds) {
  if (seconds === null || seconds === undefined || !Number.isFinite(Number(seconds))) return pairedCopy("unknown", "unbekannt");
  const minutes = Math.round(Number(seconds) / 60);
  if (minutes < 1) return pairedCopy("less than 1 minute", "weniger als 1 Minute");
  if (minutes < 60) return pairedCopy(`about ${StudioUI.num(minutes, 0)} min`, `etwa ${StudioUI.num(minutes, 0)} Min.`);
  return pairedCopy(`about ${StudioUI.num(Math.floor(minutes / 60), 0)} h ${StudioUI.num(minutes % 60, 0)} min`, `etwa ${StudioUI.num(Math.floor(minutes / 60), 0)} Std. ${StudioUI.num(minutes % 60, 0)} Min.`);
}

function pairedPaceEta(job) {
  const none = { perHour: null, etaSeconds: null, done: null, seconds: null };
  if (!job || !job.run_started_at || !job.observed_at) return none;
  const known = (v) => v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v));
  if (!known(job.games_played) || !known(job.games_played_at_run_start) || !known(job.games_planned_max)) return none;
  const seconds = (Date.parse(job.observed_at) - Date.parse(job.run_started_at)) / 1000;
  const done = Number(job.games_played) - Number(job.games_played_at_run_start);
  if (!Number.isFinite(seconds) || seconds < 10 || !(done >= 1)) return none;
  const perSecond = done / seconds;
  // Copied variant games (#2523) are done without being played.
  const copied = known(job.games_derived) ? Number(job.games_derived) : 0;
  const left = Math.max(0, Number(job.games_planned_max) - Number(job.games_played) - copied);
  return { perHour: perSecond * 3600, etaSeconds: left / perSecond, done, seconds };
}

function pairedTruthBadge(summary, isPartial) {
  if (isPartial || !summary || !summary.status) {
    const n = summary && Number.isFinite(Number(summary.pairs_completed)) ? Number(summary.pairs_completed) : 0;
    return [
      "warn",
      n > 0 ? pairedCopy(`Preliminary interim state (no decision · ${StudioUI.num(n, 0)} pairs)`, `Vorläufiger Zwischenstand (kein Entscheid · ${StudioUI.num(n, 0)} Paare)`) : pairedCopy("Preliminary (no pair completed yet)", "Vorläufig (noch kein Paar abgeschlossen)"),
    ];
  }
  if (summary.status === "NO_PAIRS") {
    return ["warn", pairedCopy("No evaluable pairs (0 pairs · no statement possible)", "Keine auswertbaren Paare (0 Paare · keine Aussage möglich)")];
  }
  if (PAIRED_BLOCKER_WORDS[summary.stop_reason]) return ["warn", pairedCopy("Censoring blocks the decision", "Zensierung sperrt den Entscheid")];
  const threshold = pairedThresholdPp(summary);
  const question = pairedCopy(`Question “greater than ${StudioUI.num(threshold, 1)} pp?”`, `Frage „größer als ${StudioUI.num(threshold, 1)} pp?“`);
  if (summary.status === "DECIDED" && summary.answer === "ABOVE") {
    return threshold === 0
      ? ["good", pairedCopy("Sign of a real difference (B > A)", "Hinweis auf echten Unterschied (B > A)")]
      : ["good", pairedCopy(`${question} answered yes (not “B > A”)`, `${question} mit ja beantwortet (nicht „B > A“)`)];
  }
  if (summary.status === "DECIDED" && summary.answer === "NOT_ABOVE") {
    return ["bad", pairedCopy(`No sufficient advantage for B (${threshold === 0 ? "B not above A" : question + " answered no"})`, `Kein ausreichender Vorteil für B (${threshold === 0 ? "B nicht über A" : question + " mit nein beantwortet"})`)];
  }
  return ["warn", threshold === 0 ? pairedCopy("Chance not ruled out", "Zufall nicht ausgeschlossen") : pairedCopy("Question not decided", "Frage nicht entschieden")];
}

// BEGIN paired-interim
// German unless the page's locale says English; every page that loads this file has one.
function pairedCopy(english, german) {
  return typeof StudioLocale === "undefined" || StudioLocale.language === "de" ? german : english;
}
// A German sentence the server wrote, in the page language (ui.js holds the map).
function pairedServer(text) {
  return text && pairedCopy(true, false) && typeof StudioUI !== "undefined" && StudioUI.englishError ? StudioUI.englishError(text) : text;
}
// The interim of a running paired series, its partial result after a stop and the seed pair table
// (#1828). Pure text and count helpers: the server computes every figure (paired_series.
// look_interim_view from the last planned look, paired_comparison.run_comparison_series), nothing is
// recomputed here. A look is a planned interim at the level the series spent for it: never a
// 95 % interval that shrinks with every pair, never a decision. A figure the server does not send
// stays text ("unbekannt"), never 0.
const PAIRED_SEED_PAIR_ROWS_SHOWN = 60;

function pairedKnown(value) {
  return value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value));
}

function pairedNum(value, digits = 0) {
  return pairedKnown(value) ? StudioUI.num(value, digits) : pairedCopy("unknown", "unbekannt");
}

function pairedPpText(value) {
  return pairedKnown(value) ? fmtPp(value) : pairedCopy("unknown", "unbekannt");
}

// The level one look spent: "Look-Niveau 99,9 % (α = 0,0001 für diesen Look)". The level is that of
// the look's own interval, not the 95 % of a single look; α is the share of the overall error budget.
function pairedLevelText(view) {
  const alphaRaw = pairedKnown(view.look_alpha) ? view.look_alpha : view.decision_alpha;
  let level = pairedKnown(view.decision_level_pct) ? StudioUI.numFlex(view.decision_level_pct, 4) : null;
  if (level === null && pairedKnown(alphaRaw)) level = StudioUI.numFlex((1 - Number(alphaRaw)) * 100, 4);
  let alpha = pairedCopy("unknown", "unbekannt");
  if (pairedKnown(alphaRaw)) {
    alpha = Number(alphaRaw) < 0.000001 ? pairedCopy("less than 0.000001", "weniger als 0,000001") : StudioUI.numFlex(alphaRaw, 6);
  }
  return pairedCopy(`Look level ${level === null ? "unknown" : `${level}%`} (α = ${alpha} for this look)`, `Look-Niveau ${level === null ? "unbekannt" : `${level} %`} (α = ${alpha} für diesen Look)`);
}

function pairedLookTitle(view) {
  const look = pairedKnown(view.look_index) && pairedKnown(view.looks_planned)
    ? pairedCopy(`look ${StudioUI.num(view.look_index, 0)} of ${StudioUI.num(view.looks_planned, 0)}`, `Look ${StudioUI.num(view.look_index, 0)} von ${StudioUI.num(view.looks_planned, 0)}`)
    : pairedCopy("look unknown", "Look unbekannt");
  return pairedCopy(`Interim state (${look}, no decision)`, `Zwischenstand (${look}, kein Entscheid)`);
}

// "Teilergebnis: k von N Paaren": k = pairs evaluated at the last look, N = the planned budget.
function pairedPartialTitle(view) {
  return pairedCopy(`Partial result: ${pairedNum(view.pairs_completed)} of ${pairedNum(view.pairs_budget)} pairs, unplanned stop: descriptive only`, `Teilergebnis: ${pairedNum(view.pairs_completed)} von ${pairedNum(view.pairs_budget)} Paaren, ungeplanter Stopp: nur beschreibend`);
}

// Delta B - A with the interval of the look at its stated level. No interval (no spread between the
// seeds, or fewer than two seeds): the text says so; "kein Intervall" is not an interval [0; 0].
function pairedHasInterval(view) {
  const ci = view.decision_ci_pp;
  return Array.isArray(ci) && ci.length === 2 && ci.every(Number.isFinite) && ci[0] <= ci[1];
}

function pairedSignProbability(p) {
  if (!Number.isFinite(p) || p < 0 || p > 1) return pairedCopy("p = unknown", "p = unbekannt");
  // Rounded legacy pair p values may be stored as zero.
  return p < 0.000001 ? pairedCopy("p < 0.000001", "p < 0,000001") : `p = ${StudioUI.numFlex(p, 6)}`;
}

function pairedSeedEvidence(view) {
  const test = view.seed_sign_test;
  if (!test || !Number.isSafeInteger(test.completed) || test.completed < 2 ||
      !Number.isSafeInteger(test.discordant) || test.discordant < 0 || test.discordant > test.completed ||
      !Number.isFinite(test.p_value) || test.p_value < 0 || test.p_value > 1) {
    return pairedCopy("Decision method unknown", "Entscheidungsverfahren unbekannt");
  }
  return pairedCopy(`Seed sign test: ${pairedNum(test.discordant)}/${pairedNum(test.completed)} evaluated seeds discordant; ${pairedSignProbability(test.p_value)}`, `Seed-Vorzeichentest: ${pairedNum(test.discordant)}/${pairedNum(test.completed)} ausgewertete Seeds diskordant; ${pairedSignProbability(test.p_value)}`);
}

function pairedLookDeltaText(view) {
  if (!pairedKnown(view.pairs_completed) || Number(view.pairs_completed) < 1) {
    return pairedCopy("Delta (B − A): unknown (no pair completed yet).", "Delta (B − A): unbekannt (noch kein Paar abgeschlossen).");
  }
  const ci = view.decision_ci_pp;
  const interval = pairedHasInterval(view)
    ? pairedCopy(`Look interval [${fmtPp(ci[0])}; ${fmtPp(ci[1])}] at ${pairedLevelText(view)}`, `Look-Intervall [${fmtPp(ci[0])}; ${fmtPp(ci[1])}] bei ${pairedLevelText(view)}`)
    : pairedCopy(`no look interval · ${pairedSeedEvidence(view)} · ${pairedLevelText(view)}`, `kein Look-Intervall · ${pairedSeedEvidence(view)} · ${pairedLevelText(view)}`);
  return `Delta (B − A): ${pairedPpText(view.difference_pp)} · ${interval}`;
}

function pairedLookCountsText(view) {
  const n = pairedNum(view.pairs_completed);
  const budget = pairedNum(view.pairs_budget);
  const attempted = pairedNum(view.pairs_attempted);
  const censored = pairedNum(view.pairs_censored);
  const tried = pairedDerivedCount(view) ? pairedCopy("pairs", "Paaren") : pairedCopy("played pairs", "gespielten Paaren");
  return pairedCopy(`Pairs: ${n}/${budget} evaluated · censored: ${censored} of ${attempted} ${tried} (a censored pair never counts as a loss).`, `Paare: ${n}/${budget} ausgewertet · zensiert: ${censored} von ${attempted} ${tried} (ein zensiertes Paar zählt nie als Niederlage).`);
}

// Pairs of a look or partial result whose variant game was copied from the base game (#2523).
function pairedDerivedCount(view) {
  const count = view && view.derived_games ? view.derived_games.derived_count : null;
  return pairedKnown(count) ? Number(count) : 0;
}

function pairedDerivedText(view, descriptive) {
  const count = pairedDerivedCount(view);
  if (!count) return null;
  return descriptive || pairedCopy(true, false)
    ? `Copied games: in ${StudioUI.num(count, 0)} of these pairs the variant game was copied from the base game, not played (the swapped cards did not come up).`
    : `Abgeleitet: In ${StudioUI.num(count, 0)} dieser Paare ist die Partie der Variante aus der Grunddeck-Partie übernommen, nicht gespielt (die getauschten Karten kamen nicht vor).`;
}

function pairedLookSignText(view) {
  const b = view.variant_only_wins;
  const a = view.baseline_only_wins;
  const discordant = pairedKnown(b) && pairedKnown(a) ? Number(b) + Number(a) : null;
  return pairedCopy(`Pair sign test (descriptive only): B better in ${pairedNum(b)}, A better in ${pairedNum(a)}, equal in ${pairedNum(view.tied_pairs)} pairs; discordant pairs ${pairedNum(discordant)}/${pairedNum(view.pairs_completed)}; ${pairedSignProbability(view.sign_test_p_value)}.`, `Paar-Vorzeichentest (nur beschreibend): B besser in ${pairedNum(b)}, A besser in ${pairedNum(a)}, gleich in ${pairedNum(view.tied_pairs)} Paaren; diskordante Paare ${pairedNum(discordant)}/${pairedNum(view.pairs_completed)}; ${pairedSignProbability(view.sign_test_p_value)}.`);
}

const PAIRED_BLOCKER_WORDS = {
  get CENSORING_LIMIT() { return pairedCopy("too many censored pairs", "zu viele zensierte Paare"); },
  get ASYMMETRIC_CENSORING() { return pairedCopy("pairs censored on one side only between the two arms", "einseitig zensierte Paare zwischen den beiden Armen"); },
};

// What the look means for the stop rule. Never "entschieden": the series result decides.
function pairedLookRuleText(view, stopped) {
  if (stopped && view.look_decides !== true && !view.censoring_blocker) {
    return pairedCopy("This look did not decide; the series was then stopped before the next look (unplanned).", "Dieser Look hat nicht entschieden; die Serie wurde danach vor dem nächsten Look gestoppt (ungeplant).");
  }
  if (view.censoring_blocker) {
    const why = PAIRED_BLOCKER_WORDS[view.censoring_blocker] || String(view.censoring_blocker);
    return pairedCopy(`The stop rule is blocked by censoring at this look (${why}); the series does not decide here.`, `Die Stoppregel ist an diesem Look durch Zensierung gesperrt (${why}); die Serie entscheidet hier nicht.`);
  }
  if (view.look_decides === true) {
    return pairedCopy("This look meets the stop rule; the series ends with its result, this interim state is not the result.", "Dieser Look erfüllt die Stoppregel; die Serie endet mit ihrem Ergebnis, dieser Zwischenstand ist nicht das Ergebnis.");
  }
  if (view.look_decides === false) {
    return pairedCopy("This look does not decide; the series runs on to the next look or to the budget.", "Dieser Look entscheidet nicht; die Serie läuft bis zum nächsten Look oder zum Budget.");
  }
  return pairedCopy("Whether this look meets the stop rule: unknown.", "Ob dieser Look die Stoppregel erfüllt: unbekannt.");
}

// The line "echt vs. Zufall". Only the finished series answers it: a look is no decision and an
// unplanned stop is descriptive. "nicht unterscheidbar von Zufall" is said for an exhausted budget
// only (a series that ended on censoring says "nicht beurteilbar"), and never means the card is
// irrelevant. kind: "interim" (running), "partial" (stopped), "final" (series result).
function pairedChanceLine(res, kind) {
  const label = pairedCopy("Real vs. chance: ", "Echt vs. Zufall: ");
  if (kind === "interim") {
    return pairedCopy(`${label}open; only the result of the series answers this, an interim state says nothing about it.`, `${label}offen; erst das Ergebnis der Serie beantwortet das, ein Zwischenstand sagt dazu nichts.`);
  }
  if (kind === "partial") {
    return pairedCopy(`${label}no statement; an unplanned stop is descriptive only and not a result of the series.`, `${label}keine Aussage; ein ungeplanter Stopp ist nur beschreibend und kein Ergebnis der Serie.`);
  }
  if (!res || res.status === "NO_PAIRS" || !res.status) {
    return pairedCopy(`${label}no statement possible (no evaluable pairs).`, `${label}keine Aussage möglich (keine auswertbaren Paare).`);
  }
  const level = pairedLevelText(res);
  const threshold = pairedThresholdPp(res);
  const stopCensoring = PAIRED_BLOCKER_WORDS[res.stop_reason];
  if (stopCensoring) {
    const why = PAIRED_BLOCKER_WORDS[res.stop_reason] || String(res.stop_reason || pairedCopy("unknown", "unbekannt"));
    return pairedCopy(`${label}cannot be judged: the series ended without a decision because of censoring (${why}), not with a used-up budget.`, `${label}nicht beurteilbar: die Serie endete ohne Entscheid wegen Zensierung (${why}), nicht mit einem ausgeschöpften Budget.`);
  }
  if (res.status === "NOT_DECIDED" && res.stop_reason === "FUTILITY") {
    return pairedCopy(`${label}not decided; ended early because a decision within the budget was unlikely. This does not mean that there is no difference.`, `${label}nicht entschieden; vorzeitig beendet, weil ein Entscheid im Budget unwahrscheinlich war. Das heißt nicht, dass es keinen Unterschied gibt.`);
  }
  if (res.status === "NOT_DECIDED" && res.stop_reason !== "BUDGET_EXHAUSTED") {
    return pairedCopy(`${label}not decided; stop reason unknown.`, `${label}nicht entschieden; Stoppgrund unbekannt.`);
  }
  if (!pairedHasInterval(res)) {
    const evidence = pairedSeedEvidence(res);
    const answer = res.status === "DECIDED" ? res.answer : null;
    if (threshold !== 0) {
      const result = answer === "ABOVE" ? pairedCopy("yes", "ja") : answer === "NOT_ABOVE" ? pairedCopy("no", "nein") : pairedCopy("not decided", "nicht entschieden");
      return pairedCopy(`${label}question “greater than ${StudioUI.num(threshold, 1)} pp?”: ${result}. ${evidence} · ${level}.`, `${label}Frage „größer als ${StudioUI.num(threshold, 1)} pp?“: ${result}. ${evidence} · ${level}.`);
    }
    const result = answer === "ABOVE" ? pairedCopy("sign of a real difference (B > A)", "Hinweis auf einen echten Unterschied (B > A)")
      : answer === "NOT_ABOVE" ? pairedCopy("B is not above A; this does not mean that B is worse", "B liegt nicht über A; das heißt nicht, dass B schlechter ist")
      : pairedCopy("not decided", "nicht entschieden");
    return `${label}${result}. ${evidence} · ${level}.`;
  }
  if (threshold !== 0) {
    // The question was "B greater than A by more than x pp": no statement about chance versus 0.
    const t = StudioUI.num(threshold, 1);
    const head = pairedCopy(`${label}applies only to a threshold of 0 pp; this series asked “greater than ${t} pp?”: `, `${label}gilt nur für die Schwelle 0 pp; diese Serie fragte „größer als ${t} pp?“: `);
    if (res.status === "DECIDED" && res.answer === "ABOVE") {
      return pairedCopy(`${head}yes, the look interval lies entirely above the threshold (${level}); this says nothing about whether B differs from A if the threshold were 0 pp.`, `${head}ja, das Look-Intervall liegt ganz über der Schwelle (${level}); das sagt nichts darüber, ob B von A abweicht, wenn die Schwelle 0 pp wäre.`);
    }
    if (res.status === "DECIDED" && res.answer === "NOT_ABOVE") {
      return pairedCopy(`${head}no, the look interval lies at or below the threshold (${level}).`, `${head}nein, das Look-Intervall liegt bei oder unter der Schwelle (${level}).`);
    }
    return pairedCopy(`${head}not decided, the look interval includes the threshold.`, `${head}nicht entschieden, das Look-Intervall umfasst die Schwelle.`);
  }
  if (res.status === "DECIDED" && res.answer === "ABOVE") {
    return pairedCopy(`${label}sign of a real difference: the look interval lies entirely above 0 pp and is not explained by chance alone at ${level} (these pilots, this table, SIMULATED_RESULT).`, `${label}Hinweis auf einen echten Unterschied: das Look-Intervall liegt ganz über 0 pp, mit Zufall allein bei ${level} nicht erklärbar (diese Piloten, dieser Tisch, SIMULATED_RESULT).`);
  }
  if (res.status === "DECIDED" && res.answer === "NOT_ABOVE") {
    return pairedCopy(`${label}B is not above A (look interval at or below 0 pp, ${level}); this does not mean that B is worse.`, `${label}B liegt nicht über A (Look-Intervall bei oder unter 0 pp, ${level}); das heißt nicht, dass B schlechter ist.`);
  }
  return pairedCopy(`${label}cannot be told apart from chance at this sample size (does not mean that the card does not matter). ${pairedVerdictInfo(res, "decide")[1]}; the detectable difference is shown below.`, `${label}nicht unterscheidbar von Zufall bei dieser Stichprobe (heißt nicht, dass die Karte egal ist). ${pairedVerdictInfo(res, "decide")[1]}; die nachweisbare Differenz steht darunter.`);
}

// PairRecord (0-based seat) of a stored result as a table row (1-based seat).
function pairedPairRows(pairs) {
  if (!Array.isArray(pairs)) return [];
  return pairs.map((p) => ({ ...p, seat: typeof p.seat === "number" ? p.seat + 1 : p.seat, status: "paired" }));
}

// n/N over ALL rows, also those the table does not show. Censored pairs have no PairRecord, so a
// stored result lists none of them: their number comes from the series (pairs_censored), never 0.
// ctx: {pairs_censored, pairs_attempted} of the series, when the caller has them.
function pairedSeedPairCounts(rows, ctx) {
  const out = { total: rows.length, withDiff: 0, bBetter: 0, aBetter: 0, same: 0, censoredRows: 0, open: 0 };
  for (const row of rows) {
    if (row.status === "censored") { out.censoredRows += 1; continue; }
    if (!pairedKnown(row.difference)) { out.open += 1; continue; }
    out.withDiff += 1;
    const d = Number(row.difference);
    if (d > 0) out.bBetter += 1; else if (d < 0) out.aBetter += 1; else out.same += 1;
  }
  const c = ctx || {};
  out.censored = pairedKnown(c.pairs_censored) ? Number(c.pairs_censored) : (out.censoredRows > 0 ? out.censoredRows : null);
  out.attempted = pairedKnown(c.pairs_attempted) && Number(c.pairs_attempted) >= rows.length ? Number(c.pairs_attempted) : rows.length;
  return out;
}

function pairedSeedPairSummaryText(rows, shown, ctx) {
  const c = pairedSeedPairCounts(rows, ctx);
  const copies = rows.some((row) => row.variant_source === "derived") || Boolean(ctx?.derived_game_ids?.length);
  const tried = copies ? pairedCopy("pairs", "Paaren") : pairedCopy("played pairs", "gespielten Paaren");
  const more = rows.length - shown;
  const window = more > 0
    ? pairedCopy(`${StudioUI.num(shown, 0)} of ${StudioUI.num(rows.length, 0)} pairs shown, ${StudioUI.num(more, 0)} more not shown`, `${StudioUI.num(shown, 0)} von ${StudioUI.num(rows.length, 0)} Paaren angezeigt, ${StudioUI.num(more, 0)} weitere nicht`)
    : pairedCopy(`${StudioUI.num(rows.length, 0)} pairs`, `${StudioUI.num(rows.length, 0)} Paare`);
  const censored = c.censored === null
    ? pairedCopy("censored: unknown (censored pairs are not in the table)", "zensiert: unbekannt (zensierte Paare stehen nicht in der Tabelle)")
    : c.censoredRows === 0 && c.censored > 0
      ? pairedCopy(`censored ${StudioUI.num(c.censored, 0)} of ${StudioUI.num(c.attempted, 0)} ${tried} (censored pairs have no difference and are not in the table)`, `zensiert ${StudioUI.num(c.censored, 0)} von ${StudioUI.num(c.attempted, 0)} ${tried} (zensierte Paare haben keine Differenz und stehen nicht in der Tabelle)`)
      : pairedCopy(`censored ${StudioUI.num(c.censored, 0)} of ${StudioUI.num(c.attempted, 0)} ${tried}`, `zensiert ${StudioUI.num(c.censored, 0)} von ${StudioUI.num(c.attempted, 0)} ${tried}`);
  return {
    summary: pairedCopy(`Seed pair table (${window} · drill down into single game replays)`, `Seed-Paartabelle (${window} · Einzelspiel-Drilldown ins Replay)`),
    counts: pairedCopy(`Difference known in ${StudioUI.num(c.withDiff, 0)}/${StudioUI.num(c.attempted, 0)} ${tried}: B better ${StudioUI.num(c.bBetter, 0)}, A better ${StudioUI.num(c.aBetter, 0)}, equal ${StudioUI.num(c.same, 0)}; ${censored}; open ${StudioUI.num(c.open, 0)}.`, `Differenz bekannt in ${StudioUI.num(c.withDiff, 0)}/${StudioUI.num(c.attempted, 0)} ${tried}: B besser ${StudioUI.num(c.bBetter, 0)}, A besser ${StudioUI.num(c.aBetter, 0)}, gleich ${StudioUI.num(c.same, 0)}; ${censored}; offen ${StudioUI.num(c.open, 0)}.`),
    more: more > 0 ? pairedCopy(`${StudioUI.num(more, 0)} more pairs not shown (shown ${StudioUI.num(shown, 0)}/${StudioUI.num(rows.length, 0)}).`, `${StudioUI.num(more, 0)} weitere Paare nicht angezeigt (angezeigt ${StudioUI.num(shown, 0)}/${StudioUI.num(rows.length, 0)}).`) : null,
  };
}
// END paired-interim

// The determinism guard of a series that was played on the worker pool (S1 Rest, #1660), in words.
// "unbewacht n/N": n of the N finished games have no transcript hash or no game key, so the guard
// could not compare them. "vergleichbar": the number of game keys with two or more games, the only
// ones it can compare at all; a normal A/B series plays every key once, so that is 0 and nothing was
// compared. No journal, no finished game or an answer without the figures is "unbekannt", never 0.
function pairedGuardParts(guard) {
  const known = (v) => v !== null && v !== undefined && v !== "" && Number.isFinite(Number(v));
  if (guard === null || guard === undefined || typeof guard !== "object") {
    return { short: pairedCopy("unknown", "unbekannt"), text: pairedCopy("Determinism guard: unknown (no journal: not played through the pool or nothing played yet).", "Determinismus-Wächter: unbekannt (kein Journal: nicht auf dem Pool-Weg gespielt oder noch nichts gespielt).") };
  }
  if (guard.error) {
    return { short: pairedCopy("cannot check", "nicht prüfbar"), text: pairedCopy(`Determinism guard: cannot check (${pairedServer(guard.error)}).`, `Determinismus-Wächter: nicht prüfbar (${guard.error}).`) };
  }
  if (guard.violation) {
    return { short: "DETERMINISM_VIOLATION", text: pairedCopy("Determinism guard: DETERMINISM_VIOLATION, one game key has two different transcripts; the series has no result.", "Determinismus-Wächter: DETERMINISM_VIOLATION, ein Spielschlüssel hat zwei verschiedene Transkripte; die Serie hat kein Ergebnis.") };
  }
  if (!known(guard.unguarded) || !known(guard.finished)) {
    return { short: pairedCopy("unknown", "unbekannt"), text: pairedCopy("Determinism guard: unknown (no completed game in the journal yet).", "Determinismus-Wächter: unbekannt (noch keine abgeschlossene Partie im Journal).") };
  }
  const short = pairedCopy(`unguarded ${StudioUI.num(guard.unguarded, 0)}/${StudioUI.num(guard.finished, 0)}`, `unbewacht ${StudioUI.num(guard.unguarded, 0)}/${StudioUI.num(guard.finished, 0)}`);
  const comparable = known(guard.comparable_keys)
    ? pairedCopy(`${StudioUI.num(guard.comparable_keys, 0)} keys with at least 2 games`, `${StudioUI.num(guard.comparable_keys, 0)} Schlüssel mit mindestens 2 Partien`)
    : pairedCopy("an unknown number of keys", "unbekannt viele Schlüssel");
  return {
    short,
    text: pairedCopy(`Determinism guard: ${short} completed games without a transcript hash or key; comparable: ${comparable} (only what was played twice is compared).`, `Determinismus-Wächter: ${short} abgeschlossene Partien ohne Transkript-Hash oder Schlüssel; vergleichbar: ${comparable} (verglichen wird nur, was zweimal gespielt wurde).`),
  };
}

// The table of a recorded series: its seat count from the seed plan, "unbekannt" for an older record.
function pairedMonitorTableText(job) {
  const seats = job.seed_plan ? job.seed_plan.player_count : null;
  const known = seats !== null && seats !== undefined && Number.isFinite(Number(seats));
  const tested = Array.isArray(job.tested_seats) ? job.tested_seats.length : null;
  return known
    ? pairedCopy(`Table: ${StudioUI.num(seats, 0)} seats, tested seats: ${tested === null ? "unknown" : StudioUI.num(tested, 0)}.`, `Tisch: ${StudioUI.num(seats, 0)} Sitze, getestete Sitze: ${tested === null ? "unbekannt" : StudioUI.num(tested, 0)}.`)
    : pairedCopy("Table: seat count unknown (older series).", "Tisch: Sitzzahl unbekannt (ältere Serie).");
}

function renderValidityBlock(h, vb) {
  if (!vb) return null;
  const sc = vb.seat_curve || {};
  const seats = Array.isArray(sc.seats) ? sc.seats : [];
  const om = vb.pilot_omissions || {};
  const omText = om.status === "measured" && om.display ? pairedServer(om.display) : pairedCopy("unknown", "unbekannt");
  const seatTable = seats.length
    ? h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {},
        h("th", {}, pairedCopy("Seat", "Sitz")),
        h("th", { class: "num" }, pairedCopy("Wins/games (n/N)", "Siege/Spiele (n/N)")),
        h("th", { class: "num" }, pairedCopy("Win rate", "Siegrate")),
        h("th", { class: "num" }, pairedCopy("95% Wilson CI", "95 %-Wilson-CI")),
        h("th", { class: "num" }, pairedCopy("Playgroup reference (4 seats)", "Playgroup-Referenz (4 Sitze)")))),
      h("tbody", {}, seats.map((s) => h("tr", {},
        h("td", {}, pairedCopy(`Seat ${StudioUI.num(s.seat, 0)}`, `Sitz ${StudioUI.num(s.seat, 0)}`)),
        h("td", { class: "num" }, pairedServer(s.n_of_N) || pairedCopy("unknown", "unbekannt")),
        h("td", { class: "num" }, s.win_rate_pct !== null && s.win_rate_pct !== undefined ? `${StudioUI.num(s.win_rate_pct, 1)} %` : pairedCopy("unknown", "unbekannt")),
        h("td", { class: "num" }, Array.isArray(s.ci95_pct) && s.ci95_pct.length === 2
          ? `[${StudioUI.num(s.ci95_pct[0], 1)} %; ${StudioUI.num(s.ci95_pct[1], 1)} %]`
          : pairedCopy("unknown", "unbekannt")),
        h("td", { class: "num" }, sc.reference_comparable && s.reference_win_rate_pct !== null && s.reference_win_rate_pct !== undefined
          ? `${StudioUI.num(s.reference_win_rate_pct, 1)} %`
          : pairedCopy("4 seats only", "nur für 4 Sitze")))))))
    : h("p", { class: "muted" }, pairedCopy("Seat curve: unknown (no completed games or table size unknown).", "Sitzkurve: unbekannt (keine abgeschlossenen Partien oder Tischgröße unbekannt)."));
  return h("div", { class: "validity-block", id: "paired-validity-block" },
    h("h5", {}, pairedCopy("Validity block (SIMULATED_RESULT)", "Gültigkeitsblock (SIMULATED_RESULT)")),
    h("p", { class: "note note-compact" }, pairedServer(vb.validity_statement) || pairedCopy("unknown", "unbekannt")),
    h("p", { class: "note note-compact" }, pairedCopy(`Pilot omissions: ${omText}`, `Pilot-Auslassungen: ${omText}`)),
    seatTable,
    sc.reference_note ? h("p", { class: "note note-compact" }, pairedServer(sc.reference_note)) : null);
}

function renderConsistencyTable(h, ct) {
  if (!ct || !Array.isArray(ct.rows) || !ct.rows.length) return null;
  const classes = Array.isArray(ct.origin_classes) ? ct.origin_classes : [];
  const byClass = ct.by_origin_class || {};
  const bodyRows = [];
  for (const cls of classes) {
    const items = Array.isArray(byClass[cls.key]) ? byClass[cls.key] : [];
    for (const item of items) {
      bodyRows.push(h("tr", {},
        h("td", {}, pairedServer(cls.label || item.origin_label) || item.origin_class),
        h("td", {}, pairedServer(item.label) || item.metric_id),
        h("td", { class: "num" }, pairedServer(item.n_of_N) || pairedCopy("unknown", "unbekannt")),
        h("td", {}, pairedServer(item.display) || pairedCopy("unknown", "unbekannt"))));
    }
  }
  if (!bodyRows.length) return null;
  return h("div", { class: "consistency-block", id: "paired-consistency-table" },
    h("h5", {}, pairedCopy("Consistency table (3 origin classes)", "Konsistenztabelle (3 Herkunftsklassen)")),
    h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {},
        h("th", {}, pairedCopy("Origin class", "Herkunftsklasse")),
        h("th", {}, pairedCopy("Metric", "Kennzahl")),
        h("th", { class: "num" }, "n/N"),
        h("th", {}, pairedCopy("Value / status", "Wert / Status")))),
      h("tbody", {}, bodyRows))));
}

// Completed rows expose a one-based tested seat and a measured difference. Do not treat
// a missing/invalid value or a non-paired row as numeric zero.
function normalizedPairedReplayRows(rows) {
  return rows.map((row) => ({
    ...row,
    seat: Number.isInteger(row.seat) && row.seat >= 1 && row.seat <= PAIRED_MAX_SEATS ? row.seat : null,
    difference: row.status === "paired" && Number.isFinite(row.difference) ? row.difference : null,
  }));
}

function pairedReplayOutcome(row) {
  if (row.status === "censored") return "censored";
  if (row.difference === null) return "unknown";
  return row.difference > 0 ? "variant" : row.difference < 0 ? "baseline" : "equal";
}

// The dependency object is recreated when a normal batch poll replaces #deck-body, but
// the app's API function is stable. Retain one completed-series view per application.
const pairedReplayViews = new WeakMap();

function pairedReplayView(deps, job) {
  const keyed = typeof deps.api === "function";
  if (job?.status !== "completed" || !job.result) {
    if (keyed) pairedReplayViews.delete(deps.api);
    return null;
  }
  if (!keyed || !job.series_id) return {};
  const current = pairedReplayViews.get(deps.api);
  if (current?.seriesId === job.series_id) return current;
  const next = { seriesId: job.series_id };
  pairedReplayViews.set(deps.api, next);
  return next;
}

function renderPairedReplayControls(h, rows, view, renderRow) {
  const controls = { "aria-controls": "paired-replay-rows" };
  const option = (value, label) => h("option", { value }, label);
  const size = PAIRED_SEED_PAIR_ROWS_SHOWN;
  const range = (start, end, total) => total
    ? pairedLocaleCopy(`Showing ${start + 1}–${end} of ${total} matching pairs (${rows.length} listed).`, `Zeige ${start + 1}–${end} von ${total} passenden Paaren (${rows.length} gelistet).`)
    : pairedLocaleCopy(`No matching pairs (${rows.length} listed).`, `Keine passenden Paare (${rows.length} gelistet).`);
  const seats = [...new Set(rows.map((row) => row.seat).filter((seat) => seat !== null))].sort((a, b) => a - b);
  const hasUnknown = rows.some((row) => row.seat === null);
  const outcomes = [
    ["baseline", pairedLocaleCopy("Baseline (A) higher", "Basis (A) höher")],
    ["variant", pairedLocaleCopy("Variant (B) higher", "Variante (B) höher")],
    ["equal", pairedLocaleCopy("Equal", "Gleich")],
    ["censored", pairedLocaleCopy("Censored", "Zensiert")],
    ["unknown", pairedLocaleCopy("Unknown result", "Unbekanntes Ergebnis")],
  ];
  const seatKey = (row) => row.seat === null ? "unknown" : String(row.seat);
  const matches = () => rows.filter((row) =>
    (!view.seat || view.seat === seatKey(row)) &&
    (!view.result || view.result === pairedReplayOutcome(row)));
  if (!seats.some((n) => String(n) === view.seat) && !(hasUnknown && view.seat === "unknown")) {
    view.seat = "";
  }
  if (!outcomes.some(([key]) => key === view.result)) view.result = "";
  let filtered = matches();
  view.page = Math.min(view.page || 0, Math.max(0, Math.ceil(filtered.length / size) - 1));
  const pageStart = () => view.page * size;
  const pageEnd = () => Math.min(pageStart() + size, filtered.length);
  const pageRows = () => filtered.slice(pageStart(), pageEnd()).map(renderRow);
  const tbody = h("tbody", { id: "paired-replay-rows" }, pageRows());
  const seat = h("select", { id: "paired-replay-seat", ...controls, onchange: refilter },
    option("", pairedLocaleCopy("All seats", "Alle Sitze")), ...seats.map((n) => option(String(n), pairedLocaleCopy(`Seat ${n}`, `Sitz ${n}`))),
    hasUnknown ? option("unknown", pairedLocaleCopy("Unknown seat", "Unbekannter Sitz")) : null);
  const result = h("select", { id: "paired-replay-result", ...controls, onchange: refilter },
    option("", pairedLocaleCopy("All results", "Alle Ergebnisse")), ...outcomes.map(([key, label]) => option(key, label)));
  seat.value = view.seat;
  result.value = view.result;
  const status = h("p", { class: "note note-compact", id: "paired-replay-status", role: "status" },
    range(pageStart(), pageEnd(), filtered.length));
  const prev = h("button", { id: "paired-replay-prev", type: "button", ...controls,
    "aria-disabled": String(view.page === 0), class: view.page === 0 ? "muted" : "",
    onclick: () => { if (view.page > 0) { view.page -= 1; refresh(); } },
  }, pairedLocaleCopy("Previous page", "Vorherige Seite"));
  const next = h("button", { id: "paired-replay-next", type: "button", ...controls,
    "aria-disabled": String(pageEnd() >= filtered.length), class: pageEnd() >= filtered.length ? "muted" : "",
    onclick: () => { if (pageEnd() < filtered.length) { view.page += 1; refresh(); } },
  }, pairedLocaleCopy("Next page", "Nächste Seite"));
  const clear = h("button", { id: "paired-replay-clear", type: "button", ...controls,
    onclick: () => { seat.value = ""; result.value = ""; refilter(); },
  }, pairedLocaleCopy("Clear filters", "Filter zurücksetzen"));
  function refilter() {
    view.seat = seat.value;
    view.result = result.value;
    filtered = matches();
    view.page = 0;
    refresh();
  }
  function refresh() {
    tbody.replaceChildren(...pageRows());
    // Keep controls mounted and focusable, including at the boundary reached by a key press.
    prev.setAttribute("aria-disabled", String(view.page === 0));
    next.setAttribute("aria-disabled", String(pageEnd() >= filtered.length));
    prev.classList.toggle("muted", view.page === 0);
    next.classList.toggle("muted", pageEnd() >= filtered.length);
    status.textContent = range(pageStart(), pageEnd(), filtered.length);
  }
  const toolbar = h("div", {},
    h("div", { class: "actions" },
      h("label", { for: "paired-replay-seat" }, pairedLocaleCopy("Tested seat", "Getesteter Sitz")), seat,
      h("label", { for: "paired-replay-result" }, pairedLocaleCopy("Pair result", "Paar-Ergebnis")),
      result, clear, prev, next),
    status);
  return { tbody, toolbar };
}

function pairedReplayFocusKey(panel, target) {
  if (target.id) return `id:${target.id}`;
  if (target.tagName === "SUMMARY") return "summary";
  if (target.tagName === "A") {
    // Include both location and href so a replaced row never receives the old link's focus.
    return `link:${Array.from(panel.querySelectorAll("a")).indexOf(target)}:${target.getAttribute("href")}`;
  }
  return null;
}

function pairedReplayFocusHandlers(view, token) {
  if (!Number.isInteger(token)) return {};
  return {
    onfocusin: (event) => {
      const key = pairedReplayFocusKey(event.currentTarget, event.target);
      view.focus = key ? { key, token, node: event.target } : null;
    },
    onfocusout: (event) => {
      const previous = view.focus;
      if (previous?.node !== event.target) return;
      if (event.relatedTarget) {
        view.focus = null;
      } else {
        // A node being removed may emit blur before it is actually detached.
        // Keep only focus lost to removal, not a regular blur or click outside.
        queueMicrotask(() => {
          if (view.focus === previous && previous.node.isConnected) view.focus = null;
        });
      }
    },
  };
}

function restorePairedReplayFocus(view, panel, token) {
  const previous = view.focus;
  if (!previous) return;
  if (token !== previous.token && token !== previous.token + 1) {
    view.focus = null;
    return;
  }
  queueMicrotask(() => {
    if (view.panel !== panel || view.focus !== previous || !panel.isConnected) return;
    const active = panel.ownerDocument.activeElement;
    view.focus = null;
    if (previous.node.isConnected || (active !== panel.ownerDocument.body &&
        active !== panel.ownerDocument.documentElement)) return;
    const target = Array.from(panel.querySelectorAll("summary, select, button, a"))
      .find((node) => pairedReplayFocusKey(panel, node) === previous.key);
    if (target && (panel.open || target.tagName === "SUMMARY")) target.focus({ preventScroll: true });
  });
}

// For completed results the replay window can be browsed and filtered. Partial and live
// tables retain their bounded initial view; series counts always describe every row.
function renderPairedSeedPairs(h, rows, ctx, replayView = null, token = null) {
  if (!Array.isArray(rows) || !rows.length) return null;
  const browsable = Boolean(replayView);
  if (browsable) rows = normalizedPairedReplayRows(rows);
  const derived = new Set([
    ...(ctx?.derived_game_ids || []),
    ...rows.filter((row) => row.variant_source === "derived").map((row) => row.variant_game_id),
  ]);
  const gameLink = (gid, label) => gid && (!browsable || (typeof gid === "string" && gid.trim()))
    ? h("a", { href: `partie.html?partie=${encodeURIComponent(gid)}` }, `${label} →`)
    : h("span", { class: "muted" }, "–");
  const fmtSide = (credit, err, gid, sideLabel) => {
    if (err) return h("span", { class: "muted" }, pairedCopy(`Error (${err})`, `Fehler (${err})`));
    if (credit === null || credit === undefined) return h("span", { class: "muted" }, pairedCopy("running / open", "läuft / offen"));
    const label = credit >= 1 ? pairedCopy("Win", "Sieg") : credit > 0 ? `Split (${StudioUI.num(credit, 2)})` : pairedCopy("Loss", "Niederlage");
    if (derived.has(gid)) return h("span", { title: pairedCopy("The swapped cards did not come up in game A; the result is copied from there.", "Die getauschten Karten kamen im Spiel A nicht vor; das Ergebnis ist von dort übernommen.") }, pairedCopy(`${label} · derived, not played`, `${label} · abgeleitet, nicht gespielt`));
    return h("span", {}, `${label} · `, gameLink(gid, `Replay ${sideLabel}`));
  };
  const fmtDelta = (row) => {
    if (row.status === "censored") return h("span", { class: "pill warn" }, pairedCopy("censored", "zensiert"));
    if (row.difference === null || row.difference === undefined) return h("span", { class: "muted" }, "–");
    const d = Number(row.difference);
    const cls = d > 0 ? "seed-delta pos" : d < 0 ? "seed-delta neg" : "seed-delta zero";
    const txt = d > 0 ? `+${StudioUI.numFlex(d, 2)} B` : d < 0 ? `${StudioUI.numFlex(d, 2)} A` : pairedCopy("0 equal", "0 Gleich");
    return h("span", { class: cls }, txt);
  };
  const shownRows = rows.slice(0, PAIRED_SEED_PAIR_ROWS_SHOWN);
  const text = pairedSeedPairSummaryText(rows, browsable ? rows.length : shownRows.length, ctx);
  const renderRow = (row) => h("tr", {},
    h("td", { class: "num" }, row.seed !== null && row.seed !== undefined ? StudioUI.num(row.seed, 0) : "–"),
    h("td", { class: "num" }, row.seat !== null && row.seat !== undefined ? pairedCopy(`Seat ${StudioUI.num(row.seat, 0)}`, `Sitz ${StudioUI.num(row.seat, 0)}`) : "–"),
    h("td", {}, fmtSide(row.base_credit, row.base_error, row.base_game_id, "A")),
    h("td", {}, fmtSide(row.variant_credit, row.variant_error, row.variant_game_id, "B")),
    h("td", {}, fmtDelta(row)));
  const replay = browsable ? renderPairedReplayControls(h, rows, replayView, renderRow) : null;
  const open = replayView?.panel?.open ?? replayView?.open ?? rows.length <= 20;
  const details = h("details", { class: "paired-seed-pairs mt-2", id: "paired-seed-pairs",
    open,
    ...(browsable ? pairedReplayFocusHandlers(replayView, token) : {}),
  },
    h("summary", {}, browsable ? pairedLocaleCopy(`Replay pairs (${rows.length} listed)`, `Replay-Paare (${rows.length} gelistet)`) : text.summary),
    h("p", { class: "note note-compact", id: "paired-seed-pairs-counts" }, text.counts),
    replay?.toolbar,
    h("div", { class: "table-wrap mt-2" }, h("table", {},
      h("thead", {}, h("tr", {},
        h("th", { class: "num" }, "Seed"),
        h("th", { class: "num" }, pairedCopy("Seat", "Sitz")),
        h("th", {}, pairedCopy("Base (A)", "Basis (A)")),
        h("th", {}, pairedCopy("Variant (B)", "Variante (B)")),
        h("th", {}, pairedCopy("Pair delta", "Paar-Delta")))),
      replay?.tbody || h("tbody", {}, shownRows.map(renderRow)))),
    text.more ? h("p", { class: "note note-compact", id: "paired-seed-pairs-more" }, text.more) : null);
  if (browsable) {
    replayView.panel = details;
    replayView.open = open;
    restorePairedReplayFocus(replayView, details, token);
  }
  return details;
}

// The interim card of one look (a running series) or the partial result of a stopped one: the same
// look figures, a different title and chance line. view: paired_series.look_interim_view or a partial.
function renderPairedLookCard(h, view, kind, extraLines, seedRows, descriptive = false) {
  const stopped = kind === "partial";
  const badge = stopped
    ? ["warn", pairedCopy("unplanned stop · descriptive only · not a result of the series", "ungeplanter Stopp · nur beschreibend · kein Ergebnis der Serie")]
    : ["warn", pairedCopy("Interim state · no decision", "Zwischenstand · kein Entscheid")];
  return h("div", { class: "sim-summary sim-interim paired-ab-card", id: stopped ? "paired-partial" : "paired-look-interim" },
    h("div", { class: "sim-monitor-head" },
      h("h4", { class: "mt-0", id: stopped ? "paired-partial-title" : "paired-look-title" }, stopped ? pairedPartialTitle(view) : pairedLookTitle(view)),
      h("span", { class: `pill ${badge[0]}` }, badge[1])),
    stopped ? h("p", { class: "note note-compact" }, pairedCopy(`${pairedLookTitle(view)}: last planned look of this series.`, `${pairedLookTitle(view)}: letzter geplanter Look dieser Serie.`)) : null,
    h("p", { id: "paired-look-delta" }, descriptive
      ? pairedLocaleCopy(`Delta (B − A): ${pairedPpText(view.difference_pp)} · 95% CI ${fmtCiPp(view.difference_ci95_pp)}`, `Delta (B − A): ${pairedPpText(view.difference_pp)} · 95-%-KI ${fmtCiPp(view.difference_ci95_pp)}`)
      : pairedLookDeltaText(view)),
    h("p", { class: "note note-compact", id: "paired-look-counts" }, pairedLookCountsText(view)),
    pairedDerivedCount(view)
      ? h("p", { class: "note note-compact", id: "paired-look-derived" }, pairedDerivedText(view, descriptive))
      : null,
    descriptive ? null : h("p", { class: "note note-compact", id: "paired-look-sign" }, pairedLookSignText(view)),
    descriptive ? null : h("p", { class: "note note-compact", id: "paired-look-rule" }, pairedLookRuleText(view, stopped)),
    descriptive ? null : h("p", { class: "note note-compact", id: "paired-chance-line" }, pairedChanceLine(null, kind)),
    ...(extraLines || []).map((line) => h("p", { class: "note note-compact" }, line)),
    renderPairedSeedPairs(h, seedRows, view),
    h("p", { class: "note note-compact" }, descriptive
      ? pairedLocaleCopy("SIMULATED_RESULT: descriptive interim result only. Do not combine with other series or deck revisions. Never contributes to the tier list.", "SIMULATED_RESULT: nur beschreibender Zwischenstand. Nicht mit anderen Serien oder Deck-Ständen zusammenzählen. Fließt nie in die Tierliste ein.")
      : pairedCopy("SIMULATED_RESULT (interim state, not added to other series or deck revisions): the stop is fixed in advance by looks with planned α spending; an earlier stop is descriptive only. Simulation results never enter the tier list (weight 0).", "SIMULATED_RESULT (Zwischenstand, nicht zusammengezählt mit anderen Serien oder Deck-Ständen): der Stopp ist vorab durch Looks mit geplantem α-Verbrauch festgelegt; ein früherer Stopp ist nur beschreibend. Simulationsergebnisse fließen nie in die Tierliste ein (Gewicht 0).")));
}

function renderPairedWorkerHealth(h, health) {
  if (!health || !Array.isArray(health.workers) || !health.workers.length) return null;
  return h("div", { class: "sim-worker-health", id: "paired-worker-health" },
    h("h5", { class: "mt-1" }, pairedCopy("JVM / worker health", "JVM-/Worker-Gesundheit")),
    h("div", { class: "table-wrap" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Worker / JVM"), h("th", { class: "num" }, pairedCopy("Games", "Partien")), h("th", { class: "num" }, pairedCopy("Censored", "Zensuren")), h("th", { class: "num" }, "Timeouts"), h("th", {}, "Status"))),
      h("tbody", {}, health.workers.map((w) => h("tr", { class: w.outlier ? "worker-outlier-row" : "" },
        h("td", {}, h("code", {}, w.worker_id)),
        h("td", { class: "num" }, StudioUI.num(w.games, 0)),
        h("td", { class: "num" }, StudioUI.num(w.censored, 0)),
        h("td", { class: "num" }, StudioUI.num(w.timeouts, 0)),
        h("td", {}, w.outlier
          ? h("span", { class: "pill warn worker-outlier-badge", title: pairedServer(w.outlier_reason) || "" }, pairedServer(w.outlier_label) || pairedCopy("Outlier", "Ausreißer"))
          : pairedCopy("normal", "unauffällig"))))))));
}

function renderPairedMonitor(h, job, deps) {
  const replayView = pairedReplayView(deps, job);
  const mode = job.seed_plan?.run_mode;
  const descriptiveMethod = pairedMethodIsDescriptive(mode);
  const isRunning = job.status === "running" || job.status === "pending";
  const isInterrupted = job.status === "interrupted";
  const statusText = isRunning
    ? pairedCopy("Running...", "Läuft...")
    : isInterrupted
      ? pairedCopy("Interrupted", "Unterbrochen")
      : job.status === "completed"
        ? pairedCopy("Completed", "Abgeschlossen")
        : job.status === "cancelled"
          ? pairedCopy("Cancelled", "Abgebrochen")
          : pairedCopy("Failed", "Fehlgeschlagen");
  const maxPairs = Number.isSafeInteger(job.budget_pairs) && job.budget_pairs > 0 ? job.budget_pairs : null;
  const donePairs = Number.isSafeInteger(job.pairs_attempted) && job.pairs_attempted >= 0 ? job.pairs_attempted : null;
  const pct = donePairs === null || maxPairs === null ? null : Math.min(100, Math.round((donePairs / maxPairs) * 100));
  const res = job.result;
  const rawTableSeats = job.seed_plan && Number.isInteger(job.seed_plan.player_count)
    ? job.seed_plan.player_count
    : (Array.isArray(job.opponent_ids) && job.opponent_ids.length ? job.opponent_ids.length + 1 : null);
  const outsideSeats = job.outside_qualified_seat_range === true
    || res?.outside_qualified_seat_range === true
    || job.bridge_qualification?.outside_qualified_seat_range === true
    || (Number.isInteger(rawTableSeats) && rawTableSeats >= 2 && rawTableSeats !== 4);

  const monitor = h("div", { class: "sim-monitor" },
    h("div", { class: "sim-monitor-head" },
      h("b", {}, pairedCopy(`Paired series “${job.pod}” (${job.series_id}): ${pairedNum(donePairs)} / ${pairedNum(maxPairs)} pairs attempted (${pairedNum(pct)}%)`, `Paar-Serie „${job.pod}“ (${job.series_id}): ${pairedNum(donePairs)} / ${pairedNum(maxPairs)} Paare versucht (${pairedNum(pct)} %)`)),
      h("span", { class: "pill " + (isRunning || isInterrupted ? "warn" : job.status === "completed" ? "good" : "bad") }, statusText),
      h("span", { class: "pill" }, "SIMULATED_RESULT"),
      outsideSeats
        ? h("span", { class: "pill warn", id: "paired-seat-range-warn" }, pairedCopy(
            `${Number.isInteger(rawTableSeats) ? `${StudioUI.num(rawTableSeats, 0)}-seat table` : "Non-4-seat table"} · outside 4-seat sealed qualification`,
            `${Number.isInteger(rawTableSeats) ? `${StudioUI.num(rawTableSeats, 0)}-Sitz-Tisch` : "Kein 4-Sitz-Tisch"} · außerhalb der 4-Sitz-Qualifikation`,
          ))
        : null),
    h("progress", pct === null ? {} : { value: donePairs, max: maxPairs }),
    job.pollError ? h("p", { class: "note warn", id: "paired-monitor-poll-error" }, pairedCopy("Connection lost: this state is out of date, the Studio keeps asking.", "Verbindung unterbrochen: der Stand ist veraltet, das Studio fragt weiter nach.")) : null,
    h("p", { class: "note note-compact" }, seriesPlayedText(job.games_played, job.games_planned_max, null, true, isRunning)),
    h("p", { class: "note note-compact" }, pairedCopy(`Base (A): ${job.base_ref} · Variant (B): ${job.variant_ref}`, `Basis (A): ${job.base_ref} · Variante (B): ${job.variant_ref}`)),
    h("p", { class: "note note-compact", id: "paired-monitor-table" }, pairedMonitorTableText(job)),
    h("p", { class: "note note-compact", id: "paired-monitor-method" }, `${pairedLocaleCopy("Method", "Methode")}: ${pairedMethodLabel(mode)}`),
    h("p", { class: "note note-compact", id: "paired-monitor-guard" }, pairedGuardParts(job.determinism_guard).text));

  const qualStates = job.bridge_qualification_states || (job.bridge_qualification && job.bridge_qualification.status ? [job.bridge_qualification.status] : []);
  if (qualStates.includes("BRIDGE_AHEAD_OF_QUALIFICATION")) {
    monitor.append(h("div", { class: "mt-2" },
      h("span", {
        class: "pill warn pill-inline",
        title: [pairedCopy("Raw code: BRIDGE_AHEAD_OF_QUALIFICATION", "Rohcode: BRIDGE_AHEAD_OF_QUALIFICATION"), pairedServer(job.bridge_qualification && job.bridge_qualification.reason)].filter(Boolean).join(" · "),
      }, pairedCopy("Bridge: engine state not qualified yet · not covered by the sealed epoch", "Bridge: Engine-Stand noch nicht qualifiziert · nicht durch versiegelte Epoche abgedeckt"))));
  }

  if (isRunning) {
    const cancelBtn = h("button", {
      type: "button",
      class: "danger mt-2",
      onclick: async () => {
        cancelBtn.disabled = true;
        try {
          const updated = await deps.api(`/api/simulations/paired/${encodeURIComponent(job.series_id)}/cancel`, "POST");
          deps.setActivePaired(updated);
          deps.pollPaired(job.series_id);
        } catch (err) {
          deps.fail(err);
          cancelBtn.disabled = false;
        }
      },
    }, pairedCopy("Stop overnight run", "Nachtlauf abbrechen"));
    monitor.append(cancelBtn);
  } else if (isInterrupted || job.status === "cancelled" || job.status === "failed") {
    const resumeBtn = h("button", {
      type: "button",
      class: "primary mt-2",
      onclick: async () => {
        resumeBtn.disabled = true;
        try {
          const resumed = await deps.api(`/api/simulations/paired/${encodeURIComponent(job.series_id)}/resume`, "POST");
          deps.setActivePaired(resumed);
          deps.pollPaired(job.series_id);
        } catch (err) {
          deps.fail(err);
          resumeBtn.disabled = false;
        }
      },
    }, pairedCopy("Resume series", "Serie fortsetzen"));
    if (job.status === "failed") {
      monitor.append(StudioUI.renderErrorCard(
        StudioUI.classifyError({ error: job.error || pairedCopy("Series failed", "Serie fehlgeschlagen"), failure_class: job.failure_class }, { context: "batch" }),
        {
          retry: () => resumeBtn.click(),
          build: () => { if (typeof deps.goBuild === "function") deps.goBuild(); },
        }
      ));
    }
    monitor.append(resumeBtn);
  }

  const stopped = job.status === "cancelled" || job.status === "interrupted";
  const failed = job.status === "failed";
  // The card of a look belongs to a running series only; a failed one has no interim to show.
  const look = isRunning && job.interim && typeof job.interim === "object" && !job.result ? job.interim : null;
  const partial = stopped && !job.result && job.result_partial && typeof job.result_partial === "object" ? job.result_partial : null;
  const interim = job.interim_comparison;
  const hasDescriptive = Boolean(interim && typeof interim === "object" && !job.result);
  // The look interval is the only interval shown as the series' own; it comes from the last planned
  // look. A stopped series keeps that look as a partial result, flagged, never as a finished series.
  if (partial) {
    const later = pairedKnown(job.pairs_attempted) && pairedKnown(partial.pairs_attempted)
      ? Number(job.pairs_attempted) - Number(partial.pairs_attempted)
      : null;
    const laterText = later === null
      ? pairedCopy("How many pairs were played after this look: unknown.", "Wie viele Paare nach diesem Look noch gespielt wurden: unbekannt.")
      : later > 0
        ? pairedCopy(`${StudioUI.num(later, 0)} more pairs were ${job.games_derived ? "completed (played or derived)" : "played"} after this look; they are not included in this partial result.`, `Nach diesem Look wurden noch ${StudioUI.num(later, 0)} Paare ${job.games_derived ? "abgeschlossen (gespielt oder abgeleitet)" : "gespielt"}; sie sind in diesem Teilergebnis nicht eingerechnet.`)
        : pairedCopy("No further pair was completed after this look.", "Nach diesem Look wurde kein weiteres Paar abgeschlossen.");
    monitor.append(renderPairedLookCard(h, partial, "partial", [laterText], pairedPairRows(partial.pairs), descriptiveMethod));
  } else if (look) {
    monitor.append(renderPairedLookCard(h, look, "interim", [], null, descriptiveMethod));
  } else if (stopped && !job.result) {
    monitor.append(h("p", { class: "note", id: "paired-partial-none" },
      pairedCopy(`No partial result (stopped before the first look, unplanned stop): unknown, not 0. A partial result is the last planned look; it is only held in memory and not written to the series file (it is also missing after a server restart).${hasDescriptive ? " What was played up to the stop is shown below (descriptive, unplanned)." : ""} This says nothing about the cards.`, `Kein Teilergebnis (vor dem ersten Look gestoppt, ungeplanter Stopp): unbekannt, nicht 0. Ein Teilergebnis ist der letzte geplante Look; er liegt nur im Speicher und wird nicht in die Serien-Datei geschrieben (nach einem Neustart des Servers fehlt er ebenfalls).${hasDescriptive ? " Was bis zum Stopp gespielt wurde, steht darunter (beschreibend, ungeplant)." : ""} Das ist keine Aussage über die Karten.`)));
  }
  if (hasDescriptive) {
    const pairsDone = interim.pairs_completed;
    const pairsBudget = pairedKnown(interim.pairs_budget) ? interim.pairs_budget : job.budget_pairs;
    const truth = pairedTruthBadge(interim, true);
    const pace = pairedPaceEta(job);
    const ended = stopped || failed;
    const tempoText = ended
      ? pairedCopy(`Played up to the ${failed ? "error" : "stop"}: ${pairedNum(pairsDone)} of ${pairedNum(pairsBudget)} pairs (unplanned: descriptive only, not a partial result in the sense of a look, not counted as a completed series).`, `Bis zum ${failed ? "Fehler" : "Stopp"} gespielt: ${pairedNum(pairsDone)} von ${pairedNum(pairsBudget)} Paaren (ungeplant: nur beschreibend, kein Teilergebnis im Sinn eines Looks, nicht als abgeschlossene Serie gewertet).`)
      : pace.perHour === null
        ? pairedCopy("Pace: unknown (too few games yet or no time recorded) · Time left: unknown", "Tempo: unbekannt (noch zu wenige Partien oder keine Zeitangabe) · Restzeit: unbekannt")
        : pairedCopy(`Pace: ${StudioUI.num(pace.perHour, 1)} games/h · Time left: ${pairedDurationText(pace.etaSeconds)} (estimate)`, `Tempo: ${StudioUI.num(pace.perHour, 1)} Partien/Std. · Restzeit: ${pairedDurationText(pace.etaSeconds)} (Schätzung)`);
    const fmtRateCi = (rate, ci) => {
      if (rate === null || rate === undefined) return pairedCopy("unknown", "unbekannt");
      const ciStr = Array.isArray(ci) && ci.length === 2 ? ` [${StudioUI.num(ci[0], 1)} %; ${StudioUI.num(ci[1], 1)} %]` : "";
      return `${fmtRatePct(rate)}${ciStr}`;
    };
    const descriptiveTitle = ended
      ? pairedCopy(`Descriptive, all pairs played up to the ${failed ? "error" : "stop"} (unplanned): ${pairedNum(pairsDone)} / ${pairedNum(pairsBudget)} pairs`, `Beschreibend, alle bis zum ${failed ? "Fehler" : "Stopp"} gespielten Paare (ungeplant): ${pairedNum(pairsDone)} / ${pairedNum(pairsBudget)} Paare`)
      : pairedCopy(`A/B interim state (live, ${pairedNum(pairsDone)} / ${pairedNum(pairsBudget)} pairs completed, descriptive)`, `A/B-Zwischenstand (live, ${pairedNum(pairsDone)} / ${pairedNum(pairsBudget)} Paare abgeschlossen, beschreibend)`);
    const abInterim = h("div", { class: "sim-summary sim-interim paired-ab-card", id: "paired-interim" },
      h("div", { class: "sim-monitor-head" },
        h("h4", { class: "mt-0" }, descriptiveTitle),
        h("span", { class: `pill ${truth[0]}`, id: "paired-truth-flag" }, truth[1])),
      h("div", { class: "sim-grid" },
        h("div", {}, h("span", { class: "muted" }, pairedCopy("Base win rate (A, 95% Wilson CI per rate): ", "Basis-Siegrate (A, 95 %-Wilson-CI je Rate): ")), h("b", {}, fmtRateCi(interim.base_rate, interim.base_ci95_pp))),
        h("div", {}, h("span", { class: "muted" }, pairedCopy("Variant win rate (B, 95% Wilson CI per rate): ", "Varianten-Siegrate (B, 95 %-Wilson-CI je Rate): ")), h("b", {}, fmtRateCi(interim.variant_rate, interim.variant_ci95_pp))),
        h("div", {}, h("span", { class: "muted" }, "Delta (B − A): "), h("b", {}, pairedPpText(interim.difference_pp))),
        h("div", { title: pairedCopy("A 95% interval that narrows with every pair: a look at every pair proves nothing (peeking). The interval at the look level is in the block “Interim state (look k of K)”.", "Ein Intervall zu 95 %, das mit jedem Paar schmaler wird: ein Blick bei jedem Paar beweist nichts (Peeking). Das Intervall zum Look-Niveau steht im Block „Zwischenstand (Look k von K)“.") }, h("span", { class: "muted" }, pairedCopy("95% cluster CI (delta, unadjusted, descriptive only): ", "95 %-Cluster-CI (Delta, unadjustiert, nur beschreibend): ")), h("b", {}, fmtCiPp(interim.difference_ci95_pp))),
        h("div", {}, h("span", { class: "muted" }, pairedCopy("Discordant pairs: ", "Diskordante Paare: ")), h("b", {}, pairedCopy(`${pairedNum(interim.variant_only_wins)}B : ${pairedNum(interim.baseline_only_wins)}A · ${pairedNum(interim.tied_pairs)} equal (${pairedNum(interim.pairs_censored)} censored)`, `${pairedNum(interim.variant_only_wins)}B : ${pairedNum(interim.baseline_only_wins)}A · ${pairedNum(interim.tied_pairs)} gleich (${pairedNum(interim.pairs_censored)} zensiert)`)))),
      h("p", { class: "note note-compact", id: "paired-interim-pace" }, tempoText),
      formatConditionsLine(job.conditions || pairedConditionsMeta(job, null, mode))
        ? h("p", { class: "note note-compact conditions-line", id: "paired-interim-conditions" },
          formatConditionsLine(job.conditions || pairedConditionsMeta(job, null, mode)))
        : null,
      partial ? null : renderPairedSeedPairs(h, job.seed_pairs, { pairs_censored: interim.pairs_censored }),
      renderPairedWorkerHealth(h, job.worker_health),
      h("p", { class: "note note-compact" }, pairedCopy("SIMULATED_RESULT (partial state): no decision before the planned looks are reached. Simulation results never enter the tier list (weight 0).", "SIMULATED_RESULT (Teilstand): kein Entscheid vor Erreichen der geplanten Looks. Simulationsergebnisse fließen nie in die Tierliste ein (Gewicht 0).")));
    monitor.append(abInterim);
  }

  if (res) {
    const vInfo = pairedVerdictInfo(res, mode);
    const truthFlag = pairedTruthBadge(res, Boolean(job.summary_partial));
    const bridgeSha = (res.bridge_jar_sha256s && res.bridge_jar_sha256s[0]) || job.bridge_jar_sha256 || null;
    const bridgeStates = (res.bridge_qualification_states && res.bridge_qualification_states.length ? res.bridge_qualification_states : qualStates).filter(Boolean);
    const nonAlignedStates = bridgeStates.filter((s) => s !== "ALIGNED_WITH_SEALED_EPOCH");
    const bridgeSuffix = nonAlignedStates.length ? ` · ${nonAlignedStates.join(", ")}` : "";
    const epochLabel = (res.covered_by_sealed_epoch && !outsideSeats)
      ? pairedCopy("sealed", "versiegelt")
      : outsideSeats
        ? pairedCopy(
            `not sealed (outside 4-seat qualification${Number.isInteger(rawTableSeats) ? ` · ${StudioUI.num(rawTableSeats, 0)} seats` : ""}${bridgeSuffix})`,
            `nicht versiegelt (außerhalb der 4-Sitz-Qualifikation${Number.isInteger(rawTableSeats) ? ` · ${StudioUI.num(rawTableSeats, 0)} Sitze` : ""}${bridgeSuffix})`,
          )
        : (bridgeStates.join(", ") || pairedCopy("not sealed", "nicht versiegelt"));
    const sumBox = h("div", { class: "sim-summary paired-ab-card", id: "paired-ab-card" },
      h("div", { class: "sim-monitor-head" },
        h("h4", { class: "mt-0" }, descriptiveMethod ? pairedLocaleCopy("Paired result (A vs. B)", "Paar-Ergebnis (A vs. B)") : pairedCopy("Sequential paired result (A vs. B)", "Sequentielles Paar-Ergebnis (A vs. B)")),
        h("span", { class: "pill" }, "SIMULATED_RESULT"),
        vInfo ? h("span", { class: `pill ${vInfo[0]}` }, vInfo[1]) : null,
        descriptiveMethod ? null : h("span", { class: `pill ${truthFlag[0]}`, id: "paired-truth-flag" }, truthFlag[1])),
      (!descriptiveMethod && !job.summary_partial) ? renderPairedVerdictBanner(h, res, job) : null,
      h("p", { class: "note" }, pairedStopText(res.stop_reason, job, mode)),
      descriptiveMethod ? null : h("p", { class: "note", id: "paired-chance-line" }, pairedChanceLine(res, "final")),
      !descriptiveMethod && res.stop_reason === "BUDGET_EXHAUSTED" ? h("p", { class: "note", id: "paired-not-decided" }, notDecidedText(res)) : null,
      renderDecisionAid(h, job.decision_aid),
      h("p", { class: "note note-compact conditions-line", id: "paired-result-conditions" },
        formatConditionsLine(res.conditions || job.conditions || pairedConditionsMeta(job, res, mode))),
      h("div", { class: "sim-grid" },
        h("div", {}, h("span", { class: "muted" }, pairedCopy("Base win rate (A): ", "Basis-Siegrate (A): ")), h("b", {}, fmtRatePct(res.base_rate))),
        h("div", {}, h("span", { class: "muted" }, pairedCopy("Variant win rate (B): ", "Varianten-Siegrate (B): ")), h("b", {}, fmtRatePct(res.variant_rate))),
        h("div", {}, h("span", { class: "muted" }, pairedCopy("Difference (B − A): ", "Differenz (B − A): ")), h("b", {}, fmtPp(res.difference_pp))),
        h("div", {}, h("span", { class: "muted" }, pairedCopy("95% CI (cluster): ", "95 %-CI (Cluster): ")), h("b", {}, fmtCiPp(res.difference_ci95_pp))),
        descriptiveMethod || !pairedHasInterval(res) ? null : h("div", {}, h("span", { class: "muted" }, `Look-CI (${res.decision_level_pct !== null && res.decision_level_pct !== undefined ? StudioUI.numFlex(res.decision_level_pct, 4) : "–"} %): `), h("b", {}, fmtCiPp(res.decision_ci_pp))),
        descriptiveMethod ? null : h("div", {}, pairedLookSignText(res)),
        h("div", {}, h("span", { class: "muted" }, pairedCopy("Pairs completed / planned: ", "Paare abgeschlossen / geplant: ")), h("b", {}, pairedCopy(`${StudioUI.num(res.pairs_completed, 0)} / ${maxPairs !== null ? StudioUI.num(maxPairs, 0) : "?"} (${StudioUI.num(res.pairs_censored, 0)} censored)`, `${StudioUI.num(res.pairs_completed, 0)} / ${maxPairs !== null ? StudioUI.num(maxPairs, 0) : "?"} (${StudioUI.num(res.pairs_censored, 0)} zensiert)`))),
        res.baseline_reuse && res.baseline_reuse.reused_count > 0
          ? h("div", {}, h("span", { class: "muted" }, pairedCopy("Base reuse (#1589): ", "Basis-Wiederverwendung (#1589): ")), h("b", {}, pairedCopy(`${StudioUI.num(res.baseline_reuse.reused_count, 0)} / ${StudioUI.num(res.baseline_reuse.total_base_games, 0)} reused · counter-check ${StudioUI.num(res.baseline_reuse.spot_checks_verified, 0)} / ${StudioUI.num(res.baseline_reuse.spot_checks_planned ?? res.baseline_reuse.spot_checks_verified, 0)} identical`, `${StudioUI.num(res.baseline_reuse.reused_count, 0)} / ${StudioUI.num(res.baseline_reuse.total_base_games, 0)} übernommen · Gegenprobe ${StudioUI.num(res.baseline_reuse.spot_checks_verified, 0)} / ${StudioUI.num(res.baseline_reuse.spot_checks_planned ?? res.baseline_reuse.spot_checks_verified, 0)} identisch`)))
          : null,
        res.derived_games && (res.derived_games.derived_count > 0 || res.derived_games.spot_checks_failed > 0)
          ? (() => {
            const dg = res.derived_games;
            const total = dg.total_variant_games;
            const derived = dg.derived_count;
            const played = total !== null && total !== undefined && derived !== null && derived !== undefined
              ? StudioUI.num(total - derived, 0) : "–";
            const derivedText = derived !== null && derived !== undefined ? StudioUI.num(derived, 0) : "–";
            if (dg.spot_checks_failed > 0) {
              const why = dg.refuted_reason === "missing_log" ? pairedCopy("could not be checked", "nicht prüfbar") : pairedCopy("differed", "abwich");
              return h("div", {}, h("span", { class: "muted" }, pairedCopy("Derived games: ", "Abgeleitete Partien: ")),
                h("b", {}, pairedCopy(`discarded (${StudioUI.num(dg.spot_checks_failed, 0)} spot check${dg.spot_checks_failed === 1 ? "" : "s"} ${why}), all games played`, `verworfen (${StudioUI.num(dg.spot_checks_failed, 0)} Stichprobe ${why}), alle Partien gespielt`)));
            }
            const verified = dg.spot_checks_verified;
            const checkText = verified !== null && verified !== undefined && verified >= 1
              ? pairedCopy(`${StudioUI.num(verified, 0)} spot checks replayed, all identical`, `Stichprobe ${StudioUI.num(verified, 0)} nachgespielt, alle gleich`)
              : pairedCopy("spot check not confirmed yet", "Stichprobe noch nicht belegt");
            return h("div", {}, h("span", { class: "muted" }, pairedCopy("Variant games played / derived: ", "Partien der Variante gespielt / abgeleitet: ")),
              h("b", {}, `${played} / ${derivedText} · ${checkText}`));
          })()
          : null,
        h("div", { title: pairedCopy("Pairing saves games only if the measured share is clearly below the value for independent games.", "Paarung spart Partien nur, wenn der gemessene Anteil deutlich unter dem Wert unabhängiger Partien liegt.") }, h("span", { class: "muted" }, pairedCopy("Discordant pairs (measured / expected if independent): ", "Diskordante Paare (gemessen / unabhängig erwartet): ")), h("b", {}, `${pairedNum(pairedKnown(res.variant_only_wins) && pairedKnown(res.baseline_only_wins) ? Number(res.variant_only_wins) + Number(res.baseline_only_wins) : null)}/${pairedNum(res.pairs_completed)} = ${fmtShare(res.discordant_share)} / ${fmtShare(res.discordant_share_if_independent)}`)),
        h("div", {}, h("span", { class: "muted" }, pairedCopy("Library slots: ", "Bibliotheksplätze: ")), h("b", {}, pairedAlignmentText(job.slot_alignment))),
        h("div", {}, h("span", { class: "muted" }, "Seeds: "), h("b", {}, job.seed_plan && job.seed_plan.first_seed !== null && job.seed_plan.first_seed !== undefined ? pairedCopy(`${job.seed_plan.first_seed} to ${job.seed_plan.last_seed} (consecutive)`, `${job.seed_plan.first_seed} bis ${job.seed_plan.last_seed} (fortlaufend)`) : pairedCopy("unknown", "unbekannt"))),
        h("div", {}, h("span", { class: "muted" }, "Bridge-JAR: "), h("code", { title: bridgeSha || "" }, bridgeSha ? String(bridgeSha).slice(0, 12) : "–")),
        h("div", {}, h("span", { class: "muted" }, pairedCopy("Epoch: ", "Epoche: ")), h("b", {}, epochLabel))),
      ...(res.warnings && res.warnings.length
        ? [h("ul", { class: "note" }, res.warnings.map((w) => h("li", {}, pairedServer(w))))]
        : []),
      renderValidityBlock(h, res.validity_block || job.validity_block),
      renderConsistencyTable(h, res.consistency_table || job.consistency_table),
      renderPairedSeedPairs(h, Array.isArray(job.seed_pairs) ? job.seed_pairs : pairedPairRows(res.pairs),
        { pairs_censored: res.pairs_censored, pairs_attempted: res.pairs_played,
          derived_game_ids: (res.pairs || []).filter((p) => p.variant_source === "derived").map((p) => p.variant_game_id) }, replayView, deps.token?.()),
      h("p", { class: "note note-compact" }, pairedCopy("SIMULATED_RESULT: same seeds, seats and opponent table. Simulation results never enter the tier list (weight 0).", "SIMULATED_RESULT: gleiche Seeds, Sitze und Gegner-Tisch. Simulationsergebnisse fließen nie in die Tierliste ein (Gewicht 0).")));
    monitor.append(sumBox);
  }
  return monitor;
}

function renderReadinessAuditBox(h, deps) {
  const box = h("div", { class: "sim-box", id: "readiness-audit-box" },
    h("h3", { class: "mt-0" }, pairedCopy("Simulator readiness of every card in the chosen deck", "Simulator-Bereitschaft für jede Karte des gewählten Decks")),
    h("p", { class: "note" }, pairedCopy("Checks explicitly, with numerator and denominator, against XMage card facts and pilot knowledge. Missing catalogs strictly report UNKNOWN, never a false PASS.", "Prüft explizit mit Zähler/Nenner gegen XMage-Card-Facts und Piloten-Wissen. Fehlende Kataloge melden strikt UNKNOWN, niemals ein Schein-PASS.")));

  const resultBox = h("div", { id: "readiness-audit-result" });
  const renderAudit = (audit) => {
    if (!audit) {
      resultBox.replaceChildren(h("p", { class: "muted" }, pairedCopy("Not checked yet.", "Noch nicht geprüft.")));
      return;
    }
    const badgeInfo = audit.status === "OK"
      ? ["good", pairedCopy("OK · fully simulator-ready", "OK · vollständig simulator-bereit")]
      : audit.status === "GAPS_FOUND"
        ? ["bad", pairedCopy("Gaps found", "Lücken gefunden")]
        : ["warn", pairedCopy("UNKNOWN · card data not readable", "UNKNOWN · Kartendaten nicht lesbar")];
    const nodes = [
      h("div", { class: "actions" }, h("span", { class: `pill ${badgeInfo[0]}` }, badgeInfo[1])),
    ];
    if (!audit.available) {
      nodes.push(h("p", { class: "note" }, pairedServer(audit.reason) || pairedCopy("Card data not available.", "Kartendaten nicht verfügbar.")));
      resultBox.replaceChildren(...nodes);
      return;
    }
    const d = audit.deck || {};
    nodes.push(
      h("div", { class: "sim-grid" },
        h("div", {}, h("span", { class: "muted" }, pairedCopy("Deck cards: ", "Deck-Karten: ")), h("b", {}, `${StudioUI.num(d.ready ?? 0, 0)} / ${StudioUI.num(d.total ?? 0, 0)} OK`)))
    );

    const allIssues = d.issues || [];
    if (allIssues.length) {
      nodes.push(
        h("h4", { class: "mt-2" }, pairedCopy(`Open simulator gaps (${StudioUI.num(allIssues.length, 0)})`, `Offene Simulator-Lücken (${StudioUI.num(allIssues.length, 0)})`)),
        h("div", { class: "table-wrap" }, h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, pairedCopy("Card", "Karte")), h("th", {}, "XMage"), h("th", {}, pairedCopy("Pilot knowledge", "Pilot-Wissen")))),
          h("tbody", {}, allIssues.slice(0, 40).map((item) => {
            return h("tr", {},
              h("td", {}, item.name),
              h("td", { title: item.sim_status || "" }, StudioUI.simStatusLabel(item.sim_status)),
              h("td", {}, item.pilot_known ? "OK" : pairedCopy("MISSING", "FEHLT")));
          }))))
      );
    } else {
      nodes.push(h("p", { class: "note mt-2" }, pairedCopy("All cards of the deck are covered by the XMage rules core and pilot knowledge.", "Alle Karten des Decks sind im XMage-Regelkern und Piloten-Wissen hinterlegt.")));
    }
    resultBox.replaceChildren(...nodes);
  };

  const runBtn = h("button", {
    type: "button",
    id: "readiness-audit-run",
    onclick: async () => {
      runBtn.disabled = true;
      resultBox.replaceChildren(h("p", { class: "muted" }, pairedCopy("Audit running …", "Audit läuft …")));
      try {
        const audit = await deps.api("/api/simulations/readiness-audit", "POST", {
          revision_id: deps.currentRevision(),
        });
        deps.setReadinessAudit(audit);
        renderAudit(audit);
      } catch (err) {
        resultBox.replaceChildren(h("p", { class: "muted" }, pairedCopy("Audit error: ", "Audit-Fehler: ") + deps.fail(err, true)));
      } finally {
        runBtn.disabled = false;
      }
    },
  }, pairedCopy("Audit simulator readiness now", "Simulator-Bereitschaft jetzt auditieren"));

  box.append(h("div", { class: "actions" }, runBtn), resultBox);
  renderAudit(deps.readinessAudit());
  return box;
}

function refreshPairedSlots(deps) {
  const { h } = deps;
  const monSlot = document.getElementById("paired-monitor-slot");
  if (monSlot) {
    const active = deps.activePaired();
    if (!active) pairedReplayView(deps, null);
    monSlot.replaceChildren(...(active ? [renderPairedMonitor(h, active, deps)] : []));
  }
  const histSlot = document.getElementById("paired-history-slot");
  if (histSlot) {
    const historyList = deps.pairedHistory() || [];
    if (!historyList.length) {
      histSlot.replaceChildren();
    } else {
      const compareSelected = deps.compareSelected || (deps._compareSelected = new Set());
      const compareState = deps.compareState || (deps._compareState = { axes: ["seats", "budget", "delta_pp"], showPlot: true });
      const compareSlot = h("div", { id: "paired-compare-slot" });
      const rerenderCompare = () => {
        if (typeof StudioRunCompare === "undefined") {
          compareSlot.replaceChildren();
          return;
        }
        const selectedItems = historyList.slice(0, 10).filter((it) => compareSelected.has(it.series_id));
        if (selectedItems.length >= 2) {
          compareSlot.replaceChildren(StudioRunCompare.renderComparePanel(h, selectedItems, compareState, rerenderCompare));
        } else {
          compareSlot.replaceChildren();
        }
      };
      histSlot.replaceChildren(
        h("h4", { class: "mt-2" }, pairedCopy("Saved overnight series", "Gespeicherte Nachtlauf-Serien")),
        h("div", { class: "table-wrap" }, h("table", {},
          h("thead", {}, h("tr", {}, h("th", {}, pairedCopy("Compare", "Vergleich")), h("th", {}, pairedCopy("Series", "Serie")), h("th", {}, pairedLocaleCopy("Method", "Methode")), h("th", {}, "Status"), h("th", {}, pairedCopy("Result", "Ergebnis")), h("th", { class: "num" }, pairedCopy("Difference", "Differenz")), h("th", {}, pairedCopy("Slots", "Plätze")), h("th", {}, pairedCopy("Guard", "Wächter")), h("th", {}, ""))),
          h("tbody", {}, historyList.slice(0, 10).map((item) => {
            const r = item.result || null;
            const mode = item.seed_plan?.run_mode;
            const v = pairedVerdictInfo(r, mode);
            const canonical = r && r.verdict ? pairedCanonicalVerdict(r, item) : null;
            const canResume = item.resumable !== undefined
              ? Boolean(item.resumable)
              : (item.status === "interrupted" || item.status === "cancelled" || item.status === "failed");
            let histResumeBtn = null;
            if (canResume) {
              histResumeBtn = h("button", {
                type: "button",
                class: "small primary",
                onclick: async () => {
                  histResumeBtn.disabled = true;
                  try {
                    const resumed = await deps.api(`/api/simulations/paired/${encodeURIComponent(item.series_id)}/resume`, "POST");
                    deps.setActivePaired(resumed);
                    deps.pollPaired(item.series_id);
                  } catch (err) {
                    deps.fail(err);
                    histResumeBtn.disabled = false;
                  }
                },
              }, pairedCopy("Resume", "Fortsetzen"));
            }
            const cmpCheckbox = h("input", {
              type: "checkbox",
              "aria-label": pairedCopy(`Compare series ${item.series_id}`, `Serie ${item.series_id} vergleichen`),
              checked: compareSelected.has(item.series_id),
              onchange: (ev) => {
                if (ev && ev.target && ev.target.checked) compareSelected.add(item.series_id);
                else compareSelected.delete(item.series_id);
                rerenderCompare();
              },
            });
            return h("tr", {},
              h("td", {}, cmpCheckbox),
              h("td", {}, h("code", {}, item.series_id)),
              h("td", {}, pairedMethodLabel(mode)),
              h("td", {}, item.status === "interrupted" ? pairedCopy("interrupted", "unterbrochen") : item.status),
              h("td", {}, canonical && mode === "decide" ? canonical.label : (v ? v[1] : pairedCopy(`${StudioUI.num(item.pairs_attempted ?? 0, 0)}/${item.budget_pairs !== null && item.budget_pairs !== undefined ? StudioUI.num(item.budget_pairs, 0) : "?"} pairs`, `${StudioUI.num(item.pairs_attempted ?? 0, 0)}/${item.budget_pairs !== null && item.budget_pairs !== undefined ? StudioUI.num(item.budget_pairs, 0) : "?"} Paare`))),
              h("td", { class: "num" }, r ? fmtPp(r.difference_pp) : "–"),
              h("td", { title: pairedAlignmentText(item.slot_alignment) }, pairedAlignmentShort(item.slot_alignment)),
              h("td", { class: "paired-guard", title: pairedGuardParts(item.determinism_guard).text }, pairedGuardParts(item.determinism_guard).short),
              h("td", {}, h("div", { class: "actions" },
                h("button", {
                  type: "button",
                  class: "small",
                  onclick: () => {
                    deps.setActivePaired(item);
                    refreshPairedSlots(deps);
                  },
                }, "Details"),
                histResumeBtn)));
          })))),
        compareSlot
      );
      rerenderCompare();
    }
  }
}

// The SIMULATE panel can remount while a start POST is pending. The API function is
// stable across its renders; the request retains only the latest mount's button updater.
const pairedStartRequests = new WeakMap();

function renderPairedComparisonSection(body, deps) {
  const { h, api } = deps;
  const pBox = h("div", { class: "sim-box", id: "paired-series-box" },
    h("h3", { class: "mt-0" }, pairedCopy("Compare two revisions overnight", "Zwei Stände über Nacht vergleichen")),
    h("p", { class: "note" }, pairedCopy("Compares base (A) against variant (B) on identical seeds, seats and opponent tables. Sequential O'Brien-Fleming looks end the run automatically when the gap is clear; cancelled games censor the pair without counting a loss.", "Vergleicht Basis (A) gegen Variante (B) auf identischen Seeds, Sitzen und Gegner-Tischen. Sequentielle Looks nach O'Brien-Fleming beenden den Lauf automatisch bei eindeutigem Abstand; abgebrochene Spiele zensieren das Paar ohne Verlustwertung."))
  );

  const curRev = deps.currentRevision() || "";
  const baseSelect = h("select", { id: "paired-base-select" }, h("option", { value: "" }, pairedCopy("Loading revisions …", "Stände laden …")));
  const varSelect = h("select", { id: "paired-variant-select" },
    curRev ? h("option", { value: curRev }, curRev) : h("option", { value: "" }, pairedCopy("Loading revisions …", "Stände laden …")));
  const podSelect = h("select", { id: "paired-pod-select" },
    h("option", { value: "precon" }, "Precon (Lorehold, Animated Army, Token Triumph, …)"),
    h("option", { value: "mixed" }, "Mixed (Kaervek, Animated Army, Lorehold, …)"),
    h("option", { value: "optimized" }, "Optimized (Eldrazi, Kaervek, Hosts of Mordor, …)")
  );
  const tableSelect = h("select", { id: "paired-table-size-select" },
    pairedTableOptions().map((opt) => h("option", { value: String(opt.seats), selected: opt.seats === PAIRED_DEFAULT_SEATS }, opt.label)));
  tableSelect.value = String(PAIRED_DEFAULT_SEATS);
  const budgetSelect = h("select", { id: "paired-budget-select" });
  const fillBudgets = (seats, rotate) => {
    const keep = pairedDefaultBudget(seats, rotate);
    budgetSelect.replaceChildren(...pairedBudgetOptions(seats, rotate).map((opt) => h("option", { value: String(opt.value), selected: opt.value === keep }, opt.label)));
    budgetSelect.value = String(keep);
  };
  const lookSelect = h("select", { id: "paired-look-select" },
    h("option", { value: "4", selected: true }, pairedCopy("every 4 pairs", "alle 4 Paare")),
    h("option", { value: "5" }, pairedCopy("every 5 pairs", "alle 5 Paare")),
    h("option", { value: "10" }, pairedCopy("every 10 pairs", "alle 10 Paare")),
    h("option", { value: "20" }, pairedCopy("every 20 pairs", "alle 20 Paare"))
  );
  const seedInput = h("input", { type: "number", value: "1000", class: "seed-input", id: "paired-seed-input" });
  const thresholdInput = h("input", { type: "number", value: "0", step: "0.5", class: "seed-input", id: "paired-threshold-input" });
  const workersInput = h("input", { type: "number", value: "4", min: "1", max: "16", class: "seed-input", id: "paired-workers-input" });
  const modePresets = {
    decide: { label: pairedLocaleCopy("Decide: use planned interim checks to stop when the threshold is resolved.", "Entscheiden: nutzt geplante Zwischenprüfungen, um zu stoppen, sobald die Schwelle entschieden ist."), look: "4" },
    estimate: { label: pairedLocaleCopy("Estimate: run the full budget and report the difference with its confidence interval.", "Schätzen: spielt das volle Budget und zeigt die Differenz mit Konfidenzintervall."), look: null },
    explore: { label: pairedLocaleCopy("Explore: use a small starting budget and label the result as exploratory.", "Erkunden: nutzt ein kleines Startbudget und kennzeichnet das Ergebnis als Erkundung."), look: "4" },
  };
  const modeSelect = h("select", { id: "paired-mode-select" },
    h("option", { value: "decide" }, pairedLocaleCopy("Decide", "Entscheiden")),
    h("option", { value: "estimate" }, pairedLocaleCopy("Estimate", "Schätzen")),
    h("option", { value: "explore" }, pairedLocaleCopy("Explore", "Erkunden")));
  const modeNote = h("p", { class: "note note-compact", id: "paired-mode-note" }, modePresets.decide.label);
  const gamesPerJvmInput = h("input", { type: "number", value: "16", min: "1", max: "24", class: "seed-input", id: "paired-games-per-jvm-input" });
  const targetInput = h("input", { type: "number", value: "5", min: "1", max: "100", step: "0.5", class: "seed-input", id: "paired-target-input" });
  const rotateCheck = h("input", { type: "checkbox", checked: true, id: "paired-rotate-check" });
  const rotateText = h("span", { id: "paired-rotate-text" }, pairedCopy(`Rotate seats 1–${PAIRED_DEFAULT_SEATS}`, `Sitze 1–${PAIRED_DEFAULT_SEATS} rotieren`));
  const tableNote = pairedLockNote() ? h("p", { class: "note note-compact", id: "paired-table-note" }, pairedLockNote()) : null;
  const startBtn = h("button", { type: "submit", class: "primary", id: "paired-start-btn" }, pairedCopy("Start overnight run", "Nachtlauf starten"));
  const startErrorSlot = h("div", { id: "paired-start-error" });

  const tableSeats = () => Math.max(PAIRED_MIN_SEATS, Math.min(PAIRED_MAX_SEATS, parseInt(tableSelect.value, 10) || PAIRED_DEFAULT_SEATS));
  const tableLocked = () => tableSeats() > PAIRED_RELEASED_SEATS;
  fillBudgets(PAIRED_DEFAULT_SEATS, true);
  const estLine = h("p", { class: "note", id: "paired-estimate" }, estimatePairedText(budgetSelect.value, workersInput.value, tableSeats()));
  const planBox = h("div", { class: "note", id: "paired-plan" });
  const updateEstimate = () => {
    estLine.textContent = estimatePairedText(budgetSelect.value, workersInput.value, tableSeats());
  };
  const updateStartButton = () => {
    startBtn.disabled = pairedStartRequests.has(api) || tableLocked();
  };
  const pendingStart = pairedStartRequests.get(api);
  if (pendingStart) pendingStart.updateButton = updateStartButton;
  const updateTable = () => {
    rotateText.textContent = pairedCopy(`Rotate seats 1–${tableSeats()}`, `Sitze 1–${tableSeats()} rotieren`);
    updateStartButton();
  };
  let planRequest = 0;
  const refreshPlan = async () => {
    const mine = ++planRequest;
    try {
      const planned = await loadPairedTablePlan(deps.api, budgetSelect.value, { seats: tableSeats(), rotate: rotateCheck.checked, pod: podSelect.value }, thresholdInput.value, pairedTargetQuery(targetInput.value));
      if (mine !== planRequest) return;
      // What the budget can show and the warning stay in sight; the working behind them is one click away.
      const row = (line) => h("p", { class: "note note-compact" }, line);
      const [finding, ...working] = planned.lines;
      const cost = planned.cost && typeof renderPlanCost === "function" ? renderPlanCost(h, planned.cost) : null;
      const warning = cost ? Array.from(cost.children).find((node) => node.id === "paired-plan-warning") : null;
      const open = Boolean(planBox.querySelector && planBox.querySelector("details[open]"));
      const table = planned.table ? pairedTableLines(planned.table) : [];
      // a rotation or block that does not come out even stays in sight as well
      const even = !planned.table || (planned.table.rotate_seats === false || planned.table.seat_mode === "fixed_test_seat" ? planned.table.block_complete : planned.table.rotation_complete);
      const uneven = even ? [] : table.splice(1, 1);
      planBox.replaceChildren(...(finding ? [row(finding)] : []), ...uneven.map(row), ...(warning ? [warning] : []),
        h("details", { class: "paired-more", open }, h("summary", {}, pairedCopy("How this plan is calculated", "So ist dieser Plan gerechnet")),
          ...[...table, ...working].map(row), ...(cost ? [cost] : [])));
    } catch (error) {
      if (mine === planRequest) planBox.replaceChildren(h("p", { class: "note note-compact" }, pairedCopy(`Planning not available (unknown): ${deps.fail(error, true)}`, `Planung nicht verfügbar (unbekannt): ${deps.fail(error, true)}`)));
    }
  };
  tableSelect.addEventListener("change", () => { fillBudgets(tableSeats(), rotateCheck.checked); updateTable(); updateEstimate(); refreshPlan(); });
  podSelect.addEventListener("change", refreshPlan);
  budgetSelect.addEventListener("change", () => { updateEstimate(); refreshPlan(); });
  rotateCheck.addEventListener("change", () => { fillBudgets(tableSeats(), rotateCheck.checked); updateEstimate(); refreshPlan(); });
  thresholdInput.addEventListener("change", refreshPlan);
  targetInput.addEventListener("change", refreshPlan);
  const applyModeToForm = () => {
    const preset = modePresets[modeSelect.value] || modePresets.decide;
    modeNote.textContent = preset.label;
    if (modeSelect.value === "estimate") {
      lookSelect.disabled = true;
      lookSelect.title = pairedLocaleCopy("Fixed budget", "Festes Budget");
    } else {
      lookSelect.disabled = false;
      lookSelect.title = "";
      if (preset.look && Array.from(lookSelect.options).some((o) => o.value === preset.look)) {
        lookSelect.value = preset.look;
      }
      if (modeSelect.value === "explore" && budgetSelect.options.length) {
        budgetSelect.value = budgetSelect.options[0].value;
        updateEstimate();
      }
    }
    refreshPlan();
  };
  modeSelect.addEventListener("change", applyModeToForm);
  workersInput.addEventListener("change", updateEstimate);
  workersInput.addEventListener("input", updateEstimate);
  updateTable();
  refreshPlan();

  const form = h("form", {
    class: "sim-form",
    onsubmit: async (e) => {
      e.preventDefault();
      if (pairedStartRequests.has(api)) return;
      startErrorSlot.replaceChildren();
      if (!baseSelect.value || !varSelect.value) {
        deps.toast(pairedCopy("Choose base (A) and variant (B).", "Bitte Basis (A) und Variante (B) wählen."));
        return;
      }
      if (baseSelect.value === varSelect.value) {
        deps.toast(pairedCopy("Base (A) and variant (B) must be different revisions.", "Basis (A) und Variante (B) müssen verschiedene Stände sein."));
        return;
      }
      if (tableLocked()) {
        deps.toast(pairedLockNote());
        return;
      }
      const request = { updateButton: updateStartButton };
      pairedStartRequests.set(api, request);
      updateStartButton();
      try {
        const res = await deps.api("/api/simulations/paired", "POST", {
          base_revision_id: baseSelect.value,
          run_mode: modeSelect.value,
          variant_revision_id: varSelect.value,
          pod: podSelect.value,
          // the usual four-seat table is named by its pod as before; another size is sent explicitly
          ...(tableSeats() === PAIRED_DEFAULT_SEATS ? {} : { table_size: tableSeats() }),
          budget_pairs: parseInt(budgetSelect.value, 10),
          look_every_pairs: modeSelect.value === "estimate"
            ? (parseInt(budgetSelect.value, 10) || 40)
            : (parseInt(lookSelect.value, 10) || 4),
          base_seed: parseInt(seedInput.value, 10),
          rotate_seats: rotateCheck.checked,
          threshold_pp: parseFloat(thresholdInput.value) || 0.0,
          workers: Math.max(1, Math.min(16, parseInt(workersInput.value, 10) || 4)),
          games_per_jvm: Math.max(1, Math.min(24, parseInt(gamesPerJvmInput.value, 10) || 16)),
        });
        deps.setActivePaired(res);
        refreshPairedSlots(deps);
        deps.pollPaired(res.series_id);
      } catch (err) {
        if (typeof StudioUI !== "undefined" && typeof StudioUI.renderErrorCard === "function" && typeof StudioUI.classifyError === "function") {
          startErrorSlot.replaceChildren(StudioUI.renderErrorCard(
            StudioUI.classifyError(err, { context: "batch" }),
            {
              retry: () => (typeof form.requestSubmit === "function" ? form.requestSubmit() : startBtn.click()),
              build: () => { if (typeof deps.goBuild === "function") deps.goBuild(); },
            },
          ));
        }
        deps.fail(err);
      } finally {
        if (pairedStartRequests.get(api) === request) {
          pairedStartRequests.delete(api);
          request.updateButton();
        }
      }
    },
  },
    h("label", {}, pairedCopy("Base (A)", "Basis (A)"), baseSelect),
    h("label", {}, pairedCopy("Variant (B)", "Variante (B)"), varSelect),
    h("label", {}, pairedCopy("Opponent table", "Gegnertisch"), podSelect),
    h("label", {}, pairedCopy("Table size", "Tischgröße"), tableSelect),
    h("label", {}, pairedLocaleCopy("Method", "Methode"), modeSelect),
    h("label", {}, "Budget", budgetSelect),
    h("details", { class: "paired-more", id: "paired-more" }, h("summary", {}, pairedCopy("Stop rule, seeds and machine load", "Stoppregel, Seeds und Rechnerlast")), h("div", { class: "sim-form" },
    h("label", {}, pairedCopy("Sequential look", "Sequential-Look"), lookSelect),
    h("label", {}, pairedCopy("Threshold (pp)", "Schwelle (pp)"), thresholdInput),
    h("label", {}, pairedCopy("Target difference (pp)", "Ziel-Differenz (pp)"), targetInput),
    h("label", {}, pairedCopy("Base seed", "Basis-Seed"), seedInput),
    h("label", {}, "Worker", workersInput),
    h("label", {}, pairedCopy("Games / JVM", "Partien / JVM"), gamesPerJvmInput),
    h("label", { class: "paired-check" }, rotateCheck, rotateText))),
    startBtn
  );

  // a value the browser refuses may sit in the folded part: open it, or the start fails without a word
  form.addEventListener("invalid", (event) => { const fold = event.target.closest("details"); if (fold) fold.open = true; }, true);
  const monSlot = h("div", { id: "paired-monitor-slot" });
  const histSlot = h("div", { id: "paired-history-slot" });
  pBox.append(form, startErrorSlot, modeNote, ...(tableNote ? [tableNote] : []), estLine, planBox, monSlot, histSlot);

  body.append(pBox, renderReadinessAuditBox(h, deps));
  refreshPairedSlots(deps);

  const tok = deps.token();
  loadPairedOptions(deps).then((opts) => {
    if (!deps.isCurrent(tok) || !opts.length) return;
    const preset = deps.pairedPreset ? deps.pairedPreset() : null;
    if (preset && deps.clearPairedPreset) deps.clearPairedPreset();
    const list = opts.slice();
    if (preset && preset.baseRef && !list.some((o) => o.ref === preset.baseRef)) {
      list.push({ ref: preset.baseRef, label: pairedCopy(`Revision ${preset.baseRef.slice(0, 20)}`, `Stand ${preset.baseRef.slice(0, 20)}`) });
    }
    if (preset && preset.variantRef && !list.some((o) => o.ref === preset.variantRef)) {
      list.push({ ref: preset.variantRef, label: pairedCopy(`Revision ${preset.variantRef.slice(0, 20)}`, `Stand ${preset.variantRef.slice(0, 20)}`) });
    }
    const defaultVar = (preset && preset.variantRef && list.some((o) => o.ref === preset.variantRef))
      ? preset.variantRef
      : ((curRev && list.some((o) => o.ref === curRev)) ? curRev : list[0].ref);
    const defaultBase = (preset && preset.baseRef && list.some((o) => o.ref === preset.baseRef))
      ? preset.baseRef
      : (list.find((o) => o.ref.startsWith("repo:")) || list.find((o) => o.ref !== defaultVar) || list[0]).ref;
    baseSelect.replaceChildren(...list.map((o) => h("option", { value: o.ref, selected: o.ref === defaultBase }, o.label)));
    varSelect.replaceChildren(...list.map((o) => h("option", { value: o.ref, selected: o.ref === defaultVar }, o.label)));
  }).catch(() => {});
}

function pairedConditionsMeta(job, res, mode) {
  const j = job || {};
  const r = res || null;
  const validSeats = (v) => (Number.isInteger(v) && v >= 2 ? v : null);
  const seatsFromList = (list) => (Array.isArray(list) && list.length >= 1 ? list.length + 1 : null);
  const seats = validSeats(j.table_size)
    ?? validSeats(j.table && j.table.seats)
    ?? validSeats(j.table && j.table.table_size)
    ?? seatsFromList(j.table && j.table.opponents)
    ?? seatsFromList(j.opponent_deck_ids)
    ?? seatsFromList(j.opponent_ids)
    ?? null;
  const policy = typeof j.mulligan_policy === "string" && j.mulligan_policy.trim() ? j.mulligan_policy.trim() : null;
  const rawPilot = (r && r.validity_block && r.validity_block.pilot_fingerprint)
    || (j.validity_block && j.validity_block.pilot_fingerprint)
    || j.pilot
    || null;
  const pilot = typeof rawPilot === "string" && rawPilot.trim() ? rawPilot.trim() : null;
  const reuse = (r && r.baseline_reuse) || j.baseline_reuse;
  let seedOrigin = typeof j.seed_origin === "string" && j.seed_origin.trim() ? j.seed_origin.trim() : null;
  if (reuse && typeof reuse === "object" && Number.isInteger(reuse.reused_count) && reuse.reused_count >= 0) {
    seedOrigin = reuse.reused_count > 0 ? pairedCopy("reused", "wiederverwendet") : pairedCopy("fresh", "frisch");
  }
  return {
    seats,
    policy,
    pilot,
    mode: pairedMethodLabel(mode),
    seedOrigin,
  };
}

function formatConditionsLine(meta) {
  const m = meta || {};
  const seats = Number.isInteger(m.seats) && m.seats >= 2 ? pairedCopy(`${m.seats} seats (pod)`, `${m.seats} Sitze (Pod)`) : pairedCopy("Seats: unknown", "Sitze: unbekannt");
  const policy = typeof m.policy === "string" && m.policy.trim() ? `Policy: ${m.policy.trim()}` : null;
  const pilotText = typeof m.pilot === "string" && m.pilot.trim() ? pairedServer(m.pilot.trim()) : pairedCopy("unknown", "unbekannt");
  const pilot = `Pilot: ${pilotText}`;
  const mode = pairedCopy(`Mode: ${m.mode || "unknown"}`, `Modus: ${m.mode || "unbekannt"}`);
  const seeds = `Seeds: ${m.seedOrigin || m.seed_origin || pairedCopy("unknown", "unbekannt")}`;
  return [seats, policy, pilot, mode, seeds].filter(Boolean).join(" · ");
}

if (typeof module !== "undefined") {
  module.exports = {
    renderPairedWorkerHealth,
    pairedConditionsMeta,
    formatConditionsLine,
  };
}
