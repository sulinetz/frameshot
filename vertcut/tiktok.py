"""Автопубликация и планировщик очереди TikTok Studio."""
from __future__ import annotations

import datetime as _dt
import json
import random
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from . import db
from .config import DATA_DIR, PROJECTS_DIR

DEFAULT_ACCOUNT_ID = "tiktok-main"
UPLOAD_URL = "https://www.tiktok.com/tiktokstudio/upload?from=creator_center&tab=video"

# Ограничения TikTok Studio (web): от +15 минут до 10 дней вперёд, до 4000 символов подписи.
TIKTOK_MAX_SCHEDULE_DAYS = 10
TIKTOK_WINDOW_MARGIN_SEC = 3600  # 1 час запаса до границы 10 суток
TIKTOK_MIN_LEAD_MIN = 20
TIKTOK_CAPTION_MAX_CHARS = 4000

VALID_MODES = ("schedule", "publish")
VALID_PART_STYLES = ("underscore", "part", "none")

DEFAULT_SETTINGS: Dict[str, Any] = {
    "times": ["14:00", "19:00"],
    "jitter_min": 12,
    "min_lead_min": 25,
    "mode": "schedule",
    "template": "{title}\n\n{tags}",
    "fixed_tags": "#рек #нарезки #клипы",
    "include_series_part": True,
    "series_part_style": "underscore",
    "max_tags": 8,
    "delay_sec": 45,
    "browser_minimized": False,
    "job_timeout_min": 8,
}

_WORKER_LOCK = threading.Lock()
_ACTIVE_ACCOUNTS: set[str] = set()
_WORKER_MESSAGES: Dict[str, str] = {}


def default_profile_dir() -> Path:
    path = (DATA_DIR / "tiktok_profile").resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def _parse_hhmm(raw: str) -> Optional[Tuple[int, int]]:
    m = re.fullmatch(r"\s*(\d{1,2})\s*[:.]\s*(\d{1,2})\s*", str(raw or ""))
    if not m:
        return None
    hh, mm = int(m.group(1)), int(m.group(2))
    if 0 <= hh <= 23 and 0 <= mm <= 59:
        return hh, mm
    return None


def normalize_times(raw: Any) -> List[str]:
    items = re.split(r"[,;\s]+", raw) if isinstance(raw, str) else list(raw or [])
    parsed: List[Tuple[int, int]] = []
    seen: set[Tuple[int, int]] = set()
    for item in items:
        hm = _parse_hhmm(str(item))
        if hm and hm not in seen:
            seen.add(hm)
            parsed.append(hm)
    parsed.sort()
    return [f"{h:02d}:{m:02d}" for h, m in parsed] or list(DEFAULT_SETTINGS["times"])


def _clamp_int(val: Any, default: int, low: int, high: int) -> int:
    try:
        return max(low, min(high, int(val)))
    except (TypeError, ValueError):
        return default


def normalize_settings(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    src = dict(raw or {})
    mode = str(src.get("mode") or DEFAULT_SETTINGS["mode"]).strip().lower()
    if mode not in VALID_MODES:
        mode = DEFAULT_SETTINGS["mode"]
    part_style = str(src.get("series_part_style") or DEFAULT_SETTINGS["series_part_style"]).strip().lower()
    if part_style not in VALID_PART_STYLES:
        part_style = DEFAULT_SETTINGS["series_part_style"]
    template = str(src.get("template") if src.get("template") is not None else DEFAULT_SETTINGS["template"])
    if not template.strip():
        template = DEFAULT_SETTINGS["template"]
    return {
        "times": normalize_times(src.get("times")),
        "jitter_min": _clamp_int(src.get("jitter_min"), DEFAULT_SETTINGS["jitter_min"], 0, 60),
        "min_lead_min": _clamp_int(src.get("min_lead_min"), DEFAULT_SETTINGS["min_lead_min"], 15, 240),
        "mode": mode,
        "template": template[:500],
        "fixed_tags": str(src.get("fixed_tags") if src.get("fixed_tags") is not None else DEFAULT_SETTINGS["fixed_tags"])[:400],
        "include_series_part": bool(
            DEFAULT_SETTINGS["include_series_part"]
            if src.get("include_series_part") is None
            else src.get("include_series_part")
        ),
        "series_part_style": part_style,
        "max_tags": _clamp_int(src.get("max_tags"), DEFAULT_SETTINGS["max_tags"], 1, 20),
        "delay_sec": _clamp_int(src.get("delay_sec"), DEFAULT_SETTINGS["delay_sec"], 5, 600),
        "browser_minimized": bool(
            DEFAULT_SETTINGS["browser_minimized"]
            if src.get("browser_minimized") is None
            else src.get("browser_minimized")
        ),
        "job_timeout_min": _clamp_int(src.get("job_timeout_min"), DEFAULT_SETTINGS["job_timeout_min"], 2, 60),
    }


def ensure_account(account_id: str = DEFAULT_ACCOUNT_ID) -> Dict[str, Any]:
    acc = db.ensure_publish_account(
        account_id,
        platform="tiktok",
        label="Основной TikTok",
        profile_dir=str(default_profile_dir()),
        default_settings=DEFAULT_SETTINGS,
    )
    acc["settings"] = normalize_settings(acc.get("settings"))
    return acc


def clean_tag(raw: str) -> str:
    """Преобразует строку в чистый хештег без пробелов и лишних символов."""
    text = str(raw or "").strip().lstrip("#")
    text = re.sub(r"\s+", "_", text)
    text = re.sub(r"[^\wа-яА-ЯёЁ]", "", text, flags=re.UNICODE)
    text = text.strip("_")
    return f"#{text}" if text else ""


def extract_series_tag(text: str) -> str:
    """Извлекает код серии из названия файла/проекта (например `S01E02` -> `s1se2`)."""
    raw = str(text or "").strip()
    if not raw:
        return ""
    m = re.search(r"(?<![a-zA-Z0-9])s0*(\d{1,3})\s*(?:se|e|ep)0*(\d{1,4})(?![a-zA-Z0-9])", raw, re.IGNORECASE)
    if m:
        return f"s{int(m.group(1))}se{int(m.group(2))}"
    m = re.search(r"(?<![a-zA-Z0-9])(\d{1,2})\s*[xх]\s*0*(\d{1,4})(?![a-zA-Z0-9])", raw, re.IGNORECASE)
    if m:
        return f"s{int(m.group(1))}se{int(m.group(2))}"
    m = re.search(r"(\d{1,2})\s*сезон\D{0,6}(\d{1,4})\s*сери", raw, re.IGNORECASE)
    if not m:
        m = re.search(r"сезон\s*(\d{1,2})\D{0,6}сери[яи]\s*(\d{1,4})", raw, re.IGNORECASE)
    if m:
        return f"s{int(m.group(1))}se{int(m.group(2))}"
    m = re.search(r"(?:серия|ep|episode)\s*#?\s*0*(\d{1,4})", raw, re.IGNORECASE)
    if m:
        return f"se{int(m.group(1))}"
    return ""


def build_tags(
    *,
    series_tag: str = "",
    part_num: int = 1,
    main_tag: str = "",
    fixed_tags: str = "",
    include_series_part: bool = True,
    series_part_style: str = "underscore",
    max_tags: int = 8,
) -> List[str]:
    """Собирает список уникальных хештегов с серией, номером части, тегом клипа и постоянными тегами."""
    candidates: List[str] = []
    series_clean = clean_tag(series_tag)
    if series_clean:
        candidates.append(series_clean)
        if include_series_part and part_num >= 1:
            if series_part_style == "underscore":
                candidates.append(f"{series_clean}_{int(part_num)}")
            elif series_part_style == "part":
                candidates.append(f"#ч{int(part_num)}")
    elif include_series_part and part_num >= 1 and series_part_style == "part":
        candidates.append(f"#ч{int(part_num)}")

    if main_tag:
        candidates.append(clean_tag(main_tag))

    for token in re.split(r"[,;\s]+", str(fixed_tags or "")):
        tag = clean_tag(token)
        if tag:
            candidates.append(tag)

    out: List[str] = []
    seen: set[str] = set()
    for tag in candidates:
        if not tag:
            continue
        key = tag.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(tag)
        if len(out) >= max_tags:
            break
    return out


def build_caption(
    *,
    title: str = "",
    hook: str = "",
    series_tag: str = "",
    part_num: int = 1,
    main_tag: str = "",
    settings: Optional[Dict[str, Any]] = None,
) -> str:
    """Формирует финальное описание клипа для TikTok по шаблону настроек."""
    cfg = normalize_settings(settings)
    tags_list = build_tags(
        series_tag=series_tag,
        part_num=part_num,
        main_tag=main_tag,
        fixed_tags=cfg["fixed_tags"],
        include_series_part=cfg["include_series_part"],
        series_part_style=cfg["series_part_style"],
        max_tags=cfg["max_tags"],
    )
    tags_str = " ".join(tags_list)
    series_clean = clean_tag(series_tag)
    part_str = f"ч.{int(part_num)}" if part_num >= 1 else ""
    safe_title = str(title or hook or "").strip()
    safe_hook = str(hook or title or "").strip()

    try:
        rendered = cfg["template"].format(
            title=safe_title,
            hook=safe_hook,
            series=series_clean,
            part=part_str,
            tag=clean_tag(main_tag),
            tags=tags_str,
        )
    except (KeyError, ValueError, IndexError):
        rendered = f"{safe_title}\n\n{tags_str}".strip()

    rendered = re.sub(r"\n{3,}", "\n\n", rendered).strip()
    return rendered[:TIKTOK_CAPTION_MAX_CHARS]


def is_within_schedule_window(scheduled_at: float, now_ts: Optional[float] = None) -> bool:
    """Проверяет, попадает ли слот в разрешённое окно TikTok Studio (до ~10 дней вперёд)."""
    now = time.time() if now_ts is None else float(now_ts)
    max_ts = now + TIKTOK_MAX_SCHEDULE_DAYS * 86400 - TIKTOK_WINDOW_MARGIN_SEC
    return scheduled_at <= max_ts


def _slot_occupied(candidate_ts: float, occupied: Sequence[float], min_gap_sec: float = 1800.0) -> bool:
    return any(abs(candidate_ts - existing) < min_gap_sec for existing in occupied)


def plan_slots(
    count: int,
    settings: Optional[Dict[str, Any]],
    occupied_slots: Iterable[float],
    *,
    now_ts: Optional[float] = None,
    deterministic: bool = False,
) -> List[float]:
    """Подбирает `count` свободных слотов расписания вперёд от текущего времени."""
    if count <= 0:
        return []
    cfg = normalize_settings(settings)
    now = time.time() if now_ts is None else float(now_ts)
    min_lead_sec = max(15, int(cfg["min_lead_min"])) * 60
    earliest = now + min_lead_sec
    times_hm = [_parse_hhmm(t) for t in cfg["times"]]
    times_hm = [hm for hm in times_hm if hm is not None] or [(14, 0), (19, 0)]

    occupied = list(occupied_slots)
    jitter = int(cfg["jitter_min"])
    rng = random.Random(int(now) + len(occupied)) if deterministic else random.Random()

    start_date = _dt.datetime.fromtimestamp(earliest).date()
    chosen: List[float] = []
    day_offset = 0
    # Максимум 365 дней поиска слотов — защищает от бесконечного цикла.
    while len(chosen) < count and day_offset < 365:
        cur_date = start_date + _dt.timedelta(days=day_offset)
        for hh, mm in times_hm:
            base_dt = _dt.datetime(cur_date.year, cur_date.month, cur_date.day, hh, mm)
            base_ts = base_dt.timestamp()
            if base_ts < earliest:
                continue
            if _slot_occupied(base_ts, occupied):
                continue
            shift_sec = rng.randint(-jitter, jitter) * 60 if jitter > 0 else 0
            # TikTok Studio даёт выбирать минуты с шагом 5 мин (00, 05, ..., 55).
            final_ts = int(round((base_ts + shift_sec) / 300) * 300)
            while final_ts < earliest:
                final_ts += 300
            chosen.append(final_ts)
            occupied.append(final_ts)
            if len(chosen) >= count:
                break
        day_offset += 1
    return chosen


def refresh_window_statuses(account_id: str = DEFAULT_ACCOUNT_ID, now_ts: Optional[float] = None) -> List[Dict[str, Any]]:
    """Переводит `waiting_window` в `queued`, как только дата входит в 10-дневное окно TikTok."""
    now = time.time() if now_ts is None else float(now_ts)
    jobs = db.list_publish_jobs(account_id)
    for job in jobs:
        if job.get("mode") != "schedule":
            continue
        if job.get("status") == "waiting_window" and is_within_schedule_window(float(job["scheduled_at"]), now):
            db.update_publish_job(job["id"], status="queued")
        elif job.get("status") == "queued" and not is_within_schedule_window(float(job["scheduled_at"]), now):
            db.update_publish_job(job["id"], status="waiting_window")
    return db.list_publish_jobs(account_id)


def queue_summary(account_id: str = DEFAULT_ACCOUNT_ID, now_ts: Optional[float] = None) -> Dict[str, Any]:
    """Возвращает статистику очереди: сколько залито и на сколько дней вперёд заняты слоты."""
    now = time.time() if now_ts is None else float(now_ts)
    jobs = refresh_window_statuses(account_id, now)
    counts = {
        "total": len(jobs),
        "uploaded": 0,
        "queued": 0,
        "waiting_window": 0,
        "uploading": 0,
        "needs_captcha": 0,
        "needs_login": 0,
        "failed": 0,
        "timeout": 0,
    }
    future_uploaded: List[float] = []
    future_booked: List[float] = []
    for job in jobs:
        st = str(job.get("status") or "queued")
        if st in counts:
            counts[st] += 1
        slot = float(job.get("scheduled_at") or 0)
        if slot > now:
            if st == "uploaded":
                future_uploaded.append(slot)
            if st in ("uploaded", "queued", "waiting_window", "uploading", "needs_captcha"):
                future_booked.append(slot)

    def _horizon(slots: List[float]) -> Tuple[Optional[float], int]:
        if not slots:
            return None, 0
        max_slot = max(slots)
        today = _dt.datetime.fromtimestamp(now).date()
        end_date = _dt.datetime.fromtimestamp(max_slot).date()
        days = max(0, (end_date - today).days)
        return max_slot, days

    up_until, up_days = _horizon(future_uploaded)
    booked_until, booked_days = _horizon(future_booked)
    return {
        **counts,
        "uploaded_until_ts": up_until,
        "uploaded_days_ahead": up_days,
        "booked_until_ts": booked_until,
        "booked_days_ahead": booked_days,
    }


def reschedule_queued_jobs(account_id: str = DEFAULT_ACCOUNT_ID, now_ts: Optional[float] = None) -> int:
    """Пересчитывает слоты для всех незалитых отложенных задач по текущим настройкам аккаунта."""
    acc = ensure_account(account_id)
    cfg = acc["settings"]
    now = time.time() if now_ts is None else float(now_ts)
    jobs = db.list_publish_jobs(account_id)
    targets = [
        j for j in jobs
        if j.get("mode") == "schedule" and j.get("status") in ("queued", "waiting_window")
    ]
    if not targets:
        return 0
    targets.sort(key=lambda j: (float(j.get("scheduled_at") or 0), int(j.get("part_num") or 0), float(j.get("created_at") or 0)))
    occupied = [
        float(j["scheduled_at"])
        for j in jobs
        if j.get("mode") == "schedule"
        and j.get("status") in ("uploaded", "uploading", "needs_captcha", "needs_login")
        and j.get("scheduled_at")
    ]
    slots = plan_slots(len(targets), cfg, occupied, now_ts=now)
    for job, slot_ts in zip(targets, slots):
        new_status = "queued" if is_within_schedule_window(slot_ts, now) else "waiting_window"
        db.update_publish_job(job["id"], scheduled_at=float(slot_ts), status=new_status, error=None)
    return len(targets)


def enqueue_project_clips(
    project_id: str,
    *,
    account_id: str = DEFAULT_ACCOUNT_ID,
    clip_ids: Optional[Sequence[str]] = None,
    series_tag: Optional[str] = None,
    start_part: int = 1,
    mode: Optional[str] = None,
    now_ts: Optional[float] = None,
) -> Dict[str, Any]:
    """Ставит готовые клипы проекта в очередь публикации TikTok с расчётом слотов и хештегов."""
    project = db.get_project(project_id)
    if not project:
        raise ValueError("Проект не найден")
    acc = ensure_account(account_id)
    cfg = acc["settings"]
    chosen_mode = mode if mode in VALID_MODES else cfg["mode"]

    all_clips = [c for c in db.list_clips(project_id) if c.get("status") == "ready" and c.get("path")]
    if not all_clips:
        hl_path = PROJECTS_DIR / project_id / "highlight.mp4"
        if hl_path.exists() and hl_path.stat().st_size > 1024:
            all_clips = [{
                "id": f"hl:{project_id}",
                "project_id": project_id,
                "idx": 0,
                "start": 0.0,
                "end": float((project.get("meta") or {}).get("highlight", {}).get("duration") or 0.0),
                "title": str(project.get("title") or "Highlight"),
                "path": str(hl_path),
                "settings": {"main_tag": "highlight"},
            }]
    export_order = str((project.get("options") or {}).get("export_order") or "chrono").lower()
    if export_order == "score":
        all_clips.sort(key=lambda c: (-float(c.get("score") or 0.0), float(c.get("start") or 0.0), int(c.get("idx") or 0)))
    else:
        all_clips.sort(key=lambda c: (float(c.get("start") or 0.0), int(c.get("idx") or 0)))
    if clip_ids:
        wanted = set(clip_ids)
        clips = [c for c in all_clips if c["id"] in wanted]
    else:
        clips = all_clips
    if not clips:
        raise ValueError("Нет готовых отрендеренных клипов для добавления в очередь")

    resolved_series = (
        str(series_tag).strip()
        if series_tag is not None
        else extract_series_tag(str(project.get("title") or project.get("source") or ""))
    )

    now = time.time() if now_ts is None else float(now_ts)
    existing_jobs = db.list_publish_jobs(account_id)
    by_clip = {j["clip_id"]: j for j in existing_jobs}
    pending_clips = [c for c in clips if (by_clip.get(c["id"]) or {}).get("status") != "uploaded"]
    skipped_uploaded = len(clips) - len(pending_clips)

    if chosen_mode == "publish":
        slots = [round(now) for _ in pending_clips]
    else:
        occupied = [
            float(j["scheduled_at"])
            for j in existing_jobs
            if j.get("mode") == "schedule"
            and j.get("status") in ("uploaded", "queued", "waiting_window", "uploading", "needs_captcha")
            and j.get("clip_id") not in {c["id"] for c in pending_clips}
        ]
        slots = plan_slots(len(pending_clips), cfg, occupied, now_ts=now)

    created: List[Dict[str, Any]] = []
    part = max(1, int(start_part))
    for clip, slot_ts in zip(pending_clips, slots):
        settings = clip.get("settings") or {}
        main_tag = str(settings.get("main_tag") or "").strip()
        caption = build_caption(
            title=str(clip.get("title") or project.get("title") or ""),
            hook=str(clip.get("hook") or ""),
            series_tag=resolved_series,
            part_num=part,
            main_tag=main_tag,
            settings=cfg,
        )
        st = "queued" if (chosen_mode == "publish" or is_within_schedule_window(slot_ts, now)) else "waiting_window"
        job = db.upsert_publish_job(
            account_id,
            project_id,
            clip["id"],
            platform="tiktok",
            series_tag=resolved_series,
            part_num=part,
            caption=caption,
            mode=chosen_mode,
            scheduled_at=slot_ts,
            status=st,
        )
        created.append(job)
        part += 1

    return {
        "queued": len(created),
        "skipped_uploaded": skipped_uploaded,
        "series_tag": resolved_series,
        "jobs": created,
        "summary": queue_summary(account_id, now),
    }


def normalize_cookies_json(raw: Any) -> List[Dict[str, Any]]:
    """Приводит экспортированный JSON cookies к формату Playwright `add_cookies`."""
    if not isinstance(raw, list):
        raise ValueError("Cookies должны быть JSON-массивом")
    same_site_map = {
        "no_restriction": "None",
        "none": "None",
        "lax": "Lax",
        "strict": "Strict",
    }
    out: List[Dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        domain = str(item.get("domain") or "").strip()
        if not name or not domain:
            continue
        cookie: Dict[str, Any] = {
            "name": name,
            "value": str(item.get("value") or ""),
            "domain": domain,
            "path": str(item.get("path") or "/"),
            "secure": bool(item.get("secure", True)),
            "httpOnly": bool(item.get("httpOnly", False)),
        }
        exp = item.get("expirationDate", item.get("expires"))
        if isinstance(exp, (int, float)) and exp > 0:
            cookie["expires"] = int(exp)
        ss = same_site_map.get(str(item.get("sameSite") or "").lower())
        if ss:
            cookie["sameSite"] = ss
        out.append(cookie)
    if not out:
        raise ValueError("Не найдено ни одной валидной cookie-записи")
    return out


def _launch_chrome_context(playwright_obj: Any, profile_dir: Path, minimized: bool = False):
    """Открывает системный Google Chrome (или Edge) с постоянным профилем поверх окон."""
    win_args = ["--start-minimized"] if minimized else ["--start-maximized"]
    kwargs = dict(
        user_data_dir=str(profile_dir),
        headless=False,
        viewport=None,
        args=win_args + ["--disable-blink-features=AutomationControlled"],
    )
    for channel in ("chrome", "msedge"):
        try:
            return playwright_obj.chromium.launch_persistent_context(channel=channel, **kwargs)
        except Exception:
            continue
    return playwright_obj.chromium.launch_persistent_context(**kwargs)


def _focus_page(page: Any) -> None:
    try:
        page.bring_to_front()
    except Exception:
        pass
    if sys.platform.startswith("win"):
        try:
            import ctypes
            user32 = ctypes.windll.user32
            titles = ("TikTok", "Google Chrome", "Chrome")
            found: List[int] = []

            @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
            def _enum_cb(hwnd, _lp):
                if user32.IsWindowVisible(hwnd):
                    buf = ctypes.create_unicode_buffer(256)
                    user32.GetWindowTextW(hwnd, buf, 256)
                    if any(t in buf.value for t in titles):
                        found.append(hwnd)
                return True

            user32.EnumWindows(_enum_cb, 0)
            if found:
                hwnd = found[0]
                user32.ShowWindow(hwnd, 9)
                # Кратковременный TOPMOST гарантированно выводит окно на передний план Windows 11.
                user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)
                user32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)
                user32.SetForegroundWindow(hwnd)
        except Exception:
            pass


def _restore_window(page: Any) -> None:
    """Разворачивает окно браузера при капче, слетевшей сессии или таймауте."""
    _focus_page(page)


def _collect_dom_probe(page: Any) -> Dict[str, Any]:
    return page.evaluate(
        """() => {
            const pickText = (el) => (el.innerText || el.textContent || "").trim().replace(/\\s+/g, " ").slice(0, 120);
            const attrs = (el) => ({
                tag: el.tagName.toLowerCase(),
                id: el.id || null,
                name: el.getAttribute("name"),
                type: el.getAttribute("type"),
                role: el.getAttribute("role"),
                placeholder: el.getAttribute("placeholder"),
                ariaLabel: el.getAttribute("aria-label"),
                dataE2e: el.getAttribute("data-e2e"),
                accept: el.getAttribute("accept"),
                contentEditable: el.isContentEditable || false,
                className: typeof el.className === "string" ? el.className.slice(0, 100) : null,
                text: pickText(el),
                visible: !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length),
            });
            return {
                url: location.href,
                title: document.title,
                fileInputs: [...document.querySelectorAll('input[type="file"]')].map(attrs),
                editors: [...document.querySelectorAll('[contenteditable="true"], textarea')].map(attrs),
                buttons: [...document.querySelectorAll('button, [role="button"], [role="switch"], [role="radio"]')].map(attrs)
                    .filter((x) => x.text || x.dataE2e || x.ariaLabel).slice(0, 80),
            };
        }"""
    )


def open_login_or_probe(
    account_id: str = DEFAULT_ACCOUNT_ID,
    *,
    cookies_raw: Optional[str] = None,
    video_path: Optional[Path] = None,
    timeout_sec: int = 180,
) -> Dict[str, Any]:
    """Открывает Chrome для входа / проверки TikTok Studio и сохраняет диагностику DOM."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Пакет playwright не установлен в окружении Python") from exc

    acc = ensure_account(account_id)
    profile_dir = Path(acc["profile_dir"])
    profile_dir.mkdir(parents=True, exist_ok=True)
    probe_json = DATA_DIR / "tiktok_probe.json"
    probe_png = DATA_DIR / "tiktok_probe.png"

    with sync_playwright() as p:
        context = _launch_chrome_context(p, profile_dir)
        try:
            if cookies_raw:
                parsed = json.loads(cookies_raw) if isinstance(cookies_raw, str) else cookies_raw
                cookies = normalize_cookies_json(parsed)
                context.add_cookies(cookies)

            page = context.pages[0] if context.pages else context.new_page()
            page.goto(UPLOAD_URL, wait_until="domcontentloaded", timeout=60000)
            _focus_page(page)

            deadline = time.time() + max(5, int(timeout_sec))
            ready = False
            closed_by_user = False
            while time.time() < deadline:
                try:
                    has_uploader = page.locator('input[type="file"]').count() > 0
                    on_login = "login" in page.url.lower()
                except Exception:
                    closed_by_user = True
                    break
                if has_uploader and not on_login:
                    ready = True
                    break
                time.sleep(1.5)

            if not ready:
                if not closed_by_user:
                    try:
                        page.screenshot(path=str(probe_png), full_page=False)
                    except Exception:
                        pass
                    db.update_publish_account(account_id, status="needs_login", last_checked_at=time.time())
                return {
                    "ok": False,
                    "status": acc.get("status") if closed_by_user else "needs_login",
                    "url": "" if closed_by_user else page.url,
                    "screenshot": str(probe_png),
                    "message": "Окно Chrome было закрыто вручную" if closed_by_user else "Вход в TikTok не завершён за отведённое время",
                }

            time.sleep(2.0)
            info = _collect_dom_probe(page)
            if video_path and video_path.is_file():
                page.locator('input[type="file"]').first.set_input_files(str(video_path))
                time.sleep(5.0)
                info["after_upload"] = _collect_dom_probe(page)

            probe_json.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
            page.screenshot(path=str(probe_png), full_page=False)
            db.update_publish_account(account_id, status="ready", last_checked_at=time.time())
            return {
                "ok": True,
                "status": "ready",
                "url": page.url,
                "probe_json": str(probe_json),
                "screenshot": str(probe_png),
                "editors_count": len(info.get("editors") or []),
                "file_inputs_count": len(info.get("fileInputs") or []),
            }
        finally:
            context.close()


def _detect_captcha_or_login(page: Any) -> Optional[str]:
    url = page.url.lower()
    if "login" in url:
        return "needs_login"
    try:
        body_text = page.locator("body").inner_text(timeout=2000).lower()
        if any(k in body_text for k in ("captcha", "verify to continue", "проверка безопасности")):
            return "needs_captcha"
    except Exception:
        pass
    return None


def _dismiss_popups(page: Any) -> None:
    """Закрывает всплывающие подсказки TikTok Studio (например, «Понятно»)."""
    try:
        got_it = page.locator('button:has-text("Понятно"), button:has-text("Got it")').first
        if got_it.count() > 0 and got_it.is_visible():
            got_it.click()
            time.sleep(0.3)
    except Exception:
        pass


def _clear_unfinished_draft(page: Any) -> None:
    """Сбрасывает баннер «Видео, которое вы редактировали, не сохранилось», если он остался."""
    try:
        reset_btn = page.locator('button:text-is("Сброс"), button:text-is("Discard")').first
        if reset_btn.count() > 0 and reset_btn.is_visible():
            reset_btn.click()
            time.sleep(0.6)
    except Exception:
        pass


def _caption_present(editor: Any, caption: str) -> bool:
    head = next((line.strip() for line in caption.splitlines() if line.strip()), "")
    if not head:
        return True
    needle = head[:18].lower()
    try:
        actual = (editor.inner_text(timeout=2500) or "").strip().lower()
        return needle in actual
    except Exception:
        return False


def _fill_caption(page: Any, caption: str, only_if_missing: bool = False) -> bool:
    text = str(caption or "").strip()
    if not text:
        return True
    editor = page.locator('div.public-DraftEditor-content[contenteditable="true"], [contenteditable="true"]').first
    editor.wait_for(state="visible", timeout=30000)
    if only_if_missing and _caption_present(editor, text):
        return True

    editor.scroll_into_view_if_needed()
    editor.click(force=True)
    time.sleep(0.15)
    page.keyboard.press("Control+A")
    page.keyboard.press("Backspace")
    time.sleep(0.1)

    # Draft.js надёжнее всего принимает текст через paste (в т.ч. в свёрнутом окне и с \n\n).
    try:
        editor.evaluate(
            """(el, value) => {
                el.focus();
                const dt = new DataTransfer();
                dt.setData('text/plain', value);
                const ev = new ClipboardEvent('paste', { bubbles: true, cancelable: true, clipboardData: dt });
                el.dispatchEvent(ev);
            }""",
            text,
        )
        time.sleep(0.4)
    except Exception:
        pass

    if not _caption_present(editor, text):
        editor.click(force=True)
        page.keyboard.press("Control+A")
        page.keyboard.press("Backspace")
        page.keyboard.insert_text(text)
        time.sleep(0.4)

    # Закрываем выпадающую подсказку #хештегов, если она открылась.
    page.keyboard.press("Escape")
    time.sleep(0.2)
    return _caption_present(editor, text)


def _pick_calendar_day(page: Any, target_dt: _dt.datetime) -> bool:
    """Выбирает нужный день в открытом DatePicker TikTok Studio."""
    day_str = str(target_dt.day)
    target_month = target_dt.month
    now_month = _dt.datetime.now().month
    # На сетке могут быть числа из конца прошлого/начала следующего месяца (например два раза "1").
    # Выбираем последний или первый не-disabled день в зависимости от перехода месяца.
    picked = page.evaluate(
        """({ dayStr, preferLast }) => {
            const nodes = [...document.querySelectorAll('.DatePicker__day')]
                .filter(el => (el.innerText || '').trim() === dayStr && !!(el.offsetWidth || el.offsetHeight))
                .filter(el => {
                    const cls = (el.className || '').toLowerCase();
                    const style = getComputedStyle(el);
                    return !cls.includes('disabled') && style.pointerEvents !== 'none' && parseFloat(style.opacity || '1') > 0.45;
                });
            if (!nodes.length) return false;
            const target = preferLast ? nodes[nodes.length - 1] : nodes[0];
            target.click();
            return true;
        }""",
        {"dayStr": day_str, "preferLast": target_month != now_month},
    )
    return bool(picked)


def _select_schedule_slot(page: Any, scheduled_at: float) -> bool:
    """Переключает TikTok Studio в режим «Запланировать» и выставляет дату и время слота."""
    # Округляем к ближайшим 5 минутам (шаг TimePicker в TikTok Studio).
    rounded_ts = int(round(float(scheduled_at) / 300) * 300)
    dt = _dt.datetime.fromtimestamp(rounded_ts)

    sched = page.locator(
        'label:has-text("Запланировать"), label:has-text("Schedule"), '
        'input[type="radio"][name="postSchedule"][value="schedule"]'
    ).first
    if sched.count() == 0:
        return False
    sched.scroll_into_view_if_needed()
    sched.click()
    time.sleep(0.8)

    pickers = page.locator(".schedule-picker .Picker__trigger")
    if pickers.count() < 2:
        return False

    # 1. Календарь (первый триггер .schedule-picker)
    pickers.nth(0).click()
    time.sleep(0.5)
    _pick_calendar_day(page, dt)
    time.sleep(0.4)

    # 2. Время (второй триггер .schedule-picker: колонка часов и колонка минут по 5 мин)
    pickers.nth(1).click()
    time.sleep(0.5)
    hh_str = f"{dt.hour:02d}"
    mm_str = f"{(dt.minute // 5) * 5:02d}"
    cols = page.locator(".TimePicker__panel .TimePicker__column")
    if cols.count() >= 2:
        h_btn = cols.nth(0).locator(f'button.TimePicker__item:text-is("{hh_str}")').first
        if h_btn.count() > 0:
            h_btn.scroll_into_view_if_needed()
            h_btn.click()
            time.sleep(0.2)
        m_btn = cols.nth(1).locator(f'button.TimePicker__item:text-is("{mm_str}")').first
        if m_btn.count() > 0:
            m_btn.scroll_into_view_if_needed()
            m_btn.click()
            time.sleep(0.2)
    # Закрываем панель времени кликом в сторону заголовка
    page.keyboard.press("Escape")
    return True


def _is_submit_ready(submit_btn: Any) -> bool:
    """TikTok Studio блокирует кнопку через aria-disabled/data-disabled, а не HTML disabled."""
    try:
        if not submit_btn.is_enabled():
            return False
        if str(submit_btn.get_attribute("aria-disabled") or "").lower() == "true":
            return False
        if str(submit_btn.get_attribute("data-disabled") or "").lower() == "true":
            return False
        return True
    except Exception:
        return False


def _confirm_submit_modal(page: Any) -> bool:
    """Нажимает кнопку подтверждения во всплывающем окне «Продолжить публикацию?»."""
    modal_btn = page.locator(
        '.common-modal-confirm-modal button:has-text("Опубликовать"), '
        '.common-modal-confirm-modal button:has-text("Запланировать"), '
        '.common-modal-confirm-modal button:has-text("Продолжить"), '
        '.common-modal-confirm-modal button:has-text("Post"), '
        '.common-modal-confirm-modal button:has-text("Schedule"), '
        '.common-modal-confirm-modal button:has-text("Continue")'
    ).first
    if modal_btn.count() > 0 and modal_btn.is_visible():
        modal_btn.click()
        return True
    return False


def _wait_upload_confirmed(page: Any, timeout_sec: int = 25) -> Tuple[bool, str]:
    """Ждёт реального подтверждения публикации/планирования от TikTok Studio."""
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        gate = _detect_captcha_or_login(page)
        if gate:
            return False, gate
        url = page.url.lower()
        if "/content" in url or "/manage" in url:
            return True, "redirected"
        try:
            # Если открылось подтверждающее окно «Продолжить публикацию?» чуть позже — дожимаем.
            if _confirm_submit_modal(page):
                time.sleep(1.5)
                continue
            has_editor = page.locator('div.public-DraftEditor-content[contenteditable="true"]').count() > 0
            if not has_editor:
                return True, "editor_closed"
            body = page.locator("body").inner_text(timeout=1500).lower()
            if any(k in body for k in (
                "видео запланировано", "видео опубликовано", "запланировано на",
                "your video is scheduled", "your video is being uploaded", "video published",
            )):
                return True, "toast_confirmed"
        except Exception:
            pass
        time.sleep(1.0)
    return False, "TikTok не подтвердил публикацию (форма осталась открытой)"


def _upload_on_page(
    page: Any,
    job: Dict[str, Any],
    account_id: str,
    job_timeout_min: int = 8,
    minimized: bool = False,
) -> Dict[str, Any]:
    """Выполняет заливку одного клипа на уже открытой странице браузера."""
    job_id = job["id"]
    clip_path = Path(str(job.get("clip_path") or ""))
    if not clip_path.is_file():
        db.update_publish_job(job_id, status="failed", error="Файл клипа не найден на диске")
        raise FileNotFoundError(f"Файл не найден: {clip_path}")

    job_deadline = time.time() + max(120, job_timeout_min * 60)

    db.update_publish_job(
        job_id,
        status="uploading",
        attempt_count=int(job.get("attempt_count") or 0) + 1,
        error=None,
    )
    page.goto(UPLOAD_URL, wait_until="domcontentloaded", timeout=60000)
    if not minimized:
        _focus_page(page)
    time.sleep(2.5)
    _clear_unfinished_draft(page)

    gate = _detect_captcha_or_login(page)
    if gate:
        _restore_window(page)
        db.update_publish_job(job_id, status=gate, error="Требуется вход или ручная проверка TikTok")
        if gate == "needs_login":
            db.update_publish_account(account_id, status="needs_login")
        return db.get_publish_job(job_id) or {}

    file_input = page.locator('input[type="file"]').first
    file_input.wait_for(state="attached", timeout=30000)
    file_input.set_input_files(str(clip_path))
    time.sleep(3.5)
    _dismiss_popups(page)
    caption_text = str(job.get("caption") or "")
    _fill_caption(page, caption_text)

    if job.get("mode") == "schedule":
        ok_sched = _select_schedule_slot(page, float(job["scheduled_at"]))
        if not ok_sched:
            db.update_publish_job(
                job_id,
                status="failed",
                error="Не найден переключатель отложенной публикации на странице TikTok Studio",
            )
            return db.get_publish_job(job_id) or {}

    # Ждём, пока файл полностью загрузится (aria-disabled / data-disabled станут false).
    submit_btn = page.locator('button[data-e2e="post_video_button"]').first
    submit_btn.wait_for(state="visible", timeout=60000)
    upload_deadline = min(job_deadline, time.time() + 240)
    while time.time() < upload_deadline:
        if time.time() >= job_deadline:
            db.update_publish_job(job_id, status="timeout", error=f"Таймаут заливки ({job_timeout_min} мин)")
            _restore_window(page)
            return db.get_publish_job(job_id) or {}
        gate = _detect_captcha_or_login(page)
        if gate:
            _restore_window(page)
            db.update_publish_job(job_id, status=gate, error="TikTok запросил проверку во время загрузки")
            return db.get_publish_job(job_id) or {}
        if _is_submit_ready(submit_btn):
            break
        time.sleep(1.5)

    if not _is_submit_ready(submit_btn):
        db.update_publish_job(job_id, status="failed", error="Загрузка файла не завершилась за 4 минуты")
        return db.get_publish_job(job_id) or {}

    # Повторно проверяем подпись после окончания обработки видео: TikTok иногда сбрасывает Draft.js после парсинга файла.
    if caption_text and not _fill_caption(page, caption_text, only_if_missing=True):
        _restore_window(page)
        _fill_caption(page, caption_text, only_if_missing=False)

    submit_btn.scroll_into_view_if_needed()
    time.sleep(0.3)
    submit_btn.click()
    time.sleep(1.5)
    _confirm_submit_modal(page)

    ok, detail = _wait_upload_confirmed(page, timeout_sec=25)
    if not ok:
        if detail in ("needs_login", "needs_captcha"):
            _restore_window(page)
            db.update_publish_job(job_id, status=detail, error="TikTok запросил проверку при отправке")
            if detail == "needs_login":
                db.update_publish_account(account_id, status="needs_login")
        else:
            db.update_publish_job(job_id, status="failed", error=detail)
        return db.get_publish_job(job_id) or {}

    db.update_publish_account(account_id, status="ready", last_checked_at=time.time())
    return db.update_publish_job(job_id, status="uploaded", uploaded_at=time.time(), error=None) or {}


def upload_single_job(job_id: str, account_id: str = DEFAULT_ACCOUNT_ID) -> Dict[str, Any]:
    """Выгружает один клип из очереди `publish_jobs` в TikTok Studio (в Schedule или Publish)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError("Пакет playwright не установлен в окружении Python") from exc

    job = db.get_publish_job(job_id)
    if not job:
        raise ValueError("Задача публикации не найдена")
    acc = ensure_account(account_id)
    profile_dir = Path(acc["profile_dir"])
    minimized = bool(acc["settings"].get("browser_minimized"))
    job_timeout_min = int(acc["settings"].get("job_timeout_min") or 8)

    with sync_playwright() as p:
        context = _launch_chrome_context(p, profile_dir, minimized=minimized)
        try:
            page = context.pages[0] if context.pages else context.new_page()
            page.on("dialog", lambda d: d.accept())
            return _upload_on_page(page, job, account_id, job_timeout_min=job_timeout_min, minimized=minimized)
        except Exception as exc:
            db.update_publish_job(job_id, status="failed", error=str(exc)[:300])
            raise
        finally:
            context.close()


def is_worker_running(account_id: str = DEFAULT_ACCOUNT_ID) -> bool:
    with _WORKER_LOCK:
        return account_id in _ACTIVE_ACCOUNTS


def worker_status(account_id: str = DEFAULT_ACCOUNT_ID) -> str:
    with _WORKER_LOCK:
        return _WORKER_MESSAGES.get(account_id, "")


def start_queue_worker(account_id: str = DEFAULT_ACCOUNT_ID, limit: int = 20) -> bool:
    """Запускает фоновую заливку готовых задач в одном окне Chrome в пределах 10-дневного окна."""
    with _WORKER_LOCK:
        if account_id in _ACTIVE_ACCOUNTS:
            return False
        _ACTIVE_ACCOUNTS.add(account_id)
        _WORKER_MESSAGES[account_id] = "Открываю Chrome для заливки…"

    def _run() -> None:
        try:
            from playwright.sync_api import sync_playwright

            acc = ensure_account(account_id)
            profile_dir = Path(acc["profile_dir"])
            delay_sec = int(acc["settings"].get("delay_sec") or 45)
            minimized = bool(acc["settings"].get("browser_minimized"))
            job_timeout_min = int(acc["settings"].get("job_timeout_min") or 8)
            jobs = [
                j for j in refresh_window_statuses(account_id)
                if j.get("status") == "queued"
            ][: max(1, int(limit))]
            if not jobs:
                return

            with sync_playwright() as p:
                context = _launch_chrome_context(p, profile_dir, minimized=minimized)
                try:
                    page = context.pages[0] if context.pages else context.new_page()
                    page.on("dialog", lambda d: d.accept())
                    for idx, job in enumerate(jobs):
                        with _WORKER_LOCK:
                            _WORKER_MESSAGES[account_id] = f"Заливаю клип {idx + 1} из {len(jobs)}…"
                        try:
                            res = _upload_on_page(page, job, account_id, job_timeout_min=job_timeout_min, minimized=minimized)
                        except Exception as exc:  # noqa: BLE001
                            db.update_publish_job(job["id"], status="failed", error=str(exc)[:300])
                            continue
                        if res.get("status") in ("needs_login", "needs_captcha", "timeout"):
                            break
                        if idx + 1 < len(jobs):
                            with _WORKER_LOCK:
                                _WORKER_MESSAGES[account_id] = f"Пауза {delay_sec} с перед клипом {idx + 2} из {len(jobs)}…"
                            time.sleep(delay_sec)
                finally:
                    context.close()
        except Exception as exc:  # noqa: BLE001
            print(f"[tiktok] ошибка фоновой очереди: {exc}", flush=True)
        finally:
            with _WORKER_LOCK:
                _ACTIVE_ACCOUNTS.discard(account_id)
                _WORKER_MESSAGES.pop(account_id, None)

    threading.Thread(target=_run, name=f"tiktok-upload-{account_id}", daemon=True).start()
    return True
