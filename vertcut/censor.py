"""Авто-цензура и запикивание мата / стоп-слов по таймингам слов Whisper."""
from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Sequence, Tuple

# Базовые корни/слова для защиты от страйков TikTok / Shorts / Reels.
# Включается только явно (censor_enabled=True).
DEFAULT_STEMS: Tuple[str, ...] = (
    # RU мат (основные корни)
    "хуй", "хуя", "хуе", "хуё", "хуи",
    "пизд", "еба", "ебл", "ебу", "ёб", "ебан", "ебат", "наеб", "заеб", "разъеб", "уеб",
    "бляд", "блят", "бля", "сука", "суки", "сучк", "мудак", "мудил", "гандон", "пидор", "пидар",
    # RU триггер-слова площадок
    "смерт", "убийств", "убить", "убил", "суицид", "самоубийств", "наркотик", "террор",
    # EN profanity / trigger words
    "fuck", "shit", "bitch", "asshole", "bastard", "dick", "cunt", "motherfuck",
    "suicide", "kill", "murder",
)

_WORD_CLEAN_RE = re.compile(r"[^\wёЁ]+", re.UNICODE)


def _normalize_token(word: str) -> str:
    return _WORD_CLEAN_RE.sub("", str(word or "")).lower().replace("ё", "е")


def parse_custom_words(raw: str) -> List[str]:
    if not raw:
        return []
    out: List[str] = []
    for part in re.split(r"[,;\n\r]+", str(raw)):
        tok = _normalize_token(part)
        if len(tok) >= 2 and tok not in out:
            out.append(tok)
    return out


def is_censored_word(word: str, custom: Sequence[str] = ()) -> bool:
    tok = _normalize_token(word)
    if len(tok) < 3:
        return False
    for stem in custom:
        if tok == stem or tok.startswith(stem):
            return True
    for stem in DEFAULT_STEMS:
        s = stem.replace("ё", "е")
        if tok == s or (len(s) >= 4 and tok.startswith(s)):
            return True
    return False


def mask_word(word: str) -> str:
    text = str(word or "")
    if not text:
        return text
    # Сохраняем пунктуацию по краям, маскируем буквы: "смерть!" -> "с***!"
    m = re.match(r"^([^\wёЁ]*)([\wёЁ]+)([^\wёЁ]*)$", text, re.UNICODE)
    if not m:
        return "***"
    pre, core, post = m.groups()
    if len(core) <= 2:
        return f"{pre}***{post}"
    return f"{pre}{core[0]}***{post}"


def apply_censor(
    words: Sequence[Dict[str, Any]],
    custom_words: str = "",
    clip_start: float = 0.0,
    pad: float = 0.04,
) -> Tuple[List[Dict[str, Any]], List[Tuple[float, float]]]:
    """Возвращает (замаскированные слова для ASS, слитые интервалы (start, end) в секундах клипа)."""
    custom = parse_custom_words(custom_words)
    masked: List[Dict[str, Any]] = []
    raw_spans: List[Tuple[float, float]] = []

    for w in words or ():
        item = dict(w)
        if is_censored_word(item.get("word") or "", custom):
            item["word"] = mask_word(item.get("word") or "")
            s = max(0.0, float(item.get("start") or 0.0) - float(clip_start) - pad)
            e = max(s + 0.08, float(item.get("end") or 0.0) - float(clip_start) + pad)
            raw_spans.append((round(s, 3), round(e, 3)))
        masked.append(item)

    if not raw_spans:
        return masked, []

    raw_spans.sort(key=lambda x: x[0])
    merged: List[Tuple[float, float]] = [raw_spans[0]]
    for s, e in raw_spans[1:]:
        ps, pe = merged[-1]
        if s <= pe + 0.05:
            merged[-1] = (ps, max(pe, e))
        else:
            merged.append((s, e))
    return masked, merged


def censor_enable_expr(spans: Iterable[Tuple[float, float]]) -> str:
    """Строит FFmpeg-выражение вида between(t,1.200,1.550)+between(t,4.100,4.420)."""
    parts = [f"between(t,{float(s):.3f},{float(e):.3f})" for s, e in spans if float(e) > float(s)]
    return "+".join(parts)
