"""Vor dem Start und danach: was fehlt, und was der Hauptprozess dazu sagt.

Gefunden bei der Bediendurchsicht vom 27.12.2026. Einem Klick-Block fehlte die
Stelle; der Überblick meldete „alle Blöcke sind vollständig“, der Start öffnete
eine Rückfrage, und deren „Trotzdem starten“ lehnte die Brücke danach ab. Drei
Stellen prüften, jede etwas anderes. Und eine leere Sequenz „startete“: die
Absage stand nur in der Konsole des Hauptprozesses, die ausgeblendet ist.
"""
import contextlib as _cl
import io as _io
import json as _json
import os as _os
import tempfile as _tmp
import time as _time
from pathlib import Path as _P

from ._harness import check, section

import main as _main
import autoclicker.mailbox as _box
from autoclicker.config import RUN_STATUS_FILE as _RUN_FILE
from autoclicker.editors.sequence_studio.bridge import StudioBridge as _SB
from autoclicker.models import (
    AutoClickerState as _ST, ClickPoint as _CP, ElseConfig as _ELSE, LoopPhase as _PHASE,
    SCAN_MODE_TEXT as _MODES, Sequence as _SEQ, SequenceStep as _STEP, VALID_SCAN_MODES as _VALID,
    WaitCondition as _WC,
)
from autoclicker.persistence import load_sequence_file, save_sequence_file as _save

_cwd = _os.getcwd()
_os.chdir(_tmp.mkdtemp(prefix="startpruefung_"))


def _load(path):
    with _cl.redirect_stdout(_io.StringIO()):       # „hat keinen Punkt“ ist hier Absicht
        return load_sequence_file(path)


def _bridge(steps, **extra):
    seq = _SEQ(name="Farm", loop_phases=[_PHASE(name="Weg", steps=steps)],
               points=[_CP(5, 6, "Bank", 1, (10, 20, 30)), _CP(7, 8, "Blass", 2)], **extra)
    path = _P("sequences/farm/sequence.json")
    _save(seq, path)
    return _SB(_load(path), path, "sequences")


def _levels(bridge):
    return [(i["level"], i["text"]) for i in bridge.snapshot()["issues"]]


try:
    # ------------------------------------------------------------------
    section("Was einem Block fehlt: eine Liste für Karte, Überblick und Start")

    _b = _bridge([_STEP(point_id=1), _STEP(), _STEP(point_id=99)])
    _s = _b.snapshot()
    _cards = _s["phases"][1]["blocks"]
    check("ein vollständiger Klick fehlt in der Liste",
          [i["target"]["row"] for i in _s["issues"]] == [1, 2])
    check("ein Klick ohne Punkt und einer ins Leere heissen gleich, und beide halten den Start auf",
          _levels(_b) == [("stop", "Stelle fehlt")] * 2)
    check("der Ort steht dabei, das Sprungziel nennt das Feld",
          _s["issues"][0]["where"] == "Weg · Block 2"
          and _s["issues"][0]["target"] == {"view": "editor", "phase": 1, "row": 1,
                                            "focus": "position"})
    check("die Karte sagt dasselbe und kennt dasselbe Feld",
          [(c["warning"], c["focus"]) for c in _cards]
          == [(None, None), ("Stelle fehlt", "position"), ("Stelle fehlt", "position")])
    check("statt (0,0) steht dort ein Strich, die Stelle gibt es ja nicht",
          [c["rows"][0]["text"] for c in _cards] == ["#1 (5,6)", "—", "—"])

    check("Taste und Scan fehlen, der Scan mit Namen nennt ihn",
          _levels(_bridge([_STEP(key_press=""), _STEP(item_scan=""), _STEP(boss_watcher="Wache")]))
          == [("ask", "Taste fehlt"), ("ask", "Scan fehlt"), ("ask", "Scan „Wache“ fehlt")])
    _P("sequences/farm/boss_scans").mkdir(parents=True, exist_ok=True)
    _P("sequences/farm/boss_scans/wache.json").write_text(
        _json.dumps({"name": "Wache", "scan_region": [0, 0, 9, 9]}), encoding="utf-8")
    check("ist die Scan-Datei da, fehlt nichts",
          _levels(_bridge([_STEP(boss_watcher="Wache")])) == [])

    check("ein Trigger an einem Punkt ohne Farbe wartet auf nichts",
          _levels(_bridge([_STEP(point_id=2, wait_condition=_WC(point_id=2))]))
          == [("ask", "Trigger ohne Farbe")])
    check("fehlt die Stelle, ist der Trigger am selben Punkt keine zweite Lücke",
          _levels(_bridge([_STEP(wait_condition=_WC())])) == [("stop", "Stelle fehlt")])
    check("die Nachprüfung zählt für sich",
          _levels(_bridge([_STEP(point_id=1, verify_condition=_WC(point_id=99))]))
          == [("ask", "Nachprüfung ohne Stelle")])
    _b = _bridge([_STEP(point_id=1, else_config=_ELSE(action="skip"))])
    check("ein ELSE, das nie greift, steht im Überblick, nicht auf der Karte und nicht im Weg",
          _levels(_b) == [("note", "ELSE greift nie")]
          and _b.snapshot()["phases"][1]["blocks"][0]["warning"] is None)
    _i = _bridge([_STEP(point_id=1)], next_sequence="Weg damit").snapshot()["issues"]
    check("eine Folgesequenz, die es nicht gibt, führt zu ihrem Feld",
          [(i["level"], i["where"], i["text"]) for i in _i]
          == [("ask", "Danach starten", "„Weg damit“ fehlt")]
          and _i[0]["target"] == {"view": "editor", "field": "seq-next"})

    # ------------------------------------------------------------------
    section("Der Start sagt vorher, warum er nicht geht")

    _b = _bridge([_STEP(point_id=1), _STEP()])
    _z = _b.run_command({"command": "start"})["status"]
    check("mit einer fehlenden Stelle geht nichts an den Hauptprozess",
          _box.fetch_command() is None and _z["kind"] == "warn"
          and _z["text"] == "Weg · Block 2: Stelle fehlt.")
    _b.select({"phase": 1, "row": 0, "mode": "single"})
    _b.block_test()
    check("der Block-Test fragt nur nach dem einen Block",
          (_box.fetch_command() or {}).get("command") == "block_test")
    _z = _bridge([]).run_command({"command": "start"})["status"]
    check("eine leere Sequenz startet nicht und sagt es",
          _box.fetch_command() is None and _z["text"] == "Noch keine Blöcke zum Starten.")
    _z = _bridge([_STEP(point_id=1), _STEP(item_scan="Fehlt")]).run_command({"command": "start"})
    check("was nur nachfragt, hält die Brücke nicht auf",
          (_box.fetch_command() or {}).get("command") == "start")
    check("und behauptet nicht, es liefe schon",
          _z["status"]["kind"] == "info" and "wird gestartet" in _z["status"]["text"])

    # ------------------------------------------------------------------
    section("Eine Absage des Hauptprozesses kommt im Studio an")

    _orig_last = _main._command_last

    def _deliver(state):
        """Der Hauptprozess holt den Befehl ab und führt ihn aus."""
        _main._command_last = 0.0
        with _cl.redirect_stdout(_io.StringIO()) as out, _cl.redirect_stderr(_io.StringIO()):
            _main._check_commands(state)
        return out.getvalue()

    _b = _bridge([_STEP(point_id=1)])
    _b.save()
    _state = _ST()
    _state.recording_active = True
    _b.run_command({"command": "start"})
    check("vor dem Abholen liegt der Befehl noch da",
          _b.command_answer() == {"pending": True, "refused": ""})
    _out = _deliver(_state)
    check("danach steht der Grund im Studio, nicht nur in der Konsole",
          _b.command_answer() == {"pending": False,
                                  "refused": "Aufnahme läuft (CTRL+ALT+J beendet sie)"}
          and "Aufnahme läuft" in _out)

    _state = _ST()
    _b.run_command({"command": "skip"})
    check("die Absage gilt nur für ihren Befehl", _b.command_answer()["refused"] == "")
    _deliver(_state)
    check("ein angenommener Befehl bekommt keine", _b.command_answer()["refused"] == "")

    _orig_handler = _main.COMMANDS["stop"]

    def _broken(*_a):
        raise KeyError("kaputt")

    try:
        _main.COMMANDS["stop"] = _broken
        _b.run_command({"command": "stop"})
        _deliver(_state)
    finally:
        _main.COMMANDS["stop"] = _orig_handler
        _main._command_last = _orig_last
    check("auch ein Fehler im Hauptprozess bleibt nicht stumm",
          "Fehler im Hauptprozess" in _b.command_answer()["refused"])

    for _name, _set, _command, _want in (
            ("ein laufender Lauf", {"is_running": True}, "start", "Es läuft bereits eine Sequenz"),
            ("ein Countdown", {"countdown_active": True}, "schedule", "Countdown"),
            ("eine Klick-Runde", {"reclick_active": True}, "start", "Klick-Runde läuft")):
        _state = _ST()
        for _key, _value in _set.items():
            setattr(_state, _key, _value)
        _b.run_command({"command": _command, "time": "+10m"})
        _deliver(_state)
        check(f"{_name} lehnt mit Grund ab", _want in _b.command_answer()["refused"])

    # ------------------------------------------------------------------
    section("START und ABSCHLUSS heissen überall so")

    _seq = _SEQ(name="Farm", init_steps=[_STEP(point_id=1)], end_steps=[_STEP(point_id=1)],
                loop_phases=[_PHASE(name="Phase 2", steps=[_STEP(point_id=1)])],
                points=[_CP(5, 6, "", 1)])
    _b = _SB(_seq, _P("sequences/farm/sequence.json"), "sequences")
    check("im Editor", [p["name"] for p in _b.snapshot()["phases"]]
          == ["START", "Phase 2", "ABSCHLUSS"])
    _run = {"active": True, "stamp": _time.time(), "started_from": "INIT · Block 1",
            "phases": [{"name": "INIT", "kind": "init"}, {"name": "Phase 2", "kind": "loop"},
                       {"name": "END", "kind": "end"}]}
    _P(_RUN_FILE).write_text(_json.dumps(_run), encoding="utf-8")
    _z = _b.run_status()
    check("im Live-Run, samt Einstieg", [p["name"] for p in _z["phases"]]
          == ["START", "Phase 2", "ABSCHLUSS"] and _z["started_from"] == "START · Block 1")
    # Das Log bleibt, wie es ist. Der Bericht findet den Block trotzdem, auch
    # in einer Loop-Phase: dort steht der Durchlauf mit im Namen, und jeder
    # unbenannte Block einer Loop-Phase blieb deshalb ohne Sprungknopf.
    _t = _b._report_targets({"timeouts": [("INIT[1]", 1), ("Phase 2 #2/3[1]", 1), ("END[1]", 1)]})
    check("der Bericht findet jede Phase aus dem Log",
          {name: t["phase"] for name, t in _t.items()}
          == {"INIT[1]": 0, "Phase 2 #2/3[1]": 1, "END[1]": 2})

    # ------------------------------------------------------------------
    section("Der Scan-Block spricht deutsch und wählt den einzigen Scan")

    check("jeder Scan-Modus hat einen deutschen Text",
          set(_MODES) == _VALID and not set(_MODES.values()) & _VALID)
    _P("sequences/farm/item_scans").mkdir(parents=True, exist_ok=True)
    _P("sequences/farm/item_scans/inventar.json").write_text(
        _json.dumps({"name": "Inventar"}), encoding="utf-8")
    _b = _bridge([_STEP(point_id=1)])
    _b.select({"phase": 1, "row": 0, "mode": "single"})
    _z = _b.block_set_type({"type": "item_scan"})
    check("gibt es genau einen Scan, ist er gewählt", _z["block"]["item_scan"] == "Inventar")
    _card = _z["phases"][1]["blocks"][0]
    check("den Normalfall nennt die Karte nicht", _card["rows"][0]["text"] == "Inventar")
    _z = _b.block_set({"field": "item_scan_mode", "value": "every"})
    check("einen anderen Modus nennt sie auf Deutsch",
          _z["phases"][1]["blocks"][0]["rows"][0]["text"] == "Inventar · alle Treffer")
    _P("sequences/farm/item_scans/zweiter.json").write_text(
        _json.dumps({"name": "Zweiter"}), encoding="utf-8")
    _b = _bridge([_STEP(point_id=1)])
    _b.select({"phase": 1, "row": 0, "mode": "single"})
    check("bei zweien rät er nicht",
          _b.block_set_type({"type": "item_scan"})["block"]["item_scan"] == "")
finally:
    _os.chdir(_cwd)
