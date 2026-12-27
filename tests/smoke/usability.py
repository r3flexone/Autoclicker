"""Rauchtest Bedienanalyse: was am 23.11.2026 im Prüfstand auffiel, im Browser.

Jeder Block hier ist ein Befund aus der Bedienanalyse des Studios, und jeder
misst die Wirkung, nicht den Quelltext: Blöcke zählen statt Bedingungen lesen,
den Fokus ablesen statt `tabindex` suchen. Die Vertragssuite hält die Brücke
fest (`tests/contract/save_and_continue.py`); was nur die Seite tut — Tasten,
Fokus, Neuaufbau, Gestalt —, sieht nur dieser Test.
"""

import json
from pathlib import Path

from ._bridge import Window, main, make_expect, sandbox


def _sequences(names, phases=1, blocks=10):
    from autoclicker.models import ClickPoint, LoopPhase, Sequence, SequenceStep
    from autoclicker.persistence import save_sequence_file, sequence_file
    for name in names:
        save_sequence_file(Sequence(name=name, loop_phases=[
            LoopPhase(name=f"Loop {n + 1}", steps=[SequenceStep(point_id=1) for _ in range(blocks)])
            for n in range(phases)],
            points=[ClickPoint(id=1, x=10, y=20, name="Knopf", color=(200, 40, 40))]),
            sequence_file(name))


def _daily():
    """Gebaut wie die Sequenz, an der es auffiel: vier Loop-Phasen mit langen
    Namen und 26/20/14/17 Klick-Blöcken, jeder mit einer halben Sekunde davor."""
    from autoclicker.models import ClickPoint, LoopPhase, Sequence, SequenceStep
    from autoclicker.persistence import save_sequence_file, sequence_file
    phases = [("Sammeln Event", 26), ("Herstellungsevent", 20),
              ("Kampf Erfahrungsereignis", 14), ("Kampf Belohnungsereignis", 17)]
    save_sequence_file(Sequence(name="Tagwerk", loop_phases=[
        LoopPhase(name=name, steps=[SequenceStep(point_id=1 + i % 9, delay_before=0.5)
                                    for i in range(blocks)])
        for name, blocks in phases],
        points=[ClickPoint(id=i, x=4000 + 37 * i, y=400 + 91 * i, name=f"P{i}",
                           color=(32, 135, 111)) for i in range(1, 10)]),
        sequence_file("Tagwerk"))


def _bridge(name):
    from autoclicker.editors.sequence_studio.bridge import StudioBridge
    from autoclicker.persistence import list_available_sequences, load_sequence_file
    path = Path(dict(list_available_sequences())[name])
    b = StudioBridge(load_sequence_file(str(path)), path, "sequences")
    b._running = lambda: False
    return b


def _contrast(fg, bg):
    def lum(rgb):
        c = [x / 255 for x in rgb]
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    a, b = lum(fg), lum(bg)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def _rgb(text):
    return tuple(int(v) for v in text[text.index("(") + 1:text.index(")")].split(",")[:3])


def run():
    error = []
    expect = make_expect(error)

    # ------------------------------------------ Speichern & weiter mit Konflikt
    sandbox("rauch_bedienung_")
    _sequences(["Farm", "Raid", "Lang"])
    _sequences(["Sechs"], phases=6, blocks=3)
    with Window(_bridge("Farm")) as f:
        f.page.fill("#seq-info", "Notiz-Test")
        f.page.dispatch_event("#seq-info", "change")
        f.settle()
        f.page.fill("#seq-name", "Raid")
        f.page.dispatch_event("#seq-name", "change")
        f.settle()
        f.click("#btn-new")
        expect(f.page.is_visible("#dialog-save"), "„Neu“ fragt nicht nach")
        f.click("#dialog-save")
        expect(f.page.input_value("#seq-name") == "Raid",
               f"nach abgewiesenem Speichern gewechselt: {f.page.input_value('#seq-name')!r}")
        expect(f.page.input_value("#seq-info") == "Notiz-Test", "die Notiz ist weg")
        expect("existiert bereits" in f.status(), f"keine Begründung: {f.status()!r}")
        expect(not f.page.eval_on_selector("#btn-undo", "e => e.disabled"),
               "das Rückgängig ist nach dem abgewiesenen Speichern leer")
        # Korrigiert: jetzt wechselt es, genau einmal.
        f.page.fill("#seq-name", "Farm 2")
        f.page.dispatch_event("#seq-name", "change")
        f.settle()
        f.click("#btn-new")
        f.click("#dialog-save")
        expect(f.page.input_value("#seq-name").startswith("Neue Sequenz"),
               f"nach gelungenem Speichern nicht gewechselt: {f.page.input_value('#seq-name')!r}")
        saved = json.loads(Path("sequences/farm_2/sequence.json").read_text(encoding="utf-8"))
        expect(saved.get("description") == "Notiz-Test", "der Entwurf liegt nicht in seiner Datei")
        error.extend(f.error)

    # -------------------------------------------- Entf nur im Editor, Tastatur
    with Window(_bridge("Lang")) as f:
        for view in ("sequences", "run", "report", "tools", "share", "remote"):
            f.tab("editor")
            f.page.click(".card")
            f.settle()
            f.tab(view)
            f.page.focus(f'.tab[data-view="{view}"]')
            f.page.keyboard.press("Delete")
            f.page.keyboard.press("Control+d")
            f.settle()
            f.tab("editor")
            expect(f.count(".card") == 10, f"Entf/STRG+D in „{view}“ ändert die Blöcke: "
                                           f"{f.count('.card')} statt 10")
        # Im Editor wirkt Entf weiter — die Sperre gilt nur ausserhalb.
        f.page.click(".card")
        f.settle()
        f.page.keyboard.press("Delete")
        f.settle()
        expect(f.count(".card") == 9, "Entf im Editor löscht nicht mehr")
        f.page.keyboard.press("Control+z")
        f.settle()

        # Das Board ist EIN Tabstopp; Pfeile wählen, der Fokus bleibt auf der Karte.
        stops = f.page.evaluate("() => [...document.querySelectorAll('#phases .card')]"
                                ".filter(c => c.tabIndex === 0).length")
        expect(stops == 1, f"{stops} Karten im Tab-Durchlauf statt genau einer")
        f.page.evaluate("document.activeElement && document.activeElement.blur()")
        reached = False
        for _ in range(80):
            f.page.keyboard.press("Tab")
            if f.page.evaluate("() => document.activeElement.classList.contains('card')"):
                reached = True
                break
        expect(reached, "keine Blockkarte mit TAB erreichbar")
        f.page.keyboard.press("ArrowDown")
        f.settle()
        focus = f.page.evaluate("() => [document.activeElement.classList.contains('card'),"
                                " document.activeElement.classList.contains('selected'),"
                                " document.activeElement.dataset.row]")
        expect(focus[0] and focus[1], f"Pfeil ab: Fokus/Auswahl nicht auf der Karte: {focus}")
        expect(f.page.evaluate("S.selection.count") == 1, "Pfeil wählt nicht genau einen Block")
        f.page.keyboard.press("ArrowUp")
        f.settle()
        expect(f.page.evaluate("document.activeElement.dataset.row") == "0",
               "Pfeil auf führt nicht zur Karte darüber")

        # ⓘ und Punktzeilen sind erreichbar und reagieren auf ENTER.
        info = f.page.query_selector(".info")
        expect(info is not None and info.get_attribute("tabindex") == "0"
               and bool(info.get_attribute("aria-label")), "ein ⓘ ist nicht erreichbar/benannt")
        if info:
            info.focus()
            f.page.keyboard.press("Enter")
            expect(info.get_attribute("aria-expanded") == "true", "ENTER öffnet die Hilfe nicht")
        f.page.focus("#points .point")
        f.page.keyboard.press("Enter")
        f.settle()
        expect(f.page.evaluate("document.activeElement.classList.contains('point')"),
               "nach ENTER auf der Punktzeile ist der Fokus weg")
        # Alle zehn Blöcke der Testsequenz klicken Punkt #1 — genau die müssen
        # markiert sein. Hier stand eine Prüfung „mindestens null", die immer
        # bestand (Projektanalyse 23.11.2026).
        marked = f.page.evaluate("() => [...document.querySelectorAll('#phases .card.uses-point')]"
                                 ".map(c => c.dataset.row)")
        expect(sorted(marked, key=int) == [str(r) for r in range(10)],
               f"ENTER auf der Punktzeile markiert nicht genau die zehn Blöcke: {marked}")

        # Zustände für Sprachausgaben: aktiver Reiter und Live-Region.
        f.tab("report")
        expect(f.page.get_attribute('.tab[data-view="report"]', "aria-selected") == "true"
               and f.page.get_attribute('.tab[data-view="editor"]', "aria-selected") == "false",
               "der aktive Reiter steht nicht in aria-selected")
        expect(f.page.get_attribute("#status", "aria-live") == "polite",
               "die Statuszeile ist keine Live-Region")

        # Kontrast der kleinen Texte: --dim auf Grund und Panel ≥ 4,5 : 1.
        dim = f.page.evaluate("getComputedStyle(document.documentElement)"
                              ".getPropertyValue('--dim').trim()")
        rgb = tuple(int(dim[i:i + 2], 16) for i in (1, 3, 5))
        for name, bg in (("Grund", (12, 15, 20)), ("Panel", (20, 25, 33)), ("--sub", (28, 35, 51))):
            ratio = _contrast(rgb, bg)
            expect(ratio >= 4.5, f"--dim {dim} auf {name}: {ratio:.2f} : 1")
        error.extend(f.error)

    # ---------------------------------------------- Kompakt auch im grossen Fenster
    with Window(_bridge("Sechs"), 1600, 1000) as f:
        width = f.page.eval_on_selector(".phase", "e => e.getBoundingClientRect().width")
        expect(width > 200, f"bei 1600 px ist das Board schon kompakt: {width}")
        f.click("#phase-nav .density-toggle")
        width = f.page.eval_on_selector(".phase", "e => e.getBoundingClientRect().width")
        expect(width < 140, f"„Kompakt“ macht die Phasen nicht schmal: {width}")
        expect(f.count(".phase .card-body:not([hidden])") == 0 or not f.page.is_visible(".card-body"),
               "„Kompakt“ zeigt noch den Leib der Karten")
        f.click("#phase-nav .sidebar-toggle")
        error.extend(f.error)
    # **Ein neues Fenster ist ein neuer Browser.** Das echte läuft im privaten Modus,
    # `localStorage` ist beim nächsten Start leer: ein Neuladen im selben Fenster
    # sah nicht, dass die Wahl jedes Mal verloren ging.
    with Window(_bridge("Sechs"), 1600, 1000) as f:
        width = f.page.eval_on_selector(".phase", "e => e.getBoundingClientRect().width")
        expect(width < 140 and not f.page.is_visible("#editor-body > .page.left"),
               f"Kompakt oder die ausgeblendete Spalte überlebt keinen Neustart: {width}")
        f.click("#phase-nav .sidebar-toggle")
        f.click("#phase-nav .density-toggle")
        width = f.page.eval_on_selector(".phase", "e => e.getBoundingClientRect().width")
        expect(width > 200, f"„Details“ führt nicht zurück: {width}")
        f.page.set_viewport_size({"width": 1200, "height": 800})
        f.settle()
        expect(not f.page.is_visible(".density-toggle"),
               "unter 1400 px steht der Knopf, obwohl das Board ohnehin kompakt ist")
        error.extend(f.error)

    # ------------------------------------------ Standardfenster: vier Phasen ganz
    # **Design vom 06.12.2026 („Mehr Dichte“).** Im Standardfenster (1600 ×
    # 1000, im Fenster 1584 × 961) war die dritte Phase angeschnitten und die
    # vierte nicht zu sehen; ein Phasenkopf war rund 130 px hoch, eine Karte
    # rund 90, und je Phase standen sieben Blöcke im Bild.
    _daily()
    with Window(_bridge("Tagwerk"), 1584, 961) as f:
        m = f.page.evaluate("""() => {
          const r = (e) => e.getBoundingClientRect();
          const board = document.getElementById('board'), box = r(board);
          const right = box.left + board.clientWidth, bottom = box.top + board.clientHeight;
          const phases = [...document.querySelectorAll('#phases > .phase[data-phase]')];
          const nav = document.getElementById('phase-nav');
          return {
            phases: phases.length,
            inside: phases.filter(p => r(p).left >= box.left - 1
                                       && r(p).right <= right + 1).length,
            heads: phases.map(p => { const h = p.querySelector('.phase-header');
              return [Math.round(r(h).height),
                      Math.round(Math.abs(r(h.querySelector('.phase-name')).top
                                          - r(h.querySelector('.phase-count')).top))]; }),
            seen: phases.map(p => [...p.querySelectorAll('.card')]
                                     .filter(c => r(c).bottom <= bottom + 1).length),
            navFits: nav.scrollWidth <= nav.clientWidth + 1,
            edge: !document.getElementById('board-edge-right').hidden,
          };
        }""")
        expect(m["phases"] == 4 and m["inside"] == 4,
               f"bei 1584 × 961 liegen nicht alle vier Phasen ganz im Board: {m}")
        # Eine Zeile: Name und Blockzahl auf derselben Höhe, der Kopf niedrig.
        expect(all(height < 44 and offset < 4 for height, offset in m["heads"]),
               f"ein Phasenkopf ist höher als eine Zeile [Höhe, Versatz]: {m['heads']}")
        expect(min(m["seen"]) >= 12, f"zu wenige Blöcke je Phase im Bild: {m['seen']}")
        expect(m["navFits"], "die Phasenleiste läuft bei 1584 px über")
        # Die Randmarke sagt „da liegen noch Phasen“ — hinter der vierten steht
        # nur noch „+ Phase“, und ihretwegen verdeckte sie deren Blockzahl.
        expect(not m["edge"], "die Randmarke steht, obwohl keine Phase ausser Sicht liegt")
        # **Mit breiterer Schrift auch** — so sieht die Seite unter Linux aus. Ohne
        # `contain:inline-size` an der Phase zog der Kartentext jede Phase auf
        # 229 px, und die CI fand drei statt vier Phasen im Board.
        f.page.add_style_tag(content="*{font-family:Verdana !important;"
                                     "letter-spacing:.4px}")
        f.page.wait_for_timeout(100)   # Neuberechnung nach dem Stil, kein Brücken-Aufruf
        wide = f.page.evaluate("""() => {
          const r = (e) => e.getBoundingClientRect();
          const board = document.getElementById('board'), box = r(board);
          const right = box.left + board.clientWidth;
          return [...document.querySelectorAll('#phases > .phase[data-phase]')]
            .filter(p => r(p).left >= box.left - 1 && r(p).right <= right + 1).length;
        }""")
        expect(wide == 4, f"mit breiterer Schrift liegen nur {wide} von 4 Phasen im Board")
        # Umbenannt wird im Phasen-Menü, und der Kopf zeigt den neuen Namen.
        f.page.click(".phase-header.loop")
        f.settle()
        f.page.fill("#inspector .phase-props input", "Erntezeit")
        f.page.dispatch_event("#inspector .phase-props input", "change")
        f.settle()
        expect("Erntezeit" in f.text(".phase-header.loop"),
               f"der Name aus dem Phasen-Menü kommt im Kopf nicht an: "
               f"{f.text('.phase-header.loop')!r}")
        # Der Kopf ist ein Knopf, auch für die Tastatur: ENTER öffnet das Menü.
        f.page.locator(".phase-header.loop").nth(1).focus()
        f.page.keyboard.press("Enter")
        f.settle()
        expect("HERSTELLUNGSEVENT" in f.text("#insp-title"),
               f"ENTER auf dem Phasenkopf öffnet nicht sein Menü: {f.text('#insp-title')!r}")
        expect(f.page.evaluate("""() => {
          const rect = id => document.getElementById(id).getBoundingClientRect();
          const title=rect("insp-title"), copy=rect("btn-block-copy");
          return title.right <= copy.left || title.bottom <= copy.top;
        }"""), "Langer Phasenname überlagert Duplizieren")
        f.image("bedienung_standardfenster")
        error.extend(f.error)

    # ------------------------------------- Breite Fenster: Phasen nutzen die Breite
    # **Nachtrag vom 06.12.2026: 4K und Ultrawide im Vollbild.** Mit festen
    # 210 px blieben bei 3440 px zwei Drittel des Boards leer. Die Phasen teilen
    # sich jetzt die Breite (210 bis 480 px); erst wenn mehr da sind, als bei
    # 210 px passen, wird gescrollt. Gemessen an beiden Enden.
    lanes = """() => {
      const r = (e) => e.getBoundingClientRect();
      const board = document.getElementById('board'), box = r(board);
      const phases = [...document.querySelectorAll('#phases > .phase[data-phase]')];
      const widths = phases.map(p => Math.round(r(p).width));
      return {
        board: board.clientWidth, widths,
        span: phases.length ? Math.round(r(phases[phases.length - 1]).right - r(phases[0]).left) : 0,
        inside: phases.filter(p => r(p).left >= box.left - 1
                                   && r(p).right <= box.left + board.clientWidth + 1).length,
        scrolls: board.scrollWidth > board.clientWidth + 1,
        heads: phases.map(p => Math.round(r(p.querySelector('.phase-header')).height)),
        cut: [...document.querySelectorAll('.phase-nav-chip .p-label')]
               .filter(l => l.scrollWidth > l.clientWidth + 1).map(l => l.textContent),
        edge: !document.getElementById('board-edge-right').hidden,
      };
    }"""
    _sequences(["Viele"], phases=7, blocks=3)
    # Ultrawide (3440 × 1440, Fenster maximiert) und 4K bei 150 % (2560 × 1440).
    for width, height, share in ((3440, 1361, 0.6), (2560, 1361, 0.8)):
        with Window(_bridge("Tagwerk"), width, height) as f:
            m = f.page.evaluate(lanes)
            expect(len(m["widths"]) == 4 and m["inside"] == 4,
                   f"bei {width} px liegen nicht alle vier Phasen ganz im Board: {m}")
            expect(max(m["widths"]) - min(m["widths"]) <= 1,
                   f"bei {width} px sind die Phasen verschieden breit: {m['widths']}")
            expect(min(m["widths"]) > 260 and max(m["widths"]) <= 480,
                   f"bei {width} px wachsen die Phasen nicht mit (210 bis 480): {m['widths']}")
            expect(m["span"] >= share * m["board"],
                   f"bei {width} px nutzen die Phasen {m['span']} von {m['board']} px Board")
            expect(all(h < 44 for h in m["heads"]),
                   f"bei {width} px ist ein Phasenkopf höher als eine Zeile: {m['heads']}")
            expect(not m["cut"], f"bei {width} px sind Namen in der Phasenleiste gekürzt: {m['cut']}")
            if width == 3440:
                f.image("bedienung_ultrawide")
                # Kompakt ist die Wahl „möglichst viele Phasen“ — die wächst nicht mit.
                f.click("#phase-nav .density-toggle")
                compact = f.page.evaluate(lanes)["widths"]
                expect(compact and all(w == 128 for w in compact),
                       f"kompakt wachsen die Phasen bei {width} px mit: {compact}")
                f.click("#phase-nav .density-toggle")
            error.extend(f.error)
    # Das andere Ende: mehr Phasen, als bei 210 px ins Standardfenster passen.
    # Dann wird nicht gestaucht, sondern gescrollt, und die Randmarke sagt es.
    with Window(_bridge("Viele"), 1584, 961) as f:
        m = f.page.evaluate(lanes)
        expect(len(m["widths"]) == 7 and all(w == 210 for w in m["widths"]),
               f"sieben Phasen im Standardfenster sind nicht je 210 px: {m['widths']}")
        expect(m["scrolls"] and m["edge"],
               f"bei sieben Phasen scrollt das Board nicht oder die Randmarke fehlt: {m}")
        error.extend(f.error)

    # ---------------------------------------- Teilen: getippter Name bleibt stehen
    with Window(_bridge("Raid")) as f:
        f.tab("share")
        f.page.fill("#share-name", "abendrunde")
        f.click_text("#share-export button", "Nur die offene")
        expect(f.page.input_value("#share-name") == "abendrunde",
               f"der getippte Name ist weg: {f.page.input_value('#share-name')!r}")
        f.click_text("#share-export button", "Exportieren")
        expect(Path("exports/abendrunde.zip").exists(), f"abendrunde.zip fehlt: {f.status()!r}")
        buttons = f.page.evaluate("() => [...document.querySelectorAll('#share-middle button')]"
                                  ".map(b => b.innerText.trim())")
        expect("Vorschau öffnen" in buttons and "einlesen" not in buttons,
               f"die Bündelliste heisst noch „einlesen“: {buttons}")
        f.click_text("#share-middle button", "Vorschau öffnen")
        buttons = f.page.evaluate("() => [...document.querySelectorAll('#share-import button')]"
                                  ".map(b => b.innerText.trim())")
        expect("Jetzt importieren" in buttons, f"der Import heisst nicht „Jetzt importieren“: {buttons}")
        error.extend(f.error)

    # -------------------------------------------- Fernstart bei 960 px untereinander
    with Window(_bridge("Raid"), 960, 510) as f:
        f.tab("remote")
        width = f.page.eval_on_selector("#rem-word-add input", "e => e.getBoundingClientRect().width")
        expect(width >= 150, f"das Wort-Feld ist bei 960 px nur {width:.0f} px breit")
        error.extend(f.error)

    # ------------------------------------------- Scans: Hinweis passt zu 0 Slots
    from ._image import inventory_image, mock_screen
    from autoclicker.editors.sequence_studio.bridge import StudioBridge
    from autoclicker.models import Sequence
    image, corners = inventory_image()
    mock_screen(image)
    b = StudioBridge(Sequence(name="Rauch"), Path("sequences/rauch/sequence.json"), "sequences")
    b._running = lambda: False
    b.scan_new({"name": "Inventar"})
    b.scan_screenshot()
    with Window(b, 960, 510) as f:
        f.tab("scans")
        state = f.text("#scan-tool-state")
        expect("Slot anklicken" not in state and "Noch keine Slots" in state,
               f"bei 0 Slots fordert die Leiste zum Anklicken auf: {state!r}")
        hint = f.text("#view-scans")
        expect("Zuerst links die Slots festlegen" in hint, "der Item-Hinweis setzt bei 0 Slots einen Slot voraus")
        sx, sy = corners[0]
        b.scan_mode_set({"mode": "slot"})
        b.scan_click({"x": sx, "y": sy})
        b.scan_click({"x": sx + 62, "y": sy + 60})
        b.scan_mode_set({"mode": "choice"})
        # Die Seite holt den Stand neu — der Slot entstand über die Brücke.
        f.page.evaluate("(async () => { await callScan('scan_data'); renderScans(); })()")
        f.settle()
        state = f.text("#scan-tool-state")
        expect("Slot anklicken" in state, f"mit einem Slot fehlt die Anweisung: {state!r}")
        error.extend(f.error)
    return error


if __name__ == "__main__":
    main("Bedienung", run)
