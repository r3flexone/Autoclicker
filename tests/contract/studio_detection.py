"""Boss- und Icon-Scans im Scans-Reiter: Region, Erkennung, Aktion, Test.

Bis hierher waren die beiden nur ueber die Konsolen-Editoren erreichbar und
standen in keinem Test. Was jetzt zaehlt, ist dasselbe wie beim Item-Teil: nicht
die Ansicht (die laeuft in keinem Test), sondern was die Bruecke daraus macht —
aus zwei Klicks eine Region, aus einem Klick ein Punkt der `sequence.json`, aus
einem Verschieben ein Boss, der in jedem Scan gilt.

Zwei Eigenschaften sind wichtiger als alle Feldsetzer zusammen und stehen
deshalb zuerst: **Testen fuehrt die Aktion nicht aus**, und **die Ansicht
erfindet keine Aktionsnamen**.
"""
import json
import os as _os
import re
import tempfile
from pathlib import Path

from ._harness import check, section, studio_web_source
from autoclicker.editors.sequence_studio.bridge import StudioBridge as _SB
from autoclicker.editors.sequence_studio.scan_contract import (
    SCAN_KINDS as _KINDS, MIN_REGION as _MIN_REGION, MODES as _MODES,
    MODES_ALL as _MODI_ALLE, MODE_ACTION as _M_AKTION,
    MODE_REGION as _M_REGION, MODE_CHOICE as _M_WAHL,
)
from autoclicker.models import (
    Sequence as _SEQ, VALID_BOSS_ACTIONS as _V_BOSS,
    VALID_ICON_ACTIONS as _V_ICON, VALID_SCAN_MODES as _V_MODI,
)

_web = studio_web_source()

# ---------------------------------------------------------------------------
section("Erkennungs-Scans: die Seite erfindet weder Methoden noch Aktionswerte")

# **Dieselbe Klasse Fehler wie beim `call()`-Vertrag, nur eine Ebene tiefer.**
# Boss und Icon beantworten dieselben Fragen mit anderen Methoden; als
# Ternaeroperator ueber ein halbes Dutzend Aufrufstellen verteilt faende der
# Vertragstest in `test_logic.py` keinen einzigen davon (er sucht nach
# `callScan("name"`). Deshalb stehen sie in EINER Tabelle — und die wird hier
# gemessen.
_table = _web[_web.index("const DET_COMMAND = {"):]
_table = _table[:_table.index("};")]
_commands = sorted(set(re.findall(r':\s*"([a-z_]+)"', _table)))
check("die Befehlstabelle der Erkennungs-Arten ist da", len(_commands) >= 8)
_missing = [n for n in _commands if not callable(getattr(_SB, n, None))]
check("jeden Namen darin gibt es in der Bruecke", _missing == [])
if _missing:
    print("        fehlt in der Bruecke: " + ", ".join(_missing))

import inspect as _inspect
_unpassend = []
for _name in _commands:
    try:
        _inspect.signature(getattr(_SB, _name)).bind(None, None)
    except TypeError:
        _unpassend.append(_name)
check("und jede nimmt das eine Argument an, das die Seite schickt", _unpassend == [])

# Die SCAN-ART-Kacheln im HTML gegen die Arten der Bruecke — Zug um Zug, nicht
# als Menge: die Reihenfolge ist die Rangfolge (Items zuerst, das ist der Fall,
# den es am laengsten gibt).
_tiles = re.findall(r'data-scan-kind="([a-z]+)"', _web)
check("jede Scan-Art hat eine Kachel, in der Reihenfolge der Bruecke",
      _tiles == list(_KINDS))
_js_kinds = re.search(r'const SCAN_KINDS = \[([^\]]+)\]', _web)
check("und die Seite fuehrt dieselbe Liste",
      _js_kinds is not None
      and re.findall(r'"([a-z]+)"', _js_kinds.group(1)) == list(_KINDS))

# **Der Fallback eines Boss-Scans kann weniger als ein Boss.** Ohne erkannten
# Boss gibt es keinen Punkt und keine Taste — die Felder dafuer sitzen am
# Boss, nicht am Scan. Das Studio bot trotzdem alle sechs Kacheln an:
# „Punkt klicken" liess sich waehlen und speichern, und die Laufzeit
# (`_execute_boss_scan_step`) tat damit nichts. Laufzeit, Konsole und Studio
# lesen jetzt dieselbe Liste.
from autoclicker.models import (VALID_BOSS_DEFAULT_ACTIONS as _VBDA,
                                BOSS_ACTION_CLICK as _BAC, BOSS_ACTION_KEY as _BAK)
import autoclicker.runtime.steps as _steps_mod
from autoclicker.editors.boss_scan_editor import _DEFAULT_ACTIONS as _console_defaults
check("Klick und Taste sind als Fallback nicht vorgesehen",
      _BAC not in _VBDA and _BAK not in _VBDA and len(_VBDA) == 4)
# Seit dem Zerlegen stehen die Fallbacks in `_boss_default_action`; was jeder
# einzelne bewirkt, prüft tests/contract/boss_steps.py am Verhalten.
_runtime_src = _inspect.getsource(_steps_mod._boss_default_action)
check("die Laufzeit kennt jeden Fallback-Wert der Liste",
      all(name in _runtime_src for name in
          ("BOSS_ACTION_SKIP_CYCLE", "BOSS_ACTION_RESTART", "BOSS_ACTION_SCAN"))
      and "VALID_BOSS_DEFAULT_ACTIONS" in _runtime_src)
# Gemessen wird die Liste, die der Editor anbietet — nicht ihre Schreibweise im
# Quelltext: die hiess einmal `default_map` in der Funktion und steht seit dem
# Zerlegen in Stufen als `_DEFAULT_ACTIONS` auf Modulebene.
check("der Konsolen-Editor bietet genau diese vier an",
      sorted(action for _label, action in _console_defaults) == sorted(_VBDA))
check("die Seite nimmt die Fallback-Kacheln aus der eigenen Liste",
      "SC.actions.boss_default" in _web
      and "detActionTiles(SC.actions.boss, c.default_action" not in _web)

# ---------------------------------------------------------------------------
section("Boss- und Icon-Scans: anlegen, Region, Felder, Bibliothek")

_sandbox = tempfile.mkdtemp(prefix="studioerk_")
_cwd = _os.getcwd()
_os.chdir(_sandbox)
try:
    Path("sequences/s/templates").mkdir(parents=True)
    _b = _SB(_SEQ(name="S"), Path("sequences/s/sequence.json"), "sequences")

    _z = _b.scan_data()
    check("ohne Bestand ist die Boss-Liste leer", _z["boss_scans"] == [])
    check("und die Bibliothek auch", _z["boss_library"] == [])
    check("die Aktionskacheln kommen aus models.py — Bosse",
          {a["value"] for a in _z["actions"]["boss"]} == _V_BOSS)
    check("die Aktionskacheln kommen aus models.py — Icons",
          {a["value"] for a in _z["actions"]["icon"]} == _V_ICON)
    check("und die Scan-Modi ebenso",
          {m["value"] for m in _z["actions"]["scan_modes"]} == _V_MODI)
    check("ein Item-Scan taucht als Aktionsziel gar nicht bei Icons auf",
          "item_scan" not in {a["value"] for a in _z["actions"]["icon"]})

    _z = _b.boss_scan_new({"name": "Bossfarm"})
    check("ein neuer Boss-Scan ist sofort offen", _z["boss"]["open"] == "Bossfarm")
    check("und ungespeichert", _z["dirty"] is True)
    _b.boss_scan_new({"name": "Bossfarm"})
    check("ein zweiter mit demselben Namen bekommt einen eigenen",
          sorted(_b.boss_scans) == ["Bossfarm", "Bossfarm 2"])

    # Der zuletzt angelegte ist der offene — zurueck auf den ersten.
    _z = _b.boss_scan_open({"name": "Bossfarm"})
    check("ein anderer Scan laesst sich oeffnen", _z["boss"]["open"] == "Bossfarm")

    # --- Region ---
    _z = _b.boss_scan_set({"name": "Bossfarm", "field": "region",
                              "value": [1164, 296, 742, 188]})
    _region = _b.boss_scans["Bossfarm"].scan_region
    check("eine verdrehte Region wird normalisiert", _region == (742, 188, 1164, 296))
    _before = dict(_b.boss_scans["Bossfarm"].__dict__)
    _z = _b.boss_scan_set({"name": "Bossfarm", "field": "region",
                              "value": [10, 10, 10 + _MIN_REGION - 1, 40]})
    check("eine zu schmale Region wird abgelehnt statt gesetzt",
          _b.boss_scans["Bossfarm"].scan_region == (742, 188, 1164, 296))
    check("und sie sagt warum", _z["status"]["kind"] == "warn")
    _z = _b.boss_scan_set({"name": "Bossfarm", "field": "region", "value": ["a", 1, 2, 3]})
    check("Buchstaben in einer Region sind ein Fehler", _z["status"]["kind"] == "err")

    # --- Fallback ohne erkannten Boss: kein Klick, keine Taste ---
    _z = _b.boss_scan_set({"name": "Bossfarm", "field": "default_action", "value": "click"})
    check("'Punkt klicken' wird als Fallback abgelehnt — die Laufzeit koennte es nicht",
          _z["status"]["kind"] == "err" and _b.boss_scans["Bossfarm"].default_action == "skip")
    _z = _b.boss_scan_set({"name": "Bossfarm", "field": "default_action", "value": "restart"})
    check("ein ausfuehrbarer Fallback wird gesetzt",
          _b.boss_scans["Bossfarm"].default_action == "restart")
    _b.boss_scan_set({"name": "Bossfarm", "field": "default_action", "value": "skip"})

    # --- Bosse ---
    _b.boss_new({"name": "Ancient Dragon"})
    _boss = _b.boss_scans["Bossfarm"].bosses[0]
    check("ein neuer Boss haengt im offenen Scan", _boss.name == "Ancient Dragon")
    check("er ist gleich gewaehlt", _b.boss_choice == "Ancient Dragon")
    check("und faengt mit 'ueberspringen' an — erkannt, aber noch nichts entschieden",
          _boss.action == "skip")

    _z = _b.boss_set({"field": "confidence", "value": 0.85})
    check("die Konfidenz laesst sich einzeln setzen", _boss.min_confidence == 0.85)
    _z = _b.boss_set({"field": "confidence", "value": 1.4})
    check("eine Konfidenz ueber 1 wird abgelehnt", _boss.min_confidence == 0.85)
    check("und begruendet", _z["status"]["kind"] == "err")
    _z = _b.boss_set({"field": "action", "value": "gibtsnicht"})
    check("ein erfundener Aktionswert wird abgelehnt", _boss.action == "skip")
    _b.boss_set({"field": "action", "value": "item_scan"})
    _b.boss_set({"field": "scan", "value": "Inventar"})
    _b.boss_set({"field": "delay", "value": 1.5})
    check("Aktion, Ziel und Verzoegerung stehen einzeln",
          (_boss.action, _boss.action_scan, _boss.action_delay)
          == ("item_scan", "Inventar", 1.5))
    _z = _b.boss_set({"field": "delay", "value": -1})
    check("eine negative Verzoegerung wird abgelehnt", _boss.action_delay == 1.5)

    # **Der Name IST die Referenz** — und ein zweiter gleichen Namens verdeckt
    # den ersten, ohne dass man es sieht. Deshalb kollidiert er auch gegen die
    # Bibliothek, nicht nur gegen den eigenen Scan.
    _b.boss_new({"name": "Ancient Dragon"})
    check("ein zweiter Boss bekommt einen eigenen Namen",
          [x.name for x in _b.boss_scans["Bossfarm"].bosses]
          == ["Ancient Dragon", "Ancient Dragon 2"])
    _b.boss_delete({"name": "Ancient Dragon 2"})
    check("und laesst sich wieder entfernen",
          len(_b.boss_scans["Bossfarm"].bosses) == 1)

    # --- Bibliothek ---
    _b.boss_select({"name": "Ancient Dragon"})
    _b.boss_move_library({})
    check("verschoben liegt er in der Bibliothek",
          [x.name for x in _b.boss_library] == ["Ancient Dragon"])
    check("und nicht mehr im Scan", _b.boss_scans["Bossfarm"].bosses == [])
    check("die Wahl wandert mit — sonst zeigt die rechte Spalte ins Leere",
          _b.boss_choice_in_library is True)
    check("er gilt trotzdem in diesem Scan",
          [x.name for x in _b._merged_bosses(_b.boss_scans["Bossfarm"])]
          == ["Ancient Dragon"])
    # Ein lokaler gleichen Namens gewinnt — so merged auch `execute_boss_scan`.
    _b.boss_scans["Bossfarm"].bosses.append(
        type(_b.boss_library[0])(name="Ancient Dragon", min_confidence=0.5))
    _gemergt = _b._merged_bosses(_b.boss_scans["Bossfarm"])
    check("bei Namensgleichheit gewinnt der lokale",
          len(_gemergt) == 1 and _gemergt[0].min_confidence == 0.5)
    _b.boss_scans["Bossfarm"].bosses.clear()

    # --- Icon-Scan ---
    _b.icon_scan_new({"name": "Mission nicht machbar"})
    check("ein Icon-Scan ist sofort offen", _b.icon_open == "Mission nicht machbar")
    _icon = _b.icon_scans["Mission nicht machbar"]
    _b.icon_set({"field": "region", "value": [100, 100, 158, 158]})
    _b.icon_set({"field": "action", "value": "click"})
    _b.icon_set({"field": "tolerance", "value": 18})
    check("Region, Aktion und Toleranz stehen einzeln",
          (_icon.scan_region, _icon.action, _icon.color_tolerance)
          == ((100, 100, 158, 158), "click", 18))
    _z = _b.icon_set({"field": "action", "value": "item_scan"})
    check("ein Item-Scan ist als Icon-Aktion nicht erlaubt", _icon.action == "click")

    # **Die Wörter, die die Seite für „woran erkennt der Scan" übersetzt, sind die,
    # die die Brücke liefert.** `detHowText` hatte `keine` statt `none` — beim
    # Englisch-Umbau auf der Brückenseite übersetzt, in der Tabelle der Seite nicht:
    # ein Scan ohne Erkennung zeigte das Rohwort. Gemessen wird beides, die echten
    # Werte der Brücke und die Schlüssel der Tabelle in `app.js`.
    from autoclicker.models import (
        BossProfile as _BossProfile, IconScanConfig as _IconScanConfig)
    _how_bridge = {
        _b._icon_scan_json(_IconScanConfig(name="a", template="t.png"))["detection"],
        _b._icon_scan_json(_IconScanConfig(name="b", marker_colors=[(1, 2, 3)]))["detection"],
        _b._icon_scan_json(_IconScanConfig(name="c"))["detection"],
        _b._boss_json(_BossProfile(name="d", template="t.png"), False)["detection"],
        _b._boss_json(_BossProfile(name="e", marker_colors=[(1, 2, 3)]), False)["detection"],
        _b._boss_json(_BossProfile(name="f"), False)["detection"],
    }
    _how_table = re.search(r"function detHowText\(how\) \{\s*return \{([^}]*)\}\[how\]", _web)
    _how_keys = set(re.findall(r"(\w+):", _how_table.group(1))) if _how_table else set()
    check("die Brücke kennt drei Erkennungsarten", len(_how_bridge) == 3)
    check("jede davon steht in der Übersetzungstabelle der Seite",
          _how_bridge <= _how_keys)
    if not _how_bridge <= _how_keys:
        print("        ohne Übersetzung: " + ", ".join(sorted(_how_bridge - _how_keys)))
    check("und die Tabelle führt keinen Schlüssel, den die Brücke nie liefert",
          _how_keys <= _how_bridge)
    check("die Bibliothekskarte zeigt die Erkennung über dieselbe Tabelle",
          "detHowText(b.detection)" in _web)

    # --- Werkzeuge ---
    section("Region und Klickpunkt: zwei Werkzeuge, ein Rueckweg")
    check("die Modi der Item-Ansicht bleiben unter sich",
          _M_REGION not in _MODES and _M_AKTION not in _MODES)
    check("angenommen werden sie trotzdem",
          _M_REGION in _MODI_ALLE and _M_AKTION in _MODI_ALLE)
    _z = _b.scan_mode_set({"mode": _M_REGION})
    check("ohne Ziel schaltet der Buchstabe nicht scharf", _b.scan_mode != _M_REGION)
    check("und sagt, was fehlt", _z["status"]["kind"] == "warn")

    # Ohne Bild gibt es nichts anzuklicken — dann bleibt das Werkzeug aus.
    _z = _b.region_mode({"kind": "icon", "mode": _M_REGION})
    check("ohne Screenshot kein Aufziehen", _b.scan_mode == _M_WAHL)
    check("und es steht dabei, warum", "Screenshot" in _z["status"]["text"])

    # -----------------------------------------------------------------------
    # Alles Weitere braucht ein Bild. Denselben Weg geht der Item-Teil: die
    # Aufnahme wird gestellt, alles dahinter ist echt.
    _has_pil = False
    try:
        from PIL import Image as _PILImage
        _has_pil = True
    except ImportError:
        pass

    if not _has_pil:
        print("  ----  Bild-Teil uebersprungen (Pillow nicht installiert)")
    else:
        section("Erkennungs-Scans auf einem gestellten Bild")
        # Ein grauer Schirm mit einem roten Ausrufezeichen-Fleck bei (300,200).
        _image = _PILImage.new("RGB", (800, 600), (24, 28, 36))
        for _x in range(300, 340):
            for _y in range(200, 240):
                _image.putpixel((_x, _y), (60, 64, 78))
        for _x in range(312, 328):
            for _y in range(206, 234):
                _image.putpixel((_x, _y), (220, 50, 60))

        import autoclicker.imaging as _img
        import autoclicker.winapi as _win
        _real_shot, _real_org = _img.take_screenshot, _win.get_virtual_origin
        _img.take_screenshot = lambda region=None: (
            _image.copy() if not region else _image.crop(tuple(region)))
        _win.get_virtual_origin = lambda: (0, 0)
        try:
            _z = _b.scan_screenshot()
            check("das gestellte Bild steht in der Aufnahme",
                  _z["photo"] and _z["photo"]["width"] == 800)

            # --- Region aus zwei Klicks ---
            _b.icon_scan_open({"name": "Mission nicht machbar"})
            _z = _b.region_mode({"kind": "icon", "mode": _M_REGION})
            check("mit Bild und Ziel schaltet das Werkzeug scharf",
                  _z["mode"] == _M_REGION)
            check("und die Bruecke merkt sich, WORAUF es wirkt",
                  list(_b._region_target or ()) == ["icon", "Mission nicht machbar"])
            _z = _b.scan_click({"x": 300, "y": 200})
            check("die erste Ecke legt noch nichts an",
                  _z["corner"] == [300, 200]
                  and _b.icon_scans["Mission nicht machbar"].scan_region
                      == (100, 100, 158, 158))
            _z = _b.scan_click({"x": 340, "y": 240})
            check("die zweite Ecke setzt die Region",
                  _b.icon_scans["Mission nicht machbar"].scan_region == (300, 200, 340, 240))
            check("und das Werkzeug faellt ins Auswaehlen zurueck", _z["mode"] == _M_WAHL)
            check("das Ziel ist danach weg — es gehoerte zu diesem einen Durchgang",
                  _b._region_target is None)

            # --- Der Ausschnitt zeigt, was der Scan sieht ---
            _ic = [c for c in _z["icon_scans"] if c["name"] == "Mission nicht machbar"][0]
            check("der offene Icon-Scan bringt seinen Ausschnitt mit",
                  _ic["crop_image"].startswith("data:image/png;base64,"))

            # --- Marker messen und testen ---
            _z = _b.marker_measure({"kind": "icon"})
            _ic = _b.icon_scans["Mission nicht machbar"]
            check("die Marker kommen aus der Region", len(_ic.marker_colors) > 0)
            check("und die auffaelligste Farbe ist das Symbol",
                  (220 // 5 * 5, 50 // 5 * 5, 60 // 5 * 5) in _ic.marker_colors)

            _dirty_before = _b._scan_dirty
            _z = _b.icon_test({})
            _t = _z["icon"]["test"]
            check("der Test erkennt das Icon", _t["ok"] is True)
            check("er nennt die Methode", _t["method"] == "Marker")
            check("und er zaehlt die Marker", _t["marker_total"] == len(_ic.marker_colors))
            # **Testen ist folgenlos.** Ein Testknopf, der im Editor eines
            # Autoclickers wirklich klickt, ist die schlechteste denkbare
            # Ueberraschung — deshalb steht die Aktion nur als Satz da.
            check("er benennt die Aktion, statt sie auszufuehren",
                  "klicken" in _t["action"] or "Punkt" in _t["action"])
            check("und er aendert nichts an den Daten",
                  _b._scan_dirty == _dirty_before)

            # --- Der Vorschlag ist der Kern des Fehlerfalls ---
            _b.icon_set({"field": "tolerance", "value": 0})
            _b.icon_set({"field": "region", "value": [400, 400, 460, 460]})
            _z = _b.icon_test({})
            _t = _z["icon"]["test"]
            check("ausserhalb des Symbols wird nichts erkannt", _t["ok"] is False)
            check("und der Grund steht dabei", "Marker" in _t["reason"])

            # --- Vorlage aufnehmen ---
            _b.icon_set({"field": "region", "value": [300, 200, 340, 240]})
            _z = _b.template_capture({"kind": "icon"})
            _ic = _b.icon_scans["Mission nicht machbar"]
            check("die Vorlage wird als Datei angelegt", bool(_ic.template))
            check("und liegt bei den Templates",
                  (Path("sequences/s/templates") / _ic.template).exists())

            # --- Klickpunkt ueber einen Punkt, nie ueber Zahlen ---
            _b.icon_set({"field": "action", "value": "click"})
            _b.region_mode({"kind": "icon", "mode": _M_AKTION})
            _z = _b.scan_click({"x": 500, "y": 320})
            _ic = _b.icon_scans["Mission nicht machbar"]
            check("der Klick legt einen Punkt an", len(_b.points) == 1)
            check("und der Scan verweist auf ihn per ID",
                  _ic.action_point_id == _b.points[0].id)
            check("die Koordinate steht im Punkt", (_b.points[0].x, _b.points[0].y)
                  == (500, 320))
            # **Ein vorhandener Punkt wird wiederverwendet** — sonst laege
            # derselbe Knopf zweimal in den Punkten, und beim Nachjustieren
            # wanderte die Haelfte.
            _b.boss_scan_open({"name": "Bossfarm"})
            _b.boss_new({"name": "Hydra"})
            _b.boss_set({"field": "action", "value": "click"})
            _b.region_mode({"kind": "boss", "mode": _M_AKTION})
            _b.scan_click({"x": 500, "y": 320})
            check("ein zweiter Klick auf dieselbe Stelle legt keinen zweiten Punkt an",
                  len(_b.points) == 1)

            # --- Boss testen, alle testen ---
            _b.boss_scan_set({"name": "Bossfarm", "field": "region",
                                 "value": [300, 200, 340, 240]})
            _b.marker_measure({"kind": "boss"})
            _z = _b.boss_test({})
            check("der Boss-Test laeuft auf der Region des SCANS",
                  _z["boss"]["test"]["ok"] is True)
            _z = _b.boss_test_all({})
            # Getestet wird die GEMERGTE Liste — lokal plus Bibliothek. Nur
            # die lokalen zu pruefen hiesse, die Haelfte der Erkennung zu
            # verschweigen: der Lauf sieht beide.
            check("alle testen fuellt eine Zeile je Boss — auch fuer die Bibliothek",
                  set(_z["boss"]["tests"]) == {"Hydra", "Ancient Dragon"})

            # --- Rueckgaengig nimmt den ganzen Stand zurueck ---
            section("Rueckgaengig und Speichern umfassen alle drei Scan-Arten")
            _before = len(_b.icon_scans)
            _b.icon_scan_new({"name": "Wegwerf"})
            check("der neue Icon-Scan ist da", len(_b.icon_scans) == _before + 1)
            _z = _b.scan_undo()
            check("STRG+Z nimmt ihn zurueck", len(_b.icon_scans) == _before)
            check("und sagt, was es war", "Icon-Scan" in _z["status"]["text"])

            # --- Speichern und wieder laden ---
            _z = _b.scan_save()
            check("das Speichern meldet alle drei Arten",
                  "Boss-Scan" in _z["status"]["text"]
                  and "Icon-Scan" in _z["status"]["text"])
            check("die Boss-Scan-Datei steht da",
                  Path("sequences/s/boss_scans/bossfarm.json").exists())
            check("die Icon-Scan-Datei auch",
                  Path("sequences/s/icon_scans/mission_nicht_machbar.json").exists())
            check("und die Bibliothek",
                  Path("sequences/s/boss_scans/bibliothek.json").exists())
            # **Die Punkte gehen mit.** Ein Klickpunkt ist ein Punkt in der
            # sequence.json — bliebe er ungeschrieben, zeigte die gespeicherte
            # Aktion beim naechsten Start ins Leere.
            check("und die Punkte, an denen die Aktionen haengen",
                  Path("sequences/s/sequence.json").exists()
                  and "points" in json.loads(
                      Path("sequences/s/sequence.json").read_text("utf-8")))
            _saved = json.loads(
                Path("sequences/s/boss_scans/bossfarm.json").read_text("utf-8"))
            check("die Region steht in der Datei",
                  list(_saved["scan_region"]) == [300, 200, 340, 240])

            _b2 = _SB(_SEQ(name="S"), Path("sequences/s/sequence.json"), "sequences")
            _z2 = _b2.scan_data()
            check("ein frisches Studio liest alles zurueck",
                  {c["name"] for c in _z2["boss_scans"]} == {"Bossfarm", "Bossfarm 2"})
            check("samt Icon-Scans",
                  {c["name"] for c in _z2["icon_scans"]} == {"Mission nicht machbar"})
            check("samt Bibliothek",
                  [b["name"] for b in _z2["boss_library"]] == ["Ancient Dragon"])
            check("und ihre Bosse sind als aus der Bibliothek markiert",
                  _z2["boss_library"][0]["in_library"] is True)

            # --- Fremdaenderung ---
            # Der Konsolen-Editor bleibt der zweite Weg, und ein Lauf legt per
            # LLM entdeckte Bosse in der Bibliothek ab. Ohne diesen Hinweis
            # sucht man sie im Reiter vergeblich.
            check("frisch geladen ist nichts fremd", _z2["foreign"] is False)
            import time as _time
            _time.sleep(0.01)
            _p = Path("sequences/s/icon_scans/mission_nicht_machbar.json")
            _p.write_text(_p.read_text("utf-8"), encoding="utf-8")
            _os.utime(_p, (_p.stat().st_atime + 5, _p.stat().st_mtime + 5))
            check("eine fremde Aenderung an einem Icon-Scan faellt auf",
                  _b2.scan_data()["foreign"] is True)
        finally:
            _img.take_screenshot = _real_shot
            _win.get_virtual_origin = _real_org
finally:
    _os.chdir(_cwd)


# ---------------------------------------------------------------------------
section("Slot-Farben, ELSE und die Werkzeugleiste")

# **Amber gehoert der Auswahl.** „Nichts erkannt" stand auf #FF9500 und war
# damit kaum vom Akzent #F59E0B zu unterscheiden — „hier ist zu tun" und
# „gewaehlt" sahen gleich aus. Die beiden Familien stehen hier fest, damit sie
# nicht zurueckwandern. Ein drittes Paar (--slot-foreign, „erkannt, aber nicht
# in diesem Scan") hatte keinen Ausloeser mehr und ist ersatzlos geloescht.
_expected_colors = {"--slot-ok": "#00E58A", "--slot-empty": "#F43F5E"}
for _var, _value in _expected_colors.items():
    _matches = re.search(re.escape(_var) + r":\s*(#[0-9A-Fa-f]{6})", _web)
    check(f"{_var} ist {_value}",
          _matches is not None and _matches.group(1).upper() == _value)
    _f = re.search(re.escape(_var) + r"-f:\s*(#[0-9A-Fa-f]{8})", _web)
    check(f"und {_var}-f traegt dieselbe Farbe",
          _f is not None and _f.group(1)[:7].upper() == _value)
check("der Akzent gehoert weiterhin der Auswahl — keine Slot-Farbe liegt darauf",
      "#F59E0B" not in _expected_colors.values())
check("--slot-foreign ist samt Klasse und SLOT_COLOR-Eintrag weg",
      "var(--slot-foreign" not in _web and "--slot-foreign:" not in _web
      and "foreign-item" not in _web)

# **Eine Farbe, eine Bedeutung.** --init war Byte fuer Byte dasselbe wie --ok:
# im Live-Run stand die INIT-Kachel damit neben einem gruenen ok-Zaehler und
# sah aus wie ein Zustand. Die drei Phasenfarben muessen sich voneinander UND
# von den drei Zustandsfarben unterscheiden.
_roles = {k: re.search(re.escape(k) + r":\s*(#[0-9A-Fa-f]{6})", _web).group(1).upper()
          for k in ("--ok", "--accent", "--err", "--init", "--loop", "--end")}
check("keine Phasenfarbe ist eine Zustandsfarbe",
      not ({_roles["--init"], _roles["--loop"], _roles["--end"]}
           & {_roles["--ok"], _roles["--accent"], _roles["--err"]}))
check("und die Phasenfarben sind drei verschiedene",
      len({_roles["--init"], _roles["--loop"], _roles["--end"]}) == 3)

# **Die Kachel traegt ein Schlagwort, der Tooltip den Satz.** Zwei Tabellen fuer
# dieselben Werte laufen auseinander, sobald eine Aktion dazukommt — hier stehen
# sie auf denselben Schluesseln.
from autoclicker.editors.sequence_studio.scan_detect import _BOSS_ACTIONS as _ORDER
from autoclicker.models import ACTION_SHORT as _SHORT, ACTION_TEXT as _TEXT
check("jede angebotene Aktion hat eine Kurzbeschriftung",
      set(_ORDER) <= set(_SHORT))
check("und einen Satz dazu", set(_ORDER) <= set(_TEXT))
check("die Reihenfolge deckt genau die gueltigen Boss-Aktionen ab",
      set(_ORDER) == _V_BOSS)

# **Was etwas kostet, wird gefragt und nicht mitgeliefert.** `autoclicker.ocr`
# importiert EasyOCR beim Laden und zieht damit Torch nach — Sekunden, in denen
# der Reiter stuende. Eine Momentaufnahme entsteht nach JEDEM Klick neu.
check("die Momentaufnahme importiert kein OCR-Backend",
      "from ... import ocr" not in
      re.split(r"def ocr_check", (Path(__file__).resolve().parent.parent.parent
               / "autoclicker/editors/sequence_studio/scan_detect.py")
              .read_text("utf-8"))[0])
check("dafuer gibt es einen eigenen Knopf", callable(getattr(_SB, "ocr_check", None)))
check("und die Seite drueckt ihn", 'callScan("ocr_check")' in _web)

# **Das ELSE gehoert dem Block, nicht dem Scan.** `IconScanConfig` hat kein
# else-Feld; eins hier einzufuehren hiesse, dieselbe Sache an zwei Stellen zu
# haben — der Sequenz-Editor setzt sie am Block, wo sie fuer alle drei
# Scan-Arten an derselben Stelle steht. Die Ansicht sagt genau das.
from autoclicker.models import IconScanConfig as _ICFG
check("ein Icon-Scan traegt keine eigene ELSE-Aktion",
      not any(f.startswith("else") for f in _ICFG("x").__dict__))
check("und die Ansicht verweist dafuer auf den Block",
      "Das steht am Block in der Sequenz (ELSE)." in _web)

# Die beiden Werkzeuge stehen in derselben Leiste wie „Auswaehlen": sie
# beantworten dieselbe Frage — was tut ein Klick jetzt.
check("die Werkzeugleiste kennt das Region-Werkzeug",
      'data-det-tool="region"' in _web)
check("und den Klickpunkt", 'data-det-tool="action"' in _web)
check("beide sind bei der Item-Art versteckt statt umgedeutet",
      "button.hidden = item;" in _web)

# **Jede Stelle, die die Seite anspricht, muss es auch geben.** `$("x")` auf ein
# fehlendes Element ergibt `null`, und der naechste Zugriff darauf reisst den
# ganzen Aufbau ab — das Fenster bleibt leer, mit einer Zeile in der Konsole,
# die niemand sieht. Dieselbe Klasse Fehler wie ein Methodenname, den es in der
# Bruecke nicht gibt; nur eine Schicht weiter aussen.
_html = (Path(__file__).resolve().parent.parent.parent
         / "autoclicker/editors/sequence_studio/web/index.html").read_text("utf-8")
_js = (Path(__file__).resolve().parent.parent.parent
       / "autoclicker/editors/sequence_studio/web/app.js").read_text("utf-8")
_js += (Path(__file__).resolve().parents[2] / "autoclicker/editors/sequence_studio/web/workspace.js").read_text("utf-8")
_js += (Path(__file__).resolve().parents[2] / "autoclicker/editors/sequence_studio/web/workbench.js").read_text("utf-8")
_asked = set(re.findall(r'\$\("([a-zA-Z0-9_-]+)"\)', _js))
_present = set(re.findall(r'id="([a-zA-Z0-9_-]+)"', _html))
# Was die Seite selbst anlegt, zaehlt mit: im Aufbau (`id: "x"`) und als
# Konstante daneben (`const xId = "y"`).
_present |= set(re.findall(r'\bid:\s*"([a-zA-Z0-9_-]+)"', _js))
_present |= set(re.findall(r'Id\s*=\s*"([a-zA-Z0-9_-]+)"', _js))
_without = sorted(_asked - _present)
check("jede von der Seite angesprochene Stelle gibt es auch", _without == [])
if _without:
    print("        fehlt in index.html: " + ", ".join(_without))
check("die neuen Bloecke der Erkennungs-Arten sind darunter",
      {"sec-det-choice", "sec-det-steps", "scan-library"} <= _asked)
check("und der Umschalter steht im Dokument", 'id="scan-kind"' in _html)

# **Der Wert am Werkzeug ist ein Befehl, kein Beschriftungstext.** Die Seite
# schickt `button.dataset.scanTool` unverändert als `mode` an `scan_mode_set`,
# und das lehnt jeden Wert ausserhalb von `MODES_ALL` ab. Beim Englisch-Umbau
# blieb das „Auswählen"-Werkzeug auf `data-scan-tool="wahl"` stehen: der Klick
# kam als „Unbekannter Modus" zurück, ohne dass etwas in der Konsole auftauchte.
_scan_tools = re.findall(r'data-scan-tool="([^"]*)"', _html)
check("die Werkzeugleiste hat mindestens das Auswählen-Werkzeug",
      _M_WAHL in _scan_tools)
check("jedes data-scan-tool ist ein Modus, den scan_mode_set annimmt",
      set(_scan_tools) <= set(_MODI_ALLE))
if not set(_scan_tools) <= set(_MODI_ALLE):
    print("        unbekannt: " + ", ".join(sorted(set(_scan_tools) - set(_MODI_ALLE))))

# **Eine Klasse, die die Seite vergibt, braucht eine Regel im Stylesheet.** Die
# Zeilen von „alle Bosse gegen dieses Bild halten" tragen den Grund in einem
# `span.reason`; die Regel dazu hiess nach dem Umbau noch `.ground` und traf
# nichts mehr — der Grund stand in der falschen Spalte, ohne dass es auffiel.
_css = (Path(__file__).resolve().parent.parent.parent
        / "autoclicker/editors/sequence_studio/web/styles.css").read_text("utf-8")
_row_start = _js.index('class: "scan-result-row"')
_row_js = _js[_row_start:_js.index("t.reason)", _row_start)]
_row_classes = {name for text in re.findall(r'class: "([a-z -]+)"', _row_js)
                for name in text.split()}
_row_unstyled = sorted(name for name in _row_classes
                       if not re.search(r"\." + re.escape(name) + r"\b", _css))
check("die Boss-Testzeile vergibt den Grund als Klasse 'reason'",
      "reason" in _row_classes)
check("jede Klasse der Boss-Testzeilen hat eine CSS-Regel", _row_unstyled == [])
if _row_unstyled:
    print("        ohne Regel: " + ", ".join(_row_unstyled))
check("und die Grund-Regel hängt an der Zeile (über beide Spalten)",
      re.search(r"\.scan-result-row \.reason\{grid-column:1/-1", _css) is not None)
