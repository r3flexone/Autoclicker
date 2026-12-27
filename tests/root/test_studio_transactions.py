"""Gemeinsamer Speicherstand von Punkten, Scans und Bildern im Studio."""

import io
import json
import tempfile
import unittest
from contextlib import chdir, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from test_support import install_platform_stubs

install_platform_stubs()

from autoclicker.editors.sequence_studio.bridge import StudioBridge
from autoclicker.models import BossProfile, ClickPoint, ItemScanConfig, Sequence
from autoclicker.persistence import load_sequence_file, save_item_scan, save_sequence_file
from autoclicker.persistence.transactions import (
    backup_folder, recover_pending, sequence_transaction, sequence_write_lock,
)


def _files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


class StudioTransactionTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.root = Path("sequences")
        self.folder = self.root / "farm"
        seq = Sequence("Farm", points=[ClickPoint(1, 2, "Start", 1)], next_sequence="Farm")
        path = self.folder / "sequence.json"
        self.assertTrue(save_sequence_file(seq, path))
        b = self.bridge = StudioBridge(seq, path, self.root)
        b.scan_new({"name": "Alt"})
        b.scan_new({"name": "Weg"})
        b.boss_scan_new({"name": "Arena"})
        b.icon_scan_new({"name": "Symbol"})
        b.boss_library.append(BossProfile(name="Drache"))
        self.assertEqual(b.scan_save()["status"]["kind"], "ok")
        for name in ("templates/drache.png", "bilder/alt.png", "bilder/weg.png"):
            asset = self.folder / name
            asset.parent.mkdir(exist_ok=True)
            asset.write_bytes(name.encode())
        self.before = _files(self.folder)
        self.previous = {item["id"] for item in b.sequence_backups()["backups"]}

    def _edit(self):
        b = self.bridge
        b.sequence_set({"field": "description", "value": "Entwurf"})
        b.points[0].x = 42
        b.scan_set({"name": "Alt", "field": "name", "value": "Neu"})
        b.scan_delete({"name": "Weg"})
        b.icon_scan_delete({"name": "Symbol"})
        b.boss_library.append(BossProfile(name="Eisriese"))

    def _backups(self):
        return [item["id"] for item in self.bridge.sequence_backups()["backups"] if item["id"] not in self.previous]

    def test_letzte_datei_scheitert_und_wiederholung_gelingt(self):
        b = self.bridge
        self._edit()
        b.sequence_set({"field": "name", "value": "Neu"})
        self.assertEqual(_files(self.folder), self.before)
        with patch("autoclicker.mailbox.send_command") as send:
            with patch("autoclicker.persistence.save_boss_library", return_value=False):
                result = b.save()
            self.assertEqual(result["status"]["kind"], "err")
            self.assertIn("bibliothek.json", result["status"]["text"])
            self.assertEqual(_files(self.folder), self.before)
            self.assertTrue(b._dirty and b._scan_dirty)
            self.assertEqual(b.filepath.parent, self.folder)
            self.assertFalse((self.root / "neu").exists())
            self.assertEqual(self._backups(), [])
            send.assert_not_called()
            self.assertEqual(b.scan_save()["status"]["kind"], "ok")
            send.assert_called_once_with("data_reload")
        self.assertFalse(self.folder.exists() or b._dirty or b._scan_dirty)
        self.assertEqual(b.filepath.parent, self.root / "neu")
        self.assertEqual(load_sequence_file(b.filepath).points[0].x, 42)
        files = _files(b.filepath.parent)
        self.assertEqual(files["bilder/neu.png"], self.before["bilder/alt.png"])
        self.assertIn("item_scans/neu.json", files)
        for retired in ("item_scans/alt.json", "item_scans/weg.json", "bilder/alt.png",
                        "bilder/weg.png", "icon_scans/symbol.json"):
            self.assertNotIn(retired, files)
        self.assertEqual(len(json.loads(files["boss_scans/bibliothek.json"])), 2)
        self.assertFalse(b.scan_data()["foreign"])
        self.assertEqual(_files(backup_folder(self.root, self._backups()[0])), self.before)

    def test_aufnahme_folgt_dem_scan_auch_vor_dem_autosave(self):
        b = self.bridge
        b.scan_set({"name": "Alt", "field": "name", "value": "Mitte"})
        b.scan_set({"name": "Mitte", "field": "name", "value": "Neu"})
        self.assertEqual(b._photo_path("Neu").read_bytes(), self.before["bilder/alt.png"])
        b._photo_path("Neu").write_bytes(b"aktuelle Aufnahme")
        self.assertEqual(b.scan_save()["status"]["kind"], "ok")
        self.assertEqual((self.folder / "bilder/neu.png").read_bytes(), b"aktuelle Aufnahme")
        self.assertFalse((self.folder / "bilder/alt.png").exists())

    def test_ordnerwechsel_scheitert_nach_sicherung(self):
        self._edit()
        with patch("autoclicker.persistence.transactions._install", side_effect=OSError("gesperrt")):
            result = self.bridge.scan_save()
        self.assertEqual(result["status"]["kind"], "err")
        self.assertTrue(result["dirty"])
        self.assertEqual(_files(self.folder), self.before)
        self.assertEqual(self._backups(), [])
        self.assertEqual(self.bridge.scan_save()["status"]["kind"], "ok")

    def test_abbruch_zwischen_den_beiden_umbenennungen(self):
        self._edit()
        with patch("autoclicker.persistence.transactions._install", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.bridge.scan_save()
        self.assertFalse(self.folder.exists())
        self.assertEqual(self._backups(), [])
        recover_pending(self.root)
        self.assertEqual(_files(self.folder), self.before)
        self.assertEqual(self.bridge.scan_save()["status"]["kind"], "ok")

    def test_sicherung_als_eigene_kopie_mit_bildern(self):
        self._edit()
        b = self.bridge
        self.assertEqual(b.save()["status"]["kind"], "ok")
        current = _files(self.folder)
        b.sequence_set({"field": "description", "value": "Noch nicht speichern"})
        key, = self._backups()
        for name, folder in (("Farm Kopie", "farm_kopie"), ("Farm Kopie 2", "farm_kopie_2")):
            self.assertEqual(b.work_recover({"backup": key}), {"name": name})
            copy = self.root / folder
            seq = load_sequence_file(copy)
            self.assertEqual((seq.name, seq.next_sequence, seq.points[0].x), (name, name, 1))
            for path, data in self.before.items():
                if path != "sequence.json":
                    self.assertEqual((copy / path).read_bytes(), data)
        self.assertEqual(_files(self.folder), current)
        self.assertEqual(_files(backup_folder(self.root, key)), self.before)
        self.assertEqual(b.board.description, "Noch nicht speichern")
        self.assertTrue(b._dirty)

    def test_kein_fremder_pfad_und_keine_halbe_kopie(self):
        b = self.bridge
        key = next(iter(self.previous))
        for invalid in ("../farm", "C:/privat", None, key + "/before"):
            self.assertIn("error", b.work_recover({"backup": invalid}))
        with patch.object(b, "_running", return_value=True):
            self.assertIn("error", b.work_recover({"backup": key}))
        with patch("autoclicker.editors.sequence_studio.bridge_workbench.save_sequence_file", return_value=False):
            self.assertIn("error", b.work_recover({"backup": key}))
        self.assertEqual(list(self.root.iterdir()), [self.folder])

    def test_identisches_speichern_erzeugt_keine_ordnerkopie(self):
        self.assertEqual(self.bridge.scan_save()["status"]["kind"], "ok")
        self.assertEqual(self._backups(), [])
        self.assertEqual(_files(self.folder), self.before)

    def test_fremder_schreiber_waehrend_des_kopierens(self):
        with self.assertRaisesRegex(OSError, "geändert"):
            with sequence_transaction(self.folder, self.folder) as staged:
                (staged / "sequence.json").write_bytes(b"entwurf")
                (self.folder / "extern.txt").write_bytes(b"extern")
        self.assertEqual(_files(self.folder), {**self.before, "extern.txt": b"extern"})

    def test_parallele_schreiber_veraendern_das_original_nicht(self):
        self._edit()
        with sequence_write_lock(self.root):
            self.assertEqual(self.bridge.scan_save()["status"]["kind"], "err")
            self.assertFalse(save_item_scan(ItemScanConfig("Alt", owner_sequence="Farm")))
        self.assertEqual(_files(self.folder), self.before)
        self.assertTrue(self.bridge._scan_dirty)
