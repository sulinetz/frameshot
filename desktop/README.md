# Настольная версия (macOS)

`desktop/main.py` — точка входа .app: поднимает локальный сервер на 127.0.0.1 и открывает
окно WKWebView через pywebview. Данные хранятся в `~/Library/Application Support/FrameShot`.

Сборка:

```bash
./build_app.sh     # dist/FrameShot.app
./build_dmg.sh     # dist/FrameShot-1.0.0.dmg
```

Запуск без окна (для проверки):

```bash
VERTCUT_HEADLESS=1 VERTCUT_DATA=/tmp/vertcut dist/FrameShot.app/Contents/MacOS/FrameShot
```

Лог: `~/Library/Application Support/FrameShot/app.log`.
