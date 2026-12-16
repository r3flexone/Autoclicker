"""Slots aufs neue Raster nachziehen (Scans-Reiter, Modus „Nachziehen").

Nach einem Umbau des Spielfensters stimmt keine Stelle mehr, und ein
gemeinsamer Versatz (`repair`, Kalibrieren) hilft nicht, sobald eine andere
Zahl Slots in eine Reihe passt: jeder Slot rückt dann um eine andere Strecke.
Gerechnet wird im Lesefluss — der 14. Platz liegt bei 14 Spalten am Ende der
ersten Reihe, nicht vorn in der zweiten.
"""
from ._harness import check, section

import os
import tempfile
from pathlib import Path

from autoclicker.editors.scan_services import (
    measure_grid, regrid_centers, regrid_slots)
from autoclicker.models import ItemSlot

section("Slots nachziehen: das Raster messen")


def _grid(columns, rows, x0=100, y0=50, step=80, size=60, count=None):
    """Rechtecke eines Inventars, Zeile für Zeile, `count` Stück."""
    count = columns * rows if count is None else count
    regions = []
    for index in range(count):
        row, col = divmod(index, columns)
        x, y = x0 + col * step, y0 + row * step
        regions.append((x, y, x + size, y + size))
    return regions


_g = measure_grid(_grid(13, 2))
check("13×2 Slots ergeben 13 Spalten und 2 Reihen",
      _g is not None and (_g.columns, _g.rows) == (13, 2))
check("die Rasterweite ist der Abstand der Mitten",
      _g.step_x == 80 and _g.step_y == 80 and _g.misfits == 0)
check("ein einzelner Slot ist kein Raster", measure_grid(_grid(1, 1)) is None)
# Eine Lücke (ein leerer, nicht gefundener Slot) ist kein doppelter Abstand.
_gap = _grid(5, 1)
del _gap[2]
_g = measure_grid(_gap)
check("eine Lücke in der Reihe verdoppelt die Rasterweite nicht",
      _g.step_x == 80 and _g.cells == ((0, 0), (0, 1), (0, 3), (0, 4)))
_odd = _grid(4, 2) + [(130, 90, 190, 150)]
check("ein Rechteck neben dem Raster zählt als Ausreisser",
      measure_grid(_odd).misfits == 1)

# Gemessen wird an ganzen Pixeln, der wahre Abstand ist oft krumm (79,4). Der
# Median sagt 79, und an der 13. Spalte fehlten dann fünf Pixel — genug, dass
# ein Scan nichts mehr erkennt.
_crooked = [(100 + round(c * 79.4), 50 + round(r * 93.3), 162 + round(c * 79.4),
             107 + round(r * 93.3)) for r in range(6) for c in range(13)]
_g = measure_grid(_crooked)
check("ein krummer Abstand stimmt noch in der letzten Spalte und Reihe",
      abs(_g.x + 12 * _g.step_x - (131 + 12 * 79.4)) < 1
      and abs(_g.y + 5 * _g.step_y - (78.5 + 5 * 93.3)) < 1)

section("Slots nachziehen: neue Mitten im Lesefluss")

# Der Fall, für den es das gibt: vorher 13 je Reihe, jetzt 14.
_res = regrid_centers(_grid(13, 2), _grid(14, 2, x0=40, y0=200, step=70))
check("13 → 14 Spalten wird gerechnet", not isinstance(_res, str))
_centers, _old, _new, _cols, _hint = _res
check("es gelten die 14 Spalten des neuen Rasters", _cols == 14 and _hint == "")
check("der erste Slot sitzt in der ersten neuen Zelle", _centers[0] == (70, 230))
check("der 14. Slot rückt ans Ende der ersten Reihe",
      _centers[13] == (70 + 13 * 70, 230))
check("der 15. Slot beginnt die zweite Reihe", _centers[14] == (70 + 0 * 70, 300))
check("der letzte (26.) Slot steht in Reihe 2 an Stelle 12",
      _centers[25] == (70 + 11 * 70, 300))

# Nur eine Reihe zu sehen: wie viele in eine Reihe passen, ist nicht messbar.
_res = regrid_centers(_grid(13, 2), _grid(5, 1, x0=40, y0=200, step=70))
check("bei einer einzigen Reihe gelten die alten Spalten — und es steht da",
      _res[3] == 13 and "Nur eine Reihe" in _res[4])
check("die Reihenhöhe wird dann mit der Rasterweite umgerechnet",
      _res[0][13] == (70, 230 + 70))

check("zu wenig Gefundenes ist eine Absage mit Abhilfe",
      "neu aufnehmen" in regrid_centers(_grid(13, 2), _grid(1, 1)))
_mess = _grid(4, 2) + [(130, 90, 190, 150), (210, 90, 270, 150)]
check("Gefundenes neben dem Raster ist eine Absage",
      "nicht auf einem Raster" in regrid_centers(_grid(13, 2), _mess))
check("ein Scan, dessen Slots kein Raster bilden, wird nicht gezogen",
      "neben dem Raster" in regrid_centers(_odd, _grid(4, 2)))

section("Slots nachziehen: eine fehlende Randspalte ist eine Absage")

# Das Raster kennt nur, was gefunden wurde. Fehlt eine Randspalte in JEDER
# Reihe (die Slots dort waren belegt und wurden nicht als Hintergrund
# erkannt), zählte es eine Spalte zu wenig oder finge eine zu spät an — und
# im Lesefluss rückte jeder Slot um eine Stelle. Ob dort etwas fehlt, sagt nur
# der Suchbereich.
_tight = (35, 195, 1015, 335)               # eng um 14 × 2 Zellen
check("ein volles Raster in einem engen Bereich geht durch",
      not isinstance(regrid_centers(_grid(13, 2), _grid(14, 2, x0=40, y0=200, step=70),
                                    _tight), str))
_res = regrid_centers(_grid(13, 2), _grid(13, 2, x0=40, y0=200, step=70), _tight)
check("fehlt rechts eine ganze Spalte, wird abgesagt",
      isinstance(_res, str) and "rechts" in _res)
_res = regrid_centers(_grid(13, 2), _grid(13, 2, x0=110, y0=200, step=70), _tight)
check("fehlt links eine ganze Spalte, wird abgesagt",
      isinstance(_res, str) and "links" in _res)
_res = regrid_centers(_grid(13, 2), _grid(14, 2, x0=40, y0=270, step=70),
                      (35, 195, 1015, 405))
check("fehlt oben eine ganze Reihe, wird abgesagt",
      isinstance(_res, str) and "oben" in _res)
check("unten darf etwas fehlen — die letzte Reihe ist oft nicht voll",
      not isinstance(regrid_centers(_grid(13, 2), _grid(14, 2, x0=40, y0=200, step=70),
                                    (35, 195, 1015, 600)), str))
check("eine einzelne Reihe darf rechts kürzer sein",
      not isinstance(regrid_centers(_grid(13, 2), _grid(5, 1, x0=40, y0=200, step=70),
                                    _tight), str))
check("ohne Bereich bleibt es bei der bisherigen Rechnung",
      not isinstance(regrid_centers(_grid(13, 2), _grid(13, 2, x0=40, y0=200, step=70)),
                     str))

section("Slots nachziehen: Grösse und Klickpunkt gehen mit")


def _slots(regions, click_offset=(0, 0)):
    out = []
    for index, (x1, y1, x2, y2) in enumerate(regions):
        cx, cy = (x1 + x2) // 2, (y1 + y2) // 2
        out.append(ItemSlot(name=f"Slot {index + 1}", scan_region=(x1, y1, x2, y2),
                            click_pos=(cx + click_offset[0], cy + click_offset[1]),
                            id=index + 1))
    return out


_plan = regrid_slots(_slots(_grid(13, 2), click_offset=(10, -6)),
                     _grid(14, 2, x0=40, y0=200, step=80))
check("gleiche Rasterweite: die Grösse bleibt",
      not isinstance(_plan, str) and _plan.scale == 1.0
      and all((r[2] - r[0], r[3] - r[1]) == (60, 60) for _, r, _ in _plan.moves))
check("der 14. Slot sitzt am Ende der ersten Reihe",
      _plan.moves[13][1] == (40 + 13 * 80, 200, 40 + 13 * 80 + 60, 260))
check("der Klickpunkt behält seinen Abstand zur Mitte",
      all(c == ((r[0] + r[2]) // 2 + 10, (r[1] + r[3]) // 2 - 6)
          for _, r, c in _plan.moves))
# Ein Pixel mehr Rasterweite ist Messrauschen, kein grösseres Fenster.
_plan = regrid_slots(_slots(_grid(13, 2)), _grid(13, 2, step=81))
check("ein Pixel Rasterweite ändert die Slot-Grösse nicht", _plan.scale == 1.0)
_plan = regrid_slots(_slots(_grid(13, 2)), _grid(13, 2, step=60, size=45))
check("ein kleineres Fenster verkleinert die Slots mit",
      _plan.scale == 0.75
      and all((r[2] - r[0], r[3] - r[1]) == (45, 45) for _, r, _ in _plan.moves))
check("eine Absage bleibt ein Text", isinstance(regrid_slots(_slots(_grid(3, 1)),
                                                             _grid(1, 1)), str))

section("Slots nachziehen im Studio: Bereich, Hintergrund, fertig")

# Dieselbe Geste wie „Slots finden" — Bereich aufziehen, Hintergrund anklicken
# —, nur wird nichts angelegt: die Slots des Scans behalten Namen, Items und
# Vorlagen, nur ihre Stelle ändert sich.
try:
    from PIL import Image as _PILImage
except ImportError:
    _PILImage = None
from autoclicker.editors.sequence_studio.bridge import StudioBridge
from autoclicker.editors.sequence_studio.scan_contract import (
    MODE_CHOICE, MODE_REGRID, MODES)
from autoclicker.models import Sequence

check("Nachziehen ist ein Modus des Item-Scans", MODE_REGRID in MODES)

_cwd = os.getcwd()
_sandbox = tempfile.mkdtemp(prefix="regrid_")
os.chdir(_sandbox)
try:
    Path("sequences").mkdir()
    _bridge = StudioBridge(Sequence(name="R"), Path("sequences/r/sequence.json"),
                           "sequences")
    _bridge.scan_new({"name": "Inventar"})
    if _PILImage is None or not _bridge._has_opencv():
        print("  ----  Nachziehen im Bild uebersprungen (Pillow/OpenCV fehlt)")
    else:
        # Vorher: 3 je Reihe, 6 Slots. Jetzt: 4 je Reihe, enger, woanders.
        _image = _PILImage.new("RGB", (420, 300), (20, 24, 30))
        _cells = [(30 + col * 70, 60 + row * 70) for row in range(2) for col in range(4)]
        for ox, oy in _cells:
            for px in range(52):
                for py in range(52):
                    _image.putpixel((ox + px, oy + py), (48, 54, 68))
            for px in range(18, 34):
                for py in range(18, 34):
                    _image.putpixel((ox + px, oy + py), (200, 40 + ox % 90, 90))
        _bridge._photo = _image
        _bridge._display_image(0, 0, 1.0)
        for index, (x1, y1, x2, y2) in enumerate(_grid(3, 2, x0=40, y0=40, size=60)):
            name = f"Slot {index + 1}"
            _bridge.slots[name] = ItemSlot(
                name=name, scan_region=(x1, y1, x2, y2),
                click_pos=((x1 + x2) // 2, (y1 + y2) // 2), id=index + 1)
        _bridge._sync_objects()
        _before = {n: s.scan_region for n, s in _bridge.slots.items()}

        _bridge.scan_mode_set({"mode": MODE_REGRID})
        _bridge.scan_click({"x": 10, "y": 40})
        _z = _bridge.scan_click({"x": 330, "y": 200})
        check("die zweite Ecke ergibt den Suchbereich wie beim Finden",
              _z["search_area"] == [10, 40, 330, 200])
        _z = _bridge.scan_click({"x": 32, "y": 62})
        _regions = {s["name"]: tuple(s["region"]) for s in _z["slots"]}
        check("es entsteht kein neuer Slot", sorted(_regions) == sorted(_before))
        check("die Meldung nennt die neue Spaltenzahl",
              "3 → 4 Slots je Reihe" in _z["status"]["text"])

        def _center(region):
            return ((region[0] + region[2]) // 2, (region[1] + region[3]) // 2)
        check("Slot 1 sitzt in der ersten neuen Zelle",
              abs(_center(_regions["Slot 1"])[0] - 56) <= 1
              and abs(_center(_regions["Slot 1"])[1] - 86) <= 1)
        check("Slot 4 rückt ans Ende der ersten Reihe statt in die zweite",
              abs(_center(_regions["Slot 4"])[0] - (56 + 3 * 70)) <= 1
              and abs(_center(_regions["Slot 4"])[1] - 86) <= 1)
        check("Slot 5 beginnt die zweite Reihe",
              abs(_center(_regions["Slot 5"])[0] - 56) <= 1
              and abs(_center(_regions["Slot 5"])[1] - 156) <= 1)
        check("der Klickpunkt geht mit",
              _bridge.slots["Slot 4"].click_pos == _center(_regions["Slot 4"]))
        check("danach ist wieder Auswählen aktiv und der Bereich weg",
              _z["mode"] == MODE_CHOICE and _z["search_area"] is None)
        check("der Scan trägt die neuen Stellen",
              [s.scan_region for s in _bridge.scans["Inventar"].slots]
              == [_bridge.slots[n].scan_region for n in _bridge.slots])

        # Nochmal: sitzt schon, also kein Rückgängig-Schritt ohne Änderung.
        _depth = len(_bridge._undo)
        _bridge.scan_mode_set({"mode": MODE_REGRID})
        _bridge.scan_click({"x": 10, "y": 40})
        _bridge.scan_click({"x": 330, "y": 200})
        _z = _bridge.scan_click({"x": 32, "y": 62})
        check("ein zweiter Durchgang sagt, dass alles sitzt",
              "schon auf dem Raster" in _z["status"]["text"]
              and len(_bridge._undo) == _depth)

        _z = _bridge.scan_undo()
        check("STRG+Z holt alle Slots an die alte Stelle zurück",
              {s["name"]: tuple(s["region"]) for s in _z["slots"]} == _before)

        # Zu wenig im Bereich: Absage, nichts verschoben.
        _bridge.scan_mode_set({"mode": MODE_REGRID})
        _bridge.scan_click({"x": 25, "y": 55})
        _bridge.scan_click({"x": 90, "y": 120})
        _z = _bridge.scan_click({"x": 32, "y": 62})
        check("ein einzelner gefundener Slot verschiebt nichts",
              _z["status"]["kind"] == "warn"
              and {s["name"]: tuple(s["region"]) for s in _z["slots"]} == _before)
finally:
    os.chdir(_cwd)
