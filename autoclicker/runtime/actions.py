"""
Aktions-Wrapper für den Worker-Thread.

Alle Klicks und Tastendrücke aus dem Worker laufen über safe_click/safe_key —
die bündeln Window-Fokus-Check, Humanization und Session-Logging. Niemals
direkt send_click/send_key aus winapi.py aufrufen, sonst werden diese
Querschnitts-Aspekte umgangen.

Ausserdem hier: das Status-Output-Helper, die Wait-Mit-Pause-Skip-Schleife
und die generische else_config-Aktion (Fallback bei Trigger-Miss).
"""

import random
import time
from typing import Optional

from ..models import (
    AutoClickerState, SequenceStep,
    ELSE_SKIP, ELSE_SKIP_CYCLE, ELSE_RESTART, ELSE_CLICK, ELSE_KEY,
)
from ..imaging import take_screenshot, color_distance
from ..session_log import log_event
from ..utils import status_line, col, dbg, info
from ..winapi import (
    send_click, send_key,
    is_target_window_active, get_foreground_window_title,
)
from . import status
from .debug import is_log_debug


# =============================================================================
# PAUSE
# =============================================================================

def wait_while_paused(state: AutoClickerState, message: str) -> bool:
    """Wartet, solange pausiert ist. False = gestoppt.

    Lag in `utils/io.py` und hatte dort zwei Fehler, die man nur von hier aus
    beheben kann: sie schlief mit `time.sleep`, also griff ein Stopp waehrend
    der Pause bis zu `timing_pause_interval` verspaetet — und sie schrieb kein
    Lebenszeichen. Der Laufstatus altert waehrend einer Pause, und nach fuenf
    Sekunden erklaerte das Studio den Lauf fuer abgestuerzt („KEIN
    HAUPTPROZESS"), waehrend er nur auf CTRL+ALT+G wartete. Die Pause stand
    ausserdem nirgends in der Live-Ansicht.

    Geschrieben wird als Warte-Zustand (`kind: pause`) UEBER dem, worauf der
    Block gerade wartet, und danach genau dieser Zustand wieder — sonst bliebe
    nach einer Pause mitten in einem Farb-Warten die Pause stehen oder das
    Farb-Warten waere weg.
    """
    skip_step = state.skip_step_event

    def paused() -> bool:
        return (state.pause_event.is_set() and not state.stop_event.is_set()
                and not skip_step.is_set())

    if not paused():
        return not state.stop_event.is_set()
    pause_interval = state.config.timing_pause_interval
    underneath = status.current_waiting()
    began = time.time()
    try:
        while paused():
            status_line(f"{col('[PAUSE]', 'yellow')} {message} | "
                        f"Fortsetzen: {col('CTRL+ALT+G', 'yellow')}")
            status.waiting_for(state, {"kind": "pause", "since": began, "until": None,
                                       "text": f"Pausiert — {message}"})
            if state.stop_event.wait(pause_interval):
                break
    finally:
        # Sofort, nicht gedrosselt: die Pause hat eben erst geschrieben, und
        # ein gedrosselter Aufruf liesse sie in der Datei stehen.
        status.waiting_for(state, underneath, immediately=True)
        paused_for = time.time() - began
        with state.lock:
            state.paused_seconds += paused_for
        log_event(state, "pause", extra=f"s={paused_for:.2f}")
    return not state.stop_event.is_set()


def paused_total(state: AutoClickerState) -> float:
    """Bisherige Pausenzeit des Laufs — Differenzen davon sind die Pause in
    einem Zeitraum (`net_seconds`)."""
    with state.lock:
        return state.paused_seconds


def net_seconds(state: AutoClickerState, began: float, paused_before: float) -> float:
    """Wanduhr seit `began` ohne die Pause, die dazwischen lag."""
    return max(0.0, time.time() - began - (paused_total(state) - paused_before))


# =============================================================================
# WINDOW-FOKUS-CHECK
# =============================================================================

def _target_active(state: AutoClickerState) -> bool:
    """Fragt auch unmittelbar vor dem Drücken. Ein leeres Ziel gibt nie frei."""
    cfg = state.config
    if not cfg.window_focus_check:
        return True
    title = (cfg.window_focus_title or "").strip()
    if title and is_target_window_active(title):
        return True
    if not title or cfg.window_focus_action == "stop":
        current = get_foreground_window_title()
        reason = f"Ziel-Fenster '{title}' nicht aktiv" if title else "Kein Ziel-Fenster eingestellt"
        print(col(f"\n[FOKUS-CHECK] {reason} (aktuell: '{current}') - STOP!", "red"))
        state.stop_event.set()
        log_event(state, "focus_lost_stop", detail=current)
    return False


def _wait_for_target_window(state: AutoClickerState) -> bool:
    """Wartet bis das Ziel-Fenster den Fokus hat. Respektiert stop/pause.

    Returns:
        True wenn Fenster aktiv (oder Check deaktiviert) - Aktion darf weiterlaufen.
        False wenn gestoppt oder Fokus-Action=stop ausgelöst.
    """
    cfg = state.config
    if _target_active(state):
        return True
    if state.stop_event.is_set():
        return False

    # Pause-Modus: warten bis Fenster wieder aktiv
    log_event(state, "focus_lost_pause", detail=get_foreground_window_title())
    print(col(f"\n[FOKUS-CHECK] Ziel-Fenster '{cfg.window_focus_title}' nicht aktiv - pausiert bis Re-Fokus...", "yellow"))
    while not state.stop_event.is_set() and not state.skip_step_event.is_set():
        if _target_active(state):
            log_event(state, "focus_restored")
            print(col("[FOKUS-CHECK] Fenster wieder aktiv - weiter.", "green"))
            return True
        status.heartbeat(state)
        if state.stop_event.wait(cfg.timing_pause_interval):
            return False
    return False


# =============================================================================
# HUMANIZATION
# =============================================================================

def _humanize_delay(state: AutoClickerState) -> None:
    """Fügt einen zufälligen Mikro-Delay vor einer Aktion ein (wenn aktiviert)."""
    cfg = state.config
    if not cfg.humanize_enabled:
        return
    lo = cfg.humanize_micro_delay_min
    hi = cfg.humanize_micro_delay_max
    if hi <= 0 or hi < lo:
        return
    delay = random.uniform(lo, hi)
    if delay > 0:
        state.stop_event.wait(delay)


def _humanize_jitter(x: int, y: int, state: AutoClickerState) -> tuple[int, int]:
    """Fügt einem Klick-Punkt einen zufälligen Pixel-Offset hinzu."""
    cfg = state.config
    if not cfg.humanize_enabled or cfg.humanize_click_jitter <= 0:
        return x, y
    j = cfg.humanize_click_jitter
    return x + random.randint(-j, j), y + random.randint(-j, j)


def _humanize_check_break(state: AutoClickerState) -> None:
    """Prüft ob eine Humanize-Pause eingelegt werden sollte."""
    cfg = state.config
    if not cfg.humanize_enabled or cfg.humanize_break_interval_min <= 0:
        return
    interval_sec = cfg.humanize_break_interval_min * 60
    now = time.monotonic()
    # Read-modify-write auf humanize_last_break unter state.lock (zwei Threads
    # können safe_click/safe_key gleichzeitig erreichen).
    with state.lock:
        if state.humanize_last_break is None:
            state.humanize_last_break = now
            return
        if now - state.humanize_last_break < interval_sec:
            return
    dur_min = cfg.humanize_break_duration_min * 60
    dur_max = max(cfg.humanize_break_duration_max * 60, dur_min)
    if dur_max <= 0:
        return
    duration = random.uniform(dur_min, dur_max)
    print(col(f"\n[HUMANIZE] Pause für {duration/60:.1f} Minuten...", "cyan"))
    log_event(state, "humanize_break_start", extra=f"{duration:.0f}s")
    if state.stop_event.wait(duration):
        log_event(state, "humanize_break_interrupted")
        return
    with state.lock:
        state.humanize_last_break = time.monotonic()
    log_event(state, "humanize_break_end")
    print(col("[HUMANIZE] Pause beendet.", "cyan"))


# =============================================================================
# SAFE-WRAPPER (Pflicht-Eintrittspunkte für Klick/Key im Worker)
# =============================================================================

def _input_allowed(state: AutoClickerState, label: str) -> bool:
    """Stop, Pause und Fokus nach allen Wartezeiten erneut prüfen.

    Unter input_lock aufgerufen. Während der Fokus-Rückkehr kann erneut
    pausiert werden; erst der gleichzeitig freie Zustand erlaubt die Eingabe.
    """
    while not state.stop_event.is_set():
        if state.skip_step_event.is_set():
            return False
        if not wait_while_paused(state, label or "Eingabe pausiert"):
            return False
        if not _wait_for_target_window(state):
            return False
        if not state.pause_event.is_set():
            return not (state.stop_event.is_set() or state.skip_step_event.is_set())
    return False


def _click_limit_reached(state: AutoClickerState, *, sent: bool = False) -> bool:
    """Unter input_lock: vor dem Klick prüfen, nur angenommene Klicks zählen."""
    with state.lock:
        if sent:
            state.total_clicks += 1
        limit = state.config.click_max_total
        if limit is None or state.total_clicks < limit:
            return False
        state.stop_event.set()
    print(f"\n{info(f'Maximum von {limit} Klicks erreicht.')}")
    return True


def _send_guarded_click(state: AutoClickerState, x: int, y: int) -> Optional[bool]:
    """None bei abgebrochener Bewegung. Nach einer Pause neu positionieren."""
    refused = False

    def allowed() -> bool:
        nonlocal refused
        refused = input_refused(state) or state.pause_event.is_set() or not _target_active(state)
        return not refused

    sent = send_click(x, y, state.config.click_move_delay, state.config.click_post_delay, allowed)
    return None if refused else sent


def input_refused(state: AutoClickerState) -> bool:
    """Hat `safe_click`/`safe_key` die Eingabe VERWEIGERT (Stopp, Block-Skip)?

    Ein `False` von dort heisst zweierlei: verweigert — dann ist der Block
    nicht erledigt, und `execute_step` verbraucht den Skip —, oder vom System
    nicht angenommen (unbekannte Taste), dann laeuft die Sequenz weiter wie
    immer. Wer beides als „erledigt" meldet, laesst einen Block-Skip gesetzt,
    und der NAECHSTE Block wird verschluckt.
    """
    return state.stop_event.is_set() or state.skip_step_event.is_set()


def safe_click(state: AutoClickerState, x: int, y: int, label: str = "") -> bool:
    """Wrapper für send_click mit Window-Fokus-Check, Humanization und Logging.

    Returns:
        True bei Erfolg, False wenn Stop/Fokus-Abbruch.
    """
    # input_lock garantiert echte Mutual-Exclusion zwischen Sequenz-Worker und
    # dem asynchronen LLM-Boss-Thread: Fokus-Check, Humanize-Delays und der
    # SetCursorPos+SendInput-Block laufen atomar — kein interleaved Klick an
    # falscher Position mehr. input_lock NIEMALS unter state.lock nehmen
    # (Reihenfolge: input_lock zuerst, state.lock danach).
    with state.input_lock:
        if _click_limit_reached(state) or not _input_allowed(state, label):
            return False
        _humanize_check_break(state)
        if state.stop_event.is_set():
            return False
        _humanize_delay(state)
        while True:
            if not _input_allowed(state, label):
                return False
            jx, jy = _humanize_jitter(x, y, state)
            successful = _send_guarded_click(state, jx, jy)
            if successful is None:
                continue
            if not successful:
                return False
            _click_limit_reached(state, sent=True)
            break
    log_event(state, "click", detail=label, x=jx, y=jy)
    return True


def safe_key(state: AutoClickerState, key: str, label: str = "") -> bool:
    """Wrapper für send_key mit Window-Fokus-Check, Humanization und Logging."""
    # Siehe safe_click: input_lock sichert exklusiven Maus/Tastatur-Zugriff.
    with state.input_lock:
        if not _input_allowed(state, label):
            return False
        _humanize_check_break(state)
        if state.stop_event.is_set():
            return False
        _humanize_delay(state)
        if not _input_allowed(state, label):
            return False
        result = send_key(key)
    if not result:
        return False
    log_event(state, "key", detail=key, extra=label)
    return True


# =============================================================================
# STATUS-AUSGABE + PHASE-FARBEN
# =============================================================================

def _step_status(debug: bool, phase: str, step_num: int, total_steps: int,
                  msg: str, dbg_msg: str = None) -> None:
    """Gibt Schritt-Status aus: debug-print ODER überschreibbare Status-Zeile."""
    if debug:
        print(dbg(dbg_msg if dbg_msg is not None else msg))
    else:
        status_line(col(f"[{phase}] Schritt {step_num}/{total_steps} | {msg}",
                        _phase_color(phase)))


def _phase_color(phase: str) -> str:
    """Gibt die Farbe für eine Phase zurück."""
    p = phase.upper()
    if p.startswith("INIT"):
        return "green"
    if p.startswith("END"):
        return "cyan"
    return "magenta"


# =============================================================================
# WAIT-MIT-PAUSE-SKIP
# =============================================================================

# Kantenlänge des Live-Ausschnitts in Pixeln (ungerade, damit die Stelle genau
# in der Mitte liegt). 49×49 ist gross genug, um den Knopf drumherum zu erkennen,
# und klein genug, dass das PNG in eine Statusdatei passt: rund 3 KB.
_LIVE_RADIUS = 24
# Höchstens einmal pro Sekunde ein neues Bild — die Warteschleifen laufen
# schneller (`pixel_check_interval`), und der Ausschnitt ist das Einzige daran,
# das mehr als ein paar Byte kostet.
_LIVE_INTERVAL = 1.0


def live_view(x: int, y: int) -> tuple:
    """`(Data-URL, Farbe in der Mitte)` um eine Stelle — beides `None` ohne Bild.

    „RGB(30, 32, 34)" beantwortet nicht, WAS da zu sehen ist; der Ausschnitt tut
    es. Kostet einen BitBlt über 49×49 Pixel plus PNG-Kodierung; ohne Pillow kein
    Bild. Die Farbe kommt aus demselben Bild — ein zweiter Zugriff auf den
    Bildschirm für den einen Pixel in der Mitte wäre dieselbe Frage noch einmal.
    """
    img = take_screenshot((x - _LIVE_RADIUS, y - _LIVE_RADIUS,
                           x + _LIVE_RADIUS + 1, y + _LIVE_RADIUS + 1))
    if img is None:
        return None, None
    try:
        import base64
        from io import BytesIO
        center = tuple(int(v) for v in img.getpixel((_LIVE_RADIUS, _LIVE_RADIUS))[:3])
        buffer = BytesIO()
        img.save(buffer, format="PNG")
        return ("data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii"),
                center)
    except (OSError, ValueError, AttributeError, IndexError, TypeError):
        return None, None


def pixel_crop(x: int, y: int):
    """Nur der Ausschnitt aus `live_view()` als Data-URL — oder `None`."""
    return live_view(x, y)[0]


def _live_point(state: AutoClickerState, point) -> dict:
    """Der Punkt-Teil des Warte-Kastens: Bild, Soll- und Ist-Farbe.

    Dieselben Felder wie beim Farb-Warten (`_color_wait_status`), damit die
    Ansicht sie gleich zeichnet — nur ohne Urteil über den Ablauf: bei einer
    reinen Wartezeit entscheidet die Farbe nichts, sie sagt nur, ob das Ziel
    des Klicks gerade zu sehen ist.
    """
    x, y, target = point
    image, actual = live_view(x, y)
    distance = (round(color_distance(actual, target), 1)
                if actual is not None and target else None)
    return {"point": [int(x), int(y)], "target": list(target) if target else None,
            "actual": list(actual) if actual is not None else None,
            "distance": distance, "tolerance": state.config.pixel_wait_tolerance,
            "image": image}


def wait_with_pause_skip(state: AutoClickerState, seconds: float, phase: str, step_num: int,
                         total_steps: int, message: str, point=None, label: str = "") -> bool:
    """Wartet die angegebene Zeit, respektiert Pause und Skip. Gibt False zurück wenn gestoppt.

    `point` = `(x, y, Farbe)` der Stelle, die nach dem Warten dran ist. Dann
    zeigt die Live-Ansicht den Ausschnitt dort — wie beim Farb-Warten: auch bei
    einer reinen Wartezeit ist „was steht gerade da, wo gleich geklickt wird?"
    die Frage, mit der man hinsieht.
    """
    debug_active = is_log_debug(state)
    began, paused_before = time.time(), paused_total(state)
    try:
        return _wait_loop(state, seconds, debug_active, phase, step_num, total_steps,
                          message, point)
    finally:
        # Fertig gewartet — egal auf welchem der fünf Wege. Ohne das Abmelden
        # bliebe die Restzeit in der Live-Ansicht stehen und liefe ins Negative.
        status.waiting_for(state, None)
        # Die GEPLANTE Wartezeit, im Bericht getrennt vom Warten auf eine Farbe:
        # das eine hat man eingestellt, das andere hat das Spiel entschieden.
        # Gezaehlt wird, was wirklich gewartet wurde (ein SKIP kuerzt es), ohne
        # die Pause, die hineinfiel.
        log_event(state, "wait", detail=label or f"{phase}[{step_num}]",
                  extra=f"s={net_seconds(state, began, paused_before):.2f}")


def _wait_loop(state: AutoClickerState, seconds: float, debug_active: bool, phase: str,
               step_num: int, total_steps: int, message: str, point=None) -> bool:
    """Der Rumpf von `wait_with_pause_skip` — ausgelagert nur wegen des `finally`."""
    live = _LiveImage(state, point)
    remaining = seconds
    last_remaining = -1
    while remaining > 0:
        if state.stop_event.is_set():
            return False

        # Ein wartender Lauf ist kein toter Lauf — siehe status.heartbeat().
        # Hier zugleich das Lebenszeichen: `waiting_for()` schreibt mit.
        waiting = {"kind": "time", "text": message,
                   "since": time.time() - (seconds - remaining),
                   "until": time.time() + remaining,
                   "total": round(seconds, 2)}
        waiting.update(live.fields())
        status.waiting_for(state, waiting)

        interrupted = _wait_interrupted(state, debug_active, phase, step_num, total_steps, message)
        if interrupted is not None:
            return interrupted

        current_remaining = int(remaining)
        if current_remaining != last_remaining:
            _say(debug_active, phase, f"[{phase}] Schritt {step_num}/{total_steps} | "
                                      f"{message} ({round(remaining, 1):g}s)...")
            last_remaining = current_remaining

        wait_time = min(1.0, remaining)
        if state.stop_event.wait(wait_time):
            return False
        remaining -= wait_time

    return True


class _LiveImage:
    """Der Live-Ausschnitt um die Stelle, die nach dem Warten dran ist —
    höchstens einmal je `_LIVE_INTERVAL` neu aufgenommen."""

    def __init__(self, state: AutoClickerState, point):
        self.state, self.point = state, point
        self.taken, self.last = 0.0, {}

    def fields(self) -> dict:
        if self.point is None:
            return {}
        now = time.time()
        if now - self.taken >= _LIVE_INTERVAL:
            self.taken, self.last = now, _live_point(self.state, self.point)
        return self.last


def _wait_interrupted(state: AutoClickerState, debug_active: bool, phase: str,
                      step_num: int, total_steps: int, message: str) -> Optional[bool]:
    """CTRL+ALT+K, Block-Skip oder eine gestoppte Pause: True = Wartezeit vorbei,
    False = gestoppt, None = weiter warten."""
    if state.skip_event.is_set():
        state.skip_event.clear()
        _say(debug_active, phase, f"[{phase}] Schritt {step_num}/{total_steps} | SKIP!")
        return True
    # Der eigene Block-Skip bleibt gesetzt. Der Dispatcher konsumiert ihn
    # direkt nach dieser Schleife und beendet den Block VOR Klick/Taste.
    if state.skip_step_event.is_set():
        return True
    if not wait_while_paused(state, message):
        return False
    return None


def _say(debug_active: bool, phase: str, text: str) -> None:
    """Im Debug eine eigene Zeile, sonst die überschreibbare Status-Zeile."""
    line = col(text, _phase_color(phase))
    if debug_active:
        print(line)
    else:
        status_line(line)


# =============================================================================
# ELSE-AKTION (Fallback bei Trigger-Miss)
# =============================================================================

def execute_else_action(state: AutoClickerState, step: SequenceStep, phase: str,
                        step_num: int, total_steps: int) -> bool:
    """Führt die Else-Aktion eines Schritts aus. Gibt False zurück wenn abgebrochen.

    Teilt sich bewusst NICHT den Dispatcher mit Boss/Icon (_execute_detection_action):
    die Else-Verzögerung ist pause-/skip-aware (wait_with_pause_skip) statt eines
    einfachen stop_event.wait — anderes Verhalten, daher eigener Pfad.
    """
    ec = step.else_config
    if not ec:
        return True
    handler = _ELSE_ACTIONS.get(ec.action)
    if handler is None:
        return True
    return handler(state, step, ec, phase, step_num, total_steps, is_log_debug(state))


def _else_skip(state, step, ec, phase, step_num, total_steps, debug) -> bool:
    _step_status(debug, phase, step_num, total_steps, "ELSE: übersprungen")
    return True


def _else_click(state, step, ec, phase, step_num, total_steps, debug) -> bool:
    if not ec.has_click_target:
        # Kein Punkt gewählt, oder der Punkt fehlt (`resolve()` hat es gemeldet).
        # Ein Klick auf (0, 0) waere die Bildschirmecke — also wie `skip`.
        why = "Punkt fehlt" if ec.unresolved else "kein Punkt gewählt"
        _step_status(debug, phase, step_num, total_steps,
                     f"ELSE: Klick entfaellt — {why} (wie skip)")
        return True
    if ec.delay > 0 and not wait_with_pause_skip(state, ec.delay, phase, step_num, total_steps,
                                                 "ELSE: klicke in", point=(ec.x, ec.y, None),
                                                 label=step.name):
        return False
    if state.stop_event.is_set():
        return False

    name = ec.name or f"({ec.x},{ec.y})"
    if not safe_click(state, ec.x, ec.y, label=f"else:{name}"):
        return False
    _step_status(debug, phase, step_num, total_steps,
                 f"ELSE: Klick auf {name}!", f"ELSE: Klick auf '{name}' ({ec.x}, {ec.y})")
    return True


def _else_key(state, step, ec, phase, step_num, total_steps, debug) -> bool:
    if not ec.key:
        # Keine Taste gewählt — das Studio legt ELSE so an, bis man eine tippt.
        # `send_key(None)` warf `AttributeError`, und der ganze Lauf endete mit
        # einem Fehler. Dieselbe Haltung wie beim ELSE-Klick ohne Punkt: wie `skip`.
        _step_status(debug, phase, step_num, total_steps,
                     "ELSE: Taste entfaellt — keine Taste gewählt (wie skip)")
        return True
    if ec.delay > 0 and not wait_with_pause_skip(state, ec.delay, phase, step_num, total_steps,
                                                 "ELSE: Taste in", label=step.name):
        return False
    if state.stop_event.is_set():
        return False
    if safe_key(state, ec.key, label="else"):
        with state.lock:
            state.key_presses += 1
        _step_status(debug, phase, step_num, total_steps, f"ELSE: Taste '{ec.key}'!")
        return True
    return not input_refused(state)


def _else_restart(state, step, ec, phase, step_num, total_steps, debug) -> bool:
    _step_status(debug, phase, step_num, total_steps, "ELSE: Neustart!")
    state.restart_event.set()
    return False


def _else_skip_cycle(state, step, ec, phase, step_num, total_steps, debug) -> bool:
    _step_status(debug, phase, step_num, total_steps, "ELSE: Zyklus überspringen!")
    state.skip_cycle_event.set()
    return False


_ELSE_ACTIONS = {
    ELSE_SKIP: _else_skip,
    ELSE_CLICK: _else_click,
    ELSE_KEY: _else_key,
    ELSE_RESTART: _else_restart,
    ELSE_SKIP_CYCLE: _else_skip_cycle,
}
