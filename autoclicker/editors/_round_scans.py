"""Item-Scans in der Klick-Runde: findet einer nichts, sagen, woran es liegt.

Gewünscht am 16.12.2026: die Scans „sollen nur ausgeführt werden und melden
wieso es nicht geht“. Im Spiel läuft dabei ein Timer, für eine Rückfrage ist
keine Zeit. Deshalb drei Ausgänge:

- Die Slots liegen eindeutig woanders: neu ausrichten und sofort noch einmal
  scannen. Gespeichert wird das erst über die Liste am Ende, wie alles andere.
- Da liegt wirklich nichts für diesen Scan: ein Hinweis, der Lauf geht weiter.
- Alles andere beendet den Lauf — mit Grund, Bild und dem Weg zur Abhilfe. Was
  bis dahin gesetzt war, steht trotzdem in der Liste.

Ob die Slots noch sitzen, rechnet `_scan_check.py`; hier steht, was die Runde
daraus macht. Gerufen wird alles aus dem Thread des Laufs.
"""

import copy
from dataclasses import dataclass, replace

from ..imaging import (
    OPENCV_AVAILABLE, fit_to_template, fits_template, match_template_in_image,
    take_screenshot, template_size,
)
from ..runtime.debug import GATE_HOLD, GATE_RUN, GATE_STOP
from ..utils import atomic_write, col, hint, ok, warn
from ..winapi import get_virtual_desktop, resolve_window
from ._scan_check import (
    EMPTY, FITS, MOVED, NEAR_MISS, SlotCheck, check_slots, occupied,
)
from .scan_services import crop_screen_region, remember_photo

SLOTS, PROBLEM, HINT = "slots", "problem", "hint"

# Sieht man gar keinen Slot, geht das Inventar vielleicht gerade erst auf.
LOOKS, LOOK_PAUSE = 3, 0.7
# Ein Desktop-Scan kennt kein Fenster: gesucht wird um die Slots herum, so viele
# Slot-Breiten weit.
DESKTOP_MARGIN = 4

_OLD, _NEW, _OFF = (251, 113, 133), (74, 222, 128), (148, 163, 184)


@dataclass
class _View:
    """Ein Blick auf den Bildschirm — die Slots auf die heutige Lage umgerechnet."""
    image: object
    origin: tuple
    window: tuple | None        # heutiges Fenster-Rechteck, None = Desktop-Scan
    slots: list                 # in derselben Reihenfolge wie `config.slots`
    config: object


@dataclass
class _Fix:
    """Neu ausgerichtete Slots eines Scans, noch nicht gespeichert."""
    owner: str
    file: str                   # `file_key()` der Scan-Datei beim Laden
    slots: list
    window: tuple | None
    image: object
    origin: tuple


def _draw(view: _View, regions: list, marks: list, color) -> object:
    """Der Ausschnitt um `regions`, darin die Slots `marks` als Rahmen."""
    from PIL import ImageDraw
    left = max(0, min(r[0] for r in regions) - view.origin[0] - 24)
    top = max(0, min(r[1] for r in regions) - view.origin[1] - 24)
    right = min(view.image.width, max(r[2] for r in regions) - view.origin[0] + 24)
    bottom = min(view.image.height, max(r[3] for r in regions) - view.origin[1] + 24)
    if right <= left or bottom <= top:      # die alten Slots liegen ausserhalb
        left, top, right, bottom = 0, 0, view.image.width, view.image.height
    picture = view.image.convert("RGB").crop((left, top, right, bottom))
    draw = ImageDraw.Draw(picture)
    dx, dy = view.origin[0] + left, view.origin[1] + top
    for slot in marks:
        x1, y1, x2, y2 = slot.scan_region
        box = (x1 - dx, y1 - dy, x2 - dx, y2 - dy)
        draw.rectangle(box, outline=(0, 0, 0), width=4)
        draw.rectangle(box, outline=color if slot.enabled else _OFF, width=2)
    return picture


class RoundScans:
    """Was die Runde über die Item-Scans EINES Laufs herausgefunden hat."""

    def __init__(self, shots) -> None:
        self.shots = shots
        self.notes: list = []       # {"kind", "name", "text"}, der älteste zuerst
        self.fixes: dict = {}       # Scan-Name → `_Fix`
        self.stopped = ""           # warum der Lauf hier enden musste
        self._hits: set = set()     # Scans, die in dieser Runde schon trafen

    # --- Die Frage aus dem Lauf ------------------------------------------------

    def check(self, state, step, report, again: bool) -> str:
        """Nach jedem Item-Scan: weiter, noch einmal scannen oder aufhören?

        `again`: dieser Block wurde schon einmal wiederholt — dann wird nicht
        noch einmal ausgerichtet, sonst liefe der Block im Kreis.
        """
        name = step.item_scan
        if any(item is not None for _slot, item, _image in report.seen):
            self._hits.add(name)
            return GATE_RUN
        if report.interrupted or state.stop_event.is_set():
            return GATE_RUN
        view, result = self._look_for_slots(state, name)
        if result is None:
            return self._stop(state, name, view)
        if result.verdict == MOVED and not again:
            return self._realign(name, view, result)
        if result.verdict == EMPTY:
            if name in self._hits or step.else_config:
                return self._hint(name, "Kein Slot zu sehen, das Inventar ist wohl leer.")
            return self._stop(state, name, "Kein einziger Slot zu sehen. Ist das Inventar "
                              "offen? Wenn ja, hat sich die Farbe der Slots geändert: "
                              "Hintergrund neu messen.", view, result)
        if result.verdict != FITS:
            return self._stop(state, name, (result.text or "Auch nach dem Ausrichten "
                              "sitzen die Slots nicht.") + " Slots nachziehen.", view, result)
        return self._inspect(state, name, view, result, again)

    def _look_for_slots(self, state, name: str) -> tuple:
        """`(Blick, Ergebnis)` — oder `(Text, None)`, wenn es nichts zu sehen gibt."""
        for attempt in range(LOOKS):
            view = look(state, name)
            if isinstance(view, str):
                return view, None
            result = check_slots(view.image, view.origin, view.slots)
            last = attempt == LOOKS - 1
            if result.verdict != EMPTY or last or state.stop_event.wait(LOOK_PAUSE):
                break
        return view, result

    def _realign(self, name: str, view: _View, result: SlotCheck) -> str:
        """Die Slots auf ihr neues Raster — sofort, gespeichert wird später."""
        plan = result.plan
        moved = {id(slot): (region, click) for slot, region, click in plan.moves}
        new = [replace(slot, scan_region=moved[id(slot)][0], click_pos=moved[id(slot)][1])
               if id(slot) in moved else slot for slot in view.slots]
        config = view.config
        earlier = self.fixes.get(name)
        self.fixes[name] = _Fix(
            owner=config.owner_sequence, slots=copy.deepcopy(new), window=view.window,
            file=config.source_digest,
            image=view.image, origin=view.origin)
        regions = [s.scan_region for s in view.slots + new if s.scan_region]
        marks = [s for s in view.slots if s.scan_region]
        if earlier is None:
            self.shots.add(("scan", name), "before", _draw(view, regions, marks, _OLD))
        self.shots.add(("scan", name), "after",
                       _draw(view, regions, [s for s in new if s.scan_region], _NEW))
        # Nur die Fassung dieses Laufs: `activate_sequence()` lädt die Scans am
        # Ende der Runde frisch von der Platte.
        config.slots = new
        if view.window is not None:
            config.capture_window_rect = tuple(view.window)
        old, now = plan.old, plan.new
        text = (f"Slots waren verschoben und sind neu ausgerichtet: {plan.columns} statt "
                f"{old.columns} je Reihe" if plan.columns != old.columns
                else "Slots waren verschoben und sind neu ausgerichtet")
        text += (f", Abstand {now.step_x:.0f} statt {old.step_x:.0f} px."
                 if abs(now.step_x - old.step_x) >= 1 else ".")
        self._note(SLOTS, name, text + plan.hint)
        return GATE_HOLD

    def _inspect(self, state, name: str, view: _View, result: SlotCheck,
                 again: bool) -> str:
        """Die Slots sitzen. Warum erkennt der Scan dann nichts?"""
        from ..persistence import active_templates_dir
        from ..runtime.item_scan import _best_item
        active = occupied([s for s in view.slots if s.enabled], result.found)
        if not active:
            return self._hint(name, "In den eingeschalteten Slots liegt nichts.")
        items = [item for item in view.config.items if item.enabled]
        crops = [(slot, crop_screen_region(view.image, slot.scan_region, view.origin))
                 for slot in active]
        crops = [(slot, crop) for slot, crop in crops if crop is not None]
        if any(_best_item(state, items, crop, view.config.color_tolerance, False)
               for _slot, crop in crops):
            if again:
                return self._hint(name, "Der Scan sah nichts, einen Moment später waren "
                                        "Items da.")
            # Zwischen Scan und diesem Blick lagen nur Millisekunden bis Sekunden.
            self._note(PROBLEM, name, "Der Scan kam zu früh: einen Moment später waren die "
                                      "Items da. Wartezeit vor dem Scan erhöhen.")
            return GATE_HOLD
        problem = _why_not(items, crops, active_templates_dir(state))
        if problem:
            return self._stop(state, name, problem, view, result)
        return self._hint(name, f"{len(crops)} Slot(s) belegt, aber kein Item dieses "
                                "Scans dabei.")

    # --- Die drei Ausgänge -----------------------------------------------------

    def _note(self, kind: str, name: str, text: str) -> None:
        note = {"kind": kind, "name": name, "text": text}
        if note in self.notes:          # derselbe Scan in jeder Wiederholung
            return
        self.notes.append(note)
        tag = {SLOTS: ok("[SCAN]"), PROBLEM: warn("[SCAN]")}.get(kind, col("[SCAN]", "cyan"))
        print(f"\n{tag} „{name}“: {text}")

    def _hint(self, name: str, text: str) -> str:
        self._note(HINT, name, text)
        return GATE_RUN

    def _stop(self, state, name: str, text: str, view=None, result=None) -> str:
        self._note(PROBLEM, name, text)
        print(hint("  Der Lauf endet hier. Was du bis jetzt gesetzt hast, steht in der Liste."))
        if view is not None and result is not None:
            marks = [s for s in view.slots if s.scan_region]
            regions = [s.scan_region for s in marks] + list(result.found)
            self.shots.add(("problem", name), "before", _draw(view, regions, marks, _OLD))
        self.stopped = f"Scan „{name}“ braucht dich"
        state.stop_event.set()
        return GATE_STOP

    # --- Für die Liste und fürs Speichern --------------------------------------

    @property
    def found(self) -> bool:
        return any(note["kind"] != HINT for note in self.notes)

    def entries(self) -> list:
        """Die Zeilen der Liste. Zu einem Scan mit mehreren Ausrichtungen nur die letzte."""
        rows = []
        for number, note in enumerate(self.notes):
            if note["kind"] == SLOTS and any(
                    n["kind"] == SLOTS and n["name"] == note["name"]
                    for n in self.notes[number + 1:]):
                continue
            key = {SLOTS: "scan", PROBLEM: "problem"}.get(note["kind"])
            rows.append({"key": f"scan-{number}", "id": None, **note,
                         "shots": self.shots.names((key, note["name"])) if key else {}})
        return rows

    def chosen(self, off) -> dict:
        """Die Ausrichtungen, die übernommen werden sollen: Scan-Name → `_Fix`."""
        dropped = {row["name"] for row in self.entries()
                   if row["kind"] == SLOTS and row["key"] in off}
        return {name: fix for name, fix in self.fixes.items() if name not in dropped}

    def outdated(self, off) -> str:
        """Ein Scan, dessen Datei sich seit dem Laden geändert hat — oder ""."""
        from ._round_result import file_key
        return next((name for name, fix in self.chosen(off).items()
                     if not fix.file or file_key(_scan_file(fix.owner, name)) != fix.file), "")

    def save(self, off) -> "list | None":
        """Schreibt die Ausrichtungen. Gibt die alten Inhalte zurück (für
        `restore_files`), oder None — dann ist keine Datei verändert."""
        from ..persistence import load_item_scan_file, save_item_scan
        before = []
        for name, fix in self.chosen(off).items():
            path = _scan_file(fix.owner, name)
            # Prüfung, Rücksicherung und Änderung beziehen sich auf dieselben Bytes.
            try:
                original = path.read_bytes() if path is not None else None
            except OSError:
                original = None
            config = (load_item_scan_file(path, fix.owner, raw=original)
                      if original is not None else None)
            if (config is None or config.source_digest != fix.file
                    or config.slot_names != [slot.name for slot in fix.slots]):
                restore_files(before)
                return None
            before.append((path, original))
            for slot, moved in zip(config.slots, fix.slots):
                slot.scan_region = moved.scan_region
                slot.click_pos = moved.click_pos
            if fix.window is not None:
                config.capture_window_rect = tuple(fix.window)
            if not save_item_scan(config):
                restore_files(before)
                return None
        return before

    def save_photos(self, off) -> None:
        """Der gemerkte Bildschirm zieht mit: sonst lägen die Slots im
        Scans-Reiter über dem Bild von vor dem Umbau."""
        from ..persistence.sequences import sequence_dir
        from ..utils import sanitize_filename
        for name, fix in self.chosen(off).items():
            remember_photo(sequence_dir(fix.owner) / "bilder" / f"{sanitize_filename(name)}.png",
                           fix.image, *fix.origin)


def restore_files(before: list) -> None:
    """Schreibt die von `save()` gemerkten Inhalte zurück."""
    for path, content in before:
        try:
            atomic_write(path, content)
        except OSError:
            print(warn(f"{path} liess sich nicht zurückschreiben."))


def _scan_file(owner: str, name: str):
    """Die Datei eines Scans, oder None."""
    from ..persistence import list_available_item_scans
    return dict(list_available_item_scans(owner)).get(name)


def look(state, name: str) -> "_View | str":
    """Was der Scan gerade sehen müsste — oder ein Text, warum er nicht kann."""
    from ..runtime.item_scan import _plan_scan, _slots_in_window, _window_source
    with state.lock:
        config = state.item_scans.get(name)
        slots = [s for s in config.slots if s.enabled] if config is not None else []
        items = [i for i in config.items if i.enabled] if config is not None else []
    if config is None:
        return f"Den Scan „{name}“ gibt es nicht. Im Block einen anderen wählen."
    if not slots or not items:
        return (f"Es ist kein {'Item' if slots else 'Slot'} eingeschaltet. Im Scan "
                "einschalten, was gesucht werden soll.")
    if not OPENCV_AVAILABLE:
        return "OpenCV fehlt, ohne das erkennt kein Scan etwas. requirements.txt installieren."
    plan = _plan_scan(state, name)
    if plan is None:
        return "Der Scan kann so nicht laufen. Im Scans-Reiter ansehen."
    slots = [s for s in config.slots if s.scan_region]
    if plan.window_title:
        if resolve_window(plan.window_title, plan.window_index, plan.window_reference) is None:
            return (f"Das Fenster „{plan.window_title}“ ist nicht offen. Spiel starten oder "
                    "im Scan das richtige Fenster wählen.")
        source = _window_source(state, name, plan, None, False)
        if source is None:
            return f"Das Fenster „{plan.window_title}“ liess sich nicht aufnehmen."
        image, window = source
        slots = _slots_in_window(name, slots, plan.window_reference or window, window)
        if slots is None:
            return "Die gespeicherte Fensterlage ist ungültig. Aufnahmequelle neu wählen."
        return _View(image.convert("RGB"), (window[0], window[1]), tuple(window), slots, config)
    area = _desktop_area([s.scan_region for s in slots])
    image = take_screenshot(area)
    if image is None:
        return "Der Bildschirm liess sich nicht aufnehmen."
    return _View(image.convert("RGB"), area[:2], None, slots, config)


def _desktop_area(regions: list) -> tuple:
    margin = DESKTOP_MARGIN * max(r[2] - r[0] for r in regions)
    area = (min(r[0] for r in regions) - margin, min(r[1] for r in regions) - margin,
            max(r[2] for r in regions) + margin, max(r[3] for r in regions) + margin)
    desktop = get_virtual_desktop()
    if not desktop:
        return area
    return (max(area[0], desktop[0]), max(area[1], desktop[1]),
            min(area[2], desktop[2]), min(area[3], desktop[3]))


def _why_not(items: list, crops: list, templates) -> str:
    """Warum die Items in `crops` nicht erkannt werden — "" heisst: sie gehören
    zu keinem Item des Scans."""
    sizes = {(item.name, template): template_size(template, templates)
             for item in items for template in item.template_names()}
    if not sizes:
        return ""       # nur Marker-Farben: dafür gibt es kein „fast“
    known = sorted({size for size in sizes.values() if size})
    if not known:
        return "Die Vorlagenbilder fehlen. Die Items neu lernen."
    if not any(fits_template(size, crop.size) for size in known for _slot, crop in crops):
        width, height = crops[0][1].size
        learned = ", ".join(f"{w}×{h}" for w, h in known[:4])
        return (f"Die Slots sind {width}×{height} gross, gelernt sind die Items mit "
                f"{learned}. Die Items neu lernen.")
    best = (0.0, None, None)
    for slot, crop in crops:
        for item in items:
            for template in item.template_names():
                size = sizes[(item.name, template)]
                if not fits_template(size, crop.size):
                    continue
                _match, score, _pos = match_template_in_image(
                    fit_to_template(crop, size), template, item.min_confidence,
                    resize_template=False, report_size_mismatch=False,
                    template_root=templates)
                best = max(best, (score, slot, item), key=lambda b: b[0])
    score, slot, item = best
    if score < NEAR_MISS:
        return ""
    if score >= item.min_confidence:
        return (f"„{item.name}“ in {slot.name} sieht aus wie gelernt ({score:.0%}), aber "
                "seine Marker-Farben passen nicht mehr. Das Item neu lernen.")
    return (f"„{item.name}“ in {slot.name} knapp nicht erkannt: {score:.0%}, verlangt sind "
            f"{item.min_confidence:.0%}. Das Item neu lernen oder die Schwelle senken.")
