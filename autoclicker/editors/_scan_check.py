"""Warum ein Item-Scan nichts findet: ein Bild gegen die Slots des Scans halten.

Nur Rechnung, kein Zustand und kein Bildschirm — wer fragt (die Klick-Runde,
`_round_scans.py`), bringt das Bild mit. Alle Stellen sind Bildschirm-Pixel;
`origin` sagt, wo die linke obere Ecke des Bildes liegt.

Gemessen am 16.12.2026 an einem Scan mit 26 Slots, dessen Fenster nach einem
Spiel-Update 14 statt 13 Spalten zeigte (Raster 79×94 → 76×90): ein Versatz bis
2 px kostet keinen Treffer, ab 5 px findet der Scan nichts mehr. Bekannte Items
kamen auf 91–100 %, fremde auf höchstens 70 %.
"""

from collections import Counter
from dataclasses import dataclass
from statistics import median

from .scan_services import RegridPlan, detect_slots_in_image, measure_grid, regrid_slots, slot_mask

# Was der Vergleich sagt. EMPTY: nirgends ein Slot zu sehen. FITS: sie liegen,
# wo der Scan sie sucht. MOVED: woanders, und der Plan sagt wohin. UNCLEAR: man
# sieht Slots, aber nicht sicher, welcher welcher ist.
EMPTY, FITS, MOVED, UNCLEAR = "empty", "fits", "moved", "unclear"

# So weit darf ein gefundener Slot neben dem gespeicherten liegen.
FIT_TOLERANCE = 3
# Enger als die Slot-Suche im Studio: dort sagt der Nutzer, wo das Inventar
# liegt, hier wird das ganze Fenster abgesucht — und mit den dortigen 50 galten
# auch die Ausrüstungsplätze daneben als Slots.
HUE_TOLERANCE, SV_TOLERANCE = 10, 30
# Anteil der Slotfarbe in einer Rasterzelle: ein belegter Slot hatte mindestens
# 13 %, ein Feld ohne Slot höchstens 1,4 %. Dazwischen liegt keine Antwort.
SHARE_SLOT, SHARE_NONE = 0.06, 0.02
# Ab dieser Ähnlichkeit ist es vermutlich doch das Item (fremde: höchstens 0,70).
NEAR_MISS = 0.75


@dataclass(frozen=True)
class SlotCheck:
    """Das Ergebnis. `found` sind die sichtbaren Slots, `text` die Begründung."""
    verdict: str
    found: tuple = ()
    plan: RegridPlan | None = None
    text: str = ""


def _center(region) -> tuple:
    return (region[0] + region[2]) / 2, (region[1] + region[3]) / 2


def _near(region, others, tolerance: float) -> bool:
    x, y = _center(region)
    return any(abs(x - cx) <= tolerance and abs(y - cy) <= tolerance
               for cx, cy in map(_center, others))


def slot_color(slots) -> tuple | None:
    """Die Hintergrundfarbe, die die meisten Slots des Scans tragen."""
    colors = Counter(tuple(slot.slot_color) for slot in slots if slot.slot_color)
    return colors.most_common(1)[0][0] if colors else None


def _groups(regions: list, width: float, height: float) -> list:
    """Zerlegt die Funde in zusammenhängende Flächen (Inventar, Shop, …)."""
    rest, groups = list(regions), []
    while rest:
        group, queue = [], [rest.pop()]
        while queue:
            current = queue.pop()
            group.append(current)
            x, y = _center(current)
            near = [r for r in rest if abs(_center(r)[0] - x) <= 2.6 * width
                    and abs(_center(r)[1] - y) <= 2.2 * height]
            rest = [r for r in rest if r not in near]
            queue += near
        groups.append(group)
    return groups


def _distance(group: list, slots: list) -> float:
    """Wie weit die linke obere Ecke der Fläche von der des Scans entfernt ist."""
    gx, gy = min(r[0] for r in group), min(r[1] for r in group)
    sx, sy = min(r[0] for r in slots), min(r[1] for r in slots)
    return ((gx - sx) ** 2 + (gy - sy) ** 2) ** 0.5


def _choose_group(groups: list, regions: list) -> tuple:
    """`(Fläche, eindeutig?)` — die grösste; bei vergleichbaren die nächste."""
    largest = max(len(g) for g in groups)
    candidates = sorted((g for g in groups if 2 * len(g) >= largest),
                        key=lambda g: _distance(g, regions))
    if len(candidates) < 2:
        return candidates[0], True
    first, second = (_distance(g, regions) for g in candidates[:2])
    return candidates[0], second >= 2 * max(first, 1.0)


def find_slots(image, origin, slots) -> tuple:
    """`(sichtbare Slots, Text)` — der Text sagt, warum es nicht eindeutig ist.

    Die Suche findet Rechtecke in Slotfarbe. Verdeckt ein Item seinen Slot fast
    ganz, fehlt er dort; deshalb wird danach jede Zelle des Rasters samt ihrem
    Rand am Anteil der Slotfarbe geprüft. Ohne das begänne das Raster eine
    Spalte zu spät, und jeder Slot rückte um eine Stelle.
    """
    color = slot_color(slots)
    if color is None:
        return (), ""
    left, top = origin
    rects, _bgr = detect_slots_in_image(image, color, HUE_TOLERANCE, sv_tolerance=SV_TOLERANCE)
    found = [(left + x, top + y, left + x + w, top + y + h) for x, y, w, h in rects
             if 2 * w * h <= image.width * image.height]
    regions = [slot.scan_region for slot in slots]
    width = median(r[2] - r[0] for r in regions)
    height = median(r[3] - r[1] for r in regions)
    # Ein Update skaliert vielleicht, es verdoppelt nicht: was ganz anders
    # gross ist, ist kein Slot dieses Scans.
    found = [r for r in found if 0.7 * width <= r[2] - r[0] <= 1.5 * width
             and 0.7 * height <= r[3] - r[1] <= 1.5 * height]
    if not found:
        return (), ""
    group, unique = _choose_group(_groups(found, width, height), regions)
    if not unique:
        return tuple(group), ("Im Fenster gibt es mehrere Flächen mit gleichen Slots — "
                              "welche das Inventar ist, ist nicht sicher.")
    return _complete(group, slot_mask(image, color, HUE_TOLERANCE, SV_TOLERANCE), origin)


def _share(mask, region, origin) -> float:
    """Anteil der Slotfarbe in einer Zelle; ausserhalb des Bildes 0."""
    x1, y1 = round(region[0] - origin[0]), round(region[1] - origin[1])
    x2, y2 = round(region[2] - origin[0]), round(region[3] - origin[1])
    part = mask[max(0, y1):max(0, y2), max(0, x1):max(0, x2)]
    return float(part.mean()) / 255 if part.size else 0.0


def _complete(group: list, mask, origin) -> tuple:
    """Ergänzt Rasterzellen, die die Rechteck-Suche übersehen hat."""
    grid = measure_grid(group)
    if grid is None or grid.misfits or not grid.step_y:
        return tuple(group), ""
    width = median(r[2] - r[0] for r in group)
    height = median(r[3] - r[1] for r in group)
    cells = dict(zip(grid.cells, group))

    def region(row, col):
        x, y = grid.x + col * grid.step_x, grid.y + row * grid.step_y
        return (round(x - width / 2), round(y - height / 2),
                round(x + width / 2), round(y + height / 2))

    open_cells = [(row, col) for row in range(-1, grid.rows + 1)
                  for col in range(-1, grid.columns + 1)]
    seen, unsure = set(cells), 0
    while open_cells:
        cell = open_cells.pop()
        if cell in seen:
            continue
        seen.add(cell)
        share = _share(mask, region(*cell), origin)
        if share >= SHARE_SLOT:
            cells[cell] = region(*cell)
            row, col = cell
            open_cells += [(row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1)]
        elif share > SHARE_NONE:
            unsure += 1
    text = ("Am Rand des Inventars ist nicht sicher zu erkennen, ob dort noch ein "
            "Slot liegt.") if unsure else ""
    return tuple(cells[c] for c in sorted(cells)), text


def check_slots(image, origin, slots) -> SlotCheck:
    """Liegen die Slots noch, wo der Scan sie sucht — und wenn nicht, wo?"""
    slots = [slot for slot in slots if slot.scan_region]
    if not slots:
        return SlotCheck(UNCLEAR, text="Der Scan hat keine Slots mit einer Fläche.")
    found, doubt = find_slots(image, origin, slots)
    if not found:
        return SlotCheck(EMPTY)
    regions = [slot.scan_region for slot in slots]
    fitting = sum(1 for region in found if _near(region, regions, FIT_TOLERANCE))
    # Eine Spalte mehr als früher stört nicht, solange der Rest sitzt.
    if fitting * 10 >= len(found) * 8 or fitting == len(regions):
        return SlotCheck(FITS, found)
    if doubt:
        return SlotCheck(UNCLEAR, found, text=doubt)
    plan = regrid_slots(slots, list(found))
    if isinstance(plan, str):
        return SlotCheck(UNCLEAR, found, text=plan)
    targets = [region for _slot, region, _click in plan.moves]
    loose = sum(1 for region in targets if _near(region, found, plan.new.step_x / 2)
                and not _near(region, found, FIT_TOLERANCE))
    if loose:
        return SlotCheck(UNCLEAR, found, text="Die gefundenen Slots liegen nicht "
                                              "gleichmässig genug für ein Raster.")
    return SlotCheck(MOVED, found, plan)


def occupied(slots, found) -> list:
    """Die Slots, an denen gerade wirklich einer zu sehen ist."""
    return [slot for slot in slots if slot.scan_region
            and _near(slot.scan_region, found,
                      (slot.scan_region[2] - slot.scan_region[0]) / 2)]
