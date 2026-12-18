"""Рендер вертикальных клипов: кадрирование, фон, субтитры, звук."""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .config import (ADHD_SPLIT_BACKEND_MAX, ADHD_SPLIT_BACKEND_MIN,
                     ADHD_SPLIT_UI_MAX, ADHD_SPLIT_UI_MIN,
                     ffmpeg, ffmpeg_capabilities, get_env)
from . import custom_fonts, platforms
from .errors import Cancelled
from .reframe import crop_expressions
from .timeline import (dub_pieces, event_window, insert_spans,
                       offsets as timeline_offsets)
from .utils import MediaError, probe, probe_audio, run, subprocess_kwargs

ASPECTS = {"9:16": (1080, 1920), "1:1": (1080, 1080), "16:9": (1920, 1080), "4:5": (1080, 1350)}

# Пресеты для стримов: игра на весь кадр плюс врезка с лицом.
STREAM_LAYOUTS = ("band", "band_top")
PODCAST_LAYOUTS = ("podcast",)
PODCAST_DIM = "eq=brightness=-0.07:saturation=0.65"
PODCAST_MAX_TURNS = 60
BAND_H = 640
ADHD_FILLS = ("cover", "contain")
ADHD_SPLIT_MIN = ADHD_SPLIT_UI_MIN
ADHD_SPLIT_MAX = ADHD_SPLIT_BACKEND_MAX
STATIC_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
IMAGE_SUFFIXES = STATIC_IMAGE_SUFFIXES | {".gif"}


def _loop_input_flags(path: Path) -> List[str]:
    """Флаги зацикливания входа ffmpeg для картинок, GIF и видео."""
    suffix = path.suffix.lower()
    if suffix == ".gif":
        return ["-ignore_loop", "0"]
    if suffix in STATIC_IMAGE_SUFFIXES:
        return ["-loop", "1", "-framerate", "30"]
    return ["-stream_loop", "-1"]


def _colorkey_filter(color: str) -> str:
    """Фильтр удаления однотонного фона у MP4-футажей без альфа-канала."""
    key = str(color or "none").strip().lower()
    if key == "green":
        return "colorkey=0x00FF00:0.25:0.1"
    if key == "black":
        return "colorkey=0x000000:0.15:0.1"
    return ""


def _style_filters(w: int, h: int, *, hflip: bool = False, tilt: float = 0.0,
                   zoom: int = 100, look: str = "none",
                   vignette: bool = False, grain: bool = False) -> List[str]:
    """Цепочка визуального стиля для кадра размером w x h."""
    style: List[str] = []
    if hflip:
        style.append("hflip")
    if tilt > 0.05:
        # Поворот с запасом 12%: после обрезки чёрных углов не остаётся.
        angle = math.radians(tilt)
        style.append(
            f"scale=iw*1.12:ih*1.12,rotate={angle:.6f}:ow=iw:oh=ih:c=black,"
            f"crop={w}:{h}"
        )
    z = max(100, min(120, int(zoom or 100)))
    if z > 100:
        factor = z / 100.0
        style.append(f"scale=iw*{factor:.3f}:ih*{factor:.3f},crop={w}:{h}")
    looks = {
        "warm": "eq=saturation=1.10:gamma_r=1.04:gamma_b=0.96",
        "cool": "eq=saturation=1.06:gamma_b=1.05:gamma_r=0.96",
        "contrast": "eq=contrast=1.12:saturation=1.10",
        "cinematic": "eq=contrast=1.08:saturation=0.92:gamma=0.98",
        "soft": "eq=contrast=0.96:saturation=1.04:brightness=0.02",
    }
    if look in looks:
        style.append(looks[look])
    if vignette:
        style.append("vignette=PI/5")
    if grain:
        style.append("noise=alls=8:allf=t+u")
    return style


def _promo_audio_filters(promo_idx: int, windows: List[Tuple[float, float]], *,
                         duration: float, vol: float, timing: str,
                         split_active: bool, amix_norm: bool) -> List[str]:
    """Собирает звуковую дорожку [pa] промо-футажа по окнам показа."""
    fmt = "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo"
    if split_active or (timing == "loop" and len(windows) == 1 and windows[0][0] <= 0.05):
        return [
            f"[{promo_idx}:a]atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,"
            f"volume={vol:.3f},{fmt},apad=whole_dur={duration:.3f},"
            f"atrim=0:{duration:.3f}[pa]"
        ]
    if len(windows) == 1:
        ws, we = windows[0]
        span = max(0.05, we - ws)
        delay_ms = max(0, int(round(ws * 1000)))
        delay = f",adelay={delay_ms}|{delay_ms}" if delay_ms > 0 else ""
        return [
            f"[{promo_idx}:a]atrim=0:{span:.3f},asetpts=PTS-STARTPTS,"
            f"volume={vol:.3f},{fmt}{delay},apad=whole_dur={duration:.3f},"
            f"atrim=0:{duration:.3f}[pa]"
        ]
    filters: List[str] = []
    n = len(windows)
    split_labels = "".join(f"[pas{i}]" for i in range(n))
    filters.append(f"[{promo_idx}:a]asplit={n}{split_labels}")
    for i, (ws, we) in enumerate(windows):
        span = max(0.05, we - ws)
        delay_ms = max(0, int(round(ws * 1000)))
        delay = f",adelay={delay_ms}|{delay_ms}" if delay_ms > 0 else ""
        filters.append(
            f"[pas{i}]atrim=0:{span:.3f},asetpts=PTS-STARTPTS,"
            f"volume={vol:.3f},{fmt}{delay}[paw{i}]"
        )
    joined = "".join(f"[paw{i}]" for i in range(n))
    norm = ":normalize=0" if amix_norm else ""
    filters.append(
        f"{joined}amix=inputs={n}:duration=longest:dropout_transition=0{norm},"
        f"apad=whole_dur={duration:.3f},atrim=0:{duration:.3f},{fmt}[pa]"
    )
    return filters


def split_geometry(width: int, height: int, ratio: float = 0.5) -> Dict[str, Any]:
    """Геометрия split-screen в пикселях кадра. Чистая функция без ffmpeg.

    `ratio` — доля верхней области (основное видео), 0.25–0.85. Высота
    округляется до чётного, как в фильтре vstack.
    """
    w = max(2, int(width))
    h = max(2, int(height))
    value = max(ADHD_SPLIT_BACKEND_MIN, min(ADHD_SPLIT_MAX, float(ratio or 0.5)))
    top_h = max(2, int(math.floor(h * value / 2.0 + 0.5)) * 2)
    top_h = min(top_h, h - 2)
    bottom_h = h - top_h
    return {
        "width": w,
        "height": h,
        "ratio": round(value, 4),
        "top_h": top_h,
        "bottom_h": bottom_h,
        "top": {"x": 0, "y": 0, "w": w, "h": top_h},
        "bottom": {"x": 0, "y": top_h, "w": w, "h": bottom_h},
    }


def _esc(path: Path) -> str:
    # экранирование для аргумента фильтра ffmpeg
    p = str(path).replace("\\", "/")
    p = p.replace(":", "\\:").replace("'", "\\'")
    return p


def _stream_chain(w: int, h: int, crop_path: Optional[Dict[str, Any]],
                  facecam: Dict[str, Any], layout: str, platform: str,
                  src: str = "[0:v]", out: str = "[base]",
                  content_rect: Optional[Dict[str, int]] = None) -> str:
    """Игра на весь кадр + врезка с лицом поверх (или полосой снизу)."""
    fx, fy = float(facecam["x"]), float(facecam["y"])
    fw, fh = int(facecam["w"]), int(facecam["h"])
    fx, fy = int(fx), int(fy)
    sharp = ",unsharp=5:5:0.8:5:5:0.0"

    target_h = 1280 if layout in ("band", "band_top") else h
    if content_rect and int(content_rect.get("w") or 0) >= 16 and int(content_rect.get("h") or 0) >= 16:
        crw = max(2, int(content_rect["w"]) & ~1)
        crh = max(2, int(content_rect["h"]) & ~1)
        crx = max(0, int(content_rect["x"]))
        cry = max(0, int(content_rect["y"]))
        base = (f"{src}crop={crw}:{crh}:{crx}:{cry},"
                f"scale={w}:{target_h}:force_original_aspect_ratio=increase,"
                f"crop={w}:{target_h},setsar=1")
    elif crop_path:
        x_expr, y_expr = crop_expressions(crop_path)
        cw = int(crop_path["crop_w"])
        ch = int(crop_path["crop_h"])
        base = (f"{src}crop={cw}:{ch}:x='{x_expr}':y='{y_expr}',"
                f"scale={w}:{target_h}:flags=lanczos")
    else:
        base = f"{src}scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"

    # Крупное лицо полосой во всю ширину: снизу или сверху кадра.
    face = (f"{src}crop={fw}:{fh}:{fx}:{fy},"
            f"scale={w}:{BAND_H}:force_original_aspect_ratio=increase,"
            f"crop={w}:{BAND_H},setsar=1{sharp}[face]")
    if layout == "band_top":
        top = f"{base},pad={w}:{h}:0:{BAND_H}:black[top]"
        return f"{face};{top};[top][face]overlay=0:0{out}"
    top = f"{base},pad={w}:{h}:0:0:black[top]"
    return f"{face};{top};[top][face]overlay=0:{h - BAND_H}{out}"


def _bg_chain(w: int, h: int, focus_x: float = 0.5, sharpen: bool = False,
              src: str = "[0:v]", out: str = "[base]") -> str:
    sharp = ",unsharp=5:5:0.7:5:5:0.0" if sharpen else ""
    fg_flags = "lanczos" if sharpen else "bicubic"
    small_w = max(2, (w // 4) // 2 * 2)
    small_h = max(2, (h // 4) // 2 * 2)
    return (
        f"{src}split=2[bg][fg];"
        f"[bg]scale={small_w}:{small_h}:force_original_aspect_ratio=increase:flags=bicubic,"
        f"crop={small_w}:{small_h},"
        f"gblur=sigma=8.5:steps=2,eq=brightness=-0.12:saturation=0.8,"
        f"scale={w}:{h}:flags=bilinear[bgb];"
        f"[fg]scale={w}:-2:flags={fg_flags}{sharp}[fgs];"
        f"[bgb][fgs]overlay=(W-w)/2:(H-h)/2:shortest=1{out}"
    )


def _crop_chain(w: int, h: int, focus_x: float = 0.5, focus_y: float = 0.45,
                sharpen: bool = False, src: str = "[0:v]", out: str = "[base]") -> str:
    sharp = ",unsharp=5:5:0.7:5:5:0.0" if sharpen else ""
    return (
        f"{src}scale={w}:{h}:force_original_aspect_ratio=increase{sharp},"
        f"crop={w}:{h}:(iw-{w})*{focus_x:.3f}:(ih-{h})*{focus_y:.3f}{out}"
    )


def _podcast_dim(turns: Optional[List[Any]], speaker: str) -> str:
    """Условие «молчит speaker»: когда активен другой собеседник."""
    parts: List[str] = []
    for item in turns or []:
        try:
            start, end, who = float(item[0]), float(item[1]), str(item[2])
        except (IndexError, TypeError, ValueError):
            continue
        if who == speaker or end - start <= 0.05:
            continue
        parts.append(f"between(t,{start:.3f},{end:.3f})")
        if len(parts) >= PODCAST_MAX_TURNS:
            break
    return "+".join(parts)


def _podcast_chain(w: int, h: int, ratio: float = 0.5, *,
                   swap: bool = False,
                   turns: Optional[List[Any]] = None,
                   focus: bool = False,
                   src: str = "[0:v]", out: str = "[base]") -> List[str]:
    """Два собеседника из горизонтального кадра: верх и низ вертикали.

    Кадр делится пополам по ширине, каждая половина заполняет свою часть
    итогового 9:16. ``focus`` приглушает того, кто молчит, по репликам
    диаризации; без реплик остаётся статичная склейка.
    """
    top_h = split_geometry(w, h, ratio)["top_h"]
    bottom_h = h - top_h
    top_src, bottom_src = ("[pright]", "[pleft]") if swap else ("[pleft]", "[pright]")
    filters = [f"{src}split=2[pleft][pright]"]

    def panel(label: str, x_expr: str, height: int, dim: str, name: str) -> None:
        chain = (f"{label}crop=iw/2:ih:{x_expr}:0,"
                 f"scale={w}:{height}:force_original_aspect_ratio=increase,"
                 f"crop={w}:{height},setsar=1")
        if dim:
            chain += f",{PODCAST_DIM}:enable='{dim}'"
        filters.append(f"{chain}[{name}]")

    panel(top_src, "0", top_h, _podcast_dim(turns, "A") if focus else "", "ptop")
    panel(bottom_src, "iw/2", bottom_h, _podcast_dim(turns, "B") if focus else "", "pbot")
    filters.append(f"[ptop][pbot]vstack=inputs=2{out}")
    return filters


def _auto_chain(w: int, h: int, crop_path: Dict[str, Any], sharpen: bool = False,
                src: str = "[0:v]", out: str = "[base]") -> str:
    """Заливка кадра с плавающим окном по лицам."""
    x_expr, y_expr = crop_expressions(crop_path)
    cw = int(crop_path["crop_w"])
    ch = int(crop_path["crop_h"])
    sharp = ",unsharp=5:5:0.7:5:5:0.0" if sharpen else ""
    return (
        f"{src}crop={cw}:{ch}:x='{x_expr}':y='{y_expr}',"
        f"scale={w}:{h}:flags=lanczos,setsar=1{sharp},format=yuv420p{out}"
    )


_HW_CACHE: Dict[str, Any] = {}

# Сколько секунд без единой строки прогресса считаем зависанием рендера.
DEFAULT_RENDER_STALL = 120.0


def _hw_works(encoder: str) -> bool:
    """Пробный энкод одного кадра: список энкодеров ещё не гарантирует железо."""
    try:
        proc = run([ffmpeg(), "-hide_banner", "-v", "error",
                    "-f", "lavfi", "-i", "color=c=black:s=320x240:r=30:d=0.2",
                    "-frames:v", "1", "-c:v", encoder, "-f", "null", "-"],
                   timeout=20)
    except Exception:  # noqa: BLE001
        return False
    return proc.returncode == 0


def hw_encoder() -> Optional[str]:
    """Аппаратный энкодер для быстрого рендера: videotoolbox / nvenc / qsv.

    Проверяем один раз и только если ffmpeg его действительно знает; при ошибке
    рендер сам откатится на libx264, поэтому «auto» безопасен.
    """
    if "value" in _HW_CACHE:
        return _HW_CACHE["value"]
    if get_env("HW_ENCODE", "auto").strip().lower() in ("0", "false", "no", "off"):
        _HW_CACHE["value"] = None
        return None
    preferred = {"darwin": ["h264_videotoolbox"], "win32": ["h264_nvenc", "h264_qsv"],
                 "linux": ["h264_nvenc", "h264_qsv", "h264_vaapi"]}.get(sys.platform, [])
    try:
        proc = run([ffmpeg(), "-hide_banner", "-encoders"])
        text = (proc.stdout or "") + (proc.stderr or "")
    except Exception:  # noqa: BLE001
        text = ""
    # Неудача тоже кешируется: пробный энкод не должен повторяться на каждом клипе.
    found = next((name for name in preferred if name in text and _hw_works(name)), None)
    _HW_CACHE["value"] = found
    return found


_HW_DECODE_CACHE: Dict[str, Any] = {}


def _hw_decode_works() -> bool:
    """Пробный CUDA-декод 3-кадрового yuv420p H.264 клипа.

    На части драйверов (в т.ч. RTX 5070 Ti) `-hwaccel cuda` без проверки
    вывода тихо падает на CPU с кодом 0, поэтому кодируем эталонный H.264
    yuv420p и проверяем и returncode, и stderr при `-hwaccel_output_format cuda`.
    """
    try:
        with tempfile.TemporaryDirectory() as tmp:
            clip = Path(tmp) / "probe.mp4"
            gen = run([
                ffmpeg(), "-y", "-hide_banner", "-v", "error",
                "-f", "lavfi", "-i", "color=c=black:s=320x240:r=30:d=0.2",
                "-frames:v", "3", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                str(clip),
            ], timeout=20)
            if gen.returncode != 0:
                return False
            proc = run([
                ffmpeg(), "-hide_banner", "-v", "error",
                "-hwaccel", "cuda", "-hwaccel_output_format", "cuda",
                "-i", str(clip), "-frames:v", "1", "-f", "null", "-",
            ], timeout=20)
    except Exception:  # noqa: BLE001
        return False
    err = (proc.stderr or "").lower()
    return proc.returncode == 0 and not any(
        tok in err for tok in ("failed", "error", "lacking", "cuvid")
    )


def hw_decode() -> Optional[str]:
    """Аппаратный декодер основного видео (CUDA); кэшируется как hw_encoder()."""
    if "value" in _HW_DECODE_CACHE:
        return _HW_DECODE_CACHE["value"]
    if get_env("HW_DECODE", "auto").strip().lower() in ("0", "false", "no", "off"):
        _HW_DECODE_CACHE["value"] = None
        return None
    try:
        proc = run([ffmpeg(), "-hide_banner", "-hwaccels"], timeout=15)
        text = (proc.stdout or "") + (proc.stderr or "")
    except Exception:  # noqa: BLE001
        text = ""
    found = "cuda" if ("cuda" in text.split() and _hw_decode_works()) else None
    _HW_DECODE_CACHE["value"] = found
    return found


def _hw_args(encoder: str, crf: int) -> List[str]:
    if encoder == "h264_videotoolbox":
        return ["-c:v", encoder, "-b:v", "9M", "-maxrate", "14M", "-bufsize", "14M",
                "-profile:v", "high", "-pix_fmt", "yuv420p"]
    if encoder == "h264_nvenc":
        return ["-c:v", encoder, "-preset", "p5", "-rc", "vbr", "-cq", str(crf),
                "-b:v", "0", "-pix_fmt", "yuv420p"]
    if encoder == "h264_qsv":
        return ["-c:v", encoder, "-global_quality", str(crf), "-pix_fmt", "nv12"]
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
            "-profile:v", "high", "-pix_fmt", "yuv420p"]


def _measure_loudness(source: Path, start: float, duration: float,
                      audio_track: Optional[int] = None) -> Optional[Dict[str, Any]]:
    """Первый проход loudnorm: измеряем громкость фрагмента."""
    try:
        cmd = [ffmpeg(), "-hide_banner", "-nostats", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}",
               "-i", str(source)]
        if audio_track is not None:
            cmd += ["-map", f"0:a:{max(0, int(audio_track))}"]
        cmd += ["-vn", "-sn", "-dn",
                "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json",
                "-f", "null", "-"]
        proc = subprocess.run(
            cmd,
            capture_output=True, text=True, errors="replace",
            timeout=max(30.0, duration * 2.5),
            **subprocess_kwargs(),
        )
        text = proc.stderr or ""
        start_idx = text.rfind("{")
        end_idx = text.rfind("}")
        if start_idx == -1 or end_idx <= start_idx:
            return None
        data = json.loads(text[start_idx:end_idx + 1])
        keys = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
        if not all(k in data for k in keys):
            return None
        values = []
        for key in keys:
            try:
                value = float(data[key])
            except (TypeError, ValueError):
                return None
            if value in (float("inf"), float("-inf")) or not math.isfinite(value):
                return None
            values.append(value)
        if not (-99.0 <= values[0] <= 0.0):
            return None
        return data
    except Exception:
        return None


def _atempo_chain(tempo: float) -> List[str]:
    """atempo не принимает значения вне 0.5..2.0 — разбиваем на шаги."""
    out: List[str] = []
    value = float(tempo)
    while value > 2.0 - 1e-9:
        out.append("atempo=2.0")
        value /= 2.0
    while value < 0.5 + 1e-9:
        out.append("atempo=0.5")
        value /= 0.5
    if abs(value - 1.0) > 1e-4:
        out.append(f"atempo={value:.5f}")
    return out


def _normalize_segments(segments: Optional[List[Any]], src_dur: float) -> Optional[List[Tuple[float, float]]]:
    if not segments:
        return None
    out: List[Tuple[float, float]] = []
    for item in segments:
        try:
            a = max(0.0, float(item[0]))
            b = min(src_dur, float(item[1]))
        except (TypeError, ValueError, IndexError):
            continue
        if b - a > 0.05:
            out.append((a, b))
    return out or None


def _dub_audio_filters(src: str, segments: List[Tuple[float, float]], offset: float,
                       available: float, sample_rate: int,
                       out: str = "[seq_a]") -> List[str]:
    """Звук дубляжа по тем же кускам, что и видео, с учётом сдвига.

    Положительный offset задерживает дорожку, отрицательный ускоряет; то, чего
    в файле не хватает (начало раньше нуля или файл короче), заменяется тишиной,
    чтобы звук не отставал от картинки после склеек.
    """
    rate = int(sample_rate or 48000)
    pieces = dub_pieces(segments, offset, available)
    if not pieces:
        total = max(0.05, sum(max(0.0, b - a) for a, b in segments))
        pieces = [{"audio": False, "duration": round(total, 3)}]
    filters: List[str] = []
    count = len(pieces)
    for i, piece in enumerate(pieces):
        label = out if count == 1 else f"[dp{i}]"
        if piece.get("audio"):
            filters.append(
                f"{src}atrim=start={float(piece['start']):.3f}:end={float(piece['end']):.3f},"
                f"asetpts=PTS-STARTPTS,aresample={rate},"
                f"aformat=sample_fmts=fltp:sample_rates={rate}:channel_layouts=stereo{label}"
            )
        else:
            filters.append(
                f"aevalsrc=0|0:s={rate}:d={max(0.03, float(piece['duration'])):.3f},"
                f"asetpts=PTS-STARTPTS,"
                f"aformat=sample_fmts=fltp:sample_rates={rate}:channel_layouts=stereo{label}"
            )
    if count > 1:
        joined = "".join(f"[dp{i}]" for i in range(count))
        filters.append(f"{joined}concat=n={count}:v=0:a=1{out}")
    return filters


def _run_ffmpeg(cmd: List[str], duration: float,
                on_progress: Optional[Callable[[float], None]] = None,
                is_cancelled: Optional[Callable[[], bool]] = None,
                stall: Optional[float] = None) -> Dict[str, Any]:
    """Один запуск ffmpeg: прогресс, дренаж stdout/stderr и watchdog.

    stdout обязателен: ffmpeg пишет туда `-progress pipe:1`. Если его не читать,
    труба заполняется и процесс встаёт навсегда (так зависал откат энкодера).
    Watchdog следит за отсутствием прогресса, а не за общим временем: долгий,
    но живой рендер не убивается.
    """
    if stall is None:
        try:
            stall = float(get_env("RENDER_STALL", DEFAULT_RENDER_STALL))
        except ValueError:
            stall = DEFAULT_RENDER_STALL
    stall = max(1.0, float(stall))

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, errors="replace", bufsize=1,
                            **subprocess_kwargs())
    tail: List[str] = []
    state = {"killed": "", "cancel": False, "last": time.monotonic()}
    stop = threading.Event()

    def drain_stderr() -> None:
        if proc.stderr is None:
            return
        for line in proc.stderr:
            tail.append(line)
            if len(tail) > 40:
                tail.pop(0)

    def watchdog() -> None:
        while not stop.wait(0.2):
            if proc.poll() is not None:
                return
            if time.monotonic() - state["last"] > stall:
                state["killed"] = f"нет прогресса больше {stall:.0f} с"
                try:
                    proc.kill()
                except Exception:  # noqa: BLE001
                    pass
                return

    reader = threading.Thread(target=drain_stderr, daemon=True)
    reader.start()
    pilot = threading.Thread(target=watchdog, daemon=True)
    pilot.start()
    returncode: Optional[int] = None
    try:
        if proc.stdout is not None:
            for line in proc.stdout:
                state["last"] = time.monotonic()
                if is_cancelled is not None and is_cancelled():
                    state["cancel"] = True
                    state["killed"] = state["killed"] or "отменено"
                    try:
                        proc.kill()
                    except Exception:  # noqa: BLE001
                        pass
                    break
                text = line.strip()
                if text.startswith("out_time_us=") and on_progress:
                    try:
                        done = int(text.split("=", 1)[1]) / 1_000_000
                    except ValueError:
                        continue
                    on_progress(round(min(0.99, done / max(0.001, duration)), 3))
        returncode = proc.wait()
    finally:
        stop.set()
        reader.join(timeout=2)
        pilot.join(timeout=2)
        for pipe in (proc.stdout, proc.stderr):
            if pipe is not None:
                try:
                    pipe.close()
                except Exception:  # noqa: BLE001
                    pass
    code = returncode if returncode is not None else proc.poll()
    return {"returncode": code, "tail": "".join(tail),
            "killed": state["killed"], "cancelled": state["cancel"]}


def _amix_filter(normalize: bool) -> str:
    """Микс музыки с речью без просадки уровня.

    amix по умолчанию делит громкость на число входов; normalize=0 (ffmpeg 4.4+)
    это отключает. На старых сборках компенсируем weights и loudnorm после микса.
    """
    base = "amix=inputs=2:duration=first:dropout_transition=0"
    if normalize:
        return base + ":normalize=0"
    return base + ":weights='1 1',loudnorm=I=-14:TP=-1.5:LRA=11"


def render_clip(source: Path, clip_start: float, clip_end: float, out_path: Path,
                ass_path: Optional[Path] = None, aspect: str = "9:16",
                mode: str = "blur", focus_x: float = 0.5,
                on_progress: Optional[Callable[[float], None]] = None,
                crf: int = 21, preset: str = "veryfast",
                crop_path: Optional[Dict[str, Any]] = None,
                layout: str = "", facecam: Optional[Dict[str, Any]] = None,
                platform: str = "", fps: Optional[float] = None,
                look: str = "none", vignette: bool = False, grain: bool = False,
                zoom: int = 100, bitrate: int = 0,
                music_path: Optional[Path] = None,
                music_volume: float = 0.08,
                hflip: bool = False, tilt: float = 0.0,
                speed: float = 1.0, pitch: float = 1.0,
                segments: Optional[List[Any]] = None, cut_zoom: bool = False,
                bg_path: Optional[Path] = None, bg_start: float = 0.0,
                split_ratio: float = 0.5, audio_track: Optional[int] = None,
                external_audio: Optional[Path] = None, audio_offset: float = 0.0,
                external_audio_track: Optional[int] = None,
                is_cancelled: Optional[Callable[[], bool]] = None,
                adhd_top_fill: str = "cover",
                adhd_bottom_fill: str = "cover",
                adhd_top_scale: float = 1.0,
                adhd_top_offset_x: float = 0.0,
                adhd_top_offset_y: float = 0.0,
                adhd_bottom_scale: float = 1.0,
                adhd_bottom_offset_x: float = 0.0,
                adhd_bottom_offset_y: float = 0.0,
                adhd_bottom_speed: float = 1.0,
                adhd_bottom_volume: float = 0.0,
                ad_events: Optional[List[Dict[str, Any]]] = None,
                ad_files: Optional[Dict[str, Path]] = None,
                promo_path: Optional[Path] = None,
                promo_mode: str = "overlay",
                promo_scale: int = 60,
                promo_pos: str = "bottom",
                promo_x: float = 0.5,
                promo_y: float = 0.5,
                promo_fill: str = "cover",
                promo_key_color: str = "none",
                promo_timing: str = "loop",
                promo_windows: Optional[List[Tuple[float, float]]] = None,
                promo_audio_vol: float = 0.0,
                promo_split_ratio: float = 0.7,
                source_crop: Optional[Dict[str, int]] = None,
                content_rect: Optional[Dict[str, int]] = None,
                podcast_ratio: float = 0.5, podcast_swap: bool = False,
                speaker_turns: Optional[List[Any]] = None,
                speaker_focus: bool = False,
                censor_spans: Optional[List[Tuple[float, float]]] = None,
                censor_mode: str = "beep",
                info: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if is_cancelled is not None and is_cancelled():
        raise Cancelled()
    speed = max(1.0, min(1.25, float(speed or 1.0)))
    pitch = max(0.85, min(1.15, float(pitch or 1.0)))
    tilt = max(0.0, min(5.0, float(tilt or 0.0)))
    ratio = max(ADHD_SPLIT_BACKEND_MIN, min(ADHD_SPLIT_MAX, float(split_ratio or 0.5)))
    podcast_ratio = max(0.3, min(0.7, float(podcast_ratio or 0.5)))
    is_adhd = layout == "adhd"
    top_fill = str(adhd_top_fill or "cover").strip().lower()
    if top_fill not in ADHD_FILLS:
        top_fill = "cover"
    bottom_fill = str(adhd_bottom_fill or "cover").strip().lower()
    if bottom_fill not in ADHD_FILLS:
        bottom_fill = "cover"
    top_scale = max(0.5, min(2.0, float(adhd_top_scale or 1.0)))
    bottom_scale = max(0.5, min(2.0, float(adhd_bottom_scale or 1.0)))
    top_dx = max(-0.5, min(0.5, float(adhd_top_offset_x or 0.0)))
    top_dy = max(-0.5, min(0.5, float(adhd_top_offset_y or 0.0)))
    bottom_dx = max(-0.5, min(0.5, float(adhd_bottom_offset_x or 0.0)))
    bottom_dy = max(-0.5, min(0.5, float(adhd_bottom_offset_y or 0.0)))
    bottom_speed = max(0.25, min(4.0, float(adhd_bottom_speed or 1.0)))
    bottom_level = max(0.0, min(0.5, float(adhd_bottom_volume or 0.0)))

    p_path: Optional[Path] = (
        Path(promo_path) if promo_path is not None and Path(promo_path).is_file() else None
    )
    p_mode = str(promo_mode or "overlay").strip().lower()
    if p_mode not in ("overlay", "split_bottom"):
        p_mode = "overlay"
    p_scale = max(30, min(100, int(promo_scale or 60)))
    p_pos = str(promo_pos or "bottom").strip().lower()
    if p_pos not in ("top", "bottom", "center", "custom"):
        p_pos = "bottom"
    p_x = max(0.0, min(1.0, float(0.5 if promo_x is None else promo_x)))
    p_y = max(0.0, min(1.0, float(0.5 if promo_y is None else promo_y)))
    p_fill = str(promo_fill or "cover").strip().lower()
    if p_fill not in ADHD_FILLS:
        p_fill = "cover"
    p_key = str(promo_key_color or "none").strip().lower()
    if p_key not in ("none", "green", "black"):
        p_key = "none"
    p_timing = "loop" if p_mode == "split_bottom" else str(promo_timing or "loop").strip().lower()
    if p_timing not in ("loop", "start", "periodic", "end"):
        p_timing = "loop"
    p_vol = max(0.0, min(1.0, float(promo_audio_vol or 0.0)))
    p_split_ratio = max(0.4, min(0.85, float(promo_split_ratio or 0.7)))
    promo_split_active = p_path is not None and p_mode == "split_bottom"
    use_adhd = is_adhd and not promo_split_active

    w, h = ASPECTS.get(aspect, ASPECTS["9:16"])
    if (is_adhd or promo_split_active or layout in PODCAST_LAYOUTS
            or (layout in STREAM_LAYOUTS and facecam)):
        w, h = ASPECTS["9:16"]

    src_dur = max(0.4, clip_end - clip_start)
    segs = _normalize_segments(segments, src_dur)
    out_dur = (sum(b - a for a, b in segs) if segs else src_dur) / speed
    out_dur = max(0.4, out_dur)
    duration = out_dur

    if info is None:
        info = probe(source)
    if info["height"] >= 1000:
        crf = min(crf, 20)
        preset = "veryfast"

    sharpen = info["width"] < w * 0.75

    vg: List[str] = []
    if segs:
        seq_src = "[seq]"
        if len(segs) == 1:
            a, b = segs[0]
            vg.append(f"[0:v]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS[seq]")
        else:
            for i, (a, b) in enumerate(segs):
                vg.append(f"[0:v]trim=start={a:.3f}:end={b:.3f},setpts=PTS-STARTPTS[v{i}]")
            joined = "".join(f"[v{i}]" for i in range(len(segs)))
            vg.append(f"{joined}concat=n={len(segs)}:v=1:a=0[seq]")
    else:
        seq_src = "[0:v]"

    if source_crop and layout not in (*STREAM_LAYOUTS, *PODCAST_LAYOUTS):
        scw = max(2, int(source_crop.get("w") or 0) & ~1)
        sch = max(2, int(source_crop.get("h") or 0) & ~1)
        scx = max(0, int(source_crop.get("x") or 0))
        scy = max(0, int(source_crop.get("y") or 0))
        if scw >= 16 and sch >= 16:
            vg.append(f"{seq_src}crop={scw}:{sch}:{scx}:{scy}[scrop]")
            seq_src = "[scrop]"

    split_r = p_split_ratio if promo_split_active else ratio
    top_h = split_geometry(w, h, split_r)["top_h"]
    bot_h = h - top_h

    # Входы: 0 — источник, затем фон ADHD, музыка и внешняя дорожка (дубляж).
    bg_idx = 1 if (use_adhd and bg_path is not None) else None
    next_idx = 2 if bg_idx is not None else 1
    music_idx = None
    if music_path is not None:
        music_idx = next_idx
        next_idx += 1

    dub_path: Optional[Path] = None
    dub_info: Optional[Dict[str, Any]] = None
    if external_audio is not None:
        candidate = Path(external_audio)
        if candidate.is_file():
            try:
                info_dub = probe_audio(candidate)
            except Exception:  # noqa: BLE001
                info_dub = None
            if info_dub and info_dub.get("has_audio"):
                dub_path = candidate
                dub_info = info_dub
    dub_track: Optional[int] = None
    if dub_path is not None:
        try:
            wanted = int(external_audio_track) if external_audio_track is not None else -1
        except (TypeError, ValueError):
            wanted = -1
        dub_streams = (dub_info or {}).get("audio_streams") or []
        if 0 <= wanted < len(dub_streams):
            dub_track = wanted
    dub_idx = None
    if dub_path is not None:
        dub_idx = next_idx
        next_idx += 1
    use_dub = dub_idx is not None
    bg_audio_ok = False
    if use_adhd and bg_idx is not None and bg_path is not None and bottom_level > 0:
        try:
            bg_audio_ok = bool(probe(bg_path).get("has_audio"))
        except Exception:  # noqa: BLE001
            bg_audio_ok = False

    # Рекламные события: пути уже разрешены pipeline по id ассета.
    ad_files = ad_files or {}
    ad_list: List[Dict[str, Any]] = []
    ad_inputs: Dict[str, int] = {}
    ad_audio: Dict[str, bool] = {}
    ad_image: Dict[str, bool] = {}
    for event in ad_events or []:
        if not isinstance(event, dict):
            continue
        asset = str(event.get("asset") or "")
        path = ad_files.get(asset)
        if path is None or not Path(path).is_file():
            continue
        key = str(event.get("id") or asset)
        ad_list.append(event)
        ad_inputs[key] = next_idx
        is_image = Path(path).suffix.lower() in IMAGE_SUFFIXES
        ad_image[key] = is_image
        ad_audio[key] = False
        if not is_image:
            try:
                ad_audio[key] = bool(probe(Path(path)).get("has_audio"))
            except Exception:  # noqa: BLE001
                ad_audio[key] = False
        next_idx += 1

    replace_events = [{**e, "start": max(0.0, float(e.get("start") or 0.0) - clip_start)}
                      for e in ad_list if e.get("kind") == "replace"]
    insert_plan = insert_spans(segs or [(0.0, src_dur)], replace_events,
                               speed=speed, duration=out_dur)
    inserts = insert_plan["inserts"]
    if inserts:
        duration = insert_plan["duration"]
    insert_audio_needed = any(
        ad_audio.get(str(item["event"].get("id") or item["event"].get("asset")))
        for item in inserts)

    p_windows: List[Tuple[float, float]] = []
    promo_active = False
    if p_path is not None:
        if promo_split_active:
            p_windows = [(0.0, round(duration, 3))]
            promo_active = True
        else:
            if promo_windows is None:
                from .timeline import promo_windows as calc_promo_windows
                raw_wins = calc_promo_windows(p_timing, duration=duration)
            else:
                raw_wins = promo_windows
            for item in raw_wins:
                try:
                    wa = max(0.0, float(item[0]))
                    wb = min(duration, float(item[1]))
                except (TypeError, ValueError, IndexError):
                    continue
                if wb - wa >= 0.05:
                    p_windows.append((round(wa, 3), round(wb, 3)))
            promo_active = bool(p_windows)
    promo_overlay_active = promo_active and not promo_split_active

    promo_idx: Optional[int] = None
    promo_is_image = False
    promo_has_audio = False
    if promo_active and p_path is not None:
        promo_idx = next_idx
        next_idx += 1
        promo_is_image = p_path.suffix.lower() in IMAGE_SUFFIXES
        if not promo_is_image and p_vol > 0.001:
            try:
                promo_has_audio = bool(probe(p_path).get("has_audio"))
            except Exception:  # noqa: BLE001
                promo_has_audio = False
    promo_audio_ok = promo_active and promo_idx is not None and promo_has_audio and p_vol > 0.001

    silence_idx: Optional[int] = None
    if insert_audio_needed and not (info["has_audio"] or use_dub):
        silence_idx = next_idx
        next_idx += 1
    overlay_events = sorted(
        [e for e in ad_list if e.get("kind") != "replace"],
        key=lambda e: (int(e.get("z") or 0), float(e.get("start") or 0.0)))
    ad_fps = round(float(fps), 2) if fps else round(float(info.get("fps") or 30.0), 2)

    split_styled = False
    if use_adhd:
        top_sharpen = info["width"] < w * 0.75
        top_label = "[top]"
        if top_fill == "contain":
            fit_w = max(2, int(round(w * top_scale / 2.0)) * 2)
            fit_h = max(2, int(round(top_h * top_scale / 2.0)) * 2)
            vg.append(f"{seq_src}scale={fit_w}:{fit_h}:force_original_aspect_ratio=decrease,"
                      f"setsar=1[topfit]")
            vg.append(f"color=c=black:s={w}x{top_h}:r=30:d={out_dur + 1:.3f}[topbg]")
            vg.append(
                f"[topbg][topfit]overlay=x=(W-w)/2+{top_dx * w:.1f}:"
                f"y=(H-h)/2+{top_dy * top_h:.1f}:shortest=1,format=yuv420p[top]"
            )
        else:
            if mode == "auto" and crop_path:
                vg.append(_auto_chain(w, top_h, crop_path, top_sharpen, src=seq_src, out="[top]"))
            elif mode == "blur":
                vg.append(_bg_chain(w, top_h, focus_x, top_sharpen, src=seq_src, out="[top]"))
            else:
                vg.append(_crop_chain(w, top_h, focus_x, sharpen=top_sharpen, src=seq_src, out="[top]"))
            if (abs(top_scale - 1.0) > 1e-4 or abs(top_dx) > 1e-4
                    or abs(top_dy) > 1e-4):
                scaled_w = w * top_scale
                scaled_h = top_h * top_scale
                margin_x = max(0.0, (scaled_w - w) / 2.0)
                margin_y = max(0.0, (scaled_h - top_h) / 2.0)
                shift_x = margin_x + max(-margin_x, min(margin_x, top_dx * w))
                shift_y = margin_y + max(-margin_y, min(margin_y, top_dy * top_h))
                vg.append(
                    f"[top]scale=iw*{top_scale:.4f}:ih*{top_scale:.4f},"
                    f"crop={w}:{top_h}:{shift_x:.1f}:{shift_y:.1f},setsar=1[top2]"
                )
                top_label = "[top2]"

        if bg_idx is not None:
            if bottom_fill == "contain":
                fit_w = max(2, int(round(w * bottom_scale / 2.0)) * 2)
                fit_h = max(2, int(round(bot_h * bottom_scale / 2.0)) * 2)
                vg.append(f"[{bg_idx}:v]scale={fit_w}:{fit_h}:"
                          f"force_original_aspect_ratio=decrease,setsar=1[botfit]")
                vg.append(f"color=c=black:s={w}x{bot_h}:r=30:d={out_dur + 1:.3f}[botbg]")
                vg.append(
                    f"[botbg][botfit]overlay=x=(W-w)/2+{bottom_dx * w:.1f}:"
                    f"y=(H-h)/2+{bottom_dy * bot_h:.1f}:shortest=1,"
                    f"format=yuv420p[bottom]"
                )
            elif (abs(bottom_scale - 1.0) <= 1e-4 and abs(bottom_dx) <= 1e-4
                    and abs(bottom_dy) <= 1e-4):
                # Прежний график: при нейтральных настройках команда не меняется.
                vg.append(
                    f"[{bg_idx}:v]scale={w}:{bot_h}:force_original_aspect_ratio=increase,"
                    f"crop={w}:{bot_h},setsar=1,format=yuv420p[bottom]"
                )
            else:
                fit_w = max(2, int(round(w * bottom_scale)))
                fit_h = max(2, int(round(bot_h * bottom_scale)))
                margin_x = max(0.0, (fit_w - w) / 2.0)
                margin_y = max(0.0, (fit_h - bot_h) / 2.0)
                shift_x = margin_x + max(-margin_x, min(margin_x, bottom_dx * w))
                shift_y = margin_y + max(-margin_y, min(margin_y, bottom_dy * bot_h))
                vg.append(
                    f"[{bg_idx}:v]scale={fit_w}:{fit_h}:force_original_aspect_ratio=increase,"
                    f"crop={w}:{bot_h}:{shift_x:.1f}:{shift_y:.1f},"
                    f"setsar=1,format=yuv420p[bottom]"
                )
        else:
            vg.append(
                f"color=c=0x101116:s={w}x{bot_h}:r=30:d={out_dur + 1:.3f},"
                f"format=yuv420p[bottom]"
            )

        bottom_label = "[bottom]"
        if abs(bottom_speed - 1.0) > 1e-4:
            vg.append(f"[bottom]setpts=PTS/{bottom_speed:.6f}[bottom2]")
            bottom_label = "[bottom2]"
        vg.append(f"{top_label}{bottom_label}vstack=inputs=2[base]")
    elif promo_split_active and promo_idx is not None:
        top_sharpen = info["width"] < w * 0.75
        if mode == "auto" and crop_path:
            vg.append(_auto_chain(w, top_h, crop_path, top_sharpen, src=seq_src, out="[top]"))
        elif mode == "blur":
            vg.append(_bg_chain(w, top_h, focus_x, top_sharpen, src=seq_src, out="[top]"))
        else:
            vg.append(_crop_chain(w, top_h, focus_x, sharpen=top_sharpen, src=seq_src, out="[top]"))
        top_label = "[top]"
        top_style = _style_filters(
            w, top_h, hflip=hflip, tilt=tilt, zoom=zoom,
            look=look, vignette=vignette, grain=grain,
        )
        if top_style:
            vg.append(f"[top]{','.join(top_style)}[top_styled]")
            top_label = "[top_styled]"
        split_styled = True

        key_f = _colorkey_filter(p_key)
        if p_fill == "contain":
            if key_f:
                vg.append(
                    f"[{promo_idx}:v]scale={w}:{bot_h}:force_original_aspect_ratio=decrease,"
                    f"setsar=1,format=rgba,{key_f}[pbot_fg]"
                )
                vg.append(
                    f"color=c=black:s={w}x{bot_h}:r={ad_fps}:d={duration + 1:.3f}[pbot_bg]"
                )
                vg.append(
                    f"[pbot_bg][pbot_fg]overlay=x=(W-w)/2:y=(H-h)/2:shortest=1,"
                    f"format=yuv420p[promo_bot]"
                )
            else:
                vg.append(
                    f"[{promo_idx}:v]scale={w}:{bot_h}:force_original_aspect_ratio=decrease,"
                    f"setsar=1,pad={w}:{bot_h}:(ow-iw)/2:(oh-ih)/2:color=black,"
                    f"fps={ad_fps},format=yuv420p[promo_bot]"
                )
        else:
            if key_f:
                vg.append(
                    f"[{promo_idx}:v]scale={w}:{bot_h}:force_original_aspect_ratio=increase,"
                    f"crop={w}:{bot_h},setsar=1,fps={ad_fps},format=rgba,{key_f}[pbot_fg]"
                )
                vg.append(
                    f"color=c=black:s={w}x{bot_h}:r={ad_fps}:d={duration + 1:.3f}[pbot_bg]"
                )
                vg.append(
                    f"[pbot_bg][pbot_fg]overlay=0:0:shortest=1,format=yuv420p[promo_bot]"
                )
            else:
                vg.append(
                    f"[{promo_idx}:v]scale={w}:{bot_h}:force_original_aspect_ratio=increase,"
                    f"crop={w}:{bot_h},setsar=1,fps={ad_fps},format=yuv420p[promo_bot]"
                )
        vg.append(f"{top_label}[promo_bot]vstack=inputs=2[base]")
    elif layout in STREAM_LAYOUTS and facecam:
        vg.append(_stream_chain(w, h, crop_path, facecam, layout, platform,
                                src=seq_src, out="[base]", content_rect=content_rect))
    elif layout in PODCAST_LAYOUTS:
        vg.extend(_podcast_chain(w, h, podcast_ratio, swap=podcast_swap,
                                 turns=speaker_turns, focus=speaker_focus,
                                 src=seq_src, out="[base]"))
    elif mode == "auto" and crop_path:
        sharpen = float(crop_path.get("crop_w", info["width"])) < w * 1.15
        vg.append(_auto_chain(w, h, crop_path, sharpen, src=seq_src, out="[base]"))
    elif mode == "blur":
        vg.append(_bg_chain(w, h, focus_x, sharpen, src=seq_src, out="[base]"))
    else:
        vg.append(_crop_chain(w, h, focus_x, sharpen=sharpen, src=seq_src, out="[base]"))

    current = "[base]"
    if abs(speed - 1.0) > 1e-4:
        vg.append(f"[base]setpts=PTS/{speed:.6f}[spd]")
        current = "[spd]"

    # Лёгкое чередование зума на склейках: режем уже собранный кадр по границам.
    if cut_zoom and segs and 1 < len(segs) <= 24:
        offs, total = timeline_offsets(segs)
        bounds = [o / speed for o in offs] + [total / speed]
        vg.append(f"{current}split={len(segs)}"
                  + "".join(f"[cz{i}]" for i in range(len(segs))))
        for i in range(len(segs)):
            trim = (f"trim=start={bounds[i]:.3f}:end={bounds[i + 1]:.3f},"
                    f"setpts=PTS-STARTPTS")
            if i % 2 == 1:
                vg.append(f"[cz{i}]{trim},scale=iw*1.06:ih*1.06,crop={w}:{h},setsar=1[zc{i}]")
            else:
                vg.append(f"[cz{i}]{trim},setsar=1[zc{i}]")
        vg.append("".join(f"[zc{i}]" for i in range(len(segs)))
                  + f"concat=n={len(segs)}:v=1:a=0[czv]")
        current = "[czv]"

    if inserts:
        vg.append(f"{current}setsar=1[base_sar]")
        current = "[base_sar]"
        sequence: List[tuple] = []
        last = 0.0
        for item in inserts:
            at = max(0.0, min(out_dur, float(item["at"])))
            if at > last + 0.001:
                sequence.append(("base", last, at))
                last = at
            sequence.append(("ad", item, 0.0))
        if out_dur > last + 0.001 or not sequence:
            sequence.append(("base", last, out_dur))
        base_parts = [part for part in sequence if part[0] == "base"]
        if len(base_parts) > 1:
            labels = "".join(f"[bs{i}]" for i in range(len(base_parts)))
            vg.append(f"{current}split={len(base_parts)}{labels}")
        parts: List[str] = []
        ad_no = 0
        base_no = 0
        for part in sequence:
            if part[0] == "base":
                start, end = float(part[1]), float(part[2])
                if len(base_parts) > 1:
                    vg.append(f"[bs{base_no}]trim=start={start:.3f}:end={end:.3f},"
                              f"setpts=PTS-STARTPTS[bp{base_no}]")
                    parts.append(f"[bp{base_no}]")
                else:
                    parts.append(current)
                base_no += 1
                continue
            item = part[1]
            event = item["event"]
            key = str(event.get("id") or event.get("asset"))
            idx = ad_inputs.get(key)
            if idx is None:
                continue
            length = float(item["duration"])
            vg.append(
                f"[{idx}:v]scale={w}:{h}:force_original_aspect_ratio=increase,"
                f"crop={w}:{h},setsar=1,fps={ad_fps},trim=duration={length:.3f},"
                f"setpts=PTS-STARTPTS,format=yuv420p,setsar=1[ap{ad_no}]"
            )
            parts.append(f"[ap{ad_no}]")
            ad_no += 1
        if parts:
            vg.append("".join(parts) + f"concat=n={len(parts)}:v=1:a=0[basei]")
            current = "[basei]"


    style: List[str] = [] if split_styled else _style_filters(
        w, h, hflip=hflip, tilt=tilt, zoom=zoom,
        look=look, vignette=vignette, grain=grain,
    )

    if overlay_events or promo_overlay_active:
        # Стиль (наклон, зум) применяем к базовому видео, а накладки кладём
        # поверх: текст и логотип не должны зеркалиться и дрожать.
        if style:
            vg.append(f"{current},{','.join(style)}[styled]")
            current = "[styled]"
        ov_no = 0
        for event in overlay_events:
            key = str(event.get("id") or event.get("asset"))
            idx = ad_inputs.get(key)
            if idx is None:
                continue
            local_start = max(0.0, float(event.get("start") or 0.0) - clip_start)
            local_end = local_start + max(0.2, float(event.get("duration") or 1.0))
            start, end = event_window(local_start, local_end, segments=segs,
                                      speed=speed, inserts=inserts,
                                      duration=duration)
            span = end - start
            if span < 0.05:
                continue
            bw = max(2, int(round(w * float(event.get("w") or 0.28))))
            bh = max(2, int(round(h * float(event.get("h") or 0.28))))
            px = int(round(w * float(event.get("x") or 0.0)))
            py = int(round(h * float(event.get("y") or 0.0)))
            opacity = max(0.0, min(1.0, float(event.get("opacity") or 1.0)))
            anim_in = str(event.get("anim_in") or "none")
            anim_out = str(event.get("anim_out") or "none")
            anim_dur = max(0.0, min(2.0, float(event.get("anim_dur") or 0.0)))
            if anim_dur <= 0.01:
                anim_in = anim_out = "none"

            ev_key = _colorkey_filter(str(event.get("key_color") or "none"))
            if ev_key:
                chain = [
                    f"[{idx}:v]scale={bw}:{bh}:force_original_aspect_ratio=decrease",
                    "format=rgba",
                    ev_key,
                    f"pad={bw}:{bh}:(ow-iw)/2:(oh-ih)/2:color=black@0",
                    f"trim=duration={span:.3f}",
                    f"setpts=PTS-STARTPTS+{start:.3f}/TB",
                ]
            else:
                chain = [
                    f"[{idx}:v]scale={bw}:{bh}:force_original_aspect_ratio=decrease",
                    f"pad={bw}:{bh}:(ow-iw)/2:(oh-ih)/2:color=black@0",
                    "format=rgba",
                    f"trim=duration={span:.3f}",
                    f"setpts=PTS-STARTPTS+{start:.3f}/TB",
                ]
            if opacity < 0.999:
                chain.append(f"colorchannelmixer=aa={opacity:.3f}")
            if anim_in == "fade":
                chain.append(f"fade=t=in:st={start:.3f}:d={anim_dur:.3f}:alpha=1")
            if anim_out == "fade":
                chain.append(f"fade=t=out:st={max(start, end - anim_dur):.3f}:"
                             f"d={anim_dur:.3f}:alpha=1")

            x_expr = str(px)
            y_expr = str(py)
            if anim_in == "scale" or anim_out == "scale":
                kin = f"min(max((t-{start:.3f})/{anim_dur:.3f},0),1)" if anim_in == "scale" else "1"
                kout = (f"min(max(({end:.3f}-t)/{anim_dur:.3f},0),1)"
                        if anim_out == "scale" else "1")
                chain.append(f"scale=w='max(2,{bw}*min({kin},{kout}))':"
                             f"h='max(2,{bh}*min({kin},{kout}))':eval=frame")
                x_expr = f"{px}+{bw}/2-overlay_w/2"
                y_expr = f"{py}+{bh}/2-overlay_h/2"

            if anim_in == "slide" and anim_in != "none":
                k = f"min(max((t-{start:.3f})/{anim_dur:.3f},0),1)"
                if px < w / 2:
                    x_expr = f"{px}-overlay_w*(1-{k})"
                else:
                    x_expr = f"{px}+overlay_w*(1-{k})"
            if anim_out == "slide" and anim_out != "none":
                k = f"min(max(({end:.3f}-t)/{anim_dur:.3f},0),1)"
                if px < w / 2:
                    x_expr = f"({x_expr})-overlay_w*(1-{k})"
                else:
                    x_expr = f"({x_expr})+overlay_w*(1-{k})"

            label_out = f"[ova{ov_no}]"
            vg.append(",".join(chain) + label_out)
            label_dst = f"[ovc{ov_no}]"
            vg.append(
                f"{current}{label_out}overlay=x='{x_expr}':y='{y_expr}':"
                f"enable='between(t,{start:.3f},{end:.3f})':eof_action=pass{label_dst}"
            )
            current = label_dst
            ov_no += 1

        if promo_overlay_active and promo_idx is not None:
            pw = max(2, int(round(w * p_scale / 100.0 / 2.0)) * 2)
            pchain = [f"[{promo_idx}:v]scale={pw}:-2", "setsar=1", "format=rgba"]
            key_f = _colorkey_filter(p_key)
            if key_f:
                pchain.append(key_f)
            z = platforms.zones(platform)
            top_m = max(24, int(round(int(z["top"]) * h / 1920.0)))
            bot_m = max(24, int(round(int(z["bottom"]) * h / 1920.0)))
            if p_pos == "center":
                px_expr, py_expr = "(W-w)/2", "(H-h)/2"
            elif p_pos == "top":
                px_expr, py_expr = "(W-w)/2", str(top_m)
            elif p_pos == "custom":
                px_expr = f"max(0,min(W-w,W*{p_x:.3f}-w/2))"
                py_expr = f"max(0,min(H-h,H*{p_y:.3f}-h/2))"
            else:
                px_expr, py_expr = "(W-w)/2", f"max(0,H-h-{bot_m})"

            enable_part = ""
            if p_timing in ("start", "end") and len(p_windows) == 1:
                ws, we = p_windows[0]
                span = max(0.05, we - ws)
                pchain.append(f"trim=duration={span:.3f}")
                pchain.append(f"setpts=PTS-STARTPTS+{ws:.3f}/TB")
                enable_part = f":enable='between(t,{ws:.3f},{we:.3f})'"
            elif p_timing == "periodic" or (
                len(p_windows) > 1
                or (p_windows and (p_windows[0][0] > 0.05 or p_windows[0][1] < duration - 0.05))
            ):
                pchain.append("setpts=PTS-STARTPTS")
                expr = "+".join(f"between(t,{ws:.3f},{we:.3f})" for ws, we in p_windows)
                enable_part = f":enable='{expr}'"
            else:
                pchain.append("setpts=PTS-STARTPTS")

            vg.append(",".join(pchain) + "[promov]")
            vg.append(
                f"{current}[promov]overlay=x='{px_expr}':y='{py_expr}'"
                f"{enable_part}:eof_action=pass[promo_out]"
            )
            current = "[promo_out]"
        prefix = current
    else:
        prefix = current + (",".join(style) + "," if style else "")

    if ass_path is not None:
        vg.append(
            f"{prefix}ass=filename='{_esc(ass_path)}':fontsdir='{_esc(custom_fonts.libass_dir())}':alpha=1,"
            f"format=yuv420p[v]"
        )
    else:
        vg.append(f"{prefix}scale=in_range=auto:out_range=tv,format=yuv420p[v]")

    dec = hw_decode()
    decode_args = ["-hwaccel", dec] if dec else []
    cmd = [ffmpeg(), "-y", "-hide_banner", "-v", "error", "-nostats",
           "-progress", "pipe:1"] + decode_args + [
           "-ss", f"{clip_start:.3f}", "-t", f"{src_dur:.3f}", "-i", str(source)]
    if bg_idx is not None and bg_path is not None:
        cmd += ["-stream_loop", "-1", "-ss", f"{max(0.0, float(bg_start)):.3f}",
                "-i", str(bg_path)]
    if music_idx is not None and music_path is not None:
        cmd += ["-stream_loop", "-1", "-i", str(music_path)]
    if dub_idx is not None and dub_path is not None:
        cmd += ["-i", str(dub_path)]
    for event in ad_list:
        path = ad_files.get(str(event.get("asset") or ""))
        if path is None:
            continue
        cmd += _loop_input_flags(Path(path)) + ["-i", str(path)]
    if promo_active and promo_idx is not None and p_path is not None:
        cmd += _loop_input_flags(p_path) + ["-i", str(p_path)]
    if silence_idx is not None:
        cmd += ["-f", "lavfi", "-i",
                f"anullsrc=r=48000:cl=stereo:d={out_dur:.3f}"]

    source_rate = int(info.get("sample_rate") or 48000)
    audio_index: Optional[int] = None
    if audio_track is not None:
        try:
            audio_index = max(0, int(audio_track))
        except (TypeError, ValueError):
            audio_index = None
    streams = info.get("audio_streams") or []
    if audio_index is not None and streams and not (0 <= audio_index < len(streams)):
        audio_index = None
    audio_src = f"[0:a:{audio_index}]" if audio_index is not None else "[0:a]"
    if audio_index is not None and 0 <= audio_index < len(streams):
        rate = streams[audio_index].get("sample_rate")
        if rate:
            source_rate = int(rate)
    audio: List[str] = []
    audio_label: Optional[str] = None
    if info["has_audio"] or use_dub or silence_idx is not None:
        if silence_idx is not None and not (info["has_audio"] or use_dub):
            audio.append(f"[{silence_idx}:a]anull[seq_a]")
        elif use_dub:
            dub_streams = (dub_info or {}).get("audio_streams") or []
            dub_src = f"[{dub_idx}:a:{dub_track}]" if dub_track is not None else f"[{dub_idx}:a]"
            if dub_track is not None and 0 <= dub_track < len(dub_streams):
                source_rate = int(dub_streams[dub_track].get("sample_rate") or source_rate)
            elif dub_info and dub_info.get("sample_rate"):
                source_rate = int(dub_info["sample_rate"])
            audio += _dub_audio_filters(dub_src,
                                        [(float(clip_start) + a, float(clip_start) + b)
                                         for a, b in (segs or [(0.0, src_dur)])],
                                        float(audio_offset or 0.0),
                                        float((dub_info or {}).get("duration") or 0.0),
                                        source_rate)
        elif segs:
            if len(segs) == 1:
                a, b = segs[0]
                audio.append(f"{audio_src}atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS[seq_a]")
            else:
                for i, (a, b) in enumerate(segs):
                    audio.append(f"{audio_src}atrim=start={a:.3f}:end={b:.3f},asetpts=PTS-STARTPTS[ai{i}]")
                audio.append("".join(f"[ai{i}]" for i in range(len(segs)))
                             + f"concat=n={len(segs)}:v=0:a=1[seq_a]")
        else:
            audio.append(f"{audio_src}anull[seq_a]")

        afilters: List[str] = []
        if abs(pitch - 1.0) > 1e-4:
            afilters.append(
                f"asetrate={source_rate}*{pitch:.5f},aresample={source_rate}")
        afilters.extend(_atempo_chain(speed / pitch))

        measured = None
        if silence_idx is not None and not (info["has_audio"] or use_dub):
            measured = None
        elif use_dub and dub_path is not None:
            dub_dur = float((dub_info or {}).get("duration") or 0.0)
            m_start = max(0.0, clip_start - float(audio_offset or 0.0))
            m_dur = min(src_dur, max(0.0, dub_dur - m_start))
            if m_dur > 0.2:
                measured = _measure_loudness(dub_path, m_start, m_dur, audio_track=dub_track)
        else:
            measured = _measure_loudness(source, clip_start, src_dur, audio_track=audio_index)
        if measured:
            afilters.append(
                "loudnorm=I=-14:TP=-1.5:LRA=11"
                f":measured_I={measured['input_i']}:measured_TP={measured['input_tp']}"
                f":measured_LRA={measured['input_lra']}:measured_thresh={measured['input_thresh']}"
                f":offset={measured['target_offset']}:linear=true"
            )
        else:
            afilters.append("loudnorm=I=-14:TP=-1.5:LRA=11")
        fade_out = max(0.0, duration - 0.06)
        afilters.append(f"afade=t=in:st=0:d=0.03,afade=t=out:st={fade_out:.3f}:d=0.05")
        audio.append("[seq_a]" + ",".join(afilters) + "[a0]")

        base_audio = "[a0]"
        if censor_spans:
            from . import censor as _censor

            c_expr = _censor.censor_enable_expr(censor_spans)
            if c_expr:
                audio.append(f"{base_audio}volume=0:enable='{c_expr}'[a0m]")
                if str(censor_mode or "beep").lower() == "beep":
                    audio.append(
                        f"sine=frequency=1000:sample_rate=44100:duration={max(0.2, duration):.3f},"
                        f"aformat=channel_layouts=stereo,"
                        f"volume=0.22:enable='{c_expr}',volume=0:enable='not({c_expr})'[beep]"
                    )
                    audio.append(
                        "[a0m][beep]"
                        + _amix_filter(bool(ffmpeg_capabilities().get("amix_normalize", True)))
                        + "[a0c]"
                    )
                    base_audio = "[a0c]"
                else:
                    base_audio = "[a0m]"
        if bg_audio_ok and bg_idx is not None:
            bottom_chain = (f"[{bg_idx}:a]volume={bottom_level:.3f}"
                            + ("," + ",".join(_atempo_chain(bottom_speed))
                               if abs(bottom_speed - 1.0) > 1e-4 else "")
                            + ",afade=t=in:st=0:d=0.3[bga]")
            audio.append(bottom_chain)
            audio.append(base_audio + "[bga]"
                         + _amix_filter(bool(ffmpeg_capabilities().get("amix_normalize", True)))
                         + "[a0b]")
            base_audio = "[a0b]"

        if inserts:
            sequence: List[tuple] = []
            last = 0.0
            for item in inserts:
                at = max(0.0, min(out_dur, float(item["at"])))
                if at > last + 0.001:
                    sequence.append(("base", last, at))
                    last = at
                sequence.append(("ad", item, 0.0))
            if out_dur > last + 0.001 or not sequence:
                sequence.append(("base", last, out_dur))
            base_count = sum(1 for part in sequence if part[0] == "base")
            if base_count > 1:
                labels = "".join(f"[as{i}]" for i in range(base_count))
                audio.append(f"{base_audio}asplit={base_count}{labels}")
            parts: List[str] = []
            base_no = 0
            ad_no = 0
            for part in sequence:
                if part[0] == "base":
                    start, end = float(part[1]), float(part[2])
                    src = f"[as{base_no}]" if base_count > 1 else base_audio
                    audio.append(f"{src}atrim=start={start:.3f}:end={end:.3f},"
                                 f"asetpts=PTS-STARTPTS,"
                                 f"aformat=sample_fmts=fltp:sample_rates=48000:"
                                 f"channel_layouts=stereo[abi{base_no}]")
                    parts.append(f"[abi{base_no}]")
                    base_no += 1
                    continue
                item = part[1]
                event = item["event"]
                key = str(event.get("id") or event.get("asset"))
                idx = ad_inputs.get(key)
                length = float(item["duration"])
                volume = max(0.0, min(1.0, float(event.get("volume", 1.0) or 0.0)))
                if idx is not None and ad_audio.get(key):
                    audio.append(
                        f"[{idx}:a]atrim=duration={length:.3f},"
                        f"asetpts=PTS-STARTPTS,volume={volume:.3f},"
                        f"aformat=sample_fmts=fltp:sample_rates=48000:"
                        f"channel_layouts=stereo[adi{ad_no}]"
                    )
                else:
                    audio.append(
                        f"aevalsrc=0|0:s=48000:d={length:.3f},"
                        f"aformat=sample_fmts=fltp:sample_rates=48000:"
                        f"channel_layouts=stereo[adi{ad_no}]"
                    )
                parts.append(f"[adi{ad_no}]")
                ad_no += 1
            audio.append("".join(parts) + f"concat=n={len(parts)}:v=0:a=1[a0i]")
            base_audio = "[a0i]"

        if promo_audio_ok and promo_idx is not None:
            amix_norm = bool(ffmpeg_capabilities().get("amix_normalize", True))
            audio += _promo_audio_filters(
                promo_idx, p_windows, duration=duration, vol=p_vol,
                timing=p_timing, split_active=promo_split_active,
                amix_norm=amix_norm,
            )
            audio.append(base_audio + "[pa]" + _amix_filter(amix_norm) + "[a0p]")
            base_audio = "[a0p]"

        if music_idx is not None:
            level = max(0.0, min(0.5, float(music_volume or 0.0)))
            end_fade = max(0.0, duration - 1.6)
            audio.append(
                f"[{music_idx}:a]volume={level:.3f},afade=t=in:st=0:d=1.2,"
                f"afade=t=out:st={end_fade:.3f}:d=1.6[m]"
            )
            audio.append(base_audio + "[m]"
                         + _amix_filter(bool(ffmpeg_capabilities().get("amix_normalize", True)))
                         + "[aout]")
            audio_label = "[aout]"
        else:
            audio_label = base_audio
    elif music_idx is not None or bg_audio_ok or promo_audio_ok:
        # Немое видео: музыка, звук нижнего ролика и/или звук промо становятся дорожкой.
        mix_base = ""
        if bg_audio_ok and bg_idx is not None:
            bottom_chain = (f"[{bg_idx}:a]volume={bottom_level:.3f}"
                            + ("," + ",".join(_atempo_chain(bottom_speed))
                               if abs(bottom_speed - 1.0) > 1e-4 else "")
                            + ",afade=t=in:st=0:d=0.3[a0]")
            audio.append(bottom_chain)
            mix_base = "[a0]"
        if promo_audio_ok and promo_idx is not None:
            amix_norm = bool(ffmpeg_capabilities().get("amix_normalize", True))
            audio += _promo_audio_filters(
                promo_idx, p_windows, duration=duration, vol=p_vol,
                timing=p_timing, split_active=promo_split_active,
                amix_norm=amix_norm,
            )
            if not mix_base:
                mix_base = "[pa]"
            else:
                audio.append(mix_base + "[pa]" + _amix_filter(amix_norm) + "[a0p]")
                mix_base = "[a0p]"
        if music_idx is not None:
            level = max(0.0, min(0.5, float(music_volume or 0.0)))
            end_fade = max(0.0, duration - 1.6)
            if not mix_base:
                # Прежний график для немого видео с музыкой не меняем.
                audio.append(
                    f"[{music_idx}:a]volume={level:.3f},afade=t=in:st=0:d=1.2,"
                    f"afade=t=out:st={end_fade:.3f}:d=1.6[aout]"
                )
                audio_label = "[aout]"
            else:
                audio.append(
                    f"[{music_idx}:a]volume={level:.3f},afade=t=in:st=0:d=1.2,"
                    f"afade=t=out:st={end_fade:.3f}:d=1.6[m]"
                )
                audio.append(mix_base + "[m]"
                             + _amix_filter(bool(ffmpeg_capabilities().get("amix_normalize", True)))
                             + "[aout]")
                audio_label = "[aout]"
        else:
            audio_label = mix_base

    filter_complex = ";".join(vg + audio)
    cmd += ["-filter_complex", filter_complex, "-map", "[v]"]
    if audio_label is not None:
        cmd += ["-map", audio_label,
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
    else:
        cmd += ["-an"]

    hw = hw_encoder()
    video_args = _hw_args(hw, crf) if hw else ["-c:v", "libx264", "-preset", preset,
                                               "-crf", str(crf), "-profile:v", "high",
                                               "-pix_fmt", "yuv420p"]
    mbps = max(2, min(40, int(bitrate))) if bitrate else 0
    if mbps:
        video_args += ["-maxrate", f"{mbps}M", "-bufsize", f"{mbps * 2}M"]
    out_fps = 30.0
    if fps:
        out_fps = round(float(fps), 2)
    elif info.get("fps"):
        out_fps = round(float(info["fps"]), 2)
    cmd += video_args + ["-t", f"{duration:.3f}", "-r", str(out_fps),
                         "-map_metadata", "-1", "-map_chapters", "-1",
                         "-movflags", "+faststart", "-shortest", str(out_path)]

    result = _run_ffmpeg(cmd, duration, on_progress, is_cancelled)
    if result["cancelled"]:
        out_path.unlink(missing_ok=True)
        raise Cancelled()
    if result["killed"]:
        out_path.unlink(missing_ok=True)
        raise MediaError(f"Рендер остановлен: {result['killed']}. Попробуйте ещё раз.")

    active_dec = dec
    active_enc = hw or "libx264"
    fallback_used = False

    if active_dec and (result["returncode"] != 0 or not out_path.exists()):
        dec_error = (result["tail"] or "")[-300:]
        print(f"[render] hwaccel {active_dec} не сработал, повтор без аппаратного декода: {dec_error}",
              file=sys.stderr, flush=True)
        fallback_used = True
        d_idx = cmd.index("-hwaccel")
        del cmd[d_idx:d_idx + len(decode_args)]
        active_dec = None
        out_path.unlink(missing_ok=True)
        result = _run_ffmpeg(cmd, duration, on_progress, is_cancelled)
        if result["cancelled"]:
            out_path.unlink(missing_ok=True)
            raise Cancelled()
        if result["killed"]:
            out_path.unlink(missing_ok=True)
            raise MediaError(f"Рендер остановлен: {result['killed']}. Попробуйте ещё раз.")

    if hw and (result["returncode"] != 0 or not out_path.exists()):
        # аппаратный энкодер не завёлся (нет GPU/драйвера) — повторяем на libx264.
        # Заменяем ровно те аргументы, что добавили, иначе срезается хвост команды.
        hw_error = (result["tail"] or "")[-300:]
        print(f"[render] {hw} не сработал, повтор на libx264: {hw_error}",
              file=sys.stderr, flush=True)
        fallback_used = True
        active_enc = "libx264"
        fallback = ["-c:v", "libx264", "-preset", preset, "-crf", str(crf),
                    "-profile:v", "high", "-pix_fmt", "yuv420p"]
        if mbps:
            fallback += ["-maxrate", f"{mbps}M", "-bufsize", f"{mbps * 2}M"]
        idx = cmd.index("-c:v")
        cmd[idx:idx + len(video_args)] = fallback
        out_path.unlink(missing_ok=True)
        result = _run_ffmpeg(cmd, duration, on_progress, is_cancelled)
        if result["cancelled"]:
            out_path.unlink(missing_ok=True)
            raise Cancelled()
        if result["killed"]:
            out_path.unlink(missing_ok=True)
            raise MediaError(f"Рендер остановлен: {result['killed']}. Попробуйте ещё раз.")
    if result["returncode"] != 0 or not out_path.exists() or out_path.stat().st_size < 10000:
        raise MediaError("Не удалось отрендерить клип: " + (result["tail"] or "")[-600:])

    if on_progress:
        on_progress(1.0)
    return {"path": out_path, "duration": round(duration, 2), "width": w, "height": h,
            "encoder": active_enc,
            "hw_decode": active_dec,
            "fallback": fallback_used}


def make_preview(clip_path: Path, out_path: Path, width: int = 540) -> Optional[Path]:
    """Лёгкая копия для быстрого предпросмотра в интерфейсе."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    hw = hw_encoder()
    if hw == "h264_nvenc":
        v_args = ["-c:v", hw, "-preset", "p4", "-rc", "vbr", "-cq", "30",
                  "-b:v", "0", "-pix_fmt", "yuv420p"]
    elif hw:
        v_args = _hw_args(hw, 30)
    else:
        v_args = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "30"]
    base = [ffmpeg(), "-y", "-v", "error", "-i", str(clip_path), "-vf", f"scale={width}:-2"]
    tail = ["-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(out_path)]
    proc = run(base + v_args + tail)
    if hw and (proc.returncode != 0 or not out_path.exists()):
        out_path.unlink(missing_ok=True)
        cpu_args = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "30"]
        proc = run(base + cpu_args + tail)
    return out_path if proc.returncode == 0 and out_path.exists() else None


def make_thumb(clip_path: Path, out_path: Path, at: float = 0.6) -> Optional[Path]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg(), "-y", "-v", "error", "-ss", f"{at:.2f}", "-i", str(clip_path),
           "-frames:v", "1", "-vf", "scale=540:-2", "-q:v", "3", str(out_path)]
    proc = run(cmd)
    return out_path if proc.returncode == 0 and out_path.exists() else None


_CROP_LINE_RE = re.compile(r"crop=(\d+):(\d+):(\d+):(\d+)")


def detect_black_bars(source: Path, start: float, duration: float,
                      info: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, int]]:
    """Определяет чёрные поля (letterbox / pillarbox) через ffmpeg cropdetect."""
    if info is None:
        try:
            info = probe(source)
        except Exception:  # noqa: BLE001
            return None
    src_w = int(info.get("width") or 0)
    src_h = int(info.get("height") or 0)
    if src_w < 64 or src_h < 64:
        return None
    sample_dur = min(1.5, max(0.3, float(duration or 1.0) * 0.4))
    sample_at = max(0.0, float(start or 0.0) + max(0.0, (float(duration or 0.0) - sample_dur) * 0.5))
    try:
        proc = subprocess.run(
            [ffmpeg(), "-hide_banner", "-v", "info",
             "-ss", f"{sample_at:.3f}", "-t", f"{sample_dur:.3f}",
             "-i", str(source), "-vf", "cropdetect=24:2:0", "-an", "-sn", "-dn", "-f", "null", "-"],
            capture_output=True, text=True, errors="replace", timeout=20,
            **subprocess_kwargs(),
        )
    except Exception:  # noqa: BLE001
        return None
    matches = _CROP_LINE_RE.findall((proc.stderr or "") + "\n" + (proc.stdout or ""))
    if not matches:
        return None
    boxes = [(int(cw), int(ch), int(cx), int(cy)) for cw, ch, cx, cy in matches]
    # Берём медианный бокс по площади, чтобы случайный тёмный кадр не обрезал лишнего.
    boxes.sort(key=lambda b: b[0] * b[1])
    cw, ch, cx, cy = boxes[len(boxes) // 2]
    cw = max(2, min(src_w, cw) & ~1)
    ch = max(2, min(src_h, ch) & ~1)
    cx = max(0, min(src_w - cw, cx))
    cy = max(0, min(src_h - ch, cy))
    if cw < src_w * 0.35 or ch < src_h * 0.35:
        return None
    if (src_w - cw) < 8 and (src_h - ch) < 8:
        return None
    return {"x": cx, "y": cy, "w": cw, "h": ch}


_SCENE_TIME_RE = re.compile(r"pts_time:([0-9]+(?:\.[0-9]+)?)")


def detect_scenes(source: Path, start: float, duration: float,
                  threshold: float = 0.3) -> List[float]:
    """Смены сцен через ffmpeg ``select``/``showinfo``.

    Возвращает абсолютные секунды источника (не относительно ``start``).
    Ошибки ffmpeg не критичны: без сцен клип режется как раньше, поэтому
    вместо исключения — пустой список.
    """
    span = float(duration or 0.0)
    begin = max(0.0, float(start or 0.0))
    if span <= 0.5:
        return []
    limit = max(0.05, min(1.0, float(threshold or 0.3)))
    vf = f"select='gt(scene,{limit:.3f})',showinfo"
    try:
        proc = subprocess.run(
            [ffmpeg(), "-hide_banner", "-v", "info",
             "-ss", f"{begin:.3f}", "-t", f"{span:.3f}",
             "-i", str(source), "-vf", vf, "-an", "-sn", "-dn", "-f", "null", "-"],
            capture_output=True, text=True, errors="replace", timeout=120,
            **subprocess_kwargs(),
        )
    except Exception:  # noqa: BLE001
        return []
    if proc.returncode != 0:
        return []
    times: List[float] = []
    for line in ((proc.stderr or "") + "\n" + (proc.stdout or "")).splitlines():
        match = _SCENE_TIME_RE.search(line)
        if not match:
            continue
        try:
            moment = begin + float(match.group(1))
        except ValueError:
            continue
        if moment <= begin + 0.05:
            continue
        if times and moment - times[-1] < 0.2:
            continue
        times.append(round(moment, 3))
    return times


def export_clip(clip_path: Path, dest: Path, fmt: str = "mp4",
                loop_crossfade: float = 0.0, mute: bool = False) -> Path:
    """Конвертирует готовый клип под RedGIFs/веб (webm/gif/mp4) с бесшовной петлёй или без звука."""
    kind = str(fmt or "mp4").strip().lower()
    if kind not in ("mp4", "webm", "gif"):
        kind = "mp4"
    dest.parent.mkdir(parents=True, exist_ok=True)
    info = probe(clip_path)
    dur = float(info.get("duration") or 0.0)
    has_audio = bool(info.get("has_audio")) and not mute and kind != "gif"

    cf = max(0.0, min(0.8, float(loop_crossfade or 0.0)))
    if cf > 0.05 and dur >= max(1.5, cf * 3.0):
        main_dur = dur - cf
        vf = (
            f"[0:v]split=2[vhead][vbody];"
            f"[vhead]trim=0:{cf:.3f},setpts=PTS-STARTPTS[vh];"
            f"[vbody]trim={cf:.3f}:{dur:.3f},setpts=PTS-STARTPTS[vb];"
            f"[vb][vh]xfade=transition=fade:duration={cf:.3f}:offset={max(0.1, main_dur - cf):.3f},format=yuv420p[vloop]"
        )
        v_map = "[vloop]"
        if has_audio:
            af = (
                f"[0:a]asplit=2[ahead][abody];"
                f"[ahead]atrim=0:{cf:.3f},asetpts=PTS-STARTPTS[ah];"
                f"[abody]atrim={cf:.3f}:{dur:.3f},asetpts=PTS-STARTPTS[ab];"
                f"[ab][ah]acrossfade=d={cf:.3f}[aloop]"
            )
            fc = f"{vf};{af}"
            a_map = "[aloop]"
        else:
            fc = vf
            a_map = None
    else:
        fc = ""
        v_map = None
        a_map = None

    cmd = [ffmpeg(), "-y", "-v", "error", "-i", str(clip_path)]
    if kind == "gif":
        palette = "fps=18,scale=540:-1:flags=lanczos,split[s0][s1];[s0]palettegen=stats_mode=diff[p];[s1][p]paletteuse"
        if fc:
            cmd += ["-filter_complex", f"{fc};{v_map}{palette}[out]", "-map", "[out]"]
        else:
            cmd += ["-vf", palette]
        cmd += ["-loop", "0", "-map_metadata", "-1", "-map_chapters", "-1", str(dest)]
    elif kind == "webm":
        if fc:
            cmd += ["-filter_complex", fc, "-map", v_map]
            if a_map:
                cmd += ["-map", a_map]
        else:
            cmd += ["-map", "0:v:0"]
            if has_audio:
                cmd += ["-map", "0:a:0"]
        cmd += [
            "-c:v", "libvpx-vp9", "-crf", "30", "-b:v", "0",
            "-deadline", "realtime", "-cpu-used", "6", "-pix_fmt", "yuv420p",
        ]
        if has_audio:
            cmd += ["-c:a", "libopus", "-b:a", "128k"]
        else:
            cmd += ["-an"]
        cmd += ["-map_metadata", "-1", "-map_chapters", "-1", str(dest)]
    else:
        if fc:
            cmd += ["-filter_complex", fc, "-map", v_map]
            if a_map:
                cmd += ["-map", a_map]
        else:
            cmd += ["-map", "0:v:0"]
            if has_audio:
                cmd += ["-map", "0:a:0"]
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p"]
        if has_audio:
            cmd += ["-c:a", "aac", "-b:a", "128k"]
        else:
            cmd += ["-an"]
        cmd += ["-movflags", "+faststart", "-map_metadata", "-1", "-map_chapters", "-1", str(dest)]

    proc = run(cmd)
    if proc.returncode != 0 or not dest.exists():
        # Запасной кодек libvpx для сборок ffmpeg без libvpx-vp9
        if kind == "webm":
            fb_cmd = [x if x != "libvpx-vp9" else "libvpx" for x in cmd]
            fb_cmd = [x for x in fb_cmd if x not in ("-deadline", "realtime", "-cpu-used", "6")]
            proc = run(fb_cmd)
        if proc.returncode != 0 or not dest.exists():
            raise MediaError("Не удалось экспортировать клип: " + (proc.stderr or "")[-400:])
    return dest


def _cut_highlight_part(
    source: Path,
    start: float,
    end: float,
    part_path: Path,
    *,
    fps: float,
    has_audio: bool,
    ass_path: Optional[Path] = None,
    crf: int = 21,
    encoder: Optional[str] = None,
) -> Path:
    """Вырезает одну сцену хайлайта в оригинальном соотношении сторон с нормализованным звуком."""
    dur = max(0.2, float(end) - float(start))
    part_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = part_path.with_suffix(".tmp.mp4")

    vf_parts = [
        f"fps={fps:.3f}",
        "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "format=yuv420p",
    ]
    if ass_path and ass_path.exists():
        vf_parts.append(f"ass='{_esc(ass_path)}'")
    vf = ",".join(vf_parts)

    cmd = [ffmpeg(), "-y", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(source)]
    if has_audio:
        cmd += ["-vf", vf, "-af", "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"]
    else:
        cmd += [
            "-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-vf", vf, "-map", "0:v:0", "-map", "1:a:0", "-shortest",
        ]

    if encoder:
        cmd += _hw_args(encoder, crf)
    else:
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p"]
    cmd += ["-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(tmp)]

    proc = run(cmd)
    if (proc.returncode != 0 or not tmp.exists()) and encoder:
        # Откат на libx264 если аппаратный энкодер не справился.
        fb = [ffmpeg(), "-y", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", str(source)]
        if has_audio:
            fb += ["-vf", vf, "-af", "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"]
        else:
            fb += [
                "-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
                "-vf", vf, "-map", "0:v:0", "-map", "1:a:0", "-shortest",
            ]
        fb += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
               "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(tmp)]
        proc = run(fb)

    if proc.returncode != 0 or not tmp.exists():
        raise MediaError("Не удалось нарезать сцену хайлайта: " + (proc.stderr or "")[-400:])
    os.replace(tmp, part_path)
    return part_path


def _stitch_crossfade_batch(parts: List[Path], out_path: Path, crossfade: float,
                            encoder: Optional[str] = None, crf: int = 21,
                            faststart: bool = True,
                            on_progress: Optional[Callable[[float], None]] = None,
                            is_cancelled: Optional[Callable[[], bool]] = None) -> Path:
    """Склеивает до ~12 частей с плавным xfade + acrossfade."""
    if len(parts) == 1:
        if parts[0] != out_path:
            import shutil
            shutil.copy2(parts[0], out_path)
        return out_path

    durs = [max(0.2, float(probe(p).get("duration") or 0.0)) for p in parts]
    cf = max(0.05, min(1.0, float(crossfade)))

    cmd = [ffmpeg(), "-y", "-v", "error", "-progress", "pipe:1"]
    for p in parts:
        cmd += ["-i", str(p)]

    v_filters: List[str] = []
    a_filters: List[str] = []
    for i in range(len(parts)):
        v_filters.append(f"[{i}:v]setpts=PTS-STARTPTS[v{i}]")
        a_filters.append(f"[{i}:a]asetpts=PTS-STARTPTS[a{i}]")

    cur_v = "v0"
    cur_a = "a0"
    acc_dur = durs[0]
    for i in range(1, len(parts)):
        seg_cf = min(cf, acc_dur * 0.35, durs[i] * 0.35)
        offset = max(0.05, acc_dur - seg_cf)
        out_v = f"vx{i}" if i < len(parts) - 1 else "vout"
        out_a = f"ax{i}" if i < len(parts) - 1 else "aout"
        v_filters.append(f"[{cur_v}][v{i}]xfade=transition=fade:duration={seg_cf:.3f}:offset={offset:.3f}[{out_v}]")
        a_filters.append(f"[{cur_a}][a{i}]acrossfade=d={seg_cf:.3f}[{out_a}]")
        cur_v = out_v
        cur_a = out_a
        acc_dur = acc_dur + durs[i] - seg_cf

    fc = ";".join(v_filters + a_filters)
    tmp = out_path.with_suffix(".tmp.mp4")
    movflags = ["-movflags", "+faststart"] if faststart else []
    cmd += ["-filter_complex", fc, "-map", "[vout]", "-map", "[aout]"]
    if encoder:
        cmd += _hw_args(encoder, crf)
    else:
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p"]
    cmd += ["-c:a", "aac", "-b:a", "160k"] + movflags + [str(tmp)]

    result = _run_ffmpeg(cmd, acc_dur, on_progress=on_progress, is_cancelled=is_cancelled)
    if result.get("cancelled"):
        raise Cancelled()
    ok = result.get("returncode") == 0 and tmp.exists()
    if not ok and encoder:
        fb = cmd[:cmd.index("-map") + 4] + [
            "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "160k",
        ] + movflags + [str(tmp)]
        result = _run_ffmpeg(fb, acc_dur, on_progress=on_progress, is_cancelled=is_cancelled)
        if result.get("cancelled"):
            raise Cancelled()
        ok = result.get("returncode") == 0 and tmp.exists()
    if not ok:
        raise MediaError("Не удалось склеить хайлайт: " + (result.get("tail") or "")[-400:])
    os.replace(tmp, out_path)
    return out_path


def _mix_highlight_music(video_path: Path, music_path: Path, volume_pct: float) -> None:
    """Подмешивает фоновую музыку в готовый хайлайт с автоприглушением (sidechain ducking) на речи."""
    vol = max(0.02, min(1.0, float(volume_pct) / 100.0))
    tmp = video_path.with_suffix(".music.tmp.mp4")
    fc = (
        f"[0:a]asplit=2[voice][sc];"
        f"[1:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,volume={vol:.3f}[mus];"
        f"[mus][sc]sidechaincompress=threshold=0.03:ratio=6:attack=80:release=450[ducked];"
        f"[voice][ducked]amix=inputs=2:duration=first:normalize=0[aout]"
    )
    cmd = [
        ffmpeg(), "-y", "-v", "error",
        "-i", str(video_path),
        "-stream_loop", "-1", "-i", str(music_path),
        "-filter_complex", fc,
        "-map", "0:v:0", "-map", "[aout]",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart",
        str(tmp),
    ]
    proc = run(cmd)
    if proc.returncode == 0 and tmp.exists() and tmp.stat().st_size > 1024:
        os.replace(tmp, video_path)
    elif tmp.exists():
        try:
            tmp.unlink()
        except OSError:
            pass


def render_highlight(
    source: Path,
    scenes: List[Dict[str, Any]],
    out_path: Path,
    workdir: Path,
    *,
    crossfade: float = 0.35,
    subtitles_fn: Optional[Callable[[Dict[str, Any], Path], Optional[Path]]] = None,
    music_path: Optional[Path] = None,
    music_volume: float = 0.0,
    on_progress: Optional[Callable[[float, str], None]] = None,
    is_cancelled: Optional[Callable[[], bool]] = None,
    info: Optional[Dict[str, Any]] = None,
) -> Path:
    """Нарезает выбранные сцены в оригинальном аспекте и склеивает их в один хайлайт."""
    if not scenes:
        raise MediaError("Нет выбранных сцен для сборки хайлайта.")
    info = info or probe(source)
    fps = float(info.get("fps") or 30.0)
    fps = max(24.0, min(60.0, fps))
    has_audio = bool(info.get("has_audio", True))
    encoder = hw_encoder()

    parts_dir = workdir / "hl_parts"
    parts_dir.mkdir(parents=True, exist_ok=True)
    parts: List[Path] = []
    total = len(scenes)
    for idx, sc in enumerate(scenes):
        if is_cancelled and is_cancelled():
            raise Cancelled()
        cid = str(sc.get("id") or f"scene_{idx}")
        sub_tag = "sub" if subtitles_fn else "raw"
        part_path = parts_dir / f"{cid}_{sub_tag}.mp4"
        if not part_path.exists() or part_path.stat().st_size < 1024:
            ass_path = subtitles_fn(sc, parts_dir / f"{cid}.ass") if subtitles_fn else None
            _cut_highlight_part(
                source, float(sc["start"]), float(sc["end"]), part_path,
                fps=fps, has_audio=has_audio, ass_path=ass_path, encoder=encoder,
            )
        parts.append(part_path)
        if on_progress:
            on_progress((idx + 1) / max(1, total) * 0.75, f"Подготовка сцен: {idx + 1} из {total}")

    if is_cancelled and is_cancelled():
        raise Cancelled()
    if on_progress:
        on_progress(0.82, f"Склейка {total} сцен в хайлайт…")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    cf = max(0.0, float(crossfade or 0.0))

    def stitch_progress(start: float, end: float, label: str):
        if not on_progress:
            return None

        def report(p: float) -> None:
            value = max(0.0, min(1.0, float(p)))
            on_progress(start + (end - start) * value, f"{label} {int(value * 100)}%")

        return report

    if len(parts) == 1:
        import shutil
        shutil.copy2(parts[0], out_path)
    elif cf <= 0.05:
        concat_txt = parts_dir / "concat.txt"
        concat_txt.write_text(
            "\n".join(f"file '{str(p.resolve()).replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'" for p in parts),
            encoding="utf-8",
        )
        tmp = out_path.with_suffix(".tmp.mp4")
        proc = run([ffmpeg(), "-y", "-v", "error", "-f", "concat", "-safe", "0",
                    "-i", str(concat_txt), "-c", "copy", "-movflags", "+faststart", str(tmp)])
        if proc.returncode != 0 or not tmp.exists():
            raise MediaError("Не удалось склеить хайлайт: " + (proc.stderr or "")[-400:])
        os.replace(tmp, out_path)
    else:
        # Батчинг по 10 сцен, чтобы не перегружать filter_complex на длинных фильмах.
        batch_size = 10
        if len(parts) <= batch_size + 2:
            _stitch_crossfade_batch(
                parts, out_path, cf, encoder=encoder,
                on_progress=stitch_progress(0.82, 0.94, "Склейка сцен…"),
                is_cancelled=is_cancelled,
            )
        else:
            batches: List[Path] = []
            total_batches = (len(parts) + batch_size - 1) // batch_size
            for b_idx in range(0, len(parts), batch_size):
                if is_cancelled and is_cancelled():
                    raise Cancelled()
                chunk = parts[b_idx:b_idx + batch_size]
                b_path = parts_dir / f"batch_{b_idx // batch_size}.mp4"
                n = b_idx // batch_size
                start = 0.82 + 0.08 * n / total_batches
                end = 0.82 + 0.08 * (n + 1) / total_batches
                _stitch_crossfade_batch(
                    chunk, b_path, cf, encoder=encoder, faststart=False,
                    on_progress=stitch_progress(start, end, f"Склейка батча {n + 1}/{total_batches}…"),
                    is_cancelled=is_cancelled,
                )
                batches.append(b_path)
            _stitch_crossfade_batch(
                batches, out_path, cf, encoder=encoder,
                on_progress=stitch_progress(0.90, 0.94, "Финальная склейка…"),
                is_cancelled=is_cancelled,
            )

    if music_path and Path(music_path).exists() and float(music_volume or 0) > 0:
        if on_progress:
            on_progress(0.94, "Наложение фоновой музыки (auto-ducking)…")
        _mix_highlight_music(out_path, Path(music_path), float(music_volume))

    if on_progress:
        on_progress(1.0, "Хайлайт готов")
    return out_path




