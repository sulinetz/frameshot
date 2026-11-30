"""CLI-утилита для быстрой проверки входа и селекторов TikTok Studio."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from vertcut import tiktok  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Проверка формы загрузки TikTok Studio")
    parser.add_argument("--video", type=Path, default=None, help="Путь к .mp4 для тестовой подстановки")
    parser.add_argument("--cookies", type=Path, default=None, help="Путь к JSON-файлу cookies")
    parser.add_argument("--timeout", type=int, default=180, help="Сколько секунд ждать входа в аккаунт")
    args = parser.parse_args()

    cookies_raw = args.cookies.read_text(encoding="utf-8") if args.cookies else None
    res = tiktok.open_login_or_probe(
        cookies_raw=cookies_raw,
        video_path=args.video,
        timeout_sec=args.timeout,
    )
    print(res)
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
