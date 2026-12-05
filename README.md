<p align="right"><strong>English</strong> | <a href="README.ru.md">Русский</a></p>

<p align="center">
  <img src="docs/brand.png" alt="FrameShot" width="84" />
</p>

<h1 align="center">FrameShot</h1>

<p align="center">
  <b>One long video → dozens of vertical clips, a 10-minute 16:9 highlight recap, WebM/GIF loops, and TikTok auto-posting.</b><br>
  A free local alternative to Opus Clip and Vizard: no cloud uploads, no monthly subscriptions, no watermarks, running on your own GPU.
</p>

<p align="center">
  <a href="https://sulinetz.github.io/frameshot/"><img src="https://img.shields.io/badge/Website-frameshot-2563eb?style=flat-square" alt="Website"></a>
  <a href="https://github.com/sulinetz/frameshot/releases/latest"><img src="https://img.shields.io/github/v/release/sulinetz/frameshot?style=flat-square&color=0ea5e9&label=Release" alt="Release"></a>
  <a href="https://boosty.to/frameshot/donate"><img src="https://img.shields.io/badge/Boosty-Donate-f15f2c?style=flat-square" alt="Boosty Donate"></a>
  <a href="https://t.me/sulinetz"><img src="https://img.shields.io/badge/Telegram-@sulinetz-26A5E4?style=flat-square&logo=telegram&logoColor=white" alt="Telegram @sulinetz"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/CUDA%20%7C%20NVENC-GPU-10b981?style=flat-square" alt="CUDA">
  <a href="https://github.com/sulinetz/frameshot/stargazers"><img src="https://img.shields.io/github/stars/sulinetz/frameshot?style=flat-square&color=8b5cf6" alt="Stars"></a>
</p>

<p align="center">
  <img src="docs/github/demo.gif" alt="FrameShot Demo: 16:9 to 9:16" width="82%">
</p>

---

<p align="center">
  <a href="https://sulinetz.github.io/frameshot/">Project Page</a> ·
  <a href="https://github.com/sulinetz/frameshot/releases/latest">Download Release</a> ·
  <a href="https://t.me/sulinetz">Telegram @sulinetz</a> ·
  <a href="docs/WINDOWS.md">Windows Guide</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

## Contents

- [FrameShot vs Cloud Clippers](#frameshot-vs-cloud-clippers-opus-clip--vizard)
- [What FrameShot Can Do](#what-frameshot-can-do)
- [Quick Start](#quick-start)
- [TikTok Auto-Posting](#tiktok-auto-posting)
- [Audio & External Dubbing](#audio--external-dubbing)
- [AI & Speechless Detection](#ai--speechless-detection)
- [CPU & GPU Acceleration](#cpu--gpu-acceleration)
- [Settings & Environment Variables](#settings--environment-variables)
- [Tests & Structure](#tests--structure)
- [Support the Project](#support-the-project)
- [License & Author](#license--author)

## FrameShot vs Cloud Clippers (Opus Clip / Vizard)

| Feature | FrameShot (Local) | Cloud Clippers (Opus Clip / Vizard) |
|---|---|---|
| **Price & Subscriptions** | **100% Free**, no watermarks, no minute limits | $15–$30+/month, credit burn & export limits |
| **Privacy & Offline Mode** | **100% local** on your PC/GPU (works completely offline) | Videos uploaded to third-party cloud servers |
| **Source File Size** | **Unlimited** (multi-hour 10+ GB movies & VODs) | Strict file size & duration caps per tier |
| **Local LLMs & Own Keys** | **Ollama / LM Studio** (free) or your own DeepSeek / Gemini / OpenRouter / Polza.ai keys | Locked to proprietary cloud models |
| **External Dubbing** | **Built-in** (`.ac3`, `.mka`, `.mkv`, etc. with offset sync & ASR from dub track) | Not supported |
| **WebM / GIF Loops** | **1-click seamless loops** from 3 s (muted WebM / GIF) | Usually MP4 only |

## What FrameShot Can Do

| Feature | How it works |
|---|---|
| **Highlight / Recap Mode (16:9)** | Compresses a 2-hour movie, stream, or podcast into a 5–15 min chronological highlight with smooth `xfade`/`acrossfade` transitions, sidechain music auto-ducking, `±1s` scene trimming, transcript search, YouTube chapters, and CMX 3600 `.edl` export for DaVinci Resolve / Premiere Pro. |
| **Custom AI Context** | Describe the genre, humor, or tone of your video (with quick presets & saved history) so DeepSeek / Gemini / local LLMs pick better scenes and generate matching titles, descriptions, and tags. |
| **AI Titles & Descriptions** | 1-click generation of 4 title variants, video description, and hashtags based on the selected scenes and your custom context. |
| **Streams & Reactions (ROI)** | Auto-detect or manually draw bounding boxes for your webcam and game/movie window — keeps the speaker framed at the top or bottom without cropping the action. |
| **Movies & Auto Bar Crop** | `ffmpeg cropdetect` automatically removes black cinema bars before reframing; supports external dubbing audio tracks (`.ac3`/`.mka`) with offset sync. |
| **Action Mode (No Speech)** | Finds high-energy scenes via frame motion and audio peaks — no Whisper transcription required. |
| **YouTube Heatmap + AI** | Boosts clip selection using YouTube's `Most Replayed` graph. Optionally connects **OpenRouter**, **Polza.ai**, **DeepSeek**, **Gemini**, or local **Ollama / LM Studio**. |
| **Short `WebM` / `GIF` Loops** | Clips starting at 3 s with 1-click export to seamless muted `WebM` or `GIF` loops. |
| **Karaoke Subtitles** | Word-by-word highlighting, 24+ built-in fonts plus custom `.ttf`/`.otf`, long-word overflow protection, inline word editing, and `ASS` / `SRT` export. |
| **Ads & Promo Overlays** | Banners, video overlays, and chromakey GIFs (`green`/`black`) overlaid or inserted into the timeline with pause. |
| **TikTok Auto-Posting** | Publish queue via **TikTok Studio** in your own Chrome/Edge: log in once, automatic series tags (`#s1se2_1`), scheduling up to 10 days ahead, slot calendar, CAPTCHA pause, and retries. |
| **Batch Queue & Notifications** | 1-click profiles, custom presets, queue up to 20 URLs, multi-file upload, batch rerender, keyboard review (`←/→`, `Space`, `E`, `Del`), completion chime, **Telegram** notifications, and **RU / EN** UI switcher. |
| **Livestream & GPU** | Clip Twitch/YouTube streams live on the fly, CUDA decoding & NVENC encoding, live CPU/GPU/ENC monitors, light & dark themes. |

<p align="center">
  <img src="docs/screenshots/vertcut-home.png" alt="FrameShot Home Screen" width="49%">
  <img src="docs/screenshots/vertcut-results.png" alt="FrameShot Results" width="49%">
</p>

<p align="center">
  <img src="docs/screenshots/vertcut-editor.png" alt="FrameShot Clip Editor" width="76%">
</p>

## Quick Start

### Option 1: Standalone Windows Build
Download the latest ZIP archive from [GitHub Releases](https://github.com/sulinetz/frameshot/releases/latest), extract it, and run `FrameShot.exe`.

### Option 2: From Source (1-Click on Windows)
Requires **Python 3.11–3.13 x64** and ~2 GB of disk space:

```bat
run_windows.bat
```

The script automatically creates `.venv-win`, installs dependencies, and opens the desktop app.

### Option 3: Manual (Windows / macOS / Linux)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-desktop.txt
.\.venv\Scripts\python.exe desktop\main.py
```

Web server only (`http://127.0.0.1:8765`):

```powershell
.\.venv-win\Scripts\python.exe -m vertcut --port 8765
```

## TikTok Auto-Posting

FrameShot can not only clip videos, but also **upload ready clips to TikTok** using your own browser and TikTok Studio — no API keys and no password sharing.

| Feature | How it works |
|---|---|
| **Sign in once** | Click "Log in via Chrome" to open system Chrome or Edge with a separate local profile. Your session stays strictly on your disk (`%APPDATA%\FrameShot\tiktok_profile`), or you can paste cookies JSON. |
| **Clip queue** | Select clips (or a finished Highlight) → "Queue to TikTok". Specify series & starting part number — tags like `#s1se2`, `#s1se2_1`, or `#ч1` are added automatically. |
| **Up to 10 days ahead** | Schedule mode: default slots `14:00` and `19:00`, ±12 min jitter, 5 min step. Clips beyond TikTok's 10-day window wait in `Waiting window` and enqueue automatically. |
| **Captions & hashtags** | Template variables `{title}`, `{hook}`, `{series}`, `{part}`, `{tag}`, `{tags}`, fixed hashtags, up to 20 tags, max 4000 chars. |
| **Batch upload** | "Start Upload" opens Chrome and uploads up to 20 clips per run (45 s cooldown). Minimizable; auto-restores if TikTok asks for CAPTCHA or re-login. |

> **Note:** This uses browser automation rather than an official TikTok API. FrameShot never stores your password — only the local browser profile and cookies.

## Audio & External Dubbing

Supports "foreign original video + separate dubbed audio track" (`.ac3`, `.mka`, `.mkv`, `.mp3`, `.flac`, `.aac`, etc.):

1. Load the video and attach the dubbing file in the wizard or on the home screen.
2. Pick the desired audio stream inside the container and adjust the offset in seconds if needed.
3. FrameShot replaces the clip audio, transcribes subtitles directly from the dubbed track, and keeps sync across jump-cuts and speed changes.

## AI & Speechless Detection

- **Default (offline, free):** speech, pause, volume, and emotion analysis + `YouTube Heatmap`.
- **Action / No Speech (`select="action"`):** detects dynamic scenes via frame motion and audio peaks without running Whisper.
- **LLMs (optional):** in `Settings → AI`, add your own key for **OpenRouter**, **Polza.ai**, **DeepSeek**, or **Gemini**, or connect local **Ollama / LM Studio** with zero API keys (keys stay strictly on your disk). Falls back to local heuristics on any error.

## CPU & GPU Acceleration

With an NVIDIA GPU, enable CUDA for speech recognition (Whisper `float16`) and NVENC for fast rendering:

```powershell
.\.venv-win\Scripts\python.exe tools\enable_cuda.py
```

Without a GPU or driver, rendering automatically falls back to `libx264` (`cpu`/`int8`).

## Settings & Environment Variables

| Variable | Default | Purpose |
|---|---|---|
| `FRAMESHOT_DATA` | `%APPDATA%\FrameShot` | database, settings, and models |
| `FRAMESHOT_PROJECTS` | `<data>/projects` | heavy project files (can be moved to another drive) |
| `FRAMESHOT_TEMP` | next to projects | temporary ffmpeg and download files |
| `FRAMESHOT_MAX_UPLOAD_GB` | `0` (unlimited) | max upload file size limit |
| `FRAMESHOT_DEVICE` | `auto` | `auto` / `cuda` / `cpu` |
| `FRAMESHOT_PORT` | `8765` | local server port |

Legacy `VERTCUT_*` variable names remain supported for backward compatibility: if `FRAMESHOT_*` is unset, the app falls back to `VERTCUT_*` and logs a one-time warning.

## Tests & Structure

```text
vertcut/    FastAPI, analysis, Whisper, reframing, subtitles, FFmpeg render
web/        Web UI (wizard, live editor, review, RU/EN i18n, themes)
desktop/    pywebview desktop shell & packaging
assets/     fonts, FrameShot icons, YuNet face detector
tests/      pytest / unittest test suite
docs/       GitHub Pages landing & documentation
```

Run tests:

```powershell
.\.venv-win\Scripts\python.exe -m pytest tests -q
```

## Support the Project

If FrameShot saves you time, you can support development:
- **Boosty (cards worldwide & RU):** [boosty.to/frameshot](https://boosty.to/frameshot/donate)
- **USDT (TRC-20 / Tron):** `TWLVMzu3WeXdoNQXwMpwZrRwSgKgct5aje`
- **DonationAlerts:** [Send a tip](https://www.donationalerts.com/gateway/trampoline/dalinkuserpage/474120/url?signature=0e6e2041169c2f895b18cb6fbaf6ff92eadb70971b2bd5bfd89da051e6575420)

## License & Author

**FrameShot** is created by [@sulinetz](https://t.me/sulinetz). Source code and licensing terms are detailed in [`LICENSE`](LICENSE) and [`NOTICE.md`](NOTICE.md); third-party libraries are listed in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

> **Disclaimer:** FrameShot is a local tool for processing your own or licensed media. Users are solely responsible for complying with copyright laws and platform terms of service when downloading, editing, or publishing videos.
