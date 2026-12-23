"""Sicherungen der Laufzeit, die bis zum Umbau keine Prüfung hatten.

Aufgefallen bei der Gegenprobe nach dem Zerlegen von `runtime/`: an diesen
fünf Stellen konnte man die Sicherung entfernen, und die ganze Suite blieb
grün. Jede Prüfung hier wird auf der entschärften Fassung rot.
"""
import contextlib as _cl
import io as _io

from ._harness import check, section

import autoclicker.runtime.actions as _RA
import autoclicker.runtime.debug as _DBG
import autoclicker.runtime.item_scan as _RI
from autoclicker.models import (
    AutoClickerState as _ST, ClickPoint as _CP, ItemProfile as _IP, ItemScanConfig as _ISC,
    ItemSlot as _SLOT,
)


@_cl.contextmanager
def _patched(*stubs):
    saved = [(module, name, getattr(module, name)) for module, name, _ in stubs]
    for module, name, value in stubs:
        setattr(module, name, value)
    try:
        with _cl.redirect_stdout(_io.StringIO()):
            yield
    finally:
        for module, name, value in reversed(saved):
            setattr(module, name, value)


# =============================================================================
section("Wartezeit: CTRL+ALT+K beendet sie und wird verbraucht")
# =============================================================================
# Bliebe K gesetzt, übersprange es die NÄCHSTE Wartezeit gleich mit — ein
# Tastendruck, zwei übersprungene Blöcke.
_st = _ST()
_st.skip_event.set()
with _patched((_RA, "log_event", lambda *a, **k: None)):
    _done = _RA.wait_with_pause_skip(_st, 30, "LOOP", 1, 1, "warte")
check("die Wartezeit endet sofort und gilt als erledigt", _done is True)
check("und K ist danach verbraucht", not _st.skip_event.is_set())

# =============================================================================
section("Item-Scan: eine schon geklickte Kategorie")
# =============================================================================
# Eine Kategorie heisst „nimm nur das beste". Hat dieser Zyklus darin schon
# P2 geklickt, ist ein weiteres P2 nicht besser — es fällt weg wie ein P3.
_st = _ST()
_st.clicked_categories["Waffe"] = 2
_slot = _SLOT("S1", (0, 0, 10, 10), (5, 5))
_found = [(_slot, _IP("Bogen", [], category="Waffe", priority=2), 2),
          (_slot, _IP("Axt", [], category="Waffe", priority=1), 1)]
with _patched((_RI, "load_market_values", lambda path: {})):
    _left = _RI._filter_scan_results(_st, _found, "all", False)
check("gleich gut wie das schon Geklickte: fällt weg, nur das bessere bleibt",
      [item.name for _pos, item, _p in _left] == ["Axt"])
with _patched((_RI, "load_market_values", lambda path: {})):
    _left = _RI._filter_scan_results(_st, _found[:1], "all", False)
check("allein gefunden wird es nicht geklickt", _left == [])

# =============================================================================
section("Item-Klick: der Klick danach (Bestätigung)")
# =============================================================================
_st = _ST()
_st.config.scan_item_click_delay = 0
_clicks = []
_item = _IP("Bogen", [], confirm_delay=0)
_item.confirm_point = _CP(70, 80, "Ja", 3)
with _patched((_RI, "safe_click", lambda s, x, y, label="": _clicks.append((x, y, label)) or True),
              (_RI, "log_event", lambda *a, **k: None)):
    _ok = _RI._click_scan_result(_st, (5, 6), _item, 1, False)
check("erst das Item, dann die Bestätigung",
      _ok is True and [(x, y) for x, y, _l in _clicks] == [(5, 6), (70, 80)])
check("beide Klicks gezählt", _st.total_clicks == 2 and _st.items_found == 1)
_clicks.clear()
with _patched((_RI, "safe_click", lambda s, x, y, label="": _clicks.append((x, y)) or label.startswith("item")),
              (_RI, "log_event", lambda *a, **k: None)):
    _ok = _RI._click_scan_result(_ST(), (5, 6), _item, 1, False)
check("eine verweigerte Bestätigung bricht ab", _ok is False and len(_clicks) == 2)

# =============================================================================
section("Auto-Lernen: eine Vorlage, die nicht geschrieben werden kann")
# =============================================================================
# Das Item ist dann schon reserviert (im Scan sichtbar). Ohne Vorlage taugt
# es nichts — es muss wieder verschwinden, sonst steht ein Item ohne Bild im Scan.


class _Unwritable:
    def save(self, path):
        raise OSError("Platte voll")


_st = _ST()
_cfg = _ISC("inv", items=[_IP("Alt", [])])
_learned = _IP("Auto S1", [], template="auto_s1.png")
_cfg.items.append(_learned)
_st.active_item_scan = "inv"
_st.scan_items = {"Alt": _cfg.items[0], "Auto S1": _learned}
import tempfile as _tmp
from pathlib import Path as _Path
with _patched():
    _kept = _RI._store_learned_template(_st, _cfg, _learned, _Unwritable(),
                                        _Path(_tmp.mkdtemp(prefix="lernen_")))
check("das reservierte Item fällt wieder heraus",
      _kept is False and [it.name for it in _cfg.items] == ["Alt"])
check("auch aus der Arbeitsansicht der Konsole", "Auto S1" not in _st.scan_items)

# =============================================================================
section("Punkte-Durchgang: 'n' setzt und geht zum nächsten Punkt")
# =============================================================================
_st = _ST()
_st.points = [_CP(10, 10, "P1", 1), _CP(20, 20, "P2", 2)]
_visited, _keys = [], ["n", "q"]
import autoclicker.persistence as _PERS
with _patched((_DBG, "read_command", lambda *a, **k: _keys.pop(0) if _keys else "q"),
              (_DBG, "set_cursor_pos", lambda x, y: _visited.append((x, y))),
              (_DBG, "get_cursor_pos", lambda: (55, 66)),
              (_PERS, "save_points", lambda state: True)):
    _DBG.walk_points(_st)
check("nach 'n' steht der Zeiger auf dem nächsten Punkt",
      _visited == [(10, 10), (20, 20)] and (_st.points[0].x, _st.points[0].y) == (55, 66))

# =============================================================================
section("Klick-Block ohne Punkt: übersprungen statt Klick auf (0, 0)")
# =============================================================================
# Der Blanko-Block des Studios hat noch keine Stelle (`point_id=None`, x=y=0).
# Eine tote Referenz übersprang die Laufzeit längst — ein Block ganz OHNE
# Referenz lief dagegen durch und klickte die Bildschirmecke; mit Fail-Safe
# stoppte der Lauf danach mit „FAILSAFE", ohne dass jemand die Maus bewegt hat.
import autoclicker.runtime.steps as _RS
from autoclicker.models import (
    ElseConfig as _EC, Sequence as _SEQ, SequenceStep as _STEP, WaitCondition as _WC,
)


def _quiet_state() -> _ST:
    """Ein State, in dem nur das zählt, was der Test misst."""
    state = _ST()
    state.config.failsafe_enabled = False
    state.config.humanize_enabled = False
    state.config.window_focus_check = False
    state.config.scan_item_click_delay = 0
    state.config.scan_slot_delay = 0
    return state


def _run_step(step) -> tuple:
    """`(Ergebnis, Klicks, Tasten, Ausgabe)` eines Schritts — ohne echte Eingabe."""
    clicks, keys, out = [], [], _io.StringIO()
    with _patched((_RA, "send_click", lambda x, y, *a, **k: clicks.append((x, y)) or True),
                  (_RA, "send_key", lambda key: keys.append(key) or bool(key)),
                  (_RA, "log_event", lambda *a, **k: None),
                  (_RS, "take_screenshot", lambda region=None: None)):
        with _cl.redirect_stdout(out):
            done = _RS.execute_step(_quiet_state(), step, 1, 1, "LOOP")
    return done, clicks, keys, out.getvalue()


_done, _clicks, _keys, _out = _run_step(_STEP(x=0, y=0, delay_before=0.0))
check("der Blanko-Block klickt nicht", _clicks == [])
check("der Lauf geht mit dem nächsten Block weiter", _done is True)
check("und die Konsole sagt, was fehlt", "übersprungen" in _out and "keinen Punkt" in _out)
_done, _clicks, _keys, _out = _run_step(
    _STEP(delay_before=0.0, wait_condition=_WC(point_id=4, pixel=(9, 9), check_only=True)))
check("auch Farbe+Klick ohne eigenen Punkt wird übersprungen, bevor er prüft",
      _clicks == [] and _done is True and "keinen Punkt" in _out)
_done, _clicks, _keys, _out = _run_step(_STEP(x=10, y=20, point_id=1, delay_before=0.0))
check("mit Punkt wird geklickt wie immer", _clicks == [(10, 20)] and _done is True)
_done, _clicks, _keys, _out = _run_step(_STEP(key_press="a", delay_before=0.0))
check("eine Taste braucht keinen Punkt", _keys == ["a"] and _clicks == [])
_done, _clicks, _keys, _out = _run_step(_STEP(wait_only=True, delay_before=0.0))
check("reines Warten auch nicht — es wird nicht übersprungen",
      _done is True and "übersprungen" not in _out)
# Eine leere Taste (von Hand geschriebene Datei) bleibt ein Tasten-Block: per
# Truthiness fiel sie bis zum Klick durch — auf (0, 0).
_done, _clicks, _keys, _out = _run_step(_STEP(key_press="", delay_before=0.0))
check("eine leere Taste wird kein Klick", _clicks == [] and _keys == [""] and _done is True)

# Der Zeiger der Detail-Stufe und des manuellen Modus: ohne Punkt gibt es kein
# Ziel. Ein Scan-Block lieferte hier (0, 0) als „Klickpunkt" — der Zeiger sprang
# in die Ecke, und der nächste Fail-Safe-Blick hielt den Lauf an.
check("ein Block ohne Punkt hat kein Ziel für den Zeiger",
      _DBG.target_of(_STEP(x=0, y=0, delay_before=0.0)) is None)
check("ein Scan-Block auch nicht", _DBG.target_of(_STEP(item_scan="Inv")) is None)
check("mit Punkt zeigt er auf die Stelle",
      _DBG.target_of(_STEP(x=10, y=20, point_id=1))[:2] == (10, 20))


# =============================================================================
section("ELSE „Taste“ ohne gewählte Taste: wie skip, kein Absturz")
# =============================================================================
# Das Studio legt ELSE so an, bis man eine Taste tippt (wie den ELSE-Klick ohne
# Punkt). `send_key(None)` warf dann `AttributeError`, und der ganze Lauf endete.
_pressed = []
with _patched((_RA, "send_key", lambda key: _pressed.append(key) or True),
              (_RA, "log_event", lambda *a, **k: None)):
    _done = _RA.execute_else_action(
        _quiet_state(), _STEP(key_press="a", else_config=_EC(action="key")), "LOOP", 1, 1)
check("ohne Taste wird nichts gedrückt", _pressed == [])
check("und der Lauf geht weiter", _done is True)
with _patched((_RA, "send_key", lambda key: _pressed.append(key) or True),
              (_RA, "log_event", lambda *a, **k: None)):
    _RA.execute_else_action(
        _quiet_state(), _STEP(key_press="a", else_config=_EC(action="key", key="z")),
        "LOOP", 1, 1)
check("mit Taste wird sie gedrückt", _pressed == ["z"])

# =============================================================================
section("Item-Scan: Modus „best“ klickt EIN Item — auch mit Sofort-Klick")
# =============================================================================
# `scan_click_immediate` scannt und klickt Slot für Slot. Der Filter sah damit
# je Aufruf nur einen Slot, und „das beste von allen" wurde zu „eines je Slot".


class _SlotPicture:
    size = (10, 10)


_slots = [_SLOT(f"S{i}", (i * 20, 0, i * 20 + 10, 10), (i * 20 + 5, 5)) for i in range(3)]
_items = [_IP("Erz", [(1, 2, 3)], category="Erze", priority=3),
          _IP("Fisch", [(1, 2, 3)], category="Essen", priority=1),
          _IP("Holz", [(1, 2, 3)], category="Holz", priority=2)]
_in_slot = {slot.name: item for slot, item in zip(_slots, _items)}
_current = {}


def _fake_slot_image(slot, window_image, window_rect, debug):
    _current["slot"] = slot.name
    return _SlotPicture()


def _scan_clicks(mode: str, immediate: bool) -> list:
    state = _quiet_state()
    state.config.scan_click_immediate = immediate
    state.active_sequence = _SEQ("T")
    state.item_scans["Inv"] = _ISC("Inv", slots=list(_slots), items=list(_items),
                                   owner_sequence="T")
    clicks = []
    with _patched((_RA, "send_click", lambda x, y, *a, **k: clicks.append((x, y)) or True),
                  (_RA, "log_event", lambda *a, **k: None),
                  (_RI, "log_event", lambda *a, **k: None),
                  (_RI, "_park_mouse_for_scan", lambda pos: None),
                  (_RI, "take_screenshot", lambda region=None: None),
                  (_RI, "load_market_values", lambda path: {}),
                  (_RI, "_slot_image", _fake_slot_image),
                  (_RI, "_best_item",
                   lambda state, items, img, tol, debug: _in_slot[_current["slot"]])):
        _RS._item_scan_step(state, _STEP(item_scan="Inv", item_scan_mode=mode),
                            1, 1, "LOOP", _RS._ScanReport())
    return clicks


check("„best“ ohne Sofort-Klick: das eine beste", _scan_clicks("best", False) == [(25, 5)])
check("„best“ mit Sofort-Klick: dasselbe eine, nicht eines je Slot",
      _scan_clicks("best", True) == [(25, 5)])
check("„all“ mit Sofort-Klick bleibt Slot für Slot",
      _scan_clicks("all", True) == [(5, 5), (25, 5), (45, 5)])

# =============================================================================
section("Maus parken und absetzen: nie mitten in einen fremden Klick")
# =============================================================================
# Ein Klick ist „Zeiger setzen, kurz warten, drücken" — gedrückt wird, wo der
# Zeiger DANN steht. `input_lock` hält Worker und Async-Boss-Thread dabei
# auseinander; das Parken vor einem Scan und das Absetzen danach nahmen ihn
# nicht und konnten den Zeiger zwischen Setzen und Drücken des anderen Threads
# wegziehen — der Klick landete auf der Parkposition.
import threading as _th
import time as _time


def _moves_while_locked(call) -> tuple:
    """`(Bewegungen bei gehaltenem input_lock, Bewegungen nach der Freigabe)`."""
    state = _quiet_state()
    state.config.scan_park_mouse = [300, 400]
    moves = []
    with _patched((_RI, "set_cursor_pos", lambda x, y: moves.append((x, y)) or True),
                  (_RS, "set_cursor_pos", lambda x, y: moves.append((x, y)) or True),
                  (_RI, "_MOUSE_PARK_SETTLE", 0)):
        state.input_lock.acquire()               # ein fremder Klick läuft gerade
        try:
            thread = _th.Thread(target=call, args=(state,), daemon=True)
            thread.start()
            _time.sleep(0.15)
            during = list(moves)
        finally:
            state.input_lock.release()
        thread.join(2)
    return during, list(moves)


_during, _after = _moves_while_locked(lambda state: _RI._park_once(state, None))
check("das Parken wartet, solange ein Klick läuft", _during == [])
check("und parkt danach", _after == [(300, 400)])
_during, _after = _moves_while_locked(
    lambda state: _RS._mouse_after_scan(state, "back", (70, 80)))
check("das Absetzen nach dem Scan wartet ebenso", _during == [])
check("und setzt danach ab", _after == [(70, 80)])

# Während des Wartens kann gestoppt worden sein — dann hat womöglich schon die
# Hand die Maus, und abgesetzt wird nicht mehr.
_state = _quiet_state()
_moved = []
with _patched((_RS, "set_cursor_pos", lambda x, y: _moved.append((x, y)) or True)):
    _state.input_lock.acquire()
    _thread = _th.Thread(target=_RS._mouse_after_scan, args=(_state, "back", (70, 80)),
                         daemon=True)
    _thread.start()
    _time.sleep(0.1)
    _state.stop_event.set()
    _state.input_lock.release()
    _thread.join(2)
check("ein Stopp während des Wartens lässt die Maus, wo sie ist", _moved == [])
