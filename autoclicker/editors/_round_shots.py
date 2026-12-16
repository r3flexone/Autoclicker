"""Vorher/Nachher-Bilder der Klick-Runde — nur für diese eine Runde.

Gewünscht am 16.12.2026: „dann sehe ich gleich, ob es geklappt hat oder nicht“,
und mit sichtbarem Mauszeiger. Je geprüftem Punkt zwei Ausschnitte derselben
Stelle: kurz vor dem Klick und kurz danach. Sie liegen in `.reclick-shots/`
neben `.reclick.json`, gehören zu keiner Sequenz, gehen in keinen Export, und
die nächste Runde räumt sie weg.

Der Zeiger wird GEZEICHNET: eine Bildschirmaufnahme enthält ihn nicht. Er steht
auf beiden Bildern dort, wo geklickt wurde — beim Nachher-Bild ist der echte
womöglich schon auf dem Weg zum nächsten Punkt.
"""

import threading
import time
from pathlib import Path
from typing import Optional

from ..config import RECLICK_SHOTS_DIR
from ..imaging import take_screenshot
from ..winapi import get_virtual_desktop

# 16:9 und gross genug, um zu erkennen, in welchem Menü die Stelle liegt.
WIDTH, HEIGHT = 480, 270
# So lange nach dem Klick wird nachgesehen: das Spiel braucht einen Moment, um
# zu reagieren, und der nächste Klick soll noch nicht passiert sein.
AFTER_DELAY = 0.6
# Älter darf die laufende Aufnahme nicht sein, um als „vorher“ zu gelten.
FRESH = 1.3

# Umriss des Standardzeigers, Spitze auf (0, 0).
_POINTER = ((0, 0), (0, 22), (5, 17), (9, 26), (13, 24), (9, 15), (16, 15))
_HIT = (74, 222, 128)
_OLD = (251, 113, 133)


def _clamp(center: int, size: int, low: int, high: int) -> int:
    """Anfang eines Ausschnitts der Länge `size`, der im Desktop bleibt."""
    start = center - size // 2
    if high - low <= size:
        return low
    return max(low, min(start, high - size))


def region_around(x: int, y: int) -> tuple:
    """Der Ausschnitt um eine Stelle, an den Desktopkanten hereingeschoben."""
    desktop = get_virtual_desktop()
    if not desktop:
        left, top = x - WIDTH // 2, y - HEIGHT // 2
    else:
        left = _clamp(x, WIDTH, desktop[0], desktop[2])
        top = _clamp(y, HEIGHT, desktop[1], desktop[3])
    return left, top, left + WIDTH, top + HEIGHT


def _inside(region, spot, margin: int = 0) -> bool:
    return (region[0] + margin <= spot[0] < region[2] - margin
            and region[1] + margin <= spot[1] < region[3] - margin)


def annotate(image, region, spot, old=None, gone=False):
    """Zeichnet Klickstelle, Zeiger und (wenn im Bild) die alte Stelle ein.

    `gone`: hier wird nicht mehr geklickt — dann nur das Kreuz der alten Stelle.
    """
    from PIL import ImageDraw
    marked = image.convert("RGB")
    draw = ImageDraw.Draw(marked)
    moved = old is not None and tuple(old) != tuple(spot) and _inside(region, old)
    if gone or moved:
        old = spot if gone else old
        ox, oy = old[0] - region[0], old[1] - region[1]
        # Erst dunkel und breiter, dann die Farbe: auf jedem Untergrund zu sehen.
        for width, color in ((5, (0, 0, 0)), (2, _OLD)):
            draw.line((ox - 9, oy - 9, ox + 9, oy + 9), fill=color, width=width)
            draw.line((ox - 9, oy + 9, ox + 9, oy - 9), fill=color, width=width)
    if gone:
        return marked
    x, y = spot[0] - region[0], spot[1] - region[1]
    for radius, width, color in ((21, 4, (0, 0, 0)), (20, 2, _HIT)):
        draw.ellipse((x - radius, y - radius, x + radius, y + radius),
                     outline=color, width=width)
    draw.polygon([(x + dx, y + dy) for dx, dy in _POINTER],
                 fill=(255, 255, 255), outline=(0, 0, 0))
    return marked


class RoundShots:
    """Die Bilder EINER Runde. Gerufen aus dem Lauf und aus der Hauptschleife."""

    def __init__(self, folder=None) -> None:
        self.folder = Path(folder or RECLICK_SHOTS_DIR)
        self._lock = threading.Lock()
        self._files: dict = {}          # Punkt-ID (oder Scan) → {"before", "after"}
        self._count = 0
        # Im Namen, damit er auch über Runden hinweg nur einmal vorkommt.
        self._round = int(time.time())
        self._rolling: Optional[tuple] = None      # (Zeit, Region, Bild)
        self._awaiting: Optional[tuple] = None     # (Punkt-ID, Region, Stelle, alt)
        self._due: Optional[tuple] = None          # (Zeitpunkt, *_awaiting)
        self.clear()

    def clear(self) -> None:
        """Die Bilder der vorigen Runde wegräumen."""
        try:
            for file in self.folder.glob("*.png"):
                file.unlink(missing_ok=True)
        except OSError:
            pass

    def names(self, point_id) -> dict:
        with self._lock:
            return dict(self._files.get(point_id, {}))

    def add(self, key, kind: str, image) -> None:
        """Ein fertiges Bild, das zu keinem Punkt gehört (die Slots eines Scans)."""
        with self._lock:
            self._write(key, "scan", kind, image)

    def forget(self, point_id: int) -> None:
        """Zurück: der Punkt ist wieder ungeprüft, seine Bilder gelten nicht mehr."""
        with self._lock:
            self._files.pop(point_id, None)
            if self._awaiting and self._awaiting[0] == point_id:
                self._awaiting = None
            if self._due and self._due[1] == point_id:
                self._due = None

    def roll(self, x: int, y: int, interval: float) -> None:
        """Hält ein frisches Bild um den Zeiger bereit.

        **Der Klick des Nutzers geht ans Spiel, bevor der Lauf davon erfährt.**
        Erst dann aufgenommen, zeigte das Vorher-Bild womöglich schon das
        nächste Menü. Deshalb liegt immer eines bereit.
        """
        now = time.monotonic()
        with self._lock:
            if self._rolling and now - self._rolling[0] < interval:
                return
        region = region_around(x, y)
        image = take_screenshot(region)
        with self._lock:
            self._rolling = (now, region, image) if image is not None else None

    def before(self, point_id: int, spot, old=None, gone: bool = False) -> None:
        """Das Vorher-Bild zur Stelle, an der gleich (oder eben) geklickt wird.

        `gone`: der Knopf ist weg — ein Nachher gibt es dann nicht.
        """
        spot = (int(spot[0]), int(spot[1]))
        with self._lock:
            rolling, self._rolling = self._rolling, None
        if (rolling is not None and time.monotonic() - rolling[0] <= FRESH
                and _inside(rolling[1], spot, 40)):
            _taken, region, image = rolling
        else:
            region = region_around(*spot)
            image = take_screenshot(region)
        with self._lock:
            self._files.pop(point_id, None)
            self._awaiting = None if gone else (point_id, region, spot, old)
            self._save(point_id, "before", image, region, spot, old, gone)

    def clicked(self, point_id: int) -> None:
        """Die Stelle ist geklickt: in `AFTER_DELAY` wird nachgesehen."""
        with self._lock:
            if self._awaiting is None or self._awaiting[0] != point_id:
                return
            self._due = (time.monotonic() + AFTER_DELAY, *self._awaiting)
            self._awaiting = None

    def tick(self, force: bool = False) -> bool:
        """Nimmt ein fälliges Nachher-Bild auf. True = es kam eines dazu.

        `force`: sofort, weil gleich der nächste Klick kommt — danach zeigte das
        Bild dessen Wirkung und nicht mehr die von diesem.
        """
        with self._lock:
            if self._due is None or (not force and time.monotonic() < self._due[0]):
                return False
            _when, point_id, region, spot, old = self._due
            self._due = None
        image = take_screenshot(region)
        with self._lock:
            return self._save(point_id, "after", image, region, spot, old)

    def finish(self, stop_event=None) -> None:
        """Am Ende des Laufs: auf das letzte Nachher-Bild warten."""
        with self._lock:
            rest = self._due[0] - time.monotonic() if self._due else 0.0
        if rest > 0:
            (stop_event or threading.Event()).wait(rest)
        self.tick(force=True)

    def _save(self, point_id: int, kind: str, image, region, spot, old,
              gone: bool = False) -> bool:
        """Beschriftet und schreibt. Ein Bild ist Beiwerk: scheitert es, fehlt es."""
        if image is None:
            return False
        try:
            marked = annotate(image, region, spot, old, gone)
        except (OSError, ValueError, TypeError, AttributeError, ImportError):
            return False
        return self._write(point_id, point_id, kind, marked)

    def _write(self, key, label, kind: str, image) -> bool:
        self._count += 1
        # Jeder Name kommt genau einmal vor: die Seite merkt sich Bilder daran.
        name = f"{self._round}-{self._count:03d}-{label}-{kind}.png"
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            image.save(self.folder / name)
        except (OSError, ValueError, AttributeError):
            return False
        self._files.setdefault(key, {})[kind] = name
        return True
