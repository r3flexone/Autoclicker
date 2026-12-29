"""
Konfiguration der Gold/h-Analyse - die einzige Datei, die du normalerweise anfasst.

Hintergrund zu jedem Wert, welche Werte ingame verifiziert sind und was noch offen
ist: siehe README.md im selben Ordner.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

# ------------------------------------------------------------------
# API + Ausgabepfade
# ------------------------------------------------------------------

MARKET_URL = "https://query.idleclans.com/api/PlayerMarket/items/prices/latest?includeAveragePrice=true"
GAME_URL = "https://query.idleclans.com/api/Configuration/game-data"
COMPREHENSIVE_URL_TEMPLATE = "https://query.idleclans.com/api/PlayerMarket/items/prices/latest/comprehensive/{item_id}"

# Alles Generierte landet in market_analysis/output/ statt im Projektordner.
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
EXPORT_PATH = os.path.join(OUTPUT_DIR, "idle_clans_farming.xlsx")
PRICE_SENSITIVITY_CHART_PATH = os.path.join(OUTPUT_DIR, "price_sensitivity_chart.png")
RUN_STATS_PATH = os.path.join(OUTPUT_DIR, "run_stats_history.json")
# Schlanke Item-Name -> Gold-pro-Stueck-Tabelle. Verbindung mit dem
# Autoclicker, und zwar nur als Datei: der Autoclicker LIEST sie (sein
# `scan_market_value_file` zeigt von Haus aus hierher), diese Analyse weiss nichts
# von ihm. Wer diesen Pfad verlegt, zieht den Standard dort mit. Die
# Vertragssuite prueft, dass beide auf dieselbe Datei zeigen.
MARKET_VALUE_PATH = os.path.join(OUTPUT_DIR, "marktwert.json")
ITEM_CATALOG_FILE = "catalog.json"  # Im OUTPUT_DIR, aus demselben Abruf wie die Rezepte

# Zusammenfassung und Verlauf als JSON - dieselben Zeilen wie die Blaetter
# "Zusammenfassung" und "Verlauf". Gelesen vom Reiter "Markt" des Sequenz-Studios:
# Auch hier ist die Verbindung eine Datei, kein Import.
SUMMARY_JSON_PATH = os.path.join(OUTPUT_DIR, "zusammenfassung.json")


# ------------------------------------------------------------------
# Account: Skills, Ausruestung, Upgrades
# ------------------------------------------------------------------

@dataclass
class SkillConfig:
    equipment_speed_boost: float = 0.0
    is_gathering: bool = False       # bekommt den Gatherers-Clanbonus (nur echte Gathering-Skills)
    gloves_owned: bool = False       # Skilling-Handschuhe: 5% Chance auf doppelte Beute
    yield_multiplier: float = 1.0    # fixe Verdopplungs-Upgrades (Fisherman/Lumberjack/Power Forager)
    cost_multiplier: float = 1.0     # Anteil der Materialkosten nach Trickery-Ersparnis
    excluded: bool = False           # Skill komplett ignorieren
    has_tool: bool = False           # Werkzeug fuer diesen Skill vorhanden (+EQUIPPED_TOOL_BONUS)
    extra_yield_xp: bool = False     # "Better fisherman"/"Better lumberjack" vorhanden (s.u.)


# Grundausruestung 55% bei allen Skilling-Skills, +6% durch das Werkzeug des gerade
# aktiven Skills. Die Loadouts wechseln ingame automatisch mit der Taetigkeit, deshalb
# zaehlt has_tool (= Werkzeug vorhanden), nicht der Momentanwert im Boosts-Screen.
# Nur der vom Studio gestartete Kindprozess bekommt diese Einstellungen.
_account = json.loads(os.environ.get("IDLECLANS_MARKET_ACCOUNT", "{}"))


def _account_value(key, default):
    if key not in _account:
        return default
    value = _account[key]
    if isinstance(default, bool):
        if isinstance(value, bool):
            return value
    elif type(value) in (float, int) and 0 <= value <= 100:
        return value / 100
    raise ValueError(f"Ungültiger Kontowert für {key}")


EQUIPMENT_BASE_BOOST = _account_value("EQUIPMENT_BASE_BOOST", 0.55)
EQUIPPED_TOOL_BONUS = _account_value("EQUIPPED_TOOL_BONUS", 0.06)

# False friert den Ist-Zustand ein: nur CURRENTLY_EQUIPPED_TOOL_SKILL bekommt den Bonus.
ASSUME_TOOL_EQUIPPED_PER_SKILL = True
CURRENTLY_EQUIPPED_TOOL_SKILL = "Woodcutting"


def equip(has_tool: bool = True) -> float:
    return EQUIPMENT_BASE_BOOST + (EQUIPPED_TOOL_BONUS if has_tool else 0.0)


GLOVES_DOUBLE_CHANCE = _account_value("GLOVES_DOUBLE_CHANCE", 0.05)          # alle Skilling-Handschuhe
CLAN_GATHERERS_SPEED_BOOST = _account_value("CLAN_GATHERERS_SPEED_BOOST", 0.05)    # Clan-Upgrade "Gatherers", nur is_gathering=True


# ------------------------------------------------------------------
# Material-Ersparnisse (Stand 18.08.2026)
# ------------------------------------------------------------------
#
# Jede Ersparnis ist ein EIGENER Schalter, weil jede ein eigener Kauf ist: wer
# Trickery hat, hat deshalb noch lange kein Seed Storage. Ein gemeinsamer
# "Materialkosten"-Prozentwert waere kuerzer und waere falsch - man koennte ihn
# fuer den eigenen Account nicht mehr richtig einstellen.
#
# Kombiniert wird MULTIPLIKATIV (`saving_factor`): zwei Upgrades, die je 10% sparen,
# sparen zusammen 19%, nicht 20%. Jedes greift auf das, was nach dem vorigen noch
# uebrig ist - genauso wie Clan- und Equipment-Boost bei der Geschwindigkeit, und
# an derselben Stelle schon einmal per Stoppuhr bestaetigt.

def saving_factor(*pairs: tuple[bool, float]) -> float:
    """Mehrere Ersparnisse zu einem Kostenfaktor kombinieren.

    `(aktiv, anteil)`-Paare, inaktive zaehlen nicht mit. Ergebnis ist der Anteil
    der Kosten, der UEBRIG bleibt: `saving_factor((True, 0.25), (True, 0.10))` = 0.675.
    """
    factor = 1.0
    for active, fraction in pairs:
        if active:
            factor *= (1.0 - fraction)
    return factor


# Farming trickery (Konto-Upgrade): "Provides a 50% chance to save your seeds when
# farming" (Spieltext, 02.12.2026). Hier stand 25 % unter dem Namen "Potion of
# Trickery" - der Trank ist aber etwas anderes: er gibt beim Sammeln Gold (s.
# GATHERING_GOLD_SHARE), keine Samen.
FARMING_TRICKERY_ACTIVE = _account_value("FARMING_TRICKERY_ACTIVE", True)
FARMING_TRICKERY_SAVE = 0.50

# Plank bargain (Konto-Upgrade, 3/3): "Reduces the gold cost in all Carpentry tasks
# by 100%" - Naegel und Leim kosten dann nichts mehr.
PLANK_BARGAIN_SAVE = 1.00

# Delicate manufacturing, Spieltext 12.12.2026: "Use 20% less magical, enchanted and
# cursed flax when crafting". Die Flachsarten, fuer die er gilt, stehen in der Liste -
# NICHT die ausgenommenen: hier stand vorher die Wiki-Fassung "non-Astronomical fabrics"
# als Ausnahme, und die neuen Stoffe aus dem Update vom Dezember 2026 (Mystical Plume,
# Otherworldly) bekamen den Rabatt, den das Spiel ihnen nicht gibt.
DELICATE_MANUFACTURING_SAVE = 0.20
DELICATE_MANUFACTURING_FLAX = ("magical_flax", "enchanted_flax", "cursed_flax")  # Tupel: geht in den Config-Hash (JSON)

# Seed Storage (18.08.2026; im Spiel "Farming storage"): 10% Samen gespart. Wirkt auf dieselben Kosten wie
# Trickery, also multiplikativ dazu -> mit beiden bleiben 67,5% der Samen uebrig.
# Eingeschaltet am 02.12.2026: alle Lager-Upgrades sind gebaut. Food, Ammunition,
# Potion und Key storage sind geprueft und aendern kein Gold/h (Kampf bzw. Trankdauer).
SEED_STORAGE_ACTIVE = _account_value("SEED_STORAGE_ACTIVE", True)
SEED_STORAGE_SAVE = 0.10

# Ore Storage (18.08.2026): 10% Erz gespart. Wirkt auf die Erz-Zeile der
# *_bar-Rezepte, also auf dieselbe Zeile wie Smelting Magic - und damit ebenfalls
# multiplikativ: 30% + 10% ergeben 37%, nicht 40%.
#
# Im Spiel heisst es "Upgraded Material storage" (intern `orestorage`) und spart
# AUCH die Staemme beim Planken-Schneiden: "When smelting ore or making planks from
# logs, ore and logs taken from the Upgraded Material storage have a 10% chance of
# not being consumed. Bars and planks are never saved." (Spieltext, 02.12.2026).
# Fuer die Staemme s. `cost_factor` in recipes.py (Block "planks" der Carpentry).
# Eingeschaltet am 02.12.2026: alle Lager-Upgrades sind gebaut.
ORE_STORAGE_ACTIVE = _account_value("ORE_STORAGE_ACTIVE", True)
ORE_STORAGE_SAVE = 0.10

# Guardian-Werkzeuge (Spieltexte, 02.12.2026) - nur, was Gold/h aendert:
# - Brewing spoon: "Use 10% less ingredients when making potions".
# - Mallet: "When woodcutting, you'll get a 10% chance to receive planks on top of
#   logs". Je AKTION, nicht je Stamm: oak zeigte ingame ~162 Planken bei 1.619
#   Aktionen/h - die doppelte Ausbeute (Lumberjack) verdoppelt sie also nicht.
#   Verkauft wird die Planke desselben Holzes (s. `attach_plank_drops`).
# - Lamp: "20% chance to receive coal when mining higher quality ore". Je Aktion:
#   titanium_ore zeigte ingame +55,5 Kohle bei 278 Aktionen/h, amethyst +34,7 bei 174.
#   "Hoeherwertig" heisst hier: Mining-Level ueber dem von coal_ore (s.
#   `attach_coal_drops`), vom Nutzer bestaetigt am 25.12.2026.
# Chisel (mehr XP aus Edelsteinen) aendert kein Gold. Die Trowel ("+5 %" Farming) ist
# noch nicht eingerechnet.
GUARDIAN_SPOON_INGREDIENT_SAVE = 0.10
GUARDIAN_MALLET_PLANK_CHANCE = 0.10
GUARDIAN_LAMP_COAL_CHANCE = 0.20

# Kostenanteil, der beim Farming uebrig bleibt (Saatgut).
FARMING_COST_MULTIPLIER = saving_factor(
    (FARMING_TRICKERY_ACTIVE, FARMING_TRICKERY_SAVE),
    (SEED_STORAGE_ACTIVE, SEED_STORAGE_SAVE),
)

# "Better fisherman"/"Better lumberjack": 25% XP fuer die ZUSAETZLICHE Beute aus The
# fisherman/The lumberjack (ohne die Perks gibt es dafuer gar keine XP). Wirkt nur auf
# den yield_multiplier, nicht auf die Handschuh-Verdopplung. Standardmaessig AUS, weil
# es ein eigener Kauf ist - besitzt du sie, extra_yield_xp=True beim Skill setzen.
EXTRA_YIELD_XP_SHARE = 0.25

# Clan house + House. Das neue Clanhaus gibt 30 statt 25 % (Detailfenster 25.12.2026).
XP_BOOST_TOTAL = _account_value("XP_BOOST_TOTAL", 0.30 + 0.25)

# Daily Boost ("Flamme" im Profil) - temporaer, vor dem Lauf kurz pruefen.
# Die +4 %, die ingame auf jedem Skill stehen, sind Resin (Bonus-XP-Items, nicht
# immer vorhanden) - der Normalfall rechnet ohne (02.12.2026).
DAILY_BOOST_ACTIVE = _account_value("DAILY_BOOST_ACTIVE", False)
DAILY_XP_BOOST_PERCENT = 0.04
DAILY_XP_BOOST = DAILY_XP_BOOST_PERCENT if DAILY_BOOST_ACTIVE else 0.0

# NPC-Verkaufspreis: beide Quellen multiplikativ = 1.155x (per Wiki bestaetigt).
OFFER_THEY_CANT_REFUSE_ACTIVE = _account_value("OFFER_THEY_CANT_REFUSE_ACTIVE", True)   # Clan-Upgrade, +10%
POTION_OF_NEGOTIATION_ACTIVE = _account_value("POTION_OF_NEGOTIATION_ACTIVE", True)    # permanent, +5%
NPC_SELL_BOOST_MULTIPLIER = (
    (1.10 if OFFER_THEY_CANT_REFUSE_ACTIVE else 1.0)
    * (1.05 if POTION_OF_NEGOTIATION_ACTIVE else 1.0)
)

# Player-Market-Steuer: 1% auf Verkaufsangebote AB 100 GOLD GESAMTWERT (Wiki). Kauf-
# angebote sind steuerfrei -> Materialkosten bleiben unveraendert. Der NPC-Vendor kennt
# keine Steuer, was den Vergleich Spieler vs. NPC leicht Richtung NPC verschiebt.
PLAYER_MARKET_TAX = 0.01
PLAYER_MARKET_TAX_MIN_TOTAL = 100.0


def net_player_price(price: float, amount: float = 1.0) -> float:
    """Was je Stueck nach Marktsteuer beim Verkaeufer ankommt.

    Die Steuer greift erst ab `PLAYER_MARKET_TAX_MIN_TOTAL` Gold GESAMTWERT eines
    Angebots, deshalb gehoert die Menge dazu: ein einzelner Eichenstamm zu 76 g ist
    steuerfrei, dieselben 76 g mal 500 Stueck in einem Angebot nicht. Wer die Menge
    weglaesst, fragt nach genau einem Stueck - und bekommt bei billigen Items dann
    auch den steuerfreien Preis, statt stillschweigend 1% zu verlieren.
    """
    if price <= 0 or price * max(amount, 0.0) < PLAYER_MARKET_TAX_MIN_TOTAL:
        return price
    return price * (1.0 - PLAYER_MARKET_TAX)


# Gold ist in der API ein Item wie jedes andere und taucht als Kostenzeile auf
# (Carpentry zahlt Gold fuer Naegel und Leim). Es hat keinen Markteintrag - ohne
# diesen Sonderfall kam die Zeile mit Preis 0 durch, und die betroffenen Rezepte
# sahen billiger aus, als sie sind. Ein Gold kostet ein Gold.
GOLD_ITEM_ID = 19
GOLD_ITEM_PRICE = 1.0


# Verlaesslichkeit des Nachschubs je Skill: 1.0 = planbar farmbar, kleiner = die
# Zutaten kommen nur zufaellig. Farming braucht Samen, die als Zufallsdrop anfallen -
# ein Papaya-Gold/h ist rechnerisch korrekt, aber du kannst es nicht auf Zuruf farmen.
#
# Wirkt AUSSCHLIESSLICH auf die Rangfolge im Empfehlungs-Sheet (Spalte
# "Gold/h gewichtet"). Gold/h selbst, Ketten, Rohdaten und alle anderen Sheets bleiben
# unveraendert - dort steht weiter der echte Ertrag.
#
# Der zweite Grund fuer eine Abwertung, der Zukauf, steht NICHT hier: sein Faktor
# wird je Kette gerechnet (purchase_buffer in pricing.py), nicht eingestellt.
SKILL_RELIABILITY: dict[str, tuple[float, str]] = {
    "Farming": (0.5, "Samen nur als Zufallsdrop"),
}

AUTO_COOK_CHANCE = _account_value("AUTO_COOK_CHANCE", 0.5)               # Anteil der Faenge, der bereits gekocht ankommt
                                     # (ingame bestaetigt am 02.12.2026)
AUTO_COOK_SOURCE_SKILL = "Fishing"

# Ein Fischzug liefert gekocht UND roh, und beides ist verkaeuflich. Die Kette hat den
# rohen Rest lange weggeworfen und dabei rund ein Drittel des Ertrags unterschlagen
# (bei tuna: 154.170 statt ~198.800 Gold/h ausgewiesen). Der jeweils andere Teil des
# Fangs wird als Nebenertrag gutgeschrieben - beim gekochten Fisch der rohe, beim
# rohen (als Zutat, z. B. sea_serpent_scale) der gekochte -, ueber denselben
# Verkaufsweg wie jedes andere Item. Auf False zaehlt nur der gefragte Teil.
AUTO_COOK_SELL_REST = True

# Gold-Beute beim Sammeln - Potion of Trickery: "25% chance to receive the sell
# price of gathered items (on top of the item)". Im Mittel also dieser Anteil des
# GRUNDWERTS (BaseValue, ohne NPC-Boni) je gesammeltem Stueck, nur in
# Gathering-Skills (`is_gathering`). Gemessen am 02.12.2026 in den Detailfenstern:
# oak 11.000/h bei 3.401 Stueck zu 13 g, coal_ore 3.742 bei 1.361 zu 11 g,
# titanium_ore 11.200 bei 292 zu 155 g, sea_serpent 14.100 bei 113 zu 500 g - je
# 25 %, titanium_bar (Smithing) zeigt keins. Beim Fisch zaehlt der ganze Fang zum
# Grundwert des ROHEN Fischs, auch die gekochte Haelfte. Gold geht nicht durchs
# Orderbuch: es ist schon Gold.
GATHERING_GOLD_SHARE = 0.25
# Der Trank ist ein Verbrauchsgut wie Resin - der Normalfall rechnet OHNE. Sein Ertrag
# steht trotzdem bei jedem Item in der Spalte "Trank-Bonus/h"; True rechnet ihn
# zusaetzlich ins Gold/h und damit in die Rangfolge.
TRICKERY_GOLD_IN_GOLD_H = _account_value("TRICKERY_GOLD_IN_GOLD_H", False)

# Smelting Magic: Chance, Erz beim Ore->Bar-Schmelzen nicht zu verbrauchen (hoechster
# Tier = 30%, Tiers stacken nicht). Wirkt nur auf *_bar-Rezepte, nicht aufs Schmieden.
SMELTING_MAGIC_ACTIVE = _account_value("SMELTING_MAGIC_ACTIVE", True)
SMELTING_MAGIC_SAVE = 0.30
# Spart der Perk auch die Nebenzutat (Kohle)? Das Spiel nennt nur "ore", gemessen ist es
# nicht (README, "Offene Punkte"). Der Farmplaner rechnet deshalb vorsichtig OHNE: am
# 29.12.2026 stand astronomical_arrow mit 18,5 Mio. Gold/h oben, und ohne diese Ersparnis
# waere derselbe Einkauf ein Verlust gewesen.
SMELTING_MAGIC_SAVES_COAL = _account_value("SMELTING_MAGIC_SAVES_COAL", False)

# Was von der Erz-Zeile eines *_bar-Rezepts uebrig bleibt: Smelting Magic und Ore
# Storage greifen an derselben Stelle und werden multiplikativ kombiniert.
SMITHING_SMELTING_COST_MULTIPLIER = saving_factor(
    (SMELTING_MAGIC_ACTIVE, SMELTING_MAGIC_SAVE),
    (ORE_STORAGE_ACTIVE, ORE_STORAGE_SAVE),
)

# Ore Storage OHNE Smelting Magic: gilt fuer Erz-Zeilen, die der Perk nicht erfasst
# (SMELTING_MAGIC_EXCLUDED_ITEM_NAMES) und - im Worst Case - fuer die Nebenzutaten,
# auf die Smelting Magic moeglicherweise gar nicht wirkt. Das Lager ist ein eigenes
# Upgrade; dass der Perk eine Zeile auslaesst, macht das Lager dort nicht unwirksam.
ORE_STORAGE_COST_MULTIPLIER = saving_factor((ORE_STORAGE_ACTIVE, ORE_STORAGE_SAVE))

# Dieselben Kostenfaktoren OHNE die Lager (Seed und Material Storage) - fuer die
# Spalte "Lager-Bonus/h": was die gebauten Lager einbringen. Gerechnet wird dafuer
# jede Kette ein zweites Mal mit diesen Faktoren (`without_storage` in recipes.py).
SMELTING_ONLY_COST_MULTIPLIER = saving_factor((SMELTING_MAGIC_ACTIVE, SMELTING_MAGIC_SAVE))
COST_MULTIPLIER_WITHOUT_STORAGE = {
    "Farming": saving_factor((FARMING_TRICKERY_ACTIVE, FARMING_TRICKERY_SAVE)),
}

# Und OHNE die Guardian-Werkzeuge - fuer "Werkzeug-Bonus/h". Ihre Drops (Mallet,
# Lamp) fehlen in dieser Variante ganz, der Brewing spoon spart nichts.
COST_MULTIPLIER_WITHOUT_TOOLS = {"Brewing": 1.0}

# Zutaten, auf die der Perk laut Wiki NICHT wirkt. Abgleich ueber den Item-Namen, damit
# auch otherworldly_bar erfasst wird (enthaelt Astronomical ore, heisst aber nicht so).
# Spieltext 02.12.2026: "excluding Astronomical & OW ore".
SMELTING_MAGIC_EXCLUDED_ITEM_NAMES = ("astronomical_ore", "otherworldly_ore")


if _account and (equip() >= 1 or CLAN_GATHERERS_SPEED_BOOST >= 1):
    raise ValueError("Ausrüstung plus Werkzeug und der Sammlerbonus müssen jeweils unter 100 % liegen.")


SKILLS: dict[str, SkillConfig] = {
    "Mining":      SkillConfig(equipment_speed_boost=equip(), has_tool=True, is_gathering=True, gloves_owned=True),
    "Fishing":     SkillConfig(equipment_speed_boost=equip(), has_tool=True, is_gathering=True, gloves_owned=True,
                               yield_multiplier=2.0,     # Fisherman: 100% doppelte Ausbeute
                               extra_yield_xp=True),     # "Better fisherman": ingame +25 % XP (02.12.2026)
    "Foraging":    SkillConfig(equipment_speed_boost=equip(), has_tool=True, is_gathering=True, gloves_owned=True,
                               yield_multiplier=1.5,     # Power Forager: 50% Chance auf doppelte Beute
                               extra_yield_xp=False),    # nur setzen, falls es einen XP-Rueckgabe-Perk gibt
    "Woodcutting": SkillConfig(equipment_speed_boost=equip(), has_tool=True, is_gathering=True, gloves_owned=True,
                               yield_multiplier=2.0,     # Lumberjack: 100% doppelte Ausbeute
                               extra_yield_xp=True),     # "Better lumberjack": ingame +25 % XP (02.12.2026)
    "Cooking":     SkillConfig(equipment_speed_boost=equip(), has_tool=True, gloves_owned=True),
    "Carpentry":   SkillConfig(equipment_speed_boost=equip(False), gloves_owned=True),
    "Smithing":    SkillConfig(equipment_speed_boost=equip(False)),
    # Saatgut-Ersparnis: Potion of Trickery + Seed Storage (s. FARMING_COST_MULTIPLIER)
    "Farming":     SkillConfig(equipment_speed_boost=equip(False), cost_multiplier=FARMING_COST_MULTIPLIER),
    "Crafting":    SkillConfig(equipment_speed_boost=equip(), has_tool=True),
    "Agility":     SkillConfig(equipment_speed_boost=equip(), has_tool=True),
    "Plundering":  SkillConfig(equipment_speed_boost=equip(), has_tool=True, gloves_owned=True),
    # Brewing hat ein eigenes Werkzeug (Stand 18.08.2026) - vorher stand hier
    # konservativ die Grundausruestung ohne Werkzeugbonus.
    "Brewing":     SkillConfig(equipment_speed_boost=equip(), has_tool=True,
                               # Guardian's brewing spoon: 10 % weniger Zutaten
                               cost_multiplier=saving_factor((True, GUARDIAN_SPOON_INGREDIENT_SAVE))),

    # Keine normalen Markt-Item-Rezepte. Namen exakt wie im Tasks-Block der API.
    "Combat": SkillConfig(excluded=True),
    "Enchanting": SkillConfig(excluded=True),
    "Invocation": SkillConfig(excluded=True),
    "ItemCreation": SkillConfig(excluded=True),
}

if not ASSUME_TOOL_EQUIPPED_PER_SKILL:
    for _name, _cfg in SKILLS.items():
        if _cfg.has_tool and _name != CURRENTLY_EQUIPPED_TOOL_SKILL:
            _cfg.equipment_speed_boost -= EQUIPPED_TOOL_BONUS
            _cfg.has_tool = False

DEFAULT_SKILL_CONFIG = SkillConfig()  # unbekannte/neue Skills: keine Boosts, aber drin


def skill_cfg(skill_name: str) -> SkillConfig:
    return SKILLS.get(skill_name, DEFAULT_SKILL_CONFIG)


# ------------------------------------------------------------------
# Markt-Filter (account-unabhaengig)
# ------------------------------------------------------------------

# VERKAUFEN und KAUFEN sind zwei verschiedene Fragen an zwei verschiedene Seiten des
# Buchs, und sie wurden hier lange gemeinsam beantwortet:
#
#   verkaufen -> es zaehlen die KAUFGEBOTE (bid, buyVol). Ob jemand teuer anbietet,
#                ist voellig egal, wenn ich verkaufen will.
#   kaufen    -> es zaehlen die ANGEBOTE (ask, sellVol).
#
# Dazu kam eine pauschale Grenze `MIN_SELL_VOLUME = 10000` auf `buyVol`. Das Feld ist
# aber die Menge AM BESTEN GEBOT, nicht die Tiefe des Buchs - und damit verwarf die
# Grenze Items, die bestens handelbar sind: yew_log und yew_plank fielen genauso auf
# den NPC-Preis zurueck wie oak (bestes Gebot 6.178 Stueck, eine Stufe tiefer 327.915).
#
# Die Tiefe beantwortet deshalb, wer sie kennt: der Orderbuch-Durchlauf im Sheet
# "Begruendung" (`walk_orderbook`), der eine Stunde Produktion wirklich durch die
# Gebotsstufen verkauft. Hier steht nur noch die Frage, ob es ueberhaupt ein Gebot
# gibt - und ein duennes Top-Gebot ist eine WARNUNG, kein Ausschluss.
MIN_SELL_BID_VOLUME = 1        # es muss ein Kaufgebot mit Menge geben, mehr nicht
MIN_BUY_ASK_VOLUME = 50        # Zutatenkauf: die Angebotsseite muss echt sein
THIN_BID_HOURS = 1.0           # Warnung, wenn das Top-Gebot < 1 h Produktion schluckt
MAX_SPREAD_RATIO = 1.0         # Warnung ab Ask > 2x Bid
MAX_AVG_DEVIATION_RATIO = 0.5  # Warnung ab >50% Abweichung vom 24h-Schnitt
LIQUIDITY_WARNING_RATIO = 5.0  # Warnung ab Bedarf/Absatz > 5x Marktvolumen

# Ein Eintrag im Buch, der um mehr als diesen Faktor vom GEHANDELTEN Schnitt
# abweicht, ist kein Marktpreis, sondern ein Versehen oder Absicht - Anlass war
# Oak am 04.10.2026: ein Angebot zu 464.650 g (Schnitt 95 g) und ein Gebot zu 1 g,
# je ein Stueck. Massstab ist der Schnitt, weil ein Eintrag, den niemand annimmt,
# ihn nicht bewegt. Solche Eintraege zaehlen nirgends: nicht im Bestpreis, nicht
# beim Verkauf durchs Buch, nicht im Chart (s. README, "Ausreisser im Buch").
OUTLIER_PRICE_FACTOR = 10.0


# ------------------------------------------------------------------
# Optionale Auswertungen (kosten zusaetzliche Live-Requests)
# ------------------------------------------------------------------

SHOW_PRICE_SENSITIVITY_CHART = True   # PNG + Excel-Sheet, 1 Request je Top-N-Item
PRICE_SENSITIVITY_TOP_N = 10

# Farben der Item-Linien im Sensitivitaets-Chart. Feste Reihenfolge statt matplotlibs
# Standardzyklus: der vergibt an Position 4 ein Rot, und Rot gehoert hier der
# NPC-Markierung. Ausgeschlossen ist alles, was mit NPC_MARKER_COLOR verwechselbar ist
# (Grenze Delta-E 10 bei Normalsicht) - die Markierung traegt ihre Form.
#
# Die REIHENFOLGE ist der Sicherheitsmechanismus: geprueft werden BENACHBARTE Paare,
# aehnliche Toene duerfen sich also nicht beruehren, und die kraeftigen Farben stehen
# vorn (bei TOP_N=10 kommen genau die ersten zehn zum Einsatz). Wer umsortiert oder
# ergaenzt, prueft neu. Schlechtestes Paar: Delta-E 9.1 farbfehlsichtig, 15.6 normal.
PRICE_SENSITIVITY_SERIES_COLORS = [
    "#2a78d6",  # blau
    "#eb6834",  # orange
    "#1baf7a",  # aqua
    "#eda100",  # gelb
    "#b05fd6",  # lila
    "#e87ba4",  # magenta
    "#4a3aa7",  # violett
    "#8c2f5a",  # weinrot
    "#6da7ec",  # hellblau
    "#008300",  # gruen
    "#d95f9a",  # altrosa
    "#c77800",  # dunkelorange
    "#7b3f00",  # braun
    "#7f8c1a",  # oliv
]
# Reserve, falls TOP_N ueber 14 steigt: dann traegt zusaetzlich der Linienstil die
# Unterscheidung (14 Farben x 3 Stile = 42 Kombinationen). Bei TOP_N <= 14 bleibt jede
# Linie durchgezogen - eine fuenfzehnte Farbe zu erfinden waere der falsche Weg, die haelt
# die Abstaende nicht mehr ein.
PRICE_SENSITIVITY_SERIES_STYLES = ["-", "--", ":"]
NPC_MARKER_COLOR = "#d03b3b"          # reserviert: "NPC-Verkauf gleich gut oder besser"

# Sheet "Begruendung": rechnet eine Stunde Produktion durch die echten Kaufgebot-Stufen
# im Player Shop, statt zu unterstellen, dass alles zum besten Gebot weggeht.
SHOW_REASON_ANALYSIS = True

# 0 misst beim Sofortverkauf alle profitablen Ketten, mit Geduld auch die übrigen.
# Wenn die Spitzengebote
# wenig Volumen haben, kann ein zunächst niedriger platziertes Item die beste
# Farm werden. Ein positives Limit beschränkt die Abrufe auf die ersten N.
#
# Hier stand einmal ein REASON_TOP_N = 10 daneben, das die Begruendung kuerzte -
# und weil die Empfehlung ihre Zahl aus der gekuerzten Liste zog, standen von 30
# Messungen zehn im Blatt und 184 Zellen blieben leer. Jede Messung bleibt jetzt.
REASON_CANDIDATES = 0

# Sekunden zwischen zwei Orderbuch-Abrufen. Die API laesst 50 je Minute zu
# (nachzulesen unter https://query.idleclans.com/api/Meta/limits); 1,5 s sind 40
# und lassen zehn fuer anderes uebrig. Hier liefen einmal acht Abrufe parallel bis
# ins Limit: danach stand der Lauf, und am 25.12.2026 meldete das Spiel "Failed to
# communicate with the API" - vermutlich, weil es am selben Kontingent haengt.
# Kommt die Meldung weiter, hier 2 einstellen (30 je Minute).
ORDERBOOK_REQUEST_INTERVAL_S = 1.5

# Wird trotzdem gedrosselt (HTTP 429), wartet der Abruf bis zum naechsten Fenster,
# so oft wie hier steht - ein fehlendes Buch hiesse sonst eine Luecke.
ORDERBOOK_QUOTA_RETRIES = 3

# Preis-Position: aktueller Erloes gegen den 30-Tage-Schnitt desselben Items. Ab dieser
# Abweichung wird es in der Bewertung erwaehnt (0.10 = 10%).
PRICE_POSITION_HINT_RATIO = 0.10

# 24-h-Test: eine ganze Tagesproduktion durchs Orderbuch verkauft (der Rest an den
# NPC). Bleibt davon je Stunde mindestens DAY_TEST_OK des Stundenwerts, laesst sich
# das Item einen Tag lang farmen, ohne den eigenen Preis zu ruinieren; ab
# DAY_TEST_TIGHT ist es knapp, darunter nicht. Gemeldet am 02.12.2026 an chestnut:
# eine Stunde ging zu 152 g weg, nach ~8 h war der eine Kaeufer bedient und es
# blieben 90 g.
DAY_TEST_HOURS = 24
DAY_TEST_OK = 0.90
DAY_TEST_TIGHT = 0.70

# Wonach die Top-Liste sortiert wird:
#   "instant"  - alles ins beste Gebot verkauft, Geld ist sofort da
#   "patience" - eigenes Angebot eingestellt und gewartet
#
# Der Unterschied ist gross: ein Item kann beim Sofortverkauf einbrechen (duennes Gebot)
# und mit eigenem Angebot trotzdem das beste sein. Wer das Gold nicht sofort braucht,
# stellt hier "patience" ein — dann zaehlt aber die Spalte "Wartezeit (h)": eine Stunde
# Produktion kann Tage im Buch liegen.
#
# Hier standen bis zum 11.10.2026 "sofort" und "geduld", waehrend der Code seit der
# Englisch-Umbenennung auf "patience" pruefte: wer "geduld" einstellte, bekam still den
# Sofortverkauf. Ein Wert ausserhalb von RANKING_BASES bricht den Lauf deshalb ab.
RANKING_BASES = ("instant", "patience")
RANKING_BASIS = "instant"

# Ritual Power: welches Item gibt am meisten RP fuer das wenigste Gold (Blaetter
# "Ritual_Power" und "Ritual_Einkauf", `ritual.py`). Je Weg - Kaufgebot und
# Sofortkauf - wird das Buch der RITUAL_CANDIDATES billigsten Items angesehen. Mit 25
# blieben am 09.12.2026 sechs Kaufgebote uebrig: die meisten billigen Schnitte trugen
# nur ein paar verkaufte Stueck am Tag. Aus demselben Grund zaehlt ein Tagesschnitt
# erst, wenn am Tag Items fuer RITUAL_MIN_DAY_POWER RP gehandelt wurden.
SHOW_RITUAL_POWER = True
RITUAL_CANDIDATES = 40
RITUAL_MIN_DAY_POWER = 100_000

SHOW_LONGTERM_AVERAGES = False        # 1 Request PRO ITEM in Rohdaten -> Minuten

# Feldnamen des comprehensive-Endpoints, live verifiziert.
COMPREHENSIVE_AVG_FIELDS = {
    "Avg1D": "averagePrice1Day",
    "Avg7D": "averagePrice7Days",
    "Avg30D": "averagePrice30Days",
}
COMPREHENSIVE_VOLUME_FIELD = "tradeVolume1Day"


# ------------------------------------------------------------------
# Lauf-Sanity-Check
# ------------------------------------------------------------------

RUN_STATS_HISTORY_LIMIT = 50     # so viele Laeufe werden aufgehoben
MARKET_DROP_WARNING_RATIO = 0.3  # Einbruch bei Markt-Kennzahlen, ab dem gewarnt wird

# Struktur-Werte aus der Game-Data sollten nur wachsen; Markt-Werte duerfen schwanken.
STRUCTURAL_STATS = ["tasks_count", "recipes_count", "item_info_count"]
MARKET_STATS = ["market_map_count", "rohdaten_count", "in_ketten_count", "realistic_count"]

# Plausibilitaetsfenster fuer eine Aktion (deckt auf, wenn BaseTime nicht mehr in ms kommt)
MIN_PLAUSIBLE_ACTION_SEC = 0.3
MAX_PLAUSIBLE_ACTION_SEC = 300.0


# ------------------------------------------------------------------
# Historie (SQLite)
# ------------------------------------------------------------------
#
# Excel und Chart werden bei jedem Lauf UEBERSCHRIEBEN - das bleibt so, sie sind die
# Antwort auf "was farme ich jetzt". Was dabei verloren ging, ist die zweite Frage:
# "war das gestern auch schon so?". Ein Preissturz sieht in einer Momentaufnahme
# genauso aus wie ein dauerhaft schlechtes Item.
#
# Deshalb eine Datenbank neben den Dateien statt datierter Excel-Kopien: hundert
# .xlsx im Ordner beantworten keine einzige Frage, ohne dass man sie alle oeffnet.
HISTORY_PATH = os.path.join(OUTPUT_DIR, "market_history.sqlite")
HISTORY_ENABLED = True

# Orderbuchtiefe nur fuer die wichtigsten Kandidaten: eine Stufe je Item und Lauf ist
# die groesste Tabelle von allen, und fuer Item 400 der Rangliste sieht sie nie jemand
# an. Gespeichert wird, was ohnehin schon abgerufen wurde (Sheet "Begruendung").
HISTORY_ORDERBOOK_TOP_N = 10

# Aufbewahrung. Die Detailzeilen sind das Grosse (ein paar hundert je Lauf), die
# Tageswerte das Kleine - deshalb werden Details nach 90 Tagen zu Tageswerten
# zusammengefasst und geloescht, statt sie ewig mitzuschleppen.
HISTORY_DETAIL_DAYS = 90
HISTORY_ORDERBOOK_DAYS = 30
HISTORY_DAILY_DAYS = 365
HISTORY_RUN_LIMIT = 100

# Anzahl Stundenplätze für Studio, Verlauf, Konsole und das Excel-Diagramm.
# Die beiden filterbaren Excel-Ranglisten enthalten alle selbst farmbaren Kandidaten.
SUMMARY_TOP_N = 15
SUMMARY_HISTORY_RUNS = 30

# Diese Werte gehen in den Config-Hash jedes Laufs. Aendert sich einer, sind zwei
# Laeufe nicht mehr vergleichbar - und man sieht in der Historie, WARUM ein Item
# ploetzlich anders dasteht, statt es dem Markt anzulasten.
CONFIG_HASH_KEYS = [
    "SKILLS", "SKILL_RELIABILITY", "SMELTING_MAGIC_EXCLUDED_ITEM_NAMES",
    "SHOW_REASON_ANALYSIS", "REASON_CANDIDATES",
    "EQUIPMENT_BASE_BOOST", "EQUIPPED_TOOL_BONUS", "GLOVES_DOUBLE_CHANCE",
    "CLAN_GATHERERS_SPEED_BOOST", "XP_BOOST_TOTAL", "DAILY_XP_BOOST",
    "NPC_SELL_BOOST_MULTIPLIER", "PLAYER_MARKET_TAX", "PLAYER_MARKET_TAX_MIN_TOTAL",
    "FARMING_TRICKERY_ACTIVE", "FARMING_TRICKERY_SAVE", "PLANK_BARGAIN_SAVE",
    "DELICATE_MANUFACTURING_SAVE", "DELICATE_MANUFACTURING_FLAX",
    "SEED_STORAGE_ACTIVE", "SEED_STORAGE_SAVE",
    "ORE_STORAGE_ACTIVE", "ORE_STORAGE_SAVE",
    "SMELTING_MAGIC_ACTIVE", "SMELTING_MAGIC_SAVE",
    "FARMING_COST_MULTIPLIER", "SMITHING_SMELTING_COST_MULTIPLIER",
    "AUTO_COOK_CHANCE", "AUTO_COOK_SELL_REST", "GATHERING_GOLD_SHARE",
    "GUARDIAN_SPOON_INGREDIENT_SAVE", "GUARDIAN_MALLET_PLANK_CHANCE", "GUARDIAN_LAMP_COAL_CHANCE",
    "TRICKERY_GOLD_IN_GOLD_H",
    "MIN_SELL_BID_VOLUME", "MIN_BUY_ASK_VOLUME", "OUTLIER_PRICE_FACTOR",
    "RANKING_BASIS",
]
