"""Reine Rezept-Normalisierung ohne Netzwerk-, pandas- oder Excel-Abhängigkeit."""

from dataclasses import replace

try:  # Paketimport (`python -m market_analysis.analysis`)
    from .config import (
        CLAN_GATHERERS_SPEED_BOOST, COST_MULTIPLIER_WITHOUT_STORAGE,
        COST_MULTIPLIER_WITHOUT_TOOLS, DAILY_XP_BOOST,
        DELICATE_MANUFACTURING_FLAX, DELICATE_MANUFACTURING_SAVE,
        EXTRA_YIELD_XP_SHARE, GLOVES_DOUBLE_CHANCE,
        GOLD_ITEM_ID, PLANK_BARGAIN_SAVE,
        ORE_STORAGE_COST_MULTIPLIER, SKILLS, SMELTING_ONLY_COST_MULTIPLIER,
        SMITHING_SMELTING_COST_MULTIPLIER, XP_BOOST_TOTAL, skill_cfg,
    )
except ImportError:  # Direkter Skriptstart (`python market_analysis/analysis.py`)
    from config import (  # type: ignore
        CLAN_GATHERERS_SPEED_BOOST, COST_MULTIPLIER_WITHOUT_STORAGE,
        COST_MULTIPLIER_WITHOUT_TOOLS, DAILY_XP_BOOST,
        DELICATE_MANUFACTURING_FLAX, DELICATE_MANUFACTURING_SAVE,
        EXTRA_YIELD_XP_SHARE, GLOVES_DOUBLE_CHANCE,
        GOLD_ITEM_ID, PLANK_BARGAIN_SAVE,
        ORE_STORAGE_COST_MULTIPLIER, SKILLS, SMELTING_ONLY_COST_MULTIPLIER,
        SMITHING_SMELTING_COST_MULTIPLIER, XP_BOOST_TOTAL, skill_cfg,
    )


def is_raid_recipe(name: str) -> bool:
    return "raids_" in str(name).lower()


def _is_smelting_magic_recipe(skill_name: str, recipe_name: str) -> bool:
    return skill_name == "Smithing" and recipe_name.endswith("_bar")


# Der Block der Carpentry-Aufgaben, in dem aus Staemmen Planken werden (`CustomId`
# der API). Nur dort spart das Material-Lager - "Bars and planks are never saved",
# also nicht die Moebel und Lager, die Planken verbrauchen.
PLANK_BLOCK = "planks"


def _is_log_cut(skill_name: str, block_id: str) -> bool:
    return skill_name == "Carpentry" and block_id == PLANK_BLOCK


def _upgrade_factor(skill_name: str, item_id) -> float:
    """Konto-Upgrades auf einzelne Kostenzeilen. Plank bargain: Carpentry zahlt
    kein Gold mehr (Naegel, Leim)."""
    if skill_name == "Carpentry" and item_id == GOLD_ITEM_ID:
        return 1.0 - PLANK_BARGAIN_SAVE
    return 1.0


def apply_flax_saving(recipes: list, item_info_map: dict,
                      save: float = DELICATE_MANUFACTURING_SAVE) -> list:
    """Delicate manufacturing: 20 % weniger magical, enchanted und cursed flax.

    Nach dem Namen der ZUTAT (DELICATE_MANUFACTURING_FLAX), weil `normalize_recipe`
    die Namen der Zutaten nicht kennt: in Crafting-Rezepten spart jede Zeile mit
    einer dieser Flachsarten. Andere Flachsarten (Astronomical, Mystical Plume,
    Otherworldly …) zahlen voll. Veraendert die Rezepte und gibt sie zurueck.
    """
    if save <= 0:
        return recipes
    for r in recipes:
        if r["skill"] != "Crafting":
            continue
        for c in r["costs"]:
            if item_info_map.get(c.get("Item"), {}).get("name") in DELICATE_MANUFACTURING_FLAX:
                c["Amount"] = c["Amount"] * (1.0 - save)
    return recipes


def cost_factor(cfg, is_bar_smelt: bool, index: int, item_id, case: str,
                  excluded_cost_items: frozenset,
                  smelt_factor: float | None = None,
                  storage_factor: float | None = None,
                  is_log_cut: bool = False) -> float:
    """Anteil einer Kostenzeile, der nach allen Ersparnissen uebrig bleibt.

    Eigene Funktion, weil hier drei Upgrades aufeinandertreffen und die Reihenfolge
    zaehlt. Beim Schmelzen greifen Smelting Magic (30%) und Ore Storage (10%) an
    derselben Erz-Zeile und werden multiplikativ kombiniert - zusammen bleiben 63%,
    nicht 60%. Faellt eine Zeile aus Smelting Magic heraus (astronomical_ore) oder
    wirkt der Perk im Worst Case nur auf die erste Zeile, gilt dort trotzdem noch
    das Lager: es ist ein eigenes Upgrade und hoert nicht auf zu wirken, nur weil
    der Perk eine Zeile auslaesst.

    Ausserhalb des Schmelzens zaehlt `cfg.cost_multiplier` (beim Farming: Potion of
    Trickery + Seed Storage, s. FARMING_COST_MULTIPLIER).

    Beim Planken-Schneiden (`is_log_cut`) spart dasselbe Lager die Staemme - nur
    die, das Gold fuer Naegel und Leim ist kein Material aus dem Lager.

    Die beiden Faktoren sind uebergebbar, damit ein Test die Regel mit eingeschalteten
    Upgrades messen kann. Ohne das prueft er nur, dass zwei ausgeschaltete Upgrades
    beide 1.0 ergeben - und das haelt auch, wenn die Regel falsch ist.
    """
    storage = ORE_STORAGE_COST_MULTIPLIER if storage_factor is None else storage_factor
    if is_log_cut:
        return cfg.cost_multiplier if item_id == GOLD_ITEM_ID else storage * cfg.cost_multiplier
    if not is_bar_smelt:
        return cfg.cost_multiplier
    smelting = SMITHING_SMELTING_COST_MULTIPLIER if smelt_factor is None else smelt_factor
    if item_id in excluded_cost_items:
        return storage
    if case == "best" or index == 0:
        return smelting
    return storage


def normalize_recipe(skill_name: str, raw_recipe: dict, case: str = "best",
                     excluded_cost_items: frozenset = frozenset(),
                     without_equipment: bool = False, block_id: str = "",
                     without_storage: bool = False, without_tools: bool = False) -> dict | None:
    """Normalisiert einen API-Rezepteintrag mit den konfigurierten Accountwerten.

    `without_equipment` rechnet den Standard ohne Ausruestung, die Zeit spart
    (Kleidung, Schmuck, Werkzeug: `equipment_speed_boost`). Alles andere bleibt -
    Clan-Bonus, Handschuhe, Verdopplungs-Perks, Ersparnisse: das sind Upgrades,
    keine Ausruestung, und Handschuhe geben Beute statt Zeit.

    `without_storage` rechnet ohne Seed und Material Storage - alles andere
    bleibt (Smelting Magic, Trickery). Die Differenz ist der Lager-Bonus.
    `without_tools` rechnet ohne die Ersparnis der Guardian-Werkzeuge (spoon); ihre
    Drops haengt erst die Analyse an und laesst sie in dieser Variante weg.
    """
    if raw_recipe.get("Disabled", False) or is_raid_recipe(raw_recipe.get("Name", "")):
        return None

    base_time = raw_recipe.get("BaseTime", 0.0)
    item_id = raw_recipe.get("ItemReward", -1)
    item_amount = raw_recipe.get("ItemAmount", 0)
    if base_time <= 0 or item_id is None or item_id < 0 or item_amount <= 0:
        return None

    cfg = skill_cfg(skill_name)
    if without_storage and skill_name in COST_MULTIPLIER_WITHOUT_STORAGE:
        cfg = replace(cfg, cost_multiplier=COST_MULTIPLIER_WITHOUT_STORAGE[skill_name])
    if without_tools and skill_name in COST_MULTIPLIER_WITHOUT_TOOLS:
        cfg = replace(cfg, cost_multiplier=COST_MULTIPLIER_WITHOUT_TOOLS[skill_name])
    clan_boost = CLAN_GATHERERS_SPEED_BOOST if cfg.is_gathering else 0.0
    equipment = 0.0 if without_equipment else cfg.equipment_speed_boost
    speed_factor = (1.0 - clan_boost) * (1.0 - equipment)
    if speed_factor <= 0:
        raise ValueError(
            f"Skill '{skill_name}': equipment_speed_boost={cfg.equipment_speed_boost} "
            "ergibt Aktionszeit <= 0. Wert in SKILLS prüfen."
        )

    yield_factor = cfg.yield_multiplier * (
        1.0 + GLOVES_DOUBLE_CHANCE if cfg.gloves_owned else 1.0)
    xp_factor = 1.0
    if cfg.extra_yield_xp and cfg.yield_multiplier > 1.0:
        xp_factor += EXTRA_YIELD_XP_SHARE * (cfg.yield_multiplier - 1.0)

    is_bar_smelt = _is_smelting_magic_recipe(
        skill_name, raw_recipe.get("Name", ""))
    is_log_cut = _is_log_cut(skill_name, block_id)
    # Ein Barren mit ausgenommenem Erz bekommt den Perk vorsichtshalber gar nicht, auch
    # nicht auf Kohle und Nebenerz: ob er dort spart, hat niemand geprueft (29.12.2026).
    # Mit 30 % gesparter Kohle war astronomical_arrow die beste Farm, ohne ein Verlust.
    ingredients = frozenset(c.get("Item") for c in raw_recipe.get("Costs") or [])
    if ingredients & excluded_cost_items:
        excluded_cost_items |= ingredients
    costs = []
    for index, cost in enumerate(raw_recipe.get("Costs") or []):
        multiplier = cost_factor(
            cfg, is_bar_smelt, index, cost.get("Item"), case, excluded_cost_items,
            smelt_factor=SMELTING_ONLY_COST_MULTIPLIER if without_storage else None,
            storage_factor=1.0 if without_storage else None, is_log_cut=is_log_cut)
        multiplier *= _upgrade_factor(skill_name, cost.get("Item"))
        costs.append({
            "Item": cost.get("Item"),
            "Amount": cost.get("Amount", 0) * multiplier,
        })

    return {
        "name": raw_recipe.get("Name", "unknown"),
        "skill": skill_name,
        "item_id": item_id,
        "base_time_ms": base_time * speed_factor,
        "item_amount": item_amount * yield_factor,
        "xp": (raw_recipe.get("ExpReward", 0.0) * xp_factor
               * (1.0 + XP_BOOST_TOTAL) * (1.0 + DAILY_XP_BOOST)),
        "level": raw_recipe.get("LevelRequirement"),
        "costs": costs,
        "task_id": raw_recipe.get("TaskId"),
        "cost_case_ambiguous": is_bar_smelt and len(costs) > 1,
    }


def build_all_recipes(tasks: dict, case: str = "best",
                      excluded_cost_items: frozenset = frozenset(),
                      without_equipment: bool = False,
                      without_storage: bool = False, without_tools: bool = False) -> list:
    """Normalisiert alle Rezepte und meldet unbekannte API-Skills."""
    recipes = []
    unknown_skills = []
    for skill_name, blocks in tasks.items():
        if skill_name not in SKILLS:
            unknown_skills.append(skill_name)
        if skill_cfg(skill_name).excluded:
            continue
        for block in blocks:
            for raw_recipe in block.get("Items", []):
                normalized = normalize_recipe(
                    skill_name, raw_recipe, case=case,
                    excluded_cost_items=excluded_cost_items,
                    without_equipment=without_equipment,
                    block_id=str(block.get("CustomId") or ""),
                    without_storage=without_storage, without_tools=without_tools,
                )
                if normalized is not None:
                    recipes.append(normalized)
    if unknown_skills and case == "best" and not (without_equipment or without_storage
                                                      or without_tools):
        print("⚠ Skills aus der API ohne Eintrag in SKILLS: "
              f"{sorted(unknown_skills)} - sie laufen ohne Boosts mit.")
    return recipes
