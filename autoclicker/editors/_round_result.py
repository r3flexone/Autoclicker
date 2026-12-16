"""Was eine Klick-Runde ergeben hat — die Liste vor dem Speichern.

Ist der Lauf zu Ende, egal wie, steht hier alles, was sich ändern würde:
verschobene Stellen, neue Farben, neue und entfernte Klicks. **Geschrieben ist
davon noch nichts.** Der Nutzer sieht die Liste (im Studio mit Bildern), wählt
Einzelnes ab und übernimmt — oder verwirft alles.

Jeder Eintrag trägt einen Schlüssel (`point-3`, `step-0`). Über ihn sagt das
Studio, was NICHT übernommen werden soll; es schickt nie selbst Koordinaten.
"""

import hashlib
from dataclasses import dataclass, field

from ..models import Sequence
from ._round_scans import PROBLEM
from ._round_steps import ADDED, RoundSteps

MOVED = "moved"
COLOR = "color"


def where_text(change) -> str:
    """An welcher Stelle der Sequenz sich die Reihenfolge geändert hat."""
    if change.kind == ADDED:
        return f"{change.phase}, vor „{change.label}“"
    return change.phase


def file_key(path) -> str:
    """Der Inhalt einer Datei als kurzer Schlüssel — "" ohne Datei.

    Über den INHALT, nicht über die Uhrzeit: das Studio schreibt `sequence.json`
    bei jedem Speichern mit, auch wenn sich nur ein Scan geändert hat.
    """
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest() if path else ""
    except OSError:
        return ""


@dataclass
class RoundResult:
    """Das Ergebnis EINER beendeten Runde — noch nirgends geschrieben."""
    sequence: Sequence
    steps: RoundSteps | None = None
    placed: list = field(default_factory=list)      # (Punkt-ID, alt, neu, Farbe)
    colors: dict = field(default_factory=dict)      # Punkt-ID → neue Farbe
    remaining: int = 0                              # nicht mehr geprüfte Punkte
    shots: object = None                            # `RoundShots` der Runde
    scans: object = None                            # `RoundScans` der Runde
    thread: object = None                           # der Lauf, der noch enden muss
    file: str = ""                                  # `file_key()` beim Start
    summary: dict = field(default_factory=dict)     # letzter Stand fürs Studio
    _before: list = field(default_factory=list)     # was `apply()` überschrieb

    @property
    def changes(self) -> list:
        return self.steps.lasting() if self.steps is not None else []

    @property
    def pending(self) -> bool:
        """Gibt es etwas zu übernehmen?"""
        return bool(self._changes()) or bool(self.scans is not None and self.scans.fixes)

    @property
    def found(self) -> bool:
        """Gibt es etwas zu zeigen? Auch ein Scan, der den Lauf beendet hat."""
        return self.pending or (self.scans is not None and self.scans.found)

    def entries(self) -> list:
        """Die Liste, wie Studio und Konsole sie zeigen — je Änderung ein Eintrag.
        Vorn steht, woran ein Item-Scan scheiterte: deshalb endete der Lauf."""
        scans = self.scans.entries() if self.scans is not None else []
        return ([row for row in scans if row["kind"] == PROBLEM] + self._changes()
                + [row for row in scans if row["kind"] != PROBLEM])

    def _changes(self) -> list:
        own = {p.id: p for p in self.sequence.points}
        pool = dict(own)
        if self.steps is not None:
            pool = {**{p.id: p for p in self.steps.run.points}, **own}
        rows = []
        # Ein Punkt, der erst in dieser Runde dazukam, steht bei seinem neuen
        # Klick — auch wenn er danach noch einmal verschoben wurde.
        for point_id, old, new, color in self.placed:
            if point_id not in own:
                continue
            before = own[point_id].color
            rows.append(self._row(f"point-{point_id}", MOVED, point_id, pool,
                                  f"({old[0]}, {old[1]}) → ({new[0]}, {new[1]})",
                                  color=[before, color] if before and color else None))
        for point_id, color in self.colors.items():
            if point_id in own and own[point_id].color:
                rows.append(self._row(f"color-{point_id}", COLOR, point_id, pool,
                                      "neue Farbe, Stelle bleibt",
                                      color=[own[point_id].color, color]))
        for number, change in enumerate(self.changes):
            step = change.entry.step
            point_id = step.point_id
            if point_id is None and step.wait_condition is not None:
                point_id = step.wait_condition.point_id
            added = change.kind == ADDED
            rows.append(self._row(
                f"step-{number}", change.kind, point_id, pool,
                ("neuer Klick · " if added else "Klick entfernt · ") + where_text(change),
                delay=step.delay_before if added else None))
        return rows

    def _row(self, key: str, kind: str, point_id, pool: dict, text: str, **more) -> dict:
        point = pool.get(point_id)
        row = {"key": key, "kind": kind, "id": point_id, "text": text,
               "name": (point.name if point is not None else "") or f"Punkt {point_id}",
               "shots": self.shots.names(point_id) if self.shots is not None else {}}
        row.update({name: value for name, value in more.items() if value is not None})
        return row

    def apply(self, off=(), delays=None) -> dict:
        """Das Ergebnis in die Sequenz schreiben — nur im Speicher.

        `off` sind die Schlüssel, die bleiben sollen, wie sie waren, `delays`
        die geänderten Wartezeiten neuer Klicks. Gibt zurück, wie viel davon
        übernommen wurde; `undo()` nimmt es zurück.
        """
        off, delays = set(off), delays or {}
        self._remember()
        count = {"changed": 0, "recolored": 0, "added": 0, "removed": 0}
        points = {p.id: p for p in self.sequence.points}
        for point_id, _old, new, color in self.placed:
            point = points.get(point_id)
            if point is None or f"point-{point_id}" in off:
                continue
            point.x, point.y = new
            # Die Farbe gehört zur Position — aber nur, wenn der Punkt vorher
            # eine hatte. Sonst schliche sich ein Farb-Trigger ein, den
            # niemand gesetzt hat. Dieselbe Regel wie in `walk_points`.
            if point.color and color:
                point.color = color
            count["changed"] += 1
        for point_id, color in self.colors.items():
            if f"color-{point_id}" in off or point_id not in points:
                continue
            if points[point_id].color:
                points[point_id].color = color
                count["recolored"] += 1
        changes = self.changes
        if changes:
            skip = []
            for number, change in enumerate(changes):
                key = f"step-{number}"
                if key in off:
                    skip.append(change)
                    continue
                count[change.kind] += 1
                if key in delays:
                    change.entry.step.delay_before = delays[key]
            self.steps.apply(skip)
        # Ein Schritt trägt seine Stelle erst nach dem Auflösen.
        self._resolve()
        return count

    def _remember(self) -> None:
        seq, entries = self.sequence, [c.entry.step for c in self.changes]
        fields = [(p, name) for p in seq.points for name in ("x", "y", "color")]
        fields += [(seq, "init_steps"), (seq, "end_steps")]
        fields += [(phase, "steps") for phase in seq.loop_phases]
        fields += [(step, "delay_before") for step in entries]
        self._before = [(owner, name, getattr(owner, name)) for owner, name in fields]
        self._before.append((seq, "points", list(seq.points)))

    def undo(self) -> None:
        """`apply()` zurücknehmen, wenn das Speichern scheitert. Sonst stünde die
        Runde im Speicher, und das nächste `save_points()` schriebe auch das,
        was man danach abwählt oder verwirft."""
        for owner, name, value in self._before:
            if name == "points":        # an Ort und Stelle: `state.points` ist sie
                owner.points[:] = value
            else:
                setattr(owner, name, value)
        self._before = []
        self._resolve()

    def _resolve(self) -> None:
        from ..persistence.sequences import resolve
        resolve({p.id: p for p in self.sequence.points}, self.sequence, quiet=True)
