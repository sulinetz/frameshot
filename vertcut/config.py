"""Конфигурация и общие пути приложения."""
from __future__ import annotations

import logging
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
ASSETS_DIR = ROOT / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"

_log = logging.getLogger(__name__)
_ENV_FALLBACK_WARNED: set[str] = set()


def get_env(suffix: str, default: str = "") -> str:
    """Значение переменной FrameShot с обратной совместимостью VERTCUT.

    Приоритет: ``FRAMESHOT_<SUFFIX>`` → ``VERTCUT_<SUFFIX>`` → ``default``.
    При использовании старой переменной один раз пишем предупреждение.
    """
    name = str(suffix).strip().upper()
    value = os.environ.get(f"FRAMESHOT_{name}")
    if value is not None and value.strip():
        return value
    legacy = os.environ.get(f"VERTCUT_{name}")
    if legacy is not None and legacy.strip():
        if name not in _ENV_FALLBACK_WARNED:
            _ENV_FALLBACK_WARNED.add(name)
            _log.warning("VERTCUT_%s устарела; используйте FRAMESHOT_%s", name, name)
        return legacy
    return default


DATA_DIR = Path(get_env("DATA", str(ROOT / "data"))).resolve()


def resolve_projects_dir(data_dir: Path) -> Path:
    """Папка с тяжёлыми проектами: можно вынести на другой диск.

    Приоритет: `FRAMESHOT_PROJECTS` / `FRAMESHOT_PROJECTS_DIR` (и старые
    `VERTCUT_*`) → файл `projects_dir.txt` в папке данных →
    `<данные>/projects`. Файл нужен для собранного приложения: его не
    запускают из консоли с переменными.
    """
    raw = (get_env("PROJECTS") or get_env("PROJECTS_DIR") or "").strip()
    if not raw:
        marker = data_dir / "projects_dir.txt"
        try:
            raw = marker.read_text(encoding="utf-8").strip()
        except OSError:
            raw = ""
    if not raw:
        return (data_dir / "projects").resolve()
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = data_dir / path
    return path.resolve()


PROJECTS_DIR = resolve_projects_dir(DATA_DIR)
MODELS_DIR = DATA_DIR / "models"
DB_PATH = DATA_DIR / "vertcut.db"

# Временные файлы больших загрузок и ffmpeg держим рядом с проектами, а не
# на системном диске. Иначе 20-гигабайтный файл сначала целиком ложится в TMP.
TEMP_DIR = Path(get_env("TEMP", str(PROJECTS_DIR.parent / "temp"))).resolve()

PROJECTS_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR.mkdir(parents=True, exist_ok=True)
TEMP_DIR.mkdir(parents=True, exist_ok=True)
for _var in ("TMP", "TEMP", "TMPDIR"):
    os.environ[_var] = str(TEMP_DIR)
try:
    import tempfile as _tempfile

    _tempfile.tempdir = str(TEMP_DIR)
except Exception:  # noqa: BLE001
    pass

# Размер модели Whisper: tiny / base / small / medium / large-v3
WHISPER_MODEL = get_env("WHISPER", "small")
WHISPER_LOCAL_DIR = get_env("WHISPER_DIR", "")
WHISPER_DEVICE = get_env("DEVICE", "auto")
# CPU: int8 — самый быстрый вариант без видеокарты.
WHISPER_COMPUTE = get_env("COMPUTE", "int8")
# GPU: float16 по умолчанию. Явный FRAMESHOT_COMPUTE имеет приоритет.
WHISPER_CUDA_COMPUTE = get_env("CUDA_COMPUTE", get_env("COMPUTE") or "float16")

MAX_WORKERS = int(get_env("WORKERS", "1"))

# СДВГ-композиция: доля верхней области (основное видео).
# Интерфейс предлагает 40–85%, бэкенд принимает 25% — чтобы старые клипы
# с split_ratio 0.3–0.4 рендерились как раньше.
ADHD_SPLIT_UI_MIN = 0.40
ADHD_SPLIT_UI_MAX = 0.85
ADHD_SPLIT_BACKEND_MIN = 0.25
ADHD_SPLIT_BACKEND_MAX = 0.85

_ffmpeg_cache: Optional[str] = None
_ffmpeg_dir_cache: Optional[Path] = None


def ffmpeg() -> str:
    """Путь к ffmpeg: env override -> imageio-ffmpeg (статическая сборка) -> PATH."""
    global _ffmpeg_cache
    if _ffmpeg_cache:
        return _ffmpeg_cache
    env = get_env("FFMPEG")
    if env and Path(env).exists():
        _ffmpeg_cache = env
        return env
    try:
        import imageio_ffmpeg

        _ffmpeg_cache = imageio_ffmpeg.get_ffmpeg_exe()
        return _ffmpeg_cache
    except Exception:
        pass
    found = shutil.which("ffmpeg")
    if not found:
        raise RuntimeError("ffmpeg не найден. Установите ffmpeg или пакет imageio-ffmpeg.")
    _ffmpeg_cache = found
    return found


def ffmpeg_bin_dir() -> Path:
    """Папка с бинарником ffmpeg под именем ffmpeg (нужно yt-dlp для склейки)."""
    global _ffmpeg_dir_cache
    if _ffmpeg_dir_cache is not None:
        return _ffmpeg_dir_cache
    bin_dir = DATA_DIR / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    # yt-dlp на Windows ищет именно ffmpeg.exe.
    link = bin_dir / ("ffmpeg.exe" if sys.platform.startswith("win") else "ffmpeg")
    target = Path(ffmpeg())
    valid = False
    if link.exists():
        try:
            valid = Path(os.readlink(link)) == target if link.is_symlink() else link.stat().st_size > 0
        except OSError:
            valid = False
    if not valid:
        try:
            link.unlink(missing_ok=True)
        except OSError:
            pass
        try:
            link.symlink_to(target)
        except OSError:
            shutil.copy2(target, link)
            link.chmod(0o755)
    _ffmpeg_dir_cache = bin_dir
    return bin_dir


def ensure_path() -> None:
    """Добавляет папку с ffmpeg в PATH — yt-dlp ищет его там."""
    bin_dir = str(ffmpeg_bin_dir())
    if bin_dir not in os.environ.get("PATH", "").split(os.pathsep):
        os.environ["PATH"] = bin_dir + os.pathsep + os.environ.get("PATH", "")


# --- Возможности ffmpeg -----------------------------------------------------

_caps_cache: Optional[Dict[str, Any]] = None


def _version_tuple(text: str) -> tuple:
    match = re.search(r"ffmpeg version (?:n)?(\d+)\.(\d+)", text or "")
    if not match:
        return (0, 0)
    return int(match.group(1)), int(match.group(2))


def ffmpeg_capabilities() -> Dict[str, Any]:
    """Что умеет установленный ffmpeg: версия, ass, loudnorm, amix normalize.

    Считается один раз за запуск. Нужны фильтры и amix:normalize=0, которого
    не было до 4.4 — на старых сборках миксуем с weights и loudnorm.
    """
    global _caps_cache
    if _caps_cache is not None:
        return _caps_cache
    import subprocess

    caps: Dict[str, Any] = {"version": "", "amix_normalize": True,
                            "ass": True, "loudnorm": True}
    try:
        version = subprocess.run(
            [ffmpeg(), "-hide_banner", "-version"], capture_output=True,
            text=True, errors="replace", timeout=15)
        text = version.stdout or ""
        caps["version"] = text.splitlines()[0] if text else ""
        major, minor = _version_tuple(text)
        caps["amix_normalize"] = (major, minor) >= (4, 4)
    except Exception:  # noqa: BLE001
        pass
    try:
        filters = subprocess.run(
            [ffmpeg(), "-hide_banner", "-filters"], capture_output=True,
            text=True, errors="replace", timeout=15)
        listing = (filters.stdout or "") + (filters.stderr or "")
        caps["ass"] = bool(re.search(r"^\s*\S+\s+ass\s", listing, re.M))
        caps["loudnorm"] = bool(re.search(r"^\s*\S+\s+loudnorm\s", listing, re.M))
    except Exception:  # noqa: BLE001
        pass
    _caps_cache = caps
    return caps
