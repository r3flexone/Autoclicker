"""Rauchtest Item-Masken: erkennen, Kategorie wählen und neu anlegen."""

from pathlib import Path

from ._image import inventory_image, mock_screen
from ._bridge import Window, main, make_expect, sandbox


def setup():
    from autoclicker.editors.sequence_studio.bridge import StudioBridge
    from autoclicker.models import Sequence

    sandbox("rauch_items_")
    image, corners = inventory_image()
    mock_screen(image)

    b = StudioBridge(Sequence(name="Rauch"),
                     Path("sequences/smoke/sequence.json"), "sequences")
    b.scan_new({"name": "Inventar"})
    b.scan_screenshot()
    for sx, sy in corners:
        b.scan_mode_set({"mode": "slot"})
        b.scan_click({"x": sx, "y": sy})
        b.scan_click({"x": sx + 62, "y": sy + 60})
    b.scan_learn_preview({"scope": "all"})
    b.scan_learn_preview_apply({})
    b.scan_recognize()
    return b, len(corners)


def run():
    b, count = setup()
    error = []
    expect = make_expect(error)

    expect(len(b.items) == count, f"{count} Items erwartet, gelernt: {sorted(b.items)}")

    with Window(b) as f:
        f.tab("scans")
        name_field = f.page.locator("#scan-name")
        expect(name_field.is_visible(),
               "das Namensfeld des offenen Scans ist nicht sichtbar")
        expect(name_field.is_enabled(),
               "das Namensfeld des offenen Scans ist nicht bearbeitbar")
        expect(name_field.input_value() == "Inventar",
               "das Namensfeld zeigt nicht den Namen des offenen Scans")
        source_layout = f.page.eval_on_selector(".scan-source-state", """e => {
          const info = e.querySelector('.scan-source-info').getBoundingClientRect();
          const button = e.querySelector('#scan-fullscreen').getBoundingClientRect();
          const width = e.getBoundingClientRect().width;
          return {info: info.width, button: button.width, width};
        }""")
        expect(source_layout["info"] >= source_layout["width"] - 1,
               f"der Quellenstand nutzt nicht die volle Breite: {source_layout}")
        expect(source_layout["button"] >= source_layout["width"] - 1,
               f"der Vollbild-Knopf quetscht den Quellenstand ein: {source_layout}")

        # **Der Speichern-Knopf zeigt, ob es etwas zu speichern gibt.** Er war
        # immer amber und hiess immer „Speichern"; weil das Auto-Speichern kurz
        # nach jeder Aenderung schon geschrieben hatte, sah ein Klick darauf
        # vorher und nachher gleich aus — gemeldet als „Speichern geht nicht".
        # Das Setup oben hat gelernt und nichts gespeichert, also ist etwas offen.
        expect(f.page.evaluate("SC.dirty"), "das Setup sollte ungespeichert sein")
        classes = f.page.get_attribute("#scan-save", "class") or ""
        expect("primary" in classes and "Speichern" in f.text("#scan-save"),
               f"offene Aenderungen, aber der Knopf sagt es nicht: {classes!r}")
        f.click("#scan-save")
        expect(not f.page.evaluate("SC.dirty"), "Speichern hat den Entwurf nicht geschrieben")
        classes = f.page.get_attribute("#scan-save", "class") or ""
        label = f.text("#scan-save")
        expect("primary" not in classes and "Gespeichert" in label,
               f"nach dem Speichern sieht der Knopf aus wie vorher: {classes!r} {label!r}")

        # Die Suchregion darf mit der zweiten Ecke aus dem Bild heraus in die
        # mittlere Buehne gezogen werden. Gespeichert wird der Bildrand, denn
        # nur innerhalb davon gibt es Pixel fuer die Erkennung.
        f.click('[data-scan-step="2"]')
        f.click("#scan-slots-find")
        image_edge = f.page.locator("#scan-overlay").bounding_box()
        stage_edge = f.page.locator("#scan-stage").bounding_box()
        x_outside = image_edge["x"] + image_edge["width"] + 5
        expect(x_outside < stage_edge["x"] + stage_edge["width"],
               "der Rauchtest braucht freien Platz rechts neben dem Bild")
        f.page.mouse.click(image_edge["x"] + image_edge["width"] * .2,
                            image_edge["y"] + image_edge["height"] * .2)
        f.settle()
        f.page.mouse.click(x_outside,
                            image_edge["y"] + image_edge["height"] * .8)
        f.settle()
        right_image_edge = (b._photo_info["left"]
                            + round(b._photo_info["width"] / b._photo_info["scale"]))
        expect(b._search_area is not None
               and b._search_area[2] == right_image_edge,
               f"Ecke ausserhalb rastet nicht am Bildrand ein: {b._search_area}")
        f.page.keyboard.press("Escape")
        f.settle()
        expect(f.text("#scan-sequence").strip() == "Rauch",
               "Zielsequenz der Scan-Aufnahme ist nicht sichtbar")
        cards_list = f.count("#scan-insp .scan-card")
        expect(cards_list == count, f"{count} Item-Masken erwartet, da: {cards_list}")
        expect(f.count("#scan-insp .category-chooser") == count,
               "jede Maske braucht ein Kategorie-Bedienelement")
        f.image("items_masken")

        # Ohne vorhandene Kategorien ist es ein Textfeld - es gibt nichts zu waehlen.
        type_value = f.page.eval_on_selector("#scan-insp .category-chooser > *", "e => e.tagName")
        expect(type_value == "INPUT", f"ohne Kategorien erwartet INPUT, da: {type_value}")

        # Eine neue Kategorie anlegen ...
        f.page.fill("#scan-insp .category-chooser input", "Helme")
        f.page.eval_on_selector(
            "#scan-insp .category-chooser input",
            "e => e.dispatchEvent(new Event('change', {bubbles: true}))")
        f.settle()
        type_value = f.page.eval_on_selector("#scan-insp .category-chooser > *", "e => e.tagName")
        expect(type_value == "SELECT", f"nach dem Anlegen erwartet SELECT, da: {type_value}")

        # ... und sie muss beim NAECHSTEN Item waehlbar sein. Genau dafuer gibt es
        # `refreshCategoryOptions()`; ohne das tippt man sie zwanzigmal.
        options = f.page.eval_on_selector_all(
            "#scan-insp .category-chooser select option", "ns => ns.map(n => n.textContent)")
        expect("Helme" in options, f"'Helme' fehlt in der Auswahl: {options[:6]}")
        f.image("items_kategorie")

        # Der Tipp-Modus muss einen Neuaufbau ueberleben: der Entwurf speichert
        # 900 ms nach der letzten Aenderung, und das Feld wuerde sonst mitten im
        # Wort wieder zur Auswahlliste.
        f.page.eval_on_selector_all("#scan-insp .category-chooser select", """ns => {
          const s = ns[1];
          s.value = s.options[s.options.length - 1].value;
          s.dispatchEvent(new Event('change', {bubbles: true}));
        }""")
        f.settle()
        types = f.page.eval_on_selector_all(
            "#scan-insp .category-chooser", "ns => ns.map(n => n.firstElementChild.tagName)")
        expect(types[1] == "INPUT", f"'neue Kategorie' oeffnet kein Textfeld: {types[:3]}")
        # **Der Neuaufbau, den es zu ueberleben gilt, IST das Auto-Speichern** —
        # also wird auf den gewartet und nicht auf 1100 ms. Der Unterschied ist
        # hier nicht bloss Stabilitaet: laeuft die Wartezeit ab, bevor der
        # Neuaufbau kommt, vergleicht die Zusicherung darunter zweimal denselben
        # unberuehrten Zustand — und ist gruen, ohne etwas geprueft zu haben.
        # 200 ms Zugabe, weil `SC.dirty` schon vor dem `renderScans()` faellt.
        try:
            f.page.wait_for_function("() => !SC.dirty", timeout=15000)
        except Exception:
            pass                                # die Zusicherung meldet es genauer
        f.settle()
        types_after = f.page.eval_on_selector_all(
            "#scan-insp .category-chooser", "ns => ns.map(n => n.firstElementChild.tagName)")
        expect(types_after == types,
               f"der Tipp-Modus ueberlebt den Neuaufbau nicht: {types} -> {types_after}")

        # ------------------------------------------------------------------
        # **Kein Feld eines Items laesst die Zeile springen — und der Fokus
        # bleibt in seiner Maske.**
        #
        # Gemeldet wurde es beim TAB: man tippt einen Namen, springt weiter, und
        # die Zeile ist woanders. Zwei Ursachen lagen dahinter, beide nur im
        # Fenster messbar: die gemerkte Reihenfolge haengt am NAMEN (ein
        # umbenanntes Item galt als neu und rutschte ans Ende), und
        # `scanFetchPreviews()` baut die rechte Spalte an `renderScans()`
        # vorbei neu — beim Umbenennen fehlt die Vorschau unter dem neuen Namen,
        # sie wird nachgeholt, und dieser Aufbau rettete den Fokus nicht.
        f.click_text("#scan-insp .tabs .tab", "Items")
        f.settle()
        before = f.page.eval_on_selector_all(
            "#scan-insp .scan-card", "ns => ns.map(n => n.id)")
        expect(all(n.startswith("card:item:") for n in before),
               f"jede Item-Maske braucht ihre id: {before[:3]}")
        target_id = before[0] or "(ohne id)"

        # 1. Umbenennen: echtes Tippen, echtes TAB.
        #
        # **Dabei darf das Vorschaubild nicht verschwinden.** Der
        # Zwischenspeicher haengt am ITEM-Namen, das Bild an der Template-DATEI
        # — und die heisst nach dem Umbenennen genauso. Ohne
        # `scanPreviewRename()` galt die Vorschau als fehlend: die Maske
        # wurde einmal OHNE Bild gezeichnet, dieselben Bytes noch einmal aus
        # Python geholt und die Spalte ein zweites Mal aufgebaut. Sichtbar war
        # das als kurzes Flackern. Gemessen wird beides — die Zahl der
        # Neuaufbauten und ob das Bild durchgehend dasteht.
        name_field = f'[id="{target_id}"] .scan-card-fields > input'
        had_image = f.page.eval_on_selector(
            f'[id="{target_id}"]', "e => !!e.querySelector('img.mini')")
        expect(had_image, "das Item hat vor dem Umbenennen keine Vorschau")
        # Jeden Neuaufbau der rechten Spalte mitzaehlen.
        f.page.evaluate("""() => {
          window.__rebuilds = 0;
          const target = document.getElementById('scan-insp');
          window.__observer = new MutationObserver(() => { window.__rebuilds++; });
          window.__observer.observe(target, {childList: true});
        }""")
        f.page.click(name_field)
        f.page.fill(name_field, "Zeta")
        f.page.keyboard.press("Tab")
        f.page.wait_for_timeout(900)
        rebuilds = f.page.evaluate("() => { window.__observer.disconnect();"
                                   " return window.__rebuilds; }")
        expect(rebuilds <= 1,
               f"das Umbenennen baut die Spalte {rebuilds}x neu auf (Flackern)")
        expect(f.page.eval_on_selector(
                   '[id="card:item:Zeta"]',
                   "e => !!e.querySelector('img.mini')"),
               "die Vorschau ist nach dem Umbenennen weg")
        after = f.page.eval_on_selector_all(
            "#scan-insp .scan-card", "ns => ns.map(n => n.id)")
        expect(after[0] == "card:item:Zeta",
               f"das Umbenennen verschiebt die Zeile: {after}")
        expect(len(after) == len(before) and after[1:] == before[1:],
               f"die uebrigen Zeilen haben sich bewegt: {before} -> {after}")
        focus_id = f.page.evaluate("""() => {
          const a = document.activeElement;
          const m = a && a.closest ? a.closest('.scan-card') : null;
          return m ? m.id : (a ? a.tagName : "nothing");
        }""")
        expect(focus_id == "card:item:Zeta",
               f"der Fokus verlaesst die Maske: erwartet Zeta, da: {focus_id}")

        # 2. Kategorie: sie war der erste Sortierschluessel und damit das letzte
        #    Feld, das die Zeile noch wegspringen liess.
        f.page.eval_on_selector_all(".scan-card .category-chooser select", """(ns, id) => {
          const e = ns.find((n) => n.closest(".scan-card").id === id) || ns[0];
          e.focus();
          e.value = "Helme";
          e.dispatchEvent(new Event('change', {bubbles: true}));
        }""", "card:item:Zeta")
        f.page.wait_for_timeout(900)
        after_cat = f.page.eval_on_selector_all(
            "#scan-insp .scan-card", "ns => ns.map(n => n.id)")
        expect(after_cat == after,
               f"die Kategorie verschiebt die Zeile: {after} -> {after_cat}")
        # Sie steht dann unter der ALTEN Ueberschrift — das muss dastehen,
        # sonst liest sich die Liste falsch.
        stamp = f.page.eval_on_selector(
            '[id="card:item:Zeta"] .scan-card-state', "e => e.textContent")
        expect("→ Helme" in stamp,
               f"die gewechselte Kategorie wird nicht angesagt: {stamp!r}")

        # ------------------------------------------------------------------
        # **Beim Tippen springt nichts, auf Knopfdruck schon.** Sortierte sich
        # die Liste nach jeder Aenderung neu, rutscht genau die Zeile weg, an
        # der man gerade arbeitet — man tippt eine 2 und tippt danach im
        # naechsten Item weiter.
        f.click_text("#scan-insp .tabs .tab", "Items")
        before_prio = f.page.eval_on_selector_all(
            "#scan-insp .scan-card", "ns => ns.map(n => n.id)")
        # Das ERSTE Item auf einen hohen Rang setzen: sortiert die Liste
        # sofort, stuende es danach am Ende seiner Gruppe. Genau daran misst
        # sich, ob die Reihenfolge stehen bleibt.
        first = before_prio[0]
        f.page.eval_on_selector_all('.scan-card input[type="number"]', """(ns, id) => {
          const e = ns.find((n) => n.closest(".scan-card").id === id) || ns[0];
          e.focus();
          e.value = "9";
          e.dispatchEvent(new Event('change', {bubbles: true}));
        }""", first)
        f.settle()
        after_prio = f.page.eval_on_selector_all(
            "#scan-insp .scan-card", "ns => ns.map(n => n.id)")
        expect(after_prio == before_prio,
               f"die Liste sortiert beim Tippen um: {before_prio} -> {after_prio}")
        # Gegenprobe zur Gegenprobe: der Knopf muss sie sehr wohl umsortieren,
        # sonst misst der Test oben nur eine Liste, die sich ohnehin nicht regt.
        f.click_text("#scan-insp .scan-header button", "Sortieren")
        sorted_ids = f.page.eval_on_selector_all(
            "#scan-insp .scan-card", "ns => ns.map(n => n.id)")
        expect(sorted_ids != before_prio,
               f"„Sortieren“ ordnet die Liste nicht um: {sorted_ids}")

        buttons = f.page.eval_on_selector_all(
            "#scan-insp .scan-header button", "ns => ns.map(n => n.textContent)")
        expect(any("Sortieren" in k for k in buttons),
               f"kein Sortier-Knopf im Kopf: {buttons}")
        # Und der Kopf bleibt beim Scrollen stehen — sonst ist die Reiterleiste
        # nach drei Umdrehungen weg.
        sticky = f.page.eval_on_selector(
            "#scan-insp .scan-header", "e => getComputedStyle(e).position")
        expect(sticky == "sticky", f"der Kopf klebt nicht: {sticky}")

        # ------------------------------------------------------------------
        # **Alle drei Listen stehen rechts und sind Masken.** Das ist die
        # Schicht, die die Vertragssuite nicht sehen kann: dass ein Reiter
        # ueberhaupt etwas zeichnet, faellt nur im Fenster auf.
        left_before = f.page.eval_on_selector(
            "#view-scans .page.left", "e => e.getBoundingClientRect().height")
        for tab, kind in (("Slots", "slot"), ("Scans", "scan"), ("Items", "item")):
            f.click_text("#scan-insp .tabs .tab", tab)
            cards_list = f.count("#scan-insp .scan-card")
            expect(cards_list > 0, f"Reiter „{tab}“ zeichnet keine Maske")
            own_ones = f.count(f'#scan-insp .scan-card[id^="card:{kind}:"]')
            expect(own_ones == cards_list,
                   f"„{tab}“: {cards_list} Masken, davon {own_ones} mit {kind}-id")
            expect(f.count("#view-scans .page.left .scan-card") == 0,
                   f"„{tab}“: es steht noch eine Maske in der linken Spalte")
            left = f.page.eval_on_selector(
                "#view-scans .page.left", "e => e.getBoundingClientRect().height")
            expect(left == left_before,
                   f"die linke Spalte aendert bei „{tab}“ ihre Hoehe: "
                   f"{left_before} -> {left}")
            f.image("items_reiter_" + tab.lower())
            if kind == "slot":
                # Die Kachel zeigt die stabile ID, nicht die Stelle im Scan —
                # in dieser Sitzung fallen beide zusammen (Anlegen == Reihenfolge
                # im Scan), aber die ID darf sich nicht aendern, wenn ein Slot
                # ab- und wieder angeschaltet wird (siehe Vertragssuite dafuer).
                ids = f.page.eval_on_selector_all(
                    "#scan-insp .scan-badge .num",
                    "ns => ns.map(n => n.textContent)")
                expect(ids == ["#" + str(i + 1) for i in range(cards_list)],
                       f"Slot-IDs nicht wie erwartet: {ids}")
                # Nummer und Groesse stehen auf EINER Hoehe — die eine unten in
                # der ersten Spalte, die andere in der Zustandszeile der
                # dritten. Ohne `align-self:stretch` laegen sie auseinander.
                edges = f.page.evaluate("""() => {
                  const m = document.querySelector("#scan-insp .scan-card");
                  const n = m.querySelector(".scan-badge .num");
                  const g = m.querySelector(".scan-card-state .num");
                  return [Math.round(n.getBoundingClientRect().bottom),
                          Math.round(g.getBoundingClientRect().bottom)];
                }""")
                expect(abs(edges[0] - edges[1]) <= 1,
                       f"Nummer und Größe stehen nicht auf einer Höhe: {edges}")

        # **Ein Scan war nicht mehr zu loeschen**: der Klick auf ihn oeffnete
        # ihn, das Oeffnen schaltete auf die Item-Liste um, und der Knopf stand
        # in der Spalte, die man damit gerade verlassen hatte.
        f.click_text("#scan-insp .tabs .tab", "Scans")
        f.click('#scan-insp .scan-card[id="card:scan:Inventar"] input')
        f.settle()
        f.click('#scan-insp .scan-card[id="card:scan:Inventar"] .scan-card-state')
        tab_after = f.text("#scan-insp .tabs .tab.on")
        expect(tab_after.startswith("Scans"),
               f"nach dem Oeffnen steht der Reiter auf „{tab_after}“")
        buttons = f.page.eval_on_selector_all(
            "#scan-insp .scan-card-detail button", "ns => ns.map(n => n.textContent)")
        expect(any("löschen" in k for k in buttons),
               f"kein Loesch-Knopf im Detailteil des Scans: {buttons}")
        f.image("items_scan_detail")

        # **Der Bestaetigungsklick** war die einzige Item-Eigenschaft ohne
        # Bedienelement — im Modell und in den Konsolen-Editoren gibt es sie
        # seit jeher.
        f.click_text("#scan-insp .tabs .tab", "Items")
        f.click("#scan-insp .scan-card .scan-card-fields input")
        f.settle()
        captions = f.page.eval_on_selector_all(
            "#scan-insp .scan-card-detail .heading",
            "ns => ns.map(n => n.textContent)")
        expect(any("BESTÄTIGUNGSKLICK" in b for b in captions),
               f"kein Bestaetigungsklick in der Item-Maske: {captions}")

        # **Ein Buchstabe ist erst ohne Modifikator ein Werkzeug.** Geprueft
        # wurde nur der Buchstabe: STRG+F (Reflex „suchen") schaltete damit auf
        # „Hintergrundfarbe", STRG+B auf „Bereich". Sichtbar passiert nichts —
        # aber der naechste Klick im Bild misst dann eine Farbe, statt
        # auszuwaehlen.
        #
        # Der Fokus muss dafuer AUS dem Textfeld heraus: in einem Eingabefeld
        # kehrt `keyboard()` schon vorher um, und der Test waere gruen, ohne je
        # die Stelle erreicht zu haben, um die es geht.
        f.page.evaluate("document.activeElement && document.activeElement.blur()")
        for key, name in (("f", "STRG+F"), ("b", "STRG+B"), ("s", "STRG+S")):
            f.page.evaluate("callScan('scan_mode_set', {mode:'choice', kind:'item'})")
            f.settle()
            f.page.keyboard.press(f"Control+{key}")
            f.settle()
            mode = f.page.evaluate("SC.mode")
            expect(mode == "choice", f"{name} wechselt den Modus auf '{mode}'")
        # Ohne Modifikator muss der Buchstabe weiterhin greifen — sonst hat der
        # Riegel das Werkzeug gleich mit abgeschaltet. Erst aus dem Textfeld
        # heraus: in einem Eingabefeld ist „F“ ein Buchstabe und kein Werkzeug.
        f.page.evaluate("document.activeElement && document.activeElement.blur()")
        f.page.keyboard.press("f")
        f.settle()
        expect(f.page.evaluate("SC.mode") == "measure",
               "„F“ allein schaltet nicht mehr auf „Hintergrundfarbe“")
        f.page.evaluate("callScan('scan_mode_set', {mode:'choice', kind:'item'})")
        f.settle()

        # **Das Auto-Speichern ersetzt kein Feld, in dem man steht.** Gemeldet
        # als „ich markiere den Namen bzw. die Prioritaet, und es wird immer
        # wieder zurueckgesetzt": 900 ms nach jeder Aenderung speichert der
        # Reiter von selbst, und die Antwort baute die ganze rechte Spalte neu —
        # genau dann, wenn man schon im naechsten Feld steht. Die Markierung war
        # weg, und ein Feld mitten im Tippen meldete beim Entfernen sein
        # `change`: ein halber Name wurde uebernommen.
        f.click_text("#scan-insp .tabs .tab", "Items")
        f.settle()
        # Das Namensfeld traegt kein `type` (s. `cardName`) — ein Selektor auf
        # `[type=text]` findet es deshalb nicht.
        fields = "#scan-insp .scan-card .scan-card-fields > input:not([type])"
        names = f.page.locator(fields)
        if names.count() >= 2:
            names.nth(0).fill("Zuerst")
            names.nth(0).press("Tab")          # meldet und plant das Speichern
            f.settle()
            second = f.page.locator(fields).nth(1)
            second.click()
            f.page.keyboard.press("Control+a")
            f.page.evaluate("window.__field = document.activeElement")
            # Gewartet wird auf den Zustand, nicht auf die Uhr: das
            # Auto-Speichern ist durch, sobald nichts mehr offen ist.
            try:
                f.page.wait_for_function("() => !SC.dirty", timeout=15000)
            except Exception:
                pass                            # die Zusicherung meldet es genauer
            expect(not f.page.evaluate("SC.dirty"),
                   "der Entwurf wurde nicht von selbst gespeichert")
            kept = f.page.evaluate("""() => {
              const a = document.activeElement;
              return {same: a === window.__field,
                      all: a.selectionStart === 0 && a.selectionEnd === a.value.length
                           && a.value.length > 0};
            }""")
            expect(kept["same"], "das Auto-Speichern hat das Feld unter dem Cursor ersetzt")
            expect(kept["all"], "die Markierung im Namensfeld ist nach dem Speichern weg")
            # Weitertippen ersetzt die Markierung, und erst das Verlassen meldet
            # den Namen — kein halber Zwischenstand landet in den Daten.
            second.type("Getippt", delay=20)
            before_tab = f.page.evaluate("SC.items.map(i => i.name)") or []
            expect(not any(n.startswith("G") and n != "Getippt" for n in before_tab),
                   f"ein halber Name wurde uebernommen: {before_tab}")
            second.press("Tab")
            try:
                f.page.wait_for_function(
                    "() => SC.items.some(i => i.name === 'Getippt') && !SC.dirty",
                    timeout=15000)
            except Exception:
                pass
            expect("Getippt" in (f.page.evaluate("SC.items.map(i => i.name)") or []),
                   f"das Getippte kam nicht in den Daten an: "
                   f"{f.page.evaluate('SC.items.map(i => i.name)')}")

            # **Die Prioritaet ist ein Zahlenfeld, und das verraet seine
            # Markierung nicht** — `restoreFocus` konnte sie nach einem
            # Neuaufbau nicht zurueckgeben, und die naechste Ziffer hing an
            # die alte Zahl an. Ein unberuehrtes Zahlenfeld steht danach wieder
            # ganz markiert, so wie TAB es hinterlassen hatte.
            prio = "#scan-insp .scan-card input[type='number']"
            f.page.locator(prio).nth(1).click()
            f.page.keyboard.press("Control+a")
            f.page.evaluate("renderScans()")
            f.settle()
            expect(f.page.evaluate("document.activeElement.type") == "number",
                   "nach dem Neuaufbau steht der Fokus nicht im Prioritaetsfeld")
            f.page.keyboard.type("7")
            value = f.page.locator(prio).nth(1).input_value()
            expect(value == "7",
                   f"die Ziffer hing an die alte Prioritaet an statt sie zu ersetzen: {value!r}")
        else:
            error.append("keine zwei Item-Namensfelder fuer die Tipp-Probe")

        # **„Doppelt" gibt es nur unter eingeschalteten Items.** Ein
        # ausgeschaltetes nimmt am Scan nicht teil und konkurriert mit
        # niemandem — vorher stand an jedem geparkten Auto-Item „P99 doppelt".
        # Gerechnet wird mit den echten Funktionen der Seite auf einer
        # gestellten Liste; danach steht die echte wieder da.
        dup = f.page.evaluate("""() => {
          const keep = SC.items;
          SC.items = [
            {name: 'A', category: 'Auto', priority: 99, active: false},
            {name: 'B', category: 'Auto', priority: 99, active: false},
            {name: 'C', category: 'Helme', priority: 1, active: true},
            {name: 'D', category: 'Helme', priority: 1, active: true},
            {name: 'E', category: 'Helme', priority: 1, active: false},
          ];
          try {
            return {parked: priorityDuplicate(SC.items[0]),
                    active: priorityDuplicate(SC.items[2]),
                    parkedNextToActive: priorityDuplicate(SC.items[4]),
                    chipsAuto: priorityAllocation('Auto').filter((r) => r.duplicate).length,
                    chipsHelme: priorityAllocation('Helme').filter((r) => r.duplicate).length};
          } finally { SC.items = keep; }
        }""")
        expect(dup["parked"] == [],
               f"ein ausgeschaltetes Item meldet sich als doppelt: {dup['parked']}")
        expect(dup["active"] == ["D"],
               f"zwei eingeschaltete auf P1 werden nicht (nur) untereinander gemeldet: "
               f"{dup['active']}")
        expect(dup["parkedNextToActive"] == [],
               "ein ausgeschaltetes neben eingeschalteten meldet sich als doppelt")
        expect(dup["chipsAuto"] == 0 and dup["chipsHelme"] == 1,
               f"die Rangübersicht markiert anders als die Maske: {dup}")

        _tidy_columns(f, b, expect)
        error.extend(f.error)
    _first_scan(error, expect)
    return error


def _tidy_columns(f, b, expect):
    """Über jeder Liste steht nur, was sie betrifft, und „Items erkennen“ nicht dreimal."""
    head = "#scan-insp .scan-header"
    f.click_text(head + " .tab", "Scans")
    text = f.text(head)
    expect("Items erkennen" not in text and "Alle aus" not in text and "Sortieren" not in text,
           f"über den Scans stehen Knöpfe für die Items: {text!r}")
    f.click_text(head + " .tab", "Items")
    expect("Items erkennen" in f.text(head), "über den Items fehlt „Items erkennen“")
    f.click('[data-scan-step="4"]')
    seen = f.page.evaluate("[...document.querySelectorAll('#view-scans button')]"
                           ".filter(k => k.offsetParent && k.textContent.trim() === 'Items erkennen').length")
    expect(seen == 2, f"„Items erkennen“ steht {seen}-mal da")
    expect("erkannt" in f.text("#scan-step-4-status"), "der letzte Schritt nennt kein Ergebnis")

    # Ausgeschaltetes hinter das, was der Scan benutzt, auch wenn es „Auto“ heisst.
    names = list(b.items)
    for name in names:
        b.items[name].category = "Zange"
    b.items[names[0]].category, b.items[names[0]].enabled = "Auto", False
    f.page.evaluate("(async () => { await callScan('scan_data'); scanOrderForget(); await renderScans(); })()")
    f.settle()
    groups = f.page.eval_on_selector_all("#scan-insp .scan-category-field", "els => els.map(e => e.value)")
    expect(groups == ["Zange", "Auto"], f"ausgeschaltete Gruppe steht vorn: {groups}")

    # Übernehmen bleibt sichtbar, egal wie lang die Liste ist.
    f.page.set_viewport_size({"width": 1280, "height": 600})
    b.scan_learn_preview({"scope": "all"})
    f.page.evaluate("(async () => { await callScan('scan_data'); await renderScans(); })()")
    f.settle()
    spot = f.page.evaluate("""() => {
      const button = [...document.querySelectorAll('#scan-insp button')].find(b => b.textContent === 'Übernehmen');
      const r = button.getBoundingClientRect(), pane = document.getElementById('scan-insp');
      return [pane.scrollHeight > pane.clientHeight + 100, r.bottom <= innerHeight, pane.scrollTop];
    }""")
    expect(spot == [True, True, 0], f"„Übernehmen“ liegt ausserhalb des Fensters: {spot}")
    narrow = f.page.eval_on_selector(".scan-review-row .scan-review-category",
                                     "e => Math.round(e.getBoundingClientRect().width)")
    expect(narrow >= 90, f"die Kategorie ist nur {narrow}px breit")
    f.image("items_lernvorschau")

    # **Was im Feld steht, kommt an.** Die Seite las das Label statt des Felds: jede
    # getippte Priorität ging verloren, und erkannte Items fielen auf P1 zurück.
    known = [r["existing"] for r in b._learn_review if r["existing"]]
    expect(len(known) >= 2, f"die Vorschau erkennt nichts wieder: {known}")
    for name in known:
        b.items[name].priority = 5
    b.scan_learn_preview({"scope": "all"})
    f.page.evaluate("(async () => { await callScan('scan_data'); await renderScans(); })()")
    f.settle()
    f.page.locator(f'.scan-review-row[data-existing="{known[0]}"] input.scan-review-prio').first.fill("7")
    f.click_text("#scan-insp button", "Übernehmen")
    ranks = [b.items[name].priority for name in known]
    expect(ranks == [7] + [5] * (len(known) - 1), f"Prioritäten nach dem Übernehmen: {ranks}")


def _first_scan(error, expect):
    """Ohne Scan: ein Knopf auf der leeren Fläche, kein hervorgehobener, gesperrter Schritt."""
    from autoclicker.editors.sequence_studio.bridge import StudioBridge
    from autoclicker.models import Sequence
    b = StudioBridge(Sequence(name="Neuling"), Path("sequences/neuling/sequence.json"), "sequences")
    with Window(b) as f:
        f.tab("scans")
        expect(f.count(".scan-wizard-step.open") == 0, "ein gesperrter Schritt ist hervorgehoben")
        expect(f.page.is_hidden("#scan-name"), "Namensfeld ohne Scan")
        f.image("scans_leer")
        f.click_text("#scan-empty button", "Neuen Scan anlegen")
        expect(len(b.scans) == 1 and f.page.is_visible("#scan-step-1-body"),
               "der Knopf legt keinen Scan an oder öffnet Schritt 1 nicht")
        f.click('[data-scan-kind="icon"]')
        f.click_text("#scan-empty button", "Neuen Scan anlegen")
        expect(len(b.icon_scans) == 1, "bei den Icons legt derselbe Knopf nichts an")
        error.extend(f.error)


if __name__ == "__main__":
    main("Items", run)
