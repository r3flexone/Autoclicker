"""„Speichern & weiter": gewechselt wird nur nach einem gelungenen Speichern.

Die Seite rief `save` und gleich danach `load`/`new` mit `discard` — auch wenn
das Speichern abgewiesen war. In der Bedienanalyse vom 23.11.2026: Notiz
geändert, belegten Namen „Raid" gegeben, „Neu" → „Speichern & weiter", und der
Entwurf stand in keiner Datei mehr, das Rückgängig war leer. Gemessen wird die
Brücke, die jetzt entscheidet (`save_and_continue`), und dass die Seite sie ruft.
"""
from ._harness import check, section, studio_web_source

import json
import os as _os
import tempfile
from pathlib import Path

from autoclicker.models import ClickPoint, LoopPhase, Sequence, SequenceStep
from autoclicker.editors.sequence_studio.bridge import StudioBridge

section("Speichern & weiter: abgewiesenes Speichern wechselt nicht")

_sandbox = Path(tempfile.mkdtemp(prefix="speichern_weiter_"))
_cwd = _os.getcwd()
_os.chdir(_sandbox)
try:
    Path("sequences").mkdir(exist_ok=True)
    from autoclicker.persistence import (
        list_available_sequences, load_sequence_file, save_sequence_file, sequence_file,
    )

    for _name in ("Farm", "Raid"):
        save_sequence_file(Sequence(name=_name, loop_phases=[LoopPhase(
            name="A", steps=[SequenceStep(point_id=1)])],
            points=[ClickPoint(id=1, x=1, y=2)]), sequence_file(_name))

    def _bridge(name):
        path = Path(dict(list_available_sequences())[name])
        b = StudioBridge(load_sequence_file(str(path)), path, "sequences")
        b._running = lambda: False
        return b

    def _notes():
        return {p.parent.name: json.loads(p.read_text(encoding="utf-8")).get("description")
                for p in Path("sequences").glob("*/sequence.json")}

    # --- Der Fall aus der Analyse: belegter Name, dann „Neu" ------------------
    _b = _bridge("Farm")
    _b.sequence_set({"field": "description", "value": "Notiz-Test"})
    _b.sequence_set({"field": "name", "value": "Raid"})
    _asked = _b.new({})
    check("„Neu“ fragt bei ungespeicherten Änderungen nach",
          (_asked.get("question") or {}).get("kind") == "new")
    _undo_before = _b._edit_json()
    _snap = _b.save_and_continue({"then": "new"})
    check("ein abgewiesenes Speichern wechselt NICHT zur neuen Sequenz",
          _snap["name"] == "Raid")
    check("der Entwurf bleibt samt Notiz im Fenster",
          _snap["description"] == "Notiz-Test" and _snap["dirty"] is True)
    check("die Meldung sagt, warum nicht gespeichert wurde",
          _snap["status"]["kind"] == "err" and "existiert bereits" in _snap["status"]["text"])
    check("das Rückgängig bleibt erhalten", _b._edit_json() == _undo_before)
    check("und keine Datei trägt den halben Stand", _notes() == {"farm": None, "raid": None})

    # --- Nach der Korrektur wechselt es genau einmal --------------------------
    _b.sequence_set({"field": "name", "value": "Farm Neu"})
    _snap = _b.save_and_continue({"then": "new"})
    check("nach einem gelungenen Speichern wird gewechselt",
          _snap["name"].startswith("Neue Sequenz") and not _snap["dirty"])
    check("und der Entwurf liegt jetzt in seiner Datei",
          _notes().get("farm_neu") == "Notiz-Test")

    # --- Laden: dasselbe, mit Ziel --------------------------------------------
    _b = _bridge("Raid")
    _b.sequence_set({"field": "description", "value": "zweite"})
    _b.sequence_set({"field": "name", "value": "Farm Neu"})
    _snap = _b.save_and_continue({"then": "load", "target": "Farm Neu"})
    check("Laden nach abgewiesenem Speichern bleibt auf dem Entwurf",
          _snap["name"] == "Farm Neu" and _snap["description"] == "zweite" and _snap["dirty"])
    _b.sequence_set({"field": "name", "value": "Raid"})
    _snap = _b.save_and_continue({"then": "load", "target": "Farm Neu"})
    check("nach gelungenem Speichern wird geladen",
          _snap["name"] == "Farm Neu" and _snap["description"] == "Notiz-Test")
    check("ein unbekanntes Ziel tut nichts",
          _b.save_and_continue({"then": "weg"})["status"]["kind"] == "err")

    # --- Rückfrage beim Speichern: der Wechsel reist mit ----------------------
    _b = _bridge("Raid")
    _b.sequence_set({"field": "description", "value": "dritte"})
    _file = Path(dict(list_available_sequences())["Raid"])
    _os.utime(_file, (_file.stat().st_atime, _file.stat().st_mtime + 5))
    _snap = _b.save_and_continue({"then": "load", "target": "Farm Neu"})
    _q = _snap.get("question") or {}
    check("eine Fremdänderung fragt nach und nimmt den Wechsel mit",
          _q.get("kind") == "save" and _q.get("then") == "load" and _q.get("target") == "Farm Neu")
    _snap = _b.save_and_continue({"then": "load", "target": "Farm Neu", "force": True})
    check("„Trotzdem speichern“ speichert und wechselt danach",
          _snap["name"] == "Farm Neu" and _notes().get("raid") == "dritte")
finally:
    _os.chdir(_cwd)

section("Speichern & weiter: die Seite überlässt die Entscheidung der Brücke")

_web = studio_web_source()
_proceed = _web[_web.index("async function proceed("):]
_proceed = _proceed[:_proceed.index("\n}\n")]
check("„Speichern & weiter“ ruft save_and_continue",
      'switchSequence("save_and_continue", {then: open.kind' in _proceed
      and 'return call(command, data)' in _web[_web.index("async function switchSequence("):])
check("und nicht mehr save gefolgt von load/new mit discard",
      'await call("save");' not in _proceed)
check("„Trotzdem speichern“ trägt den Wechsel weiter",
      "open.kind === \"save\" && open.then" in _proceed)
