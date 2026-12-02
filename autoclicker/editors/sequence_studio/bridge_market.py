"""Der Reiter „Markt“: Zusammenfassung und Verlauf der Marktanalyse — und ihr Start.

Die Marktanalyse ist ein eigenes Subsystem (`market_analysis/`, eigene Pakete,
eigenes README) und bleibt es. **Die Verbindung ist eine Datei, kein Import** —
dieselbe Regel wie bei `marktwert.json`: die Analyse schreibt
`zusammenfassung.json` (dieselben Zeilen wie ihre Blätter „Zusammenfassung“
und „Verlauf“), dieser Reiter liest sie. Gestartet wird die Analyse als
**eigener Prozess** (`python -m market_analysis.analysis`): sie braucht pandas,
läuft ein bis zwei Minuten und soll das Fenster dabei nicht anhalten. Ein Aufruf
von hier ist ein Name auf der Kommandozeile, kein `import` — die Trennung im
Import-Baum, die zwei Tests messen, bleibt.

Was der Prozess ausgibt, landet in `analyse.log` neben der Datei; der Reiter
zeigt die letzten Zeilen und fragt alle zwei Sekunden nach, solange er läuft.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

# Relativ zum Arbeitsverzeichnis wie alle Pfade der App (und wie der Standard von
# `scan_market_value_file`). Ein Test hält sie gegen die Stelle, an die die
# Analyse schreibt — verschiebt sie ihre Ausgabe, zeigte der Reiter sonst still
# ins Leere.
MARKET_SUMMARY_FILE = "market_analysis/output/zusammenfassung.json"
MARKET_LOG_FILE = "market_analysis/output/analyse.log"

# Wie viele Zeilen der Ausgabe der Reiter zeigt: genug für die letzte Meldung
# samt Fortschritt, zu wenig, um ein zweites Konsolenfenster nachzubauen.
LOG_TAIL = 12

# Woran ein fehlendes Paket zu erkennen ist, und was dann zu tun ist. Die Pakete
# der Analyse stehen bewusst NICHT in der requirements.txt des Autoclickers.
_MISSING_PACKAGE = "ModuleNotFoundError"
_INSTALL_HINT = ("Der Marktanalyse fehlen Pakete: "
                 "python -m pip install -r market_analysis/requirements.txt")


def _repo_root() -> Path:
    """Wo `market_analysis/` liegt — von dort aus startet der Prozess."""
    return Path(__file__).resolve().parents[3]


class BridgeMarketMixin:
    """Der Reiter „Markt“: lesen, was die Analyse abgelegt hat, und sie starten."""

    def _market_init(self) -> None:
        self._market_proc: Optional[subprocess.Popen] = None
        self._market_started: Optional[float] = None
        self._market_finished: Optional[float] = None
        # Welches Item der Verlauf zeigt. "" heisst: das beste des letzten Laufs.
        self._market_item: str = ""

    # ------------------------------------------------------------ Momentaufnahme

    def market_data(self, data: Optional[dict] = None) -> dict:
        """Alles, was der Reiter zeichnet. Eigener Gegenstand → über `ask()`."""
        if isinstance(data, dict) and "item" in data:
            self._market_item = str(data.get("item") or "")
        summary, error = self._market_read()
        top = summary.get("top", [])
        history = summary.get("history", [])
        items = self._market_items(top, history)
        if self._market_item not in items:
            self._market_item = items[0] if items else ""
        return {
            "file": MARKET_SUMMARY_FILE,
            "available": bool(top or history),
            "error": error,
            "created": summary.get("created", ""),
            "top": top,
            "items": items,
            "item": self._market_item,
            # Juengster Lauf oben — dieselbe Richtung wie im Blatt „Verlauf“.
            "series": [z for z in history if z.get("item") == self._market_item],
            "runs": len({z.get("date") for z in history}),
            "run": self._market_run_state(),
        }

    def market_run(self, data: Optional[dict] = None) -> dict:
        """Startet die Analyse als eigenen Prozess; läuft schon einer, nicht noch einen."""
        if self._market_running():
            return dict(self.market_data(), message="Die Analyse läuft schon.")
        log = Path(MARKET_LOG_FILE)
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            handle = open(log, "w", encoding="utf-8")
        except OSError as e:
            return dict(self.market_data(), message=f"Protokoll nicht anlegbar: {e}")
        # Ungepuffert und in UTF-8: sonst kommt der Fortschritt erst am Ende, und
        # die Zeichen der Analyse (⚠, ℹ) rissen den Lauf in cp1252 ab.
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        # Der Prozess bekommt seine eigene Kopie des Handles; unsere wird danach
        # in jedem Fall geschlossen.
        with handle:
            try:
                proc = subprocess.Popen(
                    [sys.executable, "-m", "market_analysis.analysis"],
                    cwd=str(_repo_root()), stdout=handle, stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL, env=env)
            except OSError as e:
                return dict(self.market_data(), message=f"Nicht gestartet: {e}")
        self._market_proc = proc
        self._market_started = time.time()
        self._market_finished = None
        return dict(self.market_data(), message="Analyse gestartet.")

    # ------------------------------------------------------------ Datei

    @staticmethod
    def _market_read() -> tuple[dict, str]:
        """Inhalt von `zusammenfassung.json`, oder der Grund, warum nicht.

        Eine FEHLENDE Datei ist kein Fehler, sondern der Normalfall vor dem
        ersten Lauf — dieselbe Unterscheidung wie beim Ertrag im Bericht.
        """
        path = Path(MARKET_SUMMARY_FILE)
        if not path.exists():
            return {}, ""
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            return {}, f"{path} nicht lesbar ({e})"
        if not isinstance(raw, dict):
            return {}, f"{path} hat ein unbekanntes Format"
        return {
            "created": str(raw.get("created") or ""),
            "top": [z for z in raw.get("top") or [] if isinstance(z, dict)],
            "history": [z for z in raw.get("history") or [] if isinstance(z, dict)],
        }, ""

    @staticmethod
    def _market_items(top: list, history: list) -> list:
        """Die Items für die Auswahl des Verlaufs: erst die des letzten Laufs in
        seiner Reihenfolge, danach, was nur früher einmal oben stand (A–Z)."""
        first = [str(z.get("item")) for z in top if z.get("item")]
        rest = sorted({str(z.get("item")) for z in history if z.get("item")} - set(first))
        return list(dict.fromkeys(first)) + rest

    # ------------------------------------------------------------ Prozess

    def _market_running(self) -> bool:
        return self._market_proc is not None and self._market_proc.poll() is None

    def _market_run_state(self) -> dict:
        proc = self._market_proc
        if proc is None:
            return {"running": False, "started": False, "ok": None, "seconds": 0,
                    "tail": [], "hint": ""}
        code = proc.poll()
        if code is not None and self._market_finished is None:
            self._market_finished = time.time()
        end = self._market_finished or time.time()
        tail = self._market_tail()
        hint = _INSTALL_HINT if code and any(_MISSING_PACKAGE in z for z in tail) else ""
        return {
            "running": code is None,
            "started": True,
            "ok": None if code is None else code == 0,
            "seconds": int(end - (self._market_started or end)),
            "tail": tail,
            "hint": hint,
        }

    @staticmethod
    def _market_tail() -> list:
        try:
            lines = Path(MARKET_LOG_FILE).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return []
        return [z for z in lines.splitlines() if z.strip()][-LOG_TAIL:]
