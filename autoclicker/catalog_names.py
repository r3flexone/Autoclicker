"""Deutsche Anzeigenamen für den englischen Item-Katalog.

Nur die Namen vorhandener Einträge werden abgeleitet. Mehrdeutige Bezeichnungen
bleiben offen. Zusätzliche Übersetzungen dürfen direkt im Katalog stehen.
"""

import re

_SPECIAL = {
    "Royal Cape": ("Königlicher Umhang", "Königsumhang"),
    "Cape": ("Umhang",),
    "Knights Cape": ("Ritterumhang", "Umhang des Ritters"),
    "Mages Toolbelt": ("Werkzeuggürtel des Magiers",),
    "Warriors Toolbelt": ("Werkzeuggürtel des Kriegers", "Gürtel des Kriegers"),
    "Archers Toolbelt": ("Werkzeuggürtel des Bogenschützen",),
    "Wizards Hat": ("Hut des Zauberers", "Hut eines Zauberers", "Zaubererhut"),
    "Wizards Boots": ("Stiefel des Zauberers", "Zaubererstiefel"),
    "Archers Hat": ("Hut des Bogenschützen", "Bogenschützenhut"),
    "Archery Boots": ("Stiefel des Bogenschützen",),
    "Astronomical Trousers": ("Astronomische Hose",),
}

_MATERIALS = {
    "Bronze": "Bronze", "Iron": "Eisen", "Steel": "Stahl", "Platinum": "Platin",
    "Titanium": "Titan", "Meteorite": "Meteoriten", "Copper": "Kupfer",
    "Tin": "Zinn", "Silver": "Silber", "Gold": "Gold", "Diamond": "Diamant",
    "Obsidian": "Obsidian", "Oak": "Eichen", "Pine": "Kiefern", "Maple": "Ahorn",
    "Spruce": "Fichten", "Yew": "Eiben", "Leather": "Leder",
}
_ADJECTIVES = {
    "Normal": "Normal", "Refined": "Verfeinert", "Great": "Groß",
    "Elite": "Elite", "Superior": "Überlegen", "Outstanding": "Hervorragend",
    "Godlike": "Göttlich", "Otherworldly": "Jenseitig", "Astronomical": "Astronomisch",
    "Magical": "Magisch", "Enchanted": "Verzaubert", "Cursed": "Verflucht",
}
_NOUNS = {
    "Boots": ("Stiefel", "e"), "Gloves": ("Handschuhe", "e"),
    "Helmet": ("Helm", "er"), "Shield": ("Schild", "er"),
    "Platebody": ("Plattenpanzer", "er"), "Platelegs": ("Plattenbeine", "e"),
    "Leather Coat": ("Ledermantel", "er"), "Leather Trousers": ("Lederhose", "e"),
    "Robe": ("Gewand", "es"), "Gemstone": ("Edelstein", "er"),
    "Arrow": ("Pfeil", "er"), "Bow": ("Bogen", "er"), "Crossbow": ("Armbrust", "e"),
    "Scimitar": ("Krummsäbel", "er"), "Staff": ("Stab", "er"), "Spear": ("Speer", "er"),
    "Longsword": ("Langschwert", "es"), "Axe": ("Axt", "e"), "Hatchet": ("Beil", "es"),
    "Pickaxe": ("Spitzhacke", "e"), "Hammer": ("Hammer", "er"), "Saw": ("Säge", "e"),
    "Rake": ("Rechen", "er"), "Needle": ("Nadel", "e"), "Rod": ("Angel", "e"),
    "Bar": ("Barren", "er"), "Ore": ("Erz", "es"), "Log": ("Stamm", "er"),
    "Plank": ("Brett", "es"), "Ring": ("Ring", "er"), "Amulet": ("Amulett", "es"),
}


def key(text):
    """Bindestrich, Wortfuge und ausgeschriebene Umlaute sind gleichwertig."""
    folded = str(text or "").strip().casefold()
    return re.sub(r"[\s-]+", "", folded.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue"))


def german_names(name):
    yield from _SPECIAL.get(name, ())
    prefix, _, tail = name.partition(" ")
    if tail not in _NOUNS:
        return
    noun, ending = _NOUNS[tail]
    if prefix in _MATERIALS:
        yield f"{_MATERIALS[prefix]} {noun}"
    if prefix in _ADJECTIVES:
        adjective = _ADJECTIVES[prefix]
        yield f"{adjective}{ending if prefix != 'Elite' else ''} {noun}"
        if tail == "Boots":
            yield f"{adjective}er Stiefel"


def aliases_for(name, data):
    yield from german_names(name)
    if isinstance(data.get("de"), str):
        yield data["de"]
    extra = data.get("aliases")
    if isinstance(extra, list):
        yield from (s for s in extra if isinstance(s, str))
