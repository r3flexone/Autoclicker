"""Regressionstests für den Sicherheitsrand des Setup-Imports/-Exports."""

import json
import os
from pathlib import Path
import tempfile
import unittest
import zipfile
from unittest.mock import patch

from test_support import install_platform_stubs

install_platform_stubs()

from autoclicker.import_export import (
    _remap_sequence_folder, calibrate_inventory, export_bundle, import_bundle,
    read_manifest, transform_from_offset,
)
from autoclicker.models import (
    AutoClickerState, BossScanConfig, ClickPoint, ItemScanConfig, ItemSlot, Sequence,
)
from autoclicker.persistence import load_item_scan_file
from autoclicker.persistence.sequences import sequence_dir


def _manifest_data(version=1):
    return {
        "version": version,
        "reference_points": {"point1": [0, 0], "point2": [10, 10]},
        "contents": {},
    }


def _sequence_data(name):
    return {
        "name": name, "schema_version": 4, "points": [],
        "init_steps": [], "loop_phases": [], "end_steps": [],
    }


def _write_sequence(name):
    root = Path("sequences") / name
    root.mkdir(parents=True, exist_ok=True)
    (root / "sequence.json").write_text(
        json.dumps(_sequence_data(name)), encoding="utf-8")
    return root


class ImportExportSecurityTest(unittest.TestCase):
    def setUp(self):
        self._old_cwd = os.getcwd()
        self._temp = tempfile.TemporaryDirectory()
        os.chdir(self._temp.name)

    def tearDown(self):
        os.chdir(self._old_cwd)
        self._temp.cleanup()

    def test_scan_namens_sequence_wird_beim_umrechnen_nicht_ausgelassen(self):
        """`item_scans/sequence.json` ist ein Scan, nicht die Sequenzdatei."""
        root = _write_sequence("Farm")
        (root / "item_scans").mkdir()
        scan = {"name": "x", "slots": {"S": {"scan_region": [10, 10, 20, 20],
                                              "click_pos": [15, 15]}}}
        for name in ("sequence.json", "andere.json"):
            (root / "item_scans" / name).write_text(json.dumps(scan), encoding="utf-8")

        _remap_sequence_folder(root, transform_from_offset((0, 0), (1000, 0)))

        for name in ("sequence.json", "andere.json"):
            data = json.loads((root / "item_scans" / name).read_text(encoding="utf-8"))
            self.assertEqual(data["slots"]["S"]["scan_region"], [1010, 10, 1020, 20], name)
            self.assertEqual(data["slots"]["S"]["click_pos"], [1015, 15], name)

    def test_read_manifest_meldet_ein_unlesbares_manifest_statt_zu_werfen(self):
        cases = {
            "kodierung.zip": b"\xff\xfe\x00kaputt",
            "tief.zip": ("[" * 100000 + "]" * 100000).encode("ascii"),
            "kein_json.zip": b"{ das ist kein json",
        }
        for name, content in cases.items():
            with zipfile.ZipFile(name, "w") as zf:
                zf.writestr("manifest.json", content)
            ok, message = read_manifest(name)
            self.assertFalse(ok, name)
            # Ob die tiefe Verschachtelung schon beim Lesen scheitert, hängt an
            # der Stackgrösse des Systems (Linux liest sie durch). Eine Meldung
            # gibt es in beiden Fällen; der RecursionError kommt unten gezielt.
            expected = "Manifest" if name == "tief.zip" else "Manifest nicht lesbar"
            self.assertIn(expected, message, name)
        with patch("autoclicker.import_export.json.loads", side_effect=RecursionError):
            ok, message = read_manifest("tief.zip")
        self.assertFalse(ok)
        self.assertIn("Manifest nicht lesbar", message)
        ok, message = read_manifest("gibtsnicht.zip")
        self.assertFalse(ok)
        self.assertNotIn("Manifest nicht lesbar", message)

    def test_export_does_not_read_template_outside_template_directory(self):
        root = _write_sequence("Sicher")
        (root / "item_scans").mkdir()
        (root / "item_scans/scan.json").write_text(json.dumps({
            "name": "Scan", "slots": {},
            "items": {"X": {"name": "X", "template": "../../secret.png"}},
        }), encoding="utf-8")
        Path("secret.png").write_bytes(b"private")
        state = AutoClickerState()

        ok, _ = export_bundle(state, "bundle.zip", (0, 0), (10, 10), include_config=False)

        self.assertTrue(ok)
        with zipfile.ZipFile("bundle.zip") as zf:
            self.assertFalse(any(name.endswith("secret.png") for name in zf.namelist()))

    def test_distinct_sequence_folders_stay_distinct_in_archive(self):
        _write_sequence("Alpha")
        _write_sequence("Beta")
        state = AutoClickerState()
        ok, _ = export_bundle(state, "bundle.zip", (0, 0), (10, 10), include_config=False)

        self.assertTrue(ok)
        with zipfile.ZipFile("bundle.zip") as zf:
            entries = [name for name in zf.namelist() if name.endswith("/sequence.json")]
        self.assertEqual(len(entries), 2)
        self.assertEqual(len(set(entries)), 2)

    def test_export_includes_all_item_template_sizes(self):
        root = _write_sequence("Farm")
        (root / "templates").mkdir()
        (root / "templates/robe.png").write_bytes(b"primary")
        (root / "templates/robe_62x57.png").write_bytes(b"variant")
        (root / "item_scans").mkdir()
        (root / "item_scans/inventar.json").write_text(json.dumps({
            "name": "Inventar", "slots": {},
            "items": {"Robe": {
                "name": "Robe", "template": "robe.png",
                "template_variants": ["robe_62x57.png"],
            }},
        }), encoding="utf-8")
        state = AutoClickerState()

        ok, _ = export_bundle(state, "bundle.zip", (0, 0), (10, 10), include_config=False)

        self.assertTrue(ok)
        with zipfile.ZipFile("bundle.zip") as zf:
            self.assertIn("sequences/Farm/templates/robe.png", zf.namelist())
            self.assertIn("sequences/Farm/templates/robe_62x57.png", zf.namelist())
            scan = json.loads(zf.read("sequences/Farm/item_scans/inventar.json"))
        self.assertEqual(
            scan["items"]["Robe"]["template_variants"], ["robe_62x57.png"])

    def test_import_rejects_wrong_manifest_version_before_writing(self):
        with zipfile.ZipFile("bundle.zip", "w") as zf:
            zf.writestr("manifest.json", json.dumps(_manifest_data(version=999)))
            zf.writestr("points.json", json.dumps([{"id": 2, "x": 1, "y": 1}]))
        state = AutoClickerState()

        ok, message = import_bundle(state, "bundle.zip", import_config=False)

        self.assertFalse(ok)
        self.assertIn("Unbekannte Version", message)
        self.assertFalse(Path("points.json").exists())
        self.assertEqual([], list(Path(".").glob("sequences/*/sequence.json")))

    def test_failed_import_rolls_back_files(self):
        from autoclicker import import_export as import_export_module
        original = _write_sequence("inventory")
        before = (original / "sequence.json").read_bytes()
        manifest = _manifest_data()
        manifest["layout"] = "sequence-folders"
        with zipfile.ZipFile("bundle.zip", "w") as zf:
            zf.writestr("manifest.json", json.dumps(manifest))
            zf.writestr("sequences/A/sequence.json", json.dumps(_sequence_data("inventory")))
            zf.writestr("sequences/A/templates/neu.png", b"neues Bild")
            zf.writestr("sequences/Z/sequence.json", json.dumps(_sequence_data("broken")))
        state = AutoClickerState()
        real_copytree = import_export_module.shutil.copytree
        mutated = []

        def copy_tree(source, target, *args, **kwargs):
            if Path(target).name == "broken":
                mutated.append((original / "templates/neu.png").read_bytes())
                raise OSError("Fehler nach dem ersten ersetzten Ordner")
            return real_copytree(source, target, *args, **kwargs)

        with patch.object(import_export_module.shutil, "copytree", side_effect=copy_tree):
            ok, _ = import_bundle(state, "bundle.zip", import_config=False, merge=False)

        self.assertFalse(ok)
        self.assertEqual(mutated, [b"neues Bild"])
        self.assertEqual((original / "sequence.json").read_bytes(), before)
        self.assertFalse((original / "templates/neu.png").exists())
        self.assertFalse(Path("sequences/broken").exists())

    def test_gescheitertes_speichern_der_einstellungen_ist_ein_gescheiterter_import(self):
        # Projektanalyse 23.11.2026: gemeldet wurde „…, Einstellungen", im
        # laufenden Programm galt 0,22 s, in der Datei weiter 0,01 s.
        from autoclicker.config import save_config
        _write_sequence("Farm")
        state = AutoClickerState()
        state.config.click_move_delay = 0.22
        ok, _ = export_bundle(state, "bundle.zip", (0, 0), (10, 10))
        self.assertTrue(ok)
        state.config.click_move_delay = 0.01
        self.assertTrue(save_config(state.config))
        with patch("autoclicker.config.save_config", return_value=False):
            ok, message = import_bundle(state, "bundle.zip", import_sequences=False)
        self.assertFalse(ok, message)
        self.assertIn("Einstellungen", message)
        self.assertEqual(0.01, state.config.click_move_delay,
                         "die laufende Config hält einen Wert, der nicht in der Datei steht")
        disk = json.loads(Path("config.json").read_text(encoding="utf-8"))
        flat = {k: v for part in disk.values() if isinstance(part, dict) for k, v in part.items()}
        flat.update({k: v for k, v in disk.items() if not isinstance(v, dict)})
        self.assertEqual(0.01, flat["click_move_delay"])

    def test_rollt_nur_importierte_ordner_zurueck_wenn_config_gesperrt_ist(self):
        original = _write_sequence("farm")
        template = original / "alt.png"
        template.write_bytes(b"altes Bild")
        unrelated = _write_sequence("anderer") / "sequence.json"
        config = Path("config.json")
        config.write_text("{}", encoding="utf-8")
        manifest = dict(_manifest_data(), layout="sequence-folders")
        with zipfile.ZipFile("bundle.zip", "w") as zf:
            zf.writestr("manifest.json", json.dumps(manifest))
            zf.writestr("sequences/a/sequence.json", json.dumps(_sequence_data("farm")))
            zf.writestr("sequences/a/neu.png", b"neues Bild")
            zf.writestr("config.json", '{"click_move_delay": 0.22}')
        real_unlink = Path.unlink

        def refuse_config_delete(path, *args, **kwargs):
            if path.resolve() == config.resolve():
                raise PermissionError("Config ist geöffnet")
            return real_unlink(path, *args, **kwargs)

        def refuse_config_save(_):
            self.assertEqual((original / "neu.png").read_bytes(), b"neues Bild")
            unrelated.write_text(json.dumps(_sequence_data("Parallel geändert")), encoding="utf-8")
            return False

        with patch.object(Path, "unlink", new=refuse_config_delete), \
                patch("autoclicker.config.save_config", side_effect=refuse_config_save):
            ok, message = import_bundle(AutoClickerState(), "bundle.zip", merge=False)

        self.assertFalse(ok)
        self.assertIn("Einstellungen", message)
        self.assertEqual(config.read_text(encoding="utf-8"), "{}")
        self.assertEqual(template.read_bytes(), b"altes Bild")
        self.assertFalse((original / "neu.png").exists())
        self.assertEqual(json.loads(unrelated.read_text(encoding="utf-8"))["name"], "Parallel geändert")

    def test_windows_archivpfade_werden_vor_dem_schreiben_abgelehnt(self):
        from autoclicker.import_export import _safe_bundle_path
        for name in ("sequences/farm/..\\..\\fremd.txt",
                     "sequences/farm/C:\\fremd.txt", "sequences/farm/image.png:strom",
                     "sequences/farm/../../fremd.txt"):
            with self.subTest(name=name):
                self.assertIsNone(_safe_bundle_path(name))

    def test_boss_bibliothek_ueberlebt_einen_transformierten_import(self):
        manifest = _manifest_data()
        manifest["layout"] = "sequence-folders"
        library = [{"name": "Drache", "action": "click", "action_point_id": 7}]
        seq = _sequence_data("farm")
        seq["points"] = [{"id": 7, "x": 10, "y": 20}]
        with zipfile.ZipFile("bundle.zip", "w") as zf:
            zf.writestr("manifest.json", json.dumps(manifest))
            zf.writestr("sequences/farm/sequence.json", json.dumps(seq))
            zf.writestr("sequences/farm/boss_scans/bibliothek.json", json.dumps(library))
        ok, message = import_bundle(AutoClickerState(), "bundle.zip", import_config=False,
                                   transform={"scale_x": 1, "scale_y": 1,
                                              "offset_x": 30, "offset_y": 40})
        self.assertTrue(ok, message)
        self.assertEqual(json.loads(Path("sequences/farm/boss_scans/bibliothek.json")
                                    .read_text(encoding="utf-8")), library)
        self.assertEqual(json.loads(Path("sequences/farm/sequence.json")
                                    .read_text(encoding="utf-8"))["points"][0]["x"], 40)

    def test_failed_folder_import_rolls_back_nested_sequences(self):
        original = _write_sequence("Bestand")
        marker = original / "item_scans" / "scan.json"
        marker.parent.mkdir()
        marker.write_text('{"name": "Alt"}', encoding="utf-8")
        template = original / "templates" / "item.png"
        template.parent.mkdir()
        template.write_bytes(b"altes bild")
        manifest = _manifest_data()
        manifest["layout"] = "sequence-folders"
        manifest["contents"]["sequences"] = ["ABestand", "ZDefekt"]
        with zipfile.ZipFile("bundle.zip", "w") as zf:
            zf.writestr("manifest.json", json.dumps(manifest))
            zf.writestr(
                "sequences/ABestand/sequence.json",
                json.dumps(_sequence_data("Bestand")))
            zf.writestr("sequences/ABestand/templates/item.png", b"neues bild")
            # Ein gültiger Eintrag erzeugt den zweiten Ordner, aber ohne dessen
            # Pflichtdatei sequence.json. Der Fehler tritt dadurch erst auf,
            # nachdem "Bestand" bereits ersetzt wurde.
            zf.writestr("sequences/ZDefekt/templates/item.png", b"beliebig")
        state = AutoClickerState()

        ok, _ = import_bundle(state, "bundle.zip", import_config=False)

        self.assertFalse(ok)
        self.assertEqual(marker.read_text(encoding="utf-8"), '{"name": "Alt"}')
        self.assertEqual(template.read_bytes(), b"altes bild")

    def test_import_keeps_window_scan_anchor_aligned_with_remapped_slots(self):
        manifest = _manifest_data()
        manifest["layout"] = "sequence-folders"
        manifest["contents"]["sequences"] = ["Farm"]
        slot = {
            "scan_region": [110, 120, 130, 140],
            "click_pos": [120, 130],
        }
        scan = {
            "name": "Live", "slots": {"Slot 1": slot}, "items": {},
            "reverse": True, "capture_window_title": "Mein Spiel",
            "capture_window_index": 2,
            "capture_window_rect": [100, 100, 300, 300],
        }
        with zipfile.ZipFile("bundle.zip", "w") as zf:
            zf.writestr("manifest.json", json.dumps(manifest))
            zf.writestr("sequences/Farm/sequence.json", json.dumps(_sequence_data("Farm")))
            zf.writestr("sequences/Farm/item_scans/live.json", json.dumps(scan))

        transform = {"scale_x": 2.0, "scale_y": 2.0,
                     "offset_x": 5, "offset_y": 7}
        state = AutoClickerState()
        ok, _ = import_bundle(state, "bundle.zip", transform=transform,
                              import_config=False)

        self.assertTrue(ok)
        # Der Besitzordner heisst, was `sanitize_filename()` daraus macht
        # (klein geschrieben) — nicht, wie der Pfad im Buendel lautete.
        imported_scan = load_item_scan_file(
            sequence_dir("Farm") / "item_scans" / "live.json", "Farm")
        self.assertIsNotNone(imported_scan)
        imported_slot = imported_scan.slots[0]
        self.assertEqual(imported_slot.scan_region, (225, 247, 265, 287))
        self.assertEqual(imported_scan.capture_window_rect, (205, 207, 605, 607))
        self.assertEqual(imported_scan.capture_window_title, "Mein Spiel")
        self.assertEqual(imported_scan.capture_window_index, 2)
        self.assertTrue(imported_scan.reverse)

    def test_calibration_moves_slot_and_its_window_anchor_together(self):
        state = AutoClickerState()
        sequence = Sequence(name="Farm")
        state.active_sequence = sequence
        slot = ItemSlot("Slot 1", (10, 20, 30, 40), (20, 30))
        state.scan_slots[slot.name] = slot
        state.item_scans["Live"] = ItemScanConfig(
            name="Live", slots=[slot], capture_window_title="Mein Spiel",
            capture_window_rect=(0, 0, 100, 100), owner_sequence="Farm",
        )
        transform = {"scale_x": 1.0, "scale_y": 1.0,
                     "offset_x": 50, "offset_y": -10}

        counts = calibrate_inventory(
            state, transform, with_scans=True, with_sequences=False,
            with_slots=True)

        self.assertEqual(slot.scan_region, (60, 10, 80, 30))
        self.assertEqual(
            state.item_scans["Live"].capture_window_rect, (50, -10, 150, 90))
        self.assertEqual(counts["item_scans"], 1)

    def test_kalibrierung_zaehlt_nur_was_geschrieben_ist(self):
        # Projektanalyse 23.11.2026: nach einem Schreibfehler meldete die Bilanz
        # „1 Punkt", frisch geladen stand er bei x = 10 statt 110.
        from autoclicker.models import ClickPoint
        state = AutoClickerState()
        state.active_sequence = Sequence(name="Farm")
        state.points = [ClickPoint(id=1, x=10, y=20)]
        state.boss_scans["Boss"] = BossScanConfig(name="Boss", owner_sequence="Farm",
                                                  scan_region=(0, 0, 10, 10))
        transform = {"scale_x": 1.0, "scale_y": 1.0, "offset_x": 100, "offset_y": 0}
        with patch("autoclicker.persistence.save_points", return_value=False),                 patch("autoclicker.import_export.save_boss_scan", return_value=False):
            counts = calibrate_inventory(state, transform, with_scans=True,
                                         with_sequences=False)
        self.assertEqual(0, counts["points"], "ungeschriebene Punkte zählen mit")
        self.assertEqual(0, counts["boss_scans"], "ein ungeschriebener Boss-Scan zählt mit")
        self.assertEqual(["Punkte der geladenen Sequenz", "Boss-Scan 'Boss'"],
                         counts["not_written"])
        with patch("autoclicker.persistence.save_points", return_value=True),                 patch("autoclicker.import_export.save_boss_scan", return_value=True):
            counts = calibrate_inventory(state, transform, with_scans=True,
                                         with_sequences=False)
        self.assertEqual((1, 1, []), (counts["points"], counts["boss_scans"],
                                      counts["not_written"]))

    def test_ohne_slots_bleibt_auch_der_fenster_anker_stehen(self):
        # Die Laufzeit rechnet die Slots vom Anker auf die heutige Fensterlage um.
        # Wanderte der Anker allein (die Voreinstellung im Studio), hielt sie die
        # alten Slots für schon verschoben: jeder lag um den Versatz daneben.
        state = AutoClickerState()
        state.active_sequence = Sequence(name="Farm")
        slot = ItemSlot("Slot 1", (10, 20, 30, 40), (20, 30))
        state.scan_slots[slot.name] = slot
        state.item_scans["Live"] = ItemScanConfig(
            name="Live", slots=[slot], capture_window_title="Mein Spiel",
            capture_window_rect=(0, 0, 100, 100), owner_sequence="Farm",
        )
        transform = {"scale_x": 1.0, "scale_y": 1.0, "offset_x": 50, "offset_y": -10}

        counts = calibrate_inventory(
            state, transform, with_scans=True, with_sequences=False, with_slots=False)

        self.assertEqual(slot.scan_region, (10, 20, 30, 40))
        self.assertEqual(state.item_scans["Live"].capture_window_rect, (0, 0, 100, 100))
        self.assertEqual(counts["item_scans"], 0)

    # Die folgenden fünf hielten bis zum Zerlegen von `import_export.py` keine
    # Prüfung: man konnte die Sicherung herausnehmen, und alles blieb grün.

    def _folder_bundle(self, entries):
        manifest = _manifest_data()
        manifest["layout"] = "sequence-folders"
        with zipfile.ZipFile("bundle.zip", "w") as zf:
            zf.writestr("manifest.json", json.dumps(manifest))
            for name, content in entries:
                zf.writestr(name, content)

    def test_ersetzender_import_sichert_den_bisherigen_ordner_vollstaendig(self):
        from autoclicker.persistence.transactions import backup_folder, list_backups
        original = _write_sequence("farm")
        (original / "item_scans").mkdir()
        (original / "item_scans/beutel.json").write_bytes(b'{"name": "Beutel"}')
        (original / "templates").mkdir()
        (original / "templates/alt.png").write_bytes(b"\x00\xffaltes Bild")

        def contents(folder):
            return {p.relative_to(folder).as_posix(): p.read_bytes()
                    for p in folder.rglob("*") if p.is_file()}

        before = contents(original)
        self._folder_bundle([
            ("sequences/a/sequence.json", json.dumps(dict(_sequence_data("farm"), total_cycles=7))),
            ("sequences/a/templates/neu.png", b"neues Bild"),
            ("sequences/b/sequence.json", json.dumps(_sequence_data("neu"))),
        ])

        ok, message = import_bundle(AutoClickerState(), "bundle.zip", merge=False)

        self.assertTrue(ok, message)
        self.assertEqual((original / "templates/neu.png").read_bytes(), b"neues Bild")
        self.assertFalse((original / "templates/alt.png").exists())
        backups = list_backups(original.parent)
        self.assertEqual([item["name"] for item in backups], ["farm"])
        saved = backup_folder(original.parent, backups[0]["id"])
        self.assertEqual(contents(saved), before)

    def test_import_sperrt_fremde_schreiber_bis_zum_ordnerwechsel(self):
        from autoclicker.persistence import save_item_scan
        original = _write_sequence("farm")
        self._folder_bundle([("sequences/a/sequence.json", json.dumps(_sequence_data("farm")))])
        scan = ItemScanConfig("Beutel", owner_sequence="farm")
        rename = Path.rename
        writes = []

        def rename_with_writer(path, target):
            if path.resolve() == original.resolve():
                writes.append(save_item_scan(scan))
            return rename(path, target)

        with patch.object(Path, "rename", rename_with_writer):
            ok, message = import_bundle(AutoClickerState(), "bundle.zip", merge=False)
        self.assertTrue(ok, message)
        self.assertEqual(writes, [False])
        self.assertTrue(save_item_scan(scan))

    def test_sicherungsfehler_stoppt_import_vor_dem_ersetzen(self):
        from autoclicker.persistence import transactions
        original = _write_sequence("farm")
        marker = original / "alt.png"
        marker.write_bytes(b"Bestand")
        self._folder_bundle([
            ("sequences/a/sequence.json", json.dumps(_sequence_data("neu"))),
            ("sequences/b/sequence.json", json.dumps(_sequence_data("farm"))),
            ("sequences/b/neu.png", b"neues Bild"),
        ])

        def fail_backup(target):
            self.assertEqual(target.resolve(), original.resolve())
            self.assertEqual(marker.read_bytes(), b"Bestand")
            self.assertTrue(Path("sequences/neu/sequence.json").is_file())
            raise OSError("Datenträger voll")

        with patch.object(transactions, "backup_sequence", side_effect=fail_backup) as backup:
            ok, message = import_bundle(AutoClickerState(), "bundle.zip", merge=False)

        backup.assert_called_once()
        self.assertFalse(ok)
        self.assertIn("Sicherung", message)
        self.assertIn("Datenträger voll", message)
        self.assertEqual(marker.read_bytes(), b"Bestand")
        self.assertFalse((original / "neu.png").exists())
        self.assertEqual(list(original.parent.iterdir()), [original])

    def test_zwei_namen_die_sich_nur_in_der_schreibweise_unterscheiden_werden_abgelehnt(self):
        # Unter Windows wären es dieselbe Datei — welcher Inhalt gewinnt,
        # entschiede die Reihenfolge im Archiv.
        self._folder_bundle([
            ("sequences/Farm/sequence.json", json.dumps(_sequence_data("Farm"))),
            ("sequences/farm/sequence.json", json.dumps(_sequence_data("farm"))),
        ])
        ok, message = import_bundle(AutoClickerState(), "bundle.zip", import_config=False)
        self.assertFalse(ok)
        self.assertIn("doppelte", message)
        self.assertEqual([], list(Path(".").glob("sequences/*/sequence.json")))

    def test_ein_buendel_ueber_der_gesamtgroesse_wird_abgelehnt(self):
        from autoclicker import import_export as import_export_module
        self._folder_bundle([
            ("sequences/farm/sequence.json", json.dumps(_sequence_data("farm"))),
            ("sequences/farm/templates/a.png", b"x" * 40),
        ])
        with patch.object(import_export_module, "MAX_BUNDLE_TOTAL_SIZE", 60):
            ok, message = import_bundle(AutoClickerState(), "bundle.zip", import_config=False)
        self.assertFalse(ok)
        self.assertIn("zu groß", message)
        self.assertFalse(Path("sequences/farm").exists())

    def test_ein_pfad_aus_dem_importordner_heraus_faellt_auch_ohne_namenspruefung_auf(self):
        # Die Namensprüfung (`_safe_bundle_path`) ist die erste Tür; die zweite
        # misst das Ziel. Hier wird die erste ausgehängt, um die zweite zu sehen.
        import tempfile as tempfile_module
        from pathlib import PurePosixPath
        from autoclicker import import_export as import_export_module
        inner = Path("tief/innen")
        inner.mkdir(parents=True)
        real = tempfile_module.TemporaryDirectory
        self._folder_bundle([
            ("sequences/farm/sequence.json", json.dumps(_sequence_data("farm"))),
            ("sequences/farm/../../ausserhalb.txt", b"fremd"),
        ])
        # Nur die Sequenzordner, wie die echte Prüfung — aber ohne Blick auf "..".
        def names_only(name):
            return PurePosixPath(name) if name.startswith("sequences/") else None

        with patch.object(import_export_module, "_safe_bundle_path", names_only), \
                patch.object(import_export_module.tempfile, "TemporaryDirectory",
                             lambda prefix="": real(prefix=prefix, dir=inner)):
            ok, message = import_bundle(AutoClickerState(), "bundle.zip", import_config=False)
        self.assertFalse(ok)
        self.assertIn("verlässt den Importordner", message)
        self.assertEqual([], list(inner.rglob("ausserhalb.txt")))

    def test_kalibrier_vorschau_listet_nur_die_punkte(self):
        # Was an einem Punkt haengt (Schritt, Else-Klick, Bestaetigung, Boss, Icon),
        # steht nicht daneben: doppelt gelistet versprach die Vorschau eine Umrechnung,
        # die gar nicht stattfindet. Ein Else-Klick ohne Punkt hat keine Stelle.
        from autoclicker.import_export import collect_click_positions
        from autoclicker.models import ElseConfig, LoopPhase, SequenceStep
        state = AutoClickerState()
        state.points = [ClickPoint(10, 20, "Knopf", 3)]
        with_point = SequenceStep(point_id=3, else_config=ElseConfig("click", point_id=3))
        without = SequenceStep(point_id=3, else_config=ElseConfig("click", x=70, y=80))
        state.active_sequence = Sequence(
            name="Farm", loop_phases=[LoopPhase("L", [with_point, without])],
            points=state.points)
        self.assertEqual([("Punkt #3 Knopf", 10, 20)], collect_click_positions(state))

    def test_kalibrieren_rechnet_die_geladene_sequenz_nur_einmal_um(self):
        # Die geladene Sequenz schreibt `save_points()` aus dem Speicher —
        # schon umgerechnet. Ein zweiter Durchgang über ihre Datei verschöbe
        # ihre Screenshot-Regionen doppelt.
        from autoclicker.models import LoopPhase, SequenceStep
        from autoclicker.persistence import (
            activate_sequence, load_sequence_file, save_sequence_file, sequence_file,
        )
        seq = Sequence(name="Farm", loop_phases=[LoopPhase("L", [
            SequenceStep(screenshot_only=True, screenshot_region=(10, 10, 20, 20))])])
        path = sequence_file("Farm")
        self.assertTrue(save_sequence_file(seq, path))
        state = AutoClickerState()
        activate_sequence(state, load_sequence_file(path))

        calibrate_inventory(state, {"scale_x": 1.0, "scale_y": 1.0,
                                    "offset_x": 100, "offset_y": 0},
                            with_scans=False, with_sequences=True)

        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual([110, 10, 120, 20],
                         data["loop_phases"][0]["steps"][0]["screenshot_region"])


class ShareFolderTest(unittest.TestCase):
    """Der Teilen-Ordner: Bündel für OneDrive & Co. — und was dabei nicht passieren darf."""

    def setUp(self):
        self._old_cwd = os.getcwd()
        self._temp = tempfile.TemporaryDirectory()
        os.chdir(self._temp.name)

    def tearDown(self):
        os.chdir(self._old_cwd)
        self._temp.cleanup()

    @staticmethod
    def _state(folder=""):
        state = AutoClickerState()
        state.config.share_folder = folder
        return state

    def test_fehlgeschlagener_export_laesst_das_alte_buendel_stehen(self):
        # Im Teilen-Ordner ist das alte Bündel die Fassung, die die anderen PCs
        # gerade haben. Ein Export, der mittendrin scheitert, darf es weder
        # abschneiden noch einen halben Rest danebenlegen.
        _write_sequence("A")
        target = Path("raid.zip")
        ok, _ = export_bundle(self._state(), str(target), (0, 0), (10, 10))
        self.assertTrue(ok)
        before = target.read_bytes()

        ok, message = export_bundle(self._state(), str(target), (0, 0), (10, 10),
                                    sequences=["gibtsnicht"])

        self.assertFalse(ok)
        self.assertIn("gibtsnicht", message)
        self.assertTrue(target.exists(), "das alte Bündel ist weg")
        self.assertEqual(before, target.read_bytes())
        self.assertFalse(Path("raid.zip.part").exists())

    def test_fehlender_teilen_ordner_weicht_nicht_auf_exports_aus(self):
        # Wer den Ordner eingestellt hat, erwartet das Bündel auf den anderen
        # PCs. Still nach exports/ geschrieben käme es dort nie an.
        from autoclicker.import_export import export_target
        folder, problem = export_target(self._state("weg/onedrive").config)
        self.assertIsNone(folder)
        self.assertIn("weg", problem)
        self.assertFalse(Path("exports").exists())

    def test_ohne_teilen_ordner_bleibt_es_bei_exports(self):
        from autoclicker.import_export import EXPORT_DIR, export_target
        self.assertEqual((EXPORT_DIR, ""), export_target(self._state().config))
        Path("teilen").mkdir()
        self.assertEqual((Path("teilen"), ""), export_target(self._state("teilen").config))

    def test_nur_die_gewaehlte_sequenz_kommt_ins_buendel(self):
        _write_sequence("A")
        _write_sequence("B")
        ok, _ = export_bundle(self._state(), "b.zip", (0, 0), (10, 10), sequences=["B"])
        self.assertTrue(ok)
        with zipfile.ZipFile("b.zip") as zf:
            folders = {name.split("/")[1] for name in zf.namelist()
                       if name.startswith("sequences/")}
            manifest = json.loads(zf.read("manifest.json"))
        self.assertEqual({"B"}, folders)
        self.assertEqual(["B"], manifest["contents"]["sequences"])
        # Das Datum, das der Teilen-Reiter anzeigt — vorher schrieb es niemand.
        self.assertTrue(manifest["created"])

    def test_teilen_ordner_reist_nicht_mit(self):
        # Der Pfad heisst auf jedem PC anders. Mitgereist zeigte er beim
        # Empfänger ins Leere — und dessen Export liefe ins Nichts.
        _write_sequence("A")
        ok, _ = export_bundle(self._state("C:/Ich/OneDrive"), "a.zip", (0, 0), (10, 10))
        self.assertTrue(ok)
        with zipfile.ZipFile("a.zip") as zf:
            self.assertNotIn("share_folder", json.loads(zf.read("config.json")))

        with zipfile.ZipFile("fremd.zip", "w") as zf:
            zf.writestr("manifest.json", json.dumps(
                {**_manifest_data(), "layout": "sequence-folders",
                 "contents": {"config": True}}))
            zf.writestr("config.json", json.dumps({"share_folder": "D:/Fremd"}))
        state = self._state("C:/Ich/OneDrive")
        ok, _ = import_bundle(state, "fremd.zip", import_sequences=False)
        self.assertTrue(ok)
        self.assertEqual("C:/Ich/OneDrive", state.config.share_folder)

    def test_buendelliste_kommt_aus_beiden_ordnern_ohne_sie_zu_oeffnen(self):
        # OneDrive legt Dateien „bei Bedarf“ als Platzhalter ab — wer die Liste
        # aus den Manifesten baute, holte jedes Bündel aus der Cloud. Ein
        # kaputtes ZIP steht deshalb genauso da wie ein heiles.
        from autoclicker.import_export import list_bundles
        Path("teilen").mkdir()
        Path("exports").mkdir()
        Path("teilen/kaputt.zip").write_bytes(b"kein zip")
        Path("exports/lokal.zip").write_bytes(b"auch keins")
        Path("teilen/halb.zip.part").write_bytes(b"noch nicht fertig")
        found = {e["name"]: e["shared"] for e in list_bundles(self._state("teilen").config)}
        self.assertEqual({"kaputt.zip": True, "lokal.zip": False}, found)
        # Zeigt der Teilen-Ordner auf exports/, steht jedes Bündel einmal da.
        same = list_bundles(self._state("exports").config)
        self.assertEqual(["lokal.zip"], [e["name"] for e in same])

    def test_sicherung_vor_kalibrierung_bleibt_auf_diesem_pc(self):
        from autoclicker.import_export import backup_before_calibration
        _write_sequence("A")
        Path("teilen").mkdir()
        path = backup_before_calibration(self._state("teilen"))
        self.assertIsNotNone(path)
        self.assertEqual(Path("exports"), Path(path).parent)
        self.assertEqual([], list(Path("teilen").iterdir()))


if __name__ == "__main__":
    unittest.main()
