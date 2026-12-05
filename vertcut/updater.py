"""Проверка обновлений: один запрос к GitHub Releases раз в несколько часов.

Почему так, а не «при каждом запуске»: приложение локальное, API GitHub без
токена даёт 60 запросов в час на IP, а пользователю важно видеть обновление,
а не создавать нагрузку. Результат кешируется в `data/update.json`, поэтому
офлайн-запуск ничего не ждёт и не падает.

Что уходит наружу: только `GET /releases/latest` с User-Agent `FrameShot/<версия>`.
Ни видео, ни пути, ни настройки не отправляются. Отключается переменной
`FRAMESHOT_UPDATE_CHECK=0` (старая `VERTCUT_UPDATE_CHECK` тоже работает)
или через `POST /api/update/settings`.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any, Dict, Optional

from ._version import __version__
from . import app_settings
from .config import DATA_DIR, get_env

ROOT_DIR = Path(__file__).resolve().parent.parent

STATE_FILE = DATA_DIR / "update_cache.json"
DEFAULT_API = get_env(
    "UPDATE_URL",
    "https://api.github.com/repos/sulinetz/frameshot/releases/latest",
).strip()
RELEASES_PAGE = get_env(
    "RELEASES_PAGE",
    "https://github.com/sulinetz/frameshot/releases/latest",
).strip()
# Проверяем не чаще, чем раз в 12 часов; форс-запрос — по кнопке.
TTL_SECONDS = float(get_env("UPDATE_TTL", str(12 * 3600)))
TIMEOUT_SECONDS = 4.0

_CHECKING = threading.Lock()

_VERSION_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+.*)?$")


def _env_disabled() -> bool:
    if not DEFAULT_API:
        return True
    if get_env("NO_UPDATE_CHECK").strip().lower() in ("1", "true", "yes", "on"):
        return True
    if get_env("UPDATE_CHECK", "1").strip().lower() in ("0", "false", "no", "off"):
        return True
    return False


def _env_enabled() -> bool:
    return not _env_disabled()


def parse_version(value: Any) -> tuple:
    """`v1.2.3` → (1, 2, 3, 1); пререлиз сравнивается меньше стабильной версии."""
    text = str(value or "").strip().lstrip("vV")
    match = _VERSION_RE.match(text)
    if not match:
        return ()
    major, minor, patch, suffix = match.groups()
    return (int(major), int(minor), int(patch), 0 if suffix else 1, suffix or "")


def is_newer(candidate: Any, current: Any = None) -> bool:
    """Строго новее ли версия (`1.2.10` > `1.2.9`, стабильная > её пререлиза)."""
    latest = parse_version(candidate)
    current_parsed = parse_version(current or __version__)
    if not latest or not current_parsed:
        return False
    return latest > current_parsed


def _load() -> Dict[str, Any]:
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {}


def _save(state: Dict[str, Any]) -> None:
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def enabled() -> bool:
    if _env_disabled():
        return False
    if not bool(app_settings.load().get("check_updates", True)):
        return False
    state = _load()
    if isinstance(state.get("enabled"), bool):
        return bool(state["enabled"])
    return True


def set_enabled(flag: bool) -> Dict[str, Any]:
    state = _load()
    state["enabled"] = bool(flag)
    _save(state)
    return payload()


def _first_line(text: str, limit: int = 120) -> str:
    for line in str(text or "").splitlines():
        cleaned = line.strip().lstrip("#").strip()
        if cleaned:
            return cleaned[:limit]
    return ""


def _is_git_checkout() -> bool:
    return not getattr(sys, "frozen", False) and (ROOT_DIR / ".git").exists()


def _can_apply(state: Dict[str, Any]) -> bool:
    if getattr(sys, "frozen", False) and sys.platform.startswith("win"):
        return bool(state.get("asset_url"))
    return (ROOT_DIR / ".git").exists()


def _check_git_updates() -> Dict[str, Any]:
    """Проверяет новые коммиты в upstream-ветке (только для запуска из .git)."""
    if not _is_git_checkout():
        return {}
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        fetch = subprocess.run(
            ["git", "fetch", "--quiet"],
            cwd=str(ROOT_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=8,
        )
        if fetch.returncode != 0:
            return {}
        upstream = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"],
            cwd=str(ROOT_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if upstream.returncode != 0 or not upstream.stdout.strip():
            return {}
        count_proc = subprocess.run(
            ["git", "rev-list", "--count", "HEAD..@{u}"],
            cwd=str(ROOT_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=5,
        )
        behind = int((count_proc.stdout or "0").strip() or "0")
        if behind <= 0:
            return {"git_behind": 0, "git_latest": "", "git_notes": ""}
        log_proc = subprocess.run(
            ["git", "log", "-1", "--format=%h%n%s", "@{u}"],
            cwd=str(ROOT_DIR),
            env=env,
            capture_output=True,
            text=True,
            timeout=5,
        )
        lines = (log_proc.stdout or "").splitlines()
        short_hash = lines[0].strip() if lines else ""
        subject = lines[1].strip() if len(lines) > 1 else ""
        return {
            "git_behind": behind,
            "git_latest": short_hash,
            "git_notes": subject,
        }
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def payload() -> Dict[str, Any]:
    """Текущее состояние для интерфейса: без сети и без ожидания."""
    state = _load()
    latest = state.get("latest") or None
    release_available = bool(latest) and is_newer(latest) and enabled()
    git_behind = int(state.get("git_behind") or 0)
    git_latest = str(state.get("git_latest") or "").strip()
    git_available = (
        not release_available
        and git_behind > 0
        and bool(git_latest)
        and _is_git_checkout()
        and enabled()
    )
    available = release_available or git_available
    notes = (state.get("git_notes") or "") if git_available else (state.get("notes") or "")
    return {
        "current": __version__,
        "enabled": enabled(),
        "available": available,
        "mode": "git" if git_available else "release",
        "git_behind": git_behind if git_available else 0,
        "latest": git_latest if git_available else latest,
        "url": state.get("url") or RELEASES_PAGE,
        "asset_url": "" if git_available else (state.get("asset_url") or ""),
        "asset_name": "" if git_available else (state.get("asset_name") or ""),
        "can_apply": available and _can_apply(state),
        "notes": notes,
        "notes_short": _first_line(notes),
        "checked_at": state.get("checked_at"),
        "error": state.get("error"),
    }


def _fetch(url: str) -> Optional[Dict[str, Any]]:
    request = urllib.request.Request(url, headers={
        "User-Agent": f"FrameShot/{__version__}",
        "Accept": "application/vnd.github+json",
    })
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def check(force: bool = False) -> Dict[str, Any]:
    """Проверяет релизы (с учётом кеша) и возвращает свежий payload."""
    state = _load()
    if _env_disabled():
        return payload()
    if not force and not enabled():
        return payload()
    now = time.time()
    checked_at = float(state.get("checked_at") or 0)
    if not force and checked_at and (now - checked_at) < TTL_SECONDS:
        return payload()

    with _CHECKING:
        # Пока ждали блокировку, другой поток мог уже обновить кеш.
        state = _load()
        checked_at = float(state.get("checked_at") or 0)
        if not force and checked_at and (time.time() - checked_at) < TTL_SECONDS:
            return payload()
        try:
            release = _fetch(DEFAULT_API) or {}
            tag = str(release.get("tag_name") or "").strip()
            prerelease = bool(release.get("prerelease"))
            draft = bool(release.get("draft"))
            parsed_current = parse_version(__version__)
            current_is_pre = bool(parsed_current) and parsed_current[3] == 0
            assets = release.get("assets") or []
            win_asset = next(
                (a for a in assets if str(a.get("name") or "").lower().endswith("-windows-x64.zip")),
                next((a for a in assets if str(a.get("name") or "").lower().endswith(".zip")), None),
            )
            state.update({
                "checked_at": time.time(),
                "latest": None if (draft or (prerelease and not current_is_pre)) else tag or None,
                "url": release.get("html_url") or RELEASES_PAGE,
                "asset_url": (win_asset or {}).get("browser_download_url") or "",
                "asset_name": (win_asset or {}).get("name") or "",
                "notes": str(release.get("body") or "")[:1200],
                "error": None,
            })
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, ValueError, OSError) as exc:
            # Офлайн и ошибки сети не должны всплывать в интерфейсе: просто
            # запоминаем время попытки, чтобы не долбить API каждые 20 секунд.
            state.update({"checked_at": time.time(), "latest": None, "error": str(exc)[:200]})
        if _is_git_checkout():
            git_info = _check_git_updates()
            if git_info:
                state.update(git_info)
        _save(state)
    return payload()


def maybe_check_async() -> None:
    """Запускает проверку в фоне, если кеш устарел. Не блокирует запрос."""
    if not enabled():
        return
    checked_at = float(_load().get("checked_at") or 0)
    if checked_at and (time.time() - checked_at) < TTL_SECONDS:
        return
    if _CHECKING.locked():
        return

    def run() -> None:
        try:
            check()
        except Exception:  # noqa: BLE001 — фоновая задача не должна ронять сервер
            pass

    thread = threading.Thread(target=run, name="update-check", daemon=True)
    thread.start()


def apply_update() -> Dict[str, Any]:
    """Скачивает и применяет обновление (для .exe — ZIP из GitHub Releases, для исходников — git pull)."""
    info = check(force=True)
    if not info.get("available"):
        return {"ok": False, "mode": "none", "message": "Установлена актуальная версия."}

    if not getattr(sys, "frozen", False):
        if not (ROOT_DIR / ".git").exists():
            return {"ok": False, "mode": "manual", "url": info.get("url"), "message": "Откройте страницу релиза на GitHub."}
        proc = subprocess.run(
            ["git", "pull", "--ff-only"],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            timeout=60,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "git pull завершился с ошибкой").strip()[:240]
            return {"ok": False, "mode": "git", "url": info.get("url"), "message": err}
        state = _load()
        state.update({"git_behind": 0, "git_latest": "", "git_notes": ""})
        _save(state)
        return {
            "ok": True,
            "mode": "git",
            "restarting": False,
            "message": f"Обновление {info.get('latest')} загружено. Перезапустите приложение.",
        }

    asset_url = str(info.get("asset_url") or "").strip()
    asset_name = str(info.get("asset_name") or "FrameShot-update.zip").strip()
    if not sys.platform.startswith("win") or not asset_url:
        return {"ok": False, "mode": "manual", "url": info.get("url"), "message": "Скачайте обновление со страницы релиза."}

    stage_dir = DATA_DIR / "update_stage"
    shutil.rmtree(stage_dir, ignore_errors=True)
    stage_dir.mkdir(parents=True, exist_ok=True)
    zip_path = stage_dir / asset_name
    req = urllib.request.Request(asset_url, headers={"User-Agent": f"FrameShot/{__version__}"})
    with urllib.request.urlopen(req, timeout=180) as resp, zip_path.open("wb") as out:
        shutil.copyfileobj(resp, out)

    extract_dir = stage_dir / "extracted"
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(extract_dir)

    exe_candidates = list(extract_dir.rglob("FrameShot.exe"))
    if not exe_candidates:
        return {"ok": False, "mode": "manual", "url": info.get("url"), "message": "В архиве не найден FrameShot.exe"}

    src_root = exe_candidates[0].parent
    app_root = Path(sys.executable).resolve().parent
    bat_path = stage_dir / "apply_update.bat"
    bat_content = "\r\n".join([
        "@echo off",
        "chcp 65001 >nul",
        "timeout /t 2 /nobreak >nul",
        f'robocopy "{src_root}" "{app_root}" /E /IS /IT /R:5 /W:1 >nul',
        f'start "" "{app_root / "FrameShot.exe"}"',
        'del "%~f0"',
    ])
    bat_path.write_text(bat_content, encoding="utf-8")

    def _launch_and_exit() -> None:
        time.sleep(0.8)
        subprocess.Popen(["cmd", "/c", str(bat_path)], creationflags=0x08000000)
        os._exit(0)

    threading.Thread(target=_launch_and_exit, name="apply-update", daemon=True).start()
    return {
        "ok": True,
        "mode": "exe",
        "restarting": True,
        "message": f"Обновление {info.get('latest')} скачано — перезапускаю FrameShot…",
    }
