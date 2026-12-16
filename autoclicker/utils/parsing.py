"""
Parsing und Formatting: Zeit-Eingaben, Zahlen-Bereiche, Dauer-Formatierung,
Dateinamen-Bereinigung, kompaktes JSON.

Überwiegend reine String-/Daten-Funktionen; Ausnahme: atomic_write() schreibt
crash-sicher in eine Datei (Temp + os.replace) und wird von der Persistenz genutzt.
"""

import json
import math
import os
import stat
import tempfile
import time
from pathlib import Path
import re
from datetime import datetime, timedelta


# =============================================================================
# ZEIT-EINGABEN PARSEN
# =============================================================================

def clock_time(text) -> str | None:
    """Eine Startzeit „H:MM“ bzw. „HH:MM“ als „HH:MM“ — oder None, wenn es keine ist.

    **Die eine Prüfung für Eingabe, Laden und Laufzeit.** Konsole und Studio
    prüften Stunden und Minuten je für sich, die Laufzeit nur, ob es zwei Zahlen
    sind: „25:99“ aus einer Datei kam durch, und der Worker wartete auf eine
    Uhrzeit, die es nicht gibt — ohne Zielzeit und ohne Meldung.
    """
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", str(text or "").strip())
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return f"{hour:02d}:{minute:02d}"


def parse_time_input(time_str: str) -> tuple[float, str, float | None]:
    """Parst Zeit-Eingaben in verschiedenen Formaten.

        14:30 / 1430  → Sekunden bis 14:30 Uhr (heute oder morgen)
        30s / 30m / 2h → absolute Dauer (auch 30min, 2std)
        +30m / +2      → relativ (+ ohne Einheit = Minuten)

    Gibt `(sekunden, beschreibung, zielzeit_timestamp | None)` zurück; der
    Zeitstempel nur bei Uhrzeiten. Bei Fehler `(-1, fehlermeldung, None)`.
    """
    time_str = time_str.strip().lower()
    if not time_str:
        return (-1, "Keine Zeit angegeben", None)

    # Relative Zeit mit + Präfix: +30m, +2h, +2 (ohne Einheit = Minuten)
    has_plus_prefix = time_str.startswith("+")
    if has_plus_prefix:
        time_str = time_str[1:]

    # Format: HH:MM (Uhrzeit mit Doppelpunkt)
    if ":" in time_str:
        try:
            parts = time_str.split(":")
            hour = int(parts[0])
            minute = int(parts[1]) if len(parts) > 1 else 0
        except ValueError:
            return (-1, f"Ungültiges Zeitformat: {time_str}", None)
        return _time_to_target(hour, minute, f"Ungültige Uhrzeit: {time_str}")

    # Format: HHMM (4-stellige Uhrzeit ohne Doppelpunkt, 0000-2359)
    if time_str.isdigit() and len(time_str) == 4:
        return _time_to_target(int(time_str[:2]), int(time_str[2:]),
                               f"Ungültige Uhrzeit: {time_str} (gültig: 0000-2359)")

    return _parse_duration(time_str, has_plus_prefix)


def _time_to_target(hour: int, minute: int, invalid: str) -> tuple[float, str, float | None]:
    """Sekunden bis zur nächsten Uhrzeit hour:minute (heute oder morgen)."""
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return (-1, invalid, None)
    now = datetime.now()
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
        day_str = "morgen"
    else:
        day_str = "heute"
    seconds = (target - now).total_seconds()
    return (seconds, f"{day_str} um {hour:02d}:{minute:02d}", target.timestamp())


# Einheiten einer Dauer: (Endung, Einheit) — die längeren zuerst, sonst
# endete "30min" als "30mi" Minuten und "2std" als "2st" Stunden.
_DURATION_SUFFIXES = (("std", "h"), ("min", "m"), ("h", "h"), ("m", "m"), ("s", "s"))
_SECONDS_PER = {"h": 3600, "m": 60, "s": 1}


def _parse_duration(time_str: str, has_plus_prefix: bool) -> tuple[float, str, None]:
    """Zahl mit Einheit (30s, 30m, 30min, 2h, 2std); mit + ohne Einheit = Minuten."""
    unit, value_str = next(((u, time_str[:-len(end)]) for end, u in _DURATION_SUFFIXES
                            if time_str.endswith(end)), (None, time_str))
    if unit is None:
        if not has_plus_prefix:
            return (-1, f"Einheit fehlt! Nutze z.B. '{time_str}s', '{time_str}m' oder '{time_str}h'",
                    None)
        unit = "m"  # + Präfix ohne Einheit = Minuten
    try:
        value = float(value_str)
    except ValueError:
        return (-1, f"Ungültige Zahl: {time_str}", None)
    # 'nans' und 'infs' sind für float() Zahlen — 'infs' brachte die
    # Beschreibung unten früher mit OverflowError zum Absturz.
    if not math.isfinite(value):
        return (-1, f"Ungültige Zahl: {time_str}", None)
    if value < 0:
        return (-1, "Zeit muss positiv sein", None)
    desc = f"{value:.0f}{unit}" if value == int(value) else f"{value}{unit}"
    return (value * _SECONDS_PER[unit], desc, None)


# =============================================================================
# ZAHLEN-EINGABEN PARSEN
# =============================================================================

def parse_non_negative_float(value: str, field_name: str = "Wert") -> tuple[float | None, str | None]:
    """Parst einen nicht-negativen Float-Wert aus einem String.

    Returns:
        (wert, None) bei Erfolg, (None, fehlermeldung) bei Fehler.
    """
    try:
        v = float(value)
    except ValueError:
        v = math.nan
    if not math.isfinite(v):  # auch „nan" und „inf" liest float() klaglos
        return None, f"'{value}' ist keine gültige Zahl"
    if v < 0:
        return None, f"{field_name} darf nicht negativ sein (Eingabe: {v:g})"
    return v, None


def parse_non_negative_range(value: str, field_name: str = "Bereich") -> tuple[tuple[float, float] | None, str | None]:
    """Parst einen nicht-negativen Min-Max-Bereich aus einem String (Format: 'min-max').

    Returns:
        ((min, max), None) bei Erfolg, (None, fehlermeldung) bei Fehler.
    """
    parts = value.split("-", 1)
    if len(parts) != 2:
        return None, f"{field_name}: Format <Min>-<Max> erwartet (z.B. 1-5)"
    min_val, min_err = parse_non_negative_float(parts[0], "Min")
    if min_err:
        return None, min_err
    max_val, max_err = parse_non_negative_float(parts[1], "Max")
    if max_err:
        return None, max_err
    if max_val < min_val:
        return None, f"Max ({max_val:g}) muss >= Min ({min_val:g}) sein"
    return (min_val, max_val), None


# =============================================================================
# FORMATTING + SANITIZING
# =============================================================================

def format_duration(seconds: float) -> str:
    """Formatiert Sekunden als hh:mm:ss oder mm:ss."""
    hours, remainder = divmod(int(seconds), 3600)
    minutes, secs = divmod(remainder, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


# Was in einem Item-NAMEN stehen darf, ausser Buchstaben und Ziffern. Eine
# Whitelist und keine Verbotsliste: so faellt ein Pfadtrenner heraus, ohne dass
# ihn jemand aufzaehlen muss.
_NAME_EXTRA = " -'()&.,+"


def without_counter(name: str) -> str:
    """Der Name ohne angehaengten Eindeutigkeits-Zaehler.

    Die Umkehrung zu `unique_name()`: aus "Godlike Bow 2" wird
    "Godlike Bow". Gebraucht wird sie beim Katalog — der Name IST dort der
    Schluessel, und ein angehaengter Zaehler macht ihn unbekannt: das Item
    stand danach ohne Kategorie da, obwohl sein Gegenstand im Katalog steht.

    Zahlen, die zum Namen gehoeren, bleiben: "Slot 1" ohne Zaehler waere
    "Slot", und das ist ein anderer Name. Der Aufrufer probiert deshalb ERST
    den vollen Namen und erst danach diesen hier — was im Katalog steht,
    gewinnt.
    """
    raw = str(name or "").rstrip()
    parts = raw.rsplit(" ", 1)
    if len(parts) == 2 and parts[0].strip() and parts[1].isdigit():
        return parts[0].strip()
    return raw


def clean_item_name(name: str) -> str:
    """Ein vorgeschlagener Item-Name — als NAME, nicht als Dateiname.

    **Hier stand `sanitize_filename()`, und das war die falsche Funktion.** Sie
    macht Kleinbuchstaben und ersetzt Leerzeichen durch Unterstriche: aus
    "Godlike Bow" wurde `godlike_bow`. Der Name ist aber der Schluessel, unter
    dem der Katalog nachgeschlagen wird, und `Catalog.match()` vergleicht
    `casefold()` — nicht Unterstriche. Kategorie und Prioritaet blieben deshalb
    IMMER aus, ausgerechnet bei einem Namen, der woertlich aus dem Katalog
    kommt und nur noch zugeordnet werden musste.

    Dateinamenssicher muss das Ergebnis nicht sein: wo aus dem Namen wirklich
    eine Datei wird (`_apply_item_rename`), laeuft `sanitize_filename()` eine
    Ebene tiefer noch einmal darueber.
    """
    raw = " ".join(str(name or "").split())
    clean = "".join(c for c in raw if c.isalnum() or c in _NAME_EXTRA)
    return " ".join(clean.split()).strip(" .,")


def sanitize_filename(name: str) -> str:
    """Bereinigt einen Namen für sichere Dateinamen.

    Entfernt/ersetzt unsichere Zeichen wie ../, \\, :, *, ?, ", <, >, |
    """
    # Entferne Path-Traversal-Versuche
    name = name.replace("..", "").replace("/", "_").replace("\\", "_")
    # Entferne Windows-unsichere Zeichen
    name = re.sub(r'[<>:"|?*]', '', name)
    # Leerzeichen zu Unterstrichen
    name = name.replace(' ', '_')
    # Nur alphanumerische Zeichen, Unterstriche und Bindestriche erlauben
    name = re.sub(r'[^\w\-]', '', name)
    name = name.lower()
    # Leeres Ergebnis abfangen (z.B. Name bestand nur aus Sonderzeichen)
    if not name:
        return "unbenannt"
    # Windows-reservierte Gerätenamen dürfen nicht als Dateiname (auch mit
    # Endung) verwendet werden — sonst schlägt das Erstellen/Öffnen fehl.
    reserved = {"con", "prn", "aux", "nul"}
    reserved |= {f"com{i}" for i in range(1, 10)}
    reserved |= {f"lpt{i}" for i in range(1, 10)}
    if name in reserved:
        name = name + "_"
    return name


def next_free_name(prefix: str, assigned) -> str:
    """Erste freie Nummer einer Serie: 'Slot 1', 'Slot 2', ...

    Fuer durchnummerierte Serien die bessere Wahl als `unique_name`: sie
    fuellt Luecken auf, waehrend ein angehaengter Zaehler 'Slot 3 2' ergaebe.
    """
    n = 1
    while f"{prefix} {n}" in assigned:
        n += 1
    return f"{prefix} {n}"


def unique_name(base_name: str, assigned) -> str:
    """Hängt eine Zahl an, bis der Name in `assigned` frei ist.

    Items, Slots und Presets liegen in Name→Eintrag-Dicts: ein doppelter Name
    überschreibt den alten still, und weil Scans per Name referenzieren, läuft
    der Scan danach weiter und tut etwas anderes. 'Slot <len+1>' trägt das nicht,
    sobald einmal gelöscht oder umbenannt wurde.

    `assigned` ist alles, was `in` beantwortet (Dict, Set, Liste).
    """
    if base_name not in assigned:
        return base_name
    n = 2
    while f"{base_name} {n}" in assigned:
        n += 1
    return f"{base_name} {n}"


# Kurze Zahlen-Arrays wieder auf eine Zeile ziehen: 2er (x,y), 3er (RGB), 4er (Region).
# Das Vorzeichen MUSS mit: auf einem Monitor links vom Hauptbildschirm sind x/y negativ,
# und ohne `-?` blieben genau diese Koordinaten mehrzeilig stehen - ausgerechnet die,
# die man am ehesten nachschlagen will.
_NUMBER = r'(-?\d+)'
_COMPACT = [
    (re.compile(r'\[\s*\n\s*' + r',\s*\n\s*'.join([_NUMBER] * n) + r'\s*\n\s*\]'),
     '[' + ', '.join(f'\\{i + 1}' for i in range(n)) + ']')
    for n in (4, 3, 2)
]


def compact_json(data) -> str:
    """Formatiert JSON mit kompakten Arrays (Koordinaten/Farben auf einer Zeile).

    `data` ist dict ODER Liste — die Boss-Bibliothek ist eine Liste.
    """
    json_str = json.dumps(data, indent=2, ensure_ascii=False)
    for pattern, replacement in _COMPACT:
        json_str = pattern.sub(replacement, json_str)
    return json_str


def atomic_write(path, text: str | bytes) -> None:
    """Schreibt `text` crash-sicher in `path`.

    Erst in eine temporäre Datei im selben Verzeichnis, flush + fsync, dann per
    os.replace() atomar umbenennen: bei einem Absturz mitten im Schreiben bleibt
    die alte Datei intakt statt halb geschrieben. os.replace ist atomar, solange
    beide Dateien auf demselben Dateisystem liegen.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        binary = isinstance(text, bytes)
        with os.fdopen(fd, "wb" if binary else "w",
                       encoding=None if binary else "utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        _replace_with_retry(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _replace_with_retry(tmp: str, path: Path) -> None:
    """os.replace, das unter Windows ein paar Mal nachfasst.

    os.replace kann auf Windows mit PermissionError (WinError 5) fehlschlagen:
     - persistent: die Ziel-Datei trägt das Read-only-Attribut → Flag entfernen
     - transient: Virenscanner/Indexer/Editor sperrt Temp-/Zieldatei kurz → Retry
    """
    last_err = None
    for attempt in range(5):
        try:
            os.replace(tmp, path)
            return
        except PermissionError as e:
            last_err = e
            # Read-only-Flag des Ziels entfernen (häufigste persistente Ursache).
            try:
                if path.exists():
                    os.chmod(path, stat.S_IWRITE)
            except OSError:
                pass
            time.sleep(0.1 * (attempt + 1))
    raise last_err
