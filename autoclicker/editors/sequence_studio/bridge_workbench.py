"""Lokale Werkbank. Stände enthalten nur Sequenz und Punkte, keine Bildschirmbilder."""
import copy
import difflib
import json
import re
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from ...models import POSITIONLESS_BLOCKS, block_type
from ...persistence import load_sequence_file
from ...persistence.schema import stamp
from ...persistence.serialization import _sequence_to_dict
from ...utils import atomic_write, sanitize_filename
from .model import board_to_sequence, palette_from_sequence, palette_to_points, sequence_to_board


def _payload(editor):
    seq = board_to_sequence(editor.board)
    seq.points = palette_to_points(editor.points)
    return stamp(_sequence_to_dict(seq))


def _lines(raw):
    return json.dumps({k: v for k, v in raw.items() if k != "_studio"},
                      sort_keys=True, ensure_ascii=False, indent=2).splitlines()


def _trash():
    from ...persistence.paths import BACKUPS_DIR
    root = Path(BACKUPS_DIR) / "sequences"
    return {p.name: p for p in root.iterdir()
            if p.is_dir() and p.resolve().parent == root.resolve()
            and (p / "sequence.json").is_file()} if root.is_dir() else {}


class BridgeWorkbenchMixin:
    def _archive(self):
        from ...persistence.paths import BACKUPS_DIR
        return Path(BACKUPS_DIR) / "studio"

    def _store_version(self, raw, name, title, kind="version", **extra):
        folder = self._archive()
        folder.mkdir(parents=True, exist_ok=True)
        key = uuid4().hex
        raw["_studio"] = dict(name=name, title=title, kind=kind,
                              date=datetime.now().isoformat(timespec="microseconds"), **extra)
        atomic_write(folder / f"{key}.json", json.dumps(raw, ensure_ascii=False, allow_nan=False))
        return key

    def _archive_before_save(self, path):
        if path.is_file():
            raw = json.loads(path.read_text(encoding="utf-8"))
            self._store_version(raw, self.board.name, "Vor dem Speichern")
        else:
            self._store_version(_payload(self), self.board.name, "Erster Entwurf")

    def _read_version(self, key):
        if not isinstance(key, str) or not re.fullmatch("[a-f0-9]{32}", key):
            raise ValueError("Ungültiger Stand.")
        path = self._archive() / f"{key}.json"
        raw = json.loads(path.read_text(encoding="utf-8"))
        meta = raw["_studio"]
        if meta["kind"] == "version" and meta["name"] != self.board.name:
            raise ValueError("Andere Sequenz.")
        return path, raw

    def work_list(self, data=None):
        items, broken = [], 0
        for path in self._archive().glob("*.json"):
            try:
                meta = json.loads(path.read_text(encoding="utf-8"))["_studio"]
                if not all(isinstance(meta[key], str) for key in ("title", "date", "kind", "name")):
                    raise ValueError("Ungültige Metadaten.")
                if meta["kind"] != "version" or meta["name"] == self.board.name:
                    items.append(dict(meta, id=path.stem))
            except (ValueError, KeyError, OSError, TypeError):
                broken += 1
        return {"items": sorted(items, key=lambda m: m.get("date", ""), reverse=True),
                "broken": broken, "trash": sorted(_trash())}

    def work_checkpoint(self, data):
        title = str(data.get("title") or "").strip()
        if not title:
            return {"error": "Bitte einen Namen angeben."}
        try:
            if data.get("template"):
                groups = self._selection_groups()
                steps = [lane.steps[i] for lane, rows in groups for i in rows]
                if not steps:
                    return {"error": "Erst einen oder mehrere Blöcke auswählen."}
                ids = {s.point_id for s in steps}
                ids.update(getattr(getattr(s, f), "point_id", None)
                           for s in steps for f in self._REF_FIELDS)
                from ...models import LoopPhase, Sequence
                seq = Sequence(name=title, loop_phases=[LoopPhase(name=title, steps=steps)])
                seq.points = [p for p in palette_to_points(self.points) if p.id in ids]
                key = self._store_version(stamp(_sequence_to_dict(seq)), self.board.name,
                                          title, "template", count=len(steps))
            else:
                key = self._store_version(_payload(self), self.board.name, title)
            return {"id": key}
        except (OSError, ValueError) as exc:
            return {"error": str(exc)}

    def work_compare(self, data):
        try:
            path, raw = self._read_version(data["id"])
            if "good" in data:
                raw["_studio"]["good"] = bool(data["good"])
                atomic_write(path, json.dumps(raw, ensure_ascii=False))
            other = self._read_version(data["other"])[1] if data.get("other") else _payload(self)
            seq = load_sequence_file(path)
            if not seq:
                raise ValueError("Stand nicht lesbar.")
            lanes = sequence_to_board(seq).lanes
            diff = difflib.unified_diff(_lines(raw), _lines(other), n=2, lineterm="")
            return {"diff": "\n".join(diff), "lanes": [
                {"name": lane.name, "steps": [s.name or block_type(s) for s in lane.steps]}
                for lane in lanes]}
        except (OSError, KeyError, TypeError, ValueError) as exc:
            return {"error": str(exc)}

    def work_restore(self, data):
        try:
            path, raw = self._read_version(data["id"])
            seq = load_sequence_file(path)
            if not seq:
                raise ValueError("Stand nicht lesbar.")
            source = sequence_to_board(seq)
            if raw["_studio"]["kind"] == "template":
                steps = [s for lane in source.lanes for s in lane.steps]
            elif "phase" in data:
                steps = source.lanes[int(data["phase"])].steps
                if "row" in data:
                    steps = [steps[int(data["row"])]]
            else:
                source.name = self.board.name
                self.board, self.points = source, palette_from_sequence(seq)
                self._selection_clear()
                self._points_apply()
                return self._changed("Stand als Entwurf übernommen.", offer=True)
            return self._insert_from_version(seq, source, steps, data)
        except (OSError, KeyError, ValueError, IndexError, TypeError) as exc:
            return self._report(f"Übernahme fehlgeschlagen. {exc}", "err")

    def _insert_from_version(self, seq, source, steps, data):
        target = self.sel_lane or next(iter(self.board.loop_lanes()), None)
        if (target is None and not data.get("lane")) or not steps:
            raise ValueError("Keine Blöcke oder keine Zielphase.")
        pool = {p.id: p for p in seq.points}
        if any(self._dangling_in(s, pool) for s in steps):
            raise ValueError("Im Stand fehlt ein Punkt.")
        if data.get("lane"):
            original = source.lanes[int(data["phase"])]
            target = self.board.add_loop_lane()
            target.name = original.name
            target.repeat = original.repeat
            target.scheduled_start = original.scheduled_start
            self._phase_focus = self.board.position(target)
            at = 0
        else:
            at = max(self.sel_rows) + 1 if self.sel_rows else len(target.steps)
        count, _, missing = self._import_steps(steps, pool, target, at)
        self._selection_replace([(target, range(at, at + count))], target)
        self._points_apply()
        msg = f"{count} Blöcke eingefügt."
        if missing:
            msg += " Fehlende Scans: " + ", ".join(missing)
        return self._changed(msg, "warn" if missing else "ok", offer=True)

    def work_recover(self, data):
        try:
            path = _trash().get(data.get("id"))
            if not path or self._running():
                return {"error": "Sicherung fehlt oder Lauf aktiv."}
            seq = load_sequence_file(path)
            if not seq or self._sequence_folder(seq.name) or seq.name in self._tabs:
                return {"error": "Nicht lesbar oder Name bereits vergeben."}
            target = Path(self.sequences_dir) / sanitize_filename(seq.name)
            if target.exists() or target.resolve() == self.filepath.parent.resolve():
                return {"error": "Zielordner bereits belegt."}
            path.rename(target)
            return {"name": seq.name}
        except (ValueError, OSError) as exc:
            return {"error": str(exc)}

    # Nur der Sequenzeditor ist pro Dokument getrennt. Scans werden vor dem
    # Wechsel gespeichert und anschließend frisch eingelesen.
    _TAB_FIELDS = ("board", "points", "filepath", "_dirty", "_state_file",
                   "sel_lane", "sel_rows", "sel_other", "sel_anchor",
                   "_edit_current", "_edit_undo", "_edit_redo", "_edit_offer",
                   "_edit_group", "_edit_time")

    def _tab_copy(self):
        editor = object.__new__(type(self))
        editor.__dict__.update({key: getattr(self, key) for key in self._TAB_FIELDS})
        editor.sequences_dir = self.sequences_dir
        return editor

    def work_tab(self, data):
        name = data.get("name")
        if self._scan_dirty:
            return self._report("Zuerst die Scans speichern.", "warn")
        if name == self.board.name or self.board.name in self._tabs:
            return self._report("Name bereits geöffnet. Bitte eindeutig benennen.", "warn")
        current = self._tab_copy()
        try:
            if self._dirty:
                self._store_version(_payload(self), self.board.name, "Entwurf beim Reiterwechsel", "draft")
        except (OSError, ValueError) as exc:
            return self._report(f"Entwurf nicht gesichert. {exc}", "err")
        if name in self._tabs:
            target = self._tabs.pop(name)
            self.__dict__.update({key: getattr(target, key) for key in self._TAB_FIELDS})
            self._scan_init()
            self._scan_load()
        else:
            folder = self._sequence_folder(name) if name else None
            if not folder or folder.resolve() == self.filepath.parent.resolve():
                return self._report("Sequenz fehlt oder ist bereits offen.", "warn")
            result = self.load({"name": name, "discard": True})
            if self.filepath == current.filepath:
                return result
        self._tabs[current.board.name] = current
        return self._report(f"Geöffnet: {self.board.name}")

    def work_close_tab(self, data):
        editor = self._tabs.get(data.get("name"))
        if editor:
            if editor._dirty:
                try:
                    self._store_version(_payload(editor), editor.board.name, "Geschlossener Entwurf", "draft")
                except (ValueError, OSError) as exc:
                    return self._report(str(exc), "err")
            del self._tabs[data["name"]]
        return self._report("Reiter geschlossen.")

    @staticmethod
    def _replacements(editor, old, new, *, apply=False):
        fields = [(editor.board, "description", "Beschreibung")]
        fields.extend((lane, "name", "Phase") for lane in editor.board.loop_lanes())
        fields.extend((p, "name", f"Punkt #{p.id}") for p in editor.points)
        hits = []
        for obj, field, label in fields:
            text = getattr(obj, field)
            if text and old in text:
                value = text.replace(old, new)
                hits.append([editor.board.name, label, text, value])
                if apply:
                    setattr(obj, field, value)
        return hits

    def work_replace(self, data):
        """Erst Vorschau, dann exakt diese Treffer in den Entwürfen ändern."""
        old, new = data.get("old"), data.get("new")
        if not old or not isinstance(old, str) or not isinstance(new, str) or old == new:
            return {"error": "Unterschiedliche Such- und Ersatztexte angeben."}
        changes = {e: self._replacements(e, old, new) for e in [self, *self._tabs.values()]}
        hits = [hit for group in changes.values() for hit in group]
        if "preview" not in data:
            return {"hits": hits}
        if hits != data["preview"]:
            return {"error": "Treffer geändert. Vorschau erneuern."}
        # Erst alle Stände sichern. Bei Schreibfehlern bleibt jeder Reiter intakt.
        staged = {}
        try:
            for editor, matches in changes.items():
                if not matches:
                    continue
                clone = copy.deepcopy(editor._tab_copy())
                self._replacements(clone, old, new, apply=True)
                clone._points_apply()
                clone._edit_commit("Text ersetzt")
                self._store_version(_payload(editor), editor.board.name, "Vor Textersetzung")
                if editor is not self:
                    self._store_version(_payload(clone), clone.board.name, "Entwurf nach Textersetzung", "draft")
                staged[editor] = clone
        except (ValueError, OSError) as exc:
            return {"error": str(exc)}
        for editor, clone in staged.items():
            editor.__dict__.update({key: getattr(clone, key) for key in self._TAB_FIELDS})
        return {"count": len(hits)}

    def work_move(self, data):
        point = self._point(data.get("point"))
        if not point or not all(type(data.get(k)) is int for k in ("x", "y")):
            return self._report("Punkt oder Position ungültig.", "warn")
        point.x, point.y = data["x"], data["y"]
        self._points_apply()
        return self._changed(f"Punkt #{point.id} verschoben" + self._moved_along(point.id),
                             offer=True)

    def _preview_markers(self, step):
        issues, markers = [], []
        refs = [("Klick", step)] if not step.wait_only and block_type(step) not in POSITIONLESS_BLOCKS else []
        refs += [("Trigger", step.wait_condition), ("Prüfung", step.verify_condition)]
        if step.else_config and step.else_config.action == "click":
            refs.append(("ELSE", step.else_config))
        for role, ref in refs:
            if ref is None:
                continue
            point = self._point(ref.point_id)
            if not point:
                issues.append(f"{role} ohne gültigen Punkt")
            else:
                markers.append({"role": role, "point": point.id})
                if role in ("Trigger", "Prüfung") and point.color is None:
                    issues.append(f"{role} ohne gespeicherte Farbe")
        return issues, markers

    def _preview_step(self, step, default_timeout):
        issues, markers = self._preview_markers(step)
        if step.key_press is not None and not step.key_press.strip():
            issues.append("Taste fehlt")
        wc = step.wait_condition
        timeout = None
        if wc and not wc.check_only:
            timeout = wc.timeout if wc.timeout is not None else default_timeout
            if timeout == 0:
                issues.append("Unbegrenztes Warten. Zeitlimit oder ELSE prüfen.")
            elif timeout is not None and timeout < 0:
                issues.append("Ungültiges Zeitlimit")
        for field, folder in self._SCAN_DIRS:
            scan = getattr(step, field, None)
            if scan is not None and (not scan or not (self.filepath.parent / folder / (sanitize_filename(scan) + ".json")).is_file()):
                issues.append(f"Scan fehlt: {scan}")
        return {"markers": markers, "issues": issues, "timeout": timeout,
                "region": step.screenshot_region, "maximum": step.delay_max}

    def work_plan(self, data=None):
        from ...config import CONFIG
        timeout = self._without_else().get("seconds", CONFIG.pixel_wait_timeout)
        plan = [[self._preview_step(s, timeout) for s in lane.steps] for lane in self.board.lanes]
        following = self.board.next_sequence
        if following and following != self.board.name and not self._sequence_folder(following):
            last = next((rows[-1] for rows in reversed(plan) if rows), None)
            if last:
                last["issues"].append(f"Folgesequenz fehlt: {following}")
        return plan
