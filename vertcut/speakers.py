"""Диаризация двух собеседников по отдельным аудиодорожкам.

Подкасты часто пишутся с двумя микрофонами: у видео есть две вшитые
аудиодорожки, по одной на человека. Сравнение их громкости даёт смену
говорящего без нейросетей и без скачивания моделей. Модуль держит чистые
функции отдельно от ffmpeg, чтобы их можно было проверять юнит-тестами.
"""
from __future__ import annotations

import array
import math
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .config import ffmpeg
from .utils import subprocess_kwargs

WINDOW = 0.2
RATE = 8000
SILENCE_DB = -55.0
MARGIN_DB = 3.0
MIN_TURN = 0.35
MERGE_GAP = 0.25

Turn = Tuple[float, float, str]


def rms_levels(pcm: bytes, rate: int = RATE, window: float = WINDOW,
               *, floor: float = -90.0) -> List[float]:
    """Громкость окон PCM s16le mono в dBFS.

    Нулевая тишина даёт ``floor``, полная шкала — около 0 dB. Окна считаются
    от начала буфера; последнее неполное окно тоже учитывается.
    """
    rate = max(1000, int(rate or RATE))
    step = max(1, int(rate * max(0.02, float(window or WINDOW))))
    usable = len(pcm or b"") - len(pcm or b"") % 2
    samples = array.array("h")
    samples.frombytes(bytes(pcm[:usable]))
    levels: List[float] = []
    for begin in range(0, len(samples), step):
        chunk = samples[begin:begin + step]
        if not chunk:
            continue
        total = 0.0
        for value in chunk:
            total += float(value) * float(value)
        rms = math.sqrt(total / len(chunk))
        db = 20.0 * math.log10(max(rms, 1e-6) / 32768.0)
        levels.append(max(float(floor), db))
    return levels


def _run_pcm(source: Path, track: int, start: float, duration: float,
             rate: int) -> bytes:
    cmd = [ffmpeg(), "-hide_banner", "-v", "error",
           "-ss", f"{max(0.0, float(start)):.3f}",
           "-t", f"{max(0.0, float(duration)):.3f}",
           "-i", str(source),
           "-map", f"0:a:{max(0, int(track))}",
           "-vn", "-sn", "-dn", "-ac", "1", "-ar", str(int(rate)),
           "-f", "s16le", "-"]
    proc = subprocess.run(cmd, capture_output=True,
                          timeout=max(30, int(duration * 2) + 10),
                          **subprocess_kwargs())
    if proc.returncode != 0:
        return b""
    return proc.stdout or b""


def read_levels(source: Path, track: int, start: float, end: float,
                *, rate: int = RATE, window: float = WINDOW) -> List[float]:
    """Громкость одной дорожки на отрезке; ошибки ffmpeg дают пустой список."""
    duration = float(end) - float(start)
    if duration <= 0.2:
        return []
    pcm = _run_pcm(Path(source), int(track), float(start), duration, int(rate))
    if not pcm:
        return []
    return rms_levels(pcm, rate, window)


def turns_from_levels(levels_a: Sequence[float], levels_b: Sequence[float],
                      window: float = WINDOW, start: float = 0.0,
                      *, margin: float = MARGIN_DB, min_turn: float = MIN_TURN,
                      gap: float = MERGE_GAP,
                      floor: float = SILENCE_DB) -> List[Turn]:
    """Кто говорил и когда, по громкости двух дорожек.

    Пока разница громкости меньше ``margin``, остаётся предыдущий говорящий:
    так короткие всплески и эхо не дёргают картинку. Тишина закрывает реплику
    только после ``gap`` секунд. Реплики короче ``min_turn`` выбрасываются.
    """
    window = max(0.02, float(window or WINDOW))
    count = min(len(levels_a or []), len(levels_b or []))
    runs: List[Tuple[int, int, str]] = []
    active: Optional[str] = None
    first = 0
    last_voice = 0
    for index in range(count):
        a = float(levels_a[index])
        b = float(levels_b[index])
        voice: Optional[str] = None
        if max(a, b) >= floor:
            if a - b >= margin:
                voice = "A"
            elif b - a >= margin:
                voice = "B"
            else:
                voice = active
        if voice is not None:
            if active != voice:
                if active is not None:
                    runs.append((first, index, active))
                active = voice
                first = index
            last_voice = index
        elif active is not None and index - last_voice >= max(1, int(round(gap / window))):
            runs.append((first, last_voice + 1, active))
            active = None
    if active is not None:
        runs.append((first, last_voice + 1, active))

    spans: List[Turn] = []
    for begin, finish, speaker in runs:
        a = round(float(start) + begin * window, 3)
        b = round(float(start) + finish * window, 3)
        if spans and spans[-1][2] == speaker and a - spans[-1][1] <= gap:
            spans[-1] = (spans[-1][0], b, speaker)
        else:
            spans.append((a, b, speaker))
    return [item for item in spans if item[1] - item[0] >= min_turn]


def label_words(words: Sequence[Dict[str, Any]],
                turns: Sequence[Turn]) -> List[Dict[str, Any]]:
    """Копии слов с полем ``speaker`` по середине слова."""
    spans = list(turns or [])
    out: List[Dict[str, Any]] = []
    for word in words or []:
        item = dict(word)
        try:
            middle = (float(item["start"]) + float(item["end"])) / 2.0
        except (KeyError, TypeError, ValueError):
            out.append(item)
            continue
        for a, b, speaker in spans:
            if a <= middle < b:
                item["speaker"] = speaker
                break
        out.append(item)
    return out


def speaker_turns(source: Path, start: float, end: float,
                  *, tracks: Tuple[int, int] = (0, 1),
                  rate: int = RATE, window: float = WINDOW) -> List[Turn]:
    """Смены говорящего по двум дорожкам источника; пусто, если дорожек нет."""
    left = read_levels(source, tracks[0], start, end, rate=rate, window=window)
    right = read_levels(source, tracks[1], start, end, rate=rate, window=window)
    if not left or not right:
        return []
    return turns_from_levels(left, right, window, start)


def has_two_tracks(info: Optional[Dict[str, Any]]) -> bool:
    """В источнике есть хотя бы две аудиодорожки."""
    streams = (info or {}).get("audio_streams") or []
    return len(streams) >= 2
