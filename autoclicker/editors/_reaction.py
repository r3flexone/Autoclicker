"""Die Reagierphase der Klick-Runde: wann der Lauf klickt, und wann er wartet.

Reine Rechnung, ohne Uhr, Maus und Bildschirm — die reicht `reclick.py` herein.
Nur so lässt sich die eine Regel messen, an der das laufende Anpassen hängt:

- Vor jedem Klick bleiben mindestens `react` Sekunden zum Reagieren. Die
  Wartezeit des Blocks zählt mit; die Reagierphase ist ihr letztes Stück.
- Wer darin die Maus bewegt, platziert: der Countdown hält an, unbegrenzt.
- In der regulären Wartezeit DAVOR ist eine Mausbewegung keine Absicht — man
  sieht ins Studio, liest etwas nach. Erst wenn die Reagierphase beginnt, zählt
  es: wer dann gerade im Spiel unterwegs ist, platziert schon.
"""

from typing import Callable, Optional

# Wie weit sich der Zeiger bewegen darf, ohne dass es als Platzieren gilt. Eine
# optische Maus zittert, und ein Stoss am Tisch ist keine Absicht.
MOVE_TOLERANCE = 6
# „Gerade unterwegs“: so lange liegt die letzte Bewegung höchstens zurück.
RECENT_MOVE = 3.0


def _away(a, b, tolerance: int) -> bool:
    return abs(a[0] - b[0]) > tolerance or abs(a[1] - b[1]) > tolerance


class Reaction:
    """Ein Punkt, an dem der Lauf gerade steht — mit Wartezeit und Reagierphase."""

    def __init__(self, now: float, delay: float = 0.0, react: float = 0.0,
                 open_end: bool = True) -> None:
        delay = max(0.0, delay)
        react = max(0.0, react)
        # Ende der Wartezeit des BLOCKS: auch wer mit ESC verzichtet, wartet sie
        # zu Ende, sonst klickt der Lauf in ein Menü, das noch gar nicht offen ist.
        self.delay_end = now + delay
        self.end = now + max(delay, react)
        self.window = self.end - react
        # Ob eine Bewegung auch nach `end` noch als Platzieren zählt. Vor einem
        # Klick ja (dort läuft nur noch die Farbprüfung); beim Warten auf eine
        # Farbe nein — das kann Minuten dauern, s. `busy()`.
        self.open_end = open_end
        self.placing = False
        self.entered = False
        self.origin: Optional[tuple] = None
        self.cursor: Optional[tuple] = None
        self.moved_at: Optional[float] = None

    def anchor(self, cursor) -> None:
        """Der Zeiger wurde gerade hingesetzt: ab hier wird Bewegung gemessen."""
        self.origin = self.cursor = cursor
        self.moved_at = None

    def shift(self, seconds: float) -> None:
        """Eine Pause: alles, was noch kommt, rückt nach hinten."""
        self.delay_end += seconds
        self.window += seconds
        self.end += seconds

    def skip_wait(self, now: float) -> None:
        """CTRL+ALT+K in der Wartezeit: sie ist um, die Reagierphase beginnt."""
        if now < self.window:
            self.delay_end, self.end = now, now + (self.end - self.window)
            self.window = now

    def _moved(self) -> bool:
        return (self.origin is not None and self.cursor is not None
                and _away(self.cursor, self.origin, MOVE_TOLERANCE))

    def busy(self, now: float, in_game: Callable) -> bool:
        """Ist der Nutzer gerade im SPIEL mit der Maus unterwegs?"""
        return bool(self._moved() and self.moved_at is not None
                    and now - self.moved_at <= RECENT_MOVE and in_game(*self.cursor))

    def track(self, now: float, cursor, in_game: Callable) -> bool:
        """Nimmt die Mausposition auf. True = der Zeiger gehört wieder hingesetzt.

        Das ist genau einmal möglich: wenn die Reagierphase beginnt und die Maus
        in der Wartezeit davor woanders hin ist (etwa ins Studio).
        """
        if cursor is not None:
            if self.origin is None:
                self.anchor(cursor)
            elif _away(cursor, self.cursor, 2):
                self.cursor, self.moved_at = cursor, now
        if self.placing or now < self.window:
            return False
        if not self.entered:
            self.entered = True
            if not self._moved():
                return False
            self.placing = self.busy(now, in_game)
            return not self.placing
        if self._moved() and (self.open_end or now < self.end):
            self.placing = True
        return False
