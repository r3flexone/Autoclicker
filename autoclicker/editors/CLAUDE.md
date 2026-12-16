# editors — Konsolen-Editoren, Aufnahme, Klick-Runde

Details zur `CLAUDE.md` im Wurzelordner — dort stehen Befehle, Architektur
und die Regeln, die überall gelten. Claude Code lädt diese Datei, sobald eine
Datei aus `autoclicker/editors/` gelesen wird. Was hier steht, gilt genauso; neue
Begründungen zu diesem Bereich gehören hierher, nicht in die Wurzel.

## Tests für die Konsolen-Editoren

**Die Konsolen-Editoren sind angefangen, nicht fertig.** Sie standen lange
vollständig ausserhalb der Suite (rund 3.400 Zeilen). Der Einstieg lief über das,
was **geteilt** ist: `editors/_detection_capture.py` gehört dem Boss- *und* dem
Icon-Editor, ein Test deckt dort also zwei Editoren ab — Tastenabfrage,
Region-Eingabe, Marker-Aufnahme, jeweils mit der Eigenschaft, um die es geht
(**Fehleingabe wiederholen statt abbrechen**). Dazu `_apply_item_rename()`, weil
am Namen zwei Dinge hängen: der Bestand und die Template-*Datei* — eine Scan-Referenz
gibt es nicht mehr, ein Item gehört genau einem Scan.

Es kommt **einer nach dem anderen**, nicht am Stück — und immer in derselben
Reihenfolge: **erst die Tastenfolgen auf dem alten Code, dann der Umbau** (Ziel:
keine Funktion über Komplexität 11, `flake8 --select=C --max-complexity=11`).
**Stand: kein Konsolen-Editor unter `editors/` hat noch eine Funktion über 11**
(ausgenommen ist nur `sequence_studio/`, das kein Konsolen-Editor ist). Erledigt
sind Slot-Editor samt Unter-Editoren, Boss- und Icon-Editor, `item_editor/`,
`item_scan_editor.py`, `import_export_editor.py`, der ganze
`sequence_editor/` und die Klick-Runde, dazu das Punkte-Menü und der Zeitplan
(`handlers.py`) und das Aufnahme-Ende (`sequence_recorder._build_recording`).
Je Stück ein Modul unter `tests/contract/` (`slot_editor`, `slot_sub_editors`,
`detection_editors`, `item_editor`, `item_scan_wizard`,
`import_export_editor`, `loop_phase_editor`, `phase_editor`,
`sequence_editor_flow`, `points_menu`, `recording_build`); die Klick-Runde
hatte ihre Prüfungen schon (`reclick`).

**Danach kam der Rest, nach derselben Reihenfolge, und seitdem wird die Grenze
erzwungen.** Laufzeit, Persistenz, Config, Import/Export, `utils`, `imaging`,
das Studio, LLM, Plattform, `main.py` und `tools/` — in ganz `autoclicker/`,
`main.py` und `tools/` steht keine Funktion mehr über 11, und `.flake8` hat
`C90` deshalb in `select` (CI-Job `lint` ebenso; ausgenommen sind nur
`market_analysis/` und `tests/`). Eine neue Funktion über 11 fällt damit nicht
mehr erst beim nächsten Aufräumen auf, sondern beim nächsten Lauf.

**Nach jedem Umbau kam die Gegenprobe**: jede tragende Bedingung der neuen
Stufen einmal entschärft, die Suite dagegen laufen lassen. Rund ein Drittel
blieb dabei zunächst grün — Sicherungen, die vorher schon keine Prüfung hatten.
Sie stehen jetzt in `core_guards`, `runtime_guards`, `studio_guards` und
`test_import_export_security.py`. Ein Test, der bei der Gegenprobe abstürzt
statt rot zu werden, zählt dabei nicht als erkannt — die Hilfen dort fangen
den Absturz deshalb ab und melden ein falsches Ergebnis. Zwei Fehler kamen so
heraus: eine Dauer „infs“ stürzte ab, und die Slot-Suche des Studios meldete
vorhandene Slots als „in den Scan aufgenommen“.

**Was beim Zerlegen keinen Aufrufer mehr hat, wird gelöscht, nicht zerlegt.**
`loader._report_point_mismatches` verglich Schritte ohne `point_id` mit dem
gleichnamigen Punkt — seit Koordinaten nur noch im Punkt stehen, kommt ein
solcher Schritt mit (0, 0) aus dem Loader, und gerufen wurde sie seit dem
Umzug auf sequenzlokale Punkte nicht mehr.

**Beim Festhalten fallen Fehler auf, die niemand gemeldet hat** — das ist der
halbe Ertrag. Gefunden und mit Test behoben: ein toter Import, an dem die
Konsolen-Kalibrierung abstürzte; ein Autoscan, der Duplikate nicht mehr
erkannte; ein Punkt-Klick, der `1 2-4 color` und `1 5 colr` still zu einem
Klick ohne Bedingung machte; `manuell` aus der Hilfe des Punkte-Menüs, das
der Code nicht kannte. Ein Verhalten, das beim Festhalten falsch aussieht,
wird deshalb nicht mitfestgeschrieben, sondern behoben — mit einem Test, der
auf dem alten Code rot ist.

**Und wo schon Prüfungen standen, wird gegengeprüft, bevor man sich auf sie
verlässt:** eine Sicherung im umgebauten Code kurz entschärfen und sehen, ob
etwas rot wird. Bei der Klick-Runde wurde nichts rot — „die Farbe zieht nur
mit, wenn der Punkt schon eine hatte“ stand im Code und hier, aber in keiner
Prüfung.

**Erledigt: die Befehlsschleife des Slot-Editors** (`run_slot_editor`,
Komplexität 44, `tests/contract/slot_editor.py` mit 26 Prüfungen vorher). Der
Snapshot für `cancel` lebt in `_SlotSession` — der Teil, der beim Zerlegen am
leichtesten verloren geht: `repair` schreibt sofort und zieht den Snapshot
nach (`refresh`), damit `cancel` keine halbe Reparatur zurückdreht. Die
Zuordnung Eingabe → Befehl ist eine Tabelle (`_SLOT_EXACT`, `_SLOT_PREFIXED`),
ganze Befehle zuerst. Der Weg dorthin ist immer
derselbe — erst in Stufen zerlegen, dann mit einer Tastenfolge füttern; die
Zerlegung ist der eigentliche Gewinn, die Tests fallen danach fast von selbst an.

**Erledigt: Boss- und Icon-Editor** (`tests/contract/detection_editors.py`, 81
Prüfungen, vorher geschrieben). Die beiden trugen dieselbe Aktionswahl, denselben
Klickpunkt, dieselbe Verzögerung, dieselbe Wahl der Erkennung und dieselbe
Konfidenz-/Toleranz-Abfrage als Kopie; das steht jetzt in `_detection_capture.py`
(`choose_detection`, `select_action`, `ask_action_details`, `ask_min_confidence`,
`ask_tolerance`, `store_template`). Beide Assistenten tragen ihren Stand in einem
Entwurf (`_IconDraft`, `_BossDraft`) von Stufe zu Stufe, die Boss-Liste ist eine
Befehlsschleife wie bei den Loop-Phasen. **Die Stellvertreter im Test setzen
jeden Namen in allen drei Modulen** — so durfte der Umbau Code zwischen ihnen
verschieben, ohne dass die Tests es merkten; gemessen wird das Verhalten, nicht
wo es wohnt.

**Erledigt: `sequence_editor/loops.py`** — und zwar in umgekehrter
Reihenfolge, die sich bewährt hat: **erst die Tastenfolgen, dann der Umbau.**
`tests/contract/loop_phase_editor.py` hielt das Verhalten fest (41 Prüfungen,
auf dem alten Code grün), danach wurde `edit_loop_phases()` zerlegt (Komplexität
52 → unter 11): die Schleife liest nur noch und fragt `_command()`, wer
zuständig ist; jeder Befehl ist eine eigene `_cmd_*`-Funktion. Ein Befehl, der
dazukommt, ist eine Funktion und eine Zeile in `_command()` — nicht ein weiterer
Zweig in einer Schleife, die schon 200 Zeilen hat.

## Editor-Konventionen (einheitliche Substanz)
Alle Editoren sollen sich gleich anfühlen — beim Erweitern daran halten:
- **Exit**: `done`/`d` = übernehmen, `cancel`/ESC/`q` = abbrechen (via `is_cancel()`), leere Eingabe meist „zurück". Abbruch immer mit `[ABBRUCH]`-Tag melden (nicht `[CANCEL]`).
- **Transaktional**: Editoren mit Mehrfach-Bearbeitung (Item, Slot) machen `copy.deepcopy`-Snapshot am Start, mutieren in-memory, speichern bei `done`; `cancel` stellt den Snapshot wieder her (und schreibt ihn zurück, falls Unterfunktionen wie Preset-Laden zwischendurch auf Platte geschrieben haben).
- **Fehleingabe wiederholen statt abbrechen**: Zahlen-/Tasten-/Koordinaten-Eingaben fragen bei Tippfehler erneut. Geteilte Helfer in `editors/_detection_capture.py`: `select_scan_region()` (Region), `prompt_key()` (Taste), `capture_markers()` (Farb-Marker).
- **Bearbeiten = aktuellen Wert vorauswählen**: `interactive_select(..., default=<idx>)` bei Edit-Flows, damit Enter nichts überschreibt.
- **Vor Editoren mit Konsolen-Input**: `_block_if_recording(state)` + `_block_if_running(state)` aus `handlers.py` (sonst kollidiert Konsolen-Input mit Worker/Recorder). Beide melden selbst und geben `True` zurück, wenn der Handler abbrechen soll.
- **Feedback-Bausteine** aus `utils/console.py` nutzen: `ok/err/warn/info/hint`, `header`, `breadcrumb`, `cmd_hint`, `describe_color` — keine rohen ANSI-Strings.
- **Geteilte Feld-Abfragen** stehen in `editors/_item_fields.py`:
  `ask_priority()` und `ask_confirm_click()`. Sie standen vier- bzw.
  sechsmal ausgeschrieben da (`items.py`, `learn.py`, `autoscan.py`,
  `item_scan_editor.py`) — die staerkste gemessene Duplikation des Repos, und
  sie war schon auseinandergelaufen: **`get_point_by_id()` sperrt nicht selbst,
  und nur EINE der vier Kopien hielt `state.lock`.** Genau dafuer ist so eine
  Zusammenlegung da; ein Test misst die Sperre. Unterstrich-Modul direkt unter
  `editors/`, wie `_detection_capture.py` — so kommen das `item_editor/`-Paket
  und das daneben liegende `item_scan_editor.py` beide daran, ohne dass eines
  vom anderen abhaengt.

  **Abbruch ist nicht `None`.** Beim Bestaetigungs-Klick ist `None` als Punkt-ID
  ein gueltiges Ergebnis („kein Klick danach"), taugt also nicht zugleich als
  Abbruch-Zeichen — dafuer gibt es `CANCELLED`.
- **Konfidenz, Toleranz und das Ablegen einer Vorlage stehen je an einer Stelle**:
  `ask_min_confidence()` und `ask_tolerance()` in `_detection_capture.py` (Fehleingabe
  behält den Wert und sagt es), `save_template()` in `scan_services.py` (Ordner anlegen,
  Bild schreiben). Den Dateinamen bestimmt der Aufrufer: die Item-Editoren nehmen einen
  freien (`free_template_file`), Boss- und Icon-Editor überschreiben die Vorlage des
  eigenen Eintrags.
- **Mehrfachauswahl aus einer Liste**: `multi_select()` aus `editors/item_scan_editor.py`
  (`<Nr>`, `<Von>-<Bis>`, `all`, `clear`, `show`, `done`, `cancel`, optional ein eigener
  Befehl wie `new <Slot-Nr>`). Sie stand vorher zweimal ausgeschrieben da — für Slots und
  für Items —, und eine Korrektur an der einen ging an der anderen vorbei.

**Assistenten in Stufen zerlegen, nicht am Stück schreiben.** `edit_item_scan()` war
450 Zeilen mit 125 Verzweigungen; jetzt ruft sie `_step_presets` → Auswahl → Auswahl →
`_step_tolerance` → `_step_auto_learn` und speichert. Jede Stufe gibt ihr Ergebnis
zurück oder signalisiert Abbruch (`None` bzw. `False`). Das ist auch der einzige Weg, an
Editor-Code überhaupt Tests zu bekommen: was nur `safe_input` braucht, lässt sich mit
einer Tastenfolge füttern — `multi_select` hat so 24 Tests, wo vorher keiner war.

## Einfüge-Aufnahme („Ab hier aufnehmen“)

**„Ab hier aufnehmen" ist eine Aufnahme mit Ziel, kein zweiter Recorder**
(`block_record_start` → Briefkasten `record_from` → `command_record_from`).
Derselbe Hook, dieselben Marker; nur `stop_recording()` biegt am Ende ab
(`state.recording_insert`) und spleisst die Schritte über
`_finish_insert_recording` hinter den gewählten Block der **Datei** — Punkte mit
dem Bestand der Zielsequenz als Dedup-Kontext (`points_for_events(existing=…)`),
eine geladene Fassung derselben Sequenz über `activate_sequence`. Eine neue
Phase (`CTRL+ALT+SHIFT+P`) wird abgelehnt: eingefügt wird in genau eine. Die
Tafel im Inspektor zeigt dieselbe Live-Ausgabe wie der Werkzeuge-Reiter
(`toolsFillRecordingOutput`, zweiter Einbauort), und ihr Wächter liest „nicht
aktiv" erst nach einem ersten Lebenszeichen als „fertig" — beim ersten Blick
nach dem Start hat der Hauptprozess den Briefkasten oft noch gar nicht geholt.
Nach dem Neuladen sind die eingefügten Blöcke **gewählt** (`select_range`, aus
der Blockzahl vor und nach der Aufnahme): an einer echten Einfügung ging der
erste Klick nach der Rückkehr aus dem Spiel verloren, und von drei neuen
Blöcken wurden nur die letzten zwei gelöscht.

## Sequenz-Aufnahme (`editors/sequence_recorder.py`)
Aufgezeichnet wird, was das Spielen ausmacht: **Linksklick, Tastendruck**,
per `CTRL+ALT+SHIFT+M` ein **Warte-Marker auf eine Farbe** und per
`CTRL+ALT+SHIFT+D` ein **Screenshot-Marker**. Jedes Ereignis ist ein
`RecordEvent` (`models.py`, `REC_*`) —
rein transient, wird nie gespeichert; `stop_recording()` baut daraus Schritte und
wirft die Liste weg.

**Alles muss mit EINEM globalen Tastendruck gehen.** Während der Aufnahme steht der
Nutzer im Spiel, nicht in der Konsole — ein blockierender Prompt käme nie an. Nachfragen
sind erst beim Stoppen möglich, und dort passieren sie auch (Name, Zyklen, Beschreibung).

Drei Regeln, an denen die Aufnahme hängt:

- **Der Warte-Marker hat keine eigene Stelle.** Er wird gedrückt, sobald man anfängt zu
  warten — die Maus parkt dabei irgendwo, und diese Position wäre reiner Zufall. Ein
  erster Entwurf legte darauf einen Punkt an; in einer echten Aufnahme stand da dann
  `Warte auf Farbe bei (4483, 1038) Schwarz (3,4,5)`, also Müll in den Punkten.
- **Gewartet wird auf die Farbe DES Klicks, der folgt.** Der Marker hängt sich an ihn
  und macht daraus einen Schritt: „warte auf die Farbe dieser Stelle, dann klicke sie" —
  ein Punkt, zweimal referenziert (`point_id` + `wait_point_id`), exakt das, was
  `color <Nr>` im Editor baut. Die beim Klick erfasste Farbe ist die richtige: geklickt
  wird ja erst, wenn das Erwartete zu sehen ist. Folgt dem Marker kein Klick (sondern
  eine Taste oder gar nichts), wird er verworfen und gemeldet — `check_markers()`.
- **Der Marker hält nur die Uhr an.** Die Zeit *bis* zu seinem Drücken bleibt echte
  Wartezeit, die Zeit *danach* fällt weg — sie ist genau das Warten, das die Bedingung
  ersetzt. Bliebe sie stehen, würde die Sequenz erst auf die Farbe warten UND danach
  nochmal die volle Zeit schlafen (in der echten Aufnahme: 434 s).

Warten an einer **anderen** Stelle als der geklickten kann die Aufnahme bewusst nicht —
dafür gibt es `wait <Punkt-Nr> color` im Editor. Der Marker wäre sonst wieder auf eine
Position angewiesen, die beim Drücken niemand bewusst wählt.

### Die fünf Marker

Alles ausser Klick/Taste ist ein **Marker**: ein globaler Tastendruck ohne
Rückfrage, der beim Stoppen zu Struktur wird. Sie unterscheiden sich in genau drei
Fragen, und daran hängt der jeweilige Bau:

| Marker | Taste | eigener Schritt? | eigener Punkt? | Mausposition |
|---|---|---|---|---|
| Warte auf Farbe | `CTRL+ALT+SHIFT+M` | nein — geht in den nächsten Klick ein | nein | **zufällig**, wird ignoriert |
| Screenshot Vollbild | `CTRL+ALT+SHIFT+D` | ja | nein | irrelevant |
| Screenshot Bereich | `CTRL+ALT+SHIFT+R` | ja (aus **zwei** Drücken) | nein | **bewusst** — die Ecken |
| Beobachten ohne Klick | `CTRL+ALT+SHIFT+B` | ja (`wait_only`) | **ja** | **bewusst** — das Beobachtete |
| Neue Phase | `CTRL+ALT+SHIFT+P` | nein — schneidet nur | nein | irrelevant |

**Die Mausposition ist die entscheidende Unterscheidung.** Beim Warte-Marker parkt die
Maus irgendwo, deshalb wird sie verworfen (ein früher Entwurf legte dort einen Punkt an
— in einer echten Aufnahme stand dann `Warte auf Farbe bei (4483, 1038) Schwarz` in
points.json). Bei Bereichs-Ecke und Beobachten fährt der Nutzer die Stelle *an* und
drückt dort — dieselbe Geste, aber bewusst, also darf sie verwendet werden. Wer einen
neuen Marker baut, beantwortet zuerst diese Frage; sie entscheidet über `points_for_events`.

**Aufbereitet wird in fester Reihenfolge**, jede Stufe entfernt eine Sonderform, damit
die nächste sie nicht mehr kennen muss:

1. `merge_regions()` — zwei `REC_REGION`-Ecken → **ein** `REC_SCREENSHOT`
   mit Rechteck. Danach existiert `REC_REGION` nicht mehr. Eine einzelne Ecke wird
   verworfen und gemeldet, **nicht** still zu Vollbild degradiert — das wäre etwas
   anderes als das Gewollte.
2. `phase_boundaries()` — Grenzen **raus** aus dem Strom, gemerkt als Schritt-Indizes.
   Sie zu überspringen statt zu entfernen reichte nicht: eine Grenze wäre dann das
   „vorherige Ereignis" des nächsten Schritts, und dessen Wartezeit würde ab dem
   Tastendruck statt ab der letzten echten Aktion gemessen (aus 6 s würde 1 s).
3. `check_markers()` — haltlose Warte-Marker weg.

Danach ist `steps_from_events()` frei von Sonderfällen, und `build_phases()`
schneidet die fertige Liste an den gemerkten Grenzen in Loop-Phasen.

**Die Aufnahme erfindet keine Zeit und wirft keine weg.** Die Sekunden zwischen den
beiden Bereichs-Ecken bleiben in der Wartezeit des *nächsten* Schritts stehen. Bedienzeit
von Spielzeit zu trennen kann die Aufnahme nicht (Nachdenken sieht genauso aus), und für
„das soll nicht zählen" gibt es `CTRL+ALT+H`. Einzige Ausnahme ist der Warte-Marker —
dort ersetzt eine *Bedingung* die Zeit, sie geht also nicht verloren, sondern über.

**Die Pause hält auch die Uhr an, nicht nur die Ereignisse.** Bis zum 07.12.2026
stand der Satz oben, aber `handle_record_pause()` schaltete nur das Flag um: in
der Pause kam kein Klick an, die Zeitstempel liefen jedoch weiter, und die ganze
Pausendauer stand danach als Wartezeit im nächsten Block — fünf Minuten im Spiel
nachgesehen hiess fünf Minuten Warten beim Abspielen. Jetzt summiert
`recording_paused_for` die Pausen, und `_append_event()` zieht die Summe von
jedem Zeitstempel ab, an EINER Stelle statt an jedem der sieben Erzeuger. Die
Zeit vor und nach der Pause bleibt; beim Fortsetzen nennt die Konsole die Dauer.
Ein Test fährt zwei Pausen mit gestellter Uhr durch bis in die gespeicherte
Sequenz.

**Die Phasengrenze ist der Marker, der sich am wenigsten nachholen lässt.** Der
Sequenz-Editor bearbeitet jede Phase für sich (`edit_phase`); einen Befehl, einen
Schritt in eine *andere* Phase zu verschieben, gibt es nicht. Nachträglich aufteilen
hiesse löschen und neu anlegen — bei 50 aufgenommenen Schritten fällt das aus. Ohne
Marker bleibt alles in einer Loop-Phase, also im bisherigen Verhalten.

**Jeder Druck macht eine neue Loop-Phase auf, ohne Obergrenze** (`build_phases()`).
Vorher trennte der erste Druck INIT von LOOP und der zweite LOOP von END; beim
dritten stand da „mehr Phasen kann die Aufnahme nicht", und wer vier Abschnitte
gespielt hatte, zog sie hinterher im Studio von Hand auseinander — also genau die
Arbeit, die der Marker sparen soll. Leere Abschnitte fallen weg (zweimal
hintereinander gedrückt ist derselbe Wunsch, zweimal geäussert); bleibt gar nichts
übrig, kommt trotzdem eine leere Phase zurück, denn eine Sequenz ohne jede
Loop-Phase hat keine Stelle, an der man danach etwas einfügen könnte.

**INIT und END befüllt die Aufnahme nicht mehr.** Sie kann nicht sehen, welcher
Abschnitt nur einmal laufen soll — das ist eine Aussage über die Absicht, und die
steht im Studio an der Phase. Vorher war die erste Grenze stillschweigend „ab hier
der Zyklus", was bei einer Aufnahme ohne INIT-Absicht einen Abschnitt aus der
Wiederholung nahm, ohne dass es jemand gesagt hätte.

### Was NICHT in die Aufnahme gehört

Der Filter ist nicht „geht das mit einem Tastendruck", sondern: **ist es hinterher
verloren?**

- **Nein → Editor.** `noclick`, `checkcolor`/`checkgone`, Wartezeit ändern,
  Zufallsbereiche, `else …` sind Umformungen *eines einzelnen Schritts*, und `edit <Nr>`
  führt durch alle. Dafür einen Hotkey zu verbrennen spart zehn Zeichen Tipparbeit und
  kostet Bedienoberfläche.
- **Geht gar nicht → Editor.** Item-/Boss-/Icon-Scan verweisen **per Namen** auf eine
  Konfiguration; ohne Auswahl gibt es nichts aufzunehmen. Ein Platzhalter-Schritt wäre
  ein Schritt, der zur Laufzeit nichts tut — dasselbe Problem wie ein Rückfallwert.

Das allgemeine Muster für alles Neue: **beim Aufnehmen die Stelle im Ablauf markieren,
im Editor konfigurieren.** Ein blockierender Prompt während der Aufnahme kommt nie an.

`CTRL+ALT+U` nimmt während der Aufnahme das letzte Ereignis zurück, sonst den letzten
Punkt — gleiche Bedeutung, der Gegenstand hängt am Zustand. Kein eigener Buchstabe: die
Basis-Ebene ist fast voll (frei sind nur D, M, R und Y, s. Hotkey-Flow in der
Wurzel-`CLAUDE.md`). Es nimmt
**jedes** Ereignis zurück, auch Marker — eine versehentlich gesetzte Phasengrenze oder
eine falsch angefahrene Bereichs-Ecke räumt man damit weg.

Der **Tastatur-Hook** meldet nichts bei gedrücktem CTRL oder ALT (dort liegen die
Hotkeys — sonst stünde ein `j` in der Sequenz, sobald man mit `CTRL+ALT+J` stoppt),
nichts, was `send_key()` nicht abspielen kann, und keine Wiederholung einer
festgehaltenen Taste. Er ist die Kür: schlägt er fehl, läuft die Aufnahme ohne ihn
weiter — eine Aufnahme ohne Klicks wäre dagegen sinnlos. Beide Hooks werden auch beim
Beenden entfernt (`handle_quit`), sonst hängt ein Tastatur-Hook systemweit weiter.

**Der Klick auf einen Studio-Knopf ist keine Spielaktion — und welches Fenster
den Klick bekam, sagt `clicked_window()`** (`editors/_click_window.py`, geteilt
mit der Klick-Runde). Start und Stopp sind im Studio echte Knöpfe; ihr Klick darf
nicht als Block in der Sequenz landen. Gefiltert wird deshalb, was im
Studio-Fenster ankommt — und zwar am Fenster **unter dem Zeiger**, nicht am
Vordergrund. Hier stand `get_foreground_window_title()`, und damit fehlte in
**jeder** Studio-Aufnahme der erste Schritt: „Aufnahme starten" liegt im Studio,
also ist das Studio vorn, und der erste Klick ins Spiel holt es erst nach vorn.
Im Hook steht zu diesem Zeitpunkt noch das Studio als Vordergrund — der Klick
galt als Studio-Klick und flog raus. Am Ende dasselbe umgekehrt: „Aufnahme
stoppen" bei vorn stehendem Spiel kam als Spielklick in die Sequenz. Gemessen an
einer echten Aufnahme (`all_dayli`): Loop 1 beginnt ohne den Öffner-Klick, den
jede andere Phase hat, und der letzte Schritt `(1347, 709)` trägt `#1C2333` — das
Panel-Grau des Studios.

Es ist derselbe Fehler, der einmal in der Klick-Runde steckte (s. u. bei
„Koordinaten nach einem Bildschirm-Umbau"), und er stand zweimal im Baum, weil
die Frage zweimal beantwortet war — die Runde richtig, die Aufnahme nicht.
Deshalb **ein** Helfer für beide Hook-Editoren; wer einen dritten Maus-Hook baut,
fragt dort. Der Rückfall auf den Vordergrund bleibt: liefert die geometrische
Frage nichts, ist die alte Antwort besser als gar keine. Vier Fälle stehen im
Test — beide Richtungen des Fensterwechsels, dazu Vordergrund gleich und
Vordergrund als Rückfall.

**Rechtsklick wird bewusst nicht aufgezeichnet — aber gezählt**: der Autoclicker
kann gar keinen ausführen (`send_click` ist auf `LEFTDOWN`/`LEFTUP` festgelegt, es
gibt kein Modellfeld und keinen Editor-Befehl). Ihn mitzuschneiden hiesse, etwas
aufzunehmen, das beim Abspielen zum Linksklick wird. Ihn zu **verschweigen** war
aber der schlechtere Fehler: wer im Spiel rechts geklickt hat, bekam eine Sequenz,
der still ein Schritt fehlt. Der Hook meldet ihn deshalb über einen zweiten
Callback (`install_mouse_hook(on_lbutton_down, on_rbutton_down)`), der Recorder
zählt ihn in `state.recording_right_clicks` — nach denselben Regeln wie den
Linksklick (nicht pausiert, nicht im Studio-Fenster) — und sagt beim Stoppen, wie
viele fehlen; das Studio zeigt den Zähler in der Aufnahme-Tafel (`right_clicks`
in `.recording.json`). Gemeldet wird **vor** der Auswertung: eine Aufnahme aus
lauter Rechtsklicks ist „nichts aufgezeichnet", und genau dann muss der Grund
dastehen. Wer das Abspielen nachrüstet, braucht die ganze Kette:
`winapi` → Modellfeld → `safe_click` → Serializer-Default → Editor-Anzeige.

**Das Mausrad ist ersatzlos gestrichen** — Hook-Zweig, `REC_SCROLL`,
`SequenceStep.scroll`, `safe_scroll`/`send_scroll`, der Editor-Befehl `scroll`,
das Studio-Feld und der Config-Schalter `record_scroll`. Es drehte in Idle Clans
nur die Ansicht und blähte jede Aufnahme mit Schritten auf, die nichts tun; im
Studio war es ausserdem ein Fremdkörper (kein eigener Typ, das Feld nur
sichtbar, wenn eine Aufnahme es mitgebracht hatte). Ein `"scroll"` in einer
alten `sequence.json` ist ein unbekannter Schlüssel wie jeder andere: der Loader
ignoriert ihn, der Schritt wird zum Klick auf seinen Punkt. Wer es je wieder
braucht, holt die ganze Kette aus der Historie (`git log -S send_scroll`).

## Koordinaten nach einem Bildschirm-Umbau

Ändert Windows die Monitor-Anordnung, sind alle gespeicherten Koordinaten um denselben
Betrag verschoben. Zwei Wege, und die Reihenfolge zählt:

| Weg | wo | Genauigkeit |
|---|---|---|
| `repair` | Slot-Editor | **misst** die Slots neu — pixelgenau |
| Kalibrieren | Studio → Werkzeuge | Referenzpunkt mit der Maus, **mit Vorschau** |
| `fix` | Punkte-Menü (`CTRL+ALT+P`) | dasselbe in der Konsole |

**Zuerst `repair`**, dann dessen gemessenen Versatz auf den Rest anwenden lassen: eine
Maus-Position trifft den Pixel nie genau, und bei einer Scan-Region schneiden drei Pixel
das Item-Icon an. `fix` bleibt für den Fall ohne Slots.

**Hat sich nicht alles um denselben Betrag verschoben, hilft kein Versatz.** Ein
Spiel-Update legt Knöpfe um, ein anderes Fenster hat eine andere Grösse — dann
stimmt jede Stelle einzeln nicht mehr, und beide Wege oben rechnen etwas
Falsches gleichmässig hoch. Dafür gibt es zwei Runden, die Punkt für Punkt
gehen:

| Runde | wo | wie |
|---|---|---|
| `walk` | Punkte-Menü | Zeiger springt hin, `n` setzt auf die Mausposition — **ohne Klick** |
| `reclick` | Punkte-Menü **oder** Studio → Werkzeuge | die Sequenz einmal **als Lauf** abspielen und dabei jede Stelle anpassen können (`editors/reclick.py`) |

**Für die Slots eines Item-Scans gibt es einen dritten Weg, und er braucht keine
Runde: „Nachziehen“ im Scans-Reiter** (Modus `regrid`, Taste N; gebaut am
13.12.2026). Nach einem Umbau passen oft mehr oder weniger Slots in eine Reihe —
dann rückt jeder Slot um eine andere Strecke, und `repair` lehnt ab (es verlangt
einen durchgängigen Versatz). Nachziehen ist dieselbe Geste wie „Slots finden“
(Bereich, dann Hintergrund), misst aber das Raster der gefundenen Slots
(`measure_grid` in `scan_services.py`) und setzt die vorhandenen Slots darauf
(`regrid_slots`) — angelegt wird nichts, Namen, Items und Vorlagen bleiben.
Drei Regeln:

- **Gezählt wird im Lesefluss**, nicht nach (Reihe, Spalte): ein Inventar füllt
  sich zeilenweise, also liegt bei 14 statt 13 Spalten der 14. Platz am Ende der
  ersten Reihe. Wie viele in eine Reihe passen, zeigt nur eine volle Reihe; ist
  nur eine zu sehen, gelten die alten Spalten, und die Meldung sagt das.
- **Jeder Slot behält seine Grösse und den Abstand seines Klickpunkts zur Mitte**;
  beides wird nur mitskaliert, wenn sich die Rasterweite um mehr als 2 % ändert
  (`REGRID_SAME_SCALE`) — die Weite wird an ganzen Pixeln gemessen, und ein Slot,
  der bei 79 statt 80 jedes Mal einen Pixel wüchse, verlöre die Passung zu seinen
  Vorlagen.
- **Lieber eine Absage als ein schiefes Raster**: liegen die Slots des Scans
  selbst nicht auf einem Raster, oder liegt mehr als jeder zehnte Fund daneben
  (ein Menü in derselben Farbe), passiert nichts. Ein Durchgang ohne Änderung
  legt keinen Rückgängig-Schritt ab; sonst nimmt STRG+Z das Ganze zurück.
- **Eine fehlende Randspalte ist eine Absage** (`_room_outside()`). Das Raster
  kennt nur, was gefunden wurde: fehlt links oder rechts eine Spalte in JEDER
  Reihe (dort belegte Slots, die die Suche nicht als Hintergrund sieht), fängt
  es eine Spalte zu spät an oder zählt eine zu wenig, und im Lesefluss rückte
  jeder Slot um eine Stelle. Ob dort etwas fehlt, sagt nur der Suchbereich:
  hat er links, rechts (ab zwei Reihen) oder oben Platz für eine ganze Zelle,
  in der nichts gefunden wurde, passiert nichts, und die Meldung sagt, den
  Bereich enger zu ziehen. Unten zählt nicht — die letzte Reihe darf kurz sein.

**Der Unterschied ist der Klick, und er entscheidet.** `walk` fasst nichts an —
also bleibt das Spiel stehen, wo es steht, und ein Punkt im dritten Untermenü
ist gar nicht sichtbar: man sieht den Desktop und rät. Bei `reclick` geht jeder
Klick ans Spiel, die Oberfläche öffnet sich genau wie im Lauf, und **der nächste
Punkt liegt dann vor einem**.

**Die Runde ist ein Lauf** (gewünscht am 12.12.2026: „beim Nachklicken sollte
auch der Timer stimmen, nur dann warten, wenn es ein Problem gibt — jetzt
rutscht das Programm einfach durch, und dann fehlen Items“). Vorher ging sie
Punkt für Punkt ohne Wartezeiten und ohne Scans durch: das Spiel kam nicht
hinterher, ein Menü war noch nicht offen, ein Scan hatte nichts eingesammelt —
und die Stelle, die danach geprüft wurde, sah anders aus als im Lauf. Heute
startet die Runde den Worker (`launch_worker()` in `handlers.py`, derselbe Weg
wie `CTRL+ALT+S`) auf einer **Kopie** der Sequenz (`run_copy()`: ein Zyklus,
Zeitpläne sofort, keine Folgesequenz). Vor jedem Klick fragt `_execute_click`
die Runde (`state.click_gate` → `reclick_gate`): der Zeiger steht auf der
Stelle, man kann eingreifen (s. u. „Die Reagierphase“), und wer klickt, dessen
Klick IST der Klick des Schritts. Wartezeiten, Farb-Bedingungen, Scans und die
Wiederholungen der Phasen laufen wie sonst.

**Die Reagierphase** (abgenommen am 16.12.2026). Das Werkzeug nimmt man, wenn
ein Update den Ablauf verstellt hat — und will dabei auch Stellen besser
setzen, die noch stimmen („genau den Mittelpunkt“). Die Regeln, gerechnet in
`editors/_reaction.py` ohne Uhr und Maus, damit sie messbar sind:

- **Vor jedem Klick bleiben 2 s** (`REACT_SECONDS`), der Zeiger steht solange
  sichtbar auf der Stelle. Die Wartezeit des Blocks zählt mit: ab 2 s kommt
  nichts dazu, die Reagierphase ist ihr letztes Stück. Dafür übernimmt die Runde
  die Wartezeit vor einem Klick selbst (`state.wait_gate` → `reclick_wait_gate`),
  sonst stünde der Zeiger erst danach auf der Stelle. 5 s waren im Gespräch und
  fielen weg, weil der Countdown anhält.
- **Maus bewegen hält ihn an, unbegrenzt.** Der nächste Klick ist die Stelle.
  Bis 6 px ist es Zittern (`MOVE_TOLERANCE`).
- **In der regulären Wartezeit davor zählt eine Bewegung nicht**, ein Klick
  aber schon. Wer dort ins Studio schaut, platziert nichts; beginnt die
  Reagierphase, springt der Zeiger zurück auf die Stelle — ausser man ist in
  diesem Augenblick im Spiel unterwegs (`busy()`).
- **Nichts getan**: passt die Farbe, klickt der Lauf selbst, sonst wartet er.
- **ESC lässt die Stelle, wie sie war**, und der Lauf klickt sie. Abgefangen
  wird die Taste nur, solange die Runde fragt (`wants_escape()` →
  `_sync_escape()` in `main.py`); sonst gehört sie dem Spiel, das damit Fenster
  schliesst. ESC verzichtet aufs Platzieren, **nicht** auf die Wartezeit: das
  Menü ist womöglich noch gar nicht offen.
- **In der nächsten Runde entfallen die 2 s** für Punkte, die an genau dieser
  Stelle schon gezeigt wurden (`reclick_known`, nur für diese Sitzung).
- **Der Zeiger springt erst weiter, wenn die Maustaste oben ist**
  (`_await_release`, Hook meldet `on_lbutton_up`). Ein Klick zählt beim Drücken;
  sonst sähe das Spiel ein Ziehen von der alten zur nächsten Stelle.

Eine Wahl „selbst bestätigen | jeden von Hand“ gab es bis dahin im Studio. Sie
ist mit der Reagierphase weggefallen: eingreifen kann man immer.

**Vorher/Nachher-Bilder** (`editors/_round_shots.py`, gewünscht am selben Tag:
„dann sehe ich gleich, ob es geklappt hat“). Je Punkt zwei Ausschnitte von
480×270 — mit **eingezeichnetem** Mauszeiger, denn eine Bildschirmaufnahme
enthält ihn nicht —, grüner Kreis = geklickt, rotes Kreuz = vorher dort. Das
Vorher-Bild muss schon da sein, bevor der Nutzer klickt: sein Klick geht ans
Spiel, ehe der Lauf davon erfährt. Deshalb hält die Runde laufend ein frisches
bereit (`roll`). Nachher heisst 0,6 s nach dem Klick, oder sofort, wenn der
nächste kommt. Sie liegen in `.reclick-shots/`, nie bei der Sequenz und nie im
Export, und die nächste Runde räumt sie weg.

**Ein neuer Knopf wird eingefügt, ein weggefallener entfernt** (abgenommen am
16.12.2026: ein Update bringt oft genau eine Rückfrage mehr).
`CTRL+ALT+SHIFT+E` hält den Lauf an, der nächste Klick wird ein eigener Schritt
VOR dem, der dran ist (`ADDED_DELAY`, 2 s Wartezeit); `CTRL+ALT+SHIFT+W` nimmt
den Klick heraus, vor dem der Lauf steht. Die Studio-Knöpfe schicken dasselbe
als `reclick_edit`. Geführt wird das in `editors/_round_steps.py`:

- **Ein Plan je Phase, keine zwei Listen zum Vergleichen.** Er kennt jeden
  Schritt der Kopie samt Original; daraus entstehen die Liste des Laufs und beim
  Übernehmen die der Sequenz. Zurücknehmen (`undo_last`) geht immer rückwärts,
  wie der Verlauf.
- **Eine Liste wird ersetzt, nie umgebaut.** Der Worker läuft gerade über sie;
  ein Einfügen an Ort und Stelle schöbe ihm den laufenden Schritt noch einmal
  unter. So gilt die Änderung ab der nächsten Wiederholung.
- **Der Hook legt den Klick nur ab** (`reclick_added`), eingetragen wird er in
  der Hauptschleife (`_take_added` aus `reclick_heartbeat`). Danach fängt die
  Stelle, vor der der Lauf stand, von vorn an (`reclick_restart`): bis eben lag
  ein Fenster darüber.
- **Entfernen kann man nur Klicks und Warte-Punkte** (`run_step`), keinen Scan
  und keine Taste. Beendet wird der Block über denselben `skip_step_event` wie
  beim Block-Skip.

**Jeder Punkt wird einmal geprüft** (`reclick_done`). Danach klickt der Lauf
ihn ohne Frage — in der zweiten Wiederholung einer Phase also schon an der
neuen Stelle, denn die Korrektur steht sofort in der Kopie (`_move_in_run`,
samt `resolve()`). In die Sequenz kommt sie trotzdem erst beim Übernehmen.
Ist der Lauf durch, ist die Runde es auch (`_run_round` → `stop_reclick(...,
"Lauf durch")`); danach ist wieder geladen, was vorher geladen war
(`reclick_previous`).

**Jedes Ende führt zur Liste, keines speichert** (abgenommen am 16.12.2026).
Lauf durch, `CTRL+ALT+J`, Stopp, Notbremse, Fehler: danach steht in
`state.reclick_review` ein `RoundResult` (`editors/_round_result.py`), und das
Studio zeigt jede Änderung mit ihren beiden Bildern — einzeln abwählbar, die
Wartezeit eines neuen Klicks änderbar. Vorher gab es zwei Fassungen, und beide
trafen es nicht: bis zum 13.12.2026 schrieb jedes Ende, auch das Stoppen wegen
falsch gesetzter Punkte; danach nur ein reguläres (`state.run_end`), und ein
Abbruch nach acht gesetzten Stellen warf alle acht weg. Regeln dazu:

- **Die Seite schickt Schlüssel, nie Werte** (`point-3`, `step-0`): was
  abgewählt ist (`off`) und geänderte Wartezeiten (`delays`). Der Text jeder
  Zeile kommt fertig aus Python, für Konsole und Studio derselbe.
- **Ein Klick, der in der Runde kam und wieder ging, ist keine Änderung**
  (`RoundSteps.lasting()`), und ein Punkt, der erst in der Runde dazukam, steht
  nur bei seinem neuen Klick.
- **Scheitert das Speichern, wird auch der Speicher zurückgedreht** (`undo()`)
  und die Liste bleibt offen. Sonst schriebe das nächste `save_points()` etwas,
  das man inzwischen abgewählt oder verworfen hat.
- **Hat sich `sequence.json` seit dem Start geändert, wird nicht übernommen**
  (`file_key()`, am Inhalt — das Studio schreibt die Datei bei jedem Speichern
  mit, auch wenn sich nur ein Scan geändert hat). Auch nicht, solange eine
  Sequenz läuft.
- **Solange eine Liste offen ist, beginnt keine neue Runde**; die Konsole fragt,
  ob sie verworfen werden soll.

**Item-Scans werden nur ausgeführt — findet einer nichts, sagt die Runde,
warum** (abgenommen am 16.12.2026: „die Itemscans sollen nur ausgeführt werden
und melden wieso es nicht geht“). Der Anlass war ein Update, das 14 statt 13
Slots je Reihe zeigte und den Raid-Scan auf 0 Treffer brachte. Nach jedem
Item-Scan ruft der Worker `state.scan_gate` → `RoundScans.check()`
(`editors/_round_scans.py`); ob die Slots noch sitzen, rechnet
`editors/_scan_check.py` ohne Zustand und ohne Bildschirm. Drei Ausgänge:

| was zu sehen ist | was passiert |
|---|---|
| Slots eindeutig woanders | sofort neu ausgerichtet, gleich noch einmal gescannt — **ohne Rückfrage**, im Spiel läuft ein Timer |
| eingeschaltete Slots leer, oder nur Items, die der Scan nicht kennt | Hinweis, der Lauf geht weiter |
| nicht eindeutig, Vorlagengrösse passt nicht, Item knapp verfehlt, Fenster fehlt, gar kein Slot zu sehen | der Lauf endet mit Grund, Bild und „Scan öffnen“; was bis dahin gesetzt war, steht in der Liste |

Regeln dazu:

- **Im Zweifel enden, nicht raten.** Ein Raster, das eine Spalte zu spät
  beginnt, verschiebt jeden Slot um eine Stelle und klickt fremde Items.
  Deshalb prüft `_complete()` jede Nachbarzelle am Anteil der Slotfarbe: belegte
  Slots hatten mindestens 13 %, leere Felder höchstens 2 %; was dazwischen
  liegt, ist „nicht eindeutig“. Liegen zwei gleich grosse Flächen gleich weit
  weg, ebenso.
- **Die Suche ist enger als im Studio** (`HUE_TOLERANCE`, `SV_TOLERANCE`): dort
  zieht der Nutzer den Bereich auf, hier wird das ganze Fenster abgesucht, und
  mit den dortigen Werten galten auch die Ausrüstungsplätze als Inventar.
- **Ein leerer Bildschirm ist nicht gleich ein Fehler.** Dreimal nachsehen
  (`LOOKS`) fängt ein Menü ab, das noch aufgeht. Hat der Scan in dieser Runde
  schon getroffen oder hat der Block ein ELSE, ist „leer“ ein vorgesehenes
  Ergebnis.
- **Höchstens ein zweiter Durchgang je Block** (`again`), sonst stünde der Lauf
  dort, bis jemand ihn abbricht.
- **Geschrieben wird auch das erst über die Liste** (`RoundScans.save()`, frisch
  von der Platte geladen, damit nur Slots und Fenster-Anker sich ändern). Scans
  und Sequenz gehen zusammen oder gar nicht (`_write_review()`); ein Scan, der
  inzwischen im Studio geändert wurde, wird nicht überschrieben. Der gemerkte
  Bildschirm zieht mit, sonst lägen die Slots im Scans-Reiter über dem alten Bild.
- **Eine Liste, in der nur ein Grund steht, hält nichts auf** (`pending` gegen
  `found`): nichts zu übernehmen, die nächste Runde ersetzt sie.

Bewusst weggelassen, weil der Timer im Spiel es nutzlos macht: an derselben
Stelle weitermachen, den Scan wiederholen, Scans in der Runde bearbeiten.

Gemessen an einer Kopie des echten Raid-Bestands: Versätze ab 5 px und
Skalierungen von 85 bis 110 % brachten den Scan auf 0 Treffer und nach dem
Ausrichten zurück auf alle 5; am Bild vom 13.12.2026 (14 Spalten) wurden aus 0
Treffern 3. Gegen das laufende Spiel lief es beim Bau nicht.

**Auch Warte-Punkte werden geprüft** (gemeldet am 12.12.2026: „die Punkte,
bei denen auf die Farbe gewartet wird, werden beim Nachklicken nicht
abgefragt“). Ein Block, der nur wartet, klickt nie — `reclick_gate` sah ihn
also nicht, und eine verschobene Stelle lief in den Farb-Timeout. Jetzt fragt
die Warte-Schleife (`_color_loop` → `_round_verdict` → `state.color_gate` =
`reclick_color_gate`) in jedem Durchgang:

- Kommt die Farbe von selbst, ist der Punkt bestätigt, und der Lauf geht weiter.
- Kommt sie nicht, wartet der Lauf weiter, **auch über die Zeitgrenze des
  Blocks hinaus** (`GATE_HOLD`): ein Timeout mit seiner ELSE-Aktion wäre
  in der Runde genau der Fehler, den sie finden soll. Nach der Zeitgrenze sagt
  die Konsole einmal „[GEÄNDERT?]“.
- Kommt sie, während man im Spiel gerade platziert, hält der Lauf an, bis
  geklickt oder ESC gedrückt ist. Klickt der Block den Punkt auch, folgt die
  normale Reagierphase: zu sehen ist die Stelle ja erst mit der Farbe.
- Verlässt ein übersprungener Block das Warten, wird seine Frage geschlossen
  (`_close_round_question`) — sonst zählte der nächste Klick des Laufs als
  Antwort auf einen Punkt, auf den niemand mehr wartet.
- Klickt man vorher eine Stelle, wird sie der Punkt, und das Warten gilt als
  erfüllt. Klickt der Block denselben Punkt auch (Farbe + Klick), war der Klick
  des Nutzers sein Klick (`GATE_SKIP`), sonst folgt die Aktion des Blocks.
- **Geändert werden nur Koordinaten und Farbe des Punkts** (Wunsch des
  Nutzers) — Zeitgrenze, Typ, Klickart und alles andere am Block bleiben.
- **Ein Klick zählt vom ersten Augenblick an, auch wenn die Stelle stimmt.**
  Eine Fassung, die erst nach der Zeitgrenze fragte und Klicks davor ans Spiel
  gab, wurde noch am selben Tag zurückgenommen (12.12.2026): „das war
  eigentlich super, dass ich, auch wenn es stimmt, die Punkte an eine
  optimalere Stelle bewegen konnte.“ Wer im Spiel klicken muss, ohne einen
  Punkt zu setzen, pausiert (CTRL+ALT+H) — das steht im Hinweis des Studios.

Einmalige Farbprüfungen (`check_only`) bleiben draussen: sie warten nicht, und
„Farbe fehlt“ ist dort ein erwartetes Ergebnis, kein verschobener Punkt.

**Die geladene Sequenz wechselt nur für die Dauer der Runde.** Der Worker
spielt `state.active_sequence`, also wird die Kopie dafür aktiviert; am Ende
holt `_restore_previous()` zurück, was vorher geladen war (`prepare_reclick(state,
seq)` nimmt die Sequenz als Argument). Bliebe die Kopie geladen, startete ein
Druck auf `CTRL+ALT+S` danach etwas anderes als vorher — einen Zyklus ohne
Zeitplan.

**Geschrieben wird nur auf ausdrückliches Übernehmen** (`apply_review()`:
„Übernehmen" im Studio, oder `CTRL+ALT+J` bei offener Liste). Bis dahin stehen
die neuen Stellen in `state.reclick_set` bzw. im `RoundResult` und in der Kopie
des Laufs; die Punkte der Sequenz sind unverändert — auch im Speicher.
Damit ist Verwerfen folgenlos (`stop_reclick(..., keep=False)`,
`discard_review()`): es gibt nichts zurückzudrehen. Verworfen wird beim Schliessen des
Studio-Fensters (`reclick_on_close()` — die Runde gehört dem Fenster,
das sie gestartet hat) und beim Beenden des Programms.

Vorher schrieb **jeder** Ausgang. In einer echten Runde hat das drei Punkte auf
Fensterdekoration gesetzt und beim Beenden gespeichert.

**Und nach dem Übernehmen zieht der Hauptprozess nach.** Eine Runde aus dem
Studio arbeitet auf einer eigenen Kopie von der Platte. Hatte der Hauptprozess
dieselbe Sequenz geladen, hielt sein Speicher danach die ALTEN Stellen: ein
Start per Hotkey klickte daneben, und das nächste `save_points()` (CTRL+ALT+A,
CTRL+ALT+U, Editor `done`) schrieb sie zurück — die Runde war verloren, ohne dass
es jemand sagte. `_save_round()` aktiviert die gespeicherte Kopie deshalb, wenn
sie dieselbe Sequenz ist wie die geladene.

Fünf Regeln, an denen die Klick-Runde hängt:

- **An einem vorhandenen Schritt ändert sich nur die Stelle.** Wartezeiten,
  Farb-Bedingungen, Nachprüfungen, ELSE und Scans bleiben — die Runde schreibt
  `x`, `y` und (nur wenn der Punkt schon eine hatte) die Farbe in den Punkt.
  Schritte kommen und gehen nur über die beiden Griffe oben. **Auch eine nur
  bestätigte Stelle übernimmt ihre neue Farbe** (`reclick_colors`, ab
  `COLOR_NOISE`): bliebe die alte stehen, fragte die nächste Runde denselben
  Punkt wieder, und ein Block, der auf diese Farbe wartet, hinge im normalen
  Lauf bis zur Zeitgrenze.
- **Jeder Punkt einmal geprüft.** Klickt eine Sequenz zweimal denselben
  Knopf, ist das ein Punkt; ihn zweimal zu fragen hiesse, den ersten Griff
  wieder zu verwerfen. `click_points()` liefert die Reihenfolge des Laufs
  (INIT → Loop-Phasen → END) für die Anzeige „N von M“.
- **Was sie nicht erreicht, sagt sie** (`click_points()` gibt zwei Listen
  zurück): Nachprüfungen, ELSE-Klicks und einmalige Farbprüfungen kommen
  in einem normalen Durchlauf nicht als Klick oder Warten vor. Dafür bleibt
  `walk`. Wer beides ist — erst beobachtet, später geklickt — wird geprüft;
  deshalb sammelt die Funktion **erst alle Klick- und Warte-Punkte und dann
  den Rest**, in einem Durchgang fiel so ein Punkt aus der Runde heraus.
- **Nur Klicks im Zielfenster zählen** (`window_focus_title`, unabhängig von
  `window_focus_check` — das Flag entscheidet über das Verhalten des *Workers*).
  Der Hook ist systemweit: ohne den Filter zählte auch der Klick auf das
  Studio-Fenster, die Konsole oder ein Schliessen-Kreuz, und dessen Stelle landete
  im Punkt. Gemeldet wird einmal je fremdem Fenstertitel; gibt es das Zielfenster
  gerade nicht, wird **nicht** gefiltert und gesagt, warum — ein Filter, der alles
  wegwirft, sähe aus wie ein kaputter Hook.

  **Gefragt wird, in WELCHES Fenster geklickt wurde — nicht, welches vorn ist**
  (`clicked_window()` in `editors/_click_window.py`: `get_window_title_at()`,
  Rückfall auf den Vordergrund — dieselbe Funktion, die die Aufnahme benutzt,
  seit ihr an genau dieser Frage der erste Klick fehlte). Windows liefert den
  Button-Down an das Fenster unter dem Zeiger; war das nicht das aktive, wird es
  durch genau diesen Klick erst aktiv. Im Hook steht damit noch das **vorige**
  Fenster im Vordergrund, und die Frage „bin ich im Zielfenster?" wird für den
  Klick davor beantwortet. Ein Klick, der ein anderes Fenster nach vorn holt,
  zählte deshalb als Klick ins Ziel — in einer echten Runde ist so ein Punkt auf
  eine Stelle im Studio-Fenster gewandert (Farbe `#1C2333`, dessen eigenes
  Panel-Grau), unmittelbar nachdem derselbe Filter den Klick davor korrekt
  abgewiesen hatte. Nachmessbar ohne jede Runde: `get_window_title_at(10, 10)`
  meldet das Fenster an dieser Stelle, `get_foreground_window_title()` das
  aktive — auf einem Rechner mit offenem Spiel sind das verschiedene.

  **Mehrere Fenster desselben Spiels sind ausdrücklich in Ordnung.** Geprüft
  wird der Titel, und drei Instanzen tragen denselben; welche gemeint ist,
  entscheidet der Nutzer mit dem Klick.
- **Ein Pixel Abweichung ist keine Korrektur** (`MATCH_TOLERANCE`). Der Zeiger wird
  von uns auf die Stelle gesetzt, und trotzdem kommt der Klick gelegentlich einen
  Pixel daneben zurück (DPI-Skalierung). Ohne die Toleranz schriebe jede
  Bestätigung den Punkt um einen Pixel um und zählte als Änderung — Rauschen in
  genau der Liste, die sagen soll, was sich geändert hat.
- **Sie läuft aus dem Maus-Hook**, wie die Aufnahme. Deshalb schliesst der
  Punkte-Editor beim Start (ein blockierendes `input()` hielte die Message-Pump
  an, und der Hook sähe keinen Klick), deshalb sind alle weiteren Griffe globale
  Hotkeys — und deshalb wird **im Hook nicht auf Platte geschrieben** und
  nichts verbucht: ein Low-Level-Hook, der zu lange braucht, wird von Windows
  ausgehängt. `_set_point` reicht die Stelle nur an den wartenden Lauf weiter
  (`reclick_answer`), eingetragen wird sie in dessen Thread (`_take_answer`).
  **Ein Klick zählt nur, solange der Lauf auf ihn wartet** (`reclick_check`):
  der Hook kann die Klicks des Laufs nicht von Handgriffen unterscheiden, und
  an einer Stelle, an der er wartet, klickt der Lauf nicht. Bevor er selbst
  klickt, nimmt er die Frage zurück (`_withdraw`); liegt schon eine Antwort da,
  gewinnt sie.
- **Neu sind nur ESC und die beiden Umbau-Griffe, die vier übrigen Hotkeys sind
  geliehen**: `CTRL+ALT+J` beendet (dieselbe
  Bedeutung wie bei der Aufnahme) und übernimmt bei offener Liste alles, `CTRL+ALT+H` pausiert (navigieren, ohne einen
  Punkt zu verbrauchen — der Lauf hält mit an, `pause_event`), `CTRL+ALT+K`
  überspringt (die laufende Wartezeit, wie in jedem Lauf; fragt die Runde
  gerade, wirkt es wie ESC), `CTRL+ALT+U` geht zurück — und
  **zurück heisst zurück**: die eben gesetzte Stelle fliegt aus der Liste und
  aus der Kopie, und beim nächsten Klick auf den Punkt fragt der Lauf von Hand
  (`reclick_manual`), auch wenn die Farbe passt. Zurückspulen kann ein Lauf
  nicht. Die
  Basis-Ebene ist fast voll (s. Hotkey-Flow in der Wurzel-`CLAUDE.md`); alle vier tragen hier dieselbe
  Bedeutung wie sonst, nur einen anderen Gegenstand. Die Liste steht als
  `KEYS` in `editors/reclick.py`; das Studio zeigt sie als **Tabelle**
  (`TOOLS_KEYS` in `app.js`), und ein Test hält beide gegeneinander. Was man
  mitten im Klicken nachschlägt, muss man finden — ein Fliesstext zwingt zum
  Lesen von vorn, und dann liest ihn niemand.

**Was noch stimmt, klickt der Lauf selbst** (gewünscht am 12.12.2026: „alles,
was noch stimmt, gilt als richtig, nur das, was nicht mehr korrekt ist, braucht
eine Überprüfung“). Zeigt die gespeicherte Stelle innerhalb von `AUTO_WAIT`
(1,5 s — die Wartezeit des Blocks ist da schon vorbei, die Frist fängt nur ein
Menü ab, das gerade noch aufgeht) ihre Farbe innerhalb von `AUTO_TOLERANCE`
(40), geht der Klick durch. Sonst hält der Lauf an, meldet „[GEÄNDERT]“ mit
beiden Farben (im Studio als Kasten), und man klickt die neue Stelle. **Ohne
gespeicherte Farbe wird nie selbst bestätigt**: es gibt nichts, woran man
„stimmt noch“ sehen könnte.

Bis zum Umbau auf den Lauf bestätigte ein eigener Thread neben dem Hook
(`_auto_confirm`), der seine eigenen Klicks ankündigen musste, damit der Hook
sie nicht als nächsten Punkt nahm, und der an einer Generationszahl erkannte,
dass er überholt war. Das alles ist mit dem Lauf entfallen: es gibt nur noch
einen Thread, der klickt, und der Hook zählt nur, wenn dieser wartet.

**Die Toleranz ist nicht `pixel_wait_tolerance` (10)**, auch wenn es dieselbe
Rechnung ist. Die erste echte Runde hielt damit schon am ersten Punkt an:
„Raid Menü“ stand am selben Knopf, aber 31,6 von seiner Farbe entfernt,
„Abrechnung auswahl“ 11,4; der Zeiger darüber änderte nichts. Verschobene
Stellen derselben Sequenz lagen bei 50 bis 240. Der Farb-Trigger im Lauf
fragt etwas anderes („ist es jetzt so weit?“) und behält seine Toleranz.

**Ein Lebenszeichen hält die Anzeige am Leben** (`reclick_heartbeat`, aus
`_check_commands` in `main.py`, alle 2 s). Der Stand wurde nur bei einer
Bewegung geschrieben; wartete die Runde länger als 5 s auf einen Klick, zeigte
das Studio „KEIN HAUPTPROZESS“ und blendete damit genau den Kasten „Geändert“
aus, der sagt, worauf sie wartet. Den Lauf selbst zeigt wie immer der
Live-Run (`.run.json`): Wartezeiten, Phase, letzter Scan.

**Ein zweiter Lauf neben der Runde startet nicht.** `handle_toggle()` prüft
`reclick_active` genau wie `recording_active`, und `prepare_reclick()` lehnt
umgekehrt ab, solange ein Countdown gestellt ist oder ein Lauf läuft. Zwei
Worker klickten dieselben Punkte, und der Hook könnte keinen von beiden von
einem Handgriff unterscheiden.

Die Suite spielt die Runde einmal ganz durch — echter Worker, gestellter
Bildschirm, gestellte Klicks, gestellter Hook (`contract/reclick.py`,
„ein echter Lauf mit gestelltem Bildschirm“). Gegen das echte Spiel lief es
beim Bau nicht.

**Einzelne Punkte statt aller**: Punkte-Menü → `walk`, dann `n` (Maus an die richtige
Stelle) bzw. `f` (nur Farbe neu lesen). Das ist der Weg, wenn nicht alles gleichmässig
verschoben ist, sondern einzelne Ziele umgezogen sind. Weil Schritte über `point_id` auf
Punkte zeigen und ihre Koordinaten vor jedem Lauf von dort holen, repariert das jeden
Schritt, der den Punkt benutzt — **auch dessen Prüf-Pixel und else-Klick**, denn die
hängen seit Schema 4 ebenfalls an Punkten. Die Farbe wird beim Neusetzen mitgezogen, aber
nur wenn der Punkt schon eine hatte — sonst schliche sich ein Trigger ein, den niemand
gesetzt hat.

Kern in `import_export.py` (dort liegt das Remapping schon für den Import):
`calibrate_inventory()` rechnet Punkte, Slots, Scan-Regionen, die Fenster-Anker der
Item-Scans und die Screenshot-Regionen um. Den
Bestätigungsklick der Items und die Klicks von Bossen und Icons rechnet sie nicht um:
sie zeigen auf Punkte und holen ihre Werte von dort (`resolve_click_references()`).
Regeln:

- **Gezählt wird, was geschrieben ist.** `calibrate_inventory()` zieht
  ungeschriebene Punkte und Scans von der Bilanz ab und nennt sie unter
  `"not_written"`; wer die Zählung ausgibt, nimmt den Schlüssel vorher heraus
  und sagt, was nicht geschrieben ist. Vorher meldete das Studio „Kalibriert: 1
  Punkt“ über einem Schreibfehler, und frisch geladen stand er am alten Ort.

- **Mit `with_sequences` zieht jede nicht geladene Sequenz GANZ mit**
  (`_remap_sequence_files()` → `_remap_sequence_folder()`, derselbe Umrechner wie
  beim Import, mit denselben Schaltern). Bis zum 31.10.2026 rechnete sie dort nur
  die Screenshot-Regionen der `sequence.json` um — ein Rest aus der Zeit einer
  gemeinsamen `points.json`, die „Punkte immer" schon für alle erledigte. Seit Punkte
  und Scans im Ordner ihrer Sequenz stehen, blieb jede andere Sequenz halb verschoben
  zurück: Screenshot-Bereiche am neuen Ort, Punkte, Slots und Regionen am alten. Ein
  Ordner wird erst ganz gelesen, dann geschrieben — eine kaputte Datei darin lässt
  ihn unangetastet statt halb umgerechnet.

- **`with_slots` steht getrennt von `with_scans`.** Nach einer Reparatur dürfen die Slots
  kein zweites Mal wandern, die übrigen Scan-Regionen aber schon.
- **Der Fenster-Anker eines Item-Scans wandert nur MIT seinen Slots.** Die Laufzeit
  rechnet die Slots vom Anker (`capture_window_rect`) auf die heutige Fensterlage um
  (`_slots_in_window`) — ein Scan am Fenster folgt ihm also von selbst. Bis zum
  31.10.2026 wanderte der Anker auch ohne die Slots, und zwar mit der Voreinstellung
  des Studios (`with_slots` aus): die Laufzeit hielt die alten Slots dann für schon
  verschoben, und jeder lag um den Versatz daneben — am Bestand des Nutzers ein Scan
  mit 26 Slots am Spielfenster. Die Reparatur setzt den Anker des neu vermessenen
  Scans deshalb selbst (`_reanchor_after_repair()`: heutige Fensterlage, sonst der
  gemessene Versatz); vorher erledigte das nur die Kalibrierung danach, wenn man ihr
  Angebot annahm, und dann auch bei jedem Scan, der gar nicht vermessen war.
- **Nichts anfassen, was eine Punkt-Referenz hat.** Der Punkt ist schon umgerechnet; ein
  zweiter Durchgang über den abgeleiteten Wert verschöbe ihn doppelt. `_remap_sequence_obj`
  und `_remap_sequence_data` rechnen deshalb nur noch die Screenshot-Region; ihre
  `point_id is None`-Zweige bedienten Schritte mit Koordinate statt Punkt, die das
  Dateiformat nicht mehr kennt, und sind gegangen.
- **Die geladene Sequenz im selben Lock mitziehen**, nicht nur die Dateien — sonst schreibt
  das nächste `save_points()` den alten Stand aus dem Speicher zurück. Ihre Datei wird
  danach **nicht** ein zweites Mal über die Platte umgerechnet.
- **Vorher sichern**: `backup_before_calibration()` legt ein Export-ZIP an. Kein eigenes
  Backup-Format — der Export kann das, der Import spielt es zurück.
- `repair` übernimmt nur bei **eindeutiger Zuordnung**: gleiche Anzahl, gleiche Grösse,
  durchgängiger Versatz. Streuen die Einzelversätze, passiert nichts.

## Tastendruck in Menüs

`read_command()` aus `utils/io.py`, **nicht** `read_key()`. Das Polling für IDE-Konsolen
kennt nur die Tasten aus `_VK_MAP` (Pfeile, Enter, Escape, Ziffern) — ein getipptes `a`
fiel dort durch, und jede Taste landete auf demselben Zweig. `read_command()` schaltet die
Buchstaben für diesen einen Aufruf dazu.

Buchstaben gehören **nicht** dauerhaft in `_VK_MAP`: das gilt auch für
`interactive_select`, wo mit Pfeilen navigiert und mit Ziffern gewählt wird.

Menüs nehmen Buchstabe **und** Pfeiltaste (`_KEYS_NEXT`/`_KEYS_BACK` in
`runtime/debug.py`). Eine unbekannte Taste blättert nicht weiter, sondern bleibt stehen.

## Region-Auswahl (Scan-Editoren)
Boss-/Icon-Scan-Editor wählen ihre Scan-Region über `editors/_detection_capture.select_scan_region()` (Maus / manuelle Koordinaten / beibehalten). Die manuelle Eingabe wiederholt bei Fehleingabe statt den Editor abzubrechen; `None` = Abbruch (beim Bearbeiten bleibt die alte Region).
