"""Der Reiter „Bericht": was die vergangenen Läufe hinterlassen haben.

Der Live-Run zeigt das Jetzt, dieser Reiter das Gestern. Er beantwortet die eine
Frage, die man nach einer langen Nacht hat und bis hierher nur raten konnte:
**welcher Schritt läuft am häufigsten in den Timeout?**

Gerechnet wird nicht hier, sondern in `tools/log_report.py` — demselben Werkzeug,
das die Kommandozeile benutzt. Eine zweite Auswertung „fürs Fenster" wäre eine,
die andere Zahlen nennt als der Weg, den die README beschreibt. Die Richtung
stimmt dabei so, wie sie schon immer beschrieben war: **das Werkzeug importiert
nichts aus `autoclicker/`, die Brücke ruft das Werkzeug** — nie umgekehrt.
Deshalb steht der Import hier unten in der Methode und in einem `try`: fehlt
`tools/`, ist das ein Reiter, der sich erklärt, und kein Fenster, das nicht
aufgeht.

Der Ertrag ist derselbe Gedanke eine Stufe weiter: `item_found` aus dem Log mal
`marktwert.json` aus der Marktanalyse. Auch dort wird nichts importiert — die
Verbindung zwischen den beiden Subsystemen ist eine Datei und bleibt eine.
"""

from pathlib import Path
from typing import Optional

from ...config import CONFIG
from .bridge_contract import put_repo_on_path

# Wie viele Log-Dateien höchstens gelesen werden, neueste zuerst. `logs/` wächst
# mit jedem Start, und der Reiter wird bei jedem Öffnen gezeichnet: ohne Deckel
# liest ein halbes Jahr Betrieb bei jedem Klick mit. Was wegfällt, wird gesagt —
# eine stillschweigend gekürzte Auswertung ist schlimmer als eine kurze.
MAX_FILES = 50

# Wie viele Zeilen eine Rangliste zeigt. Dieselbe Zahl wie in der Konsolen-
# Ausgabe des Werkzeugs, damit beide Wege dasselbe Bild geben.
RANK_ROWS = 10


class BridgeReportMixin:
    """Der Reiter „Bericht": Session-Logs lesen und bewerten."""

    def _report_init(self) -> None:
        # Welche Sitzung offen ist. "" heisst „alle zusammen" — der Normalfall,
        # denn die Frage nach dem hängenden Schritt stellt sich über die Nacht
        # und nicht über eine einzelne Datei.
        self._report_choice: str = ""

    # ------------------------------------------------------------ Momentaufnahme

    def studio_trends(self, data: Optional[dict] = None) -> dict:
        """Erkannte Items aller Sitzungen mit demselben lokalen Preisstand bewerten."""
        evaluate, error = self._report_tool()
        if not evaluate:
            return {"error": error, "rows": []}
        paths = self._report_files(self._report_folder())
        report = evaluate(paths, breakdown=True)
        prices = self._yield(report) or {}
        values = {name: price for name, _, price, _ in prices.get("rows", [])}
        rows = []
        for session in report["sessions"]:
            products = session.pop("products")
            known = set(products).intersection(values)
            gold = sum(products[name] * values[name] for name in known) if known else None
            rows.append(dict(session, gold=gold, missing=len(products.keys() - values.keys())))
        return {"rows": rows, "limit": MAX_FILES, "unreadable": len(report["unreadable"])}

    def report_data(self, data: Optional[dict] = None) -> dict:
        """Alles, was der Reiter zeichnet. Eigener Gegenstand, nicht die Sequenz.

        Geht deshalb über `ask()` und nicht über `call()`: eine Antwort von hier
        als Momentaufnahme zu behandeln zerschösse den Editor-Zustand.
        """
        if isinstance(data, dict) and "file" in data:
            self._report_choice = str(data.get("file") or "")

        folder = self._report_folder()
        all_of = self._report_files(folder)
        evaluate, error = self._report_tool()
        if evaluate is None:
            return self._report_empty(folder, error)

        total = evaluate(all_of)
        names = {s["file"] for s in total["sessions"]}
        # Eine Wahl, deren Datei es nicht mehr gibt, fällt auf „alle" zurück
        # statt einen leeren Bericht zu zeigen: der Ordner wird aufgeräumt,
        # das Fenster steht derweil offen.
        if self._report_choice and self._report_choice not in names:
            self._report_choice = ""

        if self._report_choice:
            one = [p for p in all_of if p.name == self._report_choice]
            report = evaluate(one)
        else:
            report = total

        return {
            "folder": str(folder.resolve()) if folder else "",
            "active": bool(CONFIG.session_log_enabled),
            "available": True,
            "error": "",
            "selected": self._report_choice,
            # Neueste zuerst: danach sucht man. Die Auswertung selbst liest in
            # Dateireihenfolge, das ändert an den Summen nichts.
            "sessions": list(reversed(total["sessions"])),
            "skipped_files": max(0, len(self._report_all_files(folder)) - len(all_of)),
            "brief": self._report_brief(report),
            # Welcher Block hinter einem Timeout-Namen steht — aufgelöst gegen
            # die offene Sequenz, damit die Rangzeile den Block öffnen kann.
            "targets": self._report_targets(report),
            "yield_value": self._yield(report),
        }

    # ------------------------------------------------------------ Dateien

    def _report_folder(self) -> Optional[Path]:
        folder = Path(CONFIG.session_log_dir or "logs")
        return folder if folder.is_dir() else None

    @staticmethod
    def _report_all_files(folder: Optional[Path]) -> list:
        if folder is None:
            return []
        return sorted(folder.glob("*.csv"))

    def _report_files(self, folder: Optional[Path]) -> list:
        return self._report_all_files(folder)[-MAX_FILES:]

    @staticmethod
    def _report_tool():
        """`evaluate` aus `tools/log_report.py`, oder der Grund, warum nicht.

        Der Import steht hier und nicht am Modulkopf: `tools/` gehört nicht zum
        Programm, sondern zum Repo. Fehlt es, soll der Reiter das sagen — nicht
        das Fenster beim Start damit umfallen.
        """
        put_repo_on_path()
        try:
            from tools.log_report import evaluate
        except ImportError as e:
            return None, f"tools/log_report.py nicht gefunden ({e})"
        return evaluate, ""

    def _report_empty(self, folder: Optional[Path], error: str) -> dict:
        return {
            "folder": str(folder.resolve()) if folder else "",
            "active": bool(CONFIG.session_log_enabled),
            "available": False,
            "error": error,
            "selected": "",
            "sessions": [],
            "skipped_files": 0,
            "brief": None,
            "yield_value": None,
        }

    # ------------------------------------------------------------ Auswertung

    def _report_targets(self, raw: dict) -> dict:
        """Timeout-Name → Sprungmarke auf den Block der offenen Sequenz.

        Das Log kennt nur den Namen des Schritts (`step.name`, sonst
        `Phase[n]`); die Stelle steht nicht drin. Aufgelöst wird gegen das
        Board, das gerade offen ist — bei einem Namen, den zwei Blöcke tragen,
        gewinnt der erste, und ein Lauf einer anderen Sequenz findet nichts.
        Beides ist ehrlicher als ein erfundenes Ziel.
        """
        import re
        from .model import PHASE_LOG_NAMES
        wanted = {name for name, _ in raw.get("timeouts", [])}
        # Die Warte-Ranglisten springen genauso zum Block — dieselbe Frage
        # („welcher ist das?"), dieselbe Antwort.
        for key in ("color_waits", "planned_waits"):
            wanted |= {row[0] for row in raw.get(key, [])[:RANK_ROWS]}
        if not wanted:
            return {}
        by_name, by_position = {}, {}
        for lane_index, lane in enumerate(self.board.lanes):
            for row, step in enumerate(lane.steps):
                target = {"view": "editor", "sequence": self.board.name,
                          "phase": lane_index, "row": row}
                if step.name:
                    by_name.setdefault(step.name, target)
                by_position[(PHASE_LOG_NAMES.get(lane.kind, lane.name), row + 1)] = target
        out = {}
        for name in wanted:
            if name in by_name:
                out[name] = by_name[name]
                continue
            # „Phase 2 #1/3[4]“: der Durchlauf gehört nicht zur Stelle.
            m = re.fullmatch(r"(.+?)(?: #\d+/\d+)?\[(\d+)\]", name)
            if m and (m.group(1), int(m.group(2))) in by_position:
                out[name] = by_position[(m.group(1), int(m.group(2)))]
        return out

    @staticmethod
    def _report_brief(raw: dict) -> dict:
        """Die Auswertung auf das eingedampft, was der Reiter zeigt.

        Die vollständigen Ranglisten mitzuschicken wäre bei einer Nacht mit
        hundert Item-Namen ein Vielfaches der Anzeige — und angezeigt werden
        ohnehin nur die obersten Zeilen.
        """
        verify_ok = raw["verify_ok"]
        miss = raw["verify_miss"]
        return {
            "sessions": len(raw["sessions"]),
            "duration": raw["duration"],
            "clicks": raw["events"].get("click", 0),
            "keys": raw["events"].get("key", 0),
            "timeouts": raw["timeouts"][:RANK_ROWS],
            "timeouts_total": sum(n for _, n in raw["timeouts"]),
            "items": raw["items"][:RANK_ROWS],
            "items_total": sum(n for _, n in raw["items"]),
            "detected": raw["detected"][:RANK_ROWS],
            # Beide Seiten der Nachprüfung: „12x ohne Wirkung" allein sagt
            # nichts, solange nicht dabeisteht, wie oft es geklappt hat.
            "verify_miss_total": sum(n for _, n in miss),
            "verify_miss": [[name, n, verify_ok.get(name, 0)]
                            for name, n in miss[:RANK_ROWS]],
            "disturbances": raw["disturbances"],
            # Geplant (Wartezeit am Block) gegen „auf Farbe" (das Spiel
            # entscheidet) — zwei Stellschrauben, also zwei Zahlen.
            "waits": raw.get("waits"),
            "color_waits": raw.get("color_waits", [])[:RANK_ROWS],
            "planned_waits": raw.get("planned_waits", [])[:RANK_ROWS],
            "unknown": raw["unknown"],
            "unreadable": raw["unreadable"],
        }

    def _yield(self, raw: dict) -> Optional[dict]:
        """Stückzahlen mal Marktwert — der tatsächliche Ertrag eines Laufs.

        **Die Zahl ist eine Obergrenze, keine Abrechnung.** `item_found` heisst
        „erkannt", nicht „eingesammelt und verkauft": ein Klick kann ins Leere
        gehen, ein Item im Inventar bleiben, ein Verkauf scheitern. Der Reiter
        schreibt das dazu, statt eine Genauigkeit zu behaupten, die das Log
        nicht hergibt.

        Ohne Marktwert-Datei gibt es Stückzahlen und sonst nichts. Das ist kein
        Fehlerfall, sondern der Normalfall ohne Marktanalyse — und dazu zählt
        auch der voreingestellte Pfad, solange die Analyse dort noch nichts
        abgelegt hat. Eine FEHLENDE Datei ist keine unlesbare: als „nicht
        lesbar" gemeldet, sucht man einen Defekt, wo nur ein Lauf fehlt.
        """
        path = str(CONFIG.scan_market_value_file or "")
        if not path or not raw["items"] or not Path(path).exists():
            return None
        from ...catalog import load_catalog
        from ...runtime.item_scan import load_market_values, market_value
        values = load_market_values(path)
        catalog = load_catalog(CONFIG.scan_catalog_file)
        if not values:
            return {"file": path, "readable": False, "rows": [],
                    "gold": 0.0, "per_hour": None, "without_value": []}

        lines, without, gold = [], [], 0.0
        for name, count in raw["items"]:
            value = market_value(values, name, catalog)
            if value is None:
                without.append([name, count])
                continue
            total_sum = value * count
            gold += total_sum
            lines.append([name, count, value, total_sum])
        lines.sort(key=lambda z: z[3], reverse=True)
        hours = raw["duration"] / 3600 if raw["duration"] > 0 else 0
        return {
            "file": path,
            "readable": True,
            "rows": lines,
            "gold": gold,
            "per_hour": (gold / hours) if hours else None,
            "without_value": without,
        }
