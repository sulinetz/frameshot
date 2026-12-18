"""FastAPI-приложение FrameShot."""
from __future__ import annotations

import json
import os
import shutil
import threading
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from . import (_brand, ads, app_settings, composition, custom_fonts, db, jobs,
               pipeline, semantic, tiktok, transcribe)
from ._version import __version__
from .config import (ADHD_SPLIT_BACKEND_MIN, ADHD_SPLIT_UI_MAX, ADHD_SPLIT_UI_MIN,
                     ASSETS_DIR, DATA_DIR, PROJECTS_DIR, WEB_DIR, ffmpeg, get_env)


class ProjectIn(BaseModel):
    url: str
    options: Dict[str, Any] = {}
    prepare_only: bool = False


class UpdateSettingsIn(BaseModel):
    enabled: bool = True


class AppSettingsIn(BaseModel):
    deepseek_key: Optional[str] = None
    gemini_key: Optional[str] = None
    deepseek_model: Optional[str] = None
    gemini_model: Optional[str] = None
    openrouter_key: Optional[str] = None
    openrouter_model: Optional[str] = None
    polza_key: Optional[str] = None
    polza_model: Optional[str] = None
    local_llm_key: Optional[str] = None
    local_llm_model: Optional[str] = None
    local_llm_base_url: Optional[str] = None
    whisper_model: Optional[str] = None
    asr_terms: Optional[str] = None
    proxy: Optional[str] = None
    tg_bot_token: Optional[str] = None
    tg_chat_id: Optional[str] = None
    check_updates: Optional[bool] = None
    clear_deepseek_key: bool = False
    clear_gemini_key: bool = False
    clear_openrouter_key: bool = False
    clear_polza_key: bool = False
    clear_local_llm_key: bool = False
    clear_tg_bot_token: bool = False


class WhisperModelIn(BaseModel):
    model: Optional[str] = None


class AdTextIn(BaseModel):
    text: str
    color: str = "#FFFFFF"
    background: str = "#00000000"
    font_size: int = 64
    name: str = ""


class TikTokSettingsIn(BaseModel):
    times: Optional[Any] = None
    jitter_min: Optional[int] = None
    min_lead_min: Optional[int] = None
    mode: Optional[str] = None
    template: Optional[str] = None
    fixed_tags: Optional[str] = None
    include_series_part: Optional[bool] = None
    series_part_style: Optional[str] = None
    max_tags: Optional[int] = None
    delay_sec: Optional[int] = None
    browser_minimized: Optional[bool] = None
    job_timeout_min: Optional[int] = None


class TikTokLoginIn(BaseModel):
    cookies_json: Optional[str] = None
    timeout_sec: int = 180


class TikTokEnqueueIn(BaseModel):
    project_id: str
    clip_ids: Optional[List[str]] = None
    series_tag: Optional[str] = None
    start_part: int = 1
    mode: Optional[str] = None


class TikTokJobPatchIn(BaseModel):
    caption: Optional[str] = None
    scheduled_at: Optional[float] = None
    mode: Optional[str] = None
    series_tag: Optional[str] = None
    part_num: Optional[int] = None
    status: Optional[str] = None


class TikTokRunIn(BaseModel):
    limit: int = 20


class AdRenameIn(BaseModel):
    name: str


class AdMapIn(BaseModel):
    time: float
    direction: str = "to_source"
    events: Optional[List[Dict[str, Any]]] = None


class CheckKeyIn(BaseModel):
    provider: str


class LocalLlmTestIn(BaseModel):
    base_url: Optional[str] = None
    api_key: Optional[str] = None


class RetryIn(BaseModel):
    force_hd: bool = False
    prepare_only: bool = False
    options: Dict[str, Any] = {}


class StartIn(BaseModel):
    options: Dict[str, Any] = {}


class DraftIn(BaseModel):
    title: str = ""
    url: str = ""
    options: Dict[str, Any] = {}


class HighlightRebuildIn(BaseModel):
    included_ids: Optional[List[str]] = None
    edits: Optional[List[Dict[str, Any]]] = None
    crossfade: Optional[float] = None


class HighlightClipIn(BaseModel):
    clip_id: str


class HighlightAddSceneIn(BaseModel):
    start: float
    end: float
    title: str = ""
    why: str = ""


class ProbeIn(BaseModel):
    url: str
    cookies_browser: str = ""


class BatchProjectIn(BaseModel):
    urls: List[str] = []
    options: Dict[str, Any] = {}
    prepare_only: bool = False


class BatchMatchSubtitlesIn(BaseModel):
    videos: List[str] = []
    subtitles: List[str] = []


class BatchMatchMediaIn(BaseModel):
    videos: List[str] = []
    subtitles: List[str] = []
    audio: List[str] = []


class BatchDiscoverSidecarsIn(BaseModel):
    videos: List[str] = []


class AttachLocalIn(BaseModel):
    video_path: str
    subs_path: str = ""
    dub_path: str = ""


class LocalFramePreviewIn(BaseModel):
    path: str
    t: float = -1.0
    width: int = 720
    aspect: str = "9:16"


class PresetIn(BaseModel):
    name: str
    options: Dict[str, Any] = {}


class BatchClipDeleteIn(BaseModel):
    clip_ids: List[str] = []


class StreamIn(BaseModel):
    url: str
    options: Dict[str, Any] = Field(default_factory=dict)


class ClipEdit(BaseModel):
    text: Optional[str] = None
    start: Optional[float] = None
    end: Optional[float] = None
    hook: Optional[str] = None
    title: Optional[str] = None
    caption: Optional[str] = None
    aspect: Optional[str] = None
    mode: Optional[str] = None
    crop_smooth: Optional[str] = None
    subtitles: Optional[bool] = None
    accent: Optional[str] = None
    uppercase: Optional[bool] = None
    show_hook: Optional[bool] = None
    sub_size: Optional[int] = None
    sub_font: Optional[str] = None
    sub_position: Optional[str] = None
    sub_offset: Optional[int] = None
    sub_speed: Optional[str] = None
    line_gap: Optional[int] = None
    look: Optional[str] = None
    vignette: Optional[bool] = None
    grain: Optional[bool] = None
    zoom: Optional[int] = None
    bitrate: Optional[int] = None
    music_volume: Optional[int] = None
    platform: Optional[str] = None
    layout: Optional[str] = None
    hflip: Optional[bool] = None
    tilt: Optional[float] = None
    speed: Optional[float] = None
    pitch: Optional[float] = None
    jump_cuts: Optional[bool] = None
    filler_cuts: Optional[bool] = None
    scene_cuts: Optional[bool] = None
    podcast_ratio: Optional[float] = None
    podcast_swap: Optional[bool] = None
    speaker_focus: Optional[bool] = None
    speaker_labels: Optional[bool] = None
    censor_enabled: Optional[bool] = None
    censor_mode: Optional[str] = None
    censor_words: Optional[str] = None
    cut_zoom: Optional[bool] = None
    bg_video: Optional[str] = None
    split_ratio: Optional[float] = None
    adhd_bg: Optional[str] = None
    adhd_top_fill: Optional[str] = None
    adhd_bottom_fill: Optional[str] = None
    adhd_top_scale: Optional[float] = None
    adhd_top_offset_x: Optional[float] = None
    adhd_top_offset_y: Optional[float] = None
    adhd_bottom_scale: Optional[float] = None
    adhd_bottom_offset_x: Optional[float] = None
    adhd_bottom_offset_y: Optional[float] = None
    adhd_bottom_speed: Optional[float] = None
    adhd_bottom_start: Optional[float] = None
    adhd_bottom_volume: Optional[float] = None
    ads_enabled: Optional[bool] = None
    ad_events: Optional[List[Dict[str, Any]]] = None
    promo_footage: Optional[str] = None
    promo_mode: Optional[str] = None
    promo_scale: Optional[int] = None
    promo_pos: Optional[str] = None
    promo_x: Optional[float] = None
    promo_y: Optional[float] = None
    promo_fill: Optional[str] = None
    promo_key_color: Optional[str] = None
    promo_timing: Optional[str] = None
    promo_start_sec: Optional[float] = None
    promo_duration_sec: Optional[float] = None
    promo_period_sec: Optional[float] = None
    promo_audio_vol: Optional[int] = None
    promo_split_ratio: Optional[float] = None
    audio_track: Optional[int] = None
    external_audio: Optional[bool] = None
    external_audio_track: Optional[int] = None
    audio_offset: Optional[float] = None
    auto_trim_bars: Optional[bool] = None
    facecam_rect: Optional[str] = None
    content_rect: Optional[str] = None


class BatchClipRerenderIn(BaseModel):
    clip_ids: List[str] = []
    patch: ClipEdit


# Лимит загрузки: интерфейс берёт значение из /api/health и проверяет сам.
# 0 или пусто — без ограничения (проекты можно хранить на большом диске).
ALLOWED_UPLOAD_SUFFIXES = {
    ".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi", ".ts", ".mts", ".m2ts",
    ".mp3", ".m4a", ".wav", ".aac", ".ogg", ".flac",
}
MAX_UPLOAD_BYTES = int(float(get_env("MAX_UPLOAD_GB", "0") or "0") * 1024 ** 3)
MAX_FONT_BYTES = 24 * 1024 * 1024


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    """Побочные эффекты старта — здесь, а не на импорте модуля."""
    db.init_db()
    db.reset_stale_jobs()
    custom_fonts.sync()
    from .config import ffmpeg_capabilities

    caps = ffmpeg_capabilities()
    print("[ffmpeg] " + (caps.get("version") or "версия неизвестна")
          + " · ass: " + ("да" if caps.get("ass") else "нет")
          + " · loudnorm: " + ("да" if caps.get("loudnorm") else "нет")
          + " · amix normalize: " + ("да" if caps.get("amix_normalize") else "нет"),
          flush=True)
    info = transcribe.device_info()
    print(f"[whisper] устройство: {info['device']}/{info['compute']}"
          + (f" ({info['note']})" if info.get("note") else ""), flush=True)
    yield


async def _stream_upload(file: UploadFile, target: Path, limit: int,
                         too_big: str) -> Path:
    """Потоково пишет загрузку в .part, соблюдая лимит, затем заменяет файл."""
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    written = 0
    try:
        with open(part, "wb") as fh:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if limit and written > limit:
                    raise HTTPException(413, too_big)
                fh.write(chunk)
        if written <= 0:
            raise HTTPException(400, "Файл пустой")
        os.replace(part, target)
    except HTTPException:
        part.unlink(missing_ok=True)
        raise
    except Exception:
        part.unlink(missing_ok=True)
        raise
    return target


# CORS не нужен: страница отдаётся с того же origin, что и API. Без него чужая
# вкладка в браузере не может дёргать локальный сервер (SSRF/забивка диска).
app = FastAPI(title="FrameShot", version=__version__, lifespan=_lifespan)


@app.middleware("http")
async def _static_cache_headers(request, call_next):
    """Шрифты и статика неизменяемы в пределах сессии — не перекачиваем их каждым опросом."""
    response = await call_next(request)
    path = request.url.path
    # Шрифты неизменяемы, а код интерфейса — нет: иначе правки не доезжают
    # до WebView, который держит app.js в кэше.
    if path.startswith(("/fonts/", "/userfonts/")):
        response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
    elif path.startswith("/static/") or path == "/":
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
    return response


def _clean_clip_edit(body: ClipEdit) -> Dict[str, Any]:
    """Проверка правок клипа из редактора: 400 вместо «тихо упало».

    Диапазоны, перечисления и да/нет берутся из ``composition`` — там же, где
    их проверяет проект. Иначе редактор и API жили бы с разными границами.
    """
    from . import ads, composition

    data = {k: v for k, v in body.model_dump().items() if v is not None}
    allowed = {"text", "start", "end", "hook", "title", "caption", "focus_x"}
    allowed |= set(pipeline.CLIP_SETTING_KEYS)
    data = {k: v for k, v in data.items() if k in allowed}

    special = {"text", "start", "end", "hook", "title", "caption", "focus_x",
               "bg_video", "adhd_bg", "sub_font", "ad_events", "promo_footage",
               "facecam_rect", "content_rect"}
    for key in list(data):
        if key in special:
            continue
        if key not in composition.SPEC:
            data.pop(key)
            continue
        try:
            data[key] = composition.clamp_strict(key, data[key])
        except composition.CompositionError as exc:
            raise HTTPException(400, str(exc)) from None

    if "sub_font" in data:
        from . import subtitles as _subtitles
        if not _subtitles.font_exists(data["sub_font"]):
            raise HTTPException(400, "Шрифт не найден")
    if "bg_video" in data:
        name = str(data["bg_video"] or "random").strip()
        if name != "random" and ("/" in name or "\\" in name or ".." in name):
            raise HTTPException(400, "Некорректное имя фона")
        data["bg_video"] = name or "random"
    if "adhd_bg" in data:
        name = str(data["adhd_bg"] or "").strip()
        if name and ("/" in name or "\\" in name or ".." in name):
            raise HTTPException(400, "Некорректное имя фона")
        data["adhd_bg"] = name
    if "ad_events" in data:
        known = {asset["id"] for asset in ads.list_assets()}
        data["ad_events"] = ads.normalize_events(data["ad_events"], known)
    if "promo_footage" in data:
        pid = str(data["promo_footage"] or "").strip()
        if pid and ("/" in pid or "\\" in pid or ".." in pid):
            raise HTTPException(400, "Некорректный идентификатор футажа")
        if pid and pid != "random" and ads.get_asset(pid) is None:
            raise HTTPException(400, "Футаж не найден в библиотеке")
        data["promo_footage"] = pid[:80]
    for rect_key in ("facecam_rect", "content_rect"):
        if rect_key in data:
            raw_rect = str(data[rect_key] or "").strip()
            norm_rect = composition.normalize_norm_rect(raw_rect)
            if raw_rect and not norm_rect:
                raise HTTPException(400, f"Некорректная область {rect_key}: укажите x,y,w,h от 0 до 1")
            data[rect_key] = norm_rect
    if "text" in data:
        data["text"] = str(data["text"] or "").strip()[:4000]
    for key in ("start", "end"):
        if key in data:
            try:
                data[key] = max(0.0, float(data[key]))
            except (TypeError, ValueError):
                raise HTTPException(400, "Некорректные границы клипа") from None
    return data


@app.get("/api/composition/schema")
def composition_schema() -> Dict[str, Any]:
    """Слои клипа и допустимые значения настроек для интерфейса."""
    return composition.schema()


@app.get("/api/clips/{cid}/composition")
def clip_composition(cid: str) -> Dict[str, Any]:
    """Какие слои сейчас активны у клипа — для панели в редакторе."""
    clip = db.get_clip(cid)
    if not clip:
        raise HTTPException(404, "Клип не найден")
    return {"layers": composition.layers(clip.get("settings") or {})}


@app.get("/api/health")
def health() -> Dict[str, Any]:
    ok_ffmpeg = True
    try:
        ffmpeg()
    except Exception:
        ok_ffmpeg = False
    return {
        "ok": ok_ffmpeg,
        "ffmpeg": ok_ffmpeg,
        "whisper": transcribe.model_available(),
        "model": transcribe.model_cached(),
        "model_info": transcribe.model_status(),
        "device": transcribe.device_info(),
        "projects": db.count_projects(),
        "max_upload_bytes": MAX_UPLOAD_BYTES,
        "brand": _brand.brand_payload(),
        "adhd_split": {"min": round(ADHD_SPLIT_UI_MIN * 100),
                       "max": round(ADHD_SPLIT_UI_MAX * 100),
                       "backend_min": round(ADHD_SPLIT_BACKEND_MIN * 100)},
    }


@app.get("/api/brand")
def brand_info() -> Dict[str, Any]:
    return {**_brand.brand_payload(), "version": __version__}


@app.get("/api/system")
def system_stats() -> Dict[str, Any]:
    """Нагрузка CPU/GPU, температура GPU и свободное место — для панели в UI."""
    from . import sysmon

    return sysmon.snapshot()


@app.get("/api/update")
async def update_state(force: bool = False) -> Dict[str, Any]:
    """Состояние проверки обновлений; сеть — только в фоне или по force."""
    from . import updater

    if force:
        return await run_in_threadpool(updater.check, True)
    updater.maybe_check_async()
    return updater.payload()


@app.post("/api/update/check")
async def update_check_now() -> Dict[str, Any]:
    """Принудительная проверка обновлений по кнопке из Настроек."""
    from . import updater

    return await run_in_threadpool(updater.check, True)


@app.post("/api/update/settings")
def update_settings(body: UpdateSettingsIn) -> Dict[str, Any]:
    from . import updater

    return updater.set_enabled(body.enabled)


@app.post("/api/update/apply")
async def update_apply() -> Dict[str, Any]:
    from . import updater

    return await run_in_threadpool(updater.apply_update)


@app.get("/api/app-settings")
def app_settings_get() -> Dict[str, Any]:
    """Модели и подсказки по ключам. Сами ключи наружу не отдаются."""
    return {
        **app_settings.public(),
        "moods": semantic.MOODS,
        "pickers": list(semantic.PICKERS),
    }


@app.post("/api/app-settings")
def app_settings_save(body: AppSettingsIn) -> Dict[str, Any]:
    if body.whisper_model:
        normalized = app_settings.normalize_whisper_model(body.whisper_model)
        if not normalized:
            raise HTTPException(400, "Неизвестная модель распознавания речи")
        body.whisper_model = normalized
    if body.asr_terms is not None and len(body.asr_terms) > 2000:
        raise HTTPException(400, "Словарь терминов длиннее 2000 символов")
    if body.local_llm_base_url is not None:
        try:
            body.local_llm_base_url = semantic.normalize_base_url(body.local_llm_base_url)
        except semantic.LLMError as exc:
            raise HTTPException(400, str(exc)) from exc
    app_settings.save(body.model_dump(exclude_none=True))
    return {"ok": True, **app_settings.public()}


@app.get("/api/app-settings/models")
def app_settings_models(provider: Optional[str] = None) -> Dict[str, Any]:
    """Каталог моделей провайдеров. OpenRouter отдаёт список без ключа."""
    keys = ([provider] if provider in semantic.PROVIDERS
            else [p for p in semantic.PROVIDERS if p != "local_llm"])
    catalogs: Dict[str, Any] = {}
    for key in keys:
        try:
            catalogs[key] = {"ok": True, "models": semantic.models_for(key)}
        except Exception as exc:  # noqa: BLE001
            fallback = app_settings.MODEL_CHOICES.get(key) or []
            catalogs[key] = {
                "ok": False,
                "error": str(exc)[:300],
                "models": [{"id": item, "name": item, "context": 0} for item in fallback],
            }
    return {"catalogs": catalogs}


@app.post("/api/app-settings/check")
def app_settings_check(body: CheckKeyIn) -> Dict[str, Any]:
    return semantic.check_key(body.provider)


@app.post("/api/settings/ai/test-local")
def settings_ai_test_local(body: LocalLlmTestIn = LocalLlmTestIn()) -> Dict[str, Any]:
    """Проверка Ollama/LM Studio и список моделей без сохранения настроек."""
    return semantic.test_local_llm(body.base_url or "", body.api_key or "")


@app.get("/api/whisper/status")
def whisper_status(model: Optional[str] = None) -> Dict[str, Any]:
    """Наличие локальной модели распознавания речи для интерфейса."""
    return transcribe.model_status(model=model or "")


@app.post("/api/whisper/prepare")
def whisper_prepare(body: WhisperModelIn = WhisperModelIn()) -> Dict[str, Any]:
    """Скачать модель заранее, не дожидаясь первого видео."""
    return transcribe.start_model_download(model=body.model or "")


@app.get("/api/fonts")
def fonts() -> List[Dict[str, Any]]:
    from .subtitles import fonts_payload

    return list(fonts_payload()) + custom_fonts.payload()


@app.post("/api/fonts")
async def font_upload(file: UploadFile = File(...)) -> Dict[str, Any]:
    suffix = Path(file.filename or "font.ttf").suffix.lower() or ".ttf"
    temp = DATA_DIR / f"font_upload{suffix}"
    try:
        await _stream_upload(file, temp, MAX_FONT_BYTES, "Файл шрифта больше 24 МБ")
        data = temp.read_bytes()
        try:
            return custom_fonts.save(file.filename or "font.ttf", data)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(400, f"Не удалось прочитать шрифт: {str(exc)[:200]}") from exc
    finally:
        temp.unlink(missing_ok=True)


@app.delete("/api/fonts/{key}")
def font_delete(key: str) -> Dict[str, Any]:
    if not custom_fonts.delete(key):
        raise HTTPException(404, "Шрифт не найден")
    return {"ok": True}


@app.get("/api/fonts.css")
def fonts_css() -> Response:
    lines = []
    for font in custom_fonts.list_custom():
        family = custom_fonts._clean_family(font.get("css") or f"VCCustom_{font['key']}").replace(" ", "_")
        lines.append(
            f'@font-face {{ font-family: "{family}"; '
            f'src: url("/userfonts/{font["file"]}"); font-display: swap; }}'
        )
    return Response("\n".join(lines), media_type="text/css")


@app.get("/api/projects")
def projects() -> List[Dict[str, Any]]:
    return db.list_projects(100)


@app.post("/api/projects")
def create_project(body: ProjectIn) -> Dict[str, Any]:
    url = (body.url or "").strip()
    if not url:
        raise HTTPException(400, "Добавьте ссылку на видео")
    if not url.startswith(("http://", "https://")):
        raise HTTPException(400, "Ссылка должна начинаться с http:// или https://")
    project = db.create_project(url, pipeline.normalize_options(body.options))
    if body.prepare_only:
        jobs.submit_prepare(project["id"])
    else:
        jobs.submit_project(project["id"])
    return project


@app.post("/api/batch/match-subtitles")
def batch_match_subtitles(body: BatchMatchSubtitlesIn) -> Dict[str, Any]:
    """Автоподбор внешних субтитров к списку видеофайлов пакета."""
    from . import utils

    matches = utils.match_batch_subtitles(body.videos, body.subtitles)
    return {"ok": True, "matches": matches}


@app.post("/api/batch/match-media")
def batch_match_media(body: BatchMatchMediaIn) -> Dict[str, Any]:
    """Автоподбор внешних субтитров и аудиодорожек к списку видео пакета."""
    from . import utils

    subs = utils.match_batch_media(body.videos, body.subtitles, utils.SUBTITLE_SUFFIXES)
    audio = utils.match_batch_media(body.videos, body.audio, utils.AUDIO_SUFFIXES)
    return {"ok": True, "subtitles": subs, "audio": audio}


@app.post("/api/batch/discover-sidecars")
def batch_discover_sidecars(body: BatchDiscoverSidecarsIn) -> Dict[str, Any]:
    """Ищет подходящие субтитры и внешнюю озвучку рядом с локальными видео."""
    from . import utils

    items = utils.discover_batch_sidecars(body.videos)
    return {"ok": True, "items": items}


@app.post("/api/projects/{pid}/attach-local")
def attach_local_source(pid: str, body: AttachLocalIn) -> Dict[str, Any]:
    """Привязывает локальные видео/субтитры/озвучку к черновику без multipart-загрузки."""
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    video = Path(body.video_path)
    if not video.is_file():
        raise HTTPException(404, "Видеофайл не найден")
    workdir = PROJECTS_DIR / pid
    workdir.mkdir(parents=True, exist_ok=True)
    target = workdir / f"source{video.suffix.lower() or '.mp4'}"

    def _place(src: Path, dst: Path) -> bool:
        try:
            dst.unlink(missing_ok=True)
            try:
                os.link(src, dst)
            except OSError:
                shutil.copy2(src, dst)
            return True
        except OSError:
            return False

    if not _place(video, target):
        raise HTTPException(500, "Не удалось подключить видеофайл")

    attached_subs = False
    if body.subs_path:
        sp = Path(body.subs_path)
        if sp.is_file() and sp.suffix.lower() in SUBTITLE_SUFFIXES:
            attached_subs = _place(sp, workdir / f"subtitles{sp.suffix.lower()}")

    attached_dub = False
    if body.dub_path:
        dp = Path(body.dub_path)
        if dp.is_file() and dp.suffix.lower() in set(pipeline.DUB_SUFFIXES):
            attached_dub = _place(dp, workdir / f"dub{dp.suffix.lower()}")

    db.update_project(pid, source=str(target), title=project.get("title") or video.name,
                      status="review", stage="Готов к запуску", error=None, progress=100)
    return {"ok": True, "source": str(target), "subtitles": attached_subs, "dub": attached_dub}


@app.post("/api/preview/local-frame")
def preview_local_frame(body: LocalFramePreviewIn) -> Dict[str, Any]:
    """Быстрое извлечение JPEG-кадра и рамки кропа для локального файла (в т.ч. 10-bit HEVC)."""
    import base64
    import random
    import tempfile

    from . import reframe, render, utils

    source = Path(body.path)
    if not source.is_file():
        raise HTTPException(404, "Файл не найден")
    duration = float(utils.media_duration(source) or 0.0)
    if duration <= 0:
        raise HTTPException(400, "Файл не является корректным видео")
    t = float(body.t)
    if t < 0:
        t = random.uniform(0.05, 0.95) * duration
    t = max(0.0, min(max(0.0, duration - 0.2), t))
    width = max(240, min(1280, int(body.width)))
    aspect = body.aspect if body.aspect in render.ASPECTS else "9:16"

    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
        tmp_path = Path(tmp.name)
    try:
        proc = utils.run([
            ffmpeg(), "-y", "-v", "error",
            "-ss", f"{t:.3f}", "-i", str(source),
            "-frames:v", "1", "-vf", f"scale={width}:-2",
            "-q:v", "3", str(tmp_path),
        ])
        if proc.returncode != 0 or not tmp_path.exists() or tmp_path.stat().st_size < 500:
            raise HTTPException(400, "Не удалось извлечь кадр из видео")
        b64 = base64.b64encode(tmp_path.read_bytes()).decode("ascii")
    finally:
        tmp_path.unlink(missing_ok=True)

    box = reframe.frame_box(source, t, aspect)
    return {
        "ok": True,
        "time": round(t, 2),
        "duration": round(duration, 2),
        "box": box,
        "image": f"data:image/jpeg;base64,{b64}",
    }


@app.post("/api/projects/batch")
def create_projects_batch(body: BatchProjectIn) -> Dict[str, Any]:
    """Создаёт очередь проектов из списка ссылок с общим шаблоном."""
    raw_urls = [str(u or "").strip() for u in (body.urls or []) if str(u or "").strip()]
    if not raw_urls:
        raise HTTPException(400, "Добавьте хотя бы одну ссылку")
    if len(raw_urls) > 20:
        raise HTTPException(400, "Максимум 20 ссылок за один раз")
    for u in raw_urls:
        if not u.startswith(("http://", "https://")):
            raise HTTPException(400, f"Некорректная ссылка: {u[:80]}")
    options = pipeline.normalize_options(body.options)
    created: List[Dict[str, Any]] = []
    for u in raw_urls:
        project = db.create_project(u, options)
        if body.prepare_only:
            jobs.submit_prepare(project["id"])
        else:
            jobs.submit_project(project["id"])
        created.append(db.get_project(project["id"]) or project)
    return {"ok": True, "projects": created}


_PRESETS_LOCK = threading.Lock()


def _presets_file() -> Path:
    return DATA_DIR / "presets.json"


def _load_presets() -> List[Dict[str, Any]]:
    path = _presets_file()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return [p for p in data if isinstance(p, dict) and p.get("id") and p.get("name")]
    except Exception:  # noqa: BLE001
        return []


def _save_presets(items: List[Dict[str, Any]]) -> None:
    path = _presets_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


@app.get("/api/presets")
def presets_list() -> Dict[str, Any]:
    with _PRESETS_LOCK:
        return {"presets": _load_presets()}


@app.post("/api/presets")
def presets_save(body: PresetIn) -> Dict[str, Any]:
    name = (body.name or "").strip()[:60]
    if not name:
        raise HTTPException(400, "Укажите название пресета")
    cleaned = pipeline.normalize_options(body.options)
    with _PRESETS_LOCK:
        items = _load_presets()
        existing = next((p for p in items if p["name"].lower() == name.lower()), None)
        if existing is not None:
            existing["name"] = name
            existing["options"] = cleaned
            preset = existing
        else:
            if len(items) >= 50:
                raise HTTPException(400, "Слишком много пресетов (максимум 50)")
            preset = {"id": uuid.uuid4().hex[:10], "name": name, "options": cleaned}
            items.append(preset)
        _save_presets(items)
        return {"ok": True, "preset": preset, "presets": items}


@app.delete("/api/presets/{preset_id}")
def presets_delete(preset_id: str) -> Dict[str, Any]:
    with _PRESETS_LOCK:
        items = _load_presets()
        kept = [p for p in items if p.get("id") != preset_id]
        if len(kept) == len(items):
            raise HTTPException(404, "Пресет не найден")
        _save_presets(kept)
        return {"ok": True, "presets": kept}


@app.post("/api/probe")
def probe_video(body: ProbeIn) -> Dict[str, Any]:
    from . import downloader

    url = (body.url or "").strip()
    if not url.startswith(("http://", "https://")):
        raise HTTPException(400, "Некорректная ссылка")
    try:
        return downloader.probe(url, browser=body.cookies_browser or None)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"Не удалось получить информацию о видео: {str(exc)[:300]}") from exc


@app.post("/api/streams")
def stream_create(body: StreamIn) -> Dict[str, Any]:
    from . import live

    url = (body.url or "").strip()
    if not url.startswith(("http://", "https://")):
        raise HTTPException(400, "Ссылка должна начинаться с http:// или https://")
    options = pipeline.normalize_options(body.options)
    project = db.create_project(url, options, title="Прямой эфир")
    db.update_project(project["id"], status="running", stage="Подключаюсь к эфиру…",
                      meta={"live": True, "live_status": "connecting", "live_processed": 0,
                            "live_clips": 0, "ad_intervals": []})
    jobs.submit_stream(project["id"], options)
    return db.get_project(project["id"])


@app.get("/api/streams")
def streams_list() -> List[Dict[str, Any]]:
    return [p for p in db.list_projects(100) if (p.get("meta") or {}).get("live")]


@app.get("/api/streams/{pid}")
def stream_detail(pid: str) -> Dict[str, Any]:
    project = db.get_project(pid)
    if not project or not (project.get("meta") or {}).get("live"):
        raise HTTPException(404, "Стрим не найден")
    clips = db.list_clips(pid)
    for clip in clips:
        preview = PROJECTS_DIR / pid / "previews" / f"{clip['id']}.mp4"
        clip["has_preview"] = preview.exists()
    return {"project": project, "clips": clips}


@app.post("/api/streams/{pid}/stop")
def stream_stop(pid: str) -> Dict[str, Any]:
    from . import live

    project = db.get_project(pid)
    if not project or not (project.get("meta") or {}).get("live"):
        raise HTTPException(404, "Стрим не найден")
    live.stop_stream(pid)
    db.update_project(pid, stage="Останавливаю запись…")
    return {"ok": True}


async def _store_upload(pid: str, file: UploadFile) -> Path:
    """Пишет загруженный файл в папку проекта, проверяя формат, размер и медиа."""
    if not file.filename:
        raise HTTPException(400, "Файл не выбран")
    suffix = Path(file.filename).suffix.lower() or ".mp4"
    if suffix not in ALLOWED_UPLOAD_SUFFIXES:
        raise HTTPException(400, f"Формат {suffix} не поддерживается — загрузите видео или аудио")
    workdir = PROJECTS_DIR / pid
    workdir.mkdir(parents=True, exist_ok=True)
    target = workdir / f"source{suffix}"
    part = workdir / f"source{suffix}.part"
    written = 0
    try:
        with open(part, "wb") as fh:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if MAX_UPLOAD_BYTES and written > MAX_UPLOAD_BYTES:
                    size_hint = (f"{MAX_UPLOAD_BYTES / 1024 ** 3:.1f} ГБ"
                                 if MAX_UPLOAD_BYTES >= 1024 ** 3
                                 else f"{MAX_UPLOAD_BYTES / 1024 ** 2:.0f} МБ")
                    raise HTTPException(
                        413,
                        f"Файл больше {size_hint} — загрузите фрагмент короче "
                        "или поднимите FRAMESHOT_MAX_UPLOAD_GB",
                    )
                fh.write(chunk)
        if part.stat().st_size < 1024:
            raise HTTPException(400, "Файл пустой или повреждён")
        # Проверяем временный файл: рабочий исходник подменяем только после
        # успешной проверки, иначе сбойный upload убивает прошлое видео.
        from . import utils

        probed: Dict[str, Any] = {}
        try:
            probed = await run_in_threadpool(utils.probe, part)
        except Exception:  # noqa: BLE001
            probed = {}
        if not probed.get("duration"):
            raise HTTPException(400, "Файл не похож на видео или аудио — проверьте содержимое")
        os.replace(part, target)
        for other in workdir.glob("source.*"):
            if other != target and not other.name.endswith(".part"):
                other.unlink(missing_ok=True)
    except HTTPException:
        part.unlink(missing_ok=True)
        raise
    except Exception:
        part.unlink(missing_ok=True)
        raise
    tracks = probed.get("audio_streams") or []
    if tracks:
        db.merge_meta(pid, {"audio_tracks": tracks})
    return target


@app.post("/api/projects/draft")
def create_draft(body: DraftIn) -> Dict[str, Any]:
    """Проект без исходника: пользователь сначала настраивает параметры.

    Загрузка начнётся только по кнопке «Запуск», а не сразу после выбора файла.
    """
    project = db.create_project(body.url.strip() or "local:source",
                                pipeline.normalize_options(body.options),
                                title=body.title or "Новый проект")
    db.update_project(project["id"], status="draft", stage="Настройте параметры и запустите")
    return db.get_project(project["id"]) or project


@app.post("/api/projects/{pid}/upload")
async def upload_into_project(pid: str, file: UploadFile = File(...)) -> Dict[str, Any]:
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    had_source = bool(project.get("source"))
    try:
        target = await _store_upload(pid, file)
    except HTTPException as exc:
        db.update_project(pid, status="error", stage="Ошибка загрузки",
                          error=str(exc.detail)[:400])
        raise
    try:
        from . import utils

        tracks = await run_in_threadpool(utils.subtitle_streams, target)
    except Exception:  # noqa: BLE001
        tracks = []
    db.update_project(pid, source=str(target), title=file.filename or project.get("title"),
                      status="review", stage="Видео готово · настройте шаблон",
                      progress=100, error=None)
    if tracks:
        db.merge_meta(pid, {"subtitle_tracks": tracks})
    # Дубляж от прошлого исходника к новому видео не подходит: убираем, чтобы
    # не получить чужой звук в клипах. Первая загрузка в черновик не считается.
    if had_source:
        _clear_dub(pid, PROJECTS_DIR / pid, drop_options=True)
    return db.get_project(pid) or project


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)) -> Dict[str, Any]:
    if not file.filename:
        raise HTTPException(400, "Файл не выбран")
    project = db.create_project("local:source", pipeline.normalize_options({}),
                                title=file.filename)
    try:
        target = await _store_upload(project["id"], file)
    except HTTPException:
        shutil.rmtree(PROJECTS_DIR / project["id"], ignore_errors=True)
        db.delete_project(project["id"])
        raise
    db.update_project(project["id"], source=str(target), title=file.filename)
    jobs.submit_prepare(project["id"])
    return db.get_project(project["id"]) or project


SUBTITLE_SUFFIXES = {".srt", ".ass", ".ssa", ".vtt"}


@app.post("/api/projects/{pid}/subtitles")
async def upload_subtitles(pid: str, file: UploadFile = File(...)) -> Dict[str, Any]:
    """Приложить свои субтитры: текст возьмётся из файла вместо распознавания."""
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in SUBTITLE_SUFFIXES:
        raise HTTPException(400, "Нужен файл .srt, .ass, .ssa или .vtt")
    workdir = PROJECTS_DIR / pid
    workdir.mkdir(parents=True, exist_ok=True)
    for old in SUBTITLE_SUFFIXES:
        (workdir / f"subtitles{old}").unlink(missing_ok=True)
    target = workdir / f"subtitles{suffix}"
    await _stream_upload(file, target, 10 * 1024 * 1024, "Файл субтитров больше 10 МБ")
    try:
        from . import utils

        segments = utils.parse_subtitles(target)
    except Exception as exc:  # noqa: BLE001
        target.unlink(missing_ok=True)
        raise HTTPException(400, f"Не удалось прочитать субтитры: {str(exc)[:120]}") from exc
    if not segments:
        target.unlink(missing_ok=True)
        raise HTTPException(400, "В файле не нашлось реплик")
    db.merge_meta(pid, {"subtitles_attached": len(segments)})
    return {"ok": True, "segments": len(segments)}


@app.get("/api/projects/{pid}")
def project_detail(pid: str) -> Dict[str, Any]:
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    clips = db.list_clips(pid)
    for clip in clips:
        preview = PROJECTS_DIR / pid / "previews" / f"{clip['id']}.mp4"
        clip["has_preview"] = preview.exists()
    source = project.get("source")
    preview = PROJECTS_DIR / pid / "preview.mp4"
    if preview.exists():
        project["source_url"] = f"/media/{pid}/preview.mp4"
    elif source:
        try:
            from urllib.parse import quote
            rel = Path(source).relative_to(PROJECTS_DIR).as_posix()
            project["source_url"] = "/media/" + quote(rel)
        except ValueError:
            pass
    tracks = (project.get("meta") or {}).get("audio_tracks") or []
    if source and not tracks and Path(source).exists():
        try:
            from . import utils

            tracks = utils.audio_streams(Path(source))
            if tracks:
                db.merge_meta(pid, {"audio_tracks": tracks})
                project.setdefault("meta", {})["audio_tracks"] = tracks
        except Exception:  # noqa: BLE001
            tracks = []
    project["audio_tracks"] = tracks
    adhd_choice = str((project.get("options") or {}).get("adhd_bg") or "")
    if adhd_choice.startswith("local:"):
        project["adhd_bg_url"] = f"/api/projects/{pid}/adhd-bg/file"
    else:
        project["adhd_bg_url"] = ""
    project["adhd_bg"] = adhd_choice
    sub_tracks = (project.get("meta") or {}).get("subtitle_tracks") or []
    if source and not sub_tracks and Path(source).exists():
        try:
            from . import utils

            sub_tracks = utils.subtitle_streams(Path(source))
            if sub_tracks:
                db.merge_meta(pid, {"subtitle_tracks": sub_tracks})
                project.setdefault("meta", {})["subtitle_tracks"] = sub_tracks
        except Exception:  # noqa: BLE001
            sub_tracks = []
    project["subtitle_tracks"] = sub_tracks
    dub_meta = (project.get("meta") or {}).get("dub")
    dub_file = pipeline._dub_file(PROJECTS_DIR / pid)
    if dub_file is not None:
        if not isinstance(dub_meta, dict) or not dub_meta:
            try:
                from . import utils

                probed = utils.probe_audio(dub_file)
                dub_meta = {"name": dub_file.name,
                            "duration": round(float(probed.get("duration") or 0), 2),
                            "has_video": bool(probed.get("has_video")),
                            "audio_tracks": probed.get("audio_streams") or [],
                            "sample_rate": int(probed.get("sample_rate") or 48000)}
                db.merge_meta(pid, {"dub": dub_meta})
            except Exception:  # noqa: BLE001
                dub_meta = None
        if dub_meta is not None:
            dub_meta = {**dub_meta, "ready": True}
    else:
        dub_meta = None
    project["dub"] = dub_meta
    hl_file = PROJECTS_DIR / pid / "highlight.mp4"
    if hl_file.exists():
        project["highlight_url"] = f"/media/{pid}/highlight.mp4?v={int(hl_file.stat().st_mtime)}"
    return {"project": project, "clips": clips}


@app.post("/api/projects/{pid}/start")
def project_start(pid: str, body: StartIn = StartIn()) -> Dict[str, Any]:
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    if project.get("status") != "review":
        hints = {
            "draft": "Сначала выберите файл или ссылку и запустите обработку",
            "queued": "Обработка уже стоит в очереди",
            "preparing": "Видео ещё скачивается — дождитесь окончания",
            "running": "Обработка уже идёт",
            "processing": "Обработка уже идёт",
            "done": "Видео уже обработано — откройте его в истории",
            "cancelled": "Обработка отменена — нажмите «Повторить»",
            "error": "Прошлая попытка упала — нажмите «Повторить»",
        }
        raise HTTPException(400, hints.get(project.get("status"),
                                           "Видео ещё не готово к настройке"))
    if jobs.is_running(pid):
        raise HTTPException(409, "Обработка уже идёт — дождитесь окончания или отмените")
    options = pipeline.normalize_options(body.options or project.get("options"))
    pipeline.clear_cancel(pid)
    pending = [c for c in db.list_clips(pid) if c["status"] == "pending"]
    if not (options.get("segments") and pending):
        db.clear_clips(pid)
    db.update_project(pid, status="queued", stage="В очереди", progress=0, error=None,
                      options=options)
    jobs.submit_process(pid)
    return db.get_project(pid) or project


@app.post("/api/projects/{pid}/options")
def project_options(pid: str, body: StartIn = StartIn()) -> Dict[str, Any]:
    """Сохранить проектную настройку без запуска обработки (например, порядок экспорта)."""
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    current = project.get("options") or {}
    options = pipeline.normalize_options({**current, **(body.options or {})})
    db.update_project(pid, options=options)
    return db.get_project(pid) or project


@app.post("/api/projects/{pid}/cancel")
def project_cancel(pid: str) -> Dict[str, Any]:
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    if project.get("status") not in ("queued", "preparing", "running", "processing"):
        raise HTTPException(409, "Проект уже не обрабатывается — отменять нечего")
    pipeline.request_cancel(pid)
    db.update_project(pid, status="cancelled", stage="Отменено", error=None)
    return {"ok": True}


@app.post("/api/projects/{pid}/retry")
def project_retry(pid: str, body: RetryIn = RetryIn()) -> Dict[str, Any]:
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    if jobs.is_running(pid):
        # текущая обработка ещё останавливается — поставим повтор в очередь
        pipeline.request_cancel(pid)
    options = pipeline.normalize_options(body.options or project.get("options"))
    options["force_hd"] = bool(body.force_hd)
    # Флаг отмены снимает jobs._guarded перед стартом новой задачи: иначе
    # текущая (ещё останавливающаяся) обработка потеряет сигнал отмены.
    db.clear_clips(pid)
    db.update_project(pid, status="queued", stage="В очереди", progress=0, error=None,
                      options=options)
    if body.prepare_only:
        jobs.submit_prepare(pid)
    else:
        jobs.submit_project(pid)
    return db.get_project(pid) or project


@app.post("/api/projects/open-folder")
def open_projects_folder(pid: Optional[str] = None) -> Dict[str, Any]:
    target = (PROJECTS_DIR / pid) if pid else PROJECTS_DIR
    target.mkdir(parents=True, exist_ok=True)
    import os, sys, subprocess
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(target))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(target)])
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(500, f"Не удалось открыть папку: {exc}") from exc
    return {"ok": True, "path": str(target)}


@app.delete("/api/projects/{pid}")
def project_delete(pid: str) -> Dict[str, Any]:
    if not db.get_project(pid):
        raise HTTPException(404, "Проект не найден")
    from . import live

    # Сначала гасим запись/рендер и даём потокам увидеть отмену: иначе ffmpeg
    # продолжает писать в папку, которую мы сейчас удаляем.
    live.stop_stream(pid)
    pipeline.request_cancel(pid)
    db.delete_project(pid)
    pipeline.delete_project_files(pid)
    return {"ok": True}


@app.get("/api/projects/{pid}/frame.jpg")
def project_frame(pid: str, t: float = 0.0, width: int = 720):
    """Кадр источника для живого предпросмотра кадрирования в мастере."""
    project = db.get_project(pid)
    if not project or not project.get("source"):
        raise HTTPException(404, "Исходное видео не найдено")
    source = Path(project["source"])
    if not source.exists():
        raise HTTPException(404, "Исходное видео не найдено")
    frames = PROJECTS_DIR / pid / "frames"
    frames.mkdir(parents=True, exist_ok=True)
    width = max(240, min(1280, int(width)))
    target = frames / f"f_{int(max(0.0, float(t)) * 1000)}_{width}.jpg"
    if not target.exists() or target.stat().st_size < 1000:
        from . import utils

        proc = utils.run([ffmpeg(), "-y", "-v", "error",
                          "-ss", f"{max(0.0, float(t)):.3f}", "-i", str(source),
                          "-frames:v", "1", "-vf", f"scale={width}:-2",
                          "-q:v", "3", str(target)])
        if proc.returncode != 0 or not target.exists() or target.stat().st_size < 1000:
            target.unlink(missing_ok=True)
            raise HTTPException(400, "Не удалось взять кадр из видео")
    return FileResponse(target, media_type="image/jpeg",
                        headers={"Cache-Control": "public, max-age=3600"})


@app.get("/api/projects/{pid}/frame-info")
def project_frame_info(pid: str, t: float = -1.0, aspect: str = "9:16"):
    """Случайное время и окно кадрирования для предпросмотра."""
    import random

    from . import reframe, render, utils

    project = db.get_project(pid)
    if not project or not project.get("source"):
        raise HTTPException(404, "Исходное видео не найдено")
    source = Path(project["source"])
    if not source.exists():
        raise HTTPException(404, "Исходное видео не найдено")
    duration = float(project.get("duration") or 0) or utils.media_duration(source)
    if duration <= 0:
        raise HTTPException(400, "Не удалось определить длительность видео")
    if t < 0:
        t = random.uniform(0.05, 0.95) * duration
    t = max(0.0, min(max(0.0, duration - 0.2), float(t)))
    if aspect not in render.ASPECTS:
        aspect = "9:16"
    box = reframe.frame_box(source, t, aspect)
    return {"time": round(t, 2), "duration": round(duration, 2), "box": box}


@app.get("/api/clips/{cid}/subtitles.srt")
def clip_srt(cid: str) -> Response:
    """SRT для монтажа в своём редакторе: правленый текст уже внутри."""
    clip = db.get_clip(cid)
    if not clip:
        raise HTTPException(404, "Клип не найден")
    from . import subtitles

    data = pipeline.clip_timeline(
        clip, clip.get("settings") or {}, pipeline.scene_times_for_clip(clip))
    body = subtitles.to_srt(data["words"], data["base"], data["base"] + data["length"])
    if not body.strip():
        raise HTTPException(400, "В клипе нет субтитров")
    title = (clip.get("title") or "clip").replace("/", " ").replace('"', "").strip()[:60] or "clip"
    # кириллица в заголовке не влезает в latin-1 — отдаём имя по RFC 5987
    from urllib.parse import quote

    disposition = (f"attachment; filename=\"clip.srt\"; "
                   f"filename*=UTF-8''{quote(title + '.srt')}")
    return Response(content=body, media_type="application/x-subrip",
                    headers={"Content-Disposition": disposition})


@app.get("/api/ads")
def ads_list() -> Dict[str, Any]:
    return {"assets": ads.list_assets()}


@app.post("/api/ads")
async def ads_upload(file: UploadFile = File(...)) -> Dict[str, Any]:
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ads.IMAGE_SUFFIXES and suffix not in ads.VIDEO_SUFFIXES:
        raise HTTPException(400, "Нужен PNG, JPG, WEBP, GIF или видео MP4/WEBM/MOV/MKV")
    temp = DATA_DIR / f"ads_upload{suffix}"
    try:
        await _stream_upload(file, temp, ads.MAX_VIDEO_BYTES, "Файл больше 300 МБ")
        asset = ads.add_file(file.filename or f"asset{suffix}", temp)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        temp.unlink(missing_ok=True)
    return {"ok": True, "asset": asset}


@app.post("/api/ads/text")
def ads_add_text(body: AdTextIn) -> Dict[str, Any]:
    try:
        asset = ads.add_text(body.text, color=body.color, background=body.background,
                             font_size=body.font_size, name=body.name)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "asset": asset}


@app.patch("/api/ads/{asset_id}")
def ads_rename(asset_id: str, body: AdRenameIn) -> Dict[str, Any]:
    try:
        return {"ok": True, "asset": ads.rename(asset_id, body.name)}
    except KeyError:
        raise HTTPException(404, "Ассет не найден") from None


@app.delete("/api/ads/{asset_id}")
def ads_delete(asset_id: str) -> Dict[str, Any]:
    if not ads.delete(asset_id):
        raise HTTPException(404, "Ассет не найден")
    return {"ok": True}


@app.get("/api/ads/{asset_id}/file")
def ads_file(asset_id: str) -> FileResponse:
    path = ads.asset_path(asset_id)
    if path is None:
        raise HTTPException(404, "Ассет не найден")
    suffix = path.suffix.lower()
    media = ("video/mp4" if suffix in ads.VIDEO_SUFFIXES
             else "image/png" if suffix == ".png"
             else "image/gif" if suffix == ".gif"
             else "image/jpeg" if suffix in (".jpg", ".jpeg")
             else "image/webp")
    return FileResponse(path, media_type=media)


def _clip_ad_context(cid: str, events: Optional[List[Dict[str, Any]]] = None) -> tuple:
    clip = db.get_clip(cid)
    if not clip:
        raise HTTPException(404, "Клип не найден")
    settings = dict(clip.get("settings") or {})
    if events is not None:
        settings["ad_events"] = ads.normalize_events(events)
    info = pipeline.ad_timeline(clip, settings, pipeline.scene_times_for_clip(clip))
    return clip, settings, info


@app.get("/api/clips/{cid}/ad-timeline")
def clip_ad_timeline(cid: str, events: Optional[str] = None) -> Dict[str, Any]:
    from . import timeline

    override = None
    if events:
        try:
            parsed = json.loads(events)
            override = parsed if isinstance(parsed, list) else None
        except ValueError:
            override = None
    clip, settings, info = _clip_ad_context(cid, override)
    span = [(0.0, max(0.1, float(clip["end"]) - float(clip["start"])))]
    segments = info["segments"] or span
    events = []
    inserts_by_id = {str(item["event"].get("id")): item for item in info["inserts"]}
    for event in settings.get("ad_events") or []:
        if not isinstance(event, dict):
            continue
        try:
            local = max(0.0, float(event.get("start") or 0.0) - float(clip["start"]))
            length = max(0.2, float(event.get("duration") or 1.0))
        except (TypeError, ValueError):
            continue
        own = inserts_by_id.get(str(event.get("id"))) if event.get("kind") == "replace" else None
        if own is not None:
            start, end = timeline.insert_window(own)
            end = round(end, 3)
        else:
            start, end = timeline.event_window(
                local, local + length, segments=segments, speed=info["speed"],
                inserts=info["inserts"], duration=info["duration"])
        events.append({**event, "start_final": start, "end_final": end})
    promo = composition.promo_plan(clip, settings, {
        "speed": info["speed"],
        "length": info["length"],
        "segments": info["segments"],
    }, inserts=info["inserts"], duration=info["duration"])
    return {"base_length": info["length"], "duration": info["duration"],
            "speed": info["speed"],
            "inserts": [{**item["event"], "at": item["at"],
                         "final_start": item["final_start"],
                         "duration": item["duration"]}
                        for item in info["inserts"]],
            "events": events,
            "promo": promo}


@app.post("/api/clips/{cid}/ad-map")
def clip_ad_map(cid: str, body: AdMapIn) -> Dict[str, Any]:
    from . import timeline

    clip, _settings, info = _clip_ad_context(cid, body.events)
    span = [(0.0, max(0.1, float(clip["end"]) - float(clip["start"])))]
    segments = info["segments"] or span
    if body.direction == "to_final":
        local = max(0.0, float(body.time) - float(clip["start"]))
        base = timeline.remap_time(local, segments, info["speed"])
        value = timeline.inserted_time(base, info["inserts"], inclusive=True)
    else:
        base = timeline.unmap_inserted(float(body.time), info["inserts"])
        value = timeline.unmap_time(base, segments, info["speed"]) + float(clip["start"])
    return {"time": round(max(0.0, value), 3)}


ADHD_BG_DIR = ASSETS_DIR / "adhd_bg"
ADHD_BG_SUFFIXES = {".mp4", ".webm", ".mov", ".mkv", ".m4v"}
ADHD_BG_MAX_BYTES = 300 * 1024 * 1024
_ADHD_BG_CACHE: Dict[str, Any] = {}


def _adhd_bg_info(path: Path) -> Dict[str, Any]:
    """Длительность и размеры фона; кэш по mtime/size, чтобы не звать ffmpeg каждый раз."""
    try:
        stat = path.stat()
    except OSError:
        return {}
    key = (int(stat.st_mtime), stat.st_size)
    cached = _ADHD_BG_CACHE.get(str(path))
    if cached and cached.get("key") == key:
        return dict(cached["info"])
    from . import utils

    try:
        probed = utils.probe(path)
    except Exception:  # noqa: BLE001
        return {}
    info = {"duration": round(float(probed.get("duration") or 0), 2),
            "width": int(probed.get("width") or 0),
            "height": int(probed.get("height") or 0)}
    _ADHD_BG_CACHE[str(path)] = {"key": key, "info": info}
    return dict(info)


def _adhd_bg_files() -> List[Dict[str, Any]]:
    if not ADHD_BG_DIR.exists():
        return []
    out: List[Dict[str, Any]] = []
    for path in sorted(ADHD_BG_DIR.iterdir()):
        if path.is_file() and path.suffix.lower() in ADHD_BG_SUFFIXES:
            out.append({"name": path.name, "size": path.stat().st_size,
                        **_adhd_bg_info(path)})
    return out


@app.get("/api/adhd-bg")
def list_adhd_bg() -> Dict[str, Any]:
    return {"files": _adhd_bg_files()}


@app.get("/api/adhd-bg/file/{name}")
def adhd_bg_file(name: str) -> FileResponse:
    safe = Path(name).name
    if safe != name or not safe:
        raise HTTPException(400, "Некорректное имя фона")
    target = ADHD_BG_DIR / safe
    if target.suffix.lower() not in ADHD_BG_SUFFIXES or not target.exists():
        raise HTTPException(404, "Фон не найден")
    return FileResponse(target, media_type="video/mp4")


@app.get("/api/projects/{pid}/adhd-bg/file")
def project_adhd_bg_file(pid: str) -> FileResponse:
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    for path in (PROJECTS_DIR / pid).glob("adhd_bottom.*"):
        if path.is_file() and path.suffix.lower() in ADHD_BG_SUFFIXES:
            return FileResponse(path, media_type="video/mp4")
    raise HTTPException(404, "Нижнее видео не загружено")


@app.post("/api/adhd-bg")
async def upload_adhd_bg(file: UploadFile = File(...)) -> Dict[str, Any]:
    """Фоновые видео для split-screen: лежат в assets/adhd_bg."""
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ADHD_BG_SUFFIXES:
        raise HTTPException(400, "Нужен видеофайл: mp4, webm, mov, mkv")
    ADHD_BG_DIR.mkdir(parents=True, exist_ok=True)
    base = "".join(ch for ch in Path(file.filename or "bg").stem if ch.isalnum() or ch in "-_ ")[:48].strip()
    if not base:
        base = "bg"
    target = ADHD_BG_DIR / f"{base}{suffix}"
    counter = 1
    while target.exists():
        target = ADHD_BG_DIR / f"{base}_{counter}{suffix}"
        counter += 1
    await _stream_upload(file, target, ADHD_BG_MAX_BYTES, "Файл больше 300 МБ")
    return {"ok": True, "name": target.name, "size": target.stat().st_size}


@app.post("/api/projects/{pid}/adhd-bg")
async def upload_project_adhd_bg(pid: str, file: UploadFile = File(...)) -> Dict[str, Any]:
    """Своё нижнее видео для проекта: лежит рядом с проектом, не в общей библиотеке."""
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ADHD_BG_SUFFIXES:
        raise HTTPException(400, "Нужен видеофайл: mp4, webm, mov, mkv")
    workdir = PROJECTS_DIR / pid
    workdir.mkdir(parents=True, exist_ok=True)
    for old in workdir.glob("adhd_bottom.*"):
        old.unlink(missing_ok=True)
    target = workdir / f"adhd_bottom{suffix}"
    await _stream_upload(file, target, ADHD_BG_MAX_BYTES, "Файл больше 300 МБ")
    options = pipeline.normalize_options({
        **(project.get("options") or {}),
        "layout": "adhd",
        "adhd_bg": f"local:{target.name}",
    })
    db.update_project(pid, options=options)
    return {"ok": True, "name": target.name, "size": target.stat().st_size,
            **_adhd_bg_info(target)}


@app.delete("/api/projects/{pid}/adhd-bg")
def delete_project_adhd_bg(pid: str) -> Dict[str, Any]:
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    workdir = PROJECTS_DIR / pid
    for old in workdir.glob("adhd_bottom.*"):
        old.unlink(missing_ok=True)
    options = pipeline.normalize_options({
        **(project.get("options") or {}), "adhd_bg": ""})
    db.update_project(pid, options=options)
    return {"ok": True}


@app.delete("/api/adhd-bg/{name}")
def delete_adhd_bg(name: str) -> Dict[str, Any]:
    safe = Path(name).name
    if safe != name or not safe:
        raise HTTPException(400, "Некорректное имя фона")
    target = ADHD_BG_DIR / safe
    if target.suffix.lower() not in ADHD_BG_SUFFIXES or not target.exists():
        raise HTTPException(404, "Фон не найден")
    target.unlink(missing_ok=True)
    return {"ok": True}


MUSIC_SUFFIXES = {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".flac", ".opus"}


@app.post("/api/projects/{pid}/music")
async def upload_music(pid: str, file: UploadFile = File(...)) -> Dict[str, Any]:
    """Фоновая музыка: тихо подмешивается к оригинальной дорожке."""
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in MUSIC_SUFFIXES:
        raise HTTPException(400, "Нужен аудиофайл: mp3, m4a, wav, ogg, flac")
    workdir = PROJECTS_DIR / pid
    workdir.mkdir(parents=True, exist_ok=True)
    for old in MUSIC_SUFFIXES:
        (workdir / f"music{old}").unlink(missing_ok=True)
    target = workdir / f"music{suffix}"
    await _stream_upload(file, target, 60 * 1024 * 1024, "Файл больше 60 МБ")
    db.merge_meta(pid, {"music": True})
    return {"ok": True, "size": target.stat().st_size}


@app.delete("/api/projects/{pid}/music")
def delete_music(pid: str) -> Dict[str, Any]:
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    for old in MUSIC_SUFFIXES:
        (PROJECTS_DIR / pid / f"music{old}").unlink(missing_ok=True)
    db.merge_meta(pid, {"music": False})
    return {"ok": True}


DUB_SUFFIXES = set(pipeline.DUB_SUFFIXES)


def _clear_dub(pid: str, workdir: Path, drop_options: bool = False) -> None:
    """Убирает файл дубляжа и кэш его субтитров, чтобы не осталось чужих дорожек."""
    for suffix in DUB_SUFFIXES:
        (workdir / f"dub{suffix}").unlink(missing_ok=True)
    for cached in workdir.glob("dub_subs_*.srt"):
        cached.unlink(missing_ok=True)
    db.merge_meta(pid, {"dub": None})
    if drop_options:
        project = db.get_project(pid)
        options = (project or {}).get("options") or {}
        if options.get("external_audio"):
            db.update_project(pid, options=pipeline.normalize_options(
                {**options, "external_audio": False}))


@app.post("/api/projects/{pid}/dub")
async def upload_dub(pid: str, file: UploadFile = File(...)) -> Dict[str, Any]:
    """Внешняя звуковая дорожка (дубляж): заменяет звук исходного видео."""
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in DUB_SUFFIXES:
        raise HTTPException(400, "Нужен аудиофайл (mka, aac, mp3, flac…) или контейнер (mkv, mp4)")
    workdir = PROJECTS_DIR / pid
    workdir.mkdir(parents=True, exist_ok=True)
    target = workdir / f"dub{suffix}"
    part = workdir / f"dub{suffix}.part"
    written = 0
    try:
        with open(part, "wb") as fh:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if MAX_UPLOAD_BYTES and written > MAX_UPLOAD_BYTES:
                    size_hint = (f"{MAX_UPLOAD_BYTES / 1024 ** 3:.1f} ГБ"
                                 if MAX_UPLOAD_BYTES >= 1024 ** 3
                                 else f"{MAX_UPLOAD_BYTES / 1024 ** 2:.0f} МБ")
                    raise HTTPException(413, f"Файл больше {size_hint} — поднимите FRAMESHOT_MAX_UPLOAD_GB")
                fh.write(chunk)
        # Проверяем временный файл: старый дубляж остаётся, пока новый не прошёл
        # проверку. Иначе сбойная загрузка оставляет проект без звука.
        from . import utils

        info: Dict[str, Any] = {}
        try:
            info = utils.probe_audio(part)
        except Exception:  # noqa: BLE001
            info = {}
        if not info.get("has_audio") or float(info.get("duration") or 0) < 1:
            raise HTTPException(400, "В файле нет звуковой дорожки — проверьте содержимое")
        os.replace(part, target)
        for old in DUB_SUFFIXES:
            path = workdir / f"dub{old}"
            if path != target:
                path.unlink(missing_ok=True)
        for cached in workdir.glob("dub_subs_*.srt"):
            cached.unlink(missing_ok=True)
    except HTTPException:
        part.unlink(missing_ok=True)
        raise
    except Exception:
        part.unlink(missing_ok=True)
        raise
    meta = {
        "name": file.filename or target.name,
        "duration": round(float(info.get("duration") or 0), 2),
        "has_video": bool(info.get("has_video")),
        "audio_tracks": info.get("audio_streams") or [],
        "sample_rate": int(info.get("sample_rate") or 48000),
    }
    db.merge_meta(pid, {"dub": meta})
    options = pipeline.normalize_options(
        {**(project.get("options") or {}), "external_audio": True})
    db.update_project(pid, options=options)
    return {"ok": True, "dub": meta, "project": db.get_project(pid) or project}


@app.delete("/api/projects/{pid}/dub")
def delete_dub(pid: str) -> Dict[str, Any]:
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    _clear_dub(pid, PROJECTS_DIR / pid, drop_options=True)
    return {"ok": True}


def _remove_clip_files(clip: Dict[str, Any]) -> None:
    pid = clip["project_id"]
    cid = clip["id"]
    for fp in (
        clip.get("path"),
        clip.get("thumb"),
        PROJECTS_DIR / pid / "previews" / f"{cid}.mp4",
        PROJECTS_DIR / pid / "ass" / f"{cid}.ass",
    ):
        if fp:
            try:
                Path(fp).unlink(missing_ok=True)
            except Exception:  # noqa: BLE001
                pass
    exports_dir = PROJECTS_DIR / pid / "exports"
    if exports_dir.is_dir():
        for exp in exports_dir.glob(f"{cid}_*"):
            try:
                exp.unlink(missing_ok=True)
            except Exception:  # noqa: BLE001
                pass


@app.get("/api/clips/{cid}/download")
def clip_download(cid: str, format: str = "mp4", loop: bool = False,
                  mute: bool = False) -> FileResponse:
    """Скачать клип в выбранном формате (mp4/webm/gif), опционально петлёй или без звука."""
    clip = db.get_clip(cid)
    if not clip or not clip.get("path"):
        raise HTTPException(404, "Клип не найден")
    path = Path(clip["path"])
    if not path.exists():
        raise HTTPException(404, "Файл клипа не найден на диске")
    fmt = str(format or "mp4").strip().lower()
    if fmt not in ("mp4", "webm", "gif"):
        raise HTTPException(400, "Поддерживаются только mp4, webm и gif")

    from . import render, utils

    project = db.get_project(clip["project_id"]) or {}
    order = ((project.get("options") or {}).get("export_order") or "chrono")
    ready = [c for c in db.list_clips(clip["project_id"]) if c["status"] == "ready"]
    base_name = next((name for c, name in utils.named_exports(ready, order) if c["id"] == cid), None)
    stem = Path(base_name).stem if base_name else utils.safe_filename(clip.get("title") or "clip")
    name = f"{stem}.{fmt}"

    if fmt == "mp4" and not loop and not mute:
        return FileResponse(path, media_type="video/mp4", filename=name)

    exports_dir = PROJECTS_DIR / clip["project_id"] / "exports"
    dest = exports_dir / f"{cid}_{fmt}_{int(bool(loop))}_{int(bool(mute))}.{fmt}"
    if not dest.exists() or dest.stat().st_mtime < path.stat().st_mtime:
        try:
            render.export_clip(path, dest, fmt=fmt,
                               loop_crossfade=0.35 if loop else 0.0,
                               mute=bool(mute))
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(500, f"Ошибка конвертации: {str(exc)[:200]}") from exc
    mime = {"mp4": "video/mp4", "webm": "video/webm", "gif": "image/gif"}[fmt]
    return FileResponse(dest, media_type=mime, filename=name)


@app.delete("/api/clips/{cid}")
def clip_delete(cid: str) -> Dict[str, Any]:
    clip = db.delete_clip(cid)
    if not clip:
        raise HTTPException(404, "Клип не найден")
    _remove_clip_files(clip)
    return {"ok": True, "id": cid}


@app.post("/api/projects/{pid}/highlight/rebuild")
async def highlight_rebuild(pid: str, body: HighlightRebuildIn) -> Dict[str, Any]:
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    if body.edits:
        edit_map = {str(e.get("id") or ""): e for e in body.edits if e.get("id")}
        for clip in db.list_clips(pid):
            ed = edit_map.get(clip["id"])
            if not ed:
                continue
            settings = dict(clip.get("settings") or {})
            if "included" in ed:
                settings["included"] = bool(ed["included"])
            new_start = float(ed.get("start", clip["start"]))
            new_end = float(ed.get("end", clip["end"]))
            new_start = max(0.0, new_start)
            new_end = max(new_start + 0.5, new_end)
            if abs(new_start - float(clip["start"])) > 0.05 or abs(new_end - float(clip["end"])) > 0.05:
                pipeline.invalidate_highlight_part(pid, clip["id"])
            db.update_clip(clip["id"], start=round(new_start, 3), end=round(new_end, 3), settings=settings)
    elif body.included_ids is not None:
        wanted = set(body.included_ids)
        for clip in db.list_clips(pid):
            settings = dict(clip.get("settings") or {})
            settings["included"] = clip["id"] in wanted
            db.update_clip(clip["id"], settings=settings)
    if body.crossfade is not None:
        opts = dict(project.get("options") or {})
        opts["highlight_crossfade"] = max(0.0, min(1.0, float(body.crossfade)))
        db.update_project(pid, options=opts)
    try:
        hl_meta = await run_in_threadpool(pipeline.rebuild_highlight, pid)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, str(exc)) from exc
    import time
    return {
        "ok": True,
        "highlight": hl_meta,
        "highlight_url": f"/media/{pid}/highlight.mp4?v={int(time.time())}",
    }


@app.get("/api/projects/{pid}/highlight/chapters")
def highlight_chapters_api(pid: str) -> Dict[str, Any]:
    try:
        return pipeline.highlight_chapters(pid)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(404, str(exc)) from exc


@app.get("/api/projects/{pid}/highlight/edl")
def highlight_edl_api(pid: str):
    from fastapi.responses import Response
    try:
        edl_text = pipeline.highlight_edl(pid)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(404, str(exc)) from exc
    return Response(
        content=edl_text,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="highlight_{pid}.edl"'},
    )


@app.post("/api/projects/{pid}/highlight/extract-clip")
async def highlight_extract_clip(pid: str, body: HighlightClipIn) -> Dict[str, Any]:
    try:
        clip = await run_in_threadpool(pipeline.extract_highlight_clip, pid, body.clip_id)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "clip": clip, "url": f"/media/{pid}/clips/{Path(clip['path']).name}" if clip.get("path") else ""}


@app.post("/api/projects/{pid}/highlight/add-scene")
def highlight_add_scene(pid: str, body: HighlightAddSceneIn) -> Dict[str, Any]:
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    start = max(0.0, float(body.start))
    end = max(start + 1.0, float(body.end))
    existing = db.list_clips(pid)
    title = (body.title or "").strip() or f"Сцена {len(existing) + 1}"
    clip = db.add_clip(
        pid, len(existing), start, end, 0.85, title, title, "", [],
        {"included": True, "why": (body.why or "").strip() or "Добавлено из поиска по тексту"},
    )
    db.update_clip(clip["id"], status="done")
    return {"ok": True, "clip": db.get_clip(clip["id"]) or clip}


@app.get("/api/projects/{pid}/transcript")
def project_transcript_search(pid: str, q: str = "") -> Dict[str, Any]:
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    tfile = PROJECTS_DIR / pid / "transcript.json"
    if not tfile.exists():
        return {"segments": [], "total": 0}
    try:
        data = json.loads(tfile.read_text(encoding="utf-8"))
        segs = data.get("segments") or []
    except Exception:
        return {"segments": [], "total": 0}
    query = q.strip().lower()
    matches = []
    for seg in segs:
        text = str(seg.get("text") or "").strip()
        if not text:
            continue
        if not query or query in text.lower():
            matches.append({
                "start": round(float(seg.get("start") or 0), 2),
                "end": round(float(seg.get("end") or 0), 2),
                "text": text,
            })
            if len(matches) >= 60:
                break
    return {"segments": matches, "total": len(segs)}


@app.post("/api/projects/{pid}/generate-copy")
async def project_generate_copy(pid: str) -> Dict[str, Any]:
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    clips = [c for c in db.list_clips(pid) if (c.get("settings") or {}).get("included", True)]
    from . import semantic
    res = await run_in_threadpool(semantic.generate_promo_copy, clips, project.get("options") or {})
    if not res.get("ok"):
        raise HTTPException(400, res.get("message") or "Не удалось сгенерировать описание")
    return res


@app.post("/api/projects/{pid}/clips/batch-rerender")
def clips_batch_rerender(pid: str, body: BatchClipRerenderIn) -> Dict[str, Any]:
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    ids = [str(cid) for cid in (body.clip_ids or []) if str(cid)]
    if not ids:
        raise HTTPException(400, "Выберите хотя бы один клип")
    payload = _clean_clip_edit(body.patch)
    if not payload:
        raise HTTPException(400, "Не указаны параметры для обновления")
    by_id = {c["id"]: c for c in db.list_clips(pid)}
    queued = 0
    skipped = 0
    for cid in ids:
        clip = by_id.get(cid)
        if not clip:
            continue
        if (clip.get("settings") or {}).get("segments"):
            skipped += 1
            continue
        jobs.submit_rerender(cid, dict(payload))
        queued += 1
    if queued == 0 and skipped == 0:
        raise HTTPException(404, "Выбранные клипы не найдены в проекте")
    return {"ok": True, "queued": queued, "skipped": skipped}


@app.post("/api/projects/{pid}/clips/batch-delete")
def clips_batch_delete(pid: str, body: BatchClipDeleteIn) -> Dict[str, Any]:
    if not db.get_project(pid):
        raise HTTPException(404, "Проект не найден")
    ids = [str(cid) for cid in (body.clip_ids or []) if str(cid)]
    if not ids:
        raise HTTPException(400, "Выберите хотя бы один клип")
    by_id = {c["id"]: c for c in db.list_clips(pid)}
    deleted: List[str] = []
    for cid in ids:
        if cid not in by_id:
            continue
        removed = db.delete_clip(cid)
        if removed:
            _remove_clip_files(removed)
            deleted.append(cid)
    return {"ok": True, "deleted": deleted}


@app.get("/api/clips/{cid}/subtitles.ass")
def clip_ass(cid: str) -> FileResponse:
    """Тот же ASS, что вжигается в видео — для монтажа в своём редакторе."""
    clip = db.get_clip(cid)
    if not clip:
        raise HTTPException(404, "Клип не найден")
    path = PROJECTS_DIR / clip["project_id"] / "ass" / f"{clip['id']}.ass"
    if not path.exists():
        raise HTTPException(404, "Субтитры для этого клипа ещё не собраны")
    title = (clip.get("title") or "clip").replace("/", " ").strip()[:60] or "clip"
    from urllib.parse import quote

    disposition = (f"attachment; filename=\"clip.ass\"; "
                   f"filename*=UTF-8''{quote(title + '.ass')}")
    return FileResponse(path, media_type="text/x-ssa",
                        headers={"Content-Disposition": disposition})


@app.post("/api/clips/{cid}/rerender")
def clip_rerender(cid: str, body: ClipEdit) -> Dict[str, Any]:
    clip = db.get_clip(cid)
    if not clip:
        raise HTTPException(404, "Клип не найден")
    project = db.get_project(clip["project_id"])
    if project and not project.get("source"):
        # клип из прямого эфира: режем из записанных сегментов
        if not (PROJECTS_DIR / project["id"] / "segments" / "times.jsonl").exists():
            raise HTTPException(400, "Запись эфира не найдена — перерендер невозможен")
        recorded = float((project.get("meta") or {}).get("live_duration") or 0)
        if body.end and recorded and body.end > recorded + 0.5:
            raise HTTPException(400, "Конец клипа выходит за пределы записанной части эфира")
    payload = _clean_clip_edit(body)
    start = float(payload.get("start", clip["start"]))
    end = float(payload.get("end", clip["end"]))
    if end <= start:
        raise HTTPException(400, "Конец клипа должен быть позже начала")
    if project and project.get("source"):
        limit = float(project.get("duration") or 0)
        if limit and end > limit + 0.5:
            raise HTTPException(400, "Конец клипа выходит за пределы видео")
    jobs.submit_rerender(cid, payload)
    return {"ok": True, "clip": db.get_clip(cid)}


@app.get("/api/projects/{pid}/zip")
def project_zip(pid: str) -> FileResponse:
    project = db.get_project(pid)
    if not project:
        raise HTTPException(404, "Проект не найден")
    dest = PROJECTS_DIR / pid / f"frameshot_{pid}.zip"
    try:
        pipeline.export_zip(pid, dest)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, str(exc)) from exc
    return FileResponse(dest, filename="frameshot_clips.zip", media_type="application/zip")


_TIKTOK_LOGIN_LOCK = threading.Lock()
_TIKTOK_LOGIN_STATE: Dict[str, Any] = {"running": False, "last": None}


def _tiktok_payload() -> Dict[str, Any]:
    acc = tiktok.ensure_account()
    summary = tiktok.queue_summary(acc["id"])
    jobs_list = db.list_publish_jobs(acc["id"])
    with _TIKTOK_LOGIN_LOCK:
        login_running = bool(_TIKTOK_LOGIN_STATE["running"])
        last_login = _TIKTOK_LOGIN_STATE["last"]
    return {
        "account": acc,
        "summary": summary,
        "jobs": jobs_list,
        "worker_running": tiktok.is_worker_running(acc["id"]),
        "worker_status": tiktok.worker_status(acc["id"]),
        "login_running": login_running,
        "last_login": last_login,
    }


@app.get("/api/tiktok")
def api_tiktok_state() -> Dict[str, Any]:
    return _tiktok_payload()


@app.post("/api/tiktok/settings")
def api_tiktok_settings(body: TikTokSettingsIn) -> Dict[str, Any]:
    acc = tiktok.ensure_account()
    merged = {**acc["settings"], **body.model_dump(exclude_none=True)}
    normalized = tiktok.normalize_settings(merged)
    db.update_publish_account(acc["id"], settings=normalized)
    return {"ok": True, **_tiktok_payload()}


@app.post("/api/tiktok/reschedule")
def api_tiktok_reschedule() -> Dict[str, Any]:
    rescheduled = tiktok.reschedule_queued_jobs()
    return {"ok": True, "rescheduled": rescheduled, **_tiktok_payload()}


@app.post("/api/tiktok/login")
async def api_tiktok_login(body: TikTokLoginIn) -> Dict[str, Any]:
    acc = tiktok.ensure_account()
    raw_cookies = (body.cookies_json or "").strip() or None
    if raw_cookies:
        try:
            res = await run_in_threadpool(
                tiktok.open_login_or_probe,
                acc["id"],
                cookies_raw=raw_cookies,
                timeout_sec=max(10, min(60, int(body.timeout_sec))),
            )
            return {"ok": bool(res.get("ok")), "result": res, **_tiktok_payload()}
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(400, str(exc)) from exc

    with _TIKTOK_LOGIN_LOCK:
        if _TIKTOK_LOGIN_STATE["running"]:
            return {"ok": True, "started": False, "message": "Окно Chrome уже открыто", **_tiktok_payload()}
        _TIKTOK_LOGIN_STATE["running"] = True
        _TIKTOK_LOGIN_STATE["last"] = None

    def _run_login() -> None:
        try:
            res = tiktok.open_login_or_probe(acc["id"], timeout_sec=max(30, min(300, int(body.timeout_sec))))
        except Exception as exc:  # noqa: BLE001
            res = {"ok": False, "status": "error", "message": str(exc)}
        with _TIKTOK_LOGIN_LOCK:
            _TIKTOK_LOGIN_STATE["running"] = False
            _TIKTOK_LOGIN_STATE["last"] = res

    threading.Thread(target=_run_login, name="tiktok-login", daemon=True).start()
    return {"ok": True, "started": True, **_tiktok_payload()}


@app.post("/api/tiktok/enqueue")
def api_tiktok_enqueue(body: TikTokEnqueueIn) -> Dict[str, Any]:
    try:
        res = tiktok.enqueue_project_clips(
            body.project_id,
            clip_ids=body.clip_ids,
            series_tag=body.series_tag,
            start_part=body.start_part,
            mode=body.mode,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, **res, **_tiktok_payload()}


@app.patch("/api/tiktok/jobs/{job_id}")
def api_tiktok_patch_job(job_id: str, body: TikTokJobPatchIn) -> Dict[str, Any]:
    job = db.get_publish_job(job_id)
    if not job:
        raise HTTPException(404, "Задача публикации не найдена")
    patch = body.model_dump(exclude_none=True)
    if "mode" in patch and patch["mode"] not in tiktok.VALID_MODES:
        raise HTTPException(400, "Недопустимый режим публикации")
    if "caption" in patch:
        patch["caption"] = str(patch["caption"])[:tiktok.TIKTOK_CAPTION_MAX_CHARS]
    if "scheduled_at" in patch and job.get("status") != "uploaded":
        chosen_mode = patch.get("mode", job.get("mode"))
        if chosen_mode == "publish":
            patch["status"] = "queued"
        else:
            patch["status"] = (
                "queued"
                if tiktok.is_within_schedule_window(float(patch["scheduled_at"]))
                else "waiting_window"
            )
        patch["error"] = None
    db.update_publish_job(job_id, **patch)
    return {"ok": True, "job": db.get_publish_job(job_id), **_tiktok_payload()}


@app.delete("/api/tiktok/jobs/{job_id}")
def api_tiktok_delete_job(job_id: str) -> Dict[str, Any]:
    if not db.delete_publish_job(job_id):
        raise HTTPException(404, "Задача публикации не найдена")
    return {"ok": True, **_tiktok_payload()}


@app.post("/api/tiktok/run")
def api_tiktok_run(body: Optional[TikTokRunIn] = None) -> Dict[str, Any]:
    limit = body.limit if body else 20
    started = tiktok.start_queue_worker(limit=limit)
    return {"ok": True, "started": started, **_tiktok_payload()}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


custom_fonts.CUSTOM_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/fonts", StaticFiles(directory=str(ASSETS_DIR / "fonts")), name="fonts")
app.mount("/userfonts", StaticFiles(directory=str(custom_fonts.CUSTOM_DIR)), name="userfonts")
app.mount("/media", StaticFiles(directory=str(PROJECTS_DIR)), name="media")
app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")
