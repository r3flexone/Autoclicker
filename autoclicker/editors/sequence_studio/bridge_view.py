"""Momentaufnahme und JSON-Projektionen der Studio-Brücke."""

from pathlib import Path
from typing import Optional

from ...config import CONFIG
from ...config_meta import META
from ...models import (
    ACTION_SHORT,
    BLOCK_BOSS_SCAN,
    BLOCK_BOSS_WATCHER,
    BLOCK_CLICK,
    BLOCK_ICON_SCAN,
    BLOCK_ITEM_SCAN,
    BLOCK_KEY,
    BLOCK_SCREENSHOT,
    BLOCK_WAIT,
    BLOCK_WAIT_CLICK,
    ELSE_CLICK,
    ELSE_KEY,
    ELSE_RESTART,
    ELSE_SKIP,
    ELSE_SKIP_CYCLE,
    SCAN_MODE_ALL,
    SCAN_MODE_TEXT,
    TIMEOUT_TEXT,
    SequenceStep,
    WaitCondition,
    block_type,
)
from ...persistence import (
    list_available_boss_scans,
    list_available_icon_scans,
    list_available_item_scans,
    list_available_sequences,
)
from ...utils import sanitize_filename
from .bridge_contract import (
    ELSE_ACTIONS,
    SCAN_FIELD,
    TYPE_ORDER,
    WAIT_TIMEOUT,
    _position,
    _wait_text,
    else_applies,
    scan_name,
    trigger_name,
)
from .model import (
    BLOCK_COLORS,
    BLOCK_LABELS,
    LANE_END,
    LANE_INIT,
    LANE_LOOP,
    PHASE_KIND_NAMES,
    PHASE_KIND_WHEN,
    Lane,
    PalettePoint,
    hex_color,
    ink_color,
)


def _mouse_return_target() -> str:
    """Wohin die Maus nach einem Scan geht, in den Worten der Einstellungen.

    Aus `scan_mouse_after` dieses Prozesses (`config_write()` zieht es nach)
    und der Beschriftung in `config_meta` — die Ansicht erfindet keine Namen.
    """
    value = CONFIG.scan_mouse_after
    return dict(META["scan_mouse_after"].options).get(value, value)


def _issue(level: str, focus: str, text: str, short: str = "") -> dict:
    return {"level": level, "focus": focus, "text": text, "short": short or text}


class BridgeViewMixin:
    """Erzeugt den vollständigen, JSON-fähigen Zustand für die Weboberfläche."""

    def snapshot(self, data: Optional[dict] = None) -> dict:
        """Der komplette Zustand als JSON-Werte — alles, was die Ansicht braucht.

        `data` wird nicht gelesen, muss aber dastehen: die Oberfläche ruft jede
        Brücken-Methode über denselben Helfer (`call()`), und der reicht `null`
        durch, wenn es nichts zu übergeben gibt. Ohne den Parameter scheitert der
        allererste Aufruf mit „takes 1 positional argument" — und weil das der
        Aufruf ist, der die Ansicht überhaupt erst füllt, bleibt das Fenster leer.
        """
        text, kind = self._status
        ask, self._ask = self._ask, None
        focus, self._phase_focus = self._phase_focus, None
        # Die Auswahl gehört zum Stand, den die Seite gerade sieht: Auswählen
        # legt keinen Abzug ab, also merkt sich der nächste Abzug sie von hier.
        self._edit_current["sel"] = self._edit_selection()
        return {
            "file": str(self.filepath),
            "tabs": [{"name": n, "dirty": t._dirty} for n, t in self._tabs.items()],
            "start_view": self.start_view,
            "name": self.board.name,
            "description": self.board.description,
            "cycles": self.board.total_cycles,
            "next_sequence": self.board.next_sequence,
            "next_delay": self.board.next_delay,
            "dirty": self._dirty,
            "undo": self._edit_json(),
            # Die Seite zeigt waehrend eines Maus-Griffs einen Countdown.
            # Die Zahl kommt von hier, damit er nicht neben dem echten
            # Zeitablauf der Bruecke laeuft.
            "wait_timeout": WAIT_TIMEOUT,
            "status": {"text": text, "kind": kind, "id": self._status_id},
            "question": ask,
            "phase_focus": focus,
            "sequences": sorted(name for name, _ in list_available_sequences()),
            "scan_names": self._scan_names(),
            "types": [{"key": t, "label": BLOCK_LABELS[t],
                       "color": hex_color(BLOCK_COLORS[t]),
                       "ink": ink_color(BLOCK_COLORS[t])} for t in TYPE_ORDER],
            "scan_modes": [{"value": w, "text": t} for w, t in SCAN_MODE_TEXT.items()],
            # Die Auswahl „Art" im Phasenkopf — Reihenfolge des Ablaufs.
            "phase_kinds": [{"key": k, "label": PHASE_KIND_NAMES[k],
                             "when": PHASE_KIND_WHEN[k]}
                            for k in (LANE_INIT, LANE_LOOP, LANE_END)],
            "else_actions": ELSE_ACTIONS,
            # Die Beschriftung der ELSE-Kacheln — dieselben Woerter wie bei der
            # Aktion eines Boss- oder Icon-Scans. Die Kacheln zeigten den Wert.
            "action_short": {a: ACTION_SHORT[a] for a in ELSE_ACTIONS},
            "without_else": self._without_else(),
            "phases": [self._phase_json(i, ln) for i, ln in enumerate(self.board.lanes)],
            "points": [self._point_json(p) for p in self.points],
            "selection": self._selection_json(),
            "block": self._block_detail(),
            "issues": self._issues(),
        }

    # Wie schwer eine Lücke wiegt: damit startet nichts · der Start fragt nach ·
    # steht nur im Überblick.
    STOP, ASK, NOTE = "stop", "ask", "note"

    def _step_issues(self, step: SequenceStep) -> list[dict]:
        """Was diesem Block fehlt, das Wichtigste zuerst.

        **Eine Regel für Karte, Überblick und Start.** Die Karte kannte nur den
        Scan ohne Namen, der Start nur die fehlende Stelle, die Simulation
        beides: der Überblick meldete „alle Blöcke sind vollständig“ über einem
        Block, den der Start gleich danach ablehnte.

        `short` steht auf der Karte, `text` überall sonst; `focus` nennt das Feld
        im Inspektor (`data-key`), das die Lücke schliesst.
        """
        found = self._action_issues(step)
        for what, cond, focus in (("Trigger", step.wait_condition, "trigger"),
                                  ("Nachprüfung", step.verify_condition, "verify")):
            if cond is None:
                continue
            point = self._point(cond.point_id)
            if point is None and found and cond.point_id == step.point_id:
                continue                    # dieselbe Lücke, nicht zwei
            if point is None or point.color is None:
                found.append(_issue(self.ASK, focus,
                                    f"{what} ohne {'Stelle' if point is None else 'Farbe'}"))
        ec = step.else_config
        if ec is not None and ec.action == ELSE_CLICK and self._point(ec.point_id) is None:
            found.append(_issue(self.ASK, "else", "ELSE ohne Stelle"))
        if ec is not None and not else_applies(step):
            found.append(_issue(self.NOTE, "else", "ELSE greift nie"))
        return found

    def _action_issues(self, step: SequenceStep) -> list[dict]:
        """Fehlt dem Block, was er zum Handeln braucht: Stelle, Taste oder Scan?"""
        type_value = block_type(step)
        if type_value in (BLOCK_CLICK, BLOCK_WAIT_CLICK):
            return [] if self._point(step.point_id) else [_issue(self.STOP, "position", "Stelle fehlt")]
        if type_value == BLOCK_KEY:
            return [] if (step.key_press or "").strip() else [_issue(self.ASK, "key", "Taste fehlt")]
        if type_value not in SCAN_FIELD:
            return []
        name = scan_name(step)
        if name and self._scan_file(SCAN_FIELD[type_value], name).is_file():
            return []
        return [_issue(self.ASK, "scan", f"Scan „{name}“ fehlt" if name else "Scan fehlt",
                       "Scan fehlt")]

    def _scan_file(self, field: str, name: str) -> Path:
        """Wo die Konfiguration eines Scan-Blocks liegen muss."""
        return self.filepath.parent / dict(self._SCAN_DIRS)[field] / f"{sanitize_filename(name)}.json"

    def _issues(self) -> list[dict]:
        """Alle Lücken der offenen Sequenz, mit Ort und Sprungziel."""
        found = []
        for index, lane in enumerate(self.board.lanes):
            for row, step in enumerate(lane.steps):
                found += [dict(issue, where=f"{lane.name} · Block {row + 1}",
                               target={"view": "editor", "phase": index, "row": row,
                                       "focus": issue["focus"]})
                          for issue in self._step_issues(step)]
        following = self.board.next_sequence
        if following and following != self.board.name and not self._sequence_folder(following):
            found.append({"level": self.ASK, "focus": "", "where": "Danach starten",
                          "text": f"„{following}“ fehlt", "short": "",
                          "target": {"view": "editor", "field": "seq-next"}})
        return found

    def _stops_start(self, steps) -> str:
        """Welcher dieser Blöcke einen Start verhindert, mit Ort — oder ""."""
        wanted = {id(step) for step in steps}
        for lane in self.board.lanes:
            for row, step in enumerate(lane.steps):
                if id(step) in wanted:
                    for issue in self._step_issues(step):
                        if issue["level"] == self.STOP:
                            return f"{lane.name} · Block {row + 1}: {issue['text']}."
        return ""

    def _without_else(self) -> dict:
        """Was ohne ELSE nach dem Timeout passiert — laut `config.json`.

        Die Antwort steht in der Config des Hauptprozesses (`pixel_wait_timeout`,
        `pixel_timeout_action`), und die Voreinstellung bricht den GANZEN Zyklus ab,
        nicht nur den Schritt — genau der Unterschied entscheidet, ob man ELSE braucht.

        Gelesen wird am Zeitstempel der Datei, nicht bei jeder Momentaufnahme; und
        über `_config_file()` statt `load_config()`, denn die schreibt die Datei und
        gibt eine Konsolenzeile aus. Scheitert das Lesen, bleibt das Feld leer.
        """
        try:
            from ...config import CONFIG_FILE
            stamp = Path(CONFIG_FILE).stat().st_mtime
        except OSError:
            stamp = 0.0
        if stamp != self._cfg_state:
            self._cfg_state = stamp
            from ...config import CONFIG
            raw, error = self._config_file()
            if error:
                self._cfg_info = {}
            else:
                action = raw.get("pixel_timeout_action", CONFIG.pixel_timeout_action)
                self._cfg_info = {
                    "seconds": raw.get("pixel_wait_timeout", CONFIG.pixel_wait_timeout),
                    "consequence": TIMEOUT_TEXT.get(action, action),
                    "emergency_stop": raw.get("pixel_max_consecutive_timeouts",
                                         CONFIG.pixel_max_consecutive_timeouts)}
        return self._cfg_info

    def _scan_names(self) -> dict:
        """Welche Scan-Konfigurationen es gibt — je Block-Typ eine Liste.

        Ein Scan-Block verweist per Name auf eine Datei; ein Tippfehler ergab einen
        Block, den der Executor stillschweigend nicht ausführt. Hier steht, was
        tatsächlich auf Platte liegt — auswählen statt abschreiben.

        Der Boss-Watcher zieht dieselben Konfigurationen wie der Boss-Scan. Gelesen
        wird bei jeder Momentaufnahme, damit eine im Hauptprozess angelegte
        Konfiguration beim nächsten Klick auftaucht.
        """
        def names(list_all) -> list[str]:
            try:
                return sorted(name for name, _ in list_all(self.board.name))
            except OSError:
                return []

        bosses = names(list_available_boss_scans)
        return {
            BLOCK_ITEM_SCAN: names(list_available_item_scans),
            BLOCK_ICON_SCAN: names(list_available_icon_scans),
            BLOCK_BOSS_SCAN: bosses,
            BLOCK_BOSS_WATCHER: bosses,
        }

    def _sel_index(self) -> Optional[int]:
        return None if self.sel_lane is None else self.board.position(self.sel_lane)

    def _selected_rows(self, lane) -> list[int]:
        """Die gewählten Zeilen EINER Phase — sortiert und nur gültige."""
        if lane is None:
            return []
        if lane is self.sel_lane:
            rows = self.sel_rows
        else:
            rows = next((r for ln, r in self.sel_other if ln is lane), ())
        return sorted(r for r in rows if 0 <= r < len(lane.steps))

    def _selection_groups(self) -> list:
        """Alle gewählten Blöcke je Phase: `[(Phase, Zeilen)]` in Board-Reihenfolge.

        Die EINE Stelle, an der eine Sammelaktion erfährt, worauf sie wirkt.
        Seit die Auswahl über Phasen reichen darf, gäbe es sonst zwei Antworten:
        „löschen" nähme alle Phasen und „Wartezeit" nur die zuletzt angeklickte.
        """
        groups = []
        for lane in self.board.lanes:
            rows = self._selected_rows(lane)
            if rows:
                groups.append((lane, rows))
        return groups

    def _point_json(self, p: PalettePoint) -> dict:
        # `usages`: wie oft der Punkt gebraucht wird — die Liste zeigte es nicht,
        # obwohl `_point_usages()` es fuer den Inspektor laengst rechnete. Ein
        # Punkt, den vier Bloecke teilen, ist genau der, den man vor dem
        # Verschieben kennen will; einer mit 0 ist ein Rest der Aufnahme.
        return {"id": p.id, "name": p.name or f"Punkt {p.id}", "x": p.x, "y": p.y,
                "color": hex_color(p.color), "source": p.source,
                "usages": len(self._point_usages(p.id))}

    def _phase_json(self, index: int, lane: Lane) -> dict:
        return {
            "index": index,
            "kind": lane.kind,
            "name": lane.name,
            "repeat": lane.repeat,
            "start": lane.scheduled_start or "",
            "blocks": [self._block_json(lane, row, s) for row, s in enumerate(lane.steps)],
        }

    def _selection_json(self) -> dict:
        """Auswahl samt gemeinsamen Werten für den Sammel-Inspektor.

        `phase`/`rows` beschreiben die Phase, in der zuletzt geklickt wurde;
        `count` und `phases` die ganze Auswahl — die Ansicht fragt nach der
        Anzahl, nicht nach der Länge von `rows`, sonst hiesse eine Auswahl über
        zwei Phasen „1 Block gewählt".
        """
        groups = self._selection_groups()
        steps = [lane.steps[row] for lane, rows in groups for row in rows]

        def shared(field: str):
            values = [getattr(step, field) for step in steps]
            mixed = bool(values) and any(value != values[0] for value in values[1:])
            return (None if mixed or not values else values[0]), mixed

        delay_before, before_mixed = shared("delay_before")
        delay_max, max_mixed = shared("delay_max")
        return {
            "phase": self._sel_index(),
            "rows": self._selected_rows(self.sel_lane),
            "count": len(steps),
            "phases": len(groups),
            "delay_before": delay_before,
            "delay_before_mixed": before_mixed,
            "delay_max": delay_max,
            "delay_max_mixed": max_mixed,
        }

    def _block_json(self, lane: Lane, row: int, step: SequenceStep) -> dict:
        """Eine Karte im Board — knapp genug, dass 50 davon untereinander passen."""
        type_value = block_type(step)
        wc = step.wait_condition
        point = self._point(step.point_id)
        rows = self._lines(step, type_value)
        gap = next((i for i in self._step_issues(step) if i["level"] != self.NOTE), None)
        block = {
            "row": row,
            "delay_seconds": step.delay_before or 0,
            "type": type_value,
            "label": BLOCK_LABELS[type_value],
            "color": hex_color(BLOCK_COLORS[type_value]),
            # Die Schriftfarbe der Kopfzeile folgt der Typfarbe — fest dunkel
            # fiel sie auf Boss-Watcher (2,2:1) und vier weiteren Typen durch.
            "ink": ink_color(BLOCK_COLORS[type_value]),
            # Kein Rückfall aufs Typ-Label: das steht schon als Marke daneben, und
            # zweimal dasselbe Wort auf einer Karte ist keine Information.
            "title": step.name or "",
            "rows": rows,
            "checks": step.verify_condition is not None,
            "breakpoint": bool(step.breakpoint),
            "selected": row in self._selected_rows(lane),
            # **Die Farbe des Punkts steht auf jeder Karte, die einen hat.** Sie
            # stand nur an der Farb-Bedingung („wartet bis RGB(…) da"); ein reiner
            # Klick zeigte Koordinaten — und Koordinaten unterscheidet niemand
            # beim Überfliegen von 50 Karten, die Farbe des Knopfs schon. Die
            # Ansicht hängt sie an die erste Zeile, denn dort steht die Stelle
            # (`_lines`). Ohne gemessene Farbe kein Feldchen: ein leeres
            # Kästchen sagt nichts, was der Inspektor nicht besser sagt.
            # **Nur, wenn die erste Zeile wirklich die STELLE ist.** Hier stand
            # „jeder Block mit Punkt" — und ein Warten-Block trug das Feldchen
            # vor seiner Wartezeit, ein Scan mit einem Rest-Punkt aus einem
            # Typwechsel vor seinem Scan-Namen.
            "point_color": (hex_color(point.color)
                            if point is not None and rows and rows[0]["label"] == "STELLE"
                            else None),
            # Alle Punkte, an denen der Block haengt (Stelle, Pruef-Pixel,
            # Nachpruefung, ELSE): die Punkte-Liste markiert damit, wer einen
            # Punkt benutzt — in beide Richtungen.
            "points": sorted({pid for pid in (
                step.point_id, wc.point_id if wc else None,
                step.verify_condition.point_id if step.verify_condition else None,
                step.else_config.point_id if step.else_config else None,
            ) if pid is not None}),
            "color_swatch": hex_color(wc.color) if wc else None,
            "color_text": self._trigger_text(wc) if wc else "",
            "else_text": self._else_text(step),
            # Ein ELSE, das nie feuern kann, steht sonst als Zusage auf der Karte.
            "else_applies": else_applies(step),
            # Was fehlt, steht auf der Karte — sonst sucht man den Block nach
            # einem abgelehnten Start in vier Phasen. `focus` ist das Feld dazu.
            "warning": gap["short"] if gap else None,
            "focus": gap["focus"] if gap else None,
        }
        return block

    def _lines(self, step: SequenceStep, type_value: str) -> list[dict]:
        """Ein bis drei knappe Zeilen im Kartenkörper, je `{label, text}`.

        Die Wartezeit steht nur da, wenn es eine gibt: „sofort" unter jedem
        zweiten Block ist Rauschen, und in der Liste zählt, dass 50 Karten
        untereinander lesbar bleiben.

        **Jede Zeile trägt ein Etikett** (STELLE, WARTE, …) — auf der Karte
        aber nicht mehr als eigene Spalte: seit dem 06.12.2026 teilen sich
        Ziel und Wartezeit eine Zeile, die Art des Ziels steht im farbigen
        Kopf, und die Wartezeit trägt eine Uhr (eine nackte Zahl wie „1.5s“
        musste man erst als Wartezeit erkennen). Das Etikett bleibt der
        Tooltip der Zeile und sagt der Ansicht, welche Zeile die Wartezeit ist.

        Bei KLICK und FARBE+KLICK ist die **erste** Zeile die Stelle — nur dort
        hängt die Ansicht das Farbfeldchen des Punkts an (`point_color`).
        """
        def row(label: str, text: str) -> dict:
            return {"label": label, "text": text}

        if type_value == BLOCK_SCREENSHOT:
            r = step.screenshot_region
            return [row("BEREICH", f"{r[0]},{r[1]} → {r[2]},{r[3]}" if r else "Vollbild")]
        if type_value in SCAN_FIELD:
            # Den Modus nennt die Karte nur, wenn er vom Normalfall abweicht.
            mode = step.item_scan_mode if type_value == BLOCK_ITEM_SCAN else SCAN_MODE_ALL
            other = "" if mode == SCAN_MODE_ALL else f" · {SCAN_MODE_TEXT.get(mode, mode)}"
            lines = [row("SCAN", (scan_name(step) or "—") + other)]
        elif type_value == BLOCK_KEY:
            lines = [row("TASTE", f"„{step.key_press}“")]
        elif type_value == BLOCK_WAIT:
            lines = []
        else:
            # Ohne Punkt keine Koordinate: „(0,0)“ las sich wie eine Stelle.
            lines = [row("STELLE", _position(step) if self._point(step.point_id) else "—")]
        if step.delay_before or step.delay_max or not lines:
            lines.append(row("WARTE", _wait_text(step)))
        return lines

    def _trigger_text(self, wc: WaitCondition) -> str:
        """Die FARBE-Zeile der Karte — umbrechen darf sie nur am „·".

        Die Spalte ist schmal, und mit gewöhnlichen Leerzeichen brach der
        Browser an der letzten Lücke um: das „s" von „max 600 s" stand allein
        in der nächsten Zeile, ein RGB-Wert riss zwischen zwei Zahlen. Innerhalb
        eines Teils stehen deshalb geschützte Leerzeichen.
        """
        what = "prüft" if wc.check_only else "wartet bis"
        where_to = "weg" if wc.until_gone else "da"
        rgb = "RGB(" + ", ".join(str(c) for c in wc.color) + ")"
        parts = [f"{what} {rgb} {where_to}"]
        # Eine EIGENE Zeitgrenze steht auf der Karte — sie ist die Ausnahme, und
        # beim Überfliegen soll man sehen, welcher Block länger warten darf.
        if wc.timeout is not None and not wc.check_only:
            parts.append("ohne Timeout" if wc.timeout == 0
                         else f"max {wc.timeout:g} s")
        return " · ".join(parts)

    def _else_text(self, step: SequenceStep) -> str:
        ec = step.else_config
        if ec is None:
            return ""
        if ec.action == ELSE_CLICK:
            target = f"#{ec.point_id}" if ec.point_id is not None else "(kein Punkt)"
            return f"sonst: klick {target}"
        if ec.action == ELSE_KEY:
            return f"sonst: Taste „{ec.key or '?'}“"
        return {ELSE_SKIP: "sonst: Block überspringen",
                ELSE_SKIP_CYCLE: "sonst: Zyklus abbrechen",
                ELSE_RESTART: "sonst: Sequenz neu starten"}.get(ec.action, f"sonst: {ec.action}")

    def _single(self) -> tuple[Optional[Lane], int, Optional[SequenceStep]]:
        """Der eine gewählte Schritt — oder nichts, wenn es keiner oder mehrere sind.

        „Mehrere" zählt über ALLE Phasen: ein Block in Loop 1 und einer in
        Loop 2 sind zwei, auch wenn in jeder Phase nur einer gewählt ist.
        """
        groups = self._selection_groups()
        if len(groups) != 1 or len(groups[0][1]) != 1:
            return None, -1, None
        lane, rows = groups[0]
        return lane, rows[0], lane.steps[rows[0]]

    def _block_detail(self) -> Optional[dict]:
        """Alle Felder des gewählten Schritts für die Eigenschaften-Spalte."""
        lane, row, step = self._single()
        if step is None:
            return None
        type_value = block_type(step)
        wc, vc, ec = step.wait_condition, step.verify_condition, step.else_config
        return {
            "phase": self.board.position(lane),
            "row": row,
            "type": type_value,
            "label": BLOCK_LABELS[type_value],
            "color": hex_color(BLOCK_COLORS[type_value]),
            "name": step.name or "",
            "point_id": step.point_id,
            # **Wer den Punkt SONST noch benutzt, steht am Block.** X/Y und
            # „Stelle setzen" verschieben den Punkt, und jeder Block darauf
            # zieht mit — das stand nur im ⓘ. An einer echten Aufnahme hatte
            # `point_at_position()` den Klick auf denselben Knopf in Loop 1 und
            # Loop 4 zu EINEM Punkt zusammengelegt; wer dann Loop 1 eine
            # andere Stelle gab, verstellte Loop 4 mit und suchte den Fehler
            # in der Aufnahme („der Punkt war im Loop 4 an einer völlig
            # falschen Stelle"). Die Liste ist Zustand, also Text — nicht ⓘ.
            "point_others": (self._point_usage_groups(step.point_id, except_step=step)
                             if step.point_id is not None else {"count": 0, "lines": []}),
            "x": step.x,
            "y": step.y,
            "delay_before": step.delay_before,
            "delay_max": step.delay_max or 0,
            "key_press": step.key_press or "",
            "item_scan": step.item_scan or "",
            "item_scan_mode": step.item_scan_mode or SCAN_MODE_ALL,
            "icon_scan": step.icon_scan or "",
            "boss_scan": step.boss_scan or "",
            "boss_watcher": step.boss_watcher or "",
            "breakpoint": bool(step.breakpoint),
            # Der Schalter sagt OB, die Einstellung WOHIN — die Beschriftung
            # nennt das Wohin, damit man nicht nachsehen muss.
            "mouse_return": bool(step.mouse_return),
            "mouse_return_target": _mouse_return_target(),
            "screenshot_region": list(step.screenshot_region) if step.screenshot_region else None,
            "trigger": trigger_name(wc),
            "trigger_point": wc.point_id if wc else None,
            "trigger_check": wc.check_only if wc else False,
            # None = Einstellung (`without_else.seconds`), 0 = ohne Grenze.
            "trigger_timeout": wc.timeout if wc else None,
            "verify": trigger_name(vc),
            "verify_point": vc.point_id if vc else None,
            "else_action": ec.action if ec else "",
            "else_applies": else_applies(step),
            "else_point": ec.point_id if ec else None,
            "else_key": (ec.key or "") if ec else "",
        }

    # --------------------------------------------------------------- Zustand

    def _report(self, text: str, kind: str = "ok", *, offer: bool = False) -> dict:
        self._status = (text, kind)
        self._status_id += 1
        self._edit_offer = offer
        return self.snapshot()

    def _changed(self, text: str = "", kind: str = "ok", *, group: Optional[str] = None,
                 offer: bool = False, what: str = "") -> dict:
        """Eine Änderung an Board oder Punkten: Abzug ablegen, melden.

        `what` benennt den Schritt auf dem Rückgängig-Stapel, wenn der
        Meldungstext dafür nicht taugt (leer oder eine Warnung); `offer` hängt
        den Rückgängig-Knopf an die Meldung (löschen, Typwechsel, verschieben).
        """
        self._edit_commit(what or text.rstrip("."), group)
        return self._report(text, kind, offer=offer)

    def _point(self, point_id) -> Optional[PalettePoint]:
        """Der Punkt zu einer ID — `None` bei fehlender oder unlesbarer ID."""
        try:
            wanted = int(point_id)
        except (TypeError, ValueError):
            return None
        return next((p for p in self.points if p.id == wanted), None)

    def _points_apply(self) -> None:
        """Zieht die abgeleiteten Werte aller Schritte aus der Palette nach.

        Dasselbe, was `resolve_point_references()` vor jedem Lauf tut — nur hier
        im Editor, damit ein verschobener Punkt sofort an JEDEM Schritt sichtbar
        wird, der auf ihn zeigt. Der DPG-Vorgänger aktualisierte nur den gerade
        bearbeiteten Schritt; die übrigen zeigten bis zum nächsten Öffnen die
        alte Koordinate an, obwohl gespeichert längst die neue galt.
        """
        for lane in self.board.lanes:
            for step in lane.steps:
                p = self._point(step.point_id)
                if p is not None:
                    step.x, step.y = p.x, p.y
                    step.name = p.name or step.name
                    step.recorded_color = p.color
                for cond in (step.wait_condition, step.verify_condition):
                    q = self._point(cond.point_id) if cond is not None else None
                    if q is not None:
                        cond.pixel = (q.x, q.y)
                        if q.color:
                            cond.color = tuple(q.color)
                ec = step.else_config
                r = self._point(ec.point_id) if ec is not None else None
                if r is not None:
                    ec.x, ec.y, ec.name = r.x, r.y, r.name or ""

    # ------------------------------------------------------------ Sequenz-Ebene
