"""Die Marktanalyse und das eigenständige Werkzeug liefern denselben Item-Katalog."""

from contextlib import chdir, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_support import install_platform_stubs

install_platform_stubs()

from autoclicker import catalog
from autoclicker.editors.sequence_studio.bridge_services import BridgeServicesMixin
from market_analysis import item_catalog
from tools import catalog as standalone


class MarketCatalogTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.log = self.enterContext(redirect_stdout(io.StringIO()))
        self.output = Path("market_analysis/output")
        self.file = self.output / "catalog.json"
        self.game = {
            "Items": {"Items": [
                {"Name": "iron_boots", "BaseValue": 45, "EquipmentSlot": 1, "CanNotBeTraded": True},
                {"Name": "godlike_bow", "EquipmentSlot": 7, "BaseValue": 150},
                {"Name": "oak_log", "BaseValue": 3},
            ]},
            "Raids": [{"MonsterName": "black_dragon"}, {"BossNameLocalizationKey": "kraken"}],
            "Tasks": {"Combat": [{"EnemyName": "orc"}, {"EnemyName": "orc"}]},
        }

    def export(self):
        item_catalog.export_item_catalog(self.game, self.output)

    def local(self, source="_quelle", when="2020-01-01T00:00:00Z"):
        path = Path("katalog.json")
        path.write_text(json.dumps({source: standalone.GAME_URL, "_erzeugt": when, "items": {
            "Iron Boots": {"kategorie": "Alt", "wert": 1, "de": "Eisentreter", "aliases": ["Schuhe"]},
            "Eigener Name": {"wert": 12, "kategorie": "Handarbeit"},
        }}), encoding="utf-8")
        return str(path)

    def test_identisch_mit_einzelabruf_ohne_zweiten_request(self):
        self.game["Items"]["Items"].extend(
            {"Name": f"test_item_{slot}", "EquipmentSlot": slot} for slot in range(17))
        with patch("urllib.request.urlopen", side_effect=AssertionError("zweiter Abruf")):
            self.export()
        actual = json.loads(self.file.read_text(encoding="utf-8"))
        expected = standalone.build_catalog(self.game)
        for key in ("_source", "items", "gegner"):
            self.assertEqual(actual[key], expected[key])
        self.assertIn("Iron Boots", actual["items"])
        self.assertEqual(self.file, Path(catalog.MARKET_CATALOG))

    def test_deutscher_itemname_findet_seinen_marktwert(self):
        """Der Bericht nannte 69 Gold für 14 Stunden: kein deutscher Name traf die Tabelle."""
        from autoclicker.runtime.item_scan import market_key, market_value
        self.export()
        known, values = catalog.load_catalog(""), {market_key("iron_boots"): 45.0}
        self.assertEqual(market_value(values, "Eisenstiefel", known), 45.0)
        self.assertEqual(market_value(values, "Eisenstiefel 2", known), 45.0)
        self.assertIsNone(market_value(values, "Eisenstiefel"))
        self.assertIsNone(market_value(values, "Unbekannt", known))

    def test_deutsch_benannte_treffer_werden_nach_marktwert_geklickt(self):
        """Die Wertetabelle lag da, entschieden hat still weiter die getippte Zahl."""
        from dataclasses import replace
        from autoclicker.models import AutoClickerState, ItemProfile, ItemSlot, SCAN_MODE_ALL
        from autoclicker.runtime.item_scan import _filter_scan_results
        self.export()
        bow = catalog.load_catalog("").german_name("Godlike Bow")
        self.assertNotEqual(bow, "Godlike Bow")
        Path("werte.json").write_text('{"iron_boots": 45, "godlike_bow": 150}', encoding="utf-8")
        state = AutoClickerState()
        state.config = replace(state.config, scan_market_value_file="werte.json", scan_catalog_file="")
        found = [(ItemSlot(f"S{rank}", (0, 0, 8, 8), (rank, 0)),
                  ItemProfile(name, category="Beute", priority=rank), rank)
                 for rank, name in enumerate(("Eisenstiefel", bow), start=1)]
        hits = _filter_scan_results(state, found, SCAN_MODE_ALL, False)
        self.assertEqual([(item.name, value) for _pos, item, value in hits], [(bow, -150.0)])

    def test_ohne_pfadeintrag_erscheint_der_katalog_nach_dem_marktlauf(self):
        self.assertFalse(catalog.load_catalog(""))
        self.export()
        result = catalog.load_catalog("")
        self.assertEqual(result.category("Eisenstiefel"), "Stiefel")
        self.assertEqual(result.value("Godlike Bow"), 150)
        self.assertEqual(result.category("Oak Log"), "Log")
        state = BridgeServicesMixin._catalog_state("")
        self.assertIn("3 Items", state)
        self.assertIn("3 Gegner", state)
        self.assertIn("Marktanalyse", state)

    def test_neuerer_export_ergaenzt_den_bestand_ohne_eigene_daten_zu_aendern(self):
        for source in ("_quelle", "_source"):
            with self.subTest(source=source):
                path = self.local(source)
                before = Path(path).read_bytes()
                self.export()
                result = catalog.load_catalog(path)
                self.assertEqual(result.value("Eisentreter"), 45)
                self.assertEqual(result.category("Schuhe"), "Stiefel")
                self.assertEqual(result.value("Eigener Name"), 12)
                self.assertEqual(result.value("Godlike Bow"), 150)
                self.assertIn("4 Items", BridgeServicesMixin._catalog_state(path))
                self.assertEqual(Path(path).read_bytes(), before)

    def test_neuerer_manueller_abruf_und_andere_spiele_bleiben_eigenstaendig(self):
        self.export()
        Path("anderes.json").write_text('{"items":{"Iron Boots":{"wert":1}}}', encoding="utf-8")
        for path in (self.local(when="2099-12-01T00:00:00Z"), "anderes.json"):
            self.assertEqual(catalog.load_catalog(path).value("Iron Boots"), 1)
            self.assertIsNone(catalog.load_catalog(path).match("Oak Log"))
            self.assertNotIn("Marktanalyse", BridgeServicesMixin._catalog_state(path))

    def test_cache_folgt_beiden_dateien_und_uebersteht_kaputte_marktdaten(self):
        path = self.local()
        self.assertEqual(catalog.load_catalog(path).value("Schuhe"), 1)
        self.export()
        updated = catalog.load_catalog(path)
        self.assertIs(catalog.load_catalog(path), updated)
        self.assertEqual(updated.value("Schuhe"), 45)
        self.game["Items"]["Items"][0]["BaseValue"] = 46
        self.export()
        self.assertEqual(catalog.load_catalog(path).value("Schuhe"), 46)
        self.file.write_text("{halb", encoding="utf-8")
        with self.assertLogs("autoclicker", level="WARNING"):
            self.assertEqual(catalog.load_catalog(path).value("Schuhe"), 1)

    def test_leer_fehlerhaft_oder_gesperrt_erhaelt_den_letzten_guten_stand(self):
        self.export()
        old = self.file.read_bytes()
        for entries in ([], None, [{}], [42], [{"Name": "broken", "BaseValue": float("nan")}]):
            item_catalog.export_item_catalog({"Items": {"Items": entries}}, self.output)
            self.assertEqual(self.file.read_bytes(), old)
        with patch("os.replace", side_effect=PermissionError("gesperrt")):
            self.export()
        self.assertTrue(self.file.is_file(), "Der letzte lesbare Katalog muss erhalten bleiben.")
        self.assertEqual(self.file.read_bytes(), old)
        self.assertEqual(list(self.output.iterdir()), [self.file])
        self.assertIn("gesperrt", self.log.getvalue())
