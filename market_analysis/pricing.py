"""Preis- und Kettenlogik ohne pandas, Excel oder Netz.

Warum eigenes Modul: das hier sind die Entscheidungen, an denen der ganze Lauf
haengt - an wen wird verkauft, was kostet eine Zutat, was kostet eine Kette. Sie
lagen in `analysis.py` zwischen DataFrames und Excel-Formatierung, und damit waren
sie nur pruefbar, wenn pandas installiert ist. Die CI installiert es nicht, also
lief genau der rechnende Teil in keinem Test.

Dieselbe Richtung wie beim Studio im Hauptprojekt: nicht die Ausgabe testbar
machen, sondern die Logik aus ihr heraus. Dazu gehoert die Marktwert-Datei fuer
den Autoclicker (`export_market_values`): sie braucht nur `sale_values()` und die
Standardbibliothek, lag aber lange in `analysis.py` und war deshalb nur mit pandas
pruefbar.
"""

from __future__ import annotations

import json
import os
from typing import NamedTuple

try:
    from .config import (
        AUTO_COOK_CHANCE, AUTO_COOK_SELL_REST, GATHERING_GOLD_SHARE, GOLD_ITEM_ID,
        GUARDIAN_LAMP_COAL_CHANCE, GUARDIAN_MALLET_PLANK_CHANCE,
        GOLD_ITEM_PRICE, MAX_AVG_DEVIATION_RATIO, MAX_SPREAD_RATIO, MIN_BUY_ASK_VOLUME,
        MIN_SELL_BID_VOLUME, NPC_SELL_BOOST_MULTIPLIER, SKILL_RELIABILITY,
        TRICKERY_GOLD_IN_GOLD_H, THIN_BID_HOURS, net_player_price, skill_cfg,
    )
except ImportError:  # direkter Skriptstart
    from config import (  # type: ignore
        AUTO_COOK_CHANCE, AUTO_COOK_SELL_REST, GATHERING_GOLD_SHARE, GOLD_ITEM_ID,
        GUARDIAN_LAMP_COAL_CHANCE, GUARDIAN_MALLET_PLANK_CHANCE,
        GOLD_ITEM_PRICE, MAX_AVG_DEVIATION_RATIO, MAX_SPREAD_RATIO, MIN_BUY_ASK_VOLUME,
        MIN_SELL_BID_VOLUME, NPC_SELL_BOOST_MULTIPLIER, SKILL_RELIABILITY,
        TRICKERY_GOLD_IN_GOLD_H, THIN_BID_HOURS, net_player_price, skill_cfg,
    )



# ---------------------------------------------------------------
# Marktzustand: verkaufen und kaufen sind zwei Fragen
# ---------------------------------------------------------------

def valid_sell_market(item: dict | None) -> bool:
    """Kann ich hier VERKAUFEN? Es zaehlen nur die Kaufgebote.

    Die Angebotsseite ist dabei voellig egal: dass niemand billig anbietet, hindert
    mich nicht daran, in ein bestehendes Gebot zu verkaufen. Frueher musste ein Item
    BEIDE Seiten erfuellen, und ausserdem 10.000 Stueck am besten Gebot - das hat
    yew_log und yew_plank auf den NPC-Preis zurueckgeworfen, obwohl im Buch darunter
    tiefe Nachfrage steht.
    """
    if not item:
        return False
    return item.get("buy", 0) > 0 and item.get("buyVol", 0) >= MIN_SELL_BID_VOLUME


def valid_buy_market(item: dict | None) -> bool:
    """Kann ich hier KAUFEN? Es zaehlen nur die Verkaufsangebote."""
    if not item:
        return False
    return item.get("sell", 0) > 0 and item.get("sellVol", 0) >= MIN_BUY_ASK_VOLUME


def wide_spread(item: dict | None) -> bool:
    """Weiche WARNUNG: Ask liegt um mehr als MAX_SPREAD_RATIO ueber Bid."""
    if not item or item.get("buy", 0) <= 0:
        return False
    return abs(item["sell"] - item["buy"]) / item["buy"] > MAX_SPREAD_RATIO


def price_anomaly(item: dict | None) -> bool:
    """Weiche WARNUNG: weicht Bid/Ask stark vom 24h-Schnitt ab?

    Alle drei Werte sind BRUTTO (so kommen sie aus der API) - hier wird nichts
    versteuert, sonst verglichen man einen Nettopreis mit einem Bruttoschnitt und
    haette bei jedem Item dieselbe kuenstliche Abweichung.

    **Eine fehlende Seite ist kein Preis.** Verglichen wird nur, was im Buch
    steht: ohne Angebot lag `sell` bei 0, und 0 gegen den Schnitt ist immer eine
    Abweichung von 100 % - jedes Item ohne Angebot (auch eins, dessen
    Ausreisser `corrected_top` gerade entfernt hatte) hiess "Preis untypisch" und
    fiel aus der sauberen Liste der Konsole.
    """
    if not item:
        return False
    avg = item.get("avg", 0)
    if avg <= 0:
        return False
    return any(price > 0 and abs(price - avg) / avg > MAX_AVG_DEVIATION_RATIO
               for price in (item.get("buy", 0), item.get("sell", 0)))


def thin_top_bid(item: dict | None, units_per_hour: float) -> bool:
    """Schluckt das beste Gebot weniger als `THIN_BID_HOURS` Stunden Produktion?

    Das ist die Frage, die `MIN_SELL_VOLUME` frueher mit einem Ausschluss beantwortet
    hat - und zwar mit einer festen Stueckzahl, die nichts damit zu tun hat, wie viel
    man ueberhaupt produziert. 10.000 Stueck sind bei 200 Stk/h zwei Tage Vorrat und
    bei 40.000 Stk/h eine Viertelstunde.

    Heute ist es eine Warnung: das Item wird trotzdem am Markt gerechnet, denn wie
    tief das Buch unter dem Top-Gebot ist, weiss der Bulk-Endpoint gar nicht.
    """
    if not item or units_per_hour <= 0:
        return False
    amount = item.get("buyVol", 0)
    if amount <= 0:
        return False
    return amount / units_per_hour < THIN_BID_HOURS


def is_player_shop_tradeable(item_info: dict) -> bool:
    """Darf das Item im Player Market gelistet werden? (API-Flag CanNotBeTraded)"""
    return bool(item_info.get("can_trade", True))


def npc_sell_price(item_id: int, item_info_map: dict) -> float:
    """Sofortverkauf an den NPC-Vendor (unbegrenztes Volumen), steuerfrei."""
    entry = item_info_map.get(item_id)
    if entry is None or not entry.get("can_sell_to_npc", True):
        return 0.0
    return entry.get("base_value", 0) * NPC_SELL_BOOST_MULTIPLIER


class SalesChannel(NamedTuple):
    """Wohin das Endprodukt geht - und wie sicher das ist."""
    price: float            # netto je Stueck, auf diesem Weg
    to_npc: bool
    npc_price: float
    reason: str             # leer, solange ueberhaupt ein Weg existiert


def effective_sell_price(item_id: int, market_map: dict, item_info_map: dict,
                         amount: float = 1.0) -> SalesChannel:
    """Bester Verkaufsweg: Kaufgebot im Player Shop gegen NPC-Vendor, netto gegen netto.

    `amount` ist die Stueckzahl, die in EINEM Angebot landet (typisch: Stueck pro
    Stunde). Sie entscheidet ueber die Marktsteuer, denn die greift erst ab 100 Gold
    Gesamtwert - ohne sie verloere ein 3-Gold-Item bei jedem Vergleich 1%, das es
    im Spiel nie zahlt.

    Verkauft wird ins GEBOT, also zaehlt auch nur die Gebotsseite (`valid_sell_market`).
    Wie tief das Buch darunter ist, beantwortet der Orderbuch-Durchlauf im Sheet
    "Begruendung"; hier waere jede Schaetzung darueber geraten.
    """
    m = market_map.get(item_id)
    info = item_info_map.get(item_id, {})
    tradeable = is_player_shop_tradeable(info)
    npc_possible = bool(info.get("can_sell_to_npc", True))

    player_net = (net_player_price(m["buy"], amount)
                  if (tradeable and valid_sell_market(m)) else 0.0)
    npc = npc_sell_price(item_id, item_info_map)

    if npc <= 0 and player_net <= 0:
        if not tradeable:
            market_reason = "Nicht am Player-Markt handelbar (CanNotBeTraded)"
        elif not m or m.get("buy", 0) <= 0:
            market_reason = "Kein Kaufgebot im Player Shop"
        else:
            market_reason = f"Kaufgebot ohne Menge (BuyVol < {MIN_SELL_BID_VOLUME})"
        npc_reason = ("kein NPC-Verkauf erlaubt (CanNotBeSoldToGameShop)"
                     if not npc_possible else "kein NPC-Preis (BaseValue 0)")
        return SalesChannel(0.0, False, npc, f"{market_reason} + {npc_reason}")

    if npc > player_net:
        return SalesChannel(npc, True, npc, "")
    return SalesChannel(player_net, False, npc, "")


def sale_values(market_map: dict, item_info_map: dict) -> dict:
    """Item-Name -> was EIN Stueck beim Verkauf bringt: netto, ueber den besseren Weg.

    Das ist die Marktwert-Tabelle fuer den Autoclicker. Der sortiert gefundene Items
    danach, und dort zaehlt, was ein Item wert ist. Hier stand die Marge aus den
    Rohdaten - was ein Rezept abwirft, wenn man seine Zutaten kauft: titanium_platebody
    stand bei -2.430, obwohl es fuer rund 18.000 weggeht, und 105 von 194 Eintraegen
    waren negativ, die wertvollsten Items waeren also zuletzt geklickt worden. Dazu
    waren die Schluessel Rezeptnamen (`oak`) statt Item-Namen (`oak_log`).

    Jedes Item mit Preis, nicht nur Rezept-Ergebnisse - gefunden wird auch Beute.
    Ein Stueck heisst: Steuer erst ab 100 g Stueckpreis (`net_player_price`).
    """
    values: dict[str, float] = {}
    for item_id, info in item_info_map.items():
        name = str(info.get("name") or "").strip()
        price = effective_sell_price(item_id, market_map, item_info_map).price
        if name and price > values.get(name, 0.0):
            values[name] = round(price, 2)
    return values


def export_market_values(market_map: dict, item_info_map: dict, path: str) -> int:
    """Schreibt eine schlanke Item-Name -> Verkaufswert-Tabelle als JSON.

    Der Autoclicker kann seine Item-Klicks danach sortieren statt nach einer von
    Hand getippten Prioritaetszahl — ohne dass eine Seite die andere importiert.
    Was darin steht und warum es nicht mehr die Marge aus den Rohdaten ist, sagt
    `sale_values()`.

    Absichtlich nur Name -> Zahl: alles Weitere waere fuer die Klick-Reihenfolge
    bedeutungslos, und eine schmale Datei kann nicht veralten wie eine breite.
    Gibt die Anzahl geschriebener Eintraege zurueck; ohne einen einzigen Wert wird
    nichts geschrieben (eine vorhandene Datei bleibt dann, wie sie ist).
    """
    values = sale_values(market_map, item_info_map)
    if not values:
        return 0
    write_json_atomic(path, values, sort_keys=True)
    return len(values)


def write_json_atomic(path: str, data: dict, *, sort_keys: bool = False) -> None:
    """Marktwerte und Item-Katalog jeweils als vollständige Datei veröffentlichen."""
    # **Erst ganz schreiben, dann ersetzen.** Die Datei wurde direkt zum
    # Überschreiben geöffnet: brach das Schreiben ab, lag ein JSON-Fragment da,
    # der Autoclicker las eine leere Tabelle und sortierte wieder nach der
    # getippten Priorität — die letzte gültige Fassung war weg. Die Temp-Datei
    # liegt im selben Ordner, damit `os.replace` atomar bleibt (kein Wechsel
    # des Laufwerks). Eine eigene Kopie von `atomic_write`: die Analyse
    # importiert nichts aus dem Autoclicker.
    folder = os.path.dirname(path) or "."
    os.makedirs(folder, exist_ok=True)
    partial = path + ".part"
    try:
        with open(partial, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=sort_keys)
            f.flush()
            os.fsync(f.fileno())
        os.replace(partial, path)
    except BaseException:
        try:
            os.remove(partial)
        except OSError:
            pass
        raise


# ---------------------------------------------------------------
# Zutatenpreise
# ---------------------------------------------------------------

class IngredientPrice(NamedTuple):
    price: float
    known: bool


def gathering_gold(skill: str, item_id, amount: float, item_info_map: dict | None) -> float:
    """Gold-Beute fuer `amount` gesammelte Stueck von `item_id` (s. GATHERING_GOLD_SHARE).

    Nur in Gathering-Skills, und am GRUNDWERT des Items, nicht am NPC-Preis: das
    Spiel rechnet sie ohne die Verkaufsboni (coal_ore: 25 % von 11 g, nicht von 12,7 g).
    """
    if amount <= 0 or GATHERING_GOLD_SHARE <= 0 or not skill_cfg(skill).is_gathering:
        return 0.0
    base = (item_info_map or {}).get(item_id, {}).get("base_value", 0) or 0
    return amount * base * GATHERING_GOLD_SHARE


def ingredient_price(item_id, market_map: dict) -> IngredientPrice:
    """Was ein Stueck dieser Zutat am Markt kostet - und ob der Preis bekannt IST.

    Zwei Faelle, die frueher beide als 0 durchgingen und damit ein Rezept billiger
    aussehen liessen, als es ist:

    - **Gold ist ein Item.** Die API fuehrt Gold als ItemId 19, und Carpentry-Rezepte
      zahlen damit. Ein Markteintrag existiert dafuer natuerlich nicht - die Zeile
      fiel also unter "unbekannt" und kostete nichts. Ein Gold kostet ein Gold.
    - **Wirklich unbekannt.** Kein Markteintrag, kein Angebot, Preis 0: dann ist der
      Preis nicht null, sondern nicht bekannt. Der Aufrufer muss das Ergebnis als
      unvollstaendig kennzeichnen, statt weiterzurechnen (`known=False`).
    """
    if item_id == GOLD_ITEM_ID:
        return IngredientPrice(GOLD_ITEM_PRICE, True)
    entry = market_map.get(item_id)
    if not entry:
        return IngredientPrice(0.0, False)
    price = entry.get("sell", 0) or 0.0
    if price <= 0:
        return IngredientPrice(0.0, False)
    return IngredientPrice(float(price), True)


class CostPicture(NamedTuple):
    """Materialkosten EINER Aktion, plus was daran unsicher ist."""
    costs: float
    complete: bool
    missing_ones: tuple
    market_unhealthy: bool
    anomaly_price: bool
    spread_warning: bool
    max_liquidity: float


def cost_per_action(costs: list, market_map: dict, actions_per_hour: float = 0.0,
                      item_info_map: dict | None = None) -> CostPicture:
    """Summiert die Kostenzeilen eines Rezepts und meldet, was fehlt."""
    total = 0.0
    complete = True
    missing_ones: list = []
    unhealthy = anomaly = spread = False
    max_ratio = 0.0

    for c in costs:
        item_id = c.get("Item")
        amount = c.get("Amount", 0) or 0.0
        price, known = ingredient_price(item_id, market_map)
        if not known:
            complete = False
            unhealthy = True
            missing_ones.append(_ingredient_name(item_id, item_info_map))
            continue
        total += price * amount
        if item_id == GOLD_ITEM_ID:
            continue          # Gold hat keinen Markt, den man bewerten koennte
        cm = market_map.get(item_id)
        if not valid_buy_market(cm):
            unhealthy = True
        if price_anomaly(cm):
            anomaly = True
        if wide_spread(cm):
            spread = True
        if cm and cm.get("sellVol", 0) > 0 and actions_per_hour > 0:
            max_ratio = max(max_ratio, (amount * actions_per_hour) / cm["sellVol"])

    return CostPicture(total, complete, tuple(missing_ones), unhealthy, anomaly,
                      spread, max_ratio)


def _ingredient_name(item_id, item_info_map: dict | None) -> str:
    if item_info_map:
        entry = item_info_map.get(item_id)
        if entry and entry.get("name"):
            return str(entry["name"])
    return f"item_{item_id}"


# ---------------------------------------------------------------
# Ketten
# ---------------------------------------------------------------

class Chain(NamedTuple):
    """Ergebnis einer rekursiven Kettenaufloesung."""
    time_ms: float
    costs: float
    steps_list: list        # Zutaten stehen vor ihrer Verarbeitung.
    liquidity: float
    self_sufficient: bool
    side_yield: float       # z.B. der rohe Fischrest beim Auto-Cook
    costs_known: bool
    missing_ones: tuple
    # Je Nebenprodukt ``(item_id, Stueck je Stueck Endprodukt, NPC-Preis)`` - damit
    # die Begruendung auch den Nebenertrag durchs Orderbuch verkaufen kann statt ihn
    # zum Papier-Wert stehen zu lassen.
    side_items: tuple = ()
    # Gold-Beute aller Sammelschritte der Kette (s. `gathering_gold`). Eigenes Feld
    # und nicht Teil von `side_yield`: die Begruendung ersetzt den Nebenertrag durch
    # seinen Verkauf im Orderbuch, und Gold verkauft man nicht.
    gathering_gold: float = 0.0


def _empty(costs: float = 0.0, liquidity: float = 0.0, self_sufficient: bool = False,
          costs_known: bool = True, missing_ones: tuple = ()) -> Chain:
    return Chain(0.0, costs, [], liquidity, self_sufficient, 0.0, costs_known, missing_ones)


def attach_plank_drops(recipes: list, chance: float = GUARDIAN_MALLET_PLANK_CHANCE) -> list:
    """Guardian's mallet: Woodcutting-Rezepte bekommen ihre Planke als Bonus-Drop.

    Welche Planke zu welchem Stamm gehoert, sagen die Planken-Rezepte selbst
    (Carpentry, Name `*_plank`, genau eine Zutat ausser Gold). Gibt dieselbe Liste
    zurueck; jedes Woodcutting-Rezept mit Planke traegt danach
    ``bonus_drops = ((planke, Chance je Aktion),)``. Ohne Chance aendert sich nichts.
    """
    if chance <= 0:
        return recipes
    plank_of = {}
    for r in recipes:
        logs = [c["Item"] for c in r["costs"] if c.get("Item") != GOLD_ITEM_ID]
        if r["skill"] == "Carpentry" and str(r["name"]).endswith("_plank") and len(logs) == 1:
            plank_of[logs[0]] = r["item_id"]
    for r in recipes:
        if r["skill"] == "Woodcutting" and r["item_id"] in plank_of:
            r["bonus_drops"] = ((plank_of[r["item_id"]], chance),)
    return recipes


COAL_RECIPE = "coal_ore"


def attach_coal_drops(recipes: list, chance: float = GUARDIAN_LAMP_COAL_CHANCE) -> list:
    """Guardian's lamp: Erze ueber Kohle bekommen Kohle als Bonus-Drop je Aktion.

    "Higher quality ore" ist hier jedes Mining-Rezept mit hoeherem Level als
    `coal_ore` - Kohle selbst und die Erze darunter nicht. Nach dem Level und nicht
    nach dem Namen: hier stand zusaetzlich `*_ore`, und amethyst ging leer aus, obwohl
    das Spiel +34,7 Kohle je Stunde zeigt (25.12.2026). Kommt zu einem vorhandenen
    Bonus-Drop dazu, statt ihn zu ersetzen. Die Kohle gibt auch ihre XP: amethyst
    zeigt dafuer +1,4 %.
    """
    if chance <= 0:
        return recipes
    coal = next((r for r in recipes if r["skill"] == "Mining" and r["name"] == COAL_RECIPE), None)
    if coal is None:
        return recipes
    for r in recipes:
        if (r["skill"] == "Mining" and r is not coal
                and (r.get("level") or 0) > (coal.get("level") or 0)):
            r["bonus_drops"] = tuple(r.get("bonus_drops") or ()) + ((coal["item_id"], chance),)
            r["xp"] += chance * coal["xp"]
    return recipes


def bonus_drops(recipe: dict, actions_needed: float, market_map: dict,
                 item_info_map: dict) -> tuple[float, tuple]:
    """Was ein Rezept je Aktion zusaetzlich abwirft (`bonus_drops`), verkauft wie
    jedes Nebenprodukt: ``(Erloes, ((Item, Stueck, NPC-Preis), ...))``. Die
    Steuergrenze haengt an einer Stunde Drops, wie beim rohen Fisch."""
    side_yield, side_items = 0.0, ()
    for drop_id, chance in recipe.get("bonus_drops") or ():
        amount = actions_needed * chance
        per_hour = 3_600_000.0 / recipe["base_time_ms"] * chance
        channel = effective_sell_price(drop_id, market_map, item_info_map, per_hour)
        side_yield += channel.price * amount
        side_items += ((drop_id, amount, channel.npc_price),)
    return side_yield, side_items


def resolve_chain(item_id, market_map: dict, recipe_by_output: dict, fish_to_cooked: dict,
                  item_info_map: dict | None = None, qty_needed: float = 1.0,
                  visited: set | None = None, depth: int = 0, max_depth: int = 15) -> Chain:
    """Wie man `qty_needed` Stueck selbst herstellt, statt sie zu kaufen.

    Zwei Dinge, die diese Funktion beantwortet und die man leicht falsch macht:

    - **Ein unbekannter Zutatenpreis ist keine kostenlose Zutat.** Wer keinen Preis
      findet, setzt `costs_known=False` und nennt die Zutat, statt 0 zu addieren.
      Sonst steht ein Rezept mit unbekannter Zutat ganz oben in der Rangliste.
    - **Auto-Cook wirft den rohen Rest nicht weg.** Ein Fischzug liefert
      `AUTO_COOK_CHANCE` gekocht und den Rest roh; der rohe Teil wird ueber den
      normalen Verkaufsweg gutgeschrieben (`side_yield`).
    """
    if visited is None:
        visited = set()
    item_info_map = item_info_map or {}

    if item_id in visited or depth > max_depth:
        price, known = ingredient_price(item_id, market_map)
        return _empty(price * qty_needed, 0.0, False, known,
                     () if known else (_ingredient_name(item_id, item_info_map),))

    fish_source_id = next((raw for raw, cooked in fish_to_cooked.items() if cooked == item_id), None)
    if fish_source_id is not None and fish_source_id not in visited and AUTO_COOK_CHANCE > 0:
        return _fishing_with_auto_cook(item_id, fish_source_id, item_id, market_map,
                                       recipe_by_output, fish_to_cooked, item_info_map,
                                       qty_needed, visited, depth, max_depth)

    # Roher Fisch ist derselbe Fischzug, nur andersherum gefragt.
    cooked_id = fish_to_cooked.get(item_id)
    if cooked_id is not None and cooked_id not in visited and AUTO_COOK_CHANCE > 0:
        if AUTO_COOK_CHANCE < 1.0:
            return _fishing_with_auto_cook(item_id, item_id, cooked_id, market_map,
                                           recipe_by_output, fish_to_cooked, item_info_map,
                                           qty_needed, visited, depth, max_depth)
        # Kocht Auto-Cook den ganzen Fang, kommt nichts roh an - dann wird gekauft.
        return _bought(item_id, market_map, item_info_map, qty_needed)

    # Gold ist eine Kostenzeile, aber kein Einkauf: es hat keinen Markt, an dem es
    # knapp werden koennte, und man "farmt" es auch nicht als Zutat. Es zaehlt voll
    # in die Kosten und laesst die Kette trotzdem autark - sonst traegt jedes
    # Carpentry-Rezept die Warnung "Zutat muss gekauft werden" fuer die Naegel, und
    # eine Warnung, die immer ansteht, warnt nicht mehr.
    if item_id == GOLD_ITEM_ID:
        price, _ = ingredient_price(item_id, market_map)
        return _empty(price * qty_needed, 0.0, self_sufficient=True)

    if item_id not in recipe_by_output:
        return _bought(item_id, market_map, item_info_map, qty_needed)

    recipe = recipe_by_output[item_id]
    visited = visited | {item_id}
    actions_needed = qty_needed / recipe["item_amount"]
    time_ms = actions_needed * recipe["base_time_ms"]
    step = (recipe["name"], recipe["skill"], qty_needed, time_ms)
    gold = gathering_gold(recipe["skill"], item_id, qty_needed, item_info_map)
    # Guardian's mallet: die Planke, die beim Holzfaellen mit abfaellt.
    side_yield, side_items = bonus_drops(recipe, actions_needed, market_map, item_info_map)

    return _subchains(recipe["costs"], actions_needed, market_map, recipe_by_output,
                        fish_to_cooked, item_info_map, visited, depth, max_depth,
                        time_ms, step, side_yield, side_items, gold)


def use_own_drops(chain: Chain, item_id, market_map: dict, recipe_by_output: dict,
                  item_info_map: dict, *, measure=None) -> Chain:
    """Nebenprodukte, die die Kette selbst braucht, zuerst verbrauchen - wenn es lohnt.

    titanium_bar baut Kohle ab und bekommt beim Erz welche aus der Lampe. Sie wurde
    verkauft und daneben neu abgebaut. Verbraucht spart sie Abbauzeit, und die ist nur
    in einer guten Kette mehr wert als der Verkauf; deshalb gewinnt der bessere Weg.
    Gilt fuer Zutaten, die man direkt sammelt (Rezept ohne eigene Zutaten und Drops).
    Der Farmplaner rechnet dasselbe in `planner._use_own_drops`. Wenn die Analyse
    beide Wege messen kann, entscheidet die verfügbare Menge im Buch. Andernfalls
    werden beide zum Listenpreis verglichen.
    """
    steps, sides = list(chain.steps_list), []
    time_ms, side_yield, gold = chain.time_ms, chain.side_yield, chain.gathering_gold
    per_hour = 3_600_000.0 / chain.time_ms if chain.time_ms > 0 else 0.0
    for side, qty, npc in chain.side_items:
        recipe = recipe_by_output.get(side)
        used = 0.0
        if side != item_id and recipe and not recipe["costs"] and not recipe.get("bonus_drops"):
            key = (recipe["name"], recipe["skill"])
            farmed = sum(step[2] for step in steps if step[:2] == key)
            used = min(qty, farmed)
        if used > 0:
            steps = [(*key, step[2] * (1 - used / farmed), step[3] * (1 - used / farmed))
                     if step[:2] == key else step for step in steps]
            time_ms -= used * recipe["base_time_ms"] / recipe["item_amount"]
            gold -= gathering_gold(recipe["skill"], side, used, item_info_map)
            side_yield -= used * effective_sell_price(side, market_map, item_info_map,
                                                      qty * per_hour).price
        if qty > used:
            sides.append((side, qty - used, npc))
    if time_ms >= chain.time_ms:
        return chain
    own = chain._replace(time_ms=time_ms, steps_list=steps, side_items=tuple(sides),
                         side_yield=side_yield if sides else 0.0, gathering_gold=gold)
    if measure is not None:
        sold_value = measure(chain)
        if sold_value is not None:
            own_value = measure(own)
            if own_value is not None:
                return own if own_value > sold_value else chain

    def gold_per_hour(c: Chain) -> float:
        units = 3_600_000.0 / c.time_ms
        price = effective_sell_price(item_id, market_map, item_info_map, units).price
        return units * (price + c.side_yield - c.costs
                        + (c.gathering_gold if TRICKERY_GOLD_IN_GOLD_H else 0.0))
    return own if gold_per_hour(own) > gold_per_hour(chain) else chain


def _bought(item_id, market_map: dict, item_info_map: dict, qty_needed: float) -> Chain:
    """Am Markt gekauft statt hergestellt - zum Ask, mit Liquiditaet und Grund."""
    entry = market_map.get(item_id)
    price, known = ingredient_price(item_id, market_map)
    sell_vol = entry.get("sellVol", 0) if entry else 0
    ratio = (qty_needed / sell_vol) if sell_vol > 0 else 0.0
    if not valid_buy_market(entry):
        ratio = max(ratio, 999.0)   # erzwingt LiquidityWarning
    return _empty(price * qty_needed, ratio, False, known,
                 () if known else (_ingredient_name(item_id, item_info_map),))


def _fishing_with_auto_cook(item_id, fish_source_id, cooked_id, market_map, recipe_by_output,
                            fish_to_cooked, item_info_map, qty_needed, visited, depth,
                            max_depth) -> Chain:
    """Ein Fischzug mit Auto-Cook liefert beides: `AUTO_COOK_CHANCE` gekocht, den Rest roh.

    Gefragt ist eins davon (`item_id`), das andere faellt zwangslaeufig mit an und
    wird verkauft (`side_yield`), nicht weggeworfen - ueber denselben Weg wie jedes
    Item (Gebot oder NPC). Der Kochschritt findet nie statt, es wird nur gefischt.

    Frueher kannte nur der GEKOCHTE Fisch diesen Weg. Roher Fisch rechnete, als kaeme
    der ganze Fang roh an: raw_piranha stand bei 61.564 Gold/h, obwohl derselbe
    Fischzug real 52.256 bringt, und sea_serpent_scale bekam je Zug doppelt so viele
    rohe Seeschlangen, wie es gibt.
    """
    fish_recipe = recipe_by_output[fish_source_id]
    wants_cooked = item_id == cooked_id
    share = AUTO_COOK_CHANCE if wants_cooked else 1.0 - AUTO_COOK_CHANCE
    other_id = fish_source_id if wants_cooked else cooked_id
    per_action = fish_recipe["item_amount"]

    actions_needed = qty_needed / (per_action * share)
    time_ms = actions_needed * fish_recipe["base_time_ms"]
    step = (fish_recipe["name"] + " (mit Auto-Cook)", fish_recipe["skill"], qty_needed, time_ms)

    other_amount = actions_needed * per_action * (1.0 - share)
    side_yield, side_items = 0.0, ()
    if AUTO_COOK_SELL_REST and other_amount > 0:
        # Die Steuergrenze haengt an der Menge EINES Angebots, und angeboten wird
        # eine Stunde Fischen - nicht der Rest, der auf ein einzelnes Stueck faellt.
        # Mit dem Stueck-Rest (1 roher je gekochtem) galt billiger Fisch unter 100 g
        # als steuerfrei.
        other_per_hour = 3_600_000.0 / fish_recipe["base_time_ms"] * per_action * (1.0 - share)
        channel = effective_sell_price(other_id, market_map, item_info_map, other_per_hour)
        side_yield = channel.price * other_amount
        side_items = ((other_id, other_amount, channel.npc_price),)
    # Der ganze Fang zaehlt, zum Grundwert des rohen Fischs - auch die gekochte
    # Haelfte (sea_serpent: 14.100 Gold/h = 113 Fische x 500 g x 25 %).
    gold = gathering_gold(fish_recipe["skill"], fish_source_id,
                          actions_needed * per_action, item_info_map)

    return _subchains(fish_recipe["costs"], actions_needed, market_map, recipe_by_output,
                        fish_to_cooked, item_info_map, visited | {fish_source_id, cooked_id},
                        depth, max_depth, time_ms, step, side_yield, side_items, gold)


def cook_rest_chain(cooked_id, market_map: dict, recipe_by_output: dict, fish_to_cooked: dict,
                    item_info_map: dict | None = None) -> Chain | None:
    """Der andere Weg zum gekochten Fisch: den rohen Rest selbst kochen statt verkaufen.

    Je Zug faellt weniger ab, was billig weggeht, dafuer kostet das Kochen Zeit. Was
    mehr bringt, haengt am Markt - carp verkauft man roh, pufferfish kocht man
    (25.12.2026: 270.222 statt 259.109 Gold/h). Entschieden wird deshalb nicht hier,
    sondern nach der Messung (`choose_fish_routes`). None: kein solcher Weg.
    """
    item_info_map = item_info_map or {}
    raw_id = next((raw for raw, cooked in fish_to_cooked.items() if cooked == cooked_id), None)
    fish, cook = recipe_by_output.get(raw_id), recipe_by_output.get(cooked_id)
    if (fish is None or cook is None or not 0 < AUTO_COOK_CHANCE < 1
            or [c["Item"] for c in cook["costs"]] != [raw_id] or cook["costs"][0]["Amount"] <= 0):
        return None
    raw_per_trip = fish["item_amount"] * (1.0 - AUTO_COOK_CHANCE)
    cooking_per_trip = raw_per_trip / cook["costs"][0]["Amount"]
    cooked_per_trip = cooking_per_trip * cook["item_amount"]
    trips = 1.0 / (fish["item_amount"] * AUTO_COOK_CHANCE + cooked_per_trip)

    fish_ms = trips * fish["base_time_ms"]
    cook_ms = trips * cooking_per_trip * cook["base_time_ms"]
    step = (fish["name"] + " (mit Auto-Cook)", fish["skill"], trips * fish["item_amount"], fish_ms)
    gold = gathering_gold(fish["skill"], raw_id, trips * fish["item_amount"], item_info_map)
    chain = _subchains(fish["costs"], trips, market_map, recipe_by_output, fish_to_cooked,
                       item_info_map, {raw_id, cooked_id}, 0, 15, fish_ms + cook_ms, step,
                       0.0, (), gold)
    return chain._replace(steps_list=[*chain.steps_list,
                                      (cook["name"], cook["skill"], trips * cooked_per_trip, cook_ms)])


def _subchains(costs, actions_needed, market_map, recipe_by_output, fish_to_cooked,
                 item_info_map, visited, depth, max_depth, time_ms, step,
                 side_yield, side_items, gold=0.0) -> Chain:
    """Die Zutaten einer Stufe aufloesen und alles zu einer Kette zusammenfuehren.

    Nebenprodukte werden je Item zusammengezaehlt: power_pizza fischt zander UND
    pufferfish, eine Kette mit derselben Zutat zweimal faengt denselben Fisch doppelt."""
    sides = {item: [qty, npc] for item, qty, npc in side_items}
    total, max_ratio = 0.0, 0.0
    self_sufficient = True
    costs_known = True
    missing_ones: list = []
    steps_list: list = []

    for c in costs:
        qty = (c.get("Amount", 0) or 0.0) * actions_needed
        part = resolve_chain(c.get("Item"), market_map, recipe_by_output, fish_to_cooked,
                             item_info_map, qty, visited, depth + 1, max_depth)
        time_ms += part.time_ms
        total += part.costs
        side_yield += part.side_yield
        gold += part.gathering_gold
        max_ratio = max(max_ratio, part.liquidity)
        self_sufficient = self_sufficient and part.self_sufficient
        costs_known = costs_known and part.costs_known
        missing_ones.extend(part.missing_ones)
        steps_list.extend(part.steps_list)
        for item, qty, npc in part.side_items:
            sides.setdefault(item, [0.0, npc])[0] += qty

    steps_list.append(step)
    return Chain(time_ms, total, steps_list, max_ratio, self_sufficient, side_yield,
                 costs_known, tuple(dict.fromkeys(missing_ones)),
                 tuple((item, qty, npc) for item, (qty, npc) in sides.items()), gold)


# ---------------------------------------------------------------
# Verlaesslichkeit: wie sehr man sich auf ein Gold/h verlassen kann
# ---------------------------------------------------------------

def purchase_buffer(revenue_h: float, cost_h: float) -> float:
    """Um wie viel der Erloes fallen darf, bevor die Kette nichts mehr bringt.

    Dieselbe Zahl ist der Anteil des Erloeses, der nach dem Einkauf bleibt - also
    das, was das eigene Farmen beitraegt. Eine Kette ohne Zukauf hat 1,0: ihr
    Ertrag faellt mit dem Preis, wird aber nie negativ. Ohne Erloes 0.
    """
    if revenue_h <= 0:
        return 0.0
    return max(0.0, min(1.0, 1.0 - cost_h / revenue_h))


def chain_reliability(chain_skills: str, self_sufficient: bool = True,
                      revenue_h: float = 0.0, cost_h: float = 0.0) -> tuple[float, str]:
    """Faktor fuer die Rangfolge (1,0 = verlaesslich) samt Begruendung.

    Zwei Gruende, kleiner zu werden:

    - **Nachschub nur zufaellig** (`SKILL_RELIABILITY`, z.B. Farming-Samen).
    - **Zukauf.** Muss eine Zutat gekauft werden, haengt der Ertrag an zwei
      Maerkten, und der Faktor ist der `purchase_buffer()`. Gemeldet am
      11.10.2026: otherworldly_bar stand mit 1,17 Mio. Gold/h auf Platz 1, mehr als
      dreimal so viel wie Platz 2 - fuer rund 114 Mio. Zukauf je Barren, 30 Stunden
      je Stueck und neun Gebote im ganzen Buch. 77 % des Erloeses gingen an den
      Einkauf; das Gebot war zwischen zwei Laeufen um 11 % gefallen, und eine Woche
      spaeter lag das beste bei 20 Mio. - die Kette rechnete -2,9 Mio. Gold/h.

    Es zaehlt der schwaechste Grund (min, nicht Produkt): zwei unplanbare Glieder
    machen eine Kette nicht doppelt so unplanbar.
    """
    factor, reasons = 1.0, []
    for part in str(chain_skills or "").split("->"):
        skill = part.strip()
        entry = SKILL_RELIABILITY.get(skill)
        if entry and entry[0] < 1.0:
            factor = min(factor, entry[0])
            reasons.append(f"{skill}: {entry[1]}")
    if not self_sufficient:
        buffer = purchase_buffer(revenue_h, cost_h)
        if buffer < 1.0:
            factor = min(factor, buffer)
            reasons.append(f"Zukauf: {1.0 - buffer:.0%} des Erlöses gehen an den Einkauf")
    return factor, "; ".join(reasons)


def weighted_gold(gold_h: float, factor: float) -> float:
    """Gold/h fuer die Rangfolge. Abwerten heisst kleiner machen - ein Verlust wird
    durch einen Faktor unter 1 nicht kleiner, sonst stuende eine verlustreiche
    Kette mit Zukauf (Faktor 0) ueber jeder anderen verlustreichen."""
    return gold_h * factor if gold_h > 0 else gold_h
