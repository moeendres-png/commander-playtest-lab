# B1 v4-Amendment-Entwurf (Fresh-Eye-Funde 2026-12-12, NICHT aktiviert)
Basis v3 3.0.0 unverändert. Produktion BLOCKED, Pilot NOT_RUN.
1. Paar-Referenz (§7.2): Experten widersprechen + Adjudicator Gleichstand
   => Referenz = Tie (kein Mehrheitssieger), zählt als Referenz-Tie,
   nicht im Konkordanz-Nenner gerichteter Referenzen; 60/60-Vollständigkeit
   bleibt (Tie ist vollständige Referenz).
2. `mean|Δeff|>=1` (§8.3) wird erst NACH Entblindung geprüft
   (Entscheidungsfähigkeit), nie vorher an versiegelten Δ.
3. Bootstrap-Pinning: contract_hash = SHA-256 der Freeze-Datei (hex),
   context_id = `<commander>|B3|6P|<strategy>@<version>`, PCG64-State/Inc-
   Ableitung wie b4-harness (SHA256 material‖0x00‖pcg-state/inc) ist die
   gepinnte Implementierung, nicht NumPy SeedSequence.
4. Human-Reihenfolge: holistisch -> Komponenten -> Paare (je Experte),
   Adjudicator holistisch vor Paar-Adjudikation.
Status: Entwurf; Aktivierung nur als v4.0.0-Vollversion nach Fresh-Eye+Hans-Go.
