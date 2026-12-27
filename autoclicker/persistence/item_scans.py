"""
Item-Scan-Konfigurationen (eine JSON pro Scan unter item_scans/).
"""

import hashlib
import json
import logging
from pathlib import Path
from typing import Optional

from ..models import ClickPoint, ItemScanConfig, AutoClickerState
from ..utils import sanitize_filename
from .sequences import sequence_dir
from .transactions import sequence_write_lock
from .serialization import _item_scan_from_dict, _item_scan_to_dict
from ._scan_store import write_scan, list_scan_files, load_all_scans, LOAD_EXCEPTIONS

logger = logging.getLogger("autoclicker")


def _item_scans_dir(owner: str) -> Path:
    return sequence_dir(owner) / "item_scans"


def _current_digest(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except FileNotFoundError:
        return ""


def save_item_scan(config: ItemScanConfig, *, if_unchanged: bool = False, folder: Path | None = None) -> bool:
    """Im laufenden Scan nur die geladene oder zuletzt selbst gespeicherte Fassung ersetzen."""
    if not config.owner_sequence:
        raise ValueError("Item-Scan hat keine Besitzer-Sequenz")
    try:
        folder = folder or _item_scans_dir(config.owner_sequence)
        path = folder / f"{sanitize_filename(config.name)}.json"
        with sequence_write_lock(folder.parent.parent):
            if if_unchanged and _current_digest(path) != config.source_digest:
                raise ValueError("Scan wurde zwischenzeitlich geändert oder gelöscht. Bitte neu laden.")
            return write_scan(str(folder), config.name, _item_scan_to_dict(config),
                              "Item-Scan", source=config)
    except OSError as e:
        logger.error(f"Item-Scan konnte nicht gespeichert werden: {e}")
        return False


def load_item_scan_file(filepath: Path, owner: str = "", *, raw: bytes | None = None) -> Optional[ItemScanConfig]:
    """Lädt eine Item-Scan Konfiguration.

    Slots und Items werden vollständig aus derselben Scan-Datei geladen; der Scan
    ist damit unabhängig von allen anderen Scans.
    """
    try:
        if raw is None:
            raw = Path(filepath).read_bytes()
        config = _item_scan_from_dict(json.loads(raw.decode("utf-8")))
        config.source_digest = hashlib.sha256(raw).hexdigest()
        config.owner_sequence = owner or filepath.parent.parent.name
        return config

    except LOAD_EXCEPTIONS as e:
        logger.error(f"Konnte {filepath} nicht laden: {e}")
        return None


def list_available_item_scans(owner: str) -> list[tuple[str, Path]]:
    """Listet alle verfügbaren Item-Scan Konfigurationen auf."""
    if not owner:
        return []
    return list_scan_files(str(_item_scans_dir(owner)))


def load_all_item_scans(state: AutoClickerState) -> None:
    """Lädt alle eigenständigen Item-Scan-Konfigurationen."""
    with state.lock:
        owner = state.active_sequence.name if state.active_sequence else ""
    loaded = {}
    if owner:
        folder = str(_item_scans_dir(owner))
        load_all_scans(folder, lambda path: load_item_scan_file(path, owner),
                       loaded, "Item-Scan")
    with state.lock:
        state.item_scans = loaded
        if state.active_item_scan not in state.item_scans:
            state.active_item_scan = next(iter(state.item_scans), "")
        cfg = loaded.get(state.active_item_scan)
        state.scan_slots = {s.name: s for s in cfg.slots} if cfg else {}
        state.scan_items = {i.name: i for i in cfg.items} if cfg else {}


def bind_item_scan_context(state: AutoClickerState, name: str) -> bool:
    """Bindet die TUI-Arbeitsdicts an genau einen eigenständigen Scan."""
    with state.lock:
        cfg = state.item_scans.get(name)
        state.active_item_scan = name if cfg else ""
        state.scan_slots = ({slot.name: slot for slot in cfg.slots} if cfg else {})
        state.scan_items = ({item.name: item for item in cfg.items} if cfg else {})
    return cfg is not None


def flush_item_scan_context(state: AutoClickerState) -> Optional[ItemScanConfig]:
    """Schreibt die TUI-Arbeitsdicts in ihren Besitzer zurück."""
    with state.lock:
        cfg = state.item_scans.get(state.active_item_scan)
        if cfg is None:
            return None
        cfg.slots = list(state.scan_slots.values())
        cfg.items = list(state.scan_items.values())
        return cfg


def resolve_click_references(state: AutoClickerState, sequence=None) -> list[str]:
    """Fuellt die Klick-Ziele, die per Punkt-ID gespeichert sind.

    | wer | Feld | fuellt |
    |---|---|---|
    | `ItemProfile` | `confirm_point_id` | `confirm_point` |
    | `BossProfile` | `action_point_id` | `action_x`, `action_y` |
    | `IconScanConfig` | `action_point_id` | `action_x`, `action_y` |

    Gleiches Muster wie `resolve()`. Eine tote Referenz wird gemeldet und das
    Klick-Ziel bleibt leer — die Aktion tut dann nichts, statt auf (0, 0) zu klicken.
    """
    messages = []
    with state.lock:
        seq = sequence or state.active_sequence
        points = {p.id: p for p in (seq.points if seq else [])}
        items = [item for cfg in state.item_scans.values() for item in cfg.items]
        bosses = list(state.boss_library)
        for cfg in state.boss_scans.values():
            bosses += list(cfg.bosses)
        icons = list(state.icon_scans.values())

    def lookup_point(pid, where):
        point = points.get(pid)
        if point is None:
            messages.append(f"{where} zeigt auf Punkt #{pid}, den es nicht mehr gibt "
                             f"- Klick entfaellt")
        return point

    with state.lock:
        for item in items:
            if item.confirm_point_id is None:
                item.confirm_point = None
                continue
            point = lookup_point(item.confirm_point_id, f"Item '{item.name}' (Bestaetigung)")
            item.confirm_point = ClickPoint(point.x, point.y, point.name,
                                            point.id) if point else None

        for carrier, where in ([(b, f"Boss '{b.name}'") for b in bosses]
                            + [(i, f"Icon-Scan '{i.name}'") for i in icons]):
            if carrier.action_point_id is None:
                continue
            point = lookup_point(carrier.action_point_id, where)
            if point is not None:
                carrier.action_x, carrier.action_y = point.x, point.y
            else:
                # Kein Rueckfall auf (0, 0): die Aktion wird uebersprungen.
                carrier.action_x = carrier.action_y = 0
    return messages
