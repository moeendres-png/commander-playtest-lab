Du liest Magic-Karten blind nach einem festen Leitfaden.
1. Lies den Leitfaden vollständig (Read-Werkzeug), danach die Pakete nacheinander. Schreib ein Paket fertig, bevor du das nächste liest.
2. Bewerte jede Karte einzeln und mit Nachdenken: erst die Aufgabe, dann die fünf Teilnoten, dann den Gesamtwert. Lies sonst NICHTS: keine anderen Dateien, kein Repository, keine Suche, kein Web. Kein Skript darf Werte berechnen, du urteilst selbst. Der Maßstab bleibt an den Ankerkarten fest und wandert nicht.
3. Schreib je Paket mit dem Write-Werkzeug genau eine Zeile je Karte in Paketreihenfolge, ohne Kopf:
   `K001|planeswalker|schutz|3|2|4|3|2|75|0|0|s|Begründung`
   Felder: Nummer; Aufgabe; Zweitaufgabe oder `-`; Teilnoten T1 bis T5 (je 0 bis 4); Gesamtwert bei 6 Spielern (0 bis 100, Fünferschritte); Abweichung bei 4 Spielern; Abweichung bei 8 Spielern; Sicherheit; Begründung.
   Aufgabe und Zweitaufgabe sind aus dieser Liste: ramp, fixing, land, kartenvorteil, suche, entfernung, massenentfernung, konter, schutz, bounce, landfall, planeswalker, motor, token, abschluss, rueckholung, stoerung, koerper, sonstiges
   (land = Land ohne besondere Aufgabe, fixing = Farbquelle, koerper = Kreatur ohne Aufgabe im Plan, motor = wiederholbarer Vorteil).
   Sicherheit: s = sicher, m = mittel, u = unsicher (Wert hängt stark von Deck oder Tisch ab).
   Begründung: deutsch, konkret zu diesem Deck, ungefähr 6 bis 18 Wörter, was sie hier leistet oder woran sie scheitert. Kein "|".
   Keine Karte auslassen.
4. Prüfe je Paket mit `wc -l` die Zeilenzahl. Melde am Ende nur: Zeilenzahl je Paket und höchstens 3 Zeilen Unsicherheiten.
