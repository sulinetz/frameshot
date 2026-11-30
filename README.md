<p align="center">
  <img src="docs/brand.png" alt="FrameShot" width="84" />
</p>

<h1 align="center">FrameShot</h1>

<p align="center">
  <b>Одно длинное видео → десятки вертикальных клипов, WebM и GIF.</b><br>
  Локальная альтернатива Opus Clip и Vizard: без облака, подписок и лимитов, на вашей видеокарте.
</p>

<p align="center">
  <a href="https://sulinetz.github.io/frameshot/"><img src="https://img.shields.io/badge/Сайт-frameshot-2563eb?style=flat-square" alt="Сайт"></a>
  <a href="https://github.com/sulinetz/frameshot/releases/latest"><img src="https://img.shields.io/github/v/release/sulinetz/frameshot?style=flat-square&color=0ea5e9&label=Релиз" alt="Релиз"></a>
  <a href="https://t.me/sulinetz"><img src="https://img.shields.io/badge/Telegram-@sulinetz-26A5E4?style=flat-square&logo=telegram&logoColor=white" alt="Telegram @sulinetz"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/CUDA%20%7C%20NVENC-GPU-10b981?style=flat-square" alt="CUDA">
  <a href="https://github.com/sulinetz/frameshot/stargazers"><img src="https://img.shields.io/github/stars/sulinetz/frameshot?style=flat-square&color=8b5cf6" alt="Stars"></a>
</p>

<p align="center">
  <img src="docs/github/demo.gif" alt="Демо FrameShot: 16:9 в 9:16" width="82%">
</p>

---

[Страница проекта](https://sulinetz.github.io/frameshot/) ·
[Скачать релиз](https://github.com/sulinetz/frameshot/releases/latest) ·
[Telegram @sulinetz](https://t.me/sulinetz) ·
[Windows](docs/WINDOWS.md) ·
[Changelog](CHANGELOG.md)

## Содержание

- [Что умеет FrameShot](#что-умеет-frameshot)
- [Быстрый старт](#быстрый-старт)
- [Звук и внешний дубляж](#звук-и-внешний-дубляж)
- [Нейросети и поиск без речи](#нейросети-и-поиск-без-речи)
- [Процессор и видеокарта](#процессор-и-видеокарта)
- [Настройки и переменные](#настройки-и-переменные)
- [Тесты и структура](#тесты-и-структура)
- [Лицензия и авторство](#лицензия-и-авторство)

## Что умеет FrameShot

| Возможность | Как работает |
|---|---|
| **Стримы и реакции (ROI)** | Автопоиск или ручная разметка вебки и окна фильма/игры мышкой прямо на кадре — лицо крупно сверху/снизу, контент не обрезается. |
| **Фильмы и автообрезка полос** | `ffmpeg cropdetect` сам срезает чёрные киношные поля до кадрирования; поддерживается внешний русский дубляж `.ac3`/`.mka` со сдвигом. |
| **Экшен-режим без речи** | Находит яркие моменты по движению в кадре и пикам громкости — Whisper можно не запускать. |
| **YouTube Heatmap + ИИ** | Усиливает выбор моментов по графику пересмотров (`Most Replayed`). Опционально подключаются **OpenRouter**, **Polza.ai**, **DeepSeek** и **Gemini** (свои теги и настроения). |
| **Короткие петли `WebM` / `GIF`** | Нарезка от 3 с, быстрый экспорт любого клипа в бесшовный цикл `WebM` (без звука) или `GIF` в 1 клик. |
| **Караоке-субтитры** | Подсветка слов, 24+ шрифтов и свои `.ttf`/`.otf`, защита длинных слов от вылета за край, правка слов и экспорт `ASS` / `SRT`. |
| **Реклама и промо-футажи** | Баннеры, видео и GIF с хромакеем (`green`/`black`), наложением поверх/снизу и вставкой с паузой клипа на таймлайне. |
| **Пакетная работа и отсмотр** | Профили в 1 клик, свои пресеты, очередь до 20 ссылок, мультизагрузка файлов, пакетный перерендер и клавиатурный отсмотр (`←/→`, `Пробел`, `E`, `Del`). |
| **Прямой эфир и GPU** | Нарезка Twitch/YouTube стримов на лету, CUDA-декодирование и NVENC, живые датчики CPU/GPU/ENC, светлая и тёмная темы. |

<p align="center">
  <img src="docs/screenshots/vertcut-home.png" alt="Главный экран FrameShot" width="49%">
  <img src="docs/screenshots/vertcut-results.png" alt="Готовые клипы FrameShot" width="49%">
</p>

<p align="center">
  <img src="docs/screenshots/vertcut-editor.png" alt="Редактор клипа FrameShot" width="76%">
</p>

## Быстрый старт

### Вариант 1: готовая сборка для Windows
Скачайте последний ZIP-архив из [GitHub Releases](https://github.com/sulinetz/frameshot/releases/latest), распакуйте и запустите `FrameShot.exe`.

### Вариант 2: из исходников (1 клик на Windows)
Нужен **Python 3.11–3.13 x64** и ~2 ГБ на диске:

```bat
run_windows.bat
```

Скрипт сам создаст `.venv-win`, установит зависимости и откроет окно приложения.

### Вариант 3: вручную (Windows / macOS / Linux)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-desktop.txt
.\.venv\Scripts\python.exe desktop\main.py
```

Только веб-сервер (`http://127.0.0.1:8765`):

```powershell
.\.venv-win\Scripts\python.exe -m vertcut --port 8765
```

## Звук и внешний дубляж

Поддерживается сценарий «оригинал на другом языке + русская дорожка отдельным файлом» (`.ac3`, `.mka`, `.mkv`, `.mp3`, `.flac`, `.aac` и др.):

1. Загрузите видео и подключите файл дубляжа в мастере или на главном экране.
2. При необходимости выберите нужную дорожку внутри контейнера и подправьте сдвиг в секундах.
3. FrameShot заменит звук в клипах, снимет субтитры именно с русской озвучки и сохранит синхронизацию при склейках пауз и ускорении.

## Нейросети и поиск без речи

- **По умолчанию (офлайн, бесплатно):** анализ речи, пауз, громкости и эмоций + `YouTube Heatmap`.
- **Экшен / без речи (`select="action"`):** отбирает динамичные сцены по движению в кадре и аудиопикам без запуска Whisper.
- **Нейросети (опционально):** в `Настройки → Нейросеть` можно указать свой ключ **OpenRouter**, **Polza.ai**, **DeepSeek** или **Gemini** (ключи лежат только локально на вашем диске). При любой ошибке срабатывает откат на локальный отбор.

## Процессор и видеокарта

При наличии видеокарты NVIDIA используйте CUDA для распознавания речи (Whisper `float16`) и NVENC для рендера:

```powershell
.\.venv-win\Scripts\python.exe tools\enable_cuda.py
```

Если GPU или драйвера нет, рендер автоматически откатывается на `libx264` (`cpu`/`int8`).

## Настройки и переменные

| Переменная | По умолчанию | Назначение |
|---|---|---|
| `VERTCUT_DATA` | `%APPDATA%\FrameShot` | база данных, настройки и модели |
| `VERTCUT_PROJECTS` | `<данные>/projects` | папка тяжёлых проектов (можно вынести на другой диск) |
| `VERTCUT_TEMP` | рядом с проектами | временные файлы ffmpeg и загрузок |
| `VERTCUT_MAX_UPLOAD_GB` | `0` (без лимита) | ограничение размера загружаемого файла |
| `VERTCUT_DEVICE` | `auto` | `auto` / `cuda` / `cpu` |
| `VERTCUT_PORT` | `8765` | порт локального сервера |

## Тесты и структура

```text
vertcut/    FastAPI, анализ, Whisper, кадрирование, субтитры, рендер FFmpeg
web/        веб-интерфейс (мастер, живой редактор, отсмотр, темы)
desktop/    настольное окно pywebview и упаковка
assets/     шрифты, иконки FrameShot, YuNet
tests/      автотесты pytest
docs/       лендинг на GitHub Pages и документация
```

Запуск автотестов:

```powershell
.\.venv-win\Scripts\python.exe -m pytest tests -q
```

Результат: **499 passed, 4 skipped** (включая реальные прогоны FFmpeg и проверки API).

## Лицензия и авторство

**FrameShot** разработан [@sulinetz](https://t.me/sulinetz). Исходники и лицензионные условия описаны в [`LICENSE`](LICENSE) и [`NOTICE.md`](NOTICE.md); сторонние библиотеки — в [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
