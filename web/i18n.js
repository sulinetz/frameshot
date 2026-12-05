/* Runtime RU / EN UI switcher for FrameShot */
(function () {
  const STORAGE_KEY = "vertcut.lang";

  function detectLang() {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === "ru" || saved === "en") return saved;
    const nav = (navigator.language || "en").toLowerCase();
    return nav.startsWith("ru") || nav.startsWith("uk") || nav.startsWith("be") ? "ru" : "en";
  }

  const EN = {
    "Новый проект": "New Project",
    "Прямой эфир": "Livestream",
    "Автопостинг TikTok": "TikTok Auto-Post",
    "Настройки": "Settings",
    "Папка проектов": "Projects Folder",
    "Светлая тема": "Light Theme",
    "Тёмная тема": "Dark Theme",
    "История": "History",
    "Доступно обновление": "Update available",
    "Скачать с GitHub": "Download from GitHub",
    "Проверка движка…": "Checking engine…",
    "Всё обрабатывается локально на этом компьютере. Видео никуда не отправляется.": "Everything runs locally on your PC. Videos are never uploaded.",
    "Создал @sulinetz · Telegram": "Built by @sulinetz · Telegram",
    "Поддержать проект · Чаевые": "Support project · Tips",
    "Вставьте ссылку на видео — или перетащите файл": "Paste a video link — or drag & drop a file",
    "Сделаем нарезку": "Let's cut",
    "Далее": "Next",
    "Назад": "Back",
    "Сделать нарезки": "Create Clips",
    "Собрать хайлайт": "Build Highlight",
    "Отмена": "Cancel",
    "Отменить": "Cancel",
    "Скачать всё": "Download All",
    "Скачать хайлайт": "Download Highlight",
    "Открыть папку": "Open Folder",
    "Новый": "New",
    "Удалить": "Delete",
    "Источник": "Source",
    "Кадр": "Frame",
    "Субтитры": "Subtitles",
    "Нарезка": "Cutting",
    "Режим работы": "Mode",
    "Нарезка клипов": "Clip Slicing",
    "Хайлайт / Пересказ": "Highlight / Recap",
    "Собирает один ролик из самых важных сцен в хронологии (оригинальное соотношение сторон, плавные склейки).": "Compiles one video from key scenes chronologically (original aspect ratio, smooth crossfades).",
    "Режет видео на отдельные вертикальные или квадратные клипы.": "Cuts video into vertical or square short clips.",
    "Целевая длительность хайлайта": "Target highlight duration",
    "Фокус / что выделять": "Focus / what to highlight",
    "Склейки между сценами": "Scene transitions",
    "Плавный переход (0.35 с)": "Smooth crossfade (0.35 s)",
    "Мягкий переход (0.6 с)": "Soft crossfade (0.6 s)",
    "Жёсткая склейка (без перехода)": "Hard cut (no transition)",
    "Кто выбирает сцены": "Who picks scenes",
    "Кто выбирает моменты": "Who picks moments",
    "Распознавание речи": "Speech Recognition",
    "Язык речи": "Speech Language",
    "Определить автоматически": "Auto-detect",
    "Русский": "Russian",
    "Украинский": "Ukrainian",
    "Английский": "English",
    "Немецкий": "German",
    "Испанский": "Spanish",
    "Учитывать аудио-пики и экшен (если мало диалогов)": "Include audio peaks & action (for low-dialogue scenes)",
    "Контекст для нейросети": "AI Context",
    "Недавние контексты…": "Recent contexts…",
    "Аниме / пародия": "Anime / Parody",
    "Игровой стрим": "Gaming Stream",
    "Фильм / сюжет": "Movie / Story",
    "Подкаст / интервью": "Podcast / Interview",
    "Отобранные сцены (хронология)": "Selected scenes (chronological)",
    "Пересобрать хайлайт": "Rebuild Highlight",
    "Главы (YouTube)": "Chapters (YouTube)",
    "Экспорт EDL": "Export EDL",
    "Заголовки (AI)": "Titles (AI)",
    "Найти": "Search",
    "В клип": "To Clip",
    "+ В хайлайт": "+ Add Scene",
    "Сколько нарезок": "Number of clips",
    "Длительность клипа": "Clip duration",
    "Что делать": "Selection mode",
    "Умные моменты": "Smart moments",
    "Экшен / без речи (аниме, игры)": "Action / no speech (anime, games)",
    "Просто порезать": "Even split",
    "Порядок экспорта": "Export order",
    "По хронологии": "Chronological",
    "Топ моменты": "Top score",
    "Минимальная оценка": "Minimum score",
    "Любая": "Any",
    "Настроения": "Moods",
    "Выбрать все": "Select all",
    "Снять выделение": "Clear selection",
    "Быстрый отсмотр (клавиши)": "Quick review (hotkeys)",
    "Все клипы в TikTok": "Send all to TikTok",
    "Применить к выбранным": "Apply to selected",
    "Удалить выбранные": "Delete selected",
    "В очередь TikTok": "Queue to TikTok",
    "пакет ссылок": "batch URLs",
    "загрузить файл": "upload file",
    "Telegram-бот токен": "Telegram Bot Token",
    "Telegram Chat ID": "Telegram Chat ID",
    "Крипта · USDT (TRC-20 / Tron)": "Crypto · USDT (TRC-20 / Tron)",
    "Скопировать адрес": "Copy address",
    "Поиск по расшифровке фильма / стрима…": "Search transcript…",
    "Например: это аниме про юмор, высмеивание типичных сюжетов и фансервис — подбирай заголовки, теги и моменты в этом духе…": "E.g.: anime parody with absurd humor — pick matching titles, tags and scenes…"
  };

  let currentLang = detectLang();

  function translateNode(root) {
    if (!root || currentLang !== "en") return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
    let node;
    while ((node = walker.nextNode())) {
      const parent = node.parentElement;
      if (!parent || parent.tagName === "SCRIPT" || parent.tagName === "STYLE") continue;
      const raw = node.nodeValue;
      const trimmed = raw.trim();
      if (!trimmed) continue;
      if (EN[trimmed]) {
        if (!parent.dataset.ruText) parent.dataset.ruText = raw;
        node.nodeValue = raw.replace(trimmed, EN[trimmed]);
      }
    }
    if (root.querySelectorAll) {
      root.querySelectorAll("[placeholder]").forEach((el) => {
        const ph = el.getAttribute("placeholder");
        if (ph && EN[ph]) {
          if (!el.dataset.ruPlaceholder) el.dataset.ruPlaceholder = ph;
          el.setAttribute("placeholder", EN[ph]);
        }
      });
      root.querySelectorAll("[title]").forEach((el) => {
        const t = el.getAttribute("title");
        if (t && EN[t]) {
          if (!el.dataset.ruTitle) el.dataset.ruTitle = t;
          el.setAttribute("title", EN[t]);
        }
      });
    }
  }

  function restoreRussian(root) {
    if (!root || !root.querySelectorAll) return;
    root.querySelectorAll("[data-ru-text]").forEach((el) => {
      if (el.childNodes.length === 1 && el.childNodes[0].nodeType === 3) {
        el.childNodes[0].nodeValue = el.dataset.ruText;
      }
    });
    root.querySelectorAll("[data-ru-placeholder]").forEach((el) => {
      el.setAttribute("placeholder", el.dataset.ruPlaceholder);
    });
    root.querySelectorAll("[data-ru-title]").forEach((el) => {
      el.setAttribute("title", el.dataset.ruTitle);
    });
  }

  function applyLang() {
    document.documentElement.lang = currentLang;
    const lbl = document.getElementById("langLabel");
    if (lbl) lbl.textContent = currentLang === "en" ? "Language: EN" : "Язык: RU";
    if (currentLang === "en") translateNode(document.body);
    else restoreRussian(document.body);
  }

  window.VCSetLang = function (lang) {
    currentLang = lang === "en" ? "en" : "ru";
    localStorage.setItem(STORAGE_KEY, currentLang);
    applyLang();
    if (currentLang === "ru") location.reload();
  };

  window.VCGetLang = function () { return currentLang; };

  document.addEventListener("DOMContentLoaded", () => {
    const btn = document.getElementById("langBtn");
    if (btn) {
      btn.addEventListener("click", () => {
        window.VCSetLang(currentLang === "en" ? "ru" : "en");
      });
    }
    applyLang();
    const obs = new MutationObserver((mutations) => {
      if (currentLang !== "en") return;
      mutations.forEach((m) => {
        m.addedNodes.forEach((n) => {
          if (n.nodeType === 1) translateNode(n);
        });
      });
    });
    obs.observe(document.body, { childList: true, subtree: true });
  });
})();
