"""Punkte nachklicken: die Sequenz einmal als Lauf abspielen, nur die Stellen ändern.

**Warum es das neben `walk` gibt** — und warum genau das hier geprüft wird: `walk`
setzt Punkte, ohne zu klicken, und scheitert deshalb an jedem Punkt, der erst
nach einem anderen sichtbar wird. Die Klick-Runde spielt die Sequenz als Lauf
ab — mit ihren Wartezeiten, Scans und Wiederholungen —, prüft vor jedem Klick
die Farbe und hält nur an, wo sich etwas geändert hat.

Gemessen wird alles ausser dem echten Maus-Hook: was geprüft wird, wann der
Lauf anhält, welcher Klick zählt — und dass die Sequenz erst beim Übernehmen
angefasst wird. Einmal läuft der echte Worker mit gestelltem Bildschirm und
gestellten Klicks durch.
"""
import contextlib as _cl
import io as _io
import json as _json
import os as _os
import shutil
import tempfile
import threading as _th
import time as _time
from pathlib import Path

from ._harness import check, section
import autoclicker.editors.reclick as _nk
from autoclicker.editors.reclick import (
    click_points as _klickpunkte,
    reclick_pause as _pause,
    reclick_skip as _skip,
    reclick_back as _returned,
    prepare_reclick as _ruesten,
    stop_reclick as _stop,
    _set_point as _click,
)
from autoclicker.models import (
    AutoClickerState as _ST,
    ClickPoint as _CP,
    ElseConfig as _ELSE,
    LoopPhase as _PHASE,
    Sequence as _SEQ,
    SequenceStep as _STEP,
    WaitCondition as _WAIT,
)
import autoclicker.handlers as _hd


def _point(pid, x, y, color=None, name=""):
    return _CP(id=pid, x=x, y=y, name=name or f"P{pid}", color=color)


def _active(state, seq, points, target_window=""):
    """Bindet den sequenz-eigenen Pool zugleich als Laufzeit-Arbeitsansicht."""
    seq.points = points
    state.active_sequence = seq
    state.points = seq.points
    state.config.window_focus_title = target_window


def _simple(state, name, points, target_window=""):
    """Eine Runde über eine Phase, die jeden Punkt einmal klickt — gerüstet."""
    _active(state, _SEQ(name=name, loop_phases=[_PHASE(name="A", steps=[
        _STEP(point_id=p.id) for p in points])]), points, target_window)
    _ruesten(state)
    return state


def _correct(state, pid, x, y, color=None):
    """Der Lauf wartet an `pid`, der Nutzer klickt (x, y): wie in `_ask_user`,
    nur ohne Thread. Gibt zurück, was der Lauf daraus macht."""
    with state.lock:
        state.reclick_check = (pid, None)
        state.reclick_answer = None
    _click(state, x, y, color)
    source = state.reclick_run or state.reclick_sequence
    point = next(p for p in source.points if p.id == pid)
    return _nk._take_answer(state, point)


def _quiet(fn, *args, **kwargs):
    with _cl.redirect_stdout(_io.StringIO()):
        return fn(*args, **kwargs)


# Der Zeiger springt in der Suite nie wirklich.
_jumped = []
_nk._jump = lambda x, y: _jumped.append((x, y))


# ---------------------------------------------------------------------------
section("Nachklicken: welche Punkte, in welcher Reihenfolge")

# **Die Reihenfolge ist die des Laufs.** Genau in ihr öffnet ein Klick die
# Stelle für den nächsten — das ist der ganze Grund, warum die Runde etwas kann,
# was `walk` nicht kann.
_seq = _SEQ(
    name="Farm",
    init_steps=[_STEP(point_id=1)],
    loop_phases=[
        _PHASE(name="A", steps=[
            _STEP(point_id=2, wait_condition=_WAIT(point_id=2)),
            _STEP(key_press="enter"),                       # Taste: keine Stelle
            _STEP(point_id=3, delay_before=5.0),
            _STEP(point_id=2),                              # derselbe Punkt nochmal
        ]),
        _PHASE(name="B", steps=[
            _STEP(point_id=4, wait_only=True),              # beobachtet, klickt nicht
            _STEP(point_id=5, else_config=_ELSE(action="click", point_id=6)),
            _STEP(item_scan="Inventar"),
        ]),
    ],
    end_steps=[_STEP(point_id=8, verify_condition=_WAIT(point_id=9))],
)
_clicks, _others = _klickpunkte(_seq)
check("die Klick-Punkte stehen in der Reihenfolge des Laufs",
      _clicks == [1, 2, 3, 5, 8])
check("ein Punkt kommt nur EINMAL vor, auch wenn zweimal geklickt",
      _clicks.count(2) == 1)
check("ein Wait-only-Schritt klickt nicht", 4 not in _clicks)
# **Was eine Runde nicht erreicht, wird gesagt.** Es zu verschweigen wäre die
# schlimmere Hälfte: man hielte die Sequenz für repariert.
check("beobachtete Stellen stehen als unerreichbar da", 4 in _others)
check("ELSE-Klicks ebenso", 6 in _others)
check("Nachprüfungen ebenso", 9 in _others)
check("eine Stelle steht in genau einer der beiden Listen",
      not (set(_clicks) & set(_others)))
# Der Trigger-Punkt eines Farb-Trigger-Klicks IST der Klickpunkt — er darf nicht
# zusätzlich als unerreichbar gelten, sonst zählte die Meldung ihn doppelt.
check("der Trigger am eigenen Klick zählt nicht als unerreichbar",
      2 not in _others)

# **Wer beides ist, ist ein Klick.** Eine Stelle, die ein frueher Schritt nur
# BEOBACHTET und ein spaeterer klickt, landete in einem Durchgang unter
# „unerreichbar" — und war damit aus der Runde draussen, obwohl man sie gleich
# anklicken wird.
_late = _SEQ(name="Spaet", loop_phases=[_PHASE(name="A", steps=[
    _STEP(point_id=10, wait_only=True, wait_condition=_WAIT(point_id=11)),
    _STEP(point_id=11),
])])
_k2, _s2 = _klickpunkte(_late)
check("erst beobachtet, dann geklickt = klickbar", _k2 == [11])
check("und nicht zusätzlich als unerreichbar", 11 not in _s2)
check("das nur Beobachtete bleibt unerreichbar", 10 in _s2)



# ---------------------------------------------------------------------------
# Alles Weitere schreibt `.reclick.json` und übernimmt Punkte absichtlich —
# also nie im echten Datenordner.
_sandbox = tempfile.mkdtemp(prefix="nachklick_")
_cwd = _os.getcwd()
_os.chdir(_sandbox)
Path("sequences").mkdir()

section("Nachklicken: ein Klick zählt nur, wenn der Lauf auf ihn wartet")

# **Der Fehler, den das hier festhält**: der Maus-Hook kann die Klicks des
# Laufs nicht von Handgriffen unterscheiden. Zählte jeder Klick, verbrauchte
# der Lauf die Punkte der Runde selbst und schriebe seine eigenen Ziele hinein.
_s = _simple(_ST(), "Klein", [_point(1, 100, 100, (10, 20, 30)), _point(2, 200, 200)])
check("die Runde lässt sich rüsten und kennt ihre Punkte", _s.reclick_points == [1, 2])
check("sie merkt sich, was vorher geladen war",
      _s.reclick_previous is _s.active_sequence)
_click(_s, 150, 160, (44, 55, 66))
check("ohne wartenden Lauf setzt ein Klick nichts",
      _s.reclick_answer is None and _s.reclick_set == [])

check("wartet er, zählt der Klick",
      _correct(_s, 1, 150, 160, (44, 55, 66)) == "done")
check("die neue Stelle kommt auf die Liste",
      _s.reclick_set[0][:3] == (1, (100, 100), (150, 160)))
# **Der Punkt der Sequenz bleibt bis zum Schluss unangetastet.** Sonst wäre ein
# Abbruch eine halb überschriebene Punktliste.
check("der Punkt selbst ist noch unverändert",
      (_s.points[0].x, _s.points[0].y) == (100, 100))
check("und der Punkt gilt als geprüft", 1 in _s.reclick_done and _s.reclick_index == 1)
check("die Antwort ist abgeholt — der nächste Klick zählt wieder nicht",
      _s.reclick_answer is None and _s.reclick_check is None)

# Pause: Klicks gehen durch, ohne zu setzen — auch wenn der Lauf wartet.
_pause(_s)
check("pausiert hält der Lauf mit an", _s.pause_event.is_set())
with _s.lock:
    _s.reclick_check = (2, None)
_click(_s, 999, 999, None)
check("pausiert setzt ein Klick keinen Punkt", _s.reclick_answer is None)
_pause(_s)
check("weiter heisst: der Lauf auch", not _s.pause_event.is_set())
_click(_s, 999, 999, None)
check("nach der Pause zählt er wieder", _s.reclick_answer == (999, 999, None))
_stop(_s, "Test", apply_result=False)


# ---------------------------------------------------------------------------
section("Nachklicken: vor jedem Klick prüft die Runde die Stelle")

# `reclick_gate` ist die Frage, die der Worker vor jedem Klick stellt. Gestellt
# werden Bildschirm und Nutzer; der Nutzer antwortet aus einem Thread, weil der
# Lauf auf ihn wartet.
_screen = {}
_reads = []
_real_pixel, _real_wait = _nk.get_screen_pixel, _nk.AUTO_WAIT


def _pixel(x, y):
    _reads.append((x, y))
    return _screen.get((x, y))


_nk.get_screen_pixel = _pixel
_nk.AUTO_WAIT = 0.0


def _answer(state, *answers):
    """Beantwortet die nächsten Wartestellen des Laufs der Reihe nach.

    Jede Antwort ist (x, y, Farbe) oder "skip"."""
    def go():
        for answer in answers:
            for _ in range(500):
                with state.lock:
                    waiting = (state.reclick_check is not None
                               and state.reclick_answer is None)
                if waiting:
                    break
                _time.sleep(0.01)
            if answer == "skip":
                _skip(state)
            else:
                _click(state, *answer)
            for _ in range(500):            # bis der Lauf sie abgeholt hat
                with state.lock:
                    if state.reclick_check is None:
                        break
                _time.sleep(0.01)
    thread = _th.Thread(target=go, daemon=True)
    thread.start()
    return thread


def _gate(state, pid):
    return _quiet(_nk.reclick_gate, state, _STEP(point_id=pid))


try:
    _seq_g = _SEQ(name="Tor", loop_phases=[_PHASE(name="A", steps=[
        _STEP(point_id=1), _STEP(point_id=2), _STEP(point_id=3)])])
    _sg = _ST()
    _active(_sg, _seq_g, [_point(1, 100, 100, (200, 10, 10)),
                          _point(2, 300, 300, (10, 200, 10)), _point(3, 500, 500)])
    _ruesten(_sg)
    _sg.reclick_run = _nk.run_copy(_seq_g)

    # 1) Stimmt noch (mit etwas Rauschen): klicken, ohne zu fragen.
    _screen[(100, 100)] = (203, 12, 9)
    check("eine Stelle, die noch stimmt, klickt der Lauf", _gate(_sg, 1) == "click")
    check("als „selbst bestätigt“ im Verlauf",
          _sg.reclick_history == [(1, "auto")] and _sg.reclick_set == [])
    # **Nach dem ersten Mal stimmt er** — jeder weitere Klick darauf geht ohne
    # Prüfung durch. Sonst fragte die zweite Wiederholung einer Phase wieder.
    _reads.clear()
    check("ein geprüfter Punkt wird nicht noch einmal geprüft",
          _gate(_sg, 1) == "click" and _reads == [])

    # 2) Geändert: der Lauf hält an, bis die neue Stelle geklickt ist.
    _screen[(300, 300)] = (40, 40, 40)
    _jumped.clear()
    _t = _answer(_sg, (320, 310, (11, 201, 9)))
    check("eine geänderte Stelle klickt der Lauf NICHT selbst", _gate(_sg, 2) == "done")
    _t.join(5)
    check("der Zeiger stand auf der alten Stelle", _jumped == [(300, 300)])
    check("die neue Stelle steht auf der Liste",
          [e[:3] for e in _sg.reclick_set] == [(2, (300, 300), (320, 310))])
    # Ab jetzt klickt der Lauf dort — in der Kopie, nicht in der Sequenz.
    _run_point = next(p for p in _sg.reclick_run.points if p.id == 2)
    check("die Kopie des Laufs hat die neue Stelle",
          (_run_point.x, _run_point.y) == (320, 310) and _run_point.color == (11, 201, 9))
    check("und ihre Schritte ziehen mit",
          (_sg.reclick_run.loop_phases[0].steps[1].x,
           _sg.reclick_run.loop_phases[0].steps[1].y) == (320, 310))
    check("die Sequenz selbst bleibt unverändert",
          (_seq_g.points[1].x, _seq_g.points[1].y) == (300, 300))
    _reads.clear()
    check("beim nächsten Durchlauf klickt der Lauf die neue Stelle ohne Frage",
          _gate(_sg, 2) == "click" and _reads == [])

    # 3) Ohne gespeicherte Farbe gibt es nichts zu prüfen — also fragt er.
    _screen[(500, 500)] = (1, 2, 3)
    _t = _answer(_sg, (501, 500, None))
    check("ein Punkt ohne Farbe wird nie selbst bestätigt", _gate(_sg, 3) == "done")
    _t.join(5)
    check("ein Pixel daneben ist eine Bestätigung, keine Änderung",
          _sg.reclick_history[-1] == (3, "fits") and len(_sg.reclick_set) == 1)

    # 4) Zurück: die Korrektur fliegt raus, der Lauf klickt wieder die alte
    # Stelle — und fragt beim nächsten Mal von Hand, auch wenn die Farbe passt.
    _returned(_sg)                     # nimmt Punkt 3 (passt) zurück
    _returned(_sg)                     # nimmt Punkt 2 (gesetzt) zurück
    check("zurück wirft die gesetzte Stelle weg", _sg.reclick_set == [])
    check("die Kopie klickt wieder die alte Stelle",
          (_sg.reclick_run.loop_phases[0].steps[1].x,
           _sg.reclick_run.loop_phases[0].steps[1].y) == (300, 300))
    check("und der Verlauf zeigt nur noch den ersten Punkt",
          _sg.reclick_history == [(1, "auto")])
    _screen[(300, 300)] = (10, 200, 10)            # passt jetzt sogar
    _t = _answer(_sg, (300, 300, None))
    check("nach Zurück fragt der Lauf von Hand, obwohl die Farbe passt",
          _gate(_sg, 2) == "done")
    _t.join(5)

    # 5) Überspringen: der Punkt bleibt, und der Lauf klickt ihn wie immer.
    with _sg.lock:
        _sg.reclick_done.discard(3)
    _t = _answer(_sg, "skip")
    check("überspringen lässt den Lauf die alte Stelle klicken", _gate(_sg, 3) == "click")
    _t.join(5)
    check("und steht als übersprungen im Verlauf", _sg.reclick_history[-1] == (3, "skipped"))

    # Ohne Warten heisst CTRL+ALT+K, was es in jedem Lauf heisst.
    _sg.skip_event.clear()
    _quiet(_skip, _sg)
    check("wartet der Lauf auf nichts, überspringt K die Wartezeit",
          _sg.skip_event.is_set() and _sg.reclick_answer is None)
    _sg.skip_event.clear()

    # 6) Wer die Runde beendet, während der Lauf wartet, hält ihn an.
    with _sg.lock:
        _sg.reclick_done.discard(1)
        _sg.reclick_manual.add(1)
    _result = []
    # Kein `_quiet` im Thread: `redirect_stdout` tauscht `sys.stdout` global, und
    # zwei verschachtelte Umleitungen aus zwei Threads stellen ihn falsch zurück.
    _waiter = _th.Thread(target=lambda: _result.append(
        _nk.reclick_gate(_sg, _STEP(point_id=1))), daemon=True)
    _waiter.start()
    for _ in range(300):
        if _sg.reclick_check is not None:
            break
        _time.sleep(0.01)
    _quiet(_stop, _sg, "Test", apply_result=False)
    _waiter.join(5)
    check("eine beendete Runde lässt den wartenden Lauf anhalten", _result == ["stop"])
    check("und eine beendete Runde klickt nichts mehr",
          _gate(_sg, 1) == "stop")

    # 7) Gemessen an der ersten echten Runde: derselbe Knopf, 31,6 entfernt
    # („Raid Menü“, gespeichert (126, 77, 55), gesehen (107, 56, 41)). Mit
    # pixel_wait_tolerance (10) hielt die Runde dort an.
    _sf = _simple(_ST(), "Echt", [_point(1, 3488, 201, (126, 77, 55)),
                                  _point(2, 4775, 545, (33, 140, 116))])
    _sf.reclick_run = _nk.run_copy(_sf.reclick_sequence)
    _screen[(3488, 201)] = (107, 56, 41)
    check("derselbe Knopf mit leicht anderer Farbe gilt als „stimmt noch“",
          _gate(_sf, 1) == "click")
    # Eine verschobene Stelle derselben Sequenz (gemessen 178 entfernt).
    _screen[(4775, 545)] = (179, 57, 57)
    _t = _answer(_sf, "skip")
    _gate(_sf, 2)
    _t.join(5)
    check("eine verschobene Stelle gilt weiter als geändert",
          _sf.reclick_history == [(1, "auto"), (2, "skipped")])

    # 8) Wartet die Runde auf einen Klick, schreibt die Hauptschleife ihren
    # Stand nach — sonst zeigte das Studio nach 5 s „KEIN HAUPTPROZESS“.
    _beats = []
    _real_write = _nk._write_status
    _nk._write_status = lambda state: _beats.append(state)
    try:
        _nk._last_status = 0.0
        _nk.reclick_heartbeat(_sf)
        check("eine wartende Runde gibt ein Lebenszeichen", _beats == [_sf])
        _nk._last_status = _time.monotonic()
        _nk.reclick_heartbeat(_sf)
        check("aber nicht öfter als nötig", len(_beats) == 1)
        _quiet(_stop, _sf, "Test", apply_result=False)
        _nk._last_status = 0.0
        _beats.clear()
        _nk.reclick_heartbeat(_sf)
        check("ohne laufende Runde schreibt es nichts", _beats == [])
    finally:
        _nk._write_status = _real_write
    import inspect as _inspect
    import main as _main_mod
    check("die Hauptschleife ruft das Lebenszeichen",
          "reclick_heartbeat" in _inspect.getsource(_main_mod._check_commands))
finally:
    _nk.get_screen_pixel, _nk.AUTO_WAIT = _real_pixel, _real_wait


# ---------------------------------------------------------------------------
section("Nachklicken: der Worker fragt vor jedem Klick")

# Ohne Runde ist `click_gate` None und kostet nichts; mit Runde entscheidet sie.
import autoclicker.runtime.steps as _steps_g
import autoclicker.runtime.actions as _act_g

_sent = []
_real_send = _act_g.send_click
_act_g.send_click = lambda x, y, *a, **k: _sent.append((x, y)) or True
try:
    _sw = _ST()
    _sw.config.failsafe_enabled = False
    _step_w = _STEP(point_id=1)
    _step_w.x, _step_w.y = 40, 50
    _quiet(_steps_g._execute_click, _sw, _step_w, 1, 1, "A")
    check("ohne Runde wird geklickt wie immer", _sent == [(40, 50)])
    for _verdict, _expect_clicks, _expect_result in (("click", 1, True),
                                                     ("done", 0, True),
                                                     ("stop", 0, False)):
        _sent.clear()
        _sw.click_gate = lambda state, step, v=_verdict: v
        _res = _quiet(_steps_g._execute_click, _sw, _step_w, 1, 1, "A")
        check(f"„{_verdict}“ heisst {_expect_clicks} Klick(s), Ergebnis {_expect_result}",
              len(_sent) == _expect_clicks and _res is _expect_result)
finally:
    _act_g.send_click = _real_send


# ---------------------------------------------------------------------------
section("Nachklicken: die Runde spielt EINEN Zyklus, sofort, ohne Folge")

_orig = _SEQ(name="Kopie", total_cycles=0, next_sequence="Danach",
             loop_phases=[_PHASE(name="A", repeat=3, scheduled_start="07:00",
                                 steps=[_STEP(point_id=1)])],
             points=[_point(1, 10, 10)])
_copy = _nk.run_copy(_orig)
check("ein Zyklus, auch wenn die Sequenz endlos läuft", _copy.total_cycles == 1)
check("eine Phase mit Uhrzeit läuft sofort", _copy.loop_phases[0].scheduled_start is None)
check("ohne Folgesequenz", _copy.next_sequence == "")
check("die Wiederholungen der Phase bleiben", _copy.loop_phases[0].repeat == 3)
check("das Original bleibt, wie es ist",
      _orig.total_cycles == 0 and _orig.next_sequence == "Danach"
      and _orig.loop_phases[0].scheduled_start == "07:00")
check("und die Punkte sind eigene", _copy.points[0] is not _orig.points[0])


# ---------------------------------------------------------------------------
section("Nachklicken: ein echter Lauf mit gestelltem Bildschirm")

# Der ganze Weg: start_reclick → Worker → Prüfung vor jedem Klick → Nutzer
# klickt die geänderte Stelle → der nächste Durchlauf klickt dort → Ende des
# Laufs → übernommen und gespeichert → die vorige Sequenz ist wieder geladen.
_screen_l = {(100, 100): (200, 10, 10), (300, 300): (40, 40, 40)}
_sent_l = []
_real_l = (_nk.get_screen_pixel, _nk.AUTO_WAIT, _nk.install_mouse_hook,
           _nk.remove_mouse_hook, _act_g.send_click)
_nk.get_screen_pixel = lambda x, y: _screen_l.get((x, y))
_nk.AUTO_WAIT = 0.0
_nk.install_mouse_hook = lambda *a, **k: True
_nk.remove_mouse_hook = lambda *a, **k: None
_act_g.send_click = lambda x, y, *a, **k: _sent_l.append((x, y)) or True
try:
    _sl = _ST()
    from autoclicker.persistence import (
        load_sequence_file as _load_l, save_sequence_file as _save_l,
        sequence_file as _file_l,
    )
    _sl = _ST()
    _sl.config.failsafe_enabled = False
    _sl.config.window_focus_title = ""           # kein Fensterfilter im Test
    _before = _SEQ(name="Vorher", loop_phases=[_PHASE(name="A", steps=[_STEP(point_id=1)])],
                   points=[_point(1, 1, 1)])
    _sl.active_sequence, _sl.points = _before, _before.points
    _seq_l = _SEQ(name="Lauf", init_steps=[_STEP(point_id=1)],
                  loop_phases=[_PHASE(name="A", repeat=2, steps=[
                      _STEP(point_id=2), _STEP(point_id=3)])],
                  points=[_point(1, 100, 100, (200, 10, 10)),
                          _point(2, 300, 300, (10, 200, 10)),
                          _point(3, 500, 500)])
    _path_l = _file_l("Lauf")
    _path_l.parent.mkdir(parents=True, exist_ok=True)
    _quiet(_save_l, _seq_l, _path_l)
    _seq_l = _load_l(_path_l)
    with _cl.redirect_stdout(_io.StringIO()) as _out_l:
        _started_l = _nk.start_reclick(_sl, _seq_l)
        _thread_l = _sl.reclick_thread
        _t = _answer(_sl, (250, 260, (11, 201, 9)), (501, 500, None))
        if _thread_l is not None:
            _thread_l.join(15)
        _t.join(5)
    check("die Runde startet einen Lauf", _started_l and _thread_l is not None)
    check("und der ist durch", _thread_l is not None and not _thread_l.is_alive())
    # P1 stimmt → geklickt. P2 geändert → der Nutzer klickt, der Lauf nicht.
    # P3 ohne Farbe → der Nutzer bestätigt. Zweiter Durchlauf: beide ohne Frage,
    # P2 schon an der neuen Stelle.
    check("der Lauf klickt, was stimmt, und im zweiten Durchlauf die neue Stelle",
          _sent_l == [(100, 100), (250, 260), (500, 500)])
    check("am Ende des Laufs ist die Runde vorbei",
          not _sl.reclick_active and _sl.click_gate is None)
    _disk_l = {p.id: p for p in _load_l(_path_l).points}
    check("die geänderte Stelle ist übernommen und gespeichert",
          (_disk_l[2].x, _disk_l[2].y) == (250, 260) and _disk_l[2].color == (11, 201, 9))
    check("die übrigen stehen, wo sie waren",
          (_disk_l[1].x, _disk_l[1].y) == (100, 100)
          and (_disk_l[3].x, _disk_l[3].y) == (500, 500))
    check("geladen ist wieder, was vorher geladen war",
          _sl.active_sequence is _before and _sl.points is _before.points)
    check("und die Runde sagt, warum sie zu Ende ist",
          "Lauf durch" in _out_l.getvalue())
finally:
    # Kein Thread überlebt seinen Test — auch nicht, wenn er hier rot wurde.
    if _sl.reclick_active:
        _quiet(_stop, _sl, "Test", apply_result=False)
    (_nk.get_screen_pixel, _nk.AUTO_WAIT, _nk.install_mouse_hook,
     _nk.remove_mouse_hook, _act_g.send_click) = _real_l


section("Nachklicken: ein gestoppter oder abgestürzter Lauf wird verworfen")

# Übernommen wird nur nach einem regulären Ende. Bis zum 13.12.2026 schrieb
# JEDES Ende des Laufs die Runde als „Lauf durch“ in die Sequenz — auch eines
# über „Stoppen“, das man gerade wegen falsch gesetzter Punkte gedrückt hatte.


def _aborted_round(how):
    """Spielt eine Runde, bis P1 von Hand gesetzt ist, und bricht sie dann ab.

    `how`: "stop" = Stopp wie der Studio-Knopf, während der Lauf an P2 wartet;
    "error" = der Klick auf P2 wirft. Gibt (Zustand, Datei, Ausgabe) zurück.
    """
    screen = {(300, 300): (10, 200, 10)}
    real = (_nk.get_screen_pixel, _nk.AUTO_WAIT, _nk.install_mouse_hook,
            _nk.remove_mouse_hook, _act_g.send_click)
    _nk.get_screen_pixel = lambda x, y: screen.get((x, y))
    _nk.AUTO_WAIT = 0.0
    _nk.install_mouse_hook = lambda *a, **k: True
    _nk.remove_mouse_hook = lambda *a, **k: None

    def boom(*a, **k):
        raise RuntimeError("Klick kaputt")
    _act_g.send_click = boom if how == "error" else (lambda *a, **k: True)
    from autoclicker.persistence import (
        load_sequence_file as load, save_sequence_file as save, sequence_file)
    state = _ST()
    state.config.failsafe_enabled = False
    state.config.window_focus_title = ""
    before = _SEQ(name="Vorher", loop_phases=[_PHASE(name="A", steps=[_STEP(point_id=1)])],
                  points=[_point(1, 1, 1)])
    state.active_sequence, state.points = before, before.points
    # P1 ohne Farbe: wird von Hand gefragt. P2 stimmt (Farbe passt) — beim
    # Stopp-Fall wird sie deshalb ohne Farbe angelegt, damit der Lauf dort wartet.
    p2_color = (10, 200, 10) if how == "error" else None
    seq = _SEQ(name=f"Abbruch {how}", loop_phases=[_PHASE(name="A", steps=[
        _STEP(point_id=1), _STEP(point_id=2)])],
        points=[_point(1, 100, 100), _point(2, 300, 300, p2_color)])
    path = sequence_file(seq.name)
    path.parent.mkdir(parents=True, exist_ok=True)
    _quiet(save, seq, path)
    seq = load(path)
    try:
        with _cl.redirect_stdout(_io.StringIO()) as out:
            _nk.start_reclick(state, seq)
            thread = state.reclick_thread
            helper = _answer(state, (150, 160, None))
            helper.join(5)
            if how == "stop":
                for _ in range(500):            # bis der Lauf an P2 wartet
                    with state.lock:
                        if state.reclick_current == 2 and state.reclick_check:
                            break
                    _time.sleep(0.01)
                _hd._request_stop(state)
            if thread is not None:
                thread.join(15)
        return state, path, out.getvalue(), before, load
    finally:
        if state.reclick_active:
            _quiet(_stop, state, "Test", apply_result=False)
        (_nk.get_screen_pixel, _nk.AUTO_WAIT, _nk.install_mouse_hook,
         _nk.remove_mouse_hook, _act_g.send_click) = real


for _how, _label in (("stop", "Stoppen"), ("error", "ein Fehler")):
    _sa, _path_a, _out_a, _before_a, _load_a = _aborted_round(_how)
    _disk_a = {p.id: p for p in _load_a(_path_a).points}
    check(f"nach {_label} ist die Runde vorbei",
          not _sa.reclick_active and _sa.click_gate is None and not _sa.is_running)
    check(f"nach {_label} bleibt die von Hand gesetzte Stelle draussen",
          (_disk_a[1].x, _disk_a[1].y) == (100, 100))
    check(f"nach {_label} sagt die Runde, dass sie verworfen ist",
          "verworfen" in _out_a and "Lauf durch" not in _out_a)
    check(f"nach {_label} ist wieder geladen, was vorher geladen war",
          _sa.active_sequence is _before_a)
    check(f"nach {_label} meldet der Lauf ein irreguläres Ende",
          _sa.run_end is not None and _sa.run_end[0] is False)


# ---------------------------------------------------------------------------
section("Nachklicken: kein zweiter Lauf neben der Runde")

# Ein Start per Hotkey während der Runde wäre ein zweiter Worker, der dieselben
# Punkte klickt. Gemessen wird am WORKER und nicht an `is_running`.
_started = []
_real_worker = _hd.sequence_worker
_hd.sequence_worker = lambda *a, **k: _started.append(a)
try:
    _s4 = _simple(_ST(), "Ruhig", [_point(1, 10, 10)])
    _hd.handle_toggle(_s4)
    check("ein Start während der Runde startet keinen Worker", _started == [])
    _stop(_s4, "Test", apply_result=False)

    # Gegenprobe: ohne laufende Runde startet derselbe Griff sehr wohl.
    _hd.handle_toggle(_s4)
    _s4.stop_event.set()
    check("ohne Runde startet er", len(_started) == 1)
finally:
    _hd.sequence_worker = _real_worker
    _s4.is_running = False

# Umgekehrt: ein gestellter Countdown ist ein Start mit Verzoegerung und wuerde
# mitten in die Runde feuern. Deshalb faengt sie gar nicht erst an.
_s5 = _ST()
_active(_s5, _SEQ(name="Ruhig", loop_phases=[_PHASE(name="A", steps=[
    _STEP(point_id=1)])]), [_point(1, 10, 10)])
_s5.countdown_active = True
check("mit gestelltem Countdown startet keine Runde", _ruesten(_s5) is None)
_s5.countdown_active = False
_s5.is_running = True
check("und während eines Laufs auch nicht", _ruesten(_s5) is None)


# ---------------------------------------------------------------------------
section("Nachklicken: nur Klicks im Zielfenster zählen")

# **Der Fehler, den das hier festhält.** Der Maus-Hook ist systemweit: ohne
# Filter zählt jeder Klick — auch der auf das Studio-Fenster, die Konsole oder
# ein Schliessen-Kreuz. In einer echten Runde sind so drei Punkte auf
# Fensterdekoration gewandert (einer auf (3030, 16), also die Titelleiste).
# **Gefragt wird, in WELCHES Fenster geklickt wurde — nicht, welches vorn ist.**
# Windows liefert den Button-Down an das Fenster unter dem Zeiger; war das nicht
# das aktive, wird es durch genau diesen Klick erst aktiv. Im Hook steht damit
# noch das VORIGE Fenster im Vordergrund. Genau so ist in einer echten Runde
# ein Punkt auf eine Stelle im Studio-Fenster gewandert (Farbe #1C2333).
_foreground = ["Idle Clans"]
_clicked = [None]          # None = dieselbe Antwort wie der Vordergrund
import autoclicker.editors._click_window as _kf
_real_title = _kf.get_foreground_window_title
_real_under = _kf.get_window_title_at
_real_rect = _nk.get_client_rect_by_title
_kf.get_foreground_window_title = lambda: _foreground[0]
_kf.get_window_title_at = lambda x, y: (
    _foreground[0] if _clicked[0] is None else _clicked[0])
_nk.get_client_rect_by_title = lambda t: (0, 0, 800, 600)


def _waiting(state, pid):
    with state.lock:
        state.reclick_check = (pid, None)
        state.reclick_answer = None


try:
    _s6 = _simple(_ST(), "Fokus", [_point(1, 100, 100), _point(2, 200, 200)],
                  "Idle Clans")
    check("das Zielfenster steht in der Runde", _s6.reclick_target == "Idle Clans")
    _waiting(_s6, 1)
    _foreground[0] = "Sequenz-Studio"
    _quiet(_click, _s6, 3030, 16, None)
    check("ein Klick in einem fremden Fenster zählt nicht", _s6.reclick_answer is None)

    _foreground[0] = "Idle Clans"
    _click(_s6, 640, 480, None)
    check("im Zielfenster zählt derselbe Klick", _s6.reclick_answer == (640, 480, None))

    # Das Spiel ist noch VORN, geklickt wird aber ins Studio.
    _waiting(_s6, 2)
    _clicked[0] = "Sequenz-Studio"
    _quiet(_click, _s6, 757, 634, None)
    check("ein Klick, der ein fremdes Fenster erst nach vorn holt, zählt nicht",
          _s6.reclick_answer is None)
    # Umgekehrt: das Studio ist vorn, geklickt wird ins Spiel. Der Klick gilt.
    _foreground[0] = "Sequenz-Studio"
    _clicked[0] = "Idle Clans"
    _click(_s6, 321, 123, None)
    check("ein Klick, der das Spiel erst nach vorn holt, zählt",
          _s6.reclick_answer == (321, 123, None))
    _clicked[0] = None
    _stop(_s6, "Test", apply_result=False)

    # Ohne auffindbares Fenster wird NICHT gefiltert: ein Filter, der alles
    # wegwirft, sieht aus wie ein kaputter Hook.
    _nk.get_client_rect_by_title = lambda t: None
    _s7 = _quiet(_simple, _ST(), "Ohne", [_point(1, 100, 100)], "Gibt Es Nicht")
    check("ohne auffindbares Fenster wird nicht gefiltert", _s7.reclick_target == "")
    _waiting(_s7, 1)
    _foreground[0] = "Irgendwas"
    _click(_s7, 55, 66, None)
    check("und jeder Klick zählt", _s7.reclick_answer == (55, 66, None))
    _stop(_s7, "Test", apply_result=False)
finally:
    _kf.get_foreground_window_title = _real_title
    _kf.get_window_title_at = _real_under
    _nk.get_client_rect_by_title = _real_rect


# ---------------------------------------------------------------------------
section("Nachklicken: ein Pixel Abweichung ist keine Korrektur")

# Der Zeiger wird von uns auf die Stelle gesetzt — und trotzdem kommt der Klick
# gelegentlich einen Pixel daneben zurück (DPI-Skalierung, ein Hauch Bewegung).
_s8 = _simple(_ST(), "Pixel", [_point(1, 6233, 412, (33, 140, 116)), _point(2, 200, 200)])
_quiet(_correct, _s8, 1, 6233, 411, (200, 10, 10))
check("ein Pixel daneben zählt als bestätigt, nicht als Änderung",
      _s8.reclick_set == [] and _s8.reclick_history == [(1, "fits")])
check("die Toleranz ist winzig — eine gewollte Korrektur ist nie so klein",
      _nk.MATCH_TOLERANCE <= 2)
_quiet(_correct, _s8, 2, 900, 950, None)
_stop(_s8, "übernommen")
check("eine echte Korrektur wird erfasst und beim Übernehmen geschrieben",
      (_s8.points[1].x, _s8.points[1].y) == (900, 950))
check("die bestätigte Stelle bleibt exakt stehen, samt Farbe",
      (_s8.points[0].x, _s8.points[0].y) == (6233, 412)
      and _s8.points[0].color == (33, 140, 116))


# ---------------------------------------------------------------------------
section("Nachklicken: geschrieben wird erst am Schluss — und nur auf Übernehmen")

# **Der Fehler, den das hier festhält.** Jeder Ausgang schrieb: das Beenden des
# Programms, das geschlossene Studio-Fenster, alles. In einer echten Runde
# landeten so drei Klicks auf Fensterdekoration dauerhaft in den Punkten.
_s9 = _simple(_ST(), "Weg", [_point(1, 100, 100, (1, 2, 3)), _point(2, 200, 200)])
_quiet(_correct, _s9, 1, 3030, 16, (99, 99, 99))        # Titelleiste erwischt
check("die Stelle ist erfasst", len(_s9.reclick_set) == 1)
_stop(_s9, "Fenster zu", apply_result=False)
check("verworfen lässt den Punkt in Ruhe",
      (_s9.points[0].x, _s9.points[0].y) == (100, 100) and _s9.points[0].color == (1, 2, 3))
check("und schreibt nichts auf Platte", not Path("sequences/weg/sequence.json").exists())

# Gegenprobe: dieselbe Runde, übernommen.
_ruesten(_s9)
_quiet(_correct, _s9, 1, 640, 480, (99, 99, 99))
_stop(_s9, "übernommen")
check("übernommen wandert die Stelle in den Punkt",
      (_s9.points[0].x, _s9.points[0].y) == (640, 480))
check("und JETZT steht sie auf Platte", Path("sequences/weg/sequence.json").exists())
check("hatte der Punkt eine Farbe, zieht die gemessene mit",
      _s9.points[0].color == (99, 99, 99))

# Ein Punkt OHNE Farbe bekommt beim Übernehmen keine: sonst schliche sich
# ein Farb-Trigger ein, den niemand gesetzt hat (dieselbe Regel wie walk).
_s9b = _simple(_ST(), "Ohne", [_point(1, 100, 100)])
_quiet(_correct, _s9b, 1, 300, 300, (99, 99, 99))
_stop(_s9b, "übernommen")
check("ein Punkt ohne Farbe bekommt keine",
      (_s9b.points[0].x, _s9b.points[0].y) == (300, 300) and _s9b.points[0].color is None)

# Das Beenden des Programms ist kein Übernehmen.
_s10 = _simple(_ST(), "Quit", [_point(1, 100, 100), _point(2, 200, 200)])
_quiet(_correct, _s10, 1, 4444, 55, None)
_hd.handle_quit(_s10)
check("das Beenden des Programms verwirft die Runde", _s10.reclick_active is False)
check("und lässt die Punkte stehen", (_s10.points[0].x, _s10.points[0].y) == (100, 100))

# Und der Weg des geschlossenen Fensters: verwerfen=1 im Briefkasten-Befehl.
from autoclicker.handlers import command_reclick_stop as _bns

_s11 = _simple(_ST(), "Studio", [_point(1, 100, 100), _point(2, 200, 200)])
_quiet(_correct, _s11, 1, 700, 700, None)
_bns(_s11, {"discard": "1", "reason": "window"})
check("der Studio-Abbruch verwirft", (_s11.points[0].x, _s11.points[0].y) == (100, 100))
check("und beendet die Runde", _s11.reclick_active is False)

import io as _io_nk
import contextlib as _cl_nk


def _discard_text(reason):
    st = _simple(_ST(), "Grund", [_point(1, 10, 10), _point(2, 20, 20)])
    buffer = _io_nk.StringIO()
    with _cl_nk.redirect_stdout(buffer):
        _bns(st, dict({"discard": "1"}, **({"reason": reason} if reason else {})))
    return buffer.getvalue()


_txt_button = _discard_text("button")
_txt_window = _discard_text("window")
check("der Verwerfen-Knopf behauptet kein geschlossenes Fenster",
      "geschlossen" not in _txt_button and "verworfen" in _txt_button.lower())
check("das geschlossene Fenster sagt genau das",
      "Studio geschlossen" in _txt_window)
check("ohne Grund gilt der Knopf, nicht das Fenster",
      "geschlossen" not in _discard_text(None))


# ---------------------------------------------------------------------------
section("Nachklicken: Konsole und Studio nennen dieselben Tasten")

# Zwei Listen derselben Griffe sind zwei Stellen, an denen eine Änderung
# vergessen wird — und die Runde wird an beiden Orten nachgeschlagen.
import re as _re_nk
_appjs = (Path(_nk.__file__).resolve().parent
          / "sequence_studio" / "web" / "app.js").read_text(encoding="utf-8")
_js_block = _appjs[_appjs.index("const TOOLS_KEYS"):_appjs.index("const TOOLS_STEPS")]
_js_keys = _re_nk.findall(r'\["(CTRL\+ALT\+\w)",\s*"([^"]+)"', _js_block)
check("das Studio nennt dieselben vier Tasten in derselben Reihenfolge",
      _js_keys == [(t_[0], t_[1]) for t_ in _nk.KEYS])
check("und CTRL+ALT+J ist das Übernehmen",
      _nk.KEYS[-1][0] == "CTRL+ALT+J" and "übernehm" in _nk.KEYS[-1][1])


# ---------------------------------------------------------------------------
section("Nachklicken: das Studio sieht, was die Runde gerade macht")

# Die Runde laeuft im HAUPTPROZESS (dort haengt der Maus-Hook), bedient wird sie
# oft aus dem Studio. Ohne den Rueckkanal stand dort nur "gestartet".


def _state():
    with open(".reclick.json", "r", encoding="utf-8") as f:
        return _json.load(f)


_s12 = _simple(_ST(), "Sicht", [_point(1, 100, 100, (10, 20, 30)), _point(2, 200, 200),
                                _point(3, 300, 300)])
_st0 = _state()
check("das Ruesten schreibt sofort einen Stand", _st0["active"] is True)
check("mit Gesamtzahl und ohne geprüften Punkt",
      _st0["total"] == 3 and _st0["index"] == 0)
check("und dem Punkt, der als Erstes dran ist",
      _st0["point"]["id"] == 1 and _st0["point"]["x"] == 100)
check("die Farbe kommt mit, wenn der Punkt eine hat",
      _st0["point"]["color"] == [10, 20, 30])

_quiet(_correct, _s12, 1, 150, 160, (44, 55, 66))
_st1 = _state()
check("der erledigte steht im Verlauf, mit alter und neuer Stelle",
      [v["kind"] for v in _st1["history"]] == ["placed"]
      and _st1["history"][0]["old"] == [100, 100]
      and _st1["history"][0]["new"] == [150, 160])
check("und zählt als geprüft", _st1["index"] == 1)

# **Das ist der Grund fuer `reclick_history`**: ein bestaetigter Punkt landet
# bewusst NICHT in `reclick_set` — ableiten liesse sich "passt" also nicht.
_quiet(_correct, _s12, 2, 200, 200, None)
_st2 = _state()
check("ein bestaetigter Punkt heisst 'passt'",
      [v["kind"] for v in _st2["history"]] == ["placed", "fits"])
check("und zaehlt trotzdem nicht als Aenderung", _st2["changed"] == 1)

# Wartet der Lauf auf einen Klick, sagt der Stand, an welchem Punkt und warum.
with _s12.lock:
    _s12.reclick_current = 3
    _s12.reclick_check = (3, (1, 2, 3))
_nk._write_status(_s12)
_st3 = _state()
check("der wartende Punkt ist als geändert markiert, mit gesehener Farbe",
      _st3["point"]["id"] == 3 and _st3["point"].get("changed") is True
      and _st3["point"]["seen"] == [1, 2, 3])
with _s12.lock:
    _s12.reclick_check = None

_quiet(_stop, _s12, "Lauf durch", apply_result=False)
_st4 = _state()
check("die abgeschlossene Runde bleibt lesbar", _st4["active"] is False)
check("und sagt, warum sie zu Ende ist", _st4.get("reason") == "Lauf durch")
check("der Verlauf ueberlebt das Ende vollstaendig", len(_st4["history"]) == 2)
check("waehrend der State selbst geraeumt ist",
      _s12.reclick_history == [] and _s12.reclick_active is False)

# Zurueck heisst zurueck — auch in der Anzeige.
_s13 = _simple(_ST(), "Zurueck", [_point(1, 100, 100), _point(2, 200, 200)])
_quiet(_correct, _s13, 1, 400, 400, None)
_quiet(_returned, _s13)
check("zurueck nimmt den Eintrag wieder heraus",
      _s13.reclick_history == [] and _s13.reclick_index == 0 and _s13.reclick_set == [])
check("und der Punkt wird beim nächsten Mal von Hand gefragt", 1 in _s13.reclick_manual)
_quiet(_stop, _s13, "Test", apply_result=False)


# ---------------------------------------------------------------------------
section("Nachklicken: ein gescheitertes Speichern heisst nicht „gespeichert“")

# `save_sequence_file` meldet seinen Fehler selbst — aber darunter stand
# trotzdem „N Punkt(e) neu gesetzt und gespeichert", und `.reclick.json` sagte
# dem Studio `applied: True` ueber einer Datei, die nie geschrieben wurde. Im
# Speicher sind die Punkte dann gesetzt, auf der Platte nicht: der naechste
# Start klickt daneben, und niemand hat es gesagt.
import json as _json_sv
import io as _io_sv
import contextlib as _cl_sv
import autoclicker.persistence.sequences as _pseq

_sandbox_sv = tempfile.mkdtemp(prefix="nachklick_speichern_")
_cwd_sv = _os.getcwd()
_os.chdir(_sandbox_sv)
try:
    Path("sequences").mkdir()

    def _round(save_ok: bool):
        st = _ST()
        _active(st, _SEQ(name="Platte", loop_phases=[_PHASE(name="A", steps=[
            _STEP(point_id=1), _STEP(point_id=2)])]),
               [_point(1, 100, 100), _point(2, 200, 200)])
        _ruesten(st)
        _quiet(_correct, st, 1, 640, 480, None)
        old_write = _pseq.atomic_write
        if not save_ok:
            def _broken(*a, **k):
                raise OSError("Platte voll")
            _pseq.atomic_write = _broken
        buffer = _io_sv.StringIO()
        try:
            with _cl_sv.redirect_stdout(buffer):
                _stop(st, "übernommen")
        finally:
            _pseq.atomic_write = old_write
        with open(_nk.RECLICK_STATUS_FILE, "r", encoding="utf-8") as f:
            status = _json_sv.load(f)
        return buffer.getvalue(), status

    _txt_ok, _st_ok = _round(True)
    check("geglueckt: die Meldung sagt gespeichert", "gespeichert." in _txt_ok)
    check("und der Stand fuer das Studio sagt applied",
          _st_ok["active"] is False and _st_ok["applied"] is True)

    _txt_bad, _st_bad = _round(False)
    check("gescheitert: die Meldung sagt NICHT gespeichert",
          "NICHT gespeichert" in _txt_bad and "und gespeichert." not in _txt_bad)
    check("und nennt den Weg, es nachzuholen", "CTRL+ALT+E" in _txt_bad)
    check("der Stand fuer das Studio sagt applied: False",
          _st_bad["active"] is False and _st_bad["applied"] is False)
finally:
    _os.chdir(_cwd_sv)


# ---------------------------------------------------------------------------
section("Nachklicken aus dem Studio: der Hauptprozess sieht das Ergebnis")

# Die Runde aus dem Studio arbeitet auf einer eigenen Kopie von der Platte
# (`command_reclick` laedt die Datei, die geladene Sequenz wechselt nicht). War
# dieselbe Sequenz hier geladen, hielt der Speicher nach dem Übernehmen die
# ALTEN Stellen: ein Start per Hotkey klickte daneben, und das naechste
# `save_points()` (CTRL+ALT+A, CTRL+ALT+U, Editor `done`) schrieb sie zurueck.
import contextlib as _cl_st
import io as _io_st
from autoclicker.persistence import (
    activate_sequence as _activate_st, load_sequence_file as _load_st,
    save_points as _save_points_st, save_sequence_file as _save_st,
    sequence_file as _file_st,
)

_cwd_st = _os.getcwd()
_sandbox_st = tempfile.mkdtemp(prefix="nachklick_studio_")
_os.chdir(_sandbox_st)
try:
    _path_st = _file_st("Farm")
    _path_st.parent.mkdir(parents=True)
    _save_st(_SEQ(name="Farm", loop_phases=[_PHASE(name="A", steps=[_STEP(point_id=1)])],
                  points=[_point(1, 10, 10)]), _path_st)
    _s_st = _ST()
    _s_st.config.window_focus_title = ""               # kein Fensterfilter im Test
    with _cl_st.redirect_stdout(_io_st.StringIO()):
        _activate_st(_s_st, _load_st(_path_st))             # Hauptprozess hat Farm geladen
        _ruesten(_s_st, _load_st(_path_st))                 # Runde aus dem Studio: eigene Kopie
        _correct(_s_st, 1, 500, 500, None)
        _stop(_s_st, "übernommen")
    _disk_st = _load_st(_path_st).points[0]
    _mem_st = _s_st.active_sequence.points[0]
    check("übernommen steht die neue Stelle auf der Platte",
          (_disk_st.x, _disk_st.y) == (500, 500))
    check("und im Speicher des Hauptprozesses — ein Hotkey-Start klickt dort",
          (_mem_st.x, _mem_st.y) == (500, 500)
          and (_s_st.active_sequence.loop_phases[0].steps[0].x,
               _s_st.active_sequence.loop_phases[0].steps[0].y) == (500, 500))
    with _cl_st.redirect_stdout(_io_st.StringIO()):
        _save_points_st(_s_st)                              # z.B. CTRL+ALT+A danach
    _disk_st = _load_st(_path_st).points[0]
    check("das naechste Speichern im Hauptprozess dreht die Runde nicht zurueck",
          (_disk_st.x, _disk_st.y) == (500, 500))
finally:
    _os.chdir(_cwd_st)
    shutil.rmtree(_sandbox_st, ignore_errors=True)

# ---------------------------------------------------------------------------
section("Nachklicken: Warte-Punkte werden auch geprüft")

# **Gewünscht am 12.12.2026**: „die Punkte, bei denen auf die Farbe gewartet
# wird, werden beim Nachklicken nicht abgefragt.“ Ein Block, der nur wartet,
# klickt nie — `reclick_gate` sah ihn also nicht, und eine verschobene Stelle
# liess den Lauf in den Timeout laufen. Geändert werden dabei nur Koordinaten
# und Farbe des Punkts, nichts am Block.
_wseq = _SEQ(name="Warten", loop_phases=[_PHASE(name="A", steps=[
    _STEP(point_id=4, wait_only=True, wait_condition=_WAIT(point_id=7)),
    _STEP(point_id=8, wait_condition=_WAIT(point_id=6, check_only=True)),
    _STEP(point_id=9),
])])
_wk, _wo = _klickpunkte(_wseq)
check("der Punkt, auf dessen Farbe gewartet wird, wird geprüft", 7 in _wk)
check("in der Reihenfolge des Laufs: das Warten vor dem Klick danach",
      _wk.index(7) < _wk.index(9))
check("eine einmalige Farbprüfung zählt nicht als Warten", 6 not in _wk and 6 in _wo)

import autoclicker.runtime.steps as _steps_w
from autoclicker.runtime.debug import GATE_HOLD as _HOLD, GATE_RUN as _RUN, \
    GATE_SKIP as _SKIP


class _Img:
    def __init__(self, color):
        self.color = color

    def getpixel(self, _xy):
        return self.color


_wscreen = {}
_real_shot, _real_crop, _real_pil = (_steps_w.take_screenshot, _steps_w.pixel_crop,
                                     _steps_w.PILLOW_AVAILABLE)
_steps_w.take_screenshot = lambda region: (
    _Img(_wscreen[(region[0], region[1])]) if (region[0], region[1]) in _wscreen else None)
_steps_w.pixel_crop = lambda x, y: None
_steps_w.PILLOW_AVAILABLE = True


def _wait_round(steps, points):
    """Eine gerüstete Runde samt Kopie, wie sie `_launch_run` anlegt."""
    st = _ST()
    st.config.pixel_check_interval = 0.01
    st.config.pixel_wait_tolerance = 10
    seq = _SEQ(name="W", loop_phases=[_PHASE(name="A", steps=steps)])
    _active(st, seq, points)
    _quiet(_ruesten, st)
    run = _nk.run_copy(seq)
    from autoclicker.persistence.sequences import resolve as _res
    _res({p.id: p for p in run.points}, run, quiet=True)
    st.reclick_run = run
    st.color_gate = _nk.reclick_color_gate
    return st, run


def _run_wait(st, step):
    return _quiet(_steps_w._execute_wait_for_color, st, step, 1, 1, "A")


def _later_click(st, x, y, color):
    """Klickt, sobald der Lauf am Warte-Punkt wartet — aus einem Thread."""
    def go():
        for _ in range(500):
            with st.lock:
                if st.reclick_check is not None:
                    break
            _time.sleep(0.01)
        _time.sleep(0.05)
        _click(st, x, y, color)
    t = _th.Thread(target=go, daemon=True)
    t.start()
    return t


try:
    # 1. Die Farbe kommt von selbst: der Punkt gilt als bestätigt.
    _wscreen.clear()
    _wscreen[(100, 100)] = (200, 0, 0)
    _st1, _run1 = _wait_round([_STEP(wait_only=True, wait_condition=_WAIT(point_id=1))],
                              [_point(1, 100, 100, (200, 0, 0))])
    _g1 = _run_wait(_st1, _run1.loop_phases[0].steps[0])
    check("kommt die Farbe, läuft das Warten normal durch", _g1 == _RUN)
    check("und der Punkt zählt als selbst bestätigt", 1 in _st1.reclick_done
          and ("auto" in [k for i, k in _st1.reclick_history if i == 1]))
    check("geschrieben ist nichts", _st1.reclick_set == [])

    # 2. Die Farbe kommt nicht, die Zeitgrenze ist längst um: kein Timeout,
    #    der Lauf wartet auf den Klick — und der setzt nur die Stelle.
    _wscreen.clear()
    _wscreen[(300, 310)] = (200, 0, 0)
    _wc2 = _WAIT(point_id=1, timeout=0.01)
    _blk2 = _STEP(wait_only=True, wait_condition=_wc2, delay_before=0.0)
    _st2, _run2 = _wait_round([_blk2], [_point(1, 100, 100, (200, 0, 0))])
    _timeouts = []
    _real_to = _steps_w._handle_color_wait_timeout
    _steps_w._handle_color_wait_timeout = lambda *a, **k: _timeouts.append(1) or _SKIP
    try:
        _t2 = _later_click(_st2, 300, 310, (200, 0, 0))
        _g2 = _run_wait(_st2, _run2.loop_phases[0].steps[0])
        _t2.join(5)
    finally:
        _steps_w._handle_color_wait_timeout = _real_to
    check("eine abgelaufene Zeitgrenze löst in der Runde keinen Timeout aus",
          _timeouts == [])
    check("nach dem Klick ist das Warten erfüllt", _g2 == _RUN)
    check("die neue Stelle steht in der Liste der Runde",
          [(e[0], e[2]) for e in _st2.reclick_set] == [(1, (300, 310))])
    _rw = _run2.loop_phases[0].steps[0].wait_condition
    check("der Lauf wartet ab jetzt an der neuen Stelle", tuple(_rw.pixel) == (300, 310))
    check("Zeitgrenze und Typ des Blocks bleiben", _rw.timeout == 0.01
          and _run2.loop_phases[0].steps[0].wait_only)

    # 3. Farbe + Klick auf demselben Punkt: der Klick des Nutzers IST der Klick.
    _wscreen.clear()
    _st3, _run3 = _wait_round([_STEP(point_id=1, wait_condition=_WAIT(point_id=1))],
                              [_point(1, 100, 100, (200, 0, 0))])
    _t3 = _later_click(_st3, 400, 400, (200, 0, 0))
    _g3 = _run_wait(_st3, _run3.loop_phases[0].steps[0])
    _t3.join(5)
    check("bei Farbe + Klick auf dem Punkt wird nicht noch einmal geklickt", _g3 == _SKIP)

    # 4. Ausserhalb der Runde fragt die Warte-Schleife niemanden.
    _st4 = _ST()
    check("ohne Runde kein Urteil", _steps_w._round_verdict(_st4, _blk2, False, True) is None)
    # 5. Solange niemand klickt: weiter warten.
    _wscreen.clear()
    _st5, _run5 = _wait_round([_STEP(wait_only=True, wait_condition=_WAIT(point_id=1))],
                              [_point(1, 100, 100, (200, 0, 0))])
    _v5 = _quiet(_nk.reclick_color_gate, _st5, _run5.loop_phases[0].steps[0], False, True)
    check("ohne Klick wartet der Lauf weiter, auch nach der Zeitgrenze", _v5 == _HOLD)
    check("und der Zeiger steht auf der gespeicherten Stelle", _jumped[-1] == (100, 100))
finally:
    _steps_w.take_screenshot, _steps_w.pixel_crop, _steps_w.PILLOW_AVAILABLE = (
        _real_shot, _real_crop, _real_pil)

_os.chdir(_cwd)
shutil.rmtree(_sandbox, ignore_errors=True)


# ---------------------------------------------------------------------------
section("Nachklicken: die Runde lernt keine Items")

# Die Runde schreibt erst beim Übernehmen, und nur Punkte. Ein Item-Scan mit
# „Unbekannte lernen“ schrieb in der Runde trotzdem neue Items in seine Datei —
# am 12.12.2026 aus Slots, die nach einem Umbau neben dem Inventar lagen.
from autoclicker.runtime import item_scan as _scan_l
from autoclicker.models import ItemScanConfig as _ISC, ItemSlot as _ISL

_st_l = _ST()
_st_l.item_scans["S"] = _ISC(name="S", slots=[_ISL(name="A", scan_region=(0, 0, 10, 10),
                                                    click_pos=(5, 5))],
                             items=[], learn_unknown=True)
_plan_l = _quiet(_scan_l._plan_scan, _st_l, "S")
check("ausserhalb der Runde lernt der Scan wie eingestellt",
      _plan_l is not None and _plan_l.learn_unknown is True)
_st_l.reclick_active = True
_plan_l = _quiet(_scan_l._plan_scan, _st_l, "S")
check("in der Runde lernt er nicht", _plan_l is not None and _plan_l.learn_unknown is False)
check("und die Einstellung des Scans bleibt, wie sie ist",
      _st_l.item_scans["S"].learn_unknown is True)


# ---------------------------------------------------------------------------
section("Nachklicken: jeden Punkt von Hand")

# Gemeldet am 13.12.2026: „die Punkte, die automatisch geprüft worden sind …
# konnte ich nicht ändern, ich wollte sie noch ein wenig besser platzieren.“
# Selbst bestätigt hiess: kein Halt, also auch keine Gelegenheit. Die Wahl
# „jeden von Hand“ fragt jeden Punkt — auch einen, dessen Farbe stimmt.
_real_px_h, _real_wait_h = _nk.get_screen_pixel, _nk.AUTO_WAIT
_nk.get_screen_pixel = lambda x, y: (200, 10, 10)     # jede Stelle stimmt
_nk.AUTO_WAIT = 0.0
try:
    def _hand_state(by_hand):
        st = _ST()
        seq = _SEQ(name="Hand", loop_phases=[_PHASE(name="A", steps=[
            _STEP(point_id=1), _STEP(point_id=2)])])
        _active(st, seq, [_point(1, 100, 100, (200, 10, 10)),
                          _point(2, 300, 300, (200, 10, 10))])
        _quiet(_ruesten, st, seq, by_hand)
        st.reclick_run = _nk.run_copy(seq)
        return st

    _sh0 = _hand_state(False)
    check("ohne die Wahl fragt die Runde keinen Punkt von Hand",
          _sh0.reclick_manual == set() and _sh0.reclick_by_hand is False)
    check("und eine stimmende Stelle bestätigt sie selbst",
          _gate(_sh0, 1) == "click" and _sh0.reclick_history == [(1, "auto")])

    _sh = _hand_state(True)
    check("mit der Wahl ist jeder Punkt von Hand", _sh.reclick_manual == {1, 2})
    check("und der Stand sagt es dem Studio", _nk._status_data(_sh)["by_hand"] is True)
    # Eine stimmende Stelle: der Lauf hält trotzdem an, und der Klick daneben
    # setzt sie neu.
    _jumped.clear()
    _th1 = _answer(_sh, (104, 98, (201, 11, 9)))
    check("auch eine stimmende Stelle klickt der Lauf nicht selbst",
          _gate(_sh, 1) == "done")
    _th1.join(5)
    check("der Zeiger stand auf der alten Stelle", _jumped == [(100, 100)])
    check("die bessere Stelle ist gesetzt",
          [(e[0], e[2]) for e in _sh.reclick_set] == [(1, (104, 98))])
    check("und gilt als gesetzt, nicht als selbst bestätigt",
          _sh.reclick_history == [(1, "placed")])
    check("danach fragt der Lauf ihn nicht noch einmal", _gate(_sh, 1) == "click")
    # Das Studio darf beim Fragen nicht „Geändert“ melden: die Stelle stimmt ja.
    with _sh.lock:
        _sh.reclick_current = 2
        _sh.reclick_check = (2, None)
    _pt = _nk._status_data(_sh)["point"]
    check("ein von Hand gefragter Punkt heisst im Studio „von Hand“",
          _pt.get("hand") is True)
    with _sh.lock:
        _sh.reclick_check = None
    _sh.reclick_manual.discard(2)
    check("ein selbst geprüfter heisst es nicht",
          "hand" not in _nk._status_data(_sh)["point"])
finally:
    _nk.get_screen_pixel, _nk.AUTO_WAIT = _real_px_h, _real_wait_h

# Warte-Punkte: die Farbe kommt, und trotzdem hält der Lauf an, bis geklickt ist.
_sw = _ST()
_sw_seq = _SEQ(name="HandW", loop_phases=[_PHASE(name="A", steps=[
    _STEP(wait_only=True, wait_condition=_WAIT(point_id=1))])])
_active(_sw, _sw_seq, [_point(1, 100, 100, (200, 0, 0))])
_quiet(_ruesten, _sw, _sw_seq, True)
_sw.reclick_run = _nk.run_copy(_sw_seq)
_blk_w = _sw.reclick_run.loop_phases[0].steps[0]
_v_w = _quiet(_nk.reclick_color_gate, _sw, _blk_w, True, False)
check("ein Warte-Punkt von Hand wartet weiter, auch wenn die Farbe kommt",
      _v_w == _HOLD and 1 not in _sw.reclick_done)
check("und das Studio sieht: wartet auf deinen Klick",
      _nk._status_data(_sw)["point"].get("hand") is True
      and _nk._status_data(_sw)["point"].get("wait") is True)
_click(_sw, 110, 105, (201, 0, 0))
_v_w2 = _quiet(_nk.reclick_color_gate, _sw, _blk_w, True, False)
check("der Klick setzt die Stelle und erfüllt das Warten",
      _v_w2 == _RUN and _sw.reclick_history == [(1, "placed")])
