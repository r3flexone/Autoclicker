"""Rauchtest Markt-Reiter: Zusammenfassung der Marktanalyse im Fenster.

Die Vertragssuite ruft `market_data()` direkt auf — also genau so, wie die Seite
es *nicht* tut. Was sie nicht sehen kann: ob der Reiter aufgeht, ob die Kacheln
und das Balkendiagramm gezeichnet werden, ob ein Klick auf eine Zeile den
Verlauf rechts austauscht, und ob ein Leerzustand den Start anbietet.
Gestartet wird die Analyse hier nicht — das wäre ein echter Netzzugriff.
"""

import json
from pathlib import Path

from ._bridge import Window, main, make_expect, sandbox


def _row(date, place, item, gear, standard=None, potion=None, sold_to="Spieler"):
    return {"date": date, "place": place, "item": item, "gear": gear,
            "standard": standard, "potion": potion,
            "with_potion": gear + potion if potion is not None else None,
            "sold_to": sold_to}


def setup(with_file=True):
    from autoclicker.editors.sequence_studio.bridge import StudioBridge
    from autoclicker.editors.sequence_studio.bridge_market import MARKET_SUMMARY_FILE
    from autoclicker.models import ClickPoint, LoopPhase, Sequence, SequenceStep

    sandbox("rauch_markt_")
    seq = Sequence(name="Farm", loop_phases=[LoopPhase(name="A", steps=[
        SequenceStep(point_id=1)])], points=[ClickPoint(id=1, x=100, y=100, name="A")])
    if with_file:
        now = "2026-12-02 20:25"
        top = [_row(now, 1, "cooked_anglerfish", 288872, 112660, 8502),
               _row(now, 2, "oak", 239043, 93227, 11053),
               _row(now, 3, "titanium_platebody", 190390, 76809, 6258, "NPC-Vendor")]
        history = top + [_row("2026-10-04 02:07", 1, "oak", 319845),
                         _row("2026-09-13 10:43", 1, "oak", 356880)]
        path = Path(MARKET_SUMMARY_FILE)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"created": now, "top": top, "history": history}),
                        encoding="utf-8")
    return StudioBridge(seq, Path("sequences/farm/sequence.json"), "sequences")


def run():
    error = []
    expect = make_expect(error)

    with Window(setup()) as f:
        f.tab("market")

        expect(f.count("#mkt-middle .mkt-tile") == 4,
               f"4 Kacheln erwartet, da: {f.count('#mkt-middle .mkt-tile')}")
        middle = f.text("#mkt-middle")
        expect("288.872" in middle and "Grösster Trank-Bonus" in middle,
               f"die Kacheln nennen nicht das Beste: {middle[:200]!r}")
        expect(f.count(".mkt-row") == 3, f"3 Zeilen erwartet, da: {f.count('.mkt-row')}")
        # EIN Balken je Zeile, gestapelt: grau (ohne Ausruestung), blau, Trank.
        expect(f.count(".mkt-row .mkt-bar") == 3,
               f"ein Balken je Zeile erwartet, da: {f.count('.mkt-row .mkt-bar')}")
        expect(f.count(".mkt-bar .mkt-standard") == 3 and f.count(".mkt-bar .mkt-gear") == 3
               and f.count(".mkt-bar .mkt-potion") == 3,
               "nicht jeder Balken traegt alle drei Stufen")
        # Wo das Grau endet, steht der Standard: beim Besten 112.660 von 297.374
        # (gold am Ende) - also deutlich vor der Mitte des Balkens.
        share = f.page.eval_on_selector(
            ".mkt-row .mkt-bar",
            "b => b.querySelector('.mkt-standard').getBoundingClientRect().width"
            " / [...b.children].reduce((s, c) => s + c.getBoundingClientRect().width, 0)")
        expect(abs(share - 112660 / 297374) < 0.02,
               f"das Grau zeigt nicht den Standard: {share:.3f}")
        expect("(NPC)" in middle, "der NPC-Verkauf steht nicht am Namen")
        expect(f.count(".mkt-tick") >= 4, "die Achse hat keine Striche")
        # Der ganze Balken des Besten ist der laengste.
        widths = f.page.eval_on_selector_all(
            ".mkt-row .mkt-bar", "els => els.map(b => [...b.children].reduce("
            "(s, c) => s + c.getBoundingClientRect().width, 0))")
        expect(widths == sorted(widths, reverse=True) and widths[0] > 0,
               f"die Balken folgen nicht dem Gold/h: {widths!r}")

        right = f.text("#mkt-right")
        expect("VERLAUF" in right and right.count("Platz") == 1,
               f"rechts gehoert der Verlauf des Besten (ein Lauf): {right[:200]!r}")
        left = f.text("#mkt-left")
        expect("Analyse starten" in left and "2026-12-02 20:25" in left,
               f"links fehlen Start und Stand: {left[:200]!r}")
        f.image("markt")

        # **Ein Klick auf eine Zeile tauscht den Verlauf aus** — oak stand in
        # drei Laeufen oben.
        f.click(".mkt-row:nth-of-type(2)")
        expect(f.count(".mkt-row.on") == 1, "genau eine Zeile muss gewaehlt sein")
        right = f.text("#mkt-right")
        expect(right.count("Platz") == 3, f"der Verlauf von oak fehlt: {right[:300]!r}")
        expect(f.page.eval_on_selector("#mkt-right select", "e => e.value") == "oak",
               "die Auswahl rechts folgt dem Klick nicht")
        f.image("markt_verlauf")
        error.extend(f.error)

    # Ohne Datei: ein Leerzustand, der den Start anbietet — kein leerer Reiter.
    with Window(setup(with_file=False)) as f:
        f.tab("market")
        middle = f.text("#mkt-middle")
        expect("Noch keine Marktanalyse" in middle and "Analyse starten" in middle,
               f"der Leerzustand fehlt: {middle[:200]!r}")
        expect(f.count(".mkt-row") == 0, "ohne Datei darf kein Diagramm stehen")
        error.extend(f.error)
    return error


if __name__ == "__main__":
    main("Markt", run)
