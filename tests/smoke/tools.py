"""Rauchtest Werkzeuge-Reiter: prüfen, kalibrieren, Farbfrage, Klick-Runde."""

import json
import re
from pathlib import Path

from ._bridge import Window, main, make_expect, sandbox


def tools_table_source() -> str:
    """Der `TOOLS`-Block aus `app.js` — die Liste, die die Seite zeichnet."""
    # Absolut, denn `sandbox()` wechselt vorher das Arbeitsverzeichnis.
    file = (Path(__file__).resolve().parents[2]
            / "autoclicker/editors/sequence_studio/web/app.js")
    source = file.read_text(encoding="utf-8")
    start = source.index("const TOOLS = [")
    return source[start:source.index("];", start)]


def setup():
    """Ein kleiner Bestand plus die Brücke darauf — wie im Vertragstest."""
    from autoclicker.editors.sequence_studio.bridge import StudioBridge
    from autoclicker.models import (
        AutoClickerState, ClickPoint, ItemProfile, ItemScanConfig,
        LoopPhase, Sequence, SequenceStep,
    )
    from autoclicker.persistence import (
        list_available_sequences, save_sequence_file, sequence_file, save_item_scan,
    )

    sandbox("rauch_tools_")
    st = AutoClickerState()
    seq = Sequence(name="Farm", loop_phases=[LoopPhase(name="A", steps=[
        SequenceStep(point_id=1, delay_before=3.0), SequenceStep(point_id=2)])],
        points=[ClickPoint(id=1, x=100, y=100, name="Sammeln",
                           color=(10, 200, 30)),
                ClickPoint(id=2, x=900, y=600, name="Bestaetigen"),
                ClickPoint(id=3, x=400, y=300, name="Menue")])
    st.active_sequence = seq
    st.points = seq.points
    save_sequence_file(seq, sequence_file(seq.name))
    # Absichtlich unvollständig, damit die Prüfung etwas darstellt.
    save_item_scan(ItemScanConfig(
        name="Inventar", owner_sequence="Farm",
        items=[ItemProfile(name="Geist")],
    ))

    b = StudioBridge(seq, Path(dict(list_available_sequences())["Farm"]), "sequences")
    # Maus und Bildschirm gibt es hier nicht: beide werden gestellt, alles andere
    # laeuft wie im Fenster.
    b._await_position = lambda: (555, 444, "")
    b._color_at = staticmethod(lambda x, y: (200, 10, 30))
    return b


def run():
    b = setup()
    error = []
    expect = make_expect(error)

    with Window(b) as f:
        f.tab("tools")
        # **Gegen die Tabelle in der Seite gemessen, nicht gegen eine getippte
        # Zahl.** Hier stand `== 4`, als es vier Werkzeuge gab; mit dem fuenften
        # und sechsten war der Pin schlicht falsch, ohne dass jemand etwas
        # kaputtgemacht haette. Gezaehlt wird jetzt, was `TOOLS` fuehrt.
        target = len(re.findall(r'\{key: "', tools_table_source()))
        expect(f.count("#tools-left button") == target,
               f"{target} Werkzeuge erwartet (je eines aus TOOLS), "
               f"da: {f.count('#tools-left button')}")
        # **Der Sequenzname steht EINMAL.** Links stand „offene Sequenz Farm" —
        # eingebaut, als die Kopfleiste ihre Sequenz-Bedienelemente in diesem
        # Reiter noch ausblendete. Seit die Auswahl in jedem Reiter steht, stand
        # er dreimal gleichzeitig auf dem Schirm: Auswahl, links, Bezugszeile.
        expect("Farm" not in f.text("#tools-left"),
               f"der Sequenzname steht wieder doppelt links: {f.text('#tools-left')[:80]!r}")

        # **Jedes Werkzeug sagt, WORAUF es wirkt** — das ist die Regel des
        # Reiters, und „Farben analysieren" hielt sie als einziges nicht ein.
        # In der Tabelle stand dort `bezug: "bestand"`, was fuer ein Werkzeug,
        # das nur misst, schlicht falsch gewesen waere; gezeichnet wurde die
        # Zeile gar nicht, also fiel die Unwahrheit nicht auf.
        for w in re.findall(r'\{key: "([a-z]+)"', tools_table_source()):
            f.click(f".tools-nav.{w}")
            expect(f.count("#tools-middle .tools-scope") == 1,
                   f"Werkzeug '{w}' hat keine Bezugszeile")
            expect(f.count("#tools-right .heading") >= 1,
                   f"Werkzeug '{w}' hat keine Ueberschrift in der rechten Spalte")

        # **Ein ⓘ haengt an einer BESCHRIFTUNG.** `toolsInfo()` warf den Titel in
        # den Tooltip; uebrig blieb ein nackter Kreis in der Flaeche. Und der
        # Kasten trug die Klasse `info` — also die des runden ⓘ-Knopfes (13 px,
        # `flex:none`, zentriert): er erbte dessen Gestalt und sein Inhalt stand
        # mittig darueber hinaus, nach links aus dem Fenster heraus. Dieselbe
        # Falle wie einmal beim Status („Zustandsklassen bekommen ein Praefix").
        f.click(".tools-nav.check")
        compact = f.page.eval_on_selector_all(".tools-info-compact", """ns => ns.map(n => ({
          cls: n.className,
          text: (n.textContent || "").trim(),
          width: Math.round(n.getBoundingClientRect().width),
          links: Math.round(n.getBoundingClientRect().left)}))""")
        expect(compact, "kein einziger Hinweis mit ⓘ im Werkzeuge-Reiter")
        for k in compact:
            expect("info" not in k["cls"].split(),
                   f"der Hinweiskasten traegt die ⓘ-Knopfklasse: {k}")
            expect(len(k["text"]) > 3, f"Hinweis ohne sichtbaren Titel: {k}")
            expect(k["links"] >= 0, f"Hinweis laeuft links aus dem Fenster: {k}")

        # --- Aufnahme: der normale Weg ist vollständig im Studio sichtbar ---
        f.click_text("#tools-left button", "Sequenz aufnehmen")
        expect(f.count(".tools-recording-form input") == 2,
               "Name und Zyklen der Aufnahme fehlen")
        expect(f.count(".tools-recording-form textarea") == 1,
               "Notiz der Aufnahme fehlt")
        expect(f.count(".tools-recording-output") == 1,
               "rollende Live-Ausgabe der Aufnahme fehlt")
        keys_list = [z.inner_text() for z in
                  f.page.query_selector_all("#tools-middle .tools-keys .tools-key")]
        expect(len(keys_list) == 8, f"acht Aufnahme-Hotkeys erwartet, da: {keys_list}")
        expect("Aufnahme starten" in f.text("#tools-middle"), "sichtbarer Start fehlt")
        f.image("tools_recording")

        # --- Pruefen ---
        f.click_text("#tools-left button", "Bestand prüfen")
        f.click_text("#tools-middle button", "Jetzt prüfen")
        expect(f.count(".tools-finding") == 2, "zwei Befunde erwartet")
        expect("Fehler" in f.status(), f"Status nach Pruefen: {f.status()!r}")
        # **Rechts muss der BERICHT stehen, nicht irgendein Text.** Hier stand
        # `bool(text.strip())` — und „Noch nichts geprüft." ist nicht leer. Der
        # Pin war damit erfüllt, während die Spalte nie nachgezogen wurde:
        # `toolsCheck()` rief nur `toolsRenderMiddle()`. Ausgerechnet diese Spalte
        # listet, WAS geprüft wurde, und ohne sie ist „Alles in Ordnung" eine
        # Behauptung — genau die Begründung, mit der sie gebaut wurde.
        expect("Noch nichts geprüft" not in f.text("#tools-right"),
               "rechts steht nach dem Pruefen weiter „Noch nichts geprueft.“")
        expect(f.count("#tools-right .tools-checked") >= 1,
               f"rechts fehlt die Liste der geprueften Bereiche: "
               f"{f.text('#tools-right')[:80]!r}")
        f.image("tools_check")

        # --- Punkte verwalten: „sicher loeschen" muss auch loeschen koennen ---
        # `disabled: punkt.verwendungen.length` — und `el()` setzt jedes nicht
        # falsy Attribut, also auch `disabled="0"`. Ein vorhandenes
        # `disabled`-Attribut sperrt unabhaengig von seinem Wert: der Knopf war
        # bei 0 Verwendungen genauso tot wie bei 3, also immer. In einem
        # Werkzeug, das „Aufnehmen, nachmessen, umbenennen und sicher loeschen"
        # verspricht.
        f.click_text("#tools-left button", "Punkte verwalten")
        # Nicht der Sammelknopf „N ungenutzte loeschen" (der ist nie gesperrt,
        # er loescht nur, was 0x verwendet wird), sondern der des Punkts.
        locked = f.page.eval_on_selector(
            "#tools-middle button.danger:not(#tools-points-prune)", "e => e.disabled")
        expect(locked is True,
               "Punkt #1 wird verwendet — der Loeschen-Knopf muesste gesperrt sein")
        # #3 „Menue" haengt an keinem Block.
        f.page.select_option("#tools-middle select", index=2)
        f.settle()
        free = f.page.eval_on_selector("#tools-middle button.danger", "e => e.disabled")
        expect(free is False,
               "Punkt #3 wird nirgends verwendet — der Loeschen-Knopf ist trotzdem gesperrt")
        expect("nirgends verwendet" in f.text("#tools-right"),
               f"rechts fehlt die Freigabe: {f.text('#tools-right')[:80]!r}")

        # --- Farbfrage: die Stelle hat eine andere Farbe als der Punkt ---
        f.click_text("#tools-left button", "Kalibrieren")
        expect("gesamte gespeicherte Bestand" in f.text("#tools-middle"),
               "der Bezug fehlt beim Kalibrieren")
        f.click("#tools-middle .tools-ref button")
        expect(f.count(".tools-color-question") == 1, "keine Farb-Rueckfrage")
        expect(f.count(".tools-color") == 2, "beide Farben sollten dastehen")
        expect("Verschiebung" not in f.text("#tools-middle"),
               "trotz Rueckfrage schon gesetzt")
        f.image("tools_color_question")

        f.click_text(".tools-color-question button", "Trotzdem setzen")
        # Der Versatz steht als zwei Kennzahlen unter „BERECHNETER TRANSFORM",
        # nicht mehr als ein Satz „Verschiebung: …". Gemessen wird deshalb der
        # Kennzahlen-Block — der Satz war eine Formulierung, die Zahlen sind
        # die Aussage.
        metrics = f.text("#tools-middle .tools-metrics")
        expect("+455" in metrics and "+344" in metrics,
               f"Versatz falsch: {metrics!r}")
        expect(f.count("#tools-middle input[type=checkbox]") == 3, "drei Umfang-Haken")
        expect("Stellen, Auszug" in f.text("#tools-right"), "keine Vorschau rechts")
        f.image("tools_calibrate")

        f.click_text("#tools-middle button", "Umrechnen und speichern")
        expect("Kalibriert" in f.status(), f"Anwenden: {f.status()!r}")
        expect([p.x for p in b.points] == [555, 1355, 855],
               f"Punkte nicht gewandert: {[(p.id, p.x) for p in b.points]}")

        # --- Nachklicken: starten UND beenden ---
        f.click_text("#tools-left button", "Punkte nachklicken")
        expect("die offene Sequenz" in f.text("#tools-middle"), "Bezug fehlt")
        expect("Farm" in f.text("#tools-middle"), "Sequenzname fehlt")
        buttons = [k.inner_text() for k in
                   f.page.query_selector_all("#tools-middle button.btn")]
        expect(len(buttons) == 3,
               f"starten + uebernehmen + verwerfen erwartet, da: {buttons}")
        # Was mit stimmenden Punkten passiert, ist eine Wahl aus zwei Kacheln
        # (gewünscht am 13.12.2026: auch stimmende Punkte besser setzen).
        tiles = [k.inner_text() for k in
                 f.page.query_selector_all("#tools-middle .segment button")]
        expect(tiles == ["selbst bestätigen", "jeden von Hand"],
               f"Wahl fuer stimmende Punkte fehlt: {tiles}")
        # Die vier Griffe stehen als TABELLE da, nicht als Absatz - man schlaegt
        # sie mitten im Klicken nach.
        keys_list = [z.inner_text() for z in
                  f.page.query_selector_all("#tools-middle .tools-keys .tools-key")]
        expect(len(keys_list) == 4, f"vier Hotkeys erwartet, da: {keys_list}")
        expect("CTRL+ALT+J" in keys_list, f"Uebernehmen-Taste fehlt: {keys_list}")
        expect("übernimmst" in f.text("#tools-middle .tools-rule"),
               "die Regel 'nichts wird geschrieben' fehlt")
        f.click_text("#tools-middle .segment button", "jeden von Hand")
        expect(f.page.evaluate("toolsReclickByHand") is True,
               "die Kachel setzt die Wahl nicht")
        f.click_text("#tools-middle button", "Runde starten")
        expect("Farm" in f.status(), f"Start nennt die Sequenz nicht: {f.status()!r}")
        from autoclicker.mailbox import COMMAND_PATH
        sent = json.loads(Path(COMMAND_PATH).read_text(encoding="utf-8"))
        expect(sent["arguments"].get("by_hand") == "1",
               f"die Wahl kommt nicht im Befehl an: {sent}")
        expect("jedem Punkt" in f.status(), f"Start sagt die Wahl nicht: {f.status()!r}")
        # Verwerfen ist der Ausgang, der NICHTS schreibt - und er muss es sagen.
        f.click_text("#tools-middle button", "Verwerfen")
        expect("sequence.json" in f.status(), f"Verwerfen: {f.status()!r}")
        f.click_text("#tools-middle button", "Übernehmen")
        expect("bernommen" in f.status(), f"Uebernehmen: {f.status()!r}")
        f.image("tools_reclick")

        # --- Wartet die Runde auf einen, steht das oben in einem Wort ---
        # Gemeldet am 12.12.2026: mit nur „LÄUFT" wusste man nicht, ob die
        # Runde lief und an welchem Punkt sie hing.
        header = f.page.evaluate("""() => {
          const point = {id: 12, name: "Raid Menü", x: 3488, y: 201,
                         color: [126, 77, 55]};
          toolsReclickLive = {active: true, paused: false, index: 0, total: 13,
            point: Object.assign({changed: true, seen: [40, 40, 40]}, point),
            history: [], changed: 0, auto: 0};
          const out = document.getElementById("tools-reclick-output");
          toolsFillReclickOutput(out);
          const waiting = [out.querySelector(".tools-output-header").innerText,
                           (out.querySelector(".rc-changed") || {}).innerText || ""];
          toolsReclickLive = Object.assign({}, toolsReclickLive,
            {point: point, history: [{id: 1, kind: "auto", name: "Start"}], index: 1});
          toolsFillReclickOutput(out);
          const checking = out.querySelector(".tools-output-header").innerText;
          const row = out.querySelector(".rc-row .rc-target").innerText;
          toolsReclickLive = {active: false, index: 13, total: 13, history: [],
                              point: {}, reason: "alle Punkte durch", auto: 13};
          toolsFillReclickOutput(out);
          return {waiting, checking, row,
                  done: out.querySelector(".tools-output-header").innerText};
        }""")
        expect("WARTET AUF DEINEN KLICK" in header["waiting"][0].upper(),
               f"wartende Runde sagt es nicht: {header['waiting'][0]!r}")
        expect("Geändert" in header["waiting"][1] and "40, 40, 40" in header["waiting"][1],
               f"Kasten zum geänderten Punkt fehlt: {header['waiting'][1]!r}")
        expect("PRÜFT PUNKT 2" in header["checking"].upper(),
               f"prüfende Runde nennt den Punkt nicht: {header['checking']!r}")
        expect("selbst bestätigt" in header["row"],
               f"Verlauf nennt das Selbst-Bestätigen nicht: {header['row']!r}")
        expect("ALLE PUNKTE DURCH" in header["done"].upper(),
               f"Ende nennt den Grund nicht: {header['done']!r}")

        # --- Der Aufnahme-Waechter fragt erst, wenn es etwas zu finden gibt ---
        # `sequence_list()` laedt JEDE Sequenzdatei einzeln — genau deshalb
        # zieht `render()` sie nicht nach. Der langsame Zweig rief sie
        # trotzdem im Sekundentakt ab dem Druck auf „Aufnahme starten", also
        # waehrend der ganzen Aufnahme; und die dauert lange, weil der Nutzer
        # so lange im Spiel ist. Solange sie laeuft, kann die Datei aber gar
        # nicht da sein.
        counted = f.page.evaluate("""() => {
          window.__listCalls = 0;
          const original = window.ask;
          window.ask = async function (name, data) {
            if (name === "sequence_list") window.__listCalls++;
            return original(name, data);
          };
          // Aufnahme laeuft: der Waechter darf nur warten.
          toolsRecordingStarted = true;
          toolsRecordingName = "Gibt-Es-Nicht";
          toolsRecordingLive = {active: true, paused: false, count: 0, events: []};
          toolsWatchRecording();
          return true;
        }""")
        expect(counted, "der Waechter liess sich nicht anwerfen")
        f.page.wait_for_timeout(3400)
        during = f.page.evaluate("window.__listCalls")
        expect(during == 0,
               f"der Waechter fragt waehrend der laufenden Aufnahme: {during}x")
        # Endet sie, muss er sofort nachsehen — sonst faende er sie nie.
        f.page.evaluate("toolsRecordingLive = {active: false, paused: false, "
                         "count: 0, events: []}")
        f.page.wait_for_timeout(2400)
        after_that = f.page.evaluate("window.__listCalls")
        expect(after_that > 0, "nach dem Ende der Aufnahme fragt der Waechter gar nicht")
        f.page.evaluate("toolsRecordingStarted = false; ++toolsRecordingPoll; "
                         "++toolsRecordingLivePoll;")

        # --- Punkte loeschen: im Werkzeug UND in der Liste des Editors ---
        # Das Werkzeug zog die Editor-Liste nicht nach: der Punkt stand dort
        # weiter, der Ungespeichert-Punkt fehlte (dieser Reiter hat keinen
        # Speichern-Knopf), und das Loeschen sah wirkungslos aus.
        f.click_text("#tools-left button", "Punkte verwalten")
        f.page.select_option("#tools-middle select", value="3")      # „Menue", 0x
        f.settle()
        f.click("#tools-middle button.danger:not(#tools-points-prune)")
        expect("gelöscht" in f.status() and "im Editor speichern" in f.status(),
               f"Loeschen im Werkzeug sagt nicht, dass gespeichert werden muss: {f.status()!r}")
        expect(f.page.is_visible("#dirty-dot"),
               "nach dem Loeschen im Werkzeug fehlt der Ungespeichert-Punkt")
        f.tab("editor")
        listed = f.page.eval_on_selector_all("#points .point", "ns => ns.map(n => n.dataset.id)")
        expect(listed == ["1", "2"],
               f"die Editor-Liste zeigt den im Werkzeug geloeschten Punkt noch: {listed}")

        # Zurueckholen, dann direkt in der Liste loeschen — das x steht nur
        # am ungenutzten Punkt.
        f.click("#btn-undo")
        listed = f.page.eval_on_selector_all("#points .point", "ns => ns.map(n => n.dataset.id)")
        expect(listed == ["1", "2", "3"], f"STRG+Z holt den Punkt nicht zurueck: {listed}")
        expect(f.count('#points .point[data-id="3"] .point-delete') == 1,
               "am ungenutzten Punkt fehlt der Loeschen-Knopf")
        expect(f.count('#points .point[data-id="1"] .point-delete') == 0,
               "ein verwendeter Punkt darf keinen Loeschen-Knopf haben")
        # Verwendete Zeilen halten den Platz des Knopfs frei — sonst stuende der
        # Zaehler je nach Zeile an einer anderen Kante.
        edges = f.page.eval_on_selector_all(
            "#points .point .uses", "ns => ns.map(n => Math.round(n.getBoundingClientRect().right))")
        expect(len(set(edges)) == 1, f"die Zaehler stehen nicht auf einer Kante: {edges}")
        f.click('#points .point[data-id="3"] .point-delete')
        listed = f.page.eval_on_selector_all("#points .point", "ns => ns.map(n => n.dataset.id)")
        expect(listed == ["1", "2"], f"das x in der Liste loescht nicht: {listed}")
        expect("gelöscht" in f.status(), f"Loeschen in der Liste: {f.status()!r}")
        expect(f.page.is_visible("#dirty-dot"), "nach dem Loeschen fehlt der Ungespeichert-Punkt")
        expect(f.count("#points .point.highlight") == 0,
               "der Loeschen-Klick hat zugleich die Zeile hervorgehoben")
        f.image("punkte_loeschen")

        # ---------------------------------------------- Kleines Fenster
        # **Die drei Analyse-Knöpfe bleiben in ihrer Spalte.** Als `grid3`
        # liefen sie bei 960 px rechts aus dem Bild („Vollbild analysiere…“).
        f.page.set_viewport_size({"width": 960, "height": 510})
        f.tab("tools")
        f.click(".tools-nav.colors")
        spill = f.page.evaluate("""() => {
          const col = document.querySelector('#tools-middle').getBoundingClientRect();
          return [...document.querySelectorAll('#tools-middle .tools-action .btn')]
            .map(b => Math.round(b.getBoundingClientRect().right - col.right))
            .filter(d => d > 0);
        }""")
        expect(spill == [], f"Analyse-Knöpfe ragen bei 960 px aus der Spalte: {spill} px")
        # Die Werkzeugliste zeigt nur Symbol und Name — in 240 px brach jede
        # Beschreibung auf vier Zeilen, und die Hälfte der Werkzeuge lag unten.
        short = f.page.eval_on_selector_all(
            ".tools-nav-short", "ns => ns.filter(n => n.offsetParent).length")
        expect(short == 0, f"die Werkzeugliste trägt bei 960 px ihre Beschreibungen: {short}")
        f.page.set_viewport_size({"width": 1500, "height": 900})
        f.settle()

        error.extend(f.error)
    return error


if __name__ == "__main__":
    main("Werkzeuge", run)
