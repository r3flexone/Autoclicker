"""
Konsolen-Output: ANSI-Farben, Status-Tags, Konsolen-Erkennung.

Hier liegt auch die Detection-Logik für Windows-Console vs. PyCharm/IDE —
sie wird beim Import einmalig ausgeführt und setzt die Modul-Konstanten
_REAL_CONSOLE, _ANSI_ENABLED, _PYCHARM und _COLORS_ENABLED.
"""

import ctypes
import colorsys
import os
import re

# =============================================================================
# ANSI-FARBCODES
# =============================================================================

# Farb-/Formatsequenzen belegen keine Spalte — beim Messen der Zeilenbreite raus.
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

# Optimistisch starten - wird nach _detect_ansi_support()/_is_pycharm() korrekt gesetzt
_COLORS_ENABLED = True

_C = {
    "reset":   "\033[0m",
    "bold":    "\033[1m",
    "green":   "\033[32m",
    "red":     "\033[31m",
    "yellow":  "\033[33m",
    "blue":    "\033[34m",
    "cyan":    "\033[36m",
    "magenta": "\033[35m",
    "gray":    "\033[90m",
}


def col(text: str, color: str) -> str:
    """Färbt Text mit ANSI-Escape-Codes.

    Farben: green, red, yellow, blue, cyan, magenta, gray, bold
    """
    if not _COLORS_ENABLED:
        return text
    code = _C.get(color, "")
    if not code:
        return text
    return f"{code}{text}{_C['reset']}"


# =============================================================================
# STATUS-TAGS
# =============================================================================

def ok(msg: str) -> str:
    """Formatiert eine Erfolgsmeldung: [OK] grün."""
    return f"{col('[OK]', 'green')} {msg}"


def err(msg: str) -> str:
    """Formatiert eine Fehlermeldung: [FEHLER] rot."""
    return f"{col('[FEHLER]', 'red')} {msg}"


def warn(msg: str) -> str:
    """Formatiert eine Warnung: [WARNUNG] gelb."""
    return f"{col('[WARNUNG]', 'yellow')} {msg}"


def info(msg: str) -> str:
    """Formatiert eine Info-Meldung: [INFO] cyan."""
    return f"{col('[INFO]', 'cyan')} {msg}"


def hint(msg: str) -> str:
    """Formatiert einen Hinweis in grau."""
    return col(msg, 'gray')


def dbg(msg: str) -> str:
    """Formatiert eine Debug-Meldung: [DEBUG] in grau."""
    return f"{col('[DEBUG]', 'gray')} {msg}"


def refuse(state, text: str, tip: str = "", tag=err) -> None:
    """Sagt eine Absage — hier und, kam der Befehl aus dem Studio, auch dort.

    Das Studio erfuhr vom Hauptprozess nur, dass der Briefkasten leer ist. Die
    Absage stand allein in der Konsole, und die ist von Haus aus ausgeblendet:
    im Fenster blieb „gestartet“ stehen. `_check_commands()` in main.py schickt
    `state.refusal` zurück (`mailbox.refuse_command()`).
    """
    print(f"\n{tag(text)}" + (f" {hint(f'({tip})')}" if tip else ""))
    state.refusal = f"{text} ({tip})" if tip else text


# Grauachse (kaum Sättigung): bis zu welcher Helligkeit welcher Name gilt.
_GREY_NAMES = ((50, "Schwarz"), (120, "Dunkelgrau"), (200, "Grau"))
# Farbkreis: (bis Farbton, Name dunkel, Name hell, „dunkel“ unter dieser Helligkeit).
# Braun = dunkles Orange; die Schwelle liegt höher als die generelle Dark-Grenze,
# damit klassische Brauntöne (z.B. 139,69,19) nicht als Orange landen.
_HUE_NAMES = (
    (15, "Dunkelrot", "Rot", 128),
    (45, "Braun", "Orange", 170),
    (70, "Oliv", "Gelb", 128),
    (160, "Dunkelgrün", "Grün", 128),
    (200, "Türkis", "Türkis", 128),
    (255, "Dunkelblau", "Blau", 128),
    (290, "Lila", "Lila", 128),
    (345, "Pink", "Pink", 128),
    (361, "Dunkelrot", "Rot", 128),
)


def _color_name(r: int, g: int, b: int) -> str:
    """Heuristischer deutscher Farbname für einen RGB-Wert (Hue-basiert)."""
    mx, mn = max(r, g, b), min(r, g, b)
    if mx - mn < 30:  # Grauachse: kaum Sättigung
        return next((name for limit, name in _GREY_NAMES if mx < limit), "Weiss")
    hue = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)[0] * 360
    return next(dark_name if mx < dark_below else light_name
                for limit, dark_name, light_name, dark_below in _HUE_NAMES if hue < limit)


def describe_color(color) -> str:
    """Beschreibt eine RGB-Farbe menschenlesbar: farbiger Block + Name.

    Beispiel: '█ Rot (220,40,30)' — der Block ist via ANSI-Truecolor in der
    echten Farbe eingefärbt (Windows-Konsole mit VT-Processing und PyCharm
    können das). Ohne Farb-Support bleibt nur Name + Werte.
    """
    try:
        r, g, b = (int(v) for v in color)
    except (TypeError, ValueError):
        return str(color)
    name = _color_name(r, g, b)
    rgb = hint(f"({r},{g},{b})")
    if _COLORS_ENABLED:
        return f"\033[38;2;{r};{g};{b}m█{_C['reset']} {name} {rgb}"
    return f"{name} {rgb}"


def save_tag(msg: str) -> str:
    """Formatiert eine Speicher-Meldung: [SAVE] grün."""
    return f"{col('[SAVE]', 'green')} {msg}"


def load_tag(msg: str) -> str:
    """Formatiert eine Lade-Meldung: [LOAD] cyan."""
    return f"{col('[LOAD]', 'cyan')} {msg}"


def delete_tag(msg: str) -> str:
    """Formatiert eine Lösch-Meldung: [DELETE] gelb."""
    return f"{col('[DELETE]', 'yellow')} {msg}"


# =============================================================================
# LAYOUT-HELPER
# =============================================================================

def header(title: str, width: int = 60) -> str:
    """Erzeugt eine farbige Überschrift."""
    line = "=" * width
    return f"\n{col(line, 'cyan')}\n  {col(title, 'bold')}\n{col(line, 'cyan')}"


def cmd_hint(cmd: str, desc: str) -> str:
    """Formatiert einen Befehl mit Beschreibung für Hilfe-Texte."""
    return f"  {col(cmd, 'yellow'):30s} {desc}"


def breadcrumb(*parts: str) -> str:
    """Formatiert eine Breadcrumb-Navigation (z.B. Hauptmenü > Item-Scan > Slots)."""
    colored = []
    for i, part in enumerate(parts):
        if i == len(parts) - 1:
            colored.append(col(part, 'bold'))
        else:
            colored.append(col(part, 'gray'))
    sep = col(" > ", 'gray')
    return sep.join(colored)


def suggest_command(cmd: str, known_commands: list[str]) -> str:
    """Gibt einen Vorschlag für einen ähnlichen Befehl zurück.

    Nutzt difflib.get_close_matches für Fuzzy-Matching.
    """
    from difflib import get_close_matches
    # Nur das erste Wort matchen (z.B. "delet 3" → "del")
    first_word = cmd.split()[0] if cmd else ""
    if not first_word:
        return ""
    matches = get_close_matches(first_word, known_commands, n=1, cutoff=0.5)
    if matches:
        colored_match = col(matches[0], "yellow")
        return f" {hint(f'Meintest du {colored_match}?')}"
    return ""


def coord_context(x: int, y: int) -> str:
    """Beschreibt Koordinaten mit räumlichem Kontext.

    Nutzt die Bildschirmauflösung für relative Positionsangaben.
    Beispiel: (1920, 1080) = rechts unten (100%, 100%)
    """
    try:
        from ..winapi import get_screen_size
        size = get_screen_size()
    except (AttributeError, ImportError, OSError):
        size = None
    if not size or size[0] <= 0 or size[1] <= 0:
        return f"({x}, {y})"
    screen_w, screen_h = size
    h_pos = _third(x, screen_w, "links", "rechts")
    v_pos = _third(y, screen_h, "oben", "unten")
    if v_pos == "mitte" and h_pos == "mitte":
        pos_str = "Mitte"
    else:
        pos_str = " ".join(part for part in (v_pos, h_pos) if part != "mitte")
    pct_x = x * 100 // screen_w
    pct_y = y * 100 // screen_h
    return f"({x}, {y}) {hint(f'= {pos_str} ({pct_x}%, {pct_y}%)')}"


def _third(value: int, size: int, low: str, high: str) -> str:
    """In welchem Drittel einer Strecke liegt `value`?"""
    if value < size * 0.33:
        return low
    if value < size * 0.66:
        return "mitte"
    return high


# Sichtbare Länge der zuletzt geschriebenen Status-Zeile. Feste 80 Leerzeichen
# reichten nicht: eine längere Zeile (langer Punkt-Name + Koordinaten + Zähler) blieb
# hinten stehen und mischte sich unter die nächste. Reiner int, von Worker- und
# Main-Thread beschrieben — die Zuweisung ist atomar, und ein Wettlauf kostet
# schlimmstenfalls ein paar Leerzeichen Breite, nie Korrektheit.
_last_status_length = 0


def _visible_length(text: str) -> int:
    """Länge ohne ANSI-Sequenzen — die belegen keine Spalte."""
    return len(_ANSI_RE.sub("", text))


def _clear_and(text: str) -> str:
    """Baut 'Zeile löschen + text' als EINEN String."""
    return "\r" + " " * max(_last_status_length, 80) + "\r" + text


def clear_line() -> None:
    """Löscht die aktuelle Konsolenzeile."""
    global _last_status_length
    print(_clear_and(""), end="", flush=True)
    _last_status_length = 0


def status_line(text: str) -> None:
    """Schreibt eine selbstüberschreibende Status-Zeile in EINEM Schreibvorgang.

    `clear_line()` und der folgende `print()` waren zwei getrennte, je einzeln
    geflushte Schreibvorgänge. Ein echtes Terminal fasst das zusammen; eine
    IDE-Konsole (PyCharm-Run-Fenster, `_REAL_CONSOLE is False`) verarbeitet jeden
    Flush als eigenen Block und kann die Zeile dazwischen festschreiben — dann bleibt
    die alte Status-Zeile als eigene Zeile stehen, statt überschrieben zu werden.
    Zusammen geschrieben ist das `\\r` untrennbar vom Text, der es benutzt.

    Fällt im Text ein `\\n` vor (Meldung, die die Status-Zeile bewusst abschliesst),
    zählt für die nächste Breite nur der Teil DAHINTER — davor steht nichts mehr,
    was zu überschreiben wäre.
    """
    global _last_status_length
    print(_clear_and(text), end="", flush=True)
    _last_status_length = _visible_length(text.rsplit("\n", 1)[-1])


def set_console_title(text: str) -> None:
    """Setzt den Titel des Konsolenfensters (nur Windows, nur ASCII).

    Plattform-/Fehler-tolerant: windll wird NUR lazy im Funktionskörper
    angefasst (dieses Modul wird auch auf Linux importiert). Fehler werden
    stillschweigend verworfen — der Titel ist reines UX-Beiwerk.
    """
    try:
        ctypes.windll.kernel32.SetConsoleTitleW(str(text))
    except (AttributeError, OSError):
        pass


# =============================================================================
# KONSOLENFENSTER AUSBLENDEN
# =============================================================================
# Ist das Studio die Startoberfläche, ist die Konsole nur Log und Rückfallweg —
# ein zweites Fenster, das niemand ansieht. Ausgeblendet wird sie nur, solange
# sie niemand braucht: wer liest (`utils/io.py`), wer mit Fehler endet und wer
# ein abgestürztes Studio zurücklässt, holt sie zurück (`show_console()`).
#
# **Das geht nur im klassischen conhost.** Unter Windows 11 übernimmt sonst
# das Windows Terminal, und dort wirkt `ShowWindow` auf das Konsolenfenster
# nicht — gemessen am 09.11.2026: das Terminal blieb sichtbar. Die Verknüpfung
# aus `start.bat` startet deshalb über `conhost.exe`.

_SW_HIDE, _SW_SHOW = 0, 5
_hidden_window = 0          # das von hide_console() versteckte Fenster, 0 = keins


def _console_window() -> int:
    """Das Konsolenfenster dieses Prozesses, 0 ohne Konsole (IDE, Linux)."""
    try:
        return int(ctypes.windll.kernel32.GetConsoleWindow() or 0)
    except (AttributeError, OSError, TypeError, ValueError):
        return 0


def hide_console() -> bool:
    """Blendet das eigene Konsolenfenster aus; True, wenn es wirklich weg ist.

    Ein Fenster, das danach noch sichtbar ist (Windows Terminal), gilt als
    nicht versteckt — dann gibt es auch nichts zurückzuholen.
    """
    global _hidden_window
    handle = _console_window()
    if not handle:
        return False
    try:
        user32 = ctypes.windll.user32
        user32.ShowWindow(handle, _SW_HIDE)
        if user32.IsWindowVisible(handle):
            return False
    except (AttributeError, OSError):
        return False
    _hidden_window = handle
    return True


def show_console() -> None:
    """Holt ein von `hide_console()` verstecktes Fenster zurück — sonst nichts.

    Billig genug für jeden Leseaufruf: ohne verstecktes Fenster ist es ein
    Vergleich mit 0.
    """
    global _hidden_window
    if not _hidden_window:
        return
    handle, _hidden_window = _hidden_window, 0
    try:
        user32 = ctypes.windll.user32
        user32.ShowWindow(handle, _SW_SHOW)
        user32.SetForegroundWindow(handle)
    except (AttributeError, OSError):
        pass


def console_hidden() -> bool:
    """Ist die Konsole gerade von `hide_console()` versteckt?"""
    return bool(_hidden_window)


# =============================================================================
# KONSOLEN-ERKENNUNG (beim Import einmalig ausgeführt)
# =============================================================================

def _is_real_console() -> bool:
    """Prüft ob stdin ein echtes Windows-Console-Handle hat.

    In PyCharm/IDE-Konsolen gibt es kein echtes Console-Handle,
    daher funktionieren msvcrt.getch()/kbhit() dort nicht.
    """
    try:
        kernel32 = ctypes.windll.kernel32
        STD_INPUT_HANDLE = -10
        handle = kernel32.GetStdHandle(STD_INPUT_HANDLE)
        mode = ctypes.c_ulong()
        result = kernel32.GetConsoleMode(handle, ctypes.byref(mode))
        return result != 0
    except (AttributeError, OSError):
        return False


def _detect_ansi_support() -> bool:
    """Prüft ob ANSI-Escape-Codes unterstützt werden.

    Unterscheidet zwischen:
    - Voller ANSI-Support (Farben + Cursor-Bewegung): Nur echte Windows-Konsole
    - Teilweiser ANSI-Support (nur Farben): PyCharm/IntelliJ
    """
    if _REAL_CONSOLE:
        try:
            kernel32 = ctypes.windll.kernel32
            STD_OUTPUT_HANDLE = -11
            ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
            handle = kernel32.GetStdHandle(STD_OUTPUT_HANDLE)
            mode = ctypes.c_ulong()
            kernel32.GetConsoleMode(handle, ctypes.byref(mode))
            kernel32.SetConsoleMode(handle, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING)
            return True
        except (AttributeError, OSError):
            return False
    return False


def _is_pycharm() -> bool:
    """Prüft ob PyCharm/IntelliJ die Host-Umgebung ist.

    PyCharm unterstützt ANSI-Farben (\\033[7m) aber KEINE Cursor-Bewegung (\\033[A).
    """
    return bool(os.environ.get("PYCHARM_HOSTED"))


# Beim Import einmalig prüfen
_REAL_CONSOLE = _is_real_console()
_ANSI_ENABLED = _detect_ansi_support()  # Voller ANSI (Farben + Cursor)
_PYCHARM = _is_pycharm()               # Nur ANSI-Farben, kein Cursor

# Farben final konfigurieren (nach _ANSI_ENABLED/_PYCHARM Check)
_COLORS_ENABLED = _ANSI_ENABLED or _PYCHARM

if not _REAL_CONSOLE:
    if _PYCHARM:
        print(info("PyCharm erkannt - Pfeiltasten-Navigation via GetAsyncKeyState aktiv"))
    else:
        print(info("IDE-Konsole erkannt - Fallback auf Nummern-Eingabe"))


# =============================================================================
# LOGGING
# =============================================================================
# Logging war nirgends konfiguriert. Python faellt dann auf den "lastResort"-Handler
# zurueck: WARNING und ERROR erscheinen — nackt, ohne Tag, mitten in der farbigen
# Ausgabe — und DEBUG verschwindet komplett. Genau dort standen aber die zwei Zeilen,
# die man beim Debuggen am dringendsten braucht (Template passt nicht zur Slot-Groesse).
#
# Der Formatter uebersetzt die Level in dieselben Tags, die der Rest des Programms
# benutzt, damit Logger-Meldungen nicht wie Fremdkoerper aussehen.

import logging as _logging

_LEVEL_TAGS = {
    _logging.DEBUG: ("DEBUG", "gray"),
    _logging.INFO: ("INFO", "cyan"),
    _logging.WARNING: ("WARNUNG", "yellow"),
    _logging.ERROR: ("FEHLER", "red"),
    _logging.CRITICAL: ("FEHLER", "red"),
}


class _TagFormatter(_logging.Formatter):
    """Formatiert Logger-Meldungen im Stil der uebrigen Konsolen-Ausgabe."""

    def format(self, record: '_logging.LogRecord') -> str:
        tag, color = _LEVEL_TAGS.get(record.levelno, ("LOG", "cyan"))
        return f"{col(f'[{tag}]', color)} {record.getMessage()}"


def init_logging(debug: bool = False) -> None:
    """Haengt einen Handler an den 'autoclicker'-Logger. Mehrfachaufruf ist harmlos.

    `debug=True` (Ausgabe-Stufe 1 oder 2 aktiv) laesst auch DEBUG-Meldungen durch —
    sonst nur WARNING und darueber.
    """
    logger = _logging.getLogger("autoclicker")
    logger.setLevel(_logging.DEBUG if debug else _logging.WARNING)
    for h in logger.handlers:
        if getattr(h, "_autoclicker", False):
            h.setLevel(logger.level)
            return
    handler = _logging.StreamHandler()
    handler.setFormatter(_TagFormatter())
    handler.setLevel(logger.level)
    handler._autoclicker = True
    logger.addHandler(handler)
    logger.propagate = False
