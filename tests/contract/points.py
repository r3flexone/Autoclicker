"""Duplizieren legt eigene Punkte an — Verschieben ändert weiterhin den Punkt.

Zwei Regeln, die sich nur scheinbar widersprechen:

* **X und Y verschieben den PUNKT**, und jeder Schritt darauf zieht mit. Das ist
  richtig und soll so bleiben: klicken zwei Blöcke denselben Knopf und der Knopf
  zieht um, sollen beide mit — sonst wäre jede Kalibrierung eine halbe.
* **Ein Duplikat bekommt eigene Punkte.** Man dupliziert einen Block, um ihn zu
  ändern; zeigten beide auf denselben Punkt, verstellte jede Korrektur an der
  Kopie auch das Original. Der Zusammenhang wäre schon beim Anlegen falsch.

Hier lag der Fehler, und er sah aus wie einer beim Ändern: Block duplizieren,
Kopie verschieben — und das Original wanderte mit.

Dazu die Frage eine Ebene darüber: **wem gehören die Punkte?** Der Sequenz, in
deren `sequence.json` sie stehen — und damit muss jeder Wechsel des Gegenstands
sie mitwechseln. Der Umzug auf sequenzlokale Punkte hat das an zwei Stellen
spiegelbildlich verfehlt: `new()` im Studio liess die Punkte der VORIGEN Sequenz
stehen (und `save()` schrieb sie mit), `edit_sequence()` in der Konsole
liess sie ganz weg (und schrieb eine Sequenz ohne eine einzige Stelle). Gemessen
wird beides an der Datei, nicht an der Liste im Speicher.
"""
import os as _os
import tempfile
from pathlib import Path

from ._harness import check, section
from autoclicker.models import (
    AutoClickerState as _ST, ClickPoint as _CP, ElseConfig as _ELSE,
    LoopPhase as _PHASE, Sequence as _SEQ, SequenceStep as _STEP,
    WaitCondition as _WAIT,
)
from autoclicker.editors.sequence_studio.bridge import StudioBridge as _SB

section("Duplizieren: die Kopie bekommt eigene Punkte")

_sandbox = Path(tempfile.mkdtemp(prefix="punkte_"))
_cwd = _os.getcwd()
_os.chdir(_sandbox)
try:
    Path("sequences").mkdir(exist_ok=True)
    from autoclicker.persistence import list_available_sequences, save_sequence_file, sequence_file

    def _bridge(steps, points):
        st = _ST()
        seq = _SEQ(name="Farm", loop_phases=[_PHASE(name="A", steps=steps)],
                   points=points)
        st.active_sequence = seq
        st.points = seq.points
        save_sequence_file(seq, sequence_file(seq.name))
        return _SB(seq, dict(list_available_sequences())["Farm"], "sequences")

    def _choose(b, *rows):
        b.sel_lane = b.board.lanes[1]      # INIT ist Lane 0, die Loop-Phase 1
        b.sel_rows = set(rows)
        b.sel_anchor = min(rows)
        return b.sel_lane.steps

    def _steps(b):
        return b.board.lanes[1].steps

    # --- der Fall, der es ausgeloest hat -----------------------------------
    _b = _bridge([_STEP(point_id=1)],
                  [_CP(id=1, x=100, y=200, name="Bank", color=(10, 20, 30))])
    _choose(_b, 0)
    _z = _b.selection_duplicate()
    _orig, _copy = _steps(_b)
    check("das Duplikat steht dahinter", len(_steps(_b)) == 2)
    check("und bekommt einen eigenen Punkt", _copy.point_id != _orig.point_id)
    check("der auf derselben Stelle liegt",
          (_b._point(_copy.point_id).x, _b._point(_copy.point_id).y) == (100, 200))
    check("Name und Farbe kommen mit",
          _b._point(_copy.point_id).name == "Bank"
          and _b._point(_copy.point_id).color == (10, 20, 30))
    check("und es wird gesagt", "Punkt" in _z["status"]["text"])

    # Und jetzt das, was vorher schiefging: die Kopie verschieben.
    _b.sel_rows = {1}
    _b.point_set({"point": _copy.point_id, "field": "x", "value": 555})
    check("die Kopie laesst sich verschieben", _b._point(_copy.point_id).x == 555)
    check("und das Original bleibt, wo es war", _b._point(_orig.point_id).x == 100)

    # --- Gegenprobe: der Punkt selbst zieht weiterhin ALLE mit -------------
    # Das ist keine Ausnahme, sondern der Normalfall. Zwei Bloecke auf einem
    # Knopf muessen zusammen umziehen, sonst waere jede Kalibrierung eine halbe.
    _b = _bridge([_STEP(point_id=1), _STEP(point_id=1)],
                  [_CP(id=1, x=100, y=200)])
    _choose(_b, 0)
    _b.point_set({"point": 1, "field": "x", "value": 777})
    check("ein geteilter Punkt wird verschoben, nicht gespalten",
          len(_b.points) == 1 and _b._point(1).x == 777)
    check("und beide Bloecke ziehen mit",
          all(s.x == 777 for s in _steps(_b)))

    # --- FARBE+KLICK: die Kopie wartet auf DIE Stelle, die sie klickt -------
    _b = _bridge([_STEP(point_id=1, wait_condition=_WAIT(point_id=1))],
                  [_CP(id=1, x=100, y=200)])
    _choose(_b, 0)
    _b.selection_duplicate()
    _copy = _steps(_b)[1]
    check("Klick und Pruef-Pixel der Kopie sind DERSELBE neue Punkt",
          _copy.point_id == _copy.wait_condition.point_id and _copy.point_id != 1)
    check("es entsteht dafuer nur EIN Punkt", len(_b.points) == 2)

    # Nachpruefung und ELSE ebenso — vier Stellen, eine Abbildung.
    _b = _bridge([_STEP(point_id=1, verify_condition=_WAIT(point_id=2),
                         else_config=_ELSE(action="click", point_id=1))],
                  [_CP(id=1, x=10, y=20), _CP(id=2, x=30, y=40)])
    _choose(_b, 0)
    _b.selection_duplicate()
    _copy = _steps(_b)[1]
    check("zwei verschiedene Vorlagen ergeben zwei neue Punkte", len(_b.points) == 4)
    check("der ELSE-Klick teilt den Punkt des Klicks, wie im Original",
          _copy.else_config.point_id == _copy.point_id)
    check("die Nachpruefung behaelt ihren eigenen",
          _copy.verify_condition.point_id not in (1, 2, _copy.point_id))

    # --- Mehrfachauswahl: die Beziehung UNTEREINANDER bleibt --------------
    # Zwei Gewaehlte auf einem Knopf ergeben zwei Kopien auf EINEM neuen Knopf,
    # nicht auf zweien - sonst laegen drei Punkte auf derselben Stelle.
    _b = _bridge([_STEP(point_id=1), _STEP(point_id=1)],
                  [_CP(id=1, x=100, y=200)])
    _choose(_b, 0, 1)
    _b.selection_duplicate()
    _a, _bb, _ka, _kb = _steps(_b)
    check("beide Kopien teilen sich EINEN neuen Punkt",
          _ka.point_id == _kb.point_id and _ka.point_id != 1)
    check("und es kommt genau ein Punkt dazu", len(_b.points) == 2)
    check("die Originale bleiben unberuehrt",
          _a.point_id == 1 and _bb.point_id == 1)

    # --- Bloecke ohne Punkt legen keinen an -------------------------------
    _b = _bridge([_STEP(key_press="a"), _STEP(item_scan="Inventar")], [])
    _choose(_b, 0, 1)
    _b.selection_duplicate()
    check("ein Tasten- oder Scan-Block bekommt keinen Punkt geschenkt",
          len(_b.points) == 0 and len(_steps(_b)) == 4)

    # --- Eine tote Referenz wird nicht wiederbelebt ------------------------
    # Zeigt ein Schritt ins Leere, ist das ein Fehler, den man sehen soll —
    # eine erfundene Kopie machte daraus stillschweigend einen Klick auf (0,0).
    _b = _bridge([_STEP(point_id=99)], [_CP(id=1, x=10, y=20)])
    _choose(_b, 0)
    _b.selection_duplicate()
    check("eine Referenz ins Leere bleibt eine Referenz ins Leere",
          _steps(_b)[1].point_id == 99 and len(_b.points) == 1)

    # ------------------------------------------------------------------
    section("Eine neue Sequenz faengt ohne Punkte an")

    # `load()` ersetzt die Punkte, `new()` liess sie stehen - und
    # `save()` schreibt `self.points` in die Datei. Eine frisch angelegte
    # Sequenz kam damit mit dem ganzen Punktebestand der vorher offenen auf die
    # Platte: ein Rest aus der Zeit der globalen `points.json`, in der genau das
    # richtig war. Seit die Punkte im Feld `points` IHRER `sequence.json`
    # stehen, sind es fremde Punkte.
    _b = _bridge([_STEP(point_id=1), _STEP(point_id=2)],
                  [_CP(id=1, x=100, y=200, name="Bank"),
                   _CP(id=2, x=300, y=400, name="Truhe")])
    check("die Ausgangssequenz hat ihre zwei Punkte", len(_b.points) == 2)
    _b.new()
    check("nach 'neu' ist die Punkteliste leer", _b.points == [])

    # Gemessen wird bis auf die PLATTE. Ein Test, der nur `self.points` prueft,
    # sieht die Wirkung nicht: geschrieben wird erst beim Speichern, und dort
    # steht die Punkteliste im selben Dict wie die Sequenz.
    _b.sequence_set({"field": "name", "value": "Frisch"})
    _b.save()
    import json as _js
    _file = _js.loads(
        Path("sequences/frisch/sequence.json").read_text(encoding="utf-8"))
    check("und die geschriebene Datei traegt keine fremden Punkte",
          _file.get("points") in (None, []))
    check("die Ausgangssequenz behaelt ihre eigenen",
          len(_js.loads(Path("sequences/farm/sequence.json").read_text(
              encoding="utf-8")).get("points", [])) == 2)

    # ------------------------------------------------------------------
    section("Der Konsolen-Editor nimmt die Punkte mit")

    # **Derselbe Umbau, dieselbe Fehlerklasse, andere Richtung.** Seit die
    # Punkte in der `sequence.json` stehen, muessen sie beim Speichern DORT
    # landen — `edit_sequence()` baut aber ein frisches `Sequence(...)`, und
    # dessen Punkteliste faengt leer an. Geschrieben wurde die Sequenz damit
    # ohne einen einzigen Punkt, waehrend jeder Schritt weiter seine `point_id`
    # trug: die Schritte standen noch da, nur ohne Stelle.
    #
    # Gemessen wird an der Datei und ueber den echten Editor — er braucht nur
    # `safe_input`, laesst sich also mit einer Tastenfolge fuettern (dasselbe
    # Muster wie in `console_editors.py`). Der Durchlauf aendert NICHTS:
    # bestehende Sequenz oeffnen, jede Phase mit „done" verlassen, speichern.
    # Genau dabei verschwanden die Punkte.
    import contextlib as _cl
    import io as _io
    import autoclicker.editors.sequence_editor.editor as _ED
    import autoclicker.editors.sequence_editor.loops as _LOOPS
    import autoclicker.editors.sequence_editor.steps as _STEPS

    _sequence_of = ["",        # Beschreibung behalten
              "done",    # INIT-Phase
              "done",    # Loop-Phasen
              "",        # Zyklen behalten
              "done"]    # END-Phase

    def _next(_prompt=""):
        return _sequence_of.pop(0) if _sequence_of else "done"

    _st = _ST()
    _seq = _SEQ(name="Konsole",
                loop_phases=[_PHASE(name="A", steps=[_STEP(point_id=1)])],
                points=[_CP(id=1, x=11, y=22, name="Bank")])
    _st.active_sequence = _seq
    _st.points = _seq.points
    save_sequence_file(_seq, sequence_file(_seq.name))

    _old = (_ED.safe_input, _LOOPS.safe_input, _STEPS.safe_input)
    _ED.safe_input = _LOOPS.safe_input = _STEPS.safe_input = _next
    try:
        with _cl.redirect_stdout(_io.StringIO()):
            _ED.edit_sequence(_st, _seq)
    finally:
        _ED.safe_input, _LOOPS.safe_input, _STEPS.safe_input = _old

    _after = _js.loads(
        Path("sequences/konsole/sequence.json").read_text(encoding="utf-8"))
    check("die gespeicherte Sequenz hat ihren Punkt noch",
          [pt.get("id") for pt in _after.get("points", [])] == [1])
    check("und der Schritt zeigt weiterhin darauf",
          _after["loop_phases"][0]["steps"][0].get("point_id") == 1)
    # Der State ist die zweite Haelfte: er zeigt nach dem Speichern auf die
    # Punkte DIESER Sequenz, nicht auf eine leere Liste daneben.
    check("und der State haelt dieselbe Liste wie die Sequenz",
          _st.points is _st.active_sequence.points and len(_st.points) == 1)

    # ------------------------------------------------------------------
    section("Umbenennen zieht JEDE Referenz nach")

    # **Der Name IST die Referenz** - ein Scan wird per Namen aus dem Schritt
    # gerufen. Gemessen an einem echten Durchgang zog genau EINE von sechs
    # Referenzen nach: `step.item_scan`. Boss, Watcher, Icon und der
    # Fallback-Scan (`BossScanConfig.default_scan`, den `runtime/steps.py` bei
    # „kein Boss erkannt" wirklich ausfuehrt) blieben auf dem alten Namen
    # stehen - und weil `_detection_rename` die alte Datei absichtlich
    # liegen liess, stand der Scan nach dem naechsten Oeffnen ZWEIMAL da.
    from autoclicker.models import (
        BossScanConfig as _BSC, IconScanConfig as _ISC, ItemScanConfig as _ISCAN,
    )
    import contextlib as _cl_ref
    import io as _io_ref

    _st_ref = _ST()
    _seq_ref = _SEQ(name="Ref", loop_phases=[_PHASE(name="A", steps=[
        _STEP(item_scan="beutel", name="Scan:beutel"),
        _STEP(boss_scan="wache", name="Boss:wache"),
        _STEP(boss_watcher="wache", name="Watcher:wache"),
        _STEP(icon_scan="lupe", name="Icon:lupe"),
        _STEP(boss_scan="wache", name="Mein eigener Name"),
    ])])
    _st_ref.active_sequence = _seq_ref
    save_sequence_file(_seq_ref, sequence_file(_seq_ref.name))
    _br = _SB(_seq_ref, dict(list_available_sequences())["Ref"], "sequences")
    with _cl_ref.redirect_stdout(_io_ref.StringIO()):
        _br._scan_load()
        _br.scans["beutel"] = _ISCAN(name="beutel", owner_sequence="Ref")
        _br.boss_scans["wache"] = _BSC(name="wache", owner_sequence="Ref",
                                       default_scan="beutel")
        _br.icon_scans["lupe"] = _ISC(name="lupe", owner_sequence="Ref")
        _br.open_scan, _br.boss_open, _br.icon_open = "beutel", "wache", "lupe"
        _br._detection_save()
        _br.scan_set({"name": "beutel", "field": "name", "value": "tasche"})
        _br.boss_scan_set({"name": "wache", "field": "name", "value": "drache"})
        _br.icon_set({"name": "lupe", "field": "name", "value": "brille"})

    _sr = _br.board.lanes[1].steps
    check("der Item-Scan-Block zeigt auf den neuen Namen",
          _sr[0].item_scan == "tasche")
    check("der Boss-Scan-Block ebenso", _sr[1].boss_scan == "drache")
    check("der Watcher ebenso - er zeigt auf dieselbe Datei",
          _sr[2].boss_watcher == "drache")
    check("der Icon-Scan-Block ebenso", _sr[3].icon_scan == "brille")
    check("und der Fallback-Scan eines Boss-Scans, den die Laufzeit ausfuehrt",
          _br.boss_scans["drache"].default_scan == "tasche")

    # Die Beschriftung zieht mit - aber NUR die abgeleitete.
    check("die abgeleitete Beschriftung zieht mit",
          [_sr[0].name, _sr[1].name, _sr[3].name]
          == ["Scan:tasche", "Boss:drache", "Icon:brille"])
    check("ein selbst getippter Blockname bleibt unangetastet",
          _sr[4].name == "Mein eigener Name" and _sr[4].boss_scan == "drache")

    # **Ein Umbenennen, das klont, ist keins.** `_scan_load()` sieht den Ordner
    # durch; blieb die alte Datei liegen, stand der Scan nach dem naechsten
    # Oeffnen zweimal da - und der Block lief gegen die alte.
    with _cl_ref.redirect_stdout(_io_ref.StringIO()):
        _br._detection_save()
        _br2 = _SB(_SEQ(name="Ref"), _br.filepath, "sequences")
        _br2._scan_load()
    check("die alte Boss-Datei bleibt nicht liegen",
          sorted(_br2.boss_scans) == ["drache"])
    check("und die alte Icon-Datei ebenso wenig",
          sorted(_br2.icon_scans) == ["brille"])
finally:
    _os.chdir(_cwd)
    import shutil as _sh
    _sh.rmtree(_sandbox, ignore_errors=True)

# ----------------------------------------------------------------------
section("Die Farbe des Punkts steht auf jeder Karte, die einen hat")

# Sie stand nur an der Farb-Bedingung („wartet bis RGB(…) da"). Ein reiner
# Klick zeigte Koordinaten - und beim Ueberfliegen von 50 Karten unterscheidet
# niemand vierstellige Koordinaten, die Farbe des Knopfs schon. Das ist, was
# man zum Umsortieren braucht: „der gruene, dann der rote".
from ._harness import studio_web_source as _web_src
_seq_pf = _SEQ(name="Farben", loop_phases=[_PHASE(name="A", steps=[
    _STEP(x=1, y=2, delay_before=0, point_id=1),                      # Klick, Farbe
    _STEP(x=3, y=4, delay_before=0, point_id=2),                      # Klick, ohne Farbe
    _STEP(delay_before=0, key_press="a"),                             # Taste
    _STEP(x=1, y=2, delay_before=0, point_id=1,
          wait_condition=_WAIT(point_id=1)),                          # FARBE+KLICK
])], points=[_CP(1, 2, "gruen", 1, color=(32, 135, 111)),
             _CP(3, 4, "blind", 2)])
_br_pf = _SB(_seq_pf, Path("sequences/farben.json"), "sequences")
_br_pf._points_apply()      # wie nach dem Laden: `load_sequence_file` loest auf
_cards = _br_pf.snapshot()["phases"][1]["blocks"]
check("ein Klick-Block traegt die Farbe seines Punkts",
      _cards[0]["point_color"] == "#20876F")
check("und die Stelle steht in seiner ersten Zeile",
      _cards[0]["rows"][0]["text"].startswith("#1 "))
# **Jede Zeile traegt ein Etikett** — auf der Karte nicht mehr als Spalte,
# sondern als Tooltip; die Ansicht findet daran die Wartezeit, die eine Uhr
# bekommt (Design vom 06.12.2026).
check("jede Zeile hat ein Etikett und einen Wert",
      all(set(z) == {"label", "text"} and z["label"] for c in _cards for z in c["rows"]))
check("die erste Zeile eines Klicks heisst STELLE, die Taste TASTE",
      _cards[0]["rows"][0]["label"] == "STELLE" and _cards[2]["rows"][0]["label"] == "TASTE")
check("ohne gemessene Farbe kein Feldchen", _cards[1]["point_color"] is None)
check("ein Block ohne Punkt hat keins", _cards[2]["point_color"] is None)
check("FARBE+KLICK traegt beides: Punktfarbe und Bedingung",
      _cards[3]["point_color"] == "#20876F" and _cards[3]["color_swatch"] == "#20876F"
      and _cards[3]["color_text"].startswith("wartet bis"))
_web_pf = _web_src()
check("die Ansicht haengt das Feldchen an die erste Zeile",
      "block.point_color" in _web_pf and 'el("div", {class: "card-line"})' in _web_pf)
check("und zeichnet es wie das an der Bedingung",
      ".card-line .swatch,\n.card-color .swatch{" in _web_pf)

# ----------------------------------------------------------------------
section("Die Schrift auf der Typfarbe ist lesbar")

# Die Kopfzeile traegt die Typfarbe ueber die volle Breite, und die Schrift
# darauf war fest dunkel (#0C0F14) - auf Boss-Watcher (140, 40, 45) sind das
# 2,2:1, auf Boss-Scan 3,9, auf Klick/Warten/Screenshot rund 4,2. Die Farbe
# folgt deshalb der Leuchtdichte der Flaeche, und die Bruecke liefert sie mit.
from autoclicker.editors.sequence_studio.model import (
    BLOCK_COLORS as _BC_INK, INK_DARK as _DARK, INK_LIGHT as _LIGHT, ink_color as _ink,
)


def _lum(rgb):
    def lin(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = rgb
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _contrast(a, b):
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


_ink_lum = {_DARK: _lum((12, 15, 20)), _LIGHT: _lum((255, 255, 255))}
_weak = {name: round(_contrast(_lum(rgb), _ink_lum[_ink(rgb)]), 2)
         for name, rgb in _BC_INK.items()
         if _contrast(_lum(rgb), _ink_lum[_ink(rgb)]) < 4.5}
check(f"auf jeder Typfarbe erreicht die Schrift 4,5:1 ({_weak or 'alle'})", not _weak)
check("dunkle Flaechen bekommen helle Schrift, helle dunkle",
      _ink((140, 40, 45)) == _LIGHT and _ink((215, 185, 60)) == _DARK)
check("Unbrauchbares ergibt die Grundfarbe statt eines Fehlers",
      _ink(None) == _DARK and _ink("x") == _DARK)
check("jede Karte und jede Typ-Kachel bringt ihre Schriftfarbe mit",
      all(c["ink"] in (_DARK, _LIGHT) for c in _cards)
      and all(t["ink"] in (_DARK, _LIGHT) for t in _br_pf.snapshot()["types"]))
check("und die Ansicht benutzt sie statt einer festen Farbe",
      '";color:" + block.ink' in _web_pf and '";color:" + t.ink' in _web_pf
      and "#0C0F14" not in _web_pf.split(".card-type{")[1].split(".card-body{")[0])

# ----------------------------------------------------------------------
section("Ein geteilter Punkt sagt, dass er geteilt ist")

# **Der Fall aus einer echten Aufnahme.** `point_at_position()` legt den Klick auf
# denselben Knopf in Loop 1 und Loop 4 auf EINEN Punkt - richtig so. Wer dann
# Loop 1 eine andere Stelle gibt („Stelle mit der Maus setzen"), verschiebt den
# Punkt, und Loop 4 zieht mit: der Block dort klickt ploetzlich woanders hin,
# und man sucht den Fehler in der Aufnahme („der Punkt war im Loop 4 an einer
# voellig falschen Stelle"). Dass der Punkt geteilt ist, stand nirgends - nur
# die Regel dazu im ⓘ. Drei Dinge dagegen: der Inspektor nennt die anderen
# Verwendungen, das Verschieben sagt, wer mitzieht, und ein Block kann sich
# einen eigenen Punkt abtrennen.
_seq_gp = _SEQ(name="Geteilt", loop_phases=[
    _PHASE(name="Loop", steps=[
        _STEP(x=10, y=10, delay_before=0, point_id=1,
              wait_condition=_WAIT(point_id=1)),                # FARBE+KLICK auf #1
    ]),
    _PHASE(name="Loop 4", steps=[
        _STEP(x=99, y=99, delay_before=0, point_id=2),
        _STEP(x=10, y=10, delay_before=0, point_id=1),          # derselbe Knopf
    ]),
], points=[_CP(10, 10, "button", 1, color=(32, 135, 111)),
           _CP(99, 99, "anderer", 2, color=(1, 2, 3))])
_br_gp = _SB(_seq_gp, Path("sequences/geteilt.json"), "sequences")
_br_gp._points_apply()
_br_gp.select({"phase": 1, "row": 0})
_insp = _br_gp.snapshot()["block"]
check("der Inspektor nennt die anderen Verwendungen des Punkts",
      _insp["point_others"] == {"count": 1,
                                "lines": [{"where": "Loop 4", "what": "Block 2"}]})
check("den eigenen Pruef-Pixel zaehlt er dabei nicht mit",
      all(g["where"] != "Loop" for g in _insp["point_others"]["lines"]))
_br_gp.select({"phase": 2, "row": 0})
check("ein Block mit eigenem Punkt hat keine",
      _br_gp.snapshot()["block"]["point_others"]["count"] == 0)

_br_gp.select({"phase": 1, "row": 0})
_z_gp = _br_gp.point_set({"point": 1, "field": "x", "value": 20})
check("das Verschieben sagt, wer mitzieht",
      "zieht 1 weitere" in _z_gp["status"]["text"]
      and "Loop 4: Block 2" in _z_gp["status"]["text"])
check("und Loop 4 ist wirklich mitgezogen - das ist die Regel, nicht der Fehler",
      _br_gp.board.lanes[2].steps[1].x == 20)
_br_gp.select({"phase": 2, "row": 0})
_z_gp2 = _br_gp.point_set({"point": 2, "field": "x", "value": 98})
check("ein ungeteilter Punkt bekommt keinen Nachsatz",
      "zieht" not in _z_gp2["status"]["text"])
_br_gp.select({"phase": 1, "row": 0})

# Abtrennen: Loop 1 bekommt einen eigenen Punkt, Loop 4 behaelt #1 - und beim
# FARBE+KLICK wandern Klick UND Pruef-Pixel gemeinsam (wie beim Duplizieren).
_z_from = _br_gp.point_detach()
_s1 = _br_gp.board.lanes[1].steps[0]
check("Abtrennen gibt dem Block einen eigenen Punkt",
      _s1.point_id not in (1, 2) and _s1.wait_condition.point_id == _s1.point_id)
check("der neue Punkt liegt erst einmal auf derselben Stelle",
      (_s1.x, _s1.y) == (20, 10))
check("Loop 4 behaelt den alten Punkt",
      _br_gp.board.lanes[2].steps[1].point_id == 1)
check("und die Meldung sagt beides",
      f"#{_s1.point_id}" in _z_from["status"]["text"] and "#1 bleibt bei" in _z_from["status"]["text"])
_br_gp.point_set({"point": _s1.point_id, "field": "x", "value": 30})
check("danach verschiebt sich nur noch dieser Block",
      _s1.x == 30 and _br_gp.board.lanes[2].steps[1].x == 20)
check("ein zweites Abtrennen tut nichts und sagt es",
      "nichts abzutrennen" in _br_gp.point_detach()["status"]["text"]
      and _br_gp.board.lanes[1].steps[0].point_id == _s1.point_id)
# Gebuendelt, nicht aufgezaehlt: an einer echten Aufnahme standen neun
# FARBE+KLICK-Bloecke als achtzehn Eintraege da („Block 12 · Stelle, Block 12 ·
# Pruef-Pixel, …“), die Phase bei jedem wiederholt. Eine Zeile je Phase, jeder
# Block einmal; eine Rolle nur, wenn sie etwas sagt.
_seq_bd = _SEQ(name="Buendel", loop_phases=[
    _PHASE(name="Sammeln", steps=[
        _STEP(x=5, y=5, delay_before=0, point_id=1),
        _STEP(x=5, y=5, delay_before=0, point_id=1, wait_condition=_WAIT(point_id=1)),
        _STEP(x=5, y=5, delay_before=0, point_id=1, wait_condition=_WAIT(point_id=1)),
    ]),
    _PHASE(name="Herstellen", steps=[
        _STEP(x=7, y=7, delay_before=0, point_id=2, verify_condition=_WAIT(point_id=1)),
    ]),
], points=[_CP(5, 5, "knopf", 1), _CP(7, 7, "anderer", 2)])
_br_bd = _SB(_seq_bd, Path("sequences/buendel.json"), "sequences")
_br_bd._points_apply()
_br_bd.select({"phase": 1, "row": 0})
_others_bd = _br_bd.snapshot()["block"]["point_others"]
check("jeder Block steht einmal, auch mit Stelle UND Pruef-Pixel",
      _others_bd["lines"][0] == {"where": "Sammeln", "what": "Blöcke 2, 3"})
check("eine Rolle, die etwas sagt, bleibt dabei",
      _others_bd["lines"][1] == {"where": "Herstellen", "what": "Block 1 (Nachprüfung)"})
check("gezaehlt werden Bloecke, nicht Rollen", _others_bd["count"] == 3)
check("lueckenlose Folgen ab drei stehen als Bereich, eine Rolle unterbricht ihn",
      _br_bd._block_ranges([(1, ""), (2, ""), (3, ""), (5, ""), (6, ""),
                            (7, " (ELSE)"), (8, ""), (9, ""), (10, "")])
      == "1–3, 5, 6, 7 (ELSE), 8–10")
check("die Punkte-Liste zaehlt weiter jede Verwendung (Loeschschutz)",
      len(_br_bd._point_usages(1)) == 6)

_web_gp = _web_src()
check("die Ansicht zeigt die Verwendungen und den Abtrennen-Knopf",
      "b.point_others" in _web_gp and 'call("point_detach")' in _web_gp)


# =============================================================================
section("Laden aendert keine Daten: tote Nachpruefung und toter Else-Klick bleiben")
# =============================================================================
# `resolve()` setzte beim LADEN `verify_condition = None` bzw. `else.action =
# skip` — Modellzustand, den das naechste Speichern in die Datei schrieb. Ein
# Aufraeumer, der ungefragt an fremden Daten arbeitet, ist stiller
# Datenverlust; `point_id` und die Vorbedingung behandelte derselbe Code
# richtig (nur ein Flag). Jetzt gilt das fuer alle vier Referenzen.
import contextlib as _cl_r
import io as _io_r
from autoclicker.persistence import resolve as _resolve
from autoclicker.persistence.serialization import _step_to_dict as _s2d_r
import autoclicker.runtime.steps as _stp_r
import autoclicker.runtime.actions as _act_r

_seq_r = _SEQ("r", points=[_CP(5, 5, "P1", 1)], loop_phases=[_PHASE("L", steps=[
    _STEP(point_id=1, delay_before=0,
          verify_condition=_WAIT(point_id=99),
          else_config=_ELSE(action="click", point_id=98))])])
_step_r = _seq_r.loop_phases[0].steps[0]
_messages_r = _resolve({p.id: p for p in _seq_r.points}, _seq_r, quiet=True)
check("beide toten Referenzen werden gemeldet",
      any("#99" in m for m in _messages_r) and any("#98" in m for m in _messages_r))
check("die Nachpruefung bleibt am Schritt — als unaufgeloest markiert",
      _step_r.verify_condition is not None and _step_r.verify_condition.unresolved is True)
check("der Else-Klick bleibt ein Klick auf #98 — als unaufgeloest markiert",
      _step_r.else_config.action == "click" and _step_r.else_config.point_id == 98
      and _step_r.else_config.unresolved is True)
_saved_r = _s2d_r(_step_r)
check("und das Speichern schreibt beide unveraendert zurueck",
      _saved_r.get("verify_point_id") == 99 and _saved_r.get("else_point_id") == 98
      and _saved_r.get("else_action") == "click" and "unresolved" not in str(_saved_r))
check("der Schritt selbst laeuft weiter (Zusatz, keine Vorbedingung)",
      _step_r.unresolved is False)

# Zur Laufzeit: nicht geprueft, nicht geklickt — aber auch nicht abgebrochen.
_st_r = _ST()
_st_r.is_running = True
_calls_r = []
_orig_r = (_act_r.send_click, _stp_r.check_failsafe, _stp_r.take_screenshot)
try:
    _act_r.send_click = lambda x, y, *a: _calls_r.append(("click", x, y)) or True
    _stp_r.check_failsafe = lambda s: False
    _stp_r.take_screenshot = lambda *a, **k: _calls_r.append(("shot",)) or None
    with _cl_r.redirect_stdout(_io_r.StringIO()):
        _ok_r = _stp_r.execute_step(_st_r, _step_r, 1, 1, "Loop")
    check("der Klick laeuft, die tote Nachpruefung macht keinen Screenshot",
          _ok_r is True and _calls_r == [("click", 5, 5)])
    _calls_r.clear()
    _else_step = _STEP(point_id=1, delay_before=0,
                       else_config=_ELSE(action="click", point_id=98, unresolved=True))
    with _cl_r.redirect_stdout(_io_r.StringIO()):
        _ok_r = _act_r.execute_else_action(_st_r, _else_step, "Loop", 1, 1)
    check("ein toter Else-Klick wirkt wie skip statt auf (0, 0) zu klicken",
          _ok_r is True and _calls_r == [])
    # Ein Else-Klick, für den noch kein Punkt gewählt ist, hat kein `unresolved`
    # (es gibt keine Referenz, die ins Leere zeigt) — x/y stehen trotzdem auf (0, 0).
    _else_step = _STEP(point_id=1, delay_before=0, else_config=_ELSE(action="click"))
    with _cl_r.redirect_stdout(_io_r.StringIO()):
        _ok_r = _act_r.execute_else_action(_st_r, _else_step, "Loop", 1, 1)
    check("ein Else-Klick ohne gewählten Punkt wirkt ebenso wie skip",
          _ok_r is True and _calls_r == [])
finally:
    _act_r.send_click, _stp_r.check_failsafe, _stp_r.take_screenshot = _orig_r

# Kommt der Punkt zurueck (Studio: Rueckgaengig), ist die Referenz wieder scharf.
_seq_r.points.append(_CP(7, 7, "P99", 99))
_resolve({p.id: p for p in _seq_r.points}, _seq_r, quiet=True)
check("taucht der Punkt wieder auf, ist die Nachpruefung wieder aktiv",
      _step_r.verify_condition.unresolved is False
      and _step_r.verify_condition.pixel == (7, 7))

# =============================================================================
section("Ein Schritt ohne Klick-Punkt wird wieder aufgeloest")
# =============================================================================
# `resolve()` setzte `unresolved` nur im Zweig mit Klick-Punkt zurueck. Ein
# „Beobachten"-Schritt (nur Pruef-Pixel), dessen Punkt einmal fehlte, blieb
# damit uebersprungen — auch nachdem der Punkt wieder da war, bis zum
# naechsten Laden von der Platte.
_seq_w = _SEQ("w", points=[], loop_phases=[_PHASE("L", steps=[
    _STEP(wait_only=True, name="Beobachten", wait_condition=_WAIT(point_id=4))])])
_step_w = _seq_w.loop_phases[0].steps[0]
_resolve({p.id: p for p in _seq_w.points}, _seq_w, quiet=True)
check("fehlt der Punkt des Pruef-Pixels, wird der Schritt uebersprungen", _step_w.unresolved)
_seq_w.points.append(_CP(8, 9, "P4", 4, color=(1, 2, 3)))
_resolve({p.id: p for p in _seq_w.points}, _seq_w, quiet=True)
check("taucht er wieder auf, laeuft der Schritt wieder",
      _step_w.unresolved is False and _step_w.wait_condition.pixel == (8, 9))

# =============================================================================
section("Punkte-Liste im Editor: ungenutzte Punkte direkt loeschen")
# =============================================================================
# Die Reste einer Aufnahme stehen dort als „0×" — loeschen liessen sie sich nur
# im Werkzeuge-Reiter, und der zog die Liste nicht nach: der Punkt stand weiter
# da, der Ungespeichert-Punkt fehlte, und das Loeschen sah wirkungslos aus.
_seq_d = _SEQ("d", points=[_CP(10, 10, "benutzt", 1), _CP(20, 20, "Rest", 2)],
              loop_phases=[_PHASE("L", steps=[_STEP(point_id=1)])])
_b_d = _SB(_seq_d, Path("sequences/d/sequence.json"), "sequences")
_b_d._dirty = False
_snap_d = _b_d.point_delete({"point_id": 2})
check("ein ungenutzter Punkt wird geloescht — die Momentaufnahme weiss es sofort",
      [p.id for p in _b_d.points] == [1] and [p["id"] for p in _snap_d["points"]] == [1])
check("die Sequenz gilt danach als ungespeichert", _b_d._dirty and _snap_d["dirty"])
check("und die Meldung bietet Rueckgaengig an",
      _snap_d["status"]["kind"] == "ok" and "#2" in _snap_d["status"]["text"])
_b_d.undo()
check("STRG+Z holt ihn zurueck", sorted(p.id for p in _b_d.points) == [1, 2])

_snap_d = _b_d.point_delete({"point_id": 1})
check("ein verwendeter Punkt bleibt — sein Block zeigte sonst ins Leere",
      sorted(p.id for p in _b_d.points) == [1, 2]
      and _snap_d["status"]["kind"] == "warn"
      and "L · Block 1 · Stelle" in _snap_d["status"]["text"])
check("Werkzeug und Liste verweigern mit derselben Regel",
      _b_d.tool_point_delete({"point_id": 1})["ok"] is False
      and _b_d.tool_point_delete({"point_id": 99})["message"] == "Punkt nicht gefunden.")

_app_d = _web_src()
_render_d = _app_d[_app_d.index("function renderPoints()"):]
_render_d = _render_d[:_render_d.index("\nfunction ", 1)]
check("die Liste bietet das Loeschen nur bei ungenutzten Punkten an",
      'p.usages ? el("span", {class: "point-delete-slot"}) : el("button"' in _render_d
      and 'call("point_delete", {point_id: p.id})' in _render_d)
check("und der Knopf loest nicht zugleich das Hervorheben der Zeile aus",
      "e.stopPropagation()" in _render_d)

# Der Werkzeuge-Reiter: nach einer Punkt-Aktion holt die Seite die
# Momentaufnahme nach — jede Punkt-Methode des Werkzeugs muss in der Liste
# stehen, sonst bleibt genau sie stumm.
import re as _re_d
_tool_d = _app_d[_app_d.index("const TOOL_POINT_COMMANDS"):]
_tool_d = _tool_d[:_tool_d.index("]);")]
_listed_d = set(_re_d.findall(r'"(tool_points?_\w+)"', _tool_d))
_bridge_d = {n for n in dir(_SB) if n.startswith(("tool_point_", "tool_points_"))
             and n not in ("tool_point_show",)}
check("jedes Punkt-Werkzeug, das aendert, zieht den Editor nach",
      _listed_d == _bridge_d)
_call_tool_d = _app_d[_app_d.index("async function callTool"):]
_call_tool_d = _call_tool_d[:_call_tool_d.index("\n}\n")]
check("und zwar ueber die Momentaufnahme — samt Hinweis aufs Speichern",
      'await call("snapshot")' in _call_tool_d and "im Editor speichern" in _call_tool_d)
check("die Art der Meldung kommt von der Bruecke, wenn sie eine schickt (Farbe weicht ab)",
      "answer.kind ||" in _call_tool_d)


# =============================================================================
section("Punkte der Scans zählen, auch bevor der Scans-Reiter offen war")
# =============================================================================
# Gemeldet an einer echten Sequenz: ein Punkt, den nur Bestätigungsklicks von
# Items benutzen, stand in der Punkte-Liste als „0× ungenutzt“ mit Lösch-× —
# das Studio lädt die Scans erst mit ihrem Reiter, und bis dahin zählten nur
# die Blöcke. Dazu sah es selbst danach nur die Items des OFFENEN Scans.
import contextlib as _cl8  # noqa: E402
import io as _io8  # noqa: E402
import shutil as _sh8  # noqa: E402
from autoclicker.models import ItemProfile as _IP8, ItemScanConfig as _ISC8  # noqa: E402
from autoclicker.persistence import (  # noqa: E402
    load_sequence_file as _load8, save_item_scan as _save_scan8,
    save_sequence_file as _save8, sequence_file as _file8,
)

_sandbox8 = Path(tempfile.mkdtemp(prefix="punkte_scans_"))
_os.chdir(_sandbox8)
try:
    _seq8 = _SEQ("Juwelen", loop_phases=[_PHASE("L", steps=[_STEP(x=1, y=1, point_id=1)])],
                 points=[_CP(1, 1, "Knopf", 1), _CP(2, 2, "Bestätigen", 2),
                         _CP(3, 3, "Nur im zweiten Scan", 3), _CP(4, 4, "Frei", 4)])
    _path8 = _file8(_seq8.name)
    _path8.parent.mkdir(parents=True, exist_ok=True)
    with _cl8.redirect_stdout(_io8.StringIO()):
        _save8(_seq8, _path8)
        _save_scan8(_ISC8(name="Raid Scan", owner_sequence=_seq8.name,
                          items=[_IP8(name="Edelstein", confirm_point_id=2)]))
        _save_scan8(_ISC8(name="Beute", owner_sequence=_seq8.name,
                          items=[_IP8(name="Truhe", confirm_point_id=3)]))
        _b8 = _SB(_load8(_path8), _path8, "sequences")
        _snap8 = _b8.snapshot()
    _uses8 = {p["id"]: p["usages"] for p in _snap8["points"]}
    check("vor dem Scans-Reiter: Bestätigungsklicks zählen als Verwendung",
          _uses8 == {1: 1, 2: 1, 3: 1, 4: 0})
    check("…ohne dafür das gemerkte Bild zu laden",
          not _b8._scan_loaded and _b8._photo is None)
    with _cl8.redirect_stdout(_io8.StringIO()):
        _gone8 = _b8.point_delete({"point": 2})
        _b8.tool_points_prune()
    check("ein Bestätigungs-Punkt lässt sich nicht löschen — auch nicht im Sammel-Aufräumen",
          {p.id for p in _b8.points} == {1, 2, 3}
          and _gone8["status"]["kind"] == "warn")
    check("die Verwendung nennt Item UND Scan",
          _b8._point_usages(3) == ["Item 'Truhe' in 'Beute' · Bestätigung"])

    # Mit offenem Scans-Reiter zählt der Arbeitsbestand des offenen Scans UND
    # der Bestand aller anderen — vorher nur der offene.
    with _cl8.redirect_stdout(_io8.StringIO()):
        _b8.scan_data()
    check("nach dem Öffnen des Reiters zählen weiter ALLE Item-Scans",
          bool(_b8._point_usages(2)) and bool(_b8._point_usages(3)))
finally:
    _os.chdir(_cwd)
    _sh8.rmtree(_sandbox8, ignore_errors=True)