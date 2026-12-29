"""Item-Scans in der Klick-Runde: sagen, warum nichts gefunden wurde.

Der Fall, für den es das gibt: ein Spiel-Update zeigt 14 statt 13 Slots je
Reihe, jeder Slot rückt um eine andere Strecke, und der Scan findet nichts mehr.
Die Runde richtet die Slots dann selbst aus — aber nur, wenn eindeutig ist,
welcher welcher ist. Alles andere beendet den Lauf mit einem Grund.

Gemessen wird mit einer gezeichneten Szene statt eines Screenshots; gesucht und
erkannt wird mit demselben Code wie im Spiel.
"""
import contextlib as _cl
import io as _io
import json as _json
import random as _random
import time as _time
from pathlib import Path
from types import SimpleNamespace as _NS

from ._harness import check, section

import autoclicker.editors._round_scans as _rsc
import autoclicker.editors._round_shots as _rs
import autoclicker.editors.reclick as _nk
import autoclicker.handlers as _hd
import autoclicker.runtime.actions as _act
import autoclicker.runtime.item_scan as _scan
from autoclicker.editors._scan_check import (
    EMPTY, FITS, MOVED, UNCLEAR, check_slots, occupied,
)
from autoclicker.imaging import OPENCV_AVAILABLE, PILLOW_AVAILABLE, fits_template
from autoclicker.models import (
    AutoClickerState, ClickPoint, ElseConfig, ItemProfile, ItemScanConfig, ItemSlot,
    LoopPhase, Sequence, SequenceStep,
)
from autoclicker.runtime.debug import GATE_HOLD, GATE_RUN, GATE_STOP


def _quiet(fn, *args, **kwargs):
    with _cl.redirect_stdout(_io.StringIO()):
        return fn(*args, **kwargs)


def _state():
    """Ohne die Pausen zwischen Slots und nach einem Klick: das Spiel braucht sie, die
    gezeichnete Szene nicht. Sie waren 28 der 32 Sekunden dieses Moduls."""
    state = AutoClickerState()
    state.config.scan_slot_delay = state.config.scan_item_click_delay = 0
    return state


# ---------------------------------------------------------------------------
section("Scan-Prüfung: ein gleichmässig kleinerer Slot passt zu seiner Vorlage")

check("gleich gross passt", fits_template((62, 57), (62, 57)))
check("in beiden Richtungen um denselben Faktor kleiner passt",
      fits_template((62, 57), (60, 55)) and fits_template((62, 57), (53, 48)))
check("zwei Flächen mit verschieden hohen Slots passen nicht zueinander",
      not fits_template((62, 57), (62, 60)) and not fits_template((62, 60), (62, 57)))
check("viel grösser oder kleiner passt nicht",
      not fits_template((62, 57), (93, 86)) and not fits_template((62, 57), (31, 28)))
check("eine fehlende Vorlage passt nie", not fits_template(None, (62, 57)))


_GROUND, _SLOT = (24, 28, 38), (30, 127, 106)
_SIZE = (1500, 700)


def _pattern(number):
    """Ein Symbol, das keinem anderen gleicht: Kacheln in zufälligen Farben."""
    from PIL import Image
    rng = _random.Random(number)
    picture = Image.new("RGB", (5, 5))
    picture.putdata([(rng.randrange(120, 256), rng.randrange(0, 90), rng.randrange(0, 256))
                     for _ in range(25)])
    return picture


def _cell(index, columns, x0, y0, step):
    row, col = divmod(index, columns)
    return x0 + round(col * step[0]), y0 + round(row * step[1])


def _scene(columns=13, count=26, x0=200, y0=150, step=(79, 94), slot=(62, 57), items=None):
    """Ein Fenster mit einem Inventar; `items`: {Platz: Symbol-Nummer}."""
    from PIL import Image, ImageDraw
    picture = Image.new("RGB", _SIZE, _GROUND)
    draw = ImageDraw.Draw(picture)
    for index in range(count):
        x, y = _cell(index, columns, x0, y0, step)
        draw.rectangle((x, y, x + slot[0] - 1, y + slot[1] - 1), fill=_SLOT)
        number = (items or {}).get(index)
        if number is not None:
            side = round(slot[0] * 0.6)
            symbol = _pattern(number).resize((side, side), Image.NEAREST)
            picture.paste(symbol, (x + (slot[0] - side) // 2, y + (slot[1] - side) // 2))
    return picture


def _slots(columns=13, count=26, x0=200, y0=150, step=(79, 94), slot=(62, 57), off=()):
    slots = []
    for index in range(count):
        x, y = _cell(index, columns, x0, y0, step)
        slots.append(ItemSlot(name=f"Slot {index + 1}", id=index + 1,
                              scan_region=(x, y, x + slot[0], y + slot[1]),
                              click_pos=(x + slot[0] // 2, y + slot[1] // 2),
                              slot_color=_SLOT, enabled=index not in off))
    return slots


if not (OPENCV_AVAILABLE and PILLOW_AVAILABLE):
    print("  ----  Scan-Prüfung übersprungen (Pillow oder OpenCV fehlt)")
else:
    from PIL import ImageDraw as _Draw

    # -----------------------------------------------------------------------
    section("Scan-Prüfung: liegen die Slots noch, wo der Scan sie sucht?")

    _saved = _slots()
    _r = check_slots(_scene(), (0, 0), _saved)
    check("unverändert: sie sitzen", _r.verdict == FITS and len(_r.found) == 26)
    check("zwei Pixel daneben kostet keinen Treffer und zählt als sitzt",
          check_slots(_scene(x0=202, y0=151), (0, 0), _saved).verdict == FITS)

    def _targets(result):
        return [region for _slot, region, _click in result.plan.moves] if result.plan else []

    _r = check_slots(_scene(x0=220, y0=157), (0, 0), _saved)
    check("gemeinsam verschoben: neu ausgerichtet, auf den Pixel",
          _r.verdict == MOVED and _targets(_r) == [s.scan_region for s in _slots(x0=220, y0=157)])
    # Eine Aufnahme beginnt selten bei (0, 0): links vom Hauptmonitor ist es negativ.
    _shifted = check_slots(_scene(x0=220, y0=157), (-1800, -300), _slots(x0=-1600, y0=-150))
    check("gerechnet wird in Bildschirm-Pixeln, auch bei negativen",
          _shifted.verdict == MOVED and _targets(_shifted)[0][:2] == (-1580, -143))

    # Der gemeldete Fall: 14 statt 13 je Reihe, alles etwas kleiner.
    _new = {"columns": 14, "x0": 190, "y0": 140, "step": (76, 90), "slot": (60, 55)}
    _r = check_slots(_scene(**_new), (0, 0), _saved)
    _want = [s.scan_region for s in _slots(**_new)]
    check("eine Spalte mehr: gezählt wird im Lesefluss, der 14. rückt in die erste Reihe",
          _r.verdict == MOVED and _r.plan.columns == 14
          and all(max(abs(a - b) for a, b in zip(got, want)) <= 1
                  for got, want in zip(_targets(_r), _want)))
    _first = _targets(_r)[0]
    check("und auch 3 % kleinere Slots werden kleiner gesetzt, sonst scannt der Rand mit",
          (_first[2] - _first[0], _first[3] - _first[1]) == (60, 55))

    # Ein Symbol, das seinen Slot fast ganz verdeckt, fehlt der Suche. Ohne die
    # Rand-Prüfung begönne das Raster eine Spalte zu spät.
    _hidden = _scene(x0=220, y0=157)
    for _row in (0, 1):
        _x, _y = _cell(_row * 13, 13, 220, 157, (79, 94))
        _Draw.Draw(_hidden).rectangle((_x + 4, _y, _x + 61, _y + 56), fill=(200, 40, 90))
    _r = check_slots(_hidden, (0, 0), _saved)
    check("eine verdeckte Randspalte wird am Rest ihrer Farbe erkannt",
          _r.verdict == MOVED
          and _targets(_r)[0][0] == 220 and _targets(_r)[12][0] == 220 + 12 * 79)
    # Nur ein Hauch der Farbe: da weiss niemand, ob dort ein Slot liegt.
    _faint = _scene(x0=220, y0=157)
    _Draw.Draw(_faint).rectangle((220 - 79, 157, 220 - 79 + 11, 157 + 11), fill=_SLOT)
    check("ist am Rand nicht sicher, ob dort ein Slot liegt, wird nichts ausgerichtet",
          check_slots(_faint, (0, 0), _saved).verdict == UNCLEAR)

    _two = _scene(x0=420, y0=20)
    _two.paste(_scene(x0=0, y0=0).crop((0, 0, 1120, 170)), (20, 350))
    _r = check_slots(_two, (0, 0), _slots(x0=200, y0=185))
    check("zwei gleiche Flächen gleich weit weg: keine wird geraten",
          _r.verdict == UNCLEAR and "mehrere Flächen" in _r.text)
    _shop = _scene(x0=220, y0=157)
    _shop.paste(_scene(columns=4, count=4, x0=0, y0=0).crop((0, 0, 310, 70)), (900, 560))
    check("ein kleines Feld in derselben Farbe daneben stört nicht",
          check_slots(_shop, (0, 0), _saved).verdict == MOVED)
    check("ein einzelner sichtbarer Slot an neuer Stelle reicht nicht",
          check_slots(_scene(count=1, x0=500, y0=400), (0, 0), _saved).verdict == UNCLEAR)
    check("kein Slot zu sehen: leer",
          check_slots(_scene(count=0), (0, 0), _saved).verdict == EMPTY)
    check("wo noch einer liegt, sagt occupied()",
          [s.name for s in occupied(_saved, check_slots(_scene(count=3), (0, 0), _saved).found)]
          == ["Slot 1", "Slot 2", "Slot 3"])

    # -----------------------------------------------------------------------
    section("Scan-Prüfung: was die Runde daraus macht")

    _bow, _ring, _stone = 11, 22, 33        # Symbol-Nummern
    _screen = [_scene()]

    def _shot(region):
        picture = _screen[0]
        return picture.crop(region) if picture is not None else None

    def _templates(owner):
        from autoclicker.persistence import sequence_templates_dir
        folder = sequence_templates_dir(owner)
        folder.mkdir(parents=True, exist_ok=True)
        from autoclicker.imaging import with_background_mask
        for number in (_bow, _ring):
            crop = _scene(items={0: number}).crop(_slots()[0].scan_region)
            with_background_mask(crop, _SLOT).save(folder / f"{number}.png")
        return folder

    def _items(min_confidence=0.9):
        return [ItemProfile(name="Bogen", template=f"{_bow}.png", min_confidence=min_confidence),
                ItemProfile(name="Ring", template=f"{_ring}.png", min_confidence=min_confidence)]

    def _round(name, items=None, slots=None):
        """Ein Zustand mit geladenem Scan „Inventar“ und eine leere Scan-Prüfung."""
        from autoclicker.persistence import save_item_scan, save_sequence_file, sequence_file
        sequence_file(name).parent.mkdir(parents=True, exist_ok=True)
        sequence = Sequence(name=name)
        _quiet(save_sequence_file, sequence, sequence_file(name))
        _templates(name)
        config = ItemScanConfig(name="Inventar", owner_sequence=name,
                                slots=slots or _slots(), items=items or _items())
        _quiet(save_item_scan, config)
        state = _state()
        state.active_sequence = sequence
        state.item_scans["Inventar"] = config
        return state, _rsc.RoundScans(_rs.RoundShots())

    def _file(name):
        from autoclicker.persistence import sequence_dir
        return sequence_dir(name) / "item_scans" / "inventar.json"

    def _ask(state, scans, seen=(), again=False, step=None, interrupted=False):
        report = _NS(seen=list(seen), interrupted=interrupted)
        step = step or SequenceStep(item_scan="Inventar")
        state.stop_event.clear()
        return _quiet(scans.check, state, step, report, again)

    _real = (_rsc.take_screenshot, _scan.take_screenshot, _rsc.get_virtual_desktop,
             _rsc.LOOK_PAUSE)
    _rsc.take_screenshot = _scan.take_screenshot = _shot
    _rsc.get_virtual_desktop = lambda: (0, 0, *_SIZE)
    _rsc.LOOK_PAUSE = 0.0
    try:
        _moved = {"x0": 235, "y0": 162}
        _st, _sc = _round("Verschoben")
        _bytes = _file("Verschoben").read_bytes()
        _screen[0] = _scene(items={3: _bow}, **_moved)
        check("verschobene Slots: ausrichten und noch einmal scannen",
              _ask(_st, _sc) == GATE_HOLD)
        _cfg = _st.item_scans["Inventar"]
        check("der Lauf scannt schon an der neuen Stelle",
              _cfg.slots[3].scan_region == _slots(**_moved)[3].scan_region
              and _cfg.slots[3].click_pos == _slots(**_moved)[3].click_pos)
        check("und findet das Item dort",
              [r[1].name for r in _quiet(_scan.execute_item_scan, _st, "Inventar")] == ["Bogen"])
        check("die Datei bleibt, bis jemand übernimmt",
              _file("Verschoben").read_bytes() == _bytes)
        _rows = _sc.entries()
        check("die Liste zeigt den Scan mit Vorher- und Nachher-Bild",
              [r["kind"] for r in _rows] == ["slots"] and _rows[0]["name"] == "Inventar"
              and set(_rows[0]["shots"]) == {"before", "after"}
              and all((_sc.shots.folder / n).exists() for n in _rows[0]["shots"].values()))
        # Der gemeldete Fall ganz: 14 je Reihe und alles 3 % kleiner. Die Vorlagen
        # sind 62×57, die Slots 60×55 — ohne Skalieren käme nichts in Frage.
        _st, _sc = _round("Vierzehn")
        _screen[0] = _scene(items={16: _ring}, **_new)
        check("14 statt 13 je Reihe und etwas kleiner: danach wird das Item erkannt",
              _ask(_st, _sc) == GATE_HOLD
              and [r[1].name for r in _quiet(_scan.execute_item_scan, _st, "Inventar")]
              == ["Ring"] and "14 statt 13" in _sc.notes[0]["text"])
        check("im selben Block richtet sie nicht noch einmal aus",
              _ask(*_round("Nochmal"), again=True) == GATE_STOP)

        _st, _sc = _round("Leer")
        _screen[0] = _scene(count=0)
        check("gar kein Slot zu sehen: der Lauf endet", _ask(_st, _sc) == GATE_STOP
              and _st.stop_event.is_set() and "Inventar" in _sc.notes[0]["text"])
        check("und der Grund nennt den Scan", "Inventar" in _sc.stopped)
        _st, _sc = _round("Leer mit ELSE")
        _else = SequenceStep(item_scan="Inventar", else_config=ElseConfig(action="skip"))
        check("hat der Block ein ELSE, ist ein leeres Inventar vorgesehen",
              _ask(_st, _sc, step=_else) == GATE_RUN and not _st.stop_event.is_set())
        _st, _sc = _round("Leer geräumt")
        check("ein Treffer ist immer in Ordnung",
              _ask(_st, _sc, seen=[(None, object(), None)]) == GATE_RUN and not _sc.notes)
        check("hat der Scan schon getroffen, ist das Inventar danach eben leer",
              _ask(_st, _sc) == GATE_RUN and not _sc.found)
        _ask(_st, _sc)
        check("derselbe Hinweis steht nur einmal da", len(_sc.notes) == 1)

        # Das Inventar geht gerade erst auf: der zweite Blick zählt.
        _st, _sc = _round("Geht auf")
        _pictures = [_scene(count=0), _scene(items={3: _bow})]
        _rsc.take_screenshot = lambda region: (
            _pictures.pop(0) if len(_pictures) > 1 else _pictures[0]).crop(region)
        check("kommt das Inventar einen Moment später, wird noch einmal gescannt",
              _ask(_st, _sc) == GATE_HOLD and "zu früh" in _sc.notes[0]["text"])
        _rsc.take_screenshot = _shot

        _st, _sc = _round("Fremdes")
        _screen[0] = _scene(items={3: _stone})
        check("nur fremde Items: ein Hinweis, der Lauf geht weiter",
              _ask(_st, _sc) == GATE_RUN and _sc.notes[0]["kind"] == "hint" and not _sc.found)
        _st, _sc = _round("Ausgeschaltet", slots=_slots(off={0, 1}))
        _screen[0] = _scene(count=2, items={0: _bow})
        check("liegt nur in ausgeschalteten Slots etwas, sagt sie das",
              _ask(_st, _sc) == GATE_RUN and "eingeschalteten" in _sc.notes[0]["text"])

        # Dasselbe Item, aber ein Viertel des Symbols hat sich geändert.
        _st, _sc = _round("Knapp", items=_items(min_confidence=0.97))
        _screen[0] = _scene(items={3: _bow})
        _x, _y = _cell(3, 13, 200, 150, (79, 94))
        _Draw.Draw(_screen[0]).rectangle((_x + 12, _y + 10, _x + 22, _y + 20), fill=(90, 60, 200))
        check("knapp verfehlt: Ende mit Item, Slot und Prozentwert",
              _ask(_st, _sc) == GATE_STOP
              and all(t in _sc.notes[0]["text"] for t in ("Bogen", "Slot 4", "97%")))

        _st, _sc = _round("Andere Grösse", slots=_slots(slot=(62, 48)))
        _screen[0] = _scene(slot=(62, 48), items={3: _bow})
        check("passt keine Vorlage zur Slot-Grösse, steht beides da",
              _ask(_st, _sc) == GATE_STOP and "62×48" in _sc.notes[0]["text"]
              and "62×57" in _sc.notes[0]["text"])

        _st, _sc = _round("Ohne Scan")
        _st.item_scans.clear()
        check("einen Scan, den es nicht gibt, nennt sie beim Namen",
              _ask(_st, _sc) == GATE_STOP and "gibt es nicht" in _sc.notes[0]["text"])
        _st, _sc = _round("Ohne Fenster")
        _st.item_scans["Inventar"].capture_window_title = "Gibt Es Nicht 4711"
        _st.item_scans["Inventar"].capture_window_rect = (0, 0, *_SIZE)
        check("fehlt das Spielfenster, steht sein Titel da",
              _ask(_st, _sc) == GATE_STOP and "Gibt Es Nicht 4711" in _sc.notes[0]["text"])
        _st, _sc = _round("Gestoppt")
        _screen[0] = _scene(count=0)
        check("nach einem abgebrochenen Scan wird nichts gedeutet",
              _ask(_st, _sc, interrupted=True) == GATE_RUN and not _sc.notes)

        # Sagt die Runde Stopp, darf das ELSE des Blocks nicht mehr feuern.
        from autoclicker.runtime import steps as _steps
        _keep = (_steps.execute_item_scan, _steps.execute_else_action)
        _fired = []
        _steps.execute_item_scan = lambda *a, **k: []
        _steps.execute_else_action = lambda *a, **k: _fired.append(1) or True
        _st, _sc = _round("ELSE")
        _results = []
        try:
            for _verdict in (GATE_STOP, GATE_RUN):
                _st.scan_gate = lambda state, step, report, again, v=_verdict: v
                _results.append((_quiet(_steps._item_scan_step, _st, _else, 1, 1, "A",
                                        _steps._ScanReport()),
                                 len(_fired)))
        finally:
            _steps.execute_item_scan, _steps.execute_else_action = _keep
        check("nach einem Stopp feuert das ELSE des Blocks nicht, sonst schon",
              _results == [(False, 0), (True, 1)])

        # Der Scan eines Fensters: die Slots gelten relativ zu dessen Lage.
        _st, _sc = _round("Im Fenster")
        _cfg = _st.item_scans["Inventar"]
        _cfg.capture_window_title, _cfg.capture_window_rect = "Spiel", (0, 0, *_SIZE)
        _now = (50, 30, 50 + _SIZE[0], 30 + _SIZE[1])
        _keep = (_rsc.resolve_window, _scan._window_source)
        _rsc.resolve_window = lambda *a, **k: 1
        _scan._window_source = lambda *a, **k: (_screen[0], _now)
        _screen[0] = _scene()
        _window_fits = _ask(_st, _sc, step=_else)
        _unmoved = _cfg.capture_window_rect == (0, 0, *_SIZE) and not _sc.fixes
        _screen[0] = _scene(**_moved)
        _window_moved = _ask(_st, _sc)
        _rsc.resolve_window, _scan._window_source = _keep
        check("ein verschobenes Fenster allein ist kein verschobener Slot",
              _window_fits == GATE_RUN and _unmoved)
        check("sind die Slots IM Fenster verschoben, zieht sein Anker mit",
              _window_moved == GATE_HOLD and _cfg.capture_window_rect == _now
              and _cfg.slots[0].scan_region[:2] == (235 + 50, 162 + 30))

        # -------------------------------------------------------------------
        section("Scan-Prüfung: ein echter Lauf, bis in die Datei")

        _clicked = []

        def _run(name, picture, before_scan=None):
            """Eine ganze Runde: P1 klicken, scannen, P2 klicken."""
            from autoclicker.persistence import (
                activate_sequence, load_sequence_file, save_sequence_file, sequence_file)
            _round(name)
            sequence = Sequence(
                name=name, loop_phases=[LoopPhase(name="Raid", steps=[
                    SequenceStep(point_id=1),
                    SequenceStep(item_scan="Inventar", item_scan_mode="all"),
                    SequenceStep(point_id=2)])],
                points=[ClickPoint(id=1, x=100, y=600, name="Auf", color=(200, 10, 10)),
                        ClickPoint(id=2, x=900, y=600, name="Zu", color=_GROUND)])
            _quiet(save_sequence_file, sequence, sequence_file(name))
            sequence = load_sequence_file(sequence_file(name))
            state = _state()
            state.config.failsafe_enabled = False
            state.config.window_focus_title = ""
            _quiet(activate_sequence, state, sequence)
            _screen[0] = picture
            _clicked.clear()
            with _cl.redirect_stdout(_io.StringIO()) as out:
                _nk.start_reclick(state, sequence)
                thread = state.reclick_thread
                for _ in range(500):                # P1 passt nicht: Nutzer klickt
                    if state.reclick_check is not None and state.reclick_answer is None:
                        break
                    _time.sleep(0.01)
                if before_scan:
                    before_scan()
                _nk._set_point(state, 120, 610, _GROUND)
                if thread is not None:
                    thread.join(20)
                if state.reclick_active:            # kein Thread überlebt seinen Test
                    _nk.stop_reclick(state, "Test", keep=False)
            return state, sequence, out.getvalue()

        _real_run = (_nk.get_screen_pixel, _nk.AUTO_WAIT, _nk.REACT_SECONDS,
                     _nk.install_mouse_hook, _nk.remove_mouse_hook, _nk.get_cursor_pos,
                     _nk._jump, _act.send_click, _rs.take_screenshot)
        _nk.get_screen_pixel = lambda x, y: _screen[0].getpixel((x, y))
        _nk.AUTO_WAIT = _nk.REACT_SECONDS = 0.0
        _nk.install_mouse_hook = lambda *a, **k: True
        _nk.remove_mouse_hook = lambda *a, **k: None
        _nk.get_cursor_pos = lambda: (0, 0)
        _nk._jump = lambda x, y: None
        _act.send_click = lambda x, y, *a, **k: _clicked.append((x, y)) or True
        _rs.take_screenshot = lambda region: None
        try:
            from autoclicker.persistence import load_item_scan_file, load_sequence_file
            from autoclicker.persistence import sequence_dir, sequence_file
            def _disable_slot():
                from autoclicker.persistence import save_item_scan
                config = load_item_scan_file(_file("Parallel"), "Parallel")
                config.slots[0].enabled = False
                save_item_scan(config)

            _parallel, _, _ = _run("Parallel", _scene(items={3: _bow}, **_moved), _disable_slot)
            check("auch vor dem Ausrichten deaktivierte Slots bleiben deaktiviert",
                  _parallel.reclick_review.scans.outdated([]) == "Inventar"
                  and not _quiet(_nk.apply_review, _parallel)
                  and not load_item_scan_file(_file("Parallel"), "Parallel").slots[0].enabled)
            _st, _seq, _out = _run("Raid", _scene(items={3: _bow}, **_moved))
            _at = _slots(**_moved)[3].click_pos
            check("der Lauf richtet aus, klickt das Item an der neuen Stelle und geht weiter",
                  _clicked == [_at, (900, 600)] and "Lauf durch" in _out)
            check("die Liste hat die Stelle und den Scan",
                  _st.reclick_review is not None
                  and [r["kind"] for r in _st.reclick_review.entries()] == ["moved", "slots"])
            _status = _json.loads(Path(_nk.RECLICK_STATUS_FILE).read_text(encoding="utf-8"))
            check("das Studio bekommt beide Zeilen und die Meldung",
                  len(_status["review"]) == 2 and _status["slots"] == 1
                  and _status["scans"][0]["name"] == "Inventar")
            _before = _file("Raid").read_bytes()
            check("geschrieben ist noch nichts",
                  load_item_scan_file(_file("Raid"), "Raid").slots[0].scan_region
                  == _slots()[0].scan_region)

            # Scheitert die Sequenz, darf der Scan nicht allein geschrieben sein.
            _keep_save = _nk._save_round
            _nk._save_round = lambda *a, **k: False
            check("scheitert das Speichern, ist auch der Scan der alte",
                  not _quiet(_nk.apply_review, _st) and _file("Raid").read_bytes() == _before
                  and _nk.review_open(_st))
            _nk._save_round = _keep_save

            # Jemand war inzwischen im Scans-Reiter.
            _file("Raid").write_bytes(_before + b"\n")
            check("ein inzwischen geänderter Scan wird nicht überschrieben",
                  not _quiet(_nk.apply_review, _st)
                  and "Inventar" in _st.reclick_review.summary["note"])
            _key = next(r["key"] for r in _st.reclick_review.entries() if r["kind"] == "slots")
            check("abgewählt steht er dem Rest nicht im Weg",
                  _st.reclick_review.scans.outdated([_key]) == "")
            _file("Raid").write_bytes(_before)

            check("übernehmen schreibt beides", _quiet(_nk.apply_review, _st) is True)
            _disk = load_item_scan_file(_file("Raid"), "Raid")
            check("die Slots stehen in der Scan-Datei, Namen und Items bleiben",
                  [s.scan_region for s in _disk.slots]
                  == [s.scan_region for s in _slots(**_moved)]
                  and _disk.slots[3].name == "Slot 4" and len(_disk.items) == 2)
            check("der geladene Scan ist derselbe Stand",
                  _st.item_scans["Inventar"].slots[0].scan_region == _disk.slots[0].scan_region)
            _points = {p.id: p for p in load_sequence_file(sequence_file("Raid")).points}
            check("die Stelle steht in der Sequenz", (_points[1].x, _points[1].y) == (120, 610))
            from PIL import Image as _Image
            _path = sequence_dir("Raid") / "bilder" / "inventar.png"
            _photo = _Image.open(_path) if _path.exists() else None
            if _photo is not None:
                _photo.load()
            check("der gemerkte Bildschirm des Scans ist der neue",
                  _photo is not None and _photo.getpixel(
                      (235 - int(_photo.text["left"]), 162 - int(_photo.text["top"]))) == _SLOT)

            # Abgewählt heisst abgewählt — auch für den Scan.
            _st, _seq, _out = _run("Raid ab", _scene(items={3: _bow}, **_moved))
            _before = _file("Raid ab").read_bytes()
            _key = next(r["key"] for r in _st.reclick_review.entries() if r["kind"] == "slots")
            _quiet(_nk.apply_review, _st, [_key])
            check("abgewählte Slots bleiben, wie sie waren",
                  _file("Raid ab").read_bytes() == _before and not _nk.review_open(_st))

            # Der Scan scheitert: Ende mit Grund, aber P1 ist nicht verloren.
            _st, _seq, _out = _run("Raid leer", _scene(count=0))
            check("ein Scan, der nicht weiterkommt, beendet den Lauf mit Grund",
                  "Scan „Inventar“ braucht dich" in _out and (900, 600) not in _clicked)
            _rows = _st.reclick_review.entries() if _st.reclick_review else []
            check("der Grund steht vorn, die gesetzte Stelle bleibt in der Liste",
                  [r["kind"] for r in _rows] == ["problem", "moved"])
            check("CTRL+ALT+J übernimmt die Stelle trotzdem",
                  _quiet(_hd.handle_record_sequence, _st) is None
                  and {p.id: p.x for p in load_sequence_file(
                      sequence_file("Raid leer")).points}[1] == 120)
            check("nach der Runde fragt kein Scan mehr nach", _st.scan_gate is None)
        finally:
            (_nk.get_screen_pixel, _nk.AUTO_WAIT, _nk.REACT_SECONDS, _nk.install_mouse_hook,
             _nk.remove_mouse_hook, _nk.get_cursor_pos, _nk._jump, _act.send_click,
             _rs.take_screenshot) = _real_run

        # -------------------------------------------------------------------
        section("Scan-Prüfung: eine Liste, in der nur ein Grund steht")

        _st, _sc = _round("Nur Grund")
        _screen[0] = _scene(count=0)
        _ask(_st, _sc)
        from autoclicker.editors._round_result import RoundResult
        _st.reclick_review = RoundResult(
            sequence=_st.active_sequence, scans=_sc, shots=_sc.shots)
        check("sie wird gezeigt, aber es gibt nichts zu übernehmen",
              _st.reclick_review.found and not _st.reclick_review.pending)
        check("eine neue Runde wartet nicht auf sie", not _nk.review_pending(_st))
        check("CTRL+ALT+J schliesst sie, statt eine Aufnahme zu beginnen",
              _quiet(_hd.handle_record_sequence, _st) is None
              and not _nk.review_open(_st) and not _st.recording_active)
    finally:
        (_rsc.take_screenshot, _scan.take_screenshot, _rsc.get_virtual_desktop,
         _rsc.LOOK_PAUSE) = _real
