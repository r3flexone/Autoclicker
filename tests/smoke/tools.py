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


def picture(color, spot):
    """Ein Ausschnitt, wie ihn die Runde aufnimmt: 480x270 mit eingezeichnetem Zeiger."""
    from autoclicker.editors._round_shots import annotate
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (480, 270), color)
    draw = ImageDraw.Draw(img)
    draw.rectangle((150, 90, 330, 180), fill=(126, 77, 55), outline=(230, 200, 120), width=3)
    return annotate(img, (0, 0, 480, 270), spot, (170, 110))


def check_reclick_live(f, expect):
    """Der Stand einer laufenden Runde: vier Zustände, Bilder, Verlauf.

    Gewünscht am 16.12.2026: auf einen Blick sehen, ob der Lauf normal läuft
    oder man reagieren darf, und vorher/nachher neben dem Punkt.
    """
    try:
        import PIL  # noqa: F401
        with_pictures = True
    except ImportError:
        with_pictures = False
    from autoclicker.config import RECLICK_SHOTS_DIR
    folder = Path(RECLICK_SHOTS_DIR)
    if with_pictures:
        folder.mkdir(exist_ok=True)
        picture((44, 52, 66), (240, 135)).save(folder / "1-001-12-before.png")
        picture((30, 70, 50), (240, 135)).save(folder / "1-002-12-after.png")
        for number, color, shift in ((3, (251, 113, 133), 0), (4, (74, 222, 128), 14)):
            inventory(color, shift).save(folder / f"1-00{number}-scan.png")
    shots = ({"before": "1-001-12-before.png", "after": "1-002-12-after.png"}
             if with_pictures else {})
    point = {"id": 12, "name": "Raid Menü", "x": 3488, "y": 201, "color": [126, 77, 55]}
    base = {"active": True, "paused": False, "index": 2, "total": 13, "react": 2,
            "name": "Farm", "point": point, "changed": 1, "auto": 1, "others": 2, "history": [
                {"id": 1, "kind": "auto", "name": "Start", "shots": {}},
                {"id": 12, "kind": "placed", "name": "Raid Menü",
                 "old": [3418, 176], "new": [3488, 201], "shots": shots}]}
    # Der echte Poll überschriebe den gestellten Stand sofort wieder.
    f.page.evaluate("toolsReclickPoll++")

    def show(**changes):
        f.page.evaluate("""(d) => {
          if (d.rest) d.until = Date.now() / 1000 + d.rest;
          toolsReclickLive = d;
          toolsFillReclickOutput(document.getElementById("tools-reclick-output"));
        }""", {**base, **changes})
        f.settle()
        panel = f.page.query_selector("#tools-reclick-output .rc-state")
        return (panel.get_attribute("class"), panel.inner_text()) if panel else ("", "")

    cls, text = show(phase="react", rest=2)
    expect("react" in cls and "Jetzt reagieren" in text and "noch" in text,
           f"Reagierphase nicht erkennbar: {cls!r} {text!r}")
    expect(f.page.query_selector(".rc-count-fill") is not None, "der Countdown-Balken fehlt")
    if with_pictures:
        sizes = f.page.evaluate("""() => [...document.querySelectorAll(".rc-shots img")]
          .map((i) => [i.naturalWidth, Math.round(i.getBoundingClientRect().width)])""")
        expect(len(sizes) == 2 and all(n == 480 and w > 150 for n, w in sizes),
               f"Vorher/Nachher nicht (gross genug) zu sehen: {sizes}")
    # An 16:9 gemessen, nicht am breiten Schirm: was man während der Runde
    # braucht, muss ohne Scrollen dastehen.
    asked = {"point": {**point, "changed": True, "seen": [40, 40, 40]}}
    for width, height in ((960, 540), (1280, 720)):
        f.page.set_viewport_size({"width": width, "height": height})
        # „ask" hat den längsten Text, schiebt die Bilder also am weitesten.
        for phase, extra in (("ask", asked), ("react", {"rest": 2})):
            show(phase=phase, **extra)
            bottom, edge = f.page.evaluate("""() => [
              document.querySelector('.rc-shots').getBoundingClientRect().bottom,
              document.getElementById('tools-middle').getBoundingClientRect().bottom]""")
            expect(bottom <= edge,
                   f"{phase}: Bilder bei {width}x{height} ausserhalb: {bottom} > {edge}")
            f.image(f"tools_reclick_{phase}_{width}")
    colors = set()
    for phase, word in (("wait", "Läuft"), ("react", "Jetzt reagieren"),
                        ("place", "Countdown angehalten"), ("ask", "Wartet auf deinen Klick")):
        cls, text = show(phase=phase, rest=None if phase in ("place", "ask") else 2,
                         point={**point, "changed": phase == "ask", "seen": [40, 40, 40]})
        expect(word in text, f"Zustand {phase}: {text!r}")
        colors.add(f.page.evaluate(
            "getComputedStyle(document.querySelector('.rc-state')).borderColor"))
        f.image(f"tools_reclick_{phase}")
    expect(len(colors) == 4, f"vier Zustände, aber nur {len(colors)} Farben")
    expect("Geändert" in text and "40, 40, 40" in text, f"geänderter Punkt: {text!r}")
    expect("ESC" in text, f"der Ausweg fehlt: {text!r}")

    # „Klick fehlt“: eigener Zustand, und die beiden Griffe stehen nur jetzt da.
    cls, text = show(phase="add")
    expect("Klick den neuen Knopf" in text and "vor" in text, f"Einfügen: {text!r}")
    visible = f.page.evaluate("""() => [...document.querySelectorAll(".rc-actions .btn")]
      .filter((b) => b.offsetWidth).map((b) => b.textContent)""")
    expect("Klick fehlt" in visible and "Klick weg" in visible
           and not any("starten" in t for t in visible), f"Knöpfe der Runde: {visible}")
    show(phase="wait", added=1, removed=1, history=[
        {"id": 14, "kind": "added", "name": "P14", "where": "Raid, vor „Start“", "shots": shots},
        {"id": 12, "kind": "removed", "name": "Raid Menü", "where": "Raid",
         "shots": {"before": shots["before"]} if shots else {}}])
    rows = f.text(".rc-view")
    expect("neuer Klick" in rows and "vor „Start“" in rows and "Klick entfernt" in rows,
           f"Umbau im Verlauf: {rows!r}")
    expect("wird nicht mehr geklickt" in f.text(".rc-shots") or not shots,
           "der entfernte Klick sagt nicht, warum das Nachher fehlt")
    f.image("tools_reclick_umbau")
    show(phase="ask", **asked)

    # Ein älterer Punkt zeigt auf Klick seine eigenen Bilder.
    f.page.query_selector_all(".rc-row")[1].click()
    f.settle()
    expect("Start" in f.text(".rc-shots-head"), "Verlauf wählt den Punkt nicht")
    f.page.query_selector_all(".rc-row")[0].click()
    f.settle()
    if with_pictures:
        f.page.click(".rc-shot-open")
        f.settle()
        large = f.page.evaluate(
            "document.querySelector('.rc-large img').getBoundingClientRect().width")
        expect(large > 400, f"vergrössert ist das Bild nur {large} px breit")
        f.image("tools_reclick_large")
        f.page.keyboard.press("Escape")
        expect(f.page.query_selector(".rc-large") is None, "ESC schliesst das grosse Bild nicht")

    show(active=False, index=13, point={}, reason="alle Punkte durch", auto=12, applied=True,
         added=1, removed=2)
    expect("1 Klick neu" in f.text("#tools-reclick-output")
           and "2 Klicks entfernt" in f.text("#tools-reclick-output"),
           "das Ende zählt neue und entfernte Klicks nicht")
    expect("ALLE PUNKTE DURCH" in f.text(".tools-output-header").upper(),
           "Ende nennt den Grund nicht")
    expect("gespeichert" in f.text("#tools-reclick-output"), "Ende sagt nicht, ob gespeichert")
    f.image("tools_reclick_ende")
    f.page.set_viewport_size({"width": 1480, "height": 900})


def inventory(color, shift):
    """Ein Inventar wie im Spiel: 13×2 Slots, so breit wie ein echter Scan."""
    from PIL import Image, ImageDraw
    image = Image.new("RGB", (1060, 200), (24, 28, 38))
    draw = ImageDraw.Draw(image)
    for index in range(26):
        x, y = 24 + index % 13 * 78, 24 + index // 13 * 92
        draw.rectangle((x, y, x + 61, y + 56), fill=(30, 127, 106))
        draw.rectangle((x + 14 - shift, y + 14 - shift, x + 75 - shift, y + 70 - shift),
                       outline=color, width=2)
    return image


def check_reclick_review(f, expect):
    """Die Liste vor dem Speichern: abwählen, Wartezeit ändern, übernehmen."""
    from autoclicker.config import RECLICK_SHOTS_DIR
    from autoclicker.editors.reclick import RECLICK_STATUS_FILE
    from autoclicker.mailbox import COMMAND_PATH
    import time
    with_pictures = (Path(RECLICK_SHOTS_DIR) / "1-001-12-before.png").exists()
    before, after = (({"before": "1-001-12-before.png"}, {"after": "1-002-12-after.png"})
                     if with_pictures else ({}, {}))
    rows = [
        {"key": "point-12", "kind": "moved", "id": 12, "name": "Raid Menü",
         "text": "(3418, 176) → (3488, 201)", "color": [[126, 77, 55], [40, 120, 90]],
         "shots": {**before, **after}},
        {"key": "color-3", "kind": "color", "id": 3, "name": "Abrechnung mit den Göttern",
         "text": "neue Farbe, Stelle bleibt", "color": [[20, 20, 20], [200, 180, 60]],
         "shots": {**before, **after}},
        {"key": "step-0", "kind": "added", "id": 14, "name": "P14", "delay": 2.0,
         "text": "neuer Klick · Raid, vor „Start“", "shots": {**before, **after}},
        {"key": "step-1", "kind": "removed", "id": 7, "name": "Bestätigen",
         "text": "Klick entfernt · Raid", "shots": before},
        {"key": "scan-0", "kind": "slots", "id": None, "name": "raid_scan",
         "text": "Slots waren verschoben und sind neu ausgerichtet: 14 statt 13 je Reihe, "
                 "Abstand 76 statt 79 px.",
         "shots": {"before": "1-003-scan.png", "after": "1-004-scan.png"}
                  if with_pictures else {}}]
    stamp = {"active": False, "paused": False, "point": {}, "phase": "", "index": 13,
             "total": 13, "name": "Farm", "history": [], "reason": "Lauf durch",
             "applied": False, "review": rows, "note": ""}

    def put(**changes):
        Path(RECLICK_STATUS_FILE).write_text(
            json.dumps({**stamp, **changes, "stamp": time.time()}), encoding="utf-8")

    def sent():
        return json.loads(Path(COMMAND_PATH).read_text(encoding="utf-8"))["arguments"]

    put()
    f.page.evaluate("toolsStartReclickLive()")
    f.page.wait_for_selector(".rc-item")
    f.settle()
    expect(len(f.page.query_selector_all(".rc-item")) == 5, "die Liste ist nicht vollständig")
    expect("Noch nichts gespeichert" in f.text(".rc-review"),
           "die Liste sagt nicht, dass nichts gespeichert ist")
    visible = f.page.evaluate("""() => [...document.querySelectorAll(".rc-actions .btn")]
      .filter((b) => b.offsetWidth).map((b) => b.textContent)""")
    expect(visible == ["Übernehmen", "Verwerfen"], f"Knöpfe der Liste: {visible}")
    for width, height in ((960, 540), (1280, 720), (1480, 900)):
        f.page.set_viewport_size({"width": width, "height": height})
        f.settle()
        wide = f.page.evaluate("""() => [...document.querySelectorAll('.rc-item *')]
          .filter((n) => n.scrollWidth > n.clientWidth + 1 && n.clientWidth
                         && getComputedStyle(n).display !== 'inline'
                         && n.tagName !== 'INPUT')
          .map((n) => n.className)""")
        expect(not wide, f"bei {width}x{height} läuft über: {wide}")
        f.image(f"tools_reclick_liste_{width}")
    f.page.eval_on_selector(".rc-item-scan", "n => n.scrollIntoView({block: 'end'})")
    f.settle()
    f.image("tools_reclick_liste_scan")
    if with_pictures:
        f.page.click(".rc-strip .rc-shot-open")
        f.settle()
        f.image("tools_reclick_scan_gross")
        f.page.keyboard.press("Escape")
    # Was man abwählt, muss den nächsten Blick in die Datei überleben.
    f.page.click(".rc-item:nth-of-type(2) input[type=checkbox]")
    field = f.page.query_selector(".rc-item-delay input")
    expect(field.input_value() == "2", f"Wartezeit: {field.input_value()!r}")
    field.fill("3,5")
    put(note="Speichern hat nicht geklappt — noch einmal versuchen.")
    f.page.wait_for_selector(".rc-note")
    f.settle()
    boxes = f.page.evaluate(
        "() => [...document.querySelectorAll('.rc-item input[type=checkbox]')].map((b) => b.checked)")
    expect(boxes == [False, True, True, True, True], f"abgewählt blieb nicht abgewählt: {boxes}")
    expect(f.page.query_selector(".rc-item-delay input").input_value() == "3,5",
           "die geänderte Wartezeit ging verloren")
    f.image("tools_reclick_liste_fehler")
    f.click_text("#tools-middle button", "Übernehmen")
    expect(sent().get("off") == ["point-12"] and sent().get("delays") == {"step-0": 3.5},
           f"übernommen würde: {sent()}")
    put(review=[], applied=True, changed=0, recolored=1, added=1, removed=1)
    f.page.wait_for_selector(".rc-view:not(.review)")
    f.settle()
    f.page.wait_for_function(
        "() => document.getElementById('status').textContent.includes('gespeichert')")
    expect("1 Farbe erneuert" in f.text("#tools-reclick-output"), "die Endzahlen fehlen")
    f.page.evaluate("toolsReclickPoll++")


def check_reclick_scans(f, expect):
    """Ein Item-Scan findet nichts: Meldung im Lauf, danach Grund, Bild, Sprung."""
    from autoclicker.config import RECLICK_SHOTS_DIR
    from autoclicker.editors.reclick import RECLICK_STATUS_FILE
    import time
    shots = ({"before": "1-003-scan.png"}
             if (Path(RECLICK_SHOTS_DIR) / "1-003-scan.png").exists() else {})
    problem = {"kind": "problem", "name": "Inventar",
               "text": "„Godlike Bow“ in Slot 4 knapp nicht erkannt: 86%, verlangt sind 90%. "
                       "Das Item neu lernen oder die Schwelle senken."}
    note = {"kind": "hint", "name": "Inventar",
            "text": "3 Slot(s) belegt, aber kein Item dieses Scans dabei."}
    stamp = {"active": True, "paused": False, "phase": "", "index": 4, "total": 13,
             "name": "Farm", "point": {}, "history": [], "reason": "", "applied": False,
             "review": [], "note": "", "slots": 0, "scans": [note]}

    def put(**changes):
        Path(RECLICK_STATUS_FILE).write_text(
            json.dumps({**stamp, **changes, "stamp": time.time()}), encoding="utf-8")

    def buttons():
        return f.page.evaluate("""() => [...document.querySelectorAll(".rc-actions .btn")]
          .filter((b) => b.offsetWidth).map((b) => b.textContent)""")

    put()
    f.page.evaluate("toolsStartReclickLive()")
    f.page.wait_for_selector(".rc-scan")
    expect("kein Item dieses Scans" in f.text(".rc-scans"),
           "während des Laufs fehlt die Meldung zum Scan")
    f.image("tools_reclick_scan_lauf")
    put(active=False, reason="Lauf beendet (Scan „Inventar“ braucht dich)",
        scans=[note, problem],
        review=[{"key": "scan-1", "id": None, "shots": shots, **problem},
                {"key": "scan-0", "id": None, "shots": {}, **note}])
    f.page.wait_for_selector(".rc-item-open")
    f.settle()
    expect(buttons() == ["Runde starten", "Schliessen"],
           f"ohne Änderungen gibt es nichts zu übernehmen: {buttons()}")
    expect(f.count(".rc-item input") == 0, "ein Grund ist nichts zum Anhaken")
    expect(f.count(".rc-item-open") == 1, "nur das Problem führt zum Scan, der Hinweis nicht")
    for width, height in ((960, 540), (1280, 720), (1480, 900)):
        f.page.set_viewport_size({"width": width, "height": height})
        f.settle()
        f.image(f"tools_reclick_scan_{width}")
    f.click_text(".rc-item button", "Scan öffnen")
    expect(f.page.evaluate("() => view") == "scans", "der Knopf führt nicht in den Scans-Reiter")
    expect(f.page.evaluate("() => SC && SC.open") == "Inventar",
           "geöffnet ist nicht der betroffene Scan")
    f.tab("tools")
    f.page.evaluate("toolsReclickPoll++")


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
        expect("alle gespeicherten Sequenzen und Scans" in f.text("#tools-middle"),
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
                   f.page.query_selector_all("#tools-middle button.btn") if k.is_visible()]
        expect(len(buttons) == 1,
               f"ohne Runde gibt es nur „starten“, da: {buttons}")
        # Die Griffe stehen als TABELLE da, nicht als Absatz - man schlaegt
        # sie mitten im Klicken nach.
        keys_list = [z.inner_text() for z in
                  f.page.query_selector_all("#tools-middle .tools-keys .tools-key")]
        expect(len(keys_list) == 7 and keys_list[0] == "ESC",
               f"ESC und sechs Hotkeys erwartet, da: {keys_list}")
        expect("CTRL+ALT+J" in keys_list, f"Uebernehmen-Taste fehlt: {keys_list}")
        expect("übernimmst" in f.text("#tools-middle .tools-rule"),
               "die Regel 'nichts wird geschrieben' fehlt")
        f.click_text("#tools-middle button", "Runde starten")
        expect("Farm" in f.status(), f"Start nennt die Sequenz nicht: {f.status()!r}")
        from autoclicker.mailbox import COMMAND_PATH
        sent = json.loads(Path(COMMAND_PATH).read_text(encoding="utf-8"))
        expect(sent["command"] == "reclick" and sent["arguments"].get("file"),
               f"der Befehl kommt nicht an: {sent}")
        f.image("tools_reclick")

        check_reclick_live(f, expect)
        check_reclick_review(f, expect)
        check_reclick_scans(f, expect)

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
