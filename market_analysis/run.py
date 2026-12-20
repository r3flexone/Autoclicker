"""Prozessstart der Marktanalyse mit einer gemeinsamen Sperre für CLI und Studio."""

from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
import sqlite3
import sys
import traceback

if __package__:
    from .config import OUTPUT_DIR
else:  # direkter Start von analysis.py
    from config import OUTPUT_DIR


def run_locked(analyze, *, studio=False, folder=OUTPUT_DIR) -> int:
    """Die Schreibsperre gehört dem rechnenden Prozess und endet auch bei einem Absturz."""
    folder = Path(folder)
    try:
        folder.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(folder / "analyse.lock.sqlite", timeout=0)) as lock:
            try:
                lock.execute("BEGIN IMMEDIATE")
            except sqlite3.OperationalError as e:
                if e.sqlite_errorcode != sqlite3.SQLITE_BUSY:
                    raise
                print("BUSY" if studio else "Die Marktanalyse läuft schon.", flush=True)
                return 75
            if studio:
                return _studio_run(analyze, folder)
            return analyze()
    except (OSError, sqlite3.Error) as e:
        print(f"Marktanalyse fehlgeschlagen: {e}", flush=True)
        return 1


def _studio_run(analyze, folder: Path) -> int:
    """Die erste Zeile geht ans Fenster, die laufende Ausgabe danach ins Protokoll."""
    with (folder / "analyse.log").open("w", encoding="utf-8", buffering=1) as log:
        print("STARTED", flush=True)
        with redirect_stdout(log), redirect_stderr(log):
            try:
                return analyze()
            except Exception:
                traceback.print_exc()
                return 1


def _analyze() -> int:
    # Erst nach dem Öffnen des Protokolls laden: auch fehlende Pakete werden dort gemeldet.
    from .analysis import MarketCancelled, main
    try:
        return main()
    except MarketCancelled:
        print("Analyse im Studio abgebrochen.")
        return 130


if __name__ == "__main__":
    sys.exit(run_locked(_analyze, studio="--studio" in sys.argv[1:]))
