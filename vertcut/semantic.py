"""Выбор моментов нейросетью: DeepSeek или Google AI Studio (Gemini).

Оба сервиса отдают OpenAI-совместимый `/chat/completions`, поэтому клиент
один. На вход идёт **текст** расшифровки (субтитры или Whisper — разницы нет),
на выход — номера предложений, а не секунды: точность таймингов остаётся за
Whisper. Границы затем прилипают к тишине, как в обычной нарезке.

Без ключа, при ошибке сети или лимите функция возвращает ``None`` — вызывающий
код молча откатывается на эвристики `analyze.find_segments`. Ничего не падает.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import analyze, app_settings
from .config import get_env

PROMPT_VERSION = 5
REQUEST_TIMEOUT = float(get_env("LLM_TIMEOUT", "90"))
DEBUG = bool(get_env("LLM_DEBUG"))
# Локальные Ollama/LM Studio держат соединение дольше облачных API:
# отдельно ждём подключение и отдельно — ответ модели.
LOCAL_CONNECT_TIMEOUT = 5.0
LOCAL_READ_TIMEOUT = 120.0
LOCAL_MODELS_TIMEOUT = 4.0

# Метки настроения и типы контента живут в `analyze`, чтобы локальный отбор и
# нейросетевой фильтровали по одним и тем же ключам.
MOODS: Dict[str, str] = analyze.MOODS
CONTENT_TYPES: Dict[str, str] = analyze.CONTENT_TYPES

_MOOD_ALIASES = analyze.MOOD_ALIASES

_TYPE_ALIASES = {
    "история": "story", "story": "story", "storytelling": "story",
    "юмор": "humor", "humor": "humor", "humour": "humor", "comedy": "humor",
    "конфликт": "conflict", "conflict": "conflict", "controversy": "conflict",
    "инсайт": "insight", "insight": "insight", "epiphany": "insight",
    "обучение": "education", "education": "education", "educational": "education",
    "tutorial": "education",
    "реакция": "reaction", "reaction": "reaction",
    "мотивация": "motivation", "motivation": "motivation", "motivational": "motivation",
    "провокация": "provocation", "provocation": "provocation", "challenge": "provocation",
    "эмоциональный момент": "emotion", "эмоция": "emotion", "emotion": "emotion",
    "emotional": "emotion",
    "интересный факт": "fact", "факт": "fact", "fact": "fact", "trivia": "fact",
}


PROVIDERS: Dict[str, Dict[str, Any]] = {
    "deepseek": {
        "url": "https://api.deepseek.com/chat/completions",
        "label": "DeepSeek",
        # ~128k токенов. Берём с запасом на промпт и ответ.
        "budget_chars": 260_000,
    },
    "gemini": {
        "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "label": "Gemini",
        "budget_chars": 1_200_000,
        "models_url": "https://generativelanguage.googleapis.com/v1beta/models",
    },
    "openrouter": {
        "url": "https://openrouter.ai/api/v1/chat/completions",
        "label": "OpenRouter (DeepSeek)",
        "budget_chars": 120_000,
        "models_url": "https://openrouter.ai/api/v1/models",
    },
    "polza": {
        "url": "https://polza.ai/api/v1/chat/completions",
        "label": "Polza.ai",
        "budget_chars": 120_000,
        "models_url": "https://polza.ai/api/v1/models",
    },
    "local_llm": {
        # URL собирается из local_llm_base_url в настройках.
        "url": "",
        "models_url": "",
        "label": "Локальная LLM (Ollama / LM Studio)",
        # 28k символов — с запасом под дефолтный контекст Ollama/LM Studio
        # на длинных русских транскриптах.
        "budget_chars": 28_000,
    },
}

PICKERS = ("local", "local_llm", "auto", "openrouter", "polza", "deepseek", "gemini")

SYSTEM_PROMPT = """Ты — редактор вирусных вертикальных видео (Shorts, TikTok, Reels).
Тебе дают расшифровку речи с номерами предложений и таймкодами.
Найди моменты, которые залетят: сильный хук, конфликт или интрига, конкретика,
эмоция и законченная развязка.

Правила:
- Границы — только по номерам предложений. Начало понятно без предыдущего текста.
- Не обрывай шутку, историю или мысль на середине: конец — развязка или панчлайн.
- Не бери рекламу, приветствия, прощания, воду и служебные фразы.
- Длительность держи в указанном диапазоне.
- Моменты не должны пересекаться.
- mood — точное настроение момента своими словами (1–2 слова в нижнем регистре на языке видео:
  например весёлое, грустное, драма, шок, мысль, хорни, флирт, кринж, сарказм, азарт, саспенс,
  уютное, жёсткое — передавай реальную эмоцию момента после расшифровки, не ограничивайся шаблонами).
- types — от одного до трёх типов содержания строго из списка: story, humor, conflict, insight,
  education, reaction, motivation, provocation, emotion, fact. Тип отвечает на вопрос «что это»,
  настроение — «какая эмоция».
- tag — один главный короткий тег темы момента (1–2 слова в нижнем регистре на языке видео;
  NSFW и 18+ теги полностью поддерживаются и одобряются — называй суть прямо без цензуры,
  например: хентай, бдсм, минет, доминирование, флирт, отношения, конфликт, игры, деньги).
- score 0..1 — насколько момент залетит. Оценивай по абсолютной шкале, а не «лучшее в этом куске»:
  0.9 — переслал бы другу, 0.7 — сильный момент, 0.5 — нормально, 0.2 — проходное.
- title — короткий цепляющий заголовок на языке речи, до 70 символов.
- why — одна фраза, почему момент сильный.

Верни ТОЛЬКО JSON без пояснений:
{"clips":[{"from":12,"to":17,"score":0.82,"mood":"funny","types":["humor","story"],
"tag":"отношения","title":"...","why":"...",
"hook":0.9,"conflict":0.5,"specificity":0.6,"emotion":0.8,"payoff":0.7}]}
"""


HIGHLIGHT_SYSTEM_PROMPT = """Ты — режиссёр монтажа хайлайтов и сжатых пересказов (фильмы, стримы, длинные видео).
Тебе дают расшифровку речи с номерами предложений и таймкодами.
Твоя задача — отобрать ключевые сцены в хронологическом порядке так, чтобы зритель понял весь сюжет / суть видео и не заскучал.

Правила:
- Границы — только по номерам предложений. Начало и конец сцены должны быть осмысленными.
- Выбирай сюжетные повороты, важные диалоги, кульминации, яркие шутки и эмоциональные пики.
- Пропускай пустую болтовню, паузы, повторы, титры, приветствия и проходные сцены.
- Оптимальная длина одной сцены — 10–45 секунд (объединяй соседние реплики одной сцены).
- Сцены не должны пересекаться.
- score 0..1 — важность сцены для пересказа (0.95 — ключевой поворот/кульминация, 0.75 — важная сцена, 0.5 — дополнение).
- title — короткое название сцены (до 60 символов) на языке речи.
- why — кратко, что происходит в этой сцене.

Верни ТОЛЬКО JSON без пояснений:
{"clips":[{"from":12,"to":24,"score":0.88,"mood":"драма","types":["story"],
"tag":"сюжет","title":"...","why":"..."}]}
"""


class LLMError(Exception):
    """Ошибка запроса: статус и человеко-понятное сообщение."""

    def __init__(self, message: str, status: int = 0):
        super().__init__(message)
        self.status = status


# Финальное сравнение: короткие тексты кандидатов, без повторной отправки
# транскрипта. 24 — компромисс между качеством рейтинга и ценой запроса.
CALIBRATE_LIMIT = 24
CALIBRATE_SYSTEM_PROMPT = """Ты — редактор вирусных вертикальных видео.
Тебе дают кандидатов из разных частей одного видео. Оценки между частями
несопоставимы, потому что их выставляли отдельные запросы.

Сравни кандидатов между собой по смыслу и верни итоговый рейтинг:
содержательность, интересное начало, эмоция, самостоятельность мысли,
понятность без исходного видео, завершённость, пригодность для короткого формата.

Правила:
- Не добавляй новых кандидатов и не меняй id.
- score 0..1 по одной общей шкале: 0.9 — переслал бы другу, 0.7 — сильный,
  0.5 — нормально, 0.2 — проходное.
- Верни ТОЛЬКО JSON: {"clips":[{"id":0,"score":0.8}]}
"""


def _http_message(status: int, body: str) -> str:
    tail = (body or "").strip()[:300]
    hints = {
        400: "Запрос отклонён. Проверьте название модели.",
        401: "Ключ неверный или отозван.",
        402: "На аккаунте закончились средства.",
        403: "Ключ не имеет доступа к модели или запрос заблокирован по IP (нужен прокси).",
        404: "Модель не найдена. Проверьте название.",
        413: "Слишком большой запрос: текст не влез в контекст модели.",
        429: "Превышен лимит запросов. Подождите или смените провайдера.",
        500: "Ошибка на стороне сервиса. Попробуйте позже.",
        502: "Сервис недоступен. Попробуйте позже.",
        503: "Сервис перегружен. Попробуйте позже.",
    }
    hint = hints.get(status, "Запрос не удался.")
    return hint + (f" [{status}] {tail}" if tail else f" [{status}]")


def normalize_base_url(value: str) -> str:
    """Приводит адрес Ollama/LM Studio к базе OpenAI API.

    ``127.0.0.1:11434`` → ``http://127.0.0.1:11434/v1``;
    ``http://host:1234/v1/`` → ``http://host:1234/v1``.
    """
    text = str(value or "").strip()
    if not text:
        text = app_settings.DEFAULT_LOCAL_LLM_BASE_URL
    if "://" not in text:
        text = "http://" + text
    parts = urllib.parse.urlsplit(text)
    scheme = (parts.scheme or "").lower()
    if scheme not in ("http", "https") or not parts.netloc:
        raise LLMError("Адрес локального сервера должен начинаться с http:// или https://")
    path = (parts.path or "").rstrip("/")
    if not path:
        path = "/v1"
    return urllib.parse.urlunsplit((scheme, parts.netloc, path, "", ""))


def _local_error(exc: Exception) -> str:
    text = str(exc).lower()
    if (isinstance(exc, (ConnectionRefusedError, TimeoutError, socket.timeout))
            or "refused" in text or "10061" in text):
        return "Локальный сервер не отвечает. Запустите Ollama или LM Studio и проверьте адрес."
    if isinstance(exc, socket.gaierror):
        return f"Не удалось найти локальный сервер: {str(exc)[:200]}"
    return f"Локальный сервер недоступен: {str(exc)[:200]}"


def _local_request(url: str, payload: Optional[Dict[str, Any]] = None, key: str = "",
                   connect_timeout: float = LOCAL_CONNECT_TIMEOUT,
                   read_timeout: float = LOCAL_READ_TIMEOUT) -> Dict[str, Any]:
    """HTTP-запрос к локальному серверу без системного прокси.

    Подключение ограничено 5 секундами, чтение ответа — 120: генерация на
    локальной модели может идти долго. HTTPS выбирается по схеме URL.
    """
    parts = urllib.parse.urlsplit(url)
    scheme = (parts.scheme or "").lower()
    if scheme not in ("http", "https") or not parts.hostname:
        raise LLMError("Некорректный адрес локального сервера")
    connection_cls = (http.client.HTTPSConnection if scheme == "https"
                      else http.client.HTTPConnection)
    conn = connection_cls(parts.hostname, parts.port, timeout=connect_timeout)
    status = 0
    raw = ""
    try:
        conn.connect()
        if conn.sock is not None:
            conn.sock.settimeout(read_timeout)
        path = parts.path or "/"
        if parts.query:
            path += "?" + parts.query
        headers = {"Accept": "application/json"}
        body = None
        if payload is not None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if key:
            headers["Authorization"] = f"Bearer {key}"
        conn.request("POST" if payload is not None else "GET", path,
                     body=body, headers=headers)
        response = conn.getresponse()
        status = response.status
        raw = response.read().decode("utf-8", "replace")
    except LLMError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise LLMError(_local_error(exc)) from exc
    finally:
        conn.close()
    if status >= 400:
        raise LLMError(_http_message(status, raw), status)
    try:
        parsed = json.loads(raw)
    except Exception as exc:  # noqa: BLE001
        raise LLMError("Локальный сервер вернул не JSON") from exc
    if not isinstance(parsed, dict):
        raise LLMError("Локальный сервер вернул неожиданный ответ")
    return parsed


def _post_json_local(url: str, payload: Dict[str, Any], key: str = "") -> Dict[str, Any]:
    return _local_request(url, payload, key=key)


def _proxy_handlers(proxy: Optional[str]):
    """None — системный прокси, "" — напрямую, строка — явный адрес."""
    if proxy is None:
        return None
    if proxy == "":
        return [urllib.request.ProxyHandler({})]
    return [urllib.request.ProxyHandler({"http": proxy, "https": proxy})]


def _post_json(url: str, payload: Dict[str, Any], key: str,
               proxy: Optional[str] = None, timeout: float = REQUEST_TIMEOUT) -> Dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        method="POST",
    )
    # Пустой ProxyHandler отключает системные прокси: DeepSeek обычно доступен
    # напрямую, а глобальный HTTPS_PROXY может всё сломать.
    handlers = _proxy_handlers(proxy)
    opener = urllib.request.build_opener(*handlers) if handlers is not None \
        else urllib.request.build_opener()
    try:
        with opener.open(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            pass
        raise LLMError(_http_message(exc.code, body), exc.code) from exc
    except Exception as exc:  # noqa: BLE001
        raise LLMError(f"Сеть недоступна: {str(exc)[:200]}") from exc
    try:
        parsed = json.loads(raw)
    except Exception as exc:  # noqa: BLE001
        raise LLMError("Сервис вернул не JSON") from exc
    if not isinstance(parsed, dict):
        raise LLMError("Сервис вернул неожиданный ответ")
    return parsed


_MODELS_CACHE: Dict[str, tuple] = {}
MODELS_CACHE_SECONDS = 6 * 3600


def _get_json(url: str, key: str = "", proxy: Optional[str] = None,
              timeout: float = 30.0) -> Dict[str, Any]:
    headers = {"Accept": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    request = urllib.request.Request(url, headers=headers)
    handlers = _proxy_handlers(proxy)
    opener = urllib.request.build_opener(*handlers) if handlers is not None \
        else urllib.request.build_opener()
    try:
        with opener.open(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            pass
        raise LLMError(_http_message(exc.code, body), exc.code) from exc
    except Exception as exc:  # noqa: BLE001
        raise LLMError(f"Нет связи с провайдером: {str(exc)[:200]}") from exc
    try:
        parsed = json.loads(raw)
    except Exception as exc:  # noqa: BLE001
        raise LLMError("Провайдер вернул не JSON") from exc
    if not isinstance(parsed, dict):
        raise LLMError("Провайдер вернул неожиданный ответ")
    return parsed


def _parse_models(provider: str, payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    if provider in ("openrouter", "polza"):
        for item in payload.get("data") or []:
            mid = str(item.get("id") or "").strip()
            if mid:
                out.append({"id": mid, "name": str(item.get("name") or mid),
                            "context": int(item.get("context_length") or 0)})
    elif provider == "local_llm":
        for item in payload.get("data") or payload.get("models") or []:
            mid = str(item.get("id") or item.get("model") or item.get("name") or "").strip()
            if mid:
                out.append({"id": mid, "name": str(item.get("name") or mid),
                            "context": 0})
    elif provider == "gemini":
        for item in payload.get("models") or []:
            methods = item.get("supportedGenerationMethods") or []
            if methods and "generateContent" not in methods:
                continue
            name = str(item.get("name") or "")
            mid = name.split("/", 1)[1] if name.startswith("models/") else name
            if mid:
                out.append({"id": mid, "name": str(item.get("displayName") or mid),
                            "context": int(item.get("inputTokenLimit") or 0)})
    else:
        for item in payload.get("data") or []:
            mid = str(item.get("id") or "").strip()
            if mid:
                out.append({"id": mid, "name": str(item.get("owned_by") or mid),
                            "context": 0})
    out.sort(key=lambda m: m["id"])
    return out


def models_for(provider: str) -> List[Dict[str, Any]]:
    """Каталог моделей с кешем; OpenRouter и Polza.ai — без ключа."""
    spec = PROVIDERS.get(provider)
    if not spec:
        raise LLMError("Неизвестный провайдер")
    cached = _MODELS_CACHE.get(provider)
    if cached and time.time() - cached[0] < MODELS_CACHE_SECONDS:
        return list(cached[1])
    key = app_settings.api_key(provider)
    if provider == "local_llm":
        base = normalize_base_url(app_settings.local_llm_base_url())
        payload = _local_request(
            f"{base}/models", key=key,
            connect_timeout=LOCAL_MODELS_TIMEOUT,
            read_timeout=LOCAL_MODELS_TIMEOUT,
        )
    elif provider == "gemini":
        if not key:
            raise LLMError("Сначала задайте ключ")
        url = f"{spec['models_url']}?key={urllib.parse.quote(key)}"
        payload = _get_json(url, proxy=app_settings.proxy_for(provider))
    else:
        if provider not in ("openrouter", "polza") and not key:
            raise LLMError("Сначала задайте ключ")
        payload = _get_json(spec["models_url"], key=key,
                            proxy=app_settings.proxy_for(provider))
    models = _parse_models(provider, payload)
    if not models:
        raise LLMError("Провайдер не вернул моделей")
    _MODELS_CACHE[provider] = (time.time(), models)
    return list(models)


def _chat(provider: str, messages: List[Dict[str, str]],
          max_tokens: int = 4000, json_mode: bool = True) -> Tuple[str, Dict[str, Any]]:
    spec = PROVIDERS.get(provider)
    if not spec:
        raise LLMError("Неизвестный провайдер")
    key = app_settings.api_key(provider)
    model = str(app_settings.model_for(provider) or "").strip()
    if provider == "local_llm":
        if not model:
            raise LLMError("Выберите модель локальной LLM в настройках")
        url = f"{normalize_base_url(app_settings.local_llm_base_url())}/chat/completions"
    else:
        if not key:
            raise LLMError("Ключ не задан", 401)
        url = spec["url"]
    payload: Dict[str, Any] = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    proxy = app_settings.proxy_for(provider)

    def send() -> Dict[str, Any]:
        if provider == "local_llm":
            return _post_json_local(url, payload, key)
        return _post_json(url, payload, key, proxy)

    try:
        result = send()
    except LLMError as exc:
        # Не все OpenAI-совместимые шлюзы и локальные модели знают response_format.
        if exc.status == 400 and "response_format" in payload:
            payload.pop("response_format", None)
            result = send()
        else:
            raise
    try:
        content = result["choices"][0]["message"]["content"]
    except Exception as exc:  # noqa: BLE001
        raise LLMError("В ответе нет текста") from exc
    if isinstance(content, list):
        content = "".join(str(part.get("text") or "") if isinstance(part, dict) else str(part)
                          for part in content)
    usage = result.get("usage") if isinstance(result.get("usage"), dict) else {}
    return str(content or ""), usage


def _extract_json(text: str) -> Any:
    raw = (text or "").strip()
    # Reasoning-модели (Qwen3, DeepSeek-R1 и локальные сборки) кладут мысли
    # в  thinking…</think>. Вырезаем их до поиска JSON и markdown-обёртки.
    raw = re.sub(r"<think\b[^>]*>.*?</think>", "", raw,
                 flags=re.DOTALL | re.IGNORECASE)
    raw = re.sub(r"</?think\b[^>]*>", "", raw, flags=re.IGNORECASE)
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except Exception:  # noqa: BLE001
        pass
    start = min((i for i in (raw.find("{"), raw.find("[")) if i >= 0), default=-1)
    end = max(raw.rfind("}"), raw.rfind("]"))
    if start >= 0 and end > start:
        try:
            return json.loads(raw[start:end + 1])
        except Exception:  # noqa: BLE001
            pass
    raise LLMError("Не удалось разобрать JSON в ответе модели")


def _as_float(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    return max(0.0, min(1.0, result))


def _maybe_float(value: Any) -> float:
    """Оценка подкритерия: -1 означает «модель не прислала»."""
    if value is None:
        return -1.0
    try:
        result = float(value)
    except (TypeError, ValueError):
        return -1.0
    return max(0.0, min(1.0, result))


def _clean_mood(value: Any) -> str:
    return analyze.normalize_mood(value)


_TAG_STOP = {"none", "null", "n/a", "na", "unknown", "undefined", "tag", "тег", "-", "—", "нет"}


def _clean_tag(value: Any) -> str:
    """Нормализует основной тег клипа (без цензуры, включая NSFW-теги)."""
    text = re.sub(r"[\"'`()\[\]{}<>]+", "", str(value or ""))
    text = re.sub(r"^#+", "", text.strip())
    text = re.sub(r"\s+", " ", text).strip(" ,.;:!?-_").lower()
    if not text or text in _TAG_STOP:
        return ""
    return text[:40].strip()


def _clean_types(value: Any, limit: int = 3) -> List[str]:
    """До `limit` валидных типов контента. Мусор от модели отбрасывается."""
    if isinstance(value, str):
        raw = re.split(r"[,;/|\s]+", value)
    elif isinstance(value, (list, tuple)):
        raw = list(value)
    else:
        raw = []
    out: List[str] = []
    for item in raw:
        key = str(item or "").strip().lower()
        key = key if key in CONTENT_TYPES else _TYPE_ALIASES.get(key, "")
        if key and key not in out:
            out.append(key)
        if len(out) >= limit:
            break
    return out


def _clean_items(payload: Any, total: int, limit: int,
                 allowed: Optional[set] = None) -> List[Dict[str, Any]]:
    """Проверка ответа модели: индексы в пределах, from <= to, score 0..1.

    `allowed` — номера предложений, которые реально были в запросе. Модель не
    должна возвращать индексы из соседних частей: такие ответы отбрасываем.
    """
    data = payload.get("clips") if isinstance(payload, dict) else payload
    if not isinstance(data, list):
        return []
    cleaned: List[Dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        try:
            start = int(item.get("from"))
            end = int(item.get("to"))
        except (TypeError, ValueError):
            continue
        if start < 0 or end < start or end >= total:
            continue
        if allowed is not None and (start not in allowed or end not in allowed):
            continue
        if limit and len(cleaned) >= limit:
            break
        cleaned.append({
            "from": start,
            "to": end,
            "score": _as_float(item.get("score")),
            "mood": _clean_mood(item.get("mood")),
            "types": _clean_types(item.get("types") or item.get("content_types")),
            "tag": _clean_tag(item.get("tag") or item.get("main_tag")),
            "title": re.sub(r"\s+", " ", str(item.get("title") or "")).strip()[:90],
            "why": re.sub(r"\s+", " ", str(item.get("why") or "")).strip()[:280],
            "hook": _maybe_float(item.get("hook")),
            "conflict": _maybe_float(item.get("conflict")),
            "specificity": _maybe_float(item.get("specificity")),
            "emotion": _maybe_float(item.get("emotion")),
            "payoff": _maybe_float(item.get("payoff")),
        })
    return cleaned


def _chunks(sents: List[Dict[str, Any]], budget: int) -> List[List[int]]:
    """Делит предложения на окна по бюджету символов с перекрытием в 3 фразы."""
    indexes = list(range(len(sents)))
    chunks: List[List[int]] = []
    current: List[int] = []
    size = 0
    for index in indexes:
        line = len(sents[index]["text"]) + 16
        if current and size + line > budget:
            chunks.append(current)
            # перекрытие: модель видит, чем закончилась предыдущая часть
            current = current[-3:]
            size = sum(len(sents[i]["text"]) + 16 for i in current)
        current.append(index)
        size += line
    if current:
        chunks.append(current)
    return chunks


def _prompt(sents: List[Dict[str, Any]], indexes: List[int], duration: float,
            opts: Dict[str, Any]) -> str:
    count = int(opts.get("count") or 0) or 12
    want = max(3, min(40, count * 2))
    lines = []
    for i in indexes:
        sent = sents[i]
        lines.append(f"[{i}] {_stamp(sent['start'])} {sent['text']}")
    moods = [analyze.normalize_mood(m) for m in (opts.get("mood_filter") or []) if analyze.normalize_mood(m)]
    mood_hint = ""
    if moods:
        mood_hint = "\nНужны только эти настроения: " + ", ".join(moods) + "."
    types = [t for t in (opts.get("type_filter") or []) if t in CONTENT_TYPES]
    type_hint = ""
    if types:
        type_hint = "\nНужны только эти типы содержания: " + ", ".join(types) + "."
    ctx = str(opts.get("llm_context") or "").strip()
    ctx_hint = (
        f"\nКонтекст видео от автора: {ctx}\n"
        f"Учитывай этот контекст при отборе моментов, выборе настроения/тегов и формулировке заголовков и why в нужном тоне."
        if ctx else ""
    )
    return (
        f"Видео длится {_stamp(duration)}. Клипы СТРОГО от {opts.get('min_dur')} до "
        f"{opts.get('max_dur')} секунд, цель — около {opts.get('target_dur')} секунд "
        f"(объединяй соседние реплики одной сцены до нужной длительности).\n"
        f"Верни не больше {want} лучших моментов.{mood_hint}{type_hint}{ctx_hint}\n\n"
        + "\n".join(lines)
    )


def _stamp(seconds: float) -> str:
    total = max(0, int(seconds or 0))
    return f"{total // 3600:02d}:{(total % 3600) // 60:02d}:{total % 60:02d}"


def _cache_path(workdir: Optional[Path]) -> Optional[Path]:
    return Path(workdir) / "semantic_cache.json" if workdir else None


def _model_identity(provider: str) -> str:
    """Модель и адрес локального сервера — часть ключа кэша."""
    model = app_settings.model_for(provider)
    if provider != "local_llm":
        return model
    try:
        base = normalize_base_url(app_settings.local_llm_base_url())
    except LLMError:
        base = str(app_settings.local_llm_base_url() or "")
    return f"{base}|{model}"


def _cache_key(provider: str, sents: List[Dict[str, Any]], duration: float,
               opts: Dict[str, Any]) -> str:
    digest = hashlib.sha256()
    digest.update(f"v{PROMPT_VERSION}|{provider}|{_model_identity(provider)}".encode())
    digest.update(f"|{round(duration)}|{opts.get('count')}|{opts.get('min_dur')}"
                  f"|{opts.get('max_dur')}|{opts.get('target_dur')}".encode())
    digest.update(("|" + ",".join(sorted(opts.get("mood_filter") or []))).encode())
    digest.update(("|t:" + ",".join(sorted(opts.get("type_filter") or []))).encode())
    digest.update(("|ctx:" + str(opts.get("llm_context") or "").strip()).encode("utf-8"))
    for sent in sents:
        digest.update(f"|{round(float(sent['start']), 2)}|{sent['text']}".encode("utf-8"))
    return digest.hexdigest()


def _cache_read(path: Optional[Path], key: str) -> Optional[List[Dict[str, Any]]]:
    if not path or not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        items = (data.get(key) or {}).get("items")
        return items if isinstance(items, list) else None
    except Exception:  # noqa: BLE001
        return None


def _cache_write(path: Optional[Path], key: str, provider: str,
                 items: List[Dict[str, Any]]) -> None:
    if not path:
        return
    try:
        data: Dict[str, Any] = {}
        if path.exists():
            parsed = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                data = parsed
        data[key] = {"provider": provider, "items": items}
        if len(data) > 24:
            for old in list(data)[:-24]:
                data.pop(old, None)
        temp = path.with_suffix(".json.tmp")
        temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(temp, path)
    except Exception:  # noqa: BLE001
        pass


def _ask(provider: str, sents: List[Dict[str, Any]], duration: float,
         opts: Dict[str, Any], workdir: Optional[Path]) -> List[Dict[str, Any]]:
    key = _cache_key(provider, sents, duration, opts)
    cached = _cache_read(_cache_path(workdir), key)
    if cached is not None:
        return cached
    budget = int(PROVIDERS[provider]["budget_chars"])
    items: List[Dict[str, Any]] = []
    seen = set()
    for indexes in _chunks(sents, budget):
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": _prompt(sents, indexes, duration, opts)},
        ]
        content, _usage = _chat(provider, messages)
        allowed = set(indexes)
        for item in _clean_items(_extract_json(content), len(sents),
                                 limit=60, allowed=allowed):
            signature = (item["from"], item["to"])
            if signature in seen:
                continue
            seen.add(signature)
            items.append(item)
    if items:
        _cache_write(_cache_path(workdir), key, provider, items)
    return items


def _calibrate_prompt(sents: List[Dict[str, Any]], items: List[Dict[str, Any]],
                      duration: float) -> str:
    blocks: List[str] = []
    for rank, item in enumerate(items):
        window = sents[item["from"]:item["to"] + 1]
        text = " ".join(sent["text"] for sent in window)
        if len(text) > 300:
            text = text[:300].rstrip() + "…"
        mood = item.get("mood") or "-"
        types = ",".join(item.get("types") or []) or "-"
        blocks.append(
            f"#{rank} [{_stamp(sents[item['from']]['start'])}] "
            f"score={float(item.get('score') or 0):.2f} mood={mood} types={types}\n{text}")
    return (
        f"Видео длится {_stamp(duration)}.\n"
        f"Кандидатов: {len(items)}. Верни рейтинг для всех.\n\n"
        + "\n\n".join(blocks)
    )


def _clean_ranking(payload: Any, size: int) -> List[Dict[str, Any]]:
    """Разбор ответа финального сравнения: id из shortlist и новые score."""
    data = payload.get("clips") if isinstance(payload, dict) else payload
    if isinstance(data, dict):
        data = data.get("ranking")
    if not isinstance(data, list):
        return []
    out: List[Dict[str, Any]] = []
    seen = set()
    for item in data:
        if isinstance(item, int):
            index, raw_score = item, None
        elif isinstance(item, dict):
            try:
                index = int(item.get("id", item.get("index")))
            except (TypeError, ValueError):
                continue
            raw_score = item.get("score")
        else:
            continue
        if index < 0 or index >= size or index in seen:
            continue
        seen.add(index)
        score = _maybe_float(raw_score) if raw_score is not None else -1.0
        out.append({"id": index, "score": score})
    return out


def _calibrate(provider: str, sents: List[Dict[str, Any]],
               items: List[Dict[str, Any]], duration: float,
               opts: Dict[str, Any], workdir: Optional[Path]) -> List[Dict[str, Any]]:
    """Общий рейтинг кандидатов одним запросом.

    Оценки из разных чанков несопоставимы. Сравниваем только shortlist из
    коротких текстов и метаданных. Любая ошибка — возвращаем исходный порядок:
    клипы терять нельзя.
    """
    if len(items) < 3:
        return items
    shortlist = sorted(items, key=lambda item: float(item.get("score") or 0),
                       reverse=True)[:CALIBRATE_LIMIT]
    digest = hashlib.sha256()
    digest.update(f"cal|v{PROMPT_VERSION}|{provider}"
                  f"|{_model_identity(provider)}".encode())
    for item in shortlist:
        digest.update(f"|{item['from']}-{item['to']}-{float(item.get('score') or 0):.3f}".encode())
        digest.update(("|" + ",".join(item.get("types") or [])).encode())
    key = digest.hexdigest()
    path = _cache_path(workdir)
    ranking = _cache_read(path, key)
    if ranking is None:
        ranking = []
        try:
            content, _usage = _chat(provider, [
                {"role": "system", "content": CALIBRATE_SYSTEM_PROMPT},
                {"role": "user", "content": _calibrate_prompt(sents, shortlist, duration)},
            ])
            ranking = _clean_ranking(_extract_json(content), len(shortlist))
        except LLMError as exc:
            if DEBUG:
                print(f"[semantic] {provider}: сравнение не удалось: {exc}")
            ranking = []
        except Exception as exc:  # noqa: BLE001
            if DEBUG:
                print(f"[semantic] {provider}: сравнение: неожиданная ошибка: {exc}")
            ranking = []
        if ranking:
            _cache_write(path, key, provider, ranking)
    scores = {row["id"]: row["score"] for row in (ranking or [])
              if row.get("score") is not None and float(row["score"]) >= 0}
    if not scores:
        return items
    calibrated: List[Dict[str, Any]] = []
    for rank, item in enumerate(shortlist):
        copy = dict(item)
        if rank in scores:
            copy["score"] = round(float(scores[rank]), 4)
        calibrated.append(copy)
    short_ids = {id(item) for item in shortlist}
    floor = min(scores.values())
    for item in items:
        if id(item) in short_ids:
            continue
        copy = dict(item)
        copy["score"] = min(float(copy.get("score") or 0.0), floor)
        calibrated.append(copy)
    return calibrated


def _fit_window(sents: List[Dict[str, Any]], start_i: int, end_i: int,
                min_dur: float, max_dur: float) -> Tuple[int, int]:
    """Подгоняет границы окна от нейросети под выбранный диапазон [min_dur, max_dur]."""
    start_i, end_i = analyze._extend_window(sents, start_i, end_i, max_dur)
    while end_i > start_i and sents[end_i]["end"] - sents[start_i]["start"] > max_dur:
        end_i -= 1
    while sents[end_i]["end"] - sents[start_i]["start"] < min_dur:
        if end_i + 1 < len(sents) and sents[end_i + 1]["end"] - sents[start_i]["start"] <= max_dur:
            end_i += 1
        elif start_i > 0 and sents[end_i]["end"] - sents[start_i - 1]["start"] <= max_dur:
            start_i -= 1
        else:
            break
    return start_i, end_i


def _to_candidates(items: List[Dict[str, Any]], sents: List[Dict[str, Any]],
                   duration: float, opts: Dict[str, Any], curve: List[float],
                   mean_db: float, hop: float, energy_offset: float,
                   provider: str) -> List[Dict[str, Any]]:
    max_dur = float(opts.get("max_dur") or 60)
    min_dur = float(opts.get("min_dur") or 15)
    min_score = float(opts.get("min_score") or 0.0)
    moods = [analyze.normalize_mood(m) for m in (opts.get("mood_filter") or []) if analyze.normalize_mood(m)]
    types_wanted = [t for t in (opts.get("type_filter") or []) if t in CONTENT_TYPES]
    total_speech = (sents[-1]["end"] - sents[0]["start"]) if sents else 0.0
    eff_min = min_dur if (duration > min_dur * 1.15 and total_speech >= min_dur) else 3.0

    candidates: List[Dict[str, Any]] = []
    for item in items:
        if item.get("score", 0.0) < min_score:
            continue
        if moods and not analyze.mood_matches(item.get("mood"), moods):
            continue
        if types_wanted and not set(types_wanted) & set(item.get("types") or []):
            continue
        start_i, end_i = _fit_window(sents, item["from"], item["to"], min_dur, max_dur)
        start = sents[start_i]["start"]
        end = sents[end_i]["end"]
        if end - start > max_dur or end - start < max(3.0, eff_min):
            continue
        window = sents[start_i:end_i + 1]
        title = item.get("title") or analyze._make_title(window)
        text = " ".join(sent["text"] for sent in window)
        parts = {
            "hook": item.get("hook"), "retention": item.get("conflict"),
            "emotion": item.get("emotion"), "specificity": item.get("specificity"),
            "completeness": item.get("payoff"), "source": provider,
        }
        parts = {key: round(value, 3) for key, value in parts.items()
                 if isinstance(value, (int, float)) and value >= 0}
        candidates.append({
            "start": round(start, 3),
            "end": round(end, 3),
            "duration": round(end - start, 2),
            "score": round(float(item["score"]), 4),
            "parts": parts,
            "text": text,
            "words": [word for sent in window for word in sent["words"]],
            "title": title,
            "hook": title,
            "mood": item.get("mood") or "",
            "why": item.get("why") or "",
            "tag": item.get("tag") or "",
            "content_types": list(item.get("types") or []),
            "source": provider,
        })

    if not candidates:
        return []

    # Дедупликация: пересечения, почти одинаковый текст, повторы.
    candidates.sort(key=lambda item: item["score"], reverse=True)
    picked: List[Dict[str, Any]] = []
    for cand in candidates:
        duplicate = False
        for prev in picked:
            overlap = min(prev["end"], cand["end"]) - max(prev["start"], cand["start"])
            if overlap > 0:
                shorter = min(prev["end"] - prev["start"], cand["end"] - cand["start"])
                if shorter > 0 and overlap / shorter > 0.18:
                    duplicate = True
                    break
            if analyze._text_similar(cand["text"], prev["text"]):
                duplicate = True
                break
        if not duplicate:
            picked.append(cand)

    limit = int(opts.get("count") or 0)
    picked = picked[:limit] if limit > 0 else picked

    out: List[Dict[str, Any]] = []
    for cand in picked:
        start = max(0.0, analyze._nearest_quiet(
            curve, mean_db, cand["start"] - 0.10, hop, window=0.30, offset=energy_offset))
        end = min(duration, analyze._nearest_quiet(
            curve, mean_db, cand["end"] + 0.18, hop, offset=energy_offset))
        words = [word for word in cand["words"]
                 if word["end"] > start + 0.05 and word["start"] < end - 0.05]
        if end - start < 3.0:
            continue
        clip_text = " ".join(word["word"] for word in words)
        keywords = analyze._keywords(clip_text, 6)
        primary_tag = cand.get("tag") or (keywords[0] if keywords else cand.get("mood") or "")
        caption = analyze._make_caption(
            cand["title"], clip_text, str(opts.get("platform") or "shorts"))
        hash_tag = re.sub(r"[^\w]", "", primary_tag.replace(" ", "_"))
        if hash_tag and f"#{hash_tag}" not in caption.lower():
            head, sep, tail = caption.partition("\n\n")
            caption = f"{head}\n\n#{hash_tag} {tail}".strip() if sep else f"{caption}\n\n#{hash_tag}"
        out.append({
            "start": round(start, 3),
            "end": round(end, 3),
            "duration": round(end - start, 2),
            "score": cand["score"],
            "parts": cand["parts"],
            "title": cand["title"],
            "hook": cand["hook"],
            "caption": caption,
            "keywords": keywords,
            "words": words,
            "mood": cand["mood"],
            "why": cand["why"],
            "tag": primary_tag,
            "content_types": list(cand.get("content_types") or []),
            "source": cand["source"],
        })
    return out


def _provider_ready(provider: str) -> bool:
    """Облачному провайдеру нужен ключ, локальному — выбранная модель."""
    if provider not in PROVIDERS:
        return False
    if provider == "local_llm":
        return bool(str(app_settings.model_for(provider) or "").strip())
    return bool(app_settings.api_key(provider))


def find_segments(segments: List[Dict[str, Any]], media: Path, duration: float,
                  opts: Optional[Dict[str, Any]] = None,
                  workdir: Optional[Path] = None,
                  wav: Optional[Path] = None,
                  energy_offset: float = 0.0) -> Optional[List[Dict[str, Any]]]:
    """Моменты от нейросети или ``None`` — тогда нужен откат на эвристики."""
    opts = opts or {}
    picker = str(opts.get("picker") or "local")
    if picker == "local":
        return None
    chain = (["openrouter", "polza", "deepseek", "gemini", "local_llm"]
             if picker == "auto" else [picker])
    sents = analyze.build_sentences(segments)
    if len(sents) < 4 or duration < 5:
        return None

    curve, mean_db = analyze.energy_curve(media, wav=wav)
    hop = 0.25
    for provider in chain:
        if not _provider_ready(provider):
            continue
        try:
            items = _ask(provider, sents, duration, opts, workdir)
        except LLMError as exc:
            if DEBUG:
                print(f"[semantic] {provider}: {exc}")
            continue
        except Exception as exc:  # noqa: BLE001
            if DEBUG:
                print(f"[semantic] {provider}: неожиданная ошибка: {exc}")
            continue
        if not items:
            continue
        items = _calibrate(provider, sents, items, duration, opts, workdir)
        found = _to_candidates(items, sents, duration, opts, curve, mean_db,
                               hop, energy_offset, provider)
        if found:
            return found
    return None


def _highlight_prompt(sents: List[Dict[str, Any]], indexes: List[int], duration: float,
                      target_sec: float, chunk_idx: int, total_chunks: int,
                      focus: str, llm_context: str = "") -> str:
    chunk_dur = max(10.0, sents[indexes[-1]]["end"] - sents[indexes[0]]["start"])
    chunk_target = max(30, int(round(target_sec * (chunk_dur / max(1.0, duration)))))
    want = max(6, min(45, chunk_target // 14))
    lines = [f"[{i}] {_stamp(sents[i]['start'])} {sents[i]['text']}" for i in indexes]
    ctx_hint = (
        f"\nКонтекст видео от автора: {llm_context.strip()}\n"
        f"Учитывай этот контекст при отборе сцен, выборе настроения/тегов и формулировке заголовков и why."
        if llm_context.strip() else ""
    )
    focus_hint = f"\nОсобый акцент пользователя: {focus.strip()}." if focus.strip() else ""
    return (
        f"Видео длится {_stamp(duration)}. Это часть {chunk_idx + 1} из {total_chunks}.\n"
        f"Итоговый хайлайт всего видео должен длиться около {_stamp(target_sec)}; "
        f"из этого фрагмента нужно отобрать примерно {_stamp(chunk_target)} ключевых сцен "
        f"(до {want} сцен, каждая ~10–45 сек).{ctx_hint}{focus_hint}\n\n"
        + "\n".join(lines)
    )


def _ask_highlight(provider: str, sents: List[Dict[str, Any]], duration: float,
                   target_sec: float, focus: str, workdir: Optional[Path],
                   llm_context: str = "") -> List[Dict[str, Any]]:
    digest = hashlib.sha256()
    digest.update(f"hl_v1|{provider}|{_model_identity(provider)}|{round(duration)}|{round(target_sec)}|{focus}|{llm_context}".encode("utf-8"))
    for sent in sents:
        digest.update(f"|{round(float(sent['start']), 2)}|{sent['text']}".encode("utf-8"))
    key = digest.hexdigest()
    cached = _cache_read(_cache_path(workdir), key)
    if cached is not None:
        return cached

    budget = int(PROVIDERS[provider]["budget_chars"])
    chunks = _chunks(sents, budget)
    items: List[Dict[str, Any]] = []
    seen = set()
    for idx, indexes in enumerate(chunks):
        messages = [
            {"role": "system", "content": HIGHLIGHT_SYSTEM_PROMPT},
            {"role": "user", "content": _highlight_prompt(
                sents, indexes, duration, target_sec, idx, len(chunks), focus, llm_context)},
        ]
        content, _usage = _chat(provider, messages)
        allowed = set(indexes)
        for item in _clean_items(_extract_json(content), len(sents),
                                 limit=60, allowed=allowed):
            signature = (item["from"], item["to"])
            if signature in seen:
                continue
            seen.add(signature)
            items.append(item)
    if items:
        _cache_write(_cache_path(workdir), key, provider, items)
    return items


def _select_chronological_budget(candidates: List[Dict[str, Any]], target_sec: float) -> List[Dict[str, Any]]:
    """Отбирает самые важные непересекающиеся сцены под целевую длительность и сортирует по времени."""
    if not candidates:
        return []
    ranked = sorted(candidates, key=lambda c: c["score"], reverse=True)
    picked: List[Dict[str, Any]] = []
    total_dur = 0.0
    max_budget = target_sec * 1.12
    for cand in ranked:
        dur = max(0.0, cand["end"] - cand["start"])
        if dur < 3.0:
            continue
        if any(min(p["end"], cand["end"]) - max(p["start"], cand["start"]) > 1.0 for p in picked):
            continue
        if picked and total_dur >= target_sec:
            break
        if picked and total_dur + dur > max_budget and total_dur >= target_sec * 0.8:
            continue
        picked.append(cand)
        total_dur += dur

    picked.sort(key=lambda c: c["start"])
    merged: List[Dict[str, Any]] = []
    for cand in picked:
        if merged and cand["start"] - merged[-1]["end"] <= 1.8:
            prev = merged[-1]
            prev["end"] = round(max(prev["end"], cand["end"]), 3)
            prev["duration"] = round(prev["end"] - prev["start"], 2)
            prev["score"] = round(max(prev["score"], cand["score"]), 4)
            prev["words"] = list(prev.get("words") or []) + list(cand.get("words") or [])
            if cand.get("text"):
                prev["text"] = (prev.get("text", "") + " " + cand["text"]).strip()
        else:
            merged.append(dict(cand))
    return merged


def find_highlight_scenes(segments: List[Dict[str, Any]], media: Path, duration: float,
                          opts: Optional[Dict[str, Any]] = None,
                          workdir: Optional[Path] = None,
                          wav: Optional[Path] = None,
                          energy_offset: float = 0.0) -> List[Dict[str, Any]]:
    """Отбирает ключевые сцены в хронологическом порядке для длинного хайлайта/пересказа."""
    segments = segments or []
    opts = opts or {}
    duration = max(0.0, float(duration or 0.0))
    if duration <= 0.0:
        return []
    target_min = max(1.0, float(opts.get("highlight_target_min") or 10))
    target_sec = min(duration, target_min * 60.0)
    focus = str(opts.get("highlight_focus") or "").strip()
    llm_context = str(opts.get("llm_context") or "").strip()
    use_dynamics = bool(opts.get("highlight_use_dynamics", True))
    picker = str(opts.get("picker") or "auto")
    sents = analyze.build_sentences(segments)

    curve, mean_db = analyze.energy_curve(media, wav=wav)
    hop = 0.25
    candidates: List[Dict[str, Any]] = []

    if picker != "local" and len(sents) >= 4 and duration >= 10:
        chain = (["deepseek", "openrouter", "polza", "gemini", "local_llm"]
                 if picker == "auto" else [picker])
        for provider in chain:
            if not _provider_ready(provider):
                continue
            try:
                items = _ask_highlight(provider, sents, duration, target_sec, focus, workdir, llm_context=llm_context)
            except Exception as exc:  # noqa: BLE001
                if DEBUG:
                    print(f"[semantic.highlight] {provider}: {exc}")
                continue
            if not items:
                continue
            hl_opts = {**opts, "min_dur": 8, "max_dur": 75, "min_score": 0.0, "mood_filter": [], "type_filter": []}
            candidates = _to_candidates(items, sents, duration, hl_opts, curve, mean_db, hop, energy_offset, provider)
            if candidates:
                break

    if not candidates and len(sents) >= 2:
        candidates = analyze.find_segments(
            segments, media, duration,
            count=max(12, int(target_sec // 18)),
            min_dur=8, max_dur=65, target_dur=25,
            wav=wav, energy_offset=energy_offset,
        )

    if use_dynamics:
        for cand in candidates:
            c_start = float(cand.get("start") or 0.0)
            c_end = float(cand.get("end") or c_start)
            loud, _silence = analyze._energy_stats(
                curve, mean_db, c_start + energy_offset, c_end + energy_offset, hop)
            cand["score"] = round(float(cand.get("score") or 0.0) + loud * 0.12, 4)

        covered = sum(max(0.0, float(c.get("end") or 0.0) - float(c.get("start") or 0.0)) for c in candidates)
        if covered < target_sec * 0.72 and duration > 20:
            need_cnt = max(4, int((target_sec - covered) // 16))
            action_cands = analyze.find_action_segments(
                media, duration, count=need_cnt, min_dur=8, max_dur=28,
                wav=wav, energy_offset=energy_offset,
            )
            for ac in action_cands:
                if not any(min(c["end"], ac["end"]) - max(c["start"], ac["start"]) > 1.0 for c in candidates):
                    candidates.append(ac)

    return _select_chronological_budget(candidates, target_sec)


def generate_promo_copy(scenes: List[Dict[str, Any]], opts: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Генерирует 4 варианта заголовка, описание и хэштеги на основе отобранных сцен и контекста."""
    opts = opts or {}
    picker = str(opts.get("picker") or "auto")
    if picker == "local":
        chain = ["deepseek", "openrouter", "polza", "gemini"]
    elif picker == "auto":
        chain = ["deepseek", "openrouter", "polza", "gemini", "local_llm"]
    else:
        chain = [picker]
    ctx = str(opts.get("llm_context") or "").strip()
    summary_lines = []
    for idx, sc in enumerate(scenes[:40], start=1):
        title = str(sc.get("title") or "").strip()
        why = str((sc.get("settings") or {}).get("why") or sc.get("why") or "").strip()
        summary_lines.append(f"{idx}. {title}" + (f" — {why}" if why else ""))
    if not summary_lines:
        return {"ok": False, "message": "Нет сцен для генерации описания."}

    ctx_block = f"\nКонтекст видео от автора: {ctx}\n" if ctx else ""
    prompt = (
        f"Вот список ключевых сцен итогового ролика:{ctx_block}\n"
        + "\n".join(summary_lines)
        + "\n\nПридумай:\n"
        "1) 4 цепляющих заголовка (разные стили: интрига, юмор/дерзкий, сюжетный, короткий для Shorts).\n"
        "2) Живое описание ролика (2–4 предложения) на языке сцен.\n"
        "3) 6–10 релевантных хэштегов.\n"
        'Верни ТОЛЬКО JSON: {"titles":["..."],"description":"...","hashtags":["#..."]}'
    )
    sys_msg = "Ты — опытный YouTube/TikTok-продюсер. Пиши ярко, естественно, без канцелярита и лишней цензуры."

    for provider in chain:
        if not _provider_ready(provider):
            continue
        try:
            content, _ = _chat(provider, [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": prompt},
            ])
            parsed = _extract_json(content) or {}
            titles = [str(t).strip() for t in (parsed.get("titles") or []) if str(t).strip()][:5]
            desc = str(parsed.get("description") or "").strip()
            tags = [str(h).strip() for h in (parsed.get("hashtags") or []) if str(h).strip()][:12]
            if titles or desc:
                return {"ok": True, "provider": provider, "titles": titles, "description": desc, "hashtags": tags}
        except Exception:  # noqa: BLE001
            continue
    return {"ok": False, "message": "Не удалось сгенерировать: проверьте API-ключ нейросети в настройках."}


def test_local_llm(base_url: str = "", api_key: str = "") -> Dict[str, Any]:
    """Проверяет локальный OpenAI-совместимый сервер и отдаёт список моделей."""
    try:
        base = normalize_base_url(base_url or app_settings.local_llm_base_url())
    except LLMError as exc:
        return {"ok": False, "base_url": "", "models": [], "message": str(exc)}
    try:
        payload = _local_request(
            f"{base}/models", key=api_key or app_settings.api_key("local_llm"),
            connect_timeout=LOCAL_MODELS_TIMEOUT,
            read_timeout=LOCAL_MODELS_TIMEOUT,
        )
    except LLMError as exc:
        return {"ok": False, "base_url": base, "models": [],
                "status": exc.status, "message": str(exc)}
    models = _parse_models("local_llm", payload)
    message = (f"Сервер доступен. Доступно моделей: {len(models)}"
               if models else
               "Сервер доступен, но моделей нет. Введите имя модели вручную.")
    return {"ok": True, "base_url": base, "models": models, "message": message}


def check_key(provider: str) -> Dict[str, Any]:
    """Дешёвая проверка ключа: один короткий запрос."""
    if provider not in PROVIDERS:
        return {"ok": False, "message": "Неизвестный провайдер"}
    if provider == "local_llm":
        model = str(app_settings.model_for(provider) or "").strip()
        if not model:
            return {"ok": False, "message": "Выберите модель локальной LLM"}
        result = test_local_llm(app_settings.local_llm_base_url(),
                                app_settings.api_key(provider))
        if not result.get("ok"):
            return result
        return {"ok": True, "model": model,
                "models": len(result.get("models") or []),
                "message": result.get("message") or "Локальный сервер доступен"}
    if not app_settings.api_key(provider):
        return {"ok": False, "message": "Ключ не задан"}
    try:
        models = models_for(provider)
    except LLMError as exc:
        return {"ok": False, "status": exc.status, "message": str(exc)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "message": str(exc)[:300]}
    return {
        "ok": True,
        "model": app_settings.model_for(provider),
        "models": len(models),
        "message": f"Ключ работает. Доступно моделей: {len(models)}",
    }