# Autoclicker for Idle Clans

Ein Autoclicker für Windows und Linux/X11 mit Sequenz-Unterstützung,
automatischer Item-Erkennung und Farb-Triggern.

## Features

- **Punkte aufnehmen**: Mausposition speichern mit automatischer Benennung
- **Sequenz-Aufnahme**: Klicks live per Maus-Hook aufnehmen (`CTRL+ALT+J`); aufgenommene Pixel-Farbe wird als Trigger-Standard übernommen
- **Sequenzen erstellen**: Punkte mit Wartezeiten oder Farb-Triggern verknüpfen
- **Sequenz-Studio**: Phasen als Spalten, Schritte per Ziehen umsortieren — auch über Phasengrenzen; dazu Live-Run und ein Reiter für alle Einstellungen (`CTRL+ALT+B`, eigenes Fenster)
- **Scans auf einem Screenshot**: Slots aufziehen, Hintergrundfarbe messen, Items lernen und sehen, was in welchem Slot erkannt wird — Reiter „Scans“ im Studio (`CTRL+ALT+V`)
- **Teilen im Studio**: Bündel schreiben und einlesen im Reiter „Teilen“ — Koordinaten werden aus der Spielfenster-Grösse umgerechnet
- **Boss- und Icon-Scans im selben Reiter**: Region aufziehen statt Koordinaten tippen, Vorlage aufnehmen, Marker messen, folgenlos testen (der Test nennt die Aktion, führt sie aber nicht aus) — umgeschaltet über SCAN-ART (Items · Bosse · Icons)
- **Dreiphasen-System** (im Studio heissen INIT und END **START** und **ABSCHLUSS**):
  - **INIT**: Einmalig vor allen Zyklen (Initialisierung)
  - **LOOP-Phasen**: Mehrere Loops möglich, jeweils mit eigenen Wiederholungen
  - **END**: Einmalig nach allen Zyklen (z.B. für Logout)
- **Farb-Trigger**: Warte bis eine bestimmte Farbe erscheint ODER verschwindet
- **Zufällige Verzögerung**: `1 30-45` = warte 30-45 Sekunden zufällig
- **Tastatureingaben**: Automatische Tastendrücke (Enter, Space, F1-F12, etc.)
- **Automatische Slot-Erkennung**: OpenCV-basierte Erkennung von Item-Slots
- **Item-Scan System**: Items anhand von Marker-Farben oder Templates erkennen
- **Fenstergebundene Item-Scans**: Editor und Laufzeit verwenden dieselbe
  Aufnahmequelle; Slots folgen einem verschobenen Spielfenster automatisch
- **Auto-Scan Items**: Alle Slots automatisch scannen und Items in einem Schritt erstellen (`autoscan`)
- **Kategorie-System**: Items gruppieren (z.B. Hosen, Jacken) - nur bestes pro Kategorie klicken
- **Template-Matching**: Items per Screenshot erkennen; ein Item kann automatisch
  passende Vorlagen für mehrere Slot-Grössen besitzen (OpenCV)
- **Boss-Scan**: Bosse anhand von Templates oder Markern erkennen + Aktion auslösen (Klick, Taste, Item-Scan, Skip)
- **Icon-Scan**: Ein Symbol/Icon (z.B. rotes „!" einer nicht machbaren Mission) per Template/Marker erkennen + Aktion (Klick/Taste/Skip)
- **LLM Vision Boss-Detection**: Lokale LLMs (Ollama / LM Studio) erkennen Bosse per Screenshot, unbekannte Bosse werden auto-gespeichert
- **LLM Reasoning**: Optionaler Reasoning-Modus für bessere Erkennungsgenauigkeit (Ollama: `think: true`, LM Studio: `reasoning_effort: high`)
- **Boss-Watcher**: Step der kontinuierlich auf einen Boss wartet und beim Erscheinen reagiert
- **Window-Fokus-Check**: Klicks gehen nur ins Spielfenster - bei Tab-Out wird pausiert (oder gestoppt)
- **Humanization**: Klick-Jitter, zufällige Mikro-Delays, periodische Pausen für menschlicheres Verhalten
- **Session-Log (CSV)**: Vollständiges Log aller Klicks/Tasten/Events pro Sequenz für Auswertung
- **Import/Export**: Komplettes Setup als ZIP exportieren und auf anderen PCs importieren — Koordinaten werden automatisch an die Spielfenster-Grösse angepasst (Fallback: 2-Punkt-Remapping); nach dem Import wird gewarnt, wenn Klick-Ziele ausserhalb des Fensters liegen
- **Preset-System**: Slots und Items als benannte Presets speichern
- **Bedingte Logik**: ELSE-Aktionen wenn Scan/Pixel-Trigger fehlschlägt
- **Zeitgesteuerte Loops**: Loop-Phasen nur zu bestimmter Uhrzeit ausführen (z.B. Loop 3 nur um 12:30)
- **Pause/Resume**: Sequenz pausieren ohne Fortschritt zu verlieren
- **Skip**: Aktuelle Wartezeit überspringen
- **Statistiken**: Laufzeit, Klicks, Items gefunden
- **Quick-Switch**: Schnell zwischen Sequenzen wechseln
- **Zeitplan**: Sequenz zu bestimmter Zeit starten (z.B. 14:30, +30m, 2h)
- **Folgesequenz**: nach dem Ende einer Sequenz automatisch die nächste starten, mit Pause dazwischen
- **Fernstart über Discord**: mehrere PCs starten dieselbe Sequenz gleichzeitig per `!start <wort>` in einem gemeinsamen Kanal — was ein Wort startet und wer es darf, legt jeder PC lokal im Studio fest (Reiter „Fernstart“)
- **Factory Reset**: Kompletter Reset wie frisch von GitHub
- **Konfigurierbar**: Toleranzen und Einstellungen via `config.json`
- **Fail-Safe**: Maus in obere linke Ecke bewegen stoppt den Klicker
- **IDE-Kompatibel**: Volle Pfeiltasten-Navigation auch in PyCharm/IDE-Konsolen

## Voraussetzungen

- Windows 10/11 **oder** Linux mit einer X11-Sitzung
- Python 3.14+

Unter Windows bringt `start.bat` beides selbst mit — Python und die Pakete —,
s. [Installation](#installation).

Wayland wird derzeit nicht unterstützt. Der Start erkennt Wayland, nennt die
fehlenden X11-Funktionen und beendet sich mit Status 2, statt fälschlich
„Bereit“ zu melden. Unter Linux lässt sich der Sitzungstyp mit
`echo $XDG_SESSION_TYPE` prüfen.

| Paket | Funktion | Erforderlich |
|-------|----------|:---:|
| `pillow` | Screenshots, Farberkennung | Nein |
| `numpy` | Optimierte Farberkennung | Nein |
| `opencv-python` | Template-Matching, Slot-Erkennung | Nein |
| `pywebview` | Sequenz-Studio (eigenes Fenster) | Nein |
| `pynput` | Globale Eingabe und Hotkeys unter Linux/X11 | Linux |
| `python-xlib` | Fensterliste und Fokusprüfung unter Linux/X11 | Linux |
| `mss` | Multi-Monitor-Screenshots unter Linux/X11 | Linux |
| `easyocr` | OCR Texterkennung für Boss-Namen | Nein |
| `torch` | Abhängigkeit von EasyOCR | Nein |
| `torchvision` | Abhängigkeit von EasyOCR | Nein |
| `pytesseract` | Alternative OCR-Engine (+ Tesseract-Binary) | Nein |

## Installation

### Windows: Doppelklick auf `start.bat`

Ohne Vorkenntnisse und ohne Konsolenbefehle:

1. Oben auf der [GitHub-Seite](https://github.com/r3flexone/Autoclicker) auf
   **Code → Download ZIP** klicken und die ZIP-Datei entpacken, etwa nach
   `Dokumente\Autoclicker`.
2. Im entpackten Ordner **`start.bat`** doppelklicken. Warnt Windows vor einer
   Datei aus dem Internet, auf *Weitere Informationen* → *Trotzdem ausführen*
   klicken.
3. Beim ersten Start richtet sich alles selbst ein:
   - Fehlt Python 3.14, bietet das Fenster an, es über `winget` zu installieren —
     mit Enter bestätigen, Administratorrechte braucht es nicht. Ohne `winget`
     nennt es die Download-Seite.
   - Die Pakete kommen in einen eigenen Ordner `.venv` im Autoclicker-Ordner:
     rund 70 MB Download, auf der Platte gut 200 MB. Andere Python-Programme auf
     dem PC bleiben davon unberührt.
   - Auf Wunsch kommt eine Verknüpfung **Autoclicker** auf den Desktop.
4. Danach startet der Autoclicker; beim allerersten Start zeigt er die
   Anleitung. Ab jetzt genügt der Doppelklick — eingerichtet wird nichts mehr.

Endet der Autoclicker mit einem Fehler, bleibt das Fenster offen, damit man die
Meldung lesen kann.

**Aktualisieren:** die neue ZIP herunterladen, entpacken und den Inhalt in den
alten Ordner kopieren (vorhandene Dateien ersetzen). Sequenzen, Scans und
Einstellungen stehen nicht in der ZIP und bleiben, wie sie sind; hat sich die
Paketliste geändert, installiert `start.bat` beim nächsten Start nach.

### Von Hand (Windows und Linux/X11)

```bash
git clone https://github.com/r3flexone/Autoclicker.git
cd Autoclicker
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python main.py
```

Unter Linux heisst der Pfad `.venv/bin/python`. `requirements.txt` enthält, was
der normale Betrieb braucht: Pillow, NumPy und OpenCV für die Bilderkennung,
pywebview für das Studio-Fenster, unter Linux/X11 dazu `pynput`, `python-xlib`
und `mss` (unter Windows kommt das aus der WinAPI). Fehlt ein Paket, meldet der
Start konkret, welches. Ganz ohne Pakete laufen unter Windows Klicks, Hotkeys
und Sequenzen — ohne Bilderkennung und ohne Studio.

Auf Debian/Ubuntu benötigt `pynput` bei Python-Versionen ohne fertiges `evdev`-
Wheel einmalig einen Compiler:

```bash
sudo apt install build-essential python3-dev
```

Das Studio-Fenster öffnet `pywebview` unter Windows über WebView2, das bei
Windows 10/11 in der Regel schon vorhanden ist. Unter Linux braucht es ein GTK-
oder Qt-Backend, auf Debian/Ubuntu etwa
`sudo apt install python3-gi gir1.2-webkit2-4.1` — die Umgebung dann mit
`python -m venv --system-site-packages .venv` anlegen, sonst sieht sie das
GTK-Paket des Systems nicht.

### Optionale Extras (OCR)

Zwei Extras: `easyocr` und `pytesseract`. Beide gehören zur Texterkennung, die
per Default **abgeschaltet** ist — installiere sie nur, wenn du sie benutzt.
**`easyocr` zieht PyTorch nach: mehrere GB Download.** Installiert wird in
dieselbe Umgebung wie oben: unter Windows statt `pip` also
`.venv\Scripts\python -m pip`.

**Ohne GPU (CPU-only):**
```bash
pip install easyocr pytesseract
python main.py
```

**Mit NVIDIA GPU (schneller):**

Zuerst CUDA-Version von PyTorch installieren — passend zur CUDA-Version deiner GPU (`nvidia-smi` zeigt sie oben rechts):

| CUDA-Version | Befehl |
|---|---|
| 12.4+ | `pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124` |
| 12.1 | `pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121` |
| 11.8 | `pip install torch torchvision --index-url https://download.pytorch.org/whl/cu118` |

> **Hinweis für Python 3.13**: Nur `cu124` wird unterstützt. `cu121` und älter haben keine Python-3.13-Wheels.

Dann den Rest installieren:
```bash
pip install easyocr pytesseract
python main.py
```

**Alternative OCR: Tesseract**
```bash
pip install pytesseract
# + Tesseract-Binary: https://github.com/UB-Mannheim/tesseract/wiki
python main.py
```

## Schnellstart-Anleitung

### Einfache Klick-Sequenz

1. **Punkte aufnehmen**: Maus auf die gewünschte Stelle bewegen, dann `CTRL+ALT+A` drücken. Für jede Klick-Position wiederholen.
2. **Sequenz erstellen**: `CTRL+ALT+E` öffnet den Editor. Punkte mit Zeiten verknüpfen, z.B.:
   - `1 30` → Punkt 1 klicken nach 30 Sekunden Wartezeit
   - `2 0` → Punkt 2 sofort klicken
   - `3 30-45` → Punkt 3 klicken nach 30-45s zufälliger Wartezeit
3. **Sequenz starten**: `CTRL+ALT+S`

### Mit Item-Erkennung (automatisches Erkennen + Klicken von Items)

1. **Punkte aufnehmen** wie oben (für alle Klick-Positionen)
2. **Item-Scan System einrichten** mit `CTRL+ALT+N`:
   - **Scan** anlegen (Menü 1, „Item-Scan wählen“ → neuen erstellen) → er besitzt seine Slots und Items
   - **Slots** erstellen (Menü 2) → Bereiche wo Items im Spiel erscheinen können
   - **Items** lernen (Menü 3) → Welche Items erkannt werden sollen (`learn <Slot-Nr>`)
3. **Im Sequenz-Editor** (`CTRL+ALT+E`) den Scan als Schritt einfügen: `scan <Name>`
4. **Starten** mit `CTRL+ALT+S`

### Mit Farb-Triggern (warte bis Farbe erscheint/verschwindet)

Im Sequenz-Editor:
- `1 color` → Warte bis die Farbe von Punkt 1 ERSCHEINT, dann Punkt 1 klicken
- `1 colorgone` → Warte bis die Farbe von Punkt 1 VERSCHWINDET, dann Punkt 1 klicken
- `wait 1 color` → Nur auf die Punkt-Farbe warten (kein Klick)
- `wait pixel` → Auf eine Farbe an der aktuellen Mausposition warten (kein Punkt, kein Klick)

## Studio im Alltag

Das Logo links oben öffnet die **Übersicht**: letzter Lauf, Scanwert von heute,
Favoriten und der letzte Marktstand. Unter **Einstellungen → Ansicht** stellst du
Grösse (90 bis 125 %), Kompakt, ausgeblendete Reiter und die Startseite ein. Ohne
Änderung öffnet sich der Editor.

- **STRG+K** oder **Suche** findet Ansichten, Werkzeuge, Aktionen, Scans, Blöcke,
  Punkte, Sequenzen und Einstellungen. Pfeiltasten wählen, Enter öffnet, Escape
  schliesst.
- **Sequenzen** merkt Sterne und frei benannte Ordner; die Ordner gruppieren nur im
  Studio. Ganz unten liegt **Papierkorb & Sicherungen**: gelöschte Sequenzen und
  automatische Ordnersicherungen zurückholen.
- **Editor**: Die Lupe über dem Board sucht Blöcke nach Typ und Text und klappt
  Phasen ein. **Mehr** öffnet Simulation, Versionen, Vorlagen und Suchen/Ersetzen.
  Ein **Rechtsklick** auf Block, Phase, Punkt oder Sequenz zeigt, was dort geht.
- **Starten** springt zur Lücke, wenn einem Block die Stelle fehlt, und fragt nach,
  wenn nur ein Scan oder eine Farbe fehlt. Lehnt das Hauptprogramm ab, steht der
  Grund in der Statuszeile.
- **Scans** führt durch vier Schritte: aufnehmen, Slots festlegen, Items lernen,
  Items erkennen. Dasselbe Item in mehreren Slots steht beim Lernen einmal da.
- **Live-Run → Mini-Monitor** verkleinert die laufende Ansicht. Bei endlichen
  Abläufen schätzt das Studio die Restzeit aus Laufzeit und Blockfortschritt.
  Zeitgesteuerte Phasen, ein Einstieg mitten im Ablauf und Pausen machen die
  Schätzung ungenau.
- **Bericht → Verlauf, Vergleich & Marktziele** vergleicht zwei Sequenzen anhand von
  bis zu 50 Protokollen. Dort setzt du auch ein Mindestgebot oder Scanwert-Ziel;
  wird es verfehlt, steht es in der Übersicht. Nachrichten verschickt das nicht.
- **Bericht → Versionen vergleichen** stellt die Läufe zweier Stände einer Sequenz
  nebeneinander.
- **Einstellungen** kann nur Abweichungen vom Standard zeigen. Übernommen wird erst
  mit „Einstellungen speichern“; bis dahin trägt der Reiter einen Punkt.

Der Scanwert ist eine Obergrenze: Er zählt erkannte Items zu den aktuellen
Marktpreisen, nicht verkaufte. Deutsche Item-Namen findet er über den Item-Katalog.
Das Farmmodell der Marktanalyse rechnet dagegen mit Rezepten, Kosten und Geboten.

Die persönlichen Einstellungen liegen in `sequences/.studio-view.json`, ausserhalb
der einzelnen Sequenzordner. Favoriten, Ordner und Marktziele hängen am Namen der
Sequenz.

### Werkzeuge am Entwurf

- **Simulation** (`STRG+SHIFT+P`) zeigt die geplante Reihenfolge ohne Maus- oder
  Tastatureingaben, bei Endlosschleifen einen Zyklus. Wie lange das Spiel braucht,
  kann sie nicht vorhersagen. Mit einem Screenshot in Originalgrösse siehst du die
  Klicks im Bild: Punkt anklicken, dann die neue Stelle. Das verschiebt alle
  Verwendungen des Punkts. Ein zweites, gleich grosses Bild lässt sich darüberlegen.
  Die Bilder bleiben im Fenster.
- **Versionen** sichert Sequenz und Punkte unter `backups/studio/`: benennen, als
  bewährt markieren, vergleichen, als Entwurf übernehmen, einzelne Blöcke einfügen.
  Scans gehören nicht dazu.
- **Vorlagen** speichert eine Blockauswahl und fügt sie woanders wieder ein.
- **Suchen und ersetzen** (`STRG+SHIFT+H`) zeigt die Treffer in allen offenen
  Sequenzen, bevor es etwas ändert.
- **Weitere Sequenz öffnen** legt sie in einen eigenen Reiter. Speichern und
  Rückgängig gelten je Reiter; geänderte Entwürfe werden beim Wechsel gesichert.
- **ALT+← / →** blättert durch die besuchten Ansichten. Die Spaltengrenzen lassen
  sich ziehen oder mit den Pfeiltasten verschieben.

**Automatische Sicherungen** entstehen beim Speichern geänderter Scans, beim
Umbenennen und vor einem ersetzenden Import: der bisherige Ordner mit Punkten, Scans,
Vorlagen und Bildern bleibt unter `backups/automatisch/`. „Als Kopie zurückholen“
legt eine neue Sequenz mit freiem Namen an. Viele Bilder brauchen entsprechend Platz.

Zusammengehörige Dateien schreibt das Studio zuerst in eine Arbeitskopie und tauscht
den Ordner erst, wenn alles gelungen ist. Scheitert das Speichern, bleibt der Entwurf
offen. Bricht es zwischen den beiden Ordnerwechseln ab, stellt der nächste
Programmstart den alten Stand wieder her, sofern der alte Pfad noch frei ist.

## Hotkeys

### Aufnahme

| Hotkey | Funktion |
|--------|----------|
| `CTRL+ALT+A` | Mausposition als Punkt speichern |
| `CTRL+ALT+U` | Letzten Punkt entfernen (Undo) |
| `CTRL+ALT+C` | Alle Punkte löschen |
| `CTRL+ALT+J` | Sequenz aufnehmen (Linksklicks und Tasten per Hook; Rechtsklicks werden nur gezählt und beim Stoppen gemeldet) |
| `CTRL+ALT+SHIFT+M` | Aufnahme: Marker „auf Farbe warten" (Maus über die Stelle) |
| `CTRL+ALT+SHIFT+D` | Aufnahme: Screenshot-Marker (Vollbild) |
| `CTRL+ALT+SHIFT+R` | Aufnahme: Screenshot-Bereich (2× drücken = zwei Ecken) |
| `CTRL+ALT+SHIFT+B` | Aufnahme: beobachten ohne Klick (Maus auf die Stelle) |
| `CTRL+ALT+SHIFT+P` | Aufnahme: neue Phase (beliebig oft — jede Grenze eine Loop-Phase) |
| `CTRL+ALT+H` | Aufnahme pausieren/fortsetzen |

### Editoren

| Hotkey | Funktion |
|--------|----------|
| `CTRL+ALT+E` | Sequenz-Editor (Punkte + Zeiten verknüpfen) |
| `CTRL+ALT+B` | Sequenz-Studio (Phasen + Schritte visuell, braucht `pywebview`) |
| `CTRL+ALT+N` | Item-Scan Editor (Items erkennen + vergleichen) |
| `CTRL+ALT+V` | Studio mit vorgewähltem Reiter „Scans“ (Item-, Boss- und Icon-Scans auf einem Screenshot) |
| `CTRL+ALT+L` | Gespeicherte Sequenz laden |
| `CTRL+ALT+P` | Punkte testen/anzeigen/umbenennen |
| `CTRL+ALT+T` | Farb-Analysator (für Bilderkennung) |
| `CTRL+ALT+I` | Import/Export (Setup teilen mit automatischem Remapping) |

### Ausführung

| Hotkey | Funktion |
|--------|----------|
| `CTRL+ALT+S` | Start/Stop der aktiven Sequenz |
| `CTRL+ALT+F` | Sanft beenden (Zyklus abschliessen, dann END + Stop) |
| `CTRL+ALT+G` | Pause/Resume |
| `CTRL+ALT+K` | Skip (aktuelle Wartezeit überspringen) |
| `CTRL+ALT+SHIFT+K` | Block überspringen (samt Klick/Taste/Scan — weiter mit dem nächsten) |
| `CTRL+ALT+SHIFT+E` | Klick-Runde: hier fehlt ein Klick (neuer Knopf im Spiel — danach anklicken) |
| `CTRL+ALT+SHIFT+W` | Klick-Runde: diesen Klick gibt es nicht mehr |
| `CTRL+ALT+W` | Quick-Switch (schnell Sequenz wechseln) |
| `CTRL+ALT+Z` | Zeitplan (Start zu bestimmter Zeit) |

### System

| Hotkey | Funktion |
|--------|----------|
| `CTRL+ALT+O` | Hilfe / Hotkey-Übersicht anzeigen |
| `CTRL+ALT+X` | Factory Reset (Punkte + Sequenzen) |
| `CTRL+ALT+Q` | Programm beenden |

## Item-Scan System (`CTRL+ALT+N`)

Das Item-Scan System bietet ein Menü mit folgenden Optionen:
- **[1] Item-Scan wählen** - einen Scan wählen oder neu erstellen; die Menüpunkte 2, 3 und 7 arbeiten auf dem gewählten Scan
- **[2] Slots bearbeiten** - Bereiche wo Items erscheinen können
- **[3] Items bearbeiten** - Item-Profile für die Erkennung
- **[4] Scans bearbeiten** - Slots und Items verknüpfen (öffnet denselben Scan-Editor wie [1])
- **[5] Boss-Scans bearbeiten** - Bosse erkennen + Aktion auslösen (siehe Boss-Scan-Sektion)
- **[6] Icon-Scans bearbeiten** - Symbol/Icon erkennen + Aktion auslösen (siehe Icon-Scan-Sektion)
- **[7] Auto-Scan** - Items aus allen Slots des gewählten Scans lernen (wie `autoscan` im Item-Editor)
- **[8] Import / Export** - Setup als ZIP teilen oder importieren

Im visuellen Scan-Reiter kann ein Spielfenster als dauerhafte Aufnahmequelle
gewählt werden. Items werden aus dem eingefrorenen Editor-Screenshot gelernt.
Beim Lauf wird dasselbe Fenster über denselben Aufnahmeweg frisch aufgenommen;
die gelernten Templates bleiben unverändert, während Slot- und Klickpositionen
relativ zum Fenster verschoben werden. Nach reinem Verschieben müssen Slots und
Items nicht neu gelernt werden. Bei einer neuen Fenstergrösse werden die Slots
proportional angepasst; für dadurch neue Slotgrössen wird einmal eine zusätzliche
Item-Vorlage gelernt.

### Slot-Editor (Menü → 2)

Verwaltet die Bereiche, in denen Items erscheinen können, und zwar die Slots des
**gewählten Item-Scans** — ein Scan besitzt seine Slots. Presets sind Vorlagen
daneben: Slots lassen sich als Preset ablegen und in einen anderen Scan laden.

**Ablauf:**
1. Slots hinzufügen, bearbeiten, löschen (oder per `auto` erkennen lassen)
2. `done` → die Slots werden im Scan gespeichert
3. `cancel` → Änderungen werden verworfen

**Befehle im Editor:**

| Befehl | Beschreibung |
|--------|--------------|
| `auto` | Automatische Slot-Erkennung mit OpenCV |
| `repair` | Alle Slots neu vermessen (Namen bleiben, nur die Koordinaten werden neu gemessen) |
| `add` | Manuell einen Slot hinzufügen |
| `edit <Nr>` | Slot bearbeiten |
| `del <Nr>` | Slot löschen |
| `del all` | Alle Slots löschen |
| `show` | Alle Slots anzeigen |
| `save <Name>` | Die Slots als Preset speichern |
| `load <Name>` | Ein Preset laden |
| `preset del <Name>` | Ein Preset löschen |
| `done` | Speichern und Editor verlassen |
| `cancel` | Änderungen verwerfen und Editor verlassen |

### Automatische Erkennung

Mit `auto` werden Slots automatisch per Farbe erkannt:
1. Region markieren (oben-links, unten-rechts)
2. Screenshot wird erstellt
3. Hintergrundfarbe des Slots angeben
4. Slots werden automatisch erkannt und nummeriert
5. Screenshot und Vorschau werden in `sequences/<name>/bilder/` gespeichert

### Item-Editor (Menü → 3)

Verwaltet die Item-Profile des **gewählten Item-Scans** — ein Scan besitzt seine
Items. Wie beim Slot-Editor sind Presets Vorlagen daneben (`save`, `load`).

**Ablauf:**
1. Items lernen, hinzufügen, bearbeiten, löschen
2. `done` → die Items werden im Scan gespeichert
3. `cancel` → Änderungen werden verworfen

**Befehle im Editor:**

| Befehl | Beschreibung |
|--------|--------------|
| `autoscan` | **Alle Slots automatisch scannen + Items mit Templates + Markern erstellen** (Duplikate werden via Template-Match übersprungen) |
| `autoscan nocolor` | Auto-Scan nur mit Templates (keine Marker-Farben) |
| `learn <Nr>` | Item von Slot Nr. lernen (scannt Marker-Farben + Template) |
| `learn <Nr>-<Nr>` | Mehrere Items auf einmal lernen (Bulk-Learn, siehe unten); mit `simple` ohne Template |
| `add` | Manuell ein Item hinzufügen |
| `edit <Nr>` | Item bearbeiten (Priorität, Farben, Bestätigung) |
| `rename <Nr>` | Item umbenennen (inkl. Template-Datei) |
| `autoname` | Auto-gelernte „Auto …“-Items per LLM benennen (von Hand, nie im Scan) |
| `del <Nr>` | Item löschen |
| `del all` | Alle Items löschen |
| `template <Nr>` | Template für Item setzen/entfernen |
| `templates` | Verfügbare Templates anzeigen |
| `show` | Alle Items anzeigen |
| `save <Name>` | Die Items als Preset speichern |
| `load <Name>` | Ein Preset laden |
| `preset del <Name>` | Ein Preset löschen |
| `done` | Speichern und Editor verlassen |
| `cancel` | Änderungen verwerfen und Editor verlassen |

### Auto-Scan (`autoscan`)

Der schnellste Weg, viele Items auf einmal anzulegen — perfekt für ein vollständiges Inventar:

1. Slots vorab definieren (am besten via `auto` im Slot-Editor)
2. `autoscan` im Item-Editor (oder Menü-Punkt 7 im Item-Scan-Menü)
3. Einmalig konfigurieren: Kategorie, Prioritäts-Modus, Bestätigungs-Punkt, Konfidenz, Marker an/aus
4. Programm scannt alle Slots und vergleicht gegen bestehende Items. Bereits vollständig
   gelernte Duplikate werden übersprungen; bei demselben Item in einer neuen Slot-Grösse
   wird eine zusätzliche Vorlage ergänzt. Nur wirklich neue Inhalte werden neue Items.
5. Anschliessend nur noch via `rename <Nr>` umbenennen

**Modi:**
- `autoscan` — Templates + Marker-Farben (Standard, robust)
- `autoscan nocolor` — Nur Templates, keine Marker (schneller wenn die Items sehr unterschiedlich aussehen)

**Prioritäten:**
- **[1] Automatisch** — Slot-Reihenfolge bestimmt P1, P2, P3, ... (frühere Slots bevorzugt)
- **[2] Alle gleich (P1)** — Bei gleicher Kategorie entscheidet die Scan-Reihenfolge

### Item lernen

Mit `learn <Nr>` wird ein Item vom entsprechenden Slot gelernt:
1. Slot-Nummer eingeben
2. 1 Sekunde warten (Item muss sichtbar sein)
3. Marker-Farben werden automatisch gescannt
4. Name, Priorität und **Kategorie** eingeben
5. Template-Screenshot wird automatisch erstellt
6. Optional: Bestätigungs-Klick konfigurieren

### Bulk-Learn (mehrere Items auf einmal)

Mit `learn <Start>-<Ende>` können mehrere Items gleichzeitig gelernt werden:

```
learn 1-5               # Lernt Items von Slot 1 bis 5
```

**Ablauf:**
1. Gemeinsame Einstellungen eingeben (Name-Prefix, Kategorie, Template)
2. Für jeden Slot wird automatisch:
   - Screenshot erstellt
   - Marker-Farben gescannt
   - Item mit fortlaufender Nummer gespeichert (z.B. "Juwel_1", "Juwel_2", ...)
   - Template erstellt (falls gewählt)

### Kategorie-System

Items können einer **Kategorie** zugeordnet werden (z.B. "Hosen", "Jacken", "Juwelen"):

- Items **derselben Kategorie** konkurrieren - nur das mit der niedrigsten Priorität wird geklickt
- Items **verschiedener Kategorien** konkurrieren nicht - alle werden geklickt
- Ohne Kategorie ist jedes Item seine eigene Kategorie

**Beispiel:**
```
Pinkes Juwel   [Kategorie: Juwelen]  Priorität 1  ← wird geklickt
Blaues Juwel   [Kategorie: Juwelen]  Priorität 2  ← wird NICHT geklickt (P1 ist besser)
Rote Jacke     [Kategorie: Jacken]   Priorität 1  ← wird geklickt (andere Kategorie)
```

**JSON-Format:**
```json
{
  "Pinkes Juwel": {
    "name": "Pinkes Juwel",
    "priority": 1,
    "template": "pinkes_juwel.png",
    "template_variants": ["pinkes_juwel_62x57.png"],
    "min_confidence": 0.8,
    "category": "Juwelen"
  }
}
```

### Template-Matching

Items können per **Template-Matching** (Screenshot-Vergleich) erkannt werden:

1. Bei `learn` wird automatisch ein Template erstellt
2. Mit `template <Nr>` kann ein Template nachträglich gesetzt werden
3. Templates werden im `templates/`-Ordner der jeweiligen Sequenz gespeichert
4. `min_confidence` (0.0-1.0) bestimmt wie genau das Match sein muss
5. Pro Slot-Grösse wird eine passende Vorlage verwendet. Fehlt sie, zeigt das Studio
   „für diesen Scan noch nicht gelernt“; beim Lernen kann derselbe Item-Name gewählt
   werden, um die Grösse zu ergänzen.

Template-Matching ist genauer als Marker-Farben, besonders bei ähnlichen Items.

## Sequenz-Editor (`CTRL+ALT+E`)

### Phasen

Eine Sequenz besteht aus drei Phasen:

1. **INIT**: Einmalig vor allen Zyklen (Initialisierung, optional)
2. **LOOP**: Wird wiederholt (konfigurierbare Anzahl, mehrere Loops möglich)
3. **END**: Einmalig nach allen Zyklen (optional)

### Loop-Phasen

Jede Sequenz kann mehrere Loop-Phasen haben, die nacheinander durchlaufen werden. Beim Erstellen einer Loop-Phase werden Name und Wiederholungen abgefragt.

**Befehle im Loop-Editor:**

| Befehl | Beschreibung |
|--------|--------------|
| `add` | Neue Loop-Phase hinzufügen |
| `edit <Nr>` | Schritte einer Loop-Phase bearbeiten |
| `del <Nr>` | Loop-Phase löschen |
| `del <Nr>-<Nr>` | Mehrere Loop-Phasen löschen (z.B. `del 1-3`) |
| `del all` | Alle Loop-Phasen löschen |
| `time <Nr>` | Startzeit für Loop-Phase setzen/entfernen (z.B. `12:30`) |
| `show` | Alle Loop-Phasen anzeigen |
| `done` | Weiter zur END-Phase |

### Zeitgesteuerte Loops

Loop-Phasen können an eine bestimmte **Uhrzeit** gebunden werden (z.B. "Loop 3 startet nur um 12:30"):

- **Normale Loops** (ohne Zeit) laufen im Zyklus wie gewohnt
- **Zeitgesteuerte Loops** werden übersprungen, bis ihre Startzeit erreicht ist
- Die Zeit wird **nie verpasst**: Ein Hintergrund-Thread überwacht die Uhr und setzt ein Pending-Flag
- Die Ausführung erfolgt an der **natürlichen Position** im Zyklus (nicht als Interrupt)
- Der **Failsafe-Timer** wird durch das Warten nicht ausgelöst

**Einrichten:**
- Beim Erstellen: `Startzeit (HH:MM, leer = immer):` eingeben
- Nachträglich: `time <Nr>` im Loop-Editor (z.B. `time 3`)
- Entfernen: `time <Nr>` und dann `0` eingeben

**Beispiel:**
```
Loop 1: Ressourcen sammeln x5         ← läuft immer
Loop 2: Items verkaufen x3            ← läuft immer
Loop 3: Boss-Fight x1 [Start: 12:30] ← nur um 12:30
```

Loops 1 und 2 laufen im Zyklus weiter. Wenn 12:30 erreicht wird, führt der nächste Zyklus auch Loop 3 aus – danach wird Loop 3 wieder übersprungen bis zum nächsten Tag um 12:30.

### Editor-Befehle

| Befehl | Beschreibung |
|--------|--------------|
| `<Nr> <Zeit>` | Warte X Sekunden, dann klicke Punkt (z.B. `1 30`) |
| `<Nr> <Min>-<Max>` | Zufällige Wartezeit (z.B. `1 30-45`) |
| `<Nr> 0` | Sofort klicken ohne Wartezeit |
| `<Nr> color` | Warte bis die Punkt-Farbe ERSCHEINT, dann klicke |
| `<Nr> colorgone` | Warte bis die Punkt-Farbe VERSCHWINDET, dann klicke |
| `<Nr> <Zeit> color` | Warte X Sek, dann auf die Punkt-Farbe warten, dann klicke |
| `wait <Zeit>` | Nur warten, KEIN Klick (z.B. `wait 30`, `wait 30m`, `wait 2h`) |
| `wait <Min>-<Max>` | Zufällig warten, KEIN Klick (z.B. `wait 30-45`) |
| `wait 14:30` | Warte bis 14:30 Uhr (heute oder morgen), KEIN Klick |
| `wait <Nr> color` | Auf die Farbe eines Punktes warten, KEIN Klick |
| `wait <Nr> colorgone` | Warten bis die Punkt-Farbe VERSCHWINDET, KEIN Klick |
| `wait pixel` | Auf Farbe an der aktuellen Mausposition warten, KEIN Klick |
| `wait pixelgone` | Warten bis Farbe an der Mausposition VERSCHWINDET, KEIN Klick |
| `<Punkt-Nr> checkcolor` | Farbe **einmal** prüfen: passt sie → klicken, sonst Schritt überspringen |
| `<Punkt-Nr> checkgone` | einmal prüfen, ob die Farbe **weg** ist – sonst überspringen |
| `key <Taste>` | Taste sofort drücken (z.B. `key enter`) |
| `key <Zeit> <Taste>` | Warten, dann Taste drücken (z.B. `key 5 space`) |
| `key <Min>-<Max> <Taste>` | Zufällig warten, dann Taste (z.B. `key 30-45 enter`) |
| `scan <Name>` | Item-Scan ausführen (bestes pro Kategorie) |
| `scan <Name> best` | Item-Scan: nur 1 Item total (das absolute Beste) |
| `scan <Name> every` | Item-Scan: alle Treffer ohne Filter (für Duplikate) |
| `boss <Name>` | Boss-Scan ausführen (einmalig prüfen, dann Aktion oder ELSE/Default) |
| `watcher <Name>` | Boss-Watcher: wartet kontinuierlich bis ein Boss erscheint, dann Aktion |
| `icon <Name>` | Icon-Scan: Symbol/Icon (z.B. rotes „!") in Region erkennen → Aktion (Klick/Taste/Skip) |
| `... else skip` | Bei Fehlschlag **diesen Schritt** überspringen (nächster Schritt läuft weiter) |
| `... else skip_cycle` | Bei Fehlschlag **ganzen Zyklus** abbrechen (nächster Zyklus startet) |
| `... else restart` | Bei Fehlschlag **komplett neu starten** (inkl. INIT) |
| `... else <Nr> [s]` | Bei Fehlschlag anderen Punkt klicken (optional mit Wartezeit) |
| `... else key <T>` | Bei Fehlschlag Taste drücken |
| `ins <Nr>` | Nächsten Schritt an Position einfügen (statt am Ende) |
| `ins 0` / `ins end` | Insert-Modus beenden |
| `learn <Name>` | Neuen Punkt erstellen (direkt im Editor) |
| `points` | Alle verfügbaren Punkte anzeigen |
| `edit <Nr>` | Geführtes Menü zum Bearbeiten eines bestehenden Schritts |
| `color <Nr>` / `colorgone <Nr>` | Bestehenden Schritt auf Farb-Trigger umstellen (auf/bis WEG der aufgenommenen Farbe), dann Klick |
| `recolor <Nr>` | Trigger-Farbe eines Schritts per Maus neu setzen (Pixel-Position bleibt) |
| `time <Nr> <Zeit>` | Wartezeit eines bestehenden Schritts ändern |
| `noclick <Nr>` / `click <Nr>` | Schritt auf „nur warten" bzw. wieder auf Klick umstellen |
| `break <Nr>` | Haltepunkt an/aus: der Lauf hält **vor** diesem Schritt an und fragt (weiter / überspringen / ab hier schrittweise / abbrechen) |
| `copy <Nr>` | Schritt duplizieren (Kopie direkt dahinter) |
| `move <Nr> <Ziel>` | Schritt an eine andere Position schieben |
| `scale <Faktor>` | Alle Wartezeiten der Phase mit einem Faktor multiplizieren (`1.5` = länger) |
| `test <Nr>` | Schritt einmal sofort ausführen — ein echter Klick, ohne Wartezeit und Trigger |
| `verify <Nr> <Punkt-Nr> [gone]` | Nachprüfung setzen: nach der Aktion muss die Punkt-Farbe da (bzw. weg) sein; `verify <Nr> off` entfernt sie |
| `screenshot` / `ss` | Screenshot-Schritt anlegen (Bereich aufziehen; `screenshot full` = Vollbild) |
| `del <Nr>` | Schritt löschen |
| `del <Von>-<Bis>` | Mehrere Schritte löschen (z.B. `del 1-5`) |
| `del all` | Alle Schritte der Phase löschen |
| `show` | Aktuelle Schritte anzeigen (`show <Nr>` = alle Felder eines Schritts) |
| `help` / `?` | Kurzübersicht / ausführliche Hilfe |
| `done` | Phase abschliessen und speichern |
| `cancel` | Editor abbrechen (ohne Speichern) |

### Verfügbare Tasten

`enter`, `space`, `tab`, `escape`, `backspace`, `delete`,
`left`, `up`, `right`, `down`,
`f1`-`f12`,
`0`-`9`, `a`-`z`

### Beispiel-Sequenz

```
[INIT: 0] > 1 5           # Punkt 1 klicken, 5s warten
[INIT: 1] > 2 color       # Warten bis Punkt-Farbe erscheint, dann Punkt 2 klicken
[INIT: 2] > key enter     # Enter-Taste drücken
[INIT: 3] > done

[Loop 1: 0] > 3 30-45      # Punkt 3 klicken, 30-45s zufällig warten
[Loop 1: 1] > scan items   # Item-Scan ausführen (bestes pro Kategorie)
[Loop 1: 2] > wait 10-15   # 10-15s zufällig warten ohne Klick
[Loop 1: 3] > 4 colorgone  # Warten bis Punkt-Farbe verschwindet, dann Punkt 4 klicken
[Loop 1: 4] > done

Zyklen: 10                 # 10 Durchläufe

[END: 0] > 5 0             # Am Ende: Punkt 5 klicken (z.B. Logout)
[END: 1] > key enter       # Enter drücken
[END: 2] > done
```

### Beispiel mit zeitgesteuertem Loop

```
[INIT: 0] > 1 5            # Login
[INIT: 1] > done

[Loop 1: Sammeln x5]       # Läuft immer (5 Wiederholungen)
  > 2 30-45                 # Ressourcen sammeln
  > 3 0                     # Inventar öffnen
  > done

[Loop 2: Boss x1 [Start: 12:30]]  # Nur um 12:30 Uhr
  > 4 color                 # Warte auf Boss-Spawn (Punkt-Farbe erscheint)
  > 5 0                     # Angreifen
  > done

Zyklen: 100

[END: 0] > 6 0              # Logout
[END: 1] > done
```

Loop 1 läuft in jedem Zyklus. Loop 2 wird übersprungen bis 12:30 erreicht ist – dann wird es einmal ausgeführt und danach wieder übersprungen bis zum nächsten Tag.

## Boss-Scan System

Boss-Scans erkennen einen Boss in einer fest definierten Region und lösen eine zugeordnete Aktion aus (Klick, Taste, Item-Scan, Skip, Restart).

Zwei Wege dorthin:

- **Studio** (`CTRL+ALT+V` → SCAN-ART „Bosse“) — Region mit zwei Klicks im Bild, Vorlage per Knopf, Test mit Ergebnis und Konfidenz. Für jede spätere Änderung der kürzere Weg: jedes Feld steht rechts und ist einzeln setzbar.
- **Konsole** (Item-Scan-Menü → **[5] Boss-Scans bearbeiten**) — der lineare Assistent, unverändert. Beide schreiben dieselben Dateien.

### Boss-Profil

Ein `BossProfile` definiert wie ein Boss erkannt wird und was passieren soll:

- **Erkennung**: Marker-Farben (wie bei Items) und/oder Template (Screenshot), optional mit LLM Vision oder OCR-Texterkennung
- **Aktion**: `scan` (Item-Scan starten), `click` (an Position klicken), `key` (Taste drücken), `skip` (Step übergehen), `skip_cycle` (Zyklus abbrechen), `restart` (Sequenz neu starten)
- **Action-Delay**: Wartezeit vor der Aktion

### Verwendung in Sequenzen

| Befehl | Verhalten |
|--------|-----------|
| `boss <Name>` | Einmaliger Scan. Wenn nichts erkannt → ELSE-Action oder Default-Action |
| `watcher <Name>` | Wartet in Schleife (alle `llm_watcher_interval` Sekunden) bis ein Boss erkannt wird, dann Aktion |

**Boss-Watcher Exit-Bedingungen:**
- `llm_watcher_max_scans` — nach N Scans ohne Treffer abbrechen (`0` = unbegrenzt)
- `llm_watcher_timeout` — nach X Sekunden abbrechen (`0` = unbegrenzt)
- `CTRL+ALT+S` (Sequenz stoppen) bricht den Watcher ebenfalls ab

### LLM Vision Boss-Detection

Optional kann ein lokales Vision-LLM (Ollama oder LM Studio) Bosse anhand des Screenshots erkennen — besonders nützlich wenn Templates/Marker zu unzuverlässig sind oder neue Bosse automatisch entdeckt werden sollen.

**Voraussetzungen:**
- **Ollama**: Installation von [ollama.com](https://ollama.com), dann ein Vision-Modell laden:
  ```bash
  ollama pull llava           # Standard, schnell
  ollama pull moondream       # Kleiner, oft schneller
  ollama pull bakllava        # Alternative
  ```
- **LM Studio**: App starten, ein LLaVA-kompatibles Modell laden, lokalen Server aktivieren

**Aktivierung pro Boss-Scan:**
Im Boss-Scan-Editor → SCHRITT 5 (LLM Vision):
- `use_llm: true` aktiviert LLM für diesen Scan
- `llm_fallback: true` → LLM nur wenn Templates/Marker nichts finden (sicher, schnell)
- `llm_fallback: false` → LLM **primär** statt Templates/Marker (langsam, aber flexibel)

**SCHRITT 6 (OCR Texterkennung):**
- `use_ocr: true` aktiviert OCR für diesen Scan (EasyOCR oder Tesseract)
- `ocr_fallback: true` → OCR nur wenn Templates/Marker/LLM nichts finden (Fallback)
- `ocr_fallback: false` → OCR **primär** für Texterkennung (schneller als LLM für reine Texterkennung)

**Globale Einstellungen** (`config.json`):

| Feld | Standard | Beschreibung |
|---|---|---|
| `llm_enabled` | `false` | LLM-Erkennung global aktivieren |
| `llm_provider` | `"lmstudio"` | `"ollama"` oder `"lmstudio"` |
| `llm_model` | `"google/gemma-4-12b-qat"` | Modell-Name (Provider-Fallbacks: `"gemma3n:e4b"` für Ollama / `"google/gemma-4-12b-qat"` für LM Studio) |
| `llm_timeout` | `60` | Timeout pro Anfrage in Sekunden |
| `llm_reasoning` | `false` | Ausführliches Nachdenken anfordern. Das kann die Antwort verzögern. |
| `llm_two_stage` | `true` | Studio fragt zuerst nach der Item-Art und grenzt damit die Varianten ein. |
| `llm_references` | `true` | Bereits benannte Vorlagen desselben Scans zum Bildvergleich nutzen. |
| `llm_warmup` | `false` | Bei aktivierter LLM-Erkennung das Modell beim Programmstart im Hintergrund mit einem weißen Testbild vorwärmen. |
| `llm_retry_count` | `2` | Wiederholungen bei `KEIN_BOSS` (0 = kein Retry, 2 = 3 Versuche gesamt) |
| `llm_async` | `false` | Boss-Scan/Watcher im Hintergrund-Thread — Sequenz läuft parallel weiter |
| `llm_boss_prompt` | `null` | Custom-Prompt (null = eingebauter OCR-Analyst-Prompt) |

**`llm_async` — Nicht-blockierender Modus:**
Wenn aktiviert, startet der Boss-Scan/Watcher-Step einen Hintergrund-Thread und kehrt sofort zurück. Die Sequenz läuft parallel weiter — `Warte 20s`-Steps und andere Klicks werden nicht verzögert. Sobald der LLM-Thread die Boss-Aktion ausführt, pausiert der Sequenz-Worker kurz bis die Klicks abgeschlossen sind.

Nach einem Stopp kann eine bereits gesendete Anfrage noch bis zur Antwort oder
zum Timeout laufen. Eine verspätete Antwort löst keine Aktion aus und lernt
keinen Boss. Währenddessen wird ein neuer Start abgelehnt. Starte die Sequenz
danach erneut. Eine vorgemerkte Folgesequenz entfällt in diesem Fall, das
Nachladen geänderter Daten wird nachgeholt.

> **Hinweis:** Im async-Modus wird `else_config` (ELSE-Aktion bei "kein Boss") ignoriert, da die Sequenz zu diesem Zeitpunkt bereits weitergelaufen ist.

**Auto-Save unbekannter Bosse**: Wenn das LLM einen Boss-Namen nennt, der noch nicht in der Liste ist, wird er automatisch als neuer Boss mit `action: skip` gespeichert. Du musst nur noch eine Aktion zuweisen.

**Standalone-Test**: `python tools/test_llm.py` testet Bilderkennung ohne den Autoclicker:
```bash
python tools/test_llm.py             # Verbindungstest + interaktiver Screenshot-Modus
python tools/test_llm.py screenshot  # Einmal-Screenshot direkt analysieren
```

**Katalog aus der Marktanalyse.** Bei jedem vollständigen Marktlauf entsteht
`market_analysis/output/catalog.json` aus den bereits geladenen Spieldaten.
Auch Items ohne Marktangebot sind enthalten. Für diese Datei ist kein
zusätzlicher API-Abruf nötig. Unter **Einstellungen → Item-Katalog** siehst
du die Quelle, die Anzahl der Items und Gegner und den Zeitpunkt.

Lass den Pfad leer, um den Marktkatalog automatisch zu verwenden. Bei einem
älteren Idle-Clans-Katalog aus der Spiel-API ergänzt die Anwendung beim Lesen
die neuen Items und aktualisiert Kategorien und Grundwerte. Lokale Einträge,
`de` und `aliases` bleiben erhalten. Der Marktlauf verändert deine eigene
Datei nicht. Kataloge anderer Spiele bleiben separat. Für einen Einzelabruf
ohne Marktanalyse gibt es weiterhin **Katalog aus der Spiel-API holen**.

**Item-Namen und Referenzen.** Schalte den Katalog im jeweiligen Scan ein,
um die Auswahl auf passende Katalogeinträge zu begrenzen. Das Studio ordnet
bekannte deutsche Namen wie „Platin Handschuhe“ dem englischen Eintrag
„Platinum Gloves“ zu. Eigene Einträge können `de` und eine Liste `aliases`
enthalten. Mehrdeutige Übersetzungen bleiben offen. Ohne Katalog entstehen
freie Beschreibungen. Bei nahezu identischen Bildern genügt eine eindeutige
fremde Vorlage. Mit Katalog können Form und Farbe anderer Ausrüstung die
Variante eingrenzen. Prüfe die Vorschläge vor dem Speichern.

Unter **Einstellungen → LLM** zeigt das Studio die Statistik des gespeicherten
Modells an. Eine zweistufige Benennung zählt als ein Versuch mit bis zu
zwei Anfragen. Ein erneuter Versuch nach einem Timeout zählt separat.
Die Quote misst, wie oft ein Name zurückkam. Ob er stimmt, prüft der
Vergleich mit bekannten Items. Die Summen in `logs/llm-stats.sqlite3`
enthalten weder Bilder noch Antworten. Aufwärmanfragen zählen bei der
Antwortzeit und den Tokens mit, bei der Erkennungsquote bleiben sie außen vor.

**Wie gut trifft die Benennung?** `python tools/llm_bench.py` misst es gegen
den eigenen Bestand: Items, deren Namen im Katalog stehen, sind der
Goldstandard, und jede Variante bekommt dieselben Proben.

```bash
python tools/llm_bench.py                        # Standard: gelernte Vorlagen
python tools/llm_bench.py --image slot            # Ausschnitt aus dem gemerkten Bild
python tools/llm_bench.py --all-models         # jedes Modell des Servers
python tools/llm_bench.py --two-stage           # erst die Art, dann der Name
python tools/llm_bench.py --two-stage --references  # andere Items als Bildvergleich
python tools/llm_bench.py --votes 3            # dreimal fragen, Mehrheit
```

Vor der Messung lädt eine Aufwärmanfrage das Modell, sofern `--no-warmup`
fehlt. Alle Vorlagen des jeweils geprüften Katalogeintrags sind vom
Bildvergleich ausgeschlossen. Scans und Vorlagen bleiben unverändert.
Anfragen fließen in die lokale LLM-Statistik ein.

### OCR Texterkennung Boss-Detection

Alternative zu LLM Vision: Lokale OCR-Engine (EasyOCR oder Tesseract) für schnelle, deterministische Texterkennung von Boss-Namen. Besonders nützlich wenn Boss-Namen als Text im Screenshot stehen.

**Voraussetzungen:**
- **EasyOCR**: `pip install easyocr` (empfohlen, GPU-Unterstützung möglich)
- **Tesseract**: `pip install pytesseract` + [Tesseract-Installation](https://github.com/UB-Mannheim/tesseract/wiki)

**Vorteile gegenüber LLM:**
- Schneller (kein HTTP-Request, lokal)
- Determinisitsch (gleiche Eingabe = gleiche Ausgabe)
- Ressourcenschonend
- Gut für pure Text-Erkennung

**Vorteile von LLM:**
- Flexibel (versteht Kontext, Symbole, Layouts)
- Kein Trainieren nötig
- Bessere Genauigkeit bei komplizierten Layouts

**Aktivierung pro Boss-Scan:**
Im Boss-Scan-Editor → SCHRITT 6 (OCR Texterkennung):
- `use_ocr: true` aktiviert OCR für diesen Scan
- `ocr_fallback: true` → OCR nur als Fallback wenn Templates/Marker/LLM nichts finden
- `ocr_fallback: false` → OCR **primär** (vor LLM/Templates)

**Globale Einstellungen** (`config.json`):
- `ocr_enabled: true` muss zusätzlich gesetzt sein
- `ocr_backend: null` (Auto-Detect) oder `"easyocr"` / `"tesseract"`
- `ocr_languages: "en"` (kommasepariert, z.B. `"en,de"` für English + Deutsch)
- `ocr_min_confidence: 0.3` (Mindest-Konfidenz 0-1)
- `ocr_retry_count: 3` (Wiederholungen bei „kein Text erkannt“; 0 = nicht wiederholen)

**Standalone-Test**: `python tools/test_ocr.py` testet OCR-Backends und Texterkennung:
```bash
python tools/test_ocr.py                        # Backend-Status + Region wählen
python tools/test_ocr.py test                   # Nur Backend-Verfügbarkeit prüfen
python tools/test_ocr.py bild.png               # Bild-Datei analysieren
python tools/test_ocr.py --region 100,200,800,600   # Region direkt angeben
python tools/test_ocr.py --bosses "Dragon,Goblin"   # Gegen Boss-Namen matchen
```

## Icon-Scan System

Icon-Scans erkennen ein **einzelnes Symbol/Icon** in einer Region und lösen eine Aktion aus — gedacht für Status-Marker wie ein rotes „!", das z.B. eine nicht machbare Mission kennzeichnet. Im Gegensatz zum Item-Scan wird nichts „eingesammelt": es ist eine reine *erkennen → handeln*-Logik ohne Slots, Kategorien oder LLM. Erstellung über das Item-Scan-Menü → **[6] Icon-Scans bearbeiten**.

Eine `IconScanConfig` definiert:

- **Region**: wo gesucht wird (eng ums Icon legen — robuster fürs Template-Matching)
- **Erkennung**: Template-Bild (OpenCV) **oder** Farb-Marker (mit `color_tolerance`). Für Farb-Marker empfiehlt sich `scan_marker_min_pixels > 1`, damit einzelne Rausch-Pixel nicht auslösen.
- **Aktion** bei Fund: `click` (Standard, z.B. „Ablehnen"-Button), `key` (Taste), `skip` (nur erkennen), `skip_cycle` (Zyklus abbrechen), `restart` (Sequenz neu starten) — mit optionalem Action-Delay.

### Verwendung in Sequenzen

| Befehl | Verhalten |
|--------|-----------|
| `icon <Name>` | Region prüfen. Icon erkannt → Aktion. Nicht erkannt → ELSE-Action oder Schritt überspringen |

**Beispiel** — eine nicht machbare Mission am roten „!" erkennen und ablehnen:
1. Item-Scan-Menü → **[6] Icon-Scans bearbeiten** → Neuen Icon-Scan erstellen
2. Region eng um das „!" wählen, Template aufnehmen (oder Farb-Marker des Rots setzen)
3. Aktion „Punkt klicken" → auf den „Ablehnen/Abbrechen"-Button
4. Im Sequenz-Editor: `icon MeinIcon`

## Sicherheit & Tarnung

Drei Features für längere unbeaufsichtigte Sessions, alle deaktivierbar.

### Window-Fokus-Check

Verhindert dass Klicks in andere Fenster (Browser, Chat, IDE) gehen wenn man weg-tabbed.

```json
{
  "window_focus_check": true,
  "window_focus_title": "Idle Clans",
  "window_focus_action": "pause"
}
```

- Vor jedem Klick/Tastendruck wird der Titel des aktiven Fensters geprüft (case-insensitive Substring-Match)
- `window_focus_action: "pause"` — wartet bis das Fenster wieder vorne ist
- `window_focus_action: "stop"` — bricht die Sequenz sauber ab

### Humanization

Macht das Klick-Muster für Anti-Bot-Detection schwerer erkennbar.

```json
{
  "humanize_enabled": true,
  "humanize_click_jitter": 3,
  "humanize_micro_delay_min": 0.05,
  "humanize_micro_delay_max": 0.15,
  "humanize_break_interval_min": 45,
  "humanize_break_duration_min": 2,
  "humanize_break_duration_max": 5
}
```

- **Klick-Jitter**: ±N Pixel Zufalls-Offset um die Ziel-Koordinaten
- **Mikro-Delays**: Zufällige Wartezeit (min-max Sekunden) **vor** jedem Klick/Tastendruck
- **Periodische Pausen**: Alle X Minuten eine Pause von Y bis Z Minuten Länge (humanize_break_*)

### Session-Log (CSV)

Schreibt jede Aktion in eine CSV-Datei pro Sequenz-Start.

```json
{
  "session_log_enabled": true,
  "session_log_dir": "logs"
}
```

Pro Session entsteht eine Datei `logs/YYYY-MM-DD_HHMMSS_<Sequenz>.csv` mit Spalten:
`timestamp, elapsed_sec, event, detail, x, y, extra`

**Geloggte Events**: nicht nur, *was geklickt* wurde (`click`, `key`), sondern auch, *was gesehen* wurde — `timeout` (welcher Schritt hängt), `item_found`, `detected`, `verify_ok`/`verify_miss` — dazu die Wartezeiten (`wait`, `color_wait`, `pause`), der Fokus (`focus_lost_pause`, `focus_lost_stop`, `focus_restored`), die Humanize-Pausen und der Rahmen der Session. Die vollständige Liste steht im Code (`log_event()`-Aufrufe), ausgewertet wird sie mit `python tools/log_report.py`, das auch meldet, welche Ereignisarten es nicht kennt.

Nützlich für: Items/Stunde-Auswertung, "warum hat der Bot heute weniger gemacht als gestern", Debugging von Sequenz-Aussetzern.

## Setup importieren / exportieren (`CTRL+ALT+I`)

Komplettes Setup als ZIP zwischen PCs (oder mit anderen Spielern) teilen. **Koordinaten werden automatisch an den Ziel-Bildschirm angepasst**.

### Export

1. `CTRL+ALT+I` → "Exportieren (alles)" oder "Exportieren (mit Auswahl)"
2. Bei "mit Auswahl": zwei Bereiche, je Ja/Nein — die Sequenzordner (samt Punkten, Scans und Vorlagen) und die Config
3. **Referenz für die Koordinaten-Anpassung**:
   - Wird das Spielfenster (Titel aus `window_focus_title`, Standard „Idle Clans") gefunden, wird seine **Client-Grösse automatisch** als Referenz genommen — kein manuelles Klicken nötig.
   - Andernfalls (Fenster nicht offen/gefunden): **zwei Referenzpunkte manuell setzen** (Maus an die Stelle bewegen, Enter) — z.B. Oben-Links und Unten-Rechts im Spielfenster.
4. Dateiname vergeben (Default: `autoclicker_export_<timestamp>.zip`)
5. ZIP wird in `exports/` gespeichert — oder im Teilen-Ordner (`share_folder`), wenn einer eingestellt ist (s. u.)
6. Anleitung für den Empfänger wird angezeigt

Das ZIP enthält: `manifest.json` (inkl. Spielfenster-Grösse falls erkannt), die Sequenzordner unter `sequences/<name>/` (Ablauf, Punkte, Scans, Vorlagen, gemerkte Bilder) und optional die Config (gefiltert).

### Import

1. Empfänger legt die ZIP-Datei in `exports/` (oder ins Hauptverzeichnis)
2. `CTRL+ALT+I` → "Importieren"
3. Datei aus der Liste auswählen
4. Inhalt der ZIP wird angezeigt + Referenzpunkte des Exporters
5. **Anpassungs-Modus wählen**:
   - Enthält das Export-Manifest die Spielfenster-Grösse **und** das Spielfenster läuft gerade:
     - **[1] Automatisch aus Fenstergrösse** (empfohlen) → Skalierung wird aus Export- vs. aktueller Fenstergrösse berechnet, kein Klicken nötig
     - **[2] Manuell** (zwei Punkte klicken, gleiche Stellen wie der Exporter)
     - **[3] 1:1** (gleicher Bildschirm)
   - Sonst (kein Fenster-Rect / Fenster nicht gefunden): **[1] Remapping** (zwei Punkte manuell) oder **[2] 1:1**
6. Ja/Nein wählen, was importiert werden soll — die Sequenzordner und die Config, gefragt wird nur nach dem, was das Bündel enthält
7. **Merge** (bestehende Daten behalten + ergänzen) oder **Ersetzen**

### Wie das Remapping funktioniert

Egal ob fenster-basiert (automatisch) oder per Hand: aus zwei Referenzpunkt-Paaren (Quelle → Ziel) berechnet das Programm Skalierung und Verschiebung. Bei der automatischen Variante sind die zwei Punkte die obere-linke und untere-rechte Ecke des Spielfenster-Client-Bereichs.
- `scale_x = (dst2.x - dst1.x) / (src2.x - src1.x)` (analog für Y)
- `offset_x = dst1.x - src1.x * scale_x`

Diese Transformation wird auf **alle** Koordinaten angewendet. Eine Koordinate steht nur im Punkt der Sequenz — Klick-Ziele, Prüf-Pixel, Bestätigungs-Klicks und ELSE-Klicks verweisen per ID darauf und sind damit mitgerechnet; dazu kommen die Slots (Region und Klickstelle), der Fenster-Anker der Item-Scans, die Regionen der Boss- und Icon-Scans und die Screenshot-Regionen.

**Tipp**: Nutze als Referenzpunkte feste UI-Elemente die auf jedem Bildschirm leicht zu finden sind — z.B. die Ecken des Spielfensters oder feste Buttons.

### Teilen-Ordner (OneDrive, Dropbox, Netzlaufwerk)

Statt ZIPs zu verschicken: im Studio unter **Teilen → Teilen-Ordner → Ordner
wählen …** einen synchronisierten Ordner einstellen, auf jedem PC. Danach

- schreibt **Exportieren** dorthin statt nach `exports/` — eine einzelne
  angehakte Sequenz heisst dabei wie sie (`raid.zip`), ein neuer Export ersetzt
  also den alten, und die anderen PCs finden unter demselben Namen immer die
  neueste Fassung;
- stehen unter **Gespeicherte Exporte** auch die Bündel der anderen PCs (Marke
  „Teilen-Ordner“); **Vorschau öffnen** zeigt, was darin steckt, und
  **Jetzt importieren** rechnet die Koordinaten über die Fenstergrösse auf
  diesen PC um.

**Geteilt werden Bündel, nicht `sequences/` selbst.** Jeder PC hat eigene
Monitore und eine eigene Fensterlage; ein synchronisierter Sequenzordner
übernähme die Punkte 1:1, und zwei PCs, die gleichzeitig speichern, hinterliessen
Konfliktkopien. Der Pfad selbst gilt nur auf diesem PC und reist nicht mit einem
Bündel mit. Ist der Ordner gerade nicht da (Platte ab, OneDrive umgezogen), wird
nicht exportiert — ein Bündel unter `exports/` käme auf keinem anderen PC an.
Die Sicherung vor einer Kalibrierung bleibt immer unter `exports/`.

## Sequenzen zwischen PCs teilen

Eine Sequenz ist eine **vollständige Besitzeinheit**: `sequences/<name>/` enthält
den Ablauf, die sequenzlokalen Punkte, alle Scans, die Vorlagen und die
gemerkten Bilder. Den Ordner zu kopieren reicht deshalb — es gibt nichts
daneben, das mitmüsste.

Was dabei **nicht** passiert: die Koordinaten werden beim Laden nicht angepasst.
Früher glich der Loader Schritte über ihren **Namen** mit lokalen Punkten ab,
schrieb sie um und speicherte die Datei sofort. Das ist ersatzlos entfallen, und
zwar aus einem handfesten Grund: aufgenommene Punkte heissen per Default `P<id>`
— eine fremde Sequenz bringt also einen Schritt namens „P3" mit, und der lokale
„P3" liegt garantiert woanders. Der Abgleich hat solche Schritte stillschweigend
verschoben.

Geblieben ist die **Diagnose**: passt die Koordinate eines Schritts nicht zum
gleichnamigen lokalen Punkt, wird das gemeldet — geändert wird nichts.

Für einen anderen Bildschirm gibt es die zwei Wege, die wirklich rechnen:

| Weg | wofür |
|---|---|
| Import mit Fenster-Remapping (`CTRL+ALT+I`) | anderer Bildschirm, anderes Fenster — rechnet alle Koordinaten um |
| Teilen-Ordner (Studio → Teilen) | dasselbe, nur ohne Verschicken: Bündel liegen in einem synchronisierten Ordner |
| Studio → Werkzeuge → Kalibrieren | derselbe Bestand, verschobene Anordnung — mit Vorschau vor dem Anwenden |

Passt gar nichts mehr zusammen (Spiel-Update, neue Fensterlage pro Element),
hilft kein Versatz: dann die **Klick-Runde** nehmen (Studio → Werkzeuge oder
Punkte-Menü → `reclick`). Die Sequenz läuft dabei einmal ganz normal ab, und
vor jedem Klick steht der Mauszeiger 2 Sekunden auf der Stelle:

- **nichts tun** — stimmt die Farbe noch, klickt der Lauf selbst; stimmt sie
  nicht, wartet er auf deinen Klick
- **Maus bewegen** — der Countdown hält an, du platzierst in Ruhe und klickst
- **ESC** — die Stelle bleibt, wie sie war, und der Lauf geht weiter
- **CTRL+ALT+SHIFT+E** — das Spiel fragt neu nach: der Lauf hält an, dein nächster
  Klick wird als eigener Schritt eingefügt (Wartezeit 2 Sekunden)
- **CTRL+ALT+SHIFT+W** — diesen Knopf gibt es nicht mehr: der Schritt entfällt

Item-Scans laufen dabei einfach mit. Findet einer nichts, sagt die Runde,
warum. Sind die Slots verschoben (etwa 14 statt 13 je Reihe), richtet sie sie
selbst neu aus und scannt gleich noch einmal. Ist es etwas anderes, endet der
Lauf mit Grund, Bild und einem Knopf direkt zum Scan; was du bis dahin gesetzt
hast, bleibt erhalten.

Das Studio zeigt dazu gross, was gerade gilt, und je Punkt ein Bild vor und
nach dem Klick. Am Ende — oder früher mit `CTRL+ALT+J` — kommt eine Liste aller
Änderungen mit diesen Bildern. Einzelne lassen sich abwählen; gespeichert wird
erst mit „Übernehmen“ (oder noch einmal `CTRL+ALT+J` für alles).

## Fernstart über Discord

Mehrere PCs starten dieselbe Sequenz im selben Augenblick: wer in einem
gemeinsamen Discord-Kanal `!start raid` schreibt, startet auf jedem PC, dessen
Besitzer das Wort `raid` und den Absender freigegeben hat, die Sequenz, die
**dort** hinter dem Wort steht — 20 Sekunden nach der Nachricht. Die Startzeit
kommt aus dem Zeitstempel der Nachricht, also starten alle PCs gleichzeitig,
egal wer sie wann liest; Voraussetzung ist nur eine richtig gehende Uhr.

| im Kanal | was passiert |
|---|---|
| `!start <wort>` | startet nach 20 s die freigegebene Sequenz (Countdown wie beim Zeitplan, `CTRL+ALT+S` bricht ab) |
| `!stop` oder 🛑 unter dem `!start` | hält Lauf oder Countdown an — startet nie etwas |
| `!status` | jeder PC sagt, was läuft und welche Wörter er kennt |

Jeder PC antwortet mit einer Zeile, die mitwandert: „startet um …“ → „läuft“ →
„fertig — 12 Zyklen, 3400 Klicks“.

**Einrichten (einmal, von dem, der den Bot anlegt):**

1. [discord.com/developers](https://discord.com/developers/applications) → *New Application* → *Bot*:
   *Reset Token* und kopieren, **Message Content Intent** einschalten, **Public Bot** ausschalten.
2. *OAuth2 → URL Generator*: Scope `bot`, Rechte *View Channels*, *Send Messages*,
   *Read Message History*, *Add Reactions* — den Link öffnen und den Bot in euren Server holen.
3. In Discord den Entwicklermodus einschalten (Einstellungen → Erweitert) und per
   Rechtsklick auf den Kanal die **Kanal-ID** kopieren.

**Auf jedem PC** im Studio-Reiter **Fernstart**: Token und Kanal-ID eintragen,
Wörter ihren Sequenzen zuordnen, Personen freigeben (wer im Kanal geschrieben hat,
steht dort mit einem „erlauben“-Knopf) und den Schalter einschalten. Die Liste
„Bereit?“ zeigt, was noch fehlt.

**Sicherheit:** Aus Discord kommt nur ein Wort. Was es auf diesem PC startet,
legt allein der Besitzer im Studio fest; Discord kann nichts ändern, nichts
herunterladen und keine Einstellung setzen. Konkret:

- Freigaben und Token stehen in `remote.json` — nur auf diesem PC, nicht in
  der `config.json`, nicht im Export-Bündel, nicht im Git.
- Es zählt die Discord-**ID** des Absenders, nie der Name. Wer nicht freigegeben
  ist, bekommt keine Antwort.
- Der Hauptprozess prüft jeden Auftrag selbst noch einmal gegen `remote.json`.
- Ohne **Fensterfokus-Prüfung** (`window_focus_check`) startet aus der Ferne
  nichts — wer startet, sitzt nicht vor diesem Bildschirm.
- Was beim Einschalten schon im Kanal stand, löst nichts aus; ein zu spät
  gesehener Start startet nicht.
- Die Verbindung geht nur von diesem PC aus (wie ein Browser); es wird kein Port
  geöffnet. Gelesen wird alle 5 Sekunden, nur solange `main.py` läuft.

## Laufzeit-Steuerung

Während eine Sequenz läuft:

- **CTRL+ALT+S** - Stoppt die Sequenz komplett
- **CTRL+ALT+F** - Sanfter Abbruch (aktuellen Zyklus abschliessen, dann END-Phase + Stop)
- **CTRL+ALT+G** - Pausiert/Setzt fort (Fortschritt bleibt erhalten); steht der Lauf an einem Haltepunkt, heisst es „weiter"
- **CTRL+ALT+K** - Überspringt die aktuelle Wartezeit
- **CTRL+ALT+SHIFT+K** - Überspringt den ganzen Block, samt Klick/Taste/Scan
  (dasselbe wie „Block überspringen" im Live-Run des Studios)

### Ab einem Block starten

Im Studio einen Block wählen und im Inspektor **„Ab hier starten"** drücken: die
Sequenz läuft ab genau diesem Block — alles davor wird übersprungen, bei einem
Block in einer Loop-Phase auch START. Danach läuft sie wie ein normaler Start
weiter: die restlichen Durchläufe der Phase und alle folgenden Phasen vollständig,
der nächste Zyklus wieder von vorn. Der Einstieg gilt für diesen einen Start; der
Live-Run zeigt ihn im Kopf („ab Loop 'X' · Block 3"). Wer nur EINEN Block sehen
will, nimmt daneben „Block einmal testen" — das führt ihn aus und hört auf.

### Haltepunkte

Ein Block kann einen **Haltepunkt** tragen (Studio: Schalter „Haltepunkt" im
Inspektor, Karte zeigt „⏸ halt"; Konsole: `break <Nr>`). Der Lauf geht bis dorthin
und hält **vor** dem Block an — wie der manuelle Schrittmodus, nur an genau dieser
Stelle. Im Live-Run des Studios erscheint dieselbe Tafel wie im Schrittmodus:
**Weiter**, **Überspringen**, **Ab hier schrittweise** (schaltet in den
Schrittmodus, jeder weitere Block fragt); „Stoppen" steht wie immer in der Leiste
darunter. In der Konsole die Tasten `w`, `s`, `m`, `q`, und **CTRL+ALT+G** heisst dort „weiter". In einer
Loop-Phase hält der Haltepunkt in jedem Zyklus — ausschalten, wenn er seinen Dienst
getan hat.

### Timeout-Verhalten bei Farb-Triggern

Wenn ein Farb-Trigger die eingestellte Zeit (`pixel_wait_timeout`, Standard: 300s) überschreitet:

1. **Hat der Schritt ein `else`?** → Das `else` wird ausgeführt (z.B. `else skip`, `else skip_cycle`)
2. **Kein `else` definiert?** → Die globale Fallback-Einstellung `pixel_timeout_action` aus der Config greift

**`pixel_wait_timeout: 0`** deaktiviert den Timeout komplett → wartet unendlich auf die Farbe (nur manueller Skip/Stop beendet)

### Notbremse (Consecutive Timeout)

Wenn ein Farb-Trigger **mehrfach hintereinander** in den Timeout läuft (z.B. weil das Spiel abgestürzt ist), greift die **Notbremse**. Das verhindert, dass der Autoclicker 200x sinnlos den Zyklus neu startet.

**Konfiguration:**
```json
{
  "pixel_max_consecutive_timeouts": 5,
  "pixel_consecutive_action": "stop"
}
```

| Option | Beschreibung |
|--------|--------------|
| `pixel_max_consecutive_timeouts` | Nach X Timeouts in Folge → Notbremse (`0` = deaktiviert) |
| `pixel_consecutive_action` | Was passiert bei Auslösung (siehe unten) |

**Eskalationsstufen:**

| Wert | Verhalten |
|------|-----------|
| `stop` (Standard) | Sequenz wird gestoppt, das Programm läuft weiter |
| `quit` | Programm wird sauber beendet (END-Phase übersprungen) |
| `exit` | Python-Prozess wird sofort beendet (`os._exit`), muss manuell neu gestartet werden |

**Verhalten:**
- Bei jedem Timeout wird der Zähler hochgezählt: `[TIMEOUT] Farbe nicht erkannt nach 300s! (3/5 in Folge)`
- Bei **erfolgreicher** Farberkennung wird der Zähler auf 0 zurückgesetzt
- Die Notbremse greift **vor** der normalen Timeout-Aktion (`pixel_timeout_action`)
- In den Statistiken wird angezeigt ob die Notbremse ausgelöst wurde

### Restart vs. Skip Cycle

| Aktion | Beschreibung |
|--------|-------------|
| `skip` | Überspringt nur **diesen einen Schritt**, nächster Schritt im selben Zyklus läuft weiter |
| `skip_cycle` | Überspringt den **gesamten Zyklus**, nächster Zyklus startet (INIT wird nicht wiederholt) |
| `restart` | **Kompletter Neustart**: INIT-Phase wird erneut ausgeführt, dann Loops von vorne |

### Statistiken

Nach Sequenz-Ende werden Statistiken angezeigt (Einträge erscheinen nur wenn > 0):
```
STATISTIKEN:
  Laufzeit:       1h 23m 45s
  Zyklen:         5
  Klicks:         1234
  Items:          56
  Tasten:         12
  Timeouts:       3
  Notbremse:      Ja (5x in Folge)
  Übersprungen:   2
  Neustarts:      1
```
(Einträge erscheinen nur wenn > 0, Notbremse nur wenn ausgelöst)

### Zeitplan (`CTRL+ALT+Z`)

Startet eine Sequenz zu einem bestimmten Zeitpunkt. Unterstützte Formate:

| Format | Beschreibung |
|--------|-------------|
| `14:30` | Startet um 14:30 Uhr (heute, oder morgen wenn Zeit vorbei) |
| `+30m` | Startet in 30 Minuten (relativ) |
| `+2h` | Startet in 2 Stunden |
| `30m` | Wartet 30 Minuten |
| `2h` | Wartet 2 Stunden |

Der Countdown kann mit `CTRL+ALT+S` abgebrochen werden.

### Folgesequenz („Danach starten“)

Im Sequenz-Studio steht links unter SEQUENZ **Danach starten** und **Pause davor (s)**
(Standard 30 s). Ist die Sequenz fertig, lädt der Hauptprozess die gewählte und startet
sie nach der Pause, genau wie `CTRL+ALT+S`. Beide bleiben eigenständige Sequenzen; die
Folgesequenz kann selbst wieder eine nennen (A → B → A wechselt endlos ab).

| Ende des Laufs | Folgesequenz startet? |
|---|---|
| alle Zyklen durchgelaufen | ja |
| `CTRL+ALT+F` (sanft beenden) | ja — bei endlosen Zyklen der Weg zur nächsten |
| `CTRL+ALT+S` / Stopp, Notbremse, Zeitlimit (`session_max_hours`), Programmende, Fehler | nein |

Während der Pause steht im Live-Run der Countdown; `CTRL+ALT+S` bzw. „Zeitplan abbrechen“
bricht ab. Eine Folgesequenz, die es nicht mehr gibt (umbenannt, gelöscht), meldet die
Konsole am Ende des Laufs und die Selbstdiagnose (Werkzeuge → prüfen) vorher.

## Item-Scan System

Das Item-Scan System erkennt Items anhand ihrer Marker-Farben oder Templates:

1. **Scan anlegen** (`CTRL+ALT+N` → Menü 1): er besitzt seine Slots und Items
2. **Slots erstellen** (Menü 2): Bereiche wo Items erscheinen können
3. **Items lernen** (Menü 3): Mit `learn <Nr>` Marker-Farben + Template scannen
4. **Kategorien zuweisen**: Items gruppieren (z.B. "Hosen", "Jacken")
5. **In Sequenz nutzen**: `scan <Name>`, `scan <Name> best` oder `scan <Name> every`

### Scan-Modi

| Modus | Beschreibung |
|-------|-------------|
| `scan items` | Bestes Item pro Kategorie (Standard) |
| `scan items best` | Nur 1 Item total (das absolute Beste) |
| `scan items every` | Alle Treffer ohne Filter (für Duplikate) |

**Wann welchen Modus?**
- **all** (Standard): Für Spiele wo jedes Item nur 1x im Inventar erscheint
- **best**: Wenn nur das allerbeste Item geklickt werden soll
- **every**: Für Spiele wo dasselbe Item in mehreren Slots liegen kann

### Beispiel mit Kategorien

Gefundene Items:
- Pinkes Juwel (Kategorie: Juwelen, P1)
- Blaues Juwel (Kategorie: Juwelen, P2)
- Rote Jacke (Kategorie: Jacken, P1)

Ergebnis von `scan items`:
- ✓ Pinkes Juwel wird geklickt (bestes Juwel)
- ✗ Blaues Juwel wird NICHT geklickt (P2 < P1)
- ✓ Rote Jacke wird geklickt (bestes/einziges bei Jacken)

## Bedingte Logik (ELSE)

Für Schritte mit Bedingungen (Scan, Pixel-Trigger) können Fallback-Aktionen definiert werden.

### ELSE-Syntax

| Befehl | Beschreibung |
|--------|--------------|
| `else skip` | **Nur diesen Schritt** überspringen → nächster Schritt läuft normal weiter |
| `else skip_cycle` | **Ganzen Zyklus** abbrechen → nächster Zyklus startet von vorne (ohne INIT) |
| `else restart` | **Komplett neu starten** → inkl. INIT-Phase |
| `else <Nr>` | Anderen Punkt klicken |
| `else <Nr> <Sek>` | Warten, dann anderen Punkt klicken |
| `else key <Taste>` | Taste drücken |

### Unterschied: skip vs. skip_cycle vs. restart

Beispiel-Sequenz mit 3 Schritten in einem Loop:
```
Schritt 1: 1 color else ???    ← Farbe wird NICHT erkannt
Schritt 2: 2 5                 ← Punkt 2 klicken nach 5s
Schritt 3: 3 0                 ← Punkt 3 klicken
```

| ELSE-Aktion | Was passiert |
|-------------|-------------|
| `else skip` | Schritt 1 wird übersprungen → **Schritt 2 und 3 laufen trotzdem** |
| `else skip_cycle` | Schritt 1, 2 und 3 werden alle abgebrochen → **nächster Zyklus startet** |
| `else restart` | Alles wird abgebrochen → **INIT wird erneut ausgeführt**, dann Loops von vorne |

### Beispiele

```
scan items else skip           # Wenn kein Item: Schritt überspringen, weiter mit nächstem
scan items else skip_cycle     # Wenn kein Item: ganzen Zyklus abbrechen, nächster startet
scan items else restart        # Wenn kein Item: Sequenz komplett neu starten (inkl. INIT)
scan items else 2              # Wenn kein Item: Punkt 2 klicken
scan items else 2 5            # Wenn kein Item: 5s warten, dann Punkt 2 klicken
1 color else skip              # Wenn Timeout: nur diesen Schritt überspringen
1 color else skip_cycle        # Wenn Timeout: ganzen Zyklus abbrechen
1 color else restart           # Wenn Timeout: von vorne beginnen (inkl. INIT)
1 color else key enter         # Wenn Timeout: Enter drücken
wait 1 colorgone else skip     # Wenn Punkt-Farbe nicht verschwindet: überspringen
```

### Wann wird ELSE ausgelöst?

- **Item-Scan**: Wenn kein Item gefunden wird
- **Pixel-Trigger**: Wenn Timeout erreicht wird (Standard: 300s, `0` = deaktiviert)
- **Wait Gone**: Wenn Farbe nicht verschwindet

### Was passiert OHNE `else`?

Wenn ein Pixel-Schritt **kein** `else` definiert hat und der Timeout abläuft, greift die **globale Fallback-Einstellung** `pixel_timeout_action` aus der `config.json`:

| Wert | Verhalten |
|------|-----------|
| `skip_cycle` (Standard) | Ganzen Zyklus abbrechen, nächster startet |
| `restart` | Komplett neu starten inkl. INIT |
| `stop` | Sequenz komplett stoppen |

**Wichtig:** Diese Einstellung ist nur ein Sicherheitsnetz. Wenn du bei deinen Pixel-Schritten immer ein `else` definierst (z.B. `else skip` oder `else skip_cycle`), wird `pixel_timeout_action` **nie** verwendet.

## IDE-Kompatibilität (PyCharm, VS Code, etc.)

Das Programm erkennt automatisch die Konsolen-Umgebung und passt sich an:

| Umgebung | Menü-Navigation | Hotkeys | Eingabe |
|----------|----------------|---------|---------|
| **cmd / PowerShell** | Pfeiltasten via `msvcrt.getch()` | Funktionieren | `input()` |
| **PyCharm Run-Konsole** | Pfeiltasten via `GetAsyncKeyState` | Funktionieren | `input()` |
| **Andere IDEs** | Nummern-Eingabe (Fallback) | Funktionieren | `input()` |

Unter Windows laufen globale Hotkeys über `RegisterHotKey`; Linux/X11 verwendet
`pynput`. Eine Tastenkombination kann trotzdem bereits vom Betriebssystem oder
Desktop belegt sein. Die Pfeiltasten-Navigation nutzt unter Windows in PyCharm
`GetAsyncKeyState`, unter Linux denselben X11-Eingabeadapter wie die Hotkeys.

## Konfiguration (`config.json`)

Die Datei wird beim ersten Start automatisch erstellt; fehlt ihr später ein Feld,
ergänzt der Start es mit seinem Standardwert. Jedes Feld lässt sich im Studio im
Reiter „Einstellungen“ ändern — mit Erklärung zu jedem Feld —, oder von Hand in
der Datei. Wahrheit über Namen und Standardwerte ist `AppConfig` in
`autoclicker/config.py`; die Tabellen unten beschreiben, was die Felder tun.

`studio_open_on_start` wählt die Startoberfläche. Ist die Option an, startet das
Sequenz-Studio ohne zusätzlichen TUI-Banner, Anleitung und Bereitschaftsblock; die
Konsole bleibt nur technisches Log und Rückfallweg für noch vorhandene
Konsolenwerkzeuge. Ist die Option aus, startet das Programm mit der TUI. Das Studio
bleibt dort über den Hotkey erreichbar. Beide Oberflächen verwenden denselben
Hauptprozess, dieselben Funktionen und dieselben Dateien.

`console_hide_with_studio` (Standard: an) blendet die Konsole aus, sobald das
Studio offen ist — beim Start über die Desktop-Verknüpfung sieht man dann nur das
Studio. Die Konsole kommt von selbst zurück, wenn ein Konsolenwerkzeug eine Eingabe
braucht, das Programm mit einem Fehler endet oder das Studio abstürzt. Das geht nur
im klassischen Konsolenfenster (`conhost`); die Verknüpfung aus `start.bat` startet
deshalb darüber. Im Windows Terminal (Standard unter Windows 11, etwa beim
Doppelklick auf `start.bat`) bleibt die Konsole sichtbar.

### Klick-Einstellungen

| Option | Beschreibung |
|--------|--------------|
| `click_per_point` | Anzahl Klicks pro Punkt (Standard: 1) |
| `click_max_total` | Maximale Klicks pro Lauf einschließlich Scan-, Bestätigungs- und ELSE-Klicks (`null` = unbegrenzt, `0` = kein Klick) |
| `click_move_delay` | Pause zwischen Mausbewegung und Klick in Sekunden (Standard: 0.01) |
| `click_post_delay` | Pause NACH dem Klick bevor Maus weiterbewegt wird (Standard: 0.05) |

### Sicherheit

| Option | Beschreibung |
|--------|--------------|
| `failsafe_enabled` | Fail-Safe: Maus in Ecke stoppt alles |
| `failsafe_x` | Fail-Safe X-Bereich: Maus x <= Wert löst aus (Standard: 5) |
| `failsafe_y` | Fail-Safe Y-Bereich: Maus y <= Wert löst aus (Standard: 5) |
| `session_max_hours` | Nach N Stunden sanft beenden — Zyklus fertig, dann END-Phase (`0` = unbegrenzt) |

### Farb-/Pixel-Erkennung

| Option | Beschreibung |
|--------|--------------|
| `punkt_radius` | Bis zu diesem Abstand (px) gilt eine Stelle als derselbe Punkt und wird wiederverwendet, statt einen zweiten anzulegen (0 = nur exakt) |
| `punkt_farbtoleranz` | ...aber nur, wenn auch die Farbe passt — sonst entsteht immer ein eigener Punkt |
| `pixel_wait_tolerance` | Toleranz für Pixel-Trigger (niedriger = genauer) |
| `pixel_wait_timeout` | Timeout in Sekunden für Farb-Trigger (Standard: 300, `0` = unendlich) |
| `pixel_timeout_action` | **Nur Fallback** wenn kein `else` definiert: `skip_cycle` (Standard), `restart`, `stop` |
| `pixel_check_interval` | Wie oft auf Farbe prüfen (Sekunden) |
| `pixel_max_consecutive_timeouts` | Nach X aufeinanderfolgenden Timeouts → Notbremse (`0` = deaktiviert, Standard: 5) |
| `pixel_consecutive_action` | Notbremse-Aktion: `stop` (Sequenz stoppen), `quit` (Menü beenden), `exit` (Prozess killen) |
| `pixel_show_delay` | Wie lange Pixel-Position angezeigt wird in Sekunden (Standard: 0.3) |

### Item-Scan Einstellungen

| Option | Beschreibung |
|--------|--------------|
| `scan_click_immediate` | `true` = sofort pro Slot klicken, `false` = erst alle scannen, dann klicken (Standard). Im Modus `best` werden immer zuerst alle Slots verglichen. |
| `scan_park_mouse` | `true` = Maus zur Bildschirmmitte parken, `[x, y]` = Maus zu bestimmter Position parken, `false` = Maus nicht bewegen (Standard) |
| `scan_mouse_after` | Wohin die Maus nach einem Scan-Block geht, damit der Infotext des zuletzt geklickten Items nicht den nächsten Block verdeckt: `"back"` = zurück an die Stelle vor dem Scan (Standard), `"park"` = auf `scan_park_mouse` (ohne gesetzte Stelle: zurück), ob sie überhaupt geht, schaltet jeder Scan-Block selbst („Maus danach absetzen“, Standard an). Nach Stopp und in der Pause bleibt sie stehen |
| `scan_slot_delay` | Pause zwischen Slot-Scans in Sekunden (Standard: 0.1) |
| `scan_item_click_delay` | Pause nach Item-Klick in Sekunden (Standard: 1.0) |
| `scan_marker_count` | Anzahl Marker-Farben pro Item (Standard: 5) |
| `scan_require_all_markers` | Alle Marker müssen gefunden werden (true/false) |
| `scan_min_markers_required` | Mindestanzahl Marker wenn `scan_require_all_markers: false` |
| `scan_marker_min_pixels` | Min. passende Pixel pro Marker-Farbe (Standard 1; höher = robuster gegen einzelne Rausch-Pixel, z.B. für ein rotes „!"-Icon) |
| `scan_slot_hsv_tolerance` | HSV-Toleranz für automatische Slot-Erkennung |
| `scan_slot_inset` | Pixel-Einzug vom Slot-Rand für genauere Klick-Position |
| `scan_slot_color_distance` | Farbdistanz für Hintergrund-Ausschluss bei Item-Lernen (Standard: 45) |
| `scan_min_confidence` | Standard-Konfidenz für Template-Matching (Standard: 0.8 = 80%) |
| `scan_confirm_delay` | Standard-Wartezeit vor Bestätigungs-Klick in Sekunden (Standard: 0.5) |

### LLM Vision (Boss-Erkennung)

| Option | Beschreibung |
|--------|--------------|
| `llm_enabled` | LLM-basierte Boss-Erkennung global aktivieren (zusätzlich pro Boss-Scan `use_llm: true`) |
| `llm_provider` | `"ollama"` oder `"lmstudio"` |
| `llm_endpoint` | API-URL (`null` = Standard: `http://localhost:11434/api/chat` für Ollama, `http://localhost:1234/v1/chat/completions` für LM Studio) |
| `llm_model` | Modell-Name (Standard `"google/gemma-4-12b-qat"`; Provider-Fallback bei `null`: `"gemma3n:e4b"` für Ollama, `"google/gemma-4-12b-qat"` für LM Studio) |
| `llm_timeout` | Timeout für LLM-Anfragen in Sekunden (Standard: 60) |
| `llm_boss_prompt` | Custom-Prompt für Boss-Erkennung (`null` = Standard-Prompt mit bekannten Boss-Namen) |
| `llm_reasoning` | Reasoning-Modus aktivieren — Ollama: `think: true`, LM Studio: `reasoning_effort: high` (Standard: false) |
| `llm_two_stage` | Item-Art vor der Variante bestimmen (Standard `true`) |
| `llm_references` | Benannte Vorlagen als unabhängige Referenzen verwenden (Standard `true`) |
| `llm_warmup` | Modell beim Programmstart im Hintergrund vorwärmen (Standard `false`) |
| `llm_max_tokens` | Token-Limit für Antworten (`0` = automatisch: 128 bei Ollama, 50 bei LM Studio, 2048 mit Reasoning) |
| `llm_debug` | Jede LLM-Anfrage in die Konsole mitschreiben: Modell, Endpunkt, Bildmass, beide Prompts, die **rohe JSON-Antwort** (samt `reasoning_content`, das der Code sonst verwirft) und den daraus gelesenen Text. Der Weg, um eine leere Antwort einzuordnen — ein Modell ohne Bild-Fähigkeit, ein falscher Modellname und ein Reasoning-Modell ohne Token-Reserve sehen von aussen gleich aus. (Standard: false) |
| `llm_watcher_interval` | Prüf-Intervall des Boss-Watchers in Sekunden (Standard: 5.0) |
| `llm_watcher_max_scans` | Max. Scans bis Boss-Watcher abbricht (`0` = unbegrenzt) |
| `llm_watcher_timeout` | Timeout in Sekunden bis Boss-Watcher abbricht (`0` = unbegrenzt) |

### OCR Texterkennung (Boss-Erkennung)

| Option | Beschreibung |
|--------|--------------|
| `ocr_enabled` | OCR-basierte Texterkennung global aktivieren (zusätzlich pro Boss-Scan `use_ocr: true`) |
| `ocr_backend` | `null` (Auto-Detect), `"easyocr"` oder `"tesseract"` |
| `ocr_languages` | Sprach-Codes kommasepariert (Standard: `"en"`, z.B. `"en,de"` für Englisch+Deutsch) |
| `ocr_min_confidence` | Mindest-Konfidenz für OCR-Ergebnisse (0.0-1.0, Standard: 0.3) |
| `ocr_retry_count` | Wiederholungen bei „kein Text erkannt“ — mit frischem Screenshot, denn im Spiel kann sich inzwischen etwas geändert haben (Standard: 3; `0` = nicht wiederholen) |

### Window-Fokus-Check

| Option | Beschreibung |
|--------|--------------|
| `window_focus_check` | Vor jedem Klick/Tastendruck prüfen ob Ziel-Fenster aktiv ist (Standard: false) |
| `window_focus_title` | Substring im Fenstertitel (case-insensitive, Standard: `"Idle Clans"`) |
| `window_focus_action` | `"pause"` = warten bis Fenster aktiv, `"stop"` = Sequenz abbrechen |

### Humanization (Anti-Bot-Detection)

| Option | Beschreibung |
|--------|--------------|
| `humanize_enabled` | Master-Switch für alle Humanize-Features (Standard: false) |
| `humanize_click_jitter` | Max. Pixel-Abweichung pro Klick (Standard: 0, sinnvoll: 2-5) |
| `humanize_micro_delay_min` | Zusatz-Delay vor jedem Klick/Taste: Min in Sekunden (Standard: 0) |
| `humanize_micro_delay_max` | Zusatz-Delay vor jedem Klick/Taste: Max in Sekunden (Standard: 0) |
| `humanize_break_interval_min` | Alle N Minuten eine Pause einlegen (`0` = keine Pausen) |
| `humanize_break_duration_min` | Pause-Dauer Min in Minuten |
| `humanize_break_duration_max` | Pause-Dauer Max in Minuten (Varianz) |

### Nachprüfung („hat die Aktion gewirkt?")

| Option | Beschreibung |
|--------|--------------|
| `verify_retries` | Wie oft die Aktion wiederholt wird, wenn die Nachprüfung nicht greift (Standard: 1) |
| `verify_timeout` | Wie lange pro Versuch auf die erwartete Farbe gewartet wird (Sekunden) |
| `verify_interval` | Prüf-Intervall innerhalb eines Versuchs (Sekunden) |

### Session-Log

| Option | Beschreibung |
|--------|--------------|
| `session_log_enabled` | CSV-Log aller Aktionen pro Sequenz schreiben (Standard: false) |
| `session_log_dir` | Verzeichnis für CSV-Dateien (Standard: `"logs"`) |

### Teilen

| Option | Beschreibung |
|--------|--------------|
| `share_folder` | Teilen-Ordner für Bündel, etwa in OneDrive — der Teilen-Reiter schreibt dorthin und zeigt, was andere PCs dort abgelegt haben. Gilt nur für diesen PC, reist nicht mit einem Bündel mit (leer = nur `exports/`) |

### Timing

| Option | Beschreibung |
|--------|--------------|
| `timing_pause_interval` | Prüf-Intervall während Pause in Sekunden (Standard: 0.5) |

### Aufnahme, Boss-Bibliothek, Marktwerte

| Option | Beschreibung |
|--------|--------------|
| `boss_learn_global` | Neu entdeckte Bosse in die Boss-Bibliothek schreiben statt in den einzelnen Scan (im Boss-Scan-Menü umschaltbar) |
| `scan_market_value_file` | Pfad zu `marktwert.json` aus `market_analysis` — sortiert Item-Klicks nach Gold statt nach getippter `priority`. Standard ist `market_analysis/output/marktwert.json`, also die Datei, die die Analyse schreibt: ist sie gelaufen, gilt die Tabelle ohne weiteres Eintragen (leer = aus) |
| `scan_catalog_file` | Optionaler eigener Katalogpfad. Leer verwendet automatisch `market_analysis/output/catalog.json`, sobald die Marktanalyse ihn erstellt hat. `use_catalog` aktiviert die Verwendung pro Scan. Der Einzelabruf ist im Studio oder mit `python tools/catalog.py` verfügbar. |

### Debug-Einstellungen

| Option | Beschreibung |
|--------|--------------|
| `debug_log` | **Beobachten.** Alle Schritt-Ausgaben persistent (Status-Zeile wird nicht überschrieben) + Erkennungs-Details bei Item/Boss/Icon-Scans. Läuft ohne Eingriff durch |
| `debug_detail` | **Stufe 2.** Zusätzlich springt der Zeiger vor jedem Schritt auf den Zielpunkt (ohne Klick) und es wird ausgeschrieben, *was* dort passieren soll — mit Farbquadrat bei Farb-Bedingungen. Läuft weiter durch |
| `debug_show_pixel_position` | Maus kurz zum Prüf-Pixel bewegen beim Start |
| `debug_save_templates` | Speichert Scan+Template in `screenshots/debug/` für Debugging |

## Dateistruktur

```
Autoclicker/
├── main.py                 # Einstiegspunkt
├── start.bat               # Doppelklick-Start unter Windows (richtet Python, .venv und Pakete ein)
├── requirements.txt        # Pakete für den normalen Betrieb
├── autoclicker/            # Hauptmodul
│   ├── __init__.py
│   ├── config.py           # Konfiguration (AppConfig, Defaults, Prüfregeln)
│   ├── models.py           # Datenmodelle (ClickPoint, Sequence, BossScanConfig, etc.)
│   ├── winapi.py           # Stabile Fassade zur aktuellen Plattform
│   ├── platforms/          # Windows- und Linux/X11-Backends (+ common.py: Hotkey-IDs)
│   ├── imaging.py          # Bildverarbeitung (Screenshots, OpenCV)
│   ├── catalog.py          # Item-Katalog aus Marktanalyse und Einzelabruf lesen
│   ├── catalog_names.py    # Deutsche Namen und eindeutige Aliasnamen
│   ├── item_references.py  # Bildvergleich für Item-Namen
│   ├── llm_stats.py        # Zähler je Modell und Anbieter
│   ├── llm_vision.py       # LLM Vision (Ollama / LM Studio Boss-Erkennung)
│   ├── ocr.py              # OCR Texterkennung (EasyOCR / Tesseract Boss-Erkennung)
│   ├── session_log.py      # CSV-Session-Logger
│   ├── import_export.py    # ZIP-Bundle Export/Import + Koordinaten-Remapping
│   ├── handlers.py         # Hotkey-Handler
│   ├── mailbox.py          # Briefkasten Studio -> Hauptprozess
│   ├── remote/             # Fernstart über Discord
│   │   ├── settings.py     # Freigaben in remote.json (nur dieser PC)
│   │   ├── discord.py      # HTTPS zu Discord, nur Standardbibliothek
│   │   └── bot.py          # liest den Kanal, antwortet, legt Aufträge ab
│   ├── config_meta.py      # Beschriftung/Erklärung je Config-Feld (Studio)
│   ├── diagnostics.py      # Selbstdiagnose (fehlende Templates, tote Verweise)
│   ├── symbol.py           # Programm-Symbol als Geometrie
│   ├── sequence_studio.py  # Einstiegspunkt des Studio-Subprozesses
│   ├── utils/              # Hilfsfunktionen
│   │   ├── console.py      # ANSI-Farben, Status-Tags
│   │   ├── io.py           # safe_input, interactive_select, read_command
│   │   └── parsing.py      # parse_time_input, format_duration, sanitize_filename
│   ├── persistence/        # Speichern/Laden (JSON)
│   │   ├── paths.py        # Pfad-Konstanten + init_directories
│   │   ├── serialization.py  # Dataclass ↔ JSON-Dict Konverter
│   │   ├── _scan_store.py  # geteiltes Skelett der Item-/Boss-/Icon-Scan-Dateien
│   │   ├── sequences.py    # Sequenz- + Punkte-Persistenz
│   │   ├── item_scans.py   # ItemScanConfig-Persistenz
│   │   ├── boss_scans.py   # BossScanConfig-Persistenz
│   │   ├── icon_scans.py   # IconScanConfig-Persistenz
│   │   ├── scan_views.py   # Slot-/Item-Arbeitsansichten der Konsole, Kategorien
│   │   ├── presets.py      # Slot- und Item-Presets
│   │   ├── schema.py       # Schema-Version: Stempel, Erkennung einer neueren Fassung
│   │   └── sweep.py        # Bestandsprüfung und Sicherungen
│   ├── runtime/            # Sequenz-Ausführung (Worker-Thread)
│   │   ├── actions.py      # safe_click/safe_key, Humanize, Fokus-Check, Else-Aktion, Pause
│   │   ├── item_scan.py    # Item-Scan-Runtime + _check_profile_match
│   │   ├── boss_detection.py  # Boss-Scan, OCR/LLM-Erkennung, Async-Pfad
│   │   ├── steps.py        # Step-Dispatcher (_execute_*_step)
│   │   ├── worker.py       # sequence_worker + print_status
│   │   ├── debug.py        # Schritt- und Erkennungsdiagnose
│   │   └── status.py       # Laufstatus für externe Prozesse
│   └── editors/            # Interaktive Editoren
│       ├── __init__.py
│       ├── sequence_editor/  # Sequenz erstellen/bearbeiten
│       ├── item_editor/      # Items definieren (inkl. autoscan-Befehl)
│       ├── sequence_studio/  # pywebview-Studio
│       │   ├── bridge.py     # StudioBridge (fügt die Mixins zusammen)
│       │   ├── bridge_contract.py, bridge_view.py
│       │   ├── bridge_services.py, bridge_editing.py
│       │   ├── scans.py      # ScanPart (fügt die Scan-Mixins zusammen)
│       │   ├── scan_contract.py, scan_state.py
│       │   ├── scan_interaction.py, scan_learning.py
│       │   ├── scan_library.py, scan_capture.py, scan_model.py
│       │   ├── scan_detect.py  # Boss- und Icon-Scans im Studio
│       │   ├── bridge_share.py, bridge_tools.py, bridge_report.py, model.py
│       │   ├── bridge_remote.py  # Reiter „Fernstart“
│       │   └── web/          # HTML, CSS, JavaScript und Logo
│       ├── scan_services.py  # gemeinsame Slot-Erkennung und Bildgeometrie
│       ├── _detection_capture.py, _item_fields.py, _click_window.py  # geteilte Abfragen der Editoren
│       ├── item_scan_editor.py
│       ├── slot_editor.py
│       ├── boss_scan_editor.py        # Boss-Scan-Konfiguration + LLM-Aktivierung
│       ├── icon_scan_editor.py
│       ├── sequence_recorder.py       # die Aufnahme (läuft aus dem Maus-Hook)
│       ├── reclick.py                 # die Klick-Runde (läuft aus dem Maus-Hook)
│       ├── _round_result.py           # ihre Liste vor dem Speichern
│       ├── _round_scans.py, _scan_check.py  # warum ein Scan in ihr nichts findet
│       └── import_export_editor.py    # Wizard für Export/Import + Remapping
├── config.json             # Konfiguration (auto-generiert)
├── catalog.json            # Item-/Gegner-Katalog (erzeugt von tools/catalog.py, nicht eingecheckt)
├── remote.json             # Fernstart: Freigaben + Bot-Token (nur dieser PC, nicht im Git)
├── CLAUDE.md               # Architektur-Notizen für Claude Code (dazu je eine in tests/ und den Ordnern von autoclicker/)
├── AGENTS.md               # Verweis auf CLAUDE.md (für Codex)
├── IDEAS.md                # Feature-Backlog mit Tradeoffs
├── README.md               # Diese Datei
├── .flake8                 # Lint-Regeln (python -m flake8 ohne Argumente)
├── .github/workflows/      # CI: Tests, Rauchtests, Lint
├── market_analysis/        # eigenständiges Teilprojekt: Marktpreise und Gold/h (eigene README)
├── sequences/              # Jede Sequenz ist eine vollständige Besitzeinheit
│   └── <name>/
│       ├── sequence.json   # Ablauf und sequenzlokale Punkte
│       ├── item_scans/     # Item-Scans mit vollständig eingebetteten Slots/Items
│       ├── boss_scans/     # Boss-Scans + bibliothek.json (gilt in jedem Boss-Scan)
│       ├── icon_scans/     # Icon-Scans
│       ├── templates/      # Lokale Template-Bilder aller Scans
│       └── bilder/         # Je Item-Scan ein eingefrorener Bildschirm
├── presets/                # Wiederverwendbare Slot-/Item-Presets
├── exports/                # Importier-/Exportier-Bundles (ZIP)
│   └── *.zip
├── backups/                # Sicherungen des Start-Durchgangs (Struktur gespiegelt, *.bak)
├── logs/                   # Session-Logs als CSV (wenn session_log_enabled=true)
│   └── YYYY-MM-DD_HHMMSS_<seq>.csv
├── screenshots/            # Sequenz-Screenshots (nach Tag gruppiert)
│   └── YYYY-MM-DD/            # Pro Tag ein Unterordner
├── tests/                  # ALLE Tests — drei Schichten und ihre Läufer
│   ├── all_tests.py       # EIN Aufruf für alles — das vor einem Commit
│   ├── test_logic.py       # Vertragssuite (ohne GUI, Windows, Netz)
│   ├── contract/           # weitere Sektionen der Vertragssuite
│   ├── root/               # Wurzelmodule (unittest): Import/Export, Plattform, Studio
│   ├── smoke/              # die echte Seite im Browser vor der echten Brücke
│   ├── root_tests.py       # Discovery der Wurzelmodule ohne doppelten Vertragslauf
│   └── mutation_check.py   # Gegenproben: entfernte Sicherung muss auffallen
└── tools/                  # Hilfswerkzeuge — hier steht kein Test mehr
    ├── catalog.py          # Item-/Gegner-Katalog aus der Spiel-API holen
    ├── migrate.py          # JSON-Dateien aufs aktuelle Format heben (macht die App beim Start selbst)
    ├── log_report.py       # Session-Logs auswerten (welcher Schritt hängt?)
    ├── symbol.py           # Programm-Symbol als PNG + ICO schreiben
    ├── llm_bench.py        # LLM-Benennung gegen den eigenen Bestand messen
    ├── slot_tester.py      # Slot-Erkennung testen
    ├── test_llm.py         # LLM-Verbindungstest + Screenshot-Analyse (Werkzeug, kein Test)
    └── test_ocr.py         # OCR-Backend-Test + Texterkennung (Werkzeug, kein Test)
```

## Technische Details

### Architektur

Die Modulübersicht steht oben unter [Dateistruktur](#dateistruktur). Der Weg eines
Befehls durch das Programm:
```
[Hotkey] → handlers.py → editors/*.py → persistence/ (Speichern)
                      ↘ runtime/actions.py → safe_click/safe_key → winapi.py → platforms/
                                     ↘ imaging.py (Screenshots)
                                     ↘ llm_vision.py (HTTP zu Ollama/LM Studio)
                                     ↘ session_log.py (CSV-Append)
```

**Wichtig**: Alle Klicks und Tastendrücke im Worker-Thread laufen über `safe_click(state, x, y, label)` / `safe_key(state, key, label)` (in `runtime/actions.py`). Diese Wrapper bündeln Window-Fokus-Check, Humanization (Jitter/Mikro-Delays/Breaks) und Session-Logging. Direkter Aufruf von `send_click` / `send_key` umgeht alle drei.

### Thread-Modell

```
┌──────────────────┐     ┌──────────────────────────────────┐
│   Main Thread    │     │       Worker Thread              │
│                  │     │                                  │
│  Event-Loop:     │     │  sequence_worker():              │
│  - Hotkey-Check  │────►│  - INIT-Phase ausführen (1x)     │
│  - Handler rufen │     │  - LOOP-Phasen wiederholen       │
│                  │◄────│  - END-Phase ausführen           │
│  Events:         │     │                                  │
│  - stop_event    │     │  Prüft Events:                   │
│  - pause_event   │     │  - stop_event → Abbruch          │
│  - skip_event    │     │  - pause_event → Warten          │
│  - quit_event    │     │  - skip_event → Wartezeit skip   │
└──────────────────┘     └──────────────────────────────────┘
                               │
                               │ (nur bei zeitgesteuerten Loops)
                               ▼
                         ┌──────────────────────────────────┐
                         │       Timer Thread (Daemon)      │
                         │                                  │
                         │  _schedule_watcher():             │
                         │  - Prüft alle 10s die Uhrzeit    │
                         │  - Setzt pending-Flag wenn Zeit  │
                         │    erreicht (thread-safe)         │
                         │  - Verhindert Doppel-Ausführung   │
                         │    pro Tag                        │
                         │  - Stoppt mit stop_event          │
                         └──────────────────────────────────┘
```

### Technologien

- Windows API via `ctypes`; Linux/X11 über `pynput`, `python-xlib` und `mss`
- Pillow für Screenshot und Farberkennung (optional)
- OpenCV für automatische Slot-Erkennung und Template Matching (optional)
- Globale Hotkeys über `RegisterHotKey` (Windows) oder `pynput` (Linux/X11)
- Eingabesimulation über `SendInput` (Windows) oder `pynput` (Linux/X11)
- BitBlt für Windows-Screenshots, MSS für Linux/X11
- Thread-basierte Ausführung mit Events für Synchronisation
- JSON-Persistenz für alle Daten
- Multi-Monitor Unterstützung (DPI-aware)
- Sichere Dateinamen (Path-Traversal-Schutz)
- IDE-Kompatibel: `GetAsyncKeyState`-Polling als Fallback für Pfeiltasten in PyCharm/IDE-Konsolen

## Tools

### Tests (`tests/all_tests.py`)

**Ein Kommando, drei Schichten** — das vor einem Commit:

```bash
python tests/all_tests.py                      # alles
python tests/all_tests.py --only contract       # nur die Vertragssuite (schnell)
python tests/all_tests.py --only smoke --smoke-test tools   # eine Ansicht
python tests/all_tests.py --mutations         # zusätzlich gezielte Gegenproben
python tests/all_tests.py --jobs 4             # höchstens vier Testprozesse gleichzeitig
python tests/all_tests.py --jobs 1             # zum Nachstellen eines Fehlers seriell
python tests/all_tests.py --mutations --smoke-required --timings  # alle Zeiten, Browser verpflichtend
python -m tests.stability                     # zusätzlich 500 Runden mit echten Worker-Threads
python -m flake8                                # Regeln und Ausnahmen in .flake8
```

| Schicht | was sie prüft | braucht |
|---|---|---|
| Vertragssuite (`tests/test_logic.py`) | Logik ohne GUI, ohne Windows, ohne Netz | nichts |
| Wurzelmodule (`tests/root/`) | Import/Export, Plattformvertrag, Studio-UX, Runtime-Härtung | Pillow |
| Rauchtests (`tests/smoke/`) | die echte Seite im Browser vor der echten Brücke | Playwright + Chromium |

Was fehlt, wird **übersprungen und gesagt**, nicht als Fehler gemeldet. Für die
volle Abdeckung lohnen sich die optionalen Pakete — ohne OpenCV/Pillow
überspringt die Suite über hundert Tests rund um Bilderkennung:

```bash
pip install opencv-python-headless pillow numpy
pip install playwright && python -m playwright install chromium
```

Der gemeinsame Runner verteilt die Tests standardmäßig auf die verfügbaren
CPU-Kerne. `--jobs` begrenzt die gleichzeitigen Testprozesse über alle Schichten
einschließlich der Gegenproben. Bis zu drei Browser laufen gleichzeitig.
Die Zeiten der Schichten können sich überschneiden. Für Vergleiche zählt die
ausgegebene Gesamtzeit.

Die Fortschrittsanzeige zählt abgeschlossene und aktive Gruppen und nennt
Fehler während des Laufs. Am Ende stehen die fünf längsten Laufzeiten.
`--timings` zeigt alle Module und Gegenproben. Browserzeiten enthalten den
Browserstart, Gegenproben jeweils den Kontrolllauf und die Prüfung des Fehlers.

Der separate Stabilitätstest prüft pro Runde zwei Läufe mit gemeinsamem Zustand,
darunter Neustart, Pause, Fortsetzen, Überspringen, sanftes Ende, Stopp und
eine verspätete LLM-Antwort. Er prüft nach jeder Runde auf verbliebene Threads.
Bildschirm, Eingaben und LLM sind simuliert. `--rounds` wählt die Rundenzahl,
`--timeout` die Gesamtfrist in Sekunden (Standard 300).

Auf Windows kann ein installierter Edge die Browserprüfungen übernehmen, wenn
Playwright keinen eigenen Chromium findet. Mit `--smoke-required` führt ein
fehlender Browser zum Fehlschlag.
Im Gesamtlauf läuft die Vertragssuite genau einmal; `--only root` und normale
Unittest-Discovery behalten den Vertragswrapper. Die PASS-Zahl der Vertragssuite
zählt einzelne Zusicherungen, nicht unabhängige Testszenarien.

Die CI führt auch `--mutations` aus: gezielt entfernte Sicherungen müssen
durch Assertions auffallen, jeweils nach einem grünen unveränderten Kontrolllauf.
Die Änderungen existieren nur im Speicher separater Prozesse. Ein Importfehler,
Skip oder Timeout zählt nicht als Erkennung. Einzelne Gegenproben lassen sich mit
`python tests/mutation_check.py --case pause-after-focus` wiederholen. Das ist
eine begrenzte Auswahl kritischer Regressionen, keine vollständige Mutationsabdeckung.

Die Rauchtests sind die Schicht, die die Vertragssuite nicht sehen **kann**: sie
ruft die Brücken-Methoden direkt auf, also genau so, wie die Seite es *nicht*
tut. Ein Tippfehler in einem Methodennamen oder ein Zustand, der einen Neuaufbau
nicht überlebt, fällt erst im Browser auf.

### Migrations-Tool (`tools/migrate.py`)

Räumt alle JSON-Dateien auf: der Trockenlauf des Start-Durchgangs. **Normalerweise
brauchst du das nicht** — der Autoclicker macht denselben Durchgang bei jedem Start
(Einstellung `migrate_on_start`, Standard an) und meldet sich nur, wenn es etwas zu tun
gab.

```bash
python tools/migrate.py            # zeigt nur an, was passieren würde
python tools/migrate.py --write    # schreibt (Sicherungen als .bak unter backups/)
```

- Tote Felder entfernen, die es im Code nicht mehr gibt (das ist inzwischen die
  Hauptarbeit: der Durchgang liest jede Datei mit dem Loader und schreibt sie mit dem
  Serializer zurück — was der Loader nicht kennt, kommt nicht wieder)
- Erfasst alle Dateien, und zwar über die **Besitzeinheiten**: `config.json`,
  dann je Sequenzordner die `sequence.json` (mit ihren Punkten), ihre item-,
  boss- und icon-Scans und ihre Boss-Bibliothek, zuletzt beide Preset-Ordner
- Eine Datei aus einer **neueren** Fassung des Programms (höheres `schema_version`)
  lässt er, wie sie ist, und meldet sie

> **Sequenzen werden nicht umgerechnet.** Die Schritte, die alte Sequenz-Formate
> aufs heutige Schema hoben (`steps`/`loop_steps` → `loop_phases`, `delay_after`,
> Koordinaten → Punktliste in `sequence.json`), sind gelöscht — es gibt keine Dateien mehr, die sie
> bräuchten. Ein Schritt trägt auch keine eigene Koordinate mehr: der Loader liest nur
> noch `point_id` und die Punkte in `sequence.json`. Eine sehr alte Sicherung wird deshalb
> zwar gelesen, kommt aber **leer** an. In dem Fall die Sequenz im Studio neu bauen; das
> geht inzwischen schneller, als es das Zurückholen der Migrationsschritte täte.

Ein zweiter Lauf muss „0 angepasst" melden — daran erkennst du, dass alles sauber ist.

### Symbol-Tool (`tools/symbol.py`)

Schreibt das Programm-Symbol als PNG und als `.ico`.

```bash
python tools/symbol.py                      # legt symbol/ an: PNGs + autoclicker.ico
python tools/symbol.py --target C:\Bilder     # woanders hin
python tools/symbol.py --sizes 256,512   # nur diese Kantenlängen
```

**Für das Fenster brauchst du das nicht** — Titelleiste, ALT+TAB und Taskleiste
setzt das Studio selbst. Die Dateien sind für alles, was Windows aus einer Datei
nimmt: eine Verknüpfung auf dem Desktop (Rechtsklick → Eigenschaften → Anderes
Symbol → `autoclicker.ico`), ein angehefteter Eintrag, ein Ordnerbild.

Gezeichnet wird aus derselben Geometrie wie das Fenstersymbol
(`autoclicker/symbol.py`) — deshalb liegt keine fertige Bilddatei im Repo, die
beim nächsten Umzeichnen zurückbliebe. Pillow wird nicht gebraucht.

### OCR Test-Tool (`tools/test_ocr.py`)

Testet OCR-Backend-Verfügbarkeit und Texterkennung ohne den Autoclicker:

```bash
python tools/test_ocr.py                        # Backend-Status + Region wählen
python tools/test_ocr.py test                   # Nur Backend-Verfügbarkeit prüfen
python tools/test_ocr.py bild.png               # Bild-Datei analysieren
python tools/test_ocr.py --region 100,200,800,600   # Region direkt angeben
python tools/test_ocr.py --bosses "Dragon,Goblin"   # Gegen Boss-Namen matchen
python tools/test_ocr.py --backend easyocr --languages "en,de"
```

### Slot-Tester (`tools/slot_tester.py`)

Testet die automatische Slot-Erkennung mit Debug-Ausgaben:

```bash
python tools/slot_tester.py
```

## Änderungen

Die Historie steht in `git log` — dort ist sie vollständig, datiert und mit
dem Code verbunden, der sie ausgelöst hat. Hier stand sie als handgepflegte
Liste daneben: fast ein Viertel dieser Datei, das beim Lesen niemand braucht
und bei jeder Änderung mitgepflegt werden wollte.

```bash
git log --oneline            # was zuletzt passiert ist
git log -p CLAUDE.md         # warum eine Regel so lautet, wie sie lautet
```

## Lizenz

MIT License
