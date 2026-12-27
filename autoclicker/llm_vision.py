"""
LLM Vision-Erkennung für den Autoclicker.
Nutzt lokale LLMs (Ollama / LM Studio) für Bild-basierte Boss-Erkennung.
"""

import base64
import io
import json
import logging
import re
import socket
import time
import threading
import urllib.error
import urllib.request
from typing import Optional, TYPE_CHECKING

from . import llm_stats

if TYPE_CHECKING:
    from PIL import Image

# Logger
logger = logging.getLogger("autoclicker")


# =============================================================================
# PROVIDER-KONFIGURATIONEN
# =============================================================================

# Ollama API: POST http://localhost:11434/api/chat
# LM Studio API: POST http://localhost:1234/v1/chat/completions (OpenAI-kompatibel)

PROVIDER_OLLAMA = "ollama"
PROVIDER_LMSTUDIO = "lmstudio"

# Standard-Endpunkte je Anbieter. An EINER Stelle, weil sie sonst dreifach dastehen:
# hier fuer den Chat, hier fuer den Verbindungstest, und nochmal im Boss-Scan-Editor.
DEFAULT_CHAT_ENDPOINT = {
    PROVIDER_OLLAMA: "http://localhost:11434/api/chat",
    PROVIDER_LMSTUDIO: "http://localhost:1234/v1/chat/completions",
}
DEFAULT_TEST_ENDPOINT = {
    PROVIDER_OLLAMA: "http://localhost:11434/api/tags",
    PROVIDER_LMSTUDIO: "http://localhost:1234/v1/models",
}


def chat_endpoint(provider: str) -> str:
    """Chat-Endpunkt des Anbieters (LM Studio als Rueckfall)."""
    return DEFAULT_CHAT_ENDPOINT.get(provider, DEFAULT_CHAT_ENDPOINT[PROVIDER_LMSTUDIO])


# Wo die Modell-Liste neben dem Chat liegt: derselbe Server, derselbe Pfad-Anfang.
_CHAT_TO_LIST = {
    PROVIDER_OLLAMA: ("/api/chat", "/api/tags"),
    PROVIDER_LMSTUDIO: ("/chat/completions", "/models"),
}


def test_endpoint_for(provider: str, chat: Optional[str] = None) -> str:
    """Endpunkt fuer den Verbindungstest (Modell-Liste statt Chat).

    `chat` ist der eingestellte `llm_endpoint` — die Adresse des CHATS, an die
    gepostet wird. Die Modell-Liste liegt daneben; ein GET auf den Chat selbst
    antwortet mit 405 bzw. 404. Hier wurde der Chat-Endpunkt unverändert
    abgefragt, und mit einem eingetragenen Endpunkt stand die Lampe immer auf
    „nicht erreichbar", während der Server lief. Endet die Adresse nicht auf dem
    Chat-Pfad, ist sie schon die gemeinte und bleibt, wie sie ist.
    """
    if not chat:
        return DEFAULT_TEST_ENDPOINT.get(provider, DEFAULT_TEST_ENDPOINT[PROVIDER_LMSTUDIO])
    chat_path, list_path = _CHAT_TO_LIST.get(provider, _CHAT_TO_LIST[PROVIDER_LMSTUDIO])
    base = chat.rstrip("/")
    if base.endswith(chat_path):
        return base[:-len(chat_path)] + list_path
    return chat
VALID_PROVIDERS = {PROVIDER_OLLAMA, PROVIDER_LMSTUDIO}


def _image_to_base64(img: 'Image.Image') -> str:
    """Konvertiert ein PIL Image zu Base64-String (PNG-Format)."""
    with io.BytesIO() as buffer:
        img.save(buffer, format="PNG")
        return base64.b64encode(buffer.getvalue()).decode("utf-8")


def _build_ollama_request(model: str, image_b64: str, prompt: str,
                          boss_names: list[str] = None,
                          reasoning: bool = False,
                          max_tokens: int = 0,
                          system_prompt: str = None) -> dict:
    """Erstellt den Request-Body für die Ollama API.

    max_tokens > 0 überschreibt den Auto-Default (128 ohne, 2048 mit Reasoning).
    system_prompt überschreibt den Default-Boss-OCR-Prompt (z.B. für Item-Scan).
    """
    system_prompt = system_prompt or _build_system_prompt(boss_names)

    # Bei Reasoning-Modellen braucht es deutlich mehr Tokens — sonst wird das Thinking
    # abgeschnitten und der Boss-Name kommt nie als Antwort raus. Ollama-Default: 128.
    if max_tokens > 0:
        num_predict = max_tokens
    else:
        num_predict = 2048 if reasoning else 128
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": prompt,
                "images": [image_b64]
            }
        ],
        "stream": False,
        "options": {
            "temperature": 0.0,
            "num_predict": num_predict,
        }
    }
    if reasoning:
        # Bool funktioniert für qwen3/deepseek-r1/gemma3. gpt-oss erwartet "low"/"medium"/"high"
        # und ignoriert bool — das ist ein bekannter Edge-Case.
        body["think"] = True
    return body


def _build_lmstudio_request(model: str, image_b64: str, prompt: str,
                             boss_names: list[str] = None,
                             reasoning: bool = False,
                             max_tokens: int = 0,
                             system_prompt: str = None) -> dict:
    """Erstellt den Request-Body für die LM Studio API (OpenAI-kompatibel).

    max_tokens > 0 überschreibt den Auto-Default (50 ohne, 2048 mit Reasoning).
    system_prompt überschreibt den Default-Boss-OCR-Prompt (z.B. für Item-Scan).
    """
    system_prompt = system_prompt or _build_system_prompt(boss_names)

    # Reasoning-Modelle (DeepSeek-R1, QwQ) packen <think>...</think> oft direkt in den content.
    # Mit nur 50 Tokens wird das Thinking abgeschnitten bevor der eigentliche Boss-Name kommt.
    if max_tokens <= 0:
        max_tokens = 2048 if reasoning else 50
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{image_b64}"
                        }
                    }
                ]
            }
        ],
        "temperature": 0.0,
        "max_tokens": max_tokens,
    }
    if reasoning:
        # OpenAI-Konvention für /v1/chat/completions — wird von gpt-oss in LM Studio genutzt.
        # Andere Modelle ignorieren den Parameter, machen Reasoning aber ggf. trotzdem via <think>-Tags.
        body["reasoning_effort"] = "high"
    else:
        # Explizit deaktivieren — ohne diesen Parameter denken Reasoning-Modelle
        # (z.B. Gemma-4-12b-qat) trotzdem und verbrauchen alle Tokens im Reasoning,
        # sodass content leer bleibt.
        body["reasoning_effort"] = "none"
    return body


def _build_system_prompt(boss_names: list[str] = None) -> str:
    """Erstellt den System-Prompt für Boss-Erkennung."""
    base = (
        "Du bist ein präziser OCR-Analyst für das Spiel Idle Clans. "
        "Deine Aufgabe: lies den Eigennamen des Bosses/Gegners vom Bild ab.\n"
        "DEINE REGELN:\n"
        "1. Antworte in GENAU EINER Zeile mit AUSSCHLIESSLICH dem Eigennamen — "
        "keine Präfixe wie 'Der Boss ist', keine Anführungszeichen, keine Interpunktion, "
        "keine Erklärungen, kein Smalltalk.\n"
        "2. Ignoriere ALLES andere auf dem Bild (UI-Texte, 'Art', Level, Zahlen, Beschreibungen).\n"
        "3. Wenn kein Boss-Name lesbar ist, antworte mit GENAU diesem Wort: KEIN_BOSS\n"
        "4. Gib den Namen exakt so wieder, wie er auf dem Bild steht — rate nicht "
        "und verändere die Schreibweise nicht.\n"
        "\n"
        "Beispiele:\n"
        "Bild zeigt 'Skeleton King' → Skeleton King\n"
        "Bild zeigt nur Inventar/Menü → KEIN_BOSS"
    )

    if boss_names:
        names_str = ", ".join(boss_names)
        base += (
            f"\n\nBereits bekannte Bosse (mögliche Referenz, NICHT abschliessend): {names_str}\n"
            "Wenn der abgelesene Name exakt einem davon entspricht, verwende genau diese Schreibweise. "
            "Wenn du einen anderen oder unsicheren Namen liest, gib ihn trotzdem wörtlich wieder — "
            "ordne ihn NICHT gewaltsam einem bekannten Boss zu."
        )

    return base


# =============================================================================
# MITSCHRIFT (config.llm_debug)
# =============================================================================
#
# **Eine leere Antwort hat vier Ursachen, und von aussen sehen sie gleich aus:**
# das Modell kann keine Bilder, der Modellname stimmt nicht, ein
# Reasoning-Modell hat alle Tokens verdacht, oder das Bild war schwarz. Ohne
# die rohe Antwort raet man zwischen ihnen — genau dafuer gab es
# `_raw_lmstudio_debug()` in `tools/test_llm.py`, also einen zweiten
# HTTP-Aufruf neben dem echten mit einer anderen Frage. Hier haengt die
# Mitschrift AM echten Aufruf: was dasteht, ist das, was der Aufrufer bekommen
# hat, und nicht das, was ein Nachbau bekommen haette.
#
# Gelesen wird `CONFIG` und nicht ein eigener Modulschalter — es gibt EIN
# Config-Objekt pro Prozess, und der Einstellungen-Reiter haelt es aktuell.
# Beide Importe stehen IN den Funktionen: `llm_vision` zieht sonst `config`
# und `utils` schon beim blossen Import nach, und die Vertragssuite importiert
# es einzeln.

# Der Grund, den `suggest_item_name_with_reason()` fuer eine Zeitueberschreitung
# meldet. Als Konstante, damit der Aufrufer ihn nicht am Text erkennen muss.
TIMEOUT = "timeout"


def is_timeout(answer: str) -> bool:
    """War dieser Fehlschlag eine Zeitueberschreitung?

    **Der Unterschied entscheidet, ob sich ein zweiter Versuch lohnt.** Ein
    Timeout heisst fast immer: der Server laedt das Modell gerade (gemessen —
    die ersten Aufrufe ueber 120 s, die folgenden 3,5), und der naechste
    Versuch trifft ein warmes Modell. Ein Verbindungsfehler heisst: da ist
    niemand, und Wiederholen ist nur Warten.

    Die Regel steht hier und nicht bei den Aufrufern: sie haengt am Text, den
    `analyze_image()` erzeugt, und der gehoert diesem Modul.
    """
    return str(answer or "").startswith("Timeout")

_DEBUG_RAW_MAX = 4000       # Zeichen der rohen JSON-Antwort; ein Base64-Echo sprengt sonst die Konsole


def _debug_on() -> bool:
    """Schreibt die Config gerade jede LLM-Antwort mit?"""
    try:
        from .config import CONFIG
        return bool(CONFIG.llm_debug)
    except Exception:
        return False


def _debug_print(lines: list) -> None:
    """Ein Block, EIN Schreibvorgang — dieselbe Regel wie bei `status_line()`.

    Je Zeile einzeln geschrieben stand vor jeder ein `clear_line()`, und das
    sind achtzig Leerzeichen: dreissig Zeilen roher JSON kamen mit einer
    achtzig Spalten breiten Treppe davor heraus. Geloescht werden muss die
    Status-Zeile trotzdem — sie steht ohne Zeilenumbruch da, sonst klebt die
    erste Mitschrift-Zeile hinten an ihr.
    """
    try:
        from .utils import clear_line, dbg
        clear_line()
        badge = dbg("[LLM]")
    except Exception:
        badge = "[LLM]"
    print("\n".join(f"{badge} {z}" for z in lines), flush=True)


def _debug_request(provider: str, model: str, endpoint: str, prompt: str,
                   system_prompt: Optional[str], img) -> None:
    """Was rausgeht: Modell, Endpunkt, Bildmass und beide Prompts.

    Der System-Prompt gehoert dazu und nicht nur die Frage: bei der
    Item-Benennung entscheidet er ueber die Sprache und darueber, ob das
    Modell frei raet oder aus dem Katalog auswaehlt — genau die Stelle, an der
    man sich fragt, warum eine Antwort deutsch ist.
    """
    size = getattr(img, "size", None)
    lines = [f"-> {provider} · {model} · {endpoint}",
              f"   Bild: {size[0]}×{size[1]}" if size else "   Bild: (unbekannt)"]
    if system_prompt:
        lines.append(f"   System: {system_prompt!r}")
    lines.append(f"   Prompt: {prompt!r}")
    _debug_print(lines)


def _debug_response(result: dict, text: str, duration_ms: float) -> None:
    """Was zurueckkam — roh und daneben das, was der Code daraus liest.

    Die rohe Antwort steht MIT dem Denk-Feld da (`reasoning_content`), das
    `_extract_response_text` verwirft: ein Modell, das alle Tokens ins Denken
    steckt, liefert einen leeren `content` und sieht sonst aus wie ein
    kaputter Aufruf.
    """
    from .utils import warn
    raw = json.dumps(result, ensure_ascii=False, indent=2)
    remainder = max(0, len(raw) - _DEBUG_RAW_MAX)
    lines = [f"<- {duration_ms:.0f} ms, roh:"]
    lines += ["   " + z for z in raw[:_DEBUG_RAW_MAX].splitlines()]
    if remainder:
        lines.append(f"   … ({remainder} weitere Zeichen abgeschnitten)")
    if text.strip():
        lines.append(f"   gelesen: {text!r}")
    else:
        lines.append("   gelesen: (leer) " + warn(
            "Modell ohne Bild-Faehigkeit, falscher Modellname, leeres Bild "
            "oder alle Tokens im Reasoning verbraucht"))
    _debug_print(lines)


def _debug_error(text: str, duration_ms: float) -> None:
    """Auch ein Fehlschlag wird mitgeschrieben — sonst fehlt in der Mitschrift
    ausgerechnet der Aufruf, der nicht funktioniert hat."""
    from .utils import err
    _debug_print([err(f"<- nach {duration_ms:.0f} ms: {text}")])


def analyze_image(
    img: 'Image.Image',
    provider: str = PROVIDER_LMSTUDIO,
    endpoint: str = None,
    model: str = None,
    prompt: str = None,
    boss_names: list[str] = None,
    timeout: int = 60,
    reasoning: bool = False,
    max_tokens: int = 0,
    system_prompt: str = None,
    warmup: bool = False,
) -> tuple[bool, str, float]:
    """Analysiert ein Bild mit einem lokalen LLM.

    Args:
        img: PIL Image zum Analysieren
        provider: "ollama" oder "lmstudio"
        endpoint: API-Endpoint URL (None = Standard)
        model: Modell-Name (None = Standard je nach Provider)
        prompt: Benutzer-Prompt (None = Standard Boss-Erkennung)
        boss_names: Liste bekannter Boss-Namen für den System-Prompt
        timeout: Timeout in Sekunden für die API-Anfrage
        system_prompt: Überschreibt den Default-Boss-OCR-System-Prompt
            (z.B. für Item-/Mengen-Erkennung). None = Boss-Erkennung.

    Returns:
        (success: bool, response_text: str, duration_ms: float)
    """
    # Defaults
    if provider not in VALID_PROVIDERS:
        return False, f"Unbekannter Provider: {provider}. Erlaubt: {VALID_PROVIDERS}", 0.0

    endpoint = endpoint or chat_endpoint(provider)
    model = model or _DEFAULT_MODELS[provider]
    if prompt is None:
        # Knappe Aufgaben-Frage; die Formatregeln stehen im System-Prompt
        # (nicht erneut wiederholen).
        prompt = "Welcher Boss ist auf diesem Bild zu sehen?"

    build = _build_ollama_request if provider == PROVIDER_OLLAMA else _build_lmstudio_request
    request_body = build(model, _image_to_base64(img), prompt, boss_names, reasoning,
                         max_tokens, system_prompt)

    transcript = _debug_on()
    if transcript:
        _debug_request(provider, model, endpoint, prompt, system_prompt, img)

    start_time = time.perf_counter()
    try:
        result = _post_json(endpoint, request_body, timeout)
        duration_ms = (time.perf_counter() - start_time) * 1000
        text = _extract_response_text(result, provider)
        llm_stats.request(provider, model, duration_ms, result, warmup=warmup)
        if not system_prompt:
            llm_stats.detection(provider, model, match_boss_name(text, boss_names)[0])
        if transcript:
            _debug_response(result, text, duration_ms)
        return True, text.strip(), duration_ms
    except Exception as e:
        duration_ms = (time.perf_counter() - start_time) * 1000
        message = _failure_message(e, provider, timeout)
        llm_stats.request(provider, model, duration_ms, timeout=is_timeout(message), warmup=warmup)
        if not system_prompt:
            llm_stats.detection(provider, model, False)
        if transcript:
            _debug_error(message, duration_ms)
        return False, message, duration_ms


_DEFAULT_MODELS = {
    PROVIDER_OLLAMA: "gemma3n:e4b",
    PROVIDER_LMSTUDIO: "google/gemma-4-12b-qat",
}


def start_warmup(config):
    """Ein neutraler Bildaufruf lädt auch den Bildencoder. Der Programmstart wartet nicht."""
    if not config.llm_enabled or not config.llm_warmup:
        return None
    settings = dict(provider=config.llm_provider, endpoint=config.llm_endpoint,
                    model=config.llm_model, timeout=max(120, config.llm_timeout))

    def prepare():
        try:
            from PIL import Image
            ok, answer, ms = analyze_image(
                Image.new("RGB", (64, 64), "white"), **settings, warmup=True,
                system_prompt="Reply with OK.", prompt="Ready?", max_tokens=8)
            if ok and answer:
                logger.info("LLM vorgewärmt in %.1f s.", ms / 1000)
            else:
                logger.warning("LLM-Vorwärmen fehlgeschlagen: %s", answer or "leere Antwort")
        except (ImportError, OSError, ValueError) as exc:
            logger.warning("LLM-Vorwärmen fehlgeschlagen: %s", exc)

    thread = threading.Thread(target=prepare, daemon=True, name="LLM-Warmup")
    thread.start()
    return thread


def _post_json(endpoint: str, body: dict, timeout) -> dict:
    """Schickt `body` als JSON und gibt die JSON-Antwort zurück."""
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _failure_message(e: Exception, provider: str, timeout) -> str:
    """Was ein gescheiterter Aufruf meldet — geloggt und als Antworttext.

    Der Text ist mehr als Anzeige: `is_timeout()` erkennt eine
    Zeitüberschreitung an seinem Anfang, und nur die wird wiederholt.
    """
    if isinstance(e, socket.timeout):
        logger.error(f"LLM Timeout ({provider}) nach {timeout}s")
        return f"Timeout nach {timeout}s"
    if isinstance(e, urllib.error.URLError):
        reason = str(getattr(e, 'reason', e))
        logger.error(f"LLM API-Fehler ({provider}): {reason}")
        return f"Verbindungsfehler: {reason}"
    if isinstance(e, (json.JSONDecodeError, KeyError, TypeError)):
        logger.error(f"LLM Antwort-Fehler ({provider}): {e}")
        return f"Antwort-Fehler: {e}"
    logger.error(f"LLM unerwarteter Fehler ({provider}): {e}")
    return f"Fehler: {e}"


# Reasoning-Tags die manche Modelle inline in den content packen (DeepSeek-R1, QwQ u.a.)
# statt sie in ein separates Feld auszulagern. Wir strippen sie hier raus.
_THINK_TAG_PATTERN = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def _strip_reasoning_tags(text: str) -> str:
    """Entfernt <think>...</think>-Blöcke und ähnliche Reasoning-Marker aus dem Content."""
    if not text:
        return text
    # Vollständige <think>...</think>-Blöcke entfernen
    cleaned = _THINK_TAG_PATTERN.sub("", text)
    # Unvollständiger Block am Anfang (kein schliessendes Tag, weil truncated): alles bis </think>
    if "</think>" in cleaned:
        cleaned = cleaned.split("</think>", 1)[1]
    # Falls nur ein offenes <think> ohne Schluss übrig ist → alles davor behalten, danach verwerfen
    if "<think>" in cleaned:
        cleaned = cleaned.split("<think>", 1)[0]
    return cleaned.strip()


def _extract_response_text(result: dict, provider: str) -> str:
    """Extrahiert den Antworttext aus der API-Antwort (Reasoning-Inhalt wird ignoriert)."""
    if provider == PROVIDER_OLLAMA:
        # Ollama: {"message": {"content": "...", "thinking": "..."}}
        # Bei think:true ist thinking separat — sonst können <think>-Tags im content stecken.
        content = result.get("message", {}).get("content", "")
    else:
        # LM Studio (OpenAI): {"choices": [{"message": {"content": "...", "reasoning_content": "..."}}]}
        choices = result.get("choices", [])
        if not choices:
            return ""
        msg = choices[0].get("message", {})
        # reasoning_content ignorieren, nur content verwenden
        content = msg.get("content", "")
    return _strip_reasoning_tags(content)


def is_no_boss(response: str) -> bool:
    """Prüft ob die LLM-Antwort 'kein Boss' bedeutet."""
    if not response:
        return True
    response_lower = response.lower().strip()
    negative_keywords = ["kein_boss", "kein boss", "no boss", "none", "nichts",
                         "nicht erkannt", "no enemy", "not found", "i don't see",
                         "i cannot", "i can't", "there is no"]
    # Wortgrenzen statt reinem Substring — sonst matcht z.B. "none" innerhalb
    # eines echten Boss-Namens wie "Stonekeeper" und unterdrückt die Erkennung.
    return any(re.search(r"\b" + re.escape(neg) + r"\b", response_lower)
               for neg in negative_keywords)


def clean_boss_name(response: str) -> str:
    """Bereinigt den LLM-Antworttext zu einem sauberen Boss-Namen."""
    name = response.strip().strip('"').strip("'").strip(".")
    # Mehrzeilige Antworten: nur erste Zeile
    if "\n" in name:
        name = name.split("\n")[0].strip()
    # Präfixe entfernen die manche LLMs hinzufügen
    prefixes = ["the boss is ", "boss: ", "boss name: ", "it's ", "this is ",
                "der boss ist ", "boss-name: ", "das ist "]
    name_lower = name.lower()
    for prefix in prefixes:
        if name_lower.startswith(prefix):
            name = name[len(prefix):].strip()
            break
    return name


def match_boss_name(response: str, boss_names: list[str]) -> tuple[Optional[str], bool]:
    """Versucht den LLM-Antworttext einem bekannten Boss-Namen zuzuordnen.

    Args:
        response: Antwort vom LLM
        boss_names: Liste bekannter Boss-Namen

    Returns:
        (boss_name, is_new) - Boss-Name + ob es ein neuer unbekannter Boss ist.
        (None, False) wenn kein Boss erkannt wurde.
    """
    if not response:
        return None, False

    # Kein Boss erkannt?
    if is_no_boss(response):
        return None, False

    # Bereinigten Namen extrahieren
    cleaned = clean_boss_name(response)
    if not cleaned:
        return None, False

    # Gegen bekannte Bosse matchen
    if boss_names:
        cleaned_lower = cleaned.lower()

        # Exakter Match
        for name in boss_names:
            if name.lower() == cleaned_lower:
                return name, False

        # LLM-Antwort enthält einen Boss-Namen → spezifischsten (längsten)
        # Treffer wählen, nicht den ersten in der Liste (z.B. "Orkhäuptling"
        # statt "Ork").
        contained = [name for name in boss_names if name.lower() in cleaned_lower]
        if contained:
            return max(contained, key=len), False

        # Boss-Name enthält die LLM-Antwort — nur bei hinreichend langer Antwort,
        # sonst matcht ein Kürzel wie "a" jeden Namen, der diesen Buchstaben enthält.
        if len(cleaned_lower) >= 3:
            partial = [name for name in boss_names if cleaned_lower in name.lower()]
            if partial:
                return min(partial, key=len), False

    # Neuer Boss - nicht in der Liste!
    return cleaned, True


_ITEM_NAME_SYSTEM_PROMPT = (
    "Du benennst Gegenstände aus einem Inventar-Spiel. Antworte mit einem "
    "kurzen, treffenden Namen (1-3 Wörter) für den Gegenstand auf dem Bild. "
    "Nur der Name, keine Erklärung, keine Anführungszeichen. Wenn nichts "
    "Eindeutiges erkennbar ist, antworte mit 'Unbekannt'."
)


def _build_item_candidate_prompt(candidates: list[str]) -> str:
    """System-Prompt für die Auswahl aus einer geschlossenen Namensliste.

    Die Anweisung steht auf Englisch, und das ist gemessen, nicht Geschmack: mit
    dem deutschen Prompt antwortet das Modell deutsch ("Bogen", "Schwert") —
    also in einer Sprache, in der die Liste gar nicht steht, und der Abgleich
    findet nichts. Es nennt dann ausserdem nur die Art des Gegenstands, nicht
    den Gegenstand: aus derselben Vorlage wird "Bogen" statt "Godlike Bow".
    """
    return (
        "You identify items from the game Idle Clans by their inventory icon.\n"
        "You MUST answer with exactly one name copied verbatim from the "
        "CANDIDATES list below. No explanation, no markdown, just the name.\n"
        "If truly none of them fits, answer UNKNOWN.\n\n"
        "CANDIDATES:\n" + "\n".join(candidates)
    )


def _closest_candidate(name: str, candidates: list[str]) -> Optional[str]:
    """Naechster Katalogname zu einer knapp danebenliegenden Antwort.

    Auch mit geschlossener Liste erfindet ein Modell gelegentlich einen
    plausiblen Namen, den es so nicht gibt ("Pickaxe" statt "Godlike Pickaxe").
    Gemessen an 56 echten Vorlagen betraf das 3 — zu viele, um sie wegzuwerfen,
    zu wenige, um der freien Antwort zu trauen. Die Schwelle ist bewusst hoch:
    lieber kein Name als ein falscher, denn ein falscher wird gespeichert und
    zieht Kategorie und Prioritaet mit sich.
    """
    import difflib
    match = difflib.get_close_matches(name, candidates, n=1, cutoff=0.85)
    return match[0] if match else None


def _name_tokens(wanted: int, reasoning: bool, with_list: bool) -> int:
    """Wie viele Antwort-Tokens die Benennung bekommt.

    Drei Regeln, und die mittlere ist die, an der man sonst stolpert:

    * Ein ausdruecklich gesetzter Wert (`llm_max_tokens`) gewinnt — dafuer
      steht er in der Config.
    * **Mit Reasoning niemals kuerzen.** Ein Reasoning-Modell verbraucht die
      Tokens erst fuers Denken; mit 32 ist die Antwort zu Ende, bevor der Name
      kommt, und `content` bleibt leer. Genau dieser Fall steht auch in
      `_build_lmstudio_request` — dort ist er der Grund fuer den 2048er-Default.
    * Sonst reichen mit Liste 32: ein Katalogname ist ein paar Tokens lang.
      Abgeschnitten waere er nicht mehr woertlich und faende seinen eigenen
      Eintrag nicht wieder — deshalb nicht weniger.
    """
    if wanted > 0:
        return wanted
    if reasoning:
        return 0            # 0 = Auto, und Auto heisst mit Reasoning 2048
    return 32 if with_list else 0


def suggest_item_name(
    img: 'Image.Image',
    provider: str = PROVIDER_LMSTUDIO,
    endpoint: str = None,
    model: str = None,
    timeout: int = 60,
    candidates: list[str] = None,
    reasoning: bool = False,
    max_tokens: int = 0,
    *, two_stage: bool = False, catalog=None,
) -> Optional[str]:
    """Nur der Name — fuer Aufrufer, die den Grund nicht brauchen."""
    return suggest_item_name_with_reason(img, provider, endpoint, model, timeout,
                                         candidates, reasoning, max_tokens,
                                         two_stage=two_stage, catalog=catalog)[0]


_CATEGORY_NAMES = {
    "Stiefel": "Boots", "Handschuhe": "Gloves", "Umhang": "Cape", "Helm": "Helmet",
    "Beine": "Legs", "Ruestung": "Body armour", "Schild": "Shield", "Amulett": "Amulet",
    "Pfeile": "Arrow", "Armband": "Bracelet", "Guertel": "Belt", "Ohrringe": "Earrings",
}


def _item_groups(candidates, catalog):
    groups = {}
    for name in candidates or ():
        category = catalog.category(name) if catalog else None
        category = category or name.split()[-1]
        groups.setdefault(_CATEGORY_NAMES.get(category, category), []).append(name)
    return groups


def _item_type(img, options, groups):
    if groups:
        system = ("Identify the type of this Idle Clans inventory icon from its shape and colour. "
                  "Ignore equipment tier and material. Copy one category exactly, or UNKNOWN. "
                  "No explanation.\nCATEGORIES:\n" + "\n".join(sorted(groups)))
    else:
        system = ("Benenne nur die Art des Gegenstands auf dem Inventarbild, z. B. Stiefel, "
                  "Edelstein oder Umhang. Keine Farbe, kein Material, keine Erklärung. "
                  "Bei Unsicherheit antworte UNKNOWN.")
    ok, text, _ = analyze_image(img=img, prompt="Item type?", system_prompt=system, **options)
    if not ok:
        return None, TIMEOUT if is_timeout(text) else text
    kind = clean_boss_name(text)
    if not kind or kind.casefold() in ("unknown", "unbekannt", "none"):
        return None, ""
    if groups:
        choices = {k.casefold(): k for k in groups}
        kind = choices.get(_CATEGORY_NAMES.get(kind, kind).casefold())
    return kind, ""


def _item_proposal(img, options, candidates, catalog, two_stage, reference):
    kind = None
    if two_stage:
        groups = _item_groups(candidates, catalog)
        kind, error = _item_type(img, options, groups)
        if not kind:
            return None, error
        candidates = groups.get(kind)
        if reference and reference["variant"] in (candidates or ()):
            # Form und Farbe zweier unabhängiger Vorlagen müssen zur
            # erkannten Art passen. Kein Farbraten über Kategorien hinweg.
            return reference["variant"], ""
    if candidates:
        prompt, system = "Which item is this?", _build_item_candidate_prompt(candidates)
        if kind:
            prompt = (f"Identify the exact {kind} variant from the visible colours and markings. "
                      "Do not invent skill or tier numbers when no such marking is visible.")
    else:
        prompt, system = "Wie heisst dieser Gegenstand?", _ITEM_NAME_SYSTEM_PROMPT
        if kind:
            prompt += f" Die erkannte Art ist {kind[:48]}. Benenne die sichtbare Variante."
    ok, response, _ = analyze_image(img=img, prompt=prompt, system_prompt=system, **options)
    if not ok:
        return None, TIMEOUT if is_timeout(response) else str(response)
    return _item_result(response, candidates, catalog), ""


def _item_result(response, candidates, catalog):
    name = clean_boss_name(_strip_reasoning_tags(response))
    if not name or name.lower() in ("unbekannt", "unknown", "none", "n/a"):
        return None
    if not candidates:
        return name[:40].strip()
    canonical = catalog.match(name) if catalog else None
    if canonical:
        return canonical if canonical in candidates else None
    exact = {k.casefold(): k for k in candidates}.get(name.casefold())
    return exact or _closest_candidate(name, candidates)


def suggest_item_name_with_reason(
    img: 'Image.Image',
    provider: str = PROVIDER_LMSTUDIO,
    endpoint: str = None,
    model: str = None,
    timeout: int = 60,
    candidates: list[str] = None,
    reasoning: bool = False,
    max_tokens: int = 0,
    *, two_stage: bool = False, catalog=None, reference=None,
) -> tuple:
    """Fragt das LLM nach einem Namen für den Gegenstand auf dem Bild.

    Mit `candidates` (den echten Item-Namen aus `catalog.py`) darf das Modell
    nur noch AUSWAEHLEN statt zu erfinden — aus "Bogen" wird "Godlike Bow".
    Zurueck kommt dann garantiert ein Name aus der Liste oder None; eine
    Antwort daneben wird einmal auf den naechsten Kandidaten gezogen und sonst
    verworfen.

    Ohne `candidates` bleibt alles wie bisher (freier Vorschlag).

    Returns:
        `(Name oder None, Grund)`. Der Grund ist "" bei einer Antwort — auch
        bei einer, die nichts erkannt hat —, sonst `TIMEOUT` oder der
        Fehlertext.

        **Ein Timeout ist nicht dasselbe wie "nicht erkannt", und beides als
        `None` zu melden war der Fehler**: an einem echten Bestand brauchten
        die ERSTEN vier Aufrufe je ueber 120 Sekunden (LM Studio laedt das
        Modell), die folgenden 3,5. Mit `llm_timeout` auf 60 fielen genau die
        ersten Items stumm durch und standen als "ohne Vorschlag" da — als
        haette das Modell sie angesehen und nichts erkannt.
    """
    options = dict(provider=provider, endpoint=endpoint, model=model, timeout=timeout,
                   reasoning=reasoning, max_tokens=_name_tokens(max_tokens, reasoning, bool(candidates)))
    name, reason = _item_proposal(img, options, candidates, catalog, two_stage, reference)
    assisted = bool(two_stage and name and reference and reference["variant"] == name)
    llm_stats.detection(provider, model or _DEFAULT_MODELS.get(provider), name, reference=assisted)
    return name, reason


def _model_known(model: str, models: list) -> bool:
    """Kennt der Server dieses Modell?

    Ollama haengt an seine Namen ein Tag (`gemma3n:e4b` gegen `gemma3n`), und
    wer nur den Stamm eintraegt, meint dasselbe Modell. Verglichen wird
    deshalb der Stamm — aber nur in DIESE Richtung: ein eingetragenes
    `gemma3n:e4b` passt nicht auf ein geladenes `gemma3n:e2b`, das sind zwei.
    """
    if not model:
        return True
    target = model.casefold()
    for existing in models:
        listed = str(existing or "").casefold()
        if listed == target or listed.split(":", 1)[0] == target:
            return True
    return False


def test_connection(provider: str = PROVIDER_LMSTUDIO,
                    endpoint: str = None, model: str = None) -> tuple[bool, str]:
    """Erreicht der Server — und kennt er das eingestellte Modell?

    **Die zweite Haelfte fehlte, und das war die wichtigere.** `model` wurde
    entgegengenommen und nie benutzt: die Lampe meldete gruen, solange
    ueberhaupt jemand antwortete, auch wenn `llm_model` gar nicht geladen war.
    Danach scheiterte jeder Aufruf, und die Auskunft darueber stand nirgends —
    man sucht den Fehler beim Bild oder beim Prompt.

    Ein erreichbarer Server ohne das eingestellte Modell ist deshalb **kein
    Erfolg**: die Frage hinter dieser Pruefung ist nicht „antwortet da wer",
    sondern „kann ich das LLM jetzt benutzen".

    `endpoint` ist der eingestellte Chat-Endpunkt (`llm_endpoint`, leer = Standard);
    gefragt wird die Modell-Liste daneben (`test_endpoint_for`).

    Returns:
        (success: bool, message: str)
    """
    try:
        req = urllib.request.Request(test_endpoint_for(provider, endpoint), method="GET")
        with urllib.request.urlopen(req, timeout=5) as response:
            result = json.loads(response.read().decode("utf-8"))
        return _connection_verdict(provider, model, _listed_models(result, provider))

    except urllib.error.URLError as e:
        reason = str(getattr(e, 'reason', e))
        return False, f"Nicht erreichbar: {reason}"
    except Exception as e:
        return False, f"Fehler: {e}"


# Woran man bei Ollama ein Modell erkennt, das Bilder lesen kann.
_VISION_HINTS = ("gemma", "llava", "bakllava", "moondream", "vision", "minicpm")


def _listed_models(result: dict, provider: str) -> list:
    """Die Modellnamen aus der Liste des Servers (Ollama und LM Studio schreiben sie verschieden)."""
    if provider == PROVIDER_OLLAMA:
        return [m.get("name", "?") for m in result.get("models", [])]
    return [m.get("id", "?") for m in result.get("data", [])]


def _connection_verdict(provider: str, model: Optional[str], models: list) -> tuple[bool, str]:
    """Das Urteil über einen erreichbaren Server: kann man das LLM jetzt benutzen?"""
    if not models:
        return True, "Verbunden! Kein Modell geladen."
    if not _model_known(model, models):
        return False, (f"Verbunden — aber '{model}' ist nicht geladen. "
                       f"Verfügbar: {', '.join(models[:5])}"
                       + (" …" if len(models) > 5 else ""))
    if model:
        return True, f"Verbunden! '{model}' ist geladen."

    # Ohne eingestelltes Modell bleibt nur die Liste — und bei Ollama der
    # Hinweis, ob ueberhaupt eines davon Bilder lesen kann.
    if provider != PROVIDER_OLLAMA:
        return True, f"Verbunden! Modelle: {', '.join(models[:5])}"
    vision_capable = [m for m in models if any(v in m.lower() for v in _VISION_HINTS)]
    if vision_capable:
        return True, f"Verbunden! Vision-Modelle: {', '.join(vision_capable)}"
    return True, (f"Verbunden! Modelle: {', '.join(models[:5])} "
                  "(kein Vision-Modell erkannt)")
