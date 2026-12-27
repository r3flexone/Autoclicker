"""Öffnen, Pflegen und Speichern von Item-Scan-Konfigurationen."""

from copy import copy
import time
from pathlib import Path
from typing import NamedTuple, Optional

from ...models import ItemScanConfig
from ...utils import sanitize_filename
from .scan_contract import (
    KIND_ITEM, KIND_SCAN, KIND_SLOT, clean_scan_name, free_scan_name,
    scan_name_taken, scan_users,
)


# Feld → Methode, die es setzt. Jede legt ihren Rückgängig-Stand selbst ab,
# und zwar erst, wenn sich wirklich etwas ändert.
_SCAN_SETTERS = {
    "name": "_scan_set_name",
    "tolerance": "_scan_set_tolerance",
    "learn": "_scan_set_learn",
    "use_catalog": "_scan_set_catalog",
    "reverse": "_scan_set_reverse",
}


class ScanLibraryMixin:
    """Verwaltet die Scan-Bibliothek und ihre Beziehungen zu Slots und Items."""

    def scan_open(self, data: Optional[dict] = None) -> dict:
        """Wählt den Item-Scan, in dessen Zusammenhang gearbeitet wird.

        Der Scan ist hier das Übergeordnete: mit mehreren Spielen liegen sonst
        alle Slots und Items aller Spiele in einer Liste, und keine davon gehört
        sichtbar irgendwohin. Ist einer offen, zeigen die Listen standardmässig
        nur seine Mitglieder, und sein Bild kommt gleich mit.

        Ein leerer Name macht ihn wieder zu — dann sieht man den ganzen Bestand.
        """
        name = str((data or {}).get("name") or "")
        self._scan_load()
        if name and name not in self.scans:
            return self._scan_report(f"Scan '{name}' gibt es nicht.", "err")
        self.open_scan = name
        self._scan_working_set(name)
        self._matches = {}
        if name:
            self.scan_kind, self.scan_name = KIND_SCAN, name
            if not self._photo_load(name):
                # Ein älterer Scan bringt Slots mit, aber kein gemerktes Bild.
                # Dass seine Slots trotzdem dastehen, ist die halbe Antwort auf
                # „warum ist die Mitte leer" — die andere Hälfte ist der Knopf.
                source = self.scans[name].capture_window_title
                source_text = (f" Fenster '{source}' ist momentan nicht offen."
                             if source and not self.scan_window_id else "")
                if self._canvas_area():
                    return self._scan_report(
                        f"'{name}' geöffnet — kein Bild gemerkt, die Slots stehen "
                        "trotzdem. „Screenshot aufnehmen“ legt das Spiel dahinter."
                        + source_text,
                        "info")
                return self._scan_report(
                    f"'{name}' geöffnet — noch kein Bild dazu. Screenshot aufnehmen."
                    + source_text,
                    "info")
            source = self.scans[name].capture_window_title
            if source and not self.scan_window_id:
                return self._scan_report(
                    f"'{name}' geöffnet, Bild von zuletzt. Fenster '{source}' ist "
                    "momentan nicht offen.", "warn")
            return self._scan_report(f"'{name}' geöffnet, Bild von zuletzt.")
        self._photo = None
        self._photo_image = ""
        self._photo_info = None
        self.scan_area = None
        self.scan_window_id = 0
        return self._scan_report("Kein Scan offen — der ganze Bestand steht da.", "info")

    def scan_new(self, data: Optional[dict] = None) -> dict:
        """Eine neue Item-Scan-Konfiguration — leer, aber mit eindeutigem Namen.

        **Erst laden, dann anlegen.** `_scan_load()` ersetzt `self.scans`
        komplett durch das, was auf Platte steht — passiert es NACH dem Anlegen,
        ist der frische Scan wieder weg. In der Oberfläche fällt das nicht auf
        (der Reiter zeichnet beim Öffnen und lädt dabei), über die Brücke
        aufgerufen aber sehr wohl.
        """
        self._scan_load()
        name = free_scan_name(clean_scan_name((data or {}).get("name")) or "Neuer Scan",
                              self.scans)
        self._remember("Scan angelegt")
        self.scans[name] = ItemScanConfig(name=name)
        self.scans[name].owner_sequence = self.board.name
        self.scan_kind, self.scan_name = KIND_SCAN, name
        # Ein frisch angelegter Scan ist der, an dem man arbeitet — sonst müsste
        # man ihn direkt danach noch einmal auswählen.
        self.open_scan = name
        self._scan_working_set(name)
        # Eine Aufnahme ohne Scan hatte früher kein Speicherziel. Falls aus
        # einer bereits offenen Sitzung noch so ein verwaistes Bild da ist,
        # darf ein anschliessend angelegter Scan es nicht still übernehmen.
        self._photo = None
        self._photo_image = ""
        self._photo_info = None
        self.scan_area = None
        self.scan_window_id = 0
        return self._scan_changed(f"Scan '{name}' angelegt und geöffnet.")

    def scan_set(self, data: dict) -> dict:
        """Ein Feld einer Scan-Konfiguration (je Feld eine Methode, `_SCAN_SETTERS`)."""
        name = str((data or {}).get("name") or "")
        field = str((data or {}).get("field") or "")
        value = (data or {}).get("value")
        cfg = self.scans.get(name)
        if cfg is None:
            return self._scan_report(f"Scan '{name}' gibt es nicht.", "err")
        setter = _SCAN_SETTERS.get(field)
        if setter is None:
            return self._scan_report(f"Unbekanntes Feld '{field}'.", "err")
        return getattr(self, setter)(cfg, name, value)

    def _scan_set_name(self, cfg, name: str, value) -> dict:
        new = clean_scan_name(value)
        if not new or new == cfg.name:
            return self.scan_data()
        clash = scan_name_taken(new, self.scans, old=cfg.name)
        if clash:
            return self._scan_report(f"'{clash}' gibt es schon.", "warn")
        old = cfg.name
        self._remember(f"Scan '{old}' umbenannt", rename=("item", old, new))
        self.scans = {(new if k == old else k): v for k, v in self.scans.items()}
        cfg.name = new
        self.scan_name = new
        if self.open_scan == old:
            self.open_scan = new
        self._scan_rename("item", old, new)
        for owner, field, _ in self._boss_scan_references(old):
            setattr(owner, field, new)
        return self._scan_changed(f"'{old}' heisst jetzt '{new}'.")

    def _boss_scan_references(self, name):
        """Ein Boss kann einen Item-Scan als Aktion oder als Fallback aufrufen."""
        for cfg in self.boss_scans.values():
            if cfg.default_scan == name:
                yield cfg, "default_scan", f"Boss-Scan '{cfg.name}'"
            for boss in cfg.bosses:
                if boss.action_scan == name:
                    yield boss, "action_scan", f"Boss '{boss.name}' in '{cfg.name}'"
        for boss in self.boss_library:
            if boss.action_scan == name:
                yield boss, "action_scan", f"Boss '{boss.name}' in der Bibliothek"

    def _scan_set_tolerance(self, cfg, name: str, value) -> dict:
        try:
            tolerance = int(value)
        except (TypeError, ValueError):
            return self._scan_report("Die Farb-Toleranz muss eine ganze Zahl sein.", "err")
        self._remember(f"'{name}': Farb-Toleranz")
        cfg.color_tolerance = max(0, tolerance)
        return self._scan_changed()

    def _scan_set_learn(self, cfg, name: str, value) -> dict:
        self._remember(f"'{name}': Unbekanntes lernen")
        cfg.learn_unknown = bool(value)
        return self._scan_changed()

    def _scan_set_catalog(self, cfg, name: str, value) -> dict:
        self._remember(f"'{name}': Katalog")
        cfg.use_catalog = bool(value)
        return self._scan_changed(f"'{cfg.name}': Katalog {'an' if cfg.use_catalog else 'aus'}")

    def _scan_set_reverse(self, cfg, name: str, value) -> dict:
        self._remember(f"'{name}': Laufrichtung")
        cfg.reverse = bool(value)
        return self._scan_changed(
            f"'{cfg.name}': Slots laufen {'rückwärts' if cfg.reverse else 'vorwärts'}")

    def scan_delete_all(self, data: dict) -> dict:
        """Löscht alle Slots bzw. alle Items dieses Scans auf einen Schlag.

        Einzeln durchzuklicken war bei fünfzig Stück der Grund, warum man diesen
        Knopf sucht.

        Der Bezug ist derselbe wie überall: der offene Scan, sonst der ganze
        Bestand (`_scan_slots()` / `_candidates()`) — dieselbe Regel wie bei
        „N Items prüfen & lernen".

        Kein Bestätigungsdialog, aus demselben Grund wie beim einzelnen
        Löschen: STRG+Z holt den ganzen Stand zurück, auch diesen.
        """
        kind = str((data or {}).get("kind") or "")
        if kind == KIND_SLOT:
            names = [s.name for s in self._scan_slots()]
            if not names:
                return self._scan_report("Keine Slots zum Löschen.", "warn")
            self._selection = names
            return self.scan_slot_delete()
        if kind == KIND_ITEM:
            names = [i.name for i in self._candidates()]
            if not names:
                return self._scan_report("Keine Items zum Löschen.", "warn")
            self._remember(f"{len(names)} Item(s) gelöscht" if len(names) > 1
                        else f"'{names[0]}' gelöscht")
            for name in names:
                del self.items[name]
            self._sync_objects()
            self.scan_name = ""
            what = f"'{names[0]}'" if len(names) == 1 else f"{len(names)} Items"
            return self._scan_changed(f"{what} gelöscht.", "warn")
        return self._scan_report(f"Unbekannte Art '{kind}'.", "err")

    def scan_toggle_all(self, data: dict) -> dict:
        """Schaltet alle Slots oder Items des offenen Scans gemeinsam ein/aus."""
        kind = str((data or {}).get("kind") or "")
        active = bool((data or {}).get("active"))
        if kind == KIND_SLOT:
            entries = self._scan_slots()
            designation = "Slots"
        elif kind == KIND_ITEM:
            entries = list(self.items.values())
            designation = "Items"
        else:
            return self._scan_report(f"Unbekannte Art '{kind}'.", "err")
        if not entries:
            return self._scan_report(f"Keine {designation} zum Schalten.", "warn")
        changed = [e for e in entries if e.enabled != active]
        if not changed:
            return self.scan_data()
        self._remember(f"{len(entries)} {designation}: {'ein' if active else 'aus'}")
        for entry in entries:
            entry.enabled = active
        return self._scan_changed(
            f"Alle {len(entries)} {designation} sind "
            f"{'eingeschaltet' if active else 'ausgeschaltet'}.")

    def scan_delete(self, data: Optional[dict] = None) -> dict:
        """Löscht die offene Scan-Konfiguration samt Datei."""
        # Die Scan-Maske kennt ihren Namen selbst und schickt ihn mit. Der
        # globale Auswahlzustand kann inzwischen schon wieder auf einem Slot
        # oder Item stehen; davon darf der Löschknopf seiner sichtbaren Maske
        # nicht abhängen. Ohne Namen wird nichts gelöscht.
        name = str((data or {}).get("name") or "")
        if name not in self.scans:
            return self._scan_report("Kein Scan gewählt.", "warn")
        self._remember(f"Scan '{name}' gelöscht")
        del self.scans[name]
        self.scan_name = ""
        if self.open_scan == name:
            self.open_scan = ""
            self._scan_working_set("")
        path = self.filepath.parent / "item_scans" / f"{sanitize_filename(name)}.json"
        users = scan_users(self.board, "item", name)
        users.extend(who for _, _, who in self._boss_scan_references(name))
        return self._file_gone(path, f"Scan '{name}'", users)

    # --------------------------------------------------------------- Sichern

    def scan_save(self, data: Optional[dict] = None) -> dict:
        """Schreibt Slots, Items und alle Scan-Konfigurationen.

        Ein Knopf für alle Dateiarten des Reiters, weil sie zusammen entstehen:
        wer einen Slot anlegt, lernt daraus ein Item und hängt beides in einen
        Scan; wer eine Boss-Region aufzieht, nimmt gleich die Vorlage auf.
        Getrennte Knöpfe hiessen, sich diese Reihenfolge merken zu müssen.

        **Die Punkte gehen mit.** Ein Klickpunkt einer Boss- oder Icon-Aktion
        ist ein Punkt in `sequence.json` — die Koordinate steht dort und sonst
        nirgends. Bliebe er ungeschrieben, zeigte die gespeicherte Aktion beim
        nächsten Start ins Leere.

        Danach erfährt der Hauptprozess davon (Briefkasten-Befehl `data`) —
        sonst arbeitete er bis zum nächsten `CTRL+ALT+L` mit dem alten Stand.
        """
        sequence_answer = self._save_document(data or {}, include_scans=True)
        if sequence_answer.get("question"):
            return self._scan_report(
                "Sequenz wurde ausserhalb geändert — zuerst im Sequenz-Reiter entscheiden.",
                "warn")
        sequence_status = sequence_answer.get("status") or {}
        if sequence_status.get("kind") == "err":
            return self._scan_report(
                sequence_status.get("text") or "Sequenz konnte nicht gespeichert werden.",
                "err")

        if self._scan_dirty:
            return self._scan_report("Slots oder Items ohne offenen Scan sind noch ungespeichert.", "warn")
        return self._scan_report(
            f"{len(self.slots)} Slot(s), {len(self.items)} Item(s), "
            f"{len(self.scans)} Item-Scan(s), {len(self.boss_scans)} Boss-Scan(s), "
            f"{len(self.icon_scans)} Icon-Scan(s) gespeichert.")

    def _write_scans(self, staged: Path) -> None:
        """Keine Änderung an den geladenen Dateiständen vor dem Ordnerwechsel."""
        from ...persistence import save_item_scan
        self._sync_objects()
        errors = self._save_scan_files(self.scans, save_item_scan, staged / "item_scans")
        errors.extend(self._detection_save(staged))
        if errors:
            raise OSError("Nicht geschrieben: " + ", ".join(errors))
        self._remove_retired_scans(staged)

    def _scans_saved(self):
        from ...mailbox import send_command
        self._retired_scans.clear()
        self._scan_renames.clear()
        for configs in (self.scans, self.boss_scans, self.icon_scans):
            for cfg in configs.values():
                cfg.owner_sequence = self.board.name
        # Ein freier Arbeitsbestand hat noch keine Datei. Beim Umbenennen
        # der Sequenz muss er als ungespeicherter Entwurf erhalten bleiben.
        self._scan_dirty = self.open_scan not in self.scans and bool(self.slots or self.items)
        send_command("data_reload")

    def _remove_retired_scans(self, staged: Path) -> None:
        """Fotos mitnehmen und nur bekannte, nicht mehr benutzte Dateien entfernen."""
        images = staged / "bilder"
        for kind, old, new in self._scan_renames:
            if kind == "item" and sanitize_filename(old) != sanitize_filename(new):
                source = images / f"{sanitize_filename(old)}.png"
                if source.is_file():
                    source.replace(images / f"{sanitize_filename(new)}.png")
        for kind, stem in self._retired_scans - self._scan_files():
            relative = Path(f"{kind}_scans") / f"{stem}.json"
            if str(self.filepath.parent / relative) in self._disk:
                (staged / relative).unlink(missing_ok=True)
            if kind == "item":
                (images / f"{stem}.png").unlink(missing_ok=True)

    def _save_scan_files(self, configs: dict, saver, folder: Path) -> list:
        """Der Schreiber darf Besitzer und Prüfsumme nur in der Kopie ändern."""
        errors = []
        for original in configs.values():
            cfg = copy(original)
            cfg.owner_sequence = self.board.name
            try:
                if saver(cfg, folder=folder):
                    continue
            except (OSError, ValueError):
                pass
            errors.append(f"{folder.name}/{cfg.name}.json")
        return errors

    def scan_rescue_write(self) -> Optional["ScanRescue"]:
        """Sichert einen Scan-Entwurf, den das Schliessen nicht speichern konnte.

        Das Gegenstück zu `rescue_write()`. `scan_save()` lehnt ab, wenn ein
        Lauf die Scan-Dateien inzwischen geändert hat, wenn die Sequenz
        ausserhalb geändert wurde oder wenn ein Schreiben scheitert. Im offenen
        Fenster entscheidet man dann; beim Schliessen gibt es danach keinen Ort
        mehr, an dem der Entwurf steht. Der Ordner spiegelt den Sequenzordner,
        und die Sequenz geht mit: Scan-Aktionen legen Punkte an, die nur dort
        stehen. Jede Sicherung bekommt einen eigenen Ordner mit Zeitstempel,
        sonst lägen darin Dateien einer älteren, die der Entwurf nicht mehr hat.

        **Eine Datei, die sich nicht schreiben lässt, hält die übrigen nicht
        auf**, und die Sequenz kommt zuerst: in ihr stehen die Punkte, ohne die
        jede Scan-Datei auf Leere zeigt. Vorher brach die Sicherung an der
        ersten Scan-Datei ab — `sequence.json` kam gar nicht erst hinein, ein
        halber Ordner blieb liegen, und gemeldet wurde nur „gescheitert". Was
        fehlt, steht jetzt im Ergebnis (`missing`), und `folder` ist None nur,
        wenn gar nichts geschrieben ist. In den Sequenzordner schreibt die
        Sicherung nie.
        """
        if not self._scan_dirty:
            return None
        from ...persistence.sweep import backup_path
        from ...utils import atomic_write, compact_json
        folder = (backup_path(self.filepath).parent
                  / time.strftime("ungespeichert-%Y%m%d-%H%M%S"))
        self._scan_configs_load()
        self._sync_objects()
        missing = []
        written = self._rescue_sequence(folder / "sequence.json")
        if not written:
            missing.append("sequence.json")
        for relative, to_dict, value in self._scan_rescue_files():
            try:
                atomic_write(folder / relative, compact_json(to_dict(value)))
                written = True
            except (OSError, ValueError):
                missing.append(relative)
        return ScanRescue(folder if written else None, tuple(missing))

    def _scan_rescue_files(self):
        """(Pfad im Sequenzordner, Umwandlung, Gegenstand) je Scan-Datei.

        Umgewandelt wird erst beim Schreiben: scheitert es an einer Datei,
        bleiben die übrigen davon unberührt.
        """
        from ...persistence.serialization import (
            _boss_profile_to_dict, _boss_scan_to_dict, _icon_scan_to_dict,
            _item_scan_to_dict,
        )
        groups = (("item_scans", self.scans, _item_scan_to_dict),
                  ("boss_scans", self.boss_scans, _boss_scan_to_dict),
                  ("icon_scans", self.icon_scans, _icon_scan_to_dict))
        for folder, configs, to_dict in groups:
            for cfg in configs.values():
                yield f"{folder}/{sanitize_filename(cfg.name)}.json", to_dict, cfg
        yield ("boss_scans/bibliothek.json",
               lambda library: [_boss_profile_to_dict(boss) for boss in library],
               self.boss_library)


class ScanRescue(NamedTuple):
    """Was `scan_rescue_write()` gesichert hat.

    `folder` ist der Ordner der Sicherung, None, wenn nichts geschrieben ist;
    `missing` die Dateien (Pfad im Sequenzordner), die darin fehlen.
    """
    folder: Optional[Path]
    missing: tuple
