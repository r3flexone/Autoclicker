"""
Gemeinsame Bausteine für die datei-basierten Scan-Konfigurationen
(item_scans / boss_scans / icon_scans).

Diese Module folgen alle demselben Muster: ein Ordner mit einer JSON pro
Konfiguration. Das mechanische Skelett (Ordner anlegen, Datei schreiben,
Verzeichnis auflisten, alle laden) liegt hier zentral — die typ-spezifische
Serialisierung (Config ↔ dict) bleibt im jeweiligen Modul.
"""

import hashlib
import json
import logging
import os
from pathlib import Path
from typing import Callable

from ..utils import compact_json, sanitize_filename, save_tag, load_tag, err, atomic_write

logger = logging.getLogger("autoclicker")

# Exceptions die beim Laden einer JSON-Konfiguration auftreten können
# (korrupte/alte Datei, fehlende Felder, kaputtes Encoding etc.). Zentral
# definiert, damit ALLE Loader gleich tolerant sind statt je eigenes Tupel.
LOAD_EXCEPTIONS = (
    json.JSONDecodeError, IOError, OSError, KeyError, TypeError,
    ValueError, UnicodeDecodeError,
)


def ensure_dir(directory: str) -> Path:
    """Stellt sicher, dass der Scan-Ordner existiert."""
    path = Path(directory)
    # Ein Scan darf als erster Inhalt einer neuen Sequenz gespeichert werden.
    # Dann existiert weder der Besitzerordner noch sein Scan-Unterordner.
    path.mkdir(parents=True, exist_ok=True)
    return path


def write_scan(directory: str, name: str, data: dict, type_label: str, *, source=None) -> bool:
    """Schreibt eine Scan-Konfiguration als JSON-Datei (<dir>/<name>.json)."""
    filename = f"{sanitize_filename(name)}.json"
    try:
        ensure_dir(directory)
        # Genau die geschriebenen Bytes merken. Ein erneutes Einlesen könnte
        # bereits den Stand eines anderen Schreibers als eigenen übernehmen.
        raw = compact_json(data).replace("\n", os.linesep).encode("utf-8")
        atomic_write(Path(directory) / filename, raw)
        if source is not None:
            source.source_digest = hashlib.sha256(raw).hexdigest()
        print(save_tag(f"{type_label} '{name}' gespeichert in '{directory}/'"))
        return True
    except (IOError, OSError) as e:
        print(err(f"{type_label} konnte nicht gespeichert werden: {e}"))
        return False


def list_scan_files(directory: str) -> list[tuple[str, Path]]:
    """Listet alle (name, pfad) der *.json im Scan-Ordner. Korrupte werden übersprungen."""
    scan_dir = Path(directory)
    if not scan_dir.exists():
        return []

    scans = []
    for f in sorted(scan_dir.glob("*.json")):
        try:
            with open(f, "r", encoding="utf-8") as file:
                data = json.load(file)
                if not isinstance(data, dict):
                    continue
                scans.append((data.get("name", f.stem), f))
        except LOAD_EXCEPTIONS:
            pass  # Ungültige/korrupte Datei überspringen
    return scans


def load_all_scans(directory: str, loader: Callable, target: dict, type_label: str) -> None:
    """Lädt alle Konfigurationen aus dem Ordner in das target-Dict (Key = config.name).

    Geht direkt über den Ordner statt über list_scan_files: das liest jede Datei nur, um
    den Namen anzuzeigen — den der Loader hier ohnehin gleich noch einmal mitbringt. Jede
    Scan-Datei wurde dadurch beim Start zweimal geparst, und der Name aus dem ersten
    Durchgang wurde nicht einmal benutzt.
    """
    scan_dir = Path(directory)
    if not scan_dir.exists():
        return
    for path in sorted(scan_dir.glob("*.json")):
        config = loader(path)
        if config:
            target[config.name] = config
    if target:
        print(load_tag(f"{len(target)} {type_label}(s) geladen"))
