"""Feste Referenzwerte für die reine Marktberechnung.

Fast alles hier läuft **ohne pandas** – das ist kein Zufall, sondern der Grund,
warum `pricing.py` und `history.py` eigene Module sind. Die volle CI-Variante
installiert zusätzlich die Analysepakete und prüft Messung und Excel-Export.
"""

import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import warnings
from unittest.mock import patch
from datetime import datetime, timedelta

from market_analysis import config as cfg
from market_analysis import extended_json, history, planner, pricing, ritual
from market_analysis.config import (
    COMPREHENSIVE_AVG_FIELDS, GOLD_ITEM_ID, net_player_price, saving_factor,
)
from market_analysis.orderbook import (
    bids_for_measurement, buy_levels_from_depth, corrected_top, gold_at_averages, implausible_top,
    patience_analysis, price_position, sell_levels_from_depth, walk_orderbook,
)
from market_analysis.recipes import cost_factor, normalize_recipe, skill_cfg


# Ein kleiner, vollständiger Markt: Bid/Ask/Volumen wie aus dem Bulk-Endpoint.
MARKET = {
    100: {"buy": 76, "sell": 90, "buyVol": 6178, "sellVol": 5000, "avg": 78},
    200: {"buy": 120, "sell": 140, "buyVol": 20000, "sellVol": 9000, "avg": 130},
    201: {"buy": 300, "sell": 340, "buyVol": 15000, "sellVol": 7000, "avg": 310},
    400: {"buy": 3, "sell": 4, "buyVol": 900, "sellVol": 900, "avg": 3},
    500: {"buy": 0, "sell": 0, "buyVol": 0, "sellVol": 0, "avg": 0},
}
# Das Oak-Buch vom 04.10.2026, abgeschrieben aus dem Spiel: auf jeder Seite ein
# einzelnes Stueck weit weg vom Rest - ein Gebot zu 1 g, ein Angebot zu 464.650 g.
OAK_BOOK = {
    "highestBuyPricesWithVolume": [
        {"key": 95, "value": 12934}, {"key": 91, "value": 34975}, {"key": 52, "value": 25344},
        {"key": 27, "value": 245185}, {"key": 1, "value": 1}],
    "lowestSellPricesWithVolume": [
        {"key": 120, "value": 1842}, {"key": 128, "value": 149571},
        {"key": 464650, "value": 1}],
    COMPREHENSIVE_AVG_FIELDS["Avg1D"]: 95,
    COMPREHENSIVE_AVG_FIELDS["Avg7D"]: 93,
    COMPREHENSIVE_AVG_FIELDS["Avg30D"]: 81,
    "tradeVolume1Day": 163588,
}
INFO = {
    100: {"name": "yew_log", "base_value": 20, "can_trade": True, "can_sell_to_npc": True},
    200: {"name": "tuna", "base_value": 30, "can_trade": True, "can_sell_to_npc": True},
    201: {"name": "cooked_tuna", "base_value": 55, "can_trade": True, "can_sell_to_npc": True},
    400: {"name": "billig", "base_value": 1, "can_trade": True, "can_sell_to_npc": True},
    500: {"name": "gebunden", "base_value": 0, "can_trade": False, "can_sell_to_npc": False},
}


def _recipe(name, skill, item_id, base_time, amount=1, costs=None, xp=0.0):
    """Ein normalisiertes Rezept, wie es aus der API käme."""
    return normalize_recipe(skill, {
        "Name": name, "BaseTime": base_time, "ItemReward": item_id,
        "ItemAmount": amount, "ExpReward": xp, "Costs": costs or [],
        "TaskId": item_id, "LevelRequirement": 1,
    })


class FarmPlannerTest(unittest.TestCase):
    @staticmethod
    def recipe(item, seconds, *costs):
        return dict(item_id=item, item_amount=1, skill="Mining", name=f"item_{item}",
                    base_time_ms=seconds * 1000, level=1, xp=5,
                    costs=[dict(Item=i, Amount=q) for i, q in costs])

    def plan(self, recipes, bases, bids=None, asks=None):
        info = {i: dict(base_value=v, name=f"item_{i}") for i, v in bases.items()}
        depths = {i: {"highestBuyPricesWithVolume": [dict(key=p, value=q) for p, q in (bids or {}).get(i, [])],
                      "lowestSellPricesWithVolume": [dict(key=p, value=q) for p, q in (asks or {}).get(i, [])]}
                  for i in bases}
        data = planner.snapshot(recipes, {}, info, {}, depths, {})
        return json.loads(json.dumps(data, allow_nan=False))

    def test_tagesrang_aus_allen_produkten_und_npc_rest(self):
        data = self.plan([self.recipe(i, 36) for i in range(1, 18)],
                         {i: 20 if i == 17 else 1 for i in range(1, 18)},
                         {i: [(100, 100)] for i in range(1, 17)})
        self.assertEqual(planner.rank(data)["rows"][-1]["id"], 17)
        rows = planner.rank(data, 24)["rows"]
        self.assertEqual(rows[0]["id"], 17)
        self.assertEqual(rows[1]["channel"], "Spieler + NPC")
        self.assertAlmostEqual(rows[1]["total"], 9900 + 2300 * cfg.NPC_SELL_BOOST_MULTIPLIER)
        for hours in (0, 49):
            with self.assertRaises(ValueError):
                planner.rank(data, hours)

    def test_guenstigere_alternative_und_geteilter_vorrat(self):
        data = self.plan([self.recipe(1, 36), self.recipe(2, 36, (1, 2)),
                          self.recipe(2, 18, (1, 1), (cfg.GOLD_ITEM_ID, 2))],
                         {1: 1, 2: 50}, asks={1: [(2, 100), (4, 100)]})
        rows = [r for r in planner.rank(data)["rows"] if r["id"] == 2]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["cost"], 1000)
        # 200 Stück: 100 zu 2 g, 100 zu 4 g - gekauft wird bis 4 g.
        self.assertEqual(rows[0]["buy"], [["item_1", 200, 600, 4]])
        self.assertAlmostEqual(rows[1]["units"], 3600 / 54)
        self.assertAlmostEqual(rows[1]["steps"][0][3], 3600 / 54)
        self.assertEqual(len(rows[1]["steps"]), 2)
        self.assertFalse(any(r["buy"] for r in planner.rank(data, 4)["rows"]))

    def test_filter_koennen_alternatives_rezept_nutzen(self):
        quick = dict(self.recipe(1, 10), level=80)
        cheap = self.recipe(1, 100)
        rows = planner.rank(self.plan([cheap, quick], {1: 10}))["rows"]
        self.assertEqual([r["level"] for r in rows], [80, 1])

    def test_fischzug_bewertet_beifang_einmal(self):
        fish = dict(self.recipe(1, 36), skill="Fishing")
        data = self.plan([fish, self.recipe(2, 36, (1, 1))], {1: 10, 2: 20})
        data.update(fish={"1": 2}, cook=.5, rest=True)
        cooked = [r for r in planner.rank(data, mode="npc")["rows"] if r["skill"] == "Fishing" and r["id"] == 2]
        self.assertEqual(cooked[0]["units"], 50)
        self.assertAlmostEqual(cooked[0]["gold"], 1500 * cfg.NPC_SELL_BOOST_MULTIPLIER)

    def test_fischzug_steht_nicht_roh_und_gekocht_in_der_liste(self):
        """raw_carp stand am 25.12.2026 mit denselben 299.823 Gold/h direkt neben
        cooked_carp - derselbe Fischzug, zweimal als Ziel."""
        fish = dict(self.recipe(1, 36), skill="Fishing")
        data = self.plan([fish, self.recipe(2, 36, (1, 1)), self.recipe(3, 36)],
                         {1: 10, 2: 20, 3: 1}, asks={1: [(900, 5000)], 2: [(30, 5000)]})
        data.update(fish={"1": 2}, cook=.5, rest=True)
        for mode in ("instant", "npc"):
            ids = {r["id"] for r in planner.rank(data, mode=mode)["rows"]}
            self.assertEqual(ids, {2, 3}, mode)
        # Mit Geduld angeboten bringt der rohe hier mehr: dann ist er ein eigenes Ziel.
        self.assertEqual(planner.rank(data, mode="patience")["rows"][0]["id"], 1)
        # Ohne Auto-Cook sind es zwei getrennte Taetigkeiten.
        self.assertIn(1, {r["id"] for r in planner.rank(dict(data, cook=0))["rows"]})

    def test_keine_gratis_zutaten_oder_rekursion(self):
        data = self.plan([self.recipe(1, 20, (2, 1)), self.recipe(2, 20, (1, 1)),
                          self.recipe(3, 5, (99, 1))], {1: 1, 2: 1, 3: 5})
        self.assertEqual(planner.rank(data)["rows"], [])

    def test_gebote_zaehlen_hoechstens_zum_ueblichen_preis(self):
        """Ein Gebot, das heute ausnahmsweise hoch steht, macht noch keine gute Farm:
        yew_log hatte am 29.12.2026 ein Gebot zu 175 g, üblich waren 104 g."""
        data = self.plan([self.recipe(1, 36), self.recipe(2, 36), self.recipe(3, 36, (4, 1))],
                         {1: 1, 2: 1, 3: 1, 4: 1},
                         {1: [(200, 150), (90, 5000)], 2: [(120, 5000)], 3: [(300, 5000)]}, {4: [(1, 5000)]})
        plain = {r["id"]: r["gold"] for r in planner.rank(data, 2)["rows"]}
        for i, price in ((1, 100), (2, 150), (3, 100)):
            data["prices"][str(i)]["usual"] = dict(price=price, low=1, high=2, days=30, trend=0)
        out = planner.rank(data, 2)["rows"]
        rows = {r["id"]: r for r in out}
        # 200 Stück: 150 zu 100 statt 200 g, 50 zu 90 g wie sie sind.
        self.assertAlmostEqual(rows[1]["total"], 200 * cfg.net_player_price(97.5, 200))
        self.assertAlmostEqual(rows[1]["gold"], rows[1]["total"] / 2)
        self.assertEqual((rows[1]["today"], rows[1]["bid"], rows[1]["high"]), (plain[1], 200, True))
        # Heute schlechter als üblich: verkauft wird heute.
        self.assertEqual((rows[2]["gold"], rows[2]["high"]), (plain[2], False))
        # Auch der Verkauf hinter einem Zukauf, der Einkauf bleibt der heutige.
        self.assertLess(rows[3]["gold"], plain[3])
        self.assertEqual(rows[3]["cost"], 200)
        self.assertEqual([r["id"] for r in out], [2, 3, 1])
        self.assertIsNone(planner.rank(data, 2, "npc")["rows"][0]["usual"])

    def test_ueblicher_preis_ist_der_median_der_tagestiefs(self):
        def day(n, low, average, volume=5, name="lowesSellPrice"):
            return {"timestamp": f"2026-12-{n:02}T00:00:00Z", name: low, "averagePrice": average,
                    "tradeVolume": volume}
        rows = [day(n, 100 + n % 3, 200) for n in range(1, 14)] + [day(n, 101, 260) for n in range(14, 21)]
        rows += [day(21, 1, 1, volume=0), day(22, None, 5), None, "kaputt"]      # kein Handel, kein Preis
        rows.reverse()                                                          # die Reihenfolge sagt der Tag
        found = planner.usual_prices({"7": rows, "8": rows[-9:], "x": rows, "9": "kaputt",
                                      "10": [day(n, 50, 50, name="lowestSellPrice") for n in range(1, 11)]})
        self.assertEqual(set(found), {7, 10})
        self.assertEqual((found[7]["price"], found[7]["days"]), (101, 20))
        self.assertAlmostEqual(found[7]["trend"], .3)
        self.assertTrue(100 <= found[7]["low"] <= found[7]["high"] <= 102)
        for broken in (None, [], "HTML", {"1": None}):
            self.assertEqual(planner.usual_prices(broken), {})

    def test_zukauf_nennt_die_knappste_zutat(self):
        data = self.plan([self.recipe(1, 36, (2, 1), (3, 1))], {1: 99, 2: 1, 3: 1},
                         asks={2: [(1, 1000)], 3: [(1, 100), (2, 25)]})
        self.assertEqual(planner.rank(data)["rows"][0]["scarce"], ["item_3", .8])

    def test_schmelzmagie_spart_auch_die_kohle(self):
        """Im Spiel geprüft. Mit 30 % Perk und 10 % Lager bleiben von 300 Erz und 900 Kohle 189 und 567."""
        bar = normalize_recipe("Smithing", {
            "Name": "titanium_bar", "BaseTime": 30000, "ItemReward": 46, "ItemAmount": 1,
            "Costs": [{"Item": 42, "Amount": 3}, {"Item": 31, "Amount": 9}]})
        self.assertEqual([round(100 * c["Amount"], 6) for c in bar["costs"]], [189, 567])
        # Astronomical und Otherworldly sind ausgenommen, mit allen Zutaten: ob die Kohle
        # dort gespart wird, ist nicht geprüft. Das Lager greift trotzdem.
        bar = normalize_recipe("Smithing", {
            "Name": "astronomical_bar", "BaseTime": 60000, "ItemReward": 48, "ItemAmount": 1,
            "Costs": [{"Item": 47, "Amount": 1}, {"Item": 31, "Amount": 5000}]},
            excluded_cost_items=frozenset({47, 926}))
        self.assertEqual([round(c["Amount"], 6) for c in bar["costs"]], [.9, 4500])

    def test_geduld_ueber_zwei_tage(self):
        data = self.plan([self.recipe(1, 36)], {1: 1}, asks={1: [(80, 20)]})
        data["prices"]["1"]["volume"] = 2400
        for hours in (24, 48):
            self.assertAlmostEqual(planner.rank(data, hours, "patience")["rows"][0]["coverage"], 1)

    def test_geduld_trank_und_npc(self):
        data = self.plan([self.recipe(1, 36)], {1: 10}, asks={1: [(80, 20)]})
        row = planner.rank(data, mode="patience")["rows"][0]
        self.assertEqual(row["price"], 79)
        self.assertTrue(row["estimate"])
        data["prices"]["1"]["measured"] = False
        npc = planner.rank(data, mode="npc", potion=True)["rows"][0]
        self.assertAlmostEqual(npc["gold"], 1000 * (cfg.NPC_SELL_BOOST_MULTIPLIER + cfg.GATHERING_GOLD_SHARE))
        self.assertFalse(planner.rank(data)["rows"][0]["estimate"])

    def test_planer_nennt_gebote_und_angebote_ueber_alle_stufen(self):
        data = self.plan([self.recipe(1, 36)], {1: 1}, {1: [(100, 50), (90, 70)]}, {1: [(110, 30), (120, 5)]})
        row = planner.rank(data)["rows"][0]
        self.assertEqual((row["demand"], row["supply"]), (120, 35))

    def test_ritual_farmen_opfern_gegen_verkaufen(self):
        """100 Stück/h je Item: Item 1 gibt viel RP, Item 2 viel Gold, Item 3 liegt dazwischen."""
        data = self.plan([self.recipe(1, 36), self.recipe(2, 36), self.recipe(3, 36),
                          self.recipe(4, 36, (9, 1)), dict(self.recipe(5, 36), level=90)],
                         {i: 1 for i in (1, 2, 3, 4, 5, 9)},
                         {i: [(price, 10_000)] for i, price in ((1, 10), (2, 100), (3, 70), (4, 999), (5, 999))},
                         {9: [(1, 10_000)]})
        # Erst 500 RP zu 1 g, dann zu 4 g: der Erlös einer Stunde reicht über die erste Stufe.
        power = dict(power={"1": 100, "2": 5, "3": 60, "4": 999, "5": 999},
                     offers=[[8, "teuer", 10, 40, 10_000], [7, "billig", 10, 10, 50]])
        out = planner.ritual_farm(data, power, level=50)
        rows = {r["id"]: r for r in out["rows"]}
        # 4 braucht Zukauf, 5 ein zu hohes Level.
        self.assertEqual(set(rows), {1, 2, 3})
        self.assertAlmostEqual(rows[1]["power"], 10_000)
        gold = 100 * cfg.net_player_price(100, 100)
        self.assertAlmostEqual(rows[2]["gold"], gold)
        self.assertAlmostEqual(rows[2]["bought"], 500 + (gold - 500) / 4)
        self.assertEqual(max(rows, key=lambda i: rows[i]["balance"]), 3)
        self.assertAlmostEqual(rows[3]["balance"], .6)
        # Die Schritte: 1 farmen und opfern, oder 2 farmen, verkaufen und davon kaufen.
        give, trade = out["give"], out["trade"]
        self.assertEqual((give["name"], give["power"], give["units"]),
                         (rows[1]["name"], rows[1]["power"], 100))
        self.assertEqual((trade["name"], trade["power"], trade["units"]), (rows[2]["name"], rows[2]["bought"], 100))
        self.assertEqual([(z["item"], z["up_to"]) for z in trade["buy"]], [("teuer", 40), ("billig", 10)])
        self.assertAlmostEqual(trade["buy"][0]["pieces"], (gold - 500) / 40)
        self.assertAlmostEqual(sum(z["gold"] for z in trade["buy"]), trade["gold"])
        self.assertIn(5, {r["id"] for r in planner.ritual_farm(data, power)["rows"]})
        self.assertEqual(planner.ritual_farm(data, power, level=0)["rows"], [])
        # Über einen Tag ist die billige Stufe nur einmal da.
        day = {r["id"]: r for r in planner.ritual_farm(data, power, 24)["rows"]}
        self.assertLess(day[2]["bought"], rows[2]["bought"])
        whole = planner.ritual_farm(data, power, 24, level=50)
        self.assertEqual((whole["hours"], whole["give"]["units"]), (24, 2400))
        self.assertAlmostEqual(whole["trade"]["gold"], 24 * day[2]["gold"])
        with self.assertRaises(ValueError):
            planner.ritual_farm(data, power, 0)

    def test_ritual_farmen_kauft_hoechstens_drei_items(self):
        """Fünf kleine billige Angebote und zwei tiefe: gewählt wird nach den RP insgesamt,
        nicht nach dem Preis, und das wichtigste Item steht vorn."""
        cheap = [[i, f"klein_{i}", 10, 10, 1 + i] for i in range(1, 6)]
        deep = [[8, "tief", 10, 20, 10_000], [9, "tief_teuer", 10, 21, 10_000]]
        data = self.plan([self.recipe(1, 36)], {1: 1}, {1: [(100, 10_000)]})
        out = planner.ritual_farm(data, dict(power={"1": 1}, offers=cheap + deep))
        buy, gold = out["trade"]["buy"], out["trade"]["gold"]
        self.assertEqual([z["item"] for z in buy], ["tief", "klein_5", "klein_4"])
        self.assertAlmostEqual(sum(z["gold"] for z in buy), gold)
        self.assertAlmostEqual(out["trade"]["power"], 110 + (gold - 110) / 2)

    def test_ritual_farmen_opfert_den_beifang_mit(self):
        fish = dict(self.recipe(1, 36), skill="Fishing")
        data = self.plan([fish, self.recipe(2, 36, (1, 1))], {1: 10, 2: 20})
        data.update(fish={"1": 2}, cook=.5, rest=True)
        rows = planner.ritual_farm(data, dict(power={"1": 10, "2": 30}, offers=[[2, "b", 30, 1, 1]]))["rows"]
        # 50 roh zu 10 RP und 50 gekocht zu 30 RP; roh steht nicht noch einmal da.
        self.assertEqual([(r["id"], round(r["power"])) for r in rows], [(2, 2000)])

    def test_ritual_farmen_nimmt_je_ziel_den_besten_weg(self):
        """Der Fischzug gibt mehr RP (Beifang), alles zu kochen mehr Gold."""
        fish = dict(self.recipe(1, 36), skill="Fishing")
        data = self.plan([fish, self.recipe(2, 1, (1, 1))], {1: 1, 2: 1}, {2: [(100, 10_000)]})
        data.update(fish={"1": 2}, cook=.5, rest=True)
        row = planner.ritual_farm(data, dict(power={"1": 50, "2": 10}, offers=[[2, "b", 1, 1, 10**9]]))["rows"][0]
        self.assertAlmostEqual(row["power"], 50 * 50 + 50 * 10)
        best = max(r["gold"] for r in planner.rank(data)["rows"] if r["id"] == 2)
        self.assertAlmostEqual(row["gold"], best)

    def test_ritualvorrat_nur_einmal_einsetzen(self):
        power = dict(rituals=[dict(ritual="A", required=90), dict(ritual="B", required=50)],
                     offers=[[1, "oak", 10, 2, 10], [2, "coal", 20, 9, 2]])
        query = dict(counts={"A": 1, "B": 1}, owned=20)
        plan = planner.purchase(power, query)
        self.assertEqual(plan["remaining"], 120)
        self.assertEqual(plan["result"]["gold"], 29)
        self.assertIsNone(planner.purchase(power, dict(query, counts={"A": 2, "B": 1}))["result"])
        self.assertEqual(planner.purchase(power, dict(query, owned=500))["remaining"], 0)
        with self.assertRaises(ValueError):
            planner.purchase(power, dict(query, owned=-1))

    def test_vergleich_letzter_lauf_und_verdichtete_tage(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.sqlite"
            self.assertEqual(planner.series(path, [1], 7), [])
            self.assertFalse(path.exists())
            db = history.open_db(str(path))
            try:
                for hours, gold in [(240, 10), (0, 30), (0, 40)]:
                    with history.run_ctx(db, datetime.now() - timedelta(hours=hours)) as run:
                        history.write_items(db, run, [dict(item="a", item_id=1, gold_h_real=gold, rang=2),
                                                      dict(item="b", item_id=2, gold_h=50, ask_vol=7)])
                with db:
                    limit = (datetime.now() - timedelta(days=5)).date().isoformat()
                    history.condense_until(db, limit)
                    db.execute("DELETE FROM items WHERE tag < ?", (limit,))
            finally:
                db.close()
            rows = planner.series(path, [1, 2], 7)
            self.assertEqual([(r["gold"], r["supply"]) for r in rows], [(40, None), (50, 7)])
            self.assertEqual([r["gold"] for r in planner.series(path, [1], 30)], [10, 40])

    def test_kontoboni_nur_im_kindprozess(self):
        original = cfg.SKILLS["Mining"].equipment_speed_boost
        env = dict(os.environ, IDLECLANS_MARKET_ACCOUNT=json.dumps(
            dict(EQUIPMENT_BASE_BOOST=10, EQUIPPED_TOOL_BONUS=0, DAILY_BOOST_ACTIVE=True)))
        result = subprocess.check_output([sys.executable, "-c",
            "from market_analysis import config as c; print(c.SKILLS['Mining'].equipment_speed_boost, c.DAILY_XP_BOOST)"],
            env=env, cwd=Path(cfg.__file__).resolve().parents[1], text=True)
        self.assertEqual(result.strip(), "0.1 0.04")
        self.assertEqual(cfg.SKILLS["Mining"].equipment_speed_boost, original)


class MarketStartTest(unittest.TestCase):
    def test_zweiter_prozess_erhaelt_das_protokoll_und_absturz_gibt_sperre_frei(self):
        from market_analysis.run import run_locked
        repo = Path(__file__).resolve().parents[2]
        command = ("import os\nfrom market_analysis.run import run_locked\n"
                   "def analyze():\n"
                   "    print('bereit', flush=True)\n"
                   "    input()\n"
                   "    os._exit(19)\n"
                   "raise SystemExit(run_locked(analyze, folder='.'))")
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "analyse.log"
            log.write_text("erster Lauf", encoding="utf-8")
            with subprocess.Popen([sys.executable, "-c", command], cwd=folder,
                                  env=dict(os.environ, PYTHONPATH=str(repo)),
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as owner:
                try:
                    self.assertEqual(owner.stdout.readline().strip(), "bereit")
                    rejected = run_locked(lambda: self.fail("zweiter Lauf gestartet"),
                                          studio=True, folder=folder)
                    self.assertEqual(rejected, 75)
                    self.assertEqual(log.read_text(encoding="utf-8"), "erster Lauf")
                finally:
                    # Der Besitzer der Sperre beendet sich ohne close()/finally.
                    # Unter Windows ist das Popen-Handle allein nur der venv-Starter.
                    owner.communicate("\n", timeout=10)
                self.assertEqual(owner.returncode, 19)
            self.assertEqual(run_locked(lambda: 17, folder=folder), 17)

    def test_studio_lauf_meldet_zuerst_started_und_ein_absturz_endet_mit_eins(self):
        from contextlib import redirect_stdout
        import io
        from market_analysis.run import _studio_run

        def broken():
            print("rechne", flush=True)
            raise RuntimeError("API weg")

        with tempfile.TemporaryDirectory() as folder:
            window = io.StringIO()
            with redirect_stdout(window):
                code = _studio_run(broken, Path(folder))
            self.assertEqual(code, 1)
            self.assertEqual(window.getvalue(), "STARTED\n")
            log = (Path(folder) / "analyse.log").read_text(encoding="utf-8")
            self.assertIn("rechne", log)
            self.assertIn("RuntimeError: API weg", log)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(_studio_run(lambda: 0, Path(folder)), 0)
            self.assertEqual((Path(folder) / "analyse.log").read_text(encoding="utf-8"), "")


class RecipeTest(unittest.TestCase):
    def test_mining_recipe_reference_values(self):
        recipe = _recipe("reference_ore", "Mining", 1, 10000, amount=2, xp=100)
        self.assertAlmostEqual(recipe["base_time_ms"], 3705.0)
        self.assertAlmostEqual(recipe["item_amount"], 2.1)
        self.assertAlmostEqual(recipe["xp"], 155.0)     # neues Clanhaus: 30 statt 25 %

    def test_smelting_magic_best_and_worst_case(self):
        raw = {
            "Name": "reference_bar", "BaseTime": 30000,
            "ItemReward": 2, "ItemAmount": 1, "ExpReward": 0,
            "Costs": [{"Item": 10, "Amount": 3}, {"Item": 11, "Amount": 9}],
        }
        best = normalize_recipe("Smithing", raw, case="best")
        worst = normalize_recipe("Smithing", raw, case="worst")
        expected_best = 3 * cfg.SMITHING_SMELTING_COST_MULTIPLIER
        expected_worst_side = 9 * cfg.ORE_STORAGE_COST_MULTIPLIER
        self.assertAlmostEqual(best["costs"][0]["Amount"], expected_best)
        self.assertAlmostEqual(worst["costs"][0]["Amount"], expected_best)
        self.assertAlmostEqual(worst["costs"][1]["Amount"], expected_worst_side)

    def test_standard_ohne_ausruestung_behaelt_clan_und_beute(self):
        """Der Standard laesst nur die Zeit-Ausruestung weg: oak 6 s Grundzeit ist mit
        Ausruestung 2,22 s und ohne 6 s x 0,95 (Clan) - Ausbeute und XP bleiben."""
        raw = {"Name": "oak", "BaseTime": 6000, "ItemReward": 1, "ItemAmount": 1,
               "ExpReward": 17.5, "Costs": []}
        full = normalize_recipe("Woodcutting", raw)
        plain = normalize_recipe("Woodcutting", raw, without_equipment=True)
        self.assertAlmostEqual(full["base_time_ms"], 6000 * 0.95 * (1 - skill_cfg("Woodcutting")
                                                                   .equipment_speed_boost))
        self.assertAlmostEqual(plain["base_time_ms"], 6000 * (1 - cfg.CLAN_GATHERERS_SPEED_BOOST))
        self.assertEqual(plain["item_amount"], full["item_amount"])
        self.assertEqual(plain["xp"], full["xp"])

    def test_material_lager_spart_staemme_beim_planken_schneiden(self):
        """Spieltext (02.12.2026): "When smelting ore or making planks from logs, ore
        and logs ... have a 10% chance of not being consumed. Bars and planks are
        never saved." Gespart wird die Stamm-Zeile der Planken - nicht das Gold,
        und nicht die Planken, die ein Moebel verbraucht."""
        raw = {"Name": "oak_plank", "BaseTime": 4000, "ItemReward": 2, "ItemAmount": 1,
               "ExpReward": 0, "Costs": [{"Item": 1, "Amount": 1},
                                         {"Item": GOLD_ITEM_ID, "Amount": 70}]}
        cut = normalize_recipe("Carpentry", raw, block_id="planks")
        self.assertAlmostEqual(cut["costs"][0]["Amount"], cfg.ORE_STORAGE_COST_MULTIPLIER)
        self.assertEqual(cut["costs"][1]["Amount"], 70 * (1 - cfg.PLANK_BARGAIN_SAVE))   # Gold: Plank bargain
        self.assertLess(cfg.ORE_STORAGE_COST_MULTIPLIER, 1.0)      # das Lager ist an
        other = normalize_recipe("Carpentry", dict(raw, Name="storage_x"), block_id="storages")
        self.assertEqual(other["costs"][0]["Amount"], 1)

    def test_ohne_lager_faellt_nur_das_lager_weg(self):
        """Fuer den Lager-Bonus wird jede Kette ein zweites Mal ohne Seed und
        Material Storage gerechnet - Smelting Magic und Trickery bleiben."""
        bar = {"Name": "titanium_bar", "BaseTime": 30000, "ItemReward": 2, "ItemAmount": 1,
               "ExpReward": 0, "Costs": [{"Item": 10, "Amount": 3}, {"Item": 11, "Amount": 9}]}
        with_store = normalize_recipe("Smithing", bar)
        without = normalize_recipe("Smithing", bar, without_storage=True)
        self.assertAlmostEqual(with_store["costs"][0]["Amount"], 3 * cfg.SMITHING_SMELTING_COST_MULTIPLIER)
        self.assertAlmostEqual(without["costs"][0]["Amount"], 3 * cfg.SMELTING_ONLY_COST_MULTIPLIER)
        self.assertAlmostEqual(without["costs"][1]["Amount"], 9 * cfg.SMELTING_ONLY_COST_MULTIPLIER)
        self.assertLess(with_store["costs"][0]["Amount"], without["costs"][0]["Amount"])
        plank = {"Name": "oak_plank", "BaseTime": 4000, "ItemReward": 3, "ItemAmount": 1,
                 "ExpReward": 0, "Costs": [{"Item": 1, "Amount": 1}]}
        self.assertEqual(normalize_recipe("Carpentry", plank, block_id="planks",
                                          without_storage=True)["costs"][0]["Amount"], 1)
        seed = {"Name": "potato", "BaseTime": 4000, "ItemReward": 4, "ItemAmount": 1,
                "ExpReward": 0, "Costs": [{"Item": 5, "Amount": 1}]}
        self.assertAlmostEqual(normalize_recipe("Farming", seed, without_storage=True)["costs"][0]["Amount"],
                               cfg.COST_MULTIPLIER_WITHOUT_STORAGE["Farming"])

    def test_plank_bargain_streicht_das_gold_der_carpentry(self):
        """Spieltext: "Reduces the gold cost in all Carpentry tasks by 100%" - in
        allen Carpentry-Rezepten, nicht nur den Planken; andere Skills zahlen weiter."""
        raw = {"Name": "x", "BaseTime": 4000, "ItemReward": 9, "ItemAmount": 1, "ExpReward": 0,
               "Costs": [{"Item": GOLD_ITEM_ID, "Amount": 100}]}
        self.assertEqual(normalize_recipe("Carpentry", raw, block_id="storages")["costs"][0]["Amount"],
                         100 * (1 - cfg.PLANK_BARGAIN_SAVE))
        self.assertEqual(cfg.PLANK_BARGAIN_SAVE, 1.0)
        self.assertEqual(normalize_recipe("Crafting", raw)["costs"][0]["Amount"], 100)

    def test_delicate_manufacturing_spart_nur_drei_flachsarten(self):
        """Spieltext: "Use 20% less magical, enchanted and cursed flax when crafting".
        Mystical Plume und Otherworldly (Update Dezember 2026) bekamen den Rabatt, als
        die Regel noch "alles ausser Astronomical" hiess."""
        from market_analysis.recipes import apply_flax_saving
        info = {1: {"name": "cursed_flax"}, 2: {"name": "astronomical_flax"}, 3: {"name": "thread"},
                4: {"name": "mystical_plume_flax"}, 5: {"name": "otherworldly_flax"}}
        def fabric(name, item):
            return normalize_recipe("Crafting", {"Name": name, "BaseTime": 4000, "ItemReward": 9,
                                                 "ItemAmount": 1, "ExpReward": 0,
                                                 "Costs": [{"Item": item, "Amount": 15},
                                                           {"Item": 3, "Amount": 2}]})
        cursed, astro = fabric("cursed_robe", 1), fabric("astronomical_robe", 2)
        plume, other = fabric("mystical_plume_robe", 4), fabric("otherworldly_trousers", 5)
        apply_flax_saving([cursed, astro, plume, other], info, save=0.20)
        self.assertAlmostEqual(cursed["costs"][0]["Amount"], 12)
        self.assertEqual(cursed["costs"][1]["Amount"], 2)         # kein Flachs
        self.assertEqual(astro["costs"][0]["Amount"], 15)         # Astronomical: nein
        self.assertEqual(plume["costs"][0]["Amount"], 15)         # Mystical Plume: nein
        self.assertEqual(other["costs"][0]["Amount"], 15)         # Otherworldly: nein
        # Der Rabatt haengt an der Flachsart, nicht am Rezept: ein Rezept, das nicht
        # "robe" heisst, spart trotzdem, und ein Nicht-Crafting-Rezept nie.
        bow = fabric("magical_bowstring", 1)
        info[1] = {"name": "magical_flax"}
        potion = normalize_recipe("Brewing", {"Name": "potion_x", "BaseTime": 4000, "ItemReward": 9,
                                              "ItemAmount": 1, "ExpReward": 0,
                                              "Costs": [{"Item": 1, "Amount": 15}]})
        before = potion["costs"][0]["Amount"]                     # schon mit Braulöffel
        apply_flax_saving([bow, potion], info, save=0.20)
        self.assertAlmostEqual(bow["costs"][0]["Amount"], 12)
        self.assertEqual(potion["costs"][0]["Amount"], before)    # Brewing: nein

    def test_brewing_spoon_spart_zutaten(self):
        """Guardian's brewing spoon: "Use 10% less ingredients when making potions"."""
        potion = {"Name": "potion_x", "BaseTime": 5000, "ItemReward": 9, "ItemAmount": 1,
                  "ExpReward": 0, "Costs": [{"Item": 1, "Amount": 4}]}
        self.assertAlmostEqual(normalize_recipe("Brewing", potion)["costs"][0]["Amount"],
                               4 * (1 - cfg.GUARDIAN_SPOON_INGREDIENT_SAVE))
        self.assertGreater(cfg.GUARDIAN_SPOON_INGREDIENT_SAVE, 0)

    def test_ohne_werkzeuge_spart_der_loeffel_nichts(self):
        """Fuer den Werkzeug-Bonus wird jede Kette ohne Guardian-Werkzeuge gerechnet:
        der Spoon spart dort nichts (seine Drops-Geschwister fehlen ganz)."""
        potion = {"Name": "potion_x", "BaseTime": 5000, "ItemReward": 9, "ItemAmount": 1,
                  "ExpReward": 0, "Costs": [{"Item": 1, "Amount": 4}]}
        self.assertEqual(normalize_recipe("Brewing", potion, without_tools=True)["costs"][0]["Amount"], 4)
        bar = {"Name": "x_bar", "BaseTime": 5000, "ItemReward": 9, "ItemAmount": 1,
               "ExpReward": 0, "Costs": [{"Item": 1, "Amount": 3}]}
        self.assertEqual(normalize_recipe("Smithing", bar, without_tools=True)["costs"],
                         normalize_recipe("Smithing", bar)["costs"])     # Lager bleiben

    def test_brewing_hat_werkzeug(self):
        """Brewing-Ausrüstung: mit Werkzeug, nicht mehr konservativ ohne."""
        self.assertTrue(skill_cfg("Brewing").has_tool)
        self.assertAlmostEqual(skill_cfg("Brewing").equipment_speed_boost,
                               cfg.EQUIPMENT_BASE_BOOST + cfg.EQUIPPED_TOOL_BONUS)


class SavingsTest(unittest.TestCase):
    """Storage-Boni und Potion of Trickery – Schalter und Kombination."""

    def test_spar_faktor_ist_multiplikativ(self):
        # 25% + 10% sparen zusammen 32.5%, nicht 35%.
        self.assertAlmostEqual(saving_factor((True, 0.25), (True, 0.10)), 0.675)
        self.assertAlmostEqual(saving_factor((False, 0.25), (True, 0.10)), 0.90)
        self.assertAlmostEqual(saving_factor((False, 0.25), (False, 0.10)), 1.0)

    def test_farming_trickery_ist_50_prozent(self):
        """Spieltext 02.12.2026: "Provides a 50% chance to save your seeds". Hier
        stand 25 % unter dem Namen des Tranks - der gibt aber Gold, keine Samen."""
        self.assertAlmostEqual(cfg.FARMING_TRICKERY_SAVE, 0.50)
        only_trickery = saving_factor((True, cfg.FARMING_TRICKERY_SAVE))
        self.assertAlmostEqual(only_trickery, 0.50)

    def test_seed_storage_kombiniert_mit_trickery(self):
        with_both = saving_factor((True, cfg.FARMING_TRICKERY_SAVE),
                                 (True, cfg.SEED_STORAGE_SAVE))
        self.assertAlmostEqual(with_both, 0.45)
        # Und der Schalter greift wirklich am Skill.
        self.assertAlmostEqual(skill_cfg("Farming").cost_multiplier,
                               cfg.FARMING_COST_MULTIPLIER)

    def test_ore_storage_kombiniert_mit_smelting_magic(self):
        """Beide sparen Erz an derselben Zeile – multiplikativ, nicht addiert."""
        with_both = saving_factor((True, 0.30), (True, 0.10))
        self.assertAlmostEqual(with_both, 0.63)
        self.assertNotAlmostEqual(with_both, 0.60)
        # Und der Konfigurationswert wird wirklich so gebildet – sonst prüft der
        # Test die Rechenregel, während die Config etwas anderes tut.
        self.assertAlmostEqual(
            cfg.SMITHING_SMELTING_COST_MULTIPLIER,
            saving_factor((cfg.SMELTING_MAGIC_ACTIVE, cfg.SMELTING_MAGIC_SAVE),
                        (cfg.ORE_STORAGE_ACTIVE, cfg.ORE_STORAGE_SAVE)))

    def test_ore_storage_gilt_auch_ohne_smelting_magic(self):
        """Eine vom Perk ausgenommene Zeile verliert das Lager nicht mit.

        Gemessen mit EINGESCHALTETEN Upgrades (0,63 Schmelzen / 0,90 Lager). Mit den
        Standardwerten stehen beide auf 1.0, und der Test hielte auch dann, wenn die
        Regel die Zeile auf 1.0 zurückfallen liesse.
        """
        cfg_smith = skill_cfg("Smithing")
        excluded = cost_factor(cfg_smith, True, 0, 10, "best", frozenset({10}),
                               smelt_factor=0.63, storage_factor=0.90)
        self.assertAlmostEqual(excluded, 0.90)
        # Nebenzutat im Worst Case: ebenfalls nur das Lager, nicht der volle Preis.
        side = cost_factor(cfg_smith, True, 1, 11, "worst", frozenset(),
                           smelt_factor=0.63, storage_factor=0.90)
        self.assertAlmostEqual(side, 0.90)
        # Die Erz-Zeile selbst bekommt beide Ersparnisse.
        ore = cost_factor(cfg_smith, True, 0, 10, "worst", frozenset(),
                          smelt_factor=0.63, storage_factor=0.90)
        self.assertAlmostEqual(ore, 0.63)

    def test_kosten_faktor_ausserhalb_des_schmelzens(self):
        self.assertAlmostEqual(
            cost_factor(skill_cfg("Farming"), False, 0, 7, "best", frozenset(),
                          smelt_factor=0.63, storage_factor=0.90),
            cfg.FARMING_COST_MULTIPLIER)


class TaxTest(unittest.TestCase):
    """Marktsteuer erst ab 100 Gold Gesamtwert."""

    def test_kleinbetrag_bleibt_steuerfrei(self):
        self.assertEqual(net_player_price(76), 76)
        self.assertEqual(net_player_price(3, 30), 3)      # 90 Gold gesamt

    def test_ab_hundert_gold_faellt_steuer_an(self):
        self.assertAlmostEqual(net_player_price(100), 99.0)
        self.assertAlmostEqual(net_player_price(3, 34), 2.97)   # 102 Gold gesamt

    def test_menge_entscheidet_nicht_der_stueckpreis(self):
        """Eine Stunde Produktion billiger Items ist ein steuerpflichtiges Angebot."""
        self.assertEqual(net_player_price(3), 3)
        self.assertAlmostEqual(net_player_price(3, 1000), 2.97)


class MarketRouteTest(unittest.TestCase):
    """Verkaufen zählt Kaufgebote, kaufen zählt Angebote."""

    def test_verkauf_ignoriert_die_angebotsseite(self):
        only_bids = {"buy": 50, "sell": 0, "buyVol": 500, "sellVol": 0, "avg": 50}
        self.assertTrue(pricing.valid_sell_market(only_bids))
        self.assertFalse(pricing.valid_buy_market(only_bids))

    def test_kauf_ignoriert_die_gebotsseite(self):
        only_offers = {"buy": 0, "sell": 60, "buyVol": 0, "sellVol": 500, "avg": 60}
        self.assertTrue(pricing.valid_buy_market(only_offers))
        self.assertFalse(pricing.valid_sell_market(only_offers))

    def test_fehlende_seite_ist_keine_preisanomalie(self):
        """Ohne Angebot stand `sell` auf 0 - gegen den Schnitt 100 % Abweichung, also
        hiess jedes Item ohne Angebot "Preis untypisch". Eine vorhandene Seite, die
        weit vom Schnitt liegt, bleibt eine Anomalie."""
        self.assertFalse(pricing.price_anomaly({"buy": 100, "sell": 0, "avg": 100}))
        self.assertFalse(pricing.price_anomaly({"buy": 0, "sell": 100, "avg": 100}))
        self.assertTrue(pricing.price_anomaly({"buy": 100, "sell": 0, "avg": 300}))
        self.assertTrue(pricing.price_anomaly({"buy": 0, "sell": 400, "avg": 100}))

    def test_duennes_top_gebot_verwirft_den_marktpreis_nicht(self):
        """yew_log: 6.178 Stück am besten Gebot – früher unter MIN_SELL_VOLUME=10000.

        Ohne den Fix fiel das Item auf den NPC-Preis (20 x 1,155 = 23,1) zurück,
        obwohl 76 g geboten werden.
        """
        channel = pricing.effective_sell_price(100, MARKET, INFO, amount=1000)
        self.assertFalse(channel.to_npc)
        self.assertAlmostEqual(channel.price, 76 * 0.99)
        self.assertGreater(channel.price, channel.npc_price)

    def test_npc_gewinnt_wenn_er_mehr_zahlt(self):
        info = dict(INFO)
        info[100] = dict(INFO[100], base_value=200)      # NPC: 231 > 75,24
        channel = pricing.effective_sell_price(100, MARKET, info, amount=1000)
        self.assertTrue(channel.to_npc)
        self.assertAlmostEqual(channel.price, 200 * cfg.NPC_SELL_BOOST_MULTIPLIER)

    def test_duennes_gebot_ist_eine_frage_der_produktion(self):
        """Nicht 'unter 10.000 Stück', sondern 'reicht keine Stunde'."""
        market = {"buy": 76, "sell": 90, "buyVol": 6178, "sellVol": 500, "avg": 78}
        self.assertFalse(pricing.thin_top_bid(market, 200))     # 30 h Vorrat
        self.assertTrue(pricing.thin_top_bid(market, 40000))    # 9 min
        self.assertFalse(pricing.thin_top_bid(market, 0))
        self.assertFalse(pricing.thin_top_bid(None, 200))

    def test_ohne_jeden_weg_kommt_ein_grund(self):
        channel = pricing.effective_sell_price(500, MARKET, INFO)
        self.assertEqual(channel.price, 0.0)
        self.assertIn("CanNotBeTraded", channel.reason)
        self.assertIn("CanNotBeSoldToGameShop", channel.reason)

    def test_vergleich_laeuft_netto_gegen_netto(self):
        """Spielergebot verliert Steuer, der NPC nicht – sonst wäre der Vergleich schief."""
        info = dict(INFO)
        info[100] = dict(INFO[100], base_value=65)       # NPC: 75,075
        channel = pricing.effective_sell_price(100, MARKET, info, amount=1000)
        self.assertFalse(channel.to_npc)                     # 75,24 > 75,075, aber knapp
        self.assertAlmostEqual(channel.price, 75.24)         # der Preis ist der Nettoerlös

    def test_npc_zwischen_netto_und_brutto_gewinnt(self):
        """Gebot 76 g (brutto), 75,24 g nach Steuer; der NPC zahlt 75,54 g. Brutto gegen
        netto verglichen gewänne der Spieler (76 > 75,54) – netto gegen netto der NPC."""
        info = dict(INFO)
        info[100] = dict(INFO[100], base_value=65.4)     # NPC: 65,4 x 1,155 = 75,537
        channel = pricing.effective_sell_price(100, MARKET, info, amount=1000)
        self.assertTrue(channel.to_npc)
        self.assertAlmostEqual(channel.price, 65.4 * cfg.NPC_SELL_BOOST_MULTIPLIER)
        self.assertGreater(MARKET[100]["buy"], channel.price)      # brutto läge der Spieler vorn


class SaleValueTest(unittest.TestCase):
    """marktwert.json: was ein Item WERT ist, unter seinem Item-Namen.

    Dort stand die Marge aus den Rohdaten unter dem Rezeptnamen: titanium_platebody
    bei -2.430, obwohl es fuer rund 18.000 weggeht, 105 von 194 Eintraegen negativ,
    und `oak` statt `oak_log` - der Autoclicker fand keinen einzigen davon wieder.
    """

    def test_verkaufswert_je_item_ueber_den_besseren_weg(self):
        self.assertEqual(pricing.sale_values(MARKET, INFO), {
            "yew_log": 76.0,          # ein Stueck unter 100 g: steuerfrei
            "tuna": 118.8,            # ab 100 g: 1 % Marktsteuer
            "cooked_tuna": 297.0,
            "billig": 3.0,            # Gebot 3 g schlaegt den NPC (1,155 g)
        })

    def test_npc_zaehlt_wenn_er_mehr_zahlt(self):
        info = dict(INFO)
        info[100] = dict(INFO[100], base_value=200)
        self.assertAlmostEqual(pricing.sale_values(MARKET, info)["yew_log"],
                               200 * cfg.NPC_SELL_BOOST_MULTIPLIER)

    def test_ohne_jeden_verkaufsweg_kein_eintrag(self):
        """Lieber kein Wert als 0 - ein Item mit Wert 0 stuende vor jedem ohne."""
        self.assertNotIn("gebunden", pricing.sale_values(MARKET, INFO))

    def test_die_datei_traegt_name_und_wert(self):
        """Die Schreibseite von marktwert.json. Sie lag in `analysis.py` und hing
        damit an pandas; ein breites `except Exception` machte jeden Fehler dort zu
        „uebersprungen". `export_market_values` braucht nur `sale_values` und die
        Standardbibliothek, also laeuft der Test immer."""
        market = {6: {"buy": 95, "sell": 120, "buyVol": 12934, "sellVol": 1842, "avg": 95},
                  9: {"buy": 0, "sell": 0, "buyVol": 0, "sellVol": 0, "avg": 0}}
        info = {6: {"name": "oak_log", "base_value": 13, "can_trade": True,
                    "can_sell_to_npc": True},
                9: {"name": "gebunden", "base_value": 0, "can_trade": False,
                    "can_sell_to_npc": False}}
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "output", "marktwert.json")    # Ordner fehlt noch
            count = pricing.export_market_values(market, info, path)
            with open(path, encoding="utf-8") as f:
                written = json.load(f)
        self.assertEqual(count, 1)
        self.assertEqual(written, {"oak_log": 95.0})

    def test_ein_abgebrochener_export_laesst_die_alte_datei_stehen(self):
        """Projektanalyse 23.11.2026: nach einem Abbruch stand `{"probe e` in der
        Datei, und der Autoclicker las eine leere Wertetabelle statt 115,5."""
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "marktwert.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write('{"probe erz": 115.5}')

            def broken(obj, f, **kwargs):
                f.write('{"probe e')
                raise OSError("Abbruch beim Schreiben")

            with patch.object(pricing, "sale_values", return_value={"probe erz": 120.0}),                     patch.object(pricing.json, "dump", side_effect=broken):
                with self.assertRaises(OSError):
                    pricing.export_market_values({}, {}, path)
            self.assertTrue(os.path.exists(path), "die letzte gültige Datei ist weg")
            with open(path, encoding="utf-8") as f:
                self.assertEqual(json.load(f), {"probe erz": 115.5})
            self.assertEqual(["marktwert.json"], os.listdir(folder),
                             "eine halbe Temp-Datei bleibt liegen")
            with patch.object(pricing, "sale_values", return_value={"probe erz": 120.0}):
                pricing.export_market_values({}, {}, path)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(json.load(f), {"probe erz": 120.0})

    def test_ohne_jeden_wert_wird_nichts_geschrieben(self):
        """Eine leere Tabelle ueberschriebe eine brauchbare Datei mit nichts."""
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "marktwert.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write('{"alt": 1.0}')
            self.assertEqual(pricing.export_market_values({}, {}, path), 0)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(json.load(f), {"alt": 1.0})


class IngredientPriceTest(unittest.TestCase):
    def test_gold_ist_ein_item_und_kostet_eins(self):
        """API-Item 19 ist direktes Gold – früher als 'kein Markteintrag' mit 0 gerechnet."""
        self.assertEqual(GOLD_ITEM_ID, 19)
        price, known = pricing.ingredient_price(19, MARKET)
        self.assertTrue(known)
        self.assertEqual(price, 1.0)
        # Gegenprobe: ohne den Sonderfall wäre die Zeile "unbekannt" und die
        # Carpentry-Kosten fielen auf 0 zurück.
        self.assertFalse(pricing.ingredient_price(18, MARKET).known)

    def test_fehlender_preis_ist_nicht_null(self):
        price, known = pricing.ingredient_price(999, MARKET)
        self.assertFalse(known)
        self.assertEqual(price, 0.0)

    def test_markteintrag_ohne_angebot_gilt_als_unbekannt(self):
        _, known = pricing.ingredient_price(500, MARKET)
        self.assertFalse(known)

    def test_goldkosten_landen_in_der_summe(self):
        picture = pricing.cost_per_action(
            [{"Item": 100, "Amount": 1}, {"Item": GOLD_ITEM_ID, "Amount": 250}],
            MARKET, item_info_map=INFO)
        self.assertTrue(picture.complete)
        self.assertAlmostEqual(picture.costs, 90 + 250)

    def test_fehlende_zutat_macht_die_kosten_unvollstaendig(self):
        picture = pricing.cost_per_action(
            [{"Item": 100, "Amount": 1}, {"Item": 999, "Amount": 2}],
            MARKET, item_info_map=INFO)
        self.assertFalse(picture.complete)
        self.assertEqual(picture.missing_ones, ("item_999",))
        self.assertAlmostEqual(picture.costs, 90)       # nur die bekannte Zeile


class ChainTest(unittest.TestCase):
    """Komplette Ketten: Zeit, Kosten, Autarkie, Nebenertrag."""

    def setUp(self):
        self.recipes = {
            100: _recipe("yew_log", "Woodcutting", 100, 8000),
            200: _recipe("tuna", "Fishing", 200, 9000),
            201: _recipe("cooked_tuna", "Cooking", 201, 3000,
                         costs=[{"Item": 200, "Amount": 1}]),
        }
        self.fish_to_cooked = {200: 201}

    def test_einzelne_stufe_ohne_zutaten(self):
        k = pricing.resolve_chain(100, MARKET, self.recipes, {}, INFO)
        self.assertTrue(k.self_sufficient)
        self.assertTrue(k.costs_known)
        self.assertEqual(k.costs, 0.0)
        # Zeit für EIN Stück: die Aktionszeit geteilt durch die Ausbeute je Aktion.
        # Gegen das Rezept gerechnet statt gegen eine getippte Zahl – sonst prüft der
        # Test die Boost-Formel mit, und die hat ihren eigenen Test.
        recipe = self.recipes[100]
        self.assertAlmostEqual(k.time_ms, recipe["base_time_ms"] / recipe["item_amount"])

    def test_zutat_wird_selbst_hergestellt_statt_gekauft(self):
        recipes = dict(self.recipes)
        recipes[300] = _recipe("plank", "Carpentry", 300, 6000,
                               costs=[{"Item": 100, "Amount": 2}])
        k = pricing.resolve_chain(300, MARKET, recipes, {}, INFO)
        self.assertTrue(k.self_sufficient)
        self.assertEqual(k.costs, 0.0)            # Holz wird gefarmt, nicht gekauft
        self.assertEqual(len(k.steps_list), 2)

    def test_gekaufte_zutat_bricht_die_autarkie(self):
        recipes = {300: _recipe("ring", "Crafting", 300, 5000,
                                costs=[{"Item": 100, "Amount": 2}])}
        k = pricing.resolve_chain(300, MARKET, recipes, {}, INFO)
        self.assertFalse(k.self_sufficient)
        self.assertGreater(k.costs, 0.0)

    def test_gold_kostet_bricht_aber_die_autarkie_nicht(self):
        # Ein Rezept, das Gold kostet, ausserhalb der Carpentry: dort spart Plank
        # bargain das Gold seit dem 02.12.2026 ganz (s. RecipeTest).
        recipes = {300: _recipe("ring", "Crafting", 300, 6000,
                                costs=[{"Item": GOLD_ITEM_ID, "Amount": 250}])}
        k = pricing.resolve_chain(300, MARKET, recipes, {}, INFO)
        self.assertTrue(k.self_sufficient)
        self.assertAlmostEqual(k.costs, 250 / recipes[300]["item_amount"])   # je Stück Ausbeute
        self.assertEqual(k.liquidity, 0.0)       # Gold hat keinen Markt, der knapp wird

    def test_sammeln_bringt_gold_zum_grundwert(self):
        """Ingame 02.12.2026: coal_ore 3.742 Gold/h bei 1.361 Stueck zu 11 g -
        25 % des GRUNDWERTS je Stueck, nicht des NPC-Preises mit Boni."""
        k = pricing.resolve_chain(100, MARKET, self.recipes, {}, INFO)
        self.assertAlmostEqual(k.gathering_gold, 20 * cfg.GATHERING_GOLD_SHARE)
        self.assertEqual(pricing.gathering_gold("Smithing", 100, 10, INFO), 0.0)

    def test_gold_beute_der_zutat_zaehlt_in_der_kette(self):
        """titanium_bar selbst bringt kein Gold (Smithing), das Erz dafuer schon -
        die Kette sammelt es mit."""
        recipes = dict(self.recipes)
        recipes[300] = _recipe("plank", "Carpentry", 300, 6000,
                               costs=[{"Item": 100, "Amount": 2}])
        k = pricing.resolve_chain(300, MARKET, recipes, {}, INFO)
        logs = 2 / recipes[300]["item_amount"]
        self.assertAlmostEqual(k.gathering_gold, logs * 20 * cfg.GATHERING_GOLD_SHARE)

    def test_gold_beute_beim_fisch_zaehlt_den_ganzen_fang(self):
        """sea_serpent: 14.100 Gold/h = 113 Fische x 500 g x 25 % - die gekochte
        Haelfte zaehlt mit, zum Grundwert des rohen Fischs."""
        k = pricing.resolve_chain(201, MARKET, self.recipes, self.fish_to_cooked, INFO)
        caught = 1 / cfg.AUTO_COOK_CHANCE            # Fische je gekochtem Stueck
        self.assertAlmostEqual(k.gathering_gold, caught * 30 * cfg.GATHERING_GOLD_SHARE)

    def test_mallet_gibt_je_aktion_eine_planke_dazu(self):
        """Guardian's mallet: 10 % Chance je AKTION auf die Planke desselben Holzes.
        Ingame bei oak: 1.619 Aktionen/h, ~162 Planken - die doppelte Ausbeute des
        Lumberjacks verdoppelt die Planken nicht."""
        log = _recipe("yew_log", "Woodcutting", 100, 8000)
        plank = _recipe("yew_plank", "Carpentry", 400, 6000,
                        costs=[{"Item": 100, "Amount": 1}, {"Item": GOLD_ITEM_ID, "Amount": 125}])
        other = _recipe("ignis_heartwood", "Carpentry", 500, 6000, costs=[{"Item": 100, "Amount": 3}])
        pricing.attach_plank_drops([log, plank, other], chance=0.10)
        self.assertEqual(log["bonus_drops"], ((400, 0.10),))
        self.assertNotIn("bonus_drops", plank)
        k = pricing.resolve_chain(100, MARKET, {100: log, 400: plank}, {}, INFO)
        actions = 1 / log["item_amount"]                   # Aktionen je Stamm
        sold = pricing.effective_sell_price(400, MARKET, INFO,
                                            3_600_000 / log["base_time_ms"] * 0.10).price
        self.assertAlmostEqual(k.side_yield, actions * 0.10 * sold)
        self.assertEqual([(i, round(q, 6)) for i, q, _ in k.side_items], [(400, round(actions * 0.10, 6))])

    def test_lamp_gibt_kohle_bei_erz_ueber_kohle(self):
        """Guardian's lamp: titanium_ore zeigte ingame +55,5 Kohle bei 278 Aktionen/h
        (20 % je Aktion). Erze unter Kohle und Kohle selbst bekommen nichts."""
        def ore(name, item_id, level):
            r = _recipe(name, "Mining", item_id, 12000)
            r["level"] = level
            return r
        coal, iron, titan = ore("coal_ore", 31, 30), ore("iron_ore", 30, 15), ore("titanium_ore", 42, 85)
        amethyst = ore("amethyst", 50, 105)
        pricing.attach_coal_drops([coal, iron, titan, amethyst], chance=0.20)
        self.assertEqual(titan["bonus_drops"], ((31, 0.20),))
        self.assertEqual(amethyst["bonus_drops"], ((31, 0.20),))
        self.assertNotIn("bonus_drops", coal)
        self.assertNotIn("bonus_drops", iron)

    def test_detailfenster_vom_25_12_2026(self):
        """Drei Fenster aus dem Spiel, abgeschrieben. Beim amethyst fehlte die Kohle der
        Lampe (`*_ore` im Namen verlangt), und das neue Clanhaus gibt 30 % XP."""
        coal = dict(_recipe("coal_ore", "Mining", 31, 7500, xp=24.0), level=30)
        amethyst = dict(_recipe("amethyst", "Mining", 50, 56000, xp=330.0), level=105)
        pricing.attach_coal_drops([coal, amethyst])
        for recipe, actions, items, xp in (
                (_recipe("tuna", "Fishing", 200, 45000, xp=205.0), 216, 453, 85779),
                (amethyst, 174, 182, 90035),
                (_recipe("titanium_bar", "Smithing", 46, 30000, xp=225.0), 267, 267, 93013)):
            per_hour = 3_600_000 / recipe["base_time_ms"]
            self.assertEqual(round(per_hour), actions, recipe["name"])
            self.assertEqual(round(per_hour * recipe["item_amount"]), items, recipe["name"])
            self.assertLess(abs(per_hour * recipe["xp"] / xp - 1), 0.001, recipe["name"])
        self.assertAlmostEqual(3_600_000 / amethyst["base_time_ms"]
                               * dict(amethyst["bonus_drops"])[31], 34.7, places=1)

    def _bar_with_lamp(self, bar_price):
        """Barren aus Erz und Kohle, die Lampe wirft beim Erz Kohle ab."""
        coal = dict(_recipe("coal_ore", "Mining", 31, 7500), level=30)
        ore = dict(_recipe("titanium_ore", "Mining", 42, 35000), level=85)
        bar = _recipe("titanium_bar", "Smithing", 46, 30000,
                      costs=[{"Item": 42, "Amount": 3}, {"Item": 31, "Amount": 9}])
        recipes = [coal, ore, bar]
        pricing.attach_coal_drops(recipes)
        by_output = {r["item_id"]: r for r in recipes}
        market = {i: {"buy": p, "sell": 0, "buyVol": 10 ** 7, "sellVol": 0, "avg": 0}
                  for i, p in ((31, 139), (42, 622), (46, bar_price))}
        info = {i: {"name": r["name"], "base_value": 1, "can_trade": True, "can_sell_to_npc": True}
                for i, r in by_output.items()}
        sold = pricing.resolve_chain(46, market, by_output, {}, info)
        chosen = pricing.use_own_drops(sold, 46, market, by_output, info)
        rate = 3_600_000 / chosen.time_ms
        gold = rate * (pricing.effective_sell_price(46, market, info, rate).price + chosen.side_yield)
        plan = json.loads(json.dumps(planner.snapshot(recipes, market, info, {}, {}, {})))
        planned = max(r["gold"] for r in planner.rank(plan)["rows"] if r["id"] == 46)
        self.assertAlmostEqual(gold, planned, places=3)     # der Farmplaner sagt dasselbe
        return sold, chosen, coal

    def test_kohle_der_lampe_geht_zuerst_in_den_barren(self):
        """titanium_bar am 25.12.2026: 0,36 Kohle je Barren fielen beim Erz ab, wurden
        verkauft und daneben neu abgebaut."""
        sold, chosen, coal = self._bar_with_lamp(3400)
        drop = sold.side_items[0][1]
        self.assertEqual((chosen.side_items, chosen.side_yield), ((), 0.0))
        self.assertAlmostEqual(sold.time_ms - chosen.time_ms,
                               drop * coal["base_time_ms"] / coal["item_amount"])
        self.assertAlmostEqual(sum(s[3] for s in chosen.steps_list), chosen.time_ms)
        amounts = {s[0]: s[2] for s in chosen.steps_list}
        self.assertAlmostEqual(amounts["coal_ore"] + drop,
                               {s[0]: s[2] for s in sold.steps_list}["coal_ore"])

    def test_kohle_der_lampe_wird_verkauft_wenn_das_mehr_bringt(self):
        """Ein billiger Barren: die gesparte Abbauzeit ist weniger wert als die Kohle."""
        sold, chosen, _ = self._bar_with_lamp(500)
        self.assertEqual(chosen, sold)

    def test_unbekannter_zutatenpreis_wird_gemeldet_nicht_genullt(self):
        recipes = {300: _recipe("ring", "Crafting", 300, 5000,
                                costs=[{"Item": 999, "Amount": 2}])}
        k = pricing.resolve_chain(300, MARKET, recipes, {}, INFO)
        self.assertFalse(k.costs_known)
        self.assertEqual(k.missing_ones, ("item_999",))

    def test_auto_cook_verkauft_den_rohen_rest(self):
        """Ein Fischzug liefert je zur Hälfte gekocht und roh – der rohe Teil zählt."""
        k = pricing.resolve_chain(201, MARKET, self.recipes, self.fish_to_cooked, INFO)
        self.assertGreater(k.side_yield, 0.0)
        # Pro gekochtem Stück fällt genau ein rohes an (Chance 0,5).
        raw_per_unit = (1.0 - cfg.AUTO_COOK_CHANCE) / cfg.AUTO_COOK_CHANCE
        channel = pricing.effective_sell_price(200, MARKET, INFO, raw_per_unit)
        self.assertAlmostEqual(k.side_yield, raw_per_unit * channel.price)

    def test_rohrest_versteuert_je_stunde_nicht_je_stueck(self):
        """Angeboten wird eine Stunde Fischen, nicht der eine rohe Fisch, der auf
        ein gekochtes Stueck faellt. Mit dem Stueck-Rest galt billiger Fisch unter
        100 g als steuerfrei (carp, trout, piranha ...)."""
        market = dict(MARKET)
        market[210] = {"buy": 36, "sell": 40, "buyVol": 50000, "sellVol": 50000, "avg": 36}
        info = dict(INFO)
        info[210] = {"name": "raw_carp", "base_value": 1, "can_trade": True, "can_sell_to_npc": True}
        info[211] = {"name": "cooked_carp", "base_value": 1, "can_trade": True, "can_sell_to_npc": True}
        recipes = {210: _recipe("raw_carp", "Fishing", 210, 5000),
                   211: _recipe("cooked_carp", "Cooking", 211, 3000,
                                costs=[{"Item": 210, "Amount": 1}])}
        k = pricing.resolve_chain(211, market, recipes, {210: 211}, info)
        raw_per_unit = (1.0 - cfg.AUTO_COOK_CHANCE) / cfg.AUTO_COOK_CHANCE
        self.assertAlmostEqual(k.side_yield, raw_per_unit * 36 * 0.99)

    def test_roher_fisch_kommt_mit_auto_cook_nur_teilweise_roh(self):
        """Ein Fischzug liefert `AUTO_COOK_CHANCE` gekocht - fuer rohen Fisch also
        mehr Zuege, und der gekochte Teil ist Nebenertrag. Vorher rechnete roher
        Fisch, als kaeme der ganze Fang roh an (raw_piranha 61.564 statt 52.256
        Gold/h; sea_serpent_scale bekam doppelt so viele rohe Seeschlangen)."""
        k = pricing.resolve_chain(200, MARKET, self.recipes, self.fish_to_cooked, INFO)
        fish = self.recipes[200]
        raw_share = 1.0 - cfg.AUTO_COOK_CHANCE
        self.assertAlmostEqual(k.time_ms, fish["base_time_ms"] / (fish["item_amount"] * raw_share))
        cooked_per_raw = cfg.AUTO_COOK_CHANCE / raw_share
        cooked_per_hour = 3_600_000.0 / fish["base_time_ms"] * fish["item_amount"] * cfg.AUTO_COOK_CHANCE
        cooked = pricing.effective_sell_price(201, MARKET, INFO, cooked_per_hour)
        self.assertAlmostEqual(k.side_yield, cooked_per_raw * cooked.price)
        self.assertEqual([s[1] for s in k.steps_list], ["Fishing"])

    def test_nebenprodukt_steht_in_der_kette(self):
        """Damit die Begruendung den Nebenertrag durchs Buch verkaufen kann, sagt die
        Kette, WAS anfaellt, wie viel und was der NPC dafuer zahlt."""
        k = pricing.resolve_chain(201, MARKET, self.recipes, self.fish_to_cooked, INFO)
        raw_per_unit = (1.0 - cfg.AUTO_COOK_CHANCE) / cfg.AUTO_COOK_CHANCE
        self.assertEqual(len(k.side_items), 1)
        item, qty, npc = k.side_items[0]
        self.assertEqual(item, 200)
        self.assertAlmostEqual(qty, raw_per_unit)
        self.assertAlmostEqual(npc, 30 * cfg.NPC_SELL_BOOST_MULTIPLIER)

    def test_gleiche_nebenprodukte_werden_zusammengezaehlt(self):
        """power_pizza fischt zwei Fische; dieselbe Zutat zweimal faengt denselben
        Fisch doppelt - das ist EIN Nebenprodukt mit doppelter Menge."""
        recipes = dict(self.recipes)
        recipes[300] = _recipe("einmal", "Cooking", 300, 1000, costs=[{"Item": 201, "Amount": 1}])
        recipes[301] = _recipe("zweimal", "Cooking", 301, 1000,
                               costs=[{"Item": 201, "Amount": 1}, {"Item": 201, "Amount": 1}])
        once = pricing.resolve_chain(300, MARKET, recipes, self.fish_to_cooked, INFO).side_items
        twice = pricing.resolve_chain(301, MARKET, recipes, self.fish_to_cooked, INFO).side_items
        self.assertEqual(len(twice), 1)
        self.assertAlmostEqual(twice[0][1], 2 * once[0][1])

    def test_roh_und_gekocht_sind_derselbe_fischzug(self):
        """Gefragt von beiden Seiten: dieselben Zuege je Stunde, derselbe Ertrag."""
        def gold_h(item_id):
            k = pricing.resolve_chain(item_id, MARKET, self.recipes, self.fish_to_cooked, INFO)
            per_hour = 3_600_000.0 / k.time_ms
            price = pricing.effective_sell_price(item_id, MARKET, INFO, per_hour).price
            return per_hour * (price + k.side_yield - k.costs)
        self.assertAlmostEqual(gold_h(200), gold_h(201))

    def test_auto_cook_fischt_statt_zu_kochen(self):
        k = pricing.resolve_chain(201, MARKET, self.recipes, self.fish_to_cooked, INFO)
        self.assertEqual([s[1] for s in k.steps_list], ["Fishing"])

    def test_rohen_rest_selbst_kochen(self):
        """Ein Zug liefert je zur Haelfte gekocht und roh; der rohe Teil kostet
        Kochzeit und kommt mit der Ausbeute des Kochrezepts dazu."""
        k = pricing.cook_rest_chain(201, MARKET, self.recipes, self.fish_to_cooked, INFO)
        fish, cook = self.recipes[200], self.recipes[201]
        raw = fish["item_amount"] * (1 - cfg.AUTO_COOK_CHANCE)
        cooked = fish["item_amount"] * cfg.AUTO_COOK_CHANCE + raw * cook["item_amount"]
        self.assertAlmostEqual(k.time_ms, (fish["base_time_ms"] + raw * cook["base_time_ms"]) / cooked)
        self.assertEqual([s[1] for s in k.steps_list], ["Fishing", "Cooking"])
        self.assertAlmostEqual(sum(s[3] for s in k.steps_list), k.time_ms)
        self.assertEqual((k.side_items, k.side_yield, k.self_sufficient), ((), 0.0, True))
        self.assertIsNone(pricing.cook_rest_chain(100, MARKET, self.recipes,
                                                  self.fish_to_cooked, INFO))

    def test_auto_cook_abschaltbar(self):
        """Ohne den Schalter steht wieder die alte, pessimistische Rechnung da."""
        old = pricing.AUTO_COOK_SELL_REST
        try:
            pricing.AUTO_COOK_SELL_REST = False
            k = pricing.resolve_chain(201, MARKET, self.recipes, self.fish_to_cooked, INFO)
            self.assertEqual(k.side_yield, 0.0)
        finally:
            pricing.AUTO_COOK_SELL_REST = old

    def test_zyklus_bricht_die_rekursion(self):
        recipes = {
            300: _recipe("a", "Crafting", 300, 1000, costs=[{"Item": 301, "Amount": 1}]),
            301: _recipe("b", "Crafting", 301, 1000, costs=[{"Item": 300, "Amount": 1}]),
        }
        k = pricing.resolve_chain(300, MARKET, recipes, {}, INFO)
        self.assertFalse(k.self_sufficient)


class OrderbookTest(unittest.TestCase):
    def test_orderbook_walk_reference_values(self):
        self.assertEqual(walk_orderbook([(90, 5), (100, 2)], 4), (380.0, 4, 90))

    def test_ohne_angebote_bleibt_das_gebot_die_untergrenze(self):
        depth = {COMPREHENSIVE_AVG_FIELDS["Avg30D"]: 70}
        result = patience_analysis(depth, 100, 10, 0)
        self.assertEqual((result["price"], result["gold_h"]), (100, 990))

    def test_patience_and_trend_reference_values(self):
        depth = {
            "lowestSellPricesWithVolume": [{"key": 120, "value": 10}],
            "tradeVolume1Day": 240,
            COMPREHENSIVE_AVG_FIELDS["Avg1D"]: 120,
            COMPREHENSIVE_AVG_FIELDS["Avg7D"]: 110,
            COMPREHENSIVE_AVG_FIELDS["Avg30D"]: 100,
        }
        result = patience_analysis(depth, 100, 20, 50)
        self.assertEqual(result["price"], 119)
        self.assertAlmostEqual(result["waiting_h"], 2.0)
        position, trend = price_position(120, depth)
        self.assertAlmostEqual(position, 0.2)
        self.assertEqual(trend, "steigend")

    def test_geduld_wartet_auf_ein_ganzes_stueck(self):
        """otherworldly_bar: 0,0335 Stueck je Stunde. Mit der Stundenmenge stand
        "1 h Produktion ist in unter 1 h weg" - fuer einen Barren, der 30 h dauert."""
        depth = {"lowestSellPricesWithVolume": [{"key": 220_000_000, "value": 1}],
                 cfg.COMPREHENSIVE_VOLUME_FIELD: 2}
        result = patience_analysis(depth, 151_000_000, 0.0335, 114_000_000)
        self.assertAlmostEqual(result["waiting_h"], 12.0)
        self.assertTrue(result["per_piece"])
        # Der Ertrag bleibt einer je Stunde.
        self.assertAlmostEqual(result["gold_h"],
                               0.0335 * (net_player_price(219_999_999) - 114_000_000))

    def test_geduld_rechnet_den_nebenertrag_mit(self):
        """cooked_piranha: mit Geduld 21.000 Gold/h, sofort 90.000 - der rohe Rest
        fehlte im eigenen Angebot, obwohl er dort genauso anfaellt."""
        depth = {"lowestSellPricesWithVolume": [{"key": 12, "value": 10}],
                 cfg.COMPREHENSIVE_VOLUME_FIELD: 1000}
        without = patience_analysis(depth, 11, 1943.3, 0)["gold_h"]
        with_side = patience_analysis(depth, 11, 1943.3, 0, side_per_unit=35.0)["gold_h"]
        self.assertAlmostEqual(with_side - without, 1943.3 * 35.0)

    def test_gold_zum_schnitt_rechnet_wie_das_gebot(self):
        """Oak am 02.12.2026: Gebot 72 g, Schnitte 99 / 96 / 85 g. Dieselbe Stunde
        zum Schnitt verkauft - gleiche Menge, gleiche Steuer, gleiche Kosten und
        gleicher Nebenertrag, nur der Preis ist ein anderer."""
        depth = {COMPREHENSIVE_AVG_FIELDS["Avg1D"]: 99, COMPREHENSIVE_AVG_FIELDS["Avg7D"]: 96,
                 COMPREHENSIVE_AVG_FIELDS["Avg30D"]: 85}
        out = gold_at_averages(depth, 3400.0, 1000.0, side_per_hour=500.0)
        self.assertEqual(list(out), ["Avg1D", "Avg7D", "Avg30D"])
        for key, price in (("Avg1D", 99), ("Avg7D", 96), ("Avg30D", 85)):
            self.assertEqual(out[key][0], price)
            self.assertAlmostEqual(out[key][1], 3400 * net_player_price(price, 3400) + 500 - 1000)
        # Kein Handel, kein Schnitt - und eine langsame Kette bietet ein ganzes Stueck an.
        self.assertEqual(gold_at_averages({}, 3400, 0)["Avg1D"], (None, None))
        slow = gold_at_averages({COMPREHENSIVE_AVG_FIELDS["Avg1D"]: 99}, 0.5, 0)["Avg1D"][1]
        self.assertAlmostEqual(slow, 0.5 * 99)       # 99 g < 100 g: steuerfrei
        # Nebenertrag je Schnitt: die Planke zu IHREM Schnitt, nicht zum heutigen Gebot.
        per_key = gold_at_averages(depth, 3400.0, 1000.0,
                                   side_per_hour={"Avg1D": 700.0, "Avg7D": 600.0})
        self.assertAlmostEqual(per_key["Avg1D"][1], 3400 * net_player_price(99, 3400) + 700 - 1000)
        self.assertAlmostEqual(per_key["Avg30D"][1], 3400 * net_player_price(85, 3400) - 1000)


    def test_24h_urteil_nach_dem_rest_vom_stundenwert(self):
        from market_analysis.orderbook import day_share, day_verdict
        self.assertEqual(day_verdict(95, 100), "ok")
        self.assertEqual(day_verdict(80, 100), "knapp")
        self.assertEqual(day_verdict(60, 100), "nein")
        self.assertIsNone(day_verdict(50, -10))          # schon die erste Stunde Verlust
        self.assertIsNone(day_verdict(None, 100))
        self.assertAlmostEqual(day_share({cfg.COMPREHENSIVE_VOLUME_FIELD: 1000}, 2400), 2.4)
        self.assertIsNone(day_share({}, 2400))

    def test_langsame_kette_misst_ohne_das_beste_gebot(self):
        """otherworldly_shield, 130 h je Stueck: ein Gebot zu 600 Mio., das naechste
        zu 111 Mio. Bis der Schild fertig ist, kann der eine Bieter weg sein."""
        book = [(600_000_000, 1), (111_111_112, 1)]
        measured, dropped = bids_for_measurement(book, 0.00771)
        self.assertEqual(measured, [(111_111_112, 1)])
        self.assertEqual(dropped, (600_000_000, 1))

    def test_schnelle_kette_misst_das_ganze_buch(self):
        """Ab einem Stueck je Stunde ist die Momentaufnahme frisch genug."""
        book = [(92, 51_001), (91, 93_338)]
        self.assertEqual(bids_for_measurement(book, 3400.8), (book, None))
        self.assertEqual(bids_for_measurement(book, 1.0), (book, None))
        self.assertEqual(bids_for_measurement([], 0.5), ([], None))

    def test_ein_einziges_gebot_laesst_ein_leeres_buch(self):
        self.assertEqual(bids_for_measurement([(150, 9)], 0.5), ([], (150, 9)))

    def test_preis_position_erwartet_brutto(self):
        """Netto gegen den Brutto-Schnitt zu halten meldet bei jedem Item -1%."""
        depth = {COMPREHENSIVE_AVG_FIELDS["Avg30D"]: 100}
        gross, _ = price_position(100, depth)
        self.assertAlmostEqual(gross, 0.0)
        net, _ = price_position(net_player_price(100), depth)
        self.assertAlmostEqual(net, -0.01)


class ReliabilityTest(unittest.TestCase):
    """Wie weit man sich auf ein Gold/h verlassen kann: Zufallsdrop oder Zukauf.

    otherworldly_bar vom 04.10.2026 stand mit 1,17 Mio. Gold/h auf Platz 1 - aus
    5,01 Mio. Erloes und 3,83 Mio. Zukauf je Stunde. Eine Woche spaeter lag das
    beste Gebot bei 20 statt 151 Mio., und die Kette rechnete -2,9 Mio. Gold/h.
    """

    def test_ohne_zukauf_volle_verlaesslichkeit(self):
        self.assertEqual(pricing.chain_reliability("Mining -> Smithing", True, 5e6, 0.0),
                         (1.0, ""))

    def test_zukauf_ist_der_preispuffer(self):
        factor, reason = pricing.chain_reliability("Mining -> Smithing", False,
                                                   5_007_481, 3_833_413)
        self.assertAlmostEqual(factor, 0.2345, places=3)
        self.assertIn("Zukauf: 77%", reason)

    def test_gold_als_zutat_ist_kein_zukauf(self):
        """Naegel kosten Gold, lassen die Kette aber autark (s. resolve_chain)."""
        self.assertEqual(pricing.chain_reliability("Carpentry", True, 1000, 400)[0], 1.0)

    def test_der_schwaechste_grund_zaehlt(self):
        farming = cfg.SKILL_RELIABILITY["Farming"][0]
        factor, reason = pricing.chain_reliability("Farming -> Cooking", False, 100, 10)
        self.assertEqual(factor, farming)
        self.assertIn("Farming", reason)
        self.assertIn("Zukauf", reason)
        self.assertAlmostEqual(
            pricing.chain_reliability("Farming", False, 100, 90)[0], 0.1)

    def test_rangbasis_ist_ein_bekannter_wert(self):
        """Config und README nannten "geduld", der Code pruefte auf "patience" -
        wer umstellte, bekam still den Sofortverkauf."""
        self.assertIn(cfg.RANKING_BASIS, cfg.RANKING_BASES)
        self.assertEqual(cfg.RANKING_BASES, ("instant", "patience"))

    def test_ohne_erloes_kein_puffer(self):
        self.assertEqual(pricing.purchase_buffer(0, 0), 0.0)
        self.assertEqual(pricing.purchase_buffer(100, 150), 0.0)

    def test_ein_verlust_wird_nicht_kleiner(self):
        """Abwerten heisst kleiner machen. Eine verlustreiche Kette mit Zukauf hat
        den Faktor 0 - mal genommen stuende sie mit 0 ueber jedem anderen Verlust."""
        self.assertEqual(pricing.weighted_gold(200, 0.5), 100)
        self.assertEqual(pricing.weighted_gold(-1000, 0.0), -1000)
        self.assertEqual(pricing.weighted_gold(-1000, 0.5), -1000)


class OutlierTest(unittest.TestCase):
    """Ein einzelner Eintrag weit weg vom gehandelten Schnitt ist kein Marktpreis.

    Gefunden im Oak-Buch vom 04.10.2026: ein Angebot zu 464.650 g machte den Chart
    unlesbar (1,56 Mrd. Gold/h, alle anderen Linien auf null). Auf der anderen Seite
    des Buchs - als Gebot - haette dasselbe Stueck die ganze Rangliste getragen.
    """

    def test_ausreisser_im_buch_zaehlen_nicht(self):
        self.assertEqual([p for p, _ in buy_levels_from_depth(OAK_BOOK)], [95, 91, 52, 27])
        self.assertEqual([p for p, _ in sell_levels_from_depth(OAK_BOOK)], [120, 128])

    def test_ohne_gehandelten_schnitt_bleibt_das_buch_wie_es_ist(self):
        """Ohne Abschluss kein Massstab - dann wird nichts weggeraeumt."""
        book = {k: v for k, v in OAK_BOOK.items() if k not in COMPREHENSIVE_AVG_FIELDS.values()}
        self.assertEqual(len(buy_levels_from_depth(book)), 5)
        self.assertEqual(len(sell_levels_from_depth(book)), 3)

    def test_geduld_setzt_nicht_beim_ausreisser_an(self):
        """Steht nur das Angebot zu 464.650 g im Buch, ist es kein Preis, den man
        um 1 g unterbieten koennte - sonst waere Geduld 4.900-mal so viel wert."""
        depth = dict(OAK_BOOK, lowestSellPricesWithVolume=[{"key": 464650, "value": 1}])
        result = patience_analysis(depth, 95, 3400, 0)
        self.assertLess(result["price"], 200)

    def test_unplausibles_gebot_wird_durch_die_naechste_stufe_ersetzt(self):
        """Ein Gebot zu 464.650 g fuer EIN Stueck stuende sonst als Preis fuer die
        ganze Stunde da."""
        entry = {"buy": 464650, "buyVol": 1, "sell": 120, "sellVol": 1842, "avg": 95}
        depth = dict(OAK_BOOK, highestBuyPricesWithVolume=[
            {"key": 464650, "value": 1}, {"key": 95, "value": 12934}])
        self.assertTrue(implausible_top(entry))
        fixed = corrected_top(entry, depth)
        self.assertEqual((fixed["buy"], fixed["buyVol"]), (95, 12934))
        self.assertEqual((fixed["sell"], fixed["sellVol"]), (120, 1842))

    def test_einzelnes_billigangebot_macht_eine_zutat_nicht_kostenlos(self):
        entry = {"buy": 90, "buyVol": 500, "sell": 1, "sellVol": 1, "avg": 100}
        depth = {"lowestSellPricesWithVolume": [{"key": 1, "value": 1}, {"key": 105, "value": 500}]}
        fixed = corrected_top(entry, depth)
        self.assertEqual(pricing.ingredient_price(7, {7: fixed}), (105.0, True))

    def test_ohne_buch_faellt_der_ausreisser_ersatzlos_weg(self):
        """Lieber kein Gebot als eins, das es nur fuer ein Stueck gibt."""
        entry = {"buy": 464650, "buyVol": 1, "sell": 120, "sellVol": 1842, "avg": 95}
        fixed = corrected_top(entry, None)
        self.assertFalse(pricing.valid_sell_market(fixed))
        self.assertTrue(pricing.valid_buy_market(fixed))

    def test_plausible_bestpreise_bleiben_unberuehrt(self):
        self.assertFalse(any(implausible_top(entry) for entry in MARKET.values()))
        self.assertFalse(implausible_top(None))

    def test_ein_schlechter_bestpreis_ist_ein_echter_preis(self):
        """Nur was eine Zahl schoent, faellt weg. bronze_bar verlor im ersten Wurf
        sein Gebot von 25 g (Schnitt 262 g) und stand beim NPC-Preis von 13,86 g -
        man kann aber jetzt fuer 25 g verkaufen. Ebenso bleibt ein teures Angebot
        der Preis, den man fuer eine Zutat zahlen muss."""
        low_bid = {"buy": 25, "buyVol": 40, "sell": 191, "sellVol": 30, "avg": 262}
        high_ask = {"buy": 80, "buyVol": 40, "sell": 1500, "sellVol": 3, "avg": 84}
        for entry in (low_bid, high_ask):
            self.assertFalse(implausible_top(entry))
            self.assertEqual(corrected_top(entry, None), entry)


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.conn = history.open_db(":memory:")

    def tearDown(self):
        self.conn.close()

    def _row(self, item="oak", **remainder):
        row = {"item": item, "item_id": 1, "skill": "Woodcutting", "bid": 76,
               "ask": 90, "avg": 78, "bid_vol": 6178, "ask_vol": 5000,
               "npc_preis": 23, "kosten_h": 0, "gold_h": 1000,
               "gold_h_real": 900, "verkaufsweg": "Spieler", "rang": 1,
               "warnungen": ""}
        row.update(remainder)
        return row

    def test_lauf_speichert_zeitpunkt_version_und_confighash(self):
        with history.run_ctx(self.conn) as run_id:
            history.write_items(self.conn, run_id, [self._row()])
        run = history.last_runs(self.conn)[0]
        self.assertTrue(run["ts"])
        self.assertTrue(run["code_version"])
        self.assertEqual(len(run["config_hash"]), 12)
        self.assertEqual(run["items"], 1)
        # `notiz` gibt es nur noch, weil bestehende Datenbanken die Spalte haben: der
        # Code schreibt sie nicht, sie behaelt ihren Standardwert.
        self.assertEqual(run["notiz"], "")

    def test_jede_spalte_der_zeile_kommt_in_der_datenbank_an(self):
        """Die Testzeile trägt genau die Spalten der Tabelle — und ihre Werte kommen an.

        `_row` hatte `warnings` statt `warnungen`: `write_items` liest nur die
        Spalten aus `ITEM_COLUMNS`, der falsch benannte Wert wurde still
        ignoriert, und kein Test sah je einen Warnungstext in der Datenbank.
        """
        columns = set(history.ITEM_COLUMNS)
        self.assertLessEqual(set(self._row()), columns)
        with history.run_ctx(self.conn) as run_id:
            history.write_items(self.conn, run_id, [self._row(warnungen="Preis unplausibel")])
        stored = self.conn.execute("SELECT warnungen FROM items").fetchone()[0]
        self.assertEqual(stored, "Preis unplausibel")

    def test_nur_erfolgreiche_laeufe_werden_uebernommen(self):
        with self.assertRaises(RuntimeError):
            with history.run_ctx(self.conn) as run_id:
                history.write_items(self.conn, run_id, [self._row()])
                raise RuntimeError("Abbruch mitten im Lauf")
        self.assertEqual(history.last_runs(self.conn), [])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM items").fetchone()[0], 0)

    def test_trend_sortiert_am_selben_tag_nach_uhrzeit_und_lauf(self):
        for hour, gold in [(8, 1), (12, 2), (12, 3), (10, 4)]:
            with history.run_ctx(self.conn, datetime(2026, 1, 1, hour)) as run:
                history.write_items(self.conn, run, [self._row(gold_h=gold)])
        trend = history.trend_rows(self.conn, "oak", limit=3)
        self.assertEqual([r["gold_h"] for r in trend], [3, 2, 4])

    def test_verdichtung_behaelt_uebersicht_und_trennt_gleichnamige_items(self):
        old = datetime.now() - timedelta(days=cfg.HISTORY_DETAIL_DAYS + 2)
        summary = [{"item": "oak", "item_id": 1, "gear": 200}]
        with history.run_ctx(self.conn, old, summary=summary) as run:
            history.write_items(self.conn, run, [self._row(item_id=1, gold_h=200),
                                                 self._row(item_id=2, gold_h=400)])
        history.tidy_up(self.conn)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM items").fetchone()[0], 0)
        self.assertEqual(history.summary_rows(self.conn, 1, 5), summary)
        self.assertEqual({r["item_id"]: r["gold_h"] for r in history.trend_rows(self.conn, "oak")},
                         {1: 200, 2: 400})

    def test_bestehende_tageswerte_ueberstehen_den_neuen_schluessel(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "alt.db")
            conn = sqlite3.connect(path)
            conn.executescript(history.SCHEMA.replace("PRIMARY KEY (tag, item, item_id)",
                                                      "PRIMARY KEY (tag, item)"))
            conn.execute("INSERT INTO daily (tag,item,item_id,laeufe,gold_h) "
                         "VALUES ('2026-01-01','oak',1,1,200)")
            conn.commit()
            conn.close()
            conn = history.open_db(path)
            try:
                conn.execute("INSERT INTO daily (tag,item,item_id,laeufe,gold_h) "
                             "VALUES ('2026-01-01','oak',2,1,400)")
                self.assertEqual(sorted(r["gold_h"] for r in history.trend_rows(conn, "oak")), [200, 400])
            finally:
                conn.close()

    def test_config_hash_erfasst_skill_ausnahmen_und_verlaesslichkeit(self):
        from dataclasses import replace
        before = history.config_hash()
        with patch.dict(cfg.SKILLS, Mining=replace(cfg.SKILLS["Mining"], equipment_speed_boost=0.123)):
            self.assertNotEqual(before, history.config_hash())
        with patch.dict(cfg.SKILL_RELIABILITY, Mining=(0.5, "Test")):
            self.assertNotEqual(before, history.config_hash())
        with patch.object(cfg, "SMELTING_MAGIC_EXCLUDED_ITEM_NAMES", ("probe",)):
            self.assertNotEqual(before, history.config_hash())
        with patch.object(cfg, "SKILLS", dict(reversed(list(cfg.SKILLS.items())))):
            self.assertEqual(before, history.config_hash())

    def test_config_hash_aendert_sich_mit_den_annahmen(self):
        class Other:
            pass
        other = Other()
        for name in cfg.CONFIG_HASH_KEYS:
            setattr(other, name, getattr(cfg, name, None))
        before = history.config_hash(other)
        other.FARMING_TRICKERY_SAVE = 0.25
        self.assertNotEqual(before, history.config_hash(other))

    def test_orderbuch_nur_fuer_die_wichtigsten_kandidaten(self):
        books = [{"item": f"i{n}", "item_id": n, "kauf": [(10, 5)], "verkauf": []}
                   for n in range(5)]
        with history.run_ctx(self.conn) as run_id:
            history.write_orderbook(self.conn, run_id, books, top_n=2)
        ids = {z["item_id"] for z in
               self.conn.execute("SELECT item_id FROM orderbook").fetchall()}
        self.assertEqual(ids, {0, 1})

    def test_alte_details_werden_zu_tageswerten_und_verschwinden(self):
        old = datetime.now() - timedelta(days=cfg.HISTORY_DETAIL_DAYS + 5)
        with history.run_ctx(self.conn, timestamp=old) as run_id:
            history.write_items(self.conn, run_id, [self._row(gold_h=1000)])
        with history.run_ctx(self.conn) as run_id:
            history.write_items(self.conn, run_id, [self._row(gold_h=2000)])

        report = history.tidy_up(self.conn)
        self.assertEqual(report["condensed"], 1)
        self.assertEqual(report["items"], 1)
        daily = self.conn.execute("SELECT tag, gold_h FROM daily").fetchall()
        self.assertEqual(len(daily), 1)
        self.assertAlmostEqual(daily[0]["gold_h"], 1000)
        # Der junge Lauf bleibt als Detailzeile stehen.
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM items").fetchone()[0], 1)

    def test_verdichten_ist_wiederholbar(self):
        old = datetime.now() - timedelta(days=cfg.HISTORY_DETAIL_DAYS + 5)
        with history.run_ctx(self.conn, timestamp=old) as run_id:
            history.write_items(self.conn, run_id, [self._row()])
        limit = (datetime.now() - timedelta(days=cfg.HISTORY_DETAIL_DAYS)).strftime("%Y-%m-%d")
        history.condense_until(self.conn, limit)
        history.condense_until(self.conn, limit)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM daily").fetchone()[0], 1)

    def test_alte_orderbuecher_verschwinden_frueher_als_details(self):
        old = datetime.now() - timedelta(days=cfg.HISTORY_ORDERBOOK_DAYS + 2)
        with history.run_ctx(self.conn, timestamp=old) as run_id:
            history.write_items(self.conn, run_id, [self._row()])
            history.write_orderbook(
                self.conn, run_id,
                [{"item": "oak", "item_id": 1, "kauf": [(76, 10)], "verkauf": []}])
        history.tidy_up(self.conn)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM orderbook").fetchone()[0], 0)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM items").fetchone()[0], 1)

    def _without_git(self):
        """`code_version()` startet je Lauf ein git: bei hundert Läufen sechs Sekunden."""
        self.enterContext(patch.object(history, "code_version", return_value="test"))

    def test_hoechstens_hundert_alte_laufprotokolle(self):
        self._without_git()
        old = datetime.now() - timedelta(days=cfg.HISTORY_DETAIL_DAYS + 5)
        for _ in range(cfg.HISTORY_RUN_LIMIT + 5):
            with history.run_ctx(self.conn, timestamp=old) as run_id:
                history.write_items(self.conn, run_id, [self._row()])
        history.tidy_up(self.conn)
        count = self.conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
        self.assertEqual(count, cfg.HISTORY_RUN_LIMIT)

    def test_das_lauflimit_loescht_keine_jungen_messwerte(self):
        """Projektanalyse 23.11.2026: ein Lauf von gestern und 100 von heute — danach
        hatte gestern null Details und null Tageswerte."""
        self._without_git()
        now = datetime.now()
        with history.run_ctx(self.conn, timestamp=now - timedelta(days=1)) as run_id:
            history.write_items(self.conn, run_id, [self._row()])
            history.write_orderbook(
                self.conn, run_id,
                [{"item": "oak", "item_id": 1, "kauf": [(76, 10)], "verkauf": []}])
        for minute in range(cfg.HISTORY_RUN_LIMIT):
            with history.run_ctx(self.conn, timestamp=now + timedelta(minutes=minute)) as run_id:
                history.write_items(self.conn, run_id, [self._row()])
        history.tidy_up(self.conn)
        yesterday = (now - timedelta(days=1)).strftime("%Y-%m-%d")
        self.assertEqual(1, self.conn.execute(
            "SELECT COUNT(*) FROM items WHERE tag = ?", (yesterday,)).fetchone()[0])
        self.assertEqual(1, self.conn.execute(
            "SELECT COUNT(DISTINCT run_id) FROM orderbook WHERE tag = ?", (yesterday,)).fetchone()[0])
        self.assertEqual(cfg.HISTORY_RUN_LIMIT + 1,
                         self.conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0])

    def test_verlauf_liest_details_und_tageswerte(self):
        with history.run_ctx(self.conn) as run_id:
            history.write_items(self.conn, run_id, [self._row()])
        entries = history.trend_rows(self.conn, "oak")
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["quelle"], "detail")
        self.assertAlmostEqual(entries[0]["gold_h"], 1000)

    def test_verlauf_traegt_alle_spalten_der_detailzeile(self):
        """Schnitt, Mengen an den Bestpreisen, Skill, Rang und Warnungen standen in der
        Datenbank, aber nicht im Verlauf - die einzige Stelle, die sie liest."""
        with history.run_ctx(self.conn) as run_id:
            history.write_items(self.conn, run_id, [self._row(warnungen="Spread", rang=3)])
        entry = history.trend_rows(self.conn, "oak")[0]
        for column in ("skill", "bid", "ask", "avg", "bid_vol", "ask_vol", "npc_preis",
                       "kosten_h", "gold_h", "gold_h_real", "verkaufsweg", "rang", "warnungen"):
            self.assertIn(column, entry)
        self.assertEqual((entry["skill"], entry["avg"], entry["bid_vol"], entry["ask_vol"]),
                         ("Woodcutting", 78, 6178, 5000))
        self.assertEqual((entry["rang"], entry["warnungen"], entry["verkaufsweg"]),
                         (3, "Spread", "Spieler"))

    def test_verlauf_hat_fuer_tageswerte_dieselben_schluessel(self):
        """Verdichtet bleiben nur Gebot, Angebot, NPC-Preis, Kosten und Gold/h - der Rest
        steht leer da, nicht als fehlender Schluessel."""
        old = datetime.now() - timedelta(days=cfg.HISTORY_DETAIL_DAYS + 5)
        with history.run_ctx(self.conn, timestamp=old) as run_id:
            history.write_items(self.conn, run_id, [self._row()])
        history.tidy_up(self.conn)
        with history.run_ctx(self.conn) as run_id:
            history.write_items(self.conn, run_id, [self._row()])
        entries = history.trend_rows(self.conn, "oak")
        self.assertEqual([e["quelle"] for e in entries], ["detail", "tag"])
        self.assertEqual(set(entries[0]), set(entries[1]))
        self.assertAlmostEqual(entries[1]["gold_h"], 1000)
        self.assertIsNone(entries[1]["avg"])
        self.assertIsNone(entries[1]["warnungen"])

    def test_alte_datenbank_bekommt_die_neuen_spalten(self):
        """Eine Historie von vor Trank und Standard: `CREATE TABLE IF NOT EXISTS` legt
        die Spalten nicht an, und jeder INSERT schlug fehl - still, weil die
        Historie Beiwerk ist. Alte Zeilen bleiben leer, neue tragen die Werte."""
        path = os.path.join(tempfile.mkdtemp(), "alt.sqlite")
        old_schema = history.SCHEMA.replace(
            ",\n    trank_h     REAL,\n    gold_h_standard REAL,\n    lager_h     REAL,"
            "\n    werkzeug_h  REAL", "")
        old_schema = old_schema.replace(
            "    trank_h   REAL,\n    gold_h_standard REAL,\n    lager_h   REAL,\n"
            "    werkzeug_h REAL,\n", "")
        old_schema = old_schema.replace(",\n    uebersicht    TEXT", "")
        for added in ("trank_h", "lager_h", "werkzeug_h"):
            self.assertNotIn(added, old_schema)
        import sqlite3
        raw = sqlite3.connect(path)
        raw.executescript(old_schema)
        raw.close()
        conn = history.open_db(path)
        try:
            self.assertIn("uebersicht", {z[1] for z in conn.execute("PRAGMA table_info(runs)")})
            for table in ("items", "daily"):
                columns = {z[1] for z in conn.execute(f"PRAGMA table_info({table})")}
                self.assertLessEqual({"trank_h", "gold_h_standard", "lager_h", "werkzeug_h"},
                                     columns, table)
            with history.run_ctx(conn) as run_id:
                history.write_items(conn, run_id, [self._row(trank_h=11053, gold_h_standard=93227)])
            stored = conn.execute("SELECT trank_h, gold_h_standard FROM items").fetchone()
            self.assertEqual(tuple(stored), (11053, 93227))
        finally:
            conn.close()

    def test_tageswerte_behalten_trank_und_standard(self):
        old = datetime.now() - timedelta(days=cfg.HISTORY_DETAIL_DAYS + 5)
        with history.run_ctx(self.conn, timestamp=old) as run_id:
            history.write_items(self.conn, run_id, [self._row(trank_h=100, gold_h_standard=400)])
        history.tidy_up(self.conn)
        day = history.trend_rows(self.conn, "oak")[0]
        self.assertEqual((day["quelle"], day["trank_h"], day["gold_h_standard"]), ("tag", 100, 400))

    def test_verlauf_zeigt_die_selbst_farmbaren_je_lauf(self):
        """Juengster Lauf zuerst, je Lauf nach Rang; eine Kette mit Zukauf faellt
        heraus, und der Platz zaehlt unter den selbst farmbaren."""
        earlier = datetime.now() - timedelta(hours=3)
        with history.run_ctx(self.conn, timestamp=earlier) as run_id:
            history.write_items(self.conn, run_id, [self._row("oak", rang=1, gold_h_real=200)])
        with history.run_ctx(self.conn) as run_id:
            history.write_items(self.conn, run_id, [
                self._row("otherworldly_bar", rang=1, warnungen=f"Absatz knapp, {history.PURCHASE_WARNING}"),
                self._row("anglerfish", rang=2),
                self._row("oak", rang=3),
                self._row("pine", rang=4),
                self._row("ungemessen", rang=None)])
        rows = history.summary_rows(self.conn, runs=5, top=2)
        self.assertEqual([(z["item"], z["place"]) for z in rows],
                         [("anglerfish", 1), ("oak", 2), ("oak", 1)])
        self.assertEqual(rows[2]["gear"], 200)
        self.assertEqual(len(history.summary_rows(self.conn, runs=1, top=10)), 3)

    def test_verlauf_kappt_bei_limit_zeilen(self):
        for _ in range(4):
            with history.run_ctx(self.conn) as run_id:
                history.write_items(self.conn, run_id, [self._row()])
        self.assertEqual(len(history.trend_rows(self.conn, "oak")), 4)
        self.assertEqual(len(history.trend_rows(self.conn, "oak", limit=2)), 2)

    def test_alte_laeufe_in_derselben_minute_behalten_getrennte_ids(self):
        for second in (10, 45):
            with history.run_ctx(self.conn, datetime(2026, 12, 1, 9, 30, second)) as run_id:
                history.write_items(self.conn, run_id, [self._row()])
        first, second = history.summary_rows(self.conn, 2, 1)
        self.assertEqual(first["date"], second["date"])
        self.assertNotEqual(first["run_id"], second["run_id"])
        self.assertEqual(first["bid"], 76)

    def test_alter_lauf_behaelt_standard_und_trank_nach_einer_configaenderung(self):
        """Ein Lauf ohne gespeicherte Übersicht zeigt seine Zahlen auch dann, wenn
        sich danach eine Annahme in CONFIG_HASH_KEYS geändert hat.

        Der Verlauf schloss aus dem Fingerabdruck auf den Trankschalter und liess
        Standard und Trank leer, sobald der Abdruck keinem der beiden Werte von
        heute glich — an der echten Historie traf das 35 von 45 Läufen. Der
        Schalter stand in keinem Lauf ohne Übersicht auf an; Gold/h enthält
        dort also nie einen Trank.
        """
        with patch.object(cfg, "FARMING_TRICKERY_SAVE", cfg.FARMING_TRICKERY_SAVE + 0.1):
            with history.run_ctx(self.conn) as run_id:
                history.write_items(self.conn, run_id, [self._row(gold_h_real=120, trank_h=20,
                                                                   gold_h_standard=70)])
        saved = history.summary_rows(self.conn, 1, 1)[0]
        self.assertEqual((saved["rank_gold"], saved["gear"], saved["potion"], saved["with_potion"],
                          saved["standard"]), (120, 120, 20, 140, 70))

    def test_leere_werte_bleiben_leer(self):
        """Ein fehlendes Gold/h ist nicht 0 – auch nicht in der Datenbank."""
        with history.run_ctx(self.conn) as run_id:
            history.write_items(self.conn, run_id,
                                   [self._row(gold_h=None, gold_h_real=float("nan"))])
        line = self.conn.execute("SELECT gold_h, gold_h_real FROM items").fetchone()
        self.assertIsNone(line["gold_h"])
        self.assertIsNone(line["gold_h_real"])

    def test_fehlendes_gebot_oder_angebot_ist_kein_preis_von_null(self):
        """Die Analyse rechnet ohne Gebot mit 0. In der Historie zoege die 0 den
        Tageswert herunter und stuende im Vergleich als Preissturz da; ein
        Ertrag von 0 ist dagegen gemessen und bleibt."""
        old = datetime.now() - timedelta(days=cfg.HISTORY_DETAIL_DAYS + 5)
        for hour, bid, ask in ((8, 0.0, 90), (12, 80, 0)):
            with history.run_ctx(self.conn, old.replace(hour=hour)) as run_id:
                history.write_items(self.conn, run_id, [self._row(bid=bid, ask=ask, lager_h=0.0)])
        rows = self.conn.execute("SELECT bid, ask, lager_h FROM items ORDER BY run_id")
        self.assertEqual([tuple(r) for r in rows], [(None, 90, 0), (80, None, 0)])
        history.tidy_up(self.conn)
        day = history.trend_rows(self.conn, "oak")[0]
        self.assertEqual((day["quelle"], day["bid"], day["ask"]), ("tag", 80, 90))


def _ritual_item(item_id, name, base, modifier=1.0, **flags):
    return {"ItemId": item_id, "Name": name, "BaseValue": base,
            "InvocationData": {"CanBeSacrificed": flags.pop("sacrifice", True),
                               "SacrificialPowerModifier": modifier}, **flags}


# Die Kurve, wie die API sie am 09.12.2026 lieferte - float32, deshalb die krummen Enden.
RITUAL_GAME = {
    "SharedSettings": {"Settings": {"RitualPowerCurveSettings": {
        "RitualPowerMaxMultiplier": 2.5, "RitualPowerMinMultiplier": 0.30000001192092896,
        "RitualPowerRefBaseValue": 1000.0, "RitualPowerRefMultiplier": 1.0,
        "RitualPowerExponentK": 0.36800000071525574, "GlobalRitualPowerMultiplier": 0.75}}},
    "Items": {"Items": [
        _ritual_item(1, "enchanted_robe", 95),
        _ritual_item(2, "silver_symbol", 200, modifier=30.0, CanNotBeSoldToGameShop=True),
        _ritual_item(3, "pet", 200_000, CanNotBeTraded=True),
        _ritual_item(4, "unopferbar", 95, sacrifice=False),
        {"ItemId": 5, "Name": "alte_fassung", "BaseValue": 95}]},
    "Tasks": {"Invocation": [{"Items": [
        {"Name": "gross", "InvocationData": {"SacrificialData": {"RequiredPower": 40_000}}},
        {"Name": "klein", "InvocationData": {"SacrificialData": {"RequiredPower": 1_390}}},
        {"Name": "ohne", "InvocationData": {"SacrificialData": {"RequiredPower": 0}}},
        {"Name": "leer", "InvocationData": None}]}]},
}


def _ritual_book(asks, average=100, traded=10_000, bid=90):
    return {"lowestSellPricesWithVolume": [{"key": p, "value": n} for p, n in asks],
            "highestBuyPricesWithVolume": [{"key": bid, "value": 500}],
            COMPREHENSIVE_AVG_FIELDS["Avg1D"]: average,
            cfg.COMPREHENSIVE_VOLUME_FIELD: traded}


class RitualPowerTest(unittest.TestCase):
    """RP pro Gold: die Kurve des Spiels, und Preise, zu denen es die Menge gibt."""

    def _evaluate(self, *books, rituals=(("klein", 1_390),), min_day=100_000):
        items = ritual.sacrificial_items(RITUAL_GAME)
        return ritual.evaluate(items, dict(zip((1, 2), books)), list(rituals), min_day)

    def test_kurve_trifft_die_patchnotes_und_das_spiel(self):
        """Drei Beispiele aus den Patchnotes vom 24.03.2026 (damals ohne den Faktor
        0,75) und der Tooltip der Enchanted Robe am 09.12.2026: 139 RP."""
        live = ritual.PowerCurve.from_game(RITUAL_GAME)
        launch = ritual.PowerCurve(**{**vars(live), "overall": 1.0})
        self.assertEqual([ritual.ritual_power(base, 1, launch) for base in (6, 105, 15_600)],
                         [15, 199, 8_653])
        self.assertEqual(ritual.ritual_power(95, 1, live), 139)
        # Glatte Ergebnisse bleiben glatt, trotz float32.
        self.assertEqual(ritual.ritual_power(1000, 25, live), 18_750)

    def test_nur_was_sich_opfern_und_kaufen_laesst(self):
        self.assertEqual([item.name for item in ritual.sacrificial_items(RITUAL_GAME).values()],
                         ["enchanted_robe", "silver_symbol"])
        self.assertEqual(ritual.sacrificial_items({**RITUAL_GAME, "SharedSettings": {}}), {})

    def test_rituale_vom_kleinsten_zum_groessten(self):
        self.assertEqual(ritual.required_powers(RITUAL_GAME), [("klein", 1_390), ("gross", 40_000)])

    def test_sofortpreis_geht_durchs_buch(self):
        """Ein einzelnes billiges Angebot ist kein Preis: zehn Roben kosten hier
        nicht 10 x 50 g, sondern 1 x 50 und 9 x 139."""
        row = self._evaluate(_ritual_book([(50, 1), (139, 100), (200, 100)]))["items"][0]
        self.assertAlmostEqual(row["now_rp_per_gold"], 1_390 / (50 + 9 * 139))
        self.assertAlmostEqual(row["now_price"], (50 + 9 * 139) / 10)
        self.assertEqual(row["power_now"], 101 * 139)

    def test_zu_wenig_angebote_sind_kein_sofortpreis(self):
        out = self._evaluate(_ritual_book([(50, 3)]))
        self.assertIsNone(out["items"][0]["now_rp_per_gold"])
        self.assertIsNone(out["rituals"][0]["gold"])

    def test_kaufgebot_braucht_handel_am_tag(self):
        """bronze_platebody stand bei 5,6 RP je Gold, getragen von 66 Stueck am Tag."""
        busy = self._evaluate(_ritual_book([(139, 100)], traded=1_000))["items"][0]
        self.assertAlmostEqual(busy["order_rp_per_gold"], 139 / 100)
        quiet = self._evaluate(_ritual_book([(139, 100)], traded=66))["items"][0]
        self.assertIsNone(quiet["order_rp_per_gold"])
        self.assertEqual(quiet["traded_day"], 66)

    def test_einkauf_beruecksichtigt_ganze_stuecke_und_vorrat(self):
        a = ritual.SacrificeItem(1, "A", 1, 1, 60)
        b = ritual.SacrificeItem(2, "B", 1, 1, 100)
        offers = [(12, 5, 2, a), (100 / 9, 9, 1, b)]
        # Zwei A liefern mehr RP pro Gold, aber ein einziges B reicht.
        self.assertEqual(ritual.cheapest_purchase(offers, 100)["gold"], 9)
        self.assertEqual(ritual.cheapest_purchase(offers, 160)["gold"], 14)
        self.assertEqual(ritual.cheapest_purchase(offers, 200)["gold"], 19)
        self.assertIsNone(ritual.cheapest_purchase(offers, 221))

    def test_einkauf_nimmt_ueber_alle_items_das_billigste(self):
        """7.045 RP je Symbol: zu 7.045 g genau 1 RP je Gold - teurer als die
        Robe zu 100 g, billiger als die zu 200 g."""
        robe, symbol = _ritual_book([(100, 100), (200, 1_000)]), _ritual_book([(7_045, 2)], 7_000)
        purchase = self._evaluate(robe, symbol, rituals=[("gross", 30_000)])["rituals"][0]
        bought = {line["item"]: (line["pieces"], line["up_to"], line["gold"]) for line in purchase["buy"]}
        # 100 x 139 + 2 x 7.045 = 27.990; die fehlenden 2.010 RP sind 15 Roben zu 200 g.
        self.assertEqual(bought, {"enchanted_robe": (115, 200, 13_000), "silver_symbol": (2, 7_045, 14_090)})
        self.assertEqual(purchase["gold"], 27_090)
        self.assertGreaterEqual(purchase["power"], 30_000)

    def test_mehr_rp_pro_gold_steht_oben(self):
        """Robe 139 RP zu 100 g, Symbol 7.045 RP zu 4.000 g: das teurere Item gibt mehr
        fuers Gold. Massstab ist der Sofortkauf - was gerade niemand anbietet, steht
        hinten, auch wenn es per Kaufgebot das Beste waere."""
        robe = _ritual_book([(100, 1_000)], 100)
        order = [row["item"] for row in self._evaluate(robe, _ritual_book([(4_000, 9)], 4_000))["items"]]
        self.assertEqual(order, ["silver_symbol", "enchanted_robe"])
        sold_out = self._evaluate(robe, _ritual_book([], 4_000))["items"]
        self.assertEqual([row["item"] for row in sold_out], ["enchanted_robe", "silver_symbol"])
        self.assertGreater(sold_out[1]["order_rp_per_gold"], sold_out[0]["order_rp_per_gold"])

    def test_kaufgebot_stellt_sich_vorne_an(self):
        """green_leather_trousers, 09.12.2026: Schnitt 111 g, aber vor einem Gebot zu
        111 g standen 32.000 Stueck bei 1.000 am Tag. Erst 1 g ueber dem besten zaehlt."""
        outbid = self._evaluate(_ritual_book([(289, 8)], 111, bid=112))["items"][0]
        self.assertEqual(outbid["order_price"], 113)
        self.assertAlmostEqual(outbid["order_rp_per_gold"], 139 / 113)
        # Liegt das beste Gebot unter dem Schnitt, zaehlt der: dort wird verkauft.
        low = self._evaluate(_ritual_book([(289, 8)], 111, bid=50))["items"][0]
        self.assertEqual(low["order_price"], 111)

    def test_npc_preis_nur_wenn_der_npc_kauft(self):
        rows = self._evaluate(_ritual_book([(100, 100)]), _ritual_book([(7_045, 2)], 7_000))["items"]
        self.assertEqual({row["item"]: row["npc_price"] for row in rows},
                         {"enchanted_robe": 95, "silver_symbol": None})

    def test_fehlendes_buch_heisst_unbekannt(self):
        out = self._evaluate(None, _ritual_book([(7_045, 2)], 7_000))
        self.assertEqual([row["item"] for row in out["items"]], ["silver_symbol"])

    def test_kandidaten_sind_die_billigsten_je_weg(self):
        items = ritual.sacrificial_items(RITUAL_GAME)
        market = {1: {"avg": 139, "sell": 278}, 2: {"avg": 14_090, "sell": 7_045}}
        self.assertEqual(ritual.candidates(items, market, 1), [1, 2])
        self.assertEqual(ritual.candidates(items, {1: {"avg": 0, "sell": 0}}, 5), [])


class ExtendedJsonTest(unittest.TestCase):
    """Die Spiel-API schreibt Mongo-Shell-JSON, und ein Update darf den Lauf
    nicht beenden.

    Hier stand eine Regex, die genau `ObjectId` kannte — als die Achievements
    `NumberLong(0)` mitbrachten, brach die Analyse ab, obwohl sie diese Felder
    nie liest. Dieselben Faelle stehen in `tests/contract/catalog.py` fuer den
    Zwilling in `tools/catalog.py`; die beiden Kopien duerfen nicht
    auseinanderlaufen.
    """

    RAW = ('{"_id": ObjectId("61e2b1b0"), "n": NumberLong(0), "m": NumberLong("42"),'
           ' "d": NumberDecimal("1.5"), "t": "nutze ObjectId(\\"x\\") hier",'
           ' "u": NumberFoo(3), "w": Timestamp(1, 2), "leer": ISODate()}')

    def test_bekannte_huellen_werden_uebersetzt(self):
        data, hints = extended_json.load(self.RAW)
        self.assertEqual(data["_id"], "61e2b1b0")
        self.assertEqual(data["n"], 0)
        self.assertEqual(data["m"], 42)        # mit Anfuehrungszeichen: trotzdem Zahl
        self.assertEqual(data["d"], 1.5)
        self.assertIsNone(data["leer"])

    def test_konstrukt_im_string_bleibt_text(self):
        data, _ = extended_json.load(self.RAW)
        self.assertEqual(data["t"], 'nutze ObjectId("x") hier')

    def test_unbekanntes_ueberlebt_und_wird_gemeldet(self):
        data, hints = extended_json.load(self.RAW)
        self.assertEqual(data["u"], 3)                    # ein Skalar bleibt der Skalar
        self.assertEqual(data["w"], "Timestamp(1, 2)")    # mehrere Argumente: als Text
        self.assertEqual(len(hints), 2)
        self.assertIn("NumberFoo", hints[0])
        self.assertIn("Timestamp", hints[1])

    def test_bekanntes_erzeugt_keinen_hinweis(self):
        _, hints = extended_json.load('{"a": ObjectId("ab"), "b": NumberLong(7)}')
        self.assertEqual(hints, [])

    def test_der_echte_achievement_block(self):
        """Wortlaut der Zeile, an der der Lauf am 12.09.2026 abbrach."""
        raw = ('{"Achievements": [{"Name": "achievement_tutorial_completed", '
               '"CriteriaThreshold" : NumberLong(0), "CriteriaTaskIds" : [], '
               '"CriteriaValue" : NumberLong(100)}]}')
        data, hints = extended_json.load(raw)
        self.assertEqual(data["Achievements"][0]["CriteriaValue"], 100)
        self.assertEqual(hints, [])

    def test_unparsbares_wirft_weiterhin(self):
        """Uebersetzt wird, was uebersetzbar ist — kaputtes JSON bleibt ein Fehler."""
        with self.assertRaises(json.JSONDecodeError):
            extended_json.load('{"a": NumberLong(1), "b": }')


try:                                    # Die schlanken Umgebungen laufen ohne Analysepakete.
    from market_analysis import analysis as _analysis
    import pandas as _pd
except ImportError:                     # pragma: no cover - wird gesagt, nicht verschwiegen
    _analysis = _pd = None


@unittest.skipUnless(_analysis, "pandas/requests/openpyxl fehlen - Messungs-Rangfolge uebersprungen")
class MeasurementRankingTest(unittest.TestCase):
    """Jede Messung kommt ins Blatt, und die Rangfolge haelt ihr Versprechen.

    Gemeldet als „nur zehn Items haben Gold/h, der Rest ist leer": gemessen wurden
    30, die Begruendung auf zehn gekuerzt, und die Empfehlung zog ihre Zahl aus der
    gekuerzten Liste. Dazu wendete der gemessene Rang die Abwertung aus
    `SKILL_RELIABILITY` nie an - bei zehn Zeilen unsichtbar, ueber den ganzen
    Bestand ein Papaya-Feld auf Platz 1.
    """

    def setUp(self):
        # **Eine Abkuendigung von pandas ist hier ein Fehler.** `sort_by_measurement`
        # sortierte die Begruendung mit `inplace=True`, und pandas 3.1 meldete das bei
        # jedem Lauf - eine Warnung im Lauf liest niemand, bis die naechste Fassung
        # das Schluesselwort entfernt und die Analyse mitten im Lauf abbricht.
        guard = warnings.catch_warnings()
        guard.__enter__()
        self.addCleanup(guard.__exit__, None, None, None)
        warnings.filterwarnings("error", message="The inplace keyword")

    @staticmethod
    def _chain_frame(columns):
        """Ketten-Frame fuer `build_reason_df`. `_side_items` fehlt dort nie (die
        Kette baut die Spalte immer); wo ein Test keinen Nebenertrag braucht, ist
        sie leer."""
        df = _pd.DataFrame(columns)
        if "_side_items" not in df.columns:
            df["_side_items"] = [()] * len(df)
        return df

    @staticmethod
    def _recommendation(lines):
        columns = ["Rang", "Item", "Skills", "Gold/h", "Verkauf an", "NPC-Preis",
                   "Stück/h", "Erlös pro Stück", "Spieler-Gebot (brutto)",
                   "Verlässlichkeit", "Warnung"]
        df = _pd.DataFrame([dict(zip(columns, z)) for z in lines])
        df["Gold/h gewichtet"] = df["Gold/h"] * df["Verlässlichkeit"]
        return df

    @staticmethod
    def _wood_game():
        log = {"Name": "oak", "BaseTime": 6000, "ItemReward": 100, "ItemAmount": 1,
               "TaskId": 1, "LevelRequirement": 1, "Costs": []}
        plank = dict(log, Name="oak_plank", ItemReward=201, TaskId=2,
                     Costs=[{"Item": 100, "Amount": 1}])
        return {"Items": {"Items": [{"ItemId": 100, "Name": "oak_log", "BaseValue": 20},
                                    {"ItemId": 201, "Name": "oak_plank", "BaseValue": 55}]},
                "Tasks": {"Woodcutting": [{"Items": [log]}],
                          "Carpentry": [{"CustomId": "planks", "Items": [plank]}]}}

    def test_einzelpruefung_zeigt_den_gemessenen_erlös_mit_werkzeugdrops(self):
        from market_analysis import verify
        from contextlib import redirect_stdout
        from io import StringIO
        from sys import argv

        market = {i: MARKET[i].copy() for i in (100, 201)}
        game = self._wood_game()
        book = {"highestBuyPricesWithVolume": [{"key": 150, "value": 1_000_000}]}
        with (patch.object(_analysis, "load_market_map", return_value=market),
              patch.object(_analysis, "load_game_data", return_value=game),
              patch.object(_analysis, "fetch_orderbook_depth", return_value=book),
              patch.object(cfg, "SHOW_REASON_ANALYSIS", True),
              patch.object(verify.sys, "argv", [argv[0], "oak"]), redirect_stdout(StringIO()) as out):
            self.assertEqual(verify.main(), 0)
        recipe = normalize_recipe("Woodcutting", game["Tasks"]["Woodcutting"][0]["Items"][0])
        actions = 3_600_000 / recipe["base_time_ms"]
        units = actions * (recipe["item_amount"] + cfg.GUARDIAN_MALLET_PLANK_CHANCE)
        expected = units * 150 * (1 - cfg.PLAYER_MARKET_TAX)
        self.assertIn(f"Gold/h aktuell    {expected:,.0f}", out.getvalue())

    def test_studio_abbruch_unterbricht_quotenpause_vor_weiterem_abruf(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / "cancel"
            marker.touch()
            with patch.dict(os.environ, STUDIO_MARKET_CANCEL=str(marker)), patch.object(
                    _analysis.requests, "get") as request:
                with self.assertRaises(_analysis.MarketCancelled):
                    _analysis._market_sleep(20)
                with self.assertRaises(_analysis.MarketCancelled):
                    _analysis.fetch_orderbook_depth(-999)
                request.assert_not_called()

    def test_fehlgeschlagener_abruf_und_fehlgeschlagener_studioexport_liefern_fehlerstatus(self):
        from contextlib import redirect_stdout
        from io import StringIO

        with (tempfile.TemporaryDirectory() as folder, redirect_stdout(StringIO()),
              patch.object(_analysis, "OUTPUT_DIR", folder),
              patch.object(_analysis, "load_last_run_stats", return_value=None),
              patch.object(_analysis, "load_market_map", side_effect=RuntimeError("offline"))):
            self.assertNotEqual(_analysis.main(), 0)
        with (tempfile.TemporaryDirectory() as folder, redirect_stdout(StringIO()),
              patch.object(_analysis, "OUTPUT_DIR", folder),
              patch.object(_analysis, "EXPORT_PATH", os.path.join(folder, "test.xlsx")),
              patch.object(_analysis, "MARKET_VALUE_PATH", os.path.join(folder, "markt.json")),
              patch.object(_analysis, "load_last_run_stats", return_value=None),
              patch.object(_analysis, "save_run_stats") as save_stats,
              patch.object(_analysis, "load_market_map", return_value=MARKET.copy()),
              patch.object(_analysis, "load_game_data", return_value=self._wood_game()),
              patch.object(_analysis, "load_usual_prices", return_value={}),
              patch.object(_analysis, "fetch_orderbook_depth", return_value=OAK_BOOK),
              patch.object(_analysis, "SHOW_PRICE_SENSITIVITY_CHART", False),
              patch.object(_analysis, "HISTORY_ENABLED", True),
              patch.object(_analysis, "build_history_df", side_effect=lambda current, **kw: current),
              patch.object(_analysis, "write_history") as save_history,
              patch.object(_analysis, "export_summary_json", side_effect=PermissionError("gesperrt"))):
            self.assertNotEqual(_analysis.main(), 0)
            self.assertTrue(os.path.isfile(_analysis.EXPORT_PATH))
            # Eine gesperrte Studio-Datei kostet nur diese Datei: der Lauf ist
            # durchgerechnet, und Historie, Laufkennzahlen und die Marktwerte des
            # Item-Scans haben mit ihr nichts zu tun. Vorher brach `main()` hier ab.
            save_history.assert_called_once()
            save_stats.assert_called_once()
            self.assertTrue(os.path.isfile(_analysis.MARKET_VALUE_PATH))

    def test_excel_abbruch_erhaelt_alte_datei_und_originalfehler(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "test.xlsx"
            _pd.DataFrame({"alt": [42]}).to_excel(path)
            before = path.read_bytes()
            with patch.object(_analysis, "_write_overview", side_effect=OSError("Platte voll")):
                with self.assertRaisesRegex(OSError, "Platte voll"):
                    _analysis.export_excel(_pd.DataFrame(), _pd.DataFrame(), path)
            self.assertEqual(path.read_bytes(), before)
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_gleichnamige_produkte_bleiben_bis_zur_historie_getrennt(self):
        recipes = {i: _recipe("Erz", "Mining", i, 6000) for i in (100, 200)}
        chain = _analysis.build_chain_df(recipes, MARKET, INFO, {})
        rec = _analysis.build_recommendation_df(chain)
        def book(i):
            return {"highestBuyPricesWithVolume": [{"key": i, "value": 100000}]}
        with patch.object(_analysis, "fetch_orderbook_depth", side_effect=book):
            reason, books = _analysis.build_reason_df(rec, chain)
        rec, reason = _analysis.sort_by_measurement(rec, reason)
        self.assertEqual(list(rec["ItemID"]), [200, 100])
        self.assertEqual([z["item_id"] for z in books], [200, 100])
        self.assertEqual(list(rec["Erlös pro Stück"]), [198, 99])
        summary = _analysis.build_summary_df(rec, df_reason=reason, products=_analysis.product_names(chain, INFO))
        hour, day = _analysis.build_excel_rankings(summary, chain, rec, reason)
        self.assertEqual(list(hour["Produkt"]), ["tuna", "yew_log"])
        self.assertEqual(list(day["ItemID"]), [200, 100])
        self.assertEqual([z["item_id"] for z in _analysis._summary_records(summary)], [200, 100])
        rows = _analysis.history_rows(chain, reason, rec)
        self.assertEqual({z["item_id"]: z["rang"] for z in rows}, {100: 2, 200: 1})

    def test_geduld_misst_auch_verlust_und_fehlendes_gebot(self):
        recipe = _recipe("Probe", "Mining", 800, 36000)
        recipe.update(base_time_ms=36000, item_amount=1, costs=[{"Item": GOLD_ITEM_ID, "Amount": 10}])
        for bid in (0, 5):
            market = {800: dict(buy=bid, buyVol=500, sell=21, sellVol=250, avg=15)}
            with (patch.object(_analysis, "RANKING_BASIS", "patience"),
                  patch.object(_analysis, "fetch_orderbook_depth",
                               return_value=_ritual_book([(21, 250)], average=15, bid=bid))):
                chain = _analysis.build_chain_df({800: recipe}, market, {}, {})
                rec = _analysis.build_recommendation_df(chain)
                self.assertLess(rec.iloc[0]["Gold/h"], 0)
                reason, _ = _analysis.build_reason_df(rec, chain)
                self.assertEqual(reason.iloc[0]["Gold/h mit Geduld"], 980)

    def test_ohne_preisverlauf_laeuft_die_analyse_weiter(self):
        with (patch.object(_analysis, "_pace_request"), patch.object(_analysis, "_get_json") as request,
              patch("sys.stdout", new_callable=io.StringIO) as out):
            request.side_effect = RuntimeError("HTTP 500")
            self.assertEqual(_analysis.load_usual_prices(), {})
            request.side_effect = None
            request.return_value.json.side_effect = ValueError("HTML")
            self.assertEqual(_analysis.load_usual_prices(), {})
            request.return_value.json.side_effect = None
            request.return_value.json.return_value = {"1": [{"neuesFeld": 5}]}
            self.assertEqual(_analysis.load_usual_prices(), {})
        self.assertEqual(out.getvalue().count("⚠ Preisverlauf"), 3)

    def test_marktantwort_prueft_zeilen_und_meldet_schemafehler(self):
        with patch.object(_analysis, "_get_json") as request:
            decode = request.return_value.json
            decode.return_value = [None, {}, {"itemId": 1, "highestBuyPrice": None},
                                   {"itemId": 2, "lowestSellPrice": 25},
                                   *[{"itemId": i, "highestBuyPrice": v}
                                     for i, v in enumerate([-1, "x", float("nan"), float("inf")], 10)]]
            data = _analysis.load_market_map()
            self.assertEqual(set(data), {1, 2})
            self.assertEqual(_analysis.effective_sell_price(1, data, {}).price, 0)
            self.assertEqual(data[2]["sell"], 25)
            decode.return_value = [{"itemId": 1, "neuesFeld": 5}]
            with self.assertRaises(RuntimeError):
                _analysis.load_market_map()
            decode.side_effect = ValueError("HTML")
            with self.assertRaisesRegex(RuntimeError, "JSON"):
                _analysis.load_market_map()

    def test_defektes_orderbuch_bleibt_unbekannt_und_wird_erneut_abgerufen(self):
        with (patch.object(_analysis, "_orderbook_cache", {}),
              patch.object(_analysis, "_pace_request"),
              patch.object(_analysis.requests, "get") as get):
            get.return_value.status_code = 200
            good = _ritual_book([(5, 2)])
            invalid = [
                {"highestBuyPricesWithVolume": [{"key": "x", "value": 2}]},
                dict(good, **{cfg.COMPREHENSIVE_VOLUME_FIELD: -1}), dict(good, itemId=99),
                {}, {"error": "Noch nicht verfügbar"}, {"itemId": 17}]
            get.return_value.json.side_effect = [*invalid, good]
            for _ in invalid:
                self.assertIsNone(_analysis.fetch_orderbook_depth(17))
            self.assertEqual(_analysis.fetch_orderbook_depth(17), good)

    def test_zutat_ohne_metadaten_verwendet_das_marktangebot(self):
        """Die beiden API-Antworten können unterschiedliche Item-Bestände haben."""
        recipe = _recipe("Probe", "Crafting", 201, 36000, costs=[{"Item": 300, "Amount": 1}])
        market = {300: {"sell": 5, "sellVol": 32}}
        with (patch.object(_analysis, "_orderbook_cache", {}),
              patch.object(_analysis, "fetch_orderbook_depth") as fetch):
            _analysis.preload_ingredient_books([recipe], market, {})
            fetch.assert_called_once_with(300)
            fetch.reset_mock()
            _analysis.preload_ingredient_books([recipe], market, {300: {"can_trade": False}})
            fetch.assert_not_called()

    def test_zutat_mit_duennem_ersten_angebot_bleibt_kaufbar(self):
        """Drachenfruchtsamen am 25.12.2026: 32 Stück im billigsten Angebot, dahinter
        1.366 - die Zutat galt als nicht kaufbar, das Produkt fehlte im Farmplaner."""
        from contextlib import redirect_stdout
        from io import StringIO

        game = self._wood_game()
        game["Items"]["Items"].append({"ItemId": 300, "Name": "seed", "BaseValue": 1})
        game["Tasks"]["Carpentry"][0]["Items"][0]["Costs"].append({"Item": 300, "Amount": 1})
        market = MARKET.copy()
        market[300] = {"buy": 4, "sell": 5, "buyVol": 1000, "sellVol": 32, "avg": 5}
        seed = {"lowestSellPricesWithVolume": [{"key": 5, "value": 32}, {"key": 6, "value": 100_000}]}

        def fetch(item_id):
            _analysis._orderbook_cache[item_id] = seed if item_id == 300 else OAK_BOOK
            return _analysis._orderbook_cache[item_id]

        with (tempfile.TemporaryDirectory() as folder, redirect_stdout(StringIO()),
              patch.object(_analysis, "_orderbook_cache", {}),
              patch.object(_analysis, "OUTPUT_DIR", folder),
              patch.object(_analysis, "EXPORT_PATH", os.path.join(folder, "test.xlsx")),
              patch.object(_analysis, "MARKET_VALUE_PATH", os.path.join(folder, "markt.json")),
              patch.object(_analysis, "load_last_run_stats", return_value=None),
              patch.object(_analysis, "save_run_stats"),
              patch.object(_analysis, "load_market_map", return_value=market),
              patch.object(_analysis, "load_game_data", return_value=game) as game_request,
              patch.object(_analysis, "load_usual_prices", return_value={201: {"price": 40}}),
              patch.object(_analysis, "fetch_orderbook_depth", side_effect=fetch),
              patch.object(_analysis, "SHOW_PRICE_SENSITIVITY_CHART", False),
              patch.object(_analysis, "SHOW_RITUAL_POWER", False),
              patch.object(_analysis, "HISTORY_ENABLED", False),
              patch.object(_analysis, "export_summary_json") as export):
            self.assertEqual(_analysis.main(), 0)
            game_request.assert_called_once_with()
            catalog = json.loads((Path(folder) / "catalog.json").read_text(encoding="utf-8"))
            self.assertEqual(catalog["items"]["Oak Plank"], {"kategorie": "Plank", "wert": 55})
            self.assertIn("Seed", catalog["items"])
        plan = json.loads(json.dumps(export.call_args.kwargs["planner_data"]))
        rows = [r for r in planner.rank(plan)["rows"] if r["id"] == 201]
        self.assertTrue(rows, "Produkt fehlt im Farmplaner")
        self.assertEqual((plan["prices"]["201"]["usual"], plan["prices"]["300"]["usual"]), ({"price": 40}, None))
        seeds = next(z for z in rows[0]["buy"] if z[0] == "seed")
        self.assertGreater(seeds[1], 32)
        self.assertEqual(seeds[3], 6)

    def test_jeder_lauf_beginnt_ohne_alte_buecher(self):
        with (patch.object(_analysis, "_orderbook_cache", {17: {"alt": True}}),
              patch.object(_analysis, "load_last_run_stats", return_value=None),
              patch.object(_analysis, "OUTPUT_DIR", "."),
              patch.object(_analysis, "load_market_map", side_effect=RuntimeError("offline"))):
            self.assertEqual(_analysis.main(), 1)
            self.assertEqual(_analysis._orderbook_cache, {})

    def test_gueltiger_gemischter_einkauf_ohne_einzelrangliste_in_excel(self):
        from openpyxl import load_workbook
        items = {i: ritual.SacrificeItem(i, str(i), 1, 1, 60) for i in (1, 2)}
        books = {i: _ritual_book([(5, 1)], average=5, traded=0) for i in items}
        power = ritual.evaluate(items, books, [("Test", 100)], 100000)
        self.assertEqual(power["items"], [])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "kauf.xlsx"
            with _analysis._excel_writer(path) as writer:
                _pd.DataFrame().to_excel(writer)
                _analysis._write_ritual_sheets(writer, power)
            book = load_workbook(path)
            self.assertEqual(book["Ritual_Einkauf"]["C2"].value, 10)
            self.assertEqual(book["Ritual_Einkauf"].max_row, 3)
            book.close()

    def test_defekte_ritualparameter_beenden_nur_die_ritualrechnung(self):
        from copy import deepcopy
        for value in (0, -1, float("inf"), float("nan"), "falsch"):
            game = deepcopy(RITUAL_GAME)
            settings = game["SharedSettings"]["Settings"]["RitualPowerCurveSettings"]
            settings["RitualPowerRefBaseValue"] = value
            self.assertIsNone(ritual.PowerCurve.from_game(game))
            self.assertEqual(_analysis.build_ritual_power(game, {}), {})
        game = deepcopy(RITUAL_GAME)
        game["Items"]["Items"][0]["InvocationData"]["SacrificialPowerModifier"] = "kaputt"
        self.assertEqual(_analysis.build_ritual_power(game, {}), {})

    def test_kandidaten_sind_alle_mit_gold_und_der_deckel_gilt(self):
        df = self._recommendation([
            (1, "a", "Mining", 300, "NPC-Vendor", 3, 100, 3, None, 1.0, None),
            (2, "b", "Mining", 200, "NPC-Vendor", 2, 100, 2, None, 1.0, None),
            (3, "c", "Mining", 0, "NPC-Vendor", 0, 100, 0, None, 1.0, None),
            (4, "d", "Mining", -50, "NPC-Vendor", 0, 100, 0, None, 1.0, None),
        ])
        old = _analysis.REASON_CANDIDATES
        try:
            _analysis.REASON_CANDIDATES = 0
            self.assertEqual(list(_analysis.reason_candidates(df)["Item"]), ["a", "b"])
            _analysis.REASON_CANDIDATES = 1
            self.assertEqual(list(_analysis.reason_candidates(df)["Item"]), ["a"])
        finally:
            _analysis.REASON_CANDIDATES = old

    def test_jede_messung_kommt_in_die_empfehlung(self):
        """Zwoelf gemessen -> zwoelf Werte im Blatt, nicht die ersten zehn.

        Mehr als zehn, weil genau dort der alte `.head(REASON_TOP_N)` schnitt."""
        names = [f"item{i:02d}" for i in range(1, 13)]
        df_rec = self._recommendation([
            (i, name, "Mining", 200 - i, "NPC-Vendor", 2 - i / 100, 100, 2, None, 1.0, None)
            for i, name in enumerate(names, start=1)] + [
            (13, "nichts", "Mining", 0, "NPC-Vendor", 0, 100, 0, None, 1.0, None)])
        df_chain = self._chain_frame({"Item": names + ["nichts"], "ItemID": range(1, 14),
                                      "Stück/h": 100.0, "RawMaterialCost/h": 0.0,
                                      "Nebenertrag/h": 0.0})
        old = _analysis.fetch_orderbook_depth
        try:
            _analysis.fetch_orderbook_depth = lambda item_id: None   # kein Netz noetig
            df_reason, _ = _analysis.build_reason_df(df_rec, df_chain)
        finally:
            _analysis.fetch_orderbook_depth = old
        self.assertEqual(len(df_reason), 12)
        out, df_reason = _analysis.sort_by_measurement(df_rec, df_reason)
        source = dict(zip(out["Item"], out["Gold/h Quelle"]))
        self.assertEqual(sum(q == _analysis.SOURCE_ORDERBOOK for q in source.values()), 12)
        # Das Ungemessene steht trotzdem da - mit Papier-Wert und als solches markiert.
        self.assertEqual(int(out["Gold/h realistisch"].notna().sum()), 13)
        self.assertEqual(source["nichts"], _analysis.SOURCE_PAPER)
        self.assertEqual(list(out["Item"][:2]), ["item01", "item02"])
        self.assertEqual(list(out["Item"])[-1], "nichts")
        self.assertEqual(list(out["Rang"]), list(range(1, 14)))
        # Und die Begruendung traegt dieselben Nummern wie die Empfehlung.
        self.assertEqual(dict(zip(df_reason["Item"], df_reason["Rang"])),
                         {k: v for k, v in zip(out["Item"], out["Rang"]) if k != "nichts"})

    def test_sortiert_wird_ueber_die_angezeigte_zahl(self):
        """Ein gemessenes Item, das die Messung auf 50 drueckt, steht unter einem
        ungemessenen mit 200 auf dem Papier - nicht "Gemessene zuerst"."""
        df_rec = self._recommendation([
            (1, "gedrueckt", "Mining", 300, "Spieler", 0, 100, 3, 3, 1.0, None),
            (2, "papier", "Mining", 200, "Spieler", 0, 100, 2, 2, 1.0, None),
        ])
        df_reason = _pd.DataFrame({"Rang": [1], "Item": ["gedrueckt"], "Gold/h realistisch": [50]})
        out, df_reason = _analysis.sort_by_measurement(df_rec, df_reason)
        self.assertEqual(list(out["Item"]), ["papier", "gedrueckt"])
        self.assertEqual(list(out["Gold/h realistisch"]), [200, 50])
        self.assertEqual(list(out["Gold/h Quelle"]), [_analysis.SOURCE_PAPER, _analysis.SOURCE_ORDERBOOK])
        self.assertEqual(int(df_reason.loc[0, "Rang"]), 2)

    def test_ohne_messung_steht_der_papierwert_da(self):
        df_rec = self._recommendation([(1, "a", "Mining", 300, "Spieler", 0, 100, 3, 3, 1.0, None)])
        out, _ = _analysis.sort_by_measurement(df_rec, _pd.DataFrame())
        self.assertEqual(list(out["Gold/h realistisch"]), [300])
        self.assertEqual(list(out["Gold/h Quelle"]), [_analysis.SOURCE_PAPER])

    def test_gemessener_rang_wendet_die_verlaesslichkeit_an(self):
        """NPC-Verkauf, kein Netz: gemessen = NPC-Preis x Stueck/h. Farming (0,5)
        bringt gemessen mehr und steht trotzdem hinter dem planbaren Item."""
        df_rec = self._recommendation([
            (1, "papaya", "Farming", 200, "NPC-Vendor", 2, 100, 2, None, 0.5, None),
            (2, "oak", "Woodcutting", 150, "NPC-Vendor", 1.5, 100, 1.5, None, 1.0, None),
        ])
        df_chain = self._chain_frame({"Item": ["papaya", "oak"], "ItemID": [1, 2],
                                      "Stück/h": [100.0, 100.0],
                                      "RawMaterialCost/h": [0.0, 0.0], "Nebenertrag/h": [0.0, 0.0]})
        old = _analysis.fetch_orderbook_depth
        try:
            _analysis.fetch_orderbook_depth = lambda item_id: None
            df_reason, _ = _analysis.build_reason_df(df_rec, df_chain)
        finally:
            _analysis.fetch_orderbook_depth = old
        self.assertEqual(list(df_reason["Item"]), ["oak", "papaya"])
        self.assertEqual(list(df_reason["Rang"]), [1, 2])
        # Der WERT bleibt ungewichtet - abgewertet wird nur der Rang.
        self.assertEqual(int(df_reason.set_index("Item").loc["papaya", "Gold/h realistisch"]), 200)
        self.assertEqual(float(df_reason.set_index("Item").loc["papaya", "Verlässlichkeit"]), 0.5)

    def test_messung_rechnet_mit_ungerundeter_stueckzahl(self):
        """Die Empfehlung rundet Stück/h für die Anzeige - gemessen wurde mit
        genau dieser gerundeten Zahl, die Kosten aber kamen ungerundet aus der
        Kette.

        Gemeldet am 04.10.2026: astronomical_platebody (0,065 Stk/h) wurde mit
        0,1 durchs Buch verkauft und stand mit fast doppeltem Ertrag auf Platz 1;
        otherworldly_bar (0,034 Stk/h) wurde zu 0,0 - verkaufte nichts, zahlte
        aber die vollen Zutaten und stand bei -3,9 Mio. Gold/h."""
        df_rec = self._recommendation([
            (1, "langsam", "Smithing", 300_000, "Spieler", 0, 0.1,
             4_950_000, 5_000_000, 1.0, None),
            (2, "sehr_langsam", "Smithing", 1_000_000, "Spieler", 0, 0.0,
             148_500_000, 150_000_000, 1.0, None),
        ])
        df_chain = self._chain_frame({"Item": ["langsam", "sehr_langsam"], "ItemID": [1, 2],
                                      "Stück/h": [0.065, 0.034],
                                      "RawMaterialCost/h": [0.0, 4_000_000.0],
                                      "Nebenertrag/h": [0.0, 0.0]})
        # Je ein Gebot einen Gold darueber: beide Ketten brauchen mehr als eine
        # Stunde je Stueck, also zaehlt das beste Gebot nicht (bids_for_measurement).
        books = {1: {"highestBuyPricesWithVolume": [{"key": 5_000_001, "value": 10},
                                                    {"key": 5_000_000, "value": 10}]},
                 2: {"highestBuyPricesWithVolume": [{"key": 150_000_001, "value": 2},
                                                    {"key": 150_000_000, "value": 2}]}}
        old = _analysis.fetch_orderbook_depth
        try:
            _analysis.fetch_orderbook_depth = books.get
            df_reason, _ = _analysis.build_reason_df(df_rec, df_chain)
        finally:
            _analysis.fetch_orderbook_depth = old
        real = df_reason.set_index("Item")["Gold/h realistisch"]
        # Eine Stunde = 0,065 bzw. 0,034 Stück, alles passt ins Top-Gebot.
        self.assertEqual(int(real["langsam"]), round(0.065 * 5_000_000 * 0.99))
        self.assertEqual(int(real["sehr_langsam"]),
                         round(0.034 * 150_000_000 * 0.99 - 4_000_000))
        self.assertEqual(list(df_reason["Preisverlust"]), ["0%", "0%"])
        # Und die Anzeige verschluckt die langsamen Ketten nicht zu 0,0 oder 0,1.
        self.assertEqual(sorted(df_reason["Stück/h"]), [0.034, 0.065])

    @staticmethod
    def _chain(lines):
        """Ketten-Zeilen: (Item, Gold/h, Erloes/h, Zukauf/h, autark, Stueck/h)."""
        return _pd.DataFrame([{
            "Item": item, "ItemID": i, "ChainSkills": "Mining -> Smithing",
            "Gold/h (Eigenherstellung)": gold, "Revenue/h": revenue,
            "Nebenertrag/h": 0.0, "RawMaterialCost/h": cost,
            "FullySelfSufficient": own, "Stück/h": units,
            "TimePerItem_sec": 3600 / units, "Gold pro Stück": gold / units,
            "Verkaufspreis": revenue / units, "SoldToNPC": False, "NPCPreis": 0.0,
            "SpielerpreisBid": revenue / units / 0.99, "BidVolumen": 10,
        } for i, (item, gold, revenue, cost, own, units) in enumerate(lines, start=1)])

    def test_zukauf_fuehrt_die_empfehlung_nicht_an(self):
        """otherworldly_bar vom 04.10.2026 gegen cooked_carp: 1,17 Mio. aus 77 %
        Zukauf stand vor 373.183 ganz ohne. Gold/h bleibt stehen, nur der Rang
        aendert sich."""
        df = _analysis.build_recommendation_df(self._chain([
            ("barren", 1_174_068, 5_007_481, 3_833_413, False, 0.0335),
            ("karpfen", 373_183, 373_183, 0.0, True, 1073.9),
        ]))
        self.assertEqual(list(df["Item"]), ["karpfen", "barren"])
        bar = df.set_index("Item").loc["barren"]
        self.assertEqual(int(bar["Gold/h"]), 1_174_068)
        self.assertAlmostEqual(float(bar["Verlässlichkeit"]), 0.234, places=3)
        self.assertIn("Zukauf", bar["Hinweis"])

    def test_geduld_bewertet_den_zukauf_am_gewaehlten_erloes(self):
        """Das Gebot deckt die Zutaten nicht. Das eigene Angebot deckt sie deutlich."""
        chain = self._chain([("barren", -505, 495, 1000, False, 100),
                             ("erz", 198, 198, 0, True, 100),
                             ("verlust", -505, 495, 1000, False, 100)])
        rec = _analysis.build_recommendation_df(chain)
        books = {1: _ritual_book([(101, 100)], average=20, bid=5),
                 2: _ritual_book([(3, 100)], average=2, bid=2),
                 3: _ritual_book([(6, 100)], average=5, bid=5)}
        out, reason = self._ranked("patience", rec, chain, books.get)
        for table in (out, reason):
            self.assertEqual(list(table["Item"]), ["barren", "erz", "verlust"])
            self.assertEqual(list(table["Verlässlichkeit"]), [0.899, 1.0, 0.0])
        self.assertEqual(reason.iloc[0]["Gold/h mit Geduld"], 8900)
        self.assertEqual(out.iloc[0]["Gold/h realistisch"], -505)
        self.assertEqual(out.iloc[0]["Gold/h gewichtet"], round(8900 * 0.899))
        self.assertIn("10%", out.iloc[0]["Hinweis"])

    def test_ein_verlust_mit_zukauf_rutscht_nicht_nach_oben(self):
        """Faktor 0 mal -1000 ist 0 - und stuende ueber einem Verlust von 500."""
        df_rec = self._recommendation([
            (1, "zukauf", "Mining", -1000, "Spieler", 0, 1, 1, 1, 0.0, None),
            (2, "eigen", "Mining", -500, "Spieler", 0, 1, 1, 1, 1.0, None),
        ])
        df_reason = _pd.DataFrame({"Rang": [1, 2], "Item": ["zukauf", "eigen"],
                                   "Gold/h realistisch": [-1000, -500]})
        out, _ = _analysis.sort_by_measurement(df_rec, df_reason)
        self.assertEqual(list(out["Item"]), ["eigen", "zukauf"])

    def test_langsame_kette_wird_am_stueck_gemessen(self):
        """Ein Barren alle 30 Stunden: die Begruendung spricht vom Stueck, nicht
        von "einer Stunde Produktion", die es als Angebot nie gibt."""
        df_rec = self._recommendation([
            (1, "barren", "Smithing", 1_000_000, "Spieler", 0, 0.0335,
             149_490_000, 151_000_000, 1.0, None)])
        df_chain = self._chain_frame({"Item": ["barren"], "ItemID": [1], "Stück/h": [0.0335],
                                      "RawMaterialCost/h": [3_833_413.0],
                                      "Nebenertrag/h": [0.0]})
        book = {"highestBuyPricesWithVolume": [{"key": 151_000_000, "value": 2},
                                               {"key": 150_000_000, "value": 2}],
                "lowestSellPricesWithVolume": [{"key": 220_000_000, "value": 1}],
                cfg.COMPREHENSIVE_VOLUME_FIELD: 2}
        df_reason = self._measure(df_rec, df_chain, lambda item_id: book)
        verdict = df_reason.loc[0, "Bewertung"]
        self.assertIn("ein Stueck bewegt den Preis kaum", verdict)
        self.assertIn("1 Stueck liegt dann ~12 h im Buch", verdict)
        self.assertNotIn("Stunde Produktion", verdict)
        # Verkauft ins zweitbeste Gebot - das beste zaehlt bei 30 h je Stueck nicht.
        self.assertEqual(int(df_reason.loc[0, "Gold/h realistisch"]),
                         round(0.0335 * 150_000_000 * 0.99 - 3_833_413))

    def _ranked(self, basis, df_rec, df_chain, fetch):
        """Der GANZE Weg wie in `main()`: Begruendung messen, danach die Empfehlung
        neu ordnen - `(Empfehlung, Begruendung)`."""
        old_basis, old_fetch = _analysis.RANKING_BASIS, _analysis.fetch_orderbook_depth
        try:
            _analysis.RANKING_BASIS = basis
            _analysis.fetch_orderbook_depth = fetch
            df_reason, _ = _analysis.build_reason_df(df_rec, df_chain)
            return _analysis.sort_by_measurement(df_rec, df_reason)
        finally:
            _analysis.RANKING_BASIS, _analysis.fetch_orderbook_depth = old_basis, old_fetch

    def test_geduld_als_rangbasis_dreht_die_reihenfolge(self):
        """Der Wert aus RANKING_BASES muss im fertigen Blatt ankommen. Zweimal
        verpufft: "geduld" lief nach der Englisch-Umbenennung ins Leere, und danach
        sortierte `build_reason_df` zwar nach `Gold/h mit Geduld`, aber
        `sort_by_measurement` ordnete die Empfehlung (und den Rang der Begruendung)
        wieder allein nach `Gold/h realistisch` - die Einstellung war im Blatt
        wirkungslos. Darum wird hier beides durchlaufen, nicht nur die Begruendung.

        Sofort bringt "tief" mehr als "breit", mit eigenem Angebot (Gebot 100, Angebot
        300) ist es umgekehrt. "npc" hat nichts zu verhandeln und zaehlt mit seiner
        Sofort-Zahl, "ungemessen" (Buch nicht abrufbar) mit dem Papier-Wert."""
        df_rec = self._recommendation([
            (1, "ungemessen", "Mining", 3500, "Spieler", 0, 10, 350, 350, 1.0, None),
            (2, "npc", "Mining", 2500, "NPC-Vendor", 250, 10, 250, None, 1.0, None),
            (3, "tief", "Mining", 1980, "Spieler", 0, 10, 198, 200, 1.0, None),
            (4, "breit", "Mining", 990, "Spieler", 0, 10, 99, 100, 1.0, None)])
        df_chain = self._chain_frame({"Item": ["ungemessen", "npc", "tief", "breit"],
                                      "ItemID": [1, 2, 3, 4], "Stück/h": [10.0] * 4,
                                      "RawMaterialCost/h": [0.0] * 4, "Nebenertrag/h": [0.0] * 4})
        books = {3: {"highestBuyPricesWithVolume": [{"key": 200, "value": 1000}],
                     "lowestSellPricesWithVolume": [{"key": 201, "value": 1000}]},
                 4: {"highestBuyPricesWithVolume": [{"key": 100, "value": 1000}],
                     "lowestSellPricesWithVolume": [{"key": 300, "value": 1000}]}}
        self.assertEqual(cfg.RANKING_BASES, ("instant", "patience"))
        expected = {"instant": ["ungemessen", "npc", "tief", "breit"],
                    "patience": ["ungemessen", "breit", "npc", "tief"]}
        for basis in cfg.RANKING_BASES:
            with self.subTest(basis=basis):
                out, df_reason = self._ranked(basis, df_rec, df_chain, books.get)
                self.assertEqual(list(out["Item"]), expected[basis])
                self.assertEqual(list(out["Rang"]), [1, 2, 3, 4])
                # Die Begruendung traegt dieselben Nummern, ohne das Ungemessene.
                self.assertEqual(list(df_reason["Item"]),
                                 [n for n in expected[basis] if n != "ungemessen"])
                self.assertEqual(dict(zip(df_reason["Item"], df_reason["Rang"])),
                                 {k: v for k, v in zip(out["Item"], out["Rang"])
                                  if k != "ungemessen"})
                # Die Spalte bleibt die Sofort-Zahl; nur die Reihenfolge folgt der Basis.
                real = dict(zip(out["Item"], out["Gold/h realistisch"]))
                self.assertEqual((real["tief"], real["breit"], real["npc"]), (1980, 990, 2500))

    def test_ein_einzelner_bieter_traegt_keine_langsame_kette(self):
        """otherworldly_shield vom 11.10.2026: Platz 2, getragen von einem Gebot zu
        600 Mio. Gemessen wird ohne den einen Bieter; angezeigt bleibt das Buch,
        wie es ist, und die Bewertung sagt, warum anders gerechnet wurde."""
        units, cost_h = 0.00771, 0.00771 * 432_861_540
        df_rec = self._recommendation([
            (2, "schild", "Smithing", 1_242_037, "Spieler", 0, units,
             594_000_000, 600_000_000, 0.271, None)])
        df_chain = self._chain_frame({"Item": ["schild"], "ItemID": [1], "Stück/h": [units],
                                      "RawMaterialCost/h": [cost_h], "Nebenertrag/h": [0.0]})
        book = {"highestBuyPricesWithVolume": [{"key": 600_000_000, "value": 1},
                                               {"key": 111_111_112, "value": 1}]}
        row = self._measure(df_rec, df_chain, lambda item_id: book).iloc[0]
        self.assertEqual(int(row["Gold/h realistisch"]),
                         round(units * 111_111_112 * 0.99 - cost_h))
        self.assertLess(row["Gold/h realistisch"], 0)
        self.assertEqual(row["Bestes Gebot (brutto)"], 600_000_000)
        self.assertIn("ohne das beste Gebot (600,000,000g x 1)", row["Bewertung"])
        self.assertIn("130 h", row["Bewertung"])

    def _two_player_items(self):
        df_rec = self._recommendation([
            (1, "erreichbar", "Woodcutting", 1000, "Spieler", 1.0, 10, 100, 100, 1.0, None),
            (2, "gedrosselt", "Woodcutting", 900, "Spieler", 1.0, 10, 90, 90, 1.0, None),
        ])
        df_chain = self._chain_frame({"Item": ["erreichbar", "gedrosselt"], "ItemID": [1, 2],
                                      "Stück/h": [10.0, 10.0], "RawMaterialCost/h": [0.0, 0.0],
                                      "Nebenertrag/h": [0.0, 0.0]})
        return df_rec, df_chain

    def test_nicht_abrufbares_buch_ist_keine_messung(self):
        """Gemeldet am 04.10.2026: das API-Limit (50 Abrufe je Minute) liess 18
        Buecher ausfallen, und die Begruendung las sie wie Buecher ohne Gebot -
        mahogany, teak, coal_ore & Co. standen mit 0 Gold/h da."""
        df_rec, df_chain = self._two_player_items()
        books = {1: {"highestBuyPricesWithVolume": [{"key": 100, "value": 1000}]}}
        old = _analysis.fetch_orderbook_depth
        try:
            _analysis.fetch_orderbook_depth = books.get
            df_reason, _ = _analysis.build_reason_df(df_rec, df_chain)
        finally:
            _analysis.fetch_orderbook_depth = old
        self.assertEqual(list(df_reason["Item"]), ["erreichbar"])
        out = _analysis.sort_by_measurement(df_rec, df_reason)[0].set_index("Item")
        self.assertEqual(out.loc["gedrosselt", "Gold/h Quelle"], _analysis.SOURCE_PAPER)
        self.assertEqual(int(out.loc["gedrosselt", "Gold/h realistisch"]), 900)

    def test_buch_ohne_gebot_geht_an_den_npc(self):
        """Abgerufen, aber leer: alles geht an den NPC - wie der Rest, der nicht
        mehr ins Buch passt. Vorher standen hier 0 Gold/h."""
        df_rec, df_chain = self._two_player_items()
        old = _analysis.fetch_orderbook_depth
        try:
            _analysis.fetch_orderbook_depth = lambda item_id: {"highestBuyPricesWithVolume": []}
            df_reason, _ = _analysis.build_reason_df(df_rec, df_chain)
        finally:
            _analysis.fetch_orderbook_depth = old
        self.assertEqual(list(df_reason["Gold/h realistisch"]), [10, 10])   # 10 Stk x 1 g NPC

    def test_ausreisser_holt_nur_fuer_rezept_items_ein_buch(self):
        """Fuer jedes Item des Markts ein Buch zu holen waren 36 Abrufe - zusammen
        mit der Begruendung ueber dem Limit der API."""
        market = {1: {"buy": 464650, "buyVol": 1, "sell": 120, "sellVol": 50, "avg": 95},
                  2: {"buy": 464650, "buyVol": 1, "sell": 120, "sellVol": 50, "avg": 95},
                  3: dict(MARKET[100])}
        fetched = []

        def fetch(item_id):
            fetched.append(item_id)
            return {"highestBuyPricesWithVolume": [{"key": 95, "value": 500}]}
        old = _analysis.fetch_orderbook_depth
        try:
            _analysis.fetch_orderbook_depth = fetch
            changes = _analysis.drop_outlier_listings(market, {1, 3})
        finally:
            _analysis.fetch_orderbook_depth = old
        self.assertEqual(sorted(set(fetched)), [1])
        self.assertEqual([c[0] for c in changes], [1, 2])
        self.assertEqual(market[1]["buy"], 95)          # Ersatz aus dem Buch
        self.assertEqual(market[2]["buy"], 0)           # ohne Abruf: faellt weg
        self.assertEqual(market[3], MARKET[100])        # plausibel: unberuehrt

    def test_api_limit_wartet_statt_eine_luecke_zu_lassen(self):
        from unittest import mock

        class Answer:
            def __init__(self, status, data=None):
                self.status_code, self.headers, self._data = status, {}, data

            def json(self):
                return self._data
        empty = {"itemId": 4711, "highestBuyPricesWithVolume": []}
        answers = [Answer(429), Answer(200, empty)]
        _analysis._orderbook_cache.pop(4711, None)
        try:
            with mock.patch.object(_analysis.requests, "get", lambda *a, **k: answers.pop(0)), \
                    mock.patch.object(_analysis, "ORDERBOOK_REQUEST_INTERVAL_S", 0), \
                    mock.patch.object(_analysis.time, "sleep") as sleep:
                self.assertEqual(_analysis.fetch_orderbook_depth(4711), empty)
            sleep.assert_called_once_with(20.0)         # ohne Reset-Header: 20 s
        finally:
            _analysis._orderbook_cache.pop(4711, None)

    def test_abrufe_halten_den_takt_und_bleiben_unter_dem_limit(self):
        """Am 25.12.2026 lief die Analyse mit acht parallelen Abrufen mehrmals ins
        API-Limit, und das Spiel meldete, es erreiche die API nicht."""
        from unittest import mock

        class Answer:
            status_code, headers = 200, {}

            def __init__(self, item_id):
                self.item_id = item_id

            def json(self):
                return {"itemId": self.item_id, "lowestSellPricesWithVolume": []}
        clock, starts = [1000.0], []

        def get(url, **_):
            starts.append(clock[0])
            clock[0] += 0.4                             # die Antwort braucht auch Zeit
            return Answer(int(url.rsplit("/", 1)[1]))

        def sleep(seconds):
            clock[0] += seconds
        with mock.patch.object(_analysis.requests, "get", get), \
                mock.patch.object(_analysis.time, "sleep", sleep), \
                mock.patch.object(_analysis.time, "monotonic", lambda: clock[0]), \
                mock.patch.object(_analysis, "_last_request_at", float("-inf")), \
                mock.patch.object(_analysis, "_orderbook_cache", {}), \
                mock.patch("builtins.print"):
            _analysis.preload_orderbooks(range(1, 101))
            _analysis.preload_orderbooks(range(1, 101))     # aus dem Speicher: kein Abruf
        self.assertEqual(len(starts), 100)
        self.assertEqual(starts[0], 1000.0)                 # der erste wartet nicht
        busiest = max(sum(1 for t in starts if s <= t < s + 60) for s in starts)
        self.assertLessEqual(busiest, 41)                   # Platz unter den 50
        self.assertGreaterEqual(busiest, 25)                # und nicht unnoetig langsam

    def _piranha(self):
        """cooked_piranha vom 04.10.2026: Rohrest-Gebot 134 g fuer 321 Stueck,
        darunter 216.301 Stueck zu 16 g - die Stunde liefert 1.943 rohe."""
        df_rec = self._recommendation([
            (5, "cooked_piranha", "Fishing", 278964, "Spieler", 6.93, 1943.3, 10.89, 11, 1.0, None)])
        df_chain = self._chain_frame({"Item": ["cooked_piranha"], "ItemID": [1], "Stück/h": [1943.3],
                                      "RawMaterialCost/h": [0.0], "Nebenertrag/h": [257800.8],
                                      "_side_items": [((7, 1943.3, 5.0),)]})
        books = {1: {"highestBuyPricesWithVolume": [{"key": 11, "value": 291883}]},
                 7: {"highestBuyPricesWithVolume": [{"key": 134, "value": 321},
                                                    {"key": 16, "value": 216301}]}}
        return df_rec, df_chain, books

    def _measure(self, df_rec, df_chain, fetch):
        old = _analysis.fetch_orderbook_depth
        try:
            _analysis.fetch_orderbook_depth = fetch
            return _analysis.build_reason_df(df_rec, df_chain)[0]
        finally:
            _analysis.fetch_orderbook_depth = old

    def test_nebenertrag_wird_durchs_buch_verkauft(self):
        """Zum Papier-Wert stand cooked_piranha auf Platz 5 (278.964 Gold/h), und 92 %
        davon war der rohe Rest zu 134 g. Durchs Buch: 68.971 statt 257.800."""
        df_rec, df_chain, books = self._piranha()
        df_reason = self._measure(df_rec, df_chain, books.get)
        expected = 0.99 * (1943.3 * 11) + 0.99 * (321 * 134 + (1943.3 - 321) * 16)
        self.assertEqual(int(df_reason.loc[0, "Gold/h realistisch"]), round(expected))

    def test_geduld_in_der_begruendung_traegt_den_nebenertrag(self):
        """Dieselbe Messung von beiden Seiten: der Nebenertrag in `Gold/h mit Geduld`
        ist derselbe wie in `Gold/h realistisch`. Ohne ihn lag die Geduld bei
        cooked_piranha unter dem Sofortverkauf, obwohl sie je Stueck mehr bringt."""
        df_rec, df_chain, books = self._piranha()
        books[1]["lowestSellPricesWithVolume"] = [{"key": 13, "value": 500}]
        row = self._measure(df_rec, df_chain, books.get).loc[0]
        self.assertGreater(row["Gold/h mit Geduld"], row["Gold/h realistisch"])

    def test_trank_bonus_steht_daneben_und_zaehlt_nur_auf_wunsch(self):
        """Potion of Trickery ist ein Verbrauchsgut wie Resin: der Normalfall rechnet
        ohne, die Spalte `Trank-Bonus/h` zeigt trotzdem, was er braechte. Mit
        TRICKERY_GOLD_IN_GOLD_H zaehlt er in Kette, Rohdaten und Messung mit."""
        recipes = {100: _recipe("yew_log", "Woodcutting", 100, 8000)}
        book = {"highestBuyPricesWithVolume": [{"key": 76, "value": 1_000_000}]}
        for counted in (False, True):
            with self.subTest(counted=counted), \
                    patch.object(_analysis, "TRICKERY_GOLD_IN_GOLD_H", counted):
                row = _analysis.build_chain_df(recipes, MARKET, INFO, {}).iloc[0]
                units = row["Stück/h"]
                bonus = units * 20 * cfg.GATHERING_GOLD_SHARE
                added = bonus if counted else 0.0
                self.assertAlmostEqual(row["Trank-Bonus/h"], bonus)
                self.assertAlmostEqual(row["Gold/h (Eigenherstellung)"], row["Revenue/h"] + added)
                raw = _analysis.build_single_step_df(list(recipes.values()), MARKET, INFO).iloc[0]
                self.assertAlmostEqual(raw["Trank-Bonus/h"], bonus)
                self.assertAlmostEqual(raw["Gold/h"], raw["Stück/h"] * 76 * 0.99 + added)

                df_rec = self._recommendation([(1, "yew_log", "Woodcutting",
                                                row["Gold/h (Eigenherstellung)"], "Spieler",
                                                23.1, units, 75.24, 76, 1.0, None)])
                df_chain = self._chain_frame({"Item": ["yew_log"], "ItemID": [100],
                                              "Stück/h": [units], "RawMaterialCost/h": [0.0],
                                              "Nebenertrag/h": [0.0], "Trank-Bonus/h": [bonus]})
                measured = self._measure(df_rec, df_chain, lambda item_id: book).loc[0]
                self.assertEqual(measured["Gold/h realistisch"], round(units * 76 * 0.99 + added))

    def test_empfehlung_zeigt_den_standard_ohne_ausruestung(self):
        """Der Standard steht neben Gold/h und aendert den Rang nicht: ohne
        Ausruestung dauert jede Aktion laenger, eine Kette ohne Kosten bringt also
        im selben Verhaeltnis weniger."""
        raw = {"Name": "yew_log", "BaseTime": 8000, "ItemReward": 100, "ItemAmount": 1,
               "ExpReward": 0, "Costs": []}
        full = {100: normalize_recipe("Woodcutting", raw)}
        plain = {100: normalize_recipe("Woodcutting", raw, without_equipment=True)}
        df_chain = _analysis.merge_chain_variant(
            _analysis.build_chain_df(full, MARKET, INFO, {}),
            _analysis.build_chain_df(plain, MARKET, INFO, {}))
        ratio = plain[100]["base_time_ms"] / full[100]["base_time_ms"]
        self.assertGreater(ratio, 2.0)            # 61 % Ausruestung: ~2,6x so lang
        self.assertAlmostEqual(df_chain.loc[0, _analysis.PLAIN_COLUMN],
                               df_chain.loc[0, "Gold/h (Eigenherstellung)"] / ratio, delta=1.0)
        rec = _analysis.build_recommendation_df(df_chain).iloc[0]
        self.assertEqual(rec["Gold/h ohne Ausrüstung"], round(df_chain.loc[0, _analysis.PLAIN_COLUMN]))
        self.assertEqual(rec["Gold/h"], round(df_chain.loc[0, "Gold/h (Eigenherstellung)"]))

    def _overview_rec(self):
        rec = self._recommendation([
            (1, "otherworldly_bar", "Mining -> Smithing", 1_800_000, "Spieler", 0, 0.03, 1, 1, 0.3, None),
            (2, "anglerfish", "Fishing", 288_872, "Spieler", 0, 340, 688, 695, 1.0, None),
            (3, "oak", "Woodcutting", 239_043, "Spieler", 15, 3400, 70, 71, 1.0, None)])
        rec["Gold/h realistisch"] = rec["Gold/h"]
        rec["Alles selbst farmbar"] = [False, True, True]
        rec["Trank-Bonus/h"] = [10_698.0, 8_502.0, 11_053.0]
        rec[_analysis.PLAIN_COLUMN] = [699_509, 112_660, 93_227]
        return rec

    def test_zusammenfassung_zeigt_die_drei_stufen_der_selbst_farmbaren(self):
        out = _analysis.build_summary_df(self._overview_rec(), when=datetime(2026, 12, 2, 20, 0))
        self.assertEqual(list(out["Item"]), ["anglerfish", "oak"])
        self.assertEqual(list(out["Platz"]), [1, 2])
        oak = out.iloc[1]
        self.assertEqual((oak["Standard ohne Ausrüstung"], oak["Mit Ausrüstung"],
                          oak["Trank-Bonus/h"], oak["Mit Trank"]), (93_227, 239_043, 11_053, 250_096))
        self.assertEqual(oak["Datum"], "2026-12-02 20:00")

    def test_farmrang_nimmt_das_meiste_gemessene_gold_vor_der_schaetzung(self):
        rec = self._overview_rec()
        # Der höchstgewichtete Fisch hat hier nur einen geschätzten Ertrag.
        rec["Gold/h Quelle"] = ["Orderbuch", "Papier", "Orderbuch"]
        first = _analysis.build_summary_df(rec, top=1).iloc[0]
        self.assertEqual((first["Item"], first["Gold/h Quelle"], first["Gold/h aktuell"]),
                         ("oak", "Orderbuch", 239_043))
        # Sobald alle als gemessen gelten, zählt das Netto-Gold auch bei einer
        # abweichenden Reihenfolge der nach Verlässlichkeit sortierten Liste.
        rec["Gold/h Quelle"] = "Orderbuch"
        first = _analysis.build_summary_df(rec.iloc[::-1], top=1).iloc[0]
        self.assertEqual(first["Item"], "anglerfish")

    def test_ein_aktiver_trank_steckt_einmal_im_rang_und_je_preisbasis(self):
        rec = self._overview_rec().query("Item == 'oak'").copy()
        rec["Gold/h realistisch"], rec["Trank-Bonus/h"] = 120, 20
        reason = _pd.DataFrame([{"Item": "oak", "Gold/h zum Ø 1 Tag": 160, "Gold/h über 24 h": 90}])
        with patch.object(_analysis, "TRICKERY_GOLD_IN_GOLD_H", True):
            row = _analysis.build_summary_df(rec, df_reason=reason).iloc[0]
            variant = _pd.DataFrame([{"ItemID": 1, "Gold/h (Eigenherstellung)": 70, "Trank-Bonus/h": 10}])
            plain = _analysis.merge_chain_variant(variant, variant).iloc[0][_analysis.PLAIN_COLUMN]
        self.assertEqual((row["Mit Ausrüstung"], row["Trank-Bonus/h"], row["Mit Trank"],
                          row["Gold/h aktuell"], row["Gold/h Ø Tag"], row["Gold/h 24 h"], plain),
                         (100, 20, 120, 120, 140, 70, 60))

    def test_excel_tagesrang_prueft_auch_aktivitaeten_hinter_der_stunden_topliste(self):
        names = [f"farm_{i}" for i in range(20)]
        rec = _pd.DataFrame({
            "Item": names, "Alles selbst farmbar": [False] + [True] * 19,
            "Gold/h realistisch": list(range(100, 80, -1)), "Trank-Bonus/h": 10,
            "Warnung": [None] * 18 + ["Top-Gebot dünn", None],
        })
        # Die ersten beiden Kandidaten hätten über 24 h Verlust bzw. keine
        # Messung. Eine Null muss beide Fälle vom positiven Ertrag unterscheiden.
        reason = _pd.DataFrame({"Item": names[:2] + names[3:],
                                "Gold/h über 24 h": [999, -1] + [0] * 15 + [78, 81]})
        chain = _pd.DataFrame({"Item": names, "Farmaktivität": names, "Farm-Schritte": [1] * 19 + [3]})
        with patch.object(_analysis, "TRICKERY_GOLD_IN_GOLD_H", True):
            farms = _analysis.build_summary_df(rec, top=None, df_reason=reason)
            hour, day = _analysis.build_excel_rankings(farms, chain, rec, reason)
        self.assertEqual(len(hour), 19)
        self.assertNotIn(names[-1], list(hour.head(15)["Item"]))
        self.assertNotIn(names[0], list(day["Item"]))
        self.assertEqual(day.iloc[0][["Item", "Platz", "Gold/h 24 h", "Farm-Schritte"]].tolist(),
                         [names[-1], 1, 81, 3])
        self.assertEqual(day.iloc[1]["Absatzwarnung"], "Top-Gebot dünn")
        self.assertEqual(hour.set_index("Item").loc[names[-1], "Gold/h 24 h"], 81)
        self.assertEqual(farms.set_index("Item").loc[names[-1], "Gold/h 24 h"], 71)
        self.assertEqual(day.iloc[-3]["Gold/h 24 h"], 0)
        self.assertEqual(day.iloc[-2]["Gold/h 24 h"], -1)
        self.assertTrue(_pd.isna(day.iloc[-1]["Platz"]))
        self.assertTrue(_pd.isna(day.iloc[-1]["Gold/h 24 h"]))

    def test_excel_ohne_orderbuch_laesst_den_tagesrang_leer(self):
        rec = self._overview_rec()
        farms = _analysis.build_summary_df(rec, top=None)
        empty = _pd.DataFrame()
        hour, day = _analysis.build_excel_rankings(farms, empty, rec, empty)
        self.assertEqual(list(hour["Gold/h Quelle"]), ["Papier", "Papier"])
        self.assertEqual(list(hour["Platz"]), [1, 2])
        self.assertTrue(day[["Platz", "Gold/h 24 h"]].isna().all().all())

    def test_archiv_haelt_genau_die_ausgabe_einschliesslich_papierplaetzen(self):
        path = os.path.join(tempfile.mkdtemp(), "verlauf.sqlite")
        now = datetime.now()
        rec = self._overview_rec()
        rec["Gold/h Quelle"] = ["Orderbuch", "Papier", "Orderbuch"]
        reason = _pd.DataFrame([{"Item": "oak", "Gold/h realistisch": 239_043, "Ø 1 Tag": 99,
                                 "Gold/h zum Ø 1 Tag": 333_313, "Werkzeuge zum Ø 1 Tag": 25000,
                                 "Gold/h über 24 h": 180000, "Tiefster Preis über 24 h": 42}])
        first = _analysis.build_summary_df(rec, when=now, df_reason=reason, products={"oak": "oak_log"})
        chain = _pd.DataFrame([{"Item": name, "FullySelfSufficient": True} for name in rec["Item"]])
        _analysis.write_history(chain, reason, [], rec, first, path=path, when=now)
        # Gleiche Anzeigeminute, ein neuer Lauf ohne Orderbuchmessung.
        paper = rec.assign(**{"Gold/h Quelle": "Papier"})
        second = _analysis.build_summary_df(paper, when=now)
        _analysis.write_history(chain, _pd.DataFrame(), [], paper, second, path=path, when=now)
        live = _analysis.build_summary_df(paper, when=now)
        restored = _analysis.build_history_df(live, path)
        out = os.path.join(os.path.dirname(path), "studio.json")
        _analysis.export_summary_json(live, restored, out)
        saved = json.loads(Path(out).read_text(encoding="utf-8"))
        self.assertEqual(len({r["run_id"] for r in saved["history"]}), 3)
        self.assertEqual(saved["history"][2:4], _analysis._summary_records(second))
        self.assertEqual(saved["history"][4:], _analysis._summary_records(first))
        oak = saved["history"][4]
        self.assertEqual((oak["product"], oak["avg_day"], oak["tools_day"], oak["gold_day"],
                          oak["gold_24h"], oak["price_24h_low"], oak["source"]),
                         ("oak_log", 99, 25000, 333_313, 180000, 42, "Orderbuch"))
        conn = history.open_db(path)
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM items WHERE rang IS NULL").fetchone()[0], 0)
        finally:
            conn.close()

    def test_verlauf_haengt_die_gespeicherten_laeufe_unter_den_aktuellen(self):
        """Gelesen wird vor dem Schreiben der Historie: der aktuelle Lauf kommt aus
        der Zusammenfassung, die alten aus der Datenbank - keiner doppelt, und ein
        Lauf von vor dem Trank traegt dort nichts statt 0."""
        path = os.path.join(tempfile.mkdtemp(), "verlauf.sqlite")
        conn = history.open_db(path)
        try:
            with history.run_ctx(conn, timestamp=datetime(2026, 12, 1, 9, 30)) as run_id:
                history.write_items(conn, run_id, [{"item": "oak", "rang": 1, "gold_h": 230_000,
                                                    "gold_h_real": 228_000, "verkaufsweg": "Spieler"}])
        finally:
            conn.close()
        summary = _analysis.build_summary_df(self._overview_rec(), when=datetime(2026, 12, 2, 20, 0))
        out = _analysis.build_history_df(summary, path=path)
        self.assertEqual(list(out["Datum"]), ["2026-12-02 20:00"] * 2 + ["2026-12-01 09:30"])
        old = out.iloc[2]
        self.assertEqual(old["Mit Ausrüstung"], 228_000)
        self.assertTrue(_pd.isna(old["Trank-Bonus/h"]) and _pd.isna(old["Mit Trank"]))

    def test_zusammenfassung_traegt_gebot_gegen_schnitt(self):
        """Gebot, die drei Schnitte, Abstand zum Monat, Trend und Gold/h zum Schnitt
        kommen aus der Begruendung - ein Item ohne Messung bleibt dort leer."""
        reason = _pd.DataFrame([{"Item": "oak", "Ø 1 Tag": 99.0, "Ø 7 Tage": 96.0,
                                 "Ø 30 Tage": 85.0, "Markt-Trend": "steigend",
                                 "Gold/h zum Ø 1 Tag": 333_313, "Gold/h zum Ø 7 Tage": 323_213,
                                 "Gold/h zum Ø 30 Tage": 286_178}])
        out = _analysis.build_summary_df(self._overview_rec(), df_reason=reason).set_index("Item")
        oak = out.loc["oak"]
        self.assertEqual((oak["Gebot"], oak["Ø Tag"], oak["Ø Woche"], oak["Ø Monat"], oak["Trend"]),
                         (71, 99.0, 96.0, 85.0, "steigend"))
        self.assertAlmostEqual(oak["vs Ø Monat"], 71 / 85 - 1, places=4)
        self.assertEqual(oak["Gold/h Ø Monat"], 286_178)
        self.assertTrue(_pd.isna(out.loc["anglerfish", "Ø Monat"]))

    def test_zusammenfassung_als_json_fuers_studio(self):
        """Dieselben Zeilen wie die Blaetter, mit Schluesseln, die das Studio liest
        (`bridge_market.py`): leer bleibt `null`, Gold ist eine ganze Zahl."""
        path = os.path.join(tempfile.mkdtemp(), "verlauf.sqlite")
        conn = history.open_db(path)
        try:
            with history.run_ctx(conn, timestamp=datetime(2026, 12, 1, 9, 30)) as run_id:
                history.write_items(conn, run_id, [{"item": "oak", "rang": 1, "gold_h": 230_000,
                                                    "gold_h_real": 228_000, "verkaufsweg": "Spieler"}])
        finally:
            conn.close()
        when = datetime(2026, 12, 2, 20, 0)
        summary = _analysis.build_summary_df(self._overview_rec(), when=when)
        target = os.path.join(tempfile.mkdtemp(), "zusammenfassung.json")
        count = _analysis.export_summary_json(
            summary, _analysis.build_history_df(summary, path=path), target, when=when,
            products={"oak": "oak_log"})
        data = json.loads(open(target, encoding="utf-8").read())
        # Der Produktname steht an jeder Zeile des Rezepts, auch im Verlauf;
        # wo Rezept und Produkt gleich heissen, steht keiner.
        self.assertEqual(data["top"][1]["product"], "oak_log")
        self.assertEqual(data["history"][-1]["product"], "oak_log")
        self.assertNotIn("product", data["top"][0])
        self.assertEqual(count, 2)
        self.assertEqual(data["created"], "2026-12-02 20:00")
        expected = {"date": "2026-12-02 20:00", "place": 2, "item": "oak",
                    "standard": 93_227, "gear": 239_043, "potion": 11_053,
                    "with_potion": 250_096, "sold_to": "Spieler"}
        self.assertEqual({k: data["top"][1][k] for k in expected}, expected)
        # Ohne Begruendung keine Schnitte: leer, nicht 0.
        self.assertIsNone(data["top"][1]["avg_month"])
        old = data["history"][-1]
        self.assertEqual((old["item"], old["gear"], old["potion"], old["standard"]),
                         ("oak", 228_000, None, None))
        self.assertFalse(os.path.exists(target + ".part"))

    def test_nebenprodukt_zu_seinem_eigenen_schnitt(self):
        """Die Planke (Mallet) zum Planken-Schnitt; unter dem NPC zum NPC, ohne
        Schnitt zum Buch von jetzt, ueber 24 h einen Tag lang durchs Buch."""
        books = {30: {"highestBuyPricesWithVolume": [{"key": 150, "value": 100}],
                      COMPREHENSIVE_AVG_FIELDS["Avg1D"]: 180,
                      COMPREHENSIVE_AVG_FIELDS["Avg7D"]: 5}}
        old = _analysis.fetch_orderbook_depth
        try:
            _analysis.fetch_orderbook_depth = books.get
            values = _analysis._side_values(((30, 10.0, 20.0),))
        finally:
            _analysis.fetch_orderbook_depth = old
        plank = values[30]
        self.assertAlmostEqual(plank["now"], net_player_price(1500, 1.0))
        self.assertAlmostEqual(plank["Avg1D"], 10 * net_player_price(180, 10))
        self.assertAlmostEqual(plank["Avg7D"], 10 * 20.0)       # 5 g < NPC 20 g
        self.assertAlmostEqual(plank["Avg30D"], plank["now"])   # kein Schnitt
        # 240 Stueck am Tag, 100 passen ins Gebot, der Rest geht zum NPC.
        self.assertAlmostEqual(plank["24h"], (net_player_price(15_000, 1.0) + 140 * 20) / 24)

    def test_werkzeuge_und_lager_folgen_dem_preis(self):
        """Zwei Werkzeugplanken am Gebot, der Rest an den NPC. Lager bringt
        mehr Hauptprodukt, aber das begrenzte Gebot reicht nur fuer 100 Stueck."""
        rec = self._recommendation([(1, "holz", "Woodcutting", 21_000, "Spieler",
                                     10, 100, 99, 100, 1, None)])
        full = self._chain_frame({"Item": ["holz"], "ItemID": [1], "Stück/h": [105.0],
                                  "RawMaterialCost/h": [0.0], "Nebenertrag/h": [9_900.0],
                                  "Gold/h (Eigenherstellung)": [20_295.0],
                                  "_side_items": [((2, 10, 10.0),)]})
        without = full.copy()
        without["_side_items"] = [()]
        without["Nebenertrag/h"] = 0.0
        without["Gold/h (Eigenherstellung)"] -= 9_900
        plain = full.copy()
        plain["Stück/h"] = 100.0
        plain["Gold/h (Eigenherstellung)"] -= 495
        chain = _analysis.add_tools_bonus(_analysis.add_storage_bonus(full, plain), without)
        books = {1: {"highestBuyPricesWithVolume": [{"key": 100, "value": 100}],
                     COMPREHENSIVE_AVG_FIELDS["Avg1D"]: 100},
                 2: {"highestBuyPricesWithVolume": [{"key": 1000, "value": 2}],
                     COMPREHENSIVE_AVG_FIELDS["Avg1D"]: 1100}}
        out, reason = self._ranked("instant", rec.assign(**{_analysis.TOOLS_COLUMN: 9900,
                                                          _analysis.STORAGE_COLUMN: 495}),
                                   chain, books.get)
        row = reason.iloc[0]
        self.assertEqual(row["Gold/h realistisch"], 9900 + 50 + 1980 + 80)
        self.assertEqual(out.iloc[0][_analysis.TOOLS_COLUMN], 2060)
        self.assertEqual(out.iloc[0][_analysis.STORAGE_COLUMN], 50)
        self.assertEqual(row["Werkzeuge zum Ø 1 Tag"], 10890)
        self.assertEqual(row["Lager zum Ø 1 Tag"], 495)
        self.assertEqual(row["Werkzeuge über 24 h"], round((1980 + 2380) / 24))
        self.assertEqual(row["Lager über 24 h"], 50)
        self.assertTrue(_pd.isna(row["Werkzeuge zum Ø 7 Tage"]))

    def test_hauptplanken_und_bonusplanken_teilen_sich_das_orderbuch(self):
        rec = self._recommendation([(1, "oak_plank", "Carpentry", 16_335, "Spieler", 10,
                                     100, 148.5, 150, 1.0, None)])
        before = self._chain_frame({"Item": ["oak_plank"], "ItemID": [1], "Stück/h": [100.0],
                                    "RawMaterialCost/h": [0.0], "Nebenertrag/h": [0.0],
                                    "Gold/h (Eigenherstellung)": [14_850.0]})
        full = before.copy()
        full["_side_items"] = [((1, 10.0, 10.0),)]
        full["Nebenertrag/h"] = 1_485
        full["Gold/h (Eigenherstellung)"] += 1_485
        books = {1: {"highestBuyPricesWithVolume": [{"key": 150, "value": 100}],
                     "lowestSellPricesWithVolume": [{"key": 201, "value": 300}],
                     COMPREHENSIVE_AVG_FIELDS["Avg1D"]: 200, cfg.COMPREHENSIVE_VOLUME_FIELD: 440}}
        row = self._measure(rec, _analysis.add_tools_bonus(full, before), books.get).iloc[0]
        self.assertEqual(row["Gold/h realistisch"], 14_950)
        self.assertEqual(row["Gold/h über 24 h"], round((14_850 + 2540 * 10) / 24))
        self.assertEqual(row["24 h vom Tageshandel"], 6)
        self.assertEqual(row["Gold/h mit Geduld"], 110 * 198)
        self.assertEqual(row["Gold/h zum Ø 1 Tag"], 110 * 198)
        self.assertEqual(row[_analysis.TOOLS_COLUMN], 100)
        self.assertEqual(row["Werkzeuge über 24 h"], 100)
        self.assertEqual(row["Werkzeuge zum Ø 1 Tag"], 1980)

    def test_besseres_detailgebot_gilt_nur_fuer_handelbare_produkte(self):
        rec = self._recommendation([(1, "frei", "Mining", 1_000, "NPC-Vendor", 100,
                                     10, 100, 50, 1, None),
                                    (2, "gebunden", "Mining", 1_000, "NPC-Vendor", 100,
                                     10, 100, None, 1, None)])
        chain = self._chain_frame({"Item": ["frei", "gebunden"], "ItemID": [1, 2],
                                   "Stück/h": [10, 10], "RawMaterialCost/h": [0, 0],
                                   "Nebenertrag/h": [0, 0], "SpielerVerkaufMoeglich": [True, False]})
        book = {"highestBuyPricesWithVolume": [{"key": 150, "value": 20}]}
        out, _ = self._ranked("instant", rec, chain, lambda _: book)
        self.assertEqual(list(out["Gold/h realistisch"]), [1485, 1000])
        self.assertEqual(list(out["Verkauf an"]), ["Spieler", "NPC-Vendor"])
        self.assertEqual(list(out["Erlös pro Stück"]), [148.5, 100])
        self.assertEqual(out.iloc[0]["Spieler-Gebot (brutto)"], 150)
        self.assertTrue(_pd.isna(out.iloc[1]["Spieler-Gebot (brutto)"]))

    def test_zum_schnitt_nur_die_werkzeug_drops(self):
        """Der rohe Rest bleibt beim Schnitt, was das Buch jetzt dafuer gibt -
        sonst stuende cooked_piranha zum Schnitt wieder mit dem vollen Rest da."""
        values = {30: {"now": 100.0, "Avg1D": 150.0, "Avg7D": 120.0, "Avg30D": 90.0},
                  50: {"now": 1_000.0, "Avg1D": 9_000.0, "Avg7D": 9_000.0, "Avg30D": 9_000.0}}
        out = _analysis._side_at_averages(values, frozenset({30}), extra=5.0)
        self.assertEqual(out, {"Avg1D": 1_155.0, "Avg7D": 1_125.0, "Avg30D": 1_095.0})

    def test_24h_spanne_ohne_npc_preis_endet_beim_tiefsten_gebot(self):
        # 300 Stueck, 100 passen ins Buch; ohne NPC bleibt der Rest unverkauft.
        price = _analysis._day_price([(150, 60), (120, 40)], 300.0, 0.0)
        self.assertEqual((price["low"], price["high"], price["avg"]), (120, 150, 138))
        self.assertEqual(_analysis._day_price([(150, 100)], 300, 0)["avg"], 150)
        self.assertIsNone(_analysis._day_price([], 300, 0))
        with_npc = _analysis._day_price([(150, 60), (120, 40)], 300.0, 20.0)
        self.assertEqual(with_npc["low"], 20.0)

    def test_werkzeug_drops_sind_was_ohne_werkzeug_fehlt(self):
        with_tools = _pd.DataFrame({"ItemID": [1, 2], "Gold/h (Eigenherstellung)": [110.0, 50.0],
                                    "Nebenertrag/h": [9.0, 0.0],
                                    "_side_items": [((30, 1.0, 2.0), (40, 1.0, 2.0)), ()]})
        without = _pd.DataFrame({"ItemID": [1, 2], "Gold/h (Eigenherstellung)": [100.0, 50.0],
                                 "Nebenertrag/h": [2.0, 0.0],
                                 "_side_items": [((40, 1.0, 2.0),), ()]})
        out = _analysis.add_tools_bonus(with_tools, without)
        self.assertEqual(list(out["_tool_drops"]), [frozenset({30}), frozenset()])
        self.assertEqual(list(out[_analysis.TOOLS_COLUMN]), [10.0, 0.0])
        self.assertEqual(out.iloc[0]["_without_tools"]["_side_items"],
                         ((40, 1.0, 2.0),))

    def test_produktname_nur_wo_er_vom_rezept_abweicht(self):
        chain = _pd.DataFrame({"Item": ["oak", "anglerfish", "fremd"],
                               "ItemID": [5, 9, 77]})
        info = {5: {"name": "oak_log"}, 9: {"name": "anglerfish"}}
        self.assertEqual(_analysis.product_names(chain, info), {5: "oak_log"})

    def test_excel_beginnt_mit_zusammenfassung_und_verlauf(self):
        summary = _analysis.build_summary_df(self._overview_rec())
        path = os.path.join(tempfile.mkdtemp(), "test.xlsx")
        df = _analysis.build_single_step_df([_recipe("yew_log", "Woodcutting", 100, 8000)], MARKET, INFO)
        _analysis.export_excel(df, _pd.DataFrame(), path, df_summary=summary, df_history=summary)
        from openpyxl import load_workbook
        book = load_workbook(path)
        self.assertEqual(book.sheetnames[:2], ["Zusammenfassung", "Verlauf"])
        self.assertEqual(len(book["Zusammenfassung"]._charts), 1)
        self.assertTrue(book["Verlauf"].auto_filter.ref)

    def test_excel_verknuepft_die_filterbaren_horizonte_und_buendelt_die_details(self):
        from openpyxl import load_workbook
        from openpyxl.utils import get_column_letter
        summary = _analysis.build_summary_df(self._overview_rec(), products={"oak": "oak_log"})
        hour = summary.assign(**{"Farmaktivität": ["Anglerfisch angeln", "Eiche fällen"],
                                 "Farm-Schritte": [1, 1], "Gold/h 24 h": [None, 200_000],
                                 "24 h machbar": [None, "knapp"], "Absatzwarnung": ["", "Absatz knapp"]})
        day = hour.iloc[::-1].assign(Platz=[1, None])
        df = _analysis.build_single_step_df([_recipe("yew_log", "Woodcutting", 100, 8000)], MARKET, INFO)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "horizonte.xlsx")
            _analysis.export_excel(df, _pd.DataFrame(), path, df_summary=summary.head(1),
                                   df_history=summary, df_rank_hour=hour, df_rank_day=day)
            book = load_workbook(path)
            self.assertEqual(book.sheetnames[:3], ["Zusammenfassung", "Farmen 24 h", "Verlauf"])
            for sheet, target in (("Zusammenfassung", "Farmen 24 h"), ("Farmen 24 h", "Zusammenfassung")):
                ws = book[sheet]
                headers = {cell.value: cell.column_letter for cell in ws[2]}
                self.assertEqual(ws["C1"].hyperlink.location, f"'{target}'!A1")
                self.assertEqual(ws.freeze_panes, "C3")
                self.assertEqual(ws.auto_filter.ref, f"A2:{get_column_letter(ws.max_column)}4")
                self.assertEqual(headers["Farm-Schritte"], "C")
                self.assertEqual(headers["Netto-Gold/h (1 h)"], "D")
                self.assertEqual(headers["Ø Netto-Gold/h (24 h)"], "E")
                self.assertEqual(headers["Absatz über 24 h"], "H")
                self.assertEqual(headers["Absatzwarnung"], "I")
                self.assertEqual(ws["C3"].value, 1)
                self.assertFalse(ws.sheet_properties.outlinePr.summaryRight)
                for heading in ("Gebot", "Werkzeug-Bonus/h", "Lauf-ID"):
                    dim = ws.column_dimensions[headers[heading]]
                    self.assertTrue(dim.hidden)
                    self.assertEqual(dim.outlineLevel, 1)
                for heading in ("Absatzwarnung", "Mit Trank", "Produkt"):
                    self.assertTrue(ws.column_dimensions[headers[heading]].collapsed)
            self.assertEqual(book["Zusammenfassung"]["B3"].value, "Anglerfisch angeln")
            ws = book["Farmen 24 h"]
            self.assertEqual((ws["A3"].value, ws["B3"].value, ws["E3"].value,
                              ws["H3"].value), (1, "Eiche fällen", 200_000, "knapp"))
            self.assertEqual((ws["A4"].value, ws["B4"].value, ws["E4"].value),
                             (None, "Anglerfisch angeln", None))
            self.assertFalse(book["Zusammenfassung"]._charts[0].visible_cells_only)
            self.assertEqual(book["Verlauf"].max_row, len(summary) + 1)
            book.close()

    def test_lager_bonus_ist_mit_gegen_ohne_lager(self):
        """Eine Kette, die Erz schmilzt: mit Lager braucht sie weniger Erz, also
        weniger Minen-Zeit je Barren - der Unterschied steht als Lager-Bonus da."""
        ore = {"Name": "ore", "BaseTime": 10000, "ItemReward": 100, "ItemAmount": 1,
               "ExpReward": 0, "Costs": []}
        bar = {"Name": "x_bar", "BaseTime": 10000, "ItemReward": 201, "ItemAmount": 1,
               "ExpReward": 0, "Costs": [{"Item": 100, "Amount": 3}]}
        def chains(**kw):
            r = {100: normalize_recipe("Mining", ore, **kw),
                 201: normalize_recipe("Smithing", bar, **kw)}
            return _analysis.build_chain_df(r, MARKET, INFO, {})
        df = _analysis.add_storage_bonus(chains(), chains(without_storage=True))
        row = df.set_index("Item").loc["x_bar"]
        self.assertGreater(row[_analysis.STORAGE_COLUMN], 0)
        self.assertAlmostEqual(row[_analysis.STORAGE_COLUMN],
                               row["Gold/h (Eigenherstellung)"] - row[_analysis.NO_STORAGE_COLUMN])
        rec = _analysis.build_recommendation_df(df).set_index("Item")
        self.assertEqual(rec.loc["x_bar", "Lager-Bonus/h"], round(row[_analysis.STORAGE_COLUMN]))

    def test_werkzeug_bonus_ist_mit_gegen_ohne_werkzeuge(self):
        """Holzfaellen mit Mallet wirft Planken ab; ohne Werkzeuge nicht - die
        Differenz steht als Werkzeug-Bonus da und in der Empfehlung."""
        def chains(drops):
            log = _recipe("yew_log", "Woodcutting", 100, 8000)
            plank = _recipe("yew_plank", "Carpentry", 201, 6000, costs=[{"Item": 100, "Amount": 1}])
            if drops:
                pricing.attach_plank_drops([log, plank], chance=0.10)
            return _analysis.build_chain_df({100: log, 201: plank}, MARKET, INFO, {})
        df = _analysis.add_tools_bonus(chains(True), chains(False)).set_index("Item")
        bonus = df.loc["yew_log", _analysis.TOOLS_COLUMN]
        self.assertGreater(bonus, 0)
        self.assertAlmostEqual(bonus, df.loc["yew_log", "Nebenertrag/h"])
        rec = _analysis.build_recommendation_df(df.reset_index()).set_index("Item")
        self.assertEqual(rec.loc["yew_log", "Werkzeug-Bonus/h"], round(bonus))

    def test_empfehlung_zeigt_den_trank_bonus(self):
        recipes = {100: _recipe("yew_log", "Woodcutting", 100, 8000)}
        df_chain = _analysis.build_chain_df(recipes, MARKET, INFO, {})
        rec = _analysis.build_recommendation_df(df_chain).iloc[0]
        self.assertEqual(rec["Trank-Bonus/h"], round(df_chain.loc[0, "Trank-Bonus/h"]))
        self.assertEqual(rec["Gold/h"], round(df_chain.loc[0, "Revenue/h"]))

    def test_24h_test_verkauft_einen_ganzen_tag_durchs_buch(self):
        """chestnut am 02.12.2026: ein Kaeufer zu 152 g fuer gut 8 Stunden Produktion,
        darunter 90 g. Eine Stunde geht ganz zu 152 g weg, ein Tag nicht."""
        df_rec = self._recommendation([(1, "chestnut", "Woodcutting", 15048, "Spieler", 1.0,
                                        100.0, 150.48, 152, 1.0, None)])
        df_chain = self._chain_frame({"Item": ["chestnut"], "ItemID": [1], "Stück/h": [100.0],
                                      "RawMaterialCost/h": [0.0], "Nebenertrag/h": [0.0]})
        book = {"highestBuyPricesWithVolume": [{"key": 152, "value": 800},
                                               {"key": 90, "value": 100_000}],
                cfg.COMPREHENSIVE_VOLUME_FIELD: 1200}
        row = self._measure(df_rec, df_chain, lambda item_id: book).loc[0]
        now = 100 * 152 * 0.99
        day = (800 * 152 + 1600 * 90) * 0.99 / 24
        self.assertEqual(row["Gold/h realistisch"], round(now))
        self.assertEqual(row["Gold/h über 24 h"], round(day))
        self.assertEqual(row["24 h machbar"], "knapp")              # 73 % vom Stundenwert
        self.assertAlmostEqual(row["24 h vom Tageshandel"], 2400 / 1200)

    def test_roher_fisch_ohne_gekochte_zeile_traegt_die_xp_seines_anteils(self):
        """Steht der rohe Fisch allein (der gekochte ist unverkaeuflich), kommt nur
        der Rest des Fangs roh an - je rohem Stueck faellt die XP eines ganzen
        Fangs auf weniger Stueck. Mit der Rezeptmenge stand dort die Haelfte."""
        recipes = {200: _recipe("tuna", "Fishing", 200, 9000, xp=10.0),
                   500: _recipe("gebunden", "Cooking", 500, 3000,
                                costs=[{"Item": 200, "Amount": 1}])}
        df = _analysis.build_chain_df(recipes, MARKET, INFO, {200: 500})
        row = df[df["Item"] == "tuna"].iloc[0]
        share = 1.0 - _analysis.AUTO_COOK_CHANCE
        self.assertAlmostEqual(row["XP_letzter_Schritt_pro_Stück"],
                               recipes[200]["xp"] / (recipes[200]["item_amount"] * share))

    def test_fehlt_das_buch_des_nebenprodukts_gibt_es_keine_messung(self):
        df_rec, df_chain, books = self._piranha()
        del books[7]
        self.assertTrue(self._measure(df_rec, df_chain, books.get).empty)

    def test_gebote_unter_dem_npc_werden_nicht_bedient(self):
        """Wer an den NPC unbegrenzt fuer 6 g verkaufen kann, verkauft nicht ins Gebot
        zu 5 g - hier lief der Verkauf frueher in jedes Gebot hinein."""
        revenue = _analysis._book_revenue([(10, 100), (5, 1000)], 500, 6.0)
        self.assertAlmostEqual(revenue, 100 * 10 * 0.99 + 400 * 6.0)

    def test_preis_ueber_24h_ist_der_mittlere_stueckpreis_brutto(self):
        """Titanium bar: 141.396 zu 3.350, dann 30.000 zu 3.000 - ein Tag mit
        200.000 Stueck verkauft den Rest an den NPC. Brutto, wie Gebot und Schnitte."""
        levels = [(3350, 141396), (3000, 30000)]
        price = _analysis._day_price(levels, 200000, 500.0)
        expected = (141396 * 3350 + 30000 * 3000 + 28604 * 500) / 200000
        self.assertAlmostEqual(price["avg"], expected)
        # Die Spanne: bestes Gebot bis NPC, denn es bleibt ein Rest fuer ihn.
        self.assertEqual((price["low"], price["high"]), (500.0, 3350))
        # Reicht das zweite Gebot, ist es das untere Ende.
        middle = _analysis._day_price(levels, 150000, 500.0)
        self.assertEqual((middle["low"], middle["high"]), (3000, 3350))
        # Passt der Tag ins oberste Gebot, ist der Preis das Gebot - ohne Spanne.
        top = _analysis._day_price(levels, 1000, 500.0)
        self.assertEqual((top["avg"], top["low"], top["high"]), (3350, 3350, 3350))
        day = _analysis._measure_production({"Stück/h": 1000 / 24}, 1, None, levels, 500.0,
                                            False, ())
        self.assertAlmostEqual(day["price"]["avg"], 3350)
        npc = _analysis._measure_production({"Stück/h": 10}, 1, None, [], 500.0, True, ())
        self.assertEqual(npc["price"]["low"], 500.0)
        self.assertEqual(_analysis._day_price_cells(None)["Tiefster Preis über 24 h"], None)

    def test_roher_fisch_steht_nicht_doppelt_in_den_ketten(self):
        """Mit Auto-Cook sind roh und gekocht derselbe Fischzug - eine Zeile, beim
        gekochten Fisch, samt rohem Rest."""
        recipes = {100: _recipe("yew_log", "Woodcutting", 100, 8000),
                   200: _recipe("tuna", "Fishing", 200, 9000),
                   201: _recipe("cooked_tuna", "Cooking", 201, 3000,
                                costs=[{"Item": 200, "Amount": 1}])}
        df = _analysis.build_chain_df(recipes, MARKET, INFO, {200: 201})
        self.assertEqual(sorted(df["Item"]), ["cooked_tuna", "yew_log"])

    def test_lampenkohle_vergleicht_beide_wege_im_selben_buch(self):
        """Das hohe Kohlegebot gilt einmal nur für ein Stück, einmal für die ganze Stunde."""
        coal = dict(_recipe("coal_ore", "Mining", 31, 7500), level=30)
        ore = dict(_recipe("titanium_ore", "Mining", 42, 35000), level=85)
        bar = _recipe("titanium_bar", "Smithing", 46, 30000,
                      costs=[{"Item": 42, "Amount": 3}, {"Item": 31, "Amount": 9}])
        recipes = [coal, ore, bar]
        pricing.attach_coal_drops(recipes)
        by_output = {r["item_id"]: r for r in recipes}
        variants = dict.fromkeys(("best", "worst", "plain", "no_storage", "no_tools"), by_output)
        info = {i: {"name": r["name"], "base_value": 1} for i, r in by_output.items()}
        market = {i: dict(buy=p, buyVol=1000, sell=0, sellVol=0, avg=p)
                  for i, p in ((31, 250), (42, 600), (46, 3391))}
        for volume in (1, 1000, None):
            books = {i: {"highestBuyPricesWithVolume": [dict(key=m["buy"], value=volume if i == 31 else 1000)]}
                     for i, m in market.items() if i != 31 or volume is not None}
            with (self.subTest(volume=volume), patch.object(_analysis, "fetch_orderbook_depth", books.get)):
                chain = _analysis.build_chain_variants(variants, market, info, {})
                row = chain.set_index("ItemID").loc[46]
                self.assertEqual(bool(row["_side_items"]), volume != 1)
                if volume is not None:
                    reason, _ = _analysis.build_reason_df(_analysis.build_recommendation_df(chain), chain)
                    plan = planner.snapshot(recipes, market, info, {}, books, {})
                    planned = max(r["gold"] for r in planner.rank(plan)["rows"] if r["id"] == 46)
                    self.assertEqual(reason.set_index("ItemID").loc[46, "Gold/h realistisch"], round(planned))

    def _fish_routes(self, books, basis="instant", measure=True):
        """Ein Fisch, zwei Wege: die gewaehlte Kette und was der Farmplaner sagt."""
        recipes = [_recipe("tuna", "Fishing", 200, 9000),
                   _recipe("cooked_tuna", "Cooking", 201, 3000, costs=[{"Item": 200, "Amount": 1}])]
        by_output = {r["item_id"]: r for r in recipes}
        variants = dict.fromkeys(("best", "worst", "plain", "no_storage", "no_tools"), by_output)
        depths = {i: {"itemId": i, "highestBuyPricesWithVolume":
                      [{"key": p, "value": q} for p, q in book]} for i, book in books.items()}
        market = {i: {"buy": book[0][0], "buyVol": book[0][1], "sell": 0, "sellVol": 0, "avg": 0}
                  for i, book in ((200, [(150, 10)]), (201, [(300, 10 ** 6)]))}
        with (patch.object(_analysis, "fetch_orderbook_depth", depths.get),
              patch.object(_analysis, "RANKING_BASIS", basis),
              patch.object(_analysis, "SHOW_REASON_ANALYSIS", measure), patch("builtins.print")):
            both = [_analysis.build_chain_variants(variants, market, INFO, {200: 201}, cook)
                    for cook in (False, True)]
            df = _analysis.choose_fish_routes(*both)
            reason, _ = _analysis.build_reason_df(_analysis.build_recommendation_df(df), df)
        plan = planner.snapshot(recipes, market, INFO, {200: 201}, depths, {})
        rows = planner.rank(json.loads(json.dumps(plan)))["rows"]
        planned = max(r["gold"] for r in rows if r["id"] == 201 and not r["buy"])
        self.assertEqual(list(df["Item"]), ["cooked_tuna"])
        return df.iloc[0], reason, planned

    def test_fisch_nimmt_den_besseren_weg_wie_der_farmplaner(self):
        """Am 25.12.2026 stand cooked_pufferfish mit 259.109 in der Rangliste und mit
        270.222 im Farmplaner: nur der pruefte, den rohen Rest selbst zu kochen."""
        for raw_price, cooks in ((40, True), (250, False)):
            row, reason, planned = self._fish_routes({200: [(raw_price, 10 ** 6)],
                                                      201: [(300, 10 ** 6)]})
            self.assertEqual(row["_cook_rest"], cooks, raw_price)
            self.assertAlmostEqual(reason.loc[0, "Gold/h realistisch"], planned, delta=1)
            self.assertEqual(row["FinalSkill"], "Cooking" if cooks else "Fishing")
            self.assertEqual(row["Farm-Schritte"], 2 if cooks else 1)

    def test_fischweg_entscheidet_das_buch_nicht_der_bestpreis(self):
        """Roh zu 250 g, aber nur fuer zehn Stueck - darunter 40 g."""
        row, reason, planned = self._fish_routes({200: [(250, 10), (40, 10 ** 6)],
                                                  201: [(300, 10 ** 6)]})
        self.assertTrue(row["_cook_rest"])
        self.assertAlmostEqual(reason.loc[0, "Gold/h realistisch"], planned, delta=1)

    def test_fischweg_ohne_buch_vergleicht_papier_mit_papier(self):
        """Fehlt das Buch des rohen Fischs, traegt nur ein Weg eine Messung."""
        for measure in (True, False):
            row, _, _ = self._fish_routes({201: [(1, 10 ** 6)]}, measure=measure)
            self.assertFalse(row["_cook_rest"])      # Papier: 150 g roh schlaegt das Kochen

    def test_historie_traegt_schnitt_und_angebotsmenge(self):
        """`avg` und `ask_vol` standen in history_rows() fest auf leer - in den
        ersten 17 Laeufen (bis 04.10.2026) war der gehandelte Schnitt nie
        gespeichert. Gemessen wird bis in die Datenbank: die Kette muss die Werte
        tragen UND die Historie sie schreiben."""
        recipes = {100: _recipe("yew_log", "Woodcutting", 100, 8000),
                   400: _recipe("billig", "Woodcutting", 400, 8000)}
        market = {**MARKET, 400: dict(MARKET[400], avg=0)}
        df = _analysis.build_chain_df(recipes, market, INFO, {})
        conn = history.open_db(":memory:")
        try:
            with history.run_ctx(conn) as run_id:
                history.write_items(conn, run_id, _analysis.history_rows(df, _pd.DataFrame(), _pd.DataFrame()))
            stored = {z["item"]: z for z in
                      conn.execute("SELECT item, avg, ask_vol FROM items").fetchall()}
        finally:
            conn.close()
        self.assertEqual(stored["yew_log"]["avg"], 78)
        self.assertEqual(stored["yew_log"]["ask_vol"], 5000)
        # Ohne Handel kein Schnitt - leer, nicht 0.
        self.assertIsNone(stored["billig"]["avg"])

    def _ritual_run(self, game):
        from contextlib import redirect_stdout
        from io import StringIO
        books = {1: _ritual_book([(100, 1_000)]), 2: _ritual_book([(7_045, 9)], 7_000)}
        market = {1: {"avg": 100, "sell": 100}, 2: {"avg": 7_000, "sell": 7_045}}
        said = StringIO()
        with (redirect_stdout(said), patch.object(_analysis, "preload_orderbooks"),
              patch.object(_analysis, "fetch_orderbook_depth", side_effect=books.get)):
            power = _analysis.build_ritual_power(game, market)
            _analysis.print_ritual_power(power)
        return power, said.getvalue()

    def test_ritual_power_steht_in_excel_und_studio_datei(self):
        from openpyxl import load_workbook
        power, said = self._ritual_run(RITUAL_GAME)
        self.assertIn("enchanted_robe", said)
        df = _analysis.build_single_step_df([_recipe("yew_log", "Woodcutting", 100, 8000)], MARKET, INFO)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "ritual.xlsx")
            _analysis.export_excel(df, _pd.DataFrame(), path, ritual_power=power)
            book = load_workbook(path)
            self.assertNotEqual(book["Ritual_Power"].sheet_properties.tabColor.rgb,
                                book["Rohdaten"].sheet_properties.tabColor.rgb)
            rows = list(book["Ritual_Power"].iter_rows(values_only=True))
            first = dict(zip(rows[0], rows[1]))
            self.assertEqual((first["Item"], first["RP pro Stück"]), ("enchanted_robe", 139))
            self.assertAlmostEqual(first["RP/Gold sofort"], 139 / 100)
            self.assertEqual((first["Kaufgebot"], first["NPC zahlt"]), (100, 95))
            self.assertLess(rows[0].index("RP/Gold sofort"), rows[0].index("RP/Gold Kaufgebot"))
            bought = [row[:2] + row[4:6] for row in book["Ritual_Einkauf"].iter_rows(min_row=2, values_only=True)]
            self.assertEqual(bought, [("klein", 1_390, "enchanted_robe", 10),
                                      ("gross", 40_000, "enchanted_robe", 288)])
            book.close()
            target = os.path.join(folder, "zusammenfassung.json")
            summary = _analysis.build_summary_df(self._overview_rec())
            game = self._wood_game()
            info = _analysis.build_item_info_map(game)
            report = planner.snapshot(_analysis.prepare_recipes(game["Tasks"], info), MARKET, info, {},
                                      {100: OAK_BOOK}, {})
            _analysis.export_summary_json(summary, summary, target, ritual_power=power, planner_data=report)
            result = planner.query(dict(action="purchase", counts={"klein": 1}), Path(folder))
            self.assertEqual(result["result"]["buy"][0]["pieces"], 10)
            planner.query(dict(action="ritual_farm", hours=1), Path(folder))
            rows = planner.query(dict(action="rank", hours=1, mode="instant"), Path(folder))["rows"]
            self.assertIn("oak_log", [r["name"] for r in rows])
            data = json.loads(Path(target).read_text(encoding="utf-8"))
        self.assertEqual(data["ritual"], power)

    def test_ohne_kurve_faellt_nur_ritual_power_weg(self):
        """Ein Spiel-Update darf den Lauf nicht beenden - aber auch nicht still kuerzen."""
        power, said = self._ritual_run({**RITUAL_GAME, "SharedSettings": {}})
        self.assertEqual(power, {})
        self.assertIn("RitualPowerCurveSettings", said)

    def test_chart_zeichnet_keine_ausreisser(self):
        """Das Oak-Angebot zu 464.650 g stand als 1,56 Mrd. Gold/h im Chart."""
        self.assertEqual(_analysis.price_points_from_depth(OAK_BOOK),
                         [None, 27, 52, 91, 95, 120, 128, None, None, None])


@unittest.skipUnless(_analysis, "pandas/requests/openpyxl fehlen - Lauf-Vergleich uebersprungen")
class RunSanityTest(unittest.TestCase):
    """Restliche Lücke: der Vergleich mit dem letzten Lauf (`sanity_check_run_stats`)."""

    def test_struktur_darf_nur_wachsen_und_markt_nur_maessig_fallen(self):
        check = _analysis.sanity_check_run_stats
        self.assertEqual(check({"tasks_count": 1}, None), [])
        previous = {"tasks_count": 100, "recipes_count": 50, "market_map_count": 200,
                    "rohdaten_count": 0, "realistic_count": 10}
        same = check(dict(previous), previous)
        self.assertEqual(same, [])
        current = dict(previous, tasks_count=99, recipes_count=60,
                       market_map_count=139, rohdaten_count=5, realistic_count=7)
        warnings_found = check(current, previous)
        self.assertEqual(len(warnings_found), 2)
        self.assertIn("'tasks_count'", warnings_found[0])
        self.assertIn("'market_map_count'", warnings_found[1])
        # Genau an der Schwelle (30 %) ist es noch keine Warnung; ein fehlender Wert auch nicht.
        self.assertEqual(check(dict(previous, market_map_count=140, tasks_count=None), previous), [])

    def _history(self):
        folder = tempfile.mkdtemp()
        return os.path.join(folder, "run_stats_history.json")

    def _load(self, path):
        # Ein Wurf ist hier der Fehler, um den es geht — er soll rot werden,
        # nicht als Absturz des Tests durchgehen.
        try:
            return _analysis.load_run_stats_history(path)
        except Exception as error:                        # noqa: BLE001
            self.fail(f"Laden warf {type(error).__name__}: {error}")

    def test_verlauf_wird_auf_sein_limit_gekuerzt_und_behaelt_die_neuesten(self):
        path = self._history()
        with patch.object(_analysis, "RUN_STATS_HISTORY_LIMIT", 3):
            for number in range(1, 6):
                _analysis.save_run_stats({"lauf": number}, path)
        self.assertEqual(self._load(path), [{"lauf": 3}, {"lauf": 4}, {"lauf": 5}])
        self.assertEqual(_analysis.load_last_run_stats(path), {"lauf": 5})

    def test_fehlende_kaputte_oder_fremde_verlaufsdatei_ist_ein_leerer_verlauf(self):
        path = self._history()
        self.assertEqual(self._load(path), [])
        self.assertIsNone(_analysis.load_last_run_stats(path))
        for content in ('[{"lauf": 1}, {"lau', '{"lauf": 1}', '"text"', ''):
            with self.subTest(content=content):
                Path(path).write_text(content, encoding="utf-8")
                self.assertEqual(self._load(path), [])
        Path(path).write_text('[{"lauf": 1}, 7, "x", null, [2], {"lauf": 2}]', encoding="utf-8")
        self.assertEqual(self._load(path), [{"lauf": 1}, {"lauf": 2}])
        # Speichern über einer kaputten Datei fängt neu an, statt zu werfen.
        Path(path).write_text("{kaputt", encoding="utf-8")
        try:
            _analysis.save_run_stats({"lauf": 3}, path)
        except Exception as error:                        # noqa: BLE001
            self.fail(f"Speichern warf {type(error).__name__}: {error}")
        self.assertEqual(self._load(path), [{"lauf": 3}])

    def test_verlauf_liefert_nach_dem_speichern_dieselben_werte(self):
        path = self._history()
        first = {"zeit": "2026-12-19T10:00:00", "tasks_count": 1006, "anteil": 0.335,
                 "items": ["Oak Log", "Höllenfeuer"], "leer": None, "an": True}
        second = dict(first, tasks_count=1007, anteil=-1.5e-9, items=[])
        _analysis.save_run_stats(first, path)
        _analysis.save_run_stats(second, path)
        self.assertEqual(self._load(path), [first, second])
        self.assertEqual(_analysis.load_last_run_stats(path), second)


if __name__ == "__main__":
    unittest.main()
