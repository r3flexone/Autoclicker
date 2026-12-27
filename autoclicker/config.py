"""
Konfiguration für den Autoclicker.
Lädt und speichert config.json mit Standard-Werten.
"""

import json
import logging
from dataclasses import dataclass, fields, asdict
from pathlib import Path
from typing import Optional, Union, get_args

from .utils import col, ok, warn, err, atomic_write

# Logger
logger = logging.getLogger("autoclicker")

# =============================================================================
# KONFIGURATION
# =============================================================================
CONFIG_FILE = "config.json"
SEQUENCES_DIR: str = "sequences"       # Ordner für gespeicherte Sequenzen

# Laufstatus für Beobachter ausserhalb des Prozesses (runtime/status.py).
# Bewusst im Wurzelverzeichnis neben config.json und NICHT in sequences/:
# `Path.glob("*.json")` erfasst auch Dateien mit führendem Punkt, die Datei
# stünde also als Sequenz im Studio-Menü, im Konsolen-Menü und in der
# Start-Durchgang — und weil sie sich sekündlich ändert, gewänne sie jedes Mal
# `last_edited()`. Dieselbe Falle, wegen der die `.bak`-Sicherungen
# unter backups/ liegen statt neben dem Original.
RUN_STATUS_FILE: str = ".run.json"
# Rollende Live-Ausgabe der Sequenz-Aufnahme für das Studio. Kein Bestand und
# kein Log: die Datei wird bei jedem Ereignis überschrieben.
RECORD_STATUS_FILE: str = ".recording.json"
# Dasselbe fuer die Klick-Runde: welcher Punkt gerade dran ist und was mit den
# vorherigen passiert ist. Sie laeuft im Hauptprozess (systemweiter Maus-Hook),
# bedient wird sie aber oft aus dem Studio — ohne diese Datei stuende dort nur
# "laeuft", waehrend die Konsole jeden Schritt einzeln meldet.
RECLICK_STATUS_FILE: str = ".reclick.json"
# Ihre Vorher/Nachher-Bilder (editors/_round_shots.py). Nur für diese eine Runde:
# die nächste räumt den Ordner, und in eine Sequenz oder einen Export kommt er nie.
RECLICK_SHOTS_DIR: str = ".reclick-shots"
# Was der letzte Item-Scan gesehen hat, als Bild — für den Live-Run. Neben
# `.run.json` und nicht darin: ein Bild wären Kilobytes in einer Datei, die
# fünfmal pro Sekunde geschrieben wird. Überschrieben vom nächsten Scan.
LAST_SCAN_IMAGE_FILE: str = ".last-scan.png"
# Zuletzt im Sequenz-Studio geöffnete oder gespeicherte Sequenz. Der Zeitstempel
# wird mit den sequence.json-Dateien verglichen: das jüngere Ereignis gewinnt.
STUDIO_LAST_SEQUENCE_FILE: str = ".studio-sequence.json"

# Der Rückweg: Befehle von aussen an den Hauptprozess (mailbox.py). Liegt aus
# denselben Gründen hier oben wie die Statusdatei — und ist wie sie kein Bestand,
# sondern ein Briefkasten, der beim Lesen geleert wird.
COMMAND_FILE: str = ".command.json"
# Die Absage auf den letzten Befehl, falls es eine gab.
COMMAND_ANSWER_FILE: str = ".command-answer.json"

# Wohin die Maus nach einem Scan-Block geht (`scan_mouse_after`). Ein Scan
# klickt, was er findet, und der Zeiger bleibt auf dem letzten Treffer stehen —
# dort zeigt das Spiel dessen Infotext, und der liegt womöglich über dem Ziel
# des naechsten Blocks. OB sie geht, entscheidet der Block
# (`SequenceStep.mouse_return`); hier steht nur WOHIN.
SCAN_MOUSE_BACK = "back"       # an die Stelle von vor dem Scan
SCAN_MOUSE_PARK = "park"       # auf die Parkposition (`scan_park_mouse`)
SCAN_MOUSE_AFTER = (SCAN_MOUSE_BACK, SCAN_MOUSE_PARK)

# pixel_timeout_action: was nach einem Farb-Timeout passiert. Die Texte dazu
# stehen in `models.TIMEOUT_TEXT`.
TIMEOUT_SKIP_CYCLE = "skip_cycle"
TIMEOUT_RESTART = "restart"
TIMEOUT_STOP = "stop"

# pixel_consecutive_action: was die Notbremse nach zu vielen Timeouts in Folge tut
CONSEC_STOP = "stop"
CONSEC_QUIT = "quit"
CONSEC_EXIT = "exit"


def _config_rules() -> tuple:
    """Die Prüfregeln der Config: `(Feld, ungültig?, Ersatzwert)`.

    Eine Funktion statt einer Konstante, weil `AppConfig.__post_init__` sie bei
    jedem Anlegen frisch liest. Die Aktions-Konstanten stehen in dieser Datei
    und nicht in `models.py`: `models.py` importiert `AppConfig` von hier, und
    `CONFIG = load_config()` legt schon beim Import ein `AppConfig` an — ein
    Import von `models` in dieser Funktion hing damit an der Reihenfolge, in
    der jemand zuerst `config` oder `models` lädt.
    """
    timeout_actions = {TIMEOUT_SKIP_CYCLE, TIMEOUT_RESTART, TIMEOUT_STOP}
    consec_actions = {CONSEC_STOP, CONSEC_QUIT, CONSEC_EXIT}
    return (
        ("click_per_point", lambda v: v < 1, 1),
        ("pixel_wait_timeout", lambda v: v < 0, 0),
        ("pixel_check_interval", lambda v: v <= 0, 0.1),
        ("timing_pause_interval", lambda v: v <= 0, 0.1),
        ("session_max_hours", lambda v: v < 0, 0),
        ("pixel_max_consecutive_timeouts", lambda v: v < 0, 0),
        ("scan_min_confidence", lambda v: v < 0 or v > 1, 0.8),
        ("scan_marker_count", lambda v: v < 1, 1),
        ("scan_marker_min_pixels", lambda v: v < 1, 1),
        ("pixel_timeout_action", lambda v: v not in timeout_actions, TIMEOUT_SKIP_CYCLE),
        ("pixel_consecutive_action", lambda v: v not in consec_actions, CONSEC_STOP),
        # LLM
        ("llm_provider", lambda v: v not in ("ollama", "lmstudio"), "ollama"),
        ("llm_timeout", lambda v: v < 1, 10),
        ("llm_watcher_interval", lambda v: v < 1, 2.0),
        ("llm_watcher_max_scans", lambda v: v < 0, 0),
        ("llm_watcher_timeout", lambda v: v < 0, 0),
        ("llm_retry_count", lambda v: v < 0, 0),
        ("llm_max_tokens", lambda v: v < 0, 0),
        # OCR
        ("ocr_backend", lambda v: v is not None and v not in ("easyocr", "tesseract"), None),
        ("ocr_min_confidence", lambda v: v < 0 or v > 1, 0.3),
        ("ocr_retry_count", lambda v: v < 0, 0),
        ("scan_mouse_after", lambda v: v not in SCAN_MOUSE_AFTER, SCAN_MOUSE_BACK),
        # False = nicht parken, True = Bildschirmmitte, [x, y] = diese Stelle. Alles
        # andere (drei Zahlen, ein Text) parkte die Maus still in der Mitte.
        ("scan_park_mouse", lambda v: not _park_position_valid(v), False),
        # Window-Fokus-Check
        ("window_focus_action", lambda v: v not in ("pause", "stop"), "pause"),
        ("humanize_click_jitter", lambda v: v < 0, 0),
    )


def _park_position_valid(value) -> bool:
    """`scan_park_mouse`: ein Schalter oder genau zwei Zahlen (x, y)."""
    if isinstance(value, bool):
        return True
    return (isinstance(value, (list, tuple)) and len(value) == 2
            and all(isinstance(v, (int, float)) and not isinstance(v, bool)
                    for v in value))


def _shown(value) -> str:
    """Ein Config-Wert, wie ihn die Korrektur-Meldung nennt."""
    if value is None:
        return "None (Auto)"
    if isinstance(value, str):
        return f"'{value}'"
    return str(value)


@dataclass
class AppConfig:
    """Typisierte Konfiguration für den Autoclicker.
    Feld-Reihenfolge bestimmt die Reihenfolge in config.json."""
    # === PROGRAMMSTART ===
    # Waehlt die Startoberflaeche: Studio oder TUI. Fachlogik, Hotkeys und Worker
    # bleiben derselbe Hauptprozess; im Studio-Modus ist die Konsole nur Log und
    # Rueckfallweg fuer noch vorhandene Konsolenwerkzeuge.
    studio_open_on_start: bool = True                # Sequenz-Studio mit main.py öffnen
    # Ist das Studio offen, verschwindet die Konsole; sie kommt zurück, sobald
    # ein Konsolenwerkzeug liest, das Programm mit Fehler endet oder das Studio
    # abstürzt. Wirkt nur in conhost (die Verknüpfung aus start.bat startet so).
    console_hide_with_studio: bool = True

    # === KLICK-EINSTELLUNGEN ===
    click_per_point: int = 1                        # Anzahl Klicks pro Punkt
    click_max_total: Optional[int] = None           # None = unendlich
    click_move_delay: float = 0.01                  # Pause zwischen Mausbewegung und Klick (Sekunden)
    click_post_delay: float = 0.05                  # Pause NACH dem Klick bevor Maus weiterbewegt werden darf

    # === SICHERHEIT ===
    failsafe_enabled: bool = True                   # Fail-Safe: Maus in Ecke stoppt alles
    failsafe_x: int = 5                             # Fail-Safe X-Bereich (Maus x <= Wert)
    failsafe_y: int = 5                             # Fail-Safe Y-Bereich (Maus y <= Wert)
    session_max_hours: float = 0                    # Nach N Stunden sanft beenden (0 = unbegrenzt)

    # === PIXEL-ERKENNUNG ===
    # Wann zwei Stellen derselbe Punkt sind. Radius 0 = nur exakt gleiche
    # Koordinate (das Verhalten vor der Einfuehrung).
    punkt_radius: int = 8                           # Abstand in px, bis zu dem wiederverwendet wird
    punkt_farbtoleranz: int = 10                    # ...aber nur, wenn auch die Farbe passt
    pixel_wait_tolerance: int = 10                  # Toleranz für Pixel-Trigger
    pixel_wait_timeout: int = 300                   # Timeout für Pixel-Trigger in Sekunden (0 = unendlich)
    pixel_timeout_action: str = "skip_cycle"        # Aktion bei Timeout: "skip_cycle", "restart", "stop"
    pixel_check_interval: float = 1                 # Prüf-Intervall für Farbe in Sekunden
    pixel_max_consecutive_timeouts: int = 5         # Nach X aufeinanderfolgenden Timeouts → Notbremse (0 = deaktiviert)
    pixel_consecutive_action: str = "stop"          # Notbremse: "stop", "quit", "exit"
    pixel_show_delay: float = 0.3                   # Wie lange Pixel-Position angezeigt wird (Sekunden)

    # === NACHPRUEFUNG ("hat der Klick gewirkt?") ===
    # Greift nur bei Schritten mit gesetzter verify_condition — ohne die passiert nichts.
    verify_timeout: float = 3.0                     # Sekunden auf die erwartete Wirkung warten
    verify_retries: int = 1                         # Wiederholungen der Aktion, bevor else greift (0 = keine)
    verify_interval: float = 0.2                    # Prüf-Intervall der Nachprüfung in Sekunden

    # === SCAN-EINSTELLUNGEN ===
    scan_click_immediate: bool = False              # True = Scan→Klick pro Slot
    scan_park_mouse: Union[bool, list] = False      # [x, y] = Maus vor Scan parken, False = nicht
    scan_mouse_after: str = SCAN_MOUSE_BACK         # nach dem Scan: "back" oder "park"
    scan_slot_delay: float = 0.1                    # Pause zwischen Slot-Scans in Sekunden
    scan_item_click_delay: float = 1.0              # Pause nach Item-Klick in Sekunden
    scan_marker_count: int = 5                      # Anzahl Marker-Farben beim Item-Lernen
    scan_require_all_markers: bool = True            # True = ALLE Marker müssen gefunden werden
    scan_min_markers_required: int = 2              # Minimum Marker (nur wenn scan_require_all_markers=False)
    scan_marker_min_pixels: int = 1                 # Min. passende (abgetastete) Pixel pro Marker-Farbe (>1 = robuster gegen Rausch-Pixel)
    # Pfad zu einer Item-Name -> Gold-pro-Stueck-JSON (schreibt market_analysis).
    # Voreingestellt ist die Stelle, an der die Analyse sie ablegt (relativ zum
    # Arbeitsverzeichnis wie alle Pfade hier) - fehlt die Datei, aendert sich nichts.
    # Leer = aus: dann entscheidet wie bisher die von Hand gesetzte Item-Prioritaet.
    scan_market_value_file: str = "market_analysis/output/marktwert.json"
    # Pfad zum Item-/Gegner-Katalog aus der Spiel-API (schreibt tools/catalog.py).
    # Leer = Katalog aus der Marktanalyse, falls vorhanden. Aktivierung je Scan.
    scan_catalog_file: str = ""
    scan_slot_hsv_tolerance: int = 25               # HSV-Toleranz für Slot-Erkennung
    scan_slot_inset: int = 10                       # Pixel-Einzug vom Slot-Rand
    # Gemessen an einem echten Bestand: der Slot-Hintergrund ist nicht EINE
    # Farbe - sein dunklerer Rand lag 44 entfernt und blieb bei 25 als Marker
    # in 19 von 19 Items stehen. Bei 45 verschwindet er, bei 55 aendert sich
    # nichts mehr.
    scan_slot_color_distance: int = 45              # Farbdistanz für Hintergrund-Ausschluss
    scan_min_confidence: float = 0.8                # Standard-Konfidenz für Template-Matching (80%)
    scan_confirm_delay: float = 0.5                 # Standard-Wartezeit vor Bestätigungs-Klick

    # === LLM VISION (Boss-Erkennung) ===
    llm_enabled: bool = False                       # LLM-basierte Boss-Erkennung aktivieren
    llm_provider: str = "lmstudio"                   # "ollama" oder "lmstudio"
    llm_endpoint: Optional[str] = None              # API-URL (None = Standard-Port)
    llm_model: str = "google/gemma-4-12b-qat"       # Modell-Name (Standard: google/gemma-4-12b-qat)
    llm_timeout: int = 60                           # Timeout für LLM-Anfragen in Sekunden
    llm_retry_count: int = 2                        # Wiederholungen bei KEIN_BOSS (0 = kein Retry)
    llm_async: bool = False                         # Boss-Scan/Watcher im Hintergrund-Thread (Sequenz läuft parallel)
    llm_boss_prompt: Optional[str] = None           # Custom-Prompt für Boss-Erkennung
    llm_reasoning: bool = False                      # Reasoning/Thinking aktivieren wenn Modell es unterstützt
    llm_warmup: bool = False                         # Ein neutrales Testbild beim Programmstart senden
    llm_two_stage: bool = True                       # Zuerst Gegenstandsart, dann Variante bestimmen
    llm_references: bool = True                      # Separat benannte Vorlagen desselben Scans vergleichen
    llm_max_tokens: int = 0                          # Max. Antwort-Tokens (0 = Auto: 128 / 2048 mit Reasoning)
    llm_debug: bool = False                          # Jede LLM-Antwort roh in die Konsole schreiben (Prompt, JSON, extrahierter Text)
    llm_watcher_interval: float = 5.0               # Boss-Watcher Prüf-Intervall in Sekunden
    llm_watcher_max_scans: int = 0                  # Boss-Watcher: max. Scans (0 = unbegrenzt)
    llm_watcher_timeout: float = 0                  # Boss-Watcher: Timeout in Sekunden (0 = unbegrenzt)
    boss_learn_global: bool = False                 # Neu entdeckte Bosse (LLM/OCR) in die Boss-Bibliothek statt in den Scan lernen

    # === OCR (Texterkennung) ===
    ocr_enabled: bool = False                        # OCR-Texterkennung aktivieren
    ocr_backend: Optional[str] = None                # "easyocr" oder "tesseract" (None = Auto)
    ocr_languages: str = "en"                        # Sprach-Codes kommasepariert (z.B. "en,de")
    ocr_min_confidence: float = 0.3                  # Mindest-Konfidenz für OCR-Ergebnisse (0-1)
    ocr_retry_count: int = 3                         # Wiederholungen bei zu niedriger Konfidenz (0 = kein Retry)

    # === WINDOW-FOKUS-CHECK ===
    window_focus_check: bool = False                # Vor Klick/Taste prüfen ob Ziel-Fenster aktiv ist
    window_focus_title: str = "Idle Clans"          # Substring im Fenstertitel (case-insensitive)
    window_focus_action: str = "pause"              # "pause" (auf Fokus warten) oder "stop"

    # === HUMANIZATION ===
    humanize_enabled: bool = False                  # Zufalls-Jitter + variable Delays aktivieren
    humanize_click_jitter: int = 0                  # Max. Pixel-Abweichung pro Klick (0 = aus, sinnvoll: 2-5)
    humanize_micro_delay_min: float = 0.0           # Zusätzliches Delay vor Klicks/Tasten: Min (Sek.)
    humanize_micro_delay_max: float = 0.0           # Zusätzliches Delay vor Klicks/Tasten: Max (Sek.)
    humanize_break_interval_min: float = 0          # Alle N Minuten Pause einlegen (0 = aus)
    humanize_break_duration_min: float = 0          # Pause-Dauer (Min) bei humanize-Break
    humanize_break_duration_max: float = 0          # Max-Dauer (Min) der humanize-Breaks

    # === SESSION-LOG ===
    session_log_enabled: bool = False               # Schreibt alle Aktionen in CSV
    session_log_dir: str = "logs"                   # Verzeichnis für Log-Dateien

    # === TIMING ===
    timing_pause_interval: float = 0.5              # Prüf-Intervall während Pause (Sekunden)

    # === DATEIEN ===
    # Beim Start alle JSON-Dateien aufraeumen, d.h. durch Loader und Serializer schicken
    # (persistence/sweep.py). Nur ausschalten, wenn man Altbestand absichtlich einfrieren
    # will - dann raeumt `tools/migrate.py --write` von Hand auf.
    migrate_on_start: bool = True
    # Ordner, in den der Teilen-Reiter seine Bündel schreibt und aus dem er sie
    # zusätzlich zu exports/ anbietet — gedacht für OneDrive & Co., damit andere
    # PCs sie dort finden. Leer = nur exports/. Gilt nur auf diesem PC: reist
    # nicht mit einem Bündel mit (import_export._SENSITIVE_CONFIG_KEYS).
    share_folder: str = ""

    # === DEBUG-EINSTELLUNGEN ===
    # Zwei getrennt schaltbare Ausgabe-Stufen (s. runtime/debug.py); keine veraendert
    # den Ablauf. `debug_detail` gibt mehrzeilig aus und zieht die persistente Ausgabe
    # damit zwangslaeufig mit. Der MANUELLE Modus ist bewusst KEINE Config, sondern
    # Laufzeit-Zustand: Punkte-Menue (CTRL+ALT+P) -> 'manuell'.
    debug_log: bool = False                         # Stufe 1: persistente Schritt-Ausgabe
    debug_detail: bool = False                      # Stufe 2: Zeiger + Detailausgabe
    debug_show_pixel_position: bool = False         # Zeiger kurz zum Prüf-Pixel beim Farbwarten
    debug_save_templates: bool = False              # Speichert Scan+Template in screenshots/debug/

    def __post_init__(self):
        """Validiert Config-Werte nach Erstellung.

        Jede Regel ist eine Zeile in `_config_rules()`: ein ungültiger Wert wird
        auf den Ersatz gehoben und gemeldet. Die Humanize-Spannen werden danach
        still in Ordnung gebracht (min nicht unter 0, max nicht unter min).
        """
        warnings = []
        for name, invalid, fallback in _config_rules():
            value = getattr(self, name)
            if invalid(value):
                warnings.append(f"{name}={_shown(value)} → {_shown(fallback)}")
                setattr(self, name, fallback)
        self._order_humanize_ranges()
        for w in warnings:
            print(warn(f"Config-Wert korrigiert: {w}"))

    def _order_humanize_ranges(self) -> None:
        """Humanization: min darf nicht < 0 und nicht > max sein (still, ohne Meldung)."""
        if self.humanize_micro_delay_min < 0:
            self.humanize_micro_delay_min = 0
        if self.humanize_micro_delay_max < self.humanize_micro_delay_min:
            self.humanize_micro_delay_max = self.humanize_micro_delay_min
        if self.humanize_break_interval_min < 0:
            self.humanize_break_interval_min = 0
        if self.humanize_break_duration_min < 0:
            self.humanize_break_duration_min = 0
        if self.humanize_break_duration_max < self.humanize_break_duration_min:
            self.humanize_break_duration_max = self.humanize_break_duration_min

    def to_dict(self) -> dict:
        """Konvertiert zu JSON-serialisierbarem dict."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> 'AppConfig':
        """Erstellt AppConfig aus einem dict. Unbekannte Schluessel fallen weg.

        Hier stand `_FIELD_MIGRATION`, eine Tabelle alter Feldnamen
        (`clicks_per_point` → `click_per_point` usw.). Der Start-Durchgang
        schreibt `config.json` seit langem im aktuellen Format, also war die
        Tabelle nach dem ersten Start wirkungslos — und ein alter Schluessel
        ist heute, was jeder unbekannte ist: er faellt weg, das Feld bekommt
        seinen Default. Dieselbe Regel wie bei jeder anderen Formataenderung.
        """
        valid_keys = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in valid_keys})


def apply_config(target: AppConfig, source: AppConfig) -> None:
    """Schreibt alle Werte aus `source` in `target` — ohne das Objekt zu tauschen.

    Im Prozess gibt es EIN Config-Objekt: `state.config` IST das Modul-`CONFIG`.
    Wer es austauscht, lässt jeden mit `from .config import CONFIG` (imaging, die
    Item-Editoren) dauerhaft auf den Werten vom Programmstart sitzen.

    Drei Stellen schreiben hinein: Factory Reset, Bundle-Import und das Neuladen
    nach einem Speichern im Studio.
    """
    for f in fields(AppConfig):
        setattr(target, f.name, getattr(source, f.name))


def load_config() -> AppConfig:
    """Lädt Konfiguration aus config.json oder erstellt Standard-Config."""
    config_path = Path(CONFIG_FILE)

    if config_path.exists():
        try:
            # Nur das Lesen im with-Block — Handle MUSS geschlossen sein, bevor
            # save_config() schreibt. Auf Windows scheitert os.replace sonst mit
            # WinError 5, weil die Datei noch offen ist (open() setzt kein
            # FILE_SHARE_DELETE). Auf POSIX ginge das Ersetzen offener Dateien.
            with open(config_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)

            # config.json muss ein Objekt sein — ein Top-Level-Array/Skalar
            # würde sonst bei from_dict / loaded.keys() crashen und damit den
            # gesamten App-Start (CONFIG = load_config() auf Modulebene) killen.
            if not isinstance(loaded, dict):
                raise ValueError(f"config.json ist kein Objekt (gefunden: {type(loaded).__name__})")

            config = AppConfig.from_dict(loaded)

            # Absoluten Pfad anzeigen: config.json wird relativ zum Arbeits-
            # verzeichnis geladen. Wird die App aus einem anderen Ordner gestartet,
            # greift eine andere Datei — der volle Pfad macht das sofort sichtbar.
            abs_path = config_path.resolve()

            # Prüfe ob neue Optionen hinzugefügt wurden
            missing_keys = {f.name for f in fields(AppConfig)} - set(loaded.keys())
            if missing_keys:
                save_config(config)
                print(ok(f"Config geladen + {len(missing_keys)} neue Option(en) ergänzt: {', '.join(missing_keys)}"))
            else:
                print(col(f"[CONFIG] Geladen aus {abs_path}", "green"))
            return config
        except (json.JSONDecodeError, IOError, OSError, TypeError, AttributeError, ValueError, UnicodeDecodeError) as e:
            print(warn(f"Config konnte nicht geladen werden: {e}"))
            print(col("[CONFIG] Verwende Standard-Konfiguration", "yellow"))
    else:
        # Erstelle Standard-Config-Datei. Absoluten Pfad zeigen, damit klar ist
        # WO sie landet (= Arbeitsverzeichnis, evtl. nicht der Projektordner).
        save_config(AppConfig())
        print(ok(f"Standard-Konfiguration erstellt: {config_path.resolve()}"))

    return AppConfig()


# Die Titel sind Anzeige (Einstellungen-Reiter), keine Schluessel — in der
# Datei steht zwischen den Gruppen nur eine Leerzeile. Deshalb gilt fuer sie
# die Regel fuer alles Gelesene: deutsch, ein Stil. Hier standen einmal
# GROSSBUCHSTABEN mit „ue" statt „ü" (NACHPRUEFUNG) neben englischen
# (HUMANIZATION, TIMING, DEBUG) und gemischten („LLM VISION (Boss-Erkennung)").
_CONFIG_SECTIONS = [
    ("Programmstart", [
        "studio_open_on_start", "console_hide_with_studio",
    ]),
    ("Klicks", [
        "click_per_point", "click_max_total",
        "click_move_delay", "click_post_delay",
    ]),
    ("Sicherheit", [
        "failsafe_enabled", "failsafe_x", "failsafe_y",
        "session_max_hours",
    ]),
    ("Pixel-Erkennung", [
        "punkt_radius", "punkt_farbtoleranz",
        "pixel_wait_tolerance", "pixel_wait_timeout",
        "pixel_timeout_action", "pixel_check_interval",
        "pixel_max_consecutive_timeouts", "pixel_consecutive_action",
        "pixel_show_delay",
    ]),
    ("Nachprüfung", [
        "verify_timeout", "verify_retries", "verify_interval",
    ]),
    ("Scans", [
        "scan_click_immediate", "scan_park_mouse", "scan_mouse_after",
        "scan_slot_delay", "scan_item_click_delay",
        "scan_marker_count", "scan_require_all_markers", "scan_min_markers_required",
        "scan_marker_min_pixels", "scan_market_value_file", "scan_catalog_file",
        "scan_slot_hsv_tolerance", "scan_slot_inset", "scan_slot_color_distance",
        "scan_min_confidence", "scan_confirm_delay",
    ]),
    ("LLM (Boss-Erkennung)", [
        "llm_enabled", "llm_provider", "llm_endpoint", "llm_model",
        "llm_timeout", "llm_retry_count", "llm_async", "llm_reasoning", "llm_max_tokens", "llm_boss_prompt",
        "llm_warmup", "llm_two_stage", "llm_references", "llm_debug",
        "llm_watcher_interval", "llm_watcher_max_scans", "llm_watcher_timeout",
        "boss_learn_global",
    ]),
    ("OCR (Texterkennung)", [
        "ocr_enabled", "ocr_backend", "ocr_languages", "ocr_min_confidence", "ocr_retry_count",
    ]),
    ("Fensterfokus", [
        "window_focus_check", "window_focus_title", "window_focus_action",
    ]),
    ("Menschliches Verhalten", [
        "humanize_enabled", "humanize_click_jitter",
        "humanize_micro_delay_min", "humanize_micro_delay_max",
        "humanize_break_interval_min",
        "humanize_break_duration_min", "humanize_break_duration_max",
    ]),
    ("Session-Log", [
        "session_log_enabled", "session_log_dir",
    ]),
    ("Pause", [
        "timing_pause_interval",
    ]),
    ("Dateien", [
        "migrate_on_start", "share_folder",
    ]),
    ("Fehlersuche", [
        "debug_log", "debug_detail",
        "debug_show_pixel_position", "debug_save_templates",
    ]),
]


def config_sections() -> list:
    """Die Abschnitte in Datei-Reihenfolge, inklusive noch nicht zugeordneter Felder.

    Dieselbe Einteilung, die `save_config()` schreibt — deshalb hier und nicht im
    Studio, sonst stünden die Felder im Fenster anders als in der Datei daneben.

    Der Nachzügler-Abschnitt macht ein in `_CONFIG_SECTIONS` vergessenes Feld
    sichtbar statt unsichtbar (ein Test verlangt trotzdem, dass er leer bleibt).
    """
    assigned = {k for _, keys in _CONFIG_SECTIONS for k in keys}
    all_of = [f.name for f in fields(AppConfig)]
    sections = [(title, [k for k in keys if k in all_of])
                  for title, keys in _CONFIG_SECTIONS]
    remainder = [k for k in all_of if k not in assigned]
    if remainder:
        sections.append(("Sonstige", remainder))
    return sections


def optional_fields() -> list:
    """Felder, die `None` erlauben — dort heisst ein leeres Eingabefeld `null`.

    Bei allen anderen heisst leer `0` bzw. `""`, und der Unterschied ist nicht
    kosmetisch: `click_max_total = 0` wäre „nach null Klicks stoppen", `None`
    dagegen „unbegrenzt". Ein Eingabefeld kann das nicht wissen, also sagt es
    ihm diese Liste.
    """
    return [f.name for f in fields(AppConfig) if type(None) in get_args(f.type)]


def save_config(config: AppConfig) -> bool:
    """Speichert Konfiguration in config.json — gruppiert nach Sektionen.

    Sagt, ob geschrieben wurde — wie jeder andere Saver. Ein Aufrufer, der
    danach „gespeichert" meldet, prüft das; sonst steht die Meldung über einer
    Datei, die es nicht gibt (im Studio genau so passiert).
    """
    data = config.to_dict()

    entries = []
    for section_name, keys in config_sections():
        for key in keys:
            if key in data:
                entries.append((section_name, key, json.dumps(data[key], ensure_ascii=False)))

    lines = ["{\n"]
    last_section = None
    for i, (section, key, val) in enumerate(entries):
        if section != last_section:
            if last_section is not None:
                lines.append("\n")
            last_section = section
        comma = "," if i < len(entries) - 1 else ""
        lines.append(f'  "{key}": {val}{comma}\n')
    lines.append("}\n")

    try:
        atomic_write(CONFIG_FILE, "".join(lines))
        return True
    except (IOError, OSError) as e:
        print(err(f"Config konnte nicht gespeichert werden: {e}"))
        return False


# Konfiguration laden (wird beim Import ausgeführt)
CONFIG: AppConfig = load_config()

# Hier stand früher `DEFAULT_MIN_CONFIDENCE = CONFIG.scan_min_confidence` — ein Name für
# zwei verschiedene Dinge, und damit die Ursache stillen Datenverlusts:
#
#   * der DATEI-Default (was gilt, wenn min_confidence in der JSON fehlt) ist konstant
#     und liegt jetzt als models.DEFAULT_MIN_CONFIDENCE bei den Dataclasses,
#   * die VOREINSTELLUNG für neu angelegte Profile ist `scan_min_confidence` und wird
#     über state.config gelesen (Factory Reset wirkt dann sofort).
#
# Solange beides derselbe Wert war, liess der Serializer ein Feld weg, das exakt auf dem
# Config-Wert stand - und beim naechsten Aendern der Config kam es mit einem anderen Wert
# zurueck. Nicht wieder zusammenlegen.
