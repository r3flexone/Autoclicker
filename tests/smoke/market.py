"""Rauchtest Markt-Reiter: Zusammenfassung der Marktanalyse im Fenster.

Die Vertragssuite ruft `market_data()` direkt auf — also genau so, wie die Seite
es *nicht* tut. Was sie nicht sehen kann: ob der Reiter aufgeht, ob die Kacheln
und das Balkendiagramm gezeichnet werden, ob ein Klick auf eine Zeile den
Verlauf rechts austauscht, und ob ein Leerzustand den Start anbietet.
Gestartet wird die Analyse hier nicht — das wäre ein echter Netzzugriff.
"""

import json
import time
from pathlib import Path
from unittest.mock import patch

from ._bridge import Window, main, make_expect, sandbox


def _row(date, place, item, gear, standard=None, potion=None, sold_to="Spieler"):
    return {"date": date, "place": place, "item": item, "gear": gear,
            "standard": standard, "potion": potion,
            "with_potion": gear + potion if potion is not None else None,
            "sold_to": sold_to}


def _ritual():
    """Vier Items, zwei Rituale - Zahlen vom 09.12.2026."""
    def item(name, power, order, bid, now, price, npc):
        return {"item": name, "power": power, "order_rp_per_gold": order, "now_rp_per_gold": now,
                "avg_day": bid, "now_price": price, "bid": bid, "power_day": 2178675,
                "order_price": bid + 1 if bid else None, "npc_price": npc, "power_now": 69688}

    def purchase(name, required, gold, *buy):
        return {"ritual": name, "required": required, "gold": gold,
                "rp_per_gold": required / gold if gold else None,
                "buy": [dict(zip(("item", "pieces", "up_to", "gold", "power"), z)) for z in buy]}
    return {"lot": 20000,
            "items": [item("leather_trousers", 75, 1.563, 47, 0.886, 84.6, 40),
                      item("green_leather_trousers", 274, 2.425, 112, 0.858, 319.3, 250),
                      item("enchanted_trousers", 124, 1.292, 95, 1.204, 103, 80),
                      item("cursed_robe", 234, None, None, 1.005, 232.9, None)],
            "rituals": [purchase("marked_skull", 20000, 16579,
                                 ("enchanted_trousers", 156, 103, 16068, 19344),
                                 ("wizards_hat", 7, 73, 511, 672)),
                        purchase("shard_of_first_light", 1440000, None)]}


def setup(with_file=True):
    from autoclicker.editors.sequence_studio.bridge import StudioBridge
    from autoclicker.editors.sequence_studio.bridge_market import MARKET_SUMMARY_FILE
    from autoclicker.models import ClickPoint, LoopPhase, Sequence, SequenceStep

    sandbox("rauch_markt_")
    seq = Sequence(name="Farm", loop_phases=[LoopPhase(name="A", steps=[
        SequenceStep(point_id=1)])], points=[ClickPoint(id=1, x=100, y=100, name="A")])
    if with_file:
        now = "2026-12-02 20:25"
        top = [dict(_row(now, 1, "cooked_anglerfish", 288872, 112660, 8502),
                    source="Papier", rank_gold=297374),
               # Oak am 02.12.2026: Gebot 72 g, Schnitte 99 / 96 / 85 g, steigend.
               dict(_row(now, 2, "oak", 239043, 93227, 11053),
                    storage=17759, tools=20201,
                    gold_24h=180000, price_24h=61.5, price_24h_low=42, price_24h_high=72, day_share=2.4, day_verdict="knapp",
                    bid=72, avg_day=99, avg_week=96, avg_month=85, vs_month=-0.1529,
                    trend="steigend", gold_day=333313, gold_week=323213, gold_month=286178,
                    product="oak_log", tools_month=30000, storage_month=21000),
               _row(now, 3, "titanium_platebody", 190390, 76809, 6258, "NPC-Vendor")]
        history = top + [_row("2026-10-04 02:07", 1, "oak", 319845),
                         _row("2026-09-13 10:43", 1, "oak", 356880)]
        path = Path(MARKET_SUMMARY_FILE)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"created": now, "top": top, "history": history,
                                    "ritual": _ritual()}),
                        encoding="utf-8")
    return StudioBridge(seq, Path("sequences/farm/sequence.json"), "sequences")


def _check_planner(expect, error):
    from market_analysis import history, planner
    from autoclicker.editors.sequence_studio.bridge_market import MARKET_SUMMARY_FILE

    b = setup()
    path = Path(MARKET_SUMMARY_FILE)
    payload = json.loads(path.read_text(encoding="utf-8"))
    info = {1: dict(name="oak_log", base_value=1), 2: dict(name="iron_ore", base_value=30)}
    recipes = [dict(item_id=i, item_amount=1, name=v["name"], skill="Mining" if i == 2 else "Woodcutting",
                    base_time_ms=36000, costs=[], level=10, xp=50) for i, v in info.items()]
    payload["planner"] = planner.snapshot(recipes, {}, info, {},
                                          {1: {"highestBuyPricesWithVolume": [{"key": 100, "value": 150}],
                                               "tradeVolume1Day": 1000}}, {},
                                          {1: dict(price=100, low=95, high=110, days=30, trend=.12)})
    payload["ritual"]["offers"] = [[1, "oak_log", 100, 10, 300]]
    path.write_text(json.dumps(payload), encoding="utf-8")
    with Window(b) as f:
        f.tab("market")
        f.page.wait_for_selector(".farm-item", timeout=5000)
        # **Ein Tag ist der Einstieg, die einzelne Stunde steht zuletzt.**
        hours = f.page.eval_on_selector_all(".farm-controls .segment:first-child button",
                                            "els => els.map(e => e.textContent + (e.matches('.on') ? '*' : ''))")
        expect(hours == ["48 h", "24 h*", "12 h", "8 h", "4 h", "1 h"], f"Dauer falsch: {hours!r}")
        f.click_text(".farm-controls button", "1 h")
        f.page.wait_for_function("farm.result.hours === 1 && !farm.busy")
        f.settle()
        expect("Oak Log" in f.text(".farm-entry:first-child"), "Stundenranking fehlt")
        expect("NPC · sicher" in f.text(".farm-entry:last-child"), "NPC-Verkauf fälschlich geschätzt")
        expect(f.page.eval_on_selector_all(".farm-controls button", "els => els.every(e => e.offsetHeight < 40)"),
               "Stunden oder Verkaufsart umbrechend")
        # **Das Marktvolumen steht neben der eigenen Menge**, in der Liste und als Balken rechts.
        expect("Gesucht 150 · du 67 %" in f.text(".farm-entry:first-child")
               and "NPC kauft unbegrenzt" in f.text(".farm-entry:last-child"),
               "Volumen fehlt in der Liste: " + f.text(".farm-list"))
        # **Neben dem heutigen Preis steht, was er sonst war**, und wohin er geht.
        expect("Meist 95 bis 110 g · steigt 12 %" in f.text(".farm-entry:first-child")
               and "Meist" not in f.text(".farm-entry:last-child"),
               "Üblicher Preis fehlt oder steht beim NPC: " + f.text(".farm-list"))
        expect(all(t in f.text("#mkt-right") for t in ("Preis über 30 Tage", "Üblich", "100 g")),
               "Üblicher Preis fehlt rechts: " + f.text("#mkt-right"))
        words = f.page.evaluate("""() => [farmTrend(.03), farmTrend(-.24), farmWarning({high: true}),
            farmRisk({high: true, coverage: 1}), farmRisk({high: false, coverage: 1})]""")
        expect(words == ["stabil", "fällt 24 %", "Preis gerade hoch", True, False],
               f"Trend oder Warnung falsch: {words!r}")
        volume = f.page.eval_on_selector_all(".farm-volume > div", """els => els.map(e =>
            [e.querySelector("b").textContent, Math.round(parseFloat(e.querySelector("i").style.width))])""")
        expect(volume == [["100", 10], ["1.000", 100], ["150", 15], ["\u2014", 0]],
               f"Volumenbalken falsch: {volume!r}")
        # Mit Geduld zählt der Tageshandel; über dem Ganzen steht kein Prozentwert mehr.
        lines = f.page.evaluate("""() => [
            {channel: "Angebot", units: 100, volume: 1000, demand: 150},
            {channel: "Spieler", units: 32648, volume: 2057, demand: 172203},
            {channel: "Spieler + NPC", units: 400, volume: 90, demand: 160}].map(farmVolumeLine)""")
        expect(lines == ["Handel 1k/Tag · du 10 %", "Gesucht 172k · du 19 %", "Gesucht 160 · du 2,5×"],
               f"Eigene Menge am Falschen gemessen: {lines!r}")
        amounts = f.page.evaluate("[222.222, 5333.333, 10.4167, 0.0125].map((q) => farmAmount(q))")
        expect(amounts == ["222 Stück", "5.333 Stück", "10,42 Stück", "0,0125 Stück"],
               f"Stückzahl liest sich wie eine Tausenderzahl: {amounts!r}")
        f.click(".farm-entry:last-child .farm-item")
        expect("NPC kauft unbegrenzt" in f.text(".farm-volume"), "NPC-Verkauf ohne Hinweis zum Volumen")
        f.click(".farm-entry:first-child .farm-item")
        f.image("markt_plan")
        # **Beim Zählen im Stundenfeld bleiben Feld und alte Zahlen stehen.** Die alten
        # nennen ihre eigene Dauer, und nach zwei schnellen Schritten gilt der letzte.
        during = f.page.evaluate("""() => {
            const field = document.querySelector("#mkt-middle [aria-label='Stunden']");
            window.hoursField = field; window.planGaps = 0;
            window.planWatch = new MutationObserver(() => {
                if (!document.querySelector(".farm-entry")) window.planGaps++;
            });
            window.planWatch.observe(document.querySelector("#mkt-middle"), {childList: true, subtree: true});
            field.focus();
            for (const hours of ["2", "4"]) {
                field.value = hours;
                field.dispatchEvent(new Event("change", {bubbles: true}));
            }
            return [document.querySelector(".farm-body").ariaBusy,
                    document.querySelector(".farm-body .mkt-tiles").textContent.includes("Gewinn in 1 h"),
                    document.querySelector(".farm-controls .segment .on")?.textContent];
        }""")
        expect(during == ["true", True, "4 h"], f"Während des Rechnens falsch beschriftet: {during!r}")
        f.page.wait_for_selector(".farm-body[aria-busy=false]", timeout=10000)
        kept = f.page.evaluate("""() => { window.planWatch.disconnect(); return [window.planGaps,
            window.hoursField.isConnected && document.activeElement === window.hoursField,
            document.querySelector(".farm-body .mkt-tiles").textContent.includes("Gewinn in 4 h"),
            document.querySelector("#mkt-right").textContent.includes("in 4 h")]; }""")
        expect(kept == [0, True, True, True], f"Planen beim Stundenschritt leer oder Feld ersetzt: {kept!r}")
        f.click("#mkt-left details summary")
        f.page.fill("[aria-label='Werkzeug (%)']", "4")
        f.click("#mkt-left details summary")
        expect("angepasst" in f.text("#mkt-left summary"), "Kontoboni nicht gespeichert")
        f.click_text(".farm-controls button", "24 h")
        expect("Iron Ore" in f.text(".farm-entry:first-child"), "Tagesranking unverändert")
        f.page.select_option("[aria-label='Absatzrisiko']", "high")
        expect(f.count(".farm-entry") == 1 and "Oak Log" in f.text(".farm-entry"), "Absatzrisiko falsch")
        f.page.select_option("[aria-label='Skill']", "Mining")
        expect("Keine passenden Produkte" in f.text("#mkt-middle"), "Widersprüchliche Filter ignoriert")
        f.click_text("#mkt-left button", "Filter zurücksetzen")
        f.click(".farm-entry:first-child .farm-star")
        expect(f.count('.farm-star[aria-pressed="true"] svg.icon-star') == 1, "Favoritenstern fehlt")
        f.page.fill("[aria-label='Item suchen']", "oak")
        expect(f.count(".farm-entry") == 1 and "Oak Log" in f.text("#mkt-right"), "Suche oder Details falsch")
        f.click_text("#mkt-left button", "Filter zurücksetzen")
        f.click(".farm-fields input[type=checkbox]")
        expect(f.count(".farm-entry") == 1 and "Iron Ore" in f.text("#mkt-right"), "Favoriten falsch")
        f.page.evaluate("farmWrites")
        saved = b.market_data()["preferences"]
        expect(saved["stars"].get("2") and saved["filters"].get("only")
               and saved["account"].get("EQUIPPED_TOOL_BONUS") == 4, "Einstellungen nicht übernommen")
        f.click_text(".mkt-topic button", "Vergleich")
        expect("Keine Messwerte" in f.text(".farm-plot"), "Fehlende Messwerte nicht erklärt")
        db = history.open_db(str(path.with_name("market_history.sqlite")))
        try:
            with history.run_ctx(db) as run:
                history.write_items(db, run, [dict(item="a", item_id=1, gold_h_real=800, rang=2),
                                              dict(item="b", item_id=2, gold_h=500, rang=1)])
        finally:
            db.close()
        f.page.select_option("[aria-label='Vergleich']", "1")
        f.settle()
        expect(f.count(".farm-plot circle") == 2, "Vergleich enthält nicht beide Produkte")
        # Anfang und Ende standen als EIN Text da: „2026-12-032026-12-27“.
        ends = f.page.eval_on_selector_all(".farm-plot > .farm-pair > span", "els => els.map(e => e.textContent)")
        expect(len(ends) == 2 and all(len(d) == 8 and d[2] == "." for d in ends),
               f"Zeitraum unter dem Diagramm unlesbar: {ends!r}")
        f.page.select_option("[aria-label='Messwert']", "place")
        f.click_text(".farm-controls button", "7 T")
        f.page.locator(".farm-plot circle").first.focus()
        expect("Iron Ore" in f.text(".farm-plot [role=status]"), "Kein Tageswert beim Fokussieren")
        f.click_text(".mkt-topic button", "Planen")
        f.page.set_viewport_size({"width": 960, "height": 540})
        f.image("markt_plan_960")
        expect(f.page.eval_on_selector("#mkt-middle", "e => e.scrollWidth <= e.clientWidth"),
               "Planer läuft seitlich über")
        f.page.set_viewport_size({"width": 1500, "height": 900})
        f.click_text(".mkt-topic button", "Ritual Power")
        # **Farmen: selbst opfern gegen verkaufen und RP kaufen.** Eiche 100 RP und 100 g,
        # Eisenerz 400 RP und nur der NPC-Preis.
        f.click_text("#mkt-middle .segment button", "Selbst farmen")
        expect("Analyse einmal neu starten" in f.text("#mkt-middle"), "Alter Lauf ohne RP-Werte nicht erklärt")
        payload["ritual"].update(power={"1": 100, "2": 400}, offers=[[1, "oak_log", 100, 100, 300]])
        path.write_text(json.dumps(payload), encoding="utf-8")
        f.tab("editor")
        f.tab("market")
        f.page.wait_for_selector(".mkt-ritual.farm", timeout=5000)
        f.click_text(".farm-controls button", "1 h")
        first = ".mkt-ritual.farm .mkt-ritual-row:nth-of-type(2)"
        # Zwei Wege in RP, jeder mit seinen Schritten; der bessere ist gewählt und sortiert.
        direct, market = f.page.eval_on_selector_all(".mkt-route", "els => els.map(e => e.innerText)")
        expect(all(t in direct for t in ("40.000 RP/h", "Farmen", "Iron Ore", "Opfern", "Bringt mehr RP"))
               and "Kaufen" not in direct, f"Direkter Weg unklar: {direct!r}")
        steps = [market.find(t) for t in ("Farmen", "Oak Log", "Verkaufen", "Kaufen", "Opfern")]
        expect(-1 not in steps and steps == sorted(steps) and "Bringt mehr" not in market,
               f"Weg über den Markt unklar: {market!r}")
        expect("Iron Ore" in f.text(first) and "40.000" in f.text(first + " .better"),
               "Besserer Weg sortiert nicht: " + f.text(first))
        f.click_text(".mkt-route", "Über den Markt")
        expect("Oak Log" in f.text(first) and "Über den Markt" in f.text(".mkt-route.on"),
               "Klick auf den Weg sortiert nicht um: " + f.text(first))
        f.image("markt_ritual_farmen")
        # **Die drei Knöpfe bleiben beim Wechsel stehen**, sonst springen sie unter der Maus weg.
        places = f.page.evaluate("""() => ["Sofort kaufen", "Kaufgebot", "Selbst farmen"].map(name => {
            const find = () => [...document.querySelectorAll("#mkt-middle .segment button")]
                .find(b => b.textContent === name);
            find().click();
            const r = document.querySelector(".mkt-basis.ritual").getBoundingClientRect();
            return [r.left, r.top, r.width].join();
        })""")
        expect(len(set(places)) == 1, f"Umschalter springt beim Wechsel: {places!r}")
        # **Der erste Wechsel auf „Selbst farmen“ steht sofort fertig da**: gerechnet wird
        # schon, sobald „Ritual Power“ offen ist.
        f.click_text("#mkt-middle .segment button", "Sofort kaufen")
        f.page.evaluate("() => { ritualFarm.key = ''; ritualFarm.result = null; marketRenderMiddle(); }")
        f.settle()
        expect(f.page.evaluate("""() => {
            [...document.querySelectorAll("#mkt-middle .segment button")]
                .find(b => b.textContent === "Selbst farmen").click();
            return !!document.querySelector(".mkt-ritual.farm"); }"""),
               "Selbst farmen beim ersten Wechsel nicht fertig")
        # **Das Level-Feld bleibt stehen, die alten Zahlen auch**, bis die neuen da sind.
        # Zwei schnelle Schritte: gerechnet wird nacheinander, es gilt der letzte.
        f.page.evaluate("""() => {
            const field = document.querySelector("#mkt-middle [aria-label='Max. Level']");
            window.levelField = field; window.farmGaps = 0;
            window.farmWatch = new MutationObserver(() => {
                if (!document.querySelector(".mkt-ritual.farm .mkt-ritual-row:nth-of-type(2)")) window.farmGaps++;
            });
            window.farmWatch.observe(document.querySelector("#mkt-middle"), {childList: true, subtree: true});
            field.focus();
            for (const level of ["119", "120"]) {
                field.value = level;
                field.dispatchEvent(new Event("change", {bubbles: true}));
            }
        }""")
        expect(f.page.evaluate("document.querySelector('.mkt-farm-body').ariaBusy") == "true",
               "Laufende Rechnung nicht gekennzeichnet")
        f.page.wait_for_selector(".mkt-farm-body[aria-busy=false]", timeout=10000)
        kept = f.page.evaluate("""() => { window.farmWatch.disconnect(); return [window.farmGaps,
            window.levelField.isConnected && document.activeElement === window.levelField,
            ritualFarm.key.endsWith("|120")]; }""")
        expect(kept == [0, True, True], f"Kachel beim Level-Schritt leer oder Feld ersetzt: {kept!r}")
        # Eine ungültige Zahl fällt auf die letzte gültige zurück, nicht auf die vom Aufbau.
        f.page.evaluate("""() => { levelField.value = "121";
            levelField.dispatchEvent(new Event("change", {bubbles: true})); }""")
        expect(f.page.evaluate("levelField.value") == "120", "Ungültiges Level setzt falsch zurück")
        f.page.evaluate("""() => { levelField.value = "";
            levelField.dispatchEvent(new Event("change", {bubbles: true})); }""")
        f.settle()
        f.page.set_viewport_size({"width": 960, "height": 540})
        expect(f.page.eval_on_selector("#mkt-middle", "e => e.scrollWidth <= e.clientWidth")
               and min(f.page.eval_on_selector_all(
                   ".mkt-ritual-name", "els => els.map(e => e.getBoundingClientRect().width)")) > 90,
               "Farmen passt nicht in den Viertelbildschirm")
        f.image("markt_ritual_farmen_960")
        f.page.set_viewport_size({"width": 1500, "height": 900})
        # **Jedes Ritual steht genau einmal da**, und die Zahl daneben rechnet ohne extra Knopf.
        expect(f.text("#mkt-right").count("Marked Skull") == 1 and f.count("#mkt-right details") == 0,
               "Ritual steht doppelt: " + f.text("#mkt-right"))
        f.page.evaluate("window.riteField = document.querySelector(\"[aria-label='Marked Skull']\")")
        for label, value in (("Schon vorhandene RP", "500"), ("Marked Skull", "2"), ("Marked Skull", "1")):
            f.page.fill(f"[aria-label='{label}']", value)
            f.page.press(f"[aria-label='{label}']", "Tab")
        f.page.wait_for_selector(".mkt-rite-result[aria-busy=false] .farm-check", timeout=10000)
        expect(f.page.evaluate("window.riteField.isConnected"), "Zahlenfeld beim Rechnen ersetzt")
        expect("195 Stück Oak Log" in f.text("#mkt-right"), "RP-Einkauf mit Vorrat falsch")
        f.page.evaluate("""Object.defineProperty(navigator, 'clipboard', {
            value: {writeText: async text => { window.copiedList = text; }}
        })""")
        f.click_text("#mkt-right button", "Liste kopieren")
        expect("195 Stück Oak Log" in f.page.evaluate("window.copiedList"), "Falscher Inhalt der Kopie")
        f.click("#mkt-right input[type=checkbox]")
        expect(f.count("#mkt-right input:checked") == 1, "Einkauf nicht abhakbar")
        with patch.object(b, "_market_start", return_value=b.market_data()) as start:
            f.click_text("#mkt-left button", "Analyse starten")
            start.assert_called_once_with({"EQUIPPED_TOOL_BONUS": 4})
        error.extend(f.error)
    # Neues Fenster ohne Webspeicher übernimmt die gespeicherten Einstellungen. Ein
    # Level über dem Höchsten im Spiel stammt aus einem älteren Studio.
    saved = b.market_data()["preferences"]
    saved["filters"]["level"] = 186
    b.market_preferences({"stars": {}, "account": {}, "filters": {}, **saved})
    with Window(b) as f:
        f.tab("market")
        f.page.wait_for_selector(".farm-item", timeout=5000)
        expect(f.count(".farm-entry") == 1 and "Iron Ore" in f.text(".farm-entry"),
               "Favorit oder Filter nach Neustart verloren")
        expect(f.page.input_value("#mkt-left [aria-label='Max. Level']") == "120",
               "Gespeichertes Level über 120 nicht begrenzt")
        error.extend(f.error)


def _check_buy_or_make(expect, error):
    """Barren aus gekauftem Holz und selbst abgebautem Erz: jede Zutat steht in genau
    dem Block, in den sie gehört."""
    from market_analysis import planner
    from autoclicker.editors.sequence_studio.bridge_market import MARKET_SUMMARY_FILE

    b = setup()
    path = Path(MARKET_SUMMARY_FILE)
    payload = json.loads(path.read_text(encoding="utf-8"))
    info = {1: dict(name="oak_log", base_value=1), 2: dict(name="iron_ore", base_value=1),
            3: dict(name="iron_bar", base_value=900), 4: dict(name="flux", base_value=1)}
    # 50,2 Barren benötigen 100,4 Holz und eine kleine Menge Flussmittel.
    recipes = [dict(item_id=i, item_amount=1, name=info[i]["name"], skill=skill,
                    base_time_ms=1_800_000 / 50.2, level=10, xp=50,
                    costs=[dict(Item=c, Amount=q) for c, q in costs])
               for i, skill, costs in ((2, "Mining", ()), (3, "Smithing", ((1, 2), (2, 1), (4, .002 / 50.2))))]
    books = {1: {"lowestSellPricesWithVolume": [{"key": 90, "value": 25}, {"key": 110, "value": 5000}]},
             4: {"lowestSellPricesWithVolume": [{"key": 1000, "value": 1}]}}
    payload["planner"] = planner.snapshot(recipes, {}, info, {}, books, {})
    path.write_text(json.dumps(payload), encoding="utf-8")
    with Window(b) as f:
        f.tab("market")
        f.page.wait_for_selector(".farm-item", timeout=5000)
        # Von Haus aus nur, was man selbst farmt; der Zukauf steht hinter dem Filter.
        expect("Iron Ore" in f.text(".farm-list") and "Iron Bar" not in f.text(".farm-list"),
               "Zukauf steht ungefragt in der Liste: " + f.text(".farm-list"))
        f.page.select_option("[aria-label='Herstellung']", "any")
        f.click_text(".farm-controls button", "1 h")
        f.page.wait_for_function("farm.result.hours === 1 && !farm.busy")
        f.settle()
        entry = f.text(".farm-entry:first-child")
        expect("Einsatz 11k g · 2 % vom Angebot" in entry and "Nur einmal möglich" not in entry,
               "Zukauf ohne Einsatz oder Anteil: " + entry)
        lines = f.page.evaluate("""() => [.4, .97].map(share => farmWarning(
            {scarce: ["erz", share], channel: "Spieler", coverage: 1}))""")
        expect(lines == ["Gebote reichen", "Nur einmal möglich"], f"Leergekauftes Angebot: {lines!r}")
        buy, make = (f.page.locator(".farm-part").nth(i) for i in (0, 1))
        text = buy.inner_text(), make.inner_text()
        expect("Das kaufst du" in text[0] and "Oak Log" in text[0] and "101 Stück · bis 110 g" in text[0]
               and "10.544 g" in text[0] and "Iron" not in text[0], "Einkauf falsch: " + text[0])
        expect("0,002 Stück" in text[0], "Kleine Bestellmenge als null angezeigt")
        expect("50,2 Stück" in f.text("#mkt-middle .mkt-tiles") and "50,2 Stück" in text[1],
               "Produktionsmenge gerundet")
        expect("Das machst du selbst" in text[1] and "Iron Ore" in text[1] and "Iron Bar" in text[1]
               and "Oak" not in text[1], "Eigene Schritte falsch: " + text[1])
        f.page.set_viewport_size({"width": 960, "height": 540})
        f.image("markt_kaufen_960")
        expect(f.page.eval_on_selector("#mkt-right", "e => e.scrollWidth <= e.clientWidth"),
               "Details laufen seitlich über")
        f.page.set_viewport_size({"width": 1500, "height": 900})
        f.image("markt_kaufen")
        # Der Planer rechnet Zukauf mit, die Rangliste der Läufe nicht. Beide nannten
        # ihr eigenes „bestes“ Item, und nirgends stand, worin sie sich unterscheiden.
        expect("mit Zukauf" in f.text(".farm-body .mkt-tile:first-child"),
               "Die beste Farm sagt nicht, dass sie Zukauf braucht: "
               + f.text(".farm-body .mkt-tile:first-child"))
        expect("selbst gefarmt" in f.text("#mkt-left .section.growing"),
               "Die Läufe sagen nicht, was ihr Rang meint")
        f.click(".farm-entry:last-child .farm-item")
        expect("Nichts, du machst alles selbst" in buy.inner_text(), "Leerer Einkauf nicht erklärt")
        error.extend(f.error)


@patch("autoclicker.editors.sequence_studio.bridge_market._repo_root", new=Path.cwd)
def run():
    error = []
    expect = make_expect(error)

    with Window(setup()) as f:
        f.tab("market")

        expect(f.count("#mkt-middle .mkt-tile") == 4,
               f"4 Kacheln erwartet, da: {f.count('#mkt-middle .mkt-tile')}")
        middle = f.text("#mkt-middle")
        expect("297.374" in middle and "Grösster Trank-Bonus" in middle,
               f"die Kacheln nennen nicht das Beste: {middle[:200]!r}")
        expect("Schätzung" in f.text(".mkt-row:nth-of-type(1) .mkt-badge")
               and "Schätzung" in f.text(".mkt-tile:nth-of-type(2)"),
               "der Papierwert muss in Rangzeile und Spitzenkachel erkennbar sein")
        expect(f.count(".mkt-row") == 3, f"3 Zeilen erwartet, da: {f.count('.mkt-row')}")
        # EIN Balken je Zeile, gestapelt: grau (ohne Ausruestung), blau, Trank.
        expect(f.count(".mkt-row .mkt-bar") == 3,
               f"ein Balken je Zeile erwartet, da: {f.count('.mkt-row .mkt-bar')}")
        expect(f.count(".mkt-bar .mkt-standard") == 3 and f.count(".mkt-bar .mkt-gear") == 3
               and f.count(".mkt-bar .mkt-storage") == 3 and f.count(".mkt-bar .mkt-tools") == 3
               and f.count(".mkt-bar .mkt-potion") == 3,
               "nicht jeder Balken traegt alle fuenf Stufen")
        tools = f.page.eval_on_selector_all(
            ".mkt-bar .mkt-tools", "els => els.map(e => e.getBoundingClientRect().width)")
        expect(tools[1] > 0 and tools[0] == 0, f"nur oak hat einen Werkzeug-Bonus: {tools!r}")
        # Das Lager-Stueck hat nur oak (17.759) - und es steckt IM blauen Wert.
        storage = f.page.eval_on_selector_all(
            ".mkt-bar .mkt-storage", "els => els.map(e => e.getBoundingClientRect().width)")
        expect(storage[1] > 0 and storage[0] == 0 and storage[2] == 0,
               f"nur oak hat einen Lager-Bonus: {storage!r}")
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
        expect("Analyse starten" in left and "Letzter Lauf · 02.12.26 20:25" in left,
               f"links fehlen Start und Stand: {left[:200]!r}")
        expect("−15 % ↗" in f.text(".mkt-row:nth-of-type(2)"),
               f"die Marke Gebot gegen Monatsschnitt fehlt: {f.text('.mkt-row:nth-of-type(2)')!r}")
        f.image("markt")
        # **Der Stückpreis steht neben dem Balken** und folgt der Basis; beim
        # NPC-Verkauf steht keiner. Die Knöpfe: 24 h ganz hinten.
        oak_price = ".mkt-row:nth-of-type(2) .mkt-price"
        expect(f.text(oak_price) == "72 g", f"Stückpreis von oak (Gebot): {f.text(oak_price)!r}")
        expect(f.text(".mkt-row:nth-of-type(3) .mkt-price") == "", "beim NPC steht kein Stückpreis")
        buttons = f.page.eval_on_selector_all("#mkt-middle .mkt-basis .segment button",
                                              "els => els.map(e => e.textContent.trim())")
        expect(buttons == ["Jetzt", "Ø Tag", "Ø Woche", "Ø Monat", "24 h"],
               f"Reihenfolge der Preisknöpfe: {buttons!r}")

        # **Umschalten auf den Monatsschnitt verlaengert oak** (286.178 statt
        # 239.043) — und ohne Schnitt (nicht gemessen) wird eine Zeile blass.
        bar = ".mkt-row:nth-of-type(2) .mkt-bar"
        length = ("b => [...b.children].reduce((s, c) => s + c.getBoundingClientRect().width, 0)")
        before = f.page.eval_on_selector(bar, length)
        piece = "b => b.getBoundingClientRect().width"
        tools_now = f.page.eval_on_selector(bar + " .mkt-tools", piece)
        storage_now = f.page.eval_on_selector(bar + " .mkt-storage", piece)
        f.click_text("#mkt-middle .segment button", "Ø Monat")
        after = f.page.eval_on_selector(bar, length)
        # **Werkzeuge und Lager folgen dem Preis** (die Planke zum Planken-Schnitt):
        # die Achse bleibt beim Umschalten stehen, also wachsen sie im Verhältnis.
        tools_month = f.page.eval_on_selector(bar + " .mkt-tools", piece)
        storage_month = f.page.eval_on_selector(bar + " .mkt-storage", piece)
        expect(abs(tools_month / tools_now - 30000 / 20201) < 0.03,
               f"Werkzeuge zum Ø Monat: {tools_now} -> {tools_month}")
        expect(abs(storage_month / storage_now - 21000 / 17759) < 0.03,
               f"Lager zum Ø Monat: {storage_now} -> {storage_month}")
        expect(after > before * 1.1, f"zum Monatsschnitt muss oak laenger sein: {before} -> {after}")
        expect(f.text(oak_price) == "85 g", f"Stückpreis zum Ø Monat: {f.text(oak_price)!r}")
        # **Das Rot bleibt**, im selben Verhältnis wie beim Gebot (93.227 / 239.043).
        red = f.page.eval_on_selector(
            bar, "b => b.querySelector('.mkt-standard').getBoundingClientRect().width"
            " / [...b.children].slice(0, 4).reduce((s, c) => s + c.getBoundingClientRect().width, 0)")
        expect(abs(red - 93227 / 239043) < 0.02, f"das Rot fehlt beim Ø Monat: {red:.3f}")
        expect("Was-wäre-wenn" in f.text("#mkt-middle"), "der Hinweis aufs Was-wäre-wenn fehlt")
        expect(f.count(".mkt-row.no-value") == 2,
               f"zwei Zeilen ohne Schnitt erwartet, da: {f.count('.mkt-row.no-value')}")
        f.image("markt_monat")
        f.click_text("#mkt-middle .segment button", "24 h")
        day = f.page.eval_on_selector(bar, length)
        expect(day < before * 0.9, f"ueber 24 h muss oak kuerzer sein: {before} -> {day}")
        expect("Ein ganzer Tag durchs Buch" in f.text("#mkt-middle"), "der Hinweis zum 24-h-Test fehlt")
        # Bei 24 h die Spanne durchs Buch, das Mittel im Tooltip.
        expect(f.text(oak_price) == "42–72 g", f"Preisspanne über 24 h: {f.text(oak_price)!r}")
        tip = f.page.eval_on_selector(oak_price, "e => e.title")
        expect("61,5 g" in tip, f"das Mittel fehlt im Tooltip: {tip!r}")
        fits = f.page.eval_on_selector(oak_price, "e => e.scrollWidth <= e.clientWidth")
        expect(fits, "die Spanne passt nicht in ihre Spalte")
        f.image("markt_24h")
        f.click_text("#mkt-middle .segment button", "Jetzt")
        # Die Marke: oak ist "knapp" (~), die anderen ohne Messung ohne Zeichen.
        expect(f.count(".mkt-day.tight") == 1
               and f.count(".mkt-row:nth-of-type(2) .mkt-day.tight .icon-warn") == 1,
               "die 24-h-Marke von oak fehlt")
        # **Die Legende passt in eine Zeile** - ein Wort je Eintrag, der Rest im Tooltip.
        rows = f.page.eval_on_selector(
            ".mkt-legend", "e => new Set([...e.children].map(c => c.offsetTop)).size")
        expect(rows == 1, f"die Legende bricht um: {rows} Zeilen")
        # **Die Legende schaltet**: Trank aus -> kein Gold mehr in den Balken, die
        # Zeilen bleiben stehen; nochmal -> zurück.
        potion = ("els => els.map(e => e.getBoundingClientRect().width)")
        expect(max(f.page.eval_on_selector_all(".mkt-bar .mkt-potion", potion)) > 0,
               "vor dem Ausschalten muss es einen Trank-Anteil geben")
        f.click_text("#mkt-middle .mkt-legend-item", "Trank")
        expect(max(f.page.eval_on_selector_all(".mkt-bar .mkt-potion", potion)) == 0,
               "ausgeschaltet darf der Trank nicht mehr gezeichnet werden")
        expect(f.count(".mkt-legend-item.off") == 1 and f.count(".mkt-row") == 3,
               "ausgeschaltet: genau ein Eintrag blass, alle Zeilen noch da")
        f.image("markt_ohne_trank")
        f.click_text("#mkt-middle .mkt-legend-item", "Trank")
        expect(f.count(".mkt-legend-item.off") == 0
               and max(f.page.eval_on_selector_all(".mkt-bar .mkt-potion", potion)) > 0,
               "der zweite Klick holt den Trank nicht zurück")
        # **Der Standard ist immer da** - sein Eintrag ist kein Schalter.
        expect(f.count(".mkt-legend button.mkt-legend-item") == 4
               and f.count(".mkt-legend .mkt-legend-item.fixed") == 1,
               "vier Schalter und ein fester Standard erwartet")
        # **Werkzeuge und Lager aus: oak wird kürzer** - um genau ihre Stücke,
        # und das Rot bleibt.
        whole = ("els => els.map(b => [...b.children].reduce("
                 "(s, c) => s + c.getBoundingClientRect().width, 0))")
        before = f.page.eval_on_selector_all(".mkt-row .mkt-bar", whole)
        extra = [t + s for t, s in zip(
            f.page.eval_on_selector_all(".mkt-bar .mkt-tools", potion),
            f.page.eval_on_selector_all(".mkt-bar .mkt-storage", potion))]
        f.click_text("#mkt-middle .mkt-legend-item", "Werkzeuge")
        f.click_text("#mkt-middle .mkt-legend-item", "Lager")
        after = f.page.eval_on_selector_all(".mkt-row .mkt-bar", whole)
        expect(extra[1] > 0 and all(abs(b - e - a) < 1 for b, e, a in zip(before, extra, after)),
               f"Werkzeuge/Lager aus muss um ihr Stück kürzen: {before!r} -> {after!r}")
        # **Ausrüstung aus: nur noch Rot** (und der Trank).
        f.click_text("#mkt-middle .mkt-legend-item", "Ausrüstung")
        blue = f.page.eval_on_selector_all(".mkt-bar .mkt-gear", potion)
        red = f.page.eval_on_selector_all(".mkt-bar .mkt-standard", potion)
        expect(max(blue) == 0 and min(red) > 0, f"ohne Ausrüstung: Blau {blue!r}, Rot {red!r}")
        f.image("markt_nur_standard")
        for label in ("Werkzeuge", "Lager", "Ausrüstung"):
            f.click_text("#mkt-middle .mkt-legend-item", label)
        expect(f.count(".mkt-legend-item.off") == 0, "nicht alles kommt zurück")
        expect(f.count(".mkt-row.no-value") == 0, "zurueck beim Gebot ist keine Zeile blass")

        # **Ein Klick auf eine Zeile tauscht den Verlauf aus** — oak stand in
        # drei Laeufen oben.
        f.click(".mkt-row:nth-of-type(2)")
        expect(f.count(".mkt-row.on") == 1, "genau eine Zeile muss gewaehlt sein")
        right = f.text("#mkt-right")
        expect(right.count("Platz") == 3, f"der Verlauf von oak fehlt: {right[:300]!r}")
        expect(f.page.eval_on_selector("#mkt-right select", "e => e.value") == "oak",
               "die Auswahl rechts folgt dem Klick nicht")
        expect("VERLAUF VON OAK LOG" in right, f"der Titel nennt das Produkt nicht: {right[:80]!r}")
        # Angezeigt wird das Produkt, gewählt bleibt das Rezept (Schlüssel des Verlaufs).
        expect("Oak Log" in f.text(".mkt-row:nth-of-type(2)"), "die Zeile nennt das Produkt nicht")
        f.image("markt_verlauf")

        # **Ein Klick auf einen Lauf links zeigt dessen Auswertung.** Drei Läufe:
        # der letzte und zwei ältere (nur oak bzw. oak stand oben).
        expect(f.count("#mkt-left .rep-session") == 3,
               f"3 Läufe erwartet, da: {f.count('#mkt-left .rep-session')}")
        f.click_text("#mkt-middle .segment button", "Ø Monat")
        f.click("#mkt-left .rep-session:nth-of-type(2)")
        middle = f.text("#mkt-middle")
        expect("Lauf vom 04.10.26 02:07" in middle and f.count(".mkt-row") == 1,
               f"der ältere Lauf steht nicht in der Mitte: {middle[:300]!r}")
        expect("ohne Standard und Trank" in middle,
               "ein Lauf von vor der Erfassung muss das sagen")
        expect(f.count(".mkt-row.no-value") == 0 and f.count(".mkt-basis") == 0
               and f.page.eval_on_selector(".mkt-row .mkt-gear", piece) > 0,
               "ein älterer Lauf muss seine verfügbare Preisbasis zeigen")
        expect(f.count("#mkt-left .rep-session.on") == 1, "genau ein Lauf muss gewählt sein")
        f.image("markt_alter_lauf")
        expect(f.count(".mkt-topic") == 0, "ein älterer Lauf hat keine Ritual Power zu zeigen")
        f.click("#mkt-left .rep-session:nth-of-type(1)")
        expect(f.count(".mkt-row") == 3, "zurück auf den letzten Lauf fehlen die Zeilen")

        # **Ritual Power ist das zweite Thema im selben Reiter**: Mitte die
        # Rangliste, rechts der Einkauf statt des Verlaufs.
        f.click_text("#mkt-middle .mkt-topic button", "Ritual Power")
        names = ("els => els.map(e => e.textContent)")
        listed = f.page.eval_on_selector_all(".mkt-ritual-name", names)
        expect(listed == ["Enchanted Trousers", "Cursed Robe", "Leather Trousers",
                          "Green Leather Trousers"],
               f"der Standard ist, was man sofort kaufen kann, das Beste oben: {listed!r}")
        expect("1,20" in f.text(".mkt-ritual-row:nth-of-type(2)"),
               f"RP pro Gold fehlt: {f.text('.mkt-ritual-row:nth-of-type(2)')!r}")
        expect(f.count("#mkt-middle .below-npc") == 0, "sofort ist hier nichts billiger als beim NPC")
        f.image("markt_ritual")
        f.click_text("#mkt-middle .segment button", "Kaufgebot")
        listed = f.page.eval_on_selector_all(".mkt-ritual-name", names)
        expect(listed == ["Green Leather Trousers", "Leather Trousers", "Enchanted Trousers"],
               f"Kaufgebot sortiert nach seinem eigenen Preis, ohne Preis keine Zeile: {listed!r}")
        expect("113 g" in f.text(".mkt-ritual-row:nth-of-type(2)"),
               f"gezeigt wird das Gebot, das vorne steht: {f.text('.mkt-ritual-row:nth-of-type(2)')!r}")
        expect(f.count(".mkt-ritual .below-npc") == 1 and "NPC" in f.text("#mkt-middle .hint .below-npc"),
               "113 g liegen unter den 250 g des NPC - markiert und erklärt")
        f.image("markt_ritual_gebot")
        right = f.text("#mkt-right")
        expect("EINKAUF FÜR RITUALE" in right and "156 Stück" in right,
               f"rechts fehlt die Einkaufsliste: {right[:200]!r}")
        expect("zu wenig Angebote" in right, "ein nicht kaufbares Ritual muss das sagen")
        f.click("#mkt-right .rep-session:nth-of-type(2) button")
        expect(f.count("#mkt-right .rep-session.on") == 1 and "Stück" not in f.text("#mkt-right"),
               "die Einkaufsliste folgt der Wahl nicht")
        # **Auch im Viertelbildschirm (960×540) steht der Name da**: die festen
        # Zahlenspalten drückten ihn auf null, und übrig blieben Preise ohne Item.
        f.page.set_viewport_size({"width": 960, "height": 540})
        narrow = f.page.eval_on_selector_all(
            ".mkt-ritual-name", "els => els.map(e => e.getBoundingClientRect().width)")
        expect(min(narrow) > 100, f"bei 960 px ist der Itemname nicht zu lesen: {narrow!r}")
        f.image("markt_ritual_960")
        f.page.set_viewport_size({"width": 1500, "height": 900})
        f.click_text("#mkt-middle .mkt-topic button", "Farmen")
        expect(f.count(".mkt-row") == 3 and "VERLAUF" in f.text("#mkt-right"),
               "zurück bei den Farmen fehlen Rangliste oder Verlauf")
        error.extend(f.error)

    _check_planner(expect, error)
    _check_buy_or_make(expect, error)

    # Jede Preisstufe allein reicht nicht, zusammen gibt es einen Einkauf.
    from autoclicker.editors.sequence_studio.bridge_market import MARKET_SUMMARY_FILE
    b = setup()
    path = Path(MARKET_SUMMARY_FILE)
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["ritual"]["items"] = []
    path.write_text(json.dumps(payload), encoding="utf-8")
    with Window(b) as f:
        f.tab("market")
        f.click_text("#mkt-middle .mkt-topic button", "Ritual Power")
        expect("156 Stück" in f.text("#mkt-right"),
               "Ohne Einzelrangliste fehlt der gemischte Einkauf")
        error.extend(f.error)

    # **Durchgelaufen ist grün und ohne Ausgabe**; abgebrochen zeigt die Zeilen.
    from autoclicker.editors.sequence_studio.bridge_market import MARKET_LOG_FILE

    class _Done:
        def __init__(self, code):
            self.code = code

        def poll(self):
            return self.code

    for code, label in ((0, "fertig"), (1, "abgebrochen")):
        b = setup()
        Path(MARKET_LOG_FILE).write_text("⚠ 49 Items mit LiquidityWarning\nMarktwerte gespeichert\n"
                                         "Item-Katalog aktualisiert: 1060 Items, 53 Gegner.\n",
                                         encoding="utf-8")
        # Sechs Sekunden Laufzeit, wie ein echter Lauf mit warmem Netz.
        b._market_proc, b._market_started = _Done(code), time.time() - 6
        with Window(b) as f:
            f.tab("market")
            if code == 0:
                expect(f.count("#mkt-left .mkt-done") == 1, "die grüne Meldung fehlt")
                expect("1060 Items, 53 Gegner" in f.text("#mkt-left .mkt-done"),
                       "der aktualisierte Katalog fehlt nach der Marktanalyse")
                expect(f.count("#mkt-left .mkt-log") == 0, "nach dem Ende darf keine Ausgabe stehen")
            else:
                expect(f.count("#mkt-left .mkt-done") == 0, "ein Abbruch ist nicht grün")
                expect(f.count("#mkt-left .mkt-log") == 1, "ein Abbruch muss seine Zeilen zeigen")
            f.image("markt_" + label)
            error.extend(f.error)

    # Während des Laufs: der Stand als eigene Zeile, und das Log steht UNTEN.
    # Die Spalte wird alle zwei Sekunden neu gebaut, und die neue Box stand oben
    # bei den ältesten Zeilen (gemeldet am 12.12.2026: „springt immer wieder hoch").
    b = setup()
    Path(MARKET_LOG_FILE).write_text(
        "  Kaufgebot-Stufen: 30/178\n" + "".join(
            f"  API-Limit erreicht (50 Abrufe je Minute) - warte {s} s auf das naechste Fenster ...\n"
            for s in range(20, 40)), encoding="utf-8")
    b._market_proc, b._market_started = _Done(None), time.time() - 30
    with Window(b) as f:
        f.page.set_viewport_size({"width": 1500, "height": 900})
        f.tab("market")
        text = f.text("#mkt-left .mkt-progress")
        expect("Kaufgebot-Stufen" in text and "30 / 178" in text,
               f"der Stand fehlt über dem Log: {text!r}")
        for round_ in ("nach dem Öffnen", "nach dem Nachladen"):
            f.page.wait_for_timeout(50)   # scrollt im nächsten Frame (requestAnimationFrame)
            gap = f.page.eval_on_selector(
                "#mkt-left .mkt-log", "e => e.scrollHeight - e.clientHeight - e.scrollTop")
            expect(gap <= 4, f"das Log steht {round_} nicht unten (Abstand {gap} px)")
            f.page.evaluate("marketRenderLeft()")
        f.image("markt_laeuft")
        b._market_cancel = Path("markt-test.cancel")
        f.click_text("#mkt-left button", "Analyse abbrechen")
        expect(b._market_cancel.exists() and "Abbruch angefordert" in f.text("#mkt-left"),
               "Abbruch erreicht den eigenen Analyseauftrag nicht")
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
