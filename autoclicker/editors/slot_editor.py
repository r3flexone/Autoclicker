"""
Slot-Editor für den Autoclicker.
Ermöglicht das Erstellen und Bearbeiten von Slot-Definitionen für Item-Scans.
"""

import copy
import time
from typing import Optional

from ..models import ItemSlot, AutoClickerState
from ..config import CONFIG
from ..utils import safe_input, sanitize_filename, next_free_name, is_cancel, confirm, interactive_select, col, ok, err, warn, info, hint, header, breadcrumb, suggest_command, coord_context, cancel_hint
from ..winapi import get_cursor_pos, resolve_window
from ..imaging import (
    PILLOW_AVAILABLE, OPENCV_AVAILABLE, NUMPY_AVAILABLE,
    take_screenshot, get_pixel_color, select_region, get_color_name
)
from ..persistence import (
    save_scan_slots, list_slot_presets, save_slot_preset,
    load_slot_preset, delete_slot_preset, active_sequence_dir
)
from .scan_services import detect_slots_in_image



_SLOT_KNOWN = ["auto", "repair", "add", "edit", "del", "show", "save", "load", "preset",
               "help", "done", "cancel"]


def run_slot_editor(state: AutoClickerState) -> None:
    """Interaktiver Editor für die Slots des gewählten Item-Scans.

    Eine Befehlsschleife wie der Loop-Phasen-Editor: `_slot_editor_step()` liest
    eine Eingabe, `_slot_command()` sagt, wer zuständig ist, jeder Befehl ist
    eine `_slot_*`-Funktion. Was über die Befehle hinweg gilt — der Snapshot
    für `cancel` —, trägt `_SlotSession`.
    """
    print(header("SLOT-EDITOR (gewählter Item-Scan)"))
    print(f"  {breadcrumb('Hauptmenü', 'Item-Scan', 'Slots')}")

    if not PILLOW_AVAILABLE:
        print(f"\n{err('Pillow nicht installiert!')}")
        print("         Installieren mit: pip install pillow")
        return

    session = _SlotSession(state)
    _print_slot_overview(state)
    _print_slot_help()

    while True:
        try:
            if _slot_editor_step(state, session):
                return
        except (KeyboardInterrupt, EOFError):
            session.discard(state, "\n")
            return


class _SlotSession:
    """Der Stand, den `cancel` wiederherstellt.

    Transaktional wie der Item-Editor: Snapshot am Start, Änderungen passieren
    in-memory, gespeichert wird erst bei 'done' — 'cancel' stellt den
    Originalzustand wieder her (inkl. zwischenzeitlichem Preset-Laden).
    """

    def __init__(self, state: AutoClickerState) -> None:
        self.backup = None
        self.refresh(state)

    def refresh(self, state: AutoClickerState) -> None:
        with state.lock:
            self.backup = copy.deepcopy(state.scan_slots)

    def discard(self, state: AutoClickerState, prefix: str = "") -> None:
        with state.lock:
            state.scan_slots = self.backup
        save_scan_slots(state)
        print(prefix + col("[ABBRUCH]", "yellow") + " Änderungen verworfen.")


def _slot_editor_step(state: AutoClickerState, session: _SlotSession) -> bool:
    """Eine Eingabe des Slot-Editors. True = der Editor ist beendet."""
    with state.lock:
        slot_count = len(state.scan_slots)
    user_input = safe_input(f"[SLOTS: {slot_count}] > ").strip()
    cmd = user_input.lower()

    if cmd in ("done", "d"):
        if not save_scan_slots(state):
            print(err("Speichern fehlgeschlagen — der Editor bleibt offen."))
            return False
        print(ok("Slot-Editor beendet."))
        return True
    if is_cancel(cmd):
        session.discard(state)
        return True
    if not cmd:
        return False
    found = _slot_command(cmd, user_input)
    if found is None:
        suggestion = suggest_command(cmd, _SLOT_KNOWN)
        print(f"  -> Unbekannter Befehl.{suggestion} {hint('(? = Hilfe)')}")
        return False
    handler, argument = found
    handler(state, session, argument)
    return False


def _slot_command(cmd: str, user_input: str):
    """Wer für eine Eingabe zuständig ist, samt Argument — oder None.

    Ganze Befehle zuerst (`del all` gewinnt so vor `del <Nr>`), dann die mit
    Argument. Befehle werden klein verglichen; Preset-Namen behalten die
    getippte Schreibweise.
    """
    handler = _SLOT_EXACT.get(cmd)
    if handler is not None:
        return handler, ""
    for prefix, handler, keeps_case in _SLOT_PREFIXED:
        if cmd.startswith(prefix):
            if keeps_case:
                return handler, user_input[len(prefix):].strip()
            return handler, cmd[len(prefix):]
    return None


def _print_slot_overview(state: AutoClickerState) -> None:
    with state.lock:
        current_slots = list(state.scan_slots.values())
    if current_slots:
        print(f"\nAktuelle Slots ({len(current_slots)}):")
        for i, slot in enumerate(current_slots):
            print(f"  {i+1}. {slot}")
    else:
        print("\n  (Keine Slots vorhanden)")

    presets = list_slot_presets()
    if presets:
        print(f"\nVerfügbare Presets ({len(presets)}):")
        for name, _path, count in presets:
            print(f"  - {name} ({count} Slots)")


def _print_slot_help() -> None:
    print("\n" + "-" * 60)
    print("Befehle:")
    print("  auto           - AUTOMATISCHE Slot-Erkennung (fragt: Items gleich mitlernen?)")
    print("  repair         - Slots NEU VERMESSEN (Namen bleiben, nur Koordinaten neu)")
    print("  add            - Neuen Slot hinzufügen")
    print("  edit <Nr>      - Slot bearbeiten")
    print("  del <Nr>       - Slot löschen")
    print("  del all        - ALLE Slots löschen")
    print("  show / s       - Alle Slots anzeigen")
    print("  save <Name>    - Als Preset speichern")
    print("  load <Name>    - Preset laden")
    print("  preset del <N> - Preset löschen")
    print(f"  help / ? | done / d | cancel / {cancel_hint()}")
    print("-" * 60)


def _slot_number(argument: str, usage: str):
    """Die getippte Nummer — oder None, und das Format wird gesagt."""
    try:
        return int(argument)
    except ValueError:
        print(f"  -> Format: {usage}")
        return None


def _slot_help(state, session, argument) -> None:
    _print_slot_help()


def _slot_show(state, session, argument) -> None:
    with state.lock:
        if not state.scan_slots:
            print("  (Keine Slots)")
            return
        print(f"\nSlots ({len(state.scan_slots)}):")
        for i, slot in enumerate(state.scan_slots.values()):
            print(f"  {i+1}. {slot}")


def _slot_auto(state, session, argument) -> None:
    slot_auto_detect(state)  # gespeichert wird bei 'done'


def _slot_repair_command(state, session, argument) -> None:
    # Anders als 'auto' schreibt die Reparatur sofort — und sie fasst optional
    # Punkte und Sequenzdateien mit an, die 'cancel' gar nicht zuruecknehmen
    # koennte. Damit 'cancel' nicht die halbe Aenderung rueckgaengig macht, wird
    # der Snapshot nachgezogen.
    if slot_repair(state):
        session.refresh(state)
        print(f"  {hint('Bereits gespeichert — cancel nimmt das nicht zurueck.')}")


def _slot_add(state, session, argument) -> None:
    slot = create_slot(state)
    if slot:
        with state.lock:
            state.scan_slots[slot.name] = slot
        print(f"  + Slot '{slot.name}' hinzugefügt")


def _slot_edit(state, session, argument) -> None:
    number = _slot_number(argument, "edit <Nr>")
    if number is None:
        return
    # Unter Lock nur Slot/Namen auflösen — edit_slot blockiert auf Input und
    # läuft daher AUSSERHALB des Locks.
    with state.lock:
        slot_list = list(state.scan_slots.items())
    if not 1 <= number <= len(slot_list):
        print(f"  -> Ungültig! Verfügbar: 1-{len(slot_list)}")
        return
    name, slot = slot_list[number - 1]
    new_slot = edit_slot(slot)
    if new_slot:
        with state.lock:
            if new_slot.name != name:      # umbenannt: alter Schlüssel weg
                del state.scan_slots[name]
            state.scan_slots[new_slot.name] = new_slot
        print(f"  + Slot '{new_slot.name}' aktualisiert")


def _slot_delete_all(state, session, argument) -> None:
    with state.lock:
        count = len(state.scan_slots)
    if not count:
        print("  -> Keine Slots vorhanden!")
        return
    if confirm(f"  {count} Slot(s) wirklich löschen?"):
        with state.lock:
            state.scan_slots.clear()
        print(f"  + {count} Slot(s) gelöscht!")
    else:
        print("  -> Abgebrochen")


def _slot_delete_one(state, session, argument) -> None:
    number = _slot_number(argument, "del <Nr>")
    if number is None:
        return
    with state.lock:
        slot_names = list(state.scan_slots.keys())
        name = (slot_names[number - 1] if 1 <= number <= len(slot_names) else None)
        if name is not None:
            del state.scan_slots[name]
    if name is None:
        print(f"  -> Ungültig! Verfügbar: 1-{len(slot_names)}")
        return
    print(f"  + Slot '{name}' gelöscht")


def _slot_preset_save(state, session, preset_name) -> None:
    if preset_name:
        save_slot_preset(state, preset_name)
    else:
        print("  -> Format: save <Name>")


def _slot_preset_load(state, session, preset_name) -> None:
    if preset_name:
        load_slot_preset(state, preset_name)
    else:
        print("  -> Format: load <Name>")


def _slot_preset_delete(state, session, preset_name) -> None:
    if preset_name:
        delete_slot_preset(preset_name)
    else:
        print("  -> Format: preset del <Name>")


_SLOT_EXACT = {
    "help": _slot_help, "?": _slot_help,
    "show": _slot_show, "s": _slot_show,
    "auto": _slot_auto,
    "repair": _slot_repair_command, "reparieren": _slot_repair_command,
    "fix": _slot_repair_command,
    "add": _slot_add,
    "del all": _slot_delete_all,
}
# (Präfix, Befehl, Argument in getippter Schreibweise?)
_SLOT_PREFIXED = [
    ("edit ", _slot_edit, False),
    ("del ", _slot_delete_one, False),
    ("save ", _slot_preset_save, True),
    ("load ", _slot_preset_load, True),
    ("preset del ", _slot_preset_delete, True),
]


_CREATE_CANCELLED = "  -> Slot-Erstellung abgebrochen"


def create_slot(state: AutoClickerState) -> Optional[ItemSlot]:
    """Erstellt einen neuen Slot interaktiv.

    Stufen: Name (`_ask_new_slot_name`) → Region → Farben zeigen → Hintergrund
    (`_ask_slot_background`) → Klickstelle (`_ask_click_position`) → Screenshot
    ablegen. Ein Abbruch in einer Stufe sagt es und gibt None zurück.
    """
    slot_name = _ask_new_slot_name(state)
    if slot_name is None:
        return None

    print("\n  Scan-Region definieren (Bereich wo das Item angezeigt wird):")
    print("  ('cancel' in Konsole = abbrechen)")
    region = select_region()
    if not region:
        print(_CREATE_CANCELLED)
        return None

    print("\n  Analysiere Farben in diesem Bereich...")
    img = take_screenshot(region)
    if img:
        _print_top_colors(img, slot_name)

    background = _ask_slot_background()
    if background is _CANCELLED:
        print(_CREATE_CANCELLED)
        return None
    click_pos = _ask_click_position(region)
    if img:
        _save_slot_screenshot(state, img, slot_name)
    return ItemSlot(name=slot_name, scan_region=region, click_pos=click_pos,
                    slot_color=background)


# Abbruch ist hier nicht None: „keine Hintergrundfarbe" ist ein gültiges Ergebnis.
_CANCELLED = object()


def _ask_new_slot_name(state: AutoClickerState) -> Optional[str]:
    """Der Name des neuen Slots — oder None (abgebrochen, gesagt).

    `len(...) + 1` stand hier und schlug nach dem ersten Loeschen einen Namen
    vor, den es schon gibt - dann fragte der Editor nach dem Ueberschreiben,
    obwohl man nur "der naechste, bitte" gemeint hat. `next_free_name()` fuellt
    Luecken und ist genau dafuer da (dieselbe Funktion nutzt `slot_auto_detect`).
    """
    with state.lock:
        proposal = next_free_name("Slot", state.scan_slots)
    slot_name = safe_input(f"  Slot-Name (Enter = '{proposal}', 'cancel'): ").strip()
    if is_cancel(slot_name):
        print(_CREATE_CANCELLED)
        return None
    slot_name = slot_name or proposal

    # Slots sind per Name indexiert — ein doppelter Name überschriebe still.
    with state.lock:
        name_exists = slot_name in state.scan_slots
    if name_exists and not confirm(f"  '{slot_name}' existiert bereits. Überschreiben?"):
        print(_CREATE_CANCELLED)
        return None
    return slot_name


def _print_top_colors(img, slot_name: str) -> None:
    """Die häufigsten Farben der Region, auf 5er-Stufen gerundet."""
    from .item_editor.markers import rounded_color_counts
    color_counts = rounded_color_counts(img)
    marker_count = CONFIG.scan_marker_count
    sorted_colors = sorted(color_counts.items(), key=lambda c: c[1], reverse=True)[:marker_count]
    print(f"  Top {marker_count} Farben in {slot_name}:")
    for i, (color, count) in enumerate(sorted_colors):
        print(f"    {i+1}. RGB{color} - {get_color_name(color)} ({count} Pixel)")


def _ask_slot_background():
    """Hintergrundfarbe des leeren Slots (wird bei Items ausgeschlossen).

    Gibt die Farbe zurück, None (übersprungen bzw. unlesbar) oder `_CANCELLED`.
    """
    print("\n  Hintergrundfarbe des leeren Slots markieren:")
    print("  (Diese Farbe wird bei Item-Erkennung ignoriert)")
    print("  Bewege Maus auf den Slot-Hintergrund, Enter (oder 'skip')...")
    bg_input = safe_input().strip().lower()
    if is_cancel(bg_input):
        return _CANCELLED
    if bg_input == "skip":
        return None
    x, y = get_cursor_pos()
    slot_color = get_pixel_color(x, y)
    if slot_color:
        print(f"  -> Hintergrundfarbe: RGB{slot_color} ({get_color_name(slot_color)})")
    else:
        print("  -> Farbe konnte nicht gelesen werden, überspringe...")
    return slot_color


def _ask_click_position(region) -> tuple[int, int]:
    """Wo geklickt wird: die Maus, oder mit 'center' die Mitte der Region."""
    print("\n  Klickposition definieren (wo geklickt wird wenn Item gefunden):")
    print("  Bewege Maus zur Klickposition, Enter (oder 'center' für Mitte)...")
    if safe_input().strip().lower() == "center":
        x1, y1, x2, y2 = region
        click_x, click_y = (x1 + x2) // 2, (y1 + y2) // 2
    else:
        click_x, click_y = get_cursor_pos()
    print(f"  -> Klickposition: {coord_context(click_x, click_y)}")
    return click_x, click_y


def _save_slot_screenshot(state: AutoClickerState, img, slot_name: str) -> None:
    try:
        screenshots_dir = active_sequence_dir(state) / "bilder"
        screenshots_dir.mkdir(parents=True, exist_ok=True)
        screenshot_path = screenshots_dir / f"{sanitize_filename(slot_name)}.png"
        img.save(screenshot_path)
        print(f"  -> Screenshot gespeichert: {screenshot_path}")
    except Exception as e:
        print(f"  -> Screenshot speichern fehlgeschlagen: {e}")


_SLOT_EDIT_OPTIONS = ["Name", "Scan-Region", "Klickposition", "Hintergrundfarbe",
                      "Ein-/ausschalten", "Fertig"]
_SLOT_EDIT_DONE = 5


def edit_slot(slot: ItemSlot) -> Optional[ItemSlot]:
    """Bearbeitet einen bestehenden Slot — Feld für Feld, bis 'Fertig'.

    Gearbeitet wird auf einer Kopie (`draft`); der übergebene Slot bleibt
    unangetastet, bis der Aufrufer das Ergebnis übernimmt.
    """
    print(f"\n  Bearbeite Slot: {slot.name}")
    print(f"    Region: {slot.scan_region}")
    print(f"    Klickpos: {slot.click_pos}")
    print(f"    Aktiv: {'ja' if slot.enabled else 'nein'}")
    if slot.slot_color:
        print(f"    Hintergrund: RGB{slot.slot_color}")

    draft = ItemSlot(name=slot.name, scan_region=slot.scan_region, click_pos=slot.click_pos,
                     slot_color=slot.slot_color, enabled=slot.enabled, id=slot.id)
    while True:
        choice = interactive_select(_SLOT_EDIT_OPTIONS, title="\n  Was ändern?",
                                    allow_cancel=False)
        if choice == _SLOT_EDIT_DONE:
            return draft
        handler = _SLOT_EDIT_FIELDS.get(choice)
        if handler is not None:
            handler(draft)


def _edit_slot_name(draft: ItemSlot) -> None:
    name_input = safe_input(f"  Neuer Name (Enter = '{draft.name}'): ").strip()
    if name_input:
        draft.name = name_input
        print(f"  -> Name geändert zu '{draft.name}'")


def _edit_slot_region(draft: ItemSlot) -> None:
    print("\n  Neue Scan-Region definieren...")
    region = select_region()
    if region:
        draft.scan_region = region
        print(f"  -> Region geändert zu {draft.scan_region}")


def _edit_slot_click(draft: ItemSlot) -> None:
    print("  Bewege Maus zur neuen Klickposition, Enter...")
    safe_input()
    draft.click_pos = get_cursor_pos()
    print(f"  -> Klickposition geändert zu {draft.click_pos}")


def _edit_slot_color(draft: ItemSlot) -> None:
    print("  Bewege Maus zum Slot-Hintergrund, Enter...")
    safe_input()
    x, y = get_cursor_pos()
    color = get_pixel_color(x, y)
    if color:
        draft.slot_color = color
        print(f"  -> Hintergrundfarbe geändert zu RGB{draft.slot_color}")


def _edit_slot_toggle(draft: ItemSlot) -> None:
    draft.enabled = not draft.enabled
    print(f"  -> Slot {'eingeschaltet' if draft.enabled else 'ausgeschaltet'}")


_SLOT_EDIT_FIELDS = {
    0: _edit_slot_name,
    1: _edit_slot_region,
    2: _edit_slot_click,
    3: _edit_slot_color,
    4: _edit_slot_toggle,
}


def slot_auto_detect(state: AutoClickerState) -> bool:
    """Automatische Slot-Erkennung mit OpenCV. Gibt True zurück wenn erfolgreich.

    Stufen: Region → Screenshot → Slot-Farbe picken → erkennen
    (`detect_slots_in_image`) → Slots anlegen (`_add_detected_slots`) →
    optional Items aus demselben Bild lernen → Screenshot und Vorschau ablegen.
    """
    if not _image_packages_available():
        return False

    print(header("AUTOMATISCHE SLOT-ERKENNUNG", width=50))
    print("\nMarkiere den Bereich mit den Slots:")
    print("  1. Maus auf OBEN-LINKS, ENTER")
    print("  2. Maus auf UNTEN-RECHTS, ENTER")
    region = select_region()
    if not region:
        print("  -> Keine Region ausgewählt")
        return False
    print(f"\n  Region: {region}")
    img = _delayed_screenshot(region)
    if img is None:
        return False
    print(f"  Screenshot: {img.size[0]}x{img.size[1]}")

    slot_color = _pick_slot_color()
    if slot_color is None:
        return False
    print(f"  Farbe: RGB({slot_color[0]}, {slot_color[1]}, {slot_color[2]})")

    detected_slots, img_bgr = detect_slots_in_image(
        img, slot_color, state.config.scan_slot_hsv_tolerance, verbose=True)
    if not detected_slots:
        print(f"\n  {err('Keine Slots erkannt!')}")
        print("  Versuche es mit einer anderen Farbe.")
        return False
    print(f"\n  {len(detected_slots)} Slots erkannt!")

    offset = (region[0], region[1])
    created_slots = _add_detected_slots(state, detected_slots, offset, tuple(slot_color))
    print(f"\n  {ok(f'{len(created_slots)} Slots hinzugefügt!')}")

    # Optional: Items direkt aus DEMSELBEN Screenshot lernen (Templates werden
    # aus img geschnitten, kein zweiter Screenshot nötig → garantiert konsistent).
    if created_slots and OPENCV_AVAILABLE:
        if confirm("\n  Items gleich aus diesem Screenshot mitlernen?"):
            from .item_editor.autoscan import item_autoscan_from_image
            item_autoscan_from_image(state, created_slots, img, offset)

    _save_detection_images(state, img, img_bgr, detected_slots, created_slots)
    return True


def _image_packages_available() -> bool:
    """OpenCV und NumPy da? Sonst sagen, was fehlt."""
    if not OPENCV_AVAILABLE:
        print(f"  {err('OpenCV nicht installiert!')} pip install opencv-python")
        return False
    if not NUMPY_AVAILABLE:
        print(f"  {err('NumPy nicht installiert!')} pip install numpy")
        return False
    return True


def _delayed_screenshot(region):
    """Zwei Sekunden Vorlauf (Maus aus dem Bild), dann die Region — oder None, gesagt."""
    print("  Mache Screenshot in 2 Sekunden...")
    time.sleep(2)
    img = take_screenshot(region)
    if img is None:
        print(f"  {err('Screenshot fehlgeschlagen!')}")
    return img


def _pick_slot_color():
    """Farbe des Slot-Hintergrunds unter der Maus — oder None, gesagt."""
    print("\n  Bewege Maus auf den SLOT-HINTERGRUND...")
    safe_input("  ENTER wenn bereit...")
    mx, my = get_cursor_pos()
    color = get_pixel_color(mx, my)
    if not color:
        print(f"  {err('Konnte Farbe nicht lesen!')}")
    return color


def _add_detected_slots(state: AutoClickerState, detected: list, offset: tuple[int, int],
                        slot_color: tuple) -> list:
    """Legt je erkanntem Rechteck einen Slot an — um den Einzug verkleinert."""
    inset = state.config.scan_slot_inset
    created = []
    for x, y, w, h in detected:
        abs_x = x + offset[0] + inset
        abs_y = y + offset[1] + inset
        abs_w = w - (2 * inset)
        abs_h = h - (2 * inset)
        scan_region = (abs_x, abs_y, abs_x + abs_w, abs_y + abs_h)
        click_pos = (abs_x + abs_w // 2, abs_y + abs_h // 2)

        # Namen erst im Lock vergeben, direkt vor dem Einfügen: 'Slot <len+1>'
        # trifft nach einem gelöschten oder umbenannten Slot einen bestehenden
        # Namen, und das Dict überschreibt ihn kommentarlos. 'add' und der
        # Item-Lernpfad sichern das längst ab — hier fehlte es.
        with state.lock:
            slot_name = next_free_name("Slot", state.scan_slots)
            new_slot = ItemSlot(name=slot_name, scan_region=scan_region,
                                click_pos=click_pos, slot_color=slot_color)
            state.scan_slots[slot_name] = new_slot
        created.append(new_slot)
        print(f"    + {slot_name}: {scan_region}")
    return created


def _save_detection_images(state: AutoClickerState, img, img_bgr, detected: list,
                           created: list) -> None:
    """Screenshot und Vorschau mit Rahmen, Einzug, Klickkreuz und Namen ablegen."""
    import cv2   # nur fuer die Vorschau-Grafik
    inset = state.config.scan_slot_inset
    try:
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        screenshots_dir = active_sequence_dir(state) / "bilder"
        screenshots_dir.mkdir(parents=True, exist_ok=True)

        screenshot_path = screenshots_dir / f"screenshot_{timestamp}.png"
        img.save(str(screenshot_path))
        print(f"  Screenshot: {screenshot_path}")

        preview_path = screenshots_dir / f"preview_{timestamp}.png"
        preview = img_bgr.copy()
        for i, rect in enumerate(detected):
            # Der tatsächlich vergebene Name, nicht die laufende Nummer: die beiden
            # gehen auseinander, sobald ein Name schon belegt war.
            label = created[i].name if i < len(created) else str(i + 1)
            _draw_detected_slot(cv2, preview, rect, inset, label)
        cv2.imwrite(str(preview_path), preview)
        print(f"  Vorschau: {preview_path}")
    except (OSError, IOError, ValueError) as e:
        print(f"  {warn(f'Screenshots speichern: {e}')}")


def _draw_detected_slot(cv2, preview, rect, inset: int, label: str) -> None:
    dx, dy, dw, dh = rect
    cv2.rectangle(preview, (dx, dy), (dx + dw, dy + dh), (0, 255, 0), 2)
    cv2.rectangle(preview, (dx + inset, dy + inset),
                  (dx + dw - inset, dy + dh - inset), (0, 255, 255), 1)

    click_x, click_y = dx + dw // 2, dy + dh // 2
    cross = 8
    cv2.line(preview, (click_x - cross, click_y), (click_x + cross, click_y), (0, 0, 255), 2)
    cv2.line(preview, (click_x, click_y - cross), (click_x, click_y + cross), (0, 0, 255), 2)

    font, font_scale, thickness = cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2
    text_x, text_y = dx + 5, dy + 20
    (text_w, text_h), _ = cv2.getTextSize(label, font, font_scale, thickness)
    cv2.rectangle(preview, (text_x - 2, text_y - text_h - 2),
                  (text_x + text_w + 2, text_y + 2), (0, 0, 0), -1)
    cv2.putText(preview, label, (text_x, text_y), font, font_scale, (255, 255, 255), thickness)


# =============================================================================
# REPARATUR (Slots neu vermessen, Identität behalten)
# =============================================================================

def _check_assignment(old_slots: list, new_rects: list[tuple],
                       inset: int, offset: tuple[int, int]) -> tuple:
    """Prüft, ob die neu erkannten Rechtecke zu den bestehenden Slots passen.

    Gibt `(paare, avg_offset, meldungen)` zurück; `pairs` ist leer, wenn die Zuordnung
    nicht eindeutig ist.

    Die Prüfung ist der ganze Punkt: übernommen wird nur, wenn die Verschiebung für
    ALLE Slots dieselbe ist. Streuen die Einzelversätze, stimmt die Zuordnung nicht
    (andere Reihenfolge, ein Slot mehr erkannt, halb verdeckt) — dann lieber nichts
    tun als 20 Regionen falsch überschreiben.
    """
    messages = []
    if len(new_rects) != len(old_slots):
        messages.append(
            f"{len(new_rects)} Slot(s) erkannt, aber {len(old_slots)} gespeichert — "
            f"die Zuordnung waere geraten.")
        return [], None, messages

    ox, oy = offset
    pairs = []
    for slot, (x, y, w, h) in zip(old_slots, new_rects):
        new_region = (x + ox + inset, y + oy + inset,
                       x + ox + w - inset, y + oy + h - inset)
        pairs.append((slot, new_region))

    # Einzelversaetze: bei einer reinen Verschiebung sind alle gleich
    offsets = [(new[0] - slot.scan_region[0], new[1] - slot.scan_region[1])
                 for slot, new in pairs]
    xs = [v[0] for v in offsets]
    ys = [v[1] for v in offsets]
    spread = max(max(xs) - min(xs), max(ys) - min(ys))

    # Groessen muessen ebenfalls passen — sonst hat sich die Aufloesung geaendert
    # und eine reine Verschiebung waere die falsche Antwort.
    size_diff = 0
    for slot, new in pairs:
        old_w = slot.scan_region[2] - slot.scan_region[0]
        old_h = slot.scan_region[3] - slot.scan_region[1]
        size_diff = max(size_diff,
                            abs((new[2] - new[0]) - old_w),
                            abs((new[3] - new[1]) - old_h))

    if size_diff > _REPAIR_MAX_SIZE_DIFF:
        messages.append(
            f"Die Slot-Groesse weicht um bis zu {size_diff} px ab — sieht nach einer "
            f"anderen Aufloesung aus, nicht nach einer Verschiebung.")
    if spread > _REPAIR_MAX_SPREAD:
        messages.append(
            f"Die Einzelversaetze streuen um {spread} px — die Zuordnung ist nicht "
            f"eindeutig (andere Reihenfolge? ein Slot verdeckt?).")

    if messages:
        return [], None, messages

    # Mittlerer Versatz nur zur Anzeige/Weitergabe
    avg_offset = (round(sum(xs) / len(xs)), round(sum(ys) / len(ys)))
    return pairs, avg_offset, messages


_REPAIR_MAX_SPREAD = 4          # px, die die Einzelversaetze auseinanderliegen duerfen
_REPAIR_MAX_SIZE_DIFF = 4     # px, die die Slot-Groesse abweichen darf


def slot_repair(state: AutoClickerState) -> bool:
    """Vermisst die bestehenden Slots neu und übernimmt die Koordinaten.

    Namen, Reihenfolge und alles, was per Namen darauf verweist, bleiben —
    ersetzt werden nur `scan_region` und `click_pos`. Eine Maus-Position trifft
    den Pixel nie genau; die Erkennung schon.
    """
    if not OPENCV_AVAILABLE or not NUMPY_AVAILABLE:
        print(f"  {err('OpenCV/NumPy nicht installiert!')} pip install opencv-python numpy")
        return False
    with state.lock:
        old_slots = list(state.scan_slots.values())
    if not old_slots:
        print(f"  {err('Keine Slots gespeichert — es gibt nichts zu reparieren.')}")
        return False

    print(header("SLOTS REPARIEREN", width=50))
    print(f"\n  {len(old_slots)} gespeicherte Slots werden neu vermessen.")
    print(f"  {hint('Namen und Verweise bleiben — nur die Koordinaten werden ersetzt.')}")
    print("\nMarkiere den Bereich mit den Slots (grosszuegig ist ok):")
    print("  1. Maus auf OBEN-LINKS, ENTER")
    print("  2. Maus auf UNTEN-RECHTS, ENTER")
    region = select_region()
    if not region:
        print(f"  {info('[ABBRUCH] Keine Region ausgewaehlt.')}")
        return False

    slot_color = _repair_slot_color(old_slots)
    if not slot_color:
        return False
    img = _delayed_screenshot(region)
    if img is None:
        return False
    new_rects, _ = detect_slots_in_image(img, slot_color,
                                          state.config.scan_slot_hsv_tolerance)
    print(f"  {len(new_rects)} Slot(s) erkannt.")

    pairs, offset, messages = _check_assignment(
        old_slots, new_rects, state.config.scan_slot_inset, (region[0], region[1]))
    if not pairs:
        _print_repair_refused(messages)
        return False
    _print_repair_preview(pairs, offset)
    if offset == (0, 0):
        print(f"  {info('Die Slots sitzen schon richtig — nichts zu tun.')}")
        return False
    if not confirm("\n  Neue Koordinaten uebernehmen?", default=False):
        print(f"  {info('[ABBRUCH] Nichts geaendert.')}")
        return False

    _apply_repair(state, pairs, slot_color, offset)
    _offer_offset_for_rest(state, offset)
    return True


def _repair_slot_color(old_slots: list):
    """Die gespeicherte Slot-Farbe — oder einmal gepickt, None wenn unlesbar.

    Wiederverwendet, weil sie nicht am Bildschirm-Layout haengt; nochmal picken
    zu lassen waere eine Fehlerquelle ohne Gewinn.
    """
    colors = [s.slot_color for s in old_slots if s.slot_color]
    if colors:
        slot_color = max(set(colors), key=colors.count)
        print(f"\n  Slot-Farbe aus dem Bestand: RGB{slot_color}")
        return slot_color
    print("\n  Keine Farbe gespeichert — bitte einmalig picken.")
    print("  Bewege Maus auf den SLOT-HINTERGRUND...")
    safe_input("  ENTER wenn bereit...")
    mx, my = get_cursor_pos()
    slot_color = get_pixel_color(mx, my)
    if not slot_color:
        print(f"  {err('Konnte Farbe nicht lesen!')}")
    return slot_color


def _print_repair_refused(messages: list) -> None:
    print()
    for m in messages:
        print(f"  {err(m)}")
    print(f"  {info('Nichts geaendert.')}")
    print(f"  {hint('Tipp: Bereich enger markieren, oder die Slots muessen alle')}")
    print(f"  {hint('sichtbar und unverdeckt sein (kein Tooltip daruber).')}")


def _print_repair_preview(pairs: list, offset: tuple[int, int]) -> None:
    print()
    print(col("  VORSCHAU:", 'bold'))
    for slot, new in pairs[:12]:
        print(f"    {slot.name:<18} {slot.scan_region}  ->  {new}")
    if len(pairs) > 12:
        print(f"    {info(f'... und {len(pairs) - 12} weitere')}")
    print()
    print(f"  Versatz durchgaengig: {col(f'{offset[0]:+} X, {offset[1]:+} Y', 'yellow')}")


def _reanchor_after_repair(state: AutoClickerState, offset: tuple[int, int]) -> str:
    """Der Fenster-Anker eines fenstergebundenen Scans folgt den neu vermessenen Slots.

    Die Slots stehen danach in den Bildschirm-Koordinaten von JETZT, und die
    Laufzeit rechnet sie vom Anker auf die heutige Fensterlage um
    (`_slots_in_window`). Mit dem alten Anker käme der Fensterversatz ein zweites
    Mal dazu. Hier stand nichts: den Anker zog nur die Kalibrierung danach mit,
    und nur, wenn man ihr Angebot annahm — und dann auch bei jedem anderen Scan,
    dessen Slots gar nicht neu vermessen waren.

    Gibt zurück, wie verankert wurde ("" = kein Fenster-Scan).
    """
    with state.lock:
        cfg = state.item_scans.get(state.active_item_scan)
        if cfg is None or not cfg.capture_window_rect:
            return ""
        title, index = cfg.capture_window_title, cfg.capture_window_index
        old = tuple(cfg.capture_window_rect)
    window = resolve_window(title, index, old) if title else None
    if window is not None:
        new, how = tuple(int(v) for v in window[1]), "an die heutige Fensterlage"
    else:
        # Kein Fenster zu finden: die Slots liegen darin, also ist es mit ihnen umgezogen.
        dx, dy = offset
        new = (old[0] + dx, old[1] + dy, old[2] + dx, old[3] + dy)
        how = "um den gemessenen Versatz (Fenster gerade nicht gefunden)"
    with state.lock:
        cfg.capture_window_rect = new
    return how


def _apply_repair(state: AutoClickerState, pairs: list, slot_color,
                  offset: tuple[int, int]) -> None:
    """Sichern, die neuen Regionen übernehmen, speichern — und Scheitern sagen."""
    from ..import_export import backup_before_calibration
    backup = backup_before_calibration(state)
    if backup:
        print(f"  {ok('Sicherung angelegt:')} {backup}")
    else:
        print(f"  {warn('Sicherung fehlgeschlagen — es wird trotzdem geschrieben.')}")

    with state.lock:
        for slot, new in pairs:
            slot.scan_region = new
            slot.click_pos = ((new[0] + new[2]) // 2, (new[1] + new[3]) // 2)
            if not slot.slot_color:
                slot.slot_color = slot_color
    anchored = _reanchor_after_repair(state, offset)
    if anchored:
        print(f"  {info('Fenster-Anker neu gesetzt ' + anchored + '.')}")
    if save_scan_slots(state):
        print(f"  {ok(f'{len(pairs)} Slot(s) neu vermessen.')}")
    else:
        # Die Slots sind im Speicher umgezogen, die Datei nicht — beim Kalibrieren
        # gleich darunter darf das nicht wie „erledigt" aussehen.
        print(f"  {err(f'{len(pairs)} Slot(s) neu vermessen, aber NICHT gespeichert')} "
              f"{hint('(done im Slot-Editor versucht es erneut)')}")


def _offer_offset_for_rest(state: AutoClickerState, offset: tuple[int, int]) -> None:
    """Den gemessenen Versatz auf Punkte, Scans und Sequenzen anbieten.

    Er ist pixelgenau — deutlich besser als eine Maus-Position. Vorschau und
    Warnung sind dieselben wie im Punkte-Menue: der Versatz stammt von EINEM
    Bildschirm, und liegen Punkte auf einem anderen, stimmt er fuer die nicht.
    """
    print()
    print(f"  {info('Dieser Versatz wurde gemessen, nicht mit der Maus gesetzt —')}")
    print(f"  {info('er ist genauer als eine Kalibrierung von Hand.')}")
    if not confirm("  Denselben Versatz auf Punkte/Scans/Sequenzen anwenden?", default=False):
        return
    from ..import_export import (transform_from_offset, calibrate_inventory,
                                 calibration_preview)
    from .import_export_editor import _outside_all_monitors
    t = transform_from_offset((0, 0), offset)

    preview = calibration_preview(state, t)
    print()
    print(col("  VORSCHAU (Auszug):", 'bold'))
    for label, old, new in preview[:8]:
        print(f"    {label:<32} ({old[0]:>5}, {old[1]:>5})  ->  ({new[0]:>5}, {new[1]:>5})")
    if len(preview) > 8:
        print(f"    {info(f'... und {len(preview) - 8} weitere')}")
    outside = _outside_all_monitors([n for _, _, n in preview])
    if outside:
        print(f"  {warn(f'{outside} Ziel(e) laegen danach ausserhalb aller Monitore —')}")
        print(f"  {info('die liegen vermutlich auf einem anderen Bildschirm als die Slots.')}")
    if not confirm("  Wirklich uebernehmen?", default=False):
        print(f"  {info('[ABBRUCH] Nur die Slots wurden geaendert.')}")
        return

    # with_slots=False: die Slots sind gerade exakt vermessen worden und duerfen
    # kein zweites Mal wandern. Boss-/Icon-Scan-Regionen und die
    # Item-Bestaetigungsklicks brauchen den Versatz dagegen sehr wohl.
    number = calibrate_inventory(state, t, with_scans=True, with_sequences=True,
                                 with_slots=False)
    lost = number.pop("not_written", [])
    if lost:
        print(f"  {warn('Nicht geschrieben:')} {', '.join(lost)}")
    print(f"  {ok('Uebernommen:')} "
          + ", ".join(f"{v} {k}" for k, v in number.items() if v))
    print(f"  {info('Sequenzdateien geaendert — mit CTRL+ALT+L neu laden.')}")
