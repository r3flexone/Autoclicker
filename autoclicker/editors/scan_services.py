"""Gemeinsame, GUI-freie Dienste für alle Scan-Editoren.

Konsolen-Editor und Sequence Studio dürfen unterschiedliche Oberflächen haben,
aber Geometrie und Bilderkennung müssen dieselben Ergebnisse liefern.
"""

from dataclasses import dataclass
from statistics import median

from ..persistence import active_templates_dir


def save_template(state, img, template_file: str):
    """Schreibt `img` als `template_file` in den Vorlagenordner der Sequenz.

    Legt den Ordner an und gibt den Pfad zurück. Den Dateinamen bestimmt der
    Aufrufer: die Item-Editoren nehmen einen freien (`free_template_file`), der
    Boss- und Icon-Editor überschreibt die Vorlage des eigenen Eintrags.
    """
    path = active_templates_dir(state) / template_file
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return path


def map_point_between_rects(point: tuple[int, int], source_rect: tuple,
                            target_rect: tuple) -> tuple[int, int]:
    """Überträgt einen Punkt proportional von einem Fensterrechteck ins andere.

    Bei gleicher Grösse ist das eine reine Verschiebung. Ändert sich die
    Fenstergrösse, bleibt die relative Lage im Client-Bereich erhalten.
    """
    sx1, sy1, sx2, sy2 = (int(v) for v in source_rect)
    tx1, ty1, tx2, ty2 = (int(v) for v in target_rect)
    sw, sh = sx2 - sx1, sy2 - sy1
    tw, th = tx2 - tx1, ty2 - ty1
    if sw <= 0 or sh <= 0 or tw <= 0 or th <= 0:
        raise ValueError("Fensterrechteck ohne Fläche")
    x, y = int(point[0]), int(point[1])
    return (
        tx1 + round((x - sx1) * tw / sw),
        ty1 + round((y - sy1) * th / sh),
    )


def map_region_between_rects(region: tuple[int, int, int, int], source_rect: tuple,
                             target_rect: tuple) -> tuple[int, int, int, int]:
    """Überträgt beide Ecken einer Bildschirmregion zwischen Fensterlagen."""
    left, top = map_point_between_rects((region[0], region[1]), source_rect, target_rect)
    right, bottom = map_point_between_rects((region[2], region[3]), source_rect, target_rect)
    return (min(left, right), min(top, bottom),
            max(left, right), max(top, bottom))


@dataclass(frozen=True)
class SlotGrid:
    """Ein Inventar-Raster, gemessen an Slot-Rechtecken.

    `x`/`y` sind die Mitte der ersten Zelle, `cells` die (Reihe, Spalte) jedes
    Rechtecks in der Reihenfolge der Eingabe, `misfits` wie viele nicht auf
    einem Knoten liegen. `step_y` ist None, wenn nur eine Reihe zu sehen war.
    """
    x: float
    y: float
    step_x: float
    step_y: float | None
    columns: int
    rows: int
    cells: tuple
    misfits: int


def measure_grid(regions: list) -> SlotGrid | None:
    """Misst das Raster, auf dem `regions` (x1, y1, x2, y2) liegen — oder None.

    None, wenn kein Abstand zu messen ist: es braucht zwei Slots nebeneinander.
    Zwei Slots, die eine Lücke trennt, zählen nicht als Abstand (alles über
    dem 1,5-Fachen des kleinsten).
    """
    if len(regions) < 2:
        return None
    centers = [((r[0] + r[2]) / 2, (r[1] + r[3]) / 2) for r in regions]
    width = median(r[2] - r[0] for r in regions)
    height = median(r[3] - r[1] for r in regions)
    rows: list = []
    for index in sorted(range(len(centers)), key=lambda i: centers[i][1]):
        if rows and centers[index][1] - centers[rows[-1][0]][1] <= height / 2:
            rows[-1].append(index)
        else:
            rows.append([index])
    gaps = []
    for row in rows:
        xs = sorted(centers[i][0] for i in row)
        gaps += [b - a for a, b in zip(xs, xs[1:]) if b - a > width / 2]
    if not gaps:
        return None
    step_x = median(g for g in gaps if g <= 1.5 * min(gaps))
    row_y = [median(centers[i][1] for i in row) for row in rows]
    step_y = median(b - a for a, b in zip(row_y, row_y[1:])) if len(rows) > 1 else None
    x0 = min(c[0] for c in centers)
    x0, step_x = _fit_line([cx for cx, _ in centers], x0, step_x)
    y0 = row_y[0]
    if step_y:
        y0, step_y = _fit_line([cy for _, cy in centers], y0, step_y)
    cells, misfits = [], 0
    for cx, cy in centers:
        col = round((cx - x0) / step_x)
        row = round((cy - y0) / step_y) if step_y else 0
        if (abs(cx - (x0 + col * step_x)) > step_x / 4
                or (step_y and abs(cy - (y0 + row * step_y)) > step_y / 4)):
            misfits += 1
        cells.append((row, col))
    return SlotGrid(x=x0, y=y0, step_x=step_x, step_y=step_y,
                    columns=max(c for _, c in cells) + 1,
                    rows=max(r for r, _ in cells) + 1,
                    cells=tuple(cells), misfits=misfits)


def _fit_line(pixels: list, start: float, step: float) -> tuple:
    """Ausgleichsgerade durch `(Zelle, Pixel)` — `(Anfang, Weite)`.

    Der Median einzelner Abstände ist eine ganze Zahl; ein halber Pixel
    daneben sind an der 13. Spalte sechs, und ab fünf erkennt der Scan nichts.
    Was weit neben dem Raster liegt (ein Menü), zieht die Gerade nicht mit.
    """
    pairs = [(round((p - start) / step), p) for p in pixels]
    pairs = [(c, p) for c, p in pairs if abs(p - (start + c * step)) <= step / 4]
    n = len(pairs)
    mean_c = sum(c for c, _ in pairs) / n
    mean_p = sum(p for _, p in pairs) / n
    spread = sum((c - mean_c) ** 2 for c, _ in pairs)
    if not spread:
        return start, step
    step = sum((c - mean_c) * (p - mean_p) for c, p in pairs) / spread
    return mean_p - step * mean_c, step


def _room_outside(grid: SlotGrid, area) -> str:
    """Welche Seite des Suchbereichs noch Platz für eine ganze Zelle hat — oder "".

    Das Raster kennt nur, was gefunden wurde: fehlt eine Randspalte in JEDER
    Reihe (belegte Slots, die die Suche nicht als Hintergrund erkennt),
    beginnt es eine Spalte zu spät oder zählt eine zu wenig — und im
    Lesefluss rückte jeder Slot um eine Stelle. Ob dort etwas fehlt, sagt nur
    der Bereich, den man um das Inventar gezogen hat. Die rechte Seite zählt
    erst ab zwei Reihen (eine einzelne Reihe darf kürzer sein), die untere nie
    (die letzte Reihe darf es auch).
    """
    if area is None:
        return ""
    left, top, right, _bottom = area
    half_w = grid.step_x / 2
    if grid.x - grid.step_x - half_w >= left:
        return "links"
    if grid.rows > 1 and grid.x + grid.columns * grid.step_x + half_w <= right:
        return "rechts"
    if grid.step_y and grid.y - grid.step_y - grid.step_y / 2 >= top:
        return "oben"
    return ""


def regrid_centers(old_regions: list, found_regions: list, area=None):
    """Neue Mitten für `old_regions` auf dem Raster von `found_regions`.

    `(Mitten, altes Raster, neues Raster, Spalten, Hinweis)` — oder ein Text,
    warum es nicht geht. Ein Inventar füllt sich zeilenweise: passen nach
    einem Umbau 14 statt 13 Slots in eine Reihe, liegt der 14. Platz am Ende
    der ersten Reihe statt vorn in der zweiten. Gezählt wird deshalb die
    Stelle im Lesefluss (Reihe × Spalten + Spalte), nicht (Reihe, Spalte).
    Wie viele Slots in eine Reihe passen, zeigt nur eine VOLLE Reihe — und
    voll ist jede, unter der noch eine belegt ist.
    """
    old = measure_grid(old_regions)
    if old is None:
        return "Die Slots des Scans bilden kein Raster (es braucht zwei nebeneinander)."
    if old.misfits:
        return (f"{old.misfits} Slot(s) des Scans liegen neben dem Raster — "
                "nachziehen geht nur bei gleichmässigen Abständen.")
    new = measure_grid(found_regions)
    if new is None:
        return ("Zu wenige belegte Slots gefunden — es braucht mindestens zwei "
                "nebeneinander. Inventar füllen und neu aufnehmen.")
    if new.misfits > max(1, len(found_regions) // 10):
        return (f"{new.misfits} der {len(found_regions)} gefundenen Slots liegen "
                "nicht auf einem Raster — ist ausser dem Inventar etwas in "
                "derselben Farbe im Bild?")
    side = _room_outside(new, area)
    if side:
        return (f"Im Bereich ist {side} Platz für eine weitere Spalte bzw. Reihe, "
                "aber dort wurde kein Slot gefunden — fehlt sie, rückte jeder Slot "
                "um eine Stelle. Bereich enger um das Inventar ziehen, oder die "
                "Slots dort leeren und neu aufnehmen.")
    hint = ""
    columns = new.columns
    if new.rows < 2:
        columns = max(new.columns, old.columns)
        hint = (f" Nur eine Reihe belegt: wie viele Slots in eine Reihe passen, "
                f"ist nicht zu sehen — {columns} angenommen.")
    step_y = new.step_y or (old.step_y * new.step_x / old.step_x if old.step_y else 0)
    centers = []
    for row, col in old.cells:
        r, c = divmod(row * old.columns + col, columns)
        # Nicht auf ganze Pixel: die Mitte eines 57 hohen Slots liegt auf einem
        # halben, gerundet rückte er um einen.
        centers.append((round(new.x + c * new.step_x, 2), round(new.y + r * step_y, 2)))
    return centers, old, new, columns, hint


# Unter dieser Abweichung der Rasterweite bleibt die Slot-Grösse, wie sie ist:
# die Weite wird an ganzen Pixeln gemessen (79 oder 80), und ein Slot, der
# davon jedes Mal um einen Pixel wüchse, verlöre die Passung zu seinen Vorlagen.
# Bis zum 16.12.2026 stand hier 0,05 — ein Inventar, das nach einem Update 3,8 %
# kleiner war (79 → 76), behielt die alte Slot-Grösse und damit fremde Ränder.
REGRID_SAME_SCALE = 0.02


@dataclass(frozen=True)
class RegridPlan:
    """Was das Nachziehen mit den Slots täte — gerechnet, noch nicht angewandt.

    `moves` sind `(Slot, neue Region, neuer Klickpunkt)` in der Reihenfolge der
    Eingabe; `scale` ist 1.0, solange die Rasterweite gleich geblieben ist.
    """
    moves: tuple
    old: SlotGrid
    new: SlotGrid
    columns: int
    scale: float
    hint: str


def regrid_slots(slots: list, found_regions: list, area=None):
    """Zieht `slots` (ItemSlot) auf das Raster von `found_regions` — oder ein Text.

    Nach einem Umbau (anderes Fenster, Spiel-Update) stimmt keine Stelle mehr,
    und ein gemeinsamer Versatz hilft nicht: passen 14 statt 13 Slots in eine
    Reihe, rückt jeder um eine andere Strecke. Gerechnet wird über
    `regrid_centers()`; jeder Slot behält seine Grösse (bei anderer Rasterweite
    mitskaliert) und seinen Klickpunkt relativ zur Mitte — der ist womöglich
    bewusst aus der Mitte gesetzt. `area` ist der Suchbereich (x1, y1, x2, y2);
    hat er neben dem Gefundenen Platz für eine ganze Zelle, wird abgesagt
    (`_room_outside()`).
    """
    slots = [slot for slot in slots if slot.scan_region]
    result = regrid_centers([slot.scan_region for slot in slots], found_regions, area)
    if isinstance(result, str):
        return result
    centers, old, new, columns, hint = result
    scale = new.step_x / old.step_x
    if abs(scale - 1) < REGRID_SAME_SCALE:
        scale = 1.0
    moves = []
    for slot, (cx, cy) in zip(slots, centers):
        x1, y1, x2, y2 = slot.scan_region
        width, height = round((x2 - x1) * scale), round((y2 - y1) * scale)
        left, top = round(cx - width / 2), round(cy - height / 2)
        region = (left, top, left + width, top + height)
        if slot.click_pos:
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            click = (round(cx + (slot.click_pos[0] - mx) * scale),
                     round(cy + (slot.click_pos[1] - my) * scale))
        else:
            click = (round(cx), round(cy))
        moves.append((slot, region, click))
    return RegridPlan(moves=tuple(moves), old=old, new=new, columns=columns,
                      scale=scale, hint=hint)


def remember_photo(path, image, left: int, top: int) -> bool:
    """Legt den gemerkten Bildschirm eines Scans ab.

    Der Ursprung steht IM PNG (Text-Chunk), nicht in einer Datei daneben: zwei
    Dateien, die zusammengehören, laufen irgendwann auseinander, und dann sind
    alle Koordinaten um einen Monitor verschoben.
    """
    try:
        from PIL import PngImagePlugin
        info = PngImagePlugin.PngInfo()
        info.add_text("left", str(int(left)))
        info.add_text("top", str(int(top)))
        path.parent.mkdir(parents=True, exist_ok=True)
        image.save(path, "PNG", pnginfo=info)
    except (ImportError, OSError, ValueError):
        return False      # ein fehlendes Erinnerungsbild ist kein Grund zu stören
    return True


def crop_screen_region(source_img, region: tuple[int, int, int, int],
                       origin: tuple[int, int]):
    """Schneidet eine Bildschirmregion sicher aus einem aufgenommenen Bild."""
    left, top = origin
    x1 = max(0, region[0] - left)
    y1 = max(0, region[1] - top)
    x2 = min(source_img.width, region[2] - left)
    y2 = min(source_img.height, region[3] - top)
    if x2 <= x1 or y2 <= y1:
        return None
    return source_img.crop((x1, y1, x2, y2))


def _hue_intervals(hue: int, tolerance: int) -> list[tuple[int, int]]:
    """Liefert Hue-Bereiche im zyklischen OpenCV-Bereich 0..179."""
    hue = int(hue) % 180
    tolerance = max(0, min(179, int(tolerance)))
    if tolerance >= 179:
        return [(0, 179)]

    lower, upper = hue - tolerance, hue + tolerance
    if lower < 0:
        return [(0, upper), (180 + lower, 179)]
    if upper > 179:
        return [(lower, 179), (0, upper - 180)]
    return [(lower, upper)]


def _hsv_mask(hsv_img, hue: int, saturation: int, value: int,
              hue_tolerance: int, sv_tolerance: int):
    """Erzeugt eine HSV-Maske und berücksichtigt den Hue-Überlauf bei Rot."""
    import cv2
    import numpy as np

    sv_tolerance = max(0, int(sv_tolerance))
    sat_min = max(0, int(saturation) - sv_tolerance)
    sat_max = min(255, int(saturation) + sv_tolerance)
    val_min = max(0, int(value) - sv_tolerance)
    val_max = min(255, int(value) + sv_tolerance)

    mask = None
    for hue_min, hue_max in _hue_intervals(hue, hue_tolerance):
        part = cv2.inRange(
            hsv_img,
            np.array([hue_min, sat_min, val_min], dtype=np.uint8),
            np.array([hue_max, sat_max, val_max], dtype=np.uint8),
        )
        mask = part if mask is None else cv2.bitwise_or(mask, part)
    return mask


def _hsv_of(slot_color_rgb: tuple) -> tuple:
    """RGB → (Hue 0..180, Sättigung, Helligkeit), wie OpenCV zählt."""
    r, g, b = slot_color_rgb
    r_n, g_n, b_n = r / 255, g / 255, b / 255
    max_c, min_c = max(r_n, g_n, b_n), min(r_n, g_n, b_n)
    diff = max_c - min_c

    if diff == 0:
        hue = 0
    elif max_c == r_n:
        hue = (60 * ((g_n - b_n) / diff) + 360) % 360
    elif max_c == g_n:
        hue = (60 * ((b_n - r_n) / diff) + 120) % 360
    else:
        hue = (60 * ((r_n - g_n) / diff) + 240) % 360

    saturation = 0 if max_c == 0 else (diff / max_c) * 255
    value = max_c * 255
    return int(hue / 2), int(saturation), int(value)  # OpenCV Hue: 0-180


def slot_mask(img, slot_color_rgb: tuple, hsv_tolerance: int, sv_tolerance: int = 50):
    """Maske (0/255): wo das Bild die Hintergrundfarbe der Slots zeigt."""
    import cv2
    import numpy as np
    img_bgr = np.array(img)[:, :, ::-1].copy()
    hsv_img = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    return _hsv_mask(hsv_img, *_hsv_of(slot_color_rgb), hsv_tolerance, sv_tolerance)


def detect_slots_in_image(img, slot_color_rgb: tuple, hsv_tolerance: int,
                          verbose: bool = False, sv_tolerance: int = 50):
    """Findet Slot-Rechtecke anhand ihrer Hintergrundfarbe.

    Das Ergebnis sind ``(x, y, width, height)`` relativ zum Bild, auf die
    Median-Grösse normalisiert und zeilenweise sortiert.
    """
    import cv2
    import numpy as np

    if verbose:
        print(f"  HSV: {_hsv_of(slot_color_rgb)}")
    img_bgr = np.array(img)[:, :, ::-1].copy()
    mask = slot_mask(img, slot_color_rgb, hsv_tolerance, sv_tolerance)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    detected = []
    for contour in contours:
        x, y, width, height = cv2.boundingRect(contour)
        if width >= 40 and height >= 40 and 0.5 < width / height < 2.0:
            detected.append((x, y, width, height))

    detected.sort(key=lambda slot: (slot[1] // 50, slot[0]))
    if len(detected) >= 2:
        median_width = sorted(slot[2] for slot in detected)[len(detected) // 2]
        median_height = sorted(slot[3] for slot in detected)[len(detected) // 2]
        normalized = []
        for x, y, width, height in detected:
            if 0.7 * median_width <= width <= 1.3 * median_width:
                new_x = x + (width - median_width) // 2
                new_y = y + (height - median_height) // 2
                normalized.append((new_x, new_y, median_width, median_height))
        detected = normalized

    return detected, img_bgr
