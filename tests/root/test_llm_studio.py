"""Erkennung, Referenzbilder, Vorwärmen und prozessübergreifende LLM-Statistik."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import chdir
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from test_support import install_platform_stubs

install_platform_stubs()

from autoclicker import llm_stats, llm_vision as vision
from autoclicker.catalog import Catalog, _catalog_from_dict
from autoclicker.config import AppConfig
from autoclicker.editors.sequence_studio.scan_learning import _autoname_ask
from autoclicker.item_references import build_references, compare
from autoclicker.models import ItemProfile

try:
    from PIL import Image, ImageDraw
except ImportError:
    Image = ImageDraw = None


def inventory():
    return Catalog({"Platinum Boots": {"kategorie": "Stiefel", "wert": 30},
                    "Iron Boots": {"kategorie": "Stiefel", "wert": 15},
                    "Platinum Gloves": {"kategorie": "Handschuhe", "wert": 10},
                    "Royal Cape": {"kategorie": "Umhang", "wert": 20}})


class LlmStudioTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.cfg = AppConfig(llm_enabled=True)
        self.catalog = inventory()

    def stats(self):
        return llm_stats.read(self.cfg.llm_provider, self.cfg.llm_model)

    def test_deutsche_namen_verweisen_auf_dasselbe_item(self):
        self.assertEqual(self.catalog.match("PLATIN-STIEFEL"), "Platinum Boots")
        self.assertEqual(self.catalog.value("Eisenstiefel"), 15)
        self.assertEqual(self.catalog.category("Königlicher Umhang"), "Umhang")
        self.assertEqual(self.catalog.german_name("Royal Cape"), "Königlicher Umhang")
        self.assertEqual(len(self.catalog.names()), 4)
        self.assertIsNone(self.catalog.match("Göttlicher Bogen"))

    def test_doppelte_uebersetzung_bleibt_offen_und_originalname_gewinnt(self):
        catalog = _catalog_from_dict({"items": {
            "A": {"de": "Doppelt", "aliases": ["Erste", "B"]},
            "B": {"de": "Doppelt", "aliases": ["Zweite", None]}}})
        self.assertIsNone(catalog.match("Doppelt"))
        self.assertEqual(catalog.match("B"), "B")
        self.assertEqual(catalog.match("Erste"), "A")
        self.assertIsNone(catalog.german_name("B"))

    def _ask(self, answers, **kwargs):
        with patch.object(vision, "analyze_image", side_effect=answers) as query:
            result = vision.suggest_item_name_with_reason(
                object(), candidates=self.catalog.names(), catalog=self.catalog, two_stage=True, **kwargs)
        return result, query.call_args_list

    def test_zweite_frage_sieht_nur_die_erkannte_art(self):
        result, calls = self._ask([(True, "Boots", 1), (True, "Platin Stiefel", 1)])
        self.assertEqual(result, ("Platinum Boots", ""))
        self.assertIn("CATEGORIES", calls[0].kwargs["system_prompt"])
        prompt = calls[1].kwargs["system_prompt"]
        self.assertIn("Iron Boots", prompt)
        self.assertNotIn("Platinum Gloves", prompt)
        self.assertNotIn("Royal Cape", prompt)
        self.assertTrue(all(not step.kwargs["reasoning"] for step in calls))
        self.assertEqual(self.stats()["checks"], 1)
        self.assertEqual(self.stats()["recognized"], 1)

    def test_falsche_art_und_unbekanntes_ergebnis_uebernehmen_keinen_namen(self):
        result, _ = self._ask([(True, "Stiefel", 1), (True, "Royal Cape", 1)])
        self.assertEqual(result, (None, ""))
        result, calls = self._ask([(True, "UNKNOWN", 1), (True, "Royal Cape", 1)])
        self.assertIsNone(result[0])
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.stats()["recognized"], 0)

    def test_freie_benennung_reicht_die_art_an_die_zweite_frage_weiter(self):
        with patch.object(vision, "analyze_image", side_effect=[
                (True, "Mantel", 1), (True, "Dunkler Mantel", 1)]) as query:
            name, reason = _autoname_ask({"config": self.cfg, "selection": None}, object())
        self.assertEqual((name, reason), ("Dunkler Mantel", ""))
        self.assertIn("Mantel", query.call_args.kwargs["prompt"])

    def test_option_fuer_bisherige_benennung(self):
        self.cfg.llm_two_stage = False
        with patch.object(vision, "analyze_image", return_value=(True, "Handschuhe", 1)) as query:
            result = _autoname_ask({"config": self.cfg, "selection": None}, object())
        self.assertEqual(result, ("Handschuhe", ""))
        self.assertEqual(query.call_count, 1)

    def test_zwei_http_anfragen_ein_ergebnis_und_tokenverbrauch(self):
        self.enterContext(patch.object(vision, "_image_to_base64", return_value="AA=="))
        self.enterContext(patch.object(vision, "_debug_on", return_value=False))
        def response(text):
            return {"usage": {"total_tokens": 87}, "choices": [{"message": {"content": text}}]}
        with patch.object(vision, "_post_json", side_effect=[response("Boots"), response("Iron Boots")]):
            result = _autoname_ask({"config": self.cfg, "selection": self.catalog.names(),
                                    "catalog": self.catalog}, object())
        self.assertEqual(result[0], "Iron Boots")
        stats = self.stats()
        self.assertEqual((stats["requests"], stats["tokens"], stats["checks"]), (2, 174, 1))
        self.assertEqual(stats["rate"], 100)

    def test_timeout_aufwaermen_und_ollama_zahlen_getrennt(self):
        llm_stats.request("ollama", "m", 100, {"eval_count": 5, "prompt_eval_count": 22}, warmup=True)
        llm_stats.request("ollama", "m", 900, timeout=True)
        self.assertEqual(self.stats()["requests"], 0)
        stats = llm_stats.read("ollama", "m")
        self.assertEqual((stats["warmups"], stats["timeouts"], stats["errors"]), (1, 1, 1))
        self.assertEqual((stats["average_ms"], stats["tokens"], stats["reported"]), (500, 27, 1))
        self.assertIsNone(stats["rate"])

    def test_statistik_verliert_keine_parallelen_aufrufe(self):
        # Ohne Wartefrist, damit eine schnelle Platte den Fehler nicht verdeckt.
        connect = llm_stats.sqlite3.connect
        self.enterContext(patch.object(llm_stats.sqlite3, "connect",
                                       side_effect=lambda path, timeout: connect(path, timeout=0)))
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(lambda i: llm_stats.detection("lmstudio", "probe", i % 2), range(20)))
        stats = llm_stats.read("lmstudio", "probe")
        self.assertEqual((stats["checks"], stats["rate"]), (20, 50))

    def test_defekte_statistik_darf_erkennung_nicht_abbrechen(self):
        Path("logs").write_text("kein Ordner", encoding="utf-8")
        llm_stats.request("lmstudio", "probe", 40, timeout=True)
        result, _ = self._ask([(True, "Boots", 1), (True, "Iron Boots", 1)])
        self.assertEqual(result, ("Iron Boots", ""))

    @unittest.skipUnless(Image, "Pillow fehlt")
    def test_vorwaermen_ist_optional_und_blockiert_den_start_nicht(self):
        self.assertFalse(self.cfg.llm_reasoning)
        self.assertIsNone(vision.start_warmup(self.cfg))
        self.cfg.llm_warmup = True
        self.cfg.llm_enabled = False
        self.assertIsNone(vision.start_warmup(self.cfg))
        self.cfg.llm_enabled = True
        entered, release = threading.Event(), threading.Event()

        def answer(img, **kwargs):
            entered.set()
            release.wait(3)
            return True, "OK", 123

        with patch.object(vision, "analyze_image", side_effect=answer) as ask:
            thread = vision.start_warmup(self.cfg)
            try:
                self.assertTrue(entered.wait(2))
                self.assertTrue(thread.is_alive())
                self.assertTrue(ask.call_args.kwargs["warmup"])
                self.assertEqual(ask.call_args.args[0].getcolors(), [(4096, (255, 255, 255))])
            finally:
                release.set()
                thread.join(3)
            self.assertFalse(thread.is_alive())


@unittest.skipUnless(Image, "Pillow fehlt")
class ReferenceTest(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.catalog = inventory()
        self.items = [ItemProfile("Platin Stiefel", template="a.png"),
                      ItemProfile("Eisen Stiefel", template="b.png"),
                      ItemProfile("Platin Handschuhe", template="c.png")]
        for item, colour in zip(self.items, ["#93c9df", "#969696", "#9bcee8"]):
            img = Image.new("RGBA", (32, 32))
            draw = ImageDraw.Draw(img)
            draw.rectangle((4, 2, 14, 26), fill=colour)
            if item.template == "c.png":
                draw.rectangle((4, 2, 28, 12), fill=colour)
            else:
                draw.rectangle((4, 19, 29, 26), fill=colour)
            img.save(self.folder / item.template)
        self.refs = build_references(self.items, self.folder, self.catalog)
        with Image.open(self.folder / "a.png") as img:
            self.image = img.copy()

    def test_form_und_farbe_anderen_ausruestungsteils_ohne_eigene_vorlage(self):
        exact, hint = compare(self.image, self.refs, self.items[0], self.catalog)
        self.assertIsNone(exact)
        self.assertEqual(hint["variant"], "Platinum Boots")
        with patch.object(vision, "analyze_image", return_value=(True, "Boots", 1)) as ask, \
                patch.object(llm_stats, "DB", self.folder / "test.db"):
            name, _ = vision.suggest_item_name_with_reason(
                self.image, candidates=self.catalog.names(), two_stage=True,
                catalog=self.catalog, reference=hint)
            self.assertEqual(name, "Platinum Boots")
            self.assertEqual(ask.call_count, 1)

    def test_eindeutige_referenz_ohne_modell_und_kein_selbsttreffer(self):
        run = dict(config=AppConfig(), catalog=self.catalog, references=self.refs, hits=0)
        other = ItemProfile("Auto Slot 1", template="neu.png")
        with patch.object(vision, "analyze_image") as ask, patch.object(llm_stats, "DB", self.folder / "t.db"):
            self.assertEqual(_autoname_ask(run, self.image, other), ("Platin Stiefel", ""))
            ask.assert_not_called()
        self.assertEqual(run["hits"], 1)
        self.assertIsNone(compare(self.image, self.refs[:1], self.items[0], self.catalog)[0])
        other.name = "Platinum Boots"
        self.assertEqual(compare(self.image, self.refs[:1], other, self.catalog), (None, {}))
        other.name = "Auto Slot 1"
        other.template = "a.png"
        self.assertIsNone(compare(self.image, self.refs[:1], other, self.catalog)[0])

    def test_mehrdeutige_und_leere_bilder_nicht_automatisch_uebernehmen(self):
        other = ItemProfile("Auto Slot 1", template="neu.png")
        collision = [self.refs[0], ("Eisen Stiefel", "b.png", self.refs[0][2])]
        self.assertEqual(compare(self.image, collision, other, self.catalog), (None, {}))
        self.assertEqual(compare(Image.new("RGBA", (8, 8)), self.refs, other, self.catalog), (None, {}))
