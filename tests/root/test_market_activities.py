"""Die Schritte einer Farmkette entsprechen den Tätigkeiten, die man im Spiel startet."""

from importlib.util import find_spec
import unittest
from unittest.mock import patch

from market_analysis import pricing
from market_analysis.activities import farm_activities


def _recipe(name, skill, ingredients=()):
    return {
        "name": name, "skill": skill, "base_time_ms": 1000, "item_amount": 1,
        "xp": 10, "level": 1, "costs": [{"Item": i, "Amount": n} for i, n in ingredients],
    }


class FarmActivityTest(unittest.TestCase):
    def test_gemeinsame_zutat_einmal_farmen_aber_gesamte_menge_zaehlen(self):
        recipes = {
            1: _recipe("titanium_ore", "Mining"),
            2: _recipe("coal_ore", "Mining"),
            3: _recipe("titanium_bar", "Smithing", [(1, 3), (2, 9)]),
            4: _recipe("titanium_shield", "Smithing", [(3, 2), (1, 3)]),
        }
        chain = pricing.resolve_chain(4, {}, recipes, {})
        self.assertEqual(farm_activities(chain.steps_list), (
            "Titanerz abbauen", "Kohle abbauen", "Titanbarren schmelzen", "Titanschild schmieden",
        ))
        self.assertEqual(chain.time_ms, (6 + 18 + 2 + 3 + 1) * 1000)

    def test_gekaufter_zusatz_und_eingesparte_zutat_sind_keine_farmarbeit(self):
        recipes = {1: _recipe("oak", "Woodcutting"), 2: _recipe("coal_ore", "Mining"),
                   3: _recipe("unknown_plank", "Carpentry", [(1, 1), (2, 0), (99, 1)])}
        chain = pricing.resolve_chain(3, {}, recipes, {})
        self.assertFalse(chain.self_sufficient)
        self.assertEqual(farm_activities(chain.steps_list), ("Eiche fällen", "Brett aus Unknown sägen"))

    def test_bretter_pflanzen_und_verarbeitung_ergeben_lesbare_taetigkeiten(self):
        for name, skill, expected in [
            ("pine_plank", "Carpentry", "Kiefernbrett sägen"),
            ("nettle", "Foraging", "Brennnesseln sammeln"),
            ("enchanted_flax", "Foraging", "Verzauberten Flachs sammeln"),
            ("blueberry_pie", "Cooking", "Blaubeerkuchen backen"),
            ("sunfire_berry", "Farming", "Sonnenfeuerbeeren anbauen"),
            ("tempered_obsidian", "Smithing", "Obsidian härten"),
            ("sea_serpent_scale", "Crafting", "Seeschlangenschuppen gewinnen"),
            ("future_recipe", "FutureSkill", "Future recipe herstellen"),
        ]:
            with self.subTest(recipe=name):
                self.assertEqual(farm_activities([(name, skill, 1, 1000)]), (expected,))

    def test_beim_fischen_entfaellt_nur_mit_auto_cook_der_kochschritt(self):
        recipes = {1: _recipe("raw_anglerfish", "Fishing"),
                   2: _recipe("cooked_anglerfish", "Cooking", [(1, 1)])}
        for chance, expected in [
            (0, ("Anglerfisch angeln", "Anglerfisch kochen")),
            (0.5, ("Anglerfisch angeln (mit Auto-Cook)",)),
        ]:
            with self.subTest(chance=chance), patch.object(pricing, "AUTO_COOK_CHANCE", chance):
                chain = pricing.resolve_chain(2, {}, recipes, {1: 2})
                self.assertEqual(farm_activities(chain.steps_list), expected)

    @unittest.skipUnless(all(find_spec(m) for m in ("pandas", "requests", "openpyxl")),
                         "Die Excel-Analysepakete fehlen.")
    def test_kettentabelle_liefert_ausgeschriebene_aktivitaet_und_schrittzahl(self):
        from market_analysis.analysis import build_chain_df

        recipes = {1: _recipe("titanium_ore", "Mining"), 2: _recipe("coal_ore", "Mining"),
                   3: _recipe("titanium_bar", "Smithing", [(1, 3), (2, 9)])}
        info = {i: {"name": r["name"], "base_value": 100, "can_sell_to_npc": True}
                for i, r in recipes.items()}
        df = build_chain_df(recipes, {}, info, {}).set_index("Item")
        titanium = df.loc["titanium_bar"]
        self.assertEqual(titanium["Farmaktivität"], "Titanerz abbauen → Kohle abbauen → Titanbarren schmelzen")
        self.assertEqual(titanium["Farm-Schritte"], 3)
        self.assertEqual(df.loc["coal_ore", "Farm-Schritte"], 1)
