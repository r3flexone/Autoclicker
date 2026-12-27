"""Durchgängige Bedienwege von der Übersicht bis zum einzelnen Block."""
from pathlib import Path
from unittest.mock import patch

from ._bridge import Window, main, make_expect
from .report import setup, _log
from .usability import _sequences


def _editor_menu(f, entry):
    """„Mehr“ über dem Board, dann den Eintrag."""
    f.click("#board-more")
    f.click_text("#menu button", entry)


def _menus(f, expect):
    """Rechtsklick öffnet ein kleines Menü am Zeiger, keinen Dialog."""
    page = f.page
    page.locator("#points .point").first.click(button="right")
    f.settle()
    expect("Klick in START" in f.text("#menu")
           and page.input_value("#menu input") == page.evaluate("S.points[0].name"),
           f"Punktmenü falsch: {f.text('#menu')!r}")
    page.fill("#menu input", "Schalter")
    page.keyboard.press("Enter")
    f.settle()
    expect(page.evaluate("S.points[0].name") == "Schalter", "Umbenennen im Punktmenü ohne Wirkung")
    page.keyboard.press("Control+z")
    f.settle()
    card = page.locator("#phases .card").first
    box = card.bounding_box()
    page.mouse.click(box["x"] + 30, box["y"] + 12, button="right")
    f.settle()
    at = page.evaluate("(() => {const r=document.getElementById('menu').getBoundingClientRect();"
                       "return [r.left, r.top, document.querySelectorAll('dialog[open]').length];})()")
    expect(abs(at[0] - box["x"] - 30) < 3 and abs(at[1] - box["y"] - 12) < 3 and at[2] == 0,
           f"Das Menü steht nicht am Zeiger: {at} statt {box}")
    page.keyboard.press("ArrowDown")
    expect(page.evaluate("document.activeElement.textContent") == "Als Vorlage speichern",
           "Pfeil ab wählt nicht den nächsten Eintrag")
    page.keyboard.press("Escape")
    expect(not page.evaluate("document.querySelector('#menu').matches(':popover-open')")
           and page.evaluate("S.selection.count") == 1, "ESC schliesst nicht nur das Menü")
    # Ein zweiter Druck auf „Mehr“ schliesst, statt es sofort wieder zu öffnen.
    f.click("#board-more")
    f.click("#board-more")
    expect(not page.evaluate("document.querySelector('#menu').matches(':popover-open')"),
           "„Mehr“ schliesst sein Menü nicht")


def _drafts(f, b, expect):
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
    # **Eine Leiste über dem Board.** Drei übereinander kosteten 120 px.
    bars = page.evaluate("[...document.querySelector('.board-wrap').children]"
                         ".filter(e => e.offsetParent && !e.classList.contains('board-frame')).length")
    expect(bars == 1, f"{bars} Leisten über dem Board statt einer")
    _menus(f, expect)
    page.locator("#phases .card").first.click(button="right")
    f.settle()
    f.click_text("#menu button", "Als Vorlage speichern")
    page.fill('#bench input[placeholder="Name der Vorlage"]', "Weg")
    f.click_text("#bench button", "1 Block speichern")
    f.click_text("#bench button", "Einfügen")
    expect(f.count("#phases .card") == 2, "Vorlage nicht eingefügt")
    with patch.object(b, "run_command") as run:
        _editor_menu(f, "Simulation")
        expect("undefined" not in f.text("#bench"), "Platzhalter in der Simulation")
        image = f.image("studio_simulation")
        page.locator('#bench input[type=file]').first.set_input_files(str(image))
        page.wait_for_selector(".bench-pin")
        page.locator('#bench input[type=file]').last.set_input_files(str(image))
        page.wait_for_selector(".bench-overlay")
        page.locator(".bench-pin").last.click()
        page.locator(".bench-stage").click(position={"x": 200, "y": 100})
        f.click_text("#bench button", "Bestätigen")
        expect(page.evaluate("S.points[1].x") != 100, "Klickpunkt im Bild nicht verschoben")
        f.click_text("#bench button", "Durchspielen")
        page.wait_for_selector(".bench-list .current")
        f.click_text("#bench button", "Anhalten")
        expect("Angehalten" in f.text("#bench-status"), "Simulation läuft weiter")
        run.assert_not_called()
    f.click_text("#bench button", "Schliessen")


def _versions(f, expect):
    page = f.page
    _editor_menu(f, "Versionen")
    page.fill('#bench input[placeholder="Name des Stands"]', "Basis")
    f.click_text("#bench button", "Stand sichern")
    expect("Keine Unterschiede" in f.text("#bench"), "Frischer Stand weicht vom Entwurf ab")
    f.click_text("#bench button", "Als bewährt markieren")
    expect("Bewährt · Basis" in f.text("#bench"), "Markierung nicht gespeichert")
    f.click_text("#bench button", "Schliessen")
    page.evaluate("call('work_move', {point: S.points[0].id, x: 321, y: 45})")
    f.settle()
    _editor_menu(f, "Versionen")
    changed = f.page.eval_on_selector_all(".bench-diff .plus", "els => els.map(e => e.textContent)")
    # Lesbar statt JSON: welcher Block, was tut er, wohin.
    expect(changed and "klicke" in changed[0] and "(321, 45)" in changed[0],
           f"Vergleich nicht lesbar: {changed!r}")
    f.click_text("#bench button", "Schliessen")
    page.keyboard.press("Control+z")
    f.settle()
    # Im Bericht: Läufe einer Version zuordnen.
    f.tab("report")
    f.click(".ux-versions summary")
    page.wait_for_selector(".ux-versions select")
    page.locator(".ux-versions select").first.select_option(index=1)
    expect("1 Lauf · Ø" in f.text(".ux-versions"), "Versionsvergleich ohne Messwert")
    f.tab("editor")


def _second_tab(f, expect):
    page = f.page
    expect(page.is_hidden("#bench-bar"), "Reiterleiste bei nur einer offenen Sequenz")
    _editor_menu(f, "Weitere Sequenz öffnen")
    f.click_text("#menu button", "Raid")
    expect(page.evaluate("S.name") == "Raid", "Zweiter Reiter nicht aktiv")
    names = "[...document.querySelectorAll('.bench-tab button:first-child')].map(b => b.textContent)"
    expect(page.evaluate(names) == ["Farm", "Raid"], f"Reiter falsch: {page.evaluate(names)}")
    page.keyboard.press("Control+Shift+h")
    page.fill('#bench input[placeholder="Suchen"]', "Knopf")
    page.fill('#bench input[placeholder="Ersetzen durch"]', "Ziel")
    f.click_text("#bench button", "Vorschau")
    f.click_text("#bench .primary", "Ersetzen")
    expect(page.evaluate("S.points[0].name") == "Ziel", "Vorschau nicht übernommen")
    f.click_text("#bench button", "Schliessen")
    f.click_text(".bench-tab button", "Farm")
    expect(f.count("#phases .card") == 2, "Entwurf beim Reiterwechsel verloren")
    # Jeder Reiter behält seinen Platz, auch wenn er gerade nicht vorn ist.
    expect(page.evaluate(names) == ["Farm", "Raid"], "Die Reiter tauschen beim Wechsel den Platz")
    f.click('.bench-tab button[title="Schliessen"]')
    expect(page.is_hidden("#bench-bar") and "Entwurf" in f.status(),
           f"Geschlossener Entwurf nicht erwähnt: {f.status()!r}")


def _find_everything(f, expect):
    """Die Suche kennt, was es gibt, auch unter dem Wort, das einem einfällt."""
    page = f.page
    page.keyboard.press("Control+k")
    f.settle()
    box = page.evaluate("(() => {const r=document.getElementById('studio-dialog').getBoundingClientRect();"
                        "return [r.left, innerWidth - r.right];})()")
    expect(abs(box[0] - box[1]) < 3, f"Die Suche steht nicht in der Mitte: {box}")
    for word, want in (("aufnahme", "Sequenz aufnehmen"), ("kalibr", "Kalibrieren"),
                       ("diagnose", "Bestand prüfen"), ("papierkorb", "Papierkorb & Sicherungen"),
                       ("export", "Exportieren & importieren"), ("hotkey", "Tastenkürzel"),
                       ("zoom", "Ansicht: Grösse, Spalten, Startseite"), ("versionen", "Versionen"),
                       ("simulation", "Simulation"), ("raid", "Raid"),
                       (page.evaluate("S.points[0].name").lower(), page.evaluate("'#1 ' + S.points[0].name"))):
        page.fill("#studio-dialog input", word)
        f.settle()
        expect(want in f.text("#studio-dialog .ux-results").splitlines(), f"„{word}“ findet nicht „{want}“")
    page.fill("#studio-dialog input", "papierkorb")
    page.keyboard.press("Enter")
    f.settle()
    page.wait_for_selector(".ux-restore .ux-box")
    expect(page.evaluate("view") == "sequences", "Der Papierkorb liegt nicht bei den Sequenzen")


def _restore(f, b, expect):
    page = f.page
    f.tab("sequences")
    farm = page.locator('.seq-card:has(.seq-name:text-is("Farm"))')
    farm.get_by_text("Löschen", exact=True).click()
    f.settle()
    expect("Papierkorb" in f.text("#dialog-text"), f"Rückfrage nennt den Papierkorb nicht: {f.text('#dialog-text')!r}")
    f.click("#dialog-discard")
    expect(not Path("sequences/farm").exists() and "Farm" in f.text(".ux-restore"),
           "Gelöschte Sequenz liegt nicht im Papierkorb")
    f.click_text(".ux-restore button", "Zurückholen")
    expect(Path("sequences/farm/sequence.json").is_file() and "wieder da" in f.status(),
           f"Zurückholen ohne Wirkung: {f.status()!r}")
    f.click_text(".ux-restore button", "Als Kopie zurückholen")
    expect(Path("sequences/farm_kopie/sequence.json").is_file() and b.board.name == "Raid",
           "Sicherung nicht als eigene Sequenz wiederhergestellt")


def _switch_with_unsaved_scan(f, b, expect):
    """Öffnen aus der Übersicht vor Ablauf der 900 ms für den Scan-Autosave."""
    b.scan_new({"name": "Alt"})
    b.scan_save()
    f.tab("scans")
    f.page.evaluate("callScan('scan_set', {name:'Alt',field:'name',value:'Neu'})")
    f.tab("sequences")
    raid = f.page.locator(".seq-card").filter(has_text="Raid").first
    raid.locator(".seq-footer button.primary").click()
    f.page.wait_for_function("S.name === 'Raid'")
    f.page.wait_for_timeout(1000)  # Auch der alte Zeitgeber hätte jetzt ausgelöst.
    expect([p.name for p in Path("sequences/farm/item_scans").glob("*.json")] == ["neu.json"],
           "Scan-Umbenennung beim Wechsel über die Übersicht verloren")
    expect(not Path("sequences/raid/boss_scans/bibliothek.json").exists(),
           "Zeitgeber hat die neue Sequenz überschrieben")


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
        f.click("#board-search")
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
        f.tab("settings")
        f.click("#view-settings .ux-options summary")
        f.page.locator("#view-settings").get_by_text("Reiter ausblenden", exact=True).click()
        f.click("#studio-menu")
        f.click_text("#studio-dialog button", "Einstellungen")
        expect(f.count("#cfg-fields .cfg-row") > 0, "Einstellungen über Menü unerreichbar")
        f.page.select_option("#view-settings [aria-label='Grösse']", "110")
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
        _drafts(f, b, expect)
        _versions(f, expect)
        _second_tab(f, expect)
        _find_everything(f, expect)
        _switch_with_unsaved_scan(f, b, expect)
        _restore(f, b, expect)
        error.extend(f.error)
    return error


if __name__ == "__main__":
    main("Studio-Übersicht", run)
