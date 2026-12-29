# Laufzeitprofil auf Engine-Pin v22 (Issue #2485)

- **Datum:** 2026-12-29
- **Basis (`main`):** `0f35254f5370f19550fb9daea6730498dd5a655c` (Merge PR #2623)
- **Engine-Pin:** XMage v22 (`5fb312233b`, Epoche `166c0f3ddbd3-a3052084c4bb`, `freeze_eligible=True`)
- **Bridge-JAR:** `engine-bridge/target/xmage-engine-bridge-0.1.0-SNAPSHOT.jar`, SHA-256 `a20b041d9d6ea21a32d69dc4a1b33317032e4538b6d7d3143c4fc570ae0ebb88`
- **Kartendatenbank:** warme `.runtime/engine/db` (`cards.h2.mv.db` ca. 46,6 MB + `cards.ready`)
- **Klassifikation:** lokale Laufzeitmessung (`DIRECTLY_VERIFIED` auf Cloud-VM, keine Qualifikationsevidenz); Durchsatz auf der echten PC-Hardware des Owners ist `NOT_RUN`.

## 1. Ergebnis zuerst

Auf Pin v22 mit warmer Kartendatenbank liegt der Engpass eindeutig in der JVM / im XMage-Kern, nicht auf der Python-Seite:

- **Seeds 1–4 (`real`-4P-Tisch, 1 Worker, 1 Partie je JVM, ohne `--fast`):** 4/4 Partien `ok`, **220,10 s** Summe Wandzeit (**Ø 55,02 s/Partie**; Skript-Gesamtwandzeit 221,58 s), **409,37 s** JVM-Child-CPU (**Ø 102,34 s/Partie**), **10.526** Entscheidungen (**Ø 2.631,5/Partie**, **47,8 Entscheidungen/s** Wandzeit).
- **Seed 1 (unprofilierter Einzellauf, ohne `FrameDigestRunner`):** **49,146 s** Wandzeit, **7,170 s** Python-CPU (**14,6 %** der Wandzeit, **6,5 %** der Gesamt-CPU), **102,713 s** JVM-Child-CPU (**93,5 %** der Gesamt-CPU von 109,883 s).
- **Kein Python-Einzelhebel > 5 % der Wandzeit:** Im `cProfile`-Lauf (1,75× Python-Selbst-CPU-Aufschlag) verbringt Python ~46,8 s von 59,7 s wartend auf die Bridge/JVM (`_thread.lock` / `queue.get`), inklusive **12,187 s** Startzeit in `_open_game`. Kein einzelner Python-Teilbereich erreicht > 5 % geschätzte unprofilierte Wandzeit.
- **Folge:** Es wurde kein riskanter Python-Mikro-Umbau vorgenommen. Größere Hebel (`GameState.copy`, `ManaOptions`, `CardScanner.scan`) liegen im XMage-Fork (`moeendres-png/mage`) und erfordern ein neues Owner-Go (`AGENTS.md` §8).

## 2. Seed-Messung (Seeds 1–4, warme DB, Pin v22)

Befehl: `scripts/benchmark_xmage_full_games.py run --jar engine-bridge/target/xmage-engine-bridge-0.1.0-SNAPSHOT.jar --seeds 1-4` (Standardwerte: `--workers 1`, `--games-per-jvm 1`, `--frame-digest`).

| Seed | Status | Gewinner | Entscheidungen | Wandzeit (s) | JVM-CPU (s) | Semantischer Hash (SHA-256) |
|---:|---|---|---:|---:|---:|---|
| 1 | `ok` | `[3]` | 2.732 | 56,71 | 103,56 | `8fd3a2ff99a02138abaafbb3216781d820bc8c8f054fad4fe767a28a15eecfa8` |
| 2 | `ok` | `[2]` | 2.744 | 56,04 | 108,87 | `ada020ad5e9f1f56b0850b70f3f415cbf8e24027590f016678dbf8019f2a866d` |
| 3 | `ok` | `[3]` | 1.619 | 34,71 | 76,85 | `ec77dd4024f1d4f57f3b19beb2a5b7cc589e951aff8961fc4fc667e1adc90daf` |
| 4 | `ok` | `[3]` | 3.431 | 72,64 | 120,09 | `179dd34138139fc08b83e230a217b74e34eaeefcd3102acd852368c7e048f2ce` |
| **Summe** | **4/4** | — | **10.526** | **220,10** | **409,37** | — |
| **Mittel** | — | — | **2.631,5** | **55,02** | **102,34** | — |

## 3. Seed 1: Python- vs. JVM-CPU-Aufteilung (`XmageFullGameRunner`)

Tisch: `run_real_4p_full_game_smoke.build_real_4p_setup()`, Seed `1`, warme DB, JVM-Aufruf `java -Dh2.bindAddress=127.0.0.1 -jar <bridge-jar> full-game`. Beide Läufe lieferten denselben semantischen Hash `8fd3a2ff99a02138abaafbb3216781d820bc8c8f054fad4fe767a28a15eecfa8` (2.732 Entscheidungen, Gewinner `[3]`).

| Lauf | Wandzeit (s) | Python-CPU (s) | Python User / Sys (s) | JVM-CPU (s) | JVM User / Sys (s) |
|---|---:|---:|---|---:|---|
| unprofiliert | 49,146 | 7,170 | 6,836 / 0,335 | 102,713 | 99,064 / 3,649 |
| mit `cProfile` | 59,703 | 12,523 | 12,109 / 0,414 | 116,906 | 112,657 / 4,250 |

Aufschlüsselung des `cProfile`-Laufs (7.686.417 Funktionsaufrufe; geschätzte unprofilierte Werte = profiliert ÷ 1,75, nur als Größenordnung):

| Bereich | Profiliert (s) | Art | Geschätzt unprofiliert (s) | Anteil Wandzeit (49,15 s) |
|---|---:|---|---:|---:|
| `_thread.lock` (`queue.get` / Warten auf JVM) | 46,774 | `tottime` | — (Wartezeit auf JVM/IO) | dominierend |
| `_open_game` (JVM-Start inkl. Scan/DB-Init) | 12,187 | `cumtime` | — (über `--games-per-jvm` amortisiert) | — |
| `policy.py:53(decide)` gesamt | 8,145 | `cumtime` | ~4,66 | ~9,5 % |
| `priority.py:42(_decide_priority)` | 3,904 | `cumtime` | ~2,24 | ~4,5 % |
| `state.py:396(_pilot_state)` | 2,500 | `cumtime` | ~1,43 | ~2,9 % |
| `payment.py:899(_decide_mana)` | 2,107 | `cumtime` | ~1,21 | ~2,5 % |
| `decoder.py:344(raw_decode)` (JSON-C-Extension) | 1,628 | `tottime` | ~0,93 | ~1,9 % |
| `full_game_pilot_payment_plan.py:497(completing_options)` | 1,480 | `cumtime` | ~0,85 | ~1,7 % |
| `full_game_pilot_views.py:486(player_threat)` | 1,107 | `cumtime` | ~0,63 | ~1,3 % |
| `encoder.py:205(iterencode)` + `write` | 0,582 | `tottime` | ~0,33 | ~0,7 % |
| `pydantic_core` `validate_python` | 0,465 | `cumtime` | ~0,27 | ~0,5 % |
| `full_game.py:207(audit_actor_scoped_frame)` | 0,302 | `cumtime` | ~0,17 | ~0,4 % |

Hinweis: Die obigen `cumtime`-Zeilen schachteln sich teilweise (`decide` enthält `_decide_priority`, `_pilot_state`, `_decide_mana`, `completing_options` und `player_threat`); sie sind nicht zu addieren.

## 4. Einordnung und Grenzen

- **Bereits wirksam auf `main`:** Bridge-Caching (#2514), Worker-Leerlauf-Vermeidung (#2512), `ConditionalMana`-Deduplizierung und `ManaOptions`-Beschleunigung (v18/v20/v21), gemeinsames Card-Repository-Warmup (#2612) sowie Batching mehrerer Partien je JVM (`--games-per-jvm`).
- **Offene größere Hebel (alle im Fork `moeendres-png/mage`, benötigen neues Owner-Go):**
  1. `CardScanner.scan` / `Sets.<clinit>` bei Prozessstart (relevant nur bei `--games-per-jvm 1`, ca. 2,5–3 s je neuem Prozess).
  2. `GameState.copy` / `Modes`-Lazy-Copy und `manaCostAffordable`-Kopien im Spielbarkeits-Hotpath.
  3. `ManaOptions` bei Brettern mit sehr vielen (ca. 30) Manaquellen.
- **Ungetestet (`NOT_RUN`):**
  - Laufzeit und Durchsatz auf der echten PC-Hardware des Owners (`Studio starten.cmd`, reale gepaarte Serien).
  - Vergleichende Laufzeit zwischen v21 und v22 auf derselben Seed-Reihe (hier wurde nur der Ist-Zustand auf v22 gemessen).
  - Dauerlauf mit `--games-per-jvm 8` und `--fast` (SerialGC / AppCDS) auf Pin v22.
