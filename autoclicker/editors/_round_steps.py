"""Neue und entfernte Klicks der Klick-Runde — nur die Listen, kein Bildschirm.

Ein Spiel-Update bringt einen Bestätigungsknopf mehr oder nimmt einen weg. Die
Runde ändert dann die Schrittlisten ihrer KOPIE, damit die nächste Wiederholung
einer Phase schon richtig läuft; die Sequenz selbst bekommt die Änderung erst
beim Übernehmen (`apply()`). Dazwischen lässt sich jede zurücknehmen.

Deshalb ein Plan statt zweier Listen, die man hinterher vergleicht: je Phase
alle Schritte in Reihenfolge, auch die entfernten. Aus ihm entstehen beide
Fassungen, die des Laufs und die der Sequenz.

**Eine Liste wird immer ERSETZT, nie umgebaut.** Der Worker läuft gerade über
sie; ein Einfügen an Ort und Stelle schöbe ihm den laufenden Schritt ein
zweites Mal unter.
"""

import copy
from dataclasses import dataclass
from typing import Optional

from ..models import Sequence, SequenceStep

ADDED = "added"
REMOVED = "removed"


@dataclass(eq=False)
class _Entry:
    """Ein Platz im Plan: der Schritt der Kopie und sein Original."""
    step: SequenceStep
    origin: Optional[SequenceStep]      # None = in dieser Runde dazugekommen
    gone: bool = False


@dataclass(eq=False)
class StepChange:
    """Eine Änderung an der Reihenfolge. `fresh`: der Punkt ist neu angelegt."""
    kind: str
    entry: _Entry
    phase: str
    label: str                          # Name des Schritts, vor dem sie steht
    fresh: bool = False


class RoundSteps:
    """Der Plan EINER Runde."""

    def __init__(self, sequence: Sequence, run: Sequence) -> None:
        self.sequence, self.run = sequence, run
        self.changes: list = []
        # (Name, Besitzer in der Sequenz, Besitzer in der Kopie, Feld, Einträge)
        self._parts = []
        owners = [("INIT", sequence, run, "init_steps")]
        owners += [(own.name, own, other, "steps")
                   for own, other in zip(sequence.loop_phases, run.loop_phases)]
        owners.append(("END", sequence, run, "end_steps"))
        for name, own, other, field in owners:
            entries = [_Entry(step, origin) for step, origin
                       in zip(getattr(other, field), getattr(own, field))]
            self._parts.append((name, own, other, field, entries))

    def _find(self, step) -> Optional[tuple]:
        for part in self._parts:
            for index, entry in enumerate(part[4]):
                if entry.step is step:
                    return part, index
        return None

    def insert_before(self, step, new: SequenceStep, fresh: bool) -> bool:
        """`new` läuft ab der nächsten Wiederholung vor `step`."""
        found = self._find(step)
        if found is None:
            return False
        part, index = found
        entry = _Entry(new, None)
        part[4].insert(index, entry)
        self.changes.append(StepChange(ADDED, entry, part[0], _label(step), fresh))
        self._rebuild(part)
        return True

    def remove(self, step) -> bool:
        """`step` läuft ab der nächsten Wiederholung nicht mehr."""
        found = self._find(step)
        if found is None or found[0][4][found[1]].gone:
            return False
        part, index = found
        part[4][index].gone = True
        self.changes.append(StepChange(REMOVED, part[4][index], part[0], _label(step)))
        self._rebuild(part)
        return True

    def undo_last(self) -> Optional[StepChange]:
        """Die jüngste Änderung zurücknehmen — sie, oder None ohne Änderung."""
        if not self.changes:
            return None
        change = self.changes.pop()
        part = self._find(change.entry.step)[0]
        if change.kind == ADDED:
            part[4].remove(change.entry)
            if change.fresh:
                # An Ort und Stelle: `state.points` ist dieselbe Liste.
                self.run.points[:] = [p for p in self.run.points
                                      if p.id != change.entry.step.point_id]
        else:
            change.entry.gone = False
        self._rebuild(part)
        return change

    @staticmethod
    def _rebuild(part) -> None:
        _name, _own, other, field, entries = part
        setattr(other, field, [e.step for e in entries if not e.gone])

    def lasting(self) -> list:
        """Die Änderungen, die übrig bleiben. Ein Klick, der in derselben Runde
        erst eingefügt und dann entfernt wurde, ist keine."""
        return [c for c in self.changes if c.entry.origin is not None or not c.entry.gone]

    def apply(self, skip=()) -> None:
        """Den Plan in die Sequenz schreiben (nur im Speicher), ohne die
        Änderungen in `skip`: deren Stelle bleibt, wie sie war."""
        left_out = [change.entry for change in skip]
        added = set()
        for _name, own, _other, field, entries in self._parts:
            steps = []
            for entry in entries:
                unwanted = any(entry is one for one in left_out)
                if entry.origin is None:
                    stays = not entry.gone and not unwanted
                else:
                    stays = not entry.gone or unwanted
                if not stays:
                    continue
                if entry.origin is None:
                    added.add(entry.step.point_id)
                steps.append(entry.origin or copy.deepcopy(entry.step))
            setattr(own, field, steps)
        known = {p.id for p in self.sequence.points}
        self.sequence.points += [copy.deepcopy(p) for p in self.run.points
                                 if p.id in added and p.id not in known]


def _label(step) -> str:
    return step.name or step.item_scan or "Block"
