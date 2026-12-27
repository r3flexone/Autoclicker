#!/usr/bin/env python3
"""Plattformübergreifender Autoclicker mit Sequenzen und Item-Erkennung."""

import logging
import sys
import time

# stdout/stderr auf UTF-8 zwingen, damit Unicode (→, ü, █) auch in
# umgeleiteter Ausgabe oder bei Codepage <65001 nicht crasht.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass

# Modulare Imports
from autoclicker.config import CONFIG, SEQUENCES_DIR, CONFIG_FILE, RUN_STATUS_FILE
from autoclicker.models import AutoClickerState
from autoclicker.winapi import (
    HOTKEY_RECORD, HOTKEY_UNDO, HOTKEY_CLEAR, HOTKEY_RESET,
    HOTKEY_EDITOR, HOTKEY_ITEM_SCAN, HOTKEY_LOAD, HOTKEY_SHOW,
    HOTKEY_TOGGLE, HOTKEY_PAUSE, HOTKEY_SKIP, HOTKEY_SWITCH,
    HOTKEY_SCHEDULE, HOTKEY_ANALYZE, HOTKEY_QUIT, HOTKEY_FINISH,
    HOTKEY_IMPORT_EXPORT, HOTKEY_RECORD_SEQ, HOTKEY_RECORD_PAUSE,
    HOTKEY_SEQUENCE_STUDIO, HOTKEY_STUDIO_SCANS, HOTKEY_HELP, HOTKEY_RECORD_COLOR,
    HOTKEY_RECORD_SCREENSHOT, HOTKEY_REC_PHASE, HOTKEY_REC_REGION, HOTKEY_REC_WATCH,
    HOTKEY_SKIP_STEP, HOTKEY_RECLICK_KEEP, HOTKEY_RECLICK_ADD, HOTKEY_RECLICK_REMOVE,
    register_hotkeys, unregister_hotkeys, flush_hotkey_messages,
    grab_escape, poll_hotkey, platform_name, environment_warnings,
    PlatformError,
)
from autoclicker.persistence import (
    ensure_sequences_dir, init_directories,
    list_available_sequences, sweep_on_start,
)
from autoclicker.diagnostics import check_on_start
from autoclicker.runtime import print_status
from autoclicker.utils import col, err, info, warn, hint, init_logging
from autoclicker.utils.console import console_hidden, hide_console, show_console
from autoclicker.handlers import (
    handle_record, handle_undo, handle_clear, handle_reset,
    handle_editor, handle_item_scan_editor, handle_load, handle_show,
    handle_toggle, handle_pause, handle_skip, handle_skip_step, handle_switch,
    handle_schedule, handle_analyze, handle_quit, handle_finish,
    handle_import_export, handle_record_sequence, handle_record_pause,
    handle_record_color, handle_record_screenshot,
    handle_rec_phase, handle_rec_region, handle_rec_watch,
    handle_sequence_studio, handle_studio_scans, reload_if_pending,
    start_next_if_pending, COMMANDS, REMOTE_COMMANDS
)
from autoclicker.mailbox import fetch_command, discard_command, refuse_command
from autoclicker.editors.reclick import (
    reclick_add, reclick_heartbeat, reclick_keep, reclick_remove, wants_escape)
from autoclicker.remote.bot import start_bot
from autoclicker.remote.settings import load_settings as load_remote_settings


def print_banner() -> None:
    """Vier Zeilen fuer den Wiedereinstieg — die volle Hilfe liegt auf CTRL+ALT+O.

    Frueher stand hier bei JEDEM Start die komplette Hilfe samt drei Tutorials: rund 70
    Zeilen, die alles Wichtige (Config-Pfad, geladene Daten, LLM/OCR-Status) nach oben
    aus dem Fenster geschoben haben. Beim ersten Start ist die Anleitung Gold wert, beim
    fuenfzigsten ist sie Rauschen.
    """
    line = col("=" * 65, 'cyan')
    print(line)
    print(f"  {col(platform_name().upper() + ' AUTOCLICKER', 'bold')}")
    print(f"  {col('CTRL+ALT+A', 'yellow')} Punkt aufnehmen   "
          f"{col('CTRL+ALT+E', 'yellow')} Sequenz-Editor   "
          f"{col('CTRL+ALT+S', 'yellow')} Start/Stop")
    print(f"  {col('CTRL+ALT+O', 'yellow')} {hint('alle Hotkeys + Anleitung')}")
    print(line)


def print_help() -> None:
    """Zeigt die Hilfe mit farbigen Kategorien an, danach die Anleitung."""
    line = col("=" * 65, 'cyan')
    print(line)
    print(f"  {col(platform_name().upper() + ' AUTOCLICKER MIT SEQUENZ-UNTERSTÜTZUNG', 'bold')}")
    print(line)
    print()

    # Aufnahme (grün)
    print(col("Aufnahme:", 'green'))
    print(f"  {col('CTRL+ALT+A', 'yellow')}  Mausposition als Punkt speichern")
    print(f"  {col('CTRL+ALT+U', 'yellow')}  Letzten Punkt entfernen {hint('(während einer Aufnahme: letztes Ereignis)')}")
    print(f"  {col('CTRL+ALT+C', 'yellow')}  Alle Punkte löschen")
    print(f"  {col('CTRL+ALT+J', 'yellow')}  Sequenz aufnehmen {hint('(Klick/Taste → Sequenz erstellen)')}")
    print(f"  {col('CTRL+ALT+SHIFT+M', 'yellow')}  Aufnahme: auf Farbe warten {hint('(Maus über die Stelle, sobald sie da ist)')}")
    print(f"  {col('CTRL+ALT+SHIFT+D', 'yellow')}  Aufnahme: Screenshot {hint('(Vollbild)')}")
    print(f"  {col('CTRL+ALT+SHIFT+R', 'yellow')}  Aufnahme: Screenshot-Bereich {hint('(2× drücken = zwei Ecken)')}")
    print(f"  {col('CTRL+ALT+SHIFT+B', 'yellow')}  Aufnahme: beobachten ohne Klick {hint('(Maus auf die Stelle)')}")
    print(f"  {col('CTRL+ALT+SHIFT+P', 'yellow')}  Aufnahme: neue Phase {hint('(beliebig oft — jede Grenze eine Loop-Phase)')}")
    print(f"  {col('CTRL+ALT+H', 'yellow')}  Aufnahme pausieren/fortsetzen {hint('(während einer Aufnahme)')}")
    print()

    # Editoren (blau)
    print(col("Editoren:", 'blue'))
    print(f"  {col('CTRL+ALT+E', 'yellow')}  Sequenz-Editor {hint('(Punkte + Zeiten verknüpfen)')}")
    print(f"  {col('CTRL+ALT+B', 'yellow')}  Sequenz-Studio {hint('(Phasen + Schritte visuell – braucht pywebview)')}")
    print(f"  {' ' * 12}{hint('dort auch: Reiter Werkzeuge = prüfen, kalibrieren, nachklicken')}")
    print(f"  {col('CTRL+ALT+N', 'yellow')}  Item-Scan Editor {hint('(Items erkennen + vergleichen)')}")
    print(f"  {col('CTRL+ALT+V', 'yellow')}  Studio: Reiter Scans {hint('(Item-, Boss- und Icon-Scans auf einem Screenshot)')}")
    print(f"  {col('CTRL+ALT+L', 'yellow')}  Gespeicherte Sequenz laden")
    print(f"  {col('CTRL+ALT+P', 'yellow')}  Punkte testen/anzeigen/umbenennen "
          f"{hint('(dort auch: check = Setup prüfen, fix = kalibrieren, walk, reclick = nachklicken, manual, log/detail)')}")
    print(f"  {col('CTRL+ALT+I', 'yellow')}  Import/Export {hint('(Setup teilen/importieren)')}")
    print(f"  {col('CTRL+ALT+T', 'yellow')}  Farb-Analysator {hint('(für Bilderkennung)')}")
    print()

    # Ausführung (magenta)
    print(col("Ausführung:", 'magenta'))
    print(f"  {col('CTRL+ALT+S', 'yellow')}  Start/Stop der aktiven Sequenz")
    print(f"  {col('CTRL+ALT+F', 'yellow')}  Sanft beenden {hint('(Zyklus abschliessen, dann END + Stop)')}")
    print(f"  {col('CTRL+ALT+G', 'yellow')}  Pause/Resume")
    print(f"  {col('CTRL+ALT+K', 'yellow')}  Skip {hint('(aktuelle Wartezeit überspringen)')}")
    print(f"  {col('CTRL+ALT+SHIFT+K', 'yellow')}  Block überspringen {hint('(samt Klick/Taste/Scan, weiter mit dem nächsten)')}")
    print(f"  {col('CTRL+ALT+SHIFT+E', 'yellow')}  Nachklicken: hier fehlt ein Klick {hint('(neuer Knopf im Spiel — anklicken)')}")
    print(f"  {col('CTRL+ALT+SHIFT+W', 'yellow')}  Nachklicken: diesen Klick gibt es nicht mehr")
    print(f"  {col('CTRL+ALT+W', 'yellow')}  Quick-Switch {hint('(schnell Sequenz wechseln)')}")
    print(f"  {col('CTRL+ALT+Z', 'yellow')}  Zeitplan {hint('(Start zu bestimmter Zeit)')}")
    print()

    # System (rot)
    print(col("System:", 'red'))
    print(f"  {col('CTRL+ALT+O', 'yellow')}  Diese Hilfe erneut anzeigen")
    print(f"  {col('CTRL+ALT+X', 'yellow')}  Factory Reset {hint('(Punkte + Sequenzen)')}")
    print(f"  {col('CTRL+ALT+Q', 'yellow')}  Programm beenden")
    print()

    print_guide()


def print_guide() -> None:
    """Schritt-fuer-Schritt-Anleitung — beim ersten Start und ueber CTRL+ALT+O."""
    line = col("=" * 65, 'cyan')
    print(col("Anleitung:", 'bold'))
    print()
    print(f"  {col('Einfache Klick-Sequenz:', 'cyan')}")
    print(f"    {col('1.', 'cyan')} Maus auf die gewünschte Stelle bewegen")
    print(f"    {col('2.', 'cyan')} {col('CTRL+ALT+A', 'yellow')} drücken → Punkt wird gespeichert")
    print(f"    {col('3.', 'cyan')} Schritte 1-2 für alle Klick-Positionen wiederholen")
    print(f"    {col('4.', 'cyan')} {col('CTRL+ALT+E', 'yellow')} → Sequenz-Editor öffnen")
    _hint_text = hint('Punkte mit Zeiten verknüpfen, z.B. "1 30" = Punkt 1 nach 30s klicken')
    print(f"       {_hint_text}")
    print(f"    {col('5.', 'cyan')} {col('CTRL+ALT+S', 'yellow')} → Sequenz starten")
    print()
    print(f"  {col('Mit Item-Erkennung:', 'cyan')} {hint('(für automatisches Erkennen + Klicken von Items)')}")
    print(f"    {col('1.', 'cyan')} Punkte aufnehmen wie oben")
    print(f"    {col('2.', 'cyan')} {col('CTRL+ALT+N', 'yellow')} → Item-Scan Editor")
    print(f"       {col('a)', 'gray')} {col('Slots', 'green')} erstellen   {hint('= Bereiche wo Items erscheinen')}")
    print(f"       {col('b)', 'gray')} {col('Items', 'green')} lernen      {hint('= welche Items erkannt werden sollen')}")
    print(f"       {col('c)', 'gray')} {col('Scan', 'green')} erstellen    {hint('= Slots + Items verknüpfen')}")
    print(f"    {col('3.', 'cyan')} {col('CTRL+ALT+E', 'yellow')} → Im Editor: {col('scan <Name>', 'yellow')} als Schritt einfügen")
    print(f"    {col('4.', 'cyan')} {col('CTRL+ALT+S', 'yellow')} → Sequenz starten")
    print()
    print(f"  {col('Farb-Trigger:', 'cyan')} {hint('(warte bis Farbe erscheint/verschwindet)')}")
    print(f"    Im Editor: {col('1 pixel', 'yellow')} {hint('= warte auf Farbe, dann Punkt 1 klicken')}")
    print(f"               {col('1 gone', 'yellow')}  {hint('= warte bis Farbe WEG ist, dann klicken')}")
    print()
    print(hint(f"  Daten: '{SEQUENCES_DIR}/' | Einstellungen: '{CONFIG_FILE}'"))
    print(line)
    print()


def _first_start() -> bool:
    """Nichts gespeichert — dann ist die Anleitung das Wichtigste."""
    return not list_available_sequences()


# Wie oft im Leerlauf nach einem Befehl aus dem Studio gesehen wird. Die Schleife
# dreht alle 10 ms; jedes Mal eine Datei zu öffnen wäre hundertmal pro Sekunde für
# etwas, das man von Hand auslöst.
_COMMAND_INTERVAL = 0.25
_command_last = 0.0


def _check_commands(state) -> None:
    """Holt einen Befehl aus dem Briefkasten und führt ihn aus.

    Läuft im **Main-Thread**, im Leerlauf derselben Schleife, die auch die
    Hotkeys abholt. Damit ist ein Befehl aus dem Studio exakt dasselbe wie ein
    Hotkey-Druck: dieselbe Reihenfolge, dieselben Sperren, kein zweiter
    nebenläufiger Pfad im Programm. Ein Watcher-Thread hätte genau das gebracht,
    und zwar nur, weil er eine Datei liest, die niemand eilig braucht.
    """
    global _command_last
    now = time.monotonic()
    if now - _command_last < _COMMAND_INTERVAL:
        return
    _command_last = now

    # Ein Speichern aus dem Studio während des Laufs wurde nur vorgemerkt.
    run_safely("Nachladen nach dem Lauf", reload_if_pending, state)
    # Eine Sequenz ist regulär fertig und nennt eine Folgesequenz.
    run_safely("Folgesequenz", start_next_if_pending, state)
    _check_remote(state)
    # Eine wartende Klick-Runde sieht sonst nach 5 s im Studio tot aus.
    run_safely("Klick-Runde", reclick_heartbeat, state)

    command = fetch_command()
    if command is None:
        # Erst NACH dem Briefkasten: ein normal geschlossenes Studio legt
        # „quit_program" hinein, bevor sein Prozess endet — dieser Zweig sieht
        # also nur ein Studio, das ohne Beenden zugegangen ist.
        _check_studio(state)
        return
    name = command["command"]
    fn = COMMANDS.get(name)
    if fn is None:
        print(f"\n{info(f'Unbekannter Befehl aus dem Studio: {name}')}")
        return
    # Kein flush_hotkey_messages() danach: das verwirft aufgestaute Hotkeys und ist
    # für Handler gedacht, die minutenlang auf Konsolen-Eingaben warten. Ein Befehl
    # blockiert nicht — er lädt höchstens eine Datei und startet einen Thread.
    # Würde hier geflusht, verschluckte ein zufällig gleichzeitiger Tastendruck.
    state.refusal = ""
    if not run_safely(f"Befehl '{name}' aus dem Studio", fn, state, command["arguments"]):
        state.refusal = "Fehler im Hauptprozess. Details stehen in der Konsole."
    if state.refusal:
        refuse_command(command, state.refusal)


# Ob ESC gerade der Klick-Runde gehört (`_sync_escape`).
_escape_wanted = False


def _sync_escape(state) -> None:
    """ESC nur so lange belegen, wie der Lauf der Klick-Runde auf jemanden wartet.

    Hier in der Schleife und nicht im Lauf: Windows stellt einen Hotkey dem
    Thread zu, der ihn angemeldet hat, und abgeholt wird er hier. Dauerhaft
    belegt käme ESC im Spiel nie an. Nur beim Wechsel, damit ein verweigertes
    Anmelden nicht hundertmal pro Sekunde wiederholt wird.
    """
    global _escape_wanted
    wanted = wants_escape(state)
    if wanted == _escape_wanted:
        return
    _escape_wanted = wanted
    if not grab_escape(wanted) and wanted:
        print(f"  {info('ESC ist von einem anderen Programm belegt')} "
              f"{hint('— CTRL+ALT+K lässt die Stelle ebenso.')}")


# Der Discord-Bot (`autoclicker/remote/`), sobald `main()` ihn gestartet hat.
# Ein Modul-Global wie `_command_last`: es gibt genau einen, und der Import
# dieses Moduls (Tests) darf ihn nicht starten.
_remote_bot = None


def _check_remote(state) -> None:
    """Holt einen Auftrag des Discord-Bots ab und sagt ihm, was daraus wurde.

    Im Main-Thread, wie ein Hotkey und wie ein Befehl aus dem Studio — aber
    über `REMOTE_COMMANDS`, nicht `COMMANDS`: aus dem Chat sind genau Start und
    Stopp erreichbar. Ein Fehler darin wird gemeldet, im Kanal wie hier.
    """
    if _remote_bot is None:
        return
    order = _remote_bot.fetch_order()
    if order is None:
        return
    fn = REMOTE_COMMANDS.get(order.command)
    if fn is None:
        return
    try:
        ok, text, sequence = fn(state, order.arguments)
    except Exception as error:                                   # noqa: BLE001
        logging.getLogger("autoclicker").exception("Fernstart fehlgeschlagen")
        print(err(f"Fernstart fehlgeschlagen: {type(error).__name__}: {error}"))
        ok, text, sequence = False, "❌ Fehler auf diesem PC", ""
    _remote_bot.answer(order, ok, text, sequence)


def _start_remote() -> None:
    """Startet den Discord-Bot — erst, wenn die Schleife seine Aufträge abholt.

    Was vor dem Start im Kanal stand, gilt ihm als gelesen. Ohne Freigaben
    schläft er nur (`remote.json` fehlt oder der Schalter ist aus) und wacht
    auf, sobald das Studio sie schreibt — ein Neustart ist dafür nicht nötig.
    """
    global _remote_bot
    _report_remote()
    _remote_bot = start_bot(RUN_STATUS_FILE)


def _report_remote() -> None:
    """Eine Zeile, wenn der Fernstart an ist — wer mitliest, soll es wissen."""
    settings = load_remote_settings()
    if settings.error:
        print(warn(f"[DISCORD] {settings.error}"))
    elif settings.enabled:
        print(col(f"[DISCORD] Fernstart an — {len(settings.words)} Wort/Wörter, "
                  f"{len(settings.users)} Person(en) freigegeben", 'magenta'))


def run_safely(what: str, fn, *arguments) -> bool:
    """Führt einen Hotkey-Handler oder Studio-Befehl aus — ein Fehler darin
    beendet NICHT den Hauptprozess.

    Gefangen war nur `PlatformError`. Jede andere Ausnahme lief aus der
    Hauptschleife heraus, die Hotkeys wurden abgemeldet, und ein laufender
    Worker (Daemon-Thread) starb mitten im Klick — ohne Aufräumen, ohne
    Zusammenfassung, im Studio als „kein Hauptprozess". Ein Fehler in EINEM
    Editor ist kein Grund, alles andere mitzunehmen; gemeldet wird er mit
    Stack im Logger. `KeyboardInterrupt` und `SystemExit` gehen weiter durch.
    True, wenn es ohne Fehler durchlief.
    """
    try:
        fn(*arguments)
        return True
    except PlatformError as error:
        print(err(f"Systemaktion fehlgeschlagen: {error}"))
    except Exception as error:                                   # noqa: BLE001
        logging.getLogger("autoclicker").exception(f"{what} fehlgeschlagen")
        print(err(f"{what} fehlgeschlagen: {type(error).__name__}: {error}"))
    return False


def _studio_opens_on_start(state) -> bool:
    """Öffnet auf Wunsch das Studio, nachdem der Hauptprozess empfangsbereit ist."""
    if not state.config.studio_open_on_start:
        return False
    return handle_sequence_studio(state, quit_with_window=True)


def _hide_console_for_studio(state) -> bool:
    """Blendet die Konsole aus, solange das Start-Studio offen ist.

    Die Meldung steht VOR dem Ausblenden: sichtbar wird sie erst, wenn die
    Konsole zurückkommt — und dann erklärt sie, warum sie weg war.
    """
    if not state.config.console_hide_with_studio:
        return False
    print(info("Konsole ausgeblendet, solange das Studio offen ist — sie kommt "
               "zurück, sobald ein Konsolenwerkzeug sie braucht."))
    return hide_console()


def _check_studio(state) -> None:
    """Holt die Konsole zurück, wenn das Start-Studio ohne Beenden zugegangen ist.

    Ein abgestürztes Studio schickt kein „quit_program"; ohne diesen Blick
    liefe ein unsichtbarer Hauptprozess mit allen Hotkeys weiter, und der
    nächste Start fände sie belegt.
    """
    process = getattr(state, "studio_process", None)
    if process is None or process.poll() is None:
        return
    state.studio_process = None
    if not console_hidden():
        return
    show_console()
    print(warn("Das Studio ist zugegangen, ohne das Programm zu beenden — "
               "die Konsole ist wieder da."))
    print(f"     Neu öffnen mit {col('CTRL+ALT+B', 'yellow')}, "
          f"beenden mit {col('CTRL+ALT+Q', 'yellow')}.")


def _tui_is_start_surface(state) -> bool:
    """Die Option wählt eine Startoberfläche, nicht einen zweiten Fachkern.

    Im Studio-Modus bleibt derselbe Hauptprozess für Hotkeys und Laufzeit aktiv;
    Banner, Anleitung und Bereitschaftsmenü sind aber keine zweite Oberfläche im
    Hintergrund. Konsolenwerkzeuge bleiben als ausdrücklicher Rückfallweg nutzbar.
    """
    return not state.config.studio_open_on_start


def _tui_show_ready(state) -> None:
    """Der Abschluss des sichtbaren TUI-Starts, auch als Studio-Rückfall."""
    print(col("Bereit!", 'green') +
          f" Starte mit {col('CTRL+ALT+A', 'yellow')} um Punkte aufzunehmen.")
    print(f"        oder mit {col('CTRL+ALT+S', 'yellow')} eine Sequenz starten.")
    print_status(state)
    print()


def _platform_ready() -> bool:
    """Meldet fehlende Systemvoraussetzungen, bevor Daten verändert werden."""
    messages = environment_warnings()
    for message in messages:
        print(warn(message))
    if messages:
        print(err("Plattform nicht einsatzbereit; Start abgebrochen."))
        print()
        return False
    return True


def main() -> int:
    """Hauptfunktion."""
    # State initialisieren
    state = AutoClickerState()
    # Dasselbe Objekt, keine Kopie: `from .config import CONFIG` steht in
    # imaging und in mehreren Item-Editoren, und mit einer Kopie lasen die
    # dauerhaft den Stand vom Programmstart. Wer die Werte aendert, schreibt
    # deshalb HINEIN (config.apply_config) statt state.config auszutauschen.
    state.config = CONFIG
    # Logger-Meldungen sichtbar und im Stil des Programms. DEBUG nur, wenn eine der
    # Ausgabe-Stufen an ist - sonst blieben Diagnosen wie "Template passt nicht zur
    # Slot-Groesse" unsichtbar, obwohl genau danach gesucht wird.
    init_logging(state.config.debug_log or state.config.debug_detail)
    tui_start = _tui_is_start_surface(state)
    if tui_start:
        print_banner()
    if not _platform_ready():
        return 2

    # Ordner erstellen
    from autoclicker.persistence.transactions import recover_pending
    recover_pending(ensure_sequences_dir())
    init_directories()

    # Start-Durchgang: alle JSON-Dateien aufs aktuelle Format heben, BEVOR etwas
    # geladen wird - dann liest der Rest des Starts schon die aufgeraeumten Dateien.
    # Meldet nur, wenn es etwas zu melden gab (persistence/sweep.py).
    if state.config.migrate_on_start:
        sweep_on_start()

    # Sequenz, Punkte und Scans werden gemeinsam geladen, sobald der Nutzer eine
    # Sequenz auswählt. Ohne Besitzer gibt es bewusst keinen globalen Scan-Bestand.

    # Beim allerersten Start die volle Anleitung zeigen - da ist sie das Wichtigste
    # im Fenster. Danach reicht der Banner oben, alles Weitere liegt auf CTRL+ALT+O.
    first_start = _first_start()
    if tui_start and first_start:
        print()
        print_help()

    # Setup pruefen - meldet nur, wenn etwas nicht stimmt (Sequenzdateien bleiben
    # aussen vor, das waere beim Start eine Bremse; die volle Pruefung liegt auf
    # CTRL+ALT+P -> check).
    check_on_start(state)

    # Hotkeys registrieren
    if not register_hotkeys():
        print(warn("Nicht alle Hotkeys konnten registriert werden."))
        print()

    _report_llm(state)
    _report_ocr(state)

    if tui_start:
        _tui_show_ready(state)

    # Briefkasten leeren, bevor die Schleife anfängt zu lesen. Wer im Studio auf
    # „Starten" drückt, während gar kein Hauptprozess läuft, bekommt keine
    # Wirkung — und darf sie auch nicht bekommen, sobald einer startet. Die
    # Altersregel in mailbox.py fängt das meiste ab, aber nicht die letzten
    # Sekunden davor.
    discard_command()

    _start_remote()

    # Erst NACH dem Leeren des Briefkastens: der automatisch geoeffnete Editor
    # kann sehr schnell „Starten" senden. Stuende dieser Aufruf weiter oben,
    # wuerde `discard_command()` genau diesen ersten Auftrag wegwerfen.
    studio_open = _studio_opens_on_start(state)
    if not tui_start and not studio_open:
        _fall_back_to_console(state, first_start)
    if studio_open:
        _hide_console_for_studio(state)

    _event_loop(state)
    return 0


def _report_llm(state) -> None:
    """LLM-Verbindung prüfen, wenn eingeschaltet — ein Fehler dabei hält den Start nicht auf."""
    if not state.config.llm_enabled:
        return
    try:
        from autoclicker.llm_vision import start_warmup, test_connection
        provider = state.config.llm_provider
        ok, msg = test_connection(provider, state.config.llm_endpoint, state.config.llm_model)
        if ok:
            print(col(f"[LLM] {provider} verbunden: {msg}", 'green'))
            start_warmup(state.config)
        else:
            provider_name = "LM Studio" if provider == "lmstudio" else "Ollama"
            print(warn(f"[LLM] {provider_name} nicht erreichbar! {msg}"))
            print(warn(f"       Bitte {provider_name} starten für Boss-Erkennung."))
    except Exception:
        pass
    print()


def _report_ocr(state) -> None:
    """OCR-Status zeigen, wenn eingeschaltet."""
    if not state.config.ocr_enabled:
        return
    try:
        from autoclicker.ocr import is_available, get_status
        if is_available():
            print(col(f"[OCR] {get_status()}", 'green'))
        else:
            print(warn(f"[OCR] {get_status()}"))
    except Exception:
        pass
    print()


def _fall_back_to_console(state, first_start: bool) -> None:
    """Ein fehlgeschlagenes GUI darf keinen unsichtbaren, scheinbar toten
    Hauptprozess hinterlassen. In diesem Sonderfall wird die TUI sichtbar
    zur Startoberflaeche und nennt auch beim ersten Start die Anleitung."""
    print(warn("Studio konnte nicht geöffnet werden — starte in der Konsole."))
    print_banner()
    if first_start:
        print()
        print_help()
    _tui_show_ready(state)


def _hotkey_handlers() -> dict:
    """Hotkey-ID → Handler. CTRL+ALT+Q fehlt: Beenden verlässt die Schleife."""
    return {
        HOTKEY_RECORD: handle_record,
        HOTKEY_UNDO: handle_undo,
        HOTKEY_CLEAR: handle_clear,
        HOTKEY_RESET: handle_reset,
        HOTKEY_EDITOR: handle_editor,
        HOTKEY_ITEM_SCAN: handle_item_scan_editor,
        HOTKEY_LOAD: handle_load,
        HOTKEY_SHOW: handle_show,
        HOTKEY_TOGGLE: handle_toggle,
        HOTKEY_PAUSE: handle_pause,
        HOTKEY_SKIP: handle_skip,
        HOTKEY_SKIP_STEP: handle_skip_step,
        HOTKEY_RECLICK_KEEP: reclick_keep,
        HOTKEY_RECLICK_ADD: reclick_add,
        HOTKEY_RECLICK_REMOVE: reclick_remove,
        HOTKEY_SWITCH: handle_switch,
        HOTKEY_SCHEDULE: handle_schedule,
        HOTKEY_ANALYZE: handle_analyze,
        HOTKEY_FINISH: handle_finish,
        HOTKEY_IMPORT_EXPORT: handle_import_export,
        HOTKEY_RECORD_SEQ: handle_record_sequence,
        HOTKEY_RECORD_PAUSE: handle_record_pause,
        HOTKEY_RECORD_COLOR: handle_record_color,
        HOTKEY_RECORD_SCREENSHOT: handle_record_screenshot,
        HOTKEY_REC_PHASE: handle_rec_phase,
        HOTKEY_REC_REGION: handle_rec_region,
        HOTKEY_REC_WATCH: handle_rec_watch,
        HOTKEY_SEQUENCE_STUDIO: handle_sequence_studio,
        HOTKEY_STUDIO_SCANS: handle_studio_scans,
        HOTKEY_HELP: lambda _state: print_help(),
    }


# Ab dieser Dauer hat ein Handler „blockiert“ (ein Konsolen-Editor wartet auf
# Eingaben) — was sich in der Zeit angestaut hat, ist veraltet.
HOTKEY_BURST_SECONDS = 0.5


def _drop_burst(state, duration: float) -> bool:
    """Verwirft nach einem blockierenden Handler, was sich angestaut hat.

    True heisst: unter dem Verworfenen war „Beenden“, und es ist ausgeführt.

    **Nur nach einem Handler, der wirklich blockiert hat.** Hier wurde nach
    JEDEM Handler geleert: kamen „Hilfe“ und „Beenden“ zusammen an, lief nur die
    Hilfe, und der Prozess lief weiter; mit „Start/Stopp“ dahinter lief der
    Worker weiter. Gedacht war das Leeren für die Tastendrücke, die sich
    während eines Konsolen-Editors anstauen — ein schneller Handler hat keine.
    **Und Beenden geht nie verloren**: wer während eines Editors CTRL+ALT+Q
    drückt, meint es auch danach noch. Ein verworfener Start/Stopp bleibt
    verworfen — er ist ein Umschalter, und nach einem Editor wüsste niemand
    mehr, in welche Richtung.
    """
    if duration < HOTKEY_BURST_SECONDS:
        return False
    dropped = flush_hotkey_messages() or []
    if HOTKEY_QUIT in dropped:
        handle_quit(state)
        return True
    return False


def _event_loop(state) -> None:
    """Holt Hotkeys ab und im Leerlauf die Befehle aus dem Studio — bis zum Beenden."""
    hotkey_handlers = _hotkey_handlers()
    try:
        # Haupt-Event-Loop
        while not state.quit_event.is_set():
            _sync_escape(state)
            hk_id = poll_hotkey()
            if hk_id is None:
                _check_commands(state)
                time.sleep(0.01)
                continue
            if hk_id == HOTKEY_QUIT:
                handle_quit(state)
                break
            if hk_id in hotkey_handlers:
                began = time.monotonic()
                run_safely("Hotkey-Aktion", hotkey_handlers[hk_id], state)
                if _drop_burst(state, time.monotonic() - began):
                    break

    except KeyboardInterrupt:
        print(f"\n{col('[ABBRUCH]', 'red')} Programm wird beendet...")
        state.stop_event.set()
        state.quit_event.set()

    finally:
        unregister_hotkeys()
        print(f"\n{info('Hotkeys deregistriert.')}")
        time.sleep(0.2)
        print(info("Programm beendet."))


def _run() -> int:
    """`main()` — und eine ausgeblendete Konsole kommt zurück, wenn es schiefgeht.

    `start.bat` hält das Fenster bei einem Fehlercode mit `pause` offen, damit
    man die Meldung lesen kann. Ausgeblendet hielte es eine unsichtbare
    Eingabeaufforderung offen, und die Meldung sähe niemand.
    """
    try:
        code = main()
    except SystemExit as stop:
        if stop.code:
            show_console()
        raise
    except BaseException:
        show_console()
        raise
    if code:
        show_console()
    return code


if __name__ == "__main__":
    sys.exit(_run())
