"""Durchgängige Bedienwege von der Übersicht bis zum einzelnen Block."""
from pathlib import Path
from unittest.mock import patch

from ._bridge import Window, main, make_expect
from .report import setup, _log
from .usability import _sequences


def _workbench(f, b, expect):
    page = f.page
    f.tab("editor")
    f.click("#bench-back")
    expect(page.evaluate("view") != "editor", "Zurück ohne Wirkung")
    f.click("#bench-forward")
    expect(page.evaluate("view") == "editor", "Vorwärts ohne Wirkung")
    f.click("#editor-body .bench-grip.left")
    page.keyboard.press("ArrowRight")
    f.settle()
    expect(page.evaluate("studio.prefs.layout.left > 0"), "Spaltenbreite nicht gespeichert")
    f.click_text("#bench-bar button", "Werkbank")
    f.click_text("#bench button", "Bedienung")
    page.select_option('#bench select[aria-label="Modus"]', "expert")
    f.click_text("#bench button", "Schließen")
    expect("Versionen" in f.text("#bench-bar"), "Expertenzugriff fehlt")
    page.locator("#points .point").first.click(button="right")
    f.settle()
    expect("Umbenennen" in f.text("#bench"), "Punktmenü fehlt")
    page.keyboard.press("Escape")
    page.locator("#phases .card").first.click(button="right")
    f.settle()
    f.click_text("#bench button", "Als Vorlage")
    page.fill('#bench input[placeholder="Vorlagenname"]', "Weg")
    f.click_text("#bench button", "Auswahl speichern")
    f.click_text("#bench button", "Einfügen")
    expect(f.count("#phases .card") == 2, "Vorlage nicht eingefügt")
    with patch.object(b, "run_command") as run:
        f.click_text("#bench-bar button", "Simulation")
        image = f.image("studio_simulation")
        page.locator('#bench input[type=file]').first.set_input_files(str(image))
        page.wait_for_selector(".bench-pin")
        page.locator('#bench input[type=file]').last.set_input_files(str(image))
        page.wait_for_selector(".bench-overlay")
        page.locator(".bench-pin").last.click()
        page.locator(".bench-stage").click(position={"x": 200, "y": 100})
        f.click_text("#bench button", "Bestätigen")
        expect(page.evaluate("S.points[1].x") != 100, "Klickpunkt im Bild nicht verschoben")
        f.click_text("#bench button", "Simulieren")
        page.wait_for_selector(".bench-list .current")
        f.click_text("#bench button", "Abbrechen")
        expect("abgebrochen" in f.text("#bench-status"), "Simulation läuft weiter")
        run.assert_not_called()
    f.click_text("#bench button", "Versionen")
    page.fill('#bench input[placeholder="Name des Sicherungspunkts"]', "Basis")
    f.click_text("#bench button", "Stand sichern")
    f.click_text("#bench button", "Als bewährt markieren")
    f.click_text("#bench button", "Laufvergleich")
    page.wait_for_selector("#bench select")
    page.locator("#bench select").first.select_option(index=1)
    expect("Läufe · Ø" in f.text("#bench"), "Laufvergleich ohne Messwert")
    f.click_text("#bench button", "Reiter & Ersetzen")
    f.click_text("#bench button", "Als Reiter öffnen")
    expect(page.evaluate("S.name") == "Raid", "Zweiter Reiter nicht aktiv")
    page.keyboard.press("Control+Shift+h")
    page.fill('#bench input[placeholder="Suchen"]', "Knopf")
    page.fill('#bench input[placeholder="Ersetzen durch"]', "Ziel")
    f.click_text("#bench button", "Vorschau")
    f.click_text("#bench button", "In Entwürfen ersetzen")
    expect(page.evaluate("S.points[0].name") == "Ziel", "Vorschau nicht übernommen")
    f.click_text("#bench button", "Schließen")
    f.click_text("#bench-bar button", "Farm")
    expect(f.count("#phases .card") == 2, "Entwurf beim Reiterwechsel verloren")


def run():
    error = []
    expect = make_expect(error)
    b = setup()
    _sequences(["Raid"])
    _log(Path("logs/20260103_000000_raid.csv"), [
        ("2026-01-03 00:00:00", 0, "session_start", "Raid", "", "", ""),
        ("2026-01-03 00:01:00", 60, "item_found", "Erz", "", "", ""),
        ("2026-01-03 00:30:00", 1800, "session_end", "Raid", "", "", ""),
    ])
    b.studio_market = lambda data=None: {"created": "2026-01-03 00:00", "top": [dict(item="ore", product="iron_ore", bid=40, gear=350)]}
    with Window(b) as f:
        f.page.set_default_timeout(8000)
        progress = f.page.evaluate("""studioProgress({
            cycles:2, cycle:2, phase_pos:2, pass_index:2, block:3, blocks:4,
            phases:[{kind:"init",steps:1},{kind:"loop",steps:2},
                    {kind:"loop",steps:4,repeat:2},{kind:"end",steps:1}]})""")
        expect(abs(progress - 19 / 22) < .001, "Restzeit ignoriert Phasen oder Wiederholungen")
        f.click("#studio-home")
        expect("Übersicht" in f.text("#view-home") and "Iron Ore" in f.text("#view-home"),
               "Dashboard ohne Marktdaten")
        expect("null" not in f.text("#view-home") and "Farm und Raid" in f.text("#view-home .ux-best"),
               "Gleichstand oder leere Meldung im Dashboard falsch")
        f.image("studio_dashboard")
        with patch.object(b, "run_status", return_value={"active": True}), patch.object(b, "run_command") as start:
            f.click("#view-home .launch")
            start.assert_not_called()
        f.page.keyboard.press("Control+k")
        f.settle()
        f.page.fill("#studio-dialog input", "Editor")
        f.page.keyboard.press("Enter")
        f.settle()
        expect(f.page.evaluate("view") == "editor", "Suche öffnet den Editor nicht")
        f.click("#ux-board summary")
        f.page.fill("#ux-board input", "Klick")
        expect(f.count("#ux-board .ux-results button") >= 3, "Blocksuche ohne Treffer")
        f.click_text("#ux-board button", "Einklappen")
        expect(f.count("#phases .card") == 0, "Phase bleibt offen")
        f.click_text("#ux-board button", "Ausklappen")
        expect(f.count("#phases .card") == 1, "Block nach Ausklappen verloren")
        f.tab("sequences")
        raid = f.page.locator(".seq-card").filter(has_text="Raid").first
        raid.locator(".ux-star").click()
        field = raid.locator(".ux-card-tools input")
        field.fill("Kampf")
        field.press("Tab")
        f.settle()
        f.page.select_option(".ux-library select", "Kampf")
        f.settle()
        expect(f.count(".seq-card") == 1, "Ordnerfilter falsch")
        with patch.object(b, "run_status", return_value={"active": False}), patch.object(
                b, "run_command", return_value=b.snapshot()) as start:
            f.click(".ux-card-tools .launch")
            start.assert_called_once_with({"command": "start"})
            expect(b.board.name == "Raid", "Start hätte die falsche Sequenz verwendet")
        f.tab("report")
        f.click(".ux-trends summary")
        f.page.select_option(".ux-trends [aria-label='Zeitraum']", "0")
        f.page.select_option(".ux-trends [aria-label='Vergleich']", "Farm")
        f.settle()
        expect("Bank oeffnen" in f.text(".ux-trends"), "Timeout-Empfehlung fehlt")
        expect(f.count(".ux-trends circle[tabindex='0']") == 1, "Diagramm braucht genau einen Tabstopp")
        f.page.select_option(".ux-trends [aria-label='Produkt']", "ore")
        goal = f.page.locator(".ux-trends [aria-label='Mindestgebot (g)']")
        goal.fill("50")
        goal.press("Tab")
        f.settle()
        expect("Gebot unter 50" in f.text(".ux-trends"), "Preishinweis fehlt")
        f.page.eval_on_selector("#rep-middle", "el=>el.scrollTop=0")
        f.image("studio_vergleich")
        f.page.evaluate("studio.pending")
        stored = b.studio_preferences()
        expect(stored["folders"]["Raid"] == "Kampf" and stored["favorites"]["Raid"],
               "Ansicht wurde nicht gespeichert")
        f.page.set_viewport_size({"width": 960, "height": 540})
        f.click("#studio-home")
        expect(f.page.eval_on_selector("#view-home", "e => e.scrollWidth <= e.clientWidth"),
               "Dashboard zu breit")
        f.click("#view-home summary")
        f.page.locator("#view-home").get_by_text("Navigation einklappen", exact=True).click()
        f.click("#studio-menu")
        f.click_text("#studio-dialog button", "Einstellungen")
        expect(f.count("#cfg-fields .cfg-row") > 0, "Einstellungen über Menü unerreichbar")
        f.click("#view-settings .ux-options summary")
        f.page.select_option("#view-settings [aria-label='Größe']", "110")
        expect(f.page.evaluate("document.documentElement.style.zoom") in ("1.1", "110 %", "110%"),
               "Skalierung fehlt")
        f.click("#ux-changes")
        expect(f.count("#cfg-fields .cfg-row") < f.page.evaluate("Object.keys(C.values).length"),
               "Filter für geänderte Werte ohne Wirkung")
        error.extend(f.error)
    b = setup()
    _sequences(["Raid"])
    with Window(b) as f:
        f.page.set_default_timeout(5000)
        f.tab("report")
        _workbench(f, b, expect)
        error.extend(f.error)
    return error


if __name__ == "__main__":
    main("Studio-Übersicht", run)
