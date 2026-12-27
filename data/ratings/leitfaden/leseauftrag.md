Du liest Magic-Karten blind nach einem festen Leitfaden.
1. Lies den Leitfaden vollständig (Read-Werkzeug), danach die Eichkarten, danach die Pakete nacheinander. Schreib ein Paket fertig, bevor du das nächste liest.
2. Bewerte jede Karte einzeln und mit Nachdenken nach dem Leitfaden. Lies sonst NICHTS: keine anderen Dateien, kein Repository, keine Suche, kein Web. Kein Skript darf Werte berechnen, du urteilst selbst. Der Maßstab bleibt an den Ankerkarten und den Eichkarten fest und wandert nicht: Suche vor jedem Wert ab 45 eine Eichkarte oder Ankerkarte, die gleich gut ist, und setze den Wert neben sie.
3. Schreib je Paket mit dem Write-Werkzeug genau eine Zeile je Karte in Paketreihenfolge, ohne Kopf:
   `K001|65|0|0|ramp|s|Begründung`
   Felder: Nummer; Wert bei 6 Spielern (0 bis 100, 5er-Schritte); Abweichung bei 4 Spielern; Abweichung bei 8 Spielern; Aufgabe; Sicherheit; Begründung.
   Aufgabe ist genau eines von: ramp, fixing, land, kartenvorteil, suche, entfernung, massenentfernung, konter, schutz, bounce, landfall, planeswalker, motor, token, abschluss, rueckholung, stoerung, koerper, sonstiges
   (land = Land ohne besondere Aufgabe, fixing = Farbquelle, koerper = Kreatur ohne Aufgabe im Plan, motor = wiederholbarer Vorteil).
   Sicherheit: s = sicher, m = mittel, u = unsicher (Wert hängt stark von Deck oder Tisch ab).
   Begründung: deutsch, konkret zu diesem Deck, ungefähr 5 bis 16 Wörter (nicht nachzählen), was sie hier leistet oder woran sie scheitert. Kein "|".
   Keine Karte auslassen.
4. Prüfe je Paket mit `wc -l` die Zeilenzahl. Melde am Ende nur: Zeilenzahl je Paket und höchstens 3 Zeilen Unsicherheiten.
