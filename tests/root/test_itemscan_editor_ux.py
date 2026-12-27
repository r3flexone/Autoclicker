"""Regressionstests fuer den gefuehrten Itemscan-Editor."""

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from test_support import Image, install_platform_stubs, needs_pillow

install_platform_stubs()

# Die Seite wird aus dem Repo gelesen, nicht aus dem Arbeitsverzeichnis: der
# Runner startet die Wurzelmodule in einem eigenen Ordner (`root_tests.main`).
REPO = Path(__file__).resolve().parents[2]

from autoclicker.editors.sequence_studio.bridge import StudioBridge
from autoclicker.editors.sequence_studio.scan_contract import MODE_SLOT, MODE_CHOICE
from autoclicker.models import (
    AutoClickerState, ItemProfile, ItemScanConfig, ItemSlot, Sequence,
)


@needs_pillow
class ItemscanEditorUxTest(unittest.TestCase):
    def setUp(self):
        self.old_cwd = os.getcwd()
        self.temp = tempfile.TemporaryDirectory()
        os.chdir(self.temp.name)
        Path("sequences").mkdir()
        self.bridge = StudioBridge(
            Sequence(name="Test"), Path("sequences/test/sequence.json"), "sequences")
        self.bridge._scan_loaded = True
        self.bridge._photo = Image.new("RGB", (120, 80), (40, 44, 52))
        for x in range(20, 50):
            for y in range(20, 50):
                self.bridge._photo.putpixel((x, y), (190, 50, 60))
        self.bridge._photo_info = {
            "left": 0, "top": 0, "width": 120, "height": 80,
            "scale": 1.0, "stamp": 1.0,
        }
        slot = ItemSlot(
            name="Slot 1", scan_region=(10, 10, 60, 60),
            click_pos=(35, 35), slot_color=(40, 44, 52))
        self.bridge.slots = {slot.name: slot}
        scan = ItemScanConfig(
            name="Inventar", slots=[slot], owner_sequence="Test")
        self.bridge.scans = {scan.name: scan}
        self.bridge.open_scan = scan.name

    def tearDown(self):
        os.chdir(self.old_cwd)
        self.temp.cleanup()

    def test_invalid_tolerance_is_reported_without_mutation(self):
        cfg = self.bridge.scans["Inventar"]
        before = cfg.color_tolerance

        state = self.bridge.scan_set({
            "name": "Inventar", "field": "tolerance", "value": "keine Zahl",
        })

        self.assertEqual(cfg.color_tolerance, before)
        self.assertEqual(state["status"]["kind"], "err")
        self.assertIn("ganze Zahl", state["status"]["text"])

    def test_one_shot_tool_and_pin(self):
        self.bridge.scan_mode_set({"mode": MODE_SLOT})
        self.bridge.scan_click({"x": 65, "y": 10})
        state = self.bridge.scan_click({"x": 115, "y": 60})
        self.assertEqual(state["mode"], MODE_CHOICE)

        self.bridge.scan_mode_set({"mode": MODE_SLOT, "pinned": True})
        self.bridge.scan_click({"x": 65, "y": 15})
        state = self.bridge.scan_click({"x": 115, "y": 65})
        self.assertEqual(state["mode"], MODE_SLOT)
        self.assertTrue(state["tool_pinned"])

    def test_learning_review_does_not_mutate_until_confirmed(self):
        state = self.bridge.scan_learn_preview({"scope": "all"})
        self.assertEqual(self.bridge.items, {})
        self.assertIsNotNone(state["review"])
        self.assertFalse(Path("sequences/test/templates").exists())

        row = state["review"]["rows"][0]
        state = self.bridge.scan_learn_preview_apply({"rows": [{
            "slot": row["slot"], "ticked": True,
            "name": "Roter Helm", "category": "Helme",
        }]})
        self.assertIn("Roter Helm", self.bridge.items)
        self.assertEqual(self.bridge.items["Roter Helm"].category, "Helme")
        self.assertIn("Roter Helm", self.bridge.scans["Inventar"].item_names)
        self.assertIsNone(state["review"])
        self.assertTrue(Path("sequences/test/templates/roter_helm.png").exists())

    def test_recognized_item_shows_its_data_and_is_added_without_duplicate(self):
        self.bridge.items["Bogen"] = ItemProfile(
            name="Bogen", category="Waffen", priority=4)

        matcher = patch(
            "autoclicker.editors.item_editor.markers._find_matching_existing_item",
            return_value="Bogen")
        compatible = patch(
            "autoclicker.editors.item_editor.markers._item_has_compatible_template",
            return_value=True)
        # Dieser Test prüft die Vorschau mit einem vorgegebenen Treffer;
        # die echte Bilderkennung wird separat mit OpenCV geprüft.
        with matcher, compatible, patch.object(self.bridge, "_has_opencv", return_value=True):
            state = self.bridge.scan_learn_preview({"scope": "all"})
            row = state["review"]["rows"][0]
            self.assertEqual(
                (row["name"], row["category"], row["priority"]),
                ("Bogen", "Waffen", 4))
            self.assertEqual(row["existing"], "Bogen")
            self.assertEqual(row["new_name"], "Item 1")
            self.assertTrue(row["ticked"])

            state = self.bridge.scan_learn_preview_apply({"rows": [{
                "slot": row["slot"], "ticked": True,
                "name": row["name"], "category": "Fernkampf",
                "priority": 2,
            }]})

        self.assertEqual(list(self.bridge.items), ["Bogen"])
        self.assertEqual(self.bridge.scans["Inventar"].item_names, ["Bogen"])
        self.assertEqual(self.bridge.items["Bogen"].category, "Fernkampf")
        self.assertEqual(self.bridge.items["Bogen"].priority, 2)
        self.assertEqual(state["choice"], {"kind": "item", "name": "Bogen"})
        self.assertIn("bearbeitet", state["status"]["text"])

        with matcher, compatible, patch.object(self.bridge, "_has_opencv", return_value=True):
            state = self.bridge.scan_learn_preview({"scope": "all"})
            row = state["review"]["rows"][0]
            self.assertEqual(row["name"], "Bogen")
            self.assertEqual((row["category"], row["priority"]), ("Fernkampf", 2))
            self.assertNotIn("locked", row)
            self.assertTrue(row["ticked"])

            state = self.bridge.scan_learn_preview_apply({"rows": [{
                "slot": row["slot"], "ticked": False,
                "existing": "Bogen", "as_other": False,
                "name": "Bogen", "category": "Fernkampf", "priority": 2,
            }]})

        self.assertIn("Bogen", self.bridge.items)
        self.assertEqual(self.bridge.scans["Inventar"].item_names, ["Bogen"])
        self.assertIn("nichts gelernt", state["status"]["text"])

    def test_review_offers_an_explicit_override_for_a_wrong_match(self):
        js = (REPO /
              "autoclicker/editors/sequence_studio/web/app.js").read_text(
                  encoding="utf-8")
        self.assertIn("Als anderes Item lernen", js)
        self.assertIn("bereits in diesem Scan eingerichtet", js)
        self.assertIn("wird nicht gelernt oder geändert", js)
        self.assertNotIn("wird aus diesem Scan entfernt", js)
        self.assertIn("as_other: n.dataset.asOther", js)
        self.assertIn("cat.lock(existingOne && !normalMatch)", js)
        self.assertIn('name.value = z.new_name || "Item"', js)

    def test_repeated_recognized_item_has_one_shared_scan_membership(self):
        slot = ItemSlot(
            name="Slot 2", scan_region=(60, 10, 110, 60),
            click_pos=(85, 35), slot_color=(40, 44, 52))
        self.bridge.slots[slot.name] = slot
        cfg = self.bridge.scans["Inventar"]
        cfg.slots.append(slot)
        for x in range(70, 100):
            for y in range(20, 50):
                self.bridge._photo.putpixel((x, y), (50, 120, 210))
        self.bridge.items["Bogen"] = ItemProfile(
            name="Bogen", category="Waffen", priority=1)
        cfg.items.append(self.bridge.items["Bogen"])
        self.bridge._sync_objects()

        matcher = patch(
            "autoclicker.editors.item_editor.markers._find_matching_existing_item",
            return_value="Bogen")
        compatible = patch(
            "autoclicker.editors.item_editor.markers._item_has_compatible_template",
            return_value=True)
        with matcher, compatible:
            state = self.bridge.scan_learn_preview({"scope": "all"})
            rows = state["review"]["rows"]
            self.assertEqual(len(rows), 2)
            self.assertTrue(all(row["ticked"] for row in rows))

            # Eine abgewählte Zeile bedeutet nur „nicht lernen“, nicht löschen.
            self.bridge.scan_learn_preview_apply({"rows": [
                {"slot": rows[0]["slot"], "ticked": False},
                {"slot": rows[1]["slot"], "ticked": True},
            ]})
            self.assertIn("Bogen", cfg.item_names)

            state = self.bridge.scan_learn_preview({"scope": "all"})
            rows = state["review"]["rows"]
            state = self.bridge.scan_learn_preview_apply({"rows": [
                {"slot": row["slot"], "ticked": False} for row in rows
            ]})

        self.assertIn("Bogen", cfg.item_names)
        self.assertIn("nichts gelernt", state["status"]["text"])

    def test_result_summary_has_no_foreign_membership(self):
        """Das Ergebnis kennt kein „fremd" mehr — der Scan besitzt seine Items."""
        self.bridge.items["Bekannt"] = ItemProfile(name="Bekannt")
        self.bridge._sync_objects()
        self.bridge._matches = {
            "Slot 1": {"name": "Bekannt"},
        }
        result = self.bridge.scan_data()["result"]
        self.assertNotIn("foreign", result)
        self.assertEqual(result["detected"], 1)
        self.assertEqual(result["total"], 1)
        self.assertIn("Bekannt", self.bridge.scans["Inventar"].item_names)

    def test_category_reuses_existing_spelling_and_allows_new_names(self):
        self.bridge.items = {
            "Helm": ItemProfile(name="Helm", category="Helme"),
            "Ruestung": ItemProfile(name="Ruestung", category="Ruestungen"),
        }

        self.bridge.scan_item_set({
            "name": "Ruestung", "field": "category", "value": "helme",
        })
        self.assertEqual(self.bridge.items["Ruestung"].category, "Helme")

        state = self.bridge.scan_item_set({
            "name": "Ruestung", "field": "category", "value": "Traenke",
        })
        self.assertEqual(self.bridge.items["Ruestung"].category, "Traenke")
        self.assertEqual(state["categories"], ["Helme", "Traenke"])

        # Leerraum zählt nicht mit: „ Helme " und „Helme  Gross" gegen
        # „Helme Gross" wären sonst eigene Kategorien — und Items derselben
        # Kategorie konkurrieren miteinander, eine getrennte verliert still
        # ihre Gruppe.
        self.bridge.scan_item_set({
            "name": "Ruestung", "field": "category", "value": "  helme  ",
        })
        self.assertEqual(self.bridge.items["Ruestung"].category, "Helme")
        self.bridge.scan_item_set({
            "name": "Ruestung", "field": "category", "value": "Schwere   Helme",
        })
        self.assertEqual(self.bridge.items["Ruestung"].category, "Schwere Helme")
        # Weiter wird NICHT geraten: ein getipptes Wort stillschweigend in ein
        # anderes zu ändern ist schlimmer als der Tippfehler selbst.
        self.bridge.scan_item_set({
            "name": "Ruestung", "field": "category", "value": "Helmr",
        })
        self.assertEqual(self.bridge.items["Ruestung"].category, "Helmr")

    def test_category_fields_offer_existing_and_free_text(self):
        """Kategorie: vorhandene vorschlagen, neue trotzdem tippbar.

        Geprüft wird die EIGENSCHAFT, nicht der Name einer Hilfsfunktion: ein
        `<input>` mit `list=` schlägt vor, ohne die Eingabe einzuschränken —
        ein `<select>` täte das Gegenteil. Vorher stand hier der Aufruf
        `kategoriefeld("Kategorie"`; seit die Kategorie in der Item-Maske
        steht, gibt es diese Funktion nicht mehr, und der Test fiel um, obwohl
        die Eigenschaft unverändert galt.
        """
        js = (REPO /
              "autoclicker/editors/sequence_studio/web/app.js").read_text(
                  encoding="utf-8")
        # EIN Bedienelement für beide Stellen, an denen eine Kategorie entsteht:
        # die Maske in der Item-Liste und die Lern-Vorschau. Vorher war es
        # zweimal ein freies Textfeld mit einer `<datalist>` daneben — ein
        # Angebot, das man kennen musste, und tippen war der einzige Weg.
        self.assertIn("function categoryChooser(", js)
        self.assertEqual(js.count("categoryChooser("), 4)   # Definition + 3 Aufrufe
        # Vorhandene stehen zur Wahl …
        self.assertIn("categoryValues(", js)
        self.assertIn('el("option", {value: k}, k)', js)
        # … eine neue lässt sich trotzdem anlegen …
        self.assertIn("＋ neue Kategorie", js)
        self.assertIn("CATEGORY_NEW", js)
        # … und ist danach überall wählbar, ohne sie ein zweites Mal zu tippen.
        self.assertIn("function refreshCategoryOptions", js)
        # Getippt wird nur, wenn es nichts zu wählen gibt — sonst wäre das
        # Auswählen wieder das Angebot, das man kennen muss.
        self.assertIn("swap(!presentNames.length", js)

    def test_priority_zero_shifts_only_the_same_category(self):
        self.bridge.items = {
            "Goldhelm": ItemProfile(name="Goldhelm", category="Helme", priority=1),
            "Eisenhelm": ItemProfile(name="Eisenhelm", category="Helme", priority=4),
            "Apfel": ItemProfile(name="Apfel", category="Nahrung", priority=1),
        }

        state = self.bridge.scan_item_set({
            "name": "Eisenhelm", "field": "priority", "value": 0,
        })

        self.assertEqual(self.bridge.items["Eisenhelm"].priority, 1)
        self.assertEqual(self.bridge.items["Goldhelm"].priority, 2)
        self.assertEqual(self.bridge.items["Apfel"].priority, 1)
        self.assertIn("1 andere", state["status"]["text"])

    def test_learning_review_accepts_priority_zero(self):
        self.bridge.items["Goldhelm"] = ItemProfile(
            name="Goldhelm", category="Helme", priority=1)
        state = self.bridge.scan_learn_preview({"scope": "all"})
        row = state["review"]["rows"][0]

        self.bridge.scan_learn_preview_apply({"rows": [{
            "slot": row["slot"], "ticked": True,
            "name": "Eisenhelm", "category": "Helme", "priority": 0,
        }]})

        self.assertEqual(self.bridge.items["Eisenhelm"].priority, 1)
        self.assertEqual(self.bridge.items["Goldhelm"].priority, 2)

    def test_learning_review_defaults_every_item_to_priority_one(self):
        slot = ItemSlot(
            name="Slot 2", scan_region=(60, 10, 110, 60),
            click_pos=(85, 35), slot_color=(40, 44, 52))
        self.bridge.slots[slot.name] = slot
        self.bridge.scans["Inventar"].slots.append(slot)
        for x in range(70, 100):
            for y in range(20, 50):
                self.bridge._photo.putpixel((x, y), (50, 120, 210))

        state = self.bridge.scan_learn_preview({"scope": "all"})

        self.assertEqual(len(state["review"]["rows"]), 2)
        self.assertEqual(
            [row["priority"] for row in state["review"]["rows"]], [1, 1])

    def test_gleiche_items_eines_durchgangs_stehen_einmal_in_der_vorschau(self):
        """Verglichen wurde nur mit dem Bestand, und der ist beim ersten Lernen leer."""
        import random
        from autoclicker.imaging import OPENCV_AVAILABLE
        if not OPENCV_AVAILABLE:
            self.skipTest("Vergleich braucht OpenCV")
        photo = Image.new("RGB", (330, 80), (40, 44, 52))
        self.bridge._photo = photo
        self.bridge._photo_info.update(width=330)
        self.bridge.slots = {}

        def draw(number, seed, shift=0, darker=0):
            left = 10 + 60 * number
            rng = random.Random(seed)
            for x in range(12, 38):
                for y in range(12, 38):
                    color = tuple(max(0, rng.randrange(90, 250) - darker) for _ in range(3))
                    photo.putpixel((left + x + shift, 10 + y), color)
            slot = ItemSlot(name=f"Slot {number + 1}", scan_region=(left, 10, left + 50, 60),
                            click_pos=(left + 25, 35), slot_color=(40, 44, 52))
            self.bridge.slots[slot.name] = slot

        draw(0, seed=1)
        draw(1, seed=2)
        draw(2, seed=1, shift=1)            # dasselbe Item, ein Pixel daneben
        draw(3, seed=1, darker=60)          # gleiche Form, deutlich dunkler: ein anderes
        self.bridge.scans["Inventar"].slots = list(self.bridge.slots.values())

        state = self.bridge.scan_learn_preview({"scope": "all"})

        rows = state["review"]["rows"]
        self.assertEqual([(r["slot"], r["also"], r["name"]) for r in rows],
                         [("Slot 1", ["Slot 3"], "Item 1"), ("Slot 2", [], "Item 2"),
                          ("Slot 4", [], "Item 3")])
        self.assertIn("1 weitere Slot(s)", state["status"]["text"])
        self.bridge.scan_learn_preview_apply({})
        self.assertEqual(sorted(self.bridge.items), ["Item 1", "Item 2", "Item 3"])

    def test_completely_empty_slot_is_not_offered_or_learned(self):
        self.bridge._photo = Image.new("RGB", (120, 80), (40, 44, 52))

        state = self.bridge.scan_learn_preview({"scope": "all"})

        self.assertIsNone(state["review"])
        self.assertEqual(self.bridge.items, {})
        self.assertIn("leere", state["status"]["text"])

        state = self.bridge.scan_item_learn({"slot": "Slot 1"})

        self.assertEqual(self.bridge.items, {})
        self.assertIn("Kein Item", state["status"]["text"])
        self.assertFalse(Path("sequences/test/templates").exists())

    def test_existing_item_name_adds_a_slot_size_variant(self):
        templates = Path("sequences/test/templates")
        templates.mkdir(parents=True)
        primary = Image.new("RGB", (62, 57), (20, 80, 160))
        for x in range(0, 62, 4):
            primary.paste((220, 180, 20), (x, 0, min(x + 2, 62), 57))
        primary.save(templates / "roter_helm.png")
        self.bridge.items["Roter Helm"] = ItemProfile(
            name="Roter Helm", category="Helme", priority=3,
            template="roter_helm.png")

        # Auch wenn die automatische Zuordnung einmal nicht sicher genug ist,
        # kann der vorhandene Name bewusst ausgewaehlt werden.
        with patch(
                "autoclicker.editors.item_editor.markers._find_matching_existing_item",
                return_value=None):
            state = self.bridge.scan_learn_preview({"scope": "all"})
        row = state["review"]["rows"][0]
        self.assertIn("Roter Helm", state["review"]["item_names"])

        self.bridge.scan_learn_preview_apply({"rows": [{
            "slot": row["slot"], "ticked": True,
            "name": "Roter Helm", "category": "Falsche Kategorie",
            "priority": 99,
        }]})

        self.assertEqual(list(self.bridge.items), ["Roter Helm"])
        item = self.bridge.items["Roter Helm"]
        self.assertEqual((item.category, item.priority), ("Helme", 3))
        self.assertEqual(len(item.template_variants), 1)
        variant = templates / item.template_variants[0]
        self.assertTrue(variant.exists())
        with Image.open(variant) as learned:
            self.assertEqual(learned.size, (50, 50))
        self.assertIn("Roter Helm", self.bridge.scans["Inventar"].item_names)

    def test_item_matching_uses_only_a_fitting_slot_size(self):
        from autoclicker.imaging import OPENCV_AVAILABLE
        if not OPENCV_AVAILABLE:
            self.skipTest("OpenCV nicht installiert")
        from autoclicker.runtime.item_scan import _check_profile_match

        templates = Path("sequences/test/templates")
        templates.mkdir(parents=True, exist_ok=True)

        def pattern(size, offset):
            image = Image.new("RGB", size, (18, 22, 28))
            for x in range(4 + offset, size[0] - 4, 7):
                image.paste((210, 40 + offset, 75),
                           (x, 5, min(x + 3, size[0]), size[1] - 5))
            return image

        pattern((62, 57), 0).save(templates / "robe.png")
        matching = pattern((50, 50), 1)
        matching.save(templates / "robe_50x50.png")
        item = ItemProfile(
            name="Robe", template="robe.png",
            template_variants=["robe_50x50.png"], min_confidence=0.8)
        state = AutoClickerState()

        self.assertTrue(_check_profile_match(
            item, matching, 40, state, False, template_root=templates))
        with self.assertNoLogs("autoclicker", level="WARNING"):
            self.assertFalse(_check_profile_match(
                item, pattern((50, 57), 1), 40, state, False,
                template_root=templates))
        # Gleichmässig kleiner ist dieselbe Vorlage: das Spiel zeichnet das
        # Inventar nach einem Update ein paar Prozent kleiner.
        self.assertTrue(_check_profile_match(
            item, matching.resize((47, 47)), 40, state, False, template_root=templates))

        data = self.bridge._item_json(item)
        self.assertEqual(data["template_sizes"], [[62, 57], [50, 50]])

        from autoclicker.persistence.serialization import _item_from_dict, _item_to_dict
        saved_data = _item_to_dict(item)
        self.assertEqual(saved_data["template_variants"], ["robe_50x50.png"])
        loaded = _item_from_dict(saved_data, "Robe")
        self.assertEqual(loaded.template_names(), ["robe.png", "robe_50x50.png"])

    def test_priority_is_visible_with_category_context(self):
        js = (REPO /
              "autoclicker/editors/sequence_studio/web/app.js").read_text(
                  encoding="utf-8")
        self.assertIn("function priorityOverview", js)
        self.assertIn("Bereits gesetzte Prioritäten", js)
        # „0 = ganz nach vorn" kann die Brücke (`_priority_place`); die
        # Maske muss es SAGEN — am Feld, in dem man tippt. Hier stand einmal ein
        # eigener Knopf in `prioritaetsfeld()`, den seit dem Masken-Umbau
        # niemand mehr rief: der Text war da, das Bedienelement nicht.
        self.assertIn("0 = ganz nach vorn", js)
        self.assertIn('"P" + i.priority', js)
        # Gelesen wird über Klassen, nicht über Positionen: `inputs[3]` verschob
        # sich still, sobald ein Feld dazwischen kam oder ein <input> zu einem
        # <select> wurde. Ein Import, der die Priorität als Kategorie liest,
        # fällt niemandem auf.
        self.assertIn('n.querySelector(".scan-review-prio").value', js)
        self.assertIn('n.querySelector(".scan-review-name").value', js)
        self.assertIn('n.querySelector(".scan-review-category").value()', js)
        self.assertNotIn("inputs[3].value", js)
        self.assertIn("function scanReviewRefreshCategories", js)
        self.assertIn("Für alle angehakten", js)
        self.assertIn("neue Vorlage für", js)
        self.assertIn("Gelernte Slot-Grössen", js)

    def test_guided_mode_keeps_screenshot_source_controls_visible(self):
        html = (REPO /
                "autoclicker/editors/sequence_studio/web/index.html").read_text(
                    encoding="utf-8")
        self.assertIn("SCAN EINRICHTEN", html)
        # Die Erklaerung dazu steht weiterhin da, aber im ⓘ statt als Absatz:
        # sie gilt immer und aendert sich nie, also stand sie bei jedem Blick
        # auf den Schritt im Weg. Was im HTML bleibt, ist der STAND.
        js = (REPO /
              "autoclicker/editors/sequence_studio/web/app.js").read_text(
                  encoding="utf-8")
        self.assertIn("derselben Aufnahmemethode neu aufgenommen", js)
        self.assertIn("folgen seiner Position automatisch", js)
        self.assertIn('$("scan-photo-info")', js)
        self.assertIn('id="scan-photo-info"', html)
        self.assertIn('id="scan-size"', html)

    def test_window_source_moves_editor_slots_with_the_game(self):
        old_rect = (0, 0, 120, 80)
        new_rect = (200, 100, 320, 180)
        with patch("autoclicker.winapi.list_windows", return_value=[
                ("Mein Spiel", old_rect, 77)]):
            state = self.bridge.scan_area_set({
                "area": list(old_rect), "window": 77,
            })

        cfg = self.bridge.scans["Inventar"]
        self.assertEqual(cfg.capture_window_title, "Mein Spiel")
        self.assertEqual(cfg.capture_window_rect, old_rect)
        self.assertEqual(state["window_title"], "Mein Spiel")

        image = Image.new("RGB", (120, 80), (25, 35, 45))
        image.putpixel((20, 20), (200, 50, 60))
        with patch("autoclicker.winapi.resolve_window",
                   return_value=("Mein Spiel", new_rect, 88)), patch(
                "autoclicker.imaging.take_consistent_window_screenshot",
                return_value=(image, new_rect, "")):
            state = self.bridge.scan_screenshot()

        slot = self.bridge.slots["Slot 1"]
        self.assertEqual(slot.scan_region, (210, 110, 260, 160))
        self.assertEqual(slot.click_pos, (235, 135))
        self.assertEqual(cfg.capture_window_rect, new_rect)
        self.assertIn("folgen dem verschobenen Fenster", state["status"]["text"])
        self.assertTrue(state["dirty"])

    def test_window_source_roundtrip_and_legacy_default(self):
        from autoclicker.persistence.item_scans import load_item_scan_file
        from autoclicker.persistence.serialization import _item_scan_to_dict
        from autoclicker.utils import compact_json

        cfg = ItemScanConfig(
            name="Fensterinventar", capture_window_title="Mein Spiel",
            capture_window_index=2,
            capture_window_rect=(100, 200, 900, 700),
        )
        path = Path("fenster_scan.json")
        path.write_text(compact_json(_item_scan_to_dict(cfg)), encoding="utf-8")
        loaded = load_item_scan_file(path)
        self.assertEqual(loaded.capture_window_title, "Mein Spiel")
        self.assertEqual(loaded.capture_window_index, 2)
        self.assertEqual(loaded.capture_window_rect, (100, 200, 900, 700))

        legacy = Path("alter_scan.json")
        legacy.write_text('{"name":"Alt"}', encoding="utf-8")
        loaded_legacy = load_item_scan_file(legacy)
        self.assertIsNone(loaded_legacy.capture_window_title)
        self.assertIsNone(loaded_legacy.capture_window_rect)

    def test_window_geometry_maps_move_and_resize(self):
        from autoclicker.editors.scan_services import (
            map_point_between_rects, map_region_between_rects,
        )

        source = (100, 100, 1100, 700)
        moved = (300, 200, 1300, 800)
        self.assertEqual(
            map_region_between_rects((150, 160, 250, 260), source, moved),
            (350, 260, 450, 360))
        self.assertEqual(
            map_point_between_rects((200, 210), source, moved), (400, 310))

        resized = (0, 0, 2000, 1200)
        self.assertEqual(
            map_region_between_rects((100, 100, 200, 200), source, resized),
            (0, 0, 200, 200))

    def test_live_window_scan_uses_one_shared_capture_and_relative_click(self):
        import autoclicker.runtime.item_scan as runtime

        old_rect = (100, 100, 300, 300)
        new_rect = (300, 200, 500, 400)
        slot = ItemSlot(
            name="Fensterslot", scan_region=(110, 120, 130, 140),
            click_pos=(120, 130), slot_color=(10, 20, 30))
        item = ItemProfile(name="Treffer", marker_colors=[(200, 50, 60)])
        cfg = ItemScanConfig(
            name="Live", slots=[slot], items=[item],
            capture_window_title="Mein Spiel", capture_window_index=0,
            capture_window_rect=old_rect,
        )
        state = AutoClickerState()
        state.item_scans = {"Live": cfg}
        full = Image.new("RGB", (200, 200), (10, 20, 30))
        full.paste((200, 50, 60), (10, 20, 30, 40))
        seen_sizes = []

        def match(_item, image, *_args, **_kwargs):
            seen_sizes.append(image.size)
            return True, 1.0

        with patch.object(runtime, "resolve_window",
                          return_value=("Mein Spiel", new_rect, 99)), patch.object(
                runtime, "take_consistent_window_screenshot",
                return_value=(full, new_rect, "")) as capture, patch.object(
                runtime, "take_screenshot",
                side_effect=AssertionError("Legacy-Aufnahme darf nicht laufen")), patch.object(
                runtime, "_check_profile_match", side_effect=match), patch.object(
                runtime, "_park_mouse_for_scan"):
            result = runtime.execute_item_scan(state, "Live")

        capture.assert_called_once_with(99)
        self.assertEqual(seen_sizes, [(20, 20)])
        self.assertEqual(result[0][0], (320, 230))
        # Die gespeicherten Slots bleiben unangetastet; die Anpassung gilt
        # in der Runtime nur für diesen Lauf.
        self.assertEqual(slot.click_pos, (120, 130))

    def test_disabled_slot_is_kept_but_not_scanned(self):
        import autoclicker.runtime.item_scan as runtime

        active = ItemSlot(
            name="Aktiv", scan_region=(0, 0, 20, 20), click_pos=(10, 10))
        parked = ItemSlot(
            name="Geparkt", scan_region=(20, 0, 40, 20), click_pos=(30, 10),
            enabled=False)
        item = ItemProfile(name="Treffer", marker_colors=[(200, 50, 60)])
        state = AutoClickerState()
        state.config.scan_slot_delay = 0
        state.item_scans = {
            "Inventar": ItemScanConfig(
                name="Inventar", slots=[active, parked], items=[item])}
        image = Image.new("RGB", (20, 20), (200, 50, 60))

        with patch.object(runtime, "take_screenshot", return_value=image) as capture, \
                patch.object(runtime, "_check_profile_match", return_value=(True, 1.0)), \
                patch.object(runtime, "_park_mouse_for_scan"):
            result = runtime.execute_item_scan(state, "Inventar")

        self.assertEqual([slot.name for slot in state.item_scans["Inventar"].slots],
                         ["Aktiv", "Geparkt"])
        self.assertEqual(capture.call_count, 1)
        self.assertEqual([match[0] for match in result], [(10, 10)])
        self.assertEqual([match[1].name for match in result], ["Treffer"])


if __name__ == "__main__":
    unittest.main()
