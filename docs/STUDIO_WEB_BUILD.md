# Studio im Web: BUILD ohne PLAY und SIMULATE

Auftrag des Owners vom 2026-12-27: BUILD privat auf Cloudflare hosten. Diese Seite sagt, wie die
Web-Fassung funktioniert, wie man sie baut und wie man einen neuen Stand veröffentlicht.

## Was es ist

- Das unveränderte Studio (`commander_lab.studio.web`) läuft als Python in WebAssembly (Pyodide) im
  Browser. Es gibt keinen Server mit eigener Logik und keine zweite Fassung des Deckbaus.
- Cloudflare liefert nur Dateien aus. Davor steht Cloudflare Access: Ohne Anmeldung kommt keine Datei.
- Decks, Entwürfe, Markierungen und Notizen, die dort entstehen, liegen im Browser des Geräts (OPFS), nicht
  bei Cloudflare. Im ausgelieferten Paket stecken die Daten des Repositorys und das Chulane-Startdeck,
  aber **keine Lagerorte** (`card_location` wird vor dem Packen gelöscht, mit `VACUUM` entfernt und gegen
  Datenbank-Bytes sowie vorbereitete Antworten geprüft), keine privaten Notizen, keine Zugangsdaten,
  keine Zahlungsdaten und keine echten Personennamen.
  Übertragen werden sie als Sicherung im Format `studio-user-state-3`
  (`docs/STUDIO_STATE_EXPORT_FORMAT.md`), auch vom und zum Studio auf dem PC.
- PLAY, SIMULATE und die Engine-Prüfung fehlen: Sie brauchen Java. Ihre Links sind ausgeblendet, ihre
  schreibenden Routen antworten mit 403.

## Bestandteile (`integrations/studio_web/`)

| Datei | Aufgabe |
|---|---|
| `shell.html`, `shell_web.js`, `shell_web.css` | Rahmen um die Studio-Seiten: startet das Studio einmal je Besuch, beantwortet vorbereitete Anfragen, Menü für die Sicherung |
| `shim.js`, `shim.css` | erstes Skript jeder Studio-Seite: leitet `/api` und `/img` an den Rahmen |
| `worker.js`, `store_fs.js` | Web Worker mit Python; Datenbank und Journal als Dateien auf dem Gerät |
| `slots.js` | zwei Speicherplätze und der Zeiger auf den aktuellen; Wechsel mit Rückweg |
| `backend.py` | ruft die Studio-Anwendung auf, sperrt PLAY und SIMULATE, zählt Schreibvorgänge je Tabellengruppe |
| `site_worker.js`, `_headers` | Startadresse und Sicherheits-Header bei Cloudflare |
| `runtime.lock.json` | Pyodide und Python-Pakete mit SHA-256 |

**Vorbereitete Antworten.** Der Bau rechnet die Antworten der ersten Seitenaufrufe vorher aus und
schreibt je Antwort auf, welche Tabellengruppen (`commander_lab.studio.cache.Group`) sie gelesen hat.
Der Rahmen nutzt eine Antwort nur, solange keine dieser Gruppen auf dem Gerät geschrieben wurde. Eine
Änderung ohne Beleg zählt als Änderung aller Gruppen. Der Datenbericht nennt Tage und wird deshalb auf dem
Gerät gerechnet; nur seine langsamen, tagesunabhängigen Teile sind vorbereitet.

**Neuer Datenstand.** Der Browser lädt ihn in einen zweiten Speicherplatz, übernimmt die eigenen Daten
und schaltet erst dann um. Klappt das nicht, läuft der alte Stand weiter und das Menü nennt den Grund.
Der Zeiger auf den aktuellen Platz liegt in zwei Dateien, die abwechselnd geschrieben werden. Ist er nicht
lesbar, sucht das Studio den gefüllten Platz oder hält an; es fängt nie von selbst leer an.

**Sicherung einlesen.** Löschen und Einlesen sind ein Vorgang der Datenbank (`import_state(replace=True)`):
Eine kaputte Datei oder ein geschlossener Tab lässt den bisherigen Stand unverändert.

## Bauen

Der Store muss frisch aus dem Repository kommen. Einen Store mit eigenen Ständen, Entwürfen,
Markierungen, Preisen oder Simulationen lehnt der Bau ab. Gepackt werden nur eingecheckte Dateien, und nur
aus einem Stand ohne offene Änderungen.

```bash
export COMMANDER_LAB_STUDIO_DATA=/tmp/studio-frisch
python -m commander_lab.studio import-all --commander "Chulane, Teller of Tales" \
    --from-repo --scryfall <oracle-cards-….jsonl.gz>
python scripts/build_studio_web.py --store /tmp/studio-frisch --out /tmp/studio-web \
    --data-date <Tag der Scryfall-Datei> --zip /tmp/studio-web.zip
```

Voraussetzungen: Python-Umgebung des Repositorys, Node mit Playwright und Chromium (der Bau öffnet die
Seiten einmal und merkt sich ihre Anfragen).

Lokal ansehen: `cd integrations/studio_web && npx wrangler dev --assets /tmp/studio-web`, die ZIP-Datei
entpackt mit `npx wrangler pages dev <Ordner>`.

Ins Paket kommen nur Seiten, die in `PAGES` stehen, und die Skripte und Stile, die sie laden. Neue Teile von
PLAY oder SIMULATE bleiben damit von selbst draußen. Die Fassung startet auf Englisch, der Schalter für
Deutsch ist derselbe wie auf dem PC.

## Veröffentlichen ohne Kommandozeile (macht der Owner)

Cloudflare Pages, Free Tier, mit der Datei aus `--zip`. Darin steckt `site_worker.js` als `_worker.js`; es
liefert den Rahmen auf `/` aus und setzt die Sicherheits-Header, weil Pages die Datei `_headers` hinter einem
Worker nicht anwendet. Die Menünamen können abweichen.

1. **Workers & Pages → Create application → Drag and drop your files**: Namen vergeben und zuerst nur einen
   Ordner mit einer leeren `index.html` hochladen.
2. Im Projekt **Settings → Enable access policy** (schützt nur Vorschau-Adressen). Dann **Manage**, in der
   Access-Anwendung unter **Public hostname** das `*` bei **Subdomain** löschen und speichern: Jetzt ist
   `<name>.pages.dev` geschützt. Zurück im Projekt noch einmal **Enable access policy**. In beiden Regeln nur
   die eigene E-Mail-Adresse erlauben.
   ([Cloudflare-Anleitung](https://developers.cloudflare.com/pages/platform/known-issues/))
3. In einem privaten Fenster prüfen: Beide Adressen müssen zur Anmeldung führen.
4. Erst dann `studio-web.zip` über **Create a new deployment** für „Production“ hochladen.

Die zweite Anmeldeprüfung in `_worker.js` ist aus, solange im Projekt die Variablen `ACCESS_TEAM_DOMAIN` und
`ACCESS_AUD` fehlen (Beschreibung im nächsten Abschnitt; danach neu hochladen). Bis dahin schützt allein die
Access-Regel: ohne sie sind alle Dateien öffentlich.

Decks liegen je Adresse im Browser: Beim Umzug von einer anderen Adresse dort erst eine Sicherung speichern
und hier laden.

## Veröffentlichen als Worker

Cloudflare **Workers Static Assets + Cloudflare Access** (Free Tier, 0 €, kein Upgrade, kein
Pay-as-you-go) statt reinem Pages ohne Worker: Auf `/` muss `shell.html` ausgeliefert werden, während `index.html`
die eingebettete BUILD-Seite im Frame ist. `site_worker.js` übernimmt diese Weiterleitung auf `/`; bei
reinem Pages würde `/` direkt `index.html` ohne Rahmen und WebAssembly-Brücke laden.

1. Worker mit statischen Dateien, `html_handling` und `not_found_handling` auf `none`, Bindung `ASSETS`,
   Code `site_worker.js`. Preview-Adressen bleiben aus.
2. Access-Anwendung mit Ziel „Worker“ (schützt jede Adresse des Workers), Regel: Mitglied des eigenen
   Cloudflare-Kontos. **Zuerst Access, dann die Dateien.**
3. Dateien hochladen, ohne Kontoschlüssel in dieser Umgebung:
   - `python scripts/upload_studio_web.py manifest /tmp/studio-web` gibt die Dateiliste aus. Sie geht als
     `{"manifest": …}` an `POST /accounts/{Konto}/workers/scripts/{Worker}/assets-upload-session`.
   - Die Antwort (`{"jwt": …, "buckets": …}`) geht über die Standardeingabe an
     `python scripts/upload_studio_web.py upload /tmp/studio-web --account <Konto>`. Ohne `buckets` sendet
     das Skript alle Dateien. Es gibt das Abschluss-Token aus.
   - `PUT /accounts/{Konto}/workers/scripts/{Worker}` mit `site_worker.js` und den Metadaten
     `assets.jwt` (Abschluss-Token), `assets.config` (`html_handling`, `not_found_handling`,
     `run_worker_first: true` und der Text der Datei `_headers` als `_headers`) und der Bindung `ASSETS`. Ohne den Text in `assets.config` fehlen
     die Sicherheits-Header.
4. Ohne Anmeldung prüfen: `/`, `/web.json` und eine Datei unter `/fest/` müssen zur Anmeldung umleiten.

**Zweite Anmeldeprüfung im Worker (freiwillig).** Einschalten: beim `PUT` zwei `plain_text`-Bindungen
mitgeben, `ACCESS_TEAM_DOMAIN` (`<team>.cloudflareaccess.com`) und `ACCESS_AUD` (AUD-Tag der
Access-Anwendung), und bei jedem späteren `PUT` wieder, sonst ist die Prüfung aus. Dann gibt es ohne
gültiges `Cf-Access-Jwt-Assertion` nur 403, auch für Dateien. Alle Abrufe laufen über den Worker und
zählen zu seinem Tageskontingent. Gegen das echte Cloudflare noch nicht erprobt (`NOT_RUN`).

Eine Veröffentlichung braucht den Auftrag des Owners (`AGENTS.md` §8).

## Grenzen

- Daten im Browser können verloren gehen, wenn die Websitedaten gelöscht werden: regelmäßig sichern.
- Geräte gleichen sich nicht von selbst ab.
- Nur ein Tab zur selben Zeit.
- Ohne die zweite Prüfung oben hängt der Zugriffsschutz allein an der Cloudflare-Access-Regel. Der
  Worker darf niemals ohne aktive Access-Regel veröffentlicht oder freigegeben werden.
- Preise sind nicht enthalten, weil das Repository keine Preis-Schnappschüsse für den Store hat; sie
  erscheinen als unbekannt.
