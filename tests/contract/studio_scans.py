"""Der Scans-Reiter des Studios: Slots, Items, Erkennung, Rueckgaengig.

Das Dear-PyGui-Scan-Studio ist weg; seine Arbeit macht ein Reiter im
Sequenz-Studio. Was dabei zaehlt, ist nicht die Ansicht (die laeuft in keinem
Test), sondern was die Bruecke daraus macht: aus zwei Klicks ein Rechteck, aus
einem Klick eine gemessene Farbe, aus einem Umbenennen eine nachgezogene
Referenz.

Mit ueber 1.200 Zeilen war das der groesste zusammenhaengende Block in
`test_logic.py` — und in sich geschlossen, also der erste, der ein eigenes Modul
verdient hat.
"""
import os as _os
import shutil
import tempfile
from pathlib import Path

from ._harness import check, section, studio_web_source
from autoclicker.editors.sequence_studio.bridge import StudioBridge as _SB8
from autoclicker.models import Sequence as _SEQ8

# --------------------------- Scans im Studio: Slots, Items, Erkennung
section("Scans: Slot aus zwei Ecken, Farbe gemessen, Referenzen nachgezogen")

# Das Dear-PyGui-Scan-Studio ist weg; seine Arbeit macht ein Reiter im Studio.
# Was dabei zaehlt, ist nicht die Ansicht (die laeuft in keinem Test), sondern
# was die Bruecke daraus macht: aus zwei Klicks ein Rechteck, aus einem Klick
# eine gemessene Farbe, aus einem Umbenennen eine nachgezogene Referenz.
import re as _re13
from autoclicker.editors.sequence_studio.scan_contract import (
    MODE_CLICK as _MK18, MODE_MEASURE as _MM18, MODE_SLOT as _MS18,
    MODE_CHOICE as _MW18, MODE_AREA as _MB18, MODE_FIND as _MF18,
    MODES as _MODI18, MIN_SLOT as _MINSLOT18,
)
from autoclicker.models import (ItemProfile as _ITEM8, ItemSlot as _SLOT8,
                                ItemScanConfig as _ISC8)

_sandbox18 = tempfile.mkdtemp(prefix="studioscan_")
_cwd18 = _os.getcwd()
_os.chdir(_sandbox18)
try:
    Path("sequences").mkdir()
    _b18 = _SB8(_SEQ8(name="S"),
                Path("sequences/s/sequence.json"), "sequences")

    # --- Ohne Bild passiert nichts Dummes ---
    # Der haeufigste Weg in den Reiter ist "aufmachen und draufklicken", und
    # ohne Screenshot gibt es nichts zu messen. Eine Meldung ist die richtige
    # Antwort, ein Slot mit Farbe None waere die falsche.
    _z18 = _b18.scan_data()
    check("vor der Aufnahme steht die Zielsequenz in den Scan-Daten",
          _z18["sequence"] == "S")
    check("ohne Bild gibt es kein Foto in der Aufnahme", _z18["photo"] is None)
    check("und keine Slots", _z18["slots"] == [])
    check("der Modus faengt beim Auswaehlen an", _z18["mode"] == _MW18)
    check("ohne Scan ist keine Aufnahmeart bereit",
          _z18["recording_ready"] == {"item": False, "boss": False, "icon": False})

    # Ein Screenshot und die daraus gebauten Bereiche brauchen zuerst ein
    # eindeutiges Speicherziel. Vorher lagen sie nur in dieser Studio-Sitzung
    # und verschwanden beim Schliessen, ohne je zu einem Scan zu gehoeren.
    for _kind18, _name18 in (("item", "Item-Scan"), ("boss", "Boss-Scan"),
                            ("icon", "Icon-Scan")):
        _z18 = _b18.scan_screenshot({"kind": _kind18})
        check(f"ohne {_name18} wird kein Screenshot aufgenommen",
              _z18["photo"] is None and _z18["status"]["kind"] == "warn"
              and _name18 in _z18["status"]["text"])
    _z18 = _b18.scan_mode_set({"mode": _MS18, "kind": "item"})
    check("ohne Item-Scan laesst sich auch kein Slot-Werkzeug einschalten",
          _z18["mode"] == _MW18 and _z18["slots"] == [])
    _z18 = _b18.scan_area_set({"area": [10, 10, 100, 100], "kind": "item"})
    check("ohne Item-Scan wird auch kein Aufnahmebereich vorgemerkt",
          _z18["area"] is None and _z18["status"]["kind"] == "warn")

    # Gegenprobe fuer eine noch offene alte Sitzung: ein verwaistes Bild darf
    # beim spaeteren Anlegen nicht still dem neuen Scan zugeschlagen werden.
    _b18._photo = object()
    _b18._photo_image = "orphaned"
    _b18._photo_info = {"width": 1, "height": 1}
    _b18.scan_area = (1, 2, 3, 4)
    _z18 = _b18.scan_new({"name": "Weg"})
    check("erst der angelegte Scan schaltet seine Aufnahme frei",
          _z18["recording_ready"] == {"item": True, "boss": False, "icon": False})
    check("ein verwaistes Sitzungsbild wird dabei nicht uebernommen",
          _z18["photo"] is None and _z18["area"] is None
          and _b18._photo is None and not _b18._photo_image)

    # --- Ein gestelltes Bild unterschieben ---
    # Denselben Weg geht der Browser-Pruefstand: `take_screenshot` gibt es auf
    # dieser Plattform nicht, alles dahinter schon.
    _has_pil18 = False
    try:
        from PIL import Image as _PILImage18
        _has_pil18 = True
    except ImportError:
        pass

    if not _has_pil18:
        print("  ----  Bild-Teil uebersprungen (Pillow nicht installiert)")
    else:
        _image18 = _PILImage18.new("RGB", (400, 300), (24, 28, 36))
        for _px18 in range(100, 160):
            for _py18 in range(100, 160):
                _image18.putpixel((_px18, _py18), (48, 54, 68))
        for _px18 in range(112, 148):
            for _py18 in range(112, 148):
                _image18.putpixel((_px18, _py18), (200, 60, 60))

        import autoclicker.imaging as _img18
        import autoclicker.winapi as _win18
        _real_shot18 = _img18.take_screenshot
        _real_org18 = _win18.get_virtual_origin
        # Der Stub schneidet wie das Original: `take_screenshot(region)` liefert
        # den Ausschnitt, nicht den ganzen Schirm. Ohne das koennte der Test die
        # Bereichs-Aufnahme gar nicht messen - sie saehe aus wie Vollbild.
        _img18.take_screenshot = lambda region=None: (
            _image18.copy() if not region else _image18.crop(tuple(region)))
        _win18.get_virtual_origin = lambda: (0, 0)
        try:
            _z18 = _b18.scan_screenshot()
            check("das Foto steht in der Aufnahme",
                  _z18["photo"] and _z18["photo"]["width"] == 400)
            check("und das Bild selbst kommt getrennt",
                  _b18.scan_image().startswith("data:image/png;base64,"))
            check("es steht NICHT in der Aufnahme", "image" not in _z18)

            # --- Zwei Ecken ergeben einen Slot ---
            _b18.scan_mode_set({"mode": _MS18})
            _z18 = _b18.scan_click({"x": 100, "y": 100})
            check("nach der ersten Ecke gibt es noch keinen Slot",
                  _z18["slots"] == [] and _z18["corner"] == [100, 100])
            _z18 = _b18.scan_click({"x": 160, "y": 160})
            check("die zweite Ecke legt ihn an", len(_z18["slots"]) == 1)
            _s18 = _z18["slots"][0]
            check("mit der aufgezogenen Flaeche", _s18["region"] == [100, 100, 160, 160])
            check("dem Klickpunkt in der Mitte", _s18["click_pos"] == [130, 130])
            # Die Farbe wird an der INNEREN Ecke gemessen, nicht in der Mitte -
            # dort liegt das Item, nicht der Hintergrund.
            check("und dem gemessenen Hintergrund", _s18["color"] == "#303644")
            check("die Ecke ist danach wieder frei", _z18["corner"] is None)

            # Ein Werkzeug ist standardmaessig einmalig: nach dem Slot ist wieder
            # Auswaehlen aktiv. Fuer zwanzig Slots laesst es sich anheften.
            check("ein einmaliges Werkzeug kehrt zum Auswaehlen zurueck",
                  _z18["mode"] == _MW18)
            _b18.scan_mode_set({"mode": _MS18, "pinned": True})
            _b18.scan_click({"x": 260, "y": 260})
            _z18 = _b18.scan_click({"x": 200, "y": 200})
            check("auch von rechts unten nach links oben",
                  _z18["slots"][1]["region"] == [200, 200, 260, 260])
            check("angeheftet bleibt das Werkzeug fuer Serien aktiv",
                  _z18["mode"] == _MS18 and _z18["tool_pinned"] is True)

            # --- Zu kleines Rechteck wird abgelehnt ---
            _b18.scan_click({"x": 300, "y": 300})
            _z18 = _b18.scan_click({"x": 301, "y": 301})
            check("ein Rechteck von einem Pixel wird abgelehnt",
                  len(_z18["slots"]) == 2 and _z18["status"]["kind"] == "warn")

            # --- Ein winziger Slot entsteht gar nicht erst ---
            # Zwei Klicks fast auf dieselbe Stelle ergaben einen Slot von 2x2 px
            # - und der war danach kaum wieder loszuwerden, weil man ihn im Bild
            # nicht mehr traf. Loeschen setzt Auswaehlen voraus.
            _b18.scan_click({"x": 300, "y": 300})
            _z18 = _b18.scan_click({"x": 304, "y": 304})
            check("ein Rechteck von vier Pixeln wird abgelehnt",
                  len(_z18["slots"]) == 2 and _z18["status"]["kind"] == "warn")
            check("und die Meldung nennt das Mindestmass",
                  str(_MINSLOT18) in _z18["status"]["text"])

            # Vorhandene Winzlinge (aus einer alten Datei, aus getippten Zahlen)
            # gibt es weiterhin - die muessen ANKLICKBAR sein, sonst bleiben sie
            # fuer immer. Der Slot selbst wird dabei nicht angefasst.
            _b18.slots["Winzling"] = _SLOT8(name="Winzling",
                                            scan_region=(340, 40, 342, 42),
                                            click_pos=(341, 41))
            _b18.scan_mode_set({"mode": _MW18, "pinned": False})
            _z18 = _b18.scan_click({"x": 344, "y": 44})
            check("ein winziger Slot ist auch daneben noch zu treffen",
                  _z18["choice"]["name"] == "Winzling")
            check("er bleibt dabei so klein, wie er ist",
                  [s for s in _z18["slots"] if s["name"] == "Winzling"][0]["region"]
                  == [340, 40, 342, 42])
            check("und die Liste markiert ihn",
                  [s for s in _z18["slots"] if s["name"] == "Winzling"][0]["tiny"] is True)
            check("ein normaler Slot heisst nicht winzig",
                  [s for s in _z18["slots"] if s["name"] == "Slot 1"][0]["tiny"] is False)

            # Liegt er IN einem grossen, fing der grosse bisher jeden Klick ab.
            # Der KLEINSTE gewinnt, nicht der zuletzt angelegte - deshalb kommt
            # der Umschlag hier NACH dem Zwerg in die Liste: waere die Regel
            # weiterhin "der letzte gewinnt", zeigte dieser Klick auf ihn.
            _b18.slots["Zwerg"] = _SLOT8(name="Zwerg", scan_region=(128, 128, 134, 134),
                                         click_pos=(131, 131))
            _b18.slots["Umschlag"] = _SLOT8(name="Umschlag", scan_region=(120, 120, 200, 200),
                                            click_pos=(160, 160))
            _z18 = _b18.scan_click({"x": 131, "y": 131})
            check("ein kleiner Slot in einem grossen gewinnt den Klick",
                  _z18["choice"]["name"] == "Zwerg")
            _z18 = _b18.scan_click({"x": 190, "y": 190})
            check("und der grosse bleibt ueberall sonst anklickbar",
                  _z18["choice"]["name"] == "Umschlag")
            # Auch zwischen zwei grossen zaehlt die Flaeche, nicht die Reihenfolge.
            _z18 = _b18.scan_click({"x": 150, "y": 150})
            check("zwischen zwei Slots gewinnt der kleinere",
                  _z18["choice"]["name"] == "Slot 1")
            # Der Punkt der ganzen Uebung: anklickbar heisst loeschbar.
            _b18.scan_click({"x": 131, "y": 131})
            _z18 = _b18.scan_slot_delete()
            check("und damit ist er auch zu loeschen",
                  all(s["name"] != "Zwerg" for s in _z18["slots"]))
            _b18.scan_click({"x": 344, "y": 44})
            _b18.scan_slot_delete()
            del _b18.slots["Umschlag"]

            # --- Ein Rechteck neben den Slots waehlt mehrere ---
            # Dreissig Slots einzeln anzuklicken und einzeln zu loeschen ist
            # der Grund, warum es das gibt. Die Sammel-Aktion arbeitet auf der
            # Auswahl, nicht auf einem Slot - dieselbe Regel wie im
            # Sequenz-Editor.
            _b18.scan_mode_set({"mode": _MW18})
            _z18 = _b18.scan_click({"x": 5, "y": 5})
            check("ein Klick neben allen Slots faengt ein Rechteck an",
                  _z18["corner"] == [5, 5] and _z18["selection"] == [])
            _z18 = _b18.scan_click({"x": 290, "y": 290})
            check("die zweite Ecke waehlt alles darin",
                  sorted(_z18["selection"]) == ["Slot 1", "Slot 2"])
            check("und die Ecke ist wieder frei", _z18["corner"] is None)
            check("einer davon ist der, den der Inspektor bearbeitet",
                  _z18["choice"]["name"] in _z18["selection"])

            # Ganz darin, nicht angeschnitten: "alle die darin sind" heisst
            # genau das, und Ermessen ist bei einer Sammel-Loeschung falsch.
            _b18.scan_click({"x": 5, "y": 5})
            _z18 = _b18.scan_click({"x": 130, "y": 130})
            check("ein angeschnittener Slot zaehlt nicht dazu",
                  _z18["selection"] == [])
            check("ein leeres Rechteck hebt die Auswahl auf",
                  _z18["choice"]["name"] == "")

            # STRG nimmt einzelne dazu und wieder heraus. Vorher einen normalen
            # Klick, sonst waere "dazu" von "nur dieser" nicht zu unterscheiden.
            _b18.scan_click({"x": 210, "y": 210})
            _z18 = _b18.scan_click({"x": 130, "y": 130, "additive": True})
            check("STRG-Klick nimmt einen Slot zur Auswahl DAZU",
                  sorted(_z18["selection"]) == ["Slot 1", "Slot 2"])
            _z18 = _b18.scan_click({"x": 130, "y": 130, "additive": True})
            check("nochmal darauf nimmt ihn wieder heraus",
                  _z18["selection"] == ["Slot 2"])

            # Ein Klick auf einen Slot ist wieder eine EINZEL-Auswahl - sonst
            # naehme das naechste "loeschen" die alte Menge mit.
            _z18 = _b18.scan_click({"x": 130, "y": 130})
            check("ein gewoehnlicher Klick waehlt nur diesen einen",
                  _z18["selection"] == ["Slot 1"])
            _z18 = _b18.scan_select({"kind": "slot", "name": "Slot 2"})
            check("und eine Zeile in der Liste ebenso",
                  _z18["selection"] == ["Slot 2"])

            # Loeschen nimmt die ganze Auswahl.
            _b18.scan_click({"x": 5, "y": 5})
            _b18.scan_click({"x": 290, "y": 290})
            _z18 = _b18.scan_slot_delete()
            check("loeschen nimmt die ganze Auswahl",
                  _z18["slots"] == [] and _z18["selection"] == [])
            check("und sagt, wie viele es waren",
                  "2 Slots gelöscht" in _z18["status"]["text"])
            _b18.slots["Slot 1"] = _SLOT8(name="Slot 1", scan_region=(100, 100, 160, 160),
                                          click_pos=(111, 122), slot_color=(48, 54, 68))
            _b18.slots["Slot 2"] = _SLOT8(name="Slot 2", scan_region=(200, 200, 260, 260),
                                          click_pos=(230, 230), slot_color=(48, 54, 68))
            _b18.scan_select({"kind": "slot", "name": "Slot 1"})

            # --- Farbe messen: im Item statt im Hintergrund ---
            _b18.scan_select({"kind": "slot", "name": _s18["name"]})
            _b18.scan_mode_set({"mode": _MM18})
            _z18 = _b18.scan_click({"x": 130, "y": 130})
            check("die Pipette misst im Originalbild",
                  _z18["slots"][0]["color"] == "#C83C3C")
            check("die Pipette ist danach wieder aus",
                  _z18["mode"] == _MW18)
            # Gegenprobe: gemessen wird NICHT im verkleinerten Anzeigebild.
            # Waere es das, ergaebe der Rand des Items eine Mischfarbe.
            _b18.scan_mode_set({"mode": _MM18})
            _z18 = _b18.scan_click({"x": 100, "y": 100})
            check("und trifft auch den Rand genau", _z18["slots"][0]["color"] == "#303644")

            # --- Klickpunkt setzen ---
            _b18.scan_mode_set({"mode": _MK18})
            _z18 = _b18.scan_click({"x": 111, "y": 122})
            check("der Klickpunkt folgt dem Zeiger", _z18["slots"][0]["click_pos"] == [111, 122])

            # --- Auswaehlen ueber das Bild ---
            _b18.scan_mode_set({"mode": _MW18})
            _z18 = _b18.scan_click({"x": 210, "y": 210})
            check("ein Klick waehlt den Slot darunter", _z18["choice"]["name"] == "Slot 2")
            # Daneben zu klicken waehlt nicht ab, sondern faengt ein
            # Auswahl-Rechteck an: die Abwahl ist das leere Rechteck (oder ESC).
            # Ein einzelner Klick ins Leere darf nichts wegnehmen, sonst kostet
            # ein Verklicker die gerade aufgebaute Auswahl.
            _z18 = _b18.scan_click({"x": 5, "y": 5})
            check("daneben faengt ein Auswahl-Rechteck an",
                  _z18["corner"] == [5, 5] and _z18["choice"]["name"] == "Slot 2")
            _z18 = _b18.scan_click({"x": 8, "y": 8})
            check("ein Rechteck ohne Slots waehlt nichts",
                  _z18["choice"]["name"] == "" and _z18["selection"] == [])

            # --- Item lernen ---
            _b18.scan_select({"kind": "slot", "name": "Slot 1"})
            _z18 = _b18.scan_item_learn({"slot": "Slot 1"})
            check("aus dem Slot wird ein Item", len(_z18["items"]) == 1)
            _i18 = _z18["items"][0]
            check("es hat Marker-Farben", len(_i18["marker"]) > 0)
            check("und ein Template auf Platte",
                  _i18["template"]
                  and Path("sequences/s/templates", _i18["template"]).exists())
            check("gelernt heisst nicht stumm", _i18["silent"] is False)
            check("die Vorschau kommt auf Nachfrage",
                  _b18.scan_preview({"names": [_i18["name"]]})[_i18["name"]]
                  .startswith("data:image/png;base64,"))

            # --- Die vier Schritte zu einem Scan ---
            # Der Reiter zeigte alle Bedienelemente gleichzeitig; wer zum ersten
            # Mal einen Scan anlegt, sah eine Wand statt eines Weges.
            _st18 = _b18.scan_data()["steps"]
            check("es sind vier Schritte", [s["nr"] for s in _st18] == [1, 2, 3, 4])
            check("mit Bild ist der erste erledigt", _st18[0]["done"] is True)
            check("mit angelegten Slots ist auch der zweite erledigt",
                  _st18[1]["done"] is True)
            # Der entscheidende Satz: zwischen Slots und Items liegt das Spiel.
            # Wer auf dem alten Bild lernt, lernt leere Slots.
            check("Schritt 3 sagt, dass neu aufgenommen werden muss",
                  "NEU aufnehmen" in _st18[2]["what"])
            check("nach dem Lernen ist das Erkennen dran, und nur das",
                  [s["nr"] for s in _st18 if s["current"]] == [4])

            # --- Slots finden: Suchbereich, dann ein Klick auf den Hintergrund ---
            # 24 Slots von Hand sind 48 Klicks. Die Erkennung gibt es laengst -
            # dieselbe Funktion, die auch `repair` im Slot-Editor benutzt.
            #
            # Der Koeder unten rechts hat GENAU die Slot-Farbe und ist keiner:
            # ein Menue neben dem Inventar. Ohne Suchbereich wird er mitgefunden,
            # und das faellt erst beim Erkennen auf - dann hat man ihn schon.
            # Jede Zelle bekommt in der Mitte ein eigenes Rauschmuster. Ohne das
            # ist die Zelle einfarbig - und ein Vergleich, der den Hintergrund
            # ausmaskiert, haette dann gar keine Pixel mehr zu vergleichen.
            # (Ausserdem: eine gleichfoermige Flaeche hat keine Varianz, also
            # auch keine Korrelation. Echte Item-Symbole haben beides.)
            import random as _rnd18
            _grid18 = _PILImage18.new("RGB", (400, 300), (20, 24, 30))
            def _cell18(ox, oy, seed):
                for _px18 in range(60):
                    for _py18 in range(60):
                        _grid18.putpixel((ox + _px18, oy + _py18), (48, 54, 68))
                r = _rnd18.Random(seed)
                for _px18 in range(20, 40):
                    for _py18 in range(20, 40):
                        _grid18.putpixel((ox + _px18, oy + _py18),
                                           (r.randrange(120, 256), r.randrange(120, 256),
                                            r.randrange(120, 256)))
            for _gy18 in range(2):
                for _gx18 in range(3):
                    _cell18(40 + _gx18 * 80, 40 + _gy18 * 80, _gy18 * 3 + _gx18)
            _cell18(320, 220, 99)
            _slots_before18 = dict(_b18.slots)
            _b18.slots.clear()
            _b18._sync_objects()
            _b18._photo = _grid18
            _b18._display_image(0, 0, 1.0)

            # Der erste Klick ist keine Farbe mehr, sondern eine Ecke.
            _b18.scan_mode_set({"mode": _MF18})
            _z18 = _b18.scan_click({"x": 20, "y": 20})
            check("der erste Klick beim Finden setzt eine Ecke",
                  _z18["slots"] == [] and _z18["corner"] == [20, 20])
            _z18 = _b18.scan_click({"x": 280, "y": 200})
            check("die zweite Ecke ergibt den Suchbereich",
                  _z18["search_area"] == [20, 20, 280, 200] and _z18["slots"] == [])
            # Ein Klick daneben legt nichts an, sondern sagt es: sonst suchte man
            # nach der Farbe, die man gerade danebengesetzt hat.
            _z18 = _b18.scan_click({"x": 350, "y": 250})
            check("eine Farbe ausserhalb des Suchbereichs zaehlt nicht",
                  _z18["slots"] == [] and _z18["status"]["kind"] == "warn")

            _z18 = _b18.scan_click({"x": 42, "y": 42})
            if _b18._has_opencv():
                check("der Klick auf den Hintergrund legt alle Slots an",
                      len(_z18["slots"]) == 6)
                check("der Koeder ausserhalb ist NICHT dabei",
                      all(s["region"][0] < 300 for s in _z18["slots"]))
                check("der Suchbereich ist danach wieder weg",
                      _z18["search_area"] is None)
                check("sie gehoeren gleich zum offenen Scan",
                      all(s["included"] for s in _z18["slots"]))
                check("danach ist wieder Auswaehlen aktiv", _z18["mode"] == _MW18)
                # Der Einzug: die Erkennung liefert die ganze Zelle samt Rahmen,
                # gescannt werden soll das Innere. Der Konsolen-Editor rechnet
                # ihn seit jeher, das Studio tat es nicht - und lernte den Rahmen
                # als Item-Merkmal mit.
                import autoclicker.config as _cfg18
                _on18 = _cfg18.CONFIG.scan_slot_inset
                check("die Zelle wird um scan_slot_inset eingezogen",
                      all(s["width"] == 60 - 2 * _on18 for s in _z18["slots"]))
                check("und es steht dabei, dass eingezogen wurde",
                      "Einzug" in _z18["status"]["text"])

                _b18.scan_mode_set({"mode": _MF18})
                _b18.scan_click({"x": 20, "y": 20})
                _b18.scan_click({"x": 280, "y": 200})
                _z18 = _b18.scan_click({"x": 42, "y": 42})
                check("ein zweiter Durchgang verdoppelt nichts",
                      len(_z18["slots"]) == 6)
                # Der Panel-Hintergrund liegt bei dunklen Oberflaechen im
                # Standardband mit drin - dann kaeme EIN Rechteck ueber alles
                # heraus. Das enger werdende Band faengt genau das ab.
                check("das Panel wird nicht als ein Riesen-Slot genommen",
                      all(s["width"] < 200 for s in _z18["slots"]))
                # Fehlt einer, kommt er wieder — und die Meldung sagt, dass die
                # übrigen schon da waren, statt sie als neu zu zählen.
                _b18.slots.pop(next(iter(_b18.slots)))
                _b18._sync_objects()
                _b18.scan_mode_set({"mode": _MF18})
                _b18.scan_click({"x": 20, "y": 20})
                _b18.scan_click({"x": 280, "y": 200})
                _z18 = _b18.scan_click({"x": 42, "y": 42})
                check("ein fehlender Slot kommt wieder, die übrigen gelten als schon dabei",
                      len(_z18["slots"]) == 6
                      and "1 Slot(s) angelegt" in _z18["status"]["text"]
                      and "5 war(en) schon dabei" in _z18["status"]["text"])
                # Gegenprobe zum Suchbereich: derselbe Klick, aber ein Bereich,
                # der auch den Koeder umfasst - dann sind es sieben.
                _b18.slots.clear()
                _b18._sync_objects()
                _b18.scan_mode_set({"mode": _MF18})
                _b18.scan_click({"x": 10, "y": 10})
                _b18.scan_click({"x": 395, "y": 295})
                _z18 = _b18.scan_click({"x": 42, "y": 42})
                check("ein weiterer Suchbereich nimmt den Koeder mit",
                      len(_z18["slots"]) == 7)

                # --- Nach dem Finden wird gleich geprueft ---
                # Die Frage nach dem Finden ist nicht "habe ich Slots", sondern
                # "was davon kenne ich schon". Ohne das stehen zwanzig gleich
                # aussehende Rechtecke da, und "Items lernen" lernt stumpf alle.
                _items_before18 = dict(_b18.items)
                _b18.items.clear()
                _b18.slots.clear()
                _b18._sync_objects()
                _b18.scan_mode_set({"mode": _MF18})
                _b18.scan_click({"x": 10, "y": 10})
                _b18.scan_click({"x": 395, "y": 295})
                _z18 = _b18.scan_click({"x": 42, "y": 42})
                check("ohne Items im Bestand sagt die Probe nichts",
                      "bekanntem Item" not in _z18["status"]["text"]
                      and all(s["match"] is None for s in _z18["slots"]))

                # Ein Item aus genau einem dieser Slots lernen, dann nochmal
                # finden: der eine Slot muss gruen sein, die anderen nicht.
                _first18 = sorted(_b18.slots.values(),
                                   key=lambda s: (s.scan_region[1], s.scan_region[0]))[0]
                _b18.scan_item_learn({"slot": _first18.name})
                _b18.slots.clear()
                _b18._sync_objects()
                # Ein Slot ausserhalb des Bildes kann nie einen Treffer haben -
                # der zuverlaessigste Weg, im gestellten Gitter (in dem alle
                # Zellen gleich aussehen) ueberhaupt einen unbekannten zu haben.
                _b18.slots["Draussen"] = _SLOT8(name="Draussen",
                                                scan_region=(2000, 2000, 2060, 2060),
                                                click_pos=(2030, 2030))
                _b18.scan_mode_set({"mode": _MF18})
                _b18.scan_click({"x": 10, "y": 10})
                _b18.scan_click({"x": 395, "y": 295})
                _z18 = _b18.scan_click({"x": 42, "y": 42})
                _green18 = [s for s in _z18["slots"] if s["match"] and s["match"]["name"]]
                check("das gelernte Item wird gleich im Slot erkannt",
                      len(_green18) >= 1)
                check("und die Meldung sagt, was noch unbekannt ist",
                      "bekanntem Item" in _z18["status"]["text"]
                      and "unbekannt" in _z18["status"]["text"])
                # Es gibt kein „fremd" mehr: der Treffer traegt nur Name und
                # Farbe. Ein drittes Feld, das immer False war, ist weg.
                check("der Treffer traegt kein totes foreign-Feld",
                      "foreign" not in _green18[0]["match"])

                # --- Ein neuer Scan faengt leer an, erkannte tauchen auf ---
                # Vorher standen im Inspektor eines frischen Scans alle Slots
                # und alle Items des GESAMTEN Bestands - die eines anderen
                # Spiels also mit. Slots sind Bildschirm-Koordinaten und
                # gehoeren immer genau einem Spiel; Items koennen geteilt sein,
                # und ein Item ein zweites Mal zu lernen ist genau das, was man
                # vermeiden will. Deshalb: dabei ODER gerade erkannt.
                _recog18 = [i for i in _z18["items"] if i["detected"]]
                check("ein erkanntes Item ist als solches markiert",
                      len(_recog18) >= 1)
                check("und es ist genau das, was in einem Slot steht",
                      {i["name"] for i in _recog18}
                      == {s["match"]["name"] for s in _z18["slots"]
                          if s["match"] and s["match"]["name"]})
                # Ein Item, das nirgends erkannt wird, traegt das Merkmal nicht -
                # sonst waere die Liste wieder der ganze Bestand.
                _b18.items["Nie gesehen"] = _ITEM8(name="Nie gesehen")
                _z18 = _b18.scan_data()
                check("ein nirgends erkanntes Item traegt das Merkmal nicht",
                      [i for i in _z18["items"]
                       if i["name"] == "Nie gesehen"][0]["detected"] is False)
                _b18.items.pop("Nie gesehen", None)
                _z18 = _b18.scan_data()

                check("ein Item des Scans braucht keinen Mitgliedschaftsschalter",
                      all("foreign" not in s["match"] for s in _green18))
                _b18.slots.pop("Draussen", None)
                _b18.items.clear()
                _b18.items.update(_items_before18)
            else:
                print("  ----  Slots finden uebersprungen (OpenCV fehlt)")
            # ESC raeumt einen halb gesetzten Suchbereich weg - sonst haengt er
            # an einem Bild, das es gleich nicht mehr gibt.
            _b18.scan_mode_set({"mode": _MF18})
            _b18.scan_click({"x": 20, "y": 20})
            _b18.scan_click({"x": 280, "y": 200})
            _z18 = _b18.scan_cancel()
            check("ESC verwirft den Suchbereich",
                  _z18["search_area"] is None and _z18["mode"] == _MW18)

            # --- Der Rueckweg ist die markierte Kachel selbst ---
            # Ein Modus, in den man nur hinein kommt, ist eine Falltuer: hinein
            # mit einem Klick, heraus nur mit einer Taste, die man kennen muss.
            # Dieselbe Regel wie bei der ELSE-Kachel im Sequenz-Editor.
            _z18 = _b18.scan_mode_set({"mode": _MB18})
            check("eine Kachel schaltet ihren Modus ein", _z18["mode"] == _MB18)
            check("und sagt, wie man wieder herauskommt",
                  "zurück" in _z18["status"]["text"])
            _z18 = _b18.scan_mode_set({"mode": _MB18})
            check("nochmal dieselbe Kachel fuehrt zurueck ins Auswaehlen",
                  _z18["mode"] == _MW18)
            # Auch eine halb gesetzte Ecke geht dabei weg - sie gehoert zu einer
            # Absicht, die man gerade aufgegeben hat.
            _b18.scan_mode_set({"mode": _MB18})
            _b18.scan_click({"x": 40, "y": 40})
            _z18 = _b18.scan_mode_set({"mode": _MB18})
            check("und nimmt die halb gesetzte Ecke mit",
                  _z18["corner"] is None and _z18["mode"] == _MW18)
            _z18 = _b18.scan_mode_set({"mode": _MW18})
            check("Auswaehlen schaltet sich nicht selbst ab", _z18["mode"] == _MW18)
            # Zustand von vorher zurueck: die naechsten Pruefungen arbeiten
            # weiter auf "Slot 1" und dem gestellten Bild.
            _b18.slots.clear()
            _b18.slots.update(_slots_before18)
            _b18.scans.pop("Weg", None)
            _b18.scans["Basis"] = _ISC8(
                name="Basis", slots=list(_b18.slots.values()),
                items=list(_b18.items.values()), owner_sequence="S")
            _b18.open_scan = "Basis"
            _b18._scan_working_set("Basis")
            _b18.scan_select({"kind": "slot", "name": "Slot 1"})
            _b18._photo = _image18
            _b18._display_image(0, 0, 1.0)

            # --- Der Bereich: nicht immer Vollbild ---
            # Wer dasselbe Spiel dreimal offen hat, arbeitet sonst auf einem
            # Bild, in dem drei Viertel stoeren.
            _z18 = _b18.scan_data()
            check("ohne Angabe ist es Vollbild", _z18["area"] is None)
            _b18.scan_mode_set({"mode": _MB18})
            _b18.scan_click({"x": 80, "y": 80})
            _z18 = _b18.scan_click({"x": 280, "y": 240})
            check("zwei Ecken schneiden das Bild zu",
                  _z18["area"] == [80, 80, 280, 240])
            check("und die Flaeche hat genau diese Groesse",
                  (_z18["photo"]["width"], _z18["photo"]["height"]) == (200, 160))
            check("ihr Ursprung ist die linke obere Ecke",
                  (_z18["photo"]["left"], _z18["photo"]["top"]) == (80, 80))
            # Zugeschnitten, nicht neu geholt: gemessen wird weiter im Original,
            # und die Farbe an einer Stelle muss dieselbe bleiben.
            _b18.scan_select({"kind": "slot", "name": "Slot 1"})
            _b18.scan_mode_set({"mode": _MM18})
            _z18 = _b18.scan_click({"x": 130, "y": 130})
            check("im Ausschnitt wird an derselben Stelle dasselbe gemessen",
                  _b18._photo_color(130, 130) == (200, 60, 60))

            # Der Bereich gilt fuer die naechste Aufnahme - sonst waere er ein
            # einmaliger Zuschnitt und man muesste ihn jedes Mal neu ziehen.
            _z18 = _b18.scan_screenshot()
            check("die naechste Aufnahme nimmt genau ihn",
                  _z18["area"] == [80, 80, 280, 240]
                  and _z18["photo"]["width"] == 200)

            # Ein Slot ausserhalb wird gemeldet, nicht verschwiegen: er steht
            # weiter in der Liste, ist aber im Bild nicht zu sehen.
            check("der gewählte Bereich bleibt nach der Aufnahme erhalten",
                  _z18["area"] == [80, 80, 280, 240])

            # **Waehlen nimmt nicht auf.** Das war die verwirrendste Stelle des
            # Reiters: wer ein Fenster aus der Liste waehlte, hatte ploetzlich
            # ein Bild, ohne etwas ausgeloest zu haben - und der Knopf daneben
            # schien danach nichts mehr zu tun (er holte dasselbe Bild noch
            # einmal, und zwei gleiche Bilder sehen gleich aus).
            _old18 = _b18.scan_data()["photo"]["stamp"]
            _z18 = _b18.scan_area_set({"area": [100, 100, 300, 300]})
            check("ein Bereich laesst sich auch direkt setzen",
                  _z18["area"] == [100, 100, 300, 300])
            # Das alte Bild steht unveraendert da: 200x160 vom Zuschnitt vorhin,
            # nicht 200x200 vom gerade gewaehlten Bereich.
            check("aber die Wahl nimmt NICHT gleich auf",
                  _z18["photo"]["stamp"] == _old18
                  and (_z18["photo"]["width"], _z18["photo"]["height"]) == (200, 160))
            check("sie sagt stattdessen, was als naechstes kommt",
                  "aufnehmen" in _z18["status"]["text"])
            _z18 = _b18.scan_screenshot()
            check("erst der Knopf holt das Bild",
                  (_z18["photo"]["width"], _z18["photo"]["height"]) == (200, 200))
            # Und man SIEHT, dass aufgenommen wurde: zwei Aufnahmen desselben
            # Spielstands sehen gleich aus, also muss die Meldung sich unter-
            # scheiden. Sonst wirkt der Knopf kaputt.
            check("die Aufnahme sagt, wann sie gemacht wurde",
                  "aufgenommen um" in _z18["status"]["text"])

            _z18 = _b18.scan_area_set()
            check("und ohne Angabe geht es zurueck auf Vollbild",
                  _z18["area"] is None)
            check("auch das erst nach dem Aufnehmen",
                  _b18.scan_screenshot()["photo"]["width"] == 400)
            _z18 = _b18.scan_area_set({"area": [10, 10, 12, 12]})
            check("ein Bereich von zwei Pixeln gilt nicht als Bereich",
                  _z18["area"] is None)

            # Die Fensterliste ist der Weg fuer "dasselbe Programm dreimal
            # offen": unterscheidbar sind sie nur an der Lage.
            check("die Fensterliste ist eine Liste",
                  isinstance(_b18.scan_windows(), list))
        finally:
            _img18.take_screenshot = _real_shot18
            _win18.get_virtual_origin = _real_org18


    # Neuer Vertrag: der geöffnete Scan IST der vollständige Bestand. Ein
    # weiterer Scan beginnt leer; es gibt weder Mitgliedschaft noch globale
    # slots.json/items.json, die beide wieder zusammenmischen könnten.
    _b18.scans.clear()
    _b18.open_scan = ""
    _b18.scan_new({"name": "Lokal"})
    _b18.slots["Slot 1"] = _SLOT8(
        name="Slot 1", id=1, scan_region=(0, 0, 20, 20), click_pos=(10, 10))
    _b18.items["Item 1"] = _ITEM8(name="Item 1")
    _b18._sync_objects()
    check("ein Scan besitzt seinen vollständigen Slot-Bestand",
          [s.name for s in _b18.scans["Lokal"].slots] == ["Slot 1"])
    check("ein Scan besitzt seinen vollständigen Item-Bestand",
          [i.name for i in _b18.scans["Lokal"].items] == ["Item 1"])

    _b18.scan_new({"name": "Andere"})
    check("ein anderer Scan beginnt unabhängig und leer",
          _b18.slots == {} and _b18.items == {})
    _b18.scan_open({"name": "Lokal"})
    check("beim Zurückwechseln kommt genau dessen Bestand wieder",
          sorted(_b18.slots) == ["Slot 1"] and sorted(_b18.items) == ["Item 1"])

    _z_owner18 = _b18.scan_save()
    check("Scan-Bestand wird unter seiner Sequenz gespeichert",
          _z_owner18["status"]["kind"] == "ok"
          and Path("sequences/s/item_scans/lokal.json").exists())
    check("keine globalen Slot-/Item-Dateien entstehen",
          not Path("slots/slots.json").exists()
          and not Path("items/items.json").exists())
finally:
    _os.chdir(_cwd18)

# --- Jeder Modus hat eine Kachel in der Oberflaeche ---
# Ein Modus ohne Knopf ist ein Modus, den niemand erreicht; ein Knopf ohne Modus
# meldet "Unbekannter Modus". Beide Seiten messen, nicht eine abschreiben.
_html18 = studio_web_source()
_block18 = _html18[_html18.index("const SCAN_MODES = ["):]
_block18 = _block18[:_block18.index("];")]
_tiles18 = _re13.findall(r'key:\s*"(\w+)"', _block18)
check("jeder Modus der Bruecke hat eine Kachel", sorted(_tiles18) == sorted(_MODI18))
# Zug um Zug, nicht als Menge: **die Reihenfolge ist die Rangfolge.** „Slots
# finden" steht direkt hinter „Auswaehlen", weil es das ist, was man ZUERST
# macht - das Automatische ist der Normalfall, das Aufziehen von Hand der
# Ausweichweg. Als vorletzte Kachel stand es da, wo man den Notnagel sucht.
check("und die Kacheln stehen in der Reihenfolge von MODI",
      _tiles18 == list(_MODI18))
check("Slots finden steht gleich hinter Auswaehlen",
      _tiles18[:2] == [_MW18, _MF18])
_keys18 = _re13.findall(r'shortcut:\s*"(\w)"', _block18)
check("und jede Kachel eine eigene Taste",
      len(_keys18) == len(_tiles18) == len(set(_keys18)))

# --- Die verbleibenden zusammenklappbaren Abschnitte haengen zusammen ---
# Kopf (`data-collapse`), Rahmen (`id="sec-…"`) und Zustand (`collapsed`) muessen
# denselben Schluessel tragen. Ein Tippfehler in einem davon ist kein Fehler,
# den man sieht: der Abschnitt laesst sich dann einfach nicht mehr zuklappen,
# oder er bleibt zu und der Kopf reagiert nicht. Genau die Sorte stiller
# Defekt, gegen die hier sonst auch gemessen wird.
_collapse18 = sorted(set(_re13.findall(r'data-collapse="(\w+)"', _html18)))
check("es gibt ueberhaupt Klapp-Koepfe", len(_collapse18) >= 1)
check("jeder Kopf sitzt in einem Abschnitt mit passender id",
      all(f'id="sec-{_k18}"' in _html18 for _k18 in _collapse18))
_state18 = _re13.search(r'let collapsed = \{([^}]*)\}', _html18)
check("und jeder hat einen Zustand in collapsed",
      _state18 is not None
      and sorted(_re13.findall(r'(\w+):', _state18.group(1))) == _collapse18)
# Gegenrichtung: ein Abschnitt, der als `collapsible` ausgezeichnet ist, aber keinen
# Rumpf hat, klappt zwar zu - nur bleibt dann alles stehen.
check("jeder klappbare Abschnitt hat auch einen Rumpf",
      _html18.count('class="section collapsible"') == _html18.count('class="collapse-body'))

# Die Hauptaufgaben sind kein zweiter Satz Klapp-Panels mehr. Sie bilden
# einen eigenen Assistenten: genau vier feste Karten, von denen jede ueber ihren
# Kopf erneut erreichbar bleibt. So verschwindet die Aufnahmequelle nicht,
# sobald bereits ein Bild vorhanden ist.
_wizard18 = sorted(set(_re13.findall(r'data-scan-step="(\d+)"', _html18)))
check("der Scan-Assistent hat genau vier erreichbare Schritte",
      _wizard18 == ["1", "2", "3", "4"])
check("jeder Assistent-Schritt hat einen Inhalt",
      all(f'id="scan-step-{_n18}-body"' in _html18 for _n18 in _wizard18))
check("die Fensterliste hat einen sichtbaren Aktualisieren-Knopf",
      'id="scan-window-capture"' in _html18
      and '$("scan-window-capture").addEventListener("click", scanMaintainWindows)' in _html18)
check("der Quellenstand wird nicht neben dem Vollbild-Knopf eingequetscht",
      'class="scan-source-info"' in _html18
      and '.scan-source-state{display:flex;flex-direction:column' in _html18
      and 'id="scan-source-name"' in _html18)
check("die Slot-Suche nimmt Ecken in der mittleren Buehne an",
      'function scanSearchPositionFromStage(e)' in _html18
      and 'if (!scanSearching() || surface.contains(e.target)) return null;' in _html18
      and 'stage.addEventListener("click"' in _html18)
# Nachziehen sucht mit derselben Geste — eine Ecke neben dem Bild muss dort
# genauso ankommen wie beim Finden.
check("Finden und Nachziehen gelten beide als Suche",
      'return !!SC && (SC.mode === "find" || SC.mode === "regrid");' in _html18)
check("und begrenzt sie auf die vorhandenen Bildpixel",
      'bx = Math.max(0, Math.min(SC.photo.width, bx));' in _html18
      and 'by = Math.max(0, Math.min(SC.photo.height, by));' in _html18)
check("Aufnahmequelle und Bildwerkzeuge bleiben bis zum Scan gesperrt",
      "function scanConfigOpen()" in _html18
      and "next.disabled = !SC.pillow || !ready" in _html18
      and "choice.disabled = !ready" in _html18
      and '"Neuen Scan anlegen"' in _html18)
check("jeder Screenshot nennt der Bruecke seine Scan-Art",
      'callScan("scan_screenshot", {kind: scanKind})' in _html18)


# ============================================================================
section("Die Item-Maske: vier Angaben in der Liste statt eines Ein-Aus-Knopfs")

# **Ein Haken war zu wenig.** Die Liste konnte nur „gehoert dazu / gehoert nicht
# dazu"; Name, Kategorie und Prioritaet kosteten je einen Klick in die Liste,
# einen Blick nach rechts und einen Weg zurueck — bei sechzig Items sechzig Mal.
_card18 = _html18[_html18.index("function scanItemCard("):]
_card18 = _card18[:_card18.index("\n/** Die Zustandszeile einer Item-Maske")]
for _field18, _was18 in (('cardName("item"', "Name"), ('setter("category"', "Kategorie"),
                        ('setter("priority"', "Prioritaet")):
    check(f"die Maske setzt {_was18}", _field18 in _card18)

# Und dieselbe Sache steht NICHT zweimal da. Der Inspektor als eigener Ort ist
# ganz entfallen: es gibt keine zweite Spalte mehr, in der ein Item stehen
# koennte — die rechte Spalte IST die Liste.
check("es gibt keinen zweiten Bauplan fuer ein Item",
      "function scanInspItem(" not in _html18)

# **Alle drei Listen stehen rechts, als Masken — Reiter, Filter und Eintraege
# zusammen.** Vorher standen Reiter und Filter links und nur die Item-Masken
# rechts: beim Umschalten schrumpfte links ein Abschnitt zusammen, waehrend
# rechts etwas erschien, und ein Hinweistext musste erklaeren, wohin der Inhalt
# verschwunden ist. Jetzt wandert der Block als Ganzes, und die linke Spalte
# steht still.
check("es gibt eine Regel, wo die Masken stehen",
      "function scanCardsRight()" in _html18)
check("und sie gilt fuer alle Item-Listen",
      'function scanCardsRight() {\n  return scanKind === "item";' in _html18)
check("Reiter, Filter und Liste baut EINE Funktion",
      "function scanListBlock(tabs, filter, target)" in _html18)
# Und der zweite Listen-Block in der linken Spalte ist ersatzlos weg — samt
# der Funktion, die je Reiter entschied, welcher der beiden ihn fuellt.
check("und links bleibt gar nichts mehr stehen",
      'id="ab-listen"' not in _html18
      and "scanListeZeichnen" not in _html18)
check("der Hinweis, wohin der Inhalt umgezogen ist, entfaellt damit",
      "Die Item-Masken stehen rechts" not in _html18
      and "only-reiter" not in _html18)

# Beide Item-Darstellungen bestehen optisch aus dem, was wirklich da ist. Die
# Lernvorschau setzt den Status ueber Bild und Felder; nach der Uebernahme gibt
# es keine leere ehemalige Haken-Spalte mehr.
check("die Lernvorschau ist als symmetrisches Raster gebaut",
      'grid-template-areas:". status status" "check image fields"' in _html18
      and 'class: "small mono scan-review-status"' in _html18
      and 'class: "scan-review-image"' in _html18
      and ".scan-review-image{grid-area:image;width:64px;height:64px" in _html18)
check("gelernte Items haben nur Bild und Felder als Spalten",
      'card.classList.add("scan-item-card")' in _html18
      and ".scan-card.scan-item-card{grid-template-columns:34px 56px minmax(0,1fr)}"
          in _html18)
check("ein zweiter Klick klappt ein geoeffnetes Item wieder zu",
      'if (selected && kind === "item")' in _html18
      and 'callScan("scan_select", {kind: "item", name: ""})' in _html18)
check("Bedienelemente klappen das Item beim Bearbeiten nicht zu",
      'e.target.closest("input, label, button, select, summary, details")' in _html18)

# **Dieselbe Bauform fuer Scans, Slots und Items.** Sie unterscheiden sich in
# dem, was drinsteht — nicht darin, wie man sie anfasst. Vorher war ein Slot
# eine Knopfzeile mit vier Zahlenfeldern in einer anderen Spalte, ein Item eine
# Maske; dieselbe Frage („wie benenne ich das um") hatte zwei Antworten.
check("Slots werden als Maske gebaut", "function scanSlotCard(" in _html18)
check("Scans werden als Maske gebaut", "function scanScanCard(" in _html18)
check("der gefuehrte Bereich hat ein klar beschriftetes Scan-Namensfeld",
      'id="scan-name"' in _html18
      and 'callScan("scan_set", {name: SC.open, field: "name"' in _html18
      and 'nameField.closest("label").hidden = !open;' in _html18)
_bauform18 = [_n18 for _n18 in ("scanItemCard", "scanSlotCard", "scanScanCard")
              if "buildCard(" not in _html18[_html18.index(f"function {_n18}("):
                                              _html18.index(f"function {_n18}(") + 3000]]
check(f"und alle drei ueber dieselbe Bauform ({_bauform18 or 'alle'})", not _bauform18)
# Der Fokus-Anker haengt an der id; ohne sie zaehlt `rememberFocus()` die
# Position ueber die ganze Spalte (s. u.).
check("die Bauform vergibt die id", 'id: cardId(kind, name)' in _html18)

# **Die alte Zeilen-Darstellung ist weg, nicht danebengestellt.** Zwei
# Darstellungen fuer dieselbe Liste waeren zwei Stellen, an denen ein Feld
# fehlen kann.
check("es gibt keine Slot-Zeile mehr neben der Slot-Maske",
      'class: "scan-row"' not in _html18[_html18.index("function scanListSlots("):
                                           _html18.index("function scanListItems(")])
check("Slots werden nach ihrer stabilen ID geordnet",
      "Number(a.id) > 0 ? Number(a.id)" in _html18
      and "(a.nummer || 0) - (b.nummer || 0)" not in _html18)
check("ID-Kachel und Vorschaubild haben feste einheitliche Breiten",
      ".scan-badge{width:34px;min-width:34px}" in _html18
      and "grid-template-columns:34px 56px minmax(0,1fr)" in _html18
      and ".scan-card > .mini,.scan-card > .dot{width:56px;height:56px" in _html18)

# **Die Haken-Listen im Scan-Inspektor sind ersatzlos entfallen.** Sie waren der
# DRITTE Weg zur selben Frage: der Haken in jeder Maske sagt „gehoert zu diesem
# Scan", die Filterzeile kann „alle dazu/raus" — eine dritte Liste daneben ist
# eine Stelle mehr, an der eine Korrektur vorbeigeht.
check("keine dritte Liste fuer die Mitgliedschaft",
      "hakenListe(" not in _html18 and "hakenZeile(" not in _html18)
check("die Maske braucht keinen Mitgliedschaftshaken mehr",
      "function maskeHaken(art, name, dabei, badge)" not in _html18)
# Die Regel „gehoert dazu ODER wird gerade gesehen" stand in `hakenListe` — sie
# muss den Umzug ueberlebt haben, sonst verschwindet genau die Auskunft, fuer
# die es das Merkmal gibt: das Item kennt ein anderes Spiel schon, lerne es
# nicht ein zweites Mal.
check("Items kommen vollständig aus dem geöffneten Scan",
      "e.dabei || e.erkannt" not in _html18)
# **Was man GERADE abhakt, bleibt stehen.** Der Filter zeigt die Mitglieder —
# nimmt man dort einen Haken weg, faellt der Eintrag aus seiner eigenen
# Bedingung und verschwindet im selben Moment. Ein Verklicker war damit nicht
# zurueckzunehmen: das Ding, das man wieder anhaken will, ist weg.
check("es gibt keinen Merker für eine entfernte Mitgliedschaft",
      "scanZuletztAbgewaehlt" not in _html18)
check("es gibt keinen Mitgliedschaftsruf",
      "scanAbwahlMerken(art, name, dabei);" not in _html18)
# Und es wird wieder vergessen, sobald der Zusammenhang wechselt — sonst
# waechst die Liste ueber eine Sitzung hinweg zu genau dem Bestand an, den der
# Filter fernhalten soll.
check("beim Wechsel ist kein Mitgliedschaftszustand aufzuräumen",
      "scanAbwahlVergessen" not in _html18)
# Sichtbar bleiben heisst nicht: aussehen wie ein Mitglied.
check("kein scanfremder Eintrag wird blass dargestellt",
      "maske.classList.add(\"nicht-dabei\")" not in _html18
      and ".scan-card.nicht-dabei{opacity:" not in _html18)

# **Die Einstellungen des gewaehlten Items stehen IN seiner Maske.** Zwei
# Bauplaene dafuer waeren zwei Stellen, an denen ein Feld fehlen kann — es gibt
# genau eine Funktion, und beide Wege rufen sie.
check("Vorlage, Marker und Konfidenz baut EINE Funktion",
      _html18.count("function scanItemDetails(") == 1)
check("die Maske klappt sie beim Gewaehlten auf",
      "(boxEl) => scanItemDetails(boxEl, i)" in _html18)
# Dasselbe fuer Slot und Scan: EIN Detailteil je Art, gerufen aus der Bauform.
for _kind18, _build18 in (("scanSlotDetails", "s"), ("scanScanDetails", "c")):
    check(f"{_kind18} gibt es genau einmal",
          _html18.count(f"function {_kind18}(") == 1)
    check(f"und die Maske klappt {_kind18} auf",
          f"(boxEl) => {_kind18}(boxEl, {_build18})" in _html18)

# **Waehlen ist der Normalfall, tippen die Ausnahme.** Ein freies Textfeld
# allein macht aus „Helme" und „helme" zwei Kategorien - und Items derselben
# Kategorie konkurrieren miteinander, eine vertippte trennt ein Item still von
# seiner Gruppe. Eine `<datalist>` daneben war ein Angebot, das man kennen
# musste; sechzig Masken haetten sich ausserdem eine id teilen muessen.
check("die Maske waehlt die Kategorie ueber das gemeinsame Bedienelement",
      "categoryChooser(i.category" in _card18)
check("und baut kein eigenes Textfeld mehr dafuer",
      "list: listenId" not in _html18 and "kategorienListe(" not in _html18)

# **Der Tipp-Modus muss den Neuaufbau ueberleben.** Die Ansicht wird nach jeder
# Bruecken-Antwort neu gebaut, und der Entwurf speichert 900 ms nach der letzten
# Aenderung von selbst: wer „+ neue Kategorie" waehlt und anfaengt zu tippen,
# saehe sein Feld sonst mitten im Wort wieder zur Auswahlliste werden. Dieselbe
# Mechanik wie bei `openHelps` und `collapsed`.
check("es gibt einen Merker fuer offene Tipp-Felder",
      "const categoryFree = new Set()" in _html18)
check("und jede Stelle bringt ihren Schluessel mit",
      _html18.count("key:") >= 3)
check("ein uebernommener Name beendet das Tippen",
      "if (key && v) categoryFree.delete(key);" in _html18)

# Dieselbe Rueckweg-Regel wie ueberall: hinein mit einem Klick, heraus auch.
check("ESC fuehrt aus dem Tippen zurueck in die Liste",
      'ev.key === "Escape" && values().length' in _html18)

# **Derselbe Befehl heisst ueberall gleich.** Er stand im Assistenten als
# „Erkennung testen" und im Inspektor als „Items erkennen" — zwei Namen fuer
# einen Knopf, und man probiert beide aus, weil man annimmt, sie taeten
# Verschiedenes.
_det18 = _re13.findall(r'>(Items erkennen|Erkennung testen)<', _html18)
_det18 += _re13.findall(r'\}, "(Items erkennen|Erkennung testen)"\)', _html18)
check("beide Knoepfe fuer scan_recognize heissen gleich",
      len(_det18) >= 2 and set(_det18) == {"Items erkennen"})

# **Mit offenem Scan sind die Items die Arbeit, nicht sein Name.** Wer einen
# Scan lud, landete auf der Scan-Liste und sah den Namen, den er gerade
# angeklickt hatte, ein zweites Mal.
check("die Listen-Vorgabe haengt am offenen Scan",
      'return SC && SC.open ? "items" : "scans";' in _html18)
check("und eine eigene Entscheidung ueberstimmt sie",
      "if (scanList) return scanList;" in _html18)
check("das Oeffnen eines Scans setzt sie zurueck",
      "scanList = scanTabAfterOpen;" in _html18)
# **Mit einer Ausnahme, und die ist der Grund fuer die Variable.** Wer einen
# Scan aus der Scan-Liste heraus oeffnet, arbeitet an Scans — springt der
# Reiter dann auf „Items", verschwindet genau die Maske, die sich soeben mit
# seinen Einstellungen aufgeklappt hat. Und damit war er nicht mehr zu
# loeschen: der Knopf stand in einer Spalte, die man mit dem Klick verliess.
check("aus der Scan-Liste heraus bleibt er stehen",
      'scanTabAfterOpen = "scans";' in _html18)
check("und der Wunsch gilt genau einmal",
      "scanTabAfterOpen = null;" in _html18)
check("der Loesch-Knopf liegt im Detailteil des Scans",
      '"scan_delete"' in _html18[_html18.index("function scanScanDetails("):
                                   _html18.index("function scanScanDetails(") + 3000])
_scan_details18 = _html18[_html18.index("function scanScanDetails("):
                          _html18.index("function scanScanDetails(") + 3000]
check("der Loesch-Knopf nennt den Scan seiner sichtbaren Maske",
      'callScan("scan_delete", {name: c.name})' in _scan_details18)


# ============================================================================
section("Einen Item-Scan direkt aus seiner Maske löschen")

_sandboxL18 = tempfile.mkdtemp(prefix="studioscanloeschen_")
_cwdL18 = _os.getcwd()
_os.chdir(_sandboxL18)
try:
    Path("sequences/s").mkdir(parents=True)
    _bL18 = _SB8(_SEQ8(name="S"), Path("sequences/s/sequence.json"), "sequences")
    _bL18.scan_new({"name": "Erster"})
    _bL18.scan_new({"name": "Zweiter"})
    # Genau der Fehler aus der Ansicht: Der zweite Scan ist offen, aber der
    # allgemeine Auswahlzustand zeigt nicht mehr auf einen Scan. Der Knopf der
    # ersten Maske muss trotzdem genau den ersten löschen.
    _bL18.scan_kind, _bL18.scan_name = "item", ""
    _zL18 = _bL18.scan_delete({"name": "Erster"})
    check("der mitgeschickte Maskenname entscheidet, was gelöscht wird",
          "Erster" not in _bL18.scans and "Zweiter" in _bL18.scans
          and "Erster" in _zL18["status"]["text"])
finally:
    _os.chdir(_cwdL18)
    shutil.rmtree(_sandboxL18, ignore_errors=True)


# ============================================================================
section("Die Slot-ID ist stabil — die Stelle im Scan ist es nicht")

# **Zwei verschiedene Zahlen, zwei verschiedene Fragen.** Die Stelle im Lauf
# beantwortet „wann ist dieser aktive Slot dran". Die stabile ID bezeichnet
# dagegen auch einen ausgeschalteten Slot weiter. `ItemSlot` traegt
# deshalb jetzt eine eigene, stabile `id` — anders als beim Namen keine
# Referenz (der bleibt der Schluessel in slot_names), nur eine Kachel, die sich
# nicht mit der Mitgliedschaft mitbewegt.
import dataclasses as _dcN
check("ein Slot traegt jetzt eine eigene stabile ID",
      "id" in {f.name for f in _dcN.fields(_SLOT8)})

_sandboxN = tempfile.mkdtemp(prefix="studionummer_")
_cwdN = _os.getcwd()
_os.chdir(_sandboxN)
try:
    Path("sequences/s").mkdir(parents=True)
    _bN = _SB8(_SEQ8(name="S"), Path("sequences/s/sequence.json"), "sequences")
    _bN.scan_data()
    _bN.scan_new({"name": "Inv"})
    # Ueber den echten Weg anlegen (zwei Klicks), damit jeder Slot seine ID aus
    # `_next_slot_id()` bekommt — genau wie im Studio.
    for _i in range(3):
        _bN.scan_mode_set({"mode": "slot"})
        _bN.scan_click({"x": _i * 100, "y": 0})
        _bN.scan_click({"x": _i * 100 + 60, "y": 60})
    _namesN = [s.name for s in _bN.slots.values()]
    _slotsN = {s["name"]: s for s in _bN.scan_data()["slots"]}

    check("jeder Slot des Scans kennt seine Stelle",
          [_slotsN[n]["number"] for n in _namesN] == [1, 2, 3])
    check("und wieviele es insgesamt sind", _slotsN[_namesN[1]]["total"] == 3)
    check("und je eine eigene ID, keine doppelt",
          len({_slotsN[n]["id"] for n in _namesN}) == 3)

    # **Die Stelle im Scan und die Stelle im LAUF gehen auseinander**, sobald
    # „Slots rückwärts" an ist.
    check("vorwaerts sind beide gleich", _slotsN[_namesN[0]]["run_index"] == 1)
    _bN.scan_set({"name": "Inv", "field": "reverse", "value": True})
    _slotsN = {s["name"]: s for s in _bN.scan_data()["slots"]}
    check("rueckwaerts dreht sich die Lauf-Stelle um",
          [_slotsN[n]["run_index"] for n in _namesN] == [3, 2, 1])
    check("die Stelle im Scan bleibt dieselbe",
          [_slotsN[n]["number"] for n in _namesN] == [1, 2, 3])

    _zN = _bN.scan_slot_set({"name": _namesN[1], "field": "active", "value": False})
    _slotsN = {s["name"]: s for s in _zN["slots"]}
    check("ein Slot lässt sich ausschalten, ohne seine Daten zu löschen",
          _slotsN[_namesN[1]]["active"] is False
          and _namesN[1] in _bN.slots and len(_bN.scans["Inv"].slots) == 3)
    check("nur aktive Slots bekommen eine laufende Nummer",
          [_slotsN[n]["number"] for n in _namesN] == [1, None, 2])
    _bN.scan_slot_set({"name": _namesN[1], "field": "active", "value": True})
    _slotsN = {s["name"]: s for s in _bN.scan_data()["slots"]}
    check("und derselbe Schalter schaltet ihn wieder ein",
          _slotsN[_namesN[1]]["active"] is True
          and [_slotsN[n]["number"] for n in _namesN] == [1, 2, 3])

    # Die ID übersteht echte Bearbeitung; eine Mitgliedschaft gibt es nicht mehr.
    _idN = _slotsN[_namesN[1]]["id"]
    _bN.scan_slot_set({"name": _namesN[1], "field": "name", "value": "Mitte"})
    _slotsN = {s["name"]: s for s in _bN.scan_data()["slots"]}
    check("die ID bleibt beim Umbenennen gleich", _slotsN["Mitte"]["id"] == _idN)
    check("die Stelle im Scan bleibt beim Umbenennen gleich",
          _slotsN["Mitte"]["number"] == 2)

    # Ein weiterer Slot gehört automatisch demselben Scan und bekommt beides.
    _bN.slots["Weiter"] = _SLOT8(name="Weiter", scan_region=(0, 0, 10, 10),
                                 click_pos=(5, 5), id=_bN._next_slot_id())
    _bN._sync_objects()
    _slotsN = {s["name"]: s for s in _bN.scan_data()["slots"]}
    check("ein neuer Slot hat sofort eine Stelle", _slotsN["Weiter"]["number"] == 4)
    check("und eine stabile ID", _slotsN["Weiter"]["id"] > 0)
    _slot_cardN = _html18[_html18.index("function scanSlotCard("):
                            _html18.index("function scanSlotState(")]
    check("jede Slot-Kachel baut einen echten Ein-Aus-Schalter",
          'type: "checkbox"' in _slot_cardN
          and 'setter("active", box.checked)' in _slot_cardN
          and '"aria-label": s.name + " ein- oder ausschalten"' in _slot_cardN)
    check("der nutzlose Daneben-Knopf ist vollständig entfernt",
          "scan_slot_doppeln" not in _html18)

    _itemN = _ITEM8(name="Parkbar", marker_colors=[(1, 2, 3)])
    _bN.items[_itemN.name] = _itemN
    _bN._sync_objects()
    _zN = _bN.scan_item_set({"name": "Parkbar", "field": "active", "value": False})
    _itemsN = {i["name"]: i for i in _zN["items"]}
    check("ein Item lässt sich ausschalten, ohne seine Daten zu löschen",
          _itemsN["Parkbar"]["active"] is False
          and "Parkbar" in _bN.items and len(_bN.scans["Inv"].items) == 1)
    _bN.scan_item_set({"name": "Parkbar", "field": "active", "value": True})
    check("und dasselbe Item lässt sich wieder einschalten",
          _bN.items["Parkbar"].enabled is True)
    _item_cardN = _html18[_html18.index("function scanItemCard("):
                            _html18.index("function scanItemState(")]
    check("jede Item-Kachel baut einen echten Ein-Aus-Schalter",
          'type: "checkbox"' in _item_cardN
          and 'setter("active", box.checked)' in _item_cardN
          and '"aria-label": i.name + " ein- oder ausschalten"' in _item_cardN)
    _bN.scan_toggle_all({"kind": "slot", "active": False})
    check("Alle aus schaltet wirklich jeden Slot aus",
          not any(s.enabled for s in _bN.slots.values()))
    _bN.scan_toggle_all({"kind": "slot", "active": True})
    check("Alle ein schaltet wirklich jeden Slot ein",
          all(s.enabled for s in _bN.slots.values()))
    _bN.scan_toggle_all({"kind": "item", "active": False})
    check("Alle aus schaltet wirklich jedes Item aus",
          not any(i.enabled for i in _bN.items.values()))
    check("ausgeschaltete Items sind auch im Studio-Test keine Kandidaten",
          _bN._candidates() == [])
    check("und der Assistent nennt Items dann wieder als offenen Schritt",
          not next(s for s in _bN._steps() if s["nr"] == 3)["done"])
    _bN.scan_toggle_all({"kind": "item", "active": True})
    check("Alle ein schaltet wirklich jedes Item ein",
          all(i.enabled for i in _bN.items.values()))
    check("der wechselnde Sammelknopf steht direkt bei der Sortierung",
          'icon("sort"), "Sortieren"' in _html18
          and 'anyOn ? "Alle aus" : "Alle ein"' in _html18
          and 'const anyOn = entries.some((e) => !!e.active)' in _html18
          and '{kind: kind, active: !anyOn}' in _html18)
finally:
    _os.chdir(_cwdN)
    shutil.rmtree(_sandboxN, ignore_errors=True)


# ============================================================================
section("Altbestand ohne ID wird einmalig nachgezogen")

# **Kein Migrationsschritt — Backfill beim ersten Laden im Studio.** Eine alte
# `slots.json` kennt das Feld nicht; `_slot_from_dict` liest dann `id=0`. Damit
# die Anzeige nicht dauerhaft „#0" fuer den halben Bestand zeigt, vergibt
# `_slot_ids_assign()` beim ersten Laden frische IDs — in stabiler Reihenfolge
# (Name), sonst hinge die Zuteilung von der Dict-Reihenfolge der JSON-Datei ab.
_sandboxA = tempfile.mkdtemp(prefix="studioaltid_")
_cwdA = _os.getcwd()
_os.chdir(_sandboxA)
try:
    Path("sequences/s/item_scans").mkdir(parents=True)
    import json as _jsonA
    Path("sequences/s/item_scans/inv.json").write_text(_jsonA.dumps({
        "name": "Inv", "items": {}, "slots": {
            "Slot B": {"scan_region": [0, 0, 60, 60], "click_pos": [30, 30]},
            "Slot A": {"scan_region": [100, 0, 160, 60], "click_pos": [130, 30]},
        }}), encoding="utf-8")
    _bA = _SB8(_SEQ8(name="S"), Path("sequences/s/sequence.json"), "sequences")
    _zA = _bA.scan_data()
    _idsA = {s["name"]: s["id"] for s in _zA["slots"]}
    check("beide bekommen eine ID", all(_idsA.values()))
    check("keine doppelt", len(set(_idsA.values())) == 2)
    check("vergeben in Namens-Reihenfolge — nicht nach Dict-Zufall",
          _idsA["Slot A"] < _idsA["Slot B"])
    # Das ist ein Schreibzugriff wert: ohne ihn wuerde bei jedem Start neu
    # gewuerfelt, und die gerade zugesicherte Stabilitaet waere eine Luege.
    check("und der Stand gilt als ungespeichert, bis es geschrieben ist",
          _zA["dirty"] is True)

    # Zweiter Lauf auf derselben (jetzt im Speicher befindlichen) Bruecke:
    # kein erneutes Wuerfeln, dieselben IDs.
    _zA2 = _bA.scan_data()
    check("ein zweiter Aufruf vergibt nichts neu",
          {s["name"]: s["id"] for s in _zA2["slots"]} == _idsA)
finally:
    _os.chdir(_cwdA)
    shutil.rmtree(_sandboxA, ignore_errors=True)

# **Und zwar NATUERLICH sortiert, nicht Zeichen fuer Zeichen.** Ein reiner
# String-Vergleich stellt „Slot 10" zwischen „Slot 1" und „Slot 2" — bei
# sechzig durchnummerierten Slots bekam „Slot 2" dann die ID 12 und „Slot 3"
# die 23. Die IDs waren stabil und trotzdem unbrauchbar, weil sie in Spruengen
# dastanden.
_sandboxA2 = tempfile.mkdtemp(prefix="studioaltid2_")
_cwdA2 = _os.getcwd()
_os.chdir(_sandboxA2)
try:
    Path("sequences/s/item_scans").mkdir(parents=True)
    import json as _jsonA2
    _jsonA2_slots = {f"Slot {_i}": {"scan_region": [0, _i * 3, 60, _i * 3 + 60],
                                    "click_pos": [30, _i * 3 + 30]}
                     for _i in range(1, 21)}
    Path("sequences/s/item_scans/inv.json").write_text(
        _jsonA2.dumps({"name": "Inv", "items": {}, "slots": _jsonA2_slots}),
        encoding="utf-8")
    _bA2 = _SB8(_SEQ8(name="S"), Path("sequences/s/sequence.json"), "sequences")
    _idsA2 = {s["name"]: s["id"] for s in _bA2.scan_data()["slots"]}
    check("'Slot 2' bekommt die 2, nicht die 12",
          _idsA2["Slot 2"] == 2 and _idsA2["Slot 3"] == 3)
    check("und 'Slot 20' die 20", _idsA2["Slot 20"] == 20)
    check("lueckenlos von 1 bis 20",
          sorted(_idsA2.values()) == list(range(1, 21)))
finally:
    _os.chdir(_cwdA2)
    shutil.rmtree(_sandboxA2, ignore_errors=True)


# ============================================================================
section("Die Slot-Kachel zeigt die ID, nicht die (bewegliche) Stelle")

# **Sie steht UNTER dem Schalter, als eigene Kachel.** Vor dem Namensfeld nahm
# sie ihm die Breite, liess die Namen ohne Nummer an einer anderen Kante
# beginnen — und beim Bearbeiten schob sich das Feld darueber.
# Und zwar in DERSELBEN Kachel-Klasse wie ueberall sonst (`number`) — eine
# eigene daneben waere ein zweiter Bauplan fuer dasselbe Aussehen.
check("die Ansicht zeigt die ID als Kachel",
      '"#" + s.id' in _html18 and 'el("span", {class: "num",' in _html18)
# Die Stelle im Scan steht nur noch im TOOLTIP — sie ist die Zusatzauskunft,
# nicht mehr die angezeigte Zahl selbst.
check("die Stelle im Scan steht nur noch im Tooltip",
      '". von " + s.total' in _html18 and '"#" + s.number' not in _html18)
# Die Groesse ist ein gemessener WERT, kein Satz — also dieselbe Kachel.
check("und die Groesse daneben ebenso",
      'el("span", {class: "num"}, s.width + "×" + s.height)' in _html18)
# Beide auf einer Hoehe: der Schalter oben, die ID unten, und die Spalte
# so hoch wie die Zeile. Ohne `stretch` waere sie nur so hoch wie ihr Inhalt.
check("und beide auf einer Hoehe",
      "align-self:stretch;justify-content:space-between}" in _html18)
# Und die Vorschau daneben ist ein QUADRAT, das mit der Zeile waechst — nicht
# ein Rechteck, das nur in der Hoehe stretcht. `aspect-ratio:1` haelt die
# Breite an die (gestretchte) Hoehe gebunden; die Spalte braucht dafuer `auto`
# statt einer festen Breite, sonst gaebe es keinen Spielraum zum Mitwachsen.
check("die Vorschau ist ein Quadrat, kein Rechteck",
      ".scan-card > .mini,.scan-card > .dot{width:56px;height:56px"
      in _html18)
check("und die Spalten bleiben bei jeder Ziffernzahl gleich",
      "grid-template-columns:34px 56px minmax(0,1fr)" in _html18)

# Zwei Eigenschaften, die der Pin weiter oben nicht nennt: wohin der Altbestand
# faellt, und was bei gleicher Lage entscheidet. Slots ohne ID landen am ENDE —
# vorn stuende der ungepflegte Rest ueber allem anderen.
_sort18 = _html18[_html18.index("function scanListSlots("):]
_sort18 = _sort18[:_sort18.index("\nfunction ", 10)]
check("Slots ohne ID stehen hinten, nicht vorn",
      "Number.MAX_SAFE_INTEGER" in _sort18)
check("und bei gleicher Lage entscheidet der Name natuerlich sortiert",
      "byName(a.name, b.name)" in _sort18)


# ============================================================================
section("Alle Slots / alle Items dieses Scans loeschen")

# **Nicht dasselbe wie „alle raus".** Das nimmt nur aus der Mitgliedschaft
# heraus - die Slots/Items bleiben im Bestand. `scan_delete_all` loescht sie
# wirklich; einzeln durchklicken war bei fuenfzig Stueck der Grund, warum man
# diesen Knopf sucht.
_sandboxL = tempfile.mkdtemp(prefix="studioallelöschen_")
_cwdL = _os.getcwd()
_os.chdir(_sandboxL)
try:
    Path("sequences/s").mkdir(parents=True)
    _bL = _SB8(_SEQ8(name="S"), Path("sequences/s/sequence.json"), "sequences")
    _bL.scan_data()
    _bL.scan_new({"name": "Inv"})
    for _i in range(1, 4):
        _bL.slots[f"Slot {_i}"] = _SLOT8(
            name=f"Slot {_i}", scan_region=(_i * 70, 0, _i * 70 + 60, 60),
            click_pos=(_i * 70 + 30, 30), id=_i)
        _bL._add_to_scan("slot", f"Slot {_i}")
        _bL.items[f"Item {_i}"] = _ITEM8(name=f"Item {_i}")
        _bL._add_to_scan("item", f"Item {_i}")
    # Ein Slot eines ANDEREN Scans - darf beim Loeschen von "Inv" nicht
    # verschwinden, sonst waere der Bezug nicht der Scan, sondern der Bestand.
    _bL.scan_new({"name": "Anderes"})
    _bL.slots["Fremd"] = _SLOT8(name="Fremd", scan_region=(0, 200, 60, 260),
                                click_pos=(30, 230), id=99)
    _bL._sync_objects()
    _bL.scan_open({"name": "Inv"})

    check("unbekannte Art wird abgelehnt",
          _bL.scan_delete_all({"kind": "quatsch"})["status"]["kind"] == "err")

    _zL = _bL.scan_delete_all({"kind": "slot"})
    check("alle drei Slots dieses Scans sind weg",
          all(f"Slot {i}" not in _bL.slots for i in (1, 2, 3)))
    check("der Slot des ANDEREN Scans bleibt",
          [s.name for s in _bL.scans["Anderes"].slots] == ["Fremd"])
    check("und die Meldung nennt die Anzahl", "3 Slots gelöscht" in _zL["status"]["text"])

    _zL = _bL.scan_delete_all({"kind": "item"})
    check("alle drei Items dieses Scans sind weg",
          all(f"Item {i}" not in _bL.items for i in (1, 2, 3)))

    # **Ein Griff, ein Rueckgaengig** — dieselbe Regel wie beim einzelnen
    # Loeschen: STRG+Z holt den ganzen Abzug zurueck, nicht nur einen Slot.
    _bL.scan_undo()
    check("ein STRG+Z holt alle Items zurueck",
          all(f"Item {i}" in _bL.items for i in (1, 2, 3)))
    _bL.scan_undo()
    check("ein zweites STRG+Z holt alle Slots zurueck",
          all(f"Slot {i}" in _bL.slots for i in (1, 2, 3)))

    # Nichts zu loeschen wird gesagt, nicht stillschweigend hingenommen.
    _bL.slots.clear()
    _bL.items.clear()
    check("ohne Slots wird das gesagt",
          _bL.scan_delete_all({"kind": "slot"})["status"]["kind"] == "warn")
    check("ohne Items ebenso",
          _bL.scan_delete_all({"kind": "item"})["status"]["kind"] == "warn")
finally:
    _os.chdir(_cwdL)
    shutil.rmtree(_sandboxL, ignore_errors=True)

check("die Ansicht bietet den Knopf pro Art an",
      'callScan("scan_delete_all", {kind: kind})' in _html18)
check("und er ist deutlich als gefaehrlich markiert",
      'class: "btn danger", disabled: !total.length' in _html18)


# ============================================================================
section("Die Zahlen-Kachel hat eine feste Breite, egal wie viele Ziffern")

# **„#3" schob sich sonst weniger als „#55" und „#123" nochmal anders** — die
# Kachel soll bei jeder Ziffernzahl an derselben Stelle stehen.
check("die Zahlen-Kachel in der Marke hat eine feste Mindestbreite",
      ".scan-badge{width:34px;min-width:34px}" in _html18)


# ============================================================================
section("Der Fokus ueberlebt ein Umbenennen")

# **Ein Umbenennen aendert die Identitaet — und damit die id, an der der Fokus
# haengt.** Ohne den Hinweis suchte `restoreFocus()` nach dem alten Namen und
# fand nichts; genau beim Namen tippt man aber, und genau dort faellt es auf.
check("wer umbenennt, sagt die neue id an",
      "function focusRename(fromName, toName)" in _html18)
check("und cardName() tut es fuer alle drei Arten",
      "focusRename(cardId(kind, name), cardId(kind, next));" in _html18)
# **Umbenennen aendert den Namen, nicht den Rang.** Die gemerkte Reihenfolge
# haengt am Namen — ohne das Nachziehen galt ein gerade umbenanntes Item als
# neu und rutschte ans Ende seiner Gruppe. Genau beim Namen tippt man aber.
check("und der Rang wird ebenfalls nachgezogen",
      "scanOrderRename(kind, name, next);" in _html18
      and "function scanOrderRename(kind, old, next)" in _html18)
# Lehnt die Bruecke den neuen Namen ab, heisst das Item weiter wie vorher —
# und behaelt trotzdem seinen Platz.
check("beide Namen stehen dafuer im Merkposten",
      "memo.splice(i, 1, {name: next, group: memo[i].group}, memo[i]);" in _html18)
check("rememberFocus loest den Hinweis genau einmal ein",
      "const renamed = focusRenamed;" in _html18
      and "focusRenamed = null;" in _html18)
# Lehnt die Bruecke den neuen Namen ab (schon vergeben), heisst die Maske
# danach weiter wie vorher — und der Fokus soll trotzdem stehen bleiben.
check("und die alte id bleibt als Rueckfall",
      "old: boxEl.id" in _html18
      and "document.getElementById(memo.id)\n              || document.getElementById(memo.old)" in _html18)


# ============================================================================
section("Prioritaeten: welche vergeben sind, und was ein neues Item bekommt")

# **„Welche Prioritaet ist noch frei" war aus einer Zahl im Feld nicht zu
# beantworten.** Die Uebersicht zeigte nur die vergebenen Raenge; ob P2 belegt
# ist oder fehlt, sah man erst, wenn man P1, P3, P4 las und selbst nachzaehlte.
check("die Uebersicht spannt jeden Rang auf, nicht nur die belegten",
      "function priorityAllocation(category)" in _html18
      and "for (let p = 1; p <= highestRank + 1; p += 1)" in _html18)
check("ein freier Rang wird als Luecke gezeichnet",
      '"P" + r.rank + " · " + (free ? "frei" : r.names.join(", "))' in _html18
      and ".priority-chip.free{border:1px dashed" in _html18)
# Eine getippte P99 darf das nicht auf hundert Kacheln aufspannen.
check("und eine Ausreisser-Zahl spannt sie nicht auf",
      "PRIO_MAX_SHOW" in _html18)
# Zwei Items auf demselben Rang entscheidet die Scan-Reihenfolge — also der
# Zufall. Das steht AM FELD, nicht erst im aufgeklappten Detail: getippt wird
# in der Maske.
check("eine doppelte Prioritaet faellt schon in der Liste auf",
      "function priorityDuplicate(item)" in _html18
      and '"P" + i.priority + " doppelt"' in _html18)
check("und das Feld selbst ist markiert",
      'class: collision.length ? "duplicate" : ""' in _html18
      and ".scan-card input.duplicate{" in _html18)

_sandboxP = tempfile.mkdtemp(prefix="studioprio_")
_cwdP = _os.getcwd()
_os.chdir(_sandboxP)
try:
    Path("sequences").mkdir()
    _bP = _SB8(_SEQ8(name="S"), Path("sequences/s/sequence.json"), "sequences")
    _bP.scan_data()
    for _n, _k, _p in (("Helm A", "Helme", 1), ("Helm B", "Helme", 2),
                       ("Neu", None, 1)):
        _bP.items[_n] = _ITEM8(name=_n, category=_k, priority=_p)

    # **Ein Rang, den es schon gibt, ist kein Rang.** Wer ein Item in eine
    # Kategorie schiebt, hat ueber seine Prioritaet nichts gesagt — dann ist der
    # naechste freie Platz die einzige Antwort, die nicht raet.
    _zP = _bP.scan_item_set({"name": "Neu", "field": "category", "value": "Helme"})
    check("ein Item in einer besetzten Kategorie ruecht auf den freien Rang",
          _bP.items["Neu"].priority == 3)
    check("und es wird gesagt, statt still zu passieren",
          "P1 war in 'Helme' vergeben" in _zP["status"]["text"])

    # Eine LUECKE wird gefuellt, nicht ans Ende gehaengt.
    _bP.items["Helm B"].priority = 3
    _bP.items["Neu"].category = None
    _bP.items["Neu"].priority = 1
    _zP = _bP.scan_item_set({"name": "Neu", "field": "category", "value": "Helme"})
    check("und zwar auf die erste Luecke", _bP.items["Neu"].priority == 2)

    # Sitzt es allein auf seiner Zahl, wird nichts verschoben.
    _bP.items["Frei"] = _ITEM8(name="Frei", category=None, priority=9)
    _bP.scan_item_set({"name": "Frei", "field": "category", "value": "Helme"})
    check("eine freie Zahl bleibt, wie sie ist", _bP.items["Frei"].priority == 9)

    # Eine ausdruecklich getippte Zahl fasst niemand an — auch keine doppelte:
    # sie kann gewollt sein, und ungefragt zu verschieben waere schlimmer.
    _bP.scan_item_set({"name": "Frei", "field": "priority", "value": 1})
    check("eine getippte Zahl gilt, auch wenn sie doppelt ist",
          _bP.items["Frei"].priority == 1)

    # Ohne Kategorie gibt es keine Konkurrenz und damit nichts einzuordnen.
    _bP.items["Solo"] = _ITEM8(name="Solo", category=None, priority=1)
    _bP.scan_item_set({"name": "Solo", "field": "category", "value": ""})
    check("ohne Kategorie bleibt alles, wie es ist",
          _bP.items["Solo"].priority == 1)
finally:
    _os.chdir(_cwdP)
    shutil.rmtree(_sandboxP, ignore_errors=True)


# ============================================================================
section("Die Liste sortiert sich beim Laden, nicht beim Tippen")

# **Sortierte sich die Liste nach JEDER Aenderung neu, springt genau das Item
# weg, an dem man gerade tippt**: man tippt eine 2, die Zeile rutscht drei
# Plaetze hoch, und das naechste Feld ist ein anderes.
check("die Reihenfolge wird gemerkt", "let scanOrder = {item: null, slot: null}"
      in _html18)
check("und beim Zeichnen angewandt statt neu gerechnet",
      "const rankNr = scanOrderRank(\"item\");" in _html18
      and "rankNr ? (rankNr(a.name) - rankNr(b.name)) || fresh(a, b)" in _html18)
# **Die Kategorie war der erste Sortierschluessel und damit das letzte Feld,
# das die Zeile noch wegspringen liess.** Steht eine gemerkte Reihenfolge, gilt
# ausschliesslich sie — auch fuer die Gruppen.
check("mit Merkposten entscheidet nur er",
      "function scanOrderGroup(kind)" in _html18
      and "const group = scanOrderGroup(\"item\");" in _html18)
check("die Ueberschrift kommt aus der eingefrorenen Gruppe",
      "const frozen = group ? group(i.name) : null;" in _html18)
# Sonst reisst ein gerade geaendertes Item eine zweite Ueberschrift mitten in
# die Liste — wohin es wandert, sagt stattdessen seine Zustandszeile.
check("und der Wechsel wird an der Maske angesagt",
      '"→ " + (i.category || "ohne Kategorie")' in _html18)
# Ohne Merkposten (erster Aufbau, „Sortieren", Neu laden) wird frisch geordnet,
# und dort ist die Kategorie wieder der erste Schluessel.
check("frisch geordnet gruppiert wieder nach Kategorie",
      ': (place(a) - place(b) || (a.category || "").localeCompare(b.category || "", "de")'
      in _html18)
check("es gibt einen Knopf dafuer", 'icon("sort"), "Sortieren"' in _html18)
# Der Phasen-Papierkorb stand früher in einer zu breiten Werkzeugzeile und lief
# optisch unter END. Loop-Phasen werden wie Blöcke ausgewählt und mit Entf
# gelöscht; ein zweiter Löschweg in der Kachel wäre nur wieder uneindeutig.
_phase_function18 = _html18[_html18.index("function renderPhase("):
                            _html18.index("function dropZone(")]
check("Loop-Phasen lassen sich im Kopf auswählen",
      "selectedPhase = phase.index" in _phase_function18
      and '" selected"' in _phase_function18)
check("der Phasen-Papierkorb ist vollständig entfernt",
      "papierkorb()" not in _html18 and "phase-loeschen" not in _html18)
check("Entf löscht die ausgewählte Loop-Phase",
      'e.key === "Delete" && selectedPhase !== null' in _html18
      and 'call("phase_delete", {phase: phase})' in _html18)
_fresh18 = ["scan_reload", "scan_learn_preview_apply", "scan_open"]
check("und beim Laden sortiert es von selbst",
      all(n in _html18[_html18.index("async function callScan("):
                       _html18.index("async function callScan(") + 1400]
          for n in _fresh18))

# **Der Kopf bleibt beim Scrollen stehen.** Bei sechzig Masken war die
# Reiterleiste nach drei Umdrehungen weg — und mit ihr der Weg in eine andere
# Liste, der Speichern-Knopf und das Rueckgaengig.
check("Reiter und Filter stehen im Kopf, nicht in der Liste",
      "head.appendChild(tabs);" in _html18)
check("und der Kopf klebt oben",
      ".scan-header{position:sticky;top:0" in _html18
      and 'class: "section scan-header"' in _html18)
# Ohne eigenen Hintergrund scrollen die Masken sichtbar dahinter durch.
check("mit eigenem Hintergrund", "background:var(--panel)}" in
      _html18[_html18.index(".scan-header{"):_html18.index(".scan-header{") + 120])
# **Der Rueckgaengig-Knopf heisst „Rückgängig", nicht „'Bogen Zeus': Prioritaet".**
# Der letzte Schritt IM Namen ist die genauere Auskunft und die schlechtere
# Beschriftung: sie wurde zweizeilig, wechselte bei jeder Aenderung ihre Laenge,
# und was der Knopf TUT, musste man aus ihr heraussuchen.
check("der Rueckgaengig-Knopf traegt einen festen Namen",
      'icon("undo"), "Rückgängig")));' in _html18)
check("und die Beschreibung steht im Tooltip",
      '"STRG+Z — nimmt zurück: " + SC.undo.what' in _html18)
# Der Schalter bekommt dieselbe Flaeche wie seine Nachbarn — sonst haengt er als
# loser Text zwischen Reiterleiste und Knopfreihe.
check("ein Mitgliedschafts-Filterschalter ist ersatzlos weg",
      "nurDabei" not in _html18)
check("die Reiterleiste nimmt die ganze Breite",
      ".tabs.wide .tab{flex:1 1 0" in _html18 and '"tabs small wide"' in _html18)
# **Der Kopf ist eine Spalte, kein Fliesstext.** „alle dazu" stand als kurzer
# Stummel neben dem Schalter, „Sortieren" als noch kuerzerer darunter, und die
# Klappliste dazwischen zog sich ueber alles — drei Breiten untereinander lesen
# sich wie drei Ranguebergaenge, obwohl es dreimal dasselbe ist.
check("die Filterzeile ist ein Raster mit voller Breite",
      ".scan-filter{display:grid;grid-template-columns:1fr" in _html18
      and ".scan-filter > *{min-width:0;width:100%}" in _html18)
# Ein Schalter ist Text mit Kaestchen davor — als Kachel bekommt er dieselbe
# Flaeche wie seine Nachbarn, statt als loser Text dazwischen zu haengen.
check("und der Schalter traegt seine eigene Kachel",
      ".scan-filter > label.on.tile{width:100%;justify-self:stretch;" in _html18)
# Zwei Knoepfe in einer Zeile teilen sie sich zu gleichen Teilen: vorher nahm
# „Items erkennen" den Rest und „Rueckgaengig" seine Textbreite — bei einem
# langen Rueckgaengig-Namen kippte das Verhaeltnis von Zeile zu Zeile.
check("zwei Knoepfe teilen sich die Zeile gleichmaessig",
      "grid-template-columns:repeat(auto-fit,minmax(min(100%,118px),1fr))" in _html18
      and '"button-pair"' in _html18)
# **Gleiche Spalten duerfen nichts kosten, was man lesen muss.** Mit fester
# Spaltenzahl schnitten drei Knoepfe in 290 px die Beschriftung ab
# („Item ler…") — ein abgeschnittenes Wort ist schlimmer als eine zweite Zeile.
check("und schneiden dabei keine Beschriftung ab",
      "white-space:normal}" in _html18[_html18.index(".button-pair > .btn{"):
                                       _html18.index(".button-pair > .btn{") + 90])
# Der Wortschatz ist zu zweit vollstaendig: EIN Knopf ueber die volle Breite
# ist `btn wide`, mehrere nebeneinander sind ein `button-pair`. Ein `grow` in
# einer Knopfzeile waere die dritte Antwort auf dieselbe Frage.
_button_rows18 = _html18.count('class: "button-pair"')
check(f"und die Regel gilt ueberall ({_button_rows18} Zeilen)",
      _button_rows18 >= 6)
check("kein Knopf dehnt sich mehr auf Kosten seiner Nachbarn",
      '"btn grow"' not in _html18)
check("und keiner davon dehnt sich mehr auf Kosten des anderen",
      "grow" not in _html18[_html18.index('el("div", {class: "button-pair"}'):
                              _html18.index('el("div", {class: "button-pair"}') + 1200])


# ============================================================================
section("Der Bestaetigungsklick eines Items")

_sandboxB = tempfile.mkdtemp(prefix="studiobestaetigung_")
_cwdB = _os.getcwd()
_os.chdir(_sandboxB)
try:
    Path("sequences").mkdir()
    _bB = _SB8(_SEQ8(name="S"), Path("sequences/s/sequence.json"), "sequences")
    _bB.scan_data()          # erst laden, dann anlegen — sonst raeumt der
    _bB.items["Trank"] = _ITEM8(name="Trank")   # Loader das Item wieder weg
    from autoclicker.editors.sequence_studio.model import PalettePoint as _PPB
    _bB.points.append(_PPB(id=7, x=400, y=300, name="OK-Knopf"))
    _pidB = 7

    # **Das Feld gab es im Modell und in den Konsolen-Editoren seit jeher** — im
    # Studio war es die einzige Item-Eigenschaft ohne Bedienelement. Ohne die
    # Bestaetigung bleibt das Popup stehen, und der Scan erreicht den naechsten
    # Slot gar nicht mehr.
    _zB = _bB.scan_data()
    _itemB = next(i for i in _zB["items"] if i["name"] == "Trank")
    check("ohne Bestaetigung steht dort nichts", _itemB["confirmation"] is None)

    _zB = _bB.scan_item_set({"name": "Trank", "field": "confirmation", "value": _pidB})
    check("ein Punkt laesst sich setzen",
          _bB.items["Trank"].confirm_point_id == _pidB)
    _itemB = next(i for i in _bB.scan_data()["items"] if i["name"] == "Trank")
    check("und die Ansicht nennt ihn beim Namen",
          _itemB["confirmation"]["point_id"] == _pidB
          and "OK-Knopf" in _itemB["confirmation"]["text"])
    # **Die Koordinate steht im Punkt der sequence.json, sonst nirgends.** `confirm_point`
    # ist der abgeleitete Arbeitswert — dieselbe Rolle wie `action_x/y`.
    check("der abgeleitete Arbeitswert wird mitgezogen",
          _bB.items["Trank"].confirm_point is not None
          and (_bB.items["Trank"].confirm_point.x,
               _bB.items["Trank"].confirm_point.y) == (400, 300))

    # Ein Punkt, den es nicht gibt, wird ABGELEHNT statt still gesetzt: sonst
    # klickte der Lauf auf (0, 0).
    _zB = _bB.scan_item_set({"name": "Trank", "field": "confirmation", "value": 999})
    check("ein unbekannter Punkt wird abgelehnt", _zB["status"]["kind"] == "err")
    check("und der alte bleibt stehen", _bB.items["Trank"].confirm_point_id == _pidB)

    _bB.scan_item_set({"name": "Trank", "field": "confirmation_delay",
                          "value": 1.25})
    check("die Wartezeit davor ist einstellbar",
          _bB.items["Trank"].confirm_delay == 1.25)
    check("eine negative wird abgelehnt",
          _bB.scan_item_set({"name": "Trank", "field": "confirmation_delay",
                                "value": -1})["status"]["kind"] == "err")

    # Leer heisst „keine Bestaetigung" und ist etwas anderes als Punkt 0.
    _bB.scan_item_set({"name": "Trank", "field": "confirmation", "value": ""})
    check("und sie laesst sich wieder abschalten",
          _bB.items["Trank"].confirm_point_id is None
          and _bB.items["Trank"].confirm_point is None)

    # **Die Stelle zieht man im Bild, statt zwei Zahlen zu tippen** — dasselbe
    # Werkzeug, das Boss und Icon schon benutzen. Ein zweites daneben waere
    # dieselbe Frage mit einer zweiten Antwort.
    _bB.scan_select({"kind": "item", "name": "Trank"})
    check("das Klickpunkt-Werkzeug kennt jetzt auch Items",
          _bB._target_check("item") == ("item", "Trank"))
    check("und ohne gewaehltes Item nicht", _bB._target_check("scan") is None)
finally:
    _os.chdir(_cwdB)
    shutil.rmtree(_sandboxB, ignore_errors=True)


# ============================================================================
section("Umbenennen im Studio: die Vorlagen bekommen den neuen Namen")
# An einem echten Bestand: „Auto Slot 19 2" wurde „Überlegener Edelstein",
# die Vorlage hiess weiter auto_slot_19_2.png, und das naechste Auto-Lernen
# in Slot 19 schrieb unter dem wieder freien Namen eine Truhe hinein.
_sandboxU = tempfile.mkdtemp(prefix="studioumbenennen_")
_cwdU = _os.getcwd()
_os.chdir(_sandboxU)
try:
    Path("sequences").mkdir()
    _bU = _SB8(_SEQ8(name="S"), Path("sequences/s/sequence.json"), "sequences")
    _bU.scan_data()
    _tplU = Path("sequences/s/templates")
    _tplU.mkdir(parents=True)
    (_tplU / "auto_slot_19_2.png").write_bytes(b"edelstein")
    (_tplU / "auto_slot_19_2_62x60.png").write_bytes(b"gross")
    (_tplU / "fremd.png").write_bytes(b"fremd")
    (_tplU / "ueberlegener_edelstein.png").write_bytes(b"belegt")
    _bU.items["Auto Slot 19 2"] = _ITEM8(
        name="Auto Slot 19 2", template="auto_slot_19_2.png",
        template_variants=["auto_slot_19_2_62x60.png", "fremd.png"])
    _zU = _bU.scan_item_set({"name": "Auto Slot 19 2", "field": "name",
                             "value": "Ueberlegener Edelstein"})
    _itU = _bU.items["Ueberlegener Edelstein"]
    check("die Hauptvorlage traegt den neuen Namen (und weicht einer belegten Datei aus)",
          _itU.template == "ueberlegener_edelstein_2.png"
          and (_tplU / _itU.template).read_bytes() == b"edelstein")
    check("eine Groessenvariante behaelt ihren Groessen-Anhang",
          "ueberlegener_edelstein_62x60.png" in _itU.template_variants
          and (_tplU / "ueberlegener_edelstein_62x60.png").read_bytes() == b"gross")
    check("eine Variante mit fremdem Namen folgt ebenfalls dem neuen Namen",
          len(_itU.template_variants) == 2
          and "fremd.png" not in _itU.template_variants)
    check("eine vorhandene fremde Datei bleibt unberuehrt",
          (_tplU / "ueberlegener_edelstein.png").read_bytes() == b"belegt")
    # Kopiert, nicht verschoben: Rueckgaengig dreht nur den Speicher zurueck.
    check("die alten Dateien bleiben liegen", (_tplU / "auto_slot_19_2.png").is_file())
    _bU.scan_undo()
    _backU = _bU.items.get("Auto Slot 19 2")
    check("nach Rueckgaengig zeigt das Item wieder auf eine VORHANDENE Datei",
          _backU is not None and _backU.template == "auto_slot_19_2.png"
          and (_tplU / _backU.template).is_file())
    check("die Meldung ist ein normales ok", _zU["status"]["kind"] == "ok")
finally:
    _os.chdir(_cwdU)
    shutil.rmtree(_sandboxU, ignore_errors=True)


# ============================================================================
section("Was der eigene Schreibvorgang NICHT ist: eine Fremdaenderung")

_sandbox19 = tempfile.mkdtemp(prefix="studioeigen_")
_cwd19 = _os.getcwd()
_os.chdir(_sandbox19)
try:
    Path("sequences").mkdir()
    _b19 = _SB8(_SEQ8(name="S"), Path("sequences/s/sequence.json"), "sequences")

    # **Erst laden, dann anlegen.** `_scan_load()` ersetzt `self.scans`
    # komplett durch das, was auf Platte steht - passiert es NACH dem Anlegen,
    # ist der frische Scan wieder weg.
    _z19 = _b19.scan_new({"name": "Inventar"})
    check("ein neu angelegter Scan ueberlebt das Laden von Platte",
          [c["name"] for c in _z19["scans"]] == ["Inventar"])
    check("und ist offen", _z19["open"] == "Inventar")

    if not _has_pil18:
        print("  ----  Bild-Teil uebersprungen (Pillow nicht installiert)")
    else:
        _image19 = _PILImage18.new("RGB", (200, 150), (20, 24, 30))
        _real19 = _img18.take_screenshot
        _echtorg19 = _win18.get_virtual_origin
        _img18.take_screenshot = lambda region=None: (
            _image19.copy() if not region else _image19.crop(tuple(region)))
        _win18.get_virtual_origin = lambda: (0, 0)
        try:
            check("frisch geladen ist nichts fremd", _b19.scan_data()["foreign"] is False)
            # Das gemerkte Bild liegt UNTER item_scans/ - das Anlegen des
            # Unterordners dreht die Aenderungszeit des Elternordners weiter.
            # Ohne Nachziehen meldete der Reiter direkt nach der EIGENEN
            # Aufnahme "auf Platte hat sich etwas geaendert", und einen Hinweis,
            # der nach der eigenen Aktion kommt, gewoehnt man sich ab zu lesen.
            _z19 = _b19.scan_screenshot()
            check("die eigene Aufnahme meldet keine Fremdaenderung",
                  _z19["foreign"] is False)
            check("das Bild ist trotzdem da", _z19["photo"]["image"] is True)
            # Gegenprobe: eine ECHTE Fremdaenderung faellt weiterhin auf.
            import time as _time19
            _time19.sleep(0.01)
            Path("sequences/s/item_scans").mkdir(parents=True, exist_ok=True)
            Path("sequences/s/item_scans/fremd.json").write_text(
                "{}", encoding="utf-8")
            check("eine fremde Datei im selben Ordner faellt weiterhin auf",
                  _b19.scan_data()["foreign"] is True)

            # --- Erkennen wird in der Item-Liste sichtbar ---
            section("Was das Erkennen der Item-Liste sagt")
            _b19.slots["Slot 1"] = _SLOT8(name="Slot 1", scan_region=(10, 10, 60, 60),
                                          click_pos=(35, 35), slot_color=(20, 24, 30))
            _b19.scans["Inventar"].slot_names = ["Slot 1"]
            _b19.items["Sicheres"] = _ITEM8(name="Sicheres",
                                            marker_colors=[(20, 24, 30)])
            _b19.scans["Inventar"].item_names = ["Sicheres"]
            _b19._sync_objects()
            _z19 = _b19.scan_recognize()
            _item19 = [i for i in _z19["items"] if i["name"] == "Sicheres"][0]
            # **„erkannt" allein ist eine Behauptung ohne Beleg.** Der Knopf
            # faerbte nur die Rechtecke im Bild; wer in der Item-Liste stand -
            # und das ist die Liste, in der man arbeitet - sah nach dem Klick
            # nichts und hielt ihn fuer wirkungslos.
            check("das Item weiss, dass es erkannt wurde", _item19["detected"] is True)
            check("und in WELCHEM Slot", _item19["detected_in"] == ["Slot 1"])
            _b19._matches = {}
            _item19 = [i for i in _b19.scan_data()["items"]
                       if i["name"] == "Sicheres"][0]
            check("ohne Erkennungslauf steht dort nichts",
                  _item19["detected"] is False and _item19["detected_in"] == [])
        finally:
            _img18.take_screenshot = _real19
            _win18.get_virtual_origin = _echtorg19
finally:
    _os.chdir(_cwd19)


section("Studio-Items: fehlerhafte Vorlagen lassen sich gezielt lösen")
_sandbox_template = tempfile.mkdtemp(prefix="studiovorlage_")
_cwd_template = _os.getcwd()
_os.chdir(_sandbox_template)
try:
    Path("sequences/s/templates").mkdir(parents=True)
    _bv = _SB8(_SEQ8(name="S"), Path("sequences/s/sequence.json"), "sequences")
    _item_v = _ITEM8(name="Auto 1", category="Auto", template="a.png",
                     template_variants=["b.png"])
    _bv.items = {_item_v.name: _item_v}
    _bv.scan_kind, _bv.scan_name = "item", _item_v.name
    _zv = _bv.scan_item_remove_template({"name": "Auto 1", "file": "a.png"})
    check("die gewählte Vorlage wird gelöst", _zv["status"]["kind"] == "warn")
    check("eine vorhandene Variante rückt als Hauptvorlage nach",
          _item_v.template == "b.png" and _item_v.template_variants == [])
    check("die Ansicht bietet Vorlagenpflege und LLM-Namen an",
          "scan_item_remove_template" in studio_web_source()
          and "scanAutonameRun" in studio_web_source())
finally:
    _os.chdir(_cwd_template)


# =============================================================================
section("Studio-Items: alle auf einmal per LLM benennen")
# =============================================================================
# Den Knopf gab es nur AM einzelnen Item — richtig fuer die Korrektur eines
# Namens, falsch fuer den Normalfall: nach dem Lernen heissen sie "Item 1" …
# "Item 56", und einzeln waeren das sechsundfuenfzig Masken zum Aufklappen.
import json as _json_an                                            # noqa: E402
import autoclicker.llm_vision as _lv_an                            # noqa: E402

_sandbox_on = tempfile.mkdtemp(prefix="studioautoname_")
_cwd_on = _os.getcwd()
_real_on = _lv_an.suggest_item_name_with_reason
_os.chdir(_sandbox_on)
try:
    _has_pil_on = False
    try:
        from PIL import Image as _PILImage_an
        _has_pil_on = True
    except ImportError:
        pass

    if not _has_pil_on:
        print("  ----  uebersprungen (Pillow nicht installiert)")
    else:
        Path("sequences/s/templates").mkdir(parents=True)
        for _file_on in ("a.png", "b.png"):
            _PILImage_an.new("RGB", (8, 8), (200, 60, 60)).save(
                Path("sequences/s/templates") / _file_on)
        # `scan_items_autoname` liest die Config von PLATTE (`load_config`) und
        # nicht das Modul-CONFIG: ohne Datei greift der Default und der Befehl
        # lehnt mit "nicht aktiviert" ab, bevor er irgendetwas tut.
        Path("config.json").write_text(
            _json_an.dumps({"llm_enabled": True}), encoding="utf-8")

        def _build_on():
            _b = _SB8(_SEQ8(name="S"), Path("sequences/s/sequence.json"), "sequences")
            # **Erst laden, dann stellen.** `_scan_load()` laeuft beim ersten
            # `scan_data()` und holt Slots, Items und Scans von Platte — was
            # der Test vorher ins Objekt schreibt, waere danach weg. Frueher
            # fiel das nicht auf, weil der Durchgang EIN Aufruf war und seine
            # Arbeit vor der ersten Momentaufnahme erledigt hatte.
            _b.scan_data()
            _b.items = {
                "Item 1": _ITEM8(name="Item 1", template="a.png"),
                "Item 2": _ITEM8(name="Item 2", template="b.png"),
                "Ohne Vorlage": _ITEM8(name="Ohne Vorlage"),
            }
            return _b

        def _pass_on(b, data, steps_list=None):
            """Der Durchgang, wie die Seite ihn treibt: Start, Schritte, Ende.

            `steps` bricht nach so vielen ab — genau das, was der
            Abbrechen-Knopf im Arbeits-Kasten tut.
            """
            res = b.scan_autoname_start(data)
            if not getattr(b, "_autoname", None):
                return res                      # abgelehnt, die Meldung sagt warum
            n = 0
            while (getattr(b, "_autoname", None) or {}).get("open"):
                if steps_list is not None and n >= steps_list:
                    return b.scan_autoname_end({"cancelled": True})
                b.scan_autoname_step()
                n += 1
            return b.scan_autoname_end()

        _names_on = iter(["Godlike Bow", "Citadel Helmet"])
        _lv_an.suggest_item_name_with_reason = lambda *a, **kw: (next(_names_on, None), "")

        _ba = _build_on()
        _before_on = _ba.scan_data()["undo"]["depth"]
        _res_on = _pass_on(_ba, {"all_items": True})
        check("'alle' benennt jedes Item mit Vorlage, nicht nur die Kategorie 'Auto'",
              "Godlike Bow" in _ba.items and "Citadel Helmet" in _ba.items)
        # Ein Item ohne Vorlage hat nichts, was man dem Modell zeigen koennte —
        # es faellt heraus, statt mit einem geratenen Namen dazustehen.
        check("ein Item ohne Vorlage bleibt unberuehrt", "Ohne Vorlage" in _ba.items)
        check("und die Meldung nennt beide Zahlen",
              "2 von 2" in _res_on["status"]["text"])
        # **Ohne Katalog raet das Modell frei** und antwortet auf die deutsche
        # Frage deutsch: heraus kommt die Art ("Bogen") statt des Gegenstands.
        # Das sieht in der Liste wie ein Ergebnis aus und ist keins.
        check("und sagt dazu, dass ohne Katalog geraten wurde",
              "ohne Katalog" in _res_on["status"]["text"])
        # **Ein Stand fuer den ganzen Durchgang.** Je Item abgelegt waere der
        # Zustand von VOR dem Durchgang nach dreissig Items aus dem Stapel
        # gefallen — also genau der, auf den man zurueck will.
        check("der ganze Durchgang ist EIN Rueckgaengig-Schritt",
              _ba.scan_data()["undo"]["depth"] == _before_on + 1)
        _ba.scan_undo()
        check("und ein Zurueck holt alle Namen auf einmal wieder",
              "Item 1" in _ba.items and "Item 2" in _ba.items
              and "Godlike Bow" not in _ba.items)

        # Ohne Treffer darf kein Stand entstehen: ein STRG+Z, das nichts
        # zurueckdreht, ist eins, dem man danach nicht mehr traut.
        _lv_an.suggest_item_name_with_reason = lambda *a, **kw: (None, "")
        _bl = _build_on()
        _empty_on = _bl.scan_data()["undo"]["depth"]
        _res_empty = _pass_on(_bl, {"all_items": True})
        check("erkennt das Modell nichts, entsteht kein Rueckgaengig-Stand",
              _bl.scan_data()["undo"]["depth"] == _empty_on)
        check("und die Meldung sagt, wie viele ohne Vorschlag blieben",
              "2 ohne Vorschlag" in _res_empty["status"]["text"])

        # Ohne `all_of` und ohne Auswahl bleibt es beim vorsichtigen Standard —
        # sonst benennt ein Fehlgriff den ganzen von Hand gepflegten Bestand um.
        _lv_an.suggest_item_name_with_reason = lambda *a, **kw: ("Godlike Bow", "")
        _bs = _build_on()
        _res_std = _pass_on(_bs, {})
        check("ohne 'alle' bleibt es bei den auto-gelernten Items",
              _res_std["status"]["kind"] == "warn" and "Item 1" in _bs.items)

        # --- Der Grund, warum die Kategorie nie kam ---------------------------
        # **`sanitize_filename()` stand hier und war die falsche Funktion.** Sie
        # macht Kleinbuchstaben und Unterstriche: aus "Godlike Bow" wurde
        # `godlike_bow` — und `Catalog.match()` vergleicht `casefold()`, nicht
        # Unterstriche. Der Name kam also woertlich aus dem Katalog und fand
        # sich darin trotzdem nicht wieder; Kategorie und Prioritaet blieben
        # IMMER aus. Ein Test, der nur den Namen prueft, sieht das nicht — es
        # muss die ganze Kette sein.
        from autoclicker.config import CONFIG as _CFG_an
        Path("catalog.json").write_text(_json_an.dumps({"items": {
            "Godlike Bow": {"kategorie": "Bogen", "wert": 900},
            "Citadel Helmet": {"kategorie": "Helm", "wert": 500},
        }}), encoding="utf-8")
        _oldcat_on = _CFG_an.scan_catalog_file
        _CFG_an.scan_catalog_file = str(Path("catalog.json").resolve())
        try:
            _bk = _build_on()
            # `item_names` gehoert NICHT in den Konstruktor: die Objekte in
            # `items` sind die Wahrheit, die Namen werden daraus abgeleitet.
            _bk.scans = {"S": _ISC8(name="S", use_catalog=True,
                                    items=[_bk.items["Item 1"], _bk.items["Item 2"]])}
            _bk.open_scan = "S"
            _cat_names = iter(["Godlike Bow", "Citadel Helmet"])
            _lv_an.suggest_item_name_with_reason = lambda *a, **kw: (next(_cat_names, None), "")
            _res_cat = _pass_on(_bk, {"all_items": True})
            check("ein Katalogname bleibt woertlich stehen",
                  "Godlike Bow" in _bk.items and "godlike_bow" not in _bk.items)
            # Ueber `.get()`, damit ein roter erster Check die restliche Suite
            # nicht mit einem KeyError abreisst — die Gegenprobe ("Fix
            # entschaerfen, Test muss rot werden") laeuft sonst nur bis hierhin.
            _gb_on = _bk.items.get("Godlike Bow")
            _ch_on = _bk.items.get("Citadel Helmet")
            check("und wird deshalb auch eingeordnet",
                  _gb_on is not None and _ch_on is not None
                  and _gb_on.category == "Bogen" and _ch_on.category == "Helm")
            check("die Meldung nennt das Einordnen mit",
                  "eingeordnet" in _res_cat["status"]["text"])
            # Der teurere von beiden bekommt den ersten Rang — aber innerhalb
            # SEINER Kategorie, und die haben hier je ein Item.
            check("und die Prioritaet steht dicht innerhalb der Kategorie",
                  _gb_on is not None and _ch_on is not None
                  and _gb_on.priority == 1 and _ch_on.priority == 1)
        finally:
            _CFG_an.scan_catalog_file = _oldcat_on

        # --- Ein Timeout ist nicht "nicht erkannt" ---------------------------
        # **Die ersten Aufrufe an einen kalten Server dauern**: an einem echten
        # Bestand ueber 120 s, die folgenden 3,5. Mit llm_timeout auf 60 fielen
        # genau die ersten Items stumm durch — und standen als "ohne Vorschlag"
        # da, als haette das Modell hingesehen und nichts erkannt.
        from autoclicker.llm_vision import TIMEOUT as _TO_an
        _attempts_on = []

        def _erst_timeout(*a, **kw):
            _attempts_on.append(kw.get("timeout"))
            # Beim zweiten Versuch ist das Modell warm — genau der Fall, den
            # die Wiederholung abdecken soll.
            return (("Godlike Bow", "") if len(_attempts_on) > 1
                    else (None, _TO_an))

        _lv_an.suggest_item_name_with_reason = _erst_timeout
        _bt = _build_on()
        _bt.items = {"Item 1": _ITEM8(name="Item 1", template="a.png")}
        _pass_on(_bt, {"all_items": True})
        check("nach einem Timeout wird einmal wiederholt", len(_attempts_on) == 2)
        check("und der zweite Versuch bekommt mehr Zeit",
              _attempts_on[1] > _attempts_on[0])
        check("dann traegt das Item seinen Namen", "Godlike Bow" in _bt.items)

        # Antwortet es auch beim zweiten Mal nicht, wird es als Zeitueber-
        # schreitung gezaehlt — mit der Abhilfe in der Meldung.
        _lv_an.suggest_item_name_with_reason = lambda *a, **kw: (None, _TO_an)
        _bt2 = _build_on()
        _bt2.items = {"Item 1": _ITEM8(name="Item 1", template="a.png")}
        _res_to2 = _pass_on(_bt2, {"all_items": True})
        _txt_to = _res_to2["status"]["text"]
        check("ein bleibender Timeout heisst nicht 'ohne Vorschlag'",
              "Zeitüberschreitung" in _txt_to and "ohne Vorschlag" not in _txt_to)
        check("und die Meldung nennt die Abhilfe", "llm_timeout" in _txt_to)

        # --- Zwei Slots, dasselbe Item ---------------------------------------
        # **Ein Inventar mit zwei Boegen ergab "Godlike Bow" und "Godlike Bow
        # 2".** Drei Folgen: der Zaehler-Name steht nicht im Katalog (also keine
        # Kategorie), beide lagen mit derselben Prioritaet in derselben
        # Kategorie (in Modus `all` gewinnt eines, das andere wird nie
        # geklickt), und die zweite Vorlage gehoerte ohnehin zum selben
        # Gegenstand.
        _lv_an.suggest_item_name_with_reason = lambda *a, **kw: ("Godlike Bow", "")
        _bd = _build_on()
        _res_dop = _pass_on(_bd, {"all_items": True})
        check("derselbe Name legt kein zweites Item an",
              "Godlike Bow" in _bd.items and "Godlike Bow 2" not in _bd.items)
        # Die erste Vorlage ist beim Benennen dem Namen gefolgt
        # (`_templates_follow_name`; ein frueherer Durchgang in derselben
        # Sandbox hat `godlike_bow.png` schon belegt, also ggf. `_2`), die
        # zweite kommt als Variante dazu.
        _names_dop = _bd.items["Godlike Bow"].template_names()
        check("die zweite Vorlage haengt als Variante am Item",
              len(_names_dop) == 2 and _names_dop[0].startswith("godlike_bow")
              and _names_dop[1] == "b.png")
        check("und die Meldung sagt es",
              "angehängt" in _res_dop["status"]["text"])
        # Die Objekte im Scan sind die Wahrheit: ohne `_sync_objects()` bliebe
        # das geloeschte Item dort stehen und kaeme beim Speichern zurueck.
        check("das Doppel ist auch aus dem Scan raus",
              "Item 2" not in (_bd.scans[_bd.open_scan].item_names
                               if _bd.open_scan in _bd.scans else []))
        check("STRG+Z holt beide Items zurueck",
              _bd.scan_undo() is not None
              and "Item 1" in _bd.items and "Item 2" in _bd.items)

        # --- Abbrechen -------------------------------------------------------
        _cancel_names = iter(["Godlike Bow", "Citadel Helmet"])
        _lv_an.suggest_item_name_with_reason = lambda *a, **kw: (next(_cancel_names, None), "")
        _bab = _build_on()
        _res_cancel = _pass_on(_bab, {"all_items": True}, steps_list=1)
        # Was bis dahin benannt wurde, bleibt stehen: es wegzuwerfen hiesse,
        # eine Modell-Antwort zu verbrennen, weil man die zweite nicht mehr
        # abwarten wollte — und STRG+Z holt den ganzen Durchgang zurueck.
        check("ein Abbruch behaelt, was bis dahin benannt wurde",
              "Godlike Bow" in _bab.items and "Item 2" in _bab.items)
        check("und die Meldung sagt, wie viele nicht angesehen wurden",
              "abgebrochen" in _res_cancel["status"]["text"]
              and "1 nicht angesehen" in _res_cancel["status"]["text"])
        check("danach laeuft kein Durchgang mehr",
              _bab.scan_data()["autoname"] is None)
        check("und ein weiterer Schritt sagt das, statt etwas zu tun",
              _bab.scan_autoname_step()["status"]["kind"] == "warn")

        # Der Fortschritt steht in der MOMENTAUFNAHME, nicht nur in der Antwort
        # des Schritts: die Seite baut sich nach jeder Bruecken-Antwort neu auf.
        _lv_an.suggest_item_name_with_reason = lambda *a, **kw: ("Godlike Bow", "")
        _bfs = _build_on()
        _bfs.scan_autoname_start({"all_items": True})
        _state_on = _bfs.scan_data()["autoname"]
        check("die Momentaufnahme traegt den Fortschritt",
              _state_on and _state_on["total"] == 2 and _state_on["done"] == 0)
        _bfs.scan_autoname_step()
        check("und er waechst mit jedem Schritt",
              _bfs.scan_data()["autoname"]["done"] == 1)
        _bfs.scan_autoname_end()

        # Der Knopf steht im Kopf der rechten Spalte und schickt genau dieses
        # Feld; die Momentaufnahme sagt ihm, ob das LLM ueberhaupt an ist.
        _source_on = studio_web_source()
        check("die Seite treibt den Durchgang selbst",
              "scanAutonameRun({all_items: true})" in _source_on
              and 'callScan("scan_autoname_start"' in _source_on
              and 'callScan("scan_autoname_step"' in _source_on
              and 'callScan("scan_autoname_end"' in _source_on)
        # **Ein Aufruf, der drei Minuten blockiert, laesst sich nicht abbrechen.**
        # Deshalb steht die Schleife in der Ansicht — und deshalb muss dort auch
        # der Knopf sein, der sie stoppt.
        check("und laesst sich dabei abbrechen",
              "autonameCancel" in _source_on and "Abbrechen" in _source_on)
        check("und fragt vorher, ob das LLM eingeschaltet ist",
              "SC.llm_on" in _source_on
              and "llm_on" in _build_on().scan_data())
        # Ein Aufruf, der eine Minute lang rechnet, braucht einen Hinweis —
        # sonst sieht das Fenster tot aus. `withWait` passt nicht: dort wartet
        # die Bruecke auf ENTER und hat eine feste Grenze.
        check("und zeigt so lange, dass gearbeitet wird",
              "withWork(" in _source_on and "showWork" in _source_on)
finally:
    _lv_an.suggest_item_name_with_reason = _real_on
    _os.chdir(_cwd_on)
    shutil.rmtree(_sandbox_on, ignore_errors=True)


# =============================================================================
section("Studio-Items: eine Kategorie umbenennen zieht alle ihre Items mit")
# =============================================================================
# **Die Kategorie ist kein eigenes Objekt**, sondern ein Feld an jedem Item.
# Zwei Gruppen zusammenzulegen hiess deshalb, jede Maske einzeln anzufassen —
# und der Katalog ordnet bewusst ENG ein: an einem echten Bestand hatten
# dreizehn von dreiundzwanzig Kategorien genau ein Item.
_sandbox_cat = tempfile.mkdtemp(prefix="studiokategorie_")
_cwd_cat = _os.getcwd()
_os.chdir(_sandbox_cat)
try:
    def _build_cat():
        _b = _SB8(_SEQ8(name="S"), Path("sequences/s/sequence.json"), "sequences")
        _b.scan_data()
        _b.items = {
            "Bogen A": _ITEM8(name="Bogen A", category="Bow", priority=1),
            "Bogen B": _ITEM8(name="Bogen B", category="Bow", priority=2),
            "Armbrust": _ITEM8(name="Armbrust", category="Crossbow", priority=1),
            "Stein": _ITEM8(name="Stein"),
        }
        return _b

    _bk1 = _build_cat()
    _res_cat = _bk1.scan_category_rename({"old": "Bow", "new": "Fernkampf"})
    check("alle Items der Gruppe ziehen mit",
          [_bk1.items[n].category for n in ("Bogen A", "Bogen B")] == ["Fernkampf"] * 2)
    check("und andere Kategorien bleiben unberuehrt",
          _bk1.items["Armbrust"].category == "Crossbow")
    check("die Meldung nennt die Anzahl", "2 Item(s)" in _res_cat["status"]["text"])

    # **Zusammengelegt heisst doppelte Raenge.** Zwei Items mit P1 in derselben
    # Kategorie sind eine Rangfolge, die der Zufall entscheidet — in Modus
    # `all` gewinnt eines und das andere wird nie geklickt.
    _bk2 = _build_cat()
    _res_extra = _bk2.scan_category_rename({"old": "Crossbow", "new": "Bow"})
    _ranks = sorted(i.priority for i in _bk2.items.values() if i.category == "Bow")
    check("beim Zusammenlegen werden die Raenge dicht", _ranks == [1, 2, 3])
    check("und es wird gesagt", "Rang" in _res_extra["status"]["text"])
    # Die Reihenfolge bleibt, wie sie war — die Werte des Katalogs holt man sich
    # mit „Aus Katalog einordnen". Ungefragt umzusortieren wuerde handgesetzte
    # Raenge ueberschreiben.
    check("die bisherige Reihenfolge bleibt erhalten",
          _bk2.items["Bogen A"].priority == 1 and _bk2.items["Bogen B"].priority == 2)
    # **Wer dazukommt, kommt hinten an.** Ueber die ganze Gruppe nach Rang zu
    # sortieren waere die naheliegende Fassung und die falsche: die Armbrust
    # trug P1 und schoebe sich damit vor beide Boegen.
    check("und das zugezogene Item haengt hinten an",
          _bk2.items["Armbrust"].priority == 3)

    # Ein leerer Zielname nimmt die Kategorie weg, ein leerer Quellname meint
    # die Gruppe „ohne Kategorie". Beides ist dieselbe Bewegung.
    _bk3 = _build_cat()
    _bk3.scan_category_rename({"old": "Bow", "new": ""})
    check("ein leerer Zielname nimmt die Kategorie weg",
          _bk3.items["Bogen A"].category is None)
    # Die Beschriftung ist der Tooltip von „↶ Zurück" — Sprache, kein
    # Schluessel. Dort stand 'without', ein Rest des Englisch-Umbaus.
    _label_k3 = _bk3._undo[-1][0] if _bk3._undo else ""
    check("der Rueckgaengig-Tooltip sagt 'ohne Kategorie', nicht 'without'",
          "ohne Kategorie" in _label_k3 and "without" not in _label_k3)
    _bk4 = _build_cat()
    _bk4.scan_category_rename({"old": "", "new": "Sonstiges"})
    check("und ein leerer Quellname meint 'ohne Kategorie'",
          _bk4.items["Stein"].category == "Sonstiges"
          and _bk4.items["Bogen A"].category == "Bow")

    # Kein Rueckgaengig-Stand ohne Aenderung: ein STRG+Z, das nichts
    # zurueckdreht, ist eins, dem man danach nicht mehr traut.
    _bk5 = _build_cat()
    _depth_before = _bk5.scan_data()["undo"]["depth"]
    _res_empty_cat = _bk5.scan_category_rename({"old": "Gibtsnicht", "new": "X"})
    check("eine leere Gruppe aendert nichts",
          _res_empty_cat["status"]["kind"] == "warn"
          and _bk5.scan_data()["undo"]["depth"] == _depth_before)
    _bk6 = _build_cat()
    _bk6.scan_category_rename({"old": "Bow", "new": "Bow"})
    check("und derselbe Name auch nicht",
          _bk6.scan_data()["undo"]["depth"] == _depth_before)

    # STRG+Z holt den ganzen Durchgang zurueck.
    _bk7 = _build_cat()
    _bk7.scan_category_rename({"old": "Bow", "new": "Fernkampf"})
    _bk7.scan_undo()
    check("STRG+Z stellt die alte Kategorie wieder her",
          _bk7.items["Bogen A"].category == "Bow")

    _source_cat = studio_web_source()
    check("die Ueberschrift ist der Weg dorthin",
          "scan_category_rename" in _source_cat
          and "scanCategoryHeader" in _source_cat)
finally:
    _os.chdir(_cwd_cat)
    shutil.rmtree(_sandbox_cat, ignore_errors=True)
