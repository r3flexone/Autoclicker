"""Rauchtest Live-Run: die Karte „Letzter Item-Scan“.

Die Vertragssuite prüft, was die Laufzeit in den Laufstatus schreibt und dass
die Brücke die Vorlagenbilder anhängt. Was sie nicht sehen kann: ob die Seite
daraus wirklich Kacheln baut, ob die Bilder ankommen und ob die Karte auch in
der Zusammenfassung nach dem Lauf stehen bleibt. Der Laufstatus ist hier eine
gestellte `.run.json` — der Hauptprozess läuft im Rauchtest nicht.
"""

import json
import struct
import time
import zlib
from pathlib import Path

from ._bridge import Window, main, make_expect, sandbox


def _png(color: tuple, width: int = 8, height: int = 8) -> bytes:
    """Ein einfarbiges PNG — ohne Pillow."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))
    raw = b"".join(b"\x00" + bytes(color) * width for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def _status(active: bool) -> dict:
    now = time.time()
    last_scan = {
        "name": "Inventar", "at": now - 12, "templates": str(Path("templates").resolve()),
        "slots": 45, "recognized": 23, "clicked": 2,
        "items": [
            {"item": "Godlike Bow", "category": "Bogen", "priority": 1,
             "template": "bow.png", "slots": ["Slot 3"], "clicked": 1},
            {"item": "Diamond Ore", "category": "Ore", "priority": 2,
             "template": "ore.png", "slots": [f"Slot {i}" for i in range(10, 30)],
             "clicked": 1},
            {"item": "Old Boot", "category": "", "priority": 9,
             "template": "", "slots": ["Slot 40", "Slot 41"], "clicked": 0},
        ],
        # Drei Slots nebeneinander: einer geklickt, einer erkannt, einer leer.
        "picture": {"stamp": now, "width": 300, "height": 100, "boxes": [
            {"x": 10, "y": 20, "w": 60, "h": 60, "slot": "Slot 3",
             "item": "Godlike Bow", "clicked": True},
            {"x": 110, "y": 20, "w": 60, "h": 60, "slot": "Slot 10",
             "item": "Diamond Ore", "clicked": False},
            {"x": 210, "y": 20, "w": 60, "h": 60, "slot": "Slot 4",
             "item": "", "clicked": False}]}}
    base = {"sequence": "Farm", "start": now - 300, "cycle": 2, "cycles": 0,
            "stamp": now, "last_scan": last_scan}
    if active:
        base.update({"active": True, "block": 3, "blocks": 8,
                     "block_label": "Item-Scan 'Inventar' (all)",
                     "block_set_type": "item_scan", "block_since": now - 1})
    else:
        base.update({"active": False, "end": now, "reason": "gestoppt",
                     "elapsed_cycles": 2, "duration": 300})
    return base


def setup():
    from autoclicker.config import LAST_SCAN_IMAGE_FILE, RUN_STATUS_FILE
    from autoclicker.editors.sequence_studio.bridge import StudioBridge
    from autoclicker.models import LoopPhase, Sequence, SequenceStep
    from autoclicker.persistence import list_available_sequences, save_sequence_file, sequence_file

    sandbox("rauch_live_")
    Path("templates").mkdir()
    Path("templates/bow.png").write_bytes(_png((200, 60, 60)))
    Path("templates/ore.png").write_bytes(_png((60, 110, 230)))
    Path(LAST_SCAN_IMAGE_FILE).write_bytes(_png((40, 44, 52), 300, 100))
    seq = Sequence(name="Farm", loop_phases=[LoopPhase(name="A", steps=[
        SequenceStep(item_scan="Inventar")])])
    save_sequence_file(seq, sequence_file(seq.name))
    Path(RUN_STATUS_FILE).write_text(json.dumps(_status(True)), encoding="utf-8")
    return StudioBridge(seq, Path(dict(list_available_sequences())["Farm"]), "sequences")


def run():
    from autoclicker.config import RUN_STATUS_FILE
    b = setup()
    error = []
    expect = make_expect(error)

    with Window(b) as f:
        # **Ein fremder Lauf holt den Reiter nicht nach vorn.** Der gestellte
        # Lauf begann vor fünf Minuten, also nicht auf einen Knopf dieses
        # Fensters hin. Die Lampe geht an (der Puls der Seite hat ihn gesehen),
        # die Ansicht bleibt, und die Statuszeile sagt, was läuft.
        # Frisch geschrieben, weil ein Stand über 5 s als verwaist gilt — und
        # der aus `setup()` ist so alt, wie der Browser zum Starten brauchte.
        Path(RUN_STATUS_FILE).write_text(json.dumps(_status(True)), encoding="utf-8")
        lamp = "document.querySelector('#tab-run-lamp').classList.contains('on')"
        f.page.wait_for_function(lamp, timeout=5000)
        f.settle()
        expect(f.page.is_hidden("#view-run"), "ein fremder Lauf hat den Reiter umgeschaltet")
        expect("zu sehen im Reiter Live-Run" in f.status(),
               f"die Statuszeile sagt nicht, was läuft: {f.status()!r}")
        # Speichern meint die offene, Stoppen die laufende Sequenz — ist es
        # eine andere, trägt Stoppen ihren Namen.
        other = _status(True)
        other["sequence"] = "Raid"
        Path(RUN_STATUS_FILE).write_text(json.dumps(other), encoding="utf-8")
        f.page.wait_for_function(
            "document.querySelector('#btn-run').textContent.includes('Raid')", timeout=5000)
        expect("„Farm“ speichern" == f.page.get_attribute("#btn-save", "title"),
               "Speichern nennt die offene Sequenz nicht")
        # Reiter für alle Sequenzen machen die Auswahl blass, die übrigen nicht.
        f.tab("settings")
        expect(f.count(".seq-chip.global") == 1, "in den Einstellungen ist die Auswahl nicht blass")
        expect(f.text("#cfg-right").count("Einstellungen speichern") == 1,
               "der Speichern-Knopf der Einstellungen sagt seinen Zweck nicht")
        f.tab("editor")
        expect(f.count(".seq-chip.global") == 0, "im Editor ist die Auswahl blass")

        # **Der eigene Start holt ihn nach vorn.** Lauf vorbei, „Starten“
        # gedrückt, und der Lauf, der danach beginnt, ist der eigene.
        Path(RUN_STATUS_FILE).write_text(json.dumps(_status(False)), encoding="utf-8")
        f.page.wait_for_function("!" + lamp, timeout=5000)
        f.click("#btn-run")
        expect("A · Block 1 — Scan „Inventar“ fehlt" in f.text("#dialog-text"),
               f"Startprüfung nennt den fehlenden Scan nicht: {f.text('#dialog-text')!r}")
        f.click("#dialog-discard")
        own = _status(True)
        own["start"] = time.time()
        Path(RUN_STATUS_FILE).write_text(json.dumps(own), encoding="utf-8")
        f.page.wait_for_function("!document.querySelector('#view-run').hidden", timeout=5000)
        f.settle()
        expect(f.page.get_attribute("#btn-run", "title") == "Lauf von „Farm“ stoppen",
               "Stoppen nennt den laufenden Durchgang nicht")
        Path(RUN_STATUS_FILE).write_text(json.dumps(_status(True)), encoding="utf-8")

        f.tab("run")
        f.page.wait_for_selector(".last-scan", timeout=5000)
        text = f.text("#view-run")
        expect("LETZTER ITEM-SCAN" in text, f"die Karte fehlt: {text[:300]!r}")
        expect("45 Slots gescannt · 23 erkannt · 22 ohne Treffer · 2 geklickt" in text,
               f"die Zusammenfassung stimmt nicht: {text!r}")
        expect(f.count(".last-scan-item") == 3,
               f"3 Kacheln erwartet, da: {f.count('.last-scan-item')}")
        expect(f.count(".last-scan-item.clicked") == 2,
               f"2 geklickte erwartet, da: {f.count('.last-scan-item.clicked')}")
        # Die Bilder muessen wirklich laden, nicht nur als <img> dastehen.
        loaded = f.page.eval_on_selector_all(
            ".last-scan-item img", "els => els.map(e => e.complete && e.naturalWidth > 0)")
        expect(loaded == [True, True], f"die Vorlagenbilder laden nicht: {loaded!r}")
        # Das Bild, das der Scan gesehen hat, mit einem Rahmen je Slot.
        picture = f.page.eval_on_selector(
            ".last-scan-picture img", "e => e.complete && e.naturalWidth")
        expect(picture == 300, f"das Scan-Bild laedt nicht: {picture!r}")
        expect(f.count(".last-scan-box") == 3
               and f.count(".last-scan-box.clicked") == 1
               and f.count(".last-scan-box.empty") == 1,
               "die Rahmen stimmen nicht (3, davon 1 geklickt, 1 leer)")
        # Die Rahmen sitzen dort, wo die Slots im Bild sind — in Prozent, also
        # auch bei verkleinertem Bild.
        x = f.page.eval_on_selector(
            ".last-scan-picture", "p => Math.round("
            "p.querySelector('.last-scan-box').offsetLeft / p.offsetWidth * 300)")
        expect(x == 10, f"der erste Rahmen sitzt nicht bei x=10: {x!r}")
        expect(f.count(".last-scan-noimg") == 1, "ohne Vorlage fehlt der Platzhalter")
        expect("20× · 1 geklickt · Ore · P2" in text,
               f"die Zeile unter dem Namen stimmt nicht: {text!r}")
        f.image("live_run")
        f.click(".ux-mini-toggle")
        expect(f.count("#view-run.ux-mini") == 1 and f.count(".run-controls") == 1,
               "Mini-Monitor ohne Steuerung")
        f.click(".ux-mini-toggle")

        # **Im kleinen Fenster bleiben Pause und Stopp erreichbar.** Die
        # Steuerleiste stand unter Block, Scan und Zählern — bei 960×540 zwei
        # Bildschirmhöhen tief. Sie klebt jetzt unten an der Ansicht.
        f.page.set_viewport_size({"width": 960, "height": 510})
        f.settle()
        reach = f.page.evaluate("""() => {
          const run = document.querySelector('#view-run');
          const stop = document.querySelector('.run-controls .btn.danger');
          if (!run || !stop) return {missing: true};
          const r = stop.getBoundingClientRect();
          const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
          return {overflow: run.scrollHeight > run.clientHeight + 20,
                  inside: r.bottom <= window.innerHeight && r.top >= 0,
                  free: !!hit && stop.contains(hit)};
        }""")
        expect(reach.get("overflow"),
               f"die Ansicht scrollt bei 960×510 gar nicht — Test misst nichts: {reach}")
        expect(reach.get("inside") and reach.get("free"),
               f"Stoppen ist bei 960×510 nicht zu sehen oder verdeckt: {reach}")
        # **Wartet der Lauf am Haltepunkt, steht die Tafel oben.** Sie kam nach
        # Block, Scan und Zählern und lag bei 960×540 ausser Sicht — der Lauf
        # stand, und man sah nicht, dass er auf einen wartet.
        gate = _status(True)
        gate["manual"] = {"active": True, "breakpoint": True, "phase": "A", "block": 3,
                          "blocks": 8, "title": "Item-Scan",
                          "action": "Item-Scan 'Inventar' (all)"}
        Path(RUN_STATUS_FILE).write_text(json.dumps(gate), encoding="utf-8")
        f.page.wait_for_selector(".manual-panel", timeout=5000)
        f.settle()
        # Breiter gesetzt: unter Linux brachen die Zeilen darüber um, und die Tafel
        # rutschte 28 px unter die Leiste. Unter Windows fiel das nicht auf.
        wide = f.page.add_style_tag(content='* { font-family: Verdana, "DejaVu Sans" !important;'
                                            ' letter-spacing: .06em !important; }')
        f.settle()
        seen = f.page.evaluate("""() => {
          const p = document.querySelector('.manual-panel').getBoundingClientRect();
          const bar = document.querySelector('.run-controls').getBoundingClientRect();
          return {top: Math.round(p.top), bottom: Math.round(p.bottom),
                  bar: Math.round(bar.top)};
        }""")
        expect(seen["bottom"] <= seen["bar"],
               f"die Haltepunkt-Tafel liegt bei 960×510 unter der Steuerleiste: {seen}")
        wide.evaluate("e => e.remove()")
        # „Block überspringen“ und „Stoppen“ standen dabei doppelt da, und das
        # Überspringen der Leiste griff erst nach „Weiter“.
        shown = f.page.eval_on_selector_all("#view-run button:not([hidden])",
                                            "ks => ks.map(k => k.textContent.trim())")
        expect(shown.count("Stoppen") == 1 and "Überspringen" in shown
               and not {"Pause", "Block überspringen", "Warten überspringen"} & set(shown),
               f"am Haltepunkt stehen Knöpfe doppelt oder ohne Wirkung: {shown}")
        Path(RUN_STATUS_FILE).write_text(json.dumps(_status(True)), encoding="utf-8")
        f.page.wait_for_selector(".manual-panel", state="detached", timeout=5000)
        f.page.set_viewport_size({"width": 1500, "height": 900})
        f.settle()

        # Nach dem Ende bleibt sie in der Zusammenfassung stehen.
        Path(RUN_STATUS_FILE).write_text(json.dumps(_status(False)), encoding="utf-8")
        f.page.wait_for_selector(".lamp.done", timeout=5000)
        f.settle()
        expect(f.count(".last-scan-item") == 3,
               "nach dem Ende ist die Karte weg")
        error.extend(f.error)
    _start_questions(error, expect)
    return error


def _start_questions(error, expect):
    """Vor dem Start: leer geht nicht, eine Lücke springt dorthin, der Rest fragt nach.

    „Trotzdem starten“ stand als Knopf auch über einer fehlenden Stelle, und die
    Brücke lehnte danach ab. Eine leere Sequenz meldete „gestartet“.
    """
    from autoclicker.config import RUN_STATUS_FILE
    from autoclicker.editors.sequence_studio.bridge import StudioBridge
    from autoclicker.mailbox import discard_command, fetch_command
    from autoclicker.models import ClickPoint, LoopPhase, Sequence, SequenceStep
    from autoclicker.persistence import save_sequence_file
    Path(RUN_STATUS_FILE).unlink(missing_ok=True)
    discard_command()                   # was die Knöpfe oben abgelegt haben
    path = Path("sequences/start/sequence.json")

    def window(*steps):
        seq = Sequence(name="Start", points=[ClickPoint(5, 6, "Bank", 1, (1, 2, 3))],
                       loop_phases=[LoopPhase(name="Weg", steps=list(steps))])
        if steps:
            save_sequence_file(seq, path)
        return Window(StudioBridge(seq, path, "sequences"))

    with window() as f:
        f.tab("run")
        f.click_text("#view-run button", "Starten")
        expect(f.status().endswith("Noch keine Blöcke zum Starten.") and f.page.is_visible(".start-card"),
               f"eine leere Sequenz führt nicht dorthin, wo man anfängt: {f.status()!r}")
        expect(fetch_command() is None and not path.exists(),
               "eine leere Sequenz wurde gespeichert oder abgeschickt")
        error.extend(f.error)
    with window(SequenceStep(point_id=1), SequenceStep()) as f:
        f.tab("run")
        f.click_text("#view-run button", "Starten")
        expect(f.status().endswith("Weg · Block 2: Stelle fehlt."), f"fehlende Stelle: {f.status()!r}")
        expect(f.page.is_visible("#editor-body") and not f.page.is_visible("#veil")
               and [b["row"] for p in f.page.evaluate("S.phases") for b in p["blocks"] if b["selected"]] == [1],
               "der Start führt nicht zur Lücke")
        expect(fetch_command() is None, "trotz fehlender Stelle abgeschickt")
        error.extend(f.error)
    with window(SequenceStep(point_id=1), SequenceStep(item_scan="Weg")) as f:
        f.click("#btn-run")
        text = f.text("#dialog-text")
        expect("Scan „Weg“ fehlt" in text and "Block 2" in text, f"die Rückfrage nennt die Lücke nicht: {text!r}")
        f.image("start_rueckfrage")
        f.click("#dialog-save")
        expect(f.page.evaluate("S.block && S.block.item_scan") == "Weg" and fetch_command() is None,
               "„Dorthin“ führt nicht zum Block")
        f.click("#btn-run")
        f.click("#dialog-discard")
        expect((fetch_command() or {}).get("command") == "start", "„Trotzdem starten“ startet nicht")
        error.extend(f.error)


if __name__ == "__main__":
    main("Live-Run", run)
