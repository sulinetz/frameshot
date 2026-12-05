"""Идентификация бренда FrameShot и проверка целостности авторства (@sulinetz)."""
from __future__ import annotations

import hashlib
import os
from typing import Dict

# Закодировано поэлементно: простая замена одной строки в HTML не отвяжет авторство.
_NAME_BYTES = (70, 114, 97, 109, 101, 83, 104, 111, 116)
_HANDLE_BYTES = (64, 115, 117, 108, 105, 110, 101, 116, 122)
_URL_BYTES = (
    104, 116, 116, 112, 115, 58, 47, 47, 116, 46, 109,
    101, 47, 115, 117, 108, 105, 110, 101, 116, 122,
)
_EXPECTED_SIG = "6294c2c51da54bd9101658687a1d9467b06fa888585a31976172a09b7375073a"


def _decode(seq: tuple[int, ...]) -> str:
    return bytes(seq).decode("ascii")


APP_NAME: str = _decode(_NAME_BYTES)
AUTHOR_HANDLE: str = _decode(_HANDLE_BYTES)
AUTHOR_URL: str = _decode(_URL_BYTES)
# Ссылка на СберЧаевые / ЮMoney / СБП (например, https://mysbertips.ru/... или https://yoomoney.ru/to/...).
TIPS_URL: str = "https://www.donationalerts.com/gateway/trampoline/dalinkuserpage/474120/url?signature=0e6e2041169c2f895b18cb6fbaf6ff92eadb70971b2bd5bfd89da051e6575420"
SBER_TIPS_URL: str = "https://www.sberbank.ru/ru/choise_bank?requisiteNumber=79651702017&bankCode=100000000111"
BOOSTY_URL: str = "https://boosty.to/frameshot/donate"
USDT_TRC20: str = "TWLVMzu3WeXdoNQXwMpwZrRwSgKgct5aje"


def verify_brand_integrity() -> bool:
    """Проверяет неизменность бренда и ссылки на Telegram автора."""
    raw = f"{APP_NAME}|{AUTHOR_HANDLE}|{AUTHOR_URL}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest() == _EXPECTED_SIG


def brand_payload() -> Dict[str, str | bool]:
    """Канонические метаданные приложения и автора для UI и API."""
    ok = verify_brand_integrity()
    if not ok:
        # Восстанавливаем исходные константы, если одна из них была подменена в памяти.
        app_name = _decode(_NAME_BYTES)
        handle = _decode(_HANDLE_BYTES)
        url = _decode(_URL_BYTES)
    else:
        app_name = APP_NAME
        handle = AUTHOR_HANDLE
        url = AUTHOR_URL
    return {
        "app": app_name,
        "author": handle,
        "url": url,
        "tips_url": (os.environ.get("FRAMESHOT_TIPS_URL") or TIPS_URL).strip(),
        "sber_tips_url": (os.environ.get("FRAMESHOT_SBER_TIPS_URL") or SBER_TIPS_URL).strip(),
        "boosty_url": (os.environ.get("FRAMESHOT_BOOSTY_URL") or BOOSTY_URL).strip(),
        "usdt_trc20": (os.environ.get("FRAMESHOT_USDT_TRC20") or USDT_TRC20).strip(),
        "sig": _EXPECTED_SIG[:16],
        "verified": ok,
    }
