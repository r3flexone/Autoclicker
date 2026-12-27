"""Gegenproben für Sequenzbesitz, Editor-Abbruch und Speicherfehler."""

import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

from test_support import install_platform_stubs, needs_pillow

install_platform_stubs()

from autoclicker.models import (
    AutoClickerState, BossProfile, BossScanConfig, IconScanConfig,
    ItemProfile, ItemScanConfig, Sequence,
)
from autoclicker.persistence import boss_scans, icon_scans, item_scans, presets
from autoclicker.persistence import scan_views
from autoclicker.persistence.sequences import active_templates_dir
from autoclicker.editors.item_editor import editor, commands
from autoclicker.editors.sequence_studio.bridge import StudioBridge
from autoclicker.handlers import _load_sequence_data


class EditorPersistenceTest(unittest.TestCase):
    def setUp(self):
        self.cwd = os.getcwd()
        self.temp = tempfile.TemporaryDirectory()
        os.chdir(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(os.chdir, self.cwd)
        self.output = io.StringIO()
        self.redirect = redirect_stdout(self.output)
        self.redirect.__enter__()
        self.addCleanup(self.redirect.__exit__, None, None, None)
        self.state = AutoClickerState()
        self.state.active_sequence = Sequence(name="Alt")
        self.scan = ItemScanConfig("Inventar", items=[
            ItemProfile("A", priority=9), ItemProfile("B", priority=1),
        ], owner_sequence="Alt")
        self.state.item_scans = {self.scan.name: self.scan}
        item_scans.bind_item_scan_context(self.state, self.scan.name)

    def test_sequenzwechsel_entfernt_fremden_bestand(self):
        self.state.icon_scans = {"Icon": IconScanConfig("Icon", owner_sequence="Alt")}
        self.state.boss_library = [BossProfile("Drache")]
        self.state.active_sequence = Sequence(name="Neu")
        _load_sequence_data(self.state)
        self.assertEqual(self.state.item_scans, {})
        self.assertEqual(self.state.icon_scans, {})
        self.assertEqual(self.state.boss_library, [])
        self.assertEqual(self.state.scan_items, {})
        self.assertEqual(self.state.active_item_scan, "")

    def test_neuladen_entfernt_geloeschte_scans(self):
        item_scans.save_item_scan(self.scan)
        self.state.item_scans["Veraltet"] = ItemScanConfig("Veraltet", owner_sequence="Alt")
        item_scans.load_all_item_scans(self.state)
        self.assertEqual(list(self.state.item_scans), ["Inventar"])

    def test_sequenzwechsel_laedt_neuen_bestand_ohne_alte_eintraege(self):
        new = ItemScanConfig("Neu", items=[ItemProfile("NeuItem")], owner_sequence="Neu")
        item_scans.save_item_scan(new)
        self.state.active_sequence = Sequence(name="Neu")
        _load_sequence_data(self.state)
        self.assertEqual(list(self.state.item_scans), ["Neu"])
        self.assertEqual(list(self.state.scan_items), ["NeuItem"])
        self.assertIs(self.state.scan_items["NeuItem"], self.state.item_scans["Neu"].items[0])

    def test_anzeige_und_loeschen_verwenden_dieselbe_nummer(self):
        editor._dispatch_command(self.state, "show", "show")
        first = next(z for z in self.output.getvalue().splitlines() if z.strip().startswith("1."))
        displayed = "A" if " A:" in first else "B"
        editor._handle_delete_single(self.state, "del 1")
        self.assertNotIn(displayed, self.state.scan_items)

    def test_edit_fragt_vor_namenskollision(self):
        with patch.object(editor, "edit_item", return_value=ItemProfile("B")), \
                patch.object(editor, "confirm", return_value=False) as ask:
            editor._handle_edit(self.state, "edit 1")
        ask.assert_called_once()
        self.assertEqual(list(self.state.scan_items), ["A", "B"])
        self.assertEqual(self.state.scan_items["B"].priority, 1)

    def test_cancel_stellt_scan_und_vorlagen_wieder_her(self):
        self.scan.items = [ItemProfile("Alt", template="alt.png")]
        item_scans.bind_item_scan_context(self.state, self.scan.name)
        folder = active_templates_dir(self.state)
        folder.mkdir(parents=True)
        (folder / "alt.png").write_bytes(b"Original")
        item_scans.save_item_scan(self.scan)
        file = Path("sequences/alt/item_scans/inventar.json")
        before = file.read_bytes()
        with patch.object(editor, "PILLOW_AVAILABLE", True), \
                patch.object(editor, "safe_input", side_effect=["rename 1", "cancel"]), \
                patch.object(commands, "safe_input", return_value="Neu"):
            editor.run_item_editor(self.state)
        self.assertEqual(list(self.state.scan_items), ["Alt"])
        self.assertEqual([i.name for i in self.state.item_scans["Inventar"].items], ["Alt"])
        self.assertEqual((folder / "alt.png").read_bytes(), b"Original")
        self.assertFalse((folder / "neu.png").exists())
        self.assertEqual(file.read_bytes(), before)

    def test_cancel_nach_preset_laden_stellt_datei_wieder_her(self):
        item_scans.save_item_scan(self.scan)
        file = Path("sequences/alt/item_scans/inventar.json")
        before = file.read_bytes()
        preset = Path("presets/items/fremd.json")
        preset.parent.mkdir(parents=True)
        preset.write_text(json.dumps({"Fremd": {}}), encoding="utf-8")
        with patch.object(editor, "PILLOW_AVAILABLE", True), \
                patch.object(editor, "safe_input", side_effect=["load fremd", "cancel"]):
            editor.run_item_editor(self.state)
        self.assertEqual(file.read_bytes(), before)
        self.assertEqual(self.state.item_scans["Inventar"].item_names, ["A", "B"])

    def test_rename_dateifehler_laesst_referenz_unveraendert(self):
        self.state.scan_items["A"].template = "a.png"
        folder = active_templates_dir(self.state)
        folder.mkdir(parents=True)
        (folder / "a.png").write_bytes(b"Original")
        with patch.object(Path, "rename", side_effect=PermissionError("locked")):
            self.assertFalse(commands._apply_item_rename(self.state, "A", "Neu"))
        self.assertEqual(self.state.scan_items["A"].template, "a.png")
        self.assertEqual((folder / "a.png").read_bytes(), b"Original")

    def test_rename_erhaelt_vorlage_eines_anderen_scans(self):
        self.state.scan_items["A"].template = "a.png"
        foreign = ItemScanConfig("Zweiter", items=[ItemProfile("A", template="a.png")],
                              owner_sequence="Alt")
        self.state.item_scans[foreign.name] = foreign
        item_scans.save_item_scan(foreign)
        folder = active_templates_dir(self.state)
        folder.mkdir(parents=True)
        (folder / "a.png").write_bytes(b"Original")
        self.assertTrue(commands._apply_item_rename(self.state, "A", "Neu"))
        self.assertTrue(scan_views.save_scan_items(self.state))
        for name in ("inventar", "zweiter"):
            loaded = item_scans.load_item_scan_file(Path(f"sequences/alt/item_scans/{name}.json"))
            item = next(i for i in loaded.items if i.name == ("Neu" if name == "inventar" else "A"))
            self.assertEqual((folder / item.template).read_bytes(), b"Original")
        self.assertEqual(foreign.items[0].name, "A")

    def test_speicherfehler_wird_bis_zum_aufrufer_gemeldet(self):
        for save in (scan_views.save_scan_items, scan_views.save_scan_slots):
            with self.subTest(save=save.__name__), \
                    patch.object(item_scans, "save_item_scan", return_value=False):
                self.output.seek(0)
                self.output.truncate()
                self.assertIs(save(self.state), False)
                self.assertNotIn("[SAVE]", self.output.getvalue())

    def test_done_bleibt_bei_speicherfehler_offen(self):
        with patch.object(editor, "PILLOW_AVAILABLE", True), \
                patch.object(editor, "save_scan_items", side_effect=[False, True]) as save, \
                patch.object(editor, "safe_input", side_effect=["done", "done"]):
            editor.run_item_editor(self.state)
        self.assertEqual(save.call_count, 2)

    def test_done_speichert_und_abbruch_durch_tastatur_verwirft(self):
        for end in ("done", KeyboardInterrupt(), EOFError()):
            with self.subTest(end=type(end).__name__):
                self.scan.items = [ItemProfile("A"), ItemProfile("B")]
                item_scans.bind_item_scan_context(self.state, self.scan.name)
                item_scans.save_item_scan(self.scan)
                with patch.object(editor, "PILLOW_AVAILABLE", True), \
                        patch.object(editor, "safe_input", side_effect=["del 1", end]):
                    editor.run_item_editor(self.state)
                expected = ["B"] if end == "done" else ["A", "B"]
                loaded = item_scans.load_item_scan_file(Path("sequences/alt/item_scans/inventar.json"))
                self.assertEqual(loaded.item_names, expected)
                self.assertEqual(list(self.state.scan_items), expected)

    def test_studio_lehnt_reservierten_bossnamen_auch_beim_umbenennen_ab(self):
        bridge = StudioBridge(Sequence(name="Alt"), Path("sequences/alt/sequence.json"), "sequences")
        bridge._scan_loaded = True
        bridge.boss_scan_new({"name": "Bibliothek"})
        self.assertEqual(bridge.boss_scans, {})
        bridge.boss_scan_new({"name": "Erlaubt"})
        bridge.boss_scan_set({"field": "name", "value": "bibliothek!"})
        self.assertEqual(list(bridge.boss_scans), ["Erlaubt"])

    def test_reservierter_bossname_ueberschreibt_keine_bibliothek(self):
        self.state.boss_library = [BossProfile("Drache")]
        boss_scans.save_boss_library(self.state)
        file = Path("sequences/alt/boss_scans/bibliothek.json")
        before = file.read_bytes()
        for name in ("bibliothek", "Bibliothek", "bibliothek!"):
            with self.subTest(name=name):
                self.assertFalse(boss_scans.save_boss_scan(BossScanConfig(name, owner_sequence="Alt")))
                self.assertEqual(file.read_bytes(), before)

    def test_scan_loader_fangen_falsche_json_strukturen_ab(self):
        cases = [(item_scans.load_item_scan_file, x) for x in (
            [], None, 3, {"name": "Scan", "items": {"A": []}},
            {"name": "Scan", "slots": {"S": None}},
            {"name": "Scan", "slots": []}, {"name": "Scan", "items": None},
        )]
        cases += [(boss_scans.load_boss_scan_file, []), (icon_scans.load_icon_scan_file, [])]
        file = Path("scan.json")
        for loader, data in cases:
            with self.subTest(loader=loader.__name__, data=data):
                file.write_text(json.dumps(data), encoding="utf-8")
                self.assertIsNone(loader(file))

    def test_defektes_preset_laesst_bestand_und_datei_unveraendert(self):
        item_scans.save_item_scan(self.scan)
        scan_file = Path("sequences/alt/item_scans/inventar.json")
        before = scan_file.read_bytes()
        for kind, load, attribute in (
                ("items", presets.load_item_preset, "scan_items"),
                ("slots", presets.load_slot_preset, "scan_slots")):
            file = Path("presets") / kind / "broken.json"
            file.parent.mkdir(parents=True, exist_ok=True)
            inventory_before = dict(getattr(self.state, attribute))
            is_valid = {"scan_region": [0, 0, 10, 10], "click_pos": [5, 5]} if kind == "slots" else {}
            for data in ([], {"Gueltig": is_valid, "Defekt": None}):
                with self.subTest(kind=kind, data=data):
                    file.write_text(json.dumps(data), encoding="utf-8")
                    self.assertFalse(load(self.state, "broken"))
                    self.assertEqual(getattr(self.state, attribute), inventory_before)
                    self.assertEqual(scan_file.read_bytes(), before)

    def test_preset_meldet_speicherfehler(self):
        for kind, load, save in (
                ("items", presets.load_item_preset, "save_scan_items"),
                ("slots", presets.load_slot_preset, "save_scan_slots")):
            with self.subTest(kind=kind):
                file = Path("presets") / kind / "neu.json"
                file.parent.mkdir(parents=True, exist_ok=True)
                entry = {"scan_region": [0, 0, 10, 10], "click_pos": [5, 5]} if kind == "slots" else {}
                file.write_text(json.dumps({"Neu": entry}), encoding="utf-8")
                with patch.object(presets, save, return_value=False) as save_mock:
                    self.assertFalse(load(self.state, "neu"))
                save_mock.assert_called_once()

    def test_scan_speichern_faengt_fehler_beim_ordner_anlegen_ab(self):
        for save, cfg in (
                (item_scans.save_item_scan, self.scan),
                (boss_scans.save_boss_scan, BossScanConfig("Boss", owner_sequence="Alt")),
                (icon_scans.save_icon_scan, IconScanConfig("Icon", owner_sequence="Alt"))):
            with self.subTest(save=save.__name__), \
                    patch.object(Path, "mkdir", side_effect=PermissionError("locked")):
                self.assertFalse(save(cfg))

    def test_start_durchgang_raeumt_jede_dateiart_der_echten_struktur_auf(self):
        # Die Struktur, die die App wirklich schreibt — je Dateiart ein totes
        # Feld. Die Vertragssuite stellt nur Sequenz, Item-Scan und Bibliothek;
        # Boss-/Icon-Scans, Presets und die Config liefen nie durch einen Test.
        from autoclicker.persistence import sweep
        files = {
            "config.json": {"click_per_point": 2, "uralt": 1},
            "sequences/alt/boss_scans/wache.json":
                {"name": "Wache", "bosses": [{"name": "Drache", "uralt": 1}], "uralt": 1},
            "sequences/alt/boss_scans/bibliothek.json": [{"name": "Ork", "uralt": 1}],
            "sequences/alt/icon_scans/lupe.json": {"name": "Lupe", "uralt": 1},
            "presets/items/beute.json": {"Bogen": {"priority": 2, "uralt": 1}},
            "presets/slots/raster.json": {"S1": {"scan_region": [0, 0, 10, 10],
                                                 "click_pos": [5, 5], "uralt": 1}},
        }
        for name, data in files.items():
            Path(name).parent.mkdir(parents=True, exist_ok=True)
            Path(name).write_text(json.dumps(data), encoding="utf-8")

        first = sweep.sweep(write=True)
        self.assertEqual(sorted(p.as_posix() for p in first.changed), sorted(files))
        self.assertEqual((first.skipped, first.newer), ([], []))
        for name, data in files.items():
            with self.subTest(file=name):
                self.assertNotIn("uralt", Path(name).read_text(encoding="utf-8"))
                backup = sweep.backup_path(Path(name))
                self.assertTrue(backup.as_posix().startswith("backups/"))
                self.assertTrue(backup.exists(), "keine Sicherung vor dem Umschreiben")
                self.assertEqual(json.loads(backup.read_text(encoding="utf-8")), data)

        second = sweep.sweep(write=True)
        self.assertEqual(second.changed, [])
        self.assertEqual(second.current, len(files))

    def test_menuelisten_sind_sortiert_egal_was_das_dateisystem_liefert(self):
        # Fix 4909d72: die Menüs standen in Glob-Reihenfolge, also je nach
        # Dateisystem mal so, mal so. Hier liefert das „Dateisystem" verkehrt
        # herum — die Listen müssen trotzdem alphabetisch kommen.
        from autoclicker.persistence import _scan_store, sequences
        for name in ("b", "c", "a"):
            folder = Path(f"sequences/{name}")
            (folder / "item_scans").mkdir(parents=True, exist_ok=True)
            Path("sequences/a/item_scans").mkdir(parents=True, exist_ok=True)
            (folder / "sequence.json").write_text(json.dumps({"name": name.upper()}),
                                                  encoding="utf-8")
            Path(f"sequences/a/item_scans/{name}.json").write_text(
                json.dumps({"name": f"Scan {name}"}), encoding="utf-8")
            Path("presets/items").mkdir(parents=True, exist_ok=True)
            Path(f"presets/items/{name}.json").write_text("{}", encoding="utf-8")
        real_glob, real_iterdir = Path.glob, Path.iterdir

        def reversed_glob(path, pattern, *args, **kwargs):
            return iter(sorted(real_glob(path, pattern, *args, **kwargs), reverse=True))

        def reversed_iterdir(path):
            return iter(sorted(real_iterdir(path), reverse=True))

        with patch.object(Path, "glob", reversed_glob), \
                patch.object(Path, "iterdir", reversed_iterdir), \
                patch.object(sequences, "_seq_cache", []):
            seqs = [name for name, _ in sequences.list_available_sequences()]
            scans = [name for name, _ in _scan_store.list_scan_files("sequences/a/item_scans")]
            loaded = {}
            with redirect_stdout(io.StringIO()):
                _scan_store.load_all_scans("sequences/a/item_scans",
                                           lambda path: ItemScanConfig(path.stem), loaded, "Scan")
            item_presets = [name for name, _, _ in presets.list_item_presets()]
        self.assertEqual(seqs, ["A", "B", "C"])
        self.assertEqual(scans, ["Scan a", "Scan b", "Scan c"])
        self.assertEqual(list(loaded), ["a", "b", "c"])
        self.assertEqual(item_presets, ["a", "b", "c"])

    def test_item_preset_speichern_laden_loeschen(self):
        self.state.scan_items = {
            "Pfeil": ItemProfile("Pfeil", category="Munition", priority=2),
            "Bogen": ItemProfile("Bogen", category="Waffe", priority=1),
            "Stein": ItemProfile("Stein"),
        }
        self.assertTrue(presets.save_item_preset(self.state, "Beute"))
        stored = json.loads(Path("presets/items/beute.json").read_text(encoding="utf-8"))
        # Gespeichert nach Kategorie und Rang, ohne Kategorie zuletzt.
        self.assertEqual(list(stored), ["Pfeil", "Bogen", "Stein"])
        self.assertEqual(presets.list_item_presets()[0][::2], ("beute", 3))

        other = AutoClickerState()
        self.assertTrue(presets.load_item_preset(other, "Beute"))
        self.assertEqual({n: (i.category, i.priority) for n, i in other.scan_items.items()},
                         {"Pfeil": ("Munition", 2), "Bogen": ("Waffe", 1), "Stein": (None, 1)})

        self.assertTrue(presets.delete_item_preset("Beute"))
        self.assertFalse(Path("presets/items/beute.json").exists())
        self.assertEqual(presets.list_item_presets(), [])
        self.assertFalse(presets.delete_item_preset("Beute"))

        self.state.scan_items = {}
        self.assertFalse(presets.save_item_preset(self.state, "Leer"))
        self.assertFalse(Path("presets/items/leer.json").exists())

    def test_kaputte_boss_bibliothek_ersetzt_den_alten_bestand_durch_eine_leere(self):
        library = Path("sequences/alt/boss_scans/bibliothek.json")
        library.parent.mkdir(parents=True)
        library.write_text(json.dumps([{"name": "Ork"}]), encoding="utf-8")
        boss_scans.load_boss_library(self.state)
        self.assertEqual([b.name for b in self.state.boss_library], ["Ork"])
        for broken in ('{"name": "Ork"}', "kein json", '[1, 2]'):
            with self.subTest(broken=broken):
                self.state.boss_library = [BossProfile("Veraltet")]
                library.write_text(broken, encoding="utf-8")
                boss_scans.load_boss_library(self.state)
                self.assertEqual(self.state.boss_library, [])

    def test_boss_scans_laden_ersetzt_den_bestand_und_ueberspringt_kaputte(self):
        folder = Path("sequences/alt/boss_scans")
        folder.mkdir(parents=True)
        (folder / "wache.json").write_text(json.dumps({"name": "Wache"}), encoding="utf-8")
        (folder / "kaputt.json").write_text('{"name": "Kaputt", "bosses": 5}', encoding="utf-8")
        (folder / "bibliothek.json").write_text("[]", encoding="utf-8")
        self.state.boss_scans = {"Veraltet": BossScanConfig("Veraltet", owner_sequence="Alt")}
        boss_scans.load_all_boss_scans(self.state)
        self.assertEqual(list(self.state.boss_scans), ["Wache"])

    def test_boss_bibliothek_speichern_meldet_ohne_sequenz_und_bei_schreibfehler_false(self):
        self.state.boss_library = [BossProfile("Ork")]
        self.assertTrue(boss_scans.save_boss_library(self.state))
        with patch.object(boss_scans, "atomic_write", side_effect=OSError("voll")):
            self.assertFalse(boss_scans.save_boss_library(self.state))
        self.state.active_sequence = None
        self.assertFalse(boss_scans.save_boss_library(self.state))

    def test_neuer_bester_schiebt_nur_seine_kategorie_nach_hinten(self):
        self.scan.items[0].category = "Waffe"
        self.scan.items[1].category = "Holz"
        self.scan.items.append(ItemProfile("C", category="Waffe", priority=2))
        item_scans.bind_item_scan_context(self.state, self.scan.name)
        self.assertEqual(scan_views.get_existing_categories(self.state), ["Holz", "Waffe"])
        self.assertEqual(scan_views.shift_category_priorities(self.state, "Waffe"), 2)
        self.assertEqual({i.name: i.priority for i in self.state.scan_items.values()},
                         {"A": 10, "B": 1, "C": 3})
        scan_file = Path("sequences/alt/item_scans/inventar.json")
        self.assertTrue(scan_file.exists(), "Verschiebung nicht gespeichert")
        stored = json.loads(scan_file.read_text(encoding="utf-8"))
        self.assertEqual(stored["items"]["C"]["priority"], 3)
        self.assertEqual(scan_views.shift_category_priorities(self.state, ""), 0)

    def test_ansichten_ohne_gewaehlten_scan_speichern_nicht(self):
        self.state.active_item_scan = ""
        self.assertFalse(scan_views.save_scan_items(self.state))
        self.assertFalse(scan_views.save_scan_slots(self.state))
        self.assertFalse(Path("sequences/alt/item_scans").exists())

    def test_absturz_beim_schreiben_laesst_die_alte_datei_stehen(self):
        from autoclicker.utils import atomic_write
        import autoclicker.utils.parsing as parsing
        target = Path("daten/werte.json")
        atomic_write(target, '{"a": 1}')
        for broken in ("fsync", "replace"):
            with self.subTest(broken=broken):
                with patch.object(parsing.os, broken, side_effect=OSError("Platte voll")), \
                        patch.object(parsing.time, "sleep"):
                    with self.assertRaises(OSError):
                        atomic_write(target, '{"a": 2}')
                self.assertTrue(target.exists(), "die alte Datei ist weg")
                self.assertEqual(target.read_text(encoding="utf-8"), '{"a": 1}')
                self.assertEqual([p.name for p in target.parent.iterdir()], ["werte.json"])
        atomic_write(target, b"\x00bin")
        self.assertEqual(target.read_bytes(), b"\x00bin")

    def test_sicherungspfad_spiegelt_den_ordner_auch_bei_absoluten_pfaden(self):
        from autoclicker.persistence import sweep
        inside = Path.cwd() / "sequences" / "farm" / "item_scans" / "beutel.json"
        self.assertEqual(sweep.backup_path(inside).as_posix(),
                         "backups/sequences/farm/item_scans/beutel.json.bak")
        self.assertEqual(sweep.backup_path(Path("sequences/farm/boss_scans/beutel.json"))
                         .as_posix(), "backups/sequences/farm/boss_scans/beutel.json.bak")
        outside = Path(tempfile.gettempdir()).resolve().parent / "fremd" / "x.json"
        self.assertEqual(sweep.backup_path(outside).as_posix(), "backups/x.json.bak")

    def test_start_durchgang_laesst_eine_datei_aus_einer_neueren_fassung_stehen(self):
        from autoclicker.persistence import sweep
        from autoclicker.persistence.schema import SCHEMA_VERSION
        path = Path("sequences/neu/sequence.json")
        path.parent.mkdir(parents=True)
        text = json.dumps({"name": "Neu", "schema_version": SCHEMA_VERSION + 1,
                           "kommt_spaeter": [1, 2]})
        path.write_text(text, encoding="utf-8")
        result = sweep.sweep(write=True)
        self.assertEqual(result.newer, [(path, SCHEMA_VERSION + 1)])
        self.assertEqual(result.changed, [])
        self.assertEqual(path.read_text(encoding="utf-8"), text)
        self.assertFalse(Path("backups").exists())

    def test_session_log_ohne_schreibbaren_ordner_meldet_false_statt_zu_werfen(self):
        import time
        from autoclicker.session_log import SessionLog
        Path("blockiert").write_text("eine Datei, kein Ordner", encoding="utf-8")
        log = SessionLog(Path("blockiert/log.csv"), time.time())
        self.assertFalse(log.open())
        log.log("click")  # ohne offene Datei: still, kein Wurf
        good = SessionLog(Path("logs/a.csv"), time.time())
        self.assertTrue(good.open())
        good.log("click", "Knopf", 1, 2)
        self.assertTrue(good.open())  # erneutes Öffnen beginnt die Datei neu
        good.close()
        lines = Path("logs/a.csv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)


class StudioScanEditingTest(unittest.TestCase):
    """Verschieben, Angleichen, Direktgriffe und Löschen im Scans-Reiter."""

    def setUp(self):
        from autoclicker.editors.sequence_studio.scan_contract import KIND_SLOT
        from autoclicker.models import ItemSlot
        self.cwd = os.getcwd()
        self.temp = tempfile.TemporaryDirectory()
        os.chdir(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(os.chdir, self.cwd)
        redirect = redirect_stdout(io.StringIO())
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)
        self.bridge = StudioBridge(
            Sequence(name="Alt"), Path("sequences/alt/sequence.json"), "sequences")
        self.bridge._scan_loaded = True
        slots = [ItemSlot("A", (0, 0, 20, 20), (4, 6)),
                 ItemSlot("B", (100, 0, 122, 22), (111, 11)),
                 ItemSlot("C", (200, 0, 240, 40), (220, 20))]
        self.bridge.slots = {s.name: s for s in slots}
        self.bridge.items = {"Bogen": ItemProfile("Bogen"),
                             "Pfeil": ItemProfile("Pfeil")}
        scan = ItemScanConfig("Inventar", slots=slots,
                              items=list(self.bridge.items.values()), owner_sequence="Alt")
        self.bridge.scans = {scan.name: scan}
        self.bridge.open_scan = scan.name
        self.bridge.scan_kind = KIND_SLOT

    def _geometry(self):
        return {n: (s.scan_region, s.click_pos) for n, s in self.bridge.slots.items()}

    def test_unlesbare_prioritaet_laesst_das_item_auf_seinem_rang(self):
        """Ohne lesbare Zahl fiel jedes erkannte Item beim Lernen auf P1."""
        item = self.bridge.items["Bogen"]
        item.category, item.priority = "Waffe", 5
        for value in ("", None, "abc"):
            self.assertEqual(self.bridge._priority_place("Waffe", value, exclude=item), (5, 0))
        self.assertEqual(self.bridge._priority_place("Waffe", ""), (1, 0))

    def test_verschieben_nimmt_flaeche_und_klickpunkt_mit_und_ist_ein_schritt(self):
        before = self._geometry()
        self.bridge._selection = ["A", "B"]
        self.bridge.scan_move({"dx": 5, "dy": -3})
        # Eine gehaltene Pfeiltaste: weitere Schritte ohne eigenen Rückgängig-Stand.
        self.bridge.scan_move({"dx": 1, "dy": 0, "counts": False})
        after = self._geometry()
        for name in ("A", "B"):
            (x1, y1, x2, y2), (kx, ky) = before[name]
            self.assertEqual(after[name], ((x1 + 6, y1 - 3, x2 + 6, y2 - 3), (kx + 6, ky - 3)))
        self.assertEqual(after["C"], before["C"])
        # Der Scan selbst sieht dieselben Objekte — gespeichert wird, was dort steht.
        self.assertEqual(self.bridge.scans["Inventar"].slots[0].click_pos, (10, 3))
        self.bridge.scan_undo()
        self.assertEqual(self._geometry(), before)

    def test_angleichen_zieht_auf_den_median_und_laesst_die_mitte_stehen(self):
        before = self._geometry()
        self.bridge._selection = ["A", "B", "C"]
        self.bridge.scan_align_size()
        after = self._geometry()
        for name, ((x1, y1, x2, y2), click) in before.items():
            region, new_click = after[name]
            self.assertEqual((region[2] - region[0], region[3] - region[1]), (22, 22))
            self.assertEqual(((region[0] + region[2]) // 2, (region[1] + region[3]) // 2),
                             ((x1 + x2) // 2, (y1 + y2) // 2))
            self.assertEqual(new_click, click)
        self.bridge.scan_undo()
        self.assertEqual(self._geometry(), before)

    def test_direktgriff_setzt_klickpunkt_nur_am_slot_unter_dem_zeiger(self):
        from autoclicker.editors.sequence_studio.scan_contract import KIND_SLOT
        before = self._geometry()
        state = self.bridge.scan_direct({"x": 230, "y": 30, "what": "click"})
        self.assertEqual(self.bridge.slots["C"].click_pos, (230, 30))
        self.assertEqual((self.bridge.scan_kind, self.bridge.scan_name), (KIND_SLOT, "C"))
        self.assertEqual(self.bridge._selection, ["C"])
        self.assertEqual({n: g for n, g in self._geometry().items() if n != "C"},
                         {n: g for n, g in before.items() if n != "C"})
        self.assertNotEqual(state["status"]["kind"], "err")
        # Daneben: nichts geändert, kein Rückgängig-Stand.
        undo_depth = len(self.bridge._undo)
        self.bridge.scan_direct({"x": 500, "y": 500, "what": "click"})
        self.assertEqual(len(self.bridge._undo), undo_depth)
        self.bridge.scan_undo()
        self.assertEqual(self._geometry(), before)

    def test_item_loeschen_nimmt_es_aus_dem_scan_und_laesst_die_vorlage_liegen(self):
        from autoclicker.editors.sequence_studio.scan_contract import KIND_ITEM
        template = Path("sequences/alt/templates/bogen.png")
        template.parent.mkdir(parents=True)
        template.write_bytes(b"png")
        self.bridge.items["Bogen"].template = template.name
        self.bridge.scan_kind, self.bridge.scan_name = KIND_ITEM, "Bogen"
        self.bridge.scan_item_delete()
        self.assertNotIn("Bogen", self.bridge.items)
        self.assertEqual(self.bridge.scans["Inventar"].item_names, ["Pfeil"])
        self.assertTrue(template.exists())
        self.bridge.scan_undo()
        self.assertEqual(self.bridge.scans["Inventar"].item_names, ["Bogen", "Pfeil"])

    def test_boss_und_icon_scan_loeschen_entfernt_die_datei(self):
        for kind in ("boss", "icon"):
            with self.subTest(kind=kind):
                new = getattr(self.bridge, f"{kind}_scan_new")
                delete = getattr(self.bridge, f"{kind}_scan_delete")
                scans = lambda: getattr(self.bridge, f"{kind}_scans")  # noqa: E731
                new({"name": "Behalten"})
                new({"name": "Weg"})
                folder = Path(f"sequences/alt/{kind}_scans")
                self.assertEqual(self.bridge.scan_save()["status"]["kind"], "ok")
                state = delete({"name": "Weg"})
                self.assertEqual(list(scans()), ["Behalten"])
                self.assertTrue((folder / "weg.json").is_file())
                self.assertTrue(state["dirty"])
                self.assertEqual(self.bridge.scan_save()["status"]["kind"], "ok")
                self.assertFalse((folder / "weg.json").exists())
                self.assertTrue((folder / "behalten.json").exists())
                self.assertEqual(getattr(self.bridge, f"{kind}_open"), "Behalten")
                self.assertEqual(state["status"]["kind"], "warn")
                # Zurück holt die Konfiguration, die Datei schreibt erst das Speichern.
                self.bridge.scan_undo()
                self.assertEqual(sorted(scans()), ["Behalten", "Weg"])

    def test_scan_loeschen_nennt_die_bloecke_die_ihn_noch_rufen(self):
        # Ohne diese Zeile zeigen Blöcke nach dem Löschen still ins Leere; der Lauf
        # überspringt sie. Gesagt wird es, solange STRG+Z noch hilft.
        from autoclicker.models import SequenceStep
        from autoclicker.editors.sequence_studio.model import LANE_LOOP, Lane
        lane = Lane(LANE_LOOP, "Loop 1")
        self.bridge.board.lanes.append(lane)
        for kind in ("boss", "icon"):
            with self.subTest(kind=kind):
                getattr(self.bridge, f"{kind}_scan_new")({"name": "Weg"})
                getattr(self.bridge, f"{kind}_scan_new")({"name": "Frei"})
                lane.steps[:] = [SequenceStep(name="a"),
                                 SequenceStep(name="b", **{f"{kind}_scan": "Weg"})]
                delete = getattr(self.bridge, f"{kind}_scan_delete")
                text = delete({"name": "Weg"})["status"]["text"]
                self.assertIn(f"{lane.name} #2", text)
                self.assertIn("übersprungen", text)
                text = delete({"name": "Frei"})["status"]["text"]
                self.assertNotIn("Noch benutzt", text)

    def test_slot_felder_aendern_nur_bei_echter_aenderung_und_normalisieren(self):
        slot = self.bridge.slots["A"]
        self.assertEqual(self.bridge.scan_slot_set(
            {"name": "Z", "field": "active", "value": False})["status"]["kind"], "err")
        depth = len(self.bridge._undo)
        self.bridge.scan_slot_set({"name": "A", "field": "active", "value": slot.enabled})
        self.assertEqual(len(self.bridge._undo), depth)
        self.bridge.scan_slot_set({"name": "A", "field": "active", "value": False})
        self.assertFalse(slot.enabled)
        self.assertEqual(len(self.bridge._undo), depth + 1)
        self.bridge.scan_slot_set({"name": "A", "field": "x1", "value": 50})
        self.assertEqual(slot.scan_region, (20, 0, 50, 20))
        self.bridge.scan_slot_set({"name": "A", "field": "ky", "value": 9})
        self.assertEqual(slot.click_pos, (4, 9))
        self.bridge.scan_slot_set({"name": "A", "field": "color", "value": "#102030"})
        self.assertEqual(slot.slot_color, (16, 32, 48))
        self.assertEqual(self.bridge.scan_slot_set(
            {"name": "A", "field": "farbe", "value": 1})["status"]["kind"], "err")

    def test_hintergrund_messen_misst_jeden_gewaehlten_slot_an_sich_selbst(self):
        self.assertEqual(self.bridge.scan_selection_color()["status"]["kind"], "warn")
        self.bridge._selection = ["A", "B", "C"]
        self.bridge._photo = None
        self.assertEqual(self.bridge.scan_selection_color()["status"]["kind"], "warn")
        self.bridge._photo = object()
        colors = {(2, 2): (1, 1, 1), (102, 2): (2, 2, 2), (202, 2): None}
        with patch.object(self.bridge, "_photo_color", side_effect=lambda x, y: colors[(x, y)]):
            answer = self.bridge.scan_selection_color()
        self.assertEqual(self.bridge.slots["A"].slot_color, (1, 1, 1))
        self.assertEqual(self.bridge.slots["B"].slot_color, (2, 2, 2))
        self.assertIsNone(self.bridge.slots["C"].slot_color)
        self.assertIn("1 liegen ausserhalb", answer["status"]["text"])
    def test_item_konfidenz_wird_auf_null_bis_eins_begrenzt(self):
        item = self.bridge.items["Bogen"]
        for value, expected in ((1.7, 1.0), (-0.2, 0.0), ("", 0.0), ("0.85", 0.85)):
            self.bridge.scan_item_set({"name": "Bogen", "field": "confidence", "value": value})
            self.assertEqual(item.min_confidence, expected)

    def test_fensterquelle_kommt_nur_mit_titel_und_gefundenem_fenster_zurueck(self):
        cfg = self.bridge.scans["Inventar"]
        self.bridge.scan_window_id = 77
        self.assertFalse(self.bridge._window_source_restore(None))
        self.assertEqual(self.bridge.scan_window_id, 0)
        self.assertFalse(self.bridge._window_source_restore(cfg))     # ohne Titel
        cfg.capture_window_title = "Idle Clans"
        cfg.capture_window_rect = (10, 20, 810, 620)
        self.bridge.scan_area = None
        with patch("autoclicker.winapi.resolve_window", return_value=None):
            self.assertFalse(self.bridge._window_source_restore(cfg))
        self.assertEqual(self.bridge.scan_area, (10, 20, 810, 620))
        self.assertEqual(self.bridge.scan_window_id, 0)
        self.bridge.scan_area = (0, 0, 50, 50)
        with patch("autoclicker.winapi.resolve_window",
                   return_value=("Idle Clans", (10, 20, 810, 620), 4242)) as resolve:
            self.assertTrue(self.bridge._window_source_restore(cfg))
        resolve.assert_called_once_with("Idle Clans", 0, (10, 20, 810, 620))
        self.assertEqual(self.bridge.scan_window_id, 4242)
        self.assertEqual(self.bridge.scan_area, (0, 0, 50, 50))

    def test_ein_bild_ueber_den_ganzen_desktop_ist_kein_bereich(self):
        with patch("autoclicker.winapi.get_virtual_desktop", return_value=(-1920, 0, 1920, 1080)):
            self.assertIsNone(self.bridge._area_or_fullscreen((-1920, 0, 1920, 1080)))
            self.assertEqual(self.bridge._area_or_fullscreen((0, 0, 1920, 1080)),
                             (0, 0, 1920, 1080))
        with patch("autoclicker.winapi.get_virtual_desktop", return_value=None):
            self.assertEqual(self.bridge._area_or_fullscreen((1, 2, 3, 4)), (1, 2, 3, 4))

    @needs_pillow
    def test_gemerktes_bild_bringt_seinen_ursprung_als_bereich_mit(self):
        from PIL import Image
        from autoclicker.editors.scan_services import remember_photo
        path = self.bridge._photo_path("Inventar")
        self.assertTrue(remember_photo(path, Image.new("RGBA", (40, 30), (1, 2, 3, 255)),
                                       -1920, 15))
        with patch("autoclicker.winapi.get_virtual_desktop", return_value=(-1920, 0, 1920, 1080)):
            self.assertTrue(self.bridge._photo_load("Inventar"))
        self.assertEqual(self.bridge.scan_area, (-1920, 15, -1880, 45))
        self.assertEqual(self.bridge._photo.mode, "RGB")
        self.assertEqual((self.bridge._photo_info["left"], self.bridge._photo_info["top"]),
                         (-1920, 15))
        self.assertFalse(self.bridge._photo_load("Fehlt"))
        self.assertIsNone(self.bridge._photo)
        self.assertIsNone(self.bridge.scan_area)
        self.assertEqual(self.bridge._photo_image, "")

class StudioBoardEditingTest(unittest.TestCase):
    """Restliche Lücken aus dem Abdeckungsbericht: Board, Phasen und Punkte im Studio."""

    def setUp(self):
        from autoclicker.models import ClickPoint, LoopPhase, SequenceStep, WaitCondition
        self.cwd = os.getcwd()
        self.temp = tempfile.TemporaryDirectory()
        os.chdir(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(os.chdir, self.cwd)
        redirect = redirect_stdout(io.StringIO())
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)
        steps = [SequenceStep(point_id=1, wait_condition=WaitCondition(point_id=1),
                              verify_condition=WaitCondition(point_id=3)),
                 SequenceStep(point_id=2)]
        points = [ClickPoint(10, 20, "Bank", 1, (1, 2, 3)),
                  ClickPoint(30, 40, "Tor", 2, (4, 5, 6)),
                  ClickPoint(50, 60, "Prüf", 3, (7, 8, 9))]
        seq = Sequence(name="Brett", loop_phases=[LoopPhase("A", steps=steps)],
                       points=points)
        self.bridge = StudioBridge(seq, Path("sequences/brett/sequence.json"), "sequences")
        self.bridge._dirty = False
        self.loop = self.bridge.board.lanes[1]

    def _select(self, row):
        self.bridge._selection_set(self.loop, row)

    def test_fehlende_stelle_haelt_den_start_auf_und_nennt_den_block(self):
        """„Trotzdem starten“ stand als Knopf da und wurde danach abgelehnt."""
        self.assertEqual(self.bridge._stops_start(self.loop.steps), "")
        self.loop.steps[1].point_id = 99
        self.assertEqual(self.bridge._stops_start(self.loop.steps), "A · Block 2: Stelle fehlt.")
        self.assertEqual(self.bridge._stops_start(self.loop.steps[:1]), "")

    def test_block_anhaengen_waehlt_ihn_und_lehnt_unbekannte_phase_ab(self):
        answer = self.bridge.block_append({"phase": "x"})
        self.assertEqual(answer["status"]["kind"], "err")
        self.assertEqual(len(self.loop.steps), 2)
        self.bridge.block_append({"phase": 1})
        self.assertEqual(len(self.loop.steps), 3)
        self.assertIsNone(self.loop.steps[2].point_id)
        self.assertIs(self.bridge.sel_lane, self.loop)
        self.assertEqual(self.bridge.sel_rows, {2})

    def test_punkt_einsetzen_baut_den_block_mit_point_id_an_einer_gueltigen_stelle(self):
        answer = self.bridge.point_insert({"phase": 1, "point": 99})
        self.assertEqual(answer["status"]["kind"], "err")
        self.assertEqual(len(self.loop.steps), 2)
        self.bridge.point_insert({"phase": 1, "point": 2, "row": 99})
        self.assertEqual(self.loop.steps[2].point_id, 2)
        self.assertEqual((self.loop.steps[2].x, self.loop.steps[2].y), (30, 40))
        self.bridge.point_insert({"phase": 1, "point": 3, "row": -5})
        self.assertEqual(self.loop.steps[0].point_id, 3)
        self.assertEqual(self.bridge.sel_rows, {0})

    def test_phase_anlegen_und_ihre_felder_pruefen(self):
        lanes = len(self.bridge.board.lanes)
        self.bridge.phase_append()
        self.assertEqual(len(self.bridge.board.lanes), lanes + 1)
        init = self.bridge.board.lanes[0]
        answer = self.bridge.phase_set({"phase": 0, "field": "name", "value": "Neu"})
        self.assertEqual(answer["status"]["kind"], "warn")
        self.assertNotEqual(init.name, "Neu")
        self.bridge.phase_set({"phase": 1, "field": "name", "value": "  "})
        self.assertEqual(self.loop.name, "A")
        self.bridge.phase_set({"phase": 1, "field": "name", "value": " Farm "})
        self.assertEqual(self.loop.name, "Farm")
        self.bridge.phase_set({"phase": 1, "field": "repeat", "value": -2})
        self.assertEqual(self.loop.repeat, 1)
        self.bridge.phase_set({"phase": 1, "field": "start", "value": "7:30"})
        self.assertEqual(self.loop.scheduled_start, "07:30")
        answer = self.bridge.phase_set({"phase": 1, "field": "start", "value": "25:00"})
        self.assertEqual(answer["status"]["kind"], "warn")
        self.assertEqual(self.loop.scheduled_start, "07:30")
        self.bridge.phase_set({"phase": 1, "field": "start", "value": ""})
        self.assertIsNone(self.loop.scheduled_start)
        answer = self.bridge.phase_set({"phase": 1, "field": "farbe", "value": 1})
        self.assertEqual(answer["status"]["kind"], "err")
        answer = self.bridge.phase_set({"phase": 42, "field": "repeat", "value": 3})
        self.assertEqual(answer["status"]["kind"], "err")

    def test_screenshot_bereich_nimmt_nur_vier_ganze_zahlen(self):
        step = self.loop.steps[1]
        self.bridge.block_area({"values": [1, 2, 3, 4]})
        self.assertIsNone(step.screenshot_region)     # nichts gewählt: nichts gesetzt
        self._select(1)
        self.bridge.block_area({"values": ["5", 6, 7, 8, 9]})
        self.assertEqual(step.screenshot_region, (5, 6, 7, 8))
        answer = self.bridge.block_area({"values": ["a", 1, 2, 3]})
        self.assertEqual(answer["status"]["kind"], "warn")
        self.assertEqual(step.screenshot_region, (5, 6, 7, 8))
        self.bridge.block_area({"values": None})
        self.assertIsNone(step.screenshot_region)

    def test_neuer_punkt_am_block_zieht_nur_den_eigenen_trigger_mit(self):
        step = self.loop.steps[0]
        self._select(0)
        answer = self.bridge.block_point({"point": 99})
        self.assertEqual(answer["status"]["kind"], "warn")
        self.assertEqual(step.point_id, 1)
        self.bridge.block_point({"point": 2})
        self.assertEqual(step.point_id, 2)
        self.assertEqual(step.wait_condition.point_id, 2)
        self.assertEqual(step.wait_condition.pixel, (30, 40))
        self.assertEqual(step.verify_condition.point_id, 3)
        self.assertEqual((step.x, step.y), (30, 40))

    def test_block_ohne_eigene_stelle_bekommt_keinen_punkt(self):
        step = self.loop.steps[1]
        step.key_press = "a"
        self._select(1)
        answer = self.bridge.block_point({"point": 3})
        self.assertEqual(answer["status"]["kind"], "warn")
        self.assertEqual(step.point_id, 2)

    def test_punkt_setzen_verschiebt_alle_schritte_und_lehnt_unsinn_ab(self):
        answer = self.bridge.point_set({"point": 1, "field": "x", "value": "abc"})
        self.assertEqual(answer["status"]["kind"], "warn")
        self.assertEqual(self.bridge._point(1).x, 10)
        answer = self.bridge.point_set({"point": 1, "field": "z", "value": 1})
        self.assertEqual(answer["status"]["kind"], "err")
        answer = self.bridge.point_set({"point": 77, "field": "x", "value": 1})
        self.assertEqual(answer["status"]["kind"], "warn")
        self.bridge.point_set({"point": 1, "field": "x", "value": 111})
        self.assertEqual(self.loop.steps[0].x, 111)
        self.assertEqual(self.loop.steps[0].wait_condition.pixel, (111, 20))
        self.bridge.point_set({"point": 1, "field": "color", "value": "#0A0B0C"})
        self.assertEqual(self.bridge._point(1).color, (10, 11, 12))
        self.assertEqual(self.loop.steps[0].wait_condition.color, (10, 11, 12))
        self.bridge.point_set({"point": 1, "field": "color", "value": ""})
        self.assertIsNone(self.bridge._point(1).color)

    def test_werkzeug_punkt_setzen_legt_nur_bei_einer_aenderung_ein_zurueck_ab(self):
        before = len(self.bridge._edit_undo)
        self.assertFalse(self.bridge.tool_point_set({"point_id": 9, "field": "x", "value": 1})["ok"])
        self.assertFalse(self.bridge.tool_point_set({"point_id": 2, "field": "x", "value": "?"})["ok"])
        self.assertFalse(self.bridge.tool_point_set({"point_id": 2, "field": "z", "value": 1})["ok"])
        self.assertEqual(len(self.bridge._edit_undo), before)
        self.assertEqual(self.bridge._point(2).x, 30)
        self.assertTrue(self.bridge.tool_point_set({"point_id": 2, "field": "y", "value": 44})["ok"])
        self.assertTrue(self.bridge.tool_point_set({"point_id": 2, "field": "name", "value": " Tür "})["ok"])
        self.assertEqual(self.bridge._point(2).name, "Tür")
        self.assertEqual(self.loop.steps[1].y, 44)
        self.assertEqual(len(self.bridge._edit_undo), before + 2)

    def test_klick_runde_fehlt_und_weg_gehen_als_eigener_befehl(self):
        with patch("autoclicker.mailbox.send_command", return_value=False):
            self.assertFalse(self.bridge.reclick_edit({"what": "remove"})["ok"])
        with patch("autoclicker.mailbox.send_command", return_value=True) as send:
            self.assertTrue(self.bridge.reclick_edit({"what": "remove"})["ok"])
            self.bridge.reclick_edit({"what": "irgendwas"})
        self.assertEqual([c.kwargs["what"] for c in send.call_args_list], ["remove", "add"])
        self.assertTrue(all(c.args == ("reclick_edit",) for c in send.call_args_list))

    def test_farbanalyse_ist_waehrend_eines_laufs_gesperrt(self):
        from autoclicker import imaging
        with patch.object(self.bridge, "_running", return_value=True), \
                patch.object(self.bridge, "_await_position", return_value=(1, 2, "")), \
                patch.object(imaging, "analyze_screen_colors",
                             return_value={(10, 20, 30): 3}) as analyze:
            self.assertFalse(self.bridge.tool_colors({"kind": "fullscreen"})["ok"])
        analyze.assert_not_called()
        with patch.object(self.bridge, "_running", return_value=False):
            self.assertFalse(self.bridge.tool_colors({"kind": "regenbogen"})["ok"])
            with patch.object(self.bridge, "_await_position",
                              return_value=(None, None, "Abgebrochen")), \
                    patch.object(imaging, "analyze_screen_colors") as analyze:
                self.assertFalse(self.bridge.tool_colors({"kind": "fullscreen"})["ok"])
            analyze.assert_not_called()
            with patch.object(self.bridge, "_await_position", return_value=(1, 2, "")), \
                    patch.object(imaging, "analyze_screen_colors",
                                 return_value={(10, 20, 30): 3, (1, 1, 1): 1}):
                answer = self.bridge.tool_colors({"kind": "fullscreen"})
        self.assertTrue(answer["ok"])
        self.assertIsNone(answer["region"])
        self.assertEqual(len(answer["colors"]), 2)


class StudioDetectionFieldsTest(unittest.TestCase):
    """Restliche Lücken: Felder von Boss-Scans und Bossen, OCR- und LLM-Lampe."""

    def setUp(self):
        from autoclicker.models import ClickPoint
        self.cwd = os.getcwd()
        self.temp = tempfile.TemporaryDirectory()
        os.chdir(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(os.chdir, self.cwd)
        redirect = redirect_stdout(io.StringIO())
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)
        Path("sequences/s/templates").mkdir(parents=True)
        seq = Sequence(name="S", points=[ClickPoint(70, 80, "Knopf", 5)])
        self.bridge = StudioBridge(seq, Path("sequences/s/sequence.json"), "sequences")
        self.bridge.boss_scan_new({"name": "Farm"})
        self.bridge.boss_new({"name": "Drache"})
        self.cfg = self.bridge.boss_scans["Farm"]
        self.boss = self.cfg.bosses[0]

    def _kind(self, answer):
        return answer["status"]["kind"]

    def test_boss_scan_felder_pruefen_ihre_eingabe(self):
        old = self.cfg.color_tolerance
        self.assertEqual(self._kind(self.bridge.boss_scan_set(
            {"name": "Farm", "field": "tolerance", "value": "viel"})), "err")
        self.assertEqual(self.cfg.color_tolerance, old)
        self.bridge.boss_scan_set({"name": "Farm", "field": "tolerance", "value": -4})
        self.assertEqual(self.cfg.color_tolerance, 0)
        self.bridge.boss_scan_set({"name": "Farm", "field": "use_llm", "value": 1})
        self.assertIs(self.cfg.use_llm, True)
        self.bridge.boss_scan_set({"name": "Farm", "field": "default_scan", "value": ""})
        self.assertIsNone(self.cfg.default_scan)
        self.assertEqual(self._kind(self.bridge.boss_scan_set(
            {"name": "Farm", "field": "farbe", "value": 1})), "err")
        self.assertEqual(self._kind(self.bridge.boss_scan_set(
            {"name": "Gibts nicht", "field": "tolerance", "value": 3})), "warn")

    def test_boss_felder_marker_klickpunkt_und_grenzen(self):
        self.assertEqual(self._kind(self.bridge.boss_set(
            {"field": "confidence", "value": 0})), "err")
        self.bridge.boss_set({"field": "marker", "value": ["#FF0000", "kaputt", "#00FF00"]})
        self.assertEqual(self.boss.marker_colors, [(255, 0, 0), (0, 255, 0)])
        self.bridge.boss_set({"field": "point", "value": 5})
        self.assertEqual((self.boss.action_point_id, self.boss.action_x, self.boss.action_y),
                         (5, 70, 80))
        self.bridge.boss_set({"field": "point", "value": 6})
        self.assertEqual((self.boss.action_x, self.boss.action_y), (0, 0))
        self.bridge.boss_set({"field": "template", "value": ""})
        self.assertIsNone(self.boss.template)
        self.assertEqual(self._kind(self.bridge.boss_set(
            {"field": "tolerance", "value": "x"})), "err")
        self.bridge.boss_set({"field": "delay", "value": 0})
        self.assertEqual(self.boss.action_delay, 0)
        self.bridge.boss_new({"name": "Golem"})
        answer = self.bridge.boss_set({"name": "Golem", "field": "name", "value": "Drache"})
        self.assertEqual(self._kind(answer), "warn")
        self.assertEqual([b.name for b in self.cfg.bosses], ["Drache", "Golem"])

    def test_ocr_lampe_unterscheidet_kein_backend_von_bereit(self):
        from autoclicker import ocr
        with patch.object(ocr, "available_backends", return_value=[]):
            answer = self.bridge.ocr_check()
        self.assertEqual(self._kind(answer), "warn")
        self.assertFalse(self.bridge._ocr_state["present"])
        with patch.object(ocr, "available_backends", return_value=["tesseract"]):
            answer = self.bridge.ocr_check()
        self.assertEqual(self._kind(answer), "ok")
        self.assertEqual(self.bridge._ocr_state["backends"], ["tesseract"])

    def test_llm_lampe_meldet_nicht_erreichbar_mit_grund(self):
        with patch("autoclicker.llm_vision.test_connection",
                   return_value=(False, "Modell fehlt")):
            answer = self.bridge.llm_check()
        self.assertEqual(self._kind(answer), "warn")
        self.assertEqual(self.bridge._llm_state["reason"], "Modell fehlt")
        self.assertFalse(self.bridge._llm_state["reachable"])
        with patch("autoclicker.llm_vision.test_connection", return_value=(True, "Verbunden")):
            answer = self.bridge.llm_check()
        self.assertEqual(self._kind(answer), "ok")
        self.assertEqual(self.bridge._llm_state["reason"], "")


class StudioRemoteCheckTest(unittest.TestCase):
    """Restliche Lücke: „Verbindung prüfen“ im Fernstart-Reiter."""

    def setUp(self):
        self.cwd = os.getcwd()
        self.temp = tempfile.TemporaryDirectory()
        os.chdir(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(os.chdir, self.cwd)
        self.bridge = StudioBridge(Sequence(name="S"), Path("sequences/s/sequence.json"),
                                   "sequences")

    def _check(self, settings, me=None, channel=None, messages=(), offset=None, error=None):
        from autoclicker.remote import discord, settings as remote_settings
        made = []

        class Client:
            def __init__(self, token):
                made.append(token)
                self.clock_offset = offset

            def me(self):
                if error is not None:
                    raise discord.DiscordError(error, "Zeitüberschreitung")
                return me or {"username": "Wächter"}

            def channel(self, channel_id):
                return channel or {"name": "raid"}

            def messages(self, channel_id, limit=10):
                return list(messages)

        with patch.object(remote_settings, "load_settings", return_value=settings), \
                patch.object(discord, "DiscordClient", Client):
            return self.bridge.remote_check(), made

    def _settings(self, **fields):
        from autoclicker.remote.settings import RemoteSettings
        return RemoteSettings(**fields)

    def test_ohne_lesbare_datei_oder_token_wird_discord_gar_nicht_gefragt(self):
        answer, made = self._check(self._settings(error="kaputt"))
        self.assertEqual((answer["ok"], answer["kind"], answer["message"]), (False, "err", "kaputt"))
        answer, made = self._check(self._settings(channel_id="1"))
        self.assertEqual((answer["ok"], answer["kind"]), (False, "warn"))
        self.assertEqual(made, [])

    def test_token_ohne_kanal_ist_halb_fertig(self):
        answer, made = self._check(self._settings(token="t"))
        self.assertEqual((answer["ok"], answer["kind"]), (True, "warn"))
        self.assertIn("Kanal-ID", answer["message"])
        self.assertEqual(made, ["t"])

    def test_fehler_von_discord_werden_nach_ursache_benannt(self):
        texts = {}
        for status in (401, 403, 404, 0):
            answer, _made = self._check(self._settings(token="t", channel_id="1"), error=status)
            self.assertEqual((answer["ok"], answer["kind"]), (False, "err"))
            texts[status] = answer["message"]
        self.assertIn("Token", texts[401])
        self.assertIn("Kanal nicht erreichbar", texts[403])
        self.assertEqual(texts[403], texts[404])
        self.assertIn("Zeitüberschreitung", texts[0])

    def test_leere_nachrichten_von_menschen_heissen_inhalts_schalter_aus(self):
        ready = self._settings(token="t", channel_id="1")
        stripped = [{"author": {"id": "1"}, "content": ""}]
        answer, _made = self._check(ready, messages=stripped)
        self.assertEqual(answer["kind"], "warn")
        self.assertIn("Message Content Intent", answer["message"])
        # Leere Nachrichten eines Bots sagen darüber nichts.
        answer, _made = self._check(ready, messages=[{"author": {"bot": True}}])
        self.assertEqual(answer["kind"], "ok")
        answer, _made = self._check(ready, messages=stripped + [{"content": "!start raid"}])
        self.assertEqual(answer["kind"], "ok")

    def test_uhr_warnt_erst_ueber_zwei_sekunden_abweichung(self):
        ready = self._settings(token="t", channel_id="1")
        self.assertEqual(self._check(ready, offset=-2)[0]["kind"], "ok")
        self.assertEqual(self._check(ready, offset=None)[0]["kind"], "ok")
        answer, _made = self._check(ready, offset=3)
        self.assertEqual((answer["ok"], answer["kind"]), (True, "warn"))
        self.assertIn("+3 s", answer["message"])


class StudioShareDialogTest(unittest.TestCase):
    """Restliche Lücke: Ordner- und Dateidialog im Teilen-Reiter."""

    def setUp(self):
        self.cwd = os.getcwd()
        self.temp = tempfile.TemporaryDirectory()
        os.chdir(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(os.chdir, self.cwd)
        self.bridge = StudioBridge(Sequence(name="S"), Path("sequences/s/sequence.json"),
                                   "sequences")

    def _webview(self, choice=None, broken=False):
        import types
        window = Mock()
        if broken:
            window.create_file_dialog.side_effect = RuntimeError("kein Fenster")
        else:
            window.create_file_dialog.return_value = choice
        module = types.ModuleType("webview")
        module.windows = [window]
        module.FOLDER_DIALOG, module.OPEN_DIALOG = 20, 10
        return patch.dict(sys.modules, {"webview": module}), window

    def test_ordnerdialog_nimmt_die_erste_wahl_und_ohne_wahl_aendert_sich_nichts(self):
        patched, _window = self._webview(choice=("D:/Teilen", "E:/anders"))
        with patched, patch.object(self.bridge, "share_folder_set",
                                   return_value={"ok": 1}) as chosen:
            self.assertEqual(self.bridge.share_folder_choose(), {"ok": 1})
        chosen.assert_called_once_with({"path": "D:/Teilen"})
        patched, _window = self._webview(choice=None)
        with patched, patch.object(self.bridge, "share_folder_set") as chosen, \
                patch.object(self.bridge, "share_data", return_value={"leer": 1}):
            self.assertEqual(self.bridge.share_folder_choose(), {"leer": 1})
        chosen.assert_not_called()
        patched, _window = self._webview(broken=True)
        with patched, patch.object(self.bridge, "_share_report",
                                   side_effect=lambda text, kind="ok": (text, kind)):
            self.assertEqual(self.bridge.share_folder_choose()[1], "warn")

    def test_dateidialog_beginnt_nur_im_vorhandenen_teilen_ordner(self):
        states = (({"set": True, "found": True, "path": "D:/Teilen"}, "D:/Teilen"),
                  ({"set": True, "found": False, "path": "D:/weg"}, ""),
                  ({"set": False, "found": True, "path": "exports"}, ""))
        for folder, start in states:
            patched, window = self._webview(choice="D:/Teilen/raid.zip")
            with patched, patch.object(self.bridge, "_folder_state", return_value=folder), \
                    patch.object(self.bridge, "import_check", return_value={"plan": 1}) as check:
                self.assertEqual(self.bridge.file_choose(), {"plan": 1})
            self.assertEqual(window.create_file_dialog.call_args.kwargs["directory"], start)
            check.assert_called_once_with({"path": "D:/Teilen/raid.zip"})


if __name__ == "__main__":
    unittest.main()
