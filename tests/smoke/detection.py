"""Rauchtest Scans-Reiter: die drei Scan-Arten durchschalten."""

from pathlib import Path

from ._image import area_with_badge, mock_screen
from ._bridge import Window, main, make_expect, sandbox


def setup():
    from autoclicker.editors.sequence_studio.bridge import StudioBridge
    from autoclicker.models import Sequence

    sandbox("rauch_erk_")
    image, region = area_with_badge()
    mock_screen(image)

    b = StudioBridge(Sequence(name="Rauch"),
                     Path("sequences/smoke/sequence.json"), "sequences")
    # **Erst der Scan, dann das Bild.** Die Aufnahme braucht ein eindeutiges
    # Speicherziel (`_scan_requirement`) — ohne offenen Scan der jeweiligen
    # Art gibt es kein Foto, und alles, was eines braucht (Marker messen,
    # testen), stuende offen.
    b.boss_scan_new({"name": "Bossfarm"})
    b.scan_screenshot({"kind": "boss"})
    b.boss_scan_set({"field": "region", "value": list(region)})
    b.boss_new({"name": "Ancient Dragon"})
    b.marker_measure({"kind": "boss"})
    b.boss_set({"field": "action", "value": "item_scan"})
    b.boss_new({"name": "Hydra", "in_library": True})
    b.icon_scan_new({"name": "Mission nicht machbar"})
    b.scan_screenshot({"kind": "icon"})
    b.icon_set({"field": "region", "value": list(region)})
    b.marker_measure({"kind": "icon"})
    b.icon_set({"field": "action", "value": "click"})
    return b


def run():
    b = setup()
    error = []
    expect = make_expect(error)

    with Window(b) as f:
        f.tab("scans")
        for kind in ("item", "boss", "icon"):
            f.click(f'#scan-kind button[data-scan-kind="{kind}"]')
            expect(bool(f.text("#view-scans").strip()), f"{kind}: Ansicht leer")
            if kind in ("boss", "icon"):
                # Testen ist folgenlos - es zeigt nur, WAS passieren wuerde.
                badge = "Boss-Scan testen" if kind == "boss" else "Icon-Scan testen"
                f.click_text("#view-scans button", badge)
                expect(bool(f.status().strip()), f"{kind}: Test meldete nichts")
            f.image(f"erkennung_{kind}")
        # Die Aufnahme-Karte wandert zwischen den Assistenten und muss zurueck.
        f.click('#scan-kind button[data-scan-kind="item"]')
        expect("Aufnahme" in f.text("#view-scans"),
               "die Aufnahme-Karte kam nicht zum Item-Assistenten zurueck")

        # **Die Bildleiste bleibt bei schmaler Bühne einzeilig.** Der Hinweis
        # „Werkzeug wählen oder rechts ein Feld ändern" brach bei 960 px auf
        # drei Zeilen um und wurde von der 42 px hohen Leiste abgeschnitten;
        # die Zoomangabe stand als „50 / %" auf zwei.
        f.click('#scan-kind button[data-scan-kind="boss"]')
        f.page.set_viewport_size({"width": 960, "height": 510})
        f.settle()
        lines = f.page.evaluate("""() => ['#scan-tool-state', '#scan-zoom'].map(s => {
          const e = document.querySelector(s);
          const h = parseFloat(getComputedStyle(e).lineHeight) || 16;
          return Math.round(e.getBoundingClientRect().height / h);
        })""")
        expect(all(n <= 1 for n in lines),
               f"Hinweis oder Zoom brechen in der Bildleiste um (Zeilen): {lines}")
        expect(f.page.eval_on_selector("#scan-tool-state", "e => !!e.title"),
               "der gekürzte Hinweis trägt keinen Tooltip")
        f.page.set_viewport_size({"width": 1500, "height": 900})
        f.settle()
        error.extend(f.error)
    return error


if __name__ == "__main__":
    main("Erkennung", run)
