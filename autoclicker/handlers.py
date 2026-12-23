"""
Hotkey-Handler für den Autoclicker.
Verarbeitet Tastenkombinationen und führt entsprechende Aktionen aus.
"""

import os
import copy
import shutil
import stat
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from .config import AppConfig, CONFIG_FILE, SEQUENCES_DIR, apply_config
from .models import AutoClickerState, ClickPoint, GATE_COMMANDS
from .utils import safe_input, format_duration, parse_time_input, is_cancel, cancel_hint, interactive_select, confirm, col, ok, err, warn, info, header, hint, coord_context, dbg, describe_color, init_logging
from .winapi import get_cursor_pos, set_cursor_pos, get_screen_pixel
from .persistence import (
    save_points, ensure_sequences_dir, list_available_sequences, sequence_file,
    load_sequence_file, locate_step, find_sequence_path,
    get_next_point_id, get_point_by_id, print_points,
    activate_sequence,
    init_directories
)
from .runtime import sequence_worker, print_status
from .runtime.debug import is_log_debug
from .imaging import run_color_analyzer


def _rmtree_robust(path: Path) -> None:
    """Löscht einen Ordner rekursiv, behandelt Windows-Schreibschutz.

    Auf Windows schlägt shutil.rmtree mit PermissionError (WinError 5) fehl, wenn
    eine Datei das Read-only-Attribut trägt. Der Error-Handler entfernt das Flag
    und versucht die Operation erneut, statt den Factory-Reset mittendrin abzubrechen.
    """
    def _on_error(func, p, _exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError:
            pass

    shutil.rmtree(path, onexc=_on_error)


# Serialisiert den gesamten Start/Stop-Pfad von handle_toggle, damit Countdown-Thread
# und Main-Thread nicht gleichzeitig den is_running-Check passieren und doppelt starten.
_toggle_lock = threading.Lock()


def _block_if_recording(state: AutoClickerState) -> bool:
    """Blockiert Handler mit Konsolen-Eingaben, solange ein Maus-Hook läuft.

    Der Low-Level-Maus-Hook braucht die Message-Pump des Main-Threads —
    blockierende Editoren würden ihn still entfernen. Betrifft Aufnahme UND
    Klick-Runde. Gibt True zurück, wenn der Handler abbrechen soll.
    """
    with state.lock:
        recording = state.recording_active
        reclick = state.reclick_active
    if recording or reclick:
        what = "Aufnahme" if recording else "Klick-Runde"
        print(f"\n{err(what + ' läuft — erst mit CTRL+ALT+J stoppen (sonst gehen Klicks verloren)')}")
        return True
    return False


def _block_if_running(state: AutoClickerState) -> bool:
    """Blockiert Handler, solange eine Sequenz läuft. True = Handler soll abbrechen.

    Das Gegenstück zu _block_if_recording: Editoren mit Konsolen-Eingabe duerfen nicht
    parallel zum Worker laufen, weil beide von stdin lesen und dieselben Daten mutieren
    wuerden. Stand vorher zwölfmal als identischer Vierzeiler in dieser Datei.
    """
    with state.lock:
        running = state.is_running
    if running:
        print(f"\n{err('Stoppe zuerst den Klicker')} {hint('(CTRL+ALT+S)')}")
    return running


def _load_sequence_data(state: AutoClickerState) -> None:
    """Liest die Scans der aktiven Sequenz neu von Platte.

    Fuer den Wechsel auf eine ANDERE Sequenz gibt es `activate_sequence()` —
    die eine Stelle, die Punkte und Scans gemeinsam umstellt.
    """
    with state.lock:
        seq = state.active_sequence
    if seq is not None:
        activate_sequence(state, seq)


def handle_record(state: AutoClickerState) -> None:
    """Nimmt die aktuelle Mausposition auf - sofort ohne Eingabe."""
    with state.lock:
        if state.active_sequence is None:
            print(f"\n{warn('Keine Sequenz gewählt — Punkt nicht aufgenommen.')} "
                  f"{hint('Punkte-Editor öffnen und zuerst eine Sequenz wählen.')}")
            return
    x, y = get_cursor_pos()
    color = get_screen_pixel(x, y)  # Farbe am Aufnahme-Zeitpunkt mitspeichern

    with state.lock:
        new_id = get_next_point_id(state)
        name = f"P{new_id}"
        point = ClickPoint(x, y, name, new_id, color=color)
        state.points.append(point)

    # Auto-speichern: nur die aktive Sequenz samt ihren Punkten. Das fruehere
    # save_data() schrieb zusaetzlich alle Sequenzen aus dem Speicher und
    # ueberbuegelte damit Aenderungen von aussen (z.B. Sequenz-Studio-Subprozess).
    save_points(state)

    color_str = f"  {describe_color(color)}" if color else ""
    print(f"\n{col('[RECORD]', 'green')} #{new_id} {name} hinzugefügt: {coord_context(x, y)}{color_str}")
    print_status(state)


def handle_undo(state: AutoClickerState) -> None:
    """Entfernt den letzten Punkt — während einer Aufnahme das letzte Ereignis.

    Derselbe Hotkey, dieselbe Bedeutung ("das eben war nichts"), nur der Gegenstand
    hängt am Zustand. Ein eigener Buchstabe wäre die Alternative gewesen; es sind aber
    nur noch vier frei, und ein zweites "Rückgängig" daneben liest sich falsch.
    """
    with state.lock:
        recording = state.recording_active
        reclick = state.reclick_active
    if reclick:
        from .editors.reclick import reclick_back
        reclick_back(state)
        return
    if recording:
        from .editors.sequence_recorder import discard_last
        discard_last(state)
        return

    with state.lock:
        removed = state.points.pop() if state.points else None

    if removed is not None:
        print(f"\n{col('[UNDO]', 'yellow')} Punkt entfernt: {removed}")
        save_points(state)
    else:
        print(f"\n{col('[UNDO]', 'yellow')} Keine Punkte zum Entfernen.")
    print_status(state)


def handle_clear(state: AutoClickerState) -> None:
    """Löscht ALLE Punkte."""
    if _block_if_running(state):
        return

    with state.lock:
        count = len(state.points)
        if count == 0:
            print(f"\n{col('[CLEAR]', 'yellow')} Keine Punkte vorhanden.")
            return

        state.points.clear()

    save_points(state)
    print(f"\n{ok(f'Alle {count} Punkte gelöscht!')}")
    print_status(state)


def handle_reset(state: AutoClickerState) -> None:
    """Löscht ALLES - kompletter Factory Reset wie frisch von GitHub."""
    if _block_if_recording(state):
        return
    if _block_if_running(state):
        return

    with state.lock:
        num_points = len(state.points)
        num_slots = len(state.scan_slots)
        num_items = len(state.scan_items)
        num_item_scans = len(state.item_scans)
        num_boss_scans = len(state.boss_scans)
        num_icon_scans = len(state.icon_scans)

    print(header("FACTORY RESET - ALLES WIRD GELÖSCHT!"))
    print(f"\n{col('Folgendes wird gelöscht:', 'red')}")
    print(f"  {col('-', 'red')} {num_points} Punkt(e)")
    print(f"  {col('-', 'red')} {len(list_available_sequences())} Sequenz-Datei(en)")
    print(f"  {col('-', 'red')} {num_slots} Slot(s)")
    print(f"  {col('-', 'red')} {num_items} Item(s)")
    print(f"  {col('-', 'red')} {num_item_scans} Item-Scan(s)")
    print(f"  {col('-', 'red')} {num_boss_scans} Boss-Scan(s)")
    print(f"  {col('-', 'red')} {num_icon_scans} Icon-Scan(s)")
    print(f"  {col('-', 'red')} Config-Einstellungen")
    print(f"\n{col('Das Programm wird danach wie frisch von GitHub sein!', 'yellow')}")
    print(f"\nBist du sicher? Tippe {col('JA', 'red')} zum Bestätigen:")

    try:
        confirm_text = safe_input("> ").strip().upper()
        if confirm_text != "JA":
            print(f"{col('[ABBRUCH]', 'yellow')} Nichts wurde gelöscht.")
            return

        # Speicher löschen
        with state.lock:
            state.points.clear()
            state.active_sequence = None
            state.scan_slots.clear()
            state.scan_items.clear()
            state.item_scans.clear()
            state.boss_scans.clear()
            state.icon_scans.clear()

        # Alle Sequenzen löschen — mit ihnen gehen Punkte, Scans, Vorlagen und gemerkte
        # Bilder, denn die liegen in den Sequenzordnern. Eigene Ordner im Wurzelverzeichnis
        # (items/, slots/, item_scans/ …) gibt es seit den Besitzeinheiten nicht mehr.
        folder_path = Path(SEQUENCES_DIR)
        if folder_path.exists():
            _rmtree_robust(folder_path)
            print(f"  {col('-', 'red')} {SEQUENCES_DIR}/ {col('gelöscht', 'red')}")

        # Config löschen
        config_path = Path(CONFIG_FILE)
        if config_path.exists():
            config_path.unlink()
            print(f"  {col('-', 'red')} {CONFIG_FILE} {col('gelöscht', 'red')}")

        # Ordner neu erstellen
        ensure_sequences_dir()
        init_directories()

        # Config auf Standard zurücksetzen — hineinschreiben, nicht austauschen
        # (s. config.apply_config: state.config IST das Modul-CONFIG).
        with state.lock:
            apply_config(state.config, AppConfig())

        print(f"\n{ok('Factory Reset abgeschlossen!')}")
        print(ok("Das Programm ist jetzt wie frisch von GitHub."))
        print_status(state)

    except (KeyboardInterrupt, EOFError):
        print(f"\n{col('[ABBRUCH]', 'yellow')} Nichts wurde gelöscht.")


def handle_editor(state: AutoClickerState) -> None:
    """Öffnet den Sequenz-Editor."""
    if _block_if_recording(state):
        return
    if _block_if_running(state):
        return
    from .editors.sequence_editor import run_sequence_editor
    run_sequence_editor(state)


def handle_item_scan_editor(state: AutoClickerState) -> None:
    """Öffnet das Item-Scan Menü (Slots, Items, Scans)."""
    if _block_if_recording(state):
        return
    if _block_if_running(state):
        return
    with state.lock:
        active = state.active_sequence is not None
    if not active:
        handle_switch(state)        # aktiviert samt Scans
        with state.lock:
            if state.active_sequence is None:
                return
    else:
        _load_sequence_data(state)  # frisch von Platte — das Studio schreibt dieselben Dateien
    from .editors.item_scan_editor import run_item_scan_menu
    run_item_scan_menu(state)


def handle_load(state: AutoClickerState) -> None:
    """Lädt eine Sequenz."""
    if _block_if_recording(state):
        return
    if _block_if_running(state):
        return
    from .editors.sequence_editor import run_sequence_loader
    run_sequence_loader(state)


def handle_step_mode(state: AutoClickerState) -> None:
    """Schaltet den manuellen Modus um (Punkte-Menü -> 'manual').

    Bewusst kein eigener Hotkey: CTRL+ALT+<Buchstabe> ist auf Windows häufig von anderen
    Programmen belegt, und gebraucht wird der Schalter ohnehin nur vor dem Start. Zurück
    in den Normalbetrieb geht es auch mit 'c' direkt im Schritt-Prompt.
    """
    with state.lock:
        state.step_mode = not state.step_mode
        active = state.step_mode
        running = state.is_running

    if active:
        print(f"\n{col('[MANUELL]', 'yellow')} Manueller Modus AN — Wartezeiten werden "
              "übersprungen, jeder Schritt wartet auf Bestätigung.")
        print(f"           Im Schritt: {col('w', 'yellow')} ausführen | "
              f"{col('s', 'yellow')} überspringen | "
              f"{col('c', 'yellow')} normal weiter | {col('q', 'yellow')} abbrechen")
        if not running:
            print(f"           {hint('Greift beim nächsten Start (CTRL+ALT+S).')}")
            print(f"           {hint('Menü hier schliessen (Enter), dann die Sequenz starten.')}")
    else:
        print(f"\n{col('[MANUELL]', 'cyan')} Manueller Modus AUS — normaler Ablauf.")


def handle_debug_toggle(state: AutoClickerState, level: str) -> None:
    """Schaltet eine der beiden Ausgabe-Stufen um (Punkte-Menü -> 'log' / 'detail').

    Wird direkt in config.json gespeichert, damit die Einstellung den Neustart übersteht -
    vorher liess sich das nur durch Editieren der Datei ändern.
    """
    from .config import save_config

    with state.lock:
        if level == "log":
            state.config.debug_log = not state.config.debug_log
            active, name = state.config.debug_log, "Stufe 1 (alles ausgeben)"
        else:
            state.config.debug_detail = not state.config.debug_detail
            active, name = state.config.debug_detail, "Stufe 2 (Detail + Zeiger)"
        log_on, detail_on = state.config.debug_log, state.config.debug_detail
        snapshot = state.config

    saved = save_config(snapshot)
    state_value = col('AN', 'green') if active else col('AUS', 'cyan')
    print(f"\n{col('[DEBUG]', 'cyan')} {name}: {state_value}")
    if not saved:
        print(warn("         Nicht in config.json geschrieben — gilt nur bis zum Neustart."))
    print(f"         Jetzt aktiv: Stufe 1 {'an' if log_on else 'aus'}, "
          f"Stufe 2 {'an' if detail_on else 'aus'}")
    if detail_on and not log_on:
        note = ("Stufe 2 gibt mehrzeilig aus und schreibt deshalb immer persistent - "
                "Stufe 1 ist darin enthalten.")
        print(f"         {hint(note)}")


def handle_show(state: AutoClickerState) -> None:
    """Zeigt alle Punkte an, ermöglicht Testen und Umbenennen."""
    # Wie die anderen Editoren: nicht während Aufnahme/Lauf öffnen — sonst
    # können Punkt-Mutationen mit dem Worker/Recorder kollidieren.
    if _block_if_recording(state):
        return
    if _block_if_running(state):
        return
    if not _choose_points_sequence(state):
        return
    print_points(state)
    with state.lock:
        if not state.points:
            return
    _print_points_menu_help()

    while True:
        user_input = safe_input("> ").strip()
        cmd = user_input.lower()
        if not user_input or cmd in ("done", "d") or is_cancel(user_input):
            print(f"{col('[PUNKTE]', 'cyan')} Editor geschlossen — Hotkeys wieder aktiv.")
            return
        handler = _POINTS_EXACT.get(cmd)
        if handler is None:
            handler = next((h for prefix, h in _POINTS_PREFIXED if cmd.startswith(prefix)),
                           _points_test_or_rename)
        if handler(state, user_input):
            return


def _choose_points_sequence(state: AutoClickerState) -> bool:
    """Sequenz wählen und aktivieren — False, wenn es keine gibt oder abgebrochen wurde."""
    sequences = list_available_sequences()
    if not sequences:
        print(f"\n{info('Keine Sequenzen vorhanden.')} Erstelle zuerst eine Sequenz.")
        return False
    with state.lock:
        active = state.active_sequence.name if state.active_sequence else None
    preselection = next((i for i, (name, _path) in enumerate(sequences)
                       if name == active), 0)
    selection = interactive_select(
        [name + (" *AKTIV*" if name == active else "") for name, _ in sequences],
        title="\nPUNKTE: Sequenz wählen", default=preselection)
    if selection < 0 or selection >= len(sequences):
        return False
    _name, path = sequences[selection]
    seq = load_sequence_file(path)
    if seq is None:
        print(err("Sequenz konnte nicht geladen werden."))
        return False
    # Mit Scans — hier stand nur die Punkte-Zuweisung, und ein Start danach
    # lief mit den Schritten dieser Sequenz gegen die Scans der vorigen.
    activate_sequence(state, seq)
    return True


def _print_points_menu_help() -> None:
    print(col("-" * 50, 'gray'))
    print(col("Optionen:", 'bold'))
    print(f"  {col('<Nr>', 'yellow')}        - Punkt testen (Maus hinbewegen, dann Umbenennen-Abfrage)")
    print(f"  {col('show <Nr>', 'yellow')}   - Punkt zeigen (Maus hinbewegen + Details, ohne Abfrage)")
    print(f"  {col('<Nr> <Name>', 'yellow')} - Punkt umbenennen")
    print(f"  {col('del <Nr>', 'yellow')}    - Punkt löschen")
    print(f"  {col('walk / w', 'yellow')}    - alle Punkte durchgehen; dort 'n' = Punkt auf die "
          f"Mausposition neu setzen {hint('(repariert Sequenzen ohne sie anzufassen)')}")
    print(f"  {col('reclick / k', 'yellow')}   - Sequenz einmal von Hand NACHKLICKEN; jeder Klick "
          f"setzt den nächsten Punkt {hint('(nur die Stellen, nicht die Zeiten)')}")
    print(f"  {col('manual / m', 'yellow')}  - manuellen Sequenz-Modus an/aus (Schritt für Schritt bestätigen)")
    print(f"  {col('log', 'yellow')}         - Ausgabe-Stufe 1 an/aus (alles ausgeben, nichts überschreiben)")
    print(f"  {col('detail', 'yellow')}      - Ausgabe-Stufe 2 an/aus (Zeiger hin + ausschreiben was kommt)")
    print(f"  {col('check', 'yellow')}       - Setup prüfen (fehlende Templates, tote Verweise, leere Scans)")
    print(f"  {col('fix', 'yellow')}         - Kalibrieren: einen Punkt neu setzen, Rest umrechnen "
          f"{hint('(nach Bildschirm-Umbau)')}")
    print(f"  {col('list', 'yellow')}        - Punktliste erneut anzeigen")
    print(f"  {col('done / d', 'yellow')}    - Zurück {hint(f'(auch {cancel_hint()} oder Enter)')}")
    print(col("-" * 50, 'gray'))


# Jeder Befehl des Punkte-Menüs gibt zurück, ob das Menü danach zugeht.
def _points_walk(state: AutoClickerState, user_input: str) -> bool:
    from .runtime.debug import walk_points
    walk_points(state)
    return False


def _points_reclick(state: AutoClickerState, user_input: str) -> bool:
    # **Der Editor schliesst sich dabei.** Die Runde laeuft aus dem
    # Maus-Hook, und der braucht die Message-Pump des Main-Threads;
    # ein blockierendes input() hier bekaeme keinen einzigen Klick zu
    # sehen. Dieselbe Regel wie bei der Aufnahme.
    from .editors.reclick import discard_review, review_pending, start_reclick
    if review_pending(state):
        print(f"  {warn('Die Änderungen der letzten Klick-Runde sind noch nicht übernommen.')}")
        if not confirm("Verwerfen und neu anfangen?"):
            return False
        discard_review(state, "neue Runde")
    return bool(start_reclick(state))


def _points_manual(state: AutoClickerState, user_input: str) -> bool:
    handle_step_mode(state)
    return False


def _points_debug(state: AutoClickerState, user_input: str) -> bool:
    handle_debug_toggle(state, user_input.lower())
    return False


def _points_check(state: AutoClickerState, user_input: str) -> bool:
    from .diagnostics import check_setup, print_report
    print_report(check_setup(state))
    return False


def _points_calibrate(state: AutoClickerState, user_input: str) -> bool:
    from .editors.import_export_editor import run_calibration
    run_calibration(state)
    print_points(state)
    return False


def _points_list(state: AutoClickerState, user_input: str) -> bool:
    print_points(state)
    return False


def _points_show(state: AutoClickerState, user_input: str) -> bool:
    """show <Nr>: Maus hinbewegen + Details, ohne Umbenennen-Abfrage."""
    try:
        show_id = int(user_input[5:])
    except ValueError:
        print(err("Format: show <Nr>"))
        return False
    with state.lock:
        point = get_point_by_id(state, show_id)
    if not point:
        print(f"{err(f'Punkt #{show_id} nicht gefunden!')} {hint('(list = Punkte anzeigen)')}")
        return False
    set_cursor_pos(point.x, point.y)
    print(f"{col('[SHOW]', 'cyan')} #{point.id} {point.name} {coord_context(point.x, point.y)}")
    if point.color:
        print(f"       Farbe:    {describe_color(point.color)}")
    if point.source:
        print(f"       Herkunft: {point.source}")
    print(hint("       Maus steht jetzt auf dem Punkt."))
    return False


def _points_delete(state: AutoClickerState, user_input: str) -> bool:
    """del <Nr>: löschen — der letzte gelöschte Punkt schliesst das Menü."""
    try:
        del_id = int(user_input[4:])
    except ValueError:
        print(err("Format: del <ID>"))
        return False
    with state.lock:
        point = get_point_by_id(state, del_id)
        if not point:
            print(f"{err(f'Punkt #{del_id} nicht gefunden!')} {hint('(list = Punkte anzeigen)')}")
            return False
        state.points.remove(point)
        num_points = len(state.points)
    save_points(state)
    print(f"{ok(f'Punkt #{del_id} gelöscht: {point}')}")
    if num_points == 0:
        print(info("Keine Punkte mehr vorhanden."))
        return True
    return False


def _points_test_or_rename(state: AutoClickerState, user_input: str) -> bool:
    """<Nr> = Maus hin und nach einem Namen fragen, <Nr> <Name> = direkt umbenennen."""
    parts = user_input.split(maxsplit=1)
    try:
        point_id = int(parts[0])
    except ValueError:
        print(f"{err('Ungültige Eingabe!')} "
              f"{hint('(Zahl = testen, <Nr> <Name> = umbenennen, del <Nr> = löschen)')}")
        return False
    with state.lock:
        point = get_point_by_id(state, point_id)
    if not point:
        print(err(f"Punkt #{point_id} nicht gefunden!"))
        return False

    if len(parts) > 1:
        new_name = parts[1]
    else:
        print(f"{col('[TEST]', 'cyan')} Bewege Maus zu {point.name} {coord_context(point.x, point.y)}...")
        set_cursor_pos(point.x, point.y)
        print(f"{col('[TEST]', 'cyan')} Maus ist jetzt bei {point.name}. Neuer Name? (Enter = behalten)")
        new_name = safe_input("> ").strip()
        if is_cancel(new_name):  # ESC/q darf nicht zum Namen werden
            new_name = ""
    if not new_name:
        print(ok(f"Name '{point.name}' beibehalten."))
        return False
    with state.lock:
        point.name = new_name
    save_points(state)
    print(ok(f"Punkt #{point_id} umbenannt zu '{new_name}'"))
    return False


_POINTS_EXACT = {
    "walk": _points_walk, "w": _points_walk,
    "reclick": _points_reclick, "k": _points_reclick,
    "klick": _points_reclick, "nachklicken": _points_reclick,
    # 'manuell' stand in der Hilfe, gelesen wurde nur 'manual' — wer der
    # Hilfe folgte, bekam „Ungültige Eingabe".
    "manual": _points_manual, "manuell": _points_manual, "m": _points_manual,
    "log": _points_debug, "detail": _points_debug,
    "check": _points_check, "pruefen": _points_check, "prüfen": _points_check,
    "fix": _points_calibrate, "kalib": _points_calibrate, "kalibrieren": _points_calibrate,
    "list": _points_list, "l": _points_list,
}
_POINTS_PREFIXED = (("show ", _points_show), ("del ", _points_delete))


def handle_finish(state: AutoClickerState) -> None:
    """Sanfter Abbruch: aktuellen Zyklus zu Ende führen, dann END-Phase und Stop."""
    with state.lock:
        if not state.is_running:
            print(f"\n{info('Kein Zyklus läuft.')}")
            return
        if state.finish_event.is_set():
            print(f"\n{col('[FINISH]', 'yellow')} Sanfter Abbruch bereits aktiv...")
            return
    state.finish_event.set()
    # Sofort in den Laufstatus, nicht erst beim naechsten Lebenszeichen: der
    # Knopf im Studio soll zeigen, dass er gewirkt hat.
    from .runtime import status as run_status
    run_status.write_status(state, {}, immediately=True)
    print(f"\n{col('[FINISH]', 'yellow')} Zyklus wird abgeschlossen, dann END-Phase und Stop.")


def handle_toggle(state: AutoClickerState, from_studio: bool | None = False) -> None:
    """Startet oder stoppt die Sequenz.

    `from_studio` sagt, wo ein Haltepunkt spaeter fragen soll: False = Hotkey,
    also Konsole; True = Studio-Knopf, also Tafel im Live-Run; None = so lassen
    (der Countdown-Thread startet fuer den, der den Zeitplan gestellt hat).
    """
    # _toggle_lock serialisiert den gesamten Start/Stop-Pfad, damit Countdown-Thread
    # und Main-Thread nicht beide den is_running-Check passieren und doppelt starten.
    with _toggle_lock:
        # Während einer laufenden Aufnahme nicht starten — sonst zeichnet der
        # Maus-Hook die synthetischen Klicks des Workers mit auf.
        with state.lock:
            if state.recording_active:
                print(f"\n{err('Aufnahme läuft')} {hint('(CTRL+ALT+J zum Stoppen)')}")
                return

        # **Und während einer Klick-Runde erst recht nicht.** Die Runde IST
        # ein Lauf (`editors/reclick.py`, gestartet über `launch_worker`); ein
        # zweiter Worker klickte dieselben Punkte, und der Hook könnte keinen
        # von beiden von einem Handgriff unterscheiden. Beendet wird die Runde
        # mit CTRL+ALT+J. Betrifft ausdrücklich auch den Countdown-Thread, der
        # hier ebenfalls hereinkommt.
        with state.lock:
            if state.reclick_active:
                print(f"\n{err('Punkte werden gerade nachgeklickt — kein Start')} "
                      f"{hint('(CTRL+ALT+J beendet die Runde)')}")
                return

        # Prüfe ob Countdown aktiv → nur abbrechen, nicht starten
        with state.lock:
            if state.countdown_active:
                state.stop_event.set()
                print(f"\n{col('[TOGGLE]', 'yellow')} Countdown abgebrochen.")
                return

        if _request_stop(state):
            print(f"\n{col('[TOGGLE]', 'yellow')} Stoppe Sequenz...")
            return

        # Was das Studio während des letzten Laufs gespeichert hat, muss vor
        # diesem Start im Speicher stehen.
        reload_if_pending(state)

        # Keine Sequenz geladen → automatisch Lade-Menü öffnen
        with state.lock:
            has_sequence = state.active_sequence is not None
        if not has_sequence:
            print(f"\n{info('Keine Sequenz geladen - öffne Lade-Menü...')}")
            from .editors.sequence_editor import run_sequence_loader
            run_sequence_loader(state)
            # Nach dem Laden prüfen ob jetzt eine Sequenz da ist
            with state.lock:
                has_sequence = state.active_sequence is not None
            if not has_sequence:
                return  # Nichts geladen

        launch_worker(state, from_studio)


def launch_worker(state: AutoClickerState, from_studio: bool | None = None,
                  target=None):
    """Startet den Worker-Thread für die aktive Sequenz — der Thread oder None.

    Geteilt von `handle_toggle()` und der Klick-Runde (`editors/reclick.py`),
    die die Sequenz als Lauf abspielt und danach selbst aufräumt (`target`
    ist dann ihre Hülle um `sequence_worker`). Die Sperren davor (Aufnahme,
    Runde, Countdown) sind Sache des Aufrufers.
    """
    with state.lock:
        # Ein noch antwortender LLM-Aufruf gehört zum beendeten Lauf.
        # Stop erst freigeben, wenn er wirklich beendet ist; sonst könnte
        # seine verspätete Aktion in den neuen Lauf hineinfeuern.
        if state.llm_thread is not None and state.llm_thread.is_alive():
            print(warn("Die vorherige Boss-Erkennung wird noch beendet — bitte danach erneut starten."))
            return None
        state.is_running = True
        state.run_end = None
        if from_studio is not None:
            state.run_from_studio = bool(from_studio)
        state.gate_waiting = False
        state.stop_requested.clear()
        state.stop_event.clear()
        state.pause_event.clear()
        state.skip_event.clear()
        state.skip_step_event.clear()

        worker = threading.Thread(target=target or sequence_worker, args=(state,),
                                  daemon=True)
        worker.start()
    return worker


def command_start(state: AutoClickerState, arguments: dict) -> None:
    """Startet die Sequenz aus `file` — Befehl aus dem Sequenz-Studio.

    Frisch von Platte, nicht aus dem Speicher: der Hauptprozess hat von den
    Änderungen im Studio nichts mitbekommen. Verweigert wird nur, was auch ein
    Hotkey verweigern würde — was hier nicht passieren darf, ist ein
    blockierendes Konsolen-Menü (`handle_toggle()` öffnet ohne aktive Sequenz
    den Lade-Dialog).
    """
    with state.lock:
        running = state.is_running or state.countdown_active
    if running:
        print(f"\n{info('Läuft bereits — der Start aus dem Studio wird ignoriert.')}")
        return
    with state.lock:
        if not arguments.get("manual") and state.step_via_studio:
            state.step_mode = False
            state.step_via_studio = False
    # Vorher fragen, nicht hinterher: handle_toggle() lehnt während einer Aufnahme
    # ab, und die Meldung unten stünde dann als Lüge in der Konsole.
    if _block_if_recording(state):
        return

    raw = str(arguments.get("file") or "").strip()
    if not raw:
        print(f"\n{err('Start aus dem Studio ohne Datei — ignoriert.')}")
        return
    path = Path(raw)
    seq = load_sequence_file(path)
    if seq is None:
        print(f"\n{err(f'{path.name} konnte nicht geladen werden')} "
              f"{hint('(im Studio gespeichert?)')}")
        return

    activate_sequence(state, seq)
    print(f"\n{col('[STUDIO]', 'cyan')} '{seq.name}' geladen und gestartet.")
    handle_toggle(state, from_studio=True)


def command_start_from(state: AutoClickerState, arguments: dict) -> None:
    """Startet wie `start`, steigt aber beim gewählten Block ein.

    Alles davor wird uebersprungen — INIT eingeschlossen, wenn der Block in
    einer Loop-Phase liegt —, ab dort laeuft die Sequenz normal weiter. Der
    Einstieg gilt fuer diesen einen Start (`state.start_from`, vom Worker
    verbraucht); ein abgelehnter Start darf ihn nicht fuer den naechsten
    Hotkey-Druck liegen lassen.
    """
    with state.lock:
        if state.is_running or state.countdown_active:
            print(f"\n{info('Läuft bereits — der Einstieg wird ignoriert.')}")
            return
    seq, _steps, block = locate_step(arguments)
    if seq is None:
        return
    kind = str(arguments.get("phase") or "")
    with state.lock:
        state.start_from = (kind, int(arguments.get("phase_index", -1)), block)
    command_start(state, arguments)
    with state.lock:
        if not state.is_running:
            state.start_from = None


def command_start_manual(state: AutoClickerState, arguments: dict) -> None:
    """Lädt und startet wie `start`, hält aber vor jedem Block im Studio."""
    with state.lock:
        if state.is_running or state.countdown_active:
            print(f"\n{info('Läuft bereits — Schrittstart wird ignoriert.')}")
            return
        state.step_mode = True
        state.step_via_studio = True
    command_start(state, {**arguments, "manual": True})
    with state.lock:
        # Wurde der Start abgelehnt, darf kein unsichtbar vorgemerkter
        # Schrittmodus beim nächsten Hotkey-Start nachfeuern.
        if not state.is_running:
            state.step_mode = False
            state.step_via_studio = False


def _request_stop(state: AutoClickerState) -> bool:
    """Stoppt einen Lauf, einen Countdown oder eine vorgemerkte Folgesequenz."""
    with state.lock:
        if not (state.is_running or state.countdown_active or state.next_start):
            return False
        state.next_start = None
        state.stop_requested.set()
        state.stop_event.set()
        return True


def command_stop(state: AutoClickerState, arguments: dict) -> None:
    """Stoppt einen laufenden Durchgang — Befehl aus dem Sequenz-Studio.

    Bewusst nicht `handle_toggle()`: das ist ein Umschalter und würde starten,
    wenn gerade nichts läuft. Ein Stopp-Knopf, der etwas anfängt, wäre die
    schlimmste Sorte Überraschung.
    """
    if _request_stop(state):
        print(f"\n{col('[STUDIO]', 'cyan')} Stoppe Sequenz...")
    else:
        print(f"\n{info('Es läuft nichts — nichts zu stoppen.')}")


def command_pause(state: AutoClickerState, arguments: dict) -> None:
    """Pausiert oder setzt fort — dieselbe Bedeutung wie CTRL+ALT+G."""
    handle_pause(state)


def command_skip(state: AutoClickerState, arguments: dict) -> None:
    """Überspringt die aktuelle Wartezeit — derselbe Weg wie der Hotkey."""
    handle_skip(state)


def command_skip_step(state: AutoClickerState, arguments: dict) -> None:
    """Verwirft den aktuellen Block vollständig — einschliesslich Aktion."""
    handle_skip_step(state)


def command_finish(state: AutoClickerState, arguments: dict) -> None:
    """Beendet nach dem aktuellen Zyklus samt END-Phase."""
    handle_finish(state)


def command_manual(state: AutoClickerState, arguments: dict) -> None:
    """Schaltet den manuellen Lauf um; Entscheidungen kommen aus dem Studio."""
    with state.lock:
        state.step_mode = not state.step_mode
        state.step_via_studio = state.step_mode
        active = state.step_mode
        if not active:
            state.step_command = "continue"
            state.step_command_event.set()
    print(f"\n{col('[MANUELL]', 'yellow')} Studio-Schrittmodus "
          f"{'AN' if active else 'AUS'}.")


def command_manual_action(state: AutoClickerState, arguments: dict) -> None:
    """Eine der fünf Entscheidungen für das wartende Gate.

    Angenommen wird, solange ein Gate WARTET — nicht nur im Schrittmodus: ein
    Haltepunkt hält einen Lauf an, der sonst gar nicht manuell ist, und seine
    Tafel im Live-Run schickt dieselben Befehle.
    """
    action = str(arguments.get("action") or "")
    if action not in GATE_COMMANDS:
        print(f"\n{err('Unbekannte manuelle Aktion — ignoriert.')}")
        return
    with state.lock:
        if not state.gate_waiting:
            print(f"\n{info('Es wartet gerade kein Block auf eine Entscheidung.')}")
            return
        state.step_command = action
        state.step_command_event.set()


def _start_schedule(state: AutoClickerState, time_text: str) -> bool:
    """Startet den nicht-interaktiven Countdown für TUI und Studio gemeinsam."""
    try:
        seconds, description, target_stamp = parse_time_input(time_text)
    except ValueError as e:
        print(err(str(e)))
        return False
    if seconds < 0:
        print(err(description))
        return False
    if seconds < 1:
        handle_toggle(state, from_studio=None)
        return True

    target_time = target_stamp if target_stamp is not None else time.time() + seconds
    return _start_countdown(state, target_time, description)


def _start_countdown(state: AutoClickerState, target_time: float, description: str,
                     after: str = "") -> bool:
    """Der Countdown selbst — für Zeitplan und Folgesequenz derselbe.

    `after` nennt die Sequenz, nach der dieser Start kommt; die Live-Ansicht
    sagt es dazu, sonst stünde dort ein Countdown, den niemand gestellt hat.
    """
    with state.lock:
        if state.countdown_active or state.is_running:
            print(f"\n{info('Es läuft bereits eine Sequenz oder ein Countdown.')}")
            return False
        state.countdown_active = True
        # Ein beendeter Lauf lässt `stop_event` gesetzt (der Worker setzt es in
        # seinem `finally`). Ungeleert brach der Countdown sofort mit
        # „Zeitplan abgebrochen" ab — jeder Zeitplan nach einem Lauf.
        state.stop_event.clear()
        name = state.active_sequence.name if state.active_sequence else "?"

    from .runtime import status as run_status
    run_status.schedule_run(name, target_time, after=after)

    def countdown_worker():
        start_now = False
        try:
            while not state.stop_event.is_set() and not state.quit_event.is_set():
                remainder = target_time - time.time()
                if remainder <= 0:
                    start_now = True
                    break
                if state.stop_event.wait(min(0.5, max(0.05, remainder))):
                    break
        finally:
            with state.lock:
                state.countdown_active = False
            run_status.end_schedule()
        if state.stop_event.is_set():
            state.stop_event.clear()
            print(f"\n{col('[ABBRUCH]', 'yellow')} Zeitplan abgebrochen.")
            return
        if start_now and not state.quit_event.is_set():
            print(f"\n{col('[START]', 'green')} Zeit erreicht — starte Sequenz!")
            handle_toggle(state, from_studio=None)

    threading.Thread(target=countdown_worker, daemon=True).start()
    print(f"\n{col('[COUNTDOWN]', 'cyan')} '{name}' startet {description}.")
    return True


def start_next_if_pending(state: AutoClickerState) -> None:
    """Lädt die Folgesequenz und stellt ihren Countdown — im Main-Thread.

    Gerufen aus dem Leerlauf der Hauptschleife, wie ein Befehl aus dem
    Briefkasten: der Start ist damit derselbe wie ein Druck auf CTRL+ALT+S,
    nur um `next_delay` verzögert. Während der Pause bricht CTRL+ALT+S (bzw.
    „Zeitplan abbrechen" im Studio) ab, wie bei jedem Countdown.
    """
    with state.lock:
        pending = state.next_start
        if pending is None:
            return
        state.next_start = None
        # Hat inzwischen jemand anders gestartet oder einen Zeitplan gestellt,
        # gilt dessen Entscheidung — die Folgesequenz fällt weg.
        if state.is_running or state.countdown_active:
            return
    name, delay, previous = pending
    if state.quit_event.is_set():
        return
    path = find_sequence_path(name)
    seq = load_sequence_file(path) if path is not None else None
    if seq is None:
        print(f"\n{err(f'Folgesequenz {name!r} nicht gefunden')} "
              f"{hint(f'(eingetragen in {previous!r} — umbenannt oder gelöscht?)')}")
        return
    activate_sequence(state, seq)
    print(f"\n{col('[DANACH]', 'cyan')} '{previous}' ist fertig — "
          f"'{seq.name}' startet in {delay:g} s "
          f"{hint('(CTRL+ALT+S bricht ab)')}")
    if delay < 1:
        handle_toggle(state, from_studio=None)
        return
    _start_countdown(state, time.time() + delay, f"in {delay:g} s", after=previous)


def command_schedule(state: AutoClickerState, arguments: dict) -> None:
    """Plant eine vom Studio gewählte Sequenz ohne Konsolen-Rückfrage."""
    if _block_if_recording(state):
        return
    with state.lock:
        if state.is_running or state.countdown_active:
            print(f"\n{info('Es läuft bereits eine Sequenz oder ein Countdown.')}")
            return
    raw = str(arguments.get("file") or "").strip()
    time_text = str(arguments.get("time") or "").strip()
    seq = load_sequence_file(Path(raw)) if raw else None
    if seq is None:
        print(f"\n{err('Zeitplan ohne lesbare Sequenz — ignoriert.')}")
        return
    activate_sequence(state, seq)
    with state.lock:
        state.run_from_studio = True
    _start_schedule(state, time_text)


# ---------------------------------------------------------------------------
# Fernstart über Discord (`autoclicker/remote/`)
# ---------------------------------------------------------------------------
# Der Bot legt Aufträge ab, abgeholt werden sie im Main-Thread (`main.py`),
# ausgeführt HIER. Bewusst eine eigene, kleine Tabelle statt `COMMANDS`: was
# der Briefkasten des Studios kann (Einstellungen schreiben, Werkzeuge,
# Programm beenden), soll aus einem Chat nicht erreichbar sein — auch dann
# nicht, wenn im Bot ein Fehler steckt. Jeder Eintrag gibt (geklappt?,
# Antwortzeile, Sequenz) zurück; die Zeile steht danach im Kanal.

def _remote_permission(arguments: dict):
    """Die Freigaben von Platte — oder der Grund, warum dieser Auftrag nicht gilt.

    Geprüft wird hier ein zweites Mal, was der Bot schon geprüft hat: Schalter
    und Absender. Geglaubt wird ihm nicht — die Datei ist die Wahrheit, und
    zwischen seiner Prüfung und dieser kann sie sich geändert haben.
    """
    from .remote.settings import load_settings, user_allowed
    settings = load_settings()
    if not settings.enabled:
        return None, "❌ Fernstart ist hier aus"
    if not user_allowed(settings, arguments.get("sender_id")):
        return None, "❌ nicht freigegeben"
    return settings, ""


def _remote_busy(state: AutoClickerState) -> str:
    """Warum hier gerade nichts aus der Ferne startet — oder ""."""
    with state.lock:
        if state.recording_active:
            return "hier läuft gerade eine Aufnahme"
        if state.reclick_active:
            return "hier läuft gerade eine Klick-Runde"
        if state.is_running or state.countdown_active:
            return "hier läuft schon etwas"
    # **Ohne Fensterfokus-Prüfung startet nichts aus der Ferne.** Wer den Start
    # auslöst, sitzt nicht vor diesem Bildschirm; ohne die Prüfung klickte die
    # Sequenz in das Fenster, das der Besitzer gerade benutzt.
    if not state.config.window_focus_check:
        return "Fensterfokus-Prüfung ist aus — ohne sie startet hier nichts aus der Ferne"
    return ""


def _remote_target(arguments: dict) -> tuple:
    """Die Startzeit — oder der Grund, warum sie nicht taugt."""
    from .remote.settings import LEAD_SECONDS
    try:
        target = float(arguments.get("target"))
    except (TypeError, ValueError):
        return None, "❌ ohne Startzeit"
    now = time.time()
    if target < now + 0.5:
        return None, "⏰ Startzeit ist schon vorbei — nicht gestartet"
    # Später als der Vorlauf kann kein echter Auftrag liegen: die Startzeit
    # kommt aus dem Zeitstempel der Nachricht, und die ist schon da.
    if target > now + LEAD_SECONDS + 5:
        return None, "❌ Startzeit liegt zu weit in der Zukunft"
    return target, ""


def remote_start(state: AutoClickerState, arguments: dict) -> tuple:
    """`!start <wort>` aus Discord: die freigegebene Sequenz zum genannten Zeitpunkt.

    Derselbe Countdown wie beim Zeitplan — CTRL+ALT+S bricht ihn ab, das Studio
    zeigt ihn im Live-Run. Die Sequenz kommt frisch von Platte, wie bei jedem
    Start aus dem Studio.
    """
    from .remote.bot import discord_time
    from .remote.settings import clean_word, sequence_for
    settings, refusal = _remote_permission(arguments)
    if settings is None:
        return False, refusal, ""
    word = clean_word(arguments.get("word"))
    name = sequence_for(settings, word)
    if name is None:
        return False, f"❌ `{word or '?'}` ist hier nicht freigegeben", ""
    target, refusal = _remote_target(arguments)
    if target is None:
        return False, refusal, ""
    refusal = _remote_busy(state)
    if refusal:
        return False, f"❌ {refusal}", ""
    path = find_sequence_path(name)
    seq = load_sequence_file(path) if path is not None else None
    if seq is None:
        return False, f"❌ die Sequenz `{name}` fehlt auf diesem PC", ""
    activate_sequence(state, seq)
    with state.lock:
        # Ein Haltepunkt fragt in der Konsole, wie nach einem Hotkey-Start.
        state.run_from_studio = False
        # Ein im Studio angefangener Schrittmodus gilt nicht für diesen Lauf —
        # dieselbe Regel wie bei `command_start`. Wer aus der Ferne startet,
        # sitzt nicht da, um jeden Block zu bestätigen.
        if state.step_via_studio:
            state.step_mode = False
            state.step_via_studio = False
    sender = str(arguments.get("sender") or "?")
    clock = time.strftime("%H:%M:%S", time.localtime(target))
    print(f"\n{col('[DISCORD]', 'magenta')} {sender} startet '{seq.name}' um {clock} "
          f"{hint('(CTRL+ALT+S bricht ab)')}")
    if not _start_countdown(state, target, f"um {clock} (Discord: {sender})"):
        return False, "❌ hier läuft schon etwas", ""
    return True, f"⏳ `{seq.name}` startet um {discord_time(target)}", seq.name


def remote_stop(state: AutoClickerState, arguments: dict) -> tuple:
    """`!stop` oder 🛑 aus Discord — hält Lauf oder Countdown an, startet nie."""
    settings, refusal = _remote_permission(arguments)
    if settings is None:
        return False, refusal, ""
    if not _request_stop(state):
        return False, "💤 hier lief nichts", ""
    print(f"\n{col('[DISCORD]', 'magenta')} {arguments.get('sender') or '?'} stoppt die Sequenz.")
    return True, "⏹️ gestoppt", ""


REMOTE_COMMANDS = {
    "start": remote_start,
    "stop": remote_stop,
}


def command_show(state: AutoClickerState, arguments: dict) -> None:
    """Setzt die Maus auf eine Stelle — „sitzt der Punkt noch da, wo er soll?".

    Gemessen wird hier, weil nur dieser Prozess messen kann: neben der
    gespeicherten Farbe steht die, die JETZT an der Stelle liegt. Waehrend eines
    Laufs passiert nichts — dort gehoert die Maus dem Worker.
    """
    with state.lock:
        running = state.is_running
    if running:
        print(f"\n{info('Die Sequenz laeuft — die Maus gehoert gerade dem Worker.')}")
        return
    try:
        x, y = int(arguments.get("x")), int(arguments.get("y"))
    except (TypeError, ValueError):
        print(f"\n{err('Zeigen ohne Stelle — ignoriert.')}")
        return

    set_cursor_pos(x, y)
    name = str(arguments.get("name") or "").strip()
    number = arguments.get("point")
    head = f"#{number} " if number else ""
    print(f"\n{col('[STUDIO]', 'cyan')} {head}{name} {coord_context(x, y)}")
    now = get_screen_pixel(x, y)
    if now:
        print(f"       Dort jetzt:  {describe_color(now)}")
    expected = arguments.get("color")
    if expected and now:
        try:
            from .imaging import color_distance
            distance = color_distance(tuple(expected), now)
        except (TypeError, ValueError):
            distance = None
        if distance is not None:
            same = distance <= state.config.pixel_wait_tolerance
            badge = ok("passt") if same else warn("weicht ab")
            print(f"       Gespeichert: {describe_color(tuple(expected))}  {badge}")
    print(hint("       Maus steht jetzt auf der Stelle."))


def command_config(state: AutoClickerState, arguments: dict) -> None:
    """Laedt config.json neu — das Studio hat sie gerade geschrieben.

    Weil `state.config` dasselbe Objekt ist wie das Modul-`CONFIG`, erreicht das
    Neuladen jeden Leser, auch die Editoren und `imaging`. Ein laufender Lauf
    zieht sofort mit: der Worker liest `state.config` bei jedem Schritt neu.
    """
    from .config import load_config

    new = load_config()
    with state.lock:
        apply_config(state.config, new)
        log_on = state.config.debug_log or state.config.debug_detail
    # Die Ausgabe-Stufen haengen am Logger, der nur beim Start gesetzt wurde.
    init_logging(log_on)
    print(f"\n{col('[STUDIO]', 'cyan')} Einstellungen neu geladen.")


def command_data(state: AutoClickerState, arguments: dict) -> None:
    """Laedt Slots, Items und Scan-Konfigurationen neu — das Studio hat gespeichert.

    Der Gegenpart zu `command_config` fuer die Scan-Daten. Waehrend eines Laufs
    wird nur vorgemerkt: der Worker iteriert ueber genau diese Dicts. Die
    Meldung dazu versprach einmal „nach dem Stopp geladen", ohne dass irgendwer
    es tat — ein Hotkey-Start danach lief still mit den alten Scans.
    `reload_if_pending()` löst das Versprechen ein.

    `config=True` (ein Import im Studio brachte Einstellungen mit) lädt vorher
    die `config.json` — sofort, auch während eines Laufs, wie `command_config`.
    Ein eigener Befehl dahinter ginge nicht: der Briefkasten hält nur einen.
    """
    if arguments.get("config"):
        command_config(state, {})
    with state.lock:
        running = state.is_running
        state.data_reload_pending = running
    if running:
        print(f"\n{info('Die Sequenz laeuft — Scan-Daten werden nach dem Stopp geladen.')}")
        return

    # Der aktive Sequenzordner ist eine Besitzeinheit: Punkte, Scans und deren
    # eingebettete Slots/Items werden gemeinsam neu geladen. Ein globaler Pool
    # würde hier Daten einer anderen Sequenz in den laufenden Kontext mischen.
    with state.lock:
        active = state.active_sequence
    if active is not None:
        path = sequence_file(active.name)
        fresh = load_sequence_file(path)
        if fresh is not None:
            activate_sequence(state, fresh)
        else:
            _load_sequence_data(state)
    else:
        with state.lock:
            state.points.clear()
            state.item_scans.clear()
            state.boss_scans.clear()
            state.icon_scans.clear()
            state.scan_slots.clear()
            state.scan_items.clear()
    with state.lock:
        count = (len(state.scan_slots), len(state.scan_items),
                  len(state.item_scans), len(state.points))
    print(f"\n{col('[STUDIO]', 'cyan')} Neu geladen: "
          f"{count[0]} Slot(s), {count[1]} Item(s), {count[2]} Item-Scan(s), "
          f"{count[3]} Punkt(e).")


def reload_if_pending(state: AutoClickerState) -> None:
    """Holt ein während des Laufs vorgemerktes `data_reload` nach.

    Gerufen aus dem Leerlauf der Hauptschleife und vor jedem Start — das
    zweite, weil zwischen Laufende und nächstem Blick in den Briefkasten bis zu
    250 ms liegen, und ein CTRL+ALT+S genau dort mit dem alten Stand liefe.
    """
    with state.lock:
        if not state.data_reload_pending or state.is_running:
            return
    command_data(state, {})


def command_reclick(state: AutoClickerState, arguments: dict) -> None:
    """Startet die Klick-Runde — der Studio-Knopf statt `reclick` im Punkte-Menü.

    Das eine Werkzeug, das der Studio-Prozess nicht selbst kann: es braucht einen
    systemweiten Maus-Hook, und der gehoert dem Prozess, der auch die Hotkeys
    pumpt. `start_reclick()` installiert ihn und kehrt zurueck - der Befehl
    blockiert also nicht, wie es die Briefkasten-Schleife verlangt.

    **Die Sequenz kommt mit, wird aber nicht geladen.** Aus ihr kommt nur die
    Reihenfolge der Punkte; welche Sequenz der Hauptprozess scharf hat, geht eine
    Kalibrier-Runde nichts an - sie hier zu aktivieren hiesse, dass ein Druck auf
    CTRL+ALT+S danach etwas anderes startet als vorher. Sie aus
    `state.active_sequence` zu NEHMEN waere der umgekehrte Fehler: der
    Hauptprozess hat womoeglich eine ganz andere geladen als die im Studio
    offene, und man klickt eine Runde lang fremde Punkte nach.
    """
    from .editors.reclick import start_reclick
    if _block_if_recording(state) or _block_if_running(state):
        return

    raw = str(arguments.get("file") or "").strip()
    if not raw:
        print(f"\n{err('Klick-Runde aus dem Studio ohne Datei — ignoriert.')}")
        return
    # Reihenfolge und Punkte kommen aus derselben atomaren Sequenzdatei. Die im
    # Hauptprozess aktive Sequenz bleibt dabei absichtlich unverändert.
    seq = load_sequence_file(Path(raw))
    if seq is None:
        print(f"\n{err(f'{Path(raw).name} konnte nicht geladen werden')} "
              f"{hint('(im Studio gespeichert?)')}")
        return

    start_reclick(state, seq)


def command_recording(state: AutoClickerState, arguments: dict) -> None:
    """Startet die normale Sequenz-Aufnahme über einen Knopf im Studio."""
    if _block_if_recording(state) or _block_if_running(state):
        return
    from .editors.sequence_recorder import start_recording
    try:
        cycles = max(0, int(arguments.get("cycles") or 0))
    except (TypeError, ValueError):
        cycles = 0
    start_recording(
        state,
        name=str(arguments.get("name") or "").strip(),
        cycles=cycles,
        description=str(arguments.get("description") or "").strip(),
    )


def command_recording_stop(state: AutoClickerState, arguments: dict) -> None:
    """Beendet eine Studio-Aufnahme; ihre Angaben wurden beim Start gesetzt."""
    from .editors.sequence_recorder import stop_recording
    stop_recording(state)


def command_record_from(state: AutoClickerState, arguments: dict) -> None:
    """Startet eine Aufnahme, die HINTER dem gewählten Block eingefügt wird.

    Derselbe Maus-/Tastatur-Hook wie eine normale Aufnahme — nur dass
    `stop_recording()` am Ende keine neue Sequenz baut: sie spleisst die
    aufgezeichneten Schritte in die bestehende Datei, direkt hinter dem Block,
    an dem der Studio-Knopf gedrückt wurde. Ziel wird von der Platte geprüft
    (`locate_step`), BEVOR der Hook installiert wird — ein Block, den es nicht
    mehr gibt, soll nicht erst beim Speichern auffallen.
    """
    with state.lock:
        if state.is_running or state.countdown_active:
            print(f"\n{info('Läuft bereits — Einfüge-Aufnahme wird ignoriert.')}")
            return
    if _block_if_recording(state) or _block_if_running(state):
        return
    seq, _steps, _block = locate_step(arguments)
    if seq is None:
        return
    with state.lock:
        state.recording_insert = dict(arguments)
    from .editors.sequence_recorder import start_recording
    start_recording(state)
    with state.lock:
        if not state.recording_active:
            state.recording_insert = None


def command_quit(state: AutoClickerState, arguments: dict) -> None:
    """Das automatisch gestartete Studio wurde geschlossen — Hauptprozess mit."""
    handle_quit(state)


# Warum die Runde verworfen wurde. Der Aufrufer weiss es, der Handler nicht —
# und „Studio geschlossen" bei einem Druck auf „Verwerfen" laesst es aussehen,
# als haette sich die Runde von selbst beendet.
DISCARD_REASON = {
    "button": "im Studio verworfen",
    "window": "Studio geschlossen — Runde verworfen",
}


def command_reclick_stop(state: AutoClickerState, arguments: dict) -> None:
    """Beendet eine laufende Klick-Runde — übernehmen oder verwerfen.

    Gestartet wird sie aus dem Studio, beendet ging bisher nur ueber die Taste.
    Ein Knopf, der etwas anfaengt, aber nicht aufhoeren kann, laesst einen mit
    einem scharfen Maus-Hook sitzen und der Frage, wie man ihn wieder los wird.

    `discard=1` ist der Weg des geschlossenen Fensters: die Runde gehoert dem
    Studio, und wer es zumacht, hat sie nicht uebernommen. Geschrieben wird
    ausschliesslich auf ausdrueckliches Uebernehmen — und das heisst: die Liste
    der beendeten Runde (`off` = abgewählte Einträge, `delays` = geänderte
    Wartezeiten). Läuft sie noch, endet sie erst einmal nur.

    `stop_reclick()` meldet selbst, was passiert ist; laeuft gar keine Runde,
    kehrt es wortlos zurueck - deshalb sagt es hier jemand.
    """
    from .editors.reclick import apply_review, discard_review, review_open, stop_reclick
    discard = str(arguments.get("discard") or "") in ("1", "true", "True")
    # **Der Grund kommt vom Aufrufer.** Hier stand fuer JEDES Verwerfen die
    # Meldung „Studio geschlossen — Runde verworfen" — auch dann, wenn das
    # Fenster offen stand und jemand einfach auf „Verwerfen" gedrueckt hatte.
    # Wer das liest und weiss, dass er nichts geschlossen hat, sucht den Fehler
    # an der falschen Stelle: es sieht aus, als haette sich die Runde von selbst
    # beendet.
    reason = str(arguments.get("reason") or "button")
    why = DISCARD_REASON.get(reason, DISCARD_REASON["button"])
    with state.lock:
        running = state.reclick_active
    if running and discard:
        stop_reclick(state, why, keep=False)
    elif running:
        stop_reclick(state, "im Studio beendet")
    elif discard:
        discard_review(state, why)
    elif not apply_review(state, arguments.get("off") or (), arguments.get("delays")):
        if not review_open(state):
            print(f"\n{info('Es laeuft keine Klick-Runde.')}")


def command_reclick_edit(state: AutoClickerState, arguments: dict) -> None:
    """„Klick fehlt“ und „Klick weg“ aus dem Studio — dieselben Griffe wie die
    beiden Hotkeys der Klick-Runde."""
    from .editors.reclick import reclick_add, reclick_remove
    if str(arguments.get("what") or "") == "remove":
        reclick_remove(state)
    else:
        reclick_add(state)


def command_step_test(state: AutoClickerState, arguments: dict) -> None:
    """Führt genau einen gespeicherten Block ohne Wartezeit/Trigger aus."""
    if _block_if_recording(state) or _block_if_running(state):
        return
    seq, steps_list, block = locate_step(arguments)
    if seq is None:
        return
    step = steps_list[block]
    activate_sequence(state, seq)
    probe = copy.deepcopy(step)
    probe.delay_before = 0.0
    probe.delay_max = None
    probe.wait_condition = None
    from .runtime.steps import execute_step
    state.stop_event.clear()
    state.skip_event.clear()
    state.skip_step_event.clear()
    try:
        print(f"\n{col('[TEST]', 'cyan')} {step.name or 'Block'} — echter Systembefehl")
        execute_step(state, probe, block + 1, len(steps_list), "TEST")
    except Exception as e:                                      # noqa: BLE001
        print(f"\n{err(f'Block-Test fehlgeschlagen: {e}')}")
    finally:
        state.stop_event.clear()
        state.skip_event.clear()
        state.skip_step_event.clear()
        state.skip_cycle_event.clear()
        state.restart_event.clear()


# Was das Studio dem Hauptprozess sagen darf. Die Tabelle ist die Grenze: was
# hier nicht steht, wird gemeldet und verworfen — ein Dateiname ist kein Grund,
# beliebige Handler aufzurufen. Ein Test hält sie gegen die Befehle, die
# `StudioBridge.run_command()` ueberhaupt senden kann; laufen die beiden Seiten
# auseinander, hat ein Knopf keine Wirkung mehr und niemand merkt es.
COMMANDS = {
    "start": command_start,
    "start_manual": command_start_manual,
    "start_from": command_start_from,
    "stop": command_stop,
    "pause": command_pause,
    "skip": command_skip,
    "skip_step": command_skip_step,
    "finish": command_finish,
    "manual": command_manual,
    "manual_action": command_manual_action,
    "schedule": command_schedule,
    "show": command_show,
    "config": command_config,
    "data_reload": command_data,
    "recording": command_recording,
    "recording_stop": command_recording_stop,
    "record_from": command_record_from,
    "quit_program": command_quit,
    "reclick": command_reclick,
    "reclick_stop": command_reclick_stop,
    "reclick_edit": command_reclick_edit,
    "block_test": command_step_test,
}


def handle_pause(state: AutoClickerState) -> None:
    """Pausiert oder setzt die Sequenz fort.

    Wartet gerade ein Gate (Haltepunkt oder manueller Modus), heisst
    „Fortsetzen" genau das: der Block laeuft. Ohne diesen Zweig setzte der
    Hotkey die Pause, waehrend der Worker im Gate stand — zwei Zustaende
    uebereinander, und nach dem Gate blieb der Lauf in der Pause haengen.
    """
    with state.lock:
        if not state.is_running:
            print(f"\n{info('Keine Sequenz läuft.')}")
            return

        if state.gate_waiting:
            state.step_command = "run"
            state.step_command_event.set()
            print(f"\n{col('[WEITER]', 'green')} Haltepunkt freigegeben.")
            return

        if state.pause_event.is_set():
            state.pause_event.clear()
            print(f"\n{col('[RESUME]', 'green')} Sequenz fortgesetzt.")
        else:
            state.pause_event.set()
            print(f"\n{col('[PAUSE]', 'yellow')} Sequenz pausiert. Fortsetzen: {col('CTRL+ALT+G', 'yellow')}")


def handle_skip(state: AutoClickerState) -> None:
    """Überspringt die aktuelle Wartezeit — in einer Klick-Runde den Punkt.

    Derselbe Hotkey, dieselbe Bedeutung („das hier lasse ich aus"), nur der
    Gegenstand hängt am Zustand — wie bei CTRL+ALT+U.
    """
    with state.lock:
        reclick = state.reclick_active
    if reclick:
        from .editors.reclick import reclick_skip
        reclick_skip(state)
        return
    with state.lock:
        if not state.is_running:
            print(f"\n{info('Keine Sequenz läuft.')}")
            return

        state.skip_event.set()
        print(f"\n{col('[SKIP]', 'cyan')} Wartezeit übersprungen!")


def handle_skip_step(state: AutoClickerState) -> None:
    """Überspringt den laufenden Block, ohne dessen Aktion auszuführen."""
    with state.lock:
        if not state.is_running:
            print(f"\n{info('Keine Sequenz läuft.')}")
            return
        state.skip_step_event.set()
        print(f"\n{col('[SKIP]', 'cyan')} Aktueller Block wird übersprungen!")


def handle_switch(state: AutoClickerState) -> None:
    """Schneller Wechsel zwischen gespeicherten Sequenzen."""
    if _block_if_recording(state):
        return
    if _block_if_running(state):
        return

    sequences = list_available_sequences()

    if not sequences:
        print(f"\n{info('Keine Sequenzen vorhanden!')} Erstelle eine mit {col('CTRL+ALT+E', 'yellow')}")
        return

    # Nur die AUSGEWÄHLTE Sequenz laden. Vorher wurde jede Datei komplett geladen -
    # inklusive Migration und Punkt-Auflösung -, nur um im Menü den Namen anzuzeigen,
    # den list_available_sequences() schon mitgeliefert hat. Bei vielen Sequenzen
    # hakte das Menü spürbar, und geöffnet wurde am Ende genau eine.
    with state.lock:
        active_name = state.active_sequence.name if state.active_sequence else None

    menu_options = [f"{name}{' *AKTIV*' if name == active_name else ''}"
                    for name, _path in sequences]

    choice = interactive_select(menu_options, title="\nQUICK-SWITCH: Sequenz wählen")

    if choice == -1 or choice >= len(sequences):
        return

    _name, path = sequences[choice]
    seq = load_sequence_file(path)
    if seq is None:
        print(f"\n{err(f'{path.name} konnte nicht geladen werden')} "
              f"{hint('(Datei beschädigt?)')}")
        return

    activate_sequence(state, seq)
    print(f"\n{ok(f'Gewechselt zu: {seq.name}')}")
    print(f"     Starten mit {col('CTRL+ALT+S', 'yellow')}")


def handle_schedule(state: AutoClickerState) -> None:
    """Plant den Start einer Sequenz zu einem bestimmten Zeitpunkt."""
    if _block_if_recording(state):
        return
    if _block_if_running(state):
        return
    with state.lock:
        if state.countdown_active:
            print(f"\n{err('Es läuft bereits ein Countdown')} {hint('(CTRL+ALT+S zum Abbrechen)')}")
            return
    if not _ensure_sequence_loaded(state):
        return
    with state.lock:
        seq_name = state.active_sequence.name if state.active_sequence else "?"
    _print_schedule_help(seq_name)
    try:
        _ask_schedule(state, seq_name)
    except (KeyboardInterrupt, EOFError):
        print(f"\n{col('[ABBRUCH]', 'yellow')}")
    except ValueError as e:
        print(err(str(e)))


def _ensure_sequence_loaded(state: AutoClickerState) -> bool:
    """Keine Sequenz geladen → Lade-Menü öffnen. False, wenn danach immer noch keine da ist."""
    with state.lock:
        if state.active_sequence is not None:
            return True
    print(f"\n{info('Keine Sequenz geladen - öffne Lade-Menü...')}")
    from .editors.sequence_editor import run_sequence_loader
    run_sequence_loader(state)
    with state.lock:
        return state.active_sequence is not None


def _print_schedule_help(seq_name: str) -> None:
    print("\n" + col("=" * 50, 'cyan'))
    print(f"  {col('ZEITPLAN: Sequenz zu bestimmter Zeit starten', 'bold')}")
    print(col("=" * 50, 'cyan'))
    print(f"\nAktive Sequenz: {col(seq_name, 'cyan')}")
    print(f"\n{col('Zeit-Formate:', 'bold')}")
    print(f"  {col('14:30', 'yellow')}    - Startet um 14:30 Uhr")
    print(f"  {col('1430', 'yellow')}     - Startet um 14:30 Uhr (4-stellig, 0000-2359)")
    print(f"  {col('+30s', 'yellow')}     - Startet in 30 Sekunden")
    print(f"  {col('+30m', 'yellow')}     - Startet in 30 Minuten (+5 = +5m)")
    print(f"  {col('+2h', 'yellow')}      - Startet in 2 Stunden")
    print(f"  {col('30s/30m/2h', 'yellow')} - Wartet (Einheit s/m/h erforderlich!)")
    print(f"\nZeit eingeben (oder {col('cancel', 'yellow')}):")


def _ask_schedule(state: AutoClickerState, seq_name: str) -> None:
    """Zeit lesen, Vorschau zeigen, nach Bestätigung den Countdown stellen."""
    time_input = safe_input("> ").strip()
    if not time_input or is_cancel(time_input):
        print(col("[ABBRUCH]", "yellow"))
        return
    seconds, desc, target_timestamp = parse_time_input(time_input)
    if is_log_debug(state):
        print(dbg(f"Eingabe: '{time_input}' -> seconds={seconds}, desc='{desc}', "
                  f"target_timestamp={target_timestamp}"))
    if seconds < 0:
        print(err(desc))
        return
    if seconds < 1:
        print(info("Zeit zu kurz - starte sofort..."))
        handle_toggle(state)
        return

    # Bei absoluten Zeiten steht die Zielzeit fest; bei relativen läuft die
    # Wartezeit erst ab der Bestätigung.
    print(f"\n{col('[GEPLANT]', 'cyan')} Sequenz '{seq_name}' startet {desc}")
    if target_timestamp is not None:
        target_dt = datetime.fromtimestamp(target_timestamp)
        print(f"          {col('Zielzeit:', 'cyan')} {target_dt.strftime('%H:%M:%S')}")
        print(f"          {col('Wartezeit:', 'cyan')} {format_duration(seconds)}")
    else:
        print(f"          {col('Wartezeit:', 'cyan')} {format_duration(seconds)} (ab Enter-Bestätigung)")
    print(f"\n          {col('Enter', 'yellow')} drücken zum Starten, {col('cancel', 'yellow')} zum Abbrechen")
    if is_cancel(safe_input("> ").strip()):
        print(col("[ABBRUCH]", "yellow"))
        return
    # Ab hier derselbe Countdown wie beim Studio. Nur die Eingabe und die
    # Bestätigung sind TUI-spezifisch; Ablauf, Abbruch und Statusdatei nicht.
    _start_schedule(state, time_input)


def handle_analyze(state: AutoClickerState) -> None:
    """Startet den Farb-Analysator."""
    if _block_if_recording(state):
        return
    if _block_if_running(state):
        return
    run_color_analyzer()


def handle_import_export(state: AutoClickerState) -> None:
    """Öffnet den Import/Export-Editor."""
    if _block_if_recording(state):
        return
    if _block_if_running(state):
        return
    from .editors.import_export_editor import run_import_export_editor
    run_import_export_editor(state)


def handle_record_sequence(state: AutoClickerState) -> None:
    """Startet oder stoppt die Sequenz-Aufnahme via Maus-Hook.

    Läuft gerade eine Klick-Runde, BEENDET derselbe Griff sie: „diese
    Klick-Aufzeichnung ist zu Ende" heisst hier wie dort dasselbe, und ein
    zweiter Buchstabe dafür wäre einer der letzten freien. Danach steht die Liste
    der Änderungen da, und erst der zweite Druck übernimmt sie. Fenster zu und
    Programm aus verwerfen.
    """
    from .editors.reclick import apply_review, review_open, stop_reclick
    with state.lock:
        reclick = state.reclick_active
    if reclick:
        stop_reclick(state, "beendet")
        return
    if review_open(state):
        apply_review(state)
        return
    from .editors.sequence_recorder import handle_record_sequence as _rec
    _rec(state)


def handle_record_pause(state: AutoClickerState) -> None:
    """Pausiert/Setzt die laufende Sequenz-Aufnahme oder Klick-Runde fort."""
    with state.lock:
        reclick = state.reclick_active
    if reclick:
        from .editors.reclick import reclick_pause
        reclick_pause(state)
        return
    from .editors.sequence_recorder import handle_record_pause as _pause
    _pause(state)


def handle_record_color(state: AutoClickerState) -> None:
    """Setzt während der Aufnahme einen Warte-Marker an der Mausposition."""
    from .editors.sequence_recorder import mark_color
    mark_color(state)


def handle_record_screenshot(state: AutoClickerState) -> None:
    """Setzt während der Aufnahme einen Screenshot-Marker an dieser Stelle im Ablauf."""
    from .editors.sequence_recorder import mark_screenshot
    mark_screenshot(state)


def handle_rec_region(state: AutoClickerState) -> None:
    """Setzt während der Aufnahme eine Bereichs-Ecke (zwei davon = ein Rechteck)."""
    from .editors.sequence_recorder import mark_region
    mark_region(state)


def handle_rec_watch(state: AutoClickerState) -> None:
    """Setzt während der Aufnahme einen Beobachtungs-Marker (warten ohne Klick)."""
    from .editors.sequence_recorder import mark_watch
    mark_watch(state)


def handle_rec_phase(state: AutoClickerState) -> None:
    """Setzt während der Aufnahme eine Phasengrenze: ab hier die nächste Loop-Phase."""
    from .editors.sequence_recorder import mark_phase
    mark_phase(state)


def handle_sequence_studio(state: AutoClickerState,
                           quit_with_window: bool = False) -> bool:
    """Öffnet das Sequenz-Studio als separaten Subprocess.

    Eigener Prozess, damit sich seine Event-Loop nicht mit der
    Hotkey-Message-Pump beisst; es arbeitet auf Dateien, danach CTRL+ALT+L.

    Darf während eines Laufs geöffnet werden, anders als die Konsolen-Editoren:
    es liest kein stdin und mutiert nichts im State — und seine Live-Ansicht
    gibt es gerade für einen laufenden Durchgang.
    """
    import subprocess

    args = [sys.executable, "-m", "autoclicker.sequence_studio"]
    if quit_with_window:
        args.append("--quit-with-window")

    try:
        process = subprocess.Popen(args)
    except OSError as e:
        print(f"\n{err(f'Konnte Sequenz-Studio nicht starten: {e}')}")
        return False
    # Nur das Start-Studio besitzt den Hauptprozess — und nur seinetwegen wird
    # die Konsole ausgeblendet, also nur seinen Ausgang beobachtet main.py.
    if quit_with_window:
        state.studio_process = process

    print(f"\n{col('[SEQUENZ-STUDIO]', 'cyan')} Sequenz-Studio geöffnet "
          "(zuletzt geöffnet/gespeichert).")
    print("     Starten geht dort auch — der Hauptprozess führt es aus.")
    print(f"     Nach dem Speichern ohne Start mit {col('CTRL+ALT+L', 'yellow')} neu laden.")
    return True


def handle_studio_scans(state: AutoClickerState) -> None:
    """Öffnet das Sequenz-Studio auf dem Reiter „Scans".

    Derselbe Subprozess wie CTRL+ALT+B, nur mit vorgewähltem Reiter. Bis zum
    Umbau war das ein eigenes Dear-PyGui-Fenster — zwei Fenster mit zwei
    Bedienkonzepten für dieselben Dateien waren eines zu viel.
    """
    import subprocess

    args = [sys.executable, "-m", "autoclicker.sequence_studio", "", "--scans"]
    try:
        subprocess.Popen(args)
    except OSError as e:
        print(f"\n{err(f'Konnte das Studio nicht starten: {e}')}")
        return

    print(f"\n{col('[SCANS]', 'cyan')} Studio geöffnet — Reiter „Scans“.")
    print("     Im Studio zuerst die Sequenz wählen; jeder Scan speichert seine "
          "Slots und Items vollständig im Sequenzordner.")
    print(f"     Danach im Hauptprozess mit {col('CTRL+ALT+L', 'yellow')} neu laden.")


def handle_quit(state: AutoClickerState) -> None:
    """Beendet das Programm: `quit_event` verlässt die Hauptschleife in `main.py`."""
    print(f"\n{col('[QUIT]', 'red')} Beende Programm...")

    # Falls noch eine Aufnahme läuft, BEIDE Hooks sauber entfernen — ein liegen
    # gebliebener Tastatur-Hook haengt sonst systemweit an jedem Tastendruck.
    with state.lock:
        was_recording = state.recording_active
        state.recording_active = False
        was_reclick = state.reclick_active
    from .editors.reclick import discard_review, stop_reclick
    if was_reclick:
        # **Beenden ist kein Übernehmen.** Vorher schrieb dieser Pfad, was bis
        # dahin gesetzt war — und damit landeten in einer echten Runde drei
        # Klicks auf Fensterdekoration dauerhaft in sequence.json. Wer übernehmen
        # will, tut es vorher über die Liste; alles andere lässt die Punkte in Ruhe.
        stop_reclick(state, "beim Beenden verworfen", keep=False)
    discard_review(state, "Programm beendet")
    if was_recording:
        from .winapi import remove_mouse_hook, remove_keyboard_hook
        remove_mouse_hook()
        remove_keyboard_hook()

    state.stop_event.set()
    state.quit_event.set()
