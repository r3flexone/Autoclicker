"""Lokaler Bildvergleich für die Benennung. Keine Klicks und keine Modellaufrufe."""

from collections import Counter
from colorsys import rgb_to_hsv
from dataclasses import dataclass
from struct import iter_unpack
from pathlib import Path
import re


@dataclass(frozen=True)
class Signature:
    pixels: bytes
    mask: int
    colour: tuple | None


def _signature(image):
    from PIL import Image
    rgba = image.convert("RGBA")
    alpha = rgba.getchannel("A")
    box = alpha.getbbox()
    if not box:
        return None
    # Die transparenten Randpixel der Lernmaske tragen noch die Slotfarbe.
    # Sie dürfen weder die Form noch die Materialfarbe bestimmen.
    pixels = rgba.crop(box).resize((32, 32), Image.Resampling.NEAREST)
    raw = bytearray()
    mask = 0
    colours = Counter()
    for i, (r, g, b, a) in enumerate(iter_unpack("4B", pixels.tobytes())):
        if a < 128:
            continue
        mask |= 1 << i
        raw.extend((r, g, b))
        if max(r, g, b) - min(r, g, b) >= 36:
            colours[r, g, b] += 1
    if mask.bit_count() < 40 or (mask.bit_count() == 1024 and len(set(raw)) <= 3):
        return None
    dominant = None
    if colours:
        rgb, count = colours.most_common(1)[0]
        if count >= 0.06 * mask.bit_count():
            dominant = rgb_to_hsv(*(v / 255 for v in rgb))
    return Signature(bytes(raw), mask, dominant)


def _same_colour(first, second):
    if not first or not second:
        return False
    hue = abs(first[0] - second[0])
    return (min(hue, 1 - hue) < .035 and abs(first[1] - second[1]) < .18
            and abs(first[2] - second[2]) < .18)


def _similarity(first, second):
    # Enge Grenze für ein automatisches Zusammenlegen. Farben zweier
    # gleich geformter, aber unterschiedlich wertvoller Teile unterscheiden.
    if first.mask != second.mask:
        return False
    error = sum(abs(a - b) for a, b in zip(first.pixels, second.pixels))
    return error <= 2 * len(first.pixels)


def read_icon(folder, file):
    from PIL import Image
    try:
        if not file or Path(file).name != file:
            return None
        path = folder / file
        if path.is_symlink() or path.is_junction():
            return None
        with Image.open(path) as image:
            return image.copy()
    except (OSError, ValueError, Image.DecompressionBombError):
        return None


def build_references(items, folder, catalog):
    """Den Bestand einmal vor dem ersten Vorschlag einfrieren, ohne automatische Platzhalter."""
    references = []
    for item in items:
        if item.category == "Auto" or re.fullmatch(r"(?:Item|Auto Slot) [0-9 ]+", item.name):
            continue
        if catalog and not catalog.match(item.name):
            continue
        for file in item.template_names():
            image = read_icon(folder, file)
            signature = _signature(image) if image else None
            if signature:
                references.append((item.name, file, signature))
    return references


def compare(image, references, item, catalog):
    """Eine eigene Vorlage ist kein Beleg für den Namen des geprüften Items."""
    if not references:
        return None, {}
    target = _signature(image)
    if not target:
        return None, {}
    files = {file.casefold() for file in item.template_names()}
    own_name = catalog.match(item.name) if catalog else None
    exact, colours, types = set(), set(), set()
    for name, file, signature in references:
        if name == item.name or file.casefold() in files:
            continue
        canonical = catalog.match(name) if catalog else None
        if own_name and canonical == own_name:
            continue
        if _similarity(target, signature):
            exact.add(name)
        if canonical:
            shape = (target.mask & signature.mask).bit_count() / (target.mask | signature.mask).bit_count()
            if shape > .9 and signature.mask.bit_count() < 990:
                types.add(catalog.category(canonical))
            if _same_colour(target.colour, signature.colour):
                colours.add(canonical.split()[0])
    if exact:
        return (exact.pop() if len(exact) == 1 else None), {}
    return None, _material_hint(types, colours, catalog)


def _material_hint(types, colours, catalog):
    if len(types) != 1 or len(colours) != 1:
        return {}
    category, material = types.pop(), colours.pop()
    matches = [name for name in catalog.names()
               if name.startswith(material + " ") and catalog.category(name) == category]
    if len(matches) == 1:
        return {"category": category, "variant": matches[0]}
    return {}
