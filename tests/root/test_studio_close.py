"""Tests für das Studio-Fenster: wo es aufgeht und was es beim Schliessen sichert."""

from types import SimpleNamespace
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, patch

from test_support import install_platform_stubs

install_platform_stubs()

from autoclicker import utils
from autoclicker.sequence_studio import _on_close, _save_scans_on_close
from autoclicker.models import Sequence, SequenceStep, ClickPoint, ItemScanConfig
from autoclicker.persistence import load_item_scan_file, save_item_scan
from autoclicker.persistence.sequences import save_sequence_file, load_sequence_file
from autoclicker.editors.sequence_studio.bridge import StudioBridge
from autoclicker.editors.sequence_studio.scan_library import ScanRescue


class StudioCloseTest(unittest.TestCase):
    def setUp(self):
        self._cwd = Path.cwd()
        self._temp = tempfile.TemporaryDirectory()
        os.chdir(self._temp.name)

    def tearDown(self):
        os.chdir(self._cwd)
        self._temp.cleanup()

    def _bridge(self):
        seq = Sequence("test", init_steps=[SequenceStep(point_id=7)],
                       points=[ClickPoint(10, 20, "Ziel", 7)])
        path = Path("sequences/test/sequence.json")
        self.assertTrue(save_sequence_file(seq, path))
        return StudioBridge(seq, path, "sequences")

    def test_scan_umbenennen_bis_zum_erfolg_behalten_und_wechsel_sperren(self):
        b = self._bridge()
        save_sequence_file(Sequence("zwei"), Path("sequences/zwei/sequence.json"))
        b.scan_new({"name": "Alt"})
        b.scan_save()
        alt = b.filepath.parent / "item_scans/alt.json"
        neu = alt.with_name("neu.json")
        b.scan_set({"name": "Alt", "field": "name", "value": "Neu"})
        self.assertTrue(alt.is_file())
        with patch("autoclicker.persistence.save_item_scan", return_value=False):
            self.assertTrue(b.scan_save()["dirty"])
        for action in (b.load, b.new, b.work_tab):
            action({"name": "zwei", "discard": True})
            self.assertEqual(b.board.name, "test")
        self.assertTrue(alt.is_file())
        self.assertFalse(b.scan_save()["dirty"])
        self.assertTrue(neu.is_file())
        self.assertFalse(alt.exists())

    def test_scan_undo_nach_automatischem_speichern_und_loeschen(self):
        b = self._bridge()
        b.scan_new({"name": "Beutel"})
        b.scan_save()
        vorher = b.scans["Beutel"].color_tolerance
        b.scan_set({"name": "Beutel", "field": "tolerance", "value": vorher + 1})
        b.scan_save()
        self.assertTrue(b.scan_undo()["dirty"])
        b.scan_save()
        b.scan_reload()
        self.assertEqual(b.scans["Beutel"].color_tolerance, vorher)
        b.scan_delete({"name": "Beutel"})
        self.assertTrue(b.scan_undo()["dirty"])
        b.scan_save()
        b.scan_reload()
        self.assertIn("Beutel", b.scans)

    def test_boss_und_icon_rename_undo_und_verwerfen(self):
        for kind in ("boss", "icon"):
            with self.subTest(kind=kind):
                b = self._bridge()
                field = kind + "_scan"
                b.board.lanes[0].steps = [SequenceStep(**{field: "Alt"})]
                getattr(b, field + "_new")({"name": "Alt"})
                b.scan_save()
                rename = b.boss_scan_set if kind == "boss" else b.icon_set
                folder = b.filepath.parent / (field + "s")
                for discard in (True, False):
                    rename({"name": "Alt", "field": "name", "value": "Neu"})
                    self.assertTrue((folder / "alt.json").exists())
                    self.assertEqual(getattr(b.board.lanes[0].steps[0], field), "Neu")
                    if discard:
                        b.scan_reload({"discard": True})
                    else:
                        self.assertFalse(b.scan_save()["dirty"])
                        self.assertTrue((folder / "neu.json").exists())
                        self.assertTrue(b.scan_undo()["dirty"])
                        self.assertFalse(b.scan_save()["dirty"])
                    self.assertEqual(getattr(b.board.lanes[0].steps[0], field), "Alt")
                    self.assertTrue((folder / "alt.json").exists())
                    self.assertFalse((folder / "neu.json").exists())

    def test_undo_angelegten_scan_auch_von_platte_entfernen(self):
        b = self._bridge()
        b.scan_new({"name": "Neu"})
        b.scan_save()
        b.scan_undo()
        b.scan_save()
        b.scan_reload()
        self.assertEqual(b.scans, {})

    def test_scan_rename_und_undo_auch_in_boss_aktionen(self):
        b = self._bridge()
        b.board.lanes[0].steps = [SequenceStep(item_scan="Alt", name="Scan:Alt")]
        b.scan_new({"name": "Alt"})
        b.boss_scan_new({"name": "Wache"})
        b.boss_scans["Wache"].default_scan = "Alt"
        for library in (False, True):
            b.boss_new({"name": "Boss" + str(library), "in_library": library})
            b.boss_set({"field": "action", "value": "item_scan"})
            b.boss_set({"field": "scan", "value": "Alt"})
        b.scan_save()
        b.scan_set({"name": "Alt", "field": "name", "value": "Neu"})
        for expected in ("Neu", "Alt"):
            if expected == "Alt":
                self.assertTrue(b.scan_undo()["dirty"])
            self.assertFalse(b.scan_save()["dirty"])
            seq = load_sequence_file(b.filepath)
            step = seq.init_steps[0]
            self.assertEqual((step.item_scan, step.name), (expected, "Scan:" + expected))
            fresh = StudioBridge(seq, b.filepath, "sequences")
            fresh.scan_data()
            self.assertEqual(list(fresh.scans), [expected])
            cfg = fresh.boss_scans["Wache"]
            self.assertEqual(cfg.default_scan, expected)
            self.assertEqual(cfg.bosses[0].action_scan, expected)
            self.assertEqual(fresh.boss_library[0].action_scan, expected)

    def test_start_und_blocktest_bei_veralteter_datei_gesperrt(self):
        b = self._bridge()
        b.select({"phase": 0, "row": 0})
        changed = load_sequence_file(b.filepath)
        changed.points[0].x = 500
        save_sequence_file(changed, b.filepath)
        os.utime(b.filepath, (1000, 1000))
        with patch("autoclicker.mailbox.send_command") as send:
            for command in ("start", "start_manual", "schedule"):
                b.run_command({"command": command, "time": "12:00"})
            b.block_start()
            b.block_test()
            b.block_record_start()
            send.assert_not_called()

    def test_scan_loeschen_und_diagnose_melden_boss_verweise(self):
        from autoclicker.diagnostics import CheckReport, _check_detection
        from autoclicker.models import AutoClickerState, BossProfile
        b = self._bridge()
        b.scan_new({"name": "Beutel"})
        b.boss_scan_new({"name": "Wache"})
        b.boss_scans["Wache"].bosses.append(BossProfile("Lokal", action_scan="Beutel"))
        b.boss_library.append(BossProfile("Global", action_scan="Beutel"))
        warning = b.scan_delete({"name": "Beutel"})["status"]["text"]
        self.assertIn("Lokal", warning)
        self.assertIn("Global", warning)
        state = AutoClickerState()
        state.boss_scans, state.boss_library = b.boss_scans, b.boss_library
        report = CheckReport()
        _check_detection(state, report)
        self.assertEqual(len([h for h in report.hints if "Beutel" in h.text]), 2)

    def test_start_und_blocktest_ohne_klickpunkt_gesperrt(self):
        from autoclicker.models import WaitCondition
        b = self._bridge()
        b.select({"phase": 0, "row": 0})
        step = b.board.lanes[0].steps[0]
        step.point_id = None
        with patch("autoclicker.mailbox.send_command") as send:
            for condition in (None, WaitCondition(point_id=7)):
                step.wait_condition = condition
                b.run_command({"command": "start"})
                b.block_test()
            send.assert_not_called()

    def test_fremder_entwurf_behaelt_lokales_scan_ziel(self):
        from autoclicker.models import WaitCondition, IconScanConfig
        b = self._bridge()
        b.board.lanes[0].steps[0].wait_condition = WaitCondition(point_id=7)
        b.work_move({"point": 7, "x": 222, "y": 333})
        seq = Sequence("zwei", points=[ClickPoint(42, 50, "Lokal", 7)])
        save_sequence_file(seq, Path("sequences/zwei/sequence.json"))
        b.work_tab({"name": "zwei"})
        b.icon_scans["Icon"] = IconScanConfig(name="Icon", action_point_id=7)
        key = next(v["id"] for v in b.work_list()["items"] if v["kind"] == "draft")
        b.work_restore({"id": key})
        step = b.board.lanes[0].steps[0]
        self.assertNotEqual(step.point_id, 7)
        self.assertEqual(step.wait_condition.point_id, step.point_id)
        self.assertEqual(b._point(step.point_id).x, 222)
        self.assertEqual(b._point(b.icon_scans["Icon"].action_point_id).x, 42)
        b.undo()
        self.assertEqual([(p.id, p.x) for p in b.points], [(7, 42)])

    def test_werkbank_stand_vergleich_markierung_und_undo(self):
        b = self._bridge()
        key = b.work_checkpoint({"title": "Vorher"})["id"]
        b.work_move({"point": 7, "x": 123, "y": 234})
        self.assertIn("123", b.work_compare({"id": key, "good": True})["diff"])
        self.assertTrue(b.work_list()["items"][0]["good"])
        b.work_restore({"id": key})
        self.assertEqual(b.points[0].x, 10)
        b.undo()
        self.assertEqual(b.points[0].x, 123)
        b.save()
        self.assertEqual(len(b.work_list()["items"]), 2)
        self.assertIn("error", b.work_compare({"id": "../test"}))

    def test_werkbank_vorlage_und_teilwiederherstellung_eigene_punkte(self):
        b = self._bridge()
        b.select({"phase": 0, "row": 0})
        for template in (True, False):
            key = b.work_checkpoint({"title": "Teil", "template": template})["id"]
            b.work_restore({"id": key, "phase": 0, "row": 0})
            self.assertEqual(len(b.board.lanes[0].steps), 2)
            self.assertNotEqual(b.board.lanes[0].steps[-1].point_id, 7)
            b.undo()
            self.assertEqual(len(b.points), 1)

    def test_werkbank_reiter_vorschau_und_getrenntes_undo(self):
        b = self._bridge()
        seq = Sequence("zwei", description="Ziel")
        other = Path("sequences/zwei/sequence.json")
        save_sequence_file(seq, other)
        b.work_move({"point": 7, "x": 222, "y": 333})
        b.work_tab({"name": "zwei"})
        self.assertEqual(b.board.name, "zwei")
        self.assertFalse(b.sequence_delete({"name": "test"})["ok"])
        args = {"old": "Ziel", "new": "Quelle"}
        hits = b.work_replace(args)["hits"]
        self.assertEqual(len(hits), 2)
        self.assertIn("error", b.work_replace(dict(args, preview=[])))
        self.assertEqual(b.work_replace(dict(args, preview=hits))["count"], 2)
        self.assertEqual(b.board.description, "Quelle")
        self.assertEqual(load_sequence_file(other).description, "Ziel")
        b.work_tab({"name": "test"})
        self.assertEqual(b.points[0].name, "Quelle")
        b.undo()
        self.assertEqual((b.points[0].name, b.points[0].x), ("Ziel", 222))
        b.undo()
        self.assertEqual(b.points[0].x, 10)

    def test_werkbank_pruefung_ohne_eingabe(self):
        from autoclicker.models import WaitCondition
        b = self._bridge()
        steps = b.board.lanes[0].steps
        steps[0].wait_condition = WaitCondition(point_id=7, timeout=0)
        steps.extend([SequenceStep(point_id=42), SequenceStep(item_scan="Fehlt"),
                      SequenceStep(wait_only=True)])
        with patch.object(b, "run_command") as run:
            a, missing, scan, wait = b.work_plan()[0]
            run.assert_not_called()
        self.assertEqual([m["role"] for m in a["markers"]], ["Klick", "Trigger"])
        self.assertIn("Unbegrenzt", str(a["issues"]))
        self.assertTrue(missing["issues"] and scan["issues"])
        self.assertFalse(wait["issues"])

    def test_werkbank_phase_mit_zeit_und_wiederholungen(self):
        b = self._bridge()
        lane = b.board.add_loop_lane()
        lane.scheduled_start, lane.repeat = "12:34", 7
        lane.steps.append(SequenceStep(point_id=7))
        key = b.work_checkpoint({"title": "Plan"})["id"]
        b.work_restore({"id": key, "phase": 1, "lane": True})
        copy_lane = b.board.loop_lanes()[1]
        self.assertEqual((copy_lane.repeat, copy_lane.scheduled_start), (7, "12:34"))
        self.assertNotEqual(copy_lane.steps[0].point_id, 7)

    def test_werkbank_sicherungsfehler_verhindert_teilersetzung(self):
        b = self._bridge()
        args = {"old": "Ziel", "new": "Quelle"}
        args["preview"] = b.work_replace(args)["hits"]
        with patch.object(b, "_store_version", side_effect=OSError("voll")):
            self.assertIn("error", b.work_replace(args))
            self.assertEqual(b.points[0].name, "Ziel")
            original = b.filepath.read_bytes()
            b.work_move({"point": 7, "x": 300, "y": 100})
            self.assertTrue(b.save()["dirty"])
            self.assertEqual(original, b.filepath.read_bytes())

    def test_werkbank_papierkorb_ohne_ueberschreiben(self):
        b = self._bridge()
        path = Path("sequences/zwei/sequence.json")
        save_sequence_file(Sequence("zwei"), path)
        self.assertTrue(b.sequence_delete({"name": "zwei"})["ok"])
        self.assertIn("error", b.work_recover({"id": ".."}))
        path.parent.mkdir()
        self.assertIn("error", b.work_recover({"id": "zwei"}))
        path.parent.rmdir()
        self.assertEqual(b.work_recover({"id": "zwei"})["name"], "zwei")
        self.assertTrue(path.exists())

    def test_studio_ansicht_ist_getrennt_von_sequenz_und_export(self):
        bridge = self._bridge()
        original = bridge.filepath.read_bytes()
        values = {"scale": 110, "folders": {"test": "Kampf"}, "favorites": {"test": True}}
        self.assertTrue(bridge.studio_preferences(dict(values, extra="ignorieren"))["ok"])
        other = StudioBridge(Sequence("test"), bridge.filepath, "sequences")
        self.assertEqual(other.studio_preferences(), values)
        self.assertEqual(bridge.filepath.read_bytes(), original)
        self.assertEqual(len(bridge.sequence_list()), 1)
        with patch.object(utils, "atomic_write", side_effect=OSError("gesperrt")):
            self.assertIn("gesperrt", bridge.studio_preferences({})["error"])
        self.assertEqual(other.studio_preferences(), values)

    def test_dashboard_aendert_keine_laufauswahl(self):
        bridge = self._bridge()
        bridge._market_choice = "alt"
        with patch.object(bridge, "_market_read", return_value=({"top": [{"item": "Erz"}]}, "")):
            self.assertEqual(bridge.studio_market()["top"][0]["item"], "Erz")
        self.assertEqual(bridge._market_choice, "alt")

    def test_sitzungswerte_ohne_preis_bleiben_unbekannt(self):
        bridge = self._bridge()
        folder = Path("logs")
        folder.mkdir(exist_ok=True)
        for i, item in enumerate(("Erz", "Unbekannt")):
            (folder / f"{i}.csv").write_text(
                "timestamp,elapsed_sec,event,detail,x,y,extra\n"
                f"2026-02-01 00:00:00,0,session_start,Lauf{i},,,\n"
                f"2026-02-01 00:00:01,1,item_found,{item},,,\n"
                "2026-02-01 00:00:01,1,verify_miss,Inventar,,,\n"
                "2026-02-01 00:00:02,2,timeout,Bank,,,\n"
                "2026-02-01 00:01:00,60,session_end,Ende,,,\n", encoding="utf-8")
        with (patch.object(bridge, "_report_folder", return_value=folder),
              patch.object(bridge, "_yield", return_value={"rows": [["Erz", 1, 150, 150]]}) as price):
            first, second = bridge.studio_trends()["rows"]
        price.assert_called_once()
        self.assertEqual((first["gold"], first["duration"]), (150, 60))
        self.assertEqual(first["problems"], {"Bank": 1})
        self.assertEqual(first["misses"], {"Inventar": 1})
        self.assertIsNone(second["gold"])
        self.assertEqual(second["missing"], 1)

    def test_rettung_ist_am_gemeldeten_pfad_vollstaendig_ladbar(self):
        bridge = self._bridge()
        original = bridge.filepath.read_bytes()
        bridge.points[0].x = 123
        bridge._dirty = True
        path = bridge.rescue_write()
        self.assertIsNotNone(path)
        self.assertTrue(path.is_file())
        seq = load_sequence_file(path)
        self.assertEqual([(p.id, p.x, p.y) for p in seq.points], [(7, 123, 20)])
        self.assertFalse(seq.init_steps[0].unresolved)
        self.assertEqual(seq.init_steps[0].x, 123)
        self.assertEqual(bridge.filepath.read_bytes(), original)

    def test_umbenennen_prueft_fremdaenderung_vor_dem_verschieben(self):
        bridge = self._bridge()
        data = json.loads(bridge.filepath.read_text(encoding="utf-8"))
        data["points"][0]["x"] = 999
        bridge.filepath.write_text(json.dumps(data), encoding="utf-8")
        os.utime(bridge.filepath, (2000000000, 2000000000))
        bridge.board.name = "neu"
        bridge._dirty = True
        answer = bridge.save()
        self.assertTrue(answer["question"])
        self.assertTrue(bridge.filepath.exists())
        self.assertFalse(Path("sequences/neu").exists())
        self.assertEqual(load_sequence_file(bridge.filepath).points[0].x, 999)

    def test_scan_schreibfehler_bleibt_ungespeichert_und_ist_wiederholbar(self):
        bridge = self._bridge()
        bridge._scan_load()
        bridge.scans["Inventar"] = ItemScanConfig(name="Inventar", owner_sequence="test")
        bridge._scan_dirty = True
        with patch("autoclicker.persistence._scan_store.atomic_write",
                   side_effect=OSError("Datenträger voll")):
            answer = bridge.scan_save()
        self.assertEqual(answer["status"]["kind"], "err")
        self.assertTrue(bridge._scan_dirty)
        self.assertFalse(Path("sequences/test/item_scans/inventar.json").exists())
        answer = bridge.scan_save()
        self.assertEqual(answer["status"]["kind"], "ok")
        self.assertFalse(bridge._scan_dirty)
        self.assertTrue(Path("sequences/test/item_scans/inventar.json").exists())

    def test_scan_speichern_bewahrt_entwurf_und_fremde_aenderung(self):
        bridge = self._bridge()
        scan = ItemScanConfig(name="Inventar", owner_sequence="test", color_tolerance=20)
        self.assertTrue(save_item_scan(scan))
        bridge.scan_data()
        bridge.scan_set({"name": scan.name, "field": "tolerance", "value": 30})
        scan.color_tolerance = 40
        self.assertTrue(save_item_scan(scan))

        answer = bridge.scan_save()

        path = Path("sequences/test/item_scans/inventar.json")
        self.assertTrue(answer["foreign"])
        self.assertTrue(answer["dirty"])
        self.assertEqual(answer["status"]["kind"], "err")
        self.assertEqual(load_item_scan_file(path).color_tolerance, 40)
        self.assertEqual(bridge.scans[scan.name].color_tolerance, 30)
        bridge.scan_reload({"discard": True})
        self.assertEqual(bridge.scans[scan.name].color_tolerance, 40)
        self.assertFalse(bridge.scan_data()["foreign"])

    def test_umbenennen_erhaelt_den_erkannten_konflikt_an_scan_dateien(self):
        bridge = self._bridge()
        scan = ItemScanConfig(name="Inventar", owner_sequence="test", color_tolerance=20)
        self.assertTrue(save_item_scan(scan))
        bridge.scan_data()
        scan.color_tolerance = 40
        self.assertTrue(save_item_scan(scan))
        bridge.sequence_set({"field": "name", "value": "Neu"})
        self.assertEqual(bridge.save()["status"]["kind"], "ok")
        self.assertTrue(bridge.scan_save()["foreign"])
        path = Path("sequences/neu/item_scans/inventar.json")
        self.assertEqual(load_item_scan_file(path).color_tolerance, 40)

    def test_dirty_item_scans_are_saved(self):
        def saved():
            bridge._scan_dirty = False
            return {"status": {"kind": "ok", "text": "saved"}}

        bridge = SimpleNamespace(_scan_dirty=True, scan_save=Mock(side_effect=saved),
                                 scan_rescue_write=Mock())

        self.assertIsNone(_save_scans_on_close(bridge))

        bridge.scan_save.assert_called_once_with()
        bridge.scan_rescue_write.assert_not_called()

    def test_clean_item_scans_are_not_saved_again(self):
        bridge = SimpleNamespace(
            _scan_dirty=False,
            scan_save=Mock(),
        )

        self.assertIsNone(_save_scans_on_close(bridge))

        bridge.scan_save.assert_not_called()

    def test_save_error_rescues_the_draft(self):
        bridge = SimpleNamespace(
            _scan_dirty=True,
            scan_save=Mock(return_value={
                "status": {"kind": "err", "text": "Datenträger voll"},
            }),
            scan_rescue_write=Mock(return_value=ScanRescue(Path("backups/x"), ())),
        )

        with patch("sys.stdout"):
            self.assertEqual(_save_scans_on_close(bridge), Path("backups/x"))

    def _draft_over_foreign_scan(self):
        """Entwurf im Fenster (Toleranz 30) über einer fremd geschriebenen Datei (40)."""
        bridge = self._bridge()
        scan = ItemScanConfig(name="Inventar", owner_sequence="test", color_tolerance=20)
        self.assertTrue(save_item_scan(scan))
        bridge.scan_data()
        bridge.scan_set({"name": scan.name, "field": "tolerance", "value": 30})
        return bridge, scan

    def _rescued_scans(self):
        return sorted(Path("backups").rglob("item_scans/inventar.json"))

    def test_schliessen_sichert_den_scan_entwurf_bei_fremder_aenderung(self):
        # Ein Lauf schreibt die Scan-Datei, das Fenster hat einen Entwurf, dann
        # geht es zu. `scan_save()` lehnt zu Recht ab — und danach stand der
        # Entwurf nirgends mehr: `rescue_write()` sichert nur die Sequenz.
        bridge, scan = self._draft_over_foreign_scan()
        scan.color_tolerance = 40
        self.assertTrue(save_item_scan(scan))

        with patch("sys.stdout"):
            _on_close(bridge)

        path = Path("sequences/test/item_scans/inventar.json")
        self.assertEqual(load_item_scan_file(path).color_tolerance, 40)
        rescued = self._rescued_scans()
        self.assertEqual(len(rescued), 1)
        self.assertEqual(load_item_scan_file(rescued[0]).color_tolerance, 30)
        seq = load_sequence_file(rescued[0].parent.parent / "sequence.json")
        self.assertEqual([(p.id, p.x, p.y) for p in seq.points], [(7, 10, 20)])

    def test_schliessen_sichert_den_scan_entwurf_bei_fremd_geaenderter_sequenz(self):
        # Die Sequenz ist ausserhalb geändert: `scan_save()` warnt nur (kind
        # "warn"), und hier stand dann „gespeichert", ohne dass eine Scan-Datei
        # geschrieben war.
        bridge, _scan = self._draft_over_foreign_scan()
        data = json.loads(bridge.filepath.read_text(encoding="utf-8"))
        data["points"][0]["x"] = 999
        bridge.filepath.write_text(json.dumps(data), encoding="utf-8")
        os.utime(bridge.filepath, (2000000000, 2000000000))
        bridge._dirty = True

        with patch("sys.stdout"):
            target = _save_scans_on_close(bridge)

        self.assertIsNotNone(target)
        self.assertEqual(load_sequence_file(bridge.filepath).points[0].x, 999)
        path = Path("sequences/test/item_scans/inventar.json")
        self.assertEqual(load_item_scan_file(path).color_tolerance, 20)
        self.assertEqual([load_item_scan_file(p).color_tolerance
                          for p in self._rescued_scans()], [30])

    def test_unvollstaendige_sicherung_laesst_originale_stehen_und_sagt_es(self):
        # Das Speichern lehnt ab (ein Lauf hat die Scan-Datei geschrieben), und
        # in der Sicherung lässt sich eine Scan-Datei nicht schreiben. Vorher
        # brach die Sicherung an der ersten Scan-Datei ab: `sequence.json` kam
        # gar nicht erst hinein, ein halber Ordner blieb liegen, und die
        # Meldung sagte „gescheitert", ohne ihn zu nennen.
        bridge, scan = self._draft_over_foreign_scan()
        scan.color_tolerance = 40
        self.assertTrue(save_item_scan(scan))
        folder = Path("sequences/test")

        def files():
            return {p: p.read_bytes() for p in folder.rglob("*") if p.is_file()}

        originals = files()
        real_write = utils.atomic_write

        def write(target, text):
            target = Path(target)
            if "backups" in target.parts and target.name == "inventar.json":
                raise OSError("Zugriff verweigert")
            return real_write(target, text)

        with patch("autoclicker.utils.atomic_write", side_effect=write), \
                patch("sys.stdout", new_callable=io.StringIO) as out:
            _on_close(bridge)

        self.assertEqual(files(), originals)
        rescued = sorted(Path("backups").rglob("ungespeichert-*"))
        self.assertEqual(len(rescued), 1)
        seq = load_sequence_file(rescued[0] / "sequence.json")
        self.assertEqual([(p.id, p.x, p.y) for p in seq.points], [(7, 10, 20)])
        self.assertFalse((rescued[0] / "item_scans" / "inventar.json").exists())
        # Was sich schreiben lässt, wird geschrieben: ein Fehler an einer
        # Datei kostet nicht die übrigen.
        self.assertTrue((rescued[0] / "boss_scans" / "bibliothek.json").is_file())
        text = out.getvalue()
        self.assertIn("UNVOLLSTAENDIG", text)
        self.assertIn(str(rescued[0]), text)
        self.assertIn("item_scans/inventar.json", text)
        self.assertNotIn("gesichert:", text)

    def test_only_auto_started_window_closes_the_main_program(self):
        bridge = SimpleNamespace(
            _scan_dirty=False,
            reclick_on_close=Mock(),
            rescue_write=Mock(return_value=None),
        )
        with patch("autoclicker.mailbox.send_command") as send_command:
            _on_close(bridge, False)
            send_command.assert_not_called()
            _on_close(bridge, True)
            _on_close(bridge, True)
            send_command.assert_called_once_with("quit_program")

    def test_neue_sequenz_ueberschreibt_keine_vorhandene(self):
        # „Neu", Namen einer vorhandenen eintippen, Speichern: die Ordner-
        # pruefung stand nur im Zweig mit alter Datei, und die vorhandene
        # sequence.json wurde ueberschrieben (Schritte und Punkte weg).
        existing = self._bridge().filepath
        original = existing.read_bytes()
        bridge = StudioBridge(Sequence("andere"), Path("sequences/andere/sequence.json"),
                              "sequences")
        with patch("sys.stdout"):
            bridge.new({})
            bridge.sequence_set({"field": "name", "value": "test"})
            answer = bridge.save({})
        self.assertEqual(answer["status"]["kind"], "err")
        self.assertEqual(existing.read_bytes(), original)
        self.assertFalse(bridge.work_list()["items"], "Kollision muss vor der Archivierung auffallen")


class StudioStartGeometryTest(unittest.TestCase):
    """Das Fenster geht mittig auf dem Hauptmonitor auf und passt darauf.

    Ohne ausdrückliche Lage ging es bei (312, 312) auf — die Kaskaden-Ecke von
    Windows; pywebviews „mittig“ greift erst, wenn das Fenster schon steht.
    """

    def test_mittig_auf_dem_hauptmonitor(self):
        from autoclicker.sequence_studio import window_geometry
        self.assertEqual(window_geometry((3440, 1440), 1.0),
                         {"x": 920, "y": 220, "width": 1600, "height": 1000})

    def test_skalierter_bildschirm_bleibt_mittig_und_passt(self):
        # 150 %: pywebview multipliziert Lage und Grösse selbst mit dem Faktor.
        # Ohne die Umrechnung stünde das Fenster rechts über den Rand hinaus.
        from autoclicker.sequence_studio import window_geometry
        g = window_geometry((2560, 1440), 1.5)
        left = g["x"] * 1.5
        right = 2560 - (g["x"] + g["width"]) * 1.5
        bottom = 1440 - (g["y"] + g["height"]) * 1.5
        self.assertGreaterEqual(right, 0)
        self.assertGreaterEqual(bottom, 0)
        self.assertLessEqual(abs(left - right), 3)

    def test_kleiner_bildschirm_bekommt_ein_kleineres_fenster(self):
        from autoclicker.sequence_studio import window_geometry
        g = window_geometry((1366, 768), 1.0)
        self.assertLess(g["width"], 1366)
        self.assertLess(g["height"], 768)
        self.assertEqual(g["x"], (1366 - g["width"]) // 2)
        self.assertEqual(g["y"], (768 - g["height"]) // 2)

    def test_ohne_bildschirm_nur_die_groesse(self):
        from autoclicker.sequence_studio import window_geometry
        for screen, scale in ((None, 1.0), ((0, 0), 1.0), ((1920, 1080), 0)):
            self.assertEqual(window_geometry(screen, scale),
                             {"width": 1600, "height": 1000}, (screen, scale))

    def test_start_uebergibt_die_lage_an_pywebview(self):
        import sys
        import types
        from autoclicker import winapi
        from autoclicker.sequence_studio import main

        created = {}

        def create_window(title, **kwargs):
            created.update(kwargs)
            # MagicMock, weil `closing += …` ein `__iadd__` braucht.
            return SimpleNamespace(events=SimpleNamespace(closing=MagicMock()))

        fake = types.ModuleType("webview")
        fake.create_window = create_window
        fake.start = lambda *args, **kwargs: None
        with tempfile.TemporaryDirectory() as folder:
            cwd = os.getcwd()
            os.chdir(folder)
            try:
                save_sequence_file(Sequence("test"), Path("sequences/test/sequence.json"))
                with patch.dict(sys.modules, {"webview": fake}), \
                        patch.object(winapi, "get_screen_size", return_value=(3440, 1440)), \
                        patch.object(winapi, "get_screen_scale", return_value=1.0), \
                        patch.object(winapi, "set_app_id", return_value=True), \
                        patch("sys.stdout"):
                    self.assertEqual(main(["studio", "test"]), 0)
            finally:
                os.chdir(cwd)
        self.assertEqual((created.get("x"), created.get("y")), (920, 220))
        self.assertEqual((created["width"], created["height"]), (1600, 1000))


if __name__ == "__main__":
    unittest.main()
