"""Der Reiter „Markt“: Zusammenfassung lesen, Analyse starten.

Die Marktanalyse ist ein eigenes Subsystem, und die Verbindung ist eine Datei
(`zusammenfassung.json`) plus ein Prozessstart — kein Import. Gemessen wird,
was der Reiter aus der Datei macht, dass eine fehlende Datei kein Fehler ist,
dass ein Start nicht doppelt läuft und dass ein fehlendes Paket gesagt wird.
"""
from ._harness import check, section
from io import StringIO
import json
import os as _os
import tempfile
from pathlib import Path

from autoclicker.editors.sequence_studio import bridge_market as _bm
from autoclicker.editors.sequence_studio.bridge import StudioBridge as _SB
from autoclicker.models import (
    ClickPoint as _CP, LoopPhase as _PHASE, Sequence as _SEQ, SequenceStep as _STEP,
)

section("Markt: die Datei der Analyse im Studio")

# Der Standard zeigt dorthin, wo die Analyse schreibt — dieselbe Prüfung wie bei
# `scan_market_value_file`. Der Test darf beide Seiten kennen, die Programme nicht.
from market_analysis.config import SUMMARY_JSON_PATH as _SJP     # noqa: E402
_repo = Path(_bm.__file__).resolve().parents[3]
check("der Reiter liest die Datei, die die Analyse schreibt",
      (_repo / _bm.MARKET_SUMMARY_FILE).resolve() == Path(_SJP).resolve())
check("die Dateinamen gelten relativ zum Repository",
      not Path(_bm.MARKET_SUMMARY_FILE).is_absolute()
      and not Path(_bm.MARKET_LOG_FILE).is_absolute())

_cwd = _os.getcwd()
_sandbox = Path(tempfile.mkdtemp(prefix="markt_"))
_workspace = _sandbox / "daten"
_workspace.mkdir()
_analysis_root = _sandbox / "analyse"
_old_repo_root = _bm._repo_root
_bm._repo_root = lambda: _analysis_root
_os.chdir(_workspace)
try:
    _seq = _SEQ(name="Farm", loop_phases=[_PHASE(name="A", steps=[_STEP(point_id=1)])],
                points=[_CP(id=1, x=10, y=20, name="A")])
    _b = _SB(_seq, Path("sequences/farm/sequence.json"), "sequences")

    _z = _b.market_data()
    check("ohne Datei: kein Fehler, nur nichts da",
          _z["available"] is False and _z["error"] == "" and _z["top"] == [])
    check("und kein Lauf gestartet", _z["run"]["started"] is False)

    _file = _analysis_root / _bm.MARKET_SUMMARY_FILE
    _file.parent.mkdir(parents=True, exist_ok=True)
    _row = lambda d, p, item, gear, std=None, pot=None: {     # noqa: E731
        "date": d, "place": p, "item": item, "gear": gear, "standard": std,
        "potion": pot, "with_potion": gear + pot if pot is not None else None,
        "sold_to": "Spieler"}
    _file.write_text(json.dumps({
        "created": "2026-12-02 20:25",
        "top": [_row("2026-12-02 20:25", 1, "anglerfish", 288872, 112660, 8502),
                _row("2026-12-02 20:25", 2, "oak", 239043, 93227, 11053)],
        "history": [_row("2026-12-02 20:25", 1, "anglerfish", 288872, 112660, 8502),
                    _row("2026-12-02 20:25", 2, "oak", 239043, 93227, 11053),
                    {**_row("2026-10-04 02:07", 1, "oak", 319845), "product": "oak_log"},
                    _row("2026-09-13 10:43", 1, "pine", 300000),
                    "kein Eintrag"]}), encoding="utf-8")

    _z = _b.market_data()
    check("die Datei wird gelesen", _z["available"] and _z["created"] == "2026-12-02 20:25"
          and [z["item"] for z in _z["top"]] == ["anglerfish", "oak"])
    check("die Auswahl: erst der letzte Lauf, dann was nur früher oben stand",
          _z["items"] == ["anglerfish", "oak", "pine"])
    check("ohne Wahl zeigt der Verlauf das beste Item",
          _z["item"] == "anglerfish" and len(_z["series"]) == 1)
    check("Läufe zählen nach Datum, ein kaputter Eintrag fliegt einzeln raus",
          _z["runs"] == 3)
    check("Produktnamen kommen aus jeder Zeile, die einen trägt, auch aus älteren Läufen",
          _z["names"] == {"oak": "oak_log"})

    _z = _b.market_data({"item": "oak"})
    check("eine Wahl zeigt den Verlauf dieses Items, jüngster oben",
          [z["date"] for z in _z["series"]] == ["2026-12-02 20:25", "2026-10-04 02:07"])
    check("und bleibt beim nächsten Nachfragen stehen", _b.market_data()["item"] == "oak")
    check("ein Item, das es nicht gibt, fällt aufs beste zurück",
          _b.market_data({"item": "weg"})["item"] == "anglerfish")

    # ------------------------------------------------------------ Läufe wählen
    _runs = _b.market_data({"run": ""})["runs_list"]
    check("die Läufe: der letzte zuerst, dann die älteren, keiner doppelt",
          [(r["id"], r["stamp"]) for r in _runs]
          == [("", "2026-12-02 20:25"), ("2026-10-04 02:07", "2026-10-04 02:07"),
              ("2026-09-13 10:43", "2026-09-13 10:43")])
    check("und jeder nennt sein bestes Item",
          [r["best"] for r in _runs] == ["anglerfish", "oak", "pine"])
    _z = _b.market_data({"run": "2026-10-04 02:07"})
    check("ein älterer Lauf zeigt in der Mitte seine Zeilen von damals",
          _z["selected_run"] == "2026-10-04 02:07"
          and [(z["item"], z["gear"]) for z in _z["top"]] == [("oak", 319845)])
    check("und der Verlauf folgt seinem besten Item", _z["item"] == "oak")
    check("ein Lauf, den es nicht gibt, fällt auf den letzten zurück",
          _b.market_data({"run": "1999-01-01 00:00"})["selected_run"] == "")

    _same_minute = [dict(_row("2026-12-02 20:25", 1, "oak", n), run_id=key)
                    for n, key in ((300, "neu"), (200, "mitte"), (100, "früh"))]
    _file.write_text(json.dumps({"top": _same_minute[:1], "history": _same_minute}),
                     encoding="utf-8")
    _z = _b.market_data({"run": "mitte"})
    check("drei Läufe in derselben Minute lassen sich einzeln wählen",
          [r["id"] for r in _z["runs_list"]] == ["", "mitte", "früh"]
          and _z["runs"] == 3 and [r["gear"] for r in _z["top"]] == [200])

    # ------------------------------------------------------------ RP pro Gold
    _ritual = {"lot": 20000, "items": [{"item": "leather_trousers"}, "kein Eintrag"],
               "rituals": [{"ritual": "marked_skull"}]}
    check("eine Datei ohne Ritual Power (Lauf von davor) ist kein Fehler",
          _b.market_data({"run": ""})["ritual"] == {})
    _file.write_text(json.dumps({"top": _same_minute[:1], "history": _same_minute,
                                 "ritual": _ritual}), encoding="utf-8")
    _z = _b.market_data()
    check("Ritual Power kommt durch, ein kaputter Eintrag fliegt einzeln raus",
          _z["ritual"]["items"] == [{"item": "leather_trousers"}]
          and _z["ritual"]["rituals"] == _ritual["rituals"])
    check("bei einem älteren Lauf steht es nicht: es sind die Preise des letzten",
          _b.market_data({"run": "mitte"})["ritual"] == {})

    _mixed = [{"item": "Erz", "item_id": n, "place": n} for n in (1, 2)]
    _file.write_text(json.dumps({"top": _mixed, "history": _mixed,
                                 "ritual": {"items": [], "rituals": [{"gold": 10}]}}), encoding="utf-8")
    _z = _b.market_data({"run": ""})
    check("Einkauf ohne Einzelrangliste bleibt sichtbar", _z["ritual"]["rituals"] == [{"gold": 10}])
    check("gleichnamige Produkte haben getrennte Verläufe",
          len(set(_z["items"])) == 2 and [r["item_id"] for r in _z["series"]] == [1])

    _file.write_text("{halb", encoding="utf-8")
    _z = _b.market_data()
    check("eine kaputte Datei wird gemeldet, nicht als leer verschwiegen",
          not _z["available"] and "nicht lesbar" in _z["error"])

    # ------------------------------------------------------------ Start
    class _Proc:
        def __init__(self, code=None, reply="STARTED"):
            self.code = code
            self.stdout = StringIO(reply + "\n")

        def poll(self):
            return self.code

        def wait(self):
            return self.code

    _calls = []

    def _popen(args, **kw):
        _calls.append((args, kw))
        return _proc

    _proc = _Proc()
    _old_popen = _bm.subprocess.Popen
    _bm.subprocess.Popen = _popen
    try:
        _z = _b.market_run()
        check("die Analyse startet als eigener Prozess, nicht als Import",
              len(_calls) == 1 and _calls[0][0][1:] == ["-m", "market_analysis.run", "--studio"])
        check("im Repo, wo market_analysis liegt",
              Path(_calls[0][1]["cwd"]) == _analysis_root)
        check("und der Reiter weiss, dass sie läuft",
              _z["run"]["running"] and _z["message"] == "Analyse gestartet.")
        _z = _b.market_run()
        check("ein zweiter Klick startet keine zweite", len(_calls) == 1
              and "läuft schon" in _z["message"])

        # Der Stand rutscht zwischen den Wartemeldungen des API-Limits aus den
        # letzten Zeilen; gemeldet am 12.12.2026 („nicht sichtbar, wo es gerade ist").
        (_analysis_root / _bm.MARKET_LOG_FILE).write_text(
            "Lauf-Sanity-Check: unauffaellig (letzter Lauf: 2026-12-09T22:23:59).\n"
            "Hole Kaufgebot-Stufen fuer 165 von 196 Items (alle 1.5 s einen Abruf)...\n"
            "  Kaufgebot-Stufen: 20/178\n" + "  Kaufgebot-Stufen: 30/178\n"
            + "  API-Limit erreicht (50 Abrufe je Minute) - warte 20 s auf das naechste Fenster ...\n"
            * (_bm.LOG_TAIL + 2), encoding="utf-8")
        _run = _b.market_data()["run"]
        check("der Stand steht da, auch wenn er nicht mehr unter den letzten Zeilen ist",
              _run["progress"] == {"what": "Kaufgebot-Stufen", "done": 30, "total": 178}
              and not any("30/178" in z for z in _run["tail"]))
        check("eine Zeile mit Doppelpunkt, aber ohne Zahl ist kein Stand",
              _bm.market_progress(["Lauf-Sanity-Check: unauffaellig (letzter Lauf: 2026-12-09)."])
              is None and _bm.market_progress(["  Kaufgebot-Stufen: 0/0"]) is None)

        _proc.code = 1
        _file.write_text(json.dumps({"top": _same_minute[:1], "history": _same_minute}),
                         encoding="utf-8")
        (_analysis_root / _bm.MARKET_LOG_FILE).write_text(
            "Traceback (most recent call last):\n"
            "ModuleNotFoundError: No module named 'pandas'\n", encoding="utf-8")
        _z = _b.market_data({"run": "mitte"})
        _run = _z["run"]
        check("bei einem Abbruch bleibt der gewählte ältere Lauf stehen",
              _z["selected_run"] == "mitte")
        check("ein Abbruch wird als Abbruch gemeldet",
              _run["running"] is False and _run["ok"] is False)
        check("mit den letzten Zeilen der Ausgabe",
              _run["tail"][-1].startswith("ModuleNotFoundError"))
        check("und ein fehlendes Paket nennt den Befehl, der es installiert",
              "market_analysis/requirements.txt" in _run["hint"])

        _proc = _Proc(75, "BUSY")
        _z = _b.market_run()
        check("ein Lauf in einem anderen Fenster meldet den belegten Start",
              "läuft schon" in _z["message"] and _z["selected_run"] == "mitte")

        _proc = _Proc()
        _z = _b.market_run()
        check("nach dem Ende geht ein neuer Start", len(_calls) == 3 and _z["run"]["running"])
        # Wer gerade einen alten Lauf ansieht, bekommt nach dem Ende den neuen —
        # sonst stünde nach „Analyse starten“ das Alte da.
        _file.write_text(json.dumps({"created": "2026-12-03 08:00",
                                     "top": [_row("2026-12-03 08:00", 1, "oak", 250000, 95000, 11000)],
                                     "history": [_row("2026-12-03 08:00", 1, "oak", 250000, 95000, 11000),
                                                 _row("2026-10-04 02:07", 1, "oak", 319845)]}),
                         encoding="utf-8")
        check("während des Laufs bleibt die Wahl stehen",
              _b.market_data({"run": "2026-10-04 02:07"})["selected_run"] == "2026-10-04 02:07")
        _proc.code = 0
        _z = _b.market_data()
        _run = _z["run"]
        check("ein sauberes Ende ist ok und ohne Hinweis", _run["ok"] is True and _run["hint"] == "")
        check("und die Mitte springt auf den neuen Lauf",
              _z["selected_run"] == "" and _z["top"][0]["gear"] == 250000)
        (_analysis_root / _bm.MARKET_LOG_FILE).write_text(
            "⚠ Item-Katalog konnte nicht aktualisiert werden: gesperrt\n", encoding="utf-8")
        _run = _b.market_data()["run"]
        check("eine gesperrte Katalogdatei wird auch bei erfolgreicher Analyse gemeldet",
              _run["ok"] is True and "gesperrt" in _run["hint"] and not _run["catalog"])

        # stderr läuft in dieselbe Leitung: eine Warnung des Interpreters steht
        # vor der Antwort. Gelesen wurde nur die erste Zeile — das Fenster meldete
        # „Nicht gestartet“ und wartete auf das Ende der Analyse, die längst lief.
        _proc = _Proc(None, "<frozen site>:1: Warning: veraltet\nSTARTED")
        _z = _b.market_run()
        check("eine Zeile vor der Antwort hält den Start nicht auf",
              len(_calls) == 4 and _z["run"]["running"] and _z["message"] == "Analyse gestartet.")
        _proc.code = 0
        _proc = _Proc(1, "Traceback (most recent call last):\n"
                         "ModuleNotFoundError: No module named 'market_analysis'")
        _z = _b.market_run()
        check("ohne Antwort steht im Fehler, was der Prozess gesagt hat",
              not _z["run"]["running"] and "ModuleNotFoundError" in _z["message"]
              and _z["message"].startswith("Nicht gestartet"))
    finally:
        _bm.subprocess.Popen = _old_popen
finally:
    _bm._repo_root = _old_repo_root
    _os.chdir(_cwd)
