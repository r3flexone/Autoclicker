"""Einstiegspunkt für das Sequenz-Studio (läuft als eigener Subprocess).

Aufruf:
    python -m autoclicker.sequence_studio "<Sequenz-Name>"
    python -m autoclicker.sequence_studio            # zuletzt geöffnete/gespeicherte
    python -m autoclicker.sequence_studio "" --scans # Reiter „Scans" vorgewählt

Eigener Prozess, damit der Fenster-Event-Loop nicht mit der Hotkey-Message-
Pump kollidiert. Liest/schreibt sequences/<name>/sequence.json direkt; danach im
Hauptprozess CTRL+ALT+L. Die Oberfläche ist eine Webseite
(`editors/sequence_studio/web/index.html`), die Verbindung `StudioBridge`.
"""

import json
import sys
from pathlib import Path
from typing import Optional

from .config import SEQUENCES_DIR, STUDIO_LAST_SEQUENCE_FILE
from .models import Sequence
from .persistence import (
    ensure_sequences_dir, free_sequence_name, list_available_sequences,
    load_sequence_file, sequence_file,
)
from .utils import sanitize_filename, atomic_write, compact_json, col

WINDOW_TITLE = "Sequenz-Studio"
INDEX = Path(__file__).parent / "editors" / "sequence_studio" / "web" / "index.html"
# Wunschgrösse in logischen Pixeln; auf einem kleineren Bildschirm wird es weniger.
WINDOW_SIZE = (1600, 1000)
# So viel vom Bildschirm darf das Fenster höchstens nehmen — der Rest bleibt
# für Taskleiste und Rand, damit Titelleiste und Fusszeile erreichbar sind.
WINDOW_SHARE = 0.9


def window_geometry(screen, scale: float = 1.0) -> dict:
    """Grösse und Lage des Fensters: mittig auf dem Hauptmonitor, nie grösser als er.

    **Die Lage wird ausdrücklich gesetzt.** pywebview verlangt ohne `x`/`y`
    „mittig“ von WinForms, setzt das aber erst, nachdem das Fenster schon
    existiert — und dann gilt es nicht mehr. Gemessen ging das Studio auf dem
    Hauptmonitor (3440×1440) bei (312, 312) auf: die Kaskaden-Ecke von Windows.

    `screen` kommt in Bildschirmpixeln (`get_screen_size()`), pywebview rechnet
    in logischen und multipliziert mit `scale` — deshalb wird erst geteilt.
    Ohne Bildschirm gibt es nur die Grösse, und Windows wählt die Lage.
    """
    width, height = WINDOW_SIZE
    try:
        logical_w, logical_h = screen[0] / scale, screen[1] / scale
    except (TypeError, IndexError, ZeroDivisionError):
        return {"width": width, "height": height}
    if logical_w <= 0 or logical_h <= 0:
        return {"width": width, "height": height}
    width = min(width, int(logical_w * WINDOW_SHARE))
    height = min(height, int(logical_h * WINDOW_SHARE))
    return {"x": int((logical_w - width) // 2), "y": int((logical_h - height) // 2),
            "width": width, "height": height}


def _start_geometry() -> dict:
    """Die Fensterlage für diesen Rechner; scheitert die Abfrage, nur die Grösse."""
    try:
        from . import winapi
        return window_geometry(winapi.get_screen_size(), winapi.get_screen_scale())
    except Exception:          # noqa: BLE001 - eine Fensterlage ist kein Startgrund
        return window_geometry(None)


def last_edited() -> "Path | None":
    """Die zuletzt geöffnete oder gespeicherte Sequenz, oder None.

    Der Studio-Merker trägt den Zeitpunkt des letzten Öffnens/Speicherns. Eine
    danach von einem anderen Programmteil gespeicherte sequence.json gewinnt
    trotzdem — entscheidend ist das jüngere der beiden Ereignisse.
    """
    available = list_available_sequences()
    newest, time_value = None, -1
    for _, path in available:
        try:
            m = path.stat().st_mtime_ns
        except OSError:
            continue
        if m > time_value:
            newest, time_value = path, m

    marker = Path(STUDIO_LAST_SEQUENCE_FILE)
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
        folder = str(data.get("folder") or "") if isinstance(data, dict) else ""
        remembered = next((path for _, path in available
                        if path.parent.name == folder), None)
        if remembered is not None and marker.stat().st_mtime_ns >= time_value:
            return remembered
    except (OSError, ValueError, TypeError):
        pass
    return newest


def remember_last_used(path) -> bool:
    """Merkt eine vorhandene Sequenz als zuletzt geöffnet/gespeichert."""
    path = Path(path)
    if not path.is_file():
        return False
    try:
        atomic_write(Path(STUDIO_LAST_SEQUENCE_FILE), compact_json({
            "folder": path.parent.name,
        }))
        return True
    except OSError:
        return False


def _resolve_sequence(name: str) -> tuple[Sequence, Path]:
    """Lädt die Sequenz mit gegebenem Namen, sonst die zuletzt verwendete.

    Eine neue Sequenz landet NIE auf einer vorhandenen Datei: der Name IN der
    Datei muss nicht der Dateiname sein, und ohne diese Regel lag eine leere
    Sequenz auf der vollen Datei. Ohne Namen kommt die zuletzt geöffnete oder
    gespeicherte — ein leeres Fenster ist fast nie das, was man wollte.
    """
    from .persistence.transactions import recover_pending
    recover_pending(ensure_sequences_dir())
    if name:
        for seq_name, path in list_available_sequences():
            if seq_name == name or path.parent.name == sanitize_filename(name):
                seq = load_sequence_file(path)
                if seq:
                    return seq, path
    else:
        last = last_edited()
        if last is not None:
            seq = load_sequence_file(last)
            if seq:
                return seq, last

    base = name or free_sequence_name("Neue Sequenz")
    path = sequence_file(base)
    if path.exists():
        seq = load_sequence_file(path)
        if seq:
            return seq, path
        # Datei da, aber nicht ladbar: kaputt ist nicht leer. Draufschreiben
        # hiesse, den einzigen Rest wegzuwerfen, den man noch reparieren kann.
        base = free_sequence_name(base)
        path = sequence_file(base)
    return Sequence(name=base), path


def _save_scans_on_close(bridge) -> Optional[Path]:
    """Speichert offene Scan-Änderungen vor dem Fensterschliessen — oder sichert sie.

    Gibt den Ordner der Sicherung zurück, wenn `scan_save()` nicht speichern
    durfte oder konnte, sonst None. Ob gespeichert wurde, sagt `_scan_dirty`,
    nicht die Art der Meldung: eine fremd geänderte Sequenz kommt als Warnung
    zurück, und hier stand dann „gespeichert", obwohl keine Scan-Datei
    geschrieben war.
    """
    if not getattr(bridge, "_scan_dirty", False):
        return None

    answer = bridge.scan_save()
    if not bridge._scan_dirty:
        print("\nUngespeicherte Scan-Aenderungen gespeichert.")
        return None

    print(f"\nScans nicht gespeichert: {_scan_refusal(answer)}")
    rescue = bridge.scan_rescue_write()
    _report_rescue(rescue)
    if rescue is None or rescue.folder is None or "sequence.json" in rescue.missing:
        # Ohne Sequenz in der Sicherung muss `rescue_write()` sie nachholen.
        return None
    return rescue.folder


def _report_rescue(rescue) -> None:
    """Sagt, was die Scan-Sicherung geschrieben hat — und was NICHT.

    Eine halbe Sicherung als „gesichert" zu melden hiesse, dass man sie
    zurückkopiert und den Rest erst später vermisst; als „gescheitert"
    gemeldet, sucht niemand den Ordner, in dem die andere Hälfte liegt.
    """
    if rescue is None or rescue.folder is None:
        print("  Auch die Sicherung nach backups/ ist gescheitert.")
        print("  Im Sequenzordner hat sie nichts geaendert.")
        return
    if not rescue.missing:
        print(f"  Stand aus dem Fenster gesichert: {rescue.folder}")
        print("  Zum Weiterarbeiten den Inhalt in den Ordner der Sequenz kopieren.")
        return
    print(f"  Sicherung UNVOLLSTAENDIG: {rescue.folder}")
    print(f"  Darin fehlt (dieser Stand aus dem Fenster ist verloren): "
          f"{', '.join(rescue.missing)}")
    print("  Im Sequenzordner hat die Sicherung nichts geaendert; wer den Inhalt "
          "zurueckkopiert, behaelt dort fuer die fehlenden Dateien den alten Stand.")


def _scan_refusal(answer) -> str:
    """Warum `scan_save()` nicht gespeichert hat, ohne Verweis auf einen Reiter.

    Die Meldungen der Brücke schicken einen in den Scans- bzw. Sequenz-Reiter;
    beim Schliessen gibt es beide nicht mehr.
    """
    answer = answer if isinstance(answer, dict) else {}
    status = answer.get("status") or {}
    if answer.get("foreign"):
        return "ein anderer Prozess hat die Scan-Dateien geaendert, sie bleiben so."
    if status.get("kind") != "err":
        # `scan_save()` warnt nur in einem Fall: die Sequenz ist fremd geändert.
        return "die Sequenz wurde ausserhalb geaendert."
    return status.get("text") or "unbekannter Fehler"


def _on_close(bridge, quit_with_window: bool = False) -> None:
    """Sichert ungespeicherte Sequenz- und Scan-Änderungen beim Schliessen."""
    # Zuerst die Klick-Runde: sie haengt im Hauptprozess an einem systemweiten
    # Maus-Hook, und ihre Bedienung steht nur in diesem Fenster. Bleibt sie
    # scharf, rechnet drueben jeder Klick des Nutzers gegen eine Punktliste, die
    # er nirgends mehr sieht. Verworfen, nicht uebernommen: wer zumacht, hat
    # nicht uebernommen.
    try:
        bridge.reclick_on_close()
    except Exception:
        pass
    # Die Scan-Sicherung enthält die Sequenz schon (`scan_rescue_write`); eine
    # zweite Kopie daneben liesse nur die Frage offen, welche gilt.
    if _save_scans_on_close(bridge) is not None:
        target = None
    else:
        target = bridge.rescue_write()
    if target is not None:
        print(f"\nUngespeicherte Aenderungen gesichert: {target}")
        print("  Zum Weiterarbeiten in den sequences/-Ordner kopieren.")
    if quit_with_window and not getattr(bridge, "_quit_sent", False):
        # Nur das automatisch gestartete Hauptfenster besitzt den Hauptprozess.
        # Ein per Hotkey zusätzlich geöffnetes Studio darf ihn beim Schliessen
        # nicht überraschend mitnehmen.
        from .mailbox import send_command
        bridge._quit_sent = True
        send_command("quit_program")


def main(argv: list[str]) -> int:
    # `--scans` waehlt nur den Reiter vor; ein leeres erstes Argument ist erlaubt.
    scans = "--scans" in argv[1:]
    quit_with_window = "--quit-with-window" in argv[1:]
    positions = [a for a in argv[1:] if not a.startswith("--")]
    seq_name = positions[0] if positions else ""

    try:
        import webview
    except ImportError:
        print("Das Sequenz-Studio braucht pywebview. Installieren mit:")
        print("    pip install pywebview")
        return 1

    if not INDEX.exists():
        print(f"Die Oberflaeche fehlt: {INDEX}")
        return 1

    seq, path = _resolve_sequence(seq_name)
    remember_last_used(path)

    from .editors.sequence_studio.bridge import StudioBridge
    bridge = StudioBridge(seq, path, SEQUENCES_DIR)
    if scans:
        bridge.start_view = "scans"

    # VOR dem ersten Fenster: sonst sortiert die Taskleiste es unter python.exe
    # ein. Die Titelleiste bekommt ihr Symbol weiter unten - zwei Mechanismen.
    try:
        from .winapi import set_app_id
        set_app_id()
    except Exception:          # noqa: BLE001 - eine Kennung ist kein Startgrund
        pass

    # Titel ohne Sequenznamen: der Name steht im Kopf der Oberflaeche, und
    # `set_window_icon()` findet das Fenster ueber den festen Titel.
    window = webview.create_window(
        WINDOW_TITLE,
        url=INDEX.as_uri(),
        js_api=bridge,
        background_color="#0C0F14",
        **_start_geometry(),
    )
    # Ohne den Haken geht die Rettungskopie verloren. (Bis pywebview 3.5 hiess das
    # Ereignis `window.closing`; requirements.txt holt die aktuelle Fassung.)
    window.events.closing += lambda: _on_close(bridge, quit_with_window)

    try:
        # gui=None: pywebview nimmt, was da ist (Windows: WebView2/EdgeChromium).
        webview.start(_after_start)
    except KeyboardInterrupt:
        # CTRL+C im Hauptprozess trifft diesen Subprozess mit (gleiche
        # Konsolengruppe); ohne den Zweig saehe das Zumachen wie ein Absturz aus.
        print(f"\n{col('[SEQUENZ-STUDIO]', 'cyan')} Abgebrochen.")
        return 0

    _closing_message(bridge)
    return 0


def _after_start() -> None:
    """Läuft, sobald die GUI-Schleife steht — das Fenster aber noch nicht.

    Deshalb die Frist: zum Zeitpunkt dieses Aufrufs existiert das Fenster nicht,
    und `set_window_icon()` fiele still auf `False` zurück.
    """
    try:
        from .winapi import set_window_icon
        set_window_icon(WINDOW_TITLE, waiting=15.0)
    except Exception:      # noqa: BLE001 - ein Symbol ist kein Startgrund
        pass


def _closing_message(bridge) -> None:
    """Sagt beim Zumachen, was passiert ist — und was jetzt noch zu tun ist.

    Landet in der Konsole des Hauptprozesses. Der Hinweis aufs Neuladen ist der
    Zweck und erscheint nur, wenn wirklich gespeichert wurde.
    """
    tag = col("[SEQUENZ-STUDIO]", "cyan")
    if getattr(bridge, "_saved", False):
        print(f"\n{tag} Geschlossen — '{bridge.board.name}' gespeichert.")
        print(f"     Im Hauptprozess mit {col('CTRL+ALT+L', 'yellow')} neu laden.")
    else:
        print(f"\n{tag} Geschlossen — nichts gespeichert.")


if __name__ == "__main__":
    sys.exit(main(sys.argv))
