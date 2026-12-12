# Modell A — begrenzte additive externe Evidenz (2026-12-12)

`G = clamp(H + Δ, 0, 100)`, `|Δ| ≤ 4`. Blindurteil H unverändert gespeichert;
H, Δ-Komponenten und G getrennt ausgewiesen. Simulation, Preise, Besitz,
Salt und Views sind keine Eingaben.

- **U Nutzung:** primäre B3-Kohorte, Shrinkage (50 Pseudo-Decks) zur Rollen-
  referenz (Median der B3-Inclusion gleicher Primärrolle), nur der über die
  Unsicherheit hinausgehende positive Effekt: `U=min(1,max(0,L95(p̃−p_role))/0,20)`,
  Mindest-n 100 effektive Decks. TAM nur gekappte EDHREC-Listen (Abwesenheit
  ≠ 0, kein Signal), Chulane EDHREC-B3-Inclusion.
- **P Playgroup:** Intervall `[L,U]` pp, `d*=L` falls L>0, `U` falls U<0, sonst 0;
  `P=clip(n_eff/(n_eff+200)·d*/10,−1,1)`, Mindest-n 200 je Gruppe.
- **Q Guides (nur TAM):** `Q=Σq/(n+2)·t`, q=±1 je Quelle/Karte, t=1
  (Guides sind 4er-Tisch, kein 6–8P-Beleg — ehrlich offen).
- **Doppelzählung:** ein Signal je `evidence_family_id`, `lineage_id` geführt;
  Archidekt/Moxfield→EDHREC (Inclusion/Synergy/Lift) = eine Nutzungsfamilie.
- **Kombination:** Gewichte U 0,4 / P 0,4 / Q 0,2, über qualifizierende
  Familien renormiert; keine qualifizierende Evidenz ⇒ Δ=0 mit Status
  `NO_QUALIFYING_EVIDENCE` (fehlend ist nicht gemessene 0 der Karte).
- Parameter (Kappe 4, Shrinkage 50/200, Skalen 0,20/10pp, Mindest-n) sind
  initiale Testparameter, vor Validierung eingefroren.

## Ergebnis (7.978 Karten, provisorisch, Gates NOT PASSED)
Siehe `reports/summary.json`. Ehrliche Asymmetrie: Δ ist nie negativ, weil
U per Design nur positiv zählt und P/Q selten qualifizieren — Δ ist damit
ein gedeckelter Evidenz-Bonus, keine symmetrische Korrektur. Vor Produktion
entscheiden, ob U auch negativ zählen darf.

Fresh-Eye-Befunde gefixt: Lineage-Dedup, NaN-CI-Ablehnung, Komponenten-
Provenienz (n_with/CI/Votes), SE auf echtem n, Rollen-Mindestkohorte 20.
Offen als Owner-Entscheid: Δ einseitig positiv (nur Aufwertung), Renormierung
gibt Einzelfamilien Vollgewicht, TAM-Rollenreferenz selektionsverzerrt
(Capped Lists) vs. Chulane fast absolut — nicht deckübergreifend vergleichbar.
