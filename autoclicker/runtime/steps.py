"""
Step-Dispatch: alle _execute_*_step-Funktionen plus der Top-Level-Dispatcher
execute_step. Jede Step-Variante (Klick, Key-Press, Wait-Pixel, Item-Scan,
Boss-Scan/Watcher, Wait-only, Screenshot) hat hier ihren Handler.

execute_step routet einen SequenceStep zur passenden Handler-Funktion basierend
auf welche optionalen Felder gesetzt sind.
"""

import os
import time
from datetime import datetime
from typing import Optional
from pathlib import Path

from ..imaging import (
    PILLOW_AVAILABLE, color_distance, compose_regions, encode_picture, get_color_name,
    take_screenshot,
)
from ..models import (
    AutoClickerState, SequenceStep,
    ACTION_TEXT, SCAN_MODE_ALL, SCAN_MODE_BEST, SCAN_MODE_EVERY, TIMEOUT_TEXT, block_type,
    BOSS_ACTION_SCAN, BOSS_ACTION_SKIP, BOSS_ACTION_SKIP_CYCLE, BOSS_ACTION_RESTART,
    VALID_BOSS_DEFAULT_ACTIONS,
)
from ..persistence import SEQUENCE_SCREENSHOTS_DIR as SCREENSHOTS_DIR, active_templates_dir
from ..session_log import log_event
from ..utils import (
    atomic_write, clear_line, status_line, col, err, hint, dbg, warn,
)
from ..config import (
    CONSEC_EXIT, CONSEC_QUIT, LAST_SCAN_IMAGE_FILE, SCAN_MOUSE_PARK,
    TIMEOUT_RESTART, TIMEOUT_SKIP_CYCLE, TIMEOUT_STOP,
)
from ..winapi import PlatformError, check_failsafe, get_cursor_pos, set_cursor_pos
from .actions import (
    safe_click, safe_key, _step_status, _phase_color,
    wait_with_pause_skip, wait_while_paused, execute_else_action, input_refused,
    pixel_crop, _LIVE_INTERVAL, net_seconds, paused_total,
)
from . import status
from .debug import (
    GATE_HOLD, GATE_RUN, GATE_SKIP, GATE_STOP, color_comparison, color_swatch, describe_step,
    is_detail_debug, is_log_debug, is_step_mode, print_step_detail, show_point, skip_waits,
    step_gate, step_label,
)
from .boss_detection import (
    BossScanContext, execute_boss_scan, _execute_boss_action, _execute_detection_action,
    _should_run_async, _warn_llm_config_inconsistencies, _spawn_boss_async,
)
from .item_scan import (
    ScanSession, execute_item_scan, _click_scan_result, execute_icon_scan,
    runnable_scan_config,
)


# =============================================================================
# ITEM-SCAN STEP
# =============================================================================

class _ScanReport:
    """Was ein Item-Scan-Block gesehen und geklickt hat — für den Live-Run."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.seen: list = []        # (Slot, Item oder None, Bild) je gescanntem Slot
        self.clicked: list = []     # (Item-Name, Klickstelle), in Klick-Reihenfolge
        self.frame = None           # (Bild, Region) um alle Slots, einmal je Block
        self.interrupted = False    # vor dem letzten Slot abgebrochen (Skip, Stopp)
        self.failed = False         # fehlende Konfiguration oder Aufnahme ist kein Leertreffer


def _report_last_scan(state: AutoClickerState, scan_name: str, report: _ScanReport) -> None:
    """Schreibt `last_scan` in den Laufstatus — der nächste Scan überschreibt ihn.

    Je Item EIN Eintrag, nicht je Slot: zwanzig Slots Erz sind eine Zeile
    „20×", keine zwanzig Kacheln. Mitgezählt wird auch, was der Modus danach
    wegfiltert (zweites Item derselben Kategorie) — gesehen hat der Scan es,
    und genau diese Frage stellt man beim Hinsehen: „erkennt er das?". Ob
    geklickt wurde, steht getrennt daneben.

    Die Vorlage steht als Dateiname mit Ordner drin; das Bild holt die Brücke.
    Ein Bild im Laufstatus wären Kilobytes in einer Datei, die sonst 400 Byte
    hat und fünfmal pro Sekunde geschrieben wird.
    """
    if not report.seen:
        return
    try:
        templates = str(active_templates_dir(state).resolve())
    except ValueError:
        templates = ""
    entries: dict = {}
    for slot, item, _image in report.seen:
        if item is None:
            continue
        names = item.template_names()
        entry = entries.setdefault(item.name, {
            "item": item.name, "category": item.category or "",
            "priority": item.priority, "template": names[0] if names else "",
            "slots": [], "clicked": 0})
        entry["slots"].append(slot.name)
    for name, _pos in report.clicked:
        if name in entries:
            entries[name]["clicked"] += 1
    items = sorted(entries.values(),
                   key=lambda e: (-bool(e["clicked"]), e["priority"], e["item"].casefold()))
    status.write_status(state, {"last_scan": {
        "name": scan_name, "at": time.time(), "templates": templates,
        "slots": len(report.seen),
        "recognized": sum(1 for _, item, _ in report.seen if item is not None),
        "clicked": len(report.clicked), "items": items,
        "picture": _scan_picture(report),
    }}, immediately=True)


def _scan_picture(report: _ScanReport):
    """Der gescannte Bereich als Bild, dazu je Slot sein Rahmen und Ergebnis.

    Das Bild ist ein echter Screenshot der Stelle (`report.frame`, aufgenommen
    vor dem ersten Slot und damit vor jedem Klick). Fehlt er, werden die
    Slot-Ausschnitte an ihre Stelle gesetzt — das zeigt dasselbe, nur ohne das
    Drumherum. Die Rahmen stehen in Bildpixeln; die Seite rechnet sie in
    Prozent um und legt sie darüber.
    """
    composed = None
    if report.frame is not None:
        image, (left, top, _right, _bottom) = report.frame
        encoded = encode_picture(image)
        if encoded is not None:
            composed = (encoded[0], left, top) + encoded[1:]
    if composed is None:
        composed = compose_regions([(slot.scan_region, image)
                                    for slot, _item, image in report.seen if image is not None])
    if composed is None:
        return None
    data, left, top, scale, width, height = composed
    try:
        atomic_write(Path(LAST_SCAN_IMAGE_FILE), data)
    except OSError:
        return None
    clicked = {tuple(pos) for _name, pos in report.clicked}
    boxes = []
    for slot, item, _image in report.seen:
        x1, y1, x2, y2 = slot.scan_region
        boxes.append({
            "x": round((x1 - left) * scale, 1), "y": round((y1 - top) * scale, 1),
            "w": round((x2 - x1) * scale, 1), "h": round((y2 - y1) * scale, 1),
            "slot": slot.name, "item": item.name if item else "",
            "clicked": tuple(slot.click_pos) in clicked and item is not None,
        })
    # Kein Pfad im Status: die Brücke liest `LAST_SCAN_IMAGE_FILE` selbst —
    # beide Prozesse laufen im selben Ordner, wie bei `.run.json`.
    return {"stamp": time.time(), "width": width, "height": height, "boxes": boxes}


def _execute_item_scan_step(state: AutoClickerState, step: SequenceStep,
                            step_num: int, total_steps: int, phase: str) -> bool:
    """Führt einen Item-Scan Schritt aus — und meldet danach, was er sah."""
    report = _ScanReport()
    try:
        return _item_scan_step(state, step, step_num, total_steps, phase, report)
    finally:
        _report_last_scan(state, step.item_scan, report)


def _item_scan_step(state: AutoClickerState, step: SequenceStep, step_num: int,
                    total_steps: int, phase: str, report: _ScanReport) -> bool:
    """Der Rumpf von `_execute_item_scan_step` — ausgelagert nur wegen des `finally`."""
    debug = is_log_debug(state)
    mode = step.item_scan_mode
    # Drei Modi, drei Woerter — hier stand "alle"/"bestes", und `every` hiess
    # damit faelschlich "bestes".
    mode_str = {SCAN_MODE_ALL: "alle", SCAN_MODE_BEST: "bestes",
                SCAN_MODE_EVERY: "jedes"}.get(mode, mode)
    # „best" heisst EIN Item aus allen Slots — das braucht den Blick auf alle,
    # bevor geklickt wird. Im Sofort-Klick sah der Filter je Aufruf nur einen
    # Slot, und aus „dem besten" wurde „eines je Slot". Mit einem einzigen Klick
    # rückt zwischen den Slots auch nichts auf, wofür der Sofort-Klick da ist.
    immediate = state.config.scan_click_immediate and mode != SCAN_MODE_BEST

    im_str = " [IMMEDIATE]" if immediate and debug else ""
    _step_status(debug, phase, step_num, total_steps,
                 f"Scan '{step.item_scan}' ({mode_str})...",
                 f"Starte Scan '{step.item_scan}' ({mode_str}{im_str})...")

    if immediate:
        return _execute_item_scan_immediate(state, step, step_num, total_steps, phase, mode,
                                            debug, report)

    scan_results, go_on = _scan_with_round(
        state, step, report,
        lambda: execute_item_scan(state, step.item_scan, mode, report=report))
    if not go_on or state.stop_event.is_set():
        return False
    if state.skip_step_event.is_set():
        # Block-Skip waehrend des Scans: weder die gefundenen Items noch die
        # ELSE-Aktion — `execute_step` verbraucht das Signal und macht weiter.
        return False

    if not scan_results and (report.failed or report.interrupted):
        return True
    if scan_results:
        for pos, item, priority in scan_results:
            if state.stop_event.is_set():
                return False
            if not _click_scan_result(state, pos, item, priority, debug):
                return False
            report.clicked.append((item.name, tuple(pos)))
        _step_status(debug, phase, step_num, total_steps,
                     f"{len(scan_results)} Item(s)!", f"Scan fertig: {len(scan_results)} Item(s) geklickt")
    else:
        if step.else_config:
            return execute_else_action(state, step, phase, step_num, total_steps)
        _step_status(debug, phase, step_num, total_steps,
                     "Scan: kein Item gefunden", "Scan fertig: kein Item gefunden")

    return True


def _scan_with_round(state: AutoClickerState, step: SequenceStep, report: _ScanReport,
                     scan) -> tuple:
    """Führt `scan()` aus und zeigt der Klick-Runde, was er sah: `(Ergebnis, weiter?)`.

    Antwortet sie GATE_HOLD, hat sie die Slots neu ausgerichtet, und der Scan
    läuft noch einmal — höchstens einmal je Block, sonst stünde der Lauf hier.
    """
    result = scan()
    verdict = _ask_round(state, step, report, False)
    if verdict == GATE_HOLD:
        report.reset()
        result = scan()
        verdict = _ask_round(state, step, report, True)
    return result, verdict != GATE_STOP


def _ask_round(state: AutoClickerState, step: SequenceStep, report: _ScanReport,
               again: bool) -> str:
    gate = state.scan_gate
    if gate is None or state.skip_step_event.is_set():
        return GATE_RUN
    return gate(state, step, report, again)


def _execute_item_scan_immediate(state: AutoClickerState, step: SequenceStep,
                                  step_num: int, total_steps: int, phase: str,
                                  mode: str, debug: bool, report: _ScanReport) -> bool:
    """Immediate-Modus: Scan→Klick pro Slot statt alle scannen, dann alle klicken."""
    clicked, go_on = _scan_with_round(
        state, step, report, lambda: _immediate_pass(state, step, mode, debug, report))
    if not go_on or state.stop_event.is_set() or state.skip_step_event.is_set():
        return False
    if clicked is None or (clicked == 0 and (report.failed or report.interrupted)):
        return True          # kann nicht laufen — schon gemeldet
    if clicked < 0:
        return False

    if clicked > 0:
        _step_status(debug, phase, step_num, total_steps,
                     f"{clicked} Item(s)!", f"Scan fertig: {clicked} Item(s) geklickt (immediate)")
    else:
        if step.else_config:
            return execute_else_action(state, step, phase, step_num, total_steps)
        _step_status(debug, phase, step_num, total_steps,
                     "Scan: kein Item gefunden", "Scan fertig: kein Item gefunden (immediate)")

    return True


def _immediate_pass(state: AutoClickerState, step: SequenceStep, mode: str,
                    debug: bool, report: _ScanReport) -> Optional[int]:
    """Ein Durchgang über alle Slots: Zahl der Klicks, -1 = abgebrochen,
    None = der Scan kann nicht laufen."""
    # Dieselbe Prüfung wie im normalen Pfad — inklusive Meldung. Hier stand vorher
    # eine eigene, stumme Abbruchbedingung: sie verlangte Items (ein reiner Lern-Scan
    # tat damit gar nichts) und schwieg bei einem Tippfehler im Scan-Namen.
    with state.lock:
        config = runnable_scan_config(state, step.item_scan)
        if config is None:
            return None
        slots = [slot for slot in config.slots if slot.enabled]
        backwards = config.reverse
    if backwards:
        slots = list(reversed(slots))

    # state.clicked_categories wird bewusst NICHT gesondert verwaltet: _click_scan_result
    # traegt jeden Klick selbst ein, _filter_scan_results liest nur. Damit ist der Stand
    # vor Slot N automatisch "Vorher-Stand + alles, was in diesem Step bisher geklickt
    # wurde" — genau die Baseline, die hier vorher aus einem Snapshot plus zwei
    # Merge-Schleifen nachgebaut wurde. Nachgerechnet: identisches Ergebnis, und das
    # Zurueckschreiben des Snapshots verwarf sogar Klicks des Async-Boss-Threads.
    #
    # Die Session traegt Parkstand und Fensteraufnahme ueber die Slots hinweg:
    # ohne sie parkte jeder Slot die Maus neu und nahm das ganze Fenster neu auf.
    # Frisch muss es nur nach einem KLICK sein — dann rueckt das Spiel auf und die
    # Maus steht auf dem Item; genau dafuer `invalidate()`.
    session = ScanSession()
    total_clicked = 0
    for slot in slots:
        # Der Block-Skip gilt dem ganzen Block, nicht dem einen Slot, der gerade
        # dran ist — `execute_step` verbraucht ihn und macht mit dem naechsten weiter.
        if state.stop_event.is_set() or state.skip_step_event.is_set():
            return -1

        results = execute_item_scan(state, step.item_scan, mode, slots_override=[slot],
                                    session=session, report=report)
        for pos, item, priority in results:
            if state.stop_event.is_set():
                return -1
            if not _click_scan_result(state, pos, item, priority, debug):
                return -1
            report.clicked.append((item.name, tuple(pos)))
            total_clicked += 1
            session.invalidate()
    return total_clicked


# =============================================================================
# BOSS-SCAN STEP
# =============================================================================

def _execute_boss_scan_step(state: AutoClickerState, step: SequenceStep,
                            step_num: int, total_steps: int, phase: str) -> bool:
    """Führt einen Boss-Scan Schritt aus."""
    debug = is_log_debug(state)

    _warn_llm_config_inconsistencies(state, step.boss_scan)

    # async lohnt sich nur wenn die Erkennung dieses Scans tatsächlich LLM nutzt —
    # reine Template/Marker-Scans sind schnell und der Sync-Pfad ist einfacher.
    if _should_run_async(state, step.boss_scan):
        _step_status(debug, phase, step_num, total_steps,
                     f"Boss-Scan '{step.boss_scan}' (async)...",
                     f"Boss-Scan '{step.boss_scan}' → Hintergrund-Thread gestartet")
        _spawn_boss_async(state, step, step_num, total_steps, phase)
        return True

    _step_status(debug, phase, step_num, total_steps, f"Boss-Scan '{step.boss_scan}'...")
    context = BossScanContext(state, step.boss_scan)
    found, boss = execute_boss_scan(state, step.boss_scan)
    if not context.current():
        return False  # Ein abgebrochener Scan löst weder ELSE noch die Standardaktion aus.

    if found and boss:
        _step_status(debug, phase, step_num, total_steps,
                     f"Boss: {boss.name}", f"Boss erkannt: {boss.name}")
        return _execute_boss_action(state, boss, step_num, total_steps, phase, debug)

    # Kein Boss erkannt → Else-Config oder Default-Aktion
    if step.else_config:
        if debug:
            print(dbg("Kein Boss erkannt → else-Aktion"))
        return execute_else_action(state, step, phase, step_num, total_steps)

    with state.lock:
        config = state.boss_scans.get(step.boss_scan)
    if config and config.default_action != BOSS_ACTION_SKIP:
        outcome = _boss_default_action(state, config, step_num, total_steps, phase, debug)
        if outcome is not None:
            return outcome

    _step_status(debug, phase, step_num, total_steps,
                 "Kein Boss erkannt", "Kein Boss erkannt → übersprungen")
    return True


def _boss_default_action(state: AutoClickerState, config, step_num: int, total_steps: int,
                         phase: str, debug: bool) -> Optional[bool]:
    """Der Fallback der BossScanConfig, wenn kein Boss erkannt wurde.

    False = abbrechen (Zyklus überspringen, Neustart, abgebrochener Klick),
    None = weiter wie ohne Fallback.
    """
    action = config.default_action
    if action == BOSS_ACTION_SKIP_CYCLE:
        _step_status(debug, phase, step_num, total_steps,
                     "Kein Boss → Zyklus überspringen",
                     "Kein Boss erkannt → Zyklus überspringen (Default)")
        state.skip_cycle_event.set()
        return False
    if action == BOSS_ACTION_RESTART:
        _step_status(debug, phase, step_num, total_steps,
                     "Kein Boss → Neustart",
                     "Kein Boss erkannt → Neustart (Default)")
        state.restart_event.set()
        return False
    if action == BOSS_ACTION_SCAN:
        return _boss_default_scan(state, config, debug)
    if action not in VALID_BOSS_DEFAULT_ACTIONS:
        _warn_default_action_once(state, config)
    return None


def _boss_default_scan(state: AutoClickerState, config, debug: bool) -> Optional[bool]:
    """Fallback Item-Scan: jeden Treffer klicken. False = abgebrochen."""
    if not config.default_scan:
        return None
    if debug:
        print(dbg(f"Kein Boss erkannt → Default-Scan '{config.default_scan}'"))
    for pos, item, priority in execute_item_scan(state, config.default_scan) or []:
        if state.stop_event.is_set():
            return False
        if not _click_scan_result(state, pos, item, priority, debug):
            return False
    return None


def _warn_default_action_once(state: AutoClickerState, config) -> None:
    """Ein Wert aus einer alten Datei (das Studio bot einmal „Punkt klicken" als
    Fallback an): nichts, was hier ausfuehrbar waere — gesagt wird es, einmal je
    Lauf, statt still zu ueberspringen."""
    with state.lock:
        key = f"default_action:{config.name}"
        first = key not in state.warned_inconsistencies
        state.warned_inconsistencies.add(key)
    if first:
        print(warn(f"Boss-Scan '{config.name}': Fallback '{config.default_action}' "
                   "ist ohne erkannten Boss nicht ausfuehrbar — im Studio neu "
                   "waehlen (skip, skip_cycle, restart oder Item-Scan)."))


# =============================================================================
# ICON-SCAN STEP
# =============================================================================

def _execute_icon_scan_step(state: AutoClickerState, step: SequenceStep,
                            step_num: int, total_steps: int, phase: str) -> bool:
    """Führt einen Icon-Scan Schritt aus: Icon erkennen → Aktion, sonst else/weiter."""
    debug = is_log_debug(state)

    _step_status(debug, phase, step_num, total_steps, f"Icon-Scan '{step.icon_scan}'...")
    found = execute_icon_scan(state, step.icon_scan)

    if found:
        with state.lock:
            config = state.icon_scans.get(step.icon_scan)
        if config is None:
            return True
        _step_status(debug, phase, step_num, total_steps,
                     f"Icon '{step.icon_scan}' erkannt")
        return _execute_detection_action(
            state, subject=f"Icon '{config.name}'", action=config.action,
            label=f"icon:{config.name}", step_num=step_num, total_steps=total_steps,
            phase=phase, debug=debug,
            x=config.action_x, y=config.action_y, key=config.action_key,
            point_id=config.action_point_id,
            delay=config.action_delay,
        )

    # Icon nicht erkannt → else-Config oder einfach weiter
    if step.else_config:
        if debug:
            print(dbg("Icon nicht erkannt → else-Aktion"))
        return execute_else_action(state, step, phase, step_num, total_steps)

    _step_status(debug, phase, step_num, total_steps,
                 f"Icon '{step.icon_scan}' nicht erkannt",
                 f"Icon '{step.icon_scan}' nicht erkannt → übersprungen")
    return True


# =============================================================================
# BOSS-WATCHER STEP
# =============================================================================

def _execute_boss_watcher_step(state: AutoClickerState, step: SequenceStep,
                                step_num: int, total_steps: int, phase: str) -> bool:
    """Boss-Watcher: Wartet in einer Schleife bis ein Boss erkannt wird, dann Aktion.

    Der Watcher prüft periodisch die Boss-Region (Intervall aus config.llm_watcher_interval)
    und führt die dem Boss zugeordnete Aktion aus, sobald einer erkannt wird.
    """
    debug = is_log_debug(state)

    _warn_llm_config_inconsistencies(state, step.boss_watcher)

    if _should_run_async(state, step.boss_watcher):
        _step_status(debug, phase, step_num, total_steps,
                     f"Boss-Watcher '{step.boss_watcher}' (async)...",
                     f"Boss-Watcher '{step.boss_watcher}' → Hintergrund-Thread gestartet")
        _spawn_boss_async(state, step, step_num, total_steps, phase)
        return True

    watcher_name = step.boss_watcher
    with state.lock:
        watcher_known = watcher_name in state.boss_scans
    if not watcher_known:
        print(err(f"Boss-Watcher '{watcher_name}' nicht gefunden!"))
        return True

    watch = _Watch(state, watcher_name, debug, phase, step_num, total_steps)
    context = BossScanContext(state, watcher_name)
    _step_status(debug, phase, step_num, total_steps,
                 f"Boss-Watcher '{watcher_name}' - warte auf Boss...",
                 f"Boss-Watcher '{watcher_name}' gestartet (Intervall: {watch.interval}s"
                 f"{watch.limits_text()})")

    while context.current():
        # Ein wartender Lauf ist kein toter Lauf — siehe status.heartbeat().
        status.heartbeat(state)
        interrupted = watch.interrupted()
        if interrupted is not None:
            return interrupted

        watch.scan_count += 1
        found, boss = execute_boss_scan(state, watcher_name)
        if not context.current():
            return False
        if found and boss:
            _step_status(debug, phase, step_num, total_steps,
                         f"Boss erkannt: {boss.name}!",
                         f"Boss-Watcher: {boss.name} ERKANNT! (nach {watch.scan_count} Scan(s))")
            return _execute_boss_action(state, boss, step_num, total_steps, phase, debug)

        if watch.exhausted(time.time() - watch.start_time):
            return True
        if state.stop_event.wait(watch.interval):
            return False
    return False


class _Watch:
    """Stand und Grenzen eines Boss-Watchers über seine Durchgänge."""

    def __init__(self, state: AutoClickerState, name: str, debug: bool, phase: str,
                 step_num: int, total_steps: int):
        self.state, self.name, self.debug = state, name, debug
        self.phase, self.step_num, self.total_steps = phase, step_num, total_steps
        self.interval = state.config.llm_watcher_interval
        self.max_scans = state.config.llm_watcher_max_scans
        self.timeout = state.config.llm_watcher_timeout
        self.scan_count = 0
        self.start_time = time.time()

    def _status(self, msg: str, dbg_msg: str = None) -> None:
        _step_status(self.debug, self.phase, self.step_num, self.total_steps, msg, dbg_msg)

    def limits_text(self) -> str:
        limits = []
        if self.max_scans > 0:
            limits.append(f"max {self.max_scans} Scans")
        if self.timeout > 0:
            limits.append(f"Timeout {self.timeout:.0f}s")
        return f", {', '.join(limits)}" if limits else ""

    def interrupted(self) -> Optional[bool]:
        """Pause, CTRL+ALT+K oder Block-Skip: False = gestoppt, True = übersprungen,
        None = weiter scannen. Die Skip-Ereignisse werden dabei verbraucht."""
        if not wait_while_paused(self.state, f"Boss-Watcher '{self.name}' pausiert..."):
            return False
        if self.state.skip_event.is_set():
            self.state.skip_event.clear()
            self._status("Boss-Watcher: übersprungen", "Boss-Watcher: SKIP!")
            return True
        if self.state.skip_step_event.is_set():
            self.state.skip_step_event.clear()
            self._status("Block übersprungen", "Boss-Watcher: BLOCK ÜBERSPRUNGEN")
            return True
        return None

    def exhausted(self, elapsed: float) -> bool:
        """Grenze erreicht (max. Scans, Timeout)? Sonst den Fortschritt zeigen."""
        if self.max_scans > 0 and self.scan_count >= self.max_scans:
            self._status(f"Boss-Watcher: max. Scans ({self.max_scans}) erreicht",
                         f"Boss-Watcher: max. Scans ({self.max_scans}) erreicht - Abbruch")
            return True
        if self.timeout > 0 and elapsed >= self.timeout:
            self._status(f"Boss-Watcher: Timeout ({self.timeout:.0f}s) erreicht",
                         f"Boss-Watcher: Timeout ({self.timeout:.0f}s) erreicht - Abbruch")
            return True
        # Status anzeigen (nur ohne debug, da _step_status im debug eine neue Zeile ausgibt)
        if not self.debug:
            parts = [f"Scan #{self.scan_count}"]
            if self.max_scans > 0:
                parts.append(f"von {self.max_scans}")
            if self.timeout > 0:
                parts.append(f"{elapsed:.0f}/{self.timeout:.0f}s")
            _step_status(False, self.phase, self.step_num, self.total_steps,
                         f"Boss-Watcher: kein Boss... ({', '.join(parts)})")
        return False


# =============================================================================
# KEY-PRESS STEP
# =============================================================================

def _execute_key(state: AutoClickerState, step: SequenceStep,
                      step_num: int, total_steps: int, phase: str) -> bool:
    """Drückt die Taste. Gewartet (Zeit oder Farb-Bedingung) hat execute_step bereits."""
    debug = is_log_debug(state)
    if safe_key(state, step.key_press, label="step"):
        with state.lock:
            state.key_presses += 1
        _step_status(debug, phase, step_num, total_steps,
                     f"Taste '{step.key_press}'!",
                     f"Taste '{step.key_press}' | Gesamt: {state.key_presses}")
        return True
    return not input_refused(state)


# =============================================================================
# WAIT-FOR-COLOR STEP
# =============================================================================

def effective_timeout(wc, config) -> float:
    """Die Zeitgrenze eines Farb-Wartens: die des Blocks, sonst die der Config."""
    own = wc.timeout
    return config.pixel_wait_timeout if own is None else own


def _execute_wait_for_color(state: AutoClickerState, step: SequenceStep,
                            step_num: int, total_steps: int, phase: str) -> str:
    """Wartet auf eine Farbe an einer Pixel-Position.

    Gibt GATE_RUN (Bedingung erfüllt, der Klick darf laufen), GATE_SKIP (Schritt
    erledigt, else-Aktion lief oder übersprungen) oder GATE_STOP (Sequenz
    abbrechen) zurück.

    SKIP vs. STOP ist der Kern: mit einem bool klickte der Schritt nach einem
    `else` zusätzlich sein eigenes Ziel, und ein nicht erfüllter checkcolor-Schritt
    riss den Rest der Phase mit ab.
    """
    debug = is_log_debug(state)
    wc = step.wait_condition
    actual_delay = 0 if skip_waits(state) else step.get_actual_delay()
    if actual_delay > 0:
        if not wait_with_pause_skip(state, actual_delay, phase, step_num, total_steps,
                                    "Vor Farbprüfung", point=(wc.pixel[0], wc.pixel[1], wc.color),
                                    label=step.name):
            # Hier stand `return False` — der Aufrufer vergleicht mit den drei
            # Gates, und `False != GATE_RUN` lief zufaellig als Stopp durch.
            return GATE_STOP

    # Zeiger auf den Prüf-Pixel. Detail-Stufe und manueller Modus haben ihn schon
    # dorthin gesetzt - ein zweiter Sprung wäre nur eine weitere Wartezeit.
    if (state.config.debug_show_pixel_position
            and not is_step_mode(state) and not is_detail_debug(state)):
        show_point(state, wc.pixel[0], wc.pixel[1], "Prüf-Pixel")

    if not PILLOW_AVAILABLE:
        print(col("\n[FEHLER] Pillow nicht installiert - Farbprüfung nicht möglich!", "red"))
        if step.else_config:
            return _gate_after_else(state, step, phase, step_num, total_steps)
        state.stop_event.set()
        return GATE_STOP

    # check_only: einmal prüfen statt warten. Passt die Farbe nicht, greift sofort
    # else_config (Standard skip) - kein Blockieren bis zum Timeout.
    if wc.check_only:
        return _check_color_once(state, step, step_num, total_steps, phase)

    timeout = effective_timeout(wc, state.config)
    start_time = time.time()
    expected_name = get_color_name(wc.color)
    if debug:
        print(dbg(f"Farbprüfung an {wc.pixel}: {color_swatch(wc.color)}"))
    # Verb je nach Trigger-Richtung: bis Farbe DA (auf) vs. bis Farbe WEG (bis ... weg ist)
    wait_verb = "bis weg:" if wc.until_gone else "auf"

    paused_before = paused_total(state)
    gate = GATE_STOP
    try:
        gate = _color_loop(state, step, wc, step_num, total_steps, phase,
                           debug, timeout, start_time, expected_name, wait_verb)
        return gate
    finally:
        # Fertig gewartet — egal auf welchem Weg. Ohne das Abmelden stünde in der
        # Live-Ansicht noch „wartet auf Farbe", während der Klick längst raus ist.
        status.waiting_for(state, None)
        # Ein übersprungener Block liess die Frage der Klick-Runde offen stehen:
        # der nächste Klick — auch einer des Laufs — galt dann als Antwort auf
        # einen Punkt, auf den niemand mehr wartete.
        if state.color_gate is not None:
            _close_round_question(state)
        # Wie lange das SPIEL auf sich warten liess — im Bericht getrennt von
        # der geplanten Wartezeit. Ein Timeout zaehlt mit (dort wurde am
        # laengsten gewartet), das Ergebnis steht dabei.
        if gate == GATE_RUN:
            result = "ok"
        elif timeout > 0 and time.time() - start_time >= timeout:
            result = "timeout"
        else:
            result = "abort"
        log_event(state, "color_wait", detail=step.name or f"{phase}[{step_num}]",
                  x=wc.pixel[0], y=wc.pixel[1],
                  extra=f"s={net_seconds(state, start_time, paused_before):.2f},result={result}")


def _color_loop(state: AutoClickerState, step: SequenceStep, wc, step_num: int,
                   total_steps: int, phase: str, debug: bool, timeout: float,
                   start_time: float, expected_name: str, wait_verb: str) -> str:
    """Der Rumpf von `_execute_wait_for_color` — ausgelagert nur wegen des `finally`."""
    # Das zuletzt aufgenommene Bild wird weitergereicht, statt jedes Mal neu
    # aufgenommen zu werden: sonst hinge die Anzeige an der Schleifenfrequenz.
    last_image, image = 0.0, None
    held = False
    while not state.stop_event.is_set():
        if state.skip_step_event.is_set():
            state.skip_step_event.clear()
            _step_status(debug, phase, step_num, total_steps, "Block übersprungen")
            return GATE_SKIP
        if state.skip_event.is_set():
            state.skip_event.clear()
            # SKIP überspringt das WARTEN, nicht den Schritt — der Klick folgt.
            _step_status(debug, phase, step_num, total_steps, "SKIP Farbwarten!")
            return GATE_RUN

        if not wait_while_paused(state, "Warte auf Farbe..."):
            break

        current_color, dist, condition_met = _measure_wait(state, wc)
        elapsed = time.time() - start_time
        timed_out = timeout > 0 and elapsed >= timeout
        verdict = _round_verdict(state, step, condition_met, timed_out)
        if verdict in (GATE_RUN, GATE_SKIP, GATE_STOP):
            return verdict
        released = held and verdict != GATE_HOLD
        held = verdict == GATE_HOLD
        # Die Klick-Runde lässt los („Stelle bleibt, weiter warten“): die
        # Zeitgrenze fängt neu an. Sie lief weiter, während der Nutzer
        # platzierte, und wäre sonst im selben Augenblick abgelaufen.
        start_time = time.time() if released else start_time
        tolerance = state.config.pixel_wait_tolerance
        if condition_met and verdict != GATE_HOLD:
            with state.lock:
                state.consecutive_timeouts = 0
            msg = "Farbe weg!" if wc.until_gone else "Farbe erkannt!"
            _step_status(debug, phase, step_num, total_steps, msg,
                         f"{msg} | " + color_comparison(wc.color, current_color, dist, tolerance))
            return GATE_RUN
        if current_color is not None:
            _step_status(debug, phase, step_num, total_steps,
                         f"Warte {wait_verb} {expected_name}... ({elapsed:.0f}s)",
                         f"Warte {wait_verb} ({elapsed:.0f}s) | "
                         + color_comparison(wc.color, current_color, dist, tolerance))

        # Zugleich das Lebenszeichen — `waiting_for()` schreibt mit. Die gemessene Farbe
        # gehört dazu: „wartet seit 40 s" beantwortet nicht, ob überhaupt etwas
        # Passendes in Sicht ist; Ist-Farbe und Abstand tun es. Das Bild
        # beantwortet die nächste Frage: was ist da statt dessen zu sehen?
        now = time.time()
        if now - last_image >= _LIVE_INTERVAL:
            last_image, image = now, pixel_crop(wc.pixel[0], wc.pixel[1])
        status.waiting_for(state, _color_wait_status(state, step, wc, current_color, dist,
                                               start_time, timeout, image))

        if timed_out and not held and not released:
            return _handle_color_wait_timeout(state, step, phase, step_num, total_steps, timeout)

        state.stop_event.wait(_check_interval(state))

    return GATE_STOP


def _check_interval(state: AutoClickerState) -> float:
    """Pause zwischen zwei Messungen — in der Klick-Runde kurz, denn dort sieht
    derselbe Durchgang auch nach Maus und Klick des Nutzers."""
    interval = state.config.pixel_check_interval
    return interval if state.color_gate is None else min(interval, 0.1)


def _measure_wait(state: AutoClickerState, wc) -> tuple:
    """(gemessene Farbe, Abstand, Bedingung erfüllt) am Prüf-Pixel — gelesen je
    Durchgang, denn die Klick-Runde kann den Punkt mitten im Warten versetzen."""
    img = take_screenshot((wc.pixel[0], wc.pixel[1], wc.pixel[0] + 1, wc.pixel[1] + 1))
    if not img:
        return None, None, False
    current_color = img.getpixel((0, 0))[:3]
    dist = color_distance(current_color, wc.color)
    color_present = dist <= state.config.pixel_wait_tolerance
    # until_gone=True → warte bis Farbe WEG; until_gone=False → warte bis Farbe DA
    return current_color, dist, (not color_present) if wc.until_gone else color_present


def _close_round_question(state: AutoClickerState) -> None:
    """Der Block wartet nicht mehr: ein Klick beantwortet ab jetzt nichts."""
    with state.lock:
        state.reclick_check = None
        state.reclick_answer = None
        state.reclick_phase = ""
        state.reclick_until = None


def _round_verdict(state: AutoClickerState, step: SequenceStep, met: bool,
                   timed_out: bool):
    """Was die Klick-Runde zum Warte-Punkt sagt — None ausserhalb der Runde.

    GATE_RUN/SKIP/STOP entscheiden den Schritt (der Nutzer hat die Stelle
    geklickt), GATE_HOLD heisst „weiter warten, Farbe und Zeitgrenze zählen
    nicht“, None „normal weiter“.
    """
    gate = state.color_gate
    if gate is None:
        return None
    return gate(state, step, met, timed_out)


def _color_wait_status(state: AutoClickerState, step: SequenceStep, wc,
                      current_color, dist, start_time: float, timeout: float,
                      image=None) -> dict:
    """Der Warte-Teilzustand für die Live-Ansicht (siehe `status.waiting_for`)."""
    return {
        "image": image,
        "kind": "color",
        "since": start_time,
        "until": (start_time + timeout) if timeout > 0 else None,
        "point": [wc.pixel[0], wc.pixel[1]],
        "target": list(wc.color),
        "actual": list(current_color) if current_color else None,
        "distance": round(dist, 1) if dist is not None else None,
        "tolerance": state.config.pixel_wait_tolerance,
        "until_gone": bool(wc.until_gone),
        "after_value": _timeout_consequence(state, step),
    }


def _timeout_consequence(state: AutoClickerState, step: SequenceStep) -> str:
    """Was nach dem Timeout passiert — dieselbe Kette wie `_handle_color_wait_timeout`.

    Steht in der Live-Ansicht neben dem Countdown: dass in 8 s Schluss ist, hilft
    nur zusammen mit der Antwort, ob dann der Schritt übersprungen oder die
    Sequenz gestoppt wird.
    """
    if step.else_config:
        what = ACTION_TEXT.get(step.else_config.action, step.else_config.action)
        return f"ELSE: {what}"
    return TIMEOUT_TEXT.get(state.config.pixel_timeout_action,
                            TIMEOUT_TEXT[TIMEOUT_STOP])


def _gate_after_else(state: AutoClickerState, step: SequenceStep, phase: str,
                    step_num: int, total_steps: int) -> str:
    """Führt die else-Aktion aus und übersetzt ihr Ergebnis in ein Gate.

    else ist laut Hilfe ein *stattdessen*: skip/Klick/Taste erledigen den Schritt,
    sein eigener Klick entfällt (GATE_SKIP). restart/skip_cycle brechen ab (GATE_STOP).
    """
    if execute_else_action(state, step, phase, step_num, total_steps):
        return GATE_SKIP
    return GATE_STOP


def _check_color_once(state: AutoClickerState, step: SequenceStep,
                      step_num: int, total_steps: int, phase: str) -> str:
    """Einmalige Farbprüfung (WaitCondition.check_only).

    Trifft sie zu, darf der Schritt klicken (GATE_RUN). Trifft sie nicht zu, entscheidet
    else_config - ohne else_config wird nur DIESER Schritt übersprungen (GATE_SKIP),
    die Phase läuft weiter.
    """
    debug = is_log_debug(state)
    wc = step.wait_condition
    tol = state.config.pixel_wait_tolerance

    img = take_screenshot((wc.pixel[0], wc.pixel[1], wc.pixel[0] + 1, wc.pixel[1] + 1))
    if img is None:
        print(col("\n[FEHLER] Screenshot für Farbprüfung fehlgeschlagen!", "red"))
        return GATE_STOP

    current = img.getpixel((0, 0))[:3]
    dist = color_distance(current, wc.color)
    fits = dist <= tol
    if wc.until_gone:
        fits = not fits

    comparison = color_comparison(wc.color, current, dist, tol)
    if fits:
        _step_status(debug, phase, step_num, total_steps, "Farbe passt",
                     f"Farbprüfung erfüllt | {comparison}")
        return GATE_RUN

    _step_status(debug, phase, step_num, total_steps, "Farbe passt nicht - übersprungen",
                 f"Farbprüfung NICHT erfüllt | {comparison}")
    if step.else_config is not None:
        return _gate_after_else(state, step, phase, step_num, total_steps)
    return GATE_SKIP


def _handle_color_wait_timeout(state: AutoClickerState, step: SequenceStep, phase: str,
                                step_num: int, total_steps: int, timeout: float) -> str:
    """Reagiert auf einen Pixel-Wait-Timeout: Notbremse → else_config → globale Timeout-Aktion.

    Gibt GATE_SKIP zurück, wenn die else-Aktion den Schritt erledigt hat (Sequenz läuft
    weiter), sonst GATE_STOP. GATE_RUN kommt hier nie vor: nach einem Timeout ist die
    Farb-Bedingung nicht erfüllt, der eigene Klick des Schritts also nicht gerechtfertigt.
    """
    with state.lock:
        state.timeouts += 1
        state.consecutive_timeouts += 1
        consec = state.consecutive_timeouts
    max_consec = state.config.pixel_max_consecutive_timeouts
    # Meldung an Trigger-Richtung anpassen: bei until_gone wartet der Schritt
    # darauf dass die Farbe VERSCHWINDET — "nicht erkannt" wäre dann irreführend.
    wc = step.wait_condition
    reason = "Farbe nicht verschwunden" if (wc and wc.until_gone) else "Farbe nicht erkannt"
    # Das diagnostisch wertvollste Ereignis ueberhaupt: WELCHER Schritt haengt.
    # Ohne diese Zeile stand im Log nur die Klick-Folge, und die Luecke dazwischen
    # musste man aus den Zeitstempeln erraten.
    log_event(state, "timeout", detail=step.name or f"{phase}[{step_num}]",
              x=wc.pixel[0] if wc else 0, y=wc.pixel[1] if wc else 0,
              extra=f"nach={timeout}s,in_folge={consec}")
    if max_consec > 0:
        status_line(col(f"\n[TIMEOUT] {reason} nach {timeout}s! ({consec}/{max_consec} in Folge)", "red"))
    else:
        status_line(col(f"\n[TIMEOUT] {reason} nach {timeout}s!", "red"))

    # Notbremse: Zu viele aufeinanderfolgende Timeouts
    if max_consec > 0 and consec >= max_consec:
        consec_action = state.config.pixel_consecutive_action
        if consec_action == CONSEC_EXIT:
            print(col(f"\n[NOTBREMSE] {consec}x Timeout in Folge → Python-Prozess wird beendet!", "red"))
            print(col("[NOTBREMSE] Programm muss manuell neu gestartet werden.", "red"), flush=True)
            time.sleep(1)  # Kurz warten damit Ausgabe sichtbar
            os._exit(1)
        elif consec_action == CONSEC_QUIT:
            print(col(f"\n[NOTBREMSE] {consec}x Timeout in Folge → Programm wird beendet!", "red"))
            state.stop_event.set()
            state.quit_event.set()
        else:
            print(col(f"\n[NOTBREMSE] {consec}x Timeout in Folge → Stoppe Sequenz!", "red"))
            state.stop_event.set()
        return GATE_STOP

    if step.else_config:
        print()  # Newline nach TIMEOUT-Zeile (end="" oben)
        return _gate_after_else(state, step, phase, step_num, total_steps)

    # Kein else definiert → globale Config-Option auswerten
    timeout_action = state.config.pixel_timeout_action
    if timeout_action == TIMEOUT_SKIP_CYCLE:
        print(col(" → Zyklus wird übersprungen", "yellow"))
        state.skip_cycle_event.set()
    elif timeout_action == TIMEOUT_RESTART:
        print(col(" → Sequenz wird neu gestartet (inkl. INIT)", "yellow"))
        state.restart_event.set()
    else:
        print(col(" → Stoppe.", "red"))
        state.stop_event.set()
    return GATE_STOP


# =============================================================================
# KLICK STEP
# =============================================================================

def _execute_click(state: AutoClickerState, step: SequenceStep,
                   step_num: int, total_steps: int, phase: str) -> bool:
    """Führt den eigentlichen Klick aus."""
    if step.point_id is None:
        print(warn("Klick ohne Punkt wird übersprungen."))
        return True
    # Die Klick-Runde prüft hier, ob die Stelle noch stimmt — und wartet,
    # wenn nicht, auf den Klick des Nutzers. Ausserhalb der Runde ist das None.
    gate = state.click_gate
    if gate is not None:
        verdict = gate(state, step)
        if verdict in ("stop", "done"):
            return verdict == "done"
    debug = is_log_debug(state)
    clicks = state.config.click_per_point
    for _ in range(clicks):
        if state.stop_event.is_set():
            return False

        if check_failsafe(state):
            print(col("\n[FAILSAFE] Stoppe...", "red"))
            state.stop_event.set()
            return False

        if not safe_click(state, step.x, step.y, label=step.name or "step"):
            return False

        with state.lock:
            total_now = state.total_clicks

        name = step.name or "Punkt"
        # In Detail-Stufe steht Name und Ziel schon in der Kopfzeile darüber - die
        # Ergebnis-Zeile trägt dann nur noch bei, DASS geklickt wurde, und den Zähler.
        if is_detail_debug(state):
            result = f"geklickt | Gesamt: {total_now}"
        else:
            result = f"Klick auf '{name}' ({step.x}, {step.y}) | Gesamt: {total_now}"
        _step_status(debug, phase, step_num, total_steps,
                     f"Klick '{name}' ({step.x},{step.y}) | Gesamt: {total_now}",
                     result)

        if state.stop_event.is_set():
            return False

    if state.after_click is not None:
        state.after_click(state, step)
    return True


# =============================================================================
# SCREENSHOT STEP
# =============================================================================

def _execute_screenshot_step(state: AutoClickerState, step: SequenceStep,
                              step_num: int, total_steps: int, phase: str) -> bool:
    """Führt einen Screenshot-Schritt aus: macht ein Bild und speichert es.

    Die drei Meldungen bleiben bewusst **stehen** (eigene Zeile statt Status-Zeile):
    welcher Dateiname geschrieben wurde, will man später noch lesen können. Sie
    räumen die laufende Status-Zeile aber vorher ab — ohne das schriebe die neue Zeile
    nur über deren Anfang und liesse den Rest daneben stehen.
    """
    if not PILLOW_AVAILABLE:
        clear_line()
        print(col(f"[{phase}] Schritt {step_num}/{total_steps} | SCREENSHOT übersprungen (Pillow fehlt)", "yellow"))
        return True

    region = step.screenshot_region  # (x1,y1,x2,y2) oder None
    img = take_screenshot(region)
    if img is None:
        clear_line()
        print(col(f"[{phase}] Schritt {step_num}/{total_steps} | SCREENSHOT fehlgeschlagen", "red"))
        return True  # Nicht als Fehler werten, Sequenz läuft weiter

    with state.lock:
        if not state.session_screenshots_dir:
            # Session-Start-Datum verwenden (nicht aktuelles), damit über Mitternacht
            # alle Screenshots einer Session im selben Ordner landen
            session_dt = datetime.fromtimestamp(state.start_time) if state.start_time else datetime.now()
            session_ts = session_dt.strftime("%Y-%m-%d")
            state.session_screenshots_dir = Path(SCREENSHOTS_DIR) / session_ts
        screenshots_dir = state.session_screenshots_dir
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
    filename = f"seq_{timestamp}.png"
    path = screenshots_dir / filename
    try:
        screenshots_dir.mkdir(parents=True, exist_ok=True)
        img.save(path)
    except (OSError, ValueError) as e:
        # Ein voller Datentraeger beendete hier den ganzen Lauf mit Fehler —
        # fuer ein Bild, das nur nebenbei entsteht. Gemeldet, nicht gerissen.
        clear_line()
        print(col(f"[{phase}] Schritt {step_num}/{total_steps} | SCREENSHOT nicht "
                  f"gespeichert: {e}", "red"))
        return True

    region_str = f"({region[0]},{region[1]})→({region[2]},{region[3]})" if region else "Vollbild"
    clear_line()
    print(col(f"[{phase}] Schritt {step_num}/{total_steps} | SCREENSHOT {region_str} → {filename}", _phase_color(phase)))
    return True


# =============================================================================
# TOP-LEVEL STEP-DISPATCHER
# =============================================================================

# Scan-Felder in derselben Reihenfolge, in der der Dispatcher sie abfragt, mit
# der Beschriftung fuer die Meldung. Eine neue Scan-Art gehoert hier ebenfalls
# hinein — sonst faellt sie ohne Konfiguration wieder bis zum Klick durch.
_SCAN_FIELDS = (
    ("boss_watcher", "BOSS-WATCHER"),
    ("boss_scan", "BOSS-SCAN"),
    ("icon_scan", "ICON-SCAN"),
    ("item_scan", "ITEM-SCAN"),
)


def _missing_scan(state: AutoClickerState, step: SequenceStep) -> "str | None":
    """Der Boss-/Icon-Scan, auf den der Block zeigt und den es nicht gibt — sonst None."""
    with state.lock:
        if step.boss_scan and step.boss_scan not in state.boss_scans:
            return f"Boss-Scan '{step.boss_scan}'"
        if step.icon_scan and step.icon_scan not in state.icon_scans:
            return f"Icon-Scan '{step.icon_scan}'"
    return None


def _scan_without_name(step: SequenceStep) -> "str | None":
    """Beschriftung der Scan-Art, wenn deren Name gesetzt aber leer ist."""
    for field, caption in _SCAN_FIELDS:
        value = getattr(step, field, None)
        if value is not None and not str(value).strip():
            return caption
    return None


def _scan_handler(step: SequenceStep):
    """Der Handler eines Scan-Blocks, oder None fuer alle anderen Typen."""
    if step.boss_watcher:
        return _execute_boss_watcher_step
    if step.boss_scan:
        return _execute_boss_scan_step
    if step.icon_scan:
        return _execute_icon_scan_step
    if step.item_scan:
        return _execute_item_scan_step
    return None


def _with_mouse_return(state: AutoClickerState, handler, step: SequenceStep,
                       step_num: int, total_steps: int, phase: str) -> bool:
    """Fuehrt einen Scan-Block aus und setzt die Maus danach ab (`scan_mouse_after`).

    Ein Scan klickt, was er findet — der Zeiger bleibt dann auf dem letzten
    Treffer stehen, und das Spiel zeigt dort dessen Infotext. Der liegt
    womoeglich genau ueber dem Ziel des naechsten Blocks, und dessen
    Farb-Trigger sieht dann den Infotext statt der erwarteten Farbe.

    Die Stelle wird VOR dem Block gemerkt, also vor dessen Wartezeit: dort
    steht der Zeiger nach dem vorigen Klick, und das ist die Stelle, an der
    er vor dem Scan niemanden gestoert hat.
    """
    # OB schaltet der Block (`mouse_return`), WOHIN die Einstellung.
    if not step.mouse_return:
        return handler(state, step, step_num, total_steps, phase)
    mode = state.config.scan_mouse_after
    try:
        before = get_cursor_pos()
    except PlatformError:
        before = None
    try:
        return handler(state, step, step_num, total_steps, phase)
    finally:
        _mouse_after_scan(state, mode, before)


def _mouse_after_scan(state: AutoClickerState, mode: str, before) -> None:
    """Setzt den Zeiger nach einem Scan ab — aber nie gegen den Nutzer.

    Nach einem Stopp oder in der Pause hat womoeglich schon die Hand die Maus;
    sie dann wegzuziehen waere genau der Griff, den man vom Autoclicker nicht
    erwartet. Und die Maus wird nur BEWEGT, nie geklickt — Fokus-Pruefung und
    Humanize, die `safe_click` buendelt, gelten einem Klick.
    """
    if state.stop_event.is_set() or state.pause_event.is_set():
        return
    target = None
    if mode == SCAN_MOUSE_PARK:
        park = state.config.scan_park_mouse
        if isinstance(park, (list, tuple)) and len(park) == 2:
            target = (int(park[0]), int(park[1]))
    if target is None:
        target = before
    if target is None:
        return
    # Unter `input_lock`, wie das Parken vor dem Scan (`_park_once`): sonst
    # zöge das Absetzen den Zeiger mitten aus dem Klick des Async-Boss-Threads.
    # Danach noch einmal gefragt — während des Wartens kann gestoppt oder
    # pausiert worden sein.
    with state.input_lock:
        if state.stop_event.is_set() or state.pause_event.is_set():
            return
        set_cursor_pos(target[0], target[1])


def _block_skip(state: AutoClickerState, phase: str, step_num: int,
                total_steps: int) -> bool:
    """Konsumiert den echten Block-Skip und meldet ihn eindeutig."""
    if not state.skip_step_event.is_set():
        return False
    state.skip_step_event.clear()
    _step_status(is_log_debug(state), phase, step_num, total_steps,
                 "Block übersprungen", "BLOCK ÜBERSPRUNGEN")
    return True


def execute_step(state: AutoClickerState, step: SequenceStep, step_num: int,
                 total_steps: int, phase: str) -> bool:
    """Führt einen einzelnen Schritt aus: Erst warten/prüfen, DANN klicken.

    Ein Block-Skip (CTRL+ALT+K bzw. „Block überspringen" im Studio) kann zu
    jeder Zeit kommen — auch mitten in `safe_click`, während der Humanize-
    Pause oder beim Warten auf das Spielfenster. Dort bricht `_input_allowed`
    ab, und die Aktion meldet `False` wie bei einem Stopp. Als Stopp
    gelesen hiesse das: der Rest des Durchgangs faellt weg, und weil das
    Event dabei gesetzt blieb, verschluckte `_block_skip` beim NAECHSTEN
    Durchgang dessen ersten Block. Ein `False`, hinter dem der Skip steht,
    heisst deshalb hier: dieser Block ist uebersprungen, weiter mit dem
    naechsten.
    """
    state.run_step = step
    try:
        result = _dispatch_step(state, step, step_num, total_steps, phase)
    finally:
        state.run_step = None
    if result is False and _block_skip(state, phase, step_num, total_steps):
        return True
    return result


def _dispatch_step(state: AutoClickerState, step: SequenceStep, step_num: int,
                   total_steps: int, phase: str) -> bool:
    """Der Rumpf von `execute_step`: ankündigen, Gate, dann der Schritt seines Typs.

    Stufen: `_announce_step` (Laufstatus, Debug, Zeiger) → `step_gate` →
    `_special_step` (Screenshot, unfertiger Scan, Scan) oder `_action_step`
    (warten, dann Klick/Taste/nur warten).
    """
    if _block_skip(state, phase, step_num, total_steps):
        return True
    if check_failsafe(state):
        print(col("\n[FAILSAFE] Maus in Ecke erkannt! Stoppe...", "red"))
        state.stop_event.set()
        return False
    _announce_step(state, step, phase, step_num, total_steps)

    # Manueller Modus: Ziel zeigen und auf Bestätigung warten. GATE_SKIP behandelt den
    # Schritt wie erledigt, damit die Sequenz normal weiterläuft.
    gate = step_gate(state, step, phase, step_num, total_steps)
    if gate == GATE_SKIP:
        return True
    if gate != GATE_RUN:
        return False

    special = _special_step(state, step, phase, step_num, total_steps)
    if special is not None:
        return special
    return _action_step(state, step, phase, step_num, total_steps)


def _announce_step(state: AutoClickerState, step: SequenceStep, phase: str,
                   step_num: int, total_steps: int) -> None:
    """Laufstatus, Debug-Zeile und (Stufe 2) Zeiger für den Block, der jetzt dran ist."""
    # Laufstatus für das Sequenz-Studio. Gedrosselt (kein `immediately`): die Phasen-
    # und Zykluswechsel im Worker schreiben immer, ein einzelner Block darf
    # ausgelassen werden. `describe_step` statt eines Typ-Kürzels, weil es hier
    # schon steht und mehr sagt — "Item-Scan 'Beutel' (all)" gegen "ITEM-SCAN".
    # `waiting: None` gehört dazu: der neue Block wartet noch auf nichts, und der
    # Warte-Kasten des vorherigen darf nicht darüber stehenbleiben.
    # `block_set_type` ist der Schlüssel, nicht die Farbe: die Zuordnung Typ→Farbe ist
    # Anzeige und gehört ins Studio (`BLOCK_COLORS`). Hier steht nur, WAS läuft.
    status.write_status(state, {"block": step_num, "blocks": total_steps,
                            "block_label": describe_step(step),
                            "block_title": step.name or "",
                            "block_set_type": block_type(step),
                            "block_since": time.time(), "waiting": None})

    # Ankündigung nur in Stufe 1 allein - die Detail-Kopfzeile darunter sagt dasselbe,
    # nur vollständiger. Beides wäre die Doppelung, die vorher jeden Schritt aufblähte.
    if is_log_debug(state) and not is_detail_debug(state):
        print(dbg(f"Step {step_num}: {step_label(step)}, x={step.x}, y={step.y}"))

    # Stufe 2: ausschreiben was kommt + Zeiger hinsetzen (blockiert nicht).
    print_step_detail(state, step, phase, step_num, total_steps)


def _special_step(state: AutoClickerState, step: SequenceStep, phase: str,
                  step_num: int, total_steps: int) -> Optional[bool]:
    """Screenshot, unfertiger Scan oder Scan — sein Ergebnis; None für Aktions-Schritte."""
    if step.screenshot_only:
        return _execute_screenshot_step(state, step, step_num, total_steps, phase)

    # Ein Scan-Feld, das gesetzt aber leer ist ("" statt None), meint einen Block,
    # dessen Konfiguration noch fehlt — im Editor angelegt, um die Stelle im Ablauf
    # zu markieren. Alle Scan-Zweige unten fragen per Truthiness ab, ein "" faellt
    # also durch bis zum Klick: der Schritt wuerde auf seine Koordinate klicken, und
    # die ist bei einem Scan-Block (0, 0) — die Bildschirmecke. Deshalb hier raus,
    # mit Ansage. Dieselbe Haltung wie bei einer toten `point_id`: ein Schritt, der
    # stehenbleibt, ist besser als einer, der irgendwohin klickt.
    unfinished = _scan_without_name(step)
    if unfinished is not None:
        print(warn(f"[{phase}] Schritt {step_num}/{total_steps} übersprungen: "
                   f"{unfinished} ohne Konfiguration"))
        print(hint("       Im Sequenz-Editor oder -Studio eine Konfiguration "
                   "auswählen (angelegt mit CTRL+ALT+N)."))
        return True

    # Ein Boss-/Icon-Scan, den es nicht (mehr) gibt — im Studio gelöscht, Datei
    # weg —, ist ein Fehler der Einrichtung, keine nicht erfüllte Bedingung. Als
    # „nichts erkannt“ gelesen feuerte das ELSE (etwa ein Klick). Deshalb wie bei
    # einem fehlenden Punkt: überspringen und melden, ohne ELSE.
    missing = _missing_scan(state, step)
    if missing is not None:
        print(warn(f"[{phase}] Schritt {step_num}/{total_steps} übersprungen: "
                   f"{missing} gibt es nicht (mehr)"))
        return True

    scan = _scan_handler(step)
    if scan is not None:
        return _with_mouse_return(state, scan, step, step_num, total_steps, phase)
    return None


def _action_step(state: AutoClickerState, step: SequenceStep, phase: str,
                 step_num: int, total_steps: int) -> bool:
    """Klick, Taste, reines Warten: erst warten, dann die Aktion.

    Sie unterscheiden sich NUR in der Aktion am Ende — gewartet wird davor für
    alle gleich, an genau einer Stelle. Vorher hatte die Taste ihre eigene
    Wartezeit-Behandlung und wurde VOR der Farb-Bedingung abgefertigt: ein
    Farb-Trigger an einem Tasten-Schritt wurde dadurch stillschweigend
    ignoriert (und mit ihm dessen else-Aktion).
    """
    waited = _wait_before_action(state, step, phase, step_num, total_steps)
    if waited == GATE_SKIP:
        return True   # else-Aktion lief bzw. Prüfung nicht erfüllt — keine eigene Aktion
    if waited != GATE_RUN:
        return False

    if state.stop_event.is_set():
        return False
    if _block_skip(state, phase, step_num, total_steps):
        return True

    if step.wait_only:
        # Reines Warten hat keine Wirkung, die man nachpruefen koennte.
        _step_status(is_log_debug(state), phase, step_num, total_steps,
                     "Warten beendet (kein Klick)")
        return True

    # `is not None`, wie `block_type()`: eine leere Taste (`""`, aus einer von
    # Hand geschriebenen Datei) bleibt ein Tasten-Block. Per Truthiness fiel sie
    # bis zum Klick durch — auf (0, 0), denn eine Stelle hat ein Tasten-Block
    # nicht. `send_key("")` meldet „Unbekannte Taste", und der Lauf geht weiter.
    action = _execute_key if step.key_press is not None else _execute_click
    return _with_verification(state, step, step_num, total_steps, phase, action)


def _wait_before_action(state: AutoClickerState, step: SequenceStep, phase: str,
                        step_num: int, total_steps: int) -> str:
    """Farb-Bedingung oder Wartezeit vor der Aktion: GATE_RUN, GATE_SKIP oder GATE_STOP."""
    if step.wait_condition:
        return _execute_wait_for_color(state, step, step_num, total_steps, phase)
    actual_delay = 0.0 if skip_waits(state) else step.get_actual_delay()
    # Die Klick-Runde wartet selbst (gleich in `click_gate`): während der
    # Wartezeit darf man die Stelle schon anpassen.
    if state.wait_gate is not None and state.wait_gate(state, step, actual_delay):
        return GATE_RUN
    if actual_delay > 0 and not wait_with_pause_skip(
            state, actual_delay, phase, step_num, total_steps,
            _wait_text(step), point=_live_target(step), label=step.name):
        return GATE_STOP
    return GATE_RUN


# =============================================================================
# NACHPRUEFUNG ("hat die Aktion gewirkt?")
# =============================================================================

def _effect_occurred(state: AutoClickerState, vc, timeout: float) -> tuple[bool, str]:
    """Wartet bis `timeout`, ob die Nachpruef-Bedingung eintritt.

    Gibt `(erfuellt, beschreibung)` zurueck. Abbruch ueber stop_event wird als
    "nicht erfuellt" gemeldet — der Aufrufer prueft stop_event ohnehin selbst.
    """
    tol = state.config.pixel_wait_tolerance
    interval_value = max(0.05, state.config.verify_interval)
    end = time.time() + max(0.0, timeout)
    last_one = "kein Screenshot"
    while True:
        if state.skip_step_event.is_set():
            return False, last_one
        img = take_screenshot((vc.pixel[0], vc.pixel[1], vc.pixel[0] + 1, vc.pixel[1] + 1))
        if img is not None:
            current = img.getpixel((0, 0))[:3]
            dist = color_distance(current, vc.color)
            fits = dist <= tol
            if vc.until_gone:
                fits = not fits
            last_one = color_comparison(vc.color, current, dist, tol)
            if fits:
                return True, last_one
        if time.time() >= end or state.stop_event.is_set():
            return False, last_one
        if state.stop_event.wait(interval_value):
            return False, last_one


def _with_verification(state: AutoClickerState, step: SequenceStep, step_num: int,
                      total_steps: int, phase: str, action) -> bool:
    """Fuehrt `action` aus und prueft danach, ob sie gewirkt hat.

    Ohne `verify_condition` laeuft die Aktion und fertig — der Normalfall, ohne
    Screenshot. Mit Bedingung wird sie bis zu `verify_retries` mal WIEDERHOLT: der
    haeufigste Grund fuer einen wirkungslosen Klick ist voruebergehend.

    Bleibt die Wirkung aus, entscheidet `else_config`; ohne else gilt der Schritt
    als erledigt — eine ausgebliebene Wirkung ist ein Hinweis, kein Abbruchgrund.
    """
    vc = step.verify_condition
    # `unresolved`: der Punkt der Nachpruefung fehlt — `resolve()` hat es gemeldet.
    # Geprueft wird dann nicht, geloescht auch nicht.
    if vc is None or vc.unresolved:
        return action(state, step, step_num, total_steps, phase)

    debug = is_log_debug(state)
    attempts = max(0, state.config.verify_retries) + 1
    timeout = state.config.verify_timeout

    for attempt_nr in range(1, attempts + 1):
        if _block_skip(state, phase, step_num, total_steps):
            return True
        if not action(state, step, step_num, total_steps, phase):
            return False
        if state.stop_event.is_set():
            return False

        fulfilled, comparison = _effect_occurred(state, vc, timeout)
        if _block_skip(state, phase, step_num, total_steps):
            return True
        if fulfilled:
            _step_status(debug, phase, step_num, total_steps, "Wirkung bestaetigt",
                         f"Nachpruefung erfuellt | {comparison}")
            log_event(state, "verify_ok", detail=step.name or "step",
                      x=vc.pixel[0], y=vc.pixel[1], extra=f"versuch={attempt_nr}")
            return True

        if state.stop_event.is_set():
            return False
        log_event(state, "verify_miss", detail=step.name or "step",
                  x=vc.pixel[0], y=vc.pixel[1],
                  extra=f"versuch={attempt_nr}/{attempts}")
        if attempt_nr < attempts:
            _step_status(debug, phase, step_num, total_steps,
                         f"keine Wirkung - wiederhole ({attempt_nr}/{attempts - 1})",
                         f"Nachpruefung nicht erfuellt | {comparison} - Wiederholung {attempt_nr}")

    _step_status(debug, phase, step_num, total_steps,
                 "keine Wirkung - aufgegeben",
                 f"Nachpruefung nach {attempts} Versuch(en) nicht erfuellt")
    if step.else_config is not None:
        return _gate_after_else(state, step, phase, step_num, total_steps) != GATE_STOP
    return True


def _live_target(step: SequenceStep):
    """`(x, y, Farbe)` des Punkts, den der Schritt nach dem Warten klickt — oder `None`.

    Die Live-Ansicht zeigt beim Farb-Warten einen Ausschnitt um die Stelle;
    bei einer reinen Wartezeit fehlte er, obwohl die Frage dieselbe ist: steht
    da, wo gleich geklickt wird, das Richtige? Eine Taste hat keine Stelle, ein
    Punkt ins Leere (`unresolved`) auch nicht — dort gibt es kein Bild statt
    eines von (0, 0).
    """
    if step.key_press or step.point_id is None or step.unresolved:
        return None
    return step.x, step.y, step.recorded_color


def _wait_text(step: SequenceStep) -> str:
    """Beschriftung der Wartezeit-Anzeige, passend zur Aktion die danach kommt."""
    if step.key_press:
        return f"Taste '{step.key_press}' in"
    if step.wait_only:
        return "Warten"
    return "Klicke in"
