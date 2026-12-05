"""Запуск: python -m vertcut [--port 8765] [--host 127.0.0.1]"""
from __future__ import annotations

import argparse
import os

from .config import get_env


def main() -> None:
    parser = argparse.ArgumentParser(description="FrameShot")
    parser.add_argument("--host", default=get_env("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(get_env("PORT", "8765")))
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args()

    import uvicorn

    uvicorn.run("vertcut.main:app", host=args.host, port=args.port, reload=args.reload,
                log_level="info")


if __name__ == "__main__":
    main()
