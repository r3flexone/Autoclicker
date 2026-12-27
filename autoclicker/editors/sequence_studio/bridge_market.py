"""Der Reiter „Markt“: Zusammenfassung und Verlauf der Marktanalyse — und ihr Start.

Die Marktanalyse ist ein eigenes Subsystem (`market_analysis/`, eigene Pakete,
eigenes README) und bleibt es. **Die Verbindung ist eine Datei, kein Import** —
dieselbe Regel wie bei `marktwert.json`: die Analyse schreibt
`zusammenfassung.json` (dieselben Zeilen wie ihre Blätter „Zusammenfassung“
und „Verlauf“), dieser Reiter liest sie. Gestartet wird die Analyse als
**eigener Prozess** (`python -m market_analysis.run --studio`). Während der
mehrminütigen Marktabfrage bleibt das Fenster bedienbar. Ein Aufruf
von hier ist ein Name auf der Kommandozeile, kein `import` — die Trennung im
Import-Baum, die zwei Tests messen, bleibt.

Was der Prozess ausgibt, landet in `analyse.log` neben der Datei; der Reiter
zeigt die letzten Zeilen und fragt alle zwei Sekunden nach, solange er läuft.
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import uuid
import time
from pathlib import Path
from typing import Optional

# Die Analyse schreibt ihre Dateien relativ zum Repository. Der Reiter nutzt
# denselben Ordner, auch wenn das Studio in einem anderen Arbeitsordner läuft.
MARKET_SUMMARY_FILE = "market_analysis/output/zusammenfassung.json"
MARKET_LOG_FILE = "market_analysis/output/analyse.log"

# Wie viele Zeilen der Ausgabe der Reiter zeigt: genug für die letzte Meldung
# samt Fortschritt, zu wenig, um ein zweites Konsolenfenster nachzubauen.
LOG_TAIL = 12

# Eine Fortschrittszeile der Analyse ("  Kaufgebot-Stufen: 25/178"). Sie steht
# im Log zwischen den Wartemeldungen der API und rutscht aus den letzten Zeilen
# heraus; der Reiter sucht deshalb im ganzen Log nach der letzten.
_PROGRESS = re.compile(r"^\s*(?P<what>[^:]{1,60}):\s*(?P<done>\d+)/(?P<total>\d+)\s*$")

# Woran ein fehlendes Paket zu erkennen ist, und was dann zu tun ist. Die Pakete
# der Analyse stehen bewusst NICHT in der requirements.txt des Autoclickers.
_MISSING_PACKAGE = "ModuleNotFoundError"
_INSTALL_HINT = ("Der Marktanalyse fehlen Pakete: "
                 "python -m pip install -r market_analysis/requirements.txt")


def _repo_root() -> Path:
    """Wo `market_analysis/` liegt — von dort aus startet der Prozess."""
    return Path(__file__).resolve().parents[3]


def _run_key(row: dict) -> str:
    """Gespeicherte Lauf-ID, bei Dateien aus älteren Versionen das Datum."""
    return str(row.get("run_id") or row.get("date") or "")


def _separate_products(rows: list) -> None:
    """Bei Namenskollisionen die ID auch im Auswahlfeld und Verlauf zeigen."""
    identities = {}
    for row in rows:
        if row.get("item_id") is not None:
            identities.setdefault(row.get("item"), set()).add(row["item_id"])
    for row in rows:
        name = row.get("item")
        if len(identities.get(name, ())) > 1 and row.get("item_id") is not None:
            suffix = f" (#{row['item_id']})"
            row["item"] = name + suffix
            if row.get("product"):
                row["product"] += suffix


def _ritual(raw) -> dict:
    """RP pro Gold aus der Datei, oder `{}`: ein Lauf von davor kennt es nicht."""
    if not isinstance(raw, dict) or not (raw.get("items") or raw.get("rituals")):
        return {}
    return {"lot": raw.get("lot") or 0,
            "items": [z for z in raw.get("items") or [] if isinstance(z, dict)],
            "can_plan": bool(raw.get("offers")),
            "can_farm": bool(raw.get("offers") and raw.get("power")),
            "rituals": [z for z in raw.get("rituals") or [] if isinstance(z, dict)]}


class BridgeMarketMixin:
    """Der Reiter „Markt“: lesen, was die Analyse abgelegt hat, und sie starten."""

    def _market_init(self) -> None:
        self._market_start_lock = threading.Lock()
        self._market_cancel = None
        self._market_proc: Optional[subprocess.Popen] = None
        self._market_started: Optional[float] = None
        self._market_finished: Optional[float] = None
        # Welches Item der Verlauf zeigt. "" heisst: das beste des letzten Laufs.
        self._market_item: str = ""
        # Welcher Lauf in der Mitte steht (seine ID). "" heisst: der letzte.
        self._market_choice: str = ""

    # ------------------------------------------------------------ Momentaufnahme

    def market_data(self, data: Optional[dict] = None) -> dict:
        """Alles, was der Reiter zeichnet. Eigener Gegenstand → über `ask()`.

        `{"run": ID}` wählt den Lauf, der in der Mitte steht (`""` = der
        letzte), `{"item": Name}` das Item, dessen Verlauf rechts steht.
        """
        if isinstance(data, dict) and "item" in data:
            self._market_item = str(data.get("item") or "")
        if isinstance(data, dict) and "run" in data:
            self._market_choice = str(data.get("run") or "")
            # Ein anderer Lauf: rechts sein bestes Item, nicht das zuletzt gewählte
            # eines anderen Laufs — es sei denn, dieselbe Anfrage nennt eines.
            if "item" not in data:
                self._market_item = ""
        # Zuerst der Prozess: ist er gerade fertig geworden, springt die Mitte
        # auf den neuen Lauf — sonst stünde nach „Analyse starten“ der alte da.
        run = self._market_run_state()
        summary, error = self._market_read()
        latest = summary.get("top", [])
        history = summary.get("history", [])
        _separate_products(latest + history)
        runs = self._market_runs(summary.get("created", ""), latest, history)
        if self._market_choice not in {r["id"] for r in runs}:
            self._market_choice = ""
        top = latest if not self._market_choice else sorted(
            (z for z in history if _run_key(z) == self._market_choice),
            key=lambda z: z.get("place") or 0)
        items = self._market_items(top, history)
        if self._market_item not in items:
            self._market_item = items[0] if items else ""
        return {
            "file": MARKET_SUMMARY_FILE,
            "preferences": self._market_preferences(),
            "available": bool(latest or history or summary.get("ritual") or summary.get("planning")),
            "planning": not self._market_choice and bool(summary.get("planning")),
            "error": error,
            "created": summary.get("created", ""),
            "top": top,
            "runs_list": runs,
            "selected_run": self._market_choice,
            "items": items,
            # Rezeptname -> Produkt (`magical` -> `magical_log`); Schlüssel bleibt
            # der Rezeptname, an ihm hängt der Verlauf.
            "names": self._market_names(latest, history),
            "item": self._market_item,
            # Juengster Lauf oben — dieselbe Richtung wie im Blatt „Verlauf“.
            "series": [z for z in history if z.get("item") == self._market_item],
            # RP pro Gold steht nur beim letzten Lauf: der Verlauf hebt es nicht auf,
            # und unter dem Datum eines alten Laufs waeren es die Preise von heute.
            "ritual": {} if self._market_choice else summary.get("ritual", {}),
            "runs": len(runs),
            "run": run,
        }

    @staticmethod
    def _market_preferences() -> dict:
        path = _repo_root() / "market_analysis/output/studio.json"
        try:
            values = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return {}
        return {k: values[k] for k in ("stars", "account", "filters")
                if isinstance(values, dict) and isinstance(values.get(k), dict)}

    def market_preferences(self, data: dict) -> dict:
        """Auch bei privatem WebView-Profil zwischen Sitzungen merken."""
        from ...utils import atomic_write

        keys = ("stars", "account", "filters")
        if not isinstance(data, dict) or not all(isinstance(data.get(k), dict) for k in keys):
            return {"error": "Ungültige Markteinstellungen."}
        try:
            atomic_write(_repo_root() / "market_analysis/output/studio.json",
                         json.dumps({k: data[k] for k in keys}, ensure_ascii=False, indent=2))
        except (OSError, ValueError) as exc:
            return {"error": f"Markteinstellungen nicht gespeichert. {exc}"}
        return {"ok": True}

    def studio_market(self, data: Optional[dict] = None) -> dict:
        """Dashboard und Vergleich bleiben unabhängig vom ausgewählten historischen Lauf."""
        summary, error = self._market_read()
        return {"created": summary.get("created", ""), "top": summary.get("top", []), "error": error}

    def market_query(self, data: dict) -> dict:
        """Wie der Lauf selbst isoliert und ohne Import der Analyse ins Studio."""
        if not isinstance(data, dict) or data.get("action") not in ("rank", "purchase", "history", "ritual_farm"):
            return {"error": "Unbekannte Marktanfrage."}
        env = dict(os.environ, PYTHONIOENCODING="utf-8",
                   PYTHONPATH=str(Path(__file__).resolve().parents[3]))
        try:
            result = subprocess.run([sys.executable, "-m", "market_analysis.planner"],
                                    cwd=str(_repo_root()), input=json.dumps(data), env=env,
                                    capture_output=True, encoding="utf-8", timeout=30, check=True)
            return json.loads(result.stdout)
        except (OSError, subprocess.SubprocessError, ValueError):
            return {"error": "Planung fehlgeschlagen. Bitte die Analyse neu starten."}

    def market_run(self, data: Optional[dict] = None) -> dict:
        """Startet die Analyse als eigenen Prozess; läuft schon einer, nicht noch einen."""
        with self._market_start_lock:
            return self._market_start((data or {}).get("account"))

    def market_cancel(self, data=None) -> dict:
        """Nur dem eigenen Auftrag einen Abbruch am nächsten sicheren Punkt melden."""
        with self._market_start_lock:
            if not self._market_cancel or not self._market_running():
                return {"error": "Keine eigene Analyse aktiv."}
            try:
                self._market_cancel.touch()
            except OSError as exc:
                return {"error": str(exc)}
            return {"ok": True}

    def _market_start(self, account=None) -> dict:
        if self._market_running():
            return dict(self.market_data(), message="Die Analyse läuft schon.")
        env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        cancel = Path(tempfile.gettempdir()) / f"studio-market-{uuid.uuid4().hex}.cancel"
        env["STUDIO_MARKET_CANCEL"] = str(cancel)
        if isinstance(account, dict):
            env["IDLECLANS_MARKET_ACCOUNT"] = json.dumps(account)
        try:
            proc = subprocess.Popen(
                [sys.executable, "-m", "market_analysis.run", "--studio"],
                cwd=str(_repo_root()), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", env=env)
        except OSError as e:
            return dict(self.market_data(), message=f"Nicht gestartet: {e}")
        # Die Antwort kommt vor dem Import der Analyse und vor jedem Netzzugriff.
        with proc.stdout as response:
            reply, noise = self._market_reply(response)
        if reply != "STARTED":
            proc.wait()
            message = ("Die Analyse läuft schon." if reply == "BUSY"
                       else f"Nicht gestartet: {noise or 'keine Antwort vom Prozess'}")
            return dict(self.market_data(), message=message)
        self._market_started = time.time()
        self._market_finished = None
        self._market_cancel = cancel
        self._market_proc = proc
        return dict(self.market_data(), message="Analyse gestartet.")

    @staticmethod
    def _market_reply(response) -> tuple[str, str]:
        """Die Antwort des Prozesses (`STARTED`/`BUSY`, leer ohne) und was davor stand.

        stderr läuft in dieselbe Leitung, und eine Warnung des Interpreters steht
        VOR der Antwort. Gelesen wurde nur die erste Zeile: das Fenster meldete
        „Nicht gestartet“, während die Analyse lief, und wartete dann auf deren
        Ende. Gelesen wird deshalb bis zur Antwort oder bis die Leitung zu ist.
        """
        noise = []
        for line in iter(response.readline, ""):
            reply = line.strip()
            if reply in ("STARTED", "BUSY"):
                return reply, "\n".join(noise).strip()
            noise.append(reply)
        return "", "\n".join(noise).strip()

    # ------------------------------------------------------------ Datei

    @staticmethod
    def _market_read() -> tuple[dict, str]:
        """Inhalt von `zusammenfassung.json`, oder der Grund, warum nicht.

        Eine FEHLENDE Datei ist kein Fehler, sondern der Normalfall vor dem
        ersten Lauf — dieselbe Unterscheidung wie beim Ertrag im Bericht.
        """
        path = _repo_root() / MARKET_SUMMARY_FILE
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
            "ritual": _ritual(raw.get("ritual")),
            "planning": bool(raw.get("planner")),
        }, ""

    @staticmethod
    def _market_runs(created: str, latest: list, history: list) -> list:
        """Die Läufe zum Anklicken, jüngster oben: Datum, wie viele Items, das beste.

        Der erste Eintrag ist immer der letzte Lauf (ID `""` heisst „der
        letzte“ — so bleibt die Wahl nach einem neuen Lauf nicht am alten hängen).
        Ältere kommen aus dem Verlauf; ihre Zeilen sind die Zusammenfassung von
        damals, also genau das, was die Mitte für sie zeichnet.
        """
        def entry(key, rows):
            best = min(rows, key=lambda z: z.get("place") or 0) if rows else {}
            return {"id": key, "stamp": best.get("date") or created, "items": len(rows),
                    "best": best.get("item", ""), "rank_gold": best.get("rank_gold", best.get("gear")),
                    "source": best.get("source")}
        # Der letzte Lauf steht im Verlauf unter dem Datum SEINER Zeilen, und das
        # kann eine Minute vor `created` liegen (die Datei wird am Ende geschrieben).
        own = _run_key(latest[0]) if latest else ""
        out = [entry("", latest)] if latest else []
        by_run: dict = {}
        for z in history:
            by_run.setdefault(_run_key(z), []).append(z)
        for key, rows in by_run.items():
            if key and key != own:
                out.append(entry(key, rows))
        return out

    @staticmethod
    def _market_items(top: list, history: list) -> list:
        """Die Items für die Auswahl des Verlaufs: erst die des letzten Laufs in
        seiner Reihenfolge, danach, was nur früher einmal oben stand (A–Z)."""
        first = [str(z.get("item")) for z in top if z.get("item")]
        rest = sorted({str(z.get("item")) for z in history if z.get("item")} - set(first))
        return list(dict.fromkeys(first)) + rest

    @staticmethod
    def _market_names(latest: list, history: list) -> dict:
        """Rezeptname -> Produktname, aus jeder Zeile, die einen trägt. Ein älterer
        Lauf ohne das Feld bekommt so den Namen aus einem neueren."""
        return {str(z["item"]): str(z["product"]) for z in [*history, *latest]
                if z.get("item") and z.get("product")}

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
            if self._market_cancel:
                try:
                    self._market_cancel.unlink(missing_ok=True)
                except OSError:
                    pass
            if code == 0:
                self._market_choice = ""
        end = self._market_finished or time.time()
        lines = self._market_log_lines()
        tail = lines[-LOG_TAIL:]
        hint = _INSTALL_HINT if code and any(_MISSING_PACKAGE in z for z in tail) else ""
        if code == 0:
            hint = next((z for z in tail if z.startswith("⚠ Item-Katalog")), "")
        return {
            "running": code is None,
            "cancelling": bool(self._market_cancel and self._market_cancel.exists()),
            "started": True,
            "ok": None if code is None else code == 0,
            "seconds": int(end - (self._market_started or end)),
            "tail": tail,
            "catalog": next((z for z in tail if z.startswith("Item-Katalog aktualisiert")), ""),
            "progress": market_progress(lines) if code is None else None,
            "hint": hint,
        }

    @staticmethod
    def _market_log_lines() -> list:
        try:
            text = (_repo_root() / MARKET_LOG_FILE).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return []
        return [z for z in text.splitlines() if z.strip()]


def market_progress(lines: list) -> Optional[dict]:
    """Der Stand des laufenden Abschnitts aus der letzten Fortschrittszeile, oder None.

    Die Analyse meldet ihn nur alle paar Abrufe, und dazwischen stehen die
    Wartemeldungen des API-Limits (50 Abrufe je Minute) - in den letzten Zeilen
    war der Stand deshalb oft gar nicht mehr zu sehen."""
    for line in reversed(lines):
        found = _PROGRESS.match(line)
        if found and int(found["total"]) > 0:
            return {"what": found["what"].strip(), "done": int(found["done"]),
                    "total": int(found["total"])}
    return None
