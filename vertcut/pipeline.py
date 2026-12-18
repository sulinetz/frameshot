"""Оркестрация: скачивание → распознавание → поиск моментов → рендер клипов."""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
import traceback
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import (ads, analyze, app_settings, composition, db, downloader, platforms,
               reframe, render, semantic, speakers, subtitles, timeline, transcribe,
               utils)
from .errors import Cancelled
from .config import PROJECTS_DIR, get_env

DEFAULT_OPTIONS: Dict[str, Any] = {
    "count": 0,
    "min_dur": 15,
    "max_dur": 60,
    "target_dur": 32,
    "language": "auto",
    "asr_profile": "",
    "whisper_model": "",
    "aspect": "9:16",
    "mode": "auto",
    "crop_smooth": "off",
    "subtitles": True,
    "accent": "yellow",
    "uppercase": True,
    "show_hook": True,
    "cookies_browser": "",
    "sub_size": 118,
    "sub_font": "montserrat",
    "sub_position": "bottom",
    "sub_offset": 0,
    "sub_speed": "calm",
    "line_gap": 0,
    "keep_fps": True,
    "export_subs": False,
    "look": "none",
    "vignette": False,
    "grain": False,
    "zoom": 100,
    "bitrate": 0,
    "music_volume": 8,
    "hflip": False,
    "tilt": 0.0,
    "speed": 1.0,
    "pitch": 1.0,
    "jump_cuts": False,
    "filler_cuts": False,
    "scene_cuts": False,
    "podcast_ratio": 0.5,
    "podcast_swap": False,
    "speaker_focus": False,
    "speaker_labels": False,
    "cut_zoom": False,
    "bg_video": "random",
    "split_ratio": 0.5,
    "adhd_bg": "",
    "adhd_top_fill": "cover",
    "adhd_bottom_fill": "cover",
    "adhd_top_scale": 1.0,
    "adhd_top_offset_x": 0.0,
    "adhd_top_offset_y": 0.0,
    "adhd_bottom_scale": 1.0,
    "adhd_bottom_offset_x": 0.0,
    "adhd_bottom_offset_y": 0.0,
    "adhd_bottom_speed": 1.0,
    "adhd_bottom_start": -1.0,
    "adhd_bottom_volume": 0.0,
    "ads_enabled": True,
    "ad_events": [],
    "promo_footage": "",
    "promo_mode": "overlay",
    "promo_scale": 60,
    "promo_pos": "bottom",
    "promo_x": 0.5,
    "promo_y": 0.5,
    "promo_fill": "cover",
    "promo_key_color": "none",
    "promo_timing": "loop",
    "promo_start_sec": 2.0,
    "promo_duration_sec": 4.0,
    "promo_period_sec": 20.0,
    "promo_audio_vol": 0,
    "promo_split_ratio": 0.7,
    "platform": platforms.DEFAULT_PLATFORM,
    "layout": "",
    "select": "smart",
    "picker": "local",
    "mood_filter": [],
    "type_filter": [],
    "min_score": 0.0,
    "subtitle_source": "auto",
    "subtitle_track": -1,
    "max_height": 1080,
    "segments": False,
    "force_hd": False,
    "audio_track": -1,
    "audio_lang": "auto",
    "external_audio": False,
    "external_audio_track": -1,
    "audio_offset": 0.0,
    "export_order": "chrono",
    "auto_trim_bars": False,
    "facecam_rect": "",
    "content_rect": "",
    "censor_enabled": False,
    "censor_mode": "beep",
    "censor_words": "",
    "live_count": 3,
    "live_max_clips": 0,
    "live_window_min": 0,
    "task_mode": "clips",
    "highlight_target_min": 10,
    "highlight_focus": "",
    "highlight_crossfade": 0.35,
    "highlight_use_dynamics": True,
    "llm_context": "",
}

# Единый список настроек, которые попадают в клип. Его используют
# _clip_settings, process_project, rerender_clip, live._settings и ClipEdit.
CLIP_SETTING_KEYS = (
    "aspect", "mode", "crop_smooth", "subtitles", "accent", "uppercase", "show_hook",
    "sub_size", "sub_font", "sub_position", "sub_offset", "sub_speed", "line_gap",
    "platform", "layout", "look", "vignette", "grain", "zoom", "bitrate",
    "music_volume", "hflip", "tilt", "speed", "pitch", "jump_cuts",
    "filler_cuts", "scene_cuts", "podcast_ratio", "podcast_swap",
    "speaker_focus", "speaker_labels", "cut_zoom",
    "bg_video", "split_ratio", "segments", "export_subs",
    "adhd_bg", "adhd_top_fill", "adhd_bottom_fill",
    "adhd_top_scale", "adhd_top_offset_x", "adhd_top_offset_y",
    "adhd_bottom_scale", "adhd_bottom_offset_x", "adhd_bottom_offset_y",
    "adhd_bottom_speed", "adhd_bottom_start", "adhd_bottom_volume",
    "ads_enabled", "ad_events",
    "promo_footage", "promo_mode", "promo_scale", "promo_pos",
    "promo_x", "promo_y", "promo_fill", "promo_key_color",
    "promo_timing", "promo_start_sec", "promo_duration_sec",
    "promo_period_sec", "promo_audio_vol", "promo_split_ratio",
    "audio_track", "external_audio", "external_audio_track", "audio_offset",
    "auto_trim_bars", "facecam_rect", "content_rect",
    "censor_enabled", "censor_mode", "censor_words",
)

# Разбор да/нет живёт в composition: один код для проекта, редактора и API.
_as_bool = composition.as_bool


def normalize_options(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    opts = dict(DEFAULT_OPTIONS)
    if raw:
        for key, value in raw.items():
            if value is not None:
                opts[key] = value

    # Простые диапазоны и перечисления берём из composition, чтобы проект,
    # редактор клипа и API не расходились в границах. Сложные правила
    # (длительности, имена файлов, фильтры) остаются ниже.
    special = {
        "sub_position", "bg_video", "adhd_bg", "sub_font",
        "ad_events", "promo_footage", "facecam_rect", "content_rect",
    }
    opts.update(composition.apply({
        key: opts.get(key) for key in composition.EDITABLE
        if key in opts and key not in special
    }))

    try:
        opts["count"] = max(0, min(200, int(opts.get("count") or 0)))
    except (TypeError, ValueError):
        opts["count"] = 0
    try:
        opts["min_dur"] = max(3, min(120, int(opts["min_dur"])))
        opts["max_dur"] = max(opts["min_dur"] + 3, min(180, int(opts["max_dur"])))
        opts["target_dur"] = max(opts["min_dur"], min(opts["max_dur"], int(opts["target_dur"])))
    except (TypeError, ValueError):
        opts.update({"min_dur": 15, "max_dur": 60, "target_dur": 32})
    if not subtitles.font_exists(opts.get("sub_font") or ""):
        opts["sub_font"] = "montserrat"
    if opts.get("sub_position") not in subtitles.POSITIONS:
        opts["sub_position"] = "middle" if opts.get("layout") in ("adhd", "podcast") else "bottom"
    if (opts.get("layout") in ("adhd", "podcast") and (raw or {}).get("sub_position") is None
            and (raw or {}).get("layout") in ("adhd", "podcast")):
        opts["sub_position"] = "middle"

    bg = str(opts.get("bg_video") or "random").strip()
    if not bg or "/" in bg or "\\" in bg or ".." in bg:
        bg = "random"
    opts["bg_video"] = bg
    adhd_bg = str(opts.get("adhd_bg") or "").strip()
    if adhd_bg and ("/" in adhd_bg or "\\" in adhd_bg or ".." in adhd_bg):
        adhd_bg = ""
    opts["adhd_bg"] = adhd_bg

    opts["ad_events"] = ads.normalize_events(opts.get("ad_events"))
    promo_id = str(opts.get("promo_footage") or "").strip()
    if promo_id and ("/" in promo_id or "\\" in promo_id or ".." in promo_id):
        promo_id = ""
    opts["promo_footage"] = promo_id[:80]
    opts["facecam_rect"] = composition.normalize_norm_rect(opts.get("facecam_rect"))
    opts["content_rect"] = composition.normalize_norm_rect(opts.get("content_rect"))

    if opts.get("select") not in ("smart", "even", "action"):
        opts["select"] = "smart"
    if opts.get("picker") not in semantic.PICKERS:
        opts["picker"] = "local"
    raw_moods = opts.get("mood_filter")
    if isinstance(raw_moods, str):
        raw_moods = [x for x in re.split(r"[,;\n\r]+", raw_moods) if x.strip()]
    if not isinstance(raw_moods, (list, tuple)):
        raw_moods = []
    opts["mood_filter"] = list(dict.fromkeys(
        m for m in (analyze.normalize_mood(x) for x in raw_moods) if m))[:20]
    raw_types = opts.get("type_filter")
    if isinstance(raw_types, str):
        raw_types = re.split(r"[,\s]+", raw_types)
    if not isinstance(raw_types, (list, tuple)):
        raw_types = []
    opts["type_filter"] = list(dict.fromkeys(
        t for t in (str(x).strip().lower() for x in raw_types)
        if t in semantic.CONTENT_TYPES))
    try:
        opts["min_score"] = round(max(0.0, min(1.0, float(opts.get("min_score") or 0.0))), 2)
    except (TypeError, ValueError):
        opts["min_score"] = 0.0
    if opts.get("subtitle_source") not in ("auto", "whisper", "embedded"):
        opts["subtitle_source"] = "auto"
    try:
        opts["subtitle_track"] = max(-1, min(64, int(opts.get("subtitle_track", -1))))
    except (TypeError, ValueError):
        opts["subtitle_track"] = -1
    raw_lang = str(opts.get("audio_lang") or "auto").strip().lower()
    if raw_lang in ("", "auto", "none"):
        opts["audio_lang"] = "auto"
    else:
        code = utils.normalize_language(raw_lang)
        opts["audio_lang"] = code if re.fullmatch(r"[a-z]{2,3}", code or "") else "auto"
    if opts.get("export_order") not in ("chrono", "score"):
        opts["export_order"] = "chrono"
    try:
        mh = int(opts.get("max_height", 1080))
    except (TypeError, ValueError):
        mh = 1080
    opts["max_height"] = mh if mh in (2160, 1440, 1080, 720, 480, 360) else 1080
    opts["segments"] = _as_bool(opts.get("segments"), False)
    opts["keep_fps"] = _as_bool(opts.get("keep_fps", True), True)
    opts["force_hd"] = _as_bool(opts.get("force_hd"), False)
    raw_profile = str(opts.get("asr_profile") or "").strip().lower()
    opts["asr_profile"] = raw_profile if raw_profile in transcribe.ASR_PROFILES else ""
    opts["whisper_model"] = app_settings.normalize_whisper_model(
        opts.get("whisper_model")) if opts.get("whisper_model") else ""
    raw_language = str(opts.get("language") or "auto").strip().lower()
    if raw_language in ("", "auto"):
        opts["language"] = ""
    else:
        code = utils.normalize_language(raw_language)
        opts["language"] = code if re.fullmatch(r"[a-z]{2,3}", code or "") else ""
    for key, default, low, high in (
        ("live_count", 3, 1, 10),
        ("live_max_clips", 0, 0, 200),
        ("live_window_min", 0, 0, 30),
    ):
        try:
            raw_v = opts.get(key)
            val = default if raw_v is None or raw_v == "" else int(raw_v)
            opts[key] = max(low, min(high, val))
        except (TypeError, ValueError):
            opts[key] = default
    return opts


CANCELLED: set = set()


def request_cancel(pid: str) -> None:
    CANCELLED.add(pid)


def clear_cancel(pid: str) -> None:
    CANCELLED.discard(pid)


def _check_cancel(pid: str) -> None:
    if pid in CANCELLED:
        raise Cancelled()


def _update(pid: str, **fields: Any) -> None:
    db.update_project(pid, **fields)


def _heartbeat(pid: str, label):
    """Обновляет этап раз в 5 секунд, чтобы интерфейс не выглядел зависшим.

    ``label`` — строка или функция без аргументов: пока модель распознавания
    качается, текст этапа должен меняться («Скачиваю модель… 120 из 460 МБ»),
    а не затираться общим «Распознавание речи».
    """
    import threading

    stop = threading.Event()
    started = time.time()

    def run() -> None:
        while not stop.wait(5):
            try:
                # Только этап: статус и прогресс остаются за рабочим потоком.
                text = label() if callable(label) else label
                db.set_stage_if_active(pid, f"{text} · {int(time.time() - started)} с")
            except Exception:
                pass

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return stop, thread


def _asr_stage_label(profile: str = "", model: str = ""):
    """Текст этапа распознавания: отдельно загрузка модели, отдельно работа.

    Пока модель не скачана, честно показываем загрузку и её объём — иначе
    пользователь видит «Распознавание речи» и не понимает, почему нет
    субтитров и почему так долго.
    """
    def label() -> str:
        try:
            info = transcribe.model_status(profile, model)
        except Exception:  # noqa: BLE001 — этап не должен ронять обработку
            return "Распознавание речи"
        if info.get("cached"):
            return "Распознавание речи"
        size = int(info.get("size_mb") or 0)
        partial = int(info.get("partial_mb") or 0)
        if size > 0:
            partial = min(partial, size)
        if partial > 0 and size > 0:
            percent = int(round(partial * 100.0 / size))
            return (f"Скачиваю модель распознавания речи · "
                    f"{partial} из {size} МБ ({percent}%)")
        return "Скачиваю модель распознавания речи (один раз)"

    return label


def _download_phase(pid: str, project: Dict[str, Any], opts: Dict[str, Any],
                    workdir: Path, progress: Callable[[float, str], None]) -> Path:
    """Скачивает исходник, пишет метаданные и возвращает путь к файлу."""
    # Повтор после отмены не должен заново качать часовое видео: исходник уже
    # лежит в папке проекта. Единственное исключение — принудительное HD.
    if not opts.get("force_hd"):
        for name in ("source.mp4", "source.mkv", "source.webm", "source.mov", "source.m4a", "source.mp3"):
            cached = workdir / name
            if cached.exists() and cached.stat().st_size > 1024:
                try:
                    info = utils.probe(cached)
                except Exception:  # noqa: BLE001
                    break
                if info.get("duration", 0) >= 5:
                    progress(0.98, "Исходник уже скачан · пропускаю загрузку")
                    _update(pid, source=str(cached), duration=round(info["duration"], 2))
                    db.merge_meta(pid, {"width": info["width"], "height": info["height"],
                                        "source_height": info["height"],
                                        "audio_tracks": info.get("audio_streams") or []})
                    _apply_audio_pick(pid, opts, info.get("audio_streams"))
                    return cached
    if project["url"].startswith("local:"):
        source = Path(project.get("source") or (workdir / "source.mp4"))
        if not source.exists():
            raise RuntimeError("Загруженный файл не найден, попробуйте загрузить снова.")
        meta = {"path": source, "title": project.get("title"), "duration": None,
                "uploader": None, "extractor": "upload"}
    else:
        try:
            if downloader.is_direct_media(project["url"]):
                meta = downloader.download_file(
                    project["url"], workdir,
                    progress=lambda p, st: progress(p * 0.9, st))
            else:
                meta = downloader.download(
                    project["url"], workdir,
                    progress=lambda p, st: progress(p * 0.9, st),
                    browser=opts.get("cookies_browser") or None,
                    force_hd=opts.get("force_hd", False),
                    max_height=int(opts.get("max_height", 1080)),
                    audio_lang=opts.get("audio_lang"),
                )
        except downloader.DownloadError as exc:
            raise RuntimeError(str(exc)) from exc

    source: Path = meta["path"]
    info = utils.probe(source)
    duration = info["duration"] or meta.get("duration") or 0
    if duration < 5:
        raise RuntimeError("Видео слишком короткое для нарезки.")
    try:
        subtitle_tracks = utils.subtitle_streams(source)
    except Exception:  # noqa: BLE001
        subtitle_tracks = []
    _update(pid, title=meta.get("title") or project["title"], duration=round(duration, 2),
            source=str(source), thumb=None)
    db.merge_meta(pid, {
        "width": info["width"], "height": info["height"],
        "source_height": info["height"], "quality": meta.get("quality"),
        "max_height": meta.get("max_height"),
        "selected_format": meta.get("selected_format"),
        "vcodec": meta.get("vcodec"), "fps": meta.get("fps"),
        "download_seconds": meta.get("download_seconds"),
        "merge_seconds": meta.get("merge_seconds"),
        "avg_speed_mbps": meta.get("avg_speed_mbps"),
        "fallback": meta.get("fallback"),
        "fallback_reason": meta.get("fallback_reason"),
        "uploader": meta.get("uploader"), "extractor": meta.get("extractor"),
        "audio_tracks": info.get("audio_streams") or [],
        "subtitle_tracks": subtitle_tracks,
        "heatmap": meta.get("heatmap") or [],
    })
    # Выбор дорожки — один раз на проект: распознавание, замер громкости и
    # рендер должны получить один и тот же индекс.
    _apply_audio_pick(pid, opts, info.get("audio_streams"))
    return source


def _words_timing(words: List[Dict[str, Any]]) -> str:
    """`approx` — время слов из готовых субтитров распределено ровно."""
    return "approx" if any(w.get("timing") == "approx" for w in (words or [])) else "exact"


def _clip_settings(opts: Dict[str, Any]) -> Dict[str, Any]:
    settings = {key: opts[key] for key in CLIP_SETTING_KEYS if key in opts}
    settings["focus_x"] = 0.5
    settings["fps"] = None if opts.get("keep_fps", True) else 30.0
    return settings


def _audio_track(opts: Dict[str, Any]) -> Optional[int]:
    return _track_index(opts.get("audio_track", -1))


def _track_index(value: Any) -> Optional[int]:
    try:
        index = int(value)
    except (TypeError, ValueError):
        return None
    return index if index >= 0 else None


def _stream_language(streams: List[Dict[str, Any]], index: Optional[int]) -> str:
    if index is None:
        return ""
    for position, stream in enumerate(streams or []):
        try:
            current = int(stream.get("index", position))
        except (TypeError, ValueError):
            current = position
        if current == int(index):
            return str(stream.get("language") or "")
    return ""


def _resolve_audio_track(opts: Dict[str, Any],
                         streams: Optional[List[Dict[str, Any]]] = None) -> Optional[int]:
    """Какую дорожку брать: явный выбор сильнее языка, `auto` — как раньше."""
    explicit = _track_index(opts.get("audio_track", -1))
    if explicit is not None:
        return explicit
    lang = str(opts.get("audio_lang") or "auto").strip().lower()
    if not streams or lang in ("", "auto"):
        return None
    prefer = (lang, "rus") if lang == "ru" else (lang,)
    return utils.pick_audio_track(streams, prefer=prefer)


def _apply_audio_pick(pid: str, opts: Dict[str, Any],
                      streams: Optional[List[Dict[str, Any]]]) -> Optional[int]:
    """Выбирает дорожку один раз при старте и запоминает решение.

    Важно, чтобы распознавание, замер громкости и рендер получили один и тот
    же индекс: иначе слова не совпадут со звуком.
    """
    streams = list(streams or [])
    explicit = _track_index(opts.get("audio_track", -1))
    lang = str(opts.get("audio_lang") or "auto").strip().lower()
    if explicit is not None:
        chosen: Optional[int] = explicit
        reason = "manual"
    else:
        chosen = _resolve_audio_track(opts, streams)
        if chosen is None:
            reason = "default"
        else:
            language = _stream_language(streams, chosen)
            wanted = lang not in ("", "auto")
            matches = wanted and utils.normalize_language(language) == utils.normalize_language(lang)
            reason = "language" if matches else ("fallback" if wanted else "quality")
    opts["audio_track"] = chosen if chosen is not None else -1
    pick = {
        "index": chosen,
        "language": _stream_language(streams, chosen),
        "reason": reason,
        "label": utils.describe_audio_pick(streams, chosen),
        "requested": lang,
    }
    db.merge_meta(pid, {"audio_pick": pick})
    return chosen


def _prepare_segments(pid: str, project: Dict[str, Any], opts: Dict[str, Any],
                      workdir: Path, progress: Callable[[float, str], None]) -> None:
    """Экономный режим: аудио → анализ → предпросмотр одного момента."""
    progress(0.02, "Скачивание аудио")
    audio = downloader.download_audio(
        project["url"], workdir, browser=opts.get("cookies_browser") or None,
        progress=lambda p, st: progress(0.02 + p * 0.28, st),
        audio_lang=opts.get("audio_lang"),
    )
    duration = float(audio.get("duration") or 0) or utils.media_duration(audio["path"])
    if duration < 5:
        raise RuntimeError("Видео слишком короткое для нарезки.")
    try:
        econ_streams = utils.audio_streams(audio["path"])
    except Exception:  # noqa: BLE001
        econ_streams = []
    _apply_audio_pick(pid, opts, econ_streams)

    select = opts.get("select") or "smart"
    transcript: Optional[Dict[str, Any]] = None
    no_speech = False
    if select == "even" and not opts.get("subtitles") and not opts.get("export_subs"):
        progress(0.55, "Нарезка на равные части")
    else:
        stage_label = _asr_stage_label(opts.get("asr_profile") or "",
                                       opts.get("whisper_model") or "")
        progress(0.32, stage_label())
        stop_hb, hb_thread = _heartbeat(pid, stage_label)
        try:
            transcript = transcribe.transcribe(
                audio["path"], workdir, language=opts.get("language") or None,
                on_progress=lambda p, st: progress(0.32 + p * 0.38, f"{st} {int(p*100)}%"),
                profile=opts.get("asr_profile") or "",
                model=opts.get("whisper_model") or "",
            )
        except transcribe.TranscriptionError:
            # музыку и клипы без речи режем на равные части вместо ошибки
            traceback.print_exc()
            no_speech = True
        finally:
            stop_hb.set(); hb_thread.join(timeout=1)

    engine = (transcript or {}).get("engine")
    save_transcript(workdir, transcript)
    if engine is None and (no_speech or select == "even"):
        engine = "even-split"
    _update(pid, title=audio.get("title") or project["title"], duration=round(duration, 2),
            source=str(audio["path"]), language=(transcript or {}).get("language"))
    db.merge_meta(pid, {"width": 0, "height": 0, "segments_mode": True,
                        "audio_size": audio.get("size"), "engine": engine,
                        "no_speech": bool(no_speech),
                        "asr_model": (transcript or {}).get("model") or "",
                        "asr_profile": (transcript or {}).get("asr_profile") or "",
                        "asr_warning": (transcript or {}).get("warning") or "",
                        "segments": len((transcript or {}).get("segments") or [])})

    if select == "even" or no_speech:
        progress(0.72, "Нарезка на равные части")
        found = _even_segments(duration, opts, transcript)
    else:
        progress(0.72, "Поиск вирусных моментов")
        found = analyze.find_segments(
            transcript["segments"], audio["path"], duration,
            count=opts["count"] or _auto_count(duration, opts), min_dur=opts["min_dur"],
            max_dur=opts["max_dur"], target_dur=opts["target_dur"],
            platform=opts["platform"],
            wav=workdir / "audio16k.wav",
            min_score=opts["min_score"],
            mood_filter=opts["mood_filter"],
            type_filter=opts["type_filter"],
        )
    if not found:
        raise RuntimeError("Не нашлось связных фрагментов. Попробуйте увеличить длину клипа.")

    settings = _clip_settings(opts)
    db.clear_clips(pid)
    for i, cand in enumerate(found):
        db.add_clip(pid, i, cand["start"], cand["end"], cand["score"], cand["title"],
                    cand["hook"], cand["caption"], cand["words"],
                    {**settings, "score_parts": cand.get("parts") or {},
                     "mood": cand.get("mood") or "",
                     "why": cand.get("why") or "",
                     "content_types": list(cand.get("content_types") or []),
                     "picker": cand.get("source") or "",
                     "timing": _words_timing(cand.get("words") or [])},
                    status="pending")

    # короткий предпросмотр первого момента, чтобы окно шаблона было с видео
    first = found[0]
    preview_path = workdir / "preview.mp4"
    try:
        progress(0.78, "Скачивание предпросмотра")
        sec_start = max(0.0, first["start"] - 0.5)
        sec_end = min(duration, first["end"] + 0.5)
        part = downloader.download_section(
            project["url"], workdir / "preview_src", sec_start, sec_end,
            progress=lambda p, st: progress(0.78 + p * 0.16, st),
            browser=opts.get("cookies_browser") or None, max_height=360,
            audio_lang=opts.get("audio_lang"),
        )
        shutil.copy2(part, preview_path)
        shutil.rmtree(workdir / "preview_src", ignore_errors=True)
    except Exception:
        preview_path.unlink(missing_ok=True)
        traceback.print_exc()

    _update(pid, status="review", progress=100, error=None,
            stage=f"Найдено {len(found)} моментов · настройте субтитры")
    db.merge_meta(pid, {"pending": len(found)})


def _process_segments(pid: str, project: Dict[str, Any], opts: Dict[str, Any],
                      workdir: Path, progress: Callable[[float, str], None]) -> None:
    started = time.time()
    clips = [c for c in db.list_clips(pid) if c["status"] == "pending"]
    total = len(clips)
    if not total:
        raise RuntimeError("Список моментов пуст — запустите анализ заново.")
    duration = float(project.get("duration") or 0)
    rendered = 0
    sections = workdir / "sections"
    sections.mkdir(parents=True, exist_ok=True)
    settings = _clip_settings(opts)
    for i, clip in enumerate(clips):
        _check_cancel(pid)
        base = i / total
        label = f"Момент {i + 1} из {total}"
        # Настройки клипа могли уточняться в редакторе: не теряем описание
        # момента и метку точности таймингов при повторной обработке.
        keep = {key: value for key, value in (clip.get("settings") or {}).items()
                if key in ("mood", "why", "content_types", "score_parts",
                           "picker", "timing")}
        db.update_clip(clip["id"], status="rendering", settings={**settings, **keep})


        def sub_progress(p: float, st: str, _i: int = i) -> None:
            progress(0.55 + (_i + p) / total * 0.45, f"{st} · {label}")

        try:
            sec_start = max(0.0, float(clip["start"]) - 0.5)
            sec_end = min(duration or float(clip["end"]) + 1, float(clip["end"]) + 0.5)
            part = downloader.download_section(
                project["url"], sections / clip["id"], sec_start, sec_end,
                progress=sub_progress, browser=opts.get("cookies_browser") or None,
                max_height=int(opts.get("max_height", 1080)),
                audio_lang=opts.get("audio_lang"),
            )
            actual = utils.media_duration(part)
            offset = max(0.0, float(clip["start"]) - sec_start)
            words = []
            for w in clip["words"]:
                words.append({**w, "start": float(w["start"]) - sec_start,
                              "end": float(w["end"]) - sec_start})
            virtual = {**clip, "start": offset,
                       "end": min(actual, offset + (float(clip["end"]) - float(clip["start"]))),
                       "words": words}
            # Скачанный фрагмент содержит одну дорожку — индекс полного исходника
            # к нему неприменим, как и внешний дубляж: он разложен по всему видео.
            _render_one(part, workdir, virtual,
                        {**settings, "audio_track": -1, "external_audio": False},
                        lambda p, _i=i: progress(0.55 + (_i + p) / total * 0.45, label),
                        is_cancelled=lambda: pid in CANCELLED)
            db.update_clip(clip["id"], status="ready", error=None)
            rendered += 1
            shutil.rmtree(sections / clip["id"], ignore_errors=True)
        except Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            db.update_clip(clip["id"], status="error", error=str(exc)[:400])

    elapsed = round(time.time() - started, 1)
    if rendered == 0:
        raise RuntimeError("Не удалось скачать и отрендерить ни одного момента.")
    _update(pid, status="done", progress=100, stage=f"Готово: {rendered} клипов",
            error=None)
    db.merge_meta(pid, {"clips": rendered})


def prepare_project(pid: str) -> None:
    """Скачивает видео и переводит проект в режим настройки субтитров."""
    project = db.get_project(pid)
    if not project:
        return
    opts = normalize_options(project.get("options"))
    workdir = PROJECTS_DIR / pid
    workdir.mkdir(parents=True, exist_ok=True)

    def progress(value: float, stage: str) -> None:
        _check_cancel(pid)
        _update(pid, progress=round(max(0.0, min(1.0, value)) * 100, 1), stage=stage,
                status="preparing")

    try:
        progress(0.01, "Подготовка")
        _update(pid, status="preparing", error=None)
        if opts.get("segments") and not project["url"].startswith("local:"):
            _prepare_segments(pid, project, opts, workdir, progress)
            return
        progress(0.02, "Загрузка видео")
        source = _download_phase(pid, project, opts, workdir, progress)
        info = utils.probe(source)
        took = (db.get_project(pid) or {}).get("meta", {}).get("download_seconds")
        took_txt = f" за {took:.0f} с" if took else ""
        if info["width"] and info["width"] < info["height"]:
            res_txt = f"{info['width']}×{info['height']}"
        else:
            res_txt = f"{info['height']}p"
        _update(pid, status="review", progress=100, error=None,
                stage=f"Видео готово ({res_txt}{took_txt}) · настройте субтитры")
    except Cancelled:
        _update(pid, status="cancelled", stage="Загрузка отменена", error=None)
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        _update(pid, status="error", error=str(exc)[:600], stage="Ошибка загрузки")


def _auto_count(duration: float, opts: Dict[str, Any]) -> int:
    """Сколько клипов получится при выбранной длине, если число не задано.

    Иначе «1–2 минуты» превращаются в десятки 20-секундных кусков: жёсткое
    число из формы перебивает длительность.
    """
    target = max(1.0, float(opts.get("target_dur") or 60))
    return max(1, min(200, int(round(max(1.0, float(duration)) / target))))


def _even_segments(duration: float, opts: Dict[str, Any],
                   transcript: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Ровная нарезка: делит видео на равные части без анализа речи.

    Нужна, когда «умные моменты» не требуются — например, нарезка серии
    на равные куски. Если субтитры включены, слова вырезаются из транскрипта
    по времени, чтобы караоке работало.
    """
    duration = max(1.0, float(duration))
    count = int(opts.get("count") or 0)
    explicit = count > 0
    if count <= 0:
        count = _auto_count(duration, opts)
    count = max(1, min(200, count))
    max_dur = max(5.0, float(opts.get("max_dur") or 60))
    min_dur = max(3.0, float(opts.get("min_dur") or 15))
    step = duration / count
    # Если количество задано вручную — делим ровно на столько частей.
    # Иначе подгоняем число кусков под выбранную длительность.
    if not explicit:
        while step > max_dur and count < 200:
            count = min(200, count + max(1, int(step / max_dur)))
            step = duration / count
        while step < min_dur and count > 1:
            count -= 1
            step = duration / count

    segments = (transcript or {}).get("segments") or []
    out: List[Dict[str, Any]] = []
    for i in range(count):
        start = round(i * step, 2)
        end = round(min(duration, (i + 1) * step), 2)
        if end - start < 1.0:
            continue
        words = [
            w for seg in segments
            if float(seg.get("end") or 0) > start and float(seg.get("start") or 0) < end
            for w in (seg.get("words") or [])
        ]
        out.append({
            "start": start, "end": end, "score": 0.5,
            "title": f"Часть {i + 1}", "hook": "", "caption": "",
            "words": words, "parts": {},
        })
    return out


def _hook_allowed(transcript: Dict[str, Any]) -> bool:
    """Хук имеет смысл для кириллицы и латиницы, но не для CJK."""
    text = " ".join(str(s.get("text") or "") for s in (transcript.get("segments") or [])[:3])
    return not re.search(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]", text)


def _existing_subtitles(source: Path, workdir: Path,
                        dub: Optional[Path] = None,
                        track: Optional[int] = None) -> Optional[Dict[str, Any]]:
    """Готовые субтитры: приложенные вручную, в дубляже или вшитые в видео.

    При включённом дубляже вшитые субтитры исходника не берём: они на языке
    оригинальной озвучки и разойдутся с русским звуком. Вместо них — дорожки
    контейнера дубляжа, если они там есть.
    """
    for name in ("subtitles.srt", "subtitles.ass", "subtitles.ssa", "subtitles.vtt"):
        path = workdir / name
        if path.exists() and path.stat().st_size > 8:
            segs = utils.parse_subtitles(path)
            if segs:
                return {"language": "", "duration": 0.0, "segments": segs,
                        "engine": f"subtitles-{path.suffix.lstrip('.').lower()}"}

    if dub is not None:
        embedded = _dub_subtitles(dub, workdir)
        if embedded is not None:
            return embedded
        return None

    index = max(0, int(track)) if track is not None and int(track) >= 0 else 0
    cached = workdir / (f"source_subs_{index}.srt" if index else "source_subs.srt")
    if not cached.exists() or cached.stat().st_size < 8:
        tracks = utils.subtitle_streams(source)
        if not tracks:
            return None
        if track is not None and int(track) >= 0 and not any(
                int(item.get("index", -1)) == index for item in tracks):
            return None
        if not utils.extract_subtitles(source, cached, index=index):
            return None
    segs = utils.parse_subtitles(cached)
    if not segs:
        return None
    return {"language": "", "duration": 0.0, "segments": segs, "engine": "embedded-subtitles"}


def _dub_subtitles(dub: Path, workdir: Path) -> Optional[Dict[str, Any]]:
    """Текстовые субтитры внутри контейнера дубляжа; русские — первыми."""
    try:
        tracks = utils.subtitle_streams(dub)
    except Exception:  # noqa: BLE001
        return None
    if not tracks:
        return None
    tracks = sorted(tracks, key=lambda t: 0 if str(t.get("language") or "").lower()
                    in ("ru", "rus") else 1)
    for i, track in enumerate(tracks):
        dst = workdir / f"dub_subs_{i}.srt"
        if not dst.exists() or dst.stat().st_size < 8:
            if not utils.extract_subtitles(dub, dst, index=int(track.get("index", 0))):
                continue
        try:
            segs = utils.parse_subtitles(dst)
        except Exception:  # noqa: BLE001
            continue
        if segs:
            return {"language": "", "duration": 0.0, "segments": segs,
                    "engine": "dub-subtitles", "language_track": track.get("language") or ""}
    return None


def process_project(pid: str) -> None:
    """Распознаёт речь и рендерит нарезки из уже скачанного исходника."""
    project = db.get_project(pid)
    if not project:
        return
    source_raw = project.get("source")
    if not source_raw or not Path(source_raw).exists():
        _update(pid, status="error", error="Исходное видео не найдено. Загрузите его заново.",
                stage="Ошибка")
        return
    source = Path(source_raw)
    opts = normalize_options(project.get("options"))
    workdir = PROJECTS_DIR / pid
    started = time.time()

    def progress(value: float, stage: str) -> None:
        _check_cancel(pid)
        _update(pid, progress=round(max(0.0, min(1.0, value)) * 100, 1), stage=stage,
                status="running")

    if opts.get("segments") and not project["url"].startswith("local:"):
        pending = [c for c in db.list_clips(pid) if c["status"] == "pending"]
        if pending:
            try:
                _process_segments(pid, project, opts, workdir, progress)
            except Cancelled:
                _update(pid, status="cancelled", stage="Обработка отменена", error=None)
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                _update(pid, status="error", error=str(exc)[:600], stage="Ошибка")
            return

    try:
        info = utils.probe(source)
        duration = float((info or {}).get("duration") or project.get("duration") or 0.0)

        select = opts.get("select") or "smart"
        transcript: Optional[Dict[str, Any]] = None
        need_text = (select not in ("even", "action") or bool(opts.get("subtitles"))
                     or bool(opts.get("export_subs")))
        hook_ok = False
        prepared = None
        no_speech = False
        dub = _external_audio_path(workdir, opts)
        dub_offset = float(opts.get("audio_offset", 0.0) or 0.0)
        if need_text and opts.get("subtitle_source", "auto") != "whisper":
            try:
                prepared = _existing_subtitles(source, workdir, dub=dub,
                                             track=opts.get("subtitle_track"))
            except Exception:  # noqa: BLE001
                traceback.print_exc()
        if prepared is not None:
            progress(0.35, "Использую готовые субтитры")
            transcript = prepared
            _update(pid, language=None)
            hook_ok = _hook_allowed(transcript)
            db.merge_meta(pid, {
                "engine": transcript.get("engine"),
                "segments": len(transcript.get("segments") or []),
                "asr_model": "", "asr_profile": "", "asr_warning": "",
            })
        elif need_text and opts.get("subtitle_source", "auto") == "embedded":
            no_speech = True
            _update(pid, language=None)
            db.merge_meta(pid, {"engine": "embedded-missing", "no_speech": True})
        elif need_text:
            cached = None
            if dub is None:
                cached = _cached_transcript(
                    workdir, source, opts.get("language") or None,
                    _audio_track(opts), opts)
            if cached is not None:
                progress(0.35, "Использую сохранённое распознавание")
                transcript = cached
            else:
                stage_label = _asr_stage_label(opts.get("asr_profile") or "",
                                               opts.get("whisper_model") or "")
                progress(0.05, stage_label())
                stop_hb, hb_thread = _heartbeat(pid, stage_label)
                try:
                    if dub is not None:
                        # Дубляж: распознаём русский звук; его время сдвинуто на offset.
                        transcript = transcribe.transcribe(
                            dub, workdir, language=opts.get("language") or None,
                            on_progress=lambda p, s: progress(0.05 + p * 0.45, f"{s} {int(p*100)}%"),
                            audio_track=_track_index(opts.get("external_audio_track")),
                            profile=opts.get("asr_profile") or "",
                            model=opts.get("whisper_model") or "",
                        )
                        if dub_offset:
                            transcript["segments"] = timeline.shift_transcript(
                                transcript.get("segments") or [], dub_offset, duration)
                    else:
                        transcript = transcribe.transcribe(
                            source, workdir, language=opts.get("language") or None,
                            on_progress=lambda p, s: progress(0.05 + p * 0.45, f"{s} {int(p*100)}%"),
                            audio_track=_audio_track(opts),
                            profile=opts.get("asr_profile") or "",
                            model=opts.get("whisper_model") or "",
                        )
                    stop_hb.set(); hb_thread.join(timeout=1)
                except Cancelled:
                    stop_hb.set(); hb_thread.join(timeout=1)
                    raise
                except Exception as exc:  # noqa: BLE001
                    stop_hb.set(); hb_thread.join(timeout=1)
                    sub_path = None
                    sub_lang = ""
                    if not project["url"].startswith("local:"):
                        found_sub = downloader.fetch_subtitles(
                            project["url"], workdir,
                            browser=opts.get("cookies_browser") or None)
                        if found_sub:
                            sub_path, sub_lang = found_sub
                    if sub_path:
                        segs = utils.parse_vtt(Path(sub_path))
                        if segs:
                            transcript = {"language": sub_lang, "duration": duration,
                                          "segments": segs, "engine": "source-subtitles"}
                    if transcript is None and isinstance(exc, transcribe.TranscriptionError):
                        no_speech = True
                    elif transcript is None:
                        raise RuntimeError("Не удалось распознать речь. " + str(exc)[:300]) from exc

            _update(pid, language=(transcript or {}).get("language"))
            hook_ok = _hook_allowed(transcript or {})
            db.merge_meta(pid, {
                "engine": (transcript or {}).get("engine"),
                "segments": len((transcript or {}).get("segments") or []),
                "asr_model": (transcript or {}).get("model") or "",
                "asr_profile": (transcript or {}).get("asr_profile") or "",
                "asr_warning": (transcript or {}).get("warning") or "",
            })
        else:
            _update(pid, language=None)
            db.merge_meta(pid, {"engine": "action-detect" if select == "action" else "even-split"})

        save_transcript(workdir, transcript)

        heatmap = ((db.get_project(pid) or {}).get("meta") or {}).get("heatmap") or []
        wav_path = workdir / "audio16k.wav"
        wav = wav_path if wav_path.exists() else None
        energy_offset = 0.0
        if dub is not None:
            if str((transcript or {}).get("engine") or "").startswith("whisper"):
                energy_offset = dub_offset
            else:
                wav = None

        if select == "smart" and no_speech:
            select = "action"
            # Без речи число 10 из формы не должно превращать выбранные
            # «1–2 минуты» в 20-секундные куски.
            opts["count"] = 0
            progress(0.55, "Речи не нашлось — ищу динамичные моменты")
            db.merge_meta(pid, {"engine": "action-detect", "no_speech": True})

        if opts.get("task_mode") == "highlight":
            progress(0.55, "Отбор ключевых сцен для хайлайта")
            found = semantic.find_highlight_scenes(
                (transcript or {}).get("segments") or [], source, duration, opts=opts,
                workdir=workdir, wav=wav, energy_offset=energy_offset,
            )
            if not found:
                raise RuntimeError("Не удалось отобрать сцены для хайлайта.")
            _check_cancel(pid)
            clips = []
            for i, cand in enumerate(found):
                c_start = float(cand.get("start") or 0.0)
                c_end = max(c_start + 0.2, float(cand.get("end") or c_start))
                c_score = float(cand.get("score") or 0.0)
                c_title = str(cand.get("title") or f"Сцена {i + 1}")
                clip = db.add_clip(
                    pid, i, c_start, c_end, c_score, c_title,
                    cand.get("hook") or c_title, cand.get("caption") or "", cand.get("words") or [],
                    {"included": True, "mood": cand.get("mood") or "",
                     "why": cand.get("why") or "", "picker": cand.get("source") or "",
                     "subtitles": bool(opts.get("subtitles", False))},
                )
                db.update_clip(clip["id"], status="done")
                clips.append(clip)

            out_path = workdir / "highlight.mp4"
            cf = float(opts.get("highlight_crossfade", 0.35) or 0.0)
            render.render_highlight(
                source, clips, out_path, workdir,
                crossfade=cf,
                subtitles_fn=_make_highlight_subs_fn(opts, info),
                music_path=_music_file(workdir),
                music_volume=float(opts.get("music_volume", 0) or 0),
                on_progress=lambda p, msg: progress(0.60 + p * 0.38, msg),
                is_cancelled=lambda: pid in CANCELLED,
                info=info,
            )
            hl_info = utils.probe(out_path)
            hl_dur = round(float(hl_info.get("duration") or 0.0), 1)
            elapsed = round(time.time() - started, 1)
            db.merge_meta(pid, {
                "elapsed": elapsed,
                "clips": len(clips),
                "task_mode": "highlight",
                "highlight": {
                    "path": str(out_path),
                    "duration": hl_dur,
                    "scenes": len(clips),
                    "crossfade": cf,
                },
            })
            _update(pid, status="done", progress=100, error=None,
                    stage=f"Хайлайт готов: {len(clips)} сцен ({int(hl_dur // 60)}:{int(hl_dur % 60):02d}) за {elapsed:.0f} с")
            _notify_telegram(f"FrameShot: Хайлайт готов — {project.get('title') or pid} ({len(clips)} сцен, {int(hl_dur // 60)}:{int(hl_dur % 60):02d})")
            return

        if select == "action":
            progress(0.55, "Поиск экшен-сцен (движение и звук)")
            found = analyze.find_action_segments(
                source, duration,
                count=opts["count"] or 0,
                min_dur=opts["min_dur"], max_dur=opts["max_dur"],
                target_dur=opts["target_dur"],
                wav=wav, energy_offset=energy_offset,
                heatmap=heatmap, min_score=opts["min_score"],
            )
            if not found:
                progress(0.55, "Режу на равные части")
                db.merge_meta(pid, {"engine": "even-split"})
                found = _even_segments(duration, opts, transcript)
        elif select == "even":
            progress(0.55, "Нарезка на равные части")
            found = _even_segments(duration, opts, transcript)
        else:
            found = None
            picker = opts.get("picker") or "local"
            if picker != "local":
                progress(0.55, "Нейросеть выбирает моменты")
                found = semantic.find_segments(
                    (transcript or {}).get("segments") or [], source, duration, opts=opts,
                    workdir=workdir, wav=wav, energy_offset=energy_offset,
                )
                if found:
                    db.merge_meta(pid, {"picker": found[0].get("source") or picker})
            if not found:
                progress(0.55, "Поиск вирусных моментов")
                found = analyze.find_segments(
                    (transcript or {}).get("segments") or [], source, duration,
                    count=opts["count"] or 0,
                    min_dur=opts["min_dur"], max_dur=opts["max_dur"],
                    target_dur=opts["target_dur"],
                    platform=opts["platform"],
                    wav=wav, energy_offset=energy_offset,
                    min_score=opts["min_score"],
                    mood_filter=opts["mood_filter"],
                    type_filter=opts["type_filter"],
                    heatmap=heatmap,
                )
        if not found:
            raise RuntimeError("Не нашлось связных фрагментов. Попробуйте увеличить длину клипа.")

        clip_settings = _clip_settings(opts)
        clip_settings["show_hook"] = bool(opts["show_hook"]) and hook_ok
        _check_cancel(pid)
        total = len(found)
        progress(0.60, f"Рендер {total} клипов")
        clips = []
        for i, cand in enumerate(found):
            clip = db.add_clip(
                pid, i, cand["start"], cand["end"], cand["score"], cand["title"],
                cand["hook"], cand["caption"], cand["words"],
                {**clip_settings, "score_parts": cand.get("parts") or {},
                 "mood": cand.get("mood") or "",
                 "why": cand.get("why") or "",
                 "tag": cand.get("tag") or "",
                 "content_types": list(cand.get("content_types") or []),
                 "picker": cand.get("source") or "",
                 "timing": _words_timing(cand.get("words") or [])},
            )
            clips.append(clip)

        from concurrent.futures import ThreadPoolExecutor, as_completed

        lock = threading.Lock()
        state = {"done": 0, "failed": 0, "cancel": False}

        def render_one(clip) -> bool:
            if state["cancel"]:
                return False
            try:
                _check_cancel(pid)
            except Cancelled:
                with lock:
                    state["cancel"] = True
                return False
            try:
                _render_one(source, workdir, clip, clip_settings, lambda p: None,
                            is_cancelled=lambda: pid in CANCELLED, info=info)
            except Cancelled:
                with lock:
                    state["cancel"] = True
                return False
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                db.update_clip(clip["id"], status="error", error=str(exc)[:400])
                with lock:
                    state["failed"] += 1
                    state["done"] += 1
                    done, failed = state["done"], state["failed"]
                progress(0.60 + (done / max(1, total)) * 0.40,
                         f"Рендер: {done} из {total} готово" + (f" · ошибок {failed}" if failed else ""))
                return False
            with lock:
                state["done"] += 1
                done = state["done"]
            progress(0.60 + (done / max(1, total)) * 0.40, f"Рендер: {done} из {total} готово")
            return True

        workers = min(_render_workers(), max(1, total))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(render_one, clip) for clip in clips]
            rendered = sum(1 for fut in as_completed(futures) if fut.result())
        if state["cancel"]:
            raise Cancelled()

        elapsed = round(time.time() - started, 1)
        if rendered == 0:
            raise RuntimeError("Не удалось отрендерить ни одного клипа.")
        word = "клип" if rendered % 10 == 1 and rendered % 100 != 11 else (
            "клипа" if 2 <= rendered % 10 <= 4 and not 12 <= rendered % 100 <= 14 else "клипов")
        _update(pid, status="done", progress=100, error=None,
                stage=f"Готово: {rendered} {word} за {elapsed:.0f} с")
        db.merge_meta(pid, {"elapsed": elapsed, "clips": rendered})
        _notify_telegram(f"FrameShot: Готово — {project.get('title') or pid} ({rendered} {word})")

    except Cancelled:
        _update(pid, status="cancelled", stage="Обработка отменена", error=None)
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        _update(pid, status="error", error=str(exc)[:600], stage="Ошибка")


def _make_highlight_subs_fn(opts: Dict[str, Any], info: Optional[Dict[str, Any]]):
    if not opts.get("subtitles"):
        return None
    info = info or {}
    play_w = int(info.get("width") or 1920)
    play_h = int(info.get("height") or 1080)
    if play_w % 2:
        play_w -= 1
    if play_h % 2:
        play_h -= 1

    def build_for_scene(scene: Dict[str, Any], ass_path: Path) -> Optional[Path]:
        words = scene.get("words") or []
        if not words:
            return None
        s_start = float(scene.get("start") or 0.0)
        s_end = max(s_start + 0.2, float(scene.get("end") or s_start))
        text = subtitles.build_ass(
            words, s_start, s_end,
            hook="",
            accent=opts.get("accent", "yellow"),
            uppercase=bool(opts.get("uppercase", False)),
            show_hook=False,
            sub_size=max(48, int(round(play_h * 0.055))),
            font=opts.get("sub_font", "montserrat"),
            position="bottom",
            offset=0,
            speed=opts.get("sub_speed", "calm"),
            play_w=play_w,
            play_h=play_h,
        )
        ass_path.parent.mkdir(parents=True, exist_ok=True)
        ass_path.write_text(text, encoding="utf-8")
        return ass_path

    return build_for_scene


def rebuild_highlight(pid: str) -> Dict[str, Any]:
    """Пересобирает хайлайт из отмеченных сцен (использует кешированные нарезки)."""
    project = db.get_project(pid)
    if not project or not project.get("source"):
        raise RuntimeError("Проект или исходное видео не найдены.")
    source = Path(project["source"])
    if not source.exists():
        raise FileNotFoundError("Исходное видео не найдено на диске.")
    workdir = PROJECTS_DIR / pid
    opts = {**DEFAULT_OPTIONS, **(project.get("options") or {})}
    all_clips = db.list_clips(pid)
    selected = [c for c in all_clips if (c.get("settings") or {}).get("included", True)]
    if not selected:
        raise RuntimeError("Выберите хотя бы одну сцену для сборки хайлайта.")

    info = utils.probe(source)
    out_path = workdir / "highlight.mp4"
    cf = float(opts.get("highlight_crossfade", 0.35) or 0.0)
    render.render_highlight(
        source, selected, out_path, workdir,
        crossfade=cf,
        subtitles_fn=_make_highlight_subs_fn(opts, info),
        music_path=_music_file(workdir),
        music_volume=float(opts.get("music_volume", 0) or 0),
        info=info,
    )
    hl_info = utils.probe(out_path)
    hl_dur = round(float(hl_info.get("duration") or 0.0), 1)
    hl_meta = {
        "path": str(out_path),
        "duration": hl_dur,
        "scenes": len(selected),
        "crossfade": cf,
    }
    db.merge_meta(pid, {"highlight": hl_meta})
    return hl_meta


def invalidate_highlight_part(pid: str, clip_id: str) -> None:
    parts_dir = PROJECTS_DIR / pid / "hl_parts"
    if parts_dir.is_dir():
        for p in parts_dir.glob(f"{clip_id}_*"):
            try:
                p.unlink()
            except OSError:
                pass


def highlight_chapters(pid: str) -> Dict[str, Any]:
    """Строит список глав (таймкодов) для YouTube по выбранным сценам хайлайта."""
    project = db.get_project(pid)
    if not project:
        raise RuntimeError("Проект не найден.")
    opts = {**DEFAULT_OPTIONS, **(project.get("options") or {})}
    cf = max(0.0, float(opts.get("highlight_crossfade", 0.35) or 0.0))
    selected = [c for c in db.list_clips(pid) if (c.get("settings") or {}).get("included", True)]
    chapters: List[Dict[str, Any]] = []
    pos = 0.0
    lines: List[str] = []
    for idx, c in enumerate(selected):
        c_start = float(c.get("start") or 0.0)
        c_end = float(c.get("end") or c_start)
        dur = max(0.2, c_end - c_start)
        total = max(0, int(round(pos)))
        ts = f"{total // 3600}:{total % 3600 // 60:02d}:{total % 60:02d}" if total >= 3600 else f"{total // 60:02d}:{total % 60:02d}"
        title = str(c.get("title") or f"Сцена {idx + 1}").strip()
        chapters.append({"time": round(pos, 2), "stamp": ts, "title": title})
        lines.append(f"{ts} {title}")
        pos += dur - (cf if idx > 0 and cf > 0.05 else 0.0)
    return {"chapters": chapters, "text": "\n".join(lines)}


def _edl_tc(seconds: float, fps: float = 30.0) -> str:
    total_frames = max(0, int(round(float(seconds) * fps)))
    f = total_frames % int(round(fps))
    total_sec = total_frames // int(round(fps))
    s = total_sec % 60
    m = (total_sec // 60) % 60
    h = total_sec // 3600
    return f"{h:02d}:{m:02d}:{s:02d}:{f:02d}"


def highlight_edl(pid: str) -> str:
    """Генерирует CMX 3600 EDL для импорта нарезки в DaVinci Resolve / Premiere Pro."""
    project = db.get_project(pid)
    if not project:
        raise RuntimeError("Проект не найден.")
    source = Path(project["source"]) if project.get("source") else Path("source.mp4")
    info = utils.probe(source) if source.exists() else {}
    fps = max(24.0, min(60.0, float(info.get("fps") or 30.0)))
    selected = [c for c in db.list_clips(pid) if (c.get("settings") or {}).get("included", True)]
    title = re.sub(r"[^A-Za-z0-9 _.-]+", "_", str(project.get("title") or "FrameShot_Highlight"))[:48]
    lines = [f"TITLE: {title}", "FCM: NON-DROP FRAME", ""]
    rec_pos = 0.0
    for idx, c in enumerate(selected, start=1):
        src_in = max(0.0, float(c.get("start") or 0.0))
        src_out = max(src_in + 0.2, float(c.get("end") or src_in))
        dur = src_out - src_in
        rec_in = rec_pos
        rec_out = rec_in + dur
        lines.append(
            f"{idx:03d}  AX       AA/V  C        "
            f"{_edl_tc(src_in, fps)} {_edl_tc(src_out, fps)} "
            f"{_edl_tc(rec_in, fps)} {_edl_tc(rec_out, fps)}"
        )
        lines.append(f"* FROM CLIP NAME: {source.name}")
        if c.get("title"):
            lines.append(f"* COMMENT: {c['title']}")
        lines.append("")
        rec_pos = rec_out
    return "\n".join(lines)


def extract_highlight_clip(pid: str, clip_id: str) -> Dict[str, Any]:
    """Рендерит отдельную сцену хайлайта в самостоятельный MP4-клип."""
    project = db.get_project(pid)
    clip = db.get_clip(clip_id)
    if not project or not clip or clip.get("project_id") != pid:
        raise RuntimeError("Сцена не найдена.")
    source = Path(project["source"])
    if not source.exists():
        raise FileNotFoundError("Исходное видео не найдено.")
    workdir = PROJECTS_DIR / pid
    opts = {**DEFAULT_OPTIONS, **(project.get("options") or {})}
    clip_settings = {**_clip_settings(opts), **(clip.get("settings") or {})}
    info = utils.probe(source)
    _render_one(source, workdir, clip, clip_settings, lambda p: None, info=info)
    updated = db.get_clip(clip_id) or clip
    return updated


def _notify_telegram(text: str) -> None:
    """Отправляет тихое уведомление в Telegram, если в настройках заданы токен и chat_id."""
    cfg = app_settings.load()
    token = str(cfg.get("tg_bot_token") or "").strip()
    chat_id = str(cfg.get("tg_chat_id") or "").strip()
    if not token or not chat_id:
        return

    def _send() -> None:
        try:
            import urllib.request
            payload = json.dumps({"chat_id": chat_id, "text": text}).encode("utf-8")
            req = urllib.request.Request(
                f"https://api.telegram.org/bot{token}/sendMessage",
                data=payload,
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=8):
                pass
        except Exception:  # noqa: BLE001
            pass

    threading.Thread(target=_send, name="tg-notify", daemon=True).start()


def _render_workers() -> int:
    """Сколько клипов рендерить параллельно.

    При аппаратном кодировании держим 1–2 потока (узкое место — сессии NVENC
    и декодер), на CPU — до 3 потоков по ~3 ядра на ffmpeg.
    """
    raw = get_env("RENDER_WORKERS")
    if raw:
        try:
            return max(1, min(8, int(raw)))
        except ValueError:
            pass
    cpu = os.cpu_count() or 4
    if render.hw_encoder():
        return max(1, min(2, cpu // 8))
    return max(1, min(3, cpu // 3))


def run_project(pid: str) -> None:
    """Полный цикл: скачать → подготовить → обработать (для ретраев/API без превью)."""
    prepare_project(pid)
    project = db.get_project(pid)
    if not project or project.get("status") != "review":
        return
    process_project(pid)


MUSIC_SUFFIXES = (".mp3", ".m4a", ".aac", ".wav", ".ogg", ".flac", ".opus")
# Дубляж: отдельный аудиофайл или контейнер, внутри которого лежит дорожка.
DUB_SUFFIXES = (".mka", ".mkv", ".mp4", ".m4v", ".mov", ".webm", ".mp3", ".m4a",
                ".aac", ".wav", ".ogg", ".flac", ".opus", ".ac3", ".eac3", ".dts", ".ts")


def _music_file(workdir: Path) -> Optional[Path]:
    """Приложенная музыка: первый файл music.* в папке проекта."""
    for suffix in MUSIC_SUFFIXES:
        path = workdir / f"music{suffix}"
        if path.exists() and path.stat().st_size > 1024:
            return path
    return None


def _dub_file(workdir: Path) -> Optional[Path]:
    """Внешняя звуковая дорожка (дубляж): первый файл dub.* в папке проекта."""
    for suffix in DUB_SUFFIXES:
        path = workdir / f"dub{suffix}"
        if path.exists() and path.stat().st_size > 1024:
            return path
    return None


def _external_audio_path(workdir: Path, settings: Dict[str, Any]) -> Optional[Path]:
    """Дубляж только если он включён и файл на месте; иначе рендер как раньше."""
    if not settings.get("external_audio"):
        return None
    return _dub_file(workdir)


def _adhd_bg_file(choice: str, workdir: Optional[Path] = None) -> Optional[Path]:
    """Фон для split-screen: выбранный файл, файл проекта или случайный."""
    from .config import ASSETS_DIR

    if choice and choice.startswith("local:"):
        name = Path(choice.split(":", 1)[1]).name
        target = ((workdir or PROJECTS_DIR) / name)
        if target.is_file() and target.suffix.lower() in (".mp4", ".webm", ".mov", ".mkv", ".m4v"):
            return target
        return None
    folder = ASSETS_DIR / "adhd_bg"
    if not folder.exists():
        return None
    files = [p for p in folder.iterdir()
             if p.is_file() and p.suffix.lower() in (".mp4", ".webm", ".mov", ".mkv", ".m4v")]
    if not files:
        return None
    if choice and choice != "random":
        for path in files:
            if path.name == choice:
                return path
    import random

    return random.choice(files)


def save_transcript(workdir: Path, transcript: Optional[Dict[str, Any]]) -> None:
    """Кладёт транскрипт рядом с проектом: перерендер может расширить границы.

    Пишем атомарно, чтобы оборванная обработка не оставила половину JSON.
    """
    if not transcript:
        return
    path = workdir / "transcript.json"
    part = workdir / "transcript.json.part"
    try:
        part.write_text(json.dumps(transcript, ensure_ascii=False), encoding="utf-8")
        os.replace(part, path)
    except OSError:
        part.unlink(missing_ok=True)


def load_transcript(workdir: Path) -> Optional[Dict[str, Any]]:
    path = workdir / "transcript.json"
    if not path.exists() or path.stat().st_size < 8:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _cached_transcript(workdir: Path, media: Path, language: Optional[str],
                       audio_track: Optional[int],
                       opts: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Сохранённый транскрипт, если модель, профиль, словарь и файл те же."""
    saved = load_transcript(workdir)
    if not saved or not saved.get("cache_key") or not saved.get("segments"):
        return None
    expected = transcribe.transcript_key(
        media, language, audio_track,
        profile=opts.get("asr_profile") or "",
        model=opts.get("whisper_model") or "",
    )
    return saved if saved.get("cache_key") == expected else None


def clip_timeline(clip: Dict[str, Any], settings: Dict[str, Any],
                  scene_times: Optional[List[float]] = None) -> Dict[str, Any]:
    """Слова и длительность клипа после склеек и скорости.

    Одна и та же шкала нужна и для вжигания ASS, и для экспорта SRT:
    иначе файл субтитров живёт в абсолютном времени источника.
    """
    speed = max(1.0, min(1.1, float(settings.get("speed", 1.0) or 1.0)))
    words = list(clip["words"] or [])
    segs: Optional[List[Any]] = None
    base = float(clip["start"])
    length = float(clip["end"]) - base
    wants_cuts = bool(settings.get("jump_cuts")) or bool(settings.get("filler_cuts"))
    if wants_cuts and words:
        plan = timeline.build_plan(
            words, clip["start"], clip["end"], speed,
            pauses=bool(settings.get("jump_cuts")),
            fillers=bool(settings.get("filler_cuts")),
            scene_times=(scene_times if settings.get("scene_cuts")
                         and settings.get("jump_cuts") else None),
        )
        if plan["cut"]:
            segs = plan["segments"]
            words = plan["words"]
            base = 0.0
            length = plan["duration"]
    if segs is None and speed != 1.0:
        words = timeline.scale_words(words, clip["start"], speed)
        base = 0.0
        length = (float(clip["end"]) - float(clip["start"])) / speed
    return {"words": words, "segments": segs, "base": base, "length": length, "speed": speed}


def ad_timeline(clip: Dict[str, Any], settings: Dict[str, Any],
                scene_times: Optional[List[float]] = None) -> Dict[str, Any]:
    """Базовая шкала клипа и вставки рекламы для интерфейса и рендера."""
    tl = clip_timeline(clip, settings, scene_times)
    plan = composition.ad_inserts(clip, settings, tl)
    return {"base": float(tl["base"]), "length": float(tl["length"]),
            "speed": float(tl["speed"]), "segments": tl["segments"],
            "inserts": plan["inserts"], "duration": plan["duration"]}


_SCENES_LOCK = threading.Lock()


def _scene_cache_path(workdir: Path) -> Path:
    return workdir / "scenes.json"


def scene_times_for_span(source: Path, workdir: Path, start: float, end: float,
                         *, refresh: bool = False) -> List[float]:
    """Смены сцен на отрезке источника; результат кешируется на диск.

    Ключ включает имя файла: у прямого эфира источник временный и у каждого
    клипа свой, поэтому кеш не должен смешивать фрагменты.
    """
    key = f"{Path(source).name}:{float(start):.3f}-{float(end):.3f}"
    path = _scene_cache_path(workdir)

    def _load() -> Dict[str, Any]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    with _SCENES_LOCK:
        data = _load()
        cached = data.get(key)
        if not refresh and isinstance(cached, list):
            return [float(item) for item in cached]

    found = render.detect_scenes(Path(source), float(start), float(end) - float(start))
    with _SCENES_LOCK:
        data = _load()
        data[key] = [round(float(item), 3) for item in found]
        try:
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    return [float(item) for item in found]


def scene_times_for_clip(clip: Dict[str, Any]) -> Optional[List[float]]:
    """Смены сцен для редактора и экспорта SRT.

    Кеш переиспользуется, но при его отсутствии сцены считаются сразу:
    иначе SRT и редактор показывали бы один таймлайн, а рендер — другой.
    Для прямого эфира источника нет, поэтому возвращается ``None``.
    """
    settings = clip.get("settings") or {}
    if not (settings.get("scene_cuts") and settings.get("jump_cuts")):
        return None
    project = db.get_project(clip.get("project_id") or "")
    source = (project or {}).get("source")
    if not source:
        return None
    workdir = PROJECTS_DIR / str(project.get("id"))
    try:
        return scene_times_for_span(
            Path(source), workdir, float(clip["start"]), float(clip["end"]))
    except Exception:  # noqa: BLE001 - без сцен клип режется как раньше
        return None


_SPEAKERS_LOCK = threading.Lock()


def speaker_turns_for_span(source: Path, workdir: Path, start: float, end: float,
                           *, tracks: tuple = (0, 1),
                           refresh: bool = False) -> List[Any]:
    """Реплики двух собеседников по двум аудиодорожкам, с кешем на диске.

    Диаризация — это декодирование звука, поэтому результат сохраняется рядом
    с проектом: перерендер клипа не должен снова гонять ffmpeg по минутам.
    """
    key = (f"{Path(source).name}:{float(start):.3f}-{float(end):.3f}:"
           f"{int(tracks[0])}-{int(tracks[1])}")
    path = workdir / "speakers.json"

    def _load() -> Dict[str, Any]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    with _SPEAKERS_LOCK:
        data = _load()
        cached = data.get(key)
        if not refresh and isinstance(cached, list):
            return [(float(item[0]), float(item[1]), str(item[2]))
                    for item in cached if isinstance(item, list) and len(item) >= 3]

    found = speakers.speaker_turns(
        Path(source), float(start), float(end),
        tracks=(int(tracks[0]), int(tracks[1])))
    with _SPEAKERS_LOCK:
        data = _load()
        data[key] = [[round(float(a), 3), round(float(b), 3), str(who)]
                     for a, b, who in found]
        try:
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    return found


def _render_one(source: Path, workdir: Path, clip: Dict[str, Any],
                settings: Dict[str, Any], on_progress: Optional[Callable[[float], None]] = None,
                is_cancelled: Optional[Callable[[], bool]] = None,
                info: Optional[Dict[str, Any]] = None,
                detect_scene_cuts: bool = True) -> None:
    out_dir = workdir / "clips"
    ass_dir = workdir / "ass"
    out_dir.mkdir(parents=True, exist_ok=True)
    ass_dir.mkdir(parents=True, exist_ok=True)

    layout = settings.get("layout") or ""
    if layout not in ("", *render.STREAM_LAYOUTS, *render.PODCAST_LAYOUTS, "adhd"):
        layout = ""

    speed = float(settings.get("speed", 1.0) or 1.0)
    speed = max(1.0, min(1.1, speed))
    pitch = float(settings.get("pitch", 1.0) or 1.0)
    pitch = max(0.95, min(1.05, pitch))
    scenes: Optional[List[float]] = None
    if (detect_scene_cuts and settings.get("scene_cuts")
            and settings.get("jump_cuts") and clip.get("words")):
        try:
            scenes = scene_times_for_span(
                source, workdir, float(clip["start"]), float(clip["end"]))
        except Exception:  # noqa: BLE001 - сцены не критичны для рендера
            scenes = None
    tl = clip_timeline(clip, settings, scenes)
    segs: Optional[List[Any]] = tl["segments"]
    words = tl["words"]
    ass_base = float(tl["base"])
    ass_len = float(tl["length"])
    out_duration = ass_len

    speaker_spans: Optional[List[Any]] = None
    want_turns = layout in render.PODCAST_LAYOUTS and (
        settings.get("speaker_focus") or settings.get("speaker_labels"))
    if want_turns:
        try:
            raw_turns = speaker_turns_for_span(
                source, workdir, float(clip["start"]), float(clip["end"]))
            shift = float(clip["start"])
            relative = [(a - shift, b - shift, who) for a, b, who in raw_turns]
            base_segments = segs or [(0.0, float(clip["end"]) - shift)]
            # Подсветка стоит до setpts=PTS/speed, поэтому скорость не делим.
            speaker_spans = timeline.remap_turns(relative, base_segments, 1.0)
            if settings.get("speaker_labels") and speaker_spans:
                # Реплики считаются от начала клипа; слова без склеек и скорости
                # остаются в абсолютных таймингах исходника.
                label_turns = speaker_spans
                if not segs and abs(ass_base) > 1e-6:
                    label_turns = [(a + ass_base, b + ass_base, who)
                                   for a, b, who in speaker_spans]
                words = speakers.label_words(words, label_turns)
        except Exception:  # noqa: BLE001 - без реплик подсветки просто нет
            speaker_spans = None

    ad_events: List[Dict[str, Any]] = []
    ad_files: Dict[str, Path] = {}
    inserts: List[Any] = []
    if settings.get("ads_enabled", True):
        for event in settings.get("ad_events") or []:
            if not isinstance(event, dict):
                continue
            asset = str(event.get("asset") or "")
            path = ads.asset_path(asset)
            if path is not None:
                ad_files[asset] = path
                ad_events.append(event)
    if ad_events:
        plan = composition.ad_inserts(clip, settings, tl, ad_events)
        inserts = plan["inserts"]
        if inserts:
            words = timeline.rebase_insert_words(words, ass_base, inserts)
            ass_len = plan["duration"]
            out_duration = plan["duration"]

    promo_path: Optional[Path] = None
    promo_mode = str(settings.get("promo_mode") or "overlay")
    if promo_mode not in ("overlay", "split_bottom"):
        promo_mode = "overlay"
    promo_split_ratio = max(0.4, min(0.85, float(settings.get("promo_split_ratio", 0.7) or 0.7)))
    promo_timing = "loop" if promo_mode == "split_bottom" else str(settings.get("promo_timing") or "loop")
    promo_windows: List[Any] = []
    if settings.get("ads_enabled", True):
        raw_promo = str(settings.get("promo_footage") or "").strip()
        promo_id = raw_promo
        if raw_promo == "random":
            picked = ads.pick_random_footage(str(clip.get("id") or clip.get("idx") or ""))
            promo_id = str(picked["id"]) if picked else ""
        if promo_id:
            promo_path = ads.asset_path(promo_id)
    if promo_path is not None:
        promo_windows = timeline.promo_windows(
            promo_timing,
            duration=out_duration,
            start=float(settings.get("promo_start_sec", 2.0) or 0.0),
            length=float(settings.get("promo_duration_sec", 4.0) or 4.0),
            period=float(settings.get("promo_period_sec", 20.0) or 20.0),
        )
    promo_split_active = promo_path is not None and promo_mode == "split_bottom"
    promo_bottom_reserve = (
        1920 - render.split_geometry(1080, 1920, promo_split_ratio)["top_h"]
        if promo_split_active else 0
    )

    censor_spans: List[Any] = []
    if settings.get("censor_enabled") and words:
        from . import censor
        words, censor_spans = censor.apply_censor(
            words,
            custom_words=str(settings.get("censor_words") or ""),
            clip_start=ass_base,
        )

    sub_position = settings.get("sub_position", "bottom")
    out_aspect = (
        "9:16"
        if (promo_split_active or layout in ("adhd", *render.STREAM_LAYOUTS,
                                             *render.PODCAST_LAYOUTS))
        else str(settings.get("aspect", "9:16"))
    )
    play_w, play_h = render.ASPECTS.get(out_aspect, render.ASPECTS["9:16"])
    ass_path = None
    burn_subs = bool(settings.get("subtitles", True))
    export_subs = bool(settings.get("export_subs", False))
    if words and (burn_subs or export_subs):
        text = subtitles.build_ass(
            words, ass_base, ass_base + ass_len,
            hook=clip.get("hook") or clip.get("title") or "",
            accent=settings.get("accent", "yellow"),
            uppercase=settings.get("uppercase", True),
            show_hook=settings.get("show_hook", True),
            sub_size=int(settings.get("sub_size", 118)),
            font=settings.get("sub_font", "montserrat"),
            position=sub_position,
            offset=int(settings.get("sub_offset", 0)),
            speed=settings.get("sub_speed", "calm"),
            line_gap=int(settings.get("line_gap", 0) or 0),
            platform=settings.get("platform", platforms.DEFAULT_PLATFORM),
            bottom_reserve=max(render.BAND_H if layout == "band" else 0, promo_bottom_reserve),
            top_reserve=(render.BAND_H if layout == "band_top" else 0),
            blackouts=[(float(item["final_start"]),
                        float(item["final_start"]) + float(item["duration"]))
                       for item in inserts],
            speaker_labels=bool(settings.get("speaker_labels")),
            play_w=play_w,
            play_h=play_h,
        )
        ass_path = ass_dir / f"{clip['id']}.ass"
        ass_path.write_text(text, encoding="utf-8")

    # Субтитры не вжигаем, но файл оставляем для экспорта в редактор.
    if not burn_subs:
        ass_path = None

    out_path = out_dir / f"clip_{clip['idx'] + 1:02d}.mp4"
    crop_path = None
    mode = settings.get("mode", "auto")
    platform = settings.get("platform", "")
    facecam: Optional[Dict[str, Any]] = None
    exclude = avoid = None
    crop_aspect = settings.get("aspect", "9:16")
    ratio = max(0.25, min(0.85, float(settings.get("split_ratio", 0.5) or 0.5)))

    source_info: Optional[Dict[str, Any]] = info
    if source_info is None:
        try:
            source_info = utils.probe(source)
        except Exception:  # noqa: BLE001
            source_info = None

    src_w = int((source_info or {}).get("width") or 0)
    src_h = int((source_info or {}).get("height") or 0)
    facecam_rect_px = (
        composition.rect_to_pixels(settings.get("facecam_rect"), src_w, src_h)
        if src_w >= 16 and src_h >= 16 else None
    )
    content_rect_px = (
        composition.rect_to_pixels(settings.get("content_rect"), src_w, src_h)
        if src_w >= 16 and src_h >= 16 else None
    )
    source_crop: Optional[Dict[str, int]] = None
    if layout not in (*render.STREAM_LAYOUTS, *render.PODCAST_LAYOUTS):
        if content_rect_px:
            source_crop = content_rect_px
        elif bool(settings.get("auto_trim_bars")):
            source_crop = render.detect_black_bars(
                source, float(clip["start"]), float(clip["end"]) - float(clip["start"]),
                info=source_info,
            )

    if promo_split_active:
        top_h = render.split_geometry(1080, 1920, promo_split_ratio)["top_h"]
        crop_aspect = f"1080:{top_h}"
    elif layout == "adhd":
        # Верх — видео, низ — фон. Окно кадрирования считаем под верхнюю часть.
        top_h = render.split_geometry(1080, 1920, ratio)["top_h"]
        crop_aspect = f"1080:{top_h}"
    elif layout in render.STREAM_LAYOUTS:
        # Пресет стрима: берём ручную область или находим врезку и не даём окну кадрирования её накрыть.
        if facecam_rect_px:
            facecam = {**facecam_rect_px, "share": 1.0, "source": [src_w, src_h], "manual": True}
            settings = {**settings, "facecam": facecam}
            db.update_clip(clip["id"], settings=settings)
        else:
            try:
                facecam = reframe.detect_facecam(source, clip["start"], clip["end"],
                                                 info=source_info)
                if facecam:
                    # координаты врезки нужны предпросмотру в редакторе
                    settings = {**settings, "facecam": facecam}
                    db.update_clip(clip["id"], settings=settings)
            except Exception:
                facecam = None
        if facecam:
            exclude = (facecam["x"], facecam["y"],
                       facecam["x"] + facecam["w"], facecam["y"] + facecam["h"])
            avoid = exclude
            crop_aspect = "27:32" if layout in ("band", "band_top") else "9:16"
        else:
            layout = ""

    if ((mode == "auto" or layout) and layout not in render.PODCAST_LAYOUTS
            and not (layout in render.STREAM_LAYOUTS and content_rect_px)):
        try:
            crop_path = reframe.build_crop_path(
                source, clip["start"], clip["end"], aspect=crop_aspect,
                exclude=exclude, avoid=avoid, info=source_info,
                crop_smooth=str(settings.get("crop_smooth") or "off"))
        except Exception:
            crop_path = None
        # если лиц почти нет (скринкаст, слайды) — сохраняем весь кадр на размытом фоне
        if not layout and crop_path and crop_path.get("coverage", 1.0) < 0.18:
            mode = "blur"
            crop_path = None

    if crop_path and source_crop and layout not in render.STREAM_LAYOUTS:
        # Сдвигаем окно автокадрирования в координаты обрезанного исходника без полей.
        bx, by = int(source_crop["x"]), int(source_crop["y"])
        bw, bh = int(source_crop["w"]), int(source_crop["h"])
        cw = int(crop_path["crop_w"])
        ch = int(crop_path["crop_h"])
        if cw > bw or ch > bh:
            ratio_fit = min(bw / max(2, cw), bh / max(2, ch))
            cw = max(2, int(cw * ratio_fit) & ~1)
            ch = max(2, int(ch * ratio_fit) & ~1)
        crop_path = {
            **crop_path,
            "crop_w": cw,
            "crop_h": ch,
            "x": [max(0, min(bw - cw, int(v) - bx)) for v in crop_path.get("x", [])],
            "y": [max(0, min(bh - ch, int(v) - by)) for v in crop_path.get("y", [])],
        }

    if crop_path and (segs is not None or speed != 1.0):
        span = segs if segs is not None else [(0.0, float(clip["end"]) - float(clip["start"]))]
        # Кроп применяется к кадру до setpts=PTS/speed, поэтому скорость здесь
        # учитывать нельзя: иначе окно кадрирования отстаёт от картинки.
        crop_path = timeline.remap_crop_path(crop_path, span, 1.0)

    bg_path = None
    bg_start = 0.0
    if layout == "adhd" and not promo_split_active:
        choice = str(settings.get("adhd_bg") or settings.get("bg_video") or "random")
        bg_path = _adhd_bg_file(choice, workdir)
        if bg_path is not None:
            try:
                wanted_start = float(settings.get("adhd_bottom_start", -1.0))
            except (TypeError, ValueError):
                wanted_start = -1.0
            if wanted_start >= 0:
                bg_start = wanted_start
            else:
                try:
                    bg_info = utils.probe(bg_path)
                    span = max(0.0, float(bg_info.get("duration") or 0) - 3.0)
                    if span > 0:
                        import random

                        bg_start = round(random.uniform(0.0, span), 2)
                except Exception:
                    bg_start = 0.0

    result = render.render_clip(
        source, clip["start"], clip["end"], out_path, ass_path=ass_path,
        aspect=settings.get("aspect", "9:16"), mode=mode,
        focus_x=float(settings.get("focus_x", 0.5)), on_progress=on_progress,
        crop_path=crop_path, layout=layout, facecam=facecam, platform=platform,
        fps=settings.get("fps"),
        look=settings.get("look", "none"),
        vignette=bool(settings.get("vignette")),
        grain=bool(settings.get("grain")),
        zoom=int(settings.get("zoom", 100) or 100),
        bitrate=int(settings.get("bitrate", 0) or 0),
        music_path=_music_file(workdir),
        music_volume=float(settings.get("music_volume", 8) or 0) / 100.0,
        hflip=bool(settings.get("hflip")),
        tilt=float(settings.get("tilt", 0.0) or 0.0),
        speed=speed,
        pitch=pitch,
        segments=segs,
        cut_zoom=bool(settings.get("cut_zoom")),
        bg_path=bg_path,
        bg_start=bg_start,
        split_ratio=ratio,
        audio_track=settings.get("audio_track"),
        external_audio=_external_audio_path(workdir, settings),
        audio_offset=float(settings.get("audio_offset", 0.0) or 0.0),
        external_audio_track=_track_index(settings.get("external_audio_track")),
        is_cancelled=is_cancelled,
        adhd_top_fill=str(settings.get("adhd_top_fill") or "cover"),
        adhd_bottom_fill=str(settings.get("adhd_bottom_fill") or "cover"),
        adhd_top_scale=float(settings.get("adhd_top_scale", 1.0) or 1.0),
        adhd_top_offset_x=float(settings.get("adhd_top_offset_x", 0.0) or 0.0),
        adhd_top_offset_y=float(settings.get("adhd_top_offset_y", 0.0) or 0.0),
        adhd_bottom_scale=float(settings.get("adhd_bottom_scale", 1.0) or 1.0),
        adhd_bottom_offset_x=float(settings.get("adhd_bottom_offset_x", 0.0) or 0.0),
        adhd_bottom_offset_y=float(settings.get("adhd_bottom_offset_y", 0.0) or 0.0),
        adhd_bottom_speed=float(settings.get("adhd_bottom_speed", 1.0) or 1.0),
        adhd_bottom_volume=float(settings.get("adhd_bottom_volume", 0.0) or 0.0) / 100.0,
        ad_events=ad_events,
        ad_files=ad_files,
        promo_path=promo_path,
        promo_mode=promo_mode,
        promo_scale=int(settings.get("promo_scale", 60) or 60),
        promo_pos=str(settings.get("promo_pos") or "bottom"),
        promo_x=float(settings.get("promo_x", 0.5) or 0.5),
        promo_y=float(settings.get("promo_y", 0.5) or 0.5),
        promo_fill=str(settings.get("promo_fill") or "cover"),
        promo_key_color=str(settings.get("promo_key_color") or "none"),
        promo_timing=promo_timing,
        promo_windows=promo_windows,
        promo_audio_vol=float(settings.get("promo_audio_vol", 0) or 0) / 100.0,
        promo_split_ratio=promo_split_ratio,
        podcast_ratio=float(settings.get("podcast_ratio", 0.5) or 0.5),
        podcast_swap=bool(settings.get("podcast_swap")),
        speaker_turns=speaker_spans,
        speaker_focus=bool(settings.get("speaker_focus")),
        source_crop=source_crop,
        content_rect=content_rect_px if layout in render.STREAM_LAYOUTS else None,
        censor_spans=censor_spans or None,
        censor_mode=str(settings.get("censor_mode") or "beep"),
        info=source_info,
    )
    settings = {**settings, "render_encoder": result.get("encoder", "libx264")}
    thumb_path = workdir / "thumbs" / f"{clip['id']}.jpg"
    render.make_thumb(out_path, thumb_path, at=min(1.2, max(0.2, out_duration * 0.15)))
    render.make_preview(out_path, workdir / "previews" / f"{clip['id']}.mp4")
    db.update_clip(clip["id"], status="ready", path=str(out_path),
                   settings=settings,
                   thumb=str(thumb_path) if thumb_path.exists() else None, error=None)


def rerender_clip(clip_id: str, payload: Dict[str, Any],
                  on_progress: Optional[Callable[[float], None]] = None) -> Dict[str, Any]:
    clip = db.get_clip(clip_id)
    if not clip:
        raise RuntimeError("Клип не найден")
    project = db.get_project(clip["project_id"])
    if not project:
        raise RuntimeError("Клип не найден")
    workdir = PROJECTS_DIR / project["id"]
    live_recording = (workdir / "segments" / "times.jsonl").exists()
    if not project.get("source") and not live_recording:
        raise RuntimeError("Исходное видео не найдено: запись эфира удалена или ещё не началась.")
    settings = dict(clip["settings"])
    if settings.get("segments"):
        raise RuntimeError("Клип собран в экономном режиме из фрагмента. Шаблон меняется до запуска нарезки.")
    for key in (*CLIP_SETTING_KEYS, "fps", "focus_x"):
        if key in payload and payload[key] is not None:
            settings[key] = payload[key]
    if (payload.get("layout") == "adhd" and payload.get("sub_position") is None
            and (clip.get("settings") or {}).get("layout") != "adhd"):
        # Первое включение split-screen: субтитры на стык кадров.
        settings["sub_position"] = "middle"
    start = float(payload.get("start", clip["start"]))
    end = float(payload.get("end", clip["end"]))
    if end - start < 3:
        raise RuntimeError("Клип слишком короткий")
    words = list(clip["words"] or [])
    if not project.get("source"):
        from . import live
        # старые live-клипы хранили слова относительно окна эфира
        words = live._absolute_words(words, float(clip["start"]))
    if start != clip["start"] or end != clip["end"]:
        source_words = list(words)
        if project.get("source"):
            saved = load_transcript(workdir)
            if saved:
                # Расширяем окно по полному транскрипту: в clip.words только
                # слова, попавшие в исходные границы клипа.
                source_words = [w for seg in saved.get("segments") or []
                                for w in seg.get("words") or []]
        words = [w for w in source_words if float(w["end"]) > start and float(w["start"]) < end]
    # правка текста субтитров: сохраняем тайминги, меняем только слова
    if payload.get("text") is not None and str(payload.get("text")).strip():
        words = subtitles.retime_words(words, str(payload["text"]))
    db.update_clip(clip_id, status="rendering", start=start, end=end, words=words,
                   hook=payload.get("hook", clip["hook"]), title=payload.get("title", clip["title"]),
                   caption=payload.get("caption", clip["caption"]),
                   settings=settings, error=None)
    updated = db.get_clip(clip_id)
    if project.get("source"):
        _render_one(Path(project["source"]), workdir, updated, settings, on_progress,
                    is_cancelled=lambda: clip["project_id"] in CANCELLED)
    else:
        from . import live
        # клип из прямого эфира: берём фрагмент из записанных сегментов
        live._render_live_clip(workdir, updated, 0.0, settings)
    return db.get_clip(clip_id) or updated


def build_named_exports(project_id: str) -> Path:
    """Папка named/ с человеческими именами: префикс порядка + название."""
    project = db.get_project(project_id)
    workdir = PROJECTS_DIR / project_id
    named = workdir / "named"
    named.mkdir(parents=True, exist_ok=True)
    clips = [c for c in db.list_clips(project_id) if c["status"] == "ready" and c["path"]]
    order = ((project or {}).get("options") or {}).get("export_order", "chrono")
    desired = {}
    for clip, name in utils.named_exports(clips, order):
        src = Path(clip["path"])
        if src.exists():
            desired[name] = (src, clip["id"])
    for old in named.iterdir():
        if old.is_file() and old.name not in desired:
            try:
                old.unlink()
            except OSError:
                pass
    for name, (src, _cid) in desired.items():
        target = named / name
        try:
            target.unlink(missing_ok=True)
            try:
                os.link(src, target)
            except OSError:
                shutil.copy2(src, target)
        except OSError:
            continue
    return named


def export_zip(project_id: str, dest: Path) -> Path:
    project = db.get_project(project_id)
    clips = [c for c in db.list_clips(project_id) if c["status"] == "ready" and c["path"]]
    if not clips:
        raise RuntimeError("Нет готовых клипов для экспорта")
    import zipfile

    order = ((project or {}).get("options") or {}).get("export_order", "chrono")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_STORED) as zf:
        for clip, name in utils.named_exports(clips, order):
            src = Path(clip["path"])
            if src.exists():
                zf.write(src, arcname=name)
    return dest


def delete_project_files(project_id: str) -> None:
    target = PROJECTS_DIR / project_id
    for _ in range(3):
        if not target.exists():
            return
        shutil.rmtree(target, ignore_errors=True)
        if not target.exists():
            return
        time.sleep(0.3)
