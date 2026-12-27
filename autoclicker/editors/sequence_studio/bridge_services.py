"""Datei-, Lauf- und Konfigurationsdienste der Studio-Brücke."""

import time
from pathlib import Path
from typing import Optional

from ...models import GATE_COMMANDS, LoopPhase, Sequence
from ...persistence import (
    find_sequence_path,
    free_sequence_name,
    list_available_sequences,
    load_sequence_file,
    save_sequence_file,
)
from ...utils import sanitize_filename, unique_name
from .bridge_contract import (
    _same_value,
    _mtime,
    put_repo_on_path,
    scan_warnings,
)
from .model import (
    BLOCK_COLORS,
    BLOCK_LABELS,
    PHASE_KIND_NAMES,
    PHASE_LOG_NAMES,
    board_to_sequence,
    hex_color,
    ink_color,
    palette_from_sequence,
    palette_to_points,
    sequence_to_board,
)


class BridgeServicesMixin:
    """Kapselt Persistenz, Laufsteuerung und Konfiguration."""

    # Kennzahlen je Sequenzdatei, gemerkt am Dateistand (Groesse + mtime). Die
    # Uebersicht wird bei jedem Oeffnen des Reiters neu gezeichnet und lud dafuer
    # jede Sequenz vollstaendig — samt Migration, Punkt-Aufloesung und den
    # Warnzeilen, die `load_sequence_file` dabei auf die Konsole schreibt. Mit
    # zwanzig Sequenzen ist das bei jedem Klick auf „Sequenzen" ein halbes
    # Dutzend Dateiparser fuer Zahlen, die sich seit dem letzten Mal nicht
    # geaendert haben. Was vom Stand der Datei abhaengt, steht im Cache; was
    # von der Sitzung abhaengt (`open`, `last_run`, `scope`), wird je Aufruf gerechnet.
    _sequence_facts_cache: dict = {}

    def _sequence_facts(self, path: Path, stamp) -> Optional[dict]:
        """Was in einer Sequenzdatei steht — aus dem Cache, wenn sie sich nicht geaendert hat."""
        key = str(path)
        cached = self._sequence_facts_cache.get(key)
        if cached is not None and cached[0] == stamp:
            return cached[1]
        seq = load_sequence_file(path)
        facts = None if seq is None else {
            "name": seq.name,
            "description": seq.description,
            "cycles": seq.total_cycles,
            "init": len(seq.init_steps),
            "end": len(seq.end_steps),
            "phases": [{"name": lp.name, "steps": len(lp.steps),
                        "repeat": lp.repeat,
                        "start": lp.scheduled_start or ""}
                       for lp in seq.loop_phases],
            "steps": seq.total_steps(),
            "warnings": scan_warnings(sequence_to_board(seq)),
        }
        self._sequence_facts_cache[key] = (stamp, facts)
        return facts

    def studio_preferences(self, data: Optional[dict] = None) -> dict:
        """Ansicht und persönliche Zuordnungen getrennt von den exportierbaren Sequenzen."""
        import json
        from ...utils import atomic_write

        path = Path(self.sequences_dir) / ".studio-view.json"
        keys = {"favorites", "folders", "links", "scale", "compact", "home", "expert", "collapsed",
                "layout", "positions", "reports", "board", "left", "legend"}
        try:
            if data is not None:
                if not isinstance(data, dict):
                    return {"error": "Unbekannte Ansicht."}
                values = {k: data[k] for k in keys if k in data}
                atomic_write(path, json.dumps(values, ensure_ascii=False, allow_nan=False))
                return {"ok": True}
            if path.is_file():
                values = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(values, dict):
                    return {k: values[k] for k in keys if k in values}
        except (ValueError, OSError) as exc:
            return {"error": f"Studio-Einstellungen nicht verfügbar. {exc}"}
        return {}

    def sequence_list(self, data: Optional[dict] = None) -> list[dict]:
        """Kennzahlen aller gespeicherten Sequenzen für die Übersicht.

        Keine Momentaufnahme — deshalb über `ask()` zu holen, sonst zerschösse die
        Antwort den Editor-Zustand. Über `load_sequence_file()`, damit die
        Punkt-Auflösung mitläuft. Nur Kennzahlen, keine Schritte.
        """
        out: list[dict] = []
        sequences_root = Path(self.sequences_dir)
        files = sorted(
            (folder / "sequence.json" for folder in sequences_root.iterdir()
             if folder.is_dir() and (folder / "sequence.json").exists()),
            key=lambda path: path.parent.name,
        ) if sequences_root.exists() else []
        for path in files:
            saved_name = path.parent.name
            try:
                st = path.stat()
                changed, stamp = st.st_mtime, (st.st_mtime_ns, st.st_size)
            except OSError:
                changed, stamp = 0.0, None
            facts = self._sequence_facts(path, stamp)
            if facts is None:
                # Auch die defekte bekommt ihren Umfang: sie ist der haeufigste
                # Grund, ueberhaupt loeschen zu wollen — und dann will man
                # wissen, was am Ordner sonst noch haengt.
                out.append({"name": saved_name, "file": str(path), "broken": True,
                             "changed": changed, "open": path == self.filepath,
                             "scope": self._sequence_extent(path.parent)})
                continue
            out.append({
                **facts,
                "file": str(path),
                "broken": False,
                "changed": changed,
                "open": path == self.filepath,
                "scope": self._sequence_extent(path.parent),
                "last_run": self._last_run(facts["name"]),
            })
        return out

    # Letzter Lauf je Sequenz, gemerkt am Log-Pfad und dessen Aenderungszeit:
    # die Uebersicht wird bei jedem Oeffnen neu gezeichnet, und ein Log kann
    # eine halbe Nacht lang sein.
    _last_run_cache: dict = {}

    def _last_run(self, name: str) -> Optional[dict]:
        """Was der letzte Lauf dieser Sequenz hinterlassen hat — aus `logs/`.

        Die Dateien heissen `<stamp>_<sanitize(name)>.csv`; genommen wird die
        neueste mit diesem Ende, gerechnet mit `evaluate()` aus dem Werkzeug
        (dieselbe Zahl wie im Bericht). Ohne Log, ohne Werkzeug oder ohne
        Session-Log-Ordner gibt es `None` — die Karte lässt die Zeile dann weg,
        statt „nie gelaufen" zu behaupten.
        """
        folder = self._report_folder()
        if folder is None:
            return None
        suffix = f"_{sanitize_filename(name)}.csv"
        candidates = [p for p in self._report_all_files(folder) if p.name.endswith(suffix)]
        if not candidates:
            return None
        path = candidates[-1]
        try:
            stamp = path.stat().st_mtime
        except OSError:
            return None
        key = str(path)
        cached = self._last_run_cache.get(key)
        if cached and cached[0] == stamp:
            return cached[1]
        out = self._last_run_evaluate(path, stamp)
        if out is not None:
            self._last_run_cache[key] = (stamp, out)
        return out

    def _last_run_evaluate(self, path, stamp: float) -> Optional[dict]:
        """Die Kennzahlen einer Log-Datei — None, wenn das Werkzeug fehlt oder nichts liefert."""
        evaluate, _ = self._report_tool()
        if evaluate is None:
            return None
        try:
            raw = evaluate([path])
        except Exception:                                        # noqa: BLE001
            return None
        session = (raw.get("sessions") or [None])[0]
        if not session:
            return None
        from datetime import datetime
        try:
            begin = datetime.strptime(session["begin"][:19], "%Y-%m-%d %H:%M:%S").timestamp()
        except (ValueError, KeyError):
            begin = stamp
        return {"begin": begin, "duration": session["duration"],
                "clicks": session["clicks"], "timeouts": session["timeouts"],
                "file": path.name}

    def sequence_duplicate(self, data: Optional[dict] = None) -> dict:
        """Kopiert einen Sequenzordner — samt Scans, Vorlagen und Bildern.

        Der Fall ist „dasselbe Spiel in einem zweiten Fenster": bis hierher
        baute man die Sequenz nach oder ging über Export → Import. Die Punkte
        sind sequenzlokal, es gibt nichts umzuhängen; nur der Name in der
        Datei wird neu gesetzt (`unique_name`, wie überall bei Kollisionen).
        Kein Momentaufnahme-Befehl: die Übersicht liest danach neu.
        """
        import json as _json
        import shutil
        from ...utils import atomic_write

        name = str((data or {}).get("name") or "").strip()
        folder = self._sequence_folder(name) if name else None
        if folder is None or not (folder / "sequence.json").exists():
            return {"ok": False, "message": f"'{name}' gibt es nicht (mehr)."}
        taken = {n for n, _ in list_available_sequences()}
        taken |= {p.name for p in Path(self.sequences_dir).iterdir()} \
            if Path(self.sequences_dir).exists() else set()
        new_name = unique_name(name, taken)
        target = Path(self.sequences_dir) / sanitize_filename(new_name)
        if target.exists():
            return {"ok": False, "message": f"Ordner '{target.name}' gibt es schon."}
        try:
            shutil.copytree(folder, target)
            path = target / "sequence.json"
            raw = _json.loads(path.read_text(encoding="utf-8"))
            raw["name"] = new_name
            atomic_write(path, _json.dumps(raw, ensure_ascii=False, indent=1))
        except (OSError, ValueError, shutil.Error) as error:
            shutil.rmtree(target, ignore_errors=True)
            return {"ok": False, "message": f"Konnte nicht kopieren: {error}"}
        return {"ok": True, "message": f"'{name}' kopiert nach '{new_name}'.",
                "name": new_name}

    # Was in einem Sequenzordner ausser der sequence.json noch liegt. Reihenfolge
    # = Anzeige; der Schluessel ist der Unterordner.
    #
    # **Einzahl und Mehrzahl stehen beide da.** Die Ansicht haengte erst ein "n"
    # an, und das ergab "2x Item-Scann" und "3x gemerkter Bildschirmn" - bei drei
    # von fuenf Woertern falsch. Deutsche Mehrzahl ist keine Regel, die man in
    # einer Zeile JavaScript trifft; sie gehoert zu den Daten.
    _EXTENT = (("item_scans", "Item-Scan", "Item-Scans"),
               ("boss_scans", "Boss-Scan", "Boss-Scans"),
               ("icon_scans", "Icon-Scan", "Icon-Scans"),
               ("templates", "Vorlage", "Vorlagen"),
               ("bilder", "gemerkter Bildschirm", "gemerkte Bildschirme"))

    @classmethod
    def _sequence_extent(cls, folder: Path) -> list[dict]:
        """Was am Sequenzordner haengt — fuer die Rueckfrage vor dem Loeschen.

        Eine Sequenz ist eine **Besitzeinheit**: Scans, Vorlagen und gemerkte
        Bildschirme liegen in ihrem Ordner und gehen mit ihr. Wer das nicht
        vorher liest, loescht einen Nachmittag Arbeit an Item-Vorlagen mit, weil
        er „nur die Sequenz" wegraeumen wollte.
        """
        out = []
        for below, one_item, many in cls._EXTENT:
            try:
                n = sum(1 for p in (folder / below).iterdir() if p.is_file())
            except OSError:
                n = 0
            if n:
                out.append({"kind": below, "word": one_item if n == 1 else many,
                             "count": n})
        return out

    def _sequence_folder(self, name: str) -> Optional[Path]:
        """Ordner einer Sequenz zu ihrem ANGEZEIGTEN Namen — oder `None`.

        **Der Ordner heisst nicht wie die Sequenz.** `sequence_file()` legt ihn
        unter `sanitize_filename(name)` an: aus „Raid" wird `sequences/raid`,
        aus „Mein Lauf" wird `mein_lauf`. Wer den angezeigten Namen an den Pfad
        haengt, greift deshalb ins Leere — und im schlimmeren Fall daneben:
        liegt zufaellig ein Ordner `sequences/Raid`, wanderte der nach
        `backups/`, waehrend die echte Sequenz stehenblieb und das Loeschen
        „hat geklappt" meldete.

        Gesucht wird deshalb wie beim Laden ueber `list_available_sequences()`
        — der Name steht IN der Datei, nicht am Ordner. Eine defekte Datei
        steht dort nicht, und genau die will man am haeufigsten loeschen;
        `sequence_list()` meldet sie unter ihrem Ordnernamen, also ist der der
        zweite Weg.

        Nebenbei schliesst das den Pfad: `name` kommt aus dem Fenster, und ein
        `..` darin fuehrte beim blossen Zusammenhaengen aus `sequences/`
        heraus. Was hier nicht als Eintrag dasteht, gibt es nicht.
        """
        for entry, path in list_available_sequences():
            if entry == name:
                return Path(path).parent
        sequences_root = Path(self.sequences_dir)
        if sequences_root.is_dir():
            for folder in sequences_root.iterdir():
                if folder.is_dir() and folder.name == name:
                    return folder
        return None

    def sequence_delete(self, data: Optional[dict] = None) -> dict:
        """Raeumt einen Sequenzordner weg — nach `backups/`, nicht ins Nichts.

        Geloescht wird der ganze Ordner, denn genau so ist eine Sequenz
        aufgebaut: Punkte stehen in ihrer `sequence.json`, Scans, Vorlagen und
        gemerkte Bildschirme daneben. Nur die JSON zu entfernen liesse einen
        Ordner voller Vorlagen zurueck, den nie wieder jemand ansieht.

        **Verschoben statt entfernt.** „Nie Daten verlieren" ist die Regel des
        Start-Durchgangs, und sie gilt hier erst recht: der Ordner landet unter
        `backups/sequences/<ordner>/` — gespiegelte Struktur, also unter dem
        ORDNERnamen — und laesst sich von Hand zurueckschieben. Ein
        vorhandener Stand dort wird nicht ueberschrieben, sondern bekommt einen
        Zeitstempel — die aelteste Sicherung bleibt die aelteste.

        Zwei Absagen, und beide haben denselben Grund: hinterher stimmte sonst
        etwas nicht mehr, das niemand mehr nachvollziehen kann.

        * **Die offene Sequenz nicht.** Der Editor haelt sie im Speicher; der
          naechste Druck auf Speichern legte den Ordner einfach wieder an, und
          das Loeschen sah aus, als haette es nicht gewirkt.
        * **Nicht waehrend eines Laufs.** Der Worker liest waehrenddessen
          Vorlagen und Scan-Dateien aus genau diesem Ordner.
        """
        import shutil
        from datetime import datetime
        from ...persistence.paths import BACKUPS_DIR

        name = str((data or {}).get("name") or "").strip()
        if not name:
            return {"ok": False, "message": "Keine Sequenz genannt."}
        folder = self._sequence_folder(name)
        if folder is None or not folder.is_dir():
            return {"ok": False, "message": f"'{name}' gibt es nicht (mehr)."}
        if folder.resolve() == self.filepath.parent.resolve() or any(
                t.filepath.parent.resolve() == folder.resolve() for t in self._tabs.values()):
            return {"ok": False, "message": (
                f"'{name}' ist gerade geöffnet. Erst eine andere laden — sonst "
                "legt der nächste Druck auf Speichern den Ordner wieder an.")}
        if self._running():
            return {"ok": False, "message": (
                "Eine Sequenz läuft — der Worker liest gerade aus diesen Ordnern.")}

        # Gespiegelte Struktur, wie bei `backup_path()` im Start-Durchgang:
        # `sequences/raid` -> `backups/sequences/raid`. Der ORDNERname, nicht
        # der angezeigte — sonst laege die Sicherung unter einem Pfad, den es so
        # nie gab, und Zurueckschieben waere kein blosses Verschieben mehr.
        target = Path(BACKUPS_DIR) / "sequences" / folder.name
        if target.exists():
            target = target.with_name(f"{folder.name}_{datetime.now():%Y%m%d_%H%M%S}")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(folder), str(target))
        except (OSError, shutil.Error) as error:
            return {"ok": False, "message": f"Konnte nicht wegräumen: {error}"}
        return {"ok": True, "message": f"„{name}“ liegt im Papierkorb, unten auf dieser Seite."}

    def run_status(self, data: Optional[dict] = None) -> dict:
        """Was gerade läuft — gelesen aus der Statusdatei des Hauptprozesses.

        Der zweite `ask()`-Kanal, und nie ein Fehler: dass nichts läuft, ist der
        Normalfall. Die Datei ist der gemeinsame Nenner zwischen beiden Prozessen.
        """
        import json
        from ...config import RUN_STATUS_FILE
        try:
            with open(RUN_STATUS_FILE, "r", encoding="utf-8") as f:
                state_value = json.load(f)
        except (OSError, ValueError):
            return {"active": False}
        if not isinstance(state_value, dict):
            return {"active": False}
        self._last_scan_images(state_value.get("last_scan"))
        self._name_phases(state_value)
        # Ein abgeschlossener Lauf (`end`) darf beliebig alt sein — er IST
        # Vergangenheit. Die Altersregel gilt nur für einen, der sich noch für
        # laufend hält.
        if not state_value.get("active"):
            return state_value if (state_value.get("end") or state_value.get("countdown")) else {"active": False}
        # Älter als 5 s heisst: der Schreiber lebt nicht mehr. Ein abgestürzter
        # Lauf soll nicht ewig als „läuft" in der Oberfläche stehen — der Worker
        # schreibt spätestens alle 200 ms, und selbst ein Schritt, der auf eine
        # Farbe wartet, geht durch `execute_step`.
        if time.time() - float(state_value.get("stamp") or 0) > 5:
            return {"active": False, "orphaned": True}
        # Typ → Farbe und Marke: die Laufzeit schreibt nur den Schlüssel, weil
        # `runtime/` die Ansicht nicht kennen darf. Übersetzt wird hier, damit
        # der laufende Block dieselbe Farbe trägt wie seine Karte im Board — die
        # Farbe ist die Legende, und sie muss in beiden Ansichten dieselbe sein.
        type_value = state_value.get("block_set_type")
        if type_value in BLOCK_COLORS:
            state_value["block_color"] = hex_color(BLOCK_COLORS[type_value])
            state_value["block_ink"] = ink_color(BLOCK_COLORS[type_value])
            state_value["block_badge"] = BLOCK_LABELS[type_value]
        state_value["own"] = self._own_run(state_value.get("start"))
        return state_value

    @staticmethod
    def _name_phases(state_value: dict) -> None:
        """START und ABSCHLUSS heissen im Live-Run wie im Editor, nicht INIT und END."""
        for phase in state_value.get("phases") or []:
            if isinstance(phase, dict) and phase.get("kind") in PHASE_LOG_NAMES:
                phase["name"] = PHASE_KIND_NAMES[phase["kind"]]
        started = str(state_value.get("started_from") or "")
        for kind, name in PHASE_LOG_NAMES.items():
            if started.startswith(name + " "):
                state_value["started_from"] = PHASE_KIND_NAMES[kind] + started[len(name):]

    # Wann dieses Fenster zuletzt einen Start abgeschickt hat (time.time()).
    _start_sent: Optional[float] = None

    def _own_run(self, start) -> bool:
        """Hat DIESES Fenster den Lauf gestartet?

        Danach richtet sich, ob die Seite in den Live-Run springt. Nach
        „Starten“ im Studio ist der Wechsel die passende Rückmeldung; ein Lauf
        aus einem Zeitplan, dem Fernstart oder per Hotkey riss einen dagegen
        mitten aus der Eingabe. Eigen heisst: der Lauf begann, nachdem der
        Befehl abging, und solange der Briefkasten ihn noch ausführt
        (`MAX_AGE`) — ein älterer Befehl wird drüben verworfen, ein späterer
        Lauf kann also nicht von ihm stammen.
        """
        from ...mailbox import MAX_AGE
        if self._start_sent is None:
            return False
        try:
            begun = float(start)
        except (TypeError, ValueError):
            return False
        # Eine Sekunde Spiel für die Uhr: beide Seiten lesen time.time().
        return self._start_sent - 1.0 <= begun <= self._start_sent + MAX_AGE

    # Vorlagenbilder des letzten Scans: Pfad → (mtime, data:-URL). Der Laufstatus
    # wird zweimal pro Sekunde gelesen; ohne das hiesse jede Abfrage, alle
    # Vorlagen neu von Platte zu holen und zu kodieren.
    _last_scan_cache: dict = {}

    def _last_scan_images(self, last_scan) -> None:
        """Hängt an jedes Item des letzten Scans sein Vorlagenbild (`image`).

        Der Laufstatus trägt nur Ordner und Dateinamen — ein Bild dort wären
        Kilobytes in einer Datei, die fünfmal pro Sekunde geschrieben wird.
        Vom Dateinamen zählt nur der Name selbst: er kommt aus einer Datei,
        und ein `..` darin soll nirgendwohin führen.
        """
        if not isinstance(last_scan, dict):
            return
        picture = last_scan.get("picture")
        if isinstance(picture, dict):
            from ...config import LAST_SCAN_IMAGE_FILE
            url = self._cached_png(Path(LAST_SCAN_IMAGE_FILE))
            if url:
                picture["image"] = url
        folder = Path(str(last_scan.get("templates") or ""))
        for entry in last_scan.get("items") or []:
            if not isinstance(entry, dict) or not entry.get("template") \
                    or not str(last_scan.get("templates") or ""):
                continue
            url = self._cached_png(folder / Path(str(entry["template"])).name)
            if url:
                entry["image"] = url

    def _cached_png(self, path: Path) -> str:
        """Eine PNG-Datei als data:-URL, gemerkt am mtime — oder ""."""
        import base64
        try:
            stamp = path.stat().st_mtime
        except OSError:
            return ""
        cached = self._last_scan_cache.get(str(path))
        if not cached or cached[0] != stamp:
            try:
                raw = path.read_bytes()
            except OSError:
                return ""
            cached = (stamp, "data:image/png;base64," + base64.b64encode(raw).decode("ascii"))
            self._last_scan_cache[str(path)] = cached
        return cached[1]

    # Was das Studio dem Hauptprozess sagen darf. Die Gegenstelle ist `COMMANDS`
    # in handlers.py — ein Test hält beide Listen gegeneinander, denn laufen sie
    # auseinander, tut ein Knopf einfach nichts und niemand merkt es.
    RUN_COMMANDS = ("start", "start_manual", "stop", "pause", "skip", "skip_step", "finish",
                    "manual", "manual_action", "schedule")
    # Alles, was das Studio dem Hauptprozess sagen darf. „zeigen" steuert keinen
    # Lauf, geht aber denselben Weg — der Test haelt DIESE Liste gegen `COMMANDS`.
    # „nachklick" ist der Werkzeuge-Reiter: die Klick-Runde braucht einen
    # systemweiten Maus-Hook und muss deshalb drueben laufen.
    ALL_COMMANDS = RUN_COMMANDS + ("show", "config", "data_reload", "recording",
                                   "recording_stop",
                                   "quit_program",
                                   "reclick", "reclick_stop", "reclick_edit",
                                   "reclick_apply", "reclick_discard",
                                   "block_test", "start_from",
                                   "record_from")

    def recording_start(self, data: Optional[dict] = None) -> dict:
        """Startet eine neue Sequenz-Aufnahme im Hauptprozess.

        Das Studio kann den systemweiten Maus- und Tastatur-Hook nicht selbst
        installieren. Wie Start/Pause und die Klick-Runde legt es deshalb einen
        begrenzten Befehl in den gemeinsamen Briefkasten. Alle Angaben gehen mit,
        damit der Abschluss nicht unsichtbar in der Konsole auf Eingaben wartet.
        """
        from ...mailbox import send_command
        data = data or {}
        name = " ".join(str(data.get("name") or "").split())
        if not name:
            return {"ok": False, "message": "Bitte zuerst einen Namen eingeben."}
        # **Der Name geht so mit, wie er getippt wurde.** Hier wurde der
        # bereinigte (`sanitize_filename`) verschickt, und der ist für den
        # ORDNER gedacht: aus „Abrechnung mit den Göttern" wurde der Anzeigename
        # `abrechnung_mit_den_göttern`. Den Ordner leitet `sequence_file()` beim
        # Speichern ohnehin selbst ab.
        target = Path(self.sequences_dir) / sanitize_filename(name) / "sequence.json"
        if target.exists():
            return {"ok": False, "message": f"'{name}' gibt es bereits."}
        try:
            cycles = max(0, int(data.get("cycles") or 0))
        except (TypeError, ValueError):
            return {"ok": False, "message": "Zyklen müssen eine ganze Zahl sein."}
        # Die drei Zeilen der vorigen Aufnahme sollen beim neuen Start nicht
        # noch für einen Augenblick als neue Ereignisse aufblitzen.
        from ...config import RECORD_STATUS_FILE
        try:
            Path(RECORD_STATUS_FILE).unlink(missing_ok=True)
        except OSError:
            pass
        if not send_command("recording", name=name, cycles=cycles,
                     description=str(data.get("description") or "").strip()):
            return {"ok": False, "message": "Aufnahme konnte nicht gestartet werden."}
        return {"ok": True, "name": name,
                "message": "Aufnahme startet — jetzt ins Spiel wechseln."}

    def recording_stop(self, data: Optional[dict] = None) -> dict:
        """Beendet die Aufnahme; der Hauptprozess baut und speichert die Blöcke."""
        from ...mailbox import send_command
        if not send_command("recording_stop"):
            return {"ok": False, "message": "Stopp konnte nicht gesendet werden."}
        return {"ok": True, "message": "Aufnahme wird beendet und gespeichert."}

    def recording_status(self, data: Optional[dict] = None) -> dict:
        """Die rollende Live-Ausgabe der Aufnahme — höchstens drei Zeilen."""
        import json
        from ...config import RECORD_STATUS_FILE
        try:
            with open(RECORD_STATUS_FILE, "r", encoding="utf-8") as f:
                status = json.load(f)
        except (OSError, ValueError):
            return {"active": False, "busy": False, "paused": False, "count": 0,
                    "events": []}
        return status if isinstance(status, dict) else {
            "active": False, "busy": False, "paused": False, "count": 0, "events": []}

    def run_command(self, data: dict) -> dict:
        """Start, Pause oder Stopp — als Auftrag an den Hauptprozess.

        Dieses Fenster sieht weder `AutoClickerState` noch `stop_event`; es legt einen
        Befehl ab, den der Hauptprozess in seiner Hotkey-Schleife abholt.

        Vor dem Start wird gespeichert — der Hauptprozess lädt die Datei, und ein
        Start-Knopf, der eine ältere Fassung startet als die angezeigte, wäre
        schlimmer als keiner.
        """
        from ...mailbox import send_command
        command = (data or {}).get("command") or ""
        if command not in self.RUN_COMMANDS:
            return self._report(f"Unbekannter Lauf-Befehl '{command}'.", "err")
        arguments, refusal = self._run_arguments(command, data or {})
        if refusal is not None:
            return refusal

        if not send_command(command, **arguments):
            return self._report("Befehl konnte nicht abgelegt werden.", "err")
        if command in ("start", "start_manual"):
            # Ein Zeitplan zählt nicht: er startet Stunden später, und dann
            # gilt dasselbe wie für jeden Start, den man nicht gerade gedrückt hat.
            self._start_sent = time.time()
        # „wird“: ob drüben wirklich etwas anläuft, sagt erst der Laufstatus —
        # oder die Absage (`command_answer`).
        text = {"start": f"„{self.board.name}“ wird gestartet.",
                "start_manual": f"„{self.board.name}“ wird im Schrittmodus gestartet.",
                "stop": "Stopp geschickt.",
                "pause": "Pause umgeschaltet.",
                "skip": "Aktuelle Wartezeit wird übersprungen.",
                "skip_step": "Aktueller Block wird vollständig übersprungen.",
                "finish": "Zyklus wird sauber abgeschlossen.",
                "manual": "Manueller Modus umgeschaltet.",
                "manual_action": "Entscheidung geschickt.",
                "schedule": f"Start für „{self.board.name}“ wird geplant."}[command]
        return self._report(text, "info")

    def _prepare_execution(self, steps) -> Optional[dict]:
        """Der Hauptprozess lädt von Platte. Der geprüfte Stand muss noch derselbe sein."""
        if self._scan_dirty:
            return self._report("Zuerst die Scans speichern.", "warn")
        if gap := self._stops_start(steps):
            return self._report(gap, "warn")
        if self._dirty:
            answer = self.save()
            # Auch eine offene Rückfrage zum Überschreiben verhindert den Start.
            if self._dirty:
                return answer
        if not self.filepath.is_file():
            return self._report("Erst speichern — die Datei gibt es noch nicht.", "warn")
        if self._changed_externally(self.filepath):
            return self._report("Sequenz wurde ausserhalb geändert. Bitte zuerst neu laden.", "warn")
        return None

    def _run_arguments(self, command: str, data: dict) -> tuple[dict, Optional[dict]]:
        """Was ein Lauf-Befehl mitbekommt — oder die Antwort, warum er nicht geht."""
        arguments: dict = {}
        if command in ("start", "start_manual", "schedule"):
            steps = [s for lane in self.board.lanes for s in lane.steps]
            if not steps:
                return arguments, self._report("Noch keine Blöcke zum Starten.", "warn")
            refusal = self._prepare_execution(steps)
            if refusal is not None:
                return arguments, refusal
            arguments = {"file": str(self.filepath), "sequence": self.board.name}
        if command == "schedule":
            time_value = str(data.get("time") or "").strip()
            if not time_value:
                return arguments, self._report("Bitte eine Startzeit eingeben.", "warn")
            arguments["time"] = time_value
        if command == "manual_action":
            action = str(data.get("action") or "")
            # Gegen die EINE Liste, nicht gegen eine getippte Kopie: hier
            # standen vier der fuenf Entscheidungen, und „ab hier schrittweise"
            # (`step`) kam als „Unbekannte manuelle Aktion" zurueck — die Tafel
            # im Live-Run hatte eine Kachel, die nichts tat.
            if action not in GATE_COMMANDS:
                return arguments, self._report("Unbekannte manuelle Aktion.", "err")
            arguments["action"] = action
        return arguments, None

    def point_show(self, data: Optional[dict] = None) -> dict:
        """Setzt die Maus im Hauptprozess auf die Stelle des gewählten Blocks.

        „Sitzt der Punkt da, wo ich denke?" beantwortet ein Mauszeiger im Spiel, kein
        Zahlenpaar. Messen kann nur der Hauptprozess — die Auswertung steht deshalb
        in dessen Konsole.
        """
        lane, row, step = self._single()
        if step is None:
            return self.snapshot()
        # Ein Block hat bis zu drei Stellen, und die Frage „sitzt das noch?"
        # stellt sich bei allen dreien: der Klick, der Prüf-Pixel des Triggers
        # und der ELSE-Klick. Welche gemeint ist, sagt der Aufrufer.
        which = (data or {}).get("which") or "click"
        source = {
            "trigger": lambda: step.wait_condition,
            "verify": lambda: step.verify_condition,
            "else": lambda: step.else_config,
        }.get(which)
        point = self._point(source().point_id if source and source() else step.point_id)
        if point is None:
            return self._report("Diese Stelle hat keinen Punkt zum Zeigen.", "warn")

        from ...mailbox import send_command
        if not send_command("show", x=point.x, y=point.y, point=point.id,
                     name=point.name or "", color=list(point.color) if point.color else None):
            return self._report("Befehl konnte nicht abgelegt werden.", "err")
        return self._report(f"Maus zu #{point.id} ({point.x},{point.y}) — im Spiel nachsehen.")

    def _selected_position(self, command: str) -> Optional[dict]:
        """Datei und Position des einen gewählten Blocks — nach dem Speichern.

        Gesendet werden nur Datei und Position, nicht ein frei konstruierter
        Schritt: der Hauptprozess lädt dadurch dieselbe gespeicherte Fassung,
        die auch ein echter Lauf verwenden würde. `None` heisst „keine
        eindeutige Auswahl"; ein Dict mit `snapshot` heisst „nicht geschrieben"
        (Fehler oder Rückfrage, s. `run_command`).
        """
        lane, row, step = self._single()
        if step is None or lane is None or row is None:
            return None
        steps = [step] if command == "block_test" else []
        if command == "start_from":
            lanes = self.board.lanes[self.board.position(lane):]
            steps = lane.steps[row:] + [s for other in lanes[1:] for s in other.steps]
        refusal = self._prepare_execution(steps)
        if refusal is not None:
            return {"snapshot": refusal}
        loop_index = ([ln for ln in self.board.lanes if ln.kind == "loop"].index(lane)
                      if lane.kind == "loop" else -1)
        return {"file": str(self.filepath), "phase": lane.kind,
                "phase_index": loop_index, "block": int(row)}

    def block_test(self, data: Optional[dict] = None) -> dict:
        """Führt den gewählten Block einmal im Hauptprozess aus."""
        position = self._selected_position("block_test")
        if position is None:
            return self._report("Bitte genau einen Block wählen.", "warn")
        if "snapshot" in position:
            return position["snapshot"]
        from ...mailbox import send_command
        if not send_command("block_test", **position):
            return self._report("Block-Test konnte nicht gesendet werden.", "err")
        return self._report("Block-Test geschickt — echter Klick/Tastendruck möglich.", "warn")

    def block_start(self, data: Optional[dict] = None) -> dict:
        """Startet die Sequenz beim gewählten Block — alles davor wird übersprungen.

        Derselbe Weg wie `block_test`, nur dass der Hauptprozess danach
        weiterläuft: ab dem Block wie ein normaler Lauf, INIT eingeschlossen
        übersprungen, wenn der Block in einer Loop-Phase liegt. Der Einstieg
        gilt für diesen einen Start.
        """
        position = self._selected_position("start_from")
        if position is None:
            return self._report("Bitte genau einen Block wählen.", "warn")
        if "snapshot" in position:
            return position["snapshot"]
        from ...mailbox import send_command
        if not send_command("start_from", sequence=self.board.name, **position):
            return self._report("Start konnte nicht gesendet werden.", "err")
        self._start_sent = time.time()
        lane, row, _step = self._single()
        return self._report(f"„{self.board.name}“ wird ab {lane.name} · Block {row + 1} "
                            f"gestartet.", "info")

    def block_record_start(self, data: Optional[dict] = None) -> dict:
        """Startet eine Aufnahme, die genau HINTER dem gewählten Block landet.

        Derselbe Weg wie `block_start`: gesendet werden Datei und Position, der
        Hauptprozess lädt von Platte und hängt die neuen Schritte dahinter ein
        — mit allen Markern (Farbe, Screenshot, Beobachten) einer normalen
        Aufnahme. Nur eine neue Phase (CTRL+ALT+SHIFT+P) ergibt hier keinen
        Sinn und wird im Hauptprozess abgelehnt, denn eingefügt wird immer in
        genau eine bestehende Phase.
        """
        position = self._selected_position("record_from")
        if position is None:
            return self._report("Bitte genau einen Block wählen.", "warn")
        if "snapshot" in position:
            return position["snapshot"]
        # Die drei Zeilen der vorigen Aufnahme sollen nicht als neue aufblitzen —
        # dieselbe Vorsichtsmassnahme wie bei `recording_start`.
        from ...config import RECORD_STATUS_FILE
        try:
            Path(RECORD_STATUS_FILE).unlink(missing_ok=True)
        except OSError:
            pass
        from ...mailbox import send_command
        if not send_command("record_from", **position):
            return self._report("Aufnahme konnte nicht gestartet werden.", "err")
        lane, row, _step = self._single()
        return self._report(f"Aufnahme läuft — wird nach {lane.name} · Block {row + 1} "
                            f"eingefügt. Ins Spiel wechseln, CTRL+ALT+J beendet.")

    # ------------------------------------------------------------ Einstellungen

    def _config_file(self) -> tuple:
        """`config.json` als reine Werte — und was beim Lesen schiefging.

        Bewusst nicht `load_config()`: die schreibt die Datei, sobald ein Feld fehlt.
        `({}, "")` heisst „gibt es noch nicht", `({}, "…")` heisst „da liegt etwas
        Unlesbares" — und darauf wird nicht geschrieben.
        """
        import json
        from ...config import CONFIG_FILE
        path = Path(CONFIG_FILE)
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}, ""
        except (OSError, ValueError) as error:
            return {}, f"config.json ist nicht lesbar: {error}"
        if not isinstance(raw, dict):
            return {}, "config.json enthält kein Objekt."
        return raw, ""

    def llm_statistics(self, data: Optional[dict] = None) -> dict:
        """Gespeicherte Einstellungen und Zähler beider Prozesse."""
        from ...config import CONFIG
        from ...llm_stats import read
        from ...llm_vision import _DEFAULT_MODELS
        return read(CONFIG.llm_provider, CONFIG.llm_model or _DEFAULT_MODELS.get(CONFIG.llm_provider))

    def config_read(self, data: Optional[dict] = None) -> dict:
        """Werte, Standardwerte, Abschnitte und Beschreibungen in einem Rutsch.

        Der dritte `ask()`-Kanal. Der Pfad steht absolut dabei: `config.json` liegt
        relativ zum Arbeitsverzeichnis, und welche Datei gemeint ist, darf man nicht
        raten müssen.
        """
        from ...config import (
            AppConfig, CONFIG_FILE, config_sections, optional_fields,
        )
        from ...config_meta import META
        raw, error = self._config_file()
        return {
            "path": str(Path(CONFIG_FILE).resolve()),
            "values": AppConfig.from_dict(raw).to_dict(),
            "defaults": AppConfig().to_dict(),
            "sections": [{"title": t, "keys": list(k)} for t, k in config_sections()],
            "meta": {k: m.as_dict() for k, m in META.items()},
            # Wo ein leeres Eingabefeld `null` heisst und nicht 0.
            "optional": optional_fields(),
            # Was hinter einem Feld gerade WIRKLICH liegt — Katalog und
            # Marktwerte. Der Pfad allein sagt nicht, ob die Datei da ist und
            # wie alt sie ist, und genau das ist die Frage, die man an eine
            # geholte Liste hat.
            "states": self._config_states(),
            "error": error,
        }

    @staticmethod
    def _catalog_state(path: str) -> str:
        """Umfang und Alter der Katalog-Datei — als ein Satz fuer die Ansicht.

        `catalog_data` wählt dieselben Quellen wie die Benennung im Scan und
        liefert außerdem den Zeitstempel und die Anzahl der Gegner.
        """
        from datetime import datetime, timezone
        from ...catalog import catalog_data, catalog_path
        path = catalog_path(path)
        if not path:
            return ""
        file = Path(path)
        if not file.exists():
            return "Datei fehlt — noch nicht geholt?"
        try:
            raw, from_market = catalog_data(path)
        except (OSError, ValueError) as e:
            return f"nicht lesbar ({e})"
        count = len(raw.get("items") or {})
        enemy = len(raw.get("gegner") or [])
        when = str(raw.get("_erzeugt") or "")
        parts = [f"{count} Items", f"{enemy} Gegner"]
        if from_market:
            parts.append("aus der Marktanalyse")
        try:
            # `_erzeugt` steht in UTC (…Z). Angezeigt wird Ortszeit — ein
            # Zeitstempel, den man mit der eigenen Uhr vergleichen soll, darf
            # nicht in einer anderen Zone stehen.
            raw_time = datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ")
            local = raw_time.replace(tzinfo=timezone.utc).astimezone()
            parts.append("geholt am " + local.strftime("%d.%m.%Y um %H:%M"))
        except ValueError:
            if when:
                parts.append("geholt am " + when)
        return " · ".join(parts)

    @staticmethod
    def _market_state(path: str) -> str:
        """Umfang und Alter der Marktwert-Datei — dieselbe Auskunft wie beim Katalog.

        **Seit der Pfad voreingestellt ist, steht er auch da, wenn die
        Marktanalyse nie gelaufen ist.** Ob die Item-Klicks nach Wert sortiert
        werden, sagt deshalb erst diese Zeile, nicht das Feld. Der Zeitpunkt ist
        der der Datei: die Analyse schreibt keinen hinein, und „von wann sind die
        Preise" ist die Frage, die man an eine Wertetabelle hat.
        """
        import json
        from datetime import datetime
        if not path:
            return ""
        file = Path(path)
        if not file.exists():
            return "Datei fehlt — Marktanalyse noch nicht gelaufen?"
        try:
            raw = json.loads(file.read_text(encoding="utf-8"))
            when = datetime.fromtimestamp(file.stat().st_mtime)
        except (OSError, ValueError) as e:
            return f"nicht lesbar ({e})"
        if not isinstance(raw, dict):
            return "nicht lesbar (kein Name→Wert-Objekt)"
        return (f"{len(raw)} Items · gerechnet am "
                + when.strftime("%d.%m.%Y um %H:%M"))

    def _config_states(self) -> dict:
        """Zusatzauskunft je Feld, wo der Wert allein zu wenig sagt."""
        from ...config import CONFIG
        states = {
            "scan_catalog_file": self._catalog_state(
                str(CONFIG.scan_catalog_file or "").strip()),
            "scan_market_value_file": self._market_state(
                str(CONFIG.scan_market_value_file or "").strip()),
        }
        return {key: stamp for key, stamp in states.items() if stamp}

    def config_write(self, data: Optional[dict] = None) -> dict:
        """Schreibt geänderte Werte in `config.json` — und meldet Korrekturen.

        Nur die geänderten Schlüssel, gemischt gegen die Datei wie sie JETZT aussieht:
        der Hauptprozess schreibt dieselbe Datei.

        `__post_init__` hebt ungültige Werte still auf den Standard; im Studio sähe
        das niemand, deshalb wird der geschriebene Stand gegen das Gesendete gehalten
        und die Abweichung zurückgemeldet.
        """
        from ...config import AppConfig, CONFIG, save_config, apply_config
        values = (data or {}).get("values")
        if not isinstance(values, dict) or not values:
            return {"ok": False, "message": "Nichts zu speichern."}

        raw, error = self._config_file()
        if error:
            # Kaputt ist nicht leer: draufschreiben würde den einzigen Rest
            # wegwerfen, den man noch von Hand reparieren kann.
            return {"ok": False, "message": error + " — nicht überschrieben."}

        new = AppConfig.from_dict({**raw, **values})
        done = new.to_dict()
        corrections = [{"key": k, "sent": v, "became": done.get(k)}
                       for k, v in values.items()
                       if k in done and not _same_value(v, done[k])]
        if not save_config(new):
            # Nichts anwenden, nichts melden: der Hauptprozess liest die DATEI,
            # und die ist unveraendert — ein Prozess mit neuem Stand im Speicher
            # neben einem mit altem waere genau die zweite Wahrheit.
            return {"ok": False,
                    "message": "config.json konnte nicht geschrieben werden — "
                               "nichts geändert (Konsole des Hauptprozesses zeigt den Fehler)."}
        # **Der Schreiber war der Einzige, der sich selbst nicht neu lud.** Der
        # Hauptprozess bekommt den Briefkasten-Befehl unten und ruft
        # `command_config()`; DIESER Prozess hat die Datei geschrieben und blieb
        # danach auf den Werten vom Programmstart sitzen — jeder Reiter, der
        # `CONFIG` liest, zeigte bis zum Neustart den alten Stand. Aufgefallen
        # ist es am Bericht-Reiter („session_log_enabled ist aus", direkt nachdem
        # man es eingeschaltet hatte); betroffen war der ganze Baum: die
        # OCR/LLM-Lampen und Marker-Schwellen im Scans-Reiter, die Toleranz beim
        # Farbvergleich im Werkzeuge-Reiter, der Fenstertitel im Teilen-Reiter.
        #
        # `apply_config()` statt einer Zuweisung: das Objekt darf nicht getauscht
        # werden, sonst sitzt jeder mit `from ...config import CONFIG` (imaging,
        # die Scan-Module) weiter auf dem alten. Genau dafuer gibt es die
        # Funktion — ihr Docstring nennt diese Stelle als dritten Aufrufer, nur
        # gerufen hat sie hier nie jemand.
        apply_config(CONFIG, new)
        # Der Hauptprozess hält seinen eigenen Stand im Speicher und merkt von
        # der geschriebenen Datei nichts. Derselbe Briefkasten wie bei Start und
        # Stopp — läuft gerade keiner, verfällt der Befehl (mailbox.MAX_AGE).
        from ...mailbox import send_command
        send_command("config")
        # Was ohne ELSE passiert, steht in derselben Datei — der gemerkte
        # Zeitstempel ist damit veraltet.
        self._cfg_state = -1.0
        return {"ok": True, "values": done, "corrections": corrections}

    def catalog_fetch(self, data: Optional[dict] = None) -> dict:
        """Holt den Item-Katalog aus der Spiel-API und traegt den Pfad ein.

        **Bis hierhin ging das nur auf der Kommandozeile** — ausgerechnet die
        Datei, ohne die das LLM frei raet und die Kategorie leer bleibt, war
        die einzige, die man im Fenster nicht beschaffen konnte. Der
        Einstellungen-Reiter zeigt den Pfad, also gehoert der Knopf dorthin.

        Gerechnet wird in `tools/catalog.py`, mit denselben Funktionen, die die
        Kommandozeile benutzt — dieselbe Richtung wie beim Bericht-Reiter:
        **die Bruecke ruft das Werkzeug, nie umgekehrt.** Der Import steht
        deshalb hier drin und in einem `try`: `tools/` gehoert zum Repo, nicht
        zum Programm.

        Der Pfad wird nur gesetzt, wenn keiner dasteht: wer einen eigenen
        eingetragen hat, bekommt seine Datei aktualisiert und nicht seinen
        Eintrag ueberschrieben.
        """
        from ...config import CONFIG

        put_repo_on_path()
        try:
            from tools.catalog import (build_catalog, fetch_game_data,
                                       _summary, DEFAULT_TARGET)
        except ImportError as e:
            return {"ok": False,
                    "message": f"tools/catalog.py nicht gefunden ({e})."}

        target = Path(str(CONFIG.scan_catalog_file or "").strip() or DEFAULT_TARGET)
        # Was das Werkzeug an der Antwort nicht kannte, gehoert in die
        # Statuszeile — auf stderr saehe es im Studio niemand, und ein neues
        # Konstrukt nach einem Spiel-Update ist ein Hinweis, kein Abbruch.
        hints: list = []
        try:
            catalog = build_catalog(fetch_game_data(hints=hints))
        except Exception as e:
            # Netz, DNS, ein geaendertes Antwortformat — alles derselbe Fall
            # fuer den Nutzer: er hat die Datei nicht. Der Grund steht dabei,
            # damit "geht nicht" nicht die ganze Auskunft ist.
            return {"ok": False, "message": f"Nicht erreichbar: {e}"}
        refused = _write_catalog(target, catalog)
        if refused is not None:
            return refused

        message = _summary(catalog).splitlines()[0]
        kind = "ok"
        if hints:
            message += " — " + " ".join(hints)
            kind = "warn"
        if str(CONFIG.scan_catalog_file or "").strip():
            return {"ok": True, "kind": kind, "message": f"{message}. Aktualisiert: {target}",
                    "path": str(target)}
        res = self.config_write({"values": {"scan_catalog_file": str(target)}})
        if not res.get("ok"):
            return {"ok": False,
                    "message": f"{message} — geschrieben nach '{target}', aber der "
                               f"Pfad liess sich nicht eintragen: "
                               f"{res.get('message', '')}"}
        return {"ok": True, "kind": kind, "message": f"{message}. Eingetragen: {target}",
                "path": str(target)}

    def command_answer(self, data: Optional[dict] = None) -> dict:
        """Was aus dem letzten Befehl wurde: liegt er noch, wurde er abgelehnt?

        `pending`: der Hauptprozess leert den Briefkasten beim Lesen; liegt der
        Befehl später noch da, hört niemand zu. `refused` ist seine Begründung.
        Fragt nur, ändert nichts.
        """
        from ...mailbox import COMMAND_PATH, read_refusal
        try:
            pending = COMMAND_PATH.exists()
        except OSError:
            pending = False
        return {"pending": pending, "refused": read_refusal()}

    def load(self, data: dict) -> dict:
        """Öffnet eine gespeicherte Sequenz. Fragt bei ungespeicherten Änderungen."""
        if self._scan_dirty:
            return self._report("Zuerst die Scans speichern.", "warn")
        name = (data or {}).get("name") or ""
        if not name:
            return self._report("Keine Sequenz gewählt.", "warn")
        if self._dirty and not (data or {}).get("discard"):
            self._ask = {"kind": "load", "target": name,
                           "title": "Ungespeicherte Änderungen",
                           "text": f"'{self.board.name}' hat ungespeicherte Änderungen. "
                                   "Vor dem Laden speichern?",
                           "proceed_label": "Verwerfen", "save": True}
            return self.snapshot()
        if name in self._tabs:
            return self.work_tab({"name": name})
        path = next((p for n, p in list_available_sequences() if n == name), None)
        seq = load_sequence_file(path) if path else None
        if seq is None:
            return self._report(f"'{name}' konnte nicht geladen werden.", "err")
        self.board = sequence_to_board(seq)
        self.filepath = Path(path)
        # Punkte neu einlesen: zwischen zwei Sequenzen kann im Hauptprozess ein
        # Punkt dazugekommen sein.
        self.points = palette_from_sequence(seq)
        self._scan_init()
        self._scan_load()
        self._selection_clear()
        self._dirty = False
        self._state_remember()
        from ...sequence_studio import remember_last_used
        remember_last_used(self.filepath)
        return self._report(f"Geladen: {name}")

    def new(self, data: Optional[dict] = None) -> dict:
        """Legt eine leere Sequenz an (noch ohne Datei auf Platte)."""
        if self._scan_dirty:
            return self._report("Zuerst die Scans speichern.", "warn")
        if self._dirty and not (data or {}).get("discard"):
            self._ask = {"kind": "new", "target": "",
                           "title": "Ungespeicherte Änderungen",
                           "text": f"'{self.board.name}' hat ungespeicherte Änderungen. "
                                   "Vor dem Anlegen speichern?",
                           "proceed_label": "Verwerfen", "save": True}
            return self.snapshot()
        # Ein Name, den man stehen lassen kann — nicht `Sequenz_1727312345`.
        base_name = free_sequence_name("Neue Sequenz")
        # Mit einer Loop-Phase, nicht nur INIT und END: fast jede Sequenz braucht
        # sie, und wer sie nicht braucht, laesst sie leer — eine leere Phase kostet
        # zur Laufzeit nichts (der Worker geht durch null Schritte). Ohne sie war
        # der erste Griff nach dem Anlegen immer derselbe: „+ Loop-Phase".
        self.board = sequence_to_board(Sequence(
            name=base_name, loop_phases=[LoopPhase(name="Ablauf", repeat=1, steps=[])]))
        self.filepath = Path(self.sequences_dir) / sanitize_filename(base_name) / "sequence.json"
        # **Die Punkte gehoeren der Sequenz, nicht dem Fenster.** `load()` ersetzt
        # sie, `new()` liess sie stehen — und `save()` schreibt `self.points`
        # in die Datei: eine frisch angelegte Sequenz kam damit mit dem ganzen
        # Punktebestand der vorher offenen auf die Platte. Ein Rest aus der Zeit
        # der globalen `points.json`, in der genau das richtig war.
        self.points = []
        self._scan_init()
        self._selection_clear()
        self._dirty = False
        self._state_remember()
        return self._report("Neue Sequenz — noch nicht gespeichert.", "warn")

    def save_and_continue(self, data: dict) -> dict:
        """„Speichern & weiter": erst speichern, und NUR danach laden bzw. anlegen.

        Die Seite rief `save` und gleich danach `load`/`new` mit `discard` — auch
        wenn das Speichern abgewiesen war (Name belegt, Schreibfehler). Der
        Entwurf war danach weder im Fenster noch auf Platte, und das Rückgängig
        mit ihm weg. Gewechselt wird deshalb nur, wenn danach nichts mehr offen
        ist; sonst bleibt alles stehen, und die Meldung des Speicherns erklärt,
        warum.

        Fragt das Speichern selbst zurück (Datei ausserhalb geändert), reist der
        Wechsel in dieser Rückfrage mit: wer „Trotzdem speichern" sagt, will
        danach immer noch dorthin, wohin er wollte.
        """
        data = data or {}
        kind = data.get("then")
        if kind not in ("load", "new"):
            return self._report(f"Unbekanntes Ziel '{kind}'.", "err")
        result = self.save({"force": bool(data.get("force"))})
        # Die Rückfrage steckt schon in der Antwort — `snapshot()` hat sie aus
        # `_ask` entnommen. Ergänzt wird sie dort.
        if result.get("question"):
            result["question"]["then"] = kind
            result["question"]["target"] = data.get("target") or ""
            return result
        if self._dirty:
            return result
        if kind == "load":
            return self.load({"name": data.get("target") or "", "discard": True})
        return self.new({"discard": True})

    def sequence_set(self, data: dict) -> dict:
        """Name, Zyklen, Beschreibung oder Folgesequenz der Sequenz ändern."""
        field, value = (data or {}).get("field"), (data or {}).get("value")
        if field == "name":
            if value in self._tabs:
                return self._report("In einem anderen Reiter geöffnet.", "warn")
            # „Danach diese nochmal" zeigt per Namen auf sich selbst — ohne das
            # Nachziehen zeigte es nach dem Umbenennen ins Leere.
            if self.board.next_sequence and self.board.next_sequence == self.board.name:
                self.board.next_sequence = str(value or "")
            self.board.name = str(value or "")
        elif field == "cycles":
            self.board.total_cycles = max(0, int(value or 0))
        elif field == "description":
            self.board.description = str(value or "")
        elif field == "next_sequence":
            name = str(value or "").strip()
            # Die eigene Sequenz ist erlaubt: sie laeuft dann nach jeder
            # Pause von vorn, als haette man sie selbst neu gestartet.
            if name and find_sequence_path(name) is None and name != self.board.name:
                return self._report(f"Sequenz '{name}' gibt es nicht.", "err")
            self.board.next_sequence = name
        elif field == "next_delay":
            try:
                delay = float(value)
            except (TypeError, ValueError):
                return self._report("Pause: eine Zahl in Sekunden.", "err")
            self.board.next_delay = max(0.0, delay)
        else:
            return self._report(f"Unbekanntes Feld '{field}'.", "err")
        return self._changed()

    def _scan_without_name(self) -> Optional[str]:
        """Erster Scan-Block mit leerem Namen, als lesbare Stelle."""
        remaining = scan_warnings(self.board)
        return remaining[0] if remaining else None

    def save(self, data: Optional[dict] = None) -> dict:
        """Schreibt Punkte und Sequenz. Die Datei folgt dem Sequenz-Namen.

        Ein Scan ohne Konfiguration hält das Speichern nicht auf: wer einen Block
        anlegt, um seine Stelle im Ablauf festzuhalten, soll ihn speichern können.
        Repariert ist der Fall dort, wo er kaputt war — `execute_step` überspringt so
        einen Block mit Ansage. Gemeldet wird er hier trotzdem.

        Geänderte Scans und ihre Punkte gehören immer in denselben Speicherstand.
        """
        return self._save_document(data or {}, include_scans=self._scan_dirty)

    def _save_document(self, data, *, include_scans):
        if not (self.board.name or "").strip():
            # Der Name ist etwas anderes: er IST der Dateiname. Ohne ihn gibt es
            # kein Ziel, das Speichern ist nicht unvollstaendig, sondern unmoeglich.
            return self._report("Nicht gespeichert: Sequenz-Name fehlt.", "err")

        old = self.filepath
        new = (Path(self.sequences_dir) / sanitize_filename(self.board.name)
               / "sequence.json")

        # Hat der Hauptprozess dieselbe Datei zwischenzeitlich geschrieben?
        # Beide Prozesse teilen sich den Ordner: eine Aufnahme legt Punkte an,
        # `save_points()` schreibt die Sequenz. Ohne diese Frage gewinnt einfach
        # der Zweite, und die Arbeit des Ersten ist weg — ohne ein Wort.
        foreign = self._changed_externally(old)
        if foreign and not (data or {}).get("force"):
            self._ask = {
                "kind": "save",
                "title": "Ausserhalb geändert",
                "text": f"{foreign} wurde geändert, seit diese Sequenz geöffnet ist — "
                        "vermutlich vom Hauptprozess. Speichern überschreibt das.",
                "proceed_label": "Trotzdem speichern",
                "save": False,
            }
            return self.snapshot()

        if any(t.filepath.resolve() == new.resolve() or t.board.name == self.board.name
               for t in self._tabs.values()):
            return self._report("Ziel ist in einem anderen Reiter geöffnet.", "err")
        if include_scans:
            self._scan_configs_load()
        try:
            moved = self._write_document(old, new, data, include_scans)
        except (OSError, ValueError, TypeError) as exc:
            return self._report(f"Nicht gespeichert. {exc}", "err")
        return self._save_done(new, moved)

    def _write_document(self, old, new, data, include_scans):
        from ...persistence.transactions import sequence_transaction
        new_folder = new.parent
        if old != new and new_folder.exists():
            raise FileExistsError(f"Ordner '{new_folder.name}' existiert bereits.")
        self._archive_before_save(old)

        sequence = board_to_sequence(self.board)
        sequence.points = palette_to_points(self.points)
        if not include_scans and old == new:
            if not save_sequence_file(sequence, new):
                raise OSError("Speichern fehlgeschlagen!")
            return False

        with sequence_transaction(old.parent, new_folder) as staged:
            moved = old != new and old.parent.is_dir() and old.parent.parent.resolve() == new_folder.parent.resolve()
            # Erneut unter der Schreibsperre prüfen. Während der Sicherung
            # kann der Hauptprozess noch Punkte oder gelernte Scans ablegen.
            foreign = self._disk_changed_externally()
            self._check_save_conflict(old, data, include_scans and foreign)
            if not save_sequence_file(sequence, staged / "sequence.json"):
                raise OSError("Speichern fehlgeschlagen!")
            if include_scans:
                self._write_scans(staged)

        if include_scans:
            self._scans_saved()
        if include_scans or not foreign:
            # Die Arbeitskopie hat neue Datei-IDs. Bei einem bereits erkannten
            # Konflikt behalten wir dagegen den geladenen Vergleichsstand.
            self.filepath = new
            self._disk = self._disk_state()
        return moved

    def _check_save_conflict(self, old, data, foreign_scans):
        if foreign_scans and not data.get("force_scans"):
            raise ValueError("Scans wurden ausserhalb geändert. Wähle im Scans-Reiter, "
                             "welchen Stand du behalten willst.")
        if self._changed_externally(old) and not data.get("force"):
            raise ValueError("Sequenz wurde ausserhalb geändert.")

    def _save_done(self, new: Path, moved: bool) -> dict:
        """Nach dem Schreiben: Pfad, gemerkter Stand, „zuletzt benutzt“, Meldung."""
        if moved:
            # Den geladenen Stand mitnehmen, damit erkannte Fremdänderungen
            # auch nach dem Verschieben des Sequenzordners sichtbar bleiben.
            self._disk = {str(new.parent / Path(path).relative_to(self.filepath.parent)): stamp
                          for path, stamp in self._disk.items()}
        self.filepath = new
        self._saved = True
        self._dirty = False
        self._state_remember()
        from ...sequence_studio import remember_last_used
        remember_last_used(self.filepath)
        text = f"Umbenannt → {new.parent.name}/ (alle Scans mitgenommen)" if moved \
            else f"Gespeichert: {new.name}"
        empty = self._scan_without_name()
        if empty:
            return self._report(f"{text}. Scan fehlt: {empty}", "warn")
        return self._report(text)

    def _changed_externally(self, target) -> str:
        """Welche Datei sich seit dem Laden von aussen geändert hat (leer = keine).

        `target` ist die geladene Datei, auch vor dem Umbenennen: deren Inhalt
        wird beim anschliessenden Speichern ersetzt. `sequence.json` wird immer
        geprüft: die schreibt das Studio bei jedem Speichern mit, und der
        Hauptprozess legt dort während einer Aufnahme neue Punkte an.
        """
        if target is not None and _mtime(target) not in (None, self._state_file):
            return Path(target).name
        return ""

    def _state_remember(self) -> None:
        """Nach dem Schreiben (oder Laden) den Stand der Dateien festhalten."""
        # EIN Stand fuer beides: die Punkte stehen im Feld `points`
        # derselben Datei. Hier lag daneben ein `_stand_punkte`, das
        # dreimal gesetzt und nirgends gelesen wurde — ein Rest aus der
        # Zeit der eigenen `points.json`.
        self._state_file = _mtime(self.filepath)
        # Laden, Anlegen und Speichern leeren den Rückgängig-Stapel: ein Zurück
        # über einen Ladevorgang hinweg beschriebe einen Stand, den es nicht
        # mehr gibt; nach dem Speichern wäre „zurück" ein Stand, der nicht auf
        # der Platte steht — und die Datei ist die Wahrheit.
        self._edit_reset()

    def rescue_write(self) -> Optional[Path]:
        """Sichert ungespeicherte Änderungen beim Schliessen des Fensters.

        Gefragt wird nicht: das Fenster ist zu diesem Zeitpunkt schon auf dem Weg
        nach draussen. Die Kopie landet unter `backups/`, nicht in `sequences/` —
        dort listet `list_available_sequences()` jede `*.json` als Sequenz auf,
        und eine halbfertige Rettungsdatei zwischen den echten wäre schlimmer als
        der Verlust.
        """
        if not self._dirty:
            return None
        from ...persistence.sweep import backup_path
        # backup_path() liefert "<name>.json.bak" — hier soll die Datei lesbar
        # heissen und eine echte .json-Endung tragen, damit man sie direkt
        # zurückkopieren kann.
        target = backup_path(self.filepath).with_name(
            f"{self.filepath.stem}.ungespeichert.json")
        return target if self._rescue_sequence(target) else None

    def _rescue_sequence(self, target: Path) -> bool:
        """Schreibt die Sequenz des Fensters samt Punkten nach `target`.

        Geteilt mit `scan_rescue_write()`: dessen Sicherung braucht dieselbe
        Sequenz, weil Scan-Aktionen Punkte anlegen, die nur dort stehen.
        """
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            sequence = board_to_sequence(self.board)
            sequence.points = palette_to_points(self.points)
            return bool(save_sequence_file(sequence, target))
        except (IOError, OSError):
            return False


def _write_catalog(target: Path, catalog: dict) -> Optional[dict]:
    """Den geholten Katalog schreiben — None, sonst die Absage.

    Eine leere Antwort fasst die vorhandene Datei nicht an.
    """
    if not catalog.get("items"):
        return {"ok": False, "message": "Die API hat keine Items geliefert — "
                                        "nichts geschrieben."}
    try:
        from ...utils import atomic_write
        import json as _json
        target.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(target, _json.dumps(catalog, ensure_ascii=False, indent=1))
    except OSError as e:
        return {"ok": False, "message": f"Konnte '{target}' nicht schreiben: {e}"}
    return None
