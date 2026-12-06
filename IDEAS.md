# Feature-Ideen (Backlog)

Sammlung von Features, die diskutiert aber **nicht umgesetzt** wurden. Kurzbeschreibung +
Tradeoff, damit eine spätere Entscheidung ohne erneute Analyse möglich ist.

Ist ein Eintrag gebaut, fliegt er hier raus — ein Backlog, das Erledigtes mitführt, verliert
seinen Zweck. Zuletzt entfallen, weil umgesetzt: *Profile-Export/Import* (`import_export.py`,
inklusive Config und Koordinaten-Remapping), *Multi-Monitor / DPI-Awareness*
(`SetProcessDpiAwareness(2)` in `platforms/windows.py`, virtueller Desktop über
`winapi.get_virtual_desktop()`),
*Dry-Run / Simulation* (manueller Modus + Debug-Stufe 2), *Sequenzen-Übersicht*
und *Live-Run* im Sequenz-Studio (zwei eigene Ansichten; der Live-Run liest
`.run.json` und steuert über `mailbox.py` zurück), *Einstellungs-Menü* (Reiter
im Sequenz-Studio, aus `_CONFIG_SECTIONS` + `config_meta.py` generiert),
*Bericht-Reiter* samt *Ertrag eines Laufs* (eigener Reiter; `bridge_report.py`
über `evaluate()` aus `tools/log_report.py`, Stückzahlen mal
`scan_market_value_file`), *Session-Zeitlimit* (`session_max_hours`, sanftes
Ende am Zyklus-Rand über `finish_event`), *Live-Ausgabe der Einfüge-Aufnahme*
(im Block-Inspektor, dieselbe Zeichenfunktion wie im Werkzeuge-Reiter),
*Warteschlange mehrerer Sequenzen* (als Folgesequenz: „Danach starten“ an der
Sequenz, eine Ebene über dem Worker im Main-Thread — `start_next_if_pending`),
die drei ersten Punkte der Bedienanalyse vom 06.12.2026: *Importfolgen vor dem
Bestätigen* (`import_plan()`, dieselbe Namensregel wie der Import), *offene und
laufende Sequenz auseinanderhalten* (Knopf-Beschriftungen, blasse Auswahl in
den programmweiten Reitern, „Einstellungen speichern“) und *Live-Run nur beim
eigenen Start* (`own` in `run_status()`).

**Was Oberfläche anfasst, wird symmetrisch gebaut.** Für die Einträge unten ist das keine
Geschmacksfrage, sondern eine Abnahmebedingung: gleiche Spalten statt Textbreite
(`button-pair` bzw. `btn wide` — kein drittes Muster daneben), untereinander stehende Zeilen
auf **derselben** `auto-fit`-Regel (min. 118 px, damit nichts abgeschnitten wird), Zustand
ringsum markiert statt an einer Kante, und die Vorschau-Quadrate mit fester Kantenlänge.
Ein neuer Reiter reiht sich in die vorhandene `.tabs`-Leiste ein, statt sich eine zweite
danebenzustellen.

## Bedienung

### Sequenz-Studio nach Bedienabläufen schärfen

*Bedienanalyse vom 06.12.2026. Grundlage sind Screenshots aus dem Chromium-Rauchtest
bei verschiedenen Fenstergrössen und die zugehörigen Bedienpfade.*

Auswahl links, Arbeitsfläche in der Mitte und Details rechts geben Editor und
Scans eine gute Orientierung. Die Vorschläge betreffen vor allem die Wechsel
zwischen Aufgaben und die Frage, worauf eine Aktion wirkt.

Die drei dringendsten Punkte sind gebaut (s. o.); offen ist, was bei Bedarf
kommt.

- **Externe Starts auf Wunsch sofort zeigen · klein.** Den Live-Run holt nur
  noch ein Start aus diesem Fenster nach vorn. Ein Zeitplan, der Fernstart oder
  ein Hotkey zeigt sich an der Lampe, am Tooltip des Reiters und einmal in der
  Statuszeile. Wer solche Läufe trotzdem sofort beobachten will, bräuchte einen
  Schalter dafür. **Nutzen** Wer den Fernstart von einem zweiten PC aus
  auslöst, sieht den Lauf ohne Klick. **Tradeoff** Ein weiterer Schalter für
  einen Fall, den Lampe und Statuszeile schon melden — erst bauen, wenn es
  jemand vermisst.

- **Startbereitschaft an der Startaktion zeigen · mittel.** Der Editor hat
  „Braucht Aufmerksamkeit“, die Werkzeuge haben bereits Befunde mit
  Sprungmarken. Vor dem Start nur Befunde zur offenen Sequenz direkt bei der
  Aktion zeigen, etwa „Ein Block wird übersprungen: Item-Scan fehlt“ mit Sprung
  zum Block. Ungenutzte Punkte bleiben ein Hinweis im Überblick. Auch „Speichern
  & starten“ wäre bei offenen Änderungen eine klare Beschriftung.
  **Nutzen** Man sieht die erwartete Folge und kann gezielt korrigieren.
  **Tradeoff** Der Hinweis muss dieselben Regeln wie der Lauf verwenden.

- **Vom Einrichten zum Testen im Scan führen · mittel.** Bei einem
  eingerichteten Item-Scan können links noch die Schritte zum Anlegen von
  Slots offen sein, während rechts Scan, Slots und Items zur Pflege angeboten
  werden. Bei einem neuen Scan den nächsten offenen Einrichtungsschritt
  betonen. Beim Wiederöffnen eines eingerichteten Scans Test und Ergebnis
  in den Vordergrund stellen. Ein fehlgeschlagener Test könnte direkt zur
  passenden Stelle führen, etwa zur fehlenden Boss-Vorlage.
  **Nutzen** Für beide Aufgaben ist der nächste Handgriff sichtbar.
  **Tradeoff** Die letzte manuelle Auswahl beim Kontrollieren einzelner Slots
  oder Profile sollte Vorrang vor der Vorgabe behalten.

- **Zeitraum im Markt-Reiter an der richtigen Stelle kenntlich machen · klein.**
  „24 h“ wechselt die Balken, während Spitzenkacheln, Reihenfolge und Verlauf
  ihre Stundenbasis behalten. Den Schalter als Vergleich für das Diagramm
  beschriften, die Stundenbasis an Rang und Verlauf kenntlich machen und bei
  leeren Balken „Keine 24-h-Messung“ anzeigen. **Nutzen** Ein leerer Balken
  wird als fehlender Wert lesbar und die Spitzenzahl lässt sich der richtigen
  Basis zuordnen. **Tradeoff** Für die zusätzlichen Bezeichnungen ist bei
  960 px wenig Platz. Kurze Titel und die vorhandene Detailhilfe genügen.

### Sequenz-Studio: Screenshot-Vorschau in der Punkte-Palette
Die Punkte als Marker auf einem Bildschirmfoto, statt nur als Koordinatenpaare.

- **Nutzen:** „Punkt #3" sagt einem nichts; auf dem Bild sieht man sofort, welcher Knopf
  gemeint ist. Für das Sortieren einer aufgenommenen Sequenz ist das der Unterschied.
- **Tradeoff:** Der Subprozess müsste einen Screenshot aufnehmen (`imaging.take_screenshot`,
  braucht Pillow/Windows) und als Data-URL in die Seite reichen — und das Bild ist der
  Bildschirm von *jetzt*, nicht der vom Zeitpunkt der Aufnahme. Wenn das Spiel gerade
  nicht läuft, zeigt die Vorschau den Desktop.

### Bausteine: eine Sequenz aus einer Sequenz aufrufen
Der Weg zur Bank steht in jeder Sequenz, die ihn braucht — als Kopie.

- **Nutzen:** Ein Schritt-Typ „Sequenz X ausführen". Ändert sich der Weg, ändert man ihn
  einmal. Dasselbe Argument wie „Referenzen statt Kopien", nur eine Ebene höher.
- **Tradeoff:** Punkte sind sequenzlokal, der Baustein bringt seine eigenen mit — das passt.
  Was nicht passt: Live-Run, Phasenleiste und `.run.json` beschreiben **eine** Sequenz mit
  Phasen; ein Aufruf macht daraus einen Stapel, und „Phase 2 von 4" stimmt dann nicht mehr.
  Dazu die Rekursion (A ruft B ruft A) und die Frage, was `restart` in einem Baustein
  bedeutet. Die billige Fassung ist gebaut: „Blöcke einfügen" im Inspektor
  (`block_import`) kopiert eine Sequenz bewusst und einmalig hinter den gewählten Block.
  Offen bleibt nur der echte Aufruf.

## Performance

### Ein Screenshot pro Scan statt einer pro Slot
`execute_item_scan()` macht für jeden Slot eine eigene Bildschirmaufnahme (BitBlt +
GetDIBits). Bei 5 Slots sind das 5 Aufnahmen, wo eine über das umschliessende Rechteck
plus Zuschneiden reichen würde.

**Teilweise gebaut:** bei einem fenstergebundenen Scan (`capture_window_title`) wird das
Fenster einmal aufgenommen und pro Slot zugeschnitten (`_slot_image()` in
`runtime/item_scan.py`). Offen bleibt der Fall ohne Fensterbindung — dort macht weiter
jeder Slot seine eigene Aufnahme.

- **Nutzen:** Weniger GDI-Aufrufe pro Scan-Schritt. Nebeneffekt: alle Slots stammen aus
  demselben Frame, der Vergleich zwischen ihnen wird also konsistenter.
- **Tradeoff:** Genau dieser Nebeneffekt ist die Frage. Heute liegt zwischen den Slots
  `scan_slot_delay` (Default 0.1 s) und jeder Slot sieht einen etwas späteren Spielstand —
  bei einem statischen Inventar egal, bei animierten Inhalten nicht. Zweitens hilft die
  Bündelung nur, wenn die Slots nah beieinander liegen: sind sie über den Bildschirm
  verteilt, nimmt das umschliessende Rechteck fast das ganze Bild auf und die Aufnahme wird
  teurer statt billiger. Es bräuchte also eine Schranke (Rechteckfläche vs. Summe der
  Slot-Flächen), und damit eine Heuristik, die man auf einem echten Windows-Setup messen
  muss — auf Linux ist das nicht prüfbar.
- **Ansatz:** In `execute_item_scan()` einmal das umschliessende Rechteck aller Slots
  aufnehmen und pro Slot `img.crop()` statt `take_screenshot(slot.scan_region)`. Die
  Slot-Schleife mit ihren Stop-/Pause-/Skip-Prüfungen bleibt unverändert. Vorher auf
  Windows messen, ob sich der Aufwand überhaupt lohnt.

## Reliability

### Disconnect-Detection
Pixel-Trigger oder Template-Match auf Login-Screen / Verbindungsfehler-Popup, dann Auto-Reconnect oder sauberer Stop.

Ein Teil davon ist inzwischen gebaut: die **Nachprüfung** (`verify <Nr> <Punkt-Nr>` im
Sequenz-Editor) merkt, dass ein Klick nicht gewirkt hat, wiederholt ihn und meldet es
im Log. Ein Disconnect fällt damit als Häufung von `verify_miss` auf
(`tools/log_report.py`), statt stundenlang unbemerkt zu bleiben. Offen bleibt das
gezielte Erkennen *des Login-Screens* und die Reaktion darauf.

- **Nutzen:** Verhindert dass der Bot stundenlang ins Leere klickt, wenn das Spiel abstürzt oder die Verbindung weg ist.
- **Tradeoff:** Benötigt eine kalibrierte Pixel-Position/Template pro Benutzer. Auto-Reconnect ist riskant (Passwort-Eingabe o.ä.) – sicherer: nur Stop + Notify.
- **Ansatz:** Ein Background-Watcher (ähnlich Boss-Watcher). Die Schwelle könnte aus
  dem Log kommen: N `verify_miss` oder `timeout` in Folge = vermutlich Disconnect.

### Fenster-Anker: den Versatz beim Start selbst ausgleichen
Ein Klick-Punkt steht in Bildschirm-Koordinaten. Zieht das Spielfenster um, stimmt keiner
mehr — und dafür gibt es heute drei Werkzeuge (`repair`, `fix`, Klick-Runde), die alle erst
**hinterher** reparieren.

- **Nutzen:** Die Sequenz merkt sich beim Speichern den Client-Bereich ihres Spielfensters
  (`get_client_rect_by_title`, wie das Export-Manifest es schon tut). Beim Start wird der
  aktuelle geholt und die Differenz einmal auf alle aufgelösten Punkte gerechnet — im
  Speicher, nicht in der Datei. Ein verschobenes Fenster kostet dann gar nichts mehr, und
  eine zweite Instanz desselben Spiels läuft mit derselben Sequenz.
- **Tradeoff:** Trägt nur, solange sich das Fenster **verschiebt**. Ändert es die Grösse,
  müsste skaliert werden, und eine skalierte Klickstelle ist eine geratene — genau deshalb
  rechnet der Import nur mit zwei bestätigten Referenzpunkten. Zweitens müssten Scan-Regionen
  und Slots mitwandern, sonst klickt es richtig und erkennt falsch — für die Slots eines
  Item-Scans am Fenster gibt es das schon (`capture_window_rect`, `_slots_in_window()` in
  `runtime/item_scan.py`), und diese Rechnung wäre die Vorlage für die Punkte. Und ein
  Anker, dessen Fenster gerade nicht da ist, darf den Lauf nicht blockieren: dann gilt der
  gespeicherte Stand, einmal gemeldet.
- **Ansatz:** Feld `window_anchor` an `Sequence` (Titel + Client-Rechteck), gefüllt beim
  Speichern im Studio, aufgelöst in `resolve_point_references()`. Eine Grössenänderung wird
  gemeldet und **nicht** gerechnet. Reine Vorschaltung — die bestehenden Reparaturwege
  bleiben, wie sie sind.

## Observability

### Discord/Telegram-Webhook-Notifications
Ping bei wichtigen Events: Boss erkannt (LLM), Inventory voll, unerwarteter Stop, Disconnect, Session-Ende.

- **Nutzen:** Kein ständiger Blick aufs Fenster nötig. Besonders stark in Kombination mit LLM-Boss-Detection.
- **Tradeoff:** Webhook-URL als Secret verwalten (nicht ins Repo). Netzwerk-Abhängigkeit.
- **Ansatz:** Neues Modul `autoclicker/notifications.py` mit `send_webhook(url, message, image=None)`. Hook-Points in `runtime/actions.py`.
- **Stand:** Für Läufe, die über den Fernstart (`autoclicker/remote/`) kamen, ist das Ende schon
  da: die Antwortzeile im Kanal wird zu „fertig — N Zyklen, N Klicks“. Für alles andere
  (Boss erkannt, Notbremse, lokal gestartete Läufe) könnte derselbe Bot schreiben —
  `DiscordClient.send` in den Fernstart-Kanal statt eines eigenen Webhooks, dann gibt es
  nur EIN Geheimnis. Der Bot führt dabei weiter nichts aus; er meldet nur.

## Erkennung

### Warten auf Text oder Zahl (OCR-Bedingung)
`WaitCondition` kennt heute nur Farbe. `ocr.py` kann Text, wird aber ausschliesslich für
Boss-Namen benutzt.

- **Nutzen:** „warte, bis in dieser Region *Fertig* steht" oder „bis die Menge ≥ 100 ist".
  Damit fallen Inventory-voll, Cooldowns und Fortschrittsbalken in **eine** Bedingung,
  statt für jeden Fall eine eigene Farbstelle zu suchen. Ein Farbpixel sagt nicht, wie
  viel; eine Zahl schon.
- **Tradeoff:** Der erste EasyOCR-Aufruf lädt Modelle aus dem Netz (Sekunden bis Minuten)
  und hielte den Worker mitten im Lauf an — dieselbe Falle, wegen der die LLM-Benennung
  nicht im Scan läuft. Danach kostet jede Prüfung ~300 ms, taugt also nicht für eine enge
  Schleife. Und kleine Spielschriften erkennt OCR unzuverlässig: ohne Toleranz („enthält"
  statt „ist gleich") ist es unbrauchbar.
- **Symmetrie:** im Inspektor steht die Text-Bedingung **neben** der Farb-Bedingung im
  selben Abschnitt und in derselben Form (Überschrift, ⓘ, Zahlenfeld) — nicht als zweiter
  Abschnitt darunter. Es ist dieselbe Frage („ist der Schritt dran?"), nur eine andere
  Messung.
- **Ansatz:** `WaitCondition` um `ocr_region` + `ocr_text`/`ocr_min` erweitern, ausgewertet
  an derselben Stelle wie die Farbe (`_color_loop`). Vorwärmen beim Programmstart, nicht
  im Worker. Fehlt OCR, wird gemeldet und übersprungen — wie heute ohne Pillow.

## Idle-Clans-spezifisch

### Inventory-Full-Detection
Template-Match oder Pixel-Trigger auf "Inventory full"-Popup, dann entweder Auto-Bank-Trip-Sequenz triggern oder sauber stoppen.

- **Nutzen:** Verhindert dass der Bot nach 2 Stunden ohne Ertrag weiterläuft.
- **Tradeoff:** Bank-Trip-Sequenz ist hoch individuell (Spielposition abhängig). Einfache Variante: nur Stop + Notify.
- **Ansatz:** Neuer Step-Typ `check_inventory` mit Template, der bei Fund eine andere Sequenz triggert.

### HP/Food-Trigger
Bei niedrigem HP automatisch Food klicken (Pixel-Farbtest auf HP-Bar).

- **Nutzen:** Ermöglicht Combat-AFK auch bei Gegnern die Schaden machen.
- **Tradeoff:** HP-Bar-Position muss kalibriert sein. Farberkennung bei verschiedenen HP-Stufen (grün → gelb → rot) komplex.
- **Ansatz:** Background-Watcher mit `wait_pixel`-ähnlicher Logik, aber parallel zur Sequenz. Bei Trigger wird ein definierter Punkt/Taste ausgelöst.

## Weitere Ideen (Kurzform)

- **XP-Tracker**: OCR oder Pixel-Tracking der XP-Anzeige für Skill-Progress-Schätzung.
- **Death-Screen-Detection**: Analog zu Disconnect, spezifisch für Ingame-Tod.
- **Auto-Login**: Automatisches Re-Login nach Session-Timeout (riskant – nur mit gespeicherten Credentials, potenzielles Sicherheitsrisiko).
- **Punkt-Gesundheit vor dem Start**: alle Punkte einer Sequenz in einem Rutsch gegen ihre
  gespeicherte Farbe halten, bevor der Lauf beginnt. Fängt ein umgebautes Spiel-UI in zwei
  Sekunden statt nach einer Stunde Fehlklicks. Haken: die meisten Punkte liegen in
  Untermenüs, die gerade nicht offen sind — ohne eine Regel dafür meldet der Test fast alles
  als „weicht ab" und ist damit wertlos. Tragfähig wohl nur für die Punkte der INIT-Phase.
- **Klick-Runde auch für Scan-Regionen**: heute setzt sie nur Punkte, Slots bleiben `repair`
  vorbehalten. Eine Runde, die auch eine Region neu aufziehen lässt, spart den Wechsel
  zwischen zwei Werkzeugen — misst aber schlechter, als `repair` es kann.
- **Overlay während des Laufs**: ein durchklickbares Fenster, das die nächste Klickstelle
  markiert. Beim Suchen eines hängenden Schritts unschlagbar, kostet aber ein zweites
  GUI-Fenster samt plattformspezifischer Klick-Durchlässigkeit.
