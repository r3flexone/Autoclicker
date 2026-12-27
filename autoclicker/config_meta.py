"""
Beschreibung der Config-Felder für die Oberfläche — was `AppConfig` nicht sagt.

`AppConfig` kennt Name, Typ und Standardwert; `_CONFIG_SECTIONS` kennt Gruppen
und Reihenfolge. Was fehlt, ist alles, was ein Mensch braucht, um den Wert
einzustellen: eine Beschriftung in Klartext, ein Satz Erklärung, die Art des
Bedienelements und die Abhängigkeit vom Schalter darüber.

**Warum das hier liegt und nicht im HTML.** Die Oberfläche ist der ungetestete
Teil des Studios (s. `editors/sequence_studio/bridge.py`) — stünde die Tabelle
dort, fiele ein neu hinzugekommenes Config-Feld erst auf, wenn jemand es sucht.
Hier hält ein Test sie gegen die Dataclass: **jedes** Feld hat einen Eintrag,
und jeder Eintrag gehört zu einem Feld. Ein Feld, das nur in der Datei existiert,
gibt es damit nicht mehr.

Die Erklärungen sind bewusst das, was die Kommentare in `config.py` nicht sein
können: dort steht, was der Wert technisch tut, hier steht, wann man ihn anfasst.
"""

from dataclasses import dataclass

from .config import SCAN_MOUSE_BACK, SCAN_MOUSE_PARK

# Die Arten des Bedienelements. Mehr gibt es nicht — wer eine neunte braucht,
# trägt sie hier UND in der Oberfläche ein (`cfgControl()` in web/app.js); ein
# Test hält beide gegeneinander.
CONTROL_BOOL = "bool"        # Kippschalter
CONTROL_INT = "int"          # ganze Zahl
CONTROL_FLOAT = "float"      # Kommazahl
CONTROL_RATIO = "ratio"      # Kommazahl 0–1 (wird als Prozent angezeigt)
CONTROL_TEXT = "text"        # einzeilig
CONTROL_AREA = "area"        # mehrzeilig
CONTROL_ENUM = "enum"        # feste Auswahl, `options`
CONTROL_XY = "xy"            # Schalter + Koordinatenpaar (nur `scan_park_mouse`)


@dataclass(frozen=True)
class M:
    """Ein Feld, wie die Oberfläche es zeigt.

    `dep`/`dep_not`/`dep_min` machen ein Feld **grau, nicht unsichtbar**: dass
    es unter `llm_enabled` dreizehn weitere Felder gibt, ist die halbe
    Information. Ausgeblendete Felder sucht man in der Datei.
    """
    label: str
    kind: str
    help: str = ""
    unit: str = ""
    # Für CONTROL_ENUM: (Wert, Beschriftung). Der Wert ist der, der in der Datei
    # steht — auch `None` (ocr_backend: automatisch).
    options: tuple = ()
    # Was ein leeres Feld bzw. eine 0 bedeutet ("unendlich", "Standard-Port").
    # Ohne diesen Text liest sich eine 0 wie "aus", und bei click_max_total
    # heisst sie das Gegenteil.
    empty: str = ""
    # Ein Knopf UNTER dem Feld: `(Bruecken-Methode, Beschriftung)`. Dafuer gibt
    # es genau einen Fall und einen guten Grund — den Katalog konnte bis hierhin
    # nur `python tools/catalog.py` anlegen, also ausgerechnet die Datei, ohne
    # die das LLM frei raet, liess sich im Fenster nicht beschaffen. Wer die
    # Datei im Feld sieht, soll sie dort auch holen koennen.
    action: tuple = ()
    dep: str = ""            # wirkt nur, wenn dieses bool-Feld AN ist
    dep_not: str = ""      # wirkt nur, wenn dieses bool-Feld AUS ist
    dep_min: str = ""        # wirkt nur, wenn dieses Zahlfeld > 0 ist

    def as_dict(self) -> dict:
        """Als JSON-Werte für die Brücke — leere Felder fallen weg."""
        data = {"label": self.label, "kind": self.kind}
        if self.help:
            data["help"] = self.help
        if self.unit:
            data["unit"] = self.unit
        if self.options:
            data["options"] = [{"value": w, "text": t} for w, t in self.options]
        if self.empty:
            data["empty"] = self.empty
        if self.action:
            data["action"] = {"command": self.action[0], "text": self.action[1]}
        for name in ("dep", "dep_not", "dep_min"):
            value = getattr(self, name)
            if value:
                data[name] = value
        return data


META: dict = {
    # === PROGRAMMSTART ===
    "studio_open_on_start": M(
        "Studio beim Start öffnen", CONTROL_BOOL,
        "Aus: Das Programm startet nur mit der Konsole, das Studio öffnet CTRL+ALT+B."),
    "console_hide_with_studio": M(
        "Konsole ausblenden", CONTROL_BOOL,
        "Versteckt die Konsole, solange das Studio offen ist. Bei einem Fehler oder einer "
        "Eingabe kommt sie zurück. Geht nicht im Windows Terminal.",
        dep="studio_open_on_start"),

    # === KLICK ===
    "click_per_point": M(
        "Klicks pro Punkt", CONTROL_INT,
        "2 für Spiele, die einen Doppelklick brauchen."),
    "click_max_total": M(
        "Klicks gesamt maximal", CONTROL_INT,
        "Nach so vielen Klicks stoppt der Lauf.",
        empty="unbegrenzt"),
    "click_move_delay": M(
        "Pause vor dem Klick", CONTROL_FLOAT,
        "Zeit zwischen Mausbewegung und Klick. Zu kurz trifft noch die alte Stelle.", unit="s"),
    "click_post_delay": M(
        "Pause nach dem Klick", CONTROL_FLOAT,
        "Zeit, bis die Maus weiterzieht. Erhöhen, wenn Klicks im Spiel nicht ankommen.", unit="s"),

    # === SICHERHEIT ===
    "failsafe_enabled": M(
        "Fail-Safe", CONTROL_BOOL,
        "Maus in die obere linke Ecke ziehen stoppt alles."),
    "failsafe_x": M(
        "Fail-Safe X", CONTROL_INT,
        "Löst aus, wenn die Maus höchstens so weit rechts steht.", unit="px", dep="failsafe_enabled"),
    "failsafe_y": M(
        "Fail-Safe Y", CONTROL_INT,
        "Löst aus, wenn die Maus höchstens so weit unten steht.", unit="px", dep="failsafe_enabled"),
    "session_max_hours": M(
        "Laufzeit maximal", CONTROL_FLOAT,
        "Danach endet der Lauf sanft: Zyklus fertig, dann die Abschlussphase. Pausen zählen "
        "mit.",
        unit="h", empty="unbegrenzt"),

    # === PIXEL-ERKENNUNG ===
    "punkt_radius": M(
        "Punkte zusammenfassen ab", CONTROL_INT,
        "So nahe beieinander gelten zwei Klicks als derselbe Punkt. 0 = nur exakt gleiche "
        "Stelle.", unit="px"),
    "punkt_farbtoleranz": M(
        "...aber nur bei gleicher Farbe", CONTROL_INT,
        "Weicht die Farbe stärker ab, entsteht trotzdem ein eigener Punkt.",
        dep_min="punkt_radius"),
    "pixel_wait_tolerance": M(
        "Farb-Toleranz", CONTROL_INT,
        "Wie weit die Farbe abweichen darf. Zu klein erkennt nichts, zu gross alles."),
    "pixel_wait_timeout": M(
        "Timeout Farb-Trigger", CONTROL_INT,
        "So lange wartet ein Farb-Trigger auf seine Farbe.", unit="s", empty="unbegrenzt warten"),
    "pixel_timeout_action": M(
        "Nach dem Timeout", CONTROL_ENUM,
        "Gilt, wenn die Farbe nicht kommt und der Block kein ELSE hat.",
        options=(("skip_cycle", "Zyklus abbrechen"),
                  ("restart", "Sequenz neu starten"),
                  ("stop", "Sequenz stoppen"))),
    "pixel_check_interval": M(
        "Prüf-Intervall", CONTROL_FLOAT,
        "Wie oft die Farbe gemessen wird. Kürzer reagiert schneller, braucht aber mehr "
        "Leistung.",
        unit="s"),
    "pixel_max_consecutive_timeouts": M(
        "Notbremse nach X Timeouts", CONTROL_INT,
        "So viele Timeouts hintereinander heissen: Spiel abgestürzt oder Fenster zu.",
        empty="keine Notbremse"),
    "pixel_consecutive_action": M(
        "Notbremse tut", CONTROL_ENUM, "Was beim Auslösen der Notbremse passiert.",
        options=(("stop", "Sequenz stoppen"),
                  ("quit", "Programm beenden"),
                  ("exit", "Programm beenden (sofort)")),
        dep_min="pixel_max_consecutive_timeouts"),
    "pixel_show_delay": M(
        "Zeiger-Dauer", CONTROL_FLOAT,
        "So lange bleibt die Maus auf der geprüften Stelle.",
        unit="s", dep="debug_show_pixel_position"),

    # === NACHPRUEFUNG ===
    "verify_timeout": M(
        "Wirkung abwarten", CONTROL_FLOAT,
        "So lange wartet die Nachprüfung, bevor sie die Aktion wiederholt.", unit="s"),
    "verify_retries": M(
        "Wiederholungen", CONTROL_INT,
        "Wie oft die Aktion wiederholt wird, wenn nichts passiert ist.", empty="nicht wiederholen"),
    "verify_interval": M(
        "Prüf-Intervall", CONTROL_FLOAT,
        "Wie oft während der Nachprüfung gemessen wird.", unit="s"),

    # === SCAN ===
    "scan_click_immediate": M(
        "Sofort klicken", CONTROL_BOOL,
        "Jeden Slot gleich nach dem Erkennen klicken. Für das beste Item werden trotzdem erst "
        "alle verglichen."),
    "scan_park_mouse": M(
        "Maus vor dem Scan parken", CONTROL_XY,
        "Fährt die Maus vor dem Screenshot weg, damit sie kein Item verdeckt."),
    "scan_mouse_after": M(
        "Maus nach dem Scan", CONTROL_ENUM,
        "Wohin die Maus nach einem Scan geht, damit kein Infotext das nächste Ziel verdeckt. Je"
        " Block abschaltbar.",
        options=((SCAN_MOUSE_BACK, "zurück an die Stelle davor"),
                 (SCAN_MOUSE_PARK, "auf die Parkposition (ohne: zurück)"))),
    "scan_slot_delay": M(
        "Pause zwischen Slots", CONTROL_FLOAT, "Zeit zwischen zwei Slot-Scans.",
        unit="s"),
    "scan_item_click_delay": M(
        "Pause nach Item-Klick", CONTROL_FLOAT,
        "Zeit nach einem Klick auf ein gefundenes Item.", unit="s"),
    "scan_marker_count": M(
        "Marker-Farben", CONTROL_INT,
        "So viele Farben werden je Item gemerkt. Mehr ist genauer, aber empfindlicher."),
    "scan_require_all_markers": M(
        "Alle Marker verlangen", CONTROL_BOOL,
        "Aus: es reicht die Mindestzahl darunter."),
    "scan_min_markers_required": M(
        "Marker mindestens", CONTROL_INT,
        "Wie viele der gelernten Farben vorkommen müssen.",
        dep_not="scan_require_all_markers"),
    "scan_marker_min_pixels": M(
        "Pixel je Marker", CONTROL_INT,
        "So viele Pixel müssen die Farbe haben. Mehr als 1 ignoriert einzelne Störpixel.",
        unit="px"),
    "scan_market_value_file": M(
        "Marktwert-Tabelle", CONTROL_TEXT,
        "Der Scan klickt die wertvollsten Items zuerst. Items ohne Marktwert kommen danach. Die"
        " Datei schreibt die Marktanalyse.",
        empty="nach getippter Priorität"),
    "scan_catalog_file": M(
        "Item-Katalog", CONTROL_TEXT,
        "Echte Item-Namen und Kategorien. Kommt von selbst mit der Marktanalyse oder über den "
        "Knopf. Benutzt wird er, wenn im Scan „Item-Katalog benutzen“ an ist.",
        empty="automatisch aus der Marktanalyse, wenn vorhanden",
        action=("catalog_fetch", "Katalog aus der Spiel-API holen")),
    "scan_slot_hsv_tolerance": M(
        "Slot-Toleranz (HSV)", CONTROL_INT,
        "Wie weit die Hintergrundfarbe abweichen darf, wenn Slots automatisch gesucht werden."),
    "scan_slot_inset": M(
        "Slot-Einzug", CONTROL_INT,
        "So viele Pixel am Slot-Rand werden ignoriert, damit der Rahmen nicht mitzählt.",
        unit="px"),
    "scan_slot_color_distance": M(
        "Hintergrund-Abstand", CONTROL_INT,
        "Bis zu diesem Abstand zählt eine Farbe beim Lernen zum Slot-Hintergrund."),
    "scan_min_confidence": M(
        "Konfidenz für neue Profile", CONTROL_RATIO,
        "Wie gut das Bild passen muss. Gilt für neue Items, vorhandene behalten ihren Wert."),
    "scan_confirm_delay": M(
        "Wartezeit vor Bestätigung", CONTROL_FLOAT,
        "Pause vor dem Bestätigungsklick. Gilt für neue Items.",
        unit="s"),

    # === LLM VISION ===
    "llm_enabled": M(
        "LLM-Erkennung", CONTROL_BOOL,
        "Ein Bildmodell liest Boss-Namen (Ollama oder LM Studio). Aus schaltet alles darunter "
        "ab."),
    "llm_provider": M(
        "Anbieter", CONTROL_ENUM, "Welche lokale Server-Software antwortet.",
        options=(("ollama", "Ollama"), ("lmstudio", "LM Studio")),
        dep="llm_enabled"),
    "llm_endpoint": M(
        "API-Adresse", CONTROL_TEXT,
        "Nur nötig, wenn der Server nicht auf dem Standard-Port läuft.",
        empty="Standard-Port des Anbieters", dep="llm_enabled"),
    "llm_model": M(
        "Modell", CONTROL_TEXT, "Name des Modells, wie der Server ihn kennt.",
        dep="llm_enabled"),
    "llm_timeout": M(
        "Timeout", CONTROL_INT,
        "So lange wird auf eine Antwort gewartet, danach einmal mit mehr Zeit. Der erste Aufruf"
        " kann über zwei Minuten dauern.",
        unit="s", dep="llm_enabled"),
    "llm_retry_count": M(
        "Wiederholungen", CONTROL_INT,
        "So oft wird bei „kein Boss erkannt“ mit neuem Screenshot gefragt. Gilt nur für Boss-"
        "Scans.",
        empty="nicht wiederholen", dep="llm_enabled"),
    "llm_async": M(
        "Im Hintergrund", CONTROL_BOOL,
        "Die Sequenz läuft weiter, während das Modell nachdenkt.", dep="llm_enabled"),
    "llm_boss_prompt": M(
        "Eigener Prompt", CONTROL_AREA,
        "Ersetzt den eingebauten Text an das Modell.",
        empty="eingebauter Prompt", dep="llm_enabled"),
    "llm_reasoning": M(
        "Reasoning zulassen", CONTROL_BOOL,
        "Das Modell denkt länger nach. Kann die Antwort deutlich verzögern.", dep="llm_enabled"),
    "llm_warmup": M(
        "Modell beim Start vorwärmen", CONTROL_BOOL,
        "Lädt das Modell beim Start im Hintergrund, damit der erste Scan nicht wartet.", dep="llm_enabled"),
    "llm_two_stage": M(
        "Items in zwei Schritten benennen", CONTROL_BOOL,
        "Fragt zuerst nach der Art, dann nach dem genauen Item.", dep="llm_enabled"),
    "llm_references": M(
        "Referenzbilder vergleichen", CONTROL_BOOL,
        "Vergleicht zuerst mit bekannten Items. Passt eines eindeutig, wird das Modell nicht "
        "gefragt.", dep="llm_enabled"),
    "llm_max_tokens": M(
        "Antwort-Länge", CONTROL_INT,
        "Obergrenze für die Antwort des Modells.",
        empty="automatisch (128 / 2048 mit Reasoning)", dep="llm_enabled"),
    "llm_debug": M(
        "Antworten mitschreiben", CONTROL_BOOL,
        "Schreibt Anfragen und Antworten in die Konsole. Hilft, wenn das Modell nichts erkennt.",
        dep="llm_enabled"),
    "llm_watcher_interval": M(
        "Watcher-Intervall", CONTROL_FLOAT,
        "Wie oft der Boss-Watcher nachsieht.", unit="s", dep="llm_enabled"),
    "llm_watcher_max_scans": M(
        "Watcher: max. Scans", CONTROL_INT,
        "Danach gibt der Watcher auf, die Sequenz läuft weiter.",
        empty="unbegrenzt", dep="llm_enabled"),
    "llm_watcher_timeout": M(
        "Watcher: Timeout", CONTROL_FLOAT,
        "Zeitgrenze für den Watcher.", unit="s", empty="unbegrenzt",
        dep="llm_enabled"),
    "boss_learn_global": M(
        "Neue Bosse in der Bibliothek lernen", CONTROL_BOOL,
        "Neu entdeckte Bosse gelten in allen Boss-Scans statt nur in diesem."),

    # === OCR ===
    "ocr_enabled": M(
        "OCR-Texterkennung", CONTROL_BOOL,
        "Liest Boss-Namen direkt auf dem PC, schneller als das LLM. EasyOCR lädt beim ersten "
        "Mal Modelle aus dem Netz."),
    "ocr_backend": M(
        "Erkenner", CONTROL_ENUM, "Welche Bibliothek liest den Text.",
        options=((None, "automatisch"), ("easyocr", "EasyOCR"),
                  ("tesseract", "Tesseract")),
        dep="ocr_enabled"),
    "ocr_languages": M(
        "Sprachen", CONTROL_TEXT,
        "Sprach-Codes mit Komma getrennt, z. B. „en,de“.", dep="ocr_enabled"),
    "ocr_min_confidence": M(
        "Mindest-Konfidenz", CONTROL_RATIO,
        "Schlechter erkannter Text wird verworfen.", dep="ocr_enabled"),
    "ocr_retry_count": M(
        "Wiederholungen", CONTROL_INT,
        "Wie oft bei zu niedriger Konfidenz neu gelesen wird.",
        empty="nicht wiederholen", dep="ocr_enabled"),

    # === WINDOW-FOKUS ===
    "window_focus_check": M(
        "Fenster-Fokus prüfen", CONTROL_BOOL,
        "Klickt und tippt nur, wenn das Spielfenster vorn ist."),
    "window_focus_title": M(
        "Fenstertitel enthält", CONTROL_TEXT,
        "Ein Teil des Fenstertitels genügt.",
        dep="window_focus_check"),
    "window_focus_action": M(
        "Wenn nicht vorn", CONTROL_ENUM,
        "Was passiert, solange ein anderes Fenster den Fokus hat.",
        options=(("pause", "warten, bis es vorn ist"),
                  ("stop", "Sequenz stoppen")),
        dep="window_focus_check"),

    # === HUMANIZATION ===
    "humanize_enabled": M(
        "Vermenschlichen", CONTROL_BOOL,
        "Klicks und Zeiten leicht streuen, dazu Pausen. Aus schaltet alles darunter ab."),
    "humanize_click_jitter": M(
        "Klick-Streuung", CONTROL_INT,
        "Grösste Abweichung vom Punkt. Sinnvoll sind 2–5, mehr verfehlt den Knopf.", unit="px", empty="exakt auf den Punkt",
        dep="humanize_enabled"),
    "humanize_micro_delay_min": M(
        "Extra-Pause min", CONTROL_FLOAT,
        "Kürzeste Zufallspause vor Klicks und Tasten.",
        unit="s", dep="humanize_enabled"),
    "humanize_micro_delay_max": M(
        "Extra-Pause max", CONTROL_FLOAT,
        "Längste Zufallspause vor Klicks und Tasten.", unit="s", dep="humanize_enabled"),
    "humanize_break_interval_min": M(
        "Pause alle", CONTROL_FLOAT,
        "Nach so vielen Minuten kommt eine längere Pause.",
        unit="min", empty="keine Pausen", dep="humanize_enabled"),
    "humanize_break_duration_min": M(
        "Pausendauer min", CONTROL_FLOAT, "Untere Grenze der Pausendauer.",
        unit="min", dep="humanize_enabled"),
    "humanize_break_duration_max": M(
        "Pausendauer max", CONTROL_FLOAT, "Obere Grenze der Pausendauer.",
        unit="min", dep="humanize_enabled"),

    # === SESSION-LOG ===
    "session_log_enabled": M(
        "Session-Log", CONTROL_BOOL,
        "Schreibt jede Aktion mit. Ausgewertet wird im Reiter „Bericht“."),
    "session_log_dir": M(
        "Log-Ordner", CONTROL_TEXT, "Wohin die CSV-Dateien geschrieben werden.",
        dep="session_log_enabled"),

    # === TIMING ===
    "timing_pause_interval": M(
        "Puls während der Pause", CONTROL_FLOAT,
        "Wie oft eine pausierte Sequenz nachsieht, ob es weitergeht.",
        unit="s"),

    # === DATEIEN ===
    "migrate_on_start": M(
        "Beim Start aufräumen", CONTROL_BOOL,
        "Bringt gespeicherte Dateien auf den neuesten Stand, mit Sicherung unter backups/."),
    "share_folder": M(
        "Teilen-Ordner", CONTROL_TEXT,
        "Gemeinsamer Ordner für Bündel, etwa in OneDrive. Am einfachsten im Reiter „Teilen“ "
        "wählen. Gilt nur für diesen PC.",
        empty="nur exports/ in diesem Ordner"),

    # === DEBUG ===
    "debug_log": M(
        "Stufe 1: alles ausgeben", CONTROL_BOOL,
        "Jeder Schritt wird eine eigene Zeile in der Konsole."),
    "debug_detail": M(
        "Stufe 2: Detail + Zeiger", CONTROL_BOOL,
        "Zeigt zusätzlich mit der Maus das Ziel und schreibt aus, was kommt. Schaltet Stufe 1 "
        "mit ein."),
    "debug_show_pixel_position": M(
        "Prüf-Pixel zeigen", CONTROL_BOOL,
        "Setzt die Maus beim Warten kurz auf die geprüfte Stelle."),
    "debug_save_templates": M(
        "Scan-Bilder sichern", CONTROL_BOOL,
        "Speichert bei jedem Vergleich die Bilder unter screenshots/debug/. Füllt den Ordner "
        "schnell."),
}

