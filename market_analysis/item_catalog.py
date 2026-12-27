"""Item- und Gegnerkatalog aus der bereits geladenen Spielkonfiguration."""

from datetime import datetime, timezone
import math
import os

if __package__:
    from .config import GAME_URL, ITEM_CATALOG_FILE
    from .pricing import write_json_atomic
else:
    from config import GAME_URL, ITEM_CATALOG_FILE
    from pricing import write_json_atomic


# Das separate Werkzeug tools/catalog.py liest dieselbe API. Der Test
# vergleicht die Ausgaben beider Programme einschließlich der Sonderfälle 0 und 7.
_SLOTS = {
    1: "Stiefel", 2: "Ring", 3: "Handschuhe", 4: "Beine", 5: "Ruestung",
    6: "Schild", 8: "Amulett", 9: "Pfeile", 10: "Umhang", 11: "Helm",
    13: "Armband", 14: "Guertel", 15: "Pet", 16: "Ohrringe",
}
_ENEMY_KEYS = ("EnemyName", "MonsterName", "BossNameLocalizationKey")


def _enemies(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key in _ENEMY_KEYS and isinstance(value, str) and value:
                yield value.replace("_", " ").title()
            elif isinstance(value, (dict, list)):
                yield from _enemies(value)
    elif isinstance(node, list):
        for child in node:
            yield from _enemies(child)


def _items(game: dict) -> dict:
    block = game.get("Items") if isinstance(game, dict) else None
    entries = block.get("Items") if isinstance(block, dict) else None
    if not isinstance(entries, list):
        raise ValueError("Item-Liste fehlt")
    result = {}
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("ungültiger Item-Eintrag")
        name = entry.get("Name") or ""
        if not isinstance(name, str):
            raise ValueError("ungültiger Item-Name")
        name = name.replace("_", " ").strip().title()
        if not name:
            continue
        value = entry.get("BaseValue") or 0
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError(f"ungültiger Grundwert für {name}")
        category = _SLOTS.get(entry.get("EquipmentSlot")) or name.split()[-1]
        result[name] = {"kategorie": category, "wert": value}
    if not result:
        raise ValueError("keine benannten Items")
    return result


def export_item_catalog(game: dict, folder: str) -> None:
    """Auch unverkäufliche Items gehören dazu. Ein Fehler betrifft nur diesen Export."""
    try:
        items = _items(game)
        enemies = sorted(set(_enemies(game)))
        data = {"_source": GAME_URL, "_erzeugt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "items": items, "gegner": enemies}
        write_json_atomic(os.path.join(folder, ITEM_CATALOG_FILE), data)
    except (OSError, ValueError, TypeError, OverflowError) as exc:
        print(f"⚠ Item-Katalog konnte nicht aktualisiert werden: {exc}")
        return
    print(f"Item-Katalog aktualisiert: {len(items)} Items, {len(enemies)} Gegner.")
