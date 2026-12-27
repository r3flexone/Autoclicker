"""Ritual Power: was ein geopfertes Item gibt, und wie viel RP ein Gold bringt.

Rituale (Skill Invocation) verbrauchen Ritual Power, und die gibt es nur fuers
Opfern von Items. Wie viel, steht nicht je Item in der API, sondern als Kurve in
den Spieleinstellungen (`RitualPowerCurveSettings`) plus einem Faktor je Item
(`InvocationData`). Billige Items geben je Gold Grundwert mehr RP als teure -
welches Item gerade das billigste ist, entscheidet trotzdem der Markt.

Zwei Wege, zwei Preise:

- **Sofort** (der Standard): was gerade wirklich zu kaufen ist - die Angebote im
  Buch, von unten gekauft. Nicht das beste Angebot allein: davon liegen oft nur
  ein paar Stueck da.
- **Kaufgebot** (der Zusatz): billiger, aber man wartet auf einen Verkaeufer.
  Gerechnet mit dem Gebot, das vorne steht: 1 g ueber dem besten, mindestens der
  Tagesschnitt. Der Schnitt allein war zu schoen - die green_leather_trousers
  standen bei 111 g, und davor warteten schon 32.000 Stueck bei 1.000 am Tag.

Nur Standardbibliothek, kein Netz: die Buecher holt `analysis.py`.
"""

from __future__ import annotations

import math
from bisect import bisect_left
from fractions import Fraction
from dataclasses import dataclass

try:
    from .config import COMPREHENSIVE_AVG_FIELDS, COMPREHENSIVE_VOLUME_FIELD
    from .orderbook import buy_levels_from_depth, sell_levels_from_depth
except ImportError:  # direkter Skriptstart bleibt unterstuetzt
    from config import COMPREHENSIVE_AVG_FIELDS, COMPREHENSIVE_VOLUME_FIELD  # type: ignore
    from orderbook import buy_levels_from_depth, sell_levels_from_depth  # type: ignore


@dataclass(frozen=True)
class PowerCurve:
    """Die Kurve des Spiels. Feldnamen und Werte kommen aus der API, nichts ist geraten."""
    reference_value: float
    reference_multiplier: float
    exponent: float
    minimum: float
    maximum: float
    overall: float

    @classmethod
    def from_game(cls, game: dict) -> PowerCurve | None:
        """None, wenn die Game-Data die Kurve nicht (mehr) kennt - dann gibt es keine Rechnung."""
        settings = (game.get("SharedSettings") or {}).get("Settings") or {}
        raw = settings.get("RitualPowerCurveSettings") or {}
        try:
            curve = cls(reference_value=float(raw["RitualPowerRefBaseValue"]),
                       reference_multiplier=float(raw["RitualPowerRefMultiplier"]),
                       exponent=float(raw["RitualPowerExponentK"]),
                       minimum=float(raw["RitualPowerMinMultiplier"]),
                       maximum=float(raw["RitualPowerMaxMultiplier"]),
                       overall=float(raw["GlobalRitualPowerMultiplier"]))
        except (KeyError, TypeError, ValueError, OverflowError):
            return None
        if (not all(math.isfinite(v) and v >= 0 for v in vars(curve).values())
                or curve.reference_value == 0 or curve.overall == 0
                or curve.maximum < curve.minimum):
            return None
        return curve


def ritual_power(base_value: float, modifier: float, curve: PowerCurve) -> int:
    """RP fuer EIN geopfertes Stueck, abgerundet wie im Tooltip des Spiels.

    Nicht handelbare Items geben laut Wiki das Fuenffache; sie haben keinen
    Marktpreis und kommen hier deshalb nicht vor.
    """
    base = max(1.0, float(base_value))
    falloff = (base / curve.reference_value) ** -curve.exponent
    multiplier = curve.minimum + (curve.reference_multiplier - curve.minimum) * falloff
    multiplier = min(curve.maximum, max(curve.minimum, multiplier))
    # Die Kurve kommt als float32 (0.30000001192092896): ohne den Hauch obendrauf
    # wuerde ein glattes Ergebnis um 1 RP zu niedrig abgerundet.
    return math.floor(base * multiplier * curve.overall * modifier + 1e-6)


@dataclass(frozen=True)
class SacrificeItem:
    item_id: int
    name: str
    base_value: float
    modifier: float
    power: int
    npc_price: float | None = None      # None: der NPC nimmt es nicht


def sacrificial_items(game: dict) -> dict[int, SacrificeItem]:
    """Alles, was sich opfern UND kaufen laesst. Leer, wenn die API die Kurve nicht liefert."""
    curve = PowerCurve.from_game(game)
    if curve is None:
        return {}
    out = {}
    for raw in (game.get("Items") or {}).get("Items") or []:
        data = raw.get("InvocationData") or {}
        item_id = raw.get("ItemId")
        if item_id is None or not data.get("CanBeSacrificed") or raw.get("CanNotBeTraded"):
            continue
        base, modifier = raw.get("BaseValue") or 0, data.get("SacrificialPowerModifier") or 0
        power = ritual_power(base, modifier, curve)
        if power > 0:
            out[item_id] = SacrificeItem(item_id, raw.get("Name", f"item_{item_id}"),
                                         base, modifier, power,
                                         None if raw.get("CanNotBeSoldToGameShop") else base)
    return out


def required_powers(game: dict) -> list[tuple[str, int]]:
    """``(Ritual, benoetigte RP)``, das kleinste zuerst."""
    found = {}
    for group in (game.get("Tasks") or {}).get("Invocation") or []:
        for task in group.get("Items") or []:
            sacrifice = (task.get("InvocationData") or {}).get("SacrificialData") or {}
            if sacrifice.get("RequiredPower"):
                found[str(task.get("Name"))] = int(sacrifice["RequiredPower"])
    return sorted(found.items(), key=lambda entry: entry[1])


def candidates(items: dict[int, SacrificeItem], market_map: dict, count: int) -> list[int]:
    """Die Items, deren Buch sich anzusehen lohnt: die ``count`` billigsten je Weg.

    Der Bulk-Endpoint kennt Schnitt und bestes Angebot aller Items, das Buch kostet
    einen Abruf je Item (50 je Minute). **Fuer den Sofortkauf verpasst die Auswahl
    nichts**, solange zuletzt billiger gekauft wurde als beim besten Angebot des
    ersten weggelassenen Items - alles dahinter waere teurer gewesen.
    """
    chosen = []
    for side in ("avg", "sell"):
        priced = [(item.power / market_map[i][side], i) for i, item in items.items()
                  if (market_map.get(i) or {}).get(side, 0) > 0]
        chosen += [i for _, i in sorted(priced, reverse=True)[:count]]
    return list(dict.fromkeys(chosen))


def _offers(item: SacrificeItem, depth: dict) -> list[tuple[float, float, int, SacrificeItem]]:
    """``(RP je Gold, Stueckpreis, Stueck, Item)`` je Angebotsstufe."""
    return [(item.power / price, price, int(amount), item)
            for price, amount in sell_levels_from_depth(depth) if amount >= 1]


def _optimal_counts(levels: list, required: int) -> dict | None:
    """Exakter Einkauf ganzer Stuecke mit begrenztem Vorrat je Preisstufe.

    Die Stufen stehen aufsteigend nach Gold je RP. Mit Bruchteilen waere
    der Einkauf in dieser Reihenfolge optimal. Seine Kosten sind daher
    eine Untergrenze fuer jede ganzzahlige Ergaenzung eines Teilkaufs.
    Summen bis zu jeder Stufe machen diese Grenze binaer durchsuchbar.
    """
    # Ganze Preiseinheiten halten auch bei gleichen RP/Gold die Grenze exakt.
    prices = [Fraction(str(offer[1])) for offer in levels]
    scale = math.lcm(*(price.denominator for price in prices))
    prices = [int(price * scale) for price in prices]
    unit = math.gcd(*prices)
    powers, costs = [0], [0]
    for price, (_, _, amount, item) in zip(prices, levels):
        powers.append(powers[-1] + amount * item.power)
        costs.append(costs[-1] + amount * price)
    if powers[-1] < required:
        return None

    best, purchase = None, None
    # Pro Stufe zuerst so viele Stuecke wie sinnvoll, danach eines weniger.
    # Der Stapel vermeidet ein Rekursionslimit bei tiefen Buechern.
    stack = [(0, required, 0, {}, None)]
    seen = {}
    while stack:
        i, need, spent, chosen, limit = stack.pop()
        if need <= 0:
            if best is None or spent < best:
                best, purchase = spent, chosen
            continue
        if i == len(levels):
            continue
        _, _, amount, item = levels[i]
        price = prices[i]
        if limit is None:
            if seen.get((i, need), math.inf) <= spent:
                continue
            seen[i, need] = spent
            limit = min(amount, (need + item.power - 1) // item.power)

        rest = need - limit * item.power
        total = spent + limit * price
        if rest > 0:
            target = powers[i + 1] + rest
            end = bisect_left(powers, target, i + 2)
            if end == len(powers):
                continue
            lower = total + costs[end - 1] - costs[i + 1]
            # Auf die kleinste zahlbare Einheit aufrunden.
            numerator = (target - powers[end - 1]) * prices[end - 1]
            denominator = levels[end - 1][3].power * unit
            lower += ((numerator + denominator - 1) // denominator) * unit
            # Weniger von dieser guenstigen Stufe macht die Untergrenze
            # nur hoeher. Auch alle kleineren Mengen entfallen damit.
            if best is not None and lower >= best:
                continue
        if limit:
            stack.append((i, need, spent, chosen, limit - 1))
        stack.append((i + 1, rest, total, {**chosen, i: limit} if limit else chosen, None))
    return purchase


def cheapest_purchase(offers: list, required: int) -> dict | None:
    """Guenstigster Einkauf aus den vorliegenden Angeboten, sonst None."""
    levels = sorted(offers, key=lambda o: (Fraction(str(o[1])) / o[3].power, o[1]))
    chosen = _optimal_counts(levels, required)
    if not chosen:
        return None
    power = gold = 0
    bought: dict[str, dict] = {}
    for index, pieces in chosen.items():
        _, price, _, item = levels[index]
        power += pieces * item.power
        gold += pieces * price
        line = bought.setdefault(item.name, {"item": item.name, "pieces": 0, "up_to": 0,
                                             "gold": 0, "power": 0})
        line["pieces"] += pieces
        line["up_to"] = price
        line["gold"] += pieces * price
        line["power"] += pieces * item.power
    return {"gold": gold, "power": power, "rp_per_gold": power / gold,
            "buy": sorted(bought.values(), key=lambda line: -line["gold"])}


def _item_row(item: SacrificeItem, depth: dict, lot: int, min_day_power: int) -> dict:
    average = depth.get(COMPREHENSIVE_AVG_FIELDS["Avg1D"]) or 0
    traded = depth.get(COMPREHENSIVE_VOLUME_FIELD) or 0
    bids = buy_levels_from_depth(depth)
    best_bid = max(bids)[0] if bids else 0
    day_power = int(traded * item.power)
    # Ein Schnitt aus ein paar Stueck am Tag ist kein Preis, zu dem man sich
    # eindecken kann: bronze_platebody stand am 09.12.2026 bei 5,6 RP je Gold,
    # getragen von 66 Stueck.
    order_price = max(average, best_bid + 1) if average and day_power >= min_day_power else None
    offers = _offers(item, depth)
    now = cheapest_purchase(offers, lot)
    up_to = now["buy"][0]["up_to"] if now else None
    return {
        "item": item.name, "power": item.power, "base_value": item.base_value,
        "modifier": round(item.modifier, 2), "npc_price": item.npc_price,
        "bid": best_bid or None,
        "avg_day": average or None, "traded_day": int(traded), "power_day": day_power,
        "order_price": order_price,
        "order_rp_per_gold": item.power / order_price if order_price else None,
        "now_price": now["gold"] / now["buy"][0]["pieces"] if now else None,
        "now_rp_per_gold": now["rp_per_gold"] if now else None,
        # Wie viel RP zum hoechsten dabei bezahlten Preis oder billiger im Buch steht.
        "power_now": (sum(amount * item.power for _, price, amount, _ in offers if price <= up_to)
                      if now else None),
    }


def evaluate(items: dict[int, SacrificeItem], depths: dict, rituals: list,
             min_day_power: int) -> dict:
    """Die Rangliste der Items und je Ritual der billigste Sofortkauf.

    Der Sofortpreis eines Items gilt fuer das kleinste Ritual: fuer ein einzelnes
    Stueck saehe ein Angebot von sieben Hueten aus wie ein Schnaeppchen. Sortiert
    wird nach ihm; was sofort nicht zu haben ist, steht hinten. Ein Item
    ohne Preis auf beiden Wegen faellt heraus. Ein fehlendes Buch heisst
    "unbekannt" und fehlt ebenfalls.
    """
    if not rituals:
        return {}
    lot = min(required for _, required in rituals)
    rows, offers = [], []
    for item_id, depth in depths.items():
        if depth is None:
            continue
        row = _item_row(items[item_id], depth, lot, min_day_power)
        offers += _offers(items[item_id], depth)
        if row["order_rp_per_gold"] is not None or row["now_rp_per_gold"] is not None:
            rows.append(row)
    rows.sort(key=lambda row: (row["now_rp_per_gold"] is None,
                               -(row["now_rp_per_gold"] or row["order_rp_per_gold"]), row["item"]))
    purchases = []
    for name, required in rituals:
        purchase = cheapest_purchase(offers, required)
        purchases.append({"ritual": name, "required": required,
                          **(purchase or {"gold": None, "power": None, "rp_per_gold": None,
                                          "buy": []})})
    return {"lot": lot, "items": rows, "rituals": purchases,
            # RP je Stueck fuer ALLES, nicht nur fuer das billig Kaufbare: was man selbst
            # farmt, steht meist nicht unter den Kandidaten (`planner.ritual_farm`).
            "power": {str(item_id): item.power for item_id, item in items.items()},
            "offers": [[item.item_id, item.name, item.power, price, amount]
                       for _, price, amount, item in offers]}
