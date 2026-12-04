# FrameShot — Бесплатный Promo Kit (готовые тексты для запуска)

Всё ниже готово к копированию и публикации на площадках.

---

## 1. GitHub Topics (вставить в настройки репозитория → About → Topics)

```text
opusclip-alternative ai-video-editor youtube-shorts tiktok-automation whisper deepseek video-highlights ffmpeg python self-hosted open-source
```

---

## 2. Пост для Хабра / VC.ru / DTF (RU)

**Заголовок:**
> Как я сделал бесплатную локальную альтернативу OpusClip и Vizard: нарезка Shorts, 10-минутные хайлайты фильмов на Whisper + DeepSeek и автопостинг в TikTok

**Текст:**
Облачные сервисы для нарезки длинных видео (OpusClip, Vizard, Munch) просят \$15–30 в месяц, ставят лимиты по минутам и не всегда понимают контекст или специфический юмор. Я решил сделать полностью локальный инструмент под Windows/Python, который крутится на моей видеокарте и работает либо полностью офлайн, либо через дешёвый собственный API-ключ (DeepSeek / OpenRouter / Polza.ai / Gemini).

**Что уже умеет FrameShot:**
1. **Нарезка вертикальных клипов (9:16 / 1:1)** — умный кроп, поиск вебки и окна игры/фильма (ROI), автоудаление чёрных полос, караоке-субтитры с подсветкой слов и 24+ шрифтами.
2. **Режим «Хайлайт / Пересказ» (16:9)** — скармливаете 2-часовой фильм, стрим или подкаст, задаёте целевую длительность (например, 10 минут), а DeepSeek + аудио-динамика отбирают ключевые сцены в строгой хронологии и склеивают их с плавным crossfade. После сборки можно подрезать границы сцен на `±1 с`, выгрузить таймкоды глав для YouTube или `.edl` для DaVinci Resolve / Premiere Pro.
3. **Окно контекста для нейросети** — можно прямо написать: *«Это аниме-пародия с абсурдным юмором и фансервисом»*, и модель учитывает это при отборе сцен, выборе тегов и генерации заголовков/описаний.
4. **Автопостинг в TikTok** — очередь публикаций через собственный браузер и TikTok Studio (отложка до 10 дней, календарь слотов, нумерация серий `#s1se2_1`).
5. **Удобства для потока** — пакетная очередь до 20 ссылок, поиск по расшифровке, фоновая музыка с автоприглушением на речи (ducking) и уведомления в Telegram по завершении рендера.

- **GitHub:** https://github.com/sulinetz/frameshot
- **Скачать готовый `.exe` (Windows):** https://github.com/sulinetz/frameshot/releases/latest
- **Лендинг:** https://sulinetz.github.io/frameshot/

Буду рад звёздочкам на GitHub и фидбеку в Issues!

---

## 3. Пост для Reddit (`r/opensource`, `r/selfhosted`, `r/NewTubers`, `r/LocalLLaMA`) & Hacker News (`Show HN`)

**Title (`Show HN` / `r/opensource`):**
> Show HN: FrameShot – Free, local open-source OpusClip alternative (Shorts, 16:9 movie/stream highlights via Whisper + DeepSeek, TikTok scheduler)

**Body:**
I built **FrameShot**, a free, open-source desktop/web app (Python + FastAPI + FFmpeg + Faster-Whisper) that turns long videos, movies, and livestreams into either vertical Shorts/Reels/TikToks or chronological 16:9 highlight recaps — running locally on your GPU without subscriptions or watermarks.

**Key features:**
- **Vertical Clipping (9:16 / 1:1):** Smart face/ROI framing for streams & reactions, automatic black-bar crop, animated karaoke subtitles (24+ fonts, ASS/SRT export), action-mode without speech.
- **16:9 Highlight / Recap Mode:** Feed a 2-hour movie or stream, set target length (e.g. 10 min), and DeepSeek / Gemini / OpenRouter (or local heuristics) picks key scenes chronologically, stitches them with audio/video crossfades + sidechain music ducking, and exports YouTube chapters + CMX 3600 `.edl` for DaVinci Resolve / Premiere.
- **Custom LLM Context:** Tell the AI the genre/tone (e.g. *"anime parody, keep absurd humor"*) so it selects better scenes and writes matching titles/descriptions.
- **Built-in TikTok Studio Scheduler:** Queue clips with your own Chrome session (up to 10 days ahead, series numbering).

Repo: https://github.com/sulinetz/frameshot  
Windows release: https://github.com/sulinetz/frameshot/releases/latest  

Happy to answer questions about the FFmpeg/Whisper/DeepSeek pipeline!

---

## 4. Product Hunt (поля запуска)

- **Tagline (до 60 символов):** `Free local OpusClip alternative: Shorts & 16:9 AI highlights`
- **Description:** Turn long streams, podcasts, and movies into viral Shorts with karaoke subtitles or chronological 10-minute 16:9 highlight recaps — 100% locally on your GPU with Whisper, DeepSeek, EDL export, and TikTok scheduling. Zero subscriptions, zero watermarks.

---

## 5. Сценарии для 3 коротких роликов (Shorts / Reels / TikTok)

### Ролик 1: «Сжал 2-часовой фильм в 10 минут»
- **Хук (0–3 с):** «Как сжать 2-часовой фильм или стрим в 10-минутный пересказ за пару кликов и 0 рублей?»
- **Показ (3–25 с):** Запись экрана: вставляете ссылку/файл в FrameShot → режим «Хайлайт / Пересказ» → ставите `10 мин` → пишете контекст для DeepSeek → показываете готовый плеер, подрезку `±1 с` и экспорт глав для YouTube.
- **CTA (25–30 с):** «Программа бесплатная и с открытым кодом — ссылка на GitHub в шапке профиля / закреплённом комментарии».

### Ролик 2: «Хватит платить \$29/мес за OpusClip»
- **Хук (0–3 с):** «Я перестал платить за OpusClip и Vizard — вот бесплатная замена прямо на ПК».
- **Показ (3–25 с):** Вставляете видео → выбираете макет стрима (вебка снизу) → включаете караоке-субтитры → получаете 10 готовых клипов без водяных знаков + автопостинг в TikTok.
- **CTA:** «Называется FrameShot, качается с GitHub за минуту».

### Ролик 3: «Фишка с контекстом для нейросети»
- **Хук (0–3 с):** «Почему нейросети плохо режут аниме и мемы — и как я это починил».
- **Показ (3–20 с):** Показываете поле «Контекст для нейросети» на 4-м шаге: вписываете жанр и стиль → DeepSeek сразу понимает, какие сцены смешные, и генерирует точные заголовки и хэштеги.

---

## 6. Шаблон письма микроблогерам на YouTube / в Telegram (аутрич)

### На русском:
> Привет! Слежу за твоими разборами ИИ-инструментов. Сделал бесплатную open-source программу для Windows (**FrameShot**) — локальную замену OpusClip без подписок и водяных знаков.
> Умеет: резать стримы/подкасты в Shorts с караоке-субтитрами, сжимать 2-часовые фильмы и стримы в 10-минутные хайлайты через Whisper + DeepSeek (с экспортом в DaVinci/Premiere EDL) и автопостить в TikTok.
> Если интересно снять короткий обзор или шортс — вот GitHub и готовый `.exe`: https://github.com/sulinetz/frameshot

### In English:
> Hey! Love your AI tool breakdowns. I built a free, open-source Windows app called **FrameShot** — a local alternative to OpusClip/Vizard with no subscriptions or watermarks.
> It turns long streams/podcasts/movies into vertical Shorts with karaoke captions OR chronological 10-minute 16:9 highlight recaps using Whisper + DeepSeek (plus `.edl` export for Resolve/Premiere and TikTok scheduling).
> Thought it might make a cool video for your channel! Repo & `.exe` release: https://github.com/sulinetz/frameshot

---

## 7. Текст для AlternativeTo и каталогов AI-инструментов

- **Name:** FrameShot
- **Alternatives to:** OpusClip, Vizard, Munch, Klap, CapCut
- **License:** Open Source (Free)
- **Short summary:** Local Windows & Python app that converts long videos, streams, and movies into vertical Shorts/Reels/TikToks with karaoke subtitles or chronological 16:9 highlight recaps using Faster-Whisper, FFmpeg, and DeepSeek/Gemini. Includes `.edl` export, YouTube chapters, and TikTok Studio scheduling.
