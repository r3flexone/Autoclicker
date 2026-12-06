"""Lesbare Tätigkeiten für die von der Marktanalyse aufgelösten Rezeptketten."""

_VERBS = {
    "Mining": "abbauen", "Fishing": "angeln", "Woodcutting": "fällen",
    "Foraging": "sammeln", "Farming": "anbauen", "Cooking": "kochen",
    "Smithing": "schmieden", "Carpentry": "zimmern", "Crafting": "herstellen",
    "Brewing": "brauen", "Plundering": "plündern", "Agility": "absolvieren",
}

_NAMES = {
    "anglerfish": "Anglerfisch", "carp": "Karpfen", "pufferfish": "Kugelfisch",
    "tuna": "Thunfisch", "zander": "Zander", "trout": "Forelle", "salmon": "Lachs",
    "sea_serpent": "Seeschlange", "cod": "Kabeljau", "perch": "Barsch",
    "mackerel": "Makrele", "piranha": "Piranha", "bloodmoon_eel": "Blutmondaal",
    "pine": "Kiefer", "oak": "Eiche", "spruce": "Fichte", "maple": "Ahorn",
    "yew": "Eibe", "teak": "Teakbaum", "mahogany": "Mahagonibaum",
    "redwood": "Mammutbaum", "chestnut": "Kastanie", "magical": "Magiebaum",
    "ignis": "Ignisbaum", "coal_ore": "Kohle", "the_summit": "Gipfelparcours",
    "nettle": "Brennnesseln", "seaweed": "Seetang", "kiwi": "Kiwis",
    "blueberries": "Blaubeeren", "porcini": "Steinpilze", "onion": "Zwiebeln",
    "smoldering_mushroom": "Glimmende Pilze", "magical_flax": "Magischen Flachs",
    "cursed_flax": "Verfluchten Flachs", "enchanted_flax": "Verzauberten Flachs",
    "sunfire_berry": "Sonnenfeuerbeeren", "dragonfruit": "Drachenfrüchte",
    "papaya": "Papayas", "tomato": "Tomaten", "cabbage": "Kohl",
    "strawberry": "Erdbeeren", "carrot": "Karotten", "watermelon": "Wassermelonen",
    "grapes": "Trauben", "potato": "Kartoffeln",
    "cursed_trousers": "Verfluchte Hose", "cursed_robe": "Verfluchte Robe",
    "enchanted_trousers": "Verzauberte Hose", "enchanted_robe": "Verzauberte Robe",
    "magical_trousers": "Magische Hose", "magical_robe": "Magische Robe",
}

_BOARDS = {
    "pine": "Kiefernbrett", "oak": "Eichenbrett", "spruce": "Fichtenbrett",
    "maple": "Ahornbrett", "yew": "Eibenbrett", "teak": "Teakbrett",
    "mahogany": "Mahagonibrett", "redwood": "Mammutbaumbrett",
    "chestnut": "Kastanienbrett", "magical": "Magieholzbrett",
}

_SPECIAL_ACTIONS = {
    ("Carpentry", "ignis_heartwood"): "Ignis-Kernholz zuschneiden",
    ("Cooking", "blueberry_pie"): "Blaubeerkuchen backen",
    ("Crafting", "sea_serpent_scale"): "Seeschlangenschuppen gewinnen",
    ("Crafting", "obsidian_powder"): "Obsidian zu Pulver mahlen",
    ("Smithing", "tempered_obsidian"): "Obsidian härten",
}

_MATERIALS = {
    "titanium": "Titan", "tin": "Zinn", "copper": "Kupfer", "iron": "Eisen",
    "silver": "Silber", "gold": "Gold", "platinum": "Platin", "bronze": "Bronze",
    "steel": "Stahl", "diamond": "Diamant", "obsidian": "Obsidian",
    "meteorite": "Meteoriten",
}
_PRODUCTS = {
    "ore": "erz", "bar": "barren", "platebody": "brustpanzer",
    "platelegs": "beinschienen", "helmet": "helm", "shield": "schild",
    "arrow": "pfeile", "ring": "ring", "amulet": "amulett", "bracelet": "armband",
    "earrings": "ohrringe",
}


def _recipe_label(name: str) -> str:
    if name in _NAMES:
        return _NAMES[name]
    material, _, product = name.rpartition("_")
    if material in _MATERIALS and product in _PRODUCTS:
        return _MATERIALS[material] + _PRODUCTS[product]
    # Neue Spielinhalte bleiben über ihren Namen im Spiel auffindbar.
    return name.replace("_", " ").capitalize()


def _activity(name: str, skill: str) -> str:
    auto_cook = " (mit Auto-Cook)"
    recipe = name.removesuffix(auto_cook)
    special = _SPECIAL_ACTIONS.get((skill, recipe))
    if special:
        return special
    if skill == "Carpentry" and recipe.endswith("_plank"):
        wood = recipe.removesuffix("_plank")
        board = _BOARDS.get(wood) or f"Brett aus {_recipe_label(wood)}"
        return f"{board} sägen"
    if skill == "Fishing":
        fish = _recipe_label(recipe.removeprefix("raw_"))
        return f"{fish} angeln" + (auto_cook if name.endswith(auto_cook) else "")

    verb = _VERBS.get(skill, "herstellen")
    if skill == "Smithing" and recipe.endswith("_bar"):
        verb = "schmelzen"
    elif skill == "Crafting" and recipe.endswith(("_robe", "_trousers", "_coat")):
        verb = "schneidern"
    elif skill == "Cooking":
        recipe = recipe.removeprefix("cooked_")
    return f"{_recipe_label(recipe)} {verb}"


def farm_activities(steps: list) -> tuple[str, ...]:
    """Ein Eintrag je nötiger Tätigkeit in der Ausführungsreihenfolge der Kette.

    Mehrfach benötigte Zutaten können in einem Arbeitsgang gefarmt werden. Die
    Zeitrechnung enthält weiterhin ihren gesamten Bedarf über alle Rezeptzweige.
    """
    tasks = dict.fromkeys((name, skill) for name, skill, qty, _ in steps if qty > 0)
    return tuple(_activity(name, skill) for name, skill in tasks)
