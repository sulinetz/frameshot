/* FrameShot — клиент */
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

/* Схема композиции: единые границы настроек с сервером. */
let compositionSchema = null;

async function loadCompositionSchema() {
  try {
    compositionSchema = await api("/api/composition/schema");
  } catch (_) {
    compositionSchema = null;
  }
  window.VCComposition = compositionSchema;
  applyCompositionSchema(document);
}

function applyCompositionSchema(root) {
  if (!compositionSchema) return;
  const byKey = {};
  (compositionSchema.settings || []).forEach((item) => { byKey[item.key] = item; });
  $$("[data-schema]", root || document).forEach((el) => {
    const item = byKey[el.dataset.schema];
    if (!item) return;
    const scale = Number(el.dataset.schemaScale || 1) || 1;
    if (item.min != null) el.min = String(item.min * scale);
    if (item.max != null) el.max = String(item.max * scale);
    if (item.step != null) el.step = String(item.step * scale);
    if (item.hint && !el.title) el.title = item.hint;
    const label = item.label || el.dataset.schema;
    el.setAttribute("aria-label", label);
  });
}

const CROP_SMOOTH_LABELS = { off: "Выкл", normal: "Обычное", strong: "Сильное" };
function cropSmoothChoices() {
  const item = compositionSchema && (compositionSchema.settings || []).find((s) => s.key === "crop_smooth");
  const list = (item && Array.isArray(item.choices) && item.choices.length)
    ? item.choices
    : ["off", "normal", "strong"];
  return list.map((v) => [v, CROP_SMOOTH_LABELS[v] || v]);
}

window.VCApplySchema = () => applyCompositionSchema(document);
window.VCLoadSchema = loadCompositionSchema;

const esc = (s) =>
  String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// Какой экран создания клипов выбран в настройках.
const wizardInterface = () => (localStorage.getItem("vertcut.interface") || "wizard") === "wizard";

const fmtDur = (sec) => {
  sec = Math.max(0, Math.round(sec || 0));
  const m = Math.floor(sec / 60), s = sec % 60;
  return `${m}:${String(s).padStart(2, "0")}`;
};

const fmtTime = (sec) => {
  sec = Math.max(0, Math.round(sec || 0));
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = sec % 60;
  return h > 0
    ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`
    : `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
};

const plural = (n, one, few, many) => {
  const m10 = n % 10, m100 = n % 100;
  if (m10 === 0 || (m10 >= 5 && m10 <= 9) || (m100 >= 11 && m100 <= 14)) return many;
  if (m10 === 1) return one;
  return few;
};

const ICONS = {
  play: '<svg viewBox="0 0 24 24" fill="white"><path d="M8 5.14v13.72c0 .8.87 1.3 1.56.9l11.2-6.86a1.05 1.05 0 0 0 0-1.8L9.56 4.24A1.05 1.05 0 0 0 8 5.14z"/></svg>',
  download: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12m0 0 4-4m-4 4-4-4M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2"/></svg>',
  edit: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/></svg>',
  copy: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>',
  trash: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2m3 0v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/></svg>',
  zip: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 8v13H3V8M1 3h22v5H1zM10 12h4"/></svg>',
  close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>',
  back: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 12H5m7-7-7 7 7 7"/></svg>',
  folder: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/></svg>',
  spark: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v3m0 12v3M3 12h3m12 0h3M5.6 5.6l2.1 2.1m8.6 8.6 2.1 2.1m0-12.8-2.1 2.1M7.7 16.3l-2.1 2.1"/></svg>'
};

const ACCENT_OPTIONS = [
  ["yellow", "#FFE24A", "Жёлтый"], ["gold", "#FFC53D", "Золото"],
  ["orange", "#FF8A3D", "Оранжевый"], ["coral", "#FF6B6B", "Коралл"],
  ["red", "#FF3D57", "Красный"], ["rose", "#FF5C8A", "Роза"],
  ["pink", "#FF6BD6", "Розовый"], ["magenta", "#E84BFF", "Маджента"],
  ["violet", "#B36BFF", "Фиолетовый"], ["purple", "#8B5CF6", "Пурпур"],
  ["indigo", "#6B7CFF", "Индиго"], ["blue", "#3D8BFF", "Синий"],
  ["sky", "#3DC8FF", "Небесный"], ["cyan", "#6BE8FF", "Циан"],
  ["teal", "#2DE0C8", "Бирюза"], ["mint", "#6BFFB0", "Мята"],
  ["green", "#6BFF8C", "Зелёный"], ["lime", "#C6FF4A", "Лайм"],
  ["peach", "#FFB38A", "Персик"], ["lavender", "#C9B6FF", "Лаванда"],
  ["white", "#FFFFFF", "Белый"]
];
const ACCENT_HEX = Object.fromEntries(ACCENT_OPTIONS.map(([k, c]) => [k, c]));

function swatchesHTML(selected) {
  return ACCENT_OPTIONS.map(([key, color, label]) =>
    `<button class="swatch ${selected === key ? "active" : ""}" data-val="${key}" style="background:${color}" title="${label}"></button>`
  ).join("");
}

const BUNDLED_FONT_OPTIONS = [
  { key: "montserrat", label: "Montserrat", group: "База" },
  { key: "inter", label: "Inter Black", group: "База" },
  { key: "manrope", label: "Manrope ExtraBold", group: "База" },
  { key: "robotocond", label: "Roboto Condensed", group: "База" },
  { key: "lato", label: "Lato Black", group: "База" },
  { key: "ptsans", label: "PT Sans Narrow", group: "Узкие" },
  { key: "oswald", label: "Oswald", group: "Узкие" },
  { key: "rubik", label: "Rubik ExtraBold", group: "Плотные" },
  { key: "exo2", label: "Exo 2", group: "Плотные" },
  { key: "unbounded", label: "Unbounded", group: "Плотные" },
  { key: "russo", label: "Russo One", group: "Акцентные" },
  { key: "play", label: "Play", group: "Акцентные" },
  { key: "philosopher", label: "Philosopher", group: "Акцентные" },
  { key: "yeseva", label: "Yeseva One", group: "Акцентные" },
  { key: "comfortaa", label: "Comfortaa", group: "Акцентные" },
  { key: "caveat", label: "Caveat", group: "Акцентные" },
  { key: "golos", label: "Golos Text", group: "CapCut" },
  { key: "onest", label: "Onest", group: "CapCut" },
  { key: "marmelad", label: "Marmelad", group: "CapCut" },
  { key: "badscript", label: "Bad Script", group: "Акцентные" },
  { key: "marckscript", label: "Marck Script", group: "Акцентные" },
  { key: "ruslan", label: "Ruslan Display", group: "Акцентные" },
  { key: "stalinist", label: "Stalinist One", group: "Акцентные" },
  { key: "underdog", label: "Underdog", group: "Акцентные" }
];

const BUNDLED_GROUPS = Object.fromEntries(BUNDLED_FONT_OPTIONS.map((f) => [f.key, f.group]));
let FONT_OPTIONS = BUNDLED_FONT_OPTIONS.slice();

function fontOptionsHTML(selected) {
  const groups = [];
  FONT_OPTIONS.forEach((f) => { if (!groups.includes(f.group)) groups.push(f.group); });
  return groups.map((g) => `<optgroup label="${esc(g)}">` + FONT_OPTIONS
    .filter((f) => f.group === g)
    .map((f) => `<option value="${esc(f.key)}" ${selected === f.key ? "selected" : ""}>${esc(f.label)}</option>`)
    .join("") + "</optgroup>").join("");
}

const BUNDLED_FONT_CSS = {
  montserrat: "VCMontserrat",
  russo: "VCRusso",
  ptsans: "VCPTSans",
  lato: "VCLato",
  play: "VCPlay",
  philosopher: "VCPhilosopher",
  oswald: "VCOswald",
  robotocond: "VCRobotoCond",
  inter: "VCInter",
  rubik: "VCRubik",
  manrope: "VCManrope",
  unbounded: "VCUnbounded",
  caveat: "VCCaveat",
  yeseva: "VCYeseva",
  exo2: "VCExo2",
  comfortaa: "VCComfortaa",
  golos: "VCGolos",
  onest: "VCOnest",
  marmelad: "VCMarmelad",
  badscript: "VCBadScript",
  marckscript: "VCMarckScript",
  ruslan: "VCRuslan",
  stalinist: "VCStalinist",
  underdog: "VCUnderdog"
};
let FONT_CSS = { ...BUNDLED_FONT_CSS };

async function loadFontCatalog() {
  try {
    const data = await api("/api/fonts");
    if (!Array.isArray(data) || !data.length) return;
    FONT_OPTIONS = data.map((f) => ({
      key: f.key,
      label: f.label,
      group: f.custom ? "Мои шрифты" : (BUNDLED_GROUPS[f.key] || "Другие")
    }));
    FONT_CSS = { ...BUNDLED_FONT_CSS };
    data.forEach((f) => { if (f.css) FONT_CSS[f.key] = f.css; });
  } catch (_) { /* офлайн: остаёмся на встроенных */ }
}

function refreshFontSelects(selected, target) {
  ["#fontSelect", "#tpFont", "#edFont"].forEach((sel) => {
    const el = $(sel);
    if (!el) return;
    const value = (target && sel === target) ? selected : el.value;
    el.innerHTML = fontOptionsHTML(value);
  });
}

async function uploadFont(file) {
  if (!file) return;
  const fd = new FormData();
  fd.append("file", file);
  let entry;
  try {
    const res = await fetch("/api/fonts", { method: "POST", body: fd });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || "Не удалось загрузить шрифт");
    entry = data;
  } catch (err) {
    toast(err.message, "err");
    return;
  }
  const link = $("#customFontsCss");
  if (link) link.href = "/api/fonts.css?v=" + Date.now();
  await loadFontCatalog();
  const target = state.fontTarget || "#fontSelect";
  refreshFontSelects(entry.key, target);
  state.opts.subFont = entry.key;
  const select = $(target);
  if (select) {
    select.value = entry.key;
    select.dispatchEvent(new Event("change"));
  }
  toast(`Шрифт «${entry.label}» добавлен`);
  if (entry.has_cyrillic === false) {
    setTimeout(() => toast("В этом шрифте нет кириллицы — русские буквы могут замениться", "err"), 500);
  }
}

const SUB_POSITIONS = [
  ["bottom", "Снизу"],
  ["middle", "По центру"],
  ["top", "Сверху"]
];


const OPT_ICONS = {
  count: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 7h16M4 12h16M4 17h10"/></svg>',
  duration: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/></svg>',
  aspect: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><rect x="6" y="3" width="12" height="18" rx="2.5"/></svg>',
  frame: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8V4h4M20 8V4h-4M4 16v4h4M20 16v4h-4"/></svg>',
  subs: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="3"/><path d="M7 10h5M7 14h9"/></svg>',
  style: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 18 8.5 6 13 18M6 14h5"/><path d="M17 18v-4.5a2.5 2.5 0 0 1 5 0V18"/></svg>',
  access: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="10" width="14" height="10" rx="3"/><path d="M8 10V8a4 4 0 0 1 8 0v2"/></svg>',
};
function optIcon(name, tone) {
  return `<span class="opt-ico ${tone || "ico-purple"}">${OPT_ICONS[name] || ""}</span>`;
}

const SUB_SPEEDS = [
  ["calm", "Спокойно"],
  ["normal", "Обычно"],
  ["fast", "Быстро"]
];

// Сдвиг субтитров — в пикселях кадра 1080x1920: от нижнего края до верхнего.
const SUB_OFFSET_MIN = -1600;
const SUB_OFFSET_MAX = 1600;
const pxClamp = (value, low, high) => Math.min(high, Math.max(low, value));
const SPEED_MS = { calm: 640, normal: 440, fast: 300 };

const STYLE_PRESETS = [
  { key: "tiktok", label: "TikTok", opts: { subFont: "montserrat", subSize: 132, subPos: "bottom", subOffset: 10, accent: "yellow", uppercase: true } },
  { key: "reels", label: "Reels", opts: { subFont: "lato", subSize: 118, subPos: "middle", subOffset: 0, accent: "pink", uppercase: true } },
  { key: "soft", label: "Мягкий", opts: { subFont: "play", subSize: 110, subPos: "bottom", subOffset: 0, accent: "cyan", uppercase: false } },
  { key: "classic", label: "Классика", opts: { subFont: "ptsans", subSize: 122, subPos: "bottom", subOffset: 0, accent: "yellow", uppercase: true } },
  { key: "sport", label: "Спорт", opts: { subFont: "oswald", subSize: 132, subPos: "bottom", subOffset: 10, accent: "green", uppercase: true } },
  { key: "bold", label: "Дерзкий", opts: { subFont: "unbounded", subSize: 112, subPos: "middle", subOffset: 0, accent: "pink", uppercase: true } },
  { key: "hand", label: "Рукописный", opts: { subFont: "caveat", subSize: 152, subPos: "bottom", subOffset: 0, accent: "yellow", uppercase: false } },
  { key: "capcut", label: "CapCut", opts: { subFont: "golos", subSize: 126, subPos: "bottom", subOffset: 10, accent: "lime", uppercase: true } },
  { key: "meme", label: "Мем", opts: { subFont: "stalinist", subSize: 112, subPos: "middle", subOffset: 0, accent: "red", uppercase: true } },
  { key: "neon", label: "Неон", opts: { subFont: "onest", subSize: 124, subPos: "bottom", subOffset: 0, accent: "cyan", uppercase: true } },
  { key: "beauty", label: "Бьюти", opts: { subFont: "marmelad", subSize: 124, subPos: "bottom", subOffset: 0, accent: "pink", uppercase: false } },
  { key: "brush", label: "Кисть", opts: { subFont: "underdog", subSize: 128, subPos: "bottom", subOffset: 0, accent: "orange", uppercase: false } },
  { key: "script", label: "Скрипт", opts: { subFont: "marckscript", subSize: 142, subPos: "bottom", subOffset: 0, accent: "lavender", uppercase: false } }
];

const UNIQ_PRESETS = [
  { key: "off", label: "Без", opts: { hflip: false, tilt: 0, speed: 1, pitch: 1, jumpCuts: false, cutZoom: false } },
  { key: "mirror", label: "Зеркало", opts: { hflip: true, tilt: 0, speed: 1, pitch: 1, jumpCuts: false, cutZoom: false } },
  { key: "mirror_tilt", label: "Зеркало + наклон 0.5°", opts: { hflip: true, tilt: 0.5, speed: 1, pitch: 1, jumpCuts: false, cutZoom: false } },
  { key: "light", label: "Лёгкий динамичный", opts: { hflip: true, tilt: 0.5, speed: 1.03, pitch: 1, jumpCuts: true, cutZoom: true } },
  { key: "strong", label: "Сильный динамичный", opts: { hflip: true, tilt: 1.0, speed: 1.06, pitch: 1.01, jumpCuts: true, cutZoom: true } }
];

const AUDIO_LANG_LABELS = {
  rus: "Русский", russian: "Русский",
  jpn: "Японский", japanese: "Японский",
  eng: "Английский", english: "Английский",
  ukr: "Украинский", ukrainian: "Украинский",
  deu: "Немецкий", ger: "Немецкий",
  fra: "Французский", fre: "Французский",
  spa: "Испанский", ita: "Итальянский",
  kor: "Корейский", zho: "Китайский", chi: "Китайский"
};

function audioTrackLabel(track) {
  const lang = AUDIO_LANG_LABELS[(track.language || "").toLowerCase()] ||
    (track.language ? String(track.language).toUpperCase() : "Без языка");
  const codec = String(track.codec || "").toUpperCase();
  const channels = track.channels ? `, ${track.channels}` : "";
  return `${lang}${codec ? ` · ${codec}${channels}` : ""}${track.default ? " · по умолчанию" : ""}`;
}

const DUR_PRESETS = {
  "5-15": { min: 5, max: 15, target: 9, label: "5–15 сек" },
  "15-30": { min: 15, max: 30, target: 22, label: "15–30 сек" },
  "20-45": { min: 20, max: 45, target: 32, label: "20–45 сек" },
  "30-60": { min: 30, max: 60, target: 42, label: "30–60 сек" },
  "30-90": { min: 30, max: 90, target: 55, label: "30–90 сек" },
  "60-120": { min: 60, max: 120, target: 90, label: "1–2 мин" },
  "120-180": { min: 120, max: 180, target: 150, label: "2–3 мин" },
  "61-90": { min: 61, max: 90, target: 75, label: "61–90 сек" }
};

const WORKFLOW_PROFILES = [
  {
    key: "stream",
    label: "Стрим / Реакция",
    opts: { dur: "20-45", select: "smart", aspect: "9:16", mode: "auto", layout: "band", subtitles: true, showHook: true, autoTrimBars: false }
  },
  {
    key: "movie",
    label: "Фильм / Сериал",
    opts: { dur: "30-60", select: "smart", aspect: "9:16", mode: "blur", layout: "", subtitles: true, showHook: false, autoTrimBars: true }
  },
  {
    key: "redgifs",
    label: "Аниме → RedGIFs",
    opts: { dur: "5-15", select: "action", aspect: "9:16", mode: "crop", layout: "", subtitles: false, showHook: false, exportSubs: false, autoTrimBars: true }
  },
  {
    key: "youtube",
    label: "YouTube с субтитрами",
    opts: { dur: "20-45", select: "smart", aspect: "9:16", mode: "auto", layout: "", subtitles: true, showHook: true, autoTrimBars: false }
  }
];

const PLATFORM_ZONES = {
  universal: { top: 200, bottom: 484 },
  shorts: { top: 140, bottom: 360 },
  tiktok: { top: 130, bottom: 484 },
  reels: { top: 200, bottom: 420 },
  none: { top: 0, bottom: 320 }
};

const ASPECT_META = {
  "9:16": { short: "Вертикально", hint: "Shorts, Reels, TikTok", w: 9, h: 16 },
  "1:1": { short: "Квадрат", hint: "лента Instagram, VK", w: 1, h: 1 },
  "16:9": { short: "Горизонтально", hint: "обычное видео, YouTube", w: 16, h: 9 }
};

const ASPECT_PX = {
  "9:16": { w: 1080, h: 1920 },
  "1:1": { w: 1080, h: 1080 },
  "16:9": { w: 1920, h: 1080 }
};

const aspectIcon = (a) => {
  const m = ASPECT_META[a];
  if (!m) return "";
  const box = 20;
  const k = box / Math.max(m.w, m.h);
  const w = Math.round(m.w * k);
  const h = Math.round(m.h * k);
  return `<span class="aspect-ico" style="width:${w}px;height:${h}px"></span>`;
};

const PLATFORM_OPTIONS = [
  ["universal", "Универсально"],
  ["shorts", "Shorts"],
  ["tiktok", "TikTok"],
  ["reels", "Reels"],
  ["none", "Без зон"]
];

const EXAMPLE_ASPECTS = ["9:16", "1:1", "16:9"];

function examplesHTML(o) {
  const aspect = (key) => {
    const m = ASPECT_META[key];
    const box = 30;
    const k = box / Math.max(m.w, m.h);
    const w = Math.round(m.w * k * 1.7);
    const h = Math.round(m.h * k * 1.7);
    return `<button type="button" class="ex-opt ${o.aspect === key ? "active" : ""}" data-group="aspect" data-val="${key}" title="${m.hint}">
      <span class="ex-frame" style="width:${w}px;height:${h}px"><i class="ex-face"></i></span>
      <span class="ex-cap">${m.short}</span>
    </button>`;
  };
  const zone = (key, label) => {
    const z = PLATFORM_ZONES[key] || PLATFORM_ZONES.universal;
    const top = Math.round((z.top / 1920) * 100);
    const bottom = Math.round((z.bottom / 1920) * 100);
    const bands = key === "none" ? "" :
      `<i class="ex-zone top" style="height:${top}%"></i><i class="ex-zone bottom" style="height:${bottom}%"></i>`;
    return `<button type="button" class="ex-opt ${o.platform === key ? "active" : ""}" data-group="platform" data-val="${key}" title="${label}">
      <span class="ex-frame zone">${bands}<i class="ex-caption"></i></span>
      <span class="ex-cap">${label}</span>
    </button>`;
  };
  const frames = [
    ["auto", "Умный кроп"],
    ["blur", "Размытый фон"],
    ["crop", "По центру"]
  ];
  const frame = ([key, label]) => `<button type="button" class="ex-opt ${o.mode === key ? "active" : ""}" data-group="mode" data-val="${key}" title="${label}">
      <span class="ex-frame zone mode-${key}">
        ${key === "auto" ? `<i class="ex-crop"></i><i class="ex-face"></i>` : ""}
        ${key === "blur" ? `<i class="ex-blur"></i>` : ""}
        ${key === "crop" ? `<i class="ex-crop center"></i>` : ""}
      </span>
      <span class="ex-cap">${label}</span>
    </button>`;
  return `
    <div class="ex-card">
      <div class="ex-head"><b>Формат</b><span>как будет выглядеть кадр</span></div>
      <div class="ex-row">${EXAMPLE_ASPECTS.map(aspect).join("")}</div>
    </div>
    <div class="ex-card">
      <div class="ex-head"><b>Зоны площадки</b><span>место под интерфейс приложения</span></div>
      <div class="ex-row">${PLATFORM_OPTIONS.map(([k, v]) => zone(k, v)).join("")}</div>
    </div>
    <div class="ex-card">
      <div class="ex-head"><b>Кадр</b><span>как заполняется вертикаль</span></div>
      <div class="ex-row">${frames.map(frame).join("")}</div>
    </div>
    <div class="ex-note">Нажмите на пример, чтобы выбрать вариант.</div>`;
}

function syncExamples() {
  const o = state.opts;
  $$("#examples .ex-opt").forEach((b) => {
    b.classList.toggle("active", String(o[b.dataset.group]) === b.dataset.val);
  });
  const input = $("#countInput");
  if (input) input.value = o.count > 0 ? String(o.count) : "";
}

// Общие настройки кадра для новых видео: мастер и старый экран берут их при запуске.
const DEFAULTS_KEY = "vertcut.defaults";
const FRAME_DEFAULTS = ["aspect", "mode", "platform", "layout"];

function loadFrameDefaults() {
  try {
    const stored = JSON.parse(localStorage.getItem(DEFAULTS_KEY) || "{}");
    const out = {};
    for (const key of FRAME_DEFAULTS) {
      if (stored[key] != null && stored[key] !== "") out[key] = stored[key];
    }
    return out;
  } catch (_) {
    return {};
  }
}

function saveFrameDefaults(patch) {
  const current = { ...loadFrameDefaults(), ...patch };
  localStorage.setItem(DEFAULTS_KEY, JSON.stringify(current));
  Object.assign(state.opts, current);
  return current;
}

const THEME_KEY = "vertcut.theme";

const MOTION_KEY = "vertcut.motion";

function currentMotion() {
  return localStorage.getItem(MOTION_KEY) || document.documentElement.dataset.motion || "on";
}

function applyMotion(on) {
  const value = on ? "on" : "off";
  localStorage.setItem(MOTION_KEY, value);
  document.documentElement.dataset.motion = value;
  const box = document.getElementById("setMotion");
  if (box) box.checked = value === "on";
}

function currentTheme() {
  return localStorage.getItem(THEME_KEY) || document.documentElement.dataset.theme || "dark";
}

function applyTheme(mode) {
  const theme = mode === "light" ? "light" : "dark";
  localStorage.setItem(THEME_KEY, theme);
  document.documentElement.dataset.theme = theme;
  const link = document.getElementById("themeCss");
  if (link) link.href = theme === "light" ? "/static/styles-light.css?v=18" : "/static/styles.css?v=40";
  const label = document.getElementById("themeLabel");
  if (label) label.textContent = theme === "light" ? "Тёмная тема" : "Светлая тема";
  $$('input[name="wzTheme"]').forEach((el) => { el.checked = el.value === theme; });
}

function syncThemeButton() {
  const label = document.getElementById("themeLabel");
  if (label) label.textContent = currentTheme() === "light" ? "Тёмная тема" : "Светлая тема";
}

function syncHeroFrameOptions() {
  for (const key of FRAME_DEFAULTS) {
    $$(`.seg[data-group="${key}"] button`).forEach((b) => {
      b.classList.toggle("active", String(b.dataset.val) === String(state.opts[key]));
    });
  }
}

function adhdLimits() {
  const split = state.health && state.health.adhd_split;
  return { min: Number(split && split.min) || 40, max: Number(split && split.max) || 85 };
}

const state = {
  projects: [],
  current: null,
  detail: null,
  pollTimer: null,
  mainKey: "",
  health: null,
  system: null,
  whisperInfo: null,
  whisperPoll: null,
  probeOpen: false,
  probeUrl: "",
  probeData: null,
  segmentsChoice: false,
  tmplPid: null,
  tmplTimer: null,
  tmplAnim: null,
  tmplDetail: null,
  tmplUniq: null,
  pendingFile: null,
  pendingSubs: null,
  subsToTemplate: false,
  selectedClips: new Set(),
  customPresets: [],
  activeProfile: "",
  clipView: { mood: "any", type: "any", sort: "chrono" },
  tiktok: null,
  tiktokPoll: null,
  opts: {
    count: 0,
    dur: "20-45",
    aspect: "9:16",
    mode: "auto",
    select: "smart",
    picker: "local",
    moods: "any",
    minScore: 0,
    subtitles: true,
    accent: "yellow",
    subFont: "montserrat",
    subSize: 118,
    subPos: "bottom",
    subOffset: 0,
    subSpeed: "calm",
    lineGap: 0,
    keepFps: true,
    exportSubs: false,
    look: "none",
    vignette: false,
    grain: false,
    zoom: 100,
    bitrate: 0,
    musicVolume: 8,
    hflip: false,
    tilt: 0,
    speed: 1,
    pitch: 1,
    jumpCuts: false,
    fillerCuts: false,
    sceneCuts: false,
    podcastRatio: 0.5,
    podcastSwap: false,
    speakerFocus: false,
    speakerLabels: false,
    cutZoom: false,
    bgVideo: "random",
    splitRatio: 0.5,
    adhdBg: "",
    adhdTopFill: "cover",
    adhdBottomFill: "cover",
    adhdTopScale: 1,
    adhdTopX: 0,
    adhdTopY: 0,
    adhdBottomScale: 1,
    adhdBottomX: 0,
    adhdBottomY: 0,
    adhdBottomSpeed: 1,
    adhdBottomStart: -1,
    adhdBottomVolume: 0,
    platform: "universal",
    layout: "",
    autoTrimBars: false,
    facecamRect: "",
    contentRect: "",
    cookies: "",
    fontTarget: "#fontSelect"
  }
};

// Значения по умолчанию из настроек: новые проекты сразу с нужным форматом.
Object.assign(state.opts, loadFrameDefaults());

/* ---------------- API ---------------- */

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: options.body instanceof FormData ? {} : { "Content-Type": "application/json" },
    ...options
  });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const data = await res.json();
      msg = data.detail || msg;
    } catch (_) {}
    throw new Error(msg);
  }
  return res.json();
}

function toast(text, kind) {
  const node = document.createElement("div");
  node.className = "toast" + (kind === "err" ? " err" : "");
  node.textContent = text;
  $("#toasts").appendChild(node);
  setTimeout(() => node.remove(), 4200);
}

/* ---------------- Sidebar ---------------- */

function updateActiveBar() {
  const bar = $("#activeBar");
  if (!bar) return;
  const active = state.projects.find((p) =>
    ["queued", "preparing", "running", "processing"].includes(p.status));
  if (!active) {
    bar.classList.add("hidden");
    bar.innerHTML = "";
    return;
  }
  bar.classList.remove("hidden");
  bar.dataset.project = active.id;
  bar.innerHTML = `<span class="spinner"></span>
    <span class="ab-text">${esc(active.title || "Проект")} · ${esc(active.stage || "обработка")} · ${Math.round(active.progress || 0)}%</span>
    <span class="ab-open">открыть</span>`;
}

function renderSidebar() {
  const list = $("#projectList");
  if (!state.projects.length) {
    if (list.dataset.renderKey !== "empty") {
      list.dataset.renderKey = "empty";
      list.innerHTML = '<div class="hint" style="padding:8px 10px">Пока пусто. Добавьте первую ссылку.</div>';
    }
    return;
  }
  const renderKey = `${state.current || ""}|` + state.projects.map((p) =>
    `${p.id}:${p.status}:${Math.round(p.progress || 0)}:${p.stage || ""}:${p.title || ""}:${p.meta?.clips || ""}`
  ).join(";");
  if (list.dataset.renderKey === renderKey) {
    updateActiveBar();
    return;
  }
  list.dataset.renderKey = renderKey;
  list.innerHTML = state.projects.map((p) => {
    const when = new Date((p.created_at || 0) * 1000).toLocaleDateString("ru-RU", { day: "numeric", month: "short" });
    const active = ["queued", "preparing", "running", "processing"].includes(p.status);
    const pct = Math.max(0, Math.min(100, Math.round(p.progress || 0)));
    const sub = p.status === "done" ? `${p.meta?.clips || ""} клипов · ${when}`
      : p.status === "error" ? "ошибка"
      : p.status === "cancelled" ? "отменено"
      : p.status === "draft" ? "черновик · не запущен"
      : active ? `${p.stage || "обработка"}${pct ? ` · ${pct}%` : ""}`
      : when;
    const bar = active ? `<span class="p-bar"><i style="width:${Math.max(2, pct)}%"></i></span>` : "";
    return `<button class="project-item ${state.current === p.id ? "active" : ""}" data-project="${p.id}">
      <span class="status-dot ${esc(p.status)}"></span>
      <span class="p-body">
        <span class="p-title">${esc(p.title || p.url)}</span>
        <span class="p-meta">${esc(sub)}</span>
        ${bar}
      </span>
    </button>`;
  }).join("");
  updateActiveBar();
}

async function loadProjects() {
  try {
    state.projects = await api("/api/projects");
    renderSidebar();
  } catch (e) {
    console.error(e);
  }
}

/* ---------------- Hero ---------------- */

function heroHTML() {
  if (state.homeView === "streams") return streamHomeHTML();
  if (state.homeView === "tiktok") return tiktokHomeHTML();
  const o = state.opts;
  const counts = [5, 10, 20, 30, 50, 0];
  const wizard = wizardInterface();
  return `
  <section class="hero ${wizard ? "wz-simple" : ""}">
    <div class="eyebrow">${ICONS.spark} Автонарезка для Shorts · Reels · TikTok</div>
    <h1 class="hero-title">Одно видео —<br><span class="grad">десятки вирусных клипов</span></h1>
    <p class="hero-sub">Вставьте ссылку на YouTube, Twitch, TikTok, Instagram, VK или файл. Приложение найдёт самые цепляющие моменты, обрежет их в вертикаль с умным кадрированием по лицу, наложит субтитры с подсветкой слов и отрендерит готовые ролики.</p>

    <div class="profiles-bar" id="profilesBar">
      <div class="profiles-head">
        <span>Быстрый старт под задачу</span>
        <button type="button" class="link-btn" id="savePresetBtn">+ сохранить свой пресет</button>
      </div>
      <div class="profiles-grid">
        ${WORKFLOW_PROFILES.map((p) => `<button type="button" class="profile-chip ${state.activeProfile === p.key ? "active" : ""}" data-profile="${p.key}">${p.label}</button>`).join("")}
        ${(state.customPresets || []).map((p) => `<span class="profile-chip ${state.activeProfile === "custom:" + p.id ? "active" : ""}" data-custom-preset="${esc(p.id)}">
          <button type="button" style="background:none;border:0;color:inherit;font:inherit;padding:0;cursor:pointer" data-apply-preset="${esc(p.id)}">${esc(p.name)}</button>
          <button type="button" class="profile-del" data-del-preset="${esc(p.id)}" title="Удалить пресет">×</button>
        </span>`).join("")}
      </div>
    </div>

    <div class="url-box">
      <input id="urlInput" type="text" placeholder="https://youtube.com/watch?v=… или https://twitch.tv/videos/…" autocomplete="off" spellcheck="false" />
      <button class="btn-primary" id="startBtn">${wizard ? "Далее" : "Сделать нарезки"}</button>
    </div>
    <div id="urlSourceNote" class="source-note hidden"></div>
    <div class="upload-row">
      <span>или</span>
      <button class="link-btn" id="uploadBtn">загрузите видеофайлом</button>
      ${(window.pywebview && window.pywebview.api && window.pywebview.api.select_batch_files) ? `<span>·</span><button class="link-btn" id="nativeBatchBtn">пакет с диска</button>` : ""}
      <span>·</span>
      <button class="link-btn" id="batchUrlsBtn">пакет ссылок</button>
      <span>· mp4, mov, webm</span>
      <span id="pendingFile" class="pending-file hidden"></span>
      <span>·</span>
      <button class="link-btn" id="subsBtn">приложите субтитры</button>
      <span id="pendingSubs" class="pending-file hidden"></span>
    </div>
    <div id="heroWhisper" class="source-note hidden"></div>
    ${(!wizard && state.batchQueue.length) ? `
      <div class="batch-panel" id="classicBatchPanel">
        <div class="batch-head">
          <b>Пакет: ${state.batchQueue.length} файлов</b>
          <div class="batch-head-actions">
            ${(window.pywebview && window.pywebview.api && window.pywebview.api.select_batch_files) ? `<button type="button" class="mini-btn" id="clBatchPickNative">+ С диска (автопоиск)</button>` : ""}
            <button type="button" class="mini-btn" id="clBatchAddVideos">+ Видео</button>
            <button type="button" class="mini-btn" id="clBatchAddSubs">Приложить субтитры</button>
            <button type="button" class="mini-btn" id="clBatchAddAudio">Приложить озвучку</button>
            <button type="button" class="mini-btn danger" id="clBatchClear">Очистить</button>
          </div>
        </div>
        <div class="batch-sub-mode" id="clBatchSubMode">
          <span>Субтитры для пакета:</span>
          <button type="button" class="mini-btn ${state.opts.subtitles !== false && (state.opts.subtitleSource || "auto") === "auto" ? "active" : ""}" data-cl-sub="auto">Авто</button>
          <button type="button" class="mini-btn ${state.opts.subtitles !== false && state.opts.subtitleSource === "whisper" ? "active" : ""}" data-cl-sub="whisper">Whisper</button>
          <button type="button" class="mini-btn ${state.opts.subtitles !== false && state.opts.subtitleSource === "embedded" ? "active" : ""}" data-cl-sub="embedded">Только вшитые</button>
          <button type="button" class="mini-btn ${state.opts.subtitles === false ? "active" : ""}" data-cl-sub="off">Без субтитров</button>
        </div>
        <div class="batch-list">
          ${state.batchQueue.map((item) => `
            <div class="batch-item" data-batch-id="${esc(item.id)}">
              <span class="batch-name" title="${esc(item.name)}">${esc(item.name)}</span>
              <span class="batch-sub-badge ${item.subName ? "has-file" : ""}" title="${esc(item.subName || "")}">${esc(window.VCBatch.renderSubBadge(item, { subtitles: state.opts.subtitles, subtitle_source: state.opts.subtitleSource || "auto" }))}</span>
              <button type="button" class="mini-btn" data-cl-pick-sub="${esc(item.id)}" title="Выбрать субтитры">…</button>
              ${item.subName ? `<button type="button" class="mini-btn" data-cl-drop-sub="${esc(item.id)}" title="Убрать субтитры">×</button>` : ""}
              <span class="batch-sub-badge ${item.audioName ? "has-audio" : ""}" title="${esc(item.audioName || "")}">${esc(window.VCBatch.renderAudioBadge(item))}</span>
              <button type="button" class="mini-btn" data-cl-pick-audio="${esc(item.id)}" title="Выбрать озвучку">♪</button>
              ${item.audioName ? `<button type="button" class="mini-btn" data-cl-drop-audio="${esc(item.id)}" title="Убрать озвучку">×</button>` : ""}
              <button type="button" class="mini-btn danger" data-cl-del-item="${esc(item.id)}" title="Удалить из пакета">Удалить</button>
            </div>`).join("")}
        </div>
        <div class="batch-foot">
          <button type="button" class="btn-primary" id="clBatchStartBtn" ${state.batchRunning ? "disabled" : ""}>Запустить пакет (${state.batchQueue.length})</button>
        </div>
      </div>` : ""}
    <div class="hero-note">Twitch: VOD или клип. Прямой эфир — на вкладке «Прямой эфир» слева. YouTube и Twitch в России замедлены: без VPN скачивание может обрываться или не начинаться.</div>
    ${wizard ? `<div class="wz-start">
      <label class="mini-field"><span>Доступ к источнику</span>
        <select id="startCookies">
          <option value="">Без cookies</option>
          <option value="chrome">Cookies из Chrome</option>
          <option value="safari">Cookies из Safari</option>
          <option value="firefox">Cookies из Firefox</option>
          <option value="edge">Cookies из Edge</option>
        </select>
      </label>
      <div class="wz-start-note">Дальше по шагам: кадр → субтитры → количество. Длительность, стиль и всё остальное тоже можно поменять.</div>
    </div>` : ""}

    <div class="group-title"><span>Параметры нарезки</span><span class="group-hint">всё можно поменять позже</span></div>
    <div class="options-layout">
    <div class="options">
      <div class="opt">
        ${optIcon("count", "ico-cyan")}
        <div>
          <span class="opt-label">Что делать</span>
          <span class="opt-hint">Умные моменты — ищет лучшие куски по речи. Просто порезать — равные части без анализа, быстрее.</span>
        </div>
        <div class="seg" data-group="select">
          <button data-val="smart" class="${o.select === "smart" ? "active" : ""}">Умные моменты</button>
          <button data-val="action" class="${o.select === "action" ? "active" : ""}">Экшен / без речи</button>
          <button data-val="even" class="${o.select === "even" ? "active" : ""}">Просто порезать</button>
        </div>
      </div>
      <div class="opt">
        ${optIcon("count", "ico-purple")}
        <div>
          <span class="opt-label">Кто выбирает моменты</span>
          <span class="opt-hint">Локально — эвристики по речи, офлайн и бесплатно. Нейросеть читает весь текст выпуска и ищет моменты по смыслу. «Локальная LLM» — Ollama или LM Studio на вашем компьютере; ключи и адрес — в «Настройки → Нейросеть».</span>
        </div>
        <div class="opt-control">
          <select id="aiPicker">
            <option value="local" ${o.picker === "local" ? "selected" : ""}>Локально</option>
            <option value="local_llm" ${o.picker === "local_llm" ? "selected" : ""}>Локальная LLM (Ollama / LM Studio)</option>
            <option value="auto" ${o.picker === "auto" ? "selected" : ""}>Авто: все подключённые</option>
            <option value="openrouter" ${o.picker === "openrouter" ? "selected" : ""}>OpenRouter</option>
            <option value="polza" ${o.picker === "polza" ? "selected" : ""}>Polza.ai</option>
            <option value="deepseek" ${o.picker === "deepseek" ? "selected" : ""}>DeepSeek</option>
            <option value="gemini" ${o.picker === "gemini" ? "selected" : ""}>Gemini</option>
          </select>
          <input type="text" id="aiMoods" list="aiMoodsList" value="${esc(o.moods === "any" ? "" : (o.moods || ""))}" placeholder="Настроение: любое (или хорни, флирт…)" />
          <datalist id="aiMoodsList">
            <option value="весёлое"></option>
            <option value="грустное"></option>
            <option value="драма"></option>
            <option value="шок"></option>
            <option value="мысль"></option>
            <option value="хорни"></option>
            <option value="флирт"></option>
            <option value="кринж"></option>
          </datalist>
          <select id="aiMinScore">
            <option value="0" ${Number(o.minScore) === 0 ? "selected" : ""}>Оценка любая</option>
            <option value="0.5" ${Number(o.minScore) === 0.5 ? "selected" : ""}>Оценка ≥ 50</option>
            <option value="0.6" ${Number(o.minScore) === 0.6 ? "selected" : ""}>Оценка ≥ 60</option>
            <option value="0.7" ${Number(o.minScore) === 0.7 ? "selected" : ""}>Оценка ≥ 70</option>
            <option value="0.8" ${Number(o.minScore) === 0.8 ? "selected" : ""}>Оценка ≥ 80</option>
          </select>
        </div>
      </div>
      <div class="opt">
        ${optIcon("count", "ico-purple")}
        <div>
          <span class="opt-label">Сколько нарезок</span>
          <span class="opt-hint">Любое число вручную, хоть 1 — чтобы посмотреть формат. «Все» — без ограничения.</span>
        </div>
        <div class="count-pick">
          <div class="seg" data-group="count">
            ${counts.map((c) => `<button data-val="${c}" class="${o.count === c ? "active" : ""}">${c === 0 ? "Все" : c}</button>`).join("")}
          </div>
          <label class="count-manual" title="Своё количество нарезок: от 1 до 200">
            <input type="number" id="countInput" min="1" max="200" step="1" value="${o.count > 0 ? o.count : ""}" placeholder="своё" />
            <span>шт.</span>
          </label>
        </div>
      </div>
      <div class="opt">
        ${optIcon("duration", "ico-blue")}
        <div>
          <span class="opt-label">Длительность клипа</span>
          <span class="opt-hint">Сколько секунд в одном ролике. Для «просто порезать» это длина равного куска.</span>
        </div>
        <div class="seg" data-group="dur">
          ${Object.entries(DUR_PRESETS).map(([k, v]) => `<button data-val="${k}" class="${o.dur === k ? "active" : ""}">${v.label}</button>`).join("")}
        </div>
      </div>
      <div class="opt">
        ${optIcon("aspect", "ico-cyan")}
        <div>
          <span class="opt-label">Формат</span>
          <span class="opt-hint">Вертикально — Shorts, Reels, TikTok. Квадрат — лента. Горизонтально — обычное видео.</span>
        </div>
        <div class="seg" data-group="aspect">
          ${Object.entries(ASPECT_META).map(([a, m]) => `<button data-val="${a}" class="${o.aspect === a ? "active" : ""}" title="${m.hint}">${aspectIcon(a)}${m.short}</button>`).join("")}
        </div>
      </div>
      <div class="opt">
        ${optIcon("aspect", "ico-cyan")}
        <span class="opt-label">Площадка</span>
        <div class="seg" data-group="platform">
          ${PLATFORM_OPTIONS.map(([k, v]) => `<button data-val="${k}" class="${o.platform === k ? "active" : ""}">${v}</button>`).join("")}
        </div>
      </div>
      <div class="opt">
        ${optIcon("frame", "ico-green")}
        <div>
          <span class="opt-label">Кадр</span>
          <span class="opt-hint">Умный кроп — следит за лицом и держит его в кадре. Размытый фон — весь кадр, поля размыты. По центру — просто центр.</span>
        </div>
        <div class="seg" data-group="mode">
          <button data-val="auto" class="${o.mode === "auto" ? "active" : ""}">Умный кроп</button>
          <button data-val="blur" class="${o.mode === "blur" ? "active" : ""}">Размытый фон</button>
          <button data-val="crop" class="${o.mode === "crop" ? "active" : ""}">По центру</button>
        </div>
      </div>
      <div class="opt">
        ${optIcon("frame", "ico-purple")}
        <div>
          <span class="opt-label">Пресет стрима</span>
          <span class="opt-hint">Для видео с маленькой врезкой лица (стримы, реакции). «Сплит-скрин» делит кадр: сверху видео, снизу фоновый ролик.</span>
        </div>
        <div class="seg" data-group="layout">
          <button data-val="" class="${!o.layout ? "active" : ""}">Выкл</button>
          <button data-val="band" class="${o.layout === "band" ? "active" : ""}">Лицо снизу</button>
          <button data-val="band_top" class="${o.layout === "band_top" ? "active" : ""}">Лицо сверху</button>
          <button data-val="adhd" class="${o.layout === "adhd" ? "active" : ""}">Сплит-скрин</button>
          <button data-val="podcast" class="${o.layout === "podcast" ? "active" : ""}">Подкаст</button>
        </div>
        <label class="toggle" style="margin-top:8px" title="Автоматически срезает чёрные полосы по краям фильмов и аниме">
          <input type="checkbox" id="autoTrimBarsToggle" ${o.autoTrimBars ? "checked" : ""}/>
          <span class="track"></span><span>Убирать чёрные полосы</span>
        </label>
      </div>
      <div class="opt wide ${o.layout === "podcast" ? "" : "hidden"}" id="podcastBlock">
        <span class="opt-head">${optIcon("frame", "ico-cyan")}<span class="opt-label">Подкаст</span></span>
        <div class="substyle">
          <label class="mini-field grow"><span>Верхний собеседник <b id="podcastRatioVal">${Math.round(o.podcastRatio * 100)}</b>%</span>
            <input type="range" id="podcastRatio" min="30" max="70" step="1" value="${Math.round(o.podcastRatio * 100)}" />
          </label>
          <label class="toggle" title="Меняет местами левую и правую половины исходного кадра">
            <input type="checkbox" id="podcastSwapToggle" ${o.podcastSwap ? "checked" : ""}/><span class="track"></span><span>Поменять местами</span>
          </label>
          <label class="toggle" title="Затемняет собеседника, который молчит. Нужны две аудиодорожки в исходнике">
            <input type="checkbox" id="speakerFocusToggle" ${o.speakerFocus ? "checked" : ""}/><span class="track"></span><span>Приглушать молчащего</span>
          </label>
          <label class="toggle" title="Добавляет «A:» и «B:» к субтитрам и разрывает реплику при смене голоса">
            <input type="checkbox" id="speakerLabelsToggle" ${o.speakerLabels ? "checked" : ""}/><span class="track"></span><span>Подписи A/B</span>
          </label>
        </div>
      </div>
      <div class="opt wide adhd-block ${o.layout === "adhd" ? "" : "hidden"}" id="adhdBlock">
        <span class="opt-head">${optIcon("frame", "ico-cyan")}<span class="opt-label">СДВГ-композиция</span></span>
        <div class="substyle">
          <label class="mini-field grow"><span>Основное видео <b id="splitVal">${Math.round(o.splitRatio * 100)}</b>%</span>
            <input type="range" id="splitRange" min="${Math.min(adhdLimits().min, Math.round(o.splitRatio * 100))}" max="${adhdLimits().max}" step="1" value="${Math.round(o.splitRatio * 100)}" />
          </label>
          <label class="mini-field"><span>Верх: заполнение</span>
            <select id="adhdTopFill">
              <option value="cover" ${o.adhdTopFill !== "contain" ? "selected" : ""}>Заполнить</option>
              <option value="contain" ${o.adhdTopFill === "contain" ? "selected" : ""}>Вписать целиком</option>
            </select>
          </label>
          <label class="mini-field"><span>Низ: заполнение</span>
            <select id="adhdBottomFill">
              <option value="cover" ${o.adhdBottomFill !== "contain" ? "selected" : ""}>Заполнить</option>
              <option value="contain" ${o.adhdBottomFill === "contain" ? "selected" : ""}>Вписать целиком</option>
            </select>
          </label>
          <label class="mini-field"><span>Верх: масштаб <b id="adhdTopScaleVal">${Math.round(o.adhdTopScale * 100)}</b>%</span>
            <input type="range" id="adhdTopScale" min="50" max="200" step="5" value="${Math.round(o.adhdTopScale * 100)}" />
          </label>
          <label class="mini-field"><span>Низ: масштаб <b id="adhdBottomScaleVal">${Math.round(o.adhdBottomScale * 100)}</b>%</span>
            <input type="range" id="adhdBottomScale" min="50" max="200" step="5" value="${Math.round(o.adhdBottomScale * 100)}" />
          </label>
          <label class="mini-field"><span>Верх: смещение X <b id="adhdTopXVal">${Math.round(o.adhdTopX * 100)}</b>%</span>
            <input type="range" id="adhdTopX" min="-50" max="50" step="1" value="${Math.round(o.adhdTopX * 100)}" />
          </label>
          <label class="mini-field"><span>Верх: смещение Y <b id="adhdTopYVal">${Math.round(o.adhdTopY * 100)}</b>%</span>
            <input type="range" id="adhdTopY" min="-50" max="50" step="1" value="${Math.round(o.adhdTopY * 100)}" />
          </label>
          <label class="mini-field"><span>Низ: смещение X <b id="adhdBottomXVal">${Math.round(o.adhdBottomX * 100)}</b>%</span>
            <input type="range" id="adhdBottomX" min="-50" max="50" step="1" value="${Math.round(o.adhdBottomX * 100)}" />
          </label>
          <label class="mini-field"><span>Низ: смещение Y <b id="adhdBottomYVal">${Math.round(o.adhdBottomY * 100)}</b>%</span>
            <input type="range" id="adhdBottomY" min="-50" max="50" step="1" value="${Math.round(o.adhdBottomY * 100)}" />
          </label>
          <label class="mini-field"><span>Низ: скорость <b id="adhdBottomSpeedVal">${Number(o.adhdBottomSpeed).toFixed(2)}</b>×</span>
            <input type="range" id="adhdBottomSpeed" min="25" max="400" step="5" value="${Math.round(o.adhdBottomSpeed * 100)}" />
          </label>
          <label class="mini-field"><span>Низ: звук <b id="adhdBottomVolumeVal">${Math.round(o.adhdBottomVolume)}</b>%</span>
            <input type="range" id="adhdBottomVolume" min="0" max="50" step="1" value="${Math.round(o.adhdBottomVolume)}" />
          </label>
          <label class="mini-field"><span>Низ: старт, с <span class="muted">−1 = случайно</span></span>
            <input type="number" id="adhdBottomStart" min="-1" max="7200" step="0.1" value="${Number(o.adhdBottomStart)}" />
          </label>
          <label class="mini-field"><span>Низ: ролик</span>
            <select id="bgSelect"><option value="random">Случайный</option></select>
          </label>
          <button type="button" class="link-btn" id="bgUploadBtn">добавить фон</button>
        </div>
        <span class="opt-hint">Верх — основное видео, низ — зацикленный фон. Ползунок делит кадр 9:16 (рекомендуется 40–85% под основное). Смещения и масштаб двигают картинку внутри своей области; звук нижнего ролика по умолчанию выключен.</span>
      </div>
      <div class="opt">
        ${optIcon("subs", "ico-yellow")}
        <span class="opt-label">Субтитры</span>
        <div class="opt-control">
          <label class="toggle"><input type="checkbox" id="subsToggle" ${o.subtitles ? "checked" : ""}/><span class="track"></span><span>Включены</span></label>
          <label class="toggle" title="Ролик без вшитых субтитров, но с файлами ASS и SRT"><input type="checkbox" id="exportSubsToggle" ${o.exportSubs ? "checked" : ""}/><span class="track"></span><span>Файлы отдельно</span></label>
          <div class="swatches" id="accents">
            ${swatchesHTML(o.accent)}
          </div>
        </div>
      </div>
      <div class="opt wide">
        <span class="opt-head">${optIcon("style", "ico-pink")}<span class="opt-label">Стиль субтитров</span></span>
        <div class="substyle">
          <label class="mini-field">
            <span>Шрифт</span>
            <div class="font-pick">
              <select id="fontSelect">
                ${fontOptionsHTML(o.subFont)}
              </select>
              <button type="button" class="font-add" id="uploadFontBtn" title="Загрузить свой шрифт">＋</button>
            </div>
          </label>
          <label class="mini-field grow">
            <span>Размер <b id="sizeVal">${o.subSize}</b></span>
            <input type="range" id="sizeRange" data-schema="sub_size" min="70" max="180" step="2" value="${o.subSize}" />
          </label>
          <label class="mini-field">
            <span>Положение</span>
            <select id="posSelect">
              ${SUB_POSITIONS.map(([k, label]) => `<option value="${k}" ${o.subPos === k ? "selected" : ""}>${label}</option>`).join("")}
            </select>
          </label>
          <label class="mini-field grow">
            <span>Сдвиг <b id="offsetVal">${o.subOffset}</b></span>
            <input type="range" id="offsetRange" min="${SUB_OFFSET_MIN}" max="${SUB_OFFSET_MAX}" step="10" value="${o.subOffset}" />
          </label>
          <label class="mini-field">
            <span>Кадры в секунду</span>
            <select id="fpsSelect">
              <option value="source" ${o.keepFps ? "selected" : ""}>Как в исходнике</option>
              <option value="30" ${!o.keepFps ? "selected" : ""}>Всегда 30</option>
            </select>
          </label>
          <label class="mini-field grow">
            <span>Межстрочный интервал <b id="lineGapVal">${o.lineGap}</b></span>
            <input type="range" id="lineGapRange" data-schema="line_gap" min="0" max="80" step="2" value="${o.lineGap}" />
          </label>
          <label class="mini-field seg-field">
            <span>Темп</span>
            <div class="seg" data-group="subSpeed">
              ${SUB_SPEEDS.map(([k, label]) => `<button data-val="${k}" class="${o.subSpeed === k ? "active" : ""}">${label}</button>`).join("")}
            </div>
          </label>
          <div class="font-sample" id="fontSample" style="font-family:${FONT_CSS[o.subFont] || "VCMontserrat"}">ПРИМЕР СУБТИТРОВ</div>
        </div>
      </div>
      <div class="opt wide">
        <span class="opt-head">${optIcon("style", "ico-pink")}<span class="opt-label">Стиль и звук</span></span>
        <div class="substyle">
          <label class="mini-field">
            <span>Цвет</span>
            <select id="lookSelect">
              <option value="none">Без обработки</option>
              <option value="warm">Тёплый</option>
              <option value="cool">Холодный</option>
              <option value="contrast">Контрастный</option>
              <option value="cinematic">Кинематографичный</option>
              <option value="soft">Мягкий</option>
            </select>
          </label>
          <label class="mini-field grow">
            <span>Зум <b id="zoomVal">100</b>%</span>
            <input type="range" id="zoomRange" data-schema="zoom" min="100" max="115" step="1" value="100" />
          </label>
          <label class="mini-field">
            <span>Битрейт</span>
            <select id="bitrateSelect">
              <option value="0">Авто</option>
              <option value="8">8 Мбит/с</option>
              <option value="12">12 Мбит/с</option>
              <option value="16">16 Мбит/с</option>
            </select>
          </label>
          <label class="toggle"><input type="checkbox" id="vignetteToggle" /><span class="track"></span><span>Виньетка</span></label>
          <label class="toggle"><input type="checkbox" id="grainToggle" /><span class="track"></span><span>Зерно</span></label>
          <label class="mini-field grow">
            <span>Музыка <b id="musicVal">8</b>%</span>
            <input type="range" id="musicRange" data-schema="music_volume" min="0" max="30" step="1" value="8" />
          </label>
          <button type="button" class="link-btn" id="musicBtn">приложить музыку</button>
          <span id="pendingMusic" class="pending-file hidden"></span>
        </div>
      </div>
      <div class="opt wide">
        <span class="opt-head">${optIcon("style", "ico-pink")}<span class="opt-label">Уникализация</span></span>
        <div class="substyle">
          <div class="preset-row" id="uniqPresets" style="flex-basis:100%">
            ${UNIQ_PRESETS.map((p) => `<button type="button" class="preset-chip" data-uniq="${p.key}">${p.label}</button>`).join("")}
          </div>
          <label class="toggle"><input type="checkbox" id="hflipToggle" /><span class="track"></span><span>Зеркало</span></label>
          <label class="toggle"><input type="checkbox" id="jumpCutsToggle" /><span class="track"></span><span>Склейки пауз</span></label>
          <label class="toggle"><input type="checkbox" id="fillerCutsToggle" /><span class="track"></span><span>Слова-паразиты</span></label>
          <label class="toggle"><input type="checkbox" id="sceneCutsToggle" /><span class="track"></span><span>Склейки по сценам</span></label>
          <label class="toggle"><input type="checkbox" id="cutZoomToggle" /><span class="track"></span><span>Зум на склейках</span></label>
          <label class="mini-field"><span>Наклон <b id="tiltVal">0</b>°</span>
            <input type="range" id="tiltRange" data-schema="tilt" min="0" max="3" step="0.5" value="0" />
          </label>
          <label class="mini-field"><span>Скорость <b id="speedVal">1.00</b>×</span>
            <input type="range" id="speedRange" data-schema="speed" min="1" max="1.1" step="0.01" value="1" />
          </label>
          <label class="mini-field"><span>Питч <b id="pitchVal">1.00</b>×</span>
            <input type="range" id="pitchRange" data-schema="pitch" min="0.95" max="1.05" step="0.01" value="1" />
          </label>
          <span class="opt-hint">Склейки вырезают паузы длиннее 0.5 с и пересчитывают субтитры. Скорость и питч меняют темп; наклон 0–3° без чёрных углов. Всё по умолчанию выключено.</span>
        </div>
      </div>
      <div class="opt">
        ${optIcon("access", "ico-gray")}
        <span class="opt-label">Доступ к источнику</span>
        <select id="cookiesSelect">
          <option value="">Без cookies</option>
          <option value="chrome">Cookies из Chrome</option>
          <option value="safari">Cookies из Safari</option>
          <option value="firefox">Cookies из Firefox</option>
          <option value="edge">Cookies из Edge</option>
        </select>
      </div>
    </div>
    <aside class="examples" id="examples">${examplesHTML(o)}</aside>
    </div>
  </section>`;
}

function updateAdhdVisibility() {
  const block = $("#adhdBlock");
  if (block) block.classList.toggle("hidden", state.opts.layout !== "adhd");
  const podcast = $("#podcastBlock");
  if (podcast) podcast.classList.toggle("hidden", state.opts.layout !== "podcast");
}

async function loadAdhdBgs() {
  const select = $("#bgSelect");
  if (!select) return;
  try {
    const data = await api("/api/adhd-bg");
    const files = data.files || [];
    const current = state.opts.adhdBg || state.opts.bgVideo || "random";
    select.innerHTML = '<option value="random">Случайный</option>' +
      files.map((f) => `<option value="${esc(f.name)}">${esc(f.name)}</option>`).join("");
    select.value = files.some((f) => f.name === current) ? current : "random";
    state.opts.adhdBg = select.value === "random" ? "" : select.value;
    state.opts.bgVideo = select.value;
  } catch (_) {}
}

function bindHero() {
  if (state.homeView === "tiktok") { bindTikTokHome(); return; }
  const main = $("#main");
  $$(".seg", main).forEach((seg) => {
    const group = seg.dataset.group;
    seg.addEventListener("click", (ev) => {
      const btn = ev.target.closest("button[data-val]");
      if (!btn) return;
      const raw = btn.dataset.val;
      state.opts[group] = group === "count" ? Number(raw) : raw;
      $$("button", seg).forEach((b) => b.classList.toggle("active", b === btn));
      syncExamples();
      if (group === "layout") updateAdhdVisibility();
    });
  });

  const aiPicker = $("#aiPicker");
  if (aiPicker) aiPicker.addEventListener("change", () => { state.opts.picker = aiPicker.value; });
  const aiMoods = $("#aiMoods");
  if (aiMoods) {
    const onMood = () => { state.opts.moods = aiMoods.value.trim() || "any"; };
    aiMoods.addEventListener("input", onMood);
    aiMoods.addEventListener("change", onMood);
  }
  const aiMinScore = $("#aiMinScore");
  if (aiMinScore) aiMinScore.addEventListener("change", () => { state.opts.minScore = Number(aiMinScore.value); });

  const examples = $("#examples");
  if (examples) examples.addEventListener("click", (ev) => {
    const btn = ev.target.closest(".ex-opt");
    if (!btn) return;
    const group = btn.dataset.group;
    state.opts[group] = btn.dataset.val;
    $$(`.seg[data-group="${group}"] button`, main).forEach((b) =>
      b.classList.toggle("active", b.dataset.val === btn.dataset.val));
    syncExamples();
  });

  const countInput = $("#countInput");
  if (countInput) countInput.addEventListener("input", () => {
    if (countInput.value === "") {
      state.opts.count = 0;
    } else {
      const clamped = pxClamp(Math.round(Number(countInput.value) || 1), 1, 200);
      state.opts.count = clamped;
      if (countInput.value !== String(clamped)) countInput.value = String(clamped);
    }
    $$('.seg[data-group="count"] button', main).forEach((b) =>
      b.classList.toggle("active", Number(b.dataset.val) === state.opts.count));
  });
  syncExamples();
  const accents = $("#accents");
  if (accents) {
    accents.addEventListener("click", (ev) => {
      const btn = ev.target.closest(".swatch");
      if (!btn) return;
      state.opts.accent = btn.dataset.val;
      $$(".swatch", accents).forEach((b) => b.classList.toggle("active", b === btn));
    });
  }
  const subs = $("#subsToggle");
  if (subs) subs.addEventListener("change", () => { state.opts.subtitles = subs.checked; });
  const exportSubs = $("#exportSubsToggle");
  if (exportSubs) exportSubs.addEventListener("change", () => {
    state.opts.exportSubs = exportSubs.checked;
  });

  const cookies = $("#cookiesSelect");
  if (cookies) cookies.addEventListener("change", () => { state.opts.cookies = cookies.value; });
  const startCookies = $("#startCookies");
  if (startCookies) startCookies.addEventListener("change", () => {
    state.opts.cookies = startCookies.value;
  });

  const addFont = $("#uploadFontBtn");
  if (addFont) addFont.addEventListener("click", () => {
    state.fontTarget = "#fontSelect";
    $("#fontInput").click();
  });

  const fontSelect = $("#fontSelect");
  if (fontSelect) fontSelect.addEventListener("change", () => {
    state.opts.subFont = fontSelect.value;
    const sample = $("#fontSample");
    if (sample) sample.style.fontFamily = FONT_CSS[fontSelect.value] || "VCMontserrat";
  });

  const sizeRange = $("#sizeRange");
  if (sizeRange) sizeRange.addEventListener("input", () => {
    state.opts.subSize = Number(sizeRange.value);
    const label = $("#sizeVal");
    if (label) label.textContent = sizeRange.value;
  });

  const posSelect = $("#posSelect");
  if (posSelect) posSelect.addEventListener("change", () => { state.opts.subPos = posSelect.value; });

  const lookSelect = $("#lookSelect");
  if (lookSelect) lookSelect.addEventListener("change", () => { state.opts.look = lookSelect.value; });
  const zoomRange = $("#zoomRange");
  if (zoomRange) zoomRange.addEventListener("input", () => {
    state.opts.zoom = Number(zoomRange.value);
    const label = $("#zoomVal");
    if (label) label.textContent = zoomRange.value;
  });
  const bitrateSelect = $("#bitrateSelect");
  if (bitrateSelect) bitrateSelect.addEventListener("change", () => {
    state.opts.bitrate = Number(bitrateSelect.value);
  });
  const vignetteToggle = $("#vignetteToggle");
  if (vignetteToggle) vignetteToggle.addEventListener("change", () => {
    state.opts.vignette = vignetteToggle.checked;
  });
  const grainToggle = $("#grainToggle");
  if (grainToggle) grainToggle.addEventListener("change", () => {
    state.opts.grain = grainToggle.checked;
  });
  const musicRange = $("#musicRange");
  if (musicRange) musicRange.addEventListener("input", () => {
    state.opts.musicVolume = Number(musicRange.value);
    const label = $("#musicVal");
    if (label) label.textContent = musicRange.value;
  });
  const musicBtn = $("#musicBtn");
  if (musicBtn) musicBtn.addEventListener("click", () => $("#musicInput").click());

  const hflipToggle = $("#hflipToggle");
  if (hflipToggle) hflipToggle.addEventListener("change", () => { state.opts.hflip = hflipToggle.checked; });
  const jumpCutsToggle = $("#jumpCutsToggle");
  if (jumpCutsToggle) jumpCutsToggle.addEventListener("change", () => {
    state.opts.jumpCuts = jumpCutsToggle.checked;
  });
  const fillerCutsToggle = $("#fillerCutsToggle");
  if (fillerCutsToggle) fillerCutsToggle.addEventListener("change", () => {
    state.opts.fillerCuts = fillerCutsToggle.checked;
  });
  const sceneCutsToggle = $("#sceneCutsToggle");
  if (sceneCutsToggle) sceneCutsToggle.addEventListener("change", () => {
    state.opts.sceneCuts = sceneCutsToggle.checked;
  });
  const podcastRatio = $("#podcastRatio");
  if (podcastRatio) podcastRatio.addEventListener("input", () => {
    state.opts.podcastRatio = Number(podcastRatio.value) / 100;
    const label = $("#podcastRatioVal");
    if (label) label.textContent = podcastRatio.value;
  });
  const podcastSwapToggle = $("#podcastSwapToggle");
  if (podcastSwapToggle) podcastSwapToggle.addEventListener("change", () => {
    state.opts.podcastSwap = podcastSwapToggle.checked;
  });
  const speakerFocusToggle = $("#speakerFocusToggle");
  if (speakerFocusToggle) speakerFocusToggle.addEventListener("change", () => {
    state.opts.speakerFocus = speakerFocusToggle.checked;
  });
  const speakerLabelsToggle = $("#speakerLabelsToggle");
  if (speakerLabelsToggle) speakerLabelsToggle.addEventListener("change", () => {
    state.opts.speakerLabels = speakerLabelsToggle.checked;
  });
  const cutZoomToggle = $("#cutZoomToggle");
  if (cutZoomToggle) cutZoomToggle.addEventListener("change", () => {
    state.opts.cutZoom = cutZoomToggle.checked;
  });
  const tiltRange = $("#tiltRange");
  if (tiltRange) tiltRange.addEventListener("input", () => {
    state.opts.tilt = Number(tiltRange.value);
    const label = $("#tiltVal");
    if (label) label.textContent = tiltRange.value;
  });
  const speedRange = $("#speedRange");
  if (speedRange) speedRange.addEventListener("input", () => {
    state.opts.speed = Number(speedRange.value);
    const label = $("#speedVal");
    if (label) label.textContent = Number(speedRange.value).toFixed(2);
  });
  const pitchRange = $("#pitchRange");
  if (pitchRange) pitchRange.addEventListener("input", () => {
    state.opts.pitch = Number(pitchRange.value);
    const label = $("#pitchVal");
    if (label) label.textContent = Number(pitchRange.value).toFixed(2);
  });
  const splitRange = $("#splitRange");
  if (splitRange) splitRange.addEventListener("input", () => {
    state.opts.splitRatio = Number(splitRange.value) / 100;
    const label = $("#splitVal");
    if (label) label.textContent = splitRange.value;
  });
  const bindAdhdRange = (id, key, scale, fmt) => {
    const el = $("#" + id);
    if (!el) return;
    const label = $("#" + id + "Val");
    const apply = () => {
      state.opts[key] = Number(el.value) * scale;
      if (label) label.textContent = fmt ? fmt(state.opts[key]) : el.value;
    };
    el.addEventListener("input", apply);
    apply();
  };
  bindAdhdRange("adhdTopScale", "adhdTopScale", 0.01);
  bindAdhdRange("adhdBottomScale", "adhdBottomScale", 0.01);
  bindAdhdRange("adhdTopX", "adhdTopX", 0.01);
  bindAdhdRange("adhdTopY", "adhdTopY", 0.01);
  bindAdhdRange("adhdBottomX", "adhdBottomX", 0.01);
  bindAdhdRange("adhdBottomY", "adhdBottomY", 0.01);
  bindAdhdRange("adhdBottomSpeed", "adhdBottomSpeed", 0.01, (v) => Number(v).toFixed(2));
  bindAdhdRange("adhdBottomVolume", "adhdBottomVolume", 1);
  const adhdTopFill = $("#adhdTopFill");
  if (adhdTopFill) adhdTopFill.addEventListener("change", () => { state.opts.adhdTopFill = adhdTopFill.value; });
  const adhdBottomFill = $("#adhdBottomFill");
  if (adhdBottomFill) adhdBottomFill.addEventListener("change", () => { state.opts.adhdBottomFill = adhdBottomFill.value; });
  const adhdBottomStart = $("#adhdBottomStart");
  if (adhdBottomStart) adhdBottomStart.addEventListener("change", () => {
    state.opts.adhdBottomStart = Number(adhdBottomStart.value);
  });
  const bgSelect = $("#bgSelect");
  if (bgSelect) bgSelect.addEventListener("change", () => {
    state.opts.adhdBg = bgSelect.value === "random" ? "" : bgSelect.value;
    state.opts.bgVideo = bgSelect.value;
  });
  updateAdhdVisibility();
  const bgUploadBtn = $("#bgUploadBtn");
  if (bgUploadBtn) bgUploadBtn.addEventListener("click", () => $("#adhdBgInput").click());
  const uniqPresets = $("#uniqPresets");
  if (uniqPresets) uniqPresets.addEventListener("click", (ev) => {
    const btn = ev.target.closest("button[data-uniq]");
    if (!btn) return;
    applyUniqPreset(btn.dataset.uniq);
  });
  loadAdhdBgs();

  const fpsSelect = $("#fpsSelect");
  if (fpsSelect) fpsSelect.addEventListener("change", () => {
    state.opts.keepFps = fpsSelect.value === "source";
  });

  const lineGapRange = $("#lineGapRange");
  if (lineGapRange) lineGapRange.addEventListener("input", () => {
    state.opts.lineGap = Number(lineGapRange.value);
    const label = $("#lineGapVal");
    if (label) label.textContent = lineGapRange.value;
  });

  const offsetRange = $("#offsetRange");
  if (offsetRange) offsetRange.addEventListener("input", () => {
    state.opts.subOffset = Number(offsetRange.value);
    const label = $("#offsetVal");
    if (label) label.textContent = offsetRange.value;
  });

  const startBtn = $("#startBtn");
  if (startBtn) startBtn.addEventListener("click", submitLink);
  const urlInput = $("#urlInput");
  if (urlInput) urlInput.addEventListener("keydown", (e) => { if (e.key === "Enter") submitLink(); });
  if (urlInput) urlInput.addEventListener("input", () => {
    renderUrlSourceNote();
    if (!urlInput.value.trim()) return;
    state.pendingFile = null;
    updatePendingChip();
    const btn = $("#startBtn");
    if (btn) btn.textContent = "Сделать нарезки";
  });
  if (urlInput) urlInput.addEventListener("change", renderUrlSourceNote);
  renderUrlSourceNote();
  renderWhisperBanner();
  const chip = $("#pendingFile");
  if (chip) chip.addEventListener("click", () => {
    state.pendingFile = null;
    updatePendingChip();
    const btn = $("#startBtn");
    if (btn) btn.textContent = "Сделать нарезки";
  });
  const autoTrimToggle = $("#autoTrimBarsToggle");
  if (autoTrimToggle) autoTrimToggle.addEventListener("change", () => {
    state.opts.autoTrimBars = autoTrimToggle.checked;
  });
  const batchUrlsBtn = $("#batchUrlsBtn");
  if (batchUrlsBtn) batchUrlsBtn.addEventListener("click", openBatchUrlsModal);
  const savePresetBtn = $("#savePresetBtn");
  if (savePresetBtn) savePresetBtn.addEventListener("click", saveCurrentPreset);
  const profilesBar = $("#profilesBar");
  if (profilesBar) profilesBar.addEventListener("click", async (ev) => {
    const profBtn = ev.target.closest("[data-profile]");
    if (profBtn) {
      applyBuiltInProfile(profBtn.dataset.profile);
      return;
    }
    const delBtn = ev.target.closest("[data-del-preset]");
    if (delBtn) {
      try {
        const res = await api(`/api/presets/${encodeURIComponent(delBtn.dataset.delPreset)}`, { method: "DELETE" });
        state.customPresets = res.presets || [];
        renderMain(true);
        toast("Пресет удалён");
      } catch (err) { toast(err.message, "err"); }
      return;
    }
    const appBtn = ev.target.closest("[data-apply-preset]");
    if (appBtn) {
      const p = (state.customPresets || []).find((x) => x.id === appBtn.dataset.applyPreset);
      if (p) applyServerPreset(p);
    }
  });
  const uploadBtn = $("#uploadBtn");
  if (uploadBtn) uploadBtn.addEventListener("click", () => $("#fileInput").click());
  const nativeBatchBtn = $("#nativeBatchBtn");
  if (nativeBatchBtn) nativeBatchBtn.addEventListener("click", async () => {
    if (await pickNativeBatchFiles() && window.VCBatch.getQueue().length) {
      const useWiz = (typeof window.openBatchWizard === "function")
        && (localStorage.getItem("vertcut.interface") || "wizard") !== "classic";
      if (useWiz) window.openBatchWizard();
      else renderMain(true);
    }
  });
  const subsBtn = $("#subsBtn");
  if (subsBtn) subsBtn.addEventListener("click", () => {
    state.subsToTemplate = false;
    $("#subsInput").click();
  });
  const subsChip = $("#pendingSubs");
  if (subsChip) subsChip.addEventListener("click", () => {
    state.pendingSubs = null;
    subsChip.classList.add("hidden");
  });
  const clPanel = $("#classicBatchPanel");
  if (clPanel) {
    const nat = $("#clBatchPickNative");
    if (nat) nat.addEventListener("click", async () => { if (await pickNativeBatchFiles()) renderMain(true); });
    const addV = $("#clBatchAddVideos");
    if (addV) addV.addEventListener("click", () => $("#fileInput").click());
    const addS = $("#clBatchAddSubs");
    if (addS) addS.addEventListener("click", () => {
      const inp = document.createElement("input");
      inp.type = "file";
      inp.multiple = true;
      inp.accept = ".ass,.srt,.ssa,.vtt";
      inp.onchange = async () => {
        const r = await matchMediaToQueue([...(inp.files || [])], []);
        toast(r.subs ? `Привязано субтитров: ${r.subs}` : "Подходящих субтитров не найдено");
        renderMain(true);
      };
      inp.click();
    });
    const addA = $("#clBatchAddAudio");
    if (addA) addA.addEventListener("click", () => {
      const inp = document.createElement("input");
      inp.type = "file";
      inp.multiple = true;
      inp.accept = ".mka,.ac3,.aac,.mp3,.flac,.ogg,.m4a,.wav";
      inp.onchange = async () => {
        const r = await matchMediaToQueue([], [...(inp.files || [])]);
        toast(r.audio ? `Привязано озвучек: ${r.audio}` : "Подходящих аудиодорожек не найдено");
        renderMain(true);
      };
      inp.click();
    });
    const clr = $("#clBatchClear");
    if (clr) clr.addEventListener("click", () => { state.batchQueue = []; renderMain(true); });
    $$("[data-cl-sub]", clPanel).forEach((b) => b.addEventListener("click", () => {
      const v = b.dataset.clSub;
      if (v === "off") { state.opts.subtitles = false; state.opts.subtitleSource = "auto"; }
      else { state.opts.subtitles = true; state.opts.subtitleSource = v; }
      renderMain(true);
    }));
    $$("[data-cl-pick-sub]", clPanel).forEach((b) => b.addEventListener("click", () => {
      const inp = document.createElement("input");
      inp.type = "file";
      inp.accept = ".ass,.srt,.ssa,.vtt";
      inp.onchange = () => {
        const f = inp.files && inp.files[0];
        if (f) { window.VCBatch.setItemSub(b.dataset.clPickSub, f); renderMain(true); }
      };
      inp.click();
    }));
    $$("[data-cl-drop-sub]", clPanel).forEach((b) => b.addEventListener("click", () => {
      window.VCBatch.setItemSub(b.dataset.clDropSub, null);
      renderMain(true);
    }));
    $$("[data-cl-pick-audio]", clPanel).forEach((b) => b.addEventListener("click", () => {
      const inp = document.createElement("input");
      inp.type = "file";
      inp.accept = ".mka,.ac3,.aac,.mp3,.flac,.ogg,.m4a,.wav";
      inp.onchange = () => {
        const f = inp.files && inp.files[0];
        if (f) { window.VCBatch.setItemAudio(b.dataset.clPickAudio, f); renderMain(true); }
      };
      inp.click();
    }));
    $$("[data-cl-drop-audio]", clPanel).forEach((b) => b.addEventListener("click", () => {
      window.VCBatch.setItemAudio(b.dataset.clDropAudio, null);
      renderMain(true);
    }));
    $$("[data-cl-del-item]", clPanel).forEach((b) => b.addEventListener("click", () => {
      window.VCBatch.removeItem(b.dataset.clDelItem);
      renderMain(true);
    }));
    const go = $("#clBatchStartBtn");
    if (go) go.addEventListener("click", async () => {
      if (state.batchRunning) return;
      go.disabled = true;
      const opts = heroOptions();
      if (state.opts.subtitleSource) opts.subtitle_source = state.opts.subtitleSource;
      try {
        await runBatchQueue(opts, (idx, total) => {
          go.innerHTML = `<span class="spinner"></span> Загрузка ${idx}/${total}…`;
        });
      } finally {
        renderMain(true);
      }
    });
  }
}

function applyUniqPreset(key) {
  const preset = UNIQ_PRESETS.find((p) => p.key === key);
  if (!preset) return;
  const o = preset.opts;
  state.opts.hflip = o.hflip;
  state.opts.tilt = o.tilt;
  state.opts.speed = o.speed;
  state.opts.pitch = o.pitch;
  state.opts.jumpCuts = o.jumpCuts;
  state.opts.cutZoom = o.cutZoom;
  const setCheck = (id, val) => { const el = $("#" + id); if (el) el.checked = val; };
  const setRange = (id, val, labelId, digits) => {
    const el = $("#" + id);
    if (el) el.value = val;
    const label = $("#" + labelId);
    if (label) label.textContent = digits ? Number(val).toFixed(digits) : val;
  };
  setCheck("hflipToggle", o.hflip);
  setCheck("jumpCutsToggle", o.jumpCuts);
  setCheck("cutZoomToggle", o.cutZoom);
  setRange("tiltRange", o.tilt, "tiltVal", 0);
  setRange("speedRange", o.speed, "speedVal", 2);
  setRange("pitchRange", o.pitch, "pitchVal", 2);
  $$("#uniqPresets button").forEach((b) => b.classList.toggle("active", b.dataset.uniq === key));
  toast(`Пресет уникализации: ${preset.label}`);
}

function heroOptions() {
  const d = DUR_PRESETS[state.opts.dur] || DUR_PRESETS["20-45"];
  return {
    count: state.opts.count,
    min_dur: d.min,
    max_dur: d.max,
    target_dur: d.target,
    aspect: state.opts.aspect,
    mode: state.opts.mode,
    select: state.opts.select,
    picker: state.opts.picker,
    mood_filter: state.opts.moods && state.opts.moods !== "any"
      ? String(state.opts.moods).split(/[,;\n]+/).map((x) => x.trim()).filter(Boolean) : [],
    min_score: Number(state.opts.minScore || 0),
    subtitles: state.opts.subtitles,
    accent: state.opts.accent,
    sub_font: state.opts.subFont,
    sub_size: state.opts.subSize,
    sub_position: state.opts.subPos,
    sub_offset: state.opts.subOffset,
    sub_speed: state.opts.subSpeed,
    line_gap: state.opts.lineGap,
    keep_fps: state.opts.keepFps,
    export_subs: state.opts.exportSubs,
    look: state.opts.look,
    vignette: state.opts.vignette,
    grain: state.opts.grain,
    zoom: state.opts.zoom,
    bitrate: state.opts.bitrate,
    music_volume: state.opts.musicVolume,
    hflip: state.opts.hflip,
    tilt: state.opts.tilt,
    speed: state.opts.speed,
    pitch: state.opts.pitch,
    jump_cuts: state.opts.jumpCuts,
    filler_cuts: state.opts.fillerCuts,
    scene_cuts: state.opts.sceneCuts,
    podcast_ratio: state.opts.podcastRatio,
    podcast_swap: state.opts.podcastSwap,
    speaker_focus: state.opts.speakerFocus,
    speaker_labels: state.opts.speakerLabels,
    cut_zoom: state.opts.cutZoom,
    bg_video: state.opts.bgVideo,
    split_ratio: state.opts.splitRatio,
    adhd_bg: state.opts.adhdBg || "",
    adhd_top_fill: state.opts.adhdTopFill,
    adhd_bottom_fill: state.opts.adhdBottomFill,
    adhd_top_scale: state.opts.adhdTopScale,
    adhd_top_offset_x: state.opts.adhdTopX,
    adhd_top_offset_y: state.opts.adhdTopY,
    adhd_bottom_scale: state.opts.adhdBottomScale,
    adhd_bottom_offset_x: state.opts.adhdBottomX,
    adhd_bottom_offset_y: state.opts.adhdBottomY,
    adhd_bottom_speed: state.opts.adhdBottomSpeed,
    adhd_bottom_start: state.opts.adhdBottomStart,
    adhd_bottom_volume: state.opts.adhdBottomVolume,
    crop_smooth: state.opts.cropSmooth || "off",
    platform: state.opts.platform,
    layout: state.opts.layout,
    auto_trim_bars: Boolean(state.opts.autoTrimBars),
    facecam_rect: state.opts.facecamRect || "",
    content_rect: state.opts.contentRect || "",
    cookies_browser: state.opts.cookies,
    language: "auto",
    subtitle_source: state.opts.subtitleSource || "auto",
    audio_track: -1,
    export_order: "chrono"
  };
}

/* ---------- Проверка модели распознавания (Whisper) ---------- */

// Нужен ли этому запуску Whisper: «умные моменты», «экшен» и любые субтитры
// без готового файла — это распознавание речи. Режим «просто порезать» — нет.
function whisperNeeded(opts) {
  const o = opts || {};
  const select = o.select || "smart";
  if (select !== "even" && select !== "action") return true;
  return Boolean(o.subtitles) || Boolean(o.export_subs) || o.subtitle_source === "whisper";
}

function whisperInfoFromHealth() {
  return state.whisperInfo || (state.health && state.health.model_info) || null;
}

function applyWhisperInfo(info) {
  if (!info) return;
  state.whisperInfo = info;
  if (state.health) state.health.model_info = info;
}

async function fetchWhisperStatus(model) {
  const query = model ? `?model=${encodeURIComponent(model)}` : "";
  const info = await api("/api/whisper/status" + query);
  applyWhisperInfo(info);
  return info;
}

function whisperSizeText(info) {
  const mb = Number(info && info.size_mb) || 0;
  return mb > 0 ? `~${formatSize(mb)}` : "несколько сотен МБ";
}

function renderWhisperBanner() {
  const box = $("#heroWhisper");
  if (!box) return;
  const info = whisperInfoFromHealth();
  if (!info || info.cached) {
    box.classList.add("hidden");
    box.innerHTML = "";
    return;
  }
  const partial = info.partial_mb > 0
    ? ` Прошлая загрузка прервалась — уже скачано ${formatSize(info.partial_mb)}.`
    : "";
  if (info.downloading) {
    box.innerHTML = `<div class="warn-box"><span class="spinner"></span> <strong>Скачиваю модель «${esc(info.model)}».</strong> ${whisperSizeText(info)} — можно продолжать работу, нарезка запустится после загрузки.${partial}</div>`;
  } else {
    box.innerHTML = `<div class="warn-box"><strong>Модель распознавания Whisper не скачана.</strong>
      Для «умных моментов» и субтитров нужна модель «${esc(info.model)}» (${whisperSizeText(info)}).
      Она скачается автоматически при запуске первого видео.${partial}
      <button type="button" class="link-btn" data-whisper-download="1">Скачать сейчас</button>
      <br><span class="opt-hint">Если загрузка обрывается или висит на нуле — включите VPN:
      сервер HuggingFace из России тоже часто недоступен.</span></div>`;
    const btn = box.querySelector("[data-whisper-download]");
    if (btn) btn.addEventListener("click", () => startWhisperDownload(info.model, renderWhisperBanner));
  }
  box.classList.remove("hidden");
}

async function startWhisperDownload(model, onUpdate) {
  if (state.whisperPoll) clearInterval(state.whisperPoll);
  try {
    const info = await api("/api/whisper/prepare", {
      method: "POST",
      body: JSON.stringify({ model: model || "" })
    });
    applyWhisperInfo(info);
    if (onUpdate) onUpdate(info);
    toast(`Скачиваю модель «${model || (info && info.model) || "whisper"}» — это займёт время`);
  } catch (err) {
    toast(err.message || "Не удалось начать загрузку модели", "err");
    return;
  }
  state.whisperPoll = setInterval(async () => {
    let info = null;
    try { info = await fetchWhisperStatus(model); } catch (_) { info = null; }
    if (onUpdate) onUpdate(info);
    renderWhisperBanner();
    if (!info || info.cached || !info.downloading) {
      clearInterval(state.whisperPoll);
      state.whisperPoll = null;
      if (info && info.cached) toast("Модель распознавания скачана");
      else if (info && info.download_error) toast(`Модель не скачалась: ${info.download_error}`, "err");
    }
  }, 5000);
}

// Предупреждение перед запуском: модель нужна, но её нет. Возвращает true,
// если пользователь согласен продолжать (или модель уже на месте).
// Нативный confirm не ломает уже открытые окна (мастер, шаблон, пакет ссылок).
function whisperStartWarning(opts) {
  const info = whisperInfoFromHealth();
  if (!whisperNeeded(opts) || !info || info.cached) return Promise.resolve(true);
  const partial = info.partial_mb > 0
    ? `\nПрошлая загрузка прервалась — уже скачано ${formatSize(info.partial_mb)}.`
    : "";
  const text = `Модель распознавания Whisper «${info.model}» ещё не скачана (${whisperSizeText(info)}).\n\n`
    + "Для «умных моментов» и субтитров её нужно скачать. Она загрузится автоматически "
    + "при обработке этого видео, но это займёт время (зависит от скорости интернета)."
    + partial
    + "\n\nСкачать заранее можно в «Настройки → Нейросеть»."
    + "\nЕсли загрузка обрывается — включите VPN: сервер HuggingFace из России часто недоступен."
    + "\n\nПродолжить?";
  return Promise.resolve(window.confirm(text));
}

/* ---------- Ссылки YouTube и Twitch: предупреждение про VPN ---------- */

const LIMITED_SOURCES = [
  [/(?:^|[/.])youtu\.be(?:[/:?#]|$)|(?:^|[/.])youtube(?:-nocookie)?\.com(?:[/:?#]|$)/i, "YouTube"],
  [/(?:^|[/.])twitch\.tv(?:[/:?#]|$)/i, "Twitch"]
];

function limitedSource(url) {
  const raw = String(url || "").trim();
  if (!raw) return "";
  for (const [re, name] of LIMITED_SOURCES) {
    if (re.test(raw)) return name;
  }
  return "";
}

function sourceNetworkWarning(url) {
  const name = limitedSource(url);
  if (!name) return "";
  return `<div class="warn-box"><strong>${name} в России замедлен.</strong>
    Без VPN скачивание может обрываться, идти очень медленно или не начаться вовсе.
    Если загрузка висит на «Подключаюсь» или падает — включите VPN/прокси и повторите.</div>`;
}

function renderUrlSourceNote() {
  const note = $("#urlSourceNote");
  if (!note) return;
  const input = $("#urlInput");
  const html = sourceNetworkWarning(input ? input.value : "");
  if (!html) {
    note.classList.add("hidden");
    note.innerHTML = "";
    return;
  }
  note.innerHTML = html;
  note.classList.remove("hidden");
}

async function submitLink() {
  if (state.pendingFile) { startLocalFile(); return; }
  const input = $("#urlInput");
  const url = (input.value || "").trim();
  if (!url) { input.focus(); toast("Вставьте ссылку на видео", "err"); return; }
  askQuality(url);
}

function formatSize(mb) {
  if (!mb) return "размер неизвестен";
  return mb >= 1024 ? `${(mb / 1024).toFixed(1)} ГБ` : `${mb} МБ`;
}

function formatBytes(bytes) {
  const value = Number(bytes) || 0;
  if (value >= 1024 ** 3) return `${(value / 1024 ** 3).toFixed(1)} ГБ`;
  return `${Math.max(1, Math.round(value / 1024 ** 2))} МБ`;
}

function closeProbe() {
  state.probeOpen = false;
  state.probeUrl = "";
  state.probeData = null;
  $("#modal").classList.add("hidden");
  $("#modal").innerHTML = "";
  const btn = $("#startBtn");
  if (btn) { btn.disabled = false; btn.textContent = "Сделать нарезки"; }
}

function askQuality(url) {
  state.probeOpen = true;
  state.probeUrl = url;
  state.probeData = null;
  $("#modal").innerHTML = `
    <div class="modal-backdrop" data-close="probe"></div>
    <div class="modal-panel quality-panel">
      <div class="modal-head">
        <h3>Проверка видео</h3>
        <button class="icon-btn" data-close="probe" aria-label="Закрыть" title="Закрыть">${ICONS.close}</button>
      </div>
      <div id="qualityBody" class="quality-body">
        <span class="spinner"></span>
        <div>Смотрю длительность и доступные качества…</div>
      </div>
    </div>`;
  $("#modal").classList.remove("hidden");

  api("/api/probe", {
    method: "POST",
    body: JSON.stringify({ url, cookies_browser: state.opts.cookies })
  }).then((data) => {
    if (!state.probeOpen) return;
    state.probeData = data;
    renderQuality(data);
  }).catch((err) => {
    const body = $("#qualityBody");
    if (!body) return;
    body.innerHTML = `${sourceNetworkWarning(url)}<div class="tmpl-error">${esc(err.message)}</div>
      <button class="btn-ghost" id="qualitySkip">Продолжить без рекомендации (1080p)</button>`;
    $("#qualitySkip").addEventListener("click", () => createFromProbe(1080));
  });
}

function renderQuality(data) {
  const body = $("#qualityBody");
  if (!body) return;
  const rec = data.recommended;
  const cards = data.options.map((o) => `
    <button class="quality-card ${o.height === rec ? "recommended" : ""}" data-quality="${o.height}">
      <span class="q-height">${o.height >= 2160 ? "4K" : o.height >= 1440 ? "2K" : o.height + "p"}</span>
      <span class="q-size">${formatSize(o.size_mb)}</span>
      ${o.height === rec ? '<span class="q-badge">рекомендуем</span>' : ""}
    </button>`).join("");
  body.innerHTML = `
    <div class="quality-title">${esc(data.title)}</div>
    <div class="quality-meta">${fmtDur(data.duration)} · ${esc(data.uploader || "")}</div>
    ${sourceNetworkWarning(state.probeUrl)}
    <div class="quality-cards">${cards}</div>
    <label class="toggle eco-row"><input type="checkbox" id="qualityEco"/><span class="track"></span><span>Экономно: сначала анализ, потом только выбранные моменты</span></label>
    <div class="quality-note" id="qualityNote"></div>
    <div class="modal-foot" style="padding:16px 0 0;border:0">
      <button class="btn-ghost" data-close="probe">Отмена</button>
      <button class="btn-primary" id="qualityStart">Скачать и настроить</button>
    </div>`;
  let chosen = rec;
  state.segmentsChoice = false;
  const note = $("#qualityNote");
  const updateNote = () => {
    const opt = data.options.find((o) => o.height === chosen);
    if (!opt) return;
    const eco = $("#qualityEco")?.checked;
    state.segmentsChoice = !!eco;
    if (eco) {
      const audioMb = data.audio_size_mb || Math.max(1, Math.round(data.duration * 0.012));
      note.textContent = `Сначала только аудио (~${formatSize(audioMb)}), анализ, затем видео скачается лишь для выбранных моментов — обычно в 5–20 раз меньше полного файла.`;
      return;
    }
    let text = `Будет скачано ${formatSize(opt.size_mb)}`;
    if (chosen === 360 && data.duration > 5400) text += " · для длинного видео это в разы быстрее, чем 1080p";
    if (chosen === 1080 && data.duration > 5400) text += " · на медленной связи займёт очень долго";
    note.textContent = text;
  };
  $("#qualityEco")?.addEventListener("change", updateNote);
  body.querySelectorAll(".quality-card").forEach((card) => card.addEventListener("click", () => {
    chosen = Number(card.dataset.quality);
    body.querySelectorAll(".quality-card").forEach((c) => c.classList.toggle("active", c === card));
    updateNote();
  }));
  body.querySelector(`.quality-card[data-quality="${chosen}"]`)?.classList.add("active");
  updateNote();
  $("#qualityStart").addEventListener("click", () => createFromProbe(chosen));
}

async function createFromProbe(height) {
  const url = state.probeUrl;
  if (!url) return;
  const btn = $("#qualityStart") || $("#qualitySkip");
  if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spinner"></span> Запуск'; }
  try {
    const options = { ...heroOptions(), max_height: height, segments: state.segmentsChoice };
    const project = await api("/api/projects/draft", {
      method: "POST",
      body: JSON.stringify({ url, title: "", options })
    });
    await uploadPendingExtras(project.id);
    state.probeOpen = false;
    $("#modal").classList.add("hidden");
    $("#modal").innerHTML = "";
    await loadProjects();
    openProject(project.id);
    openTemplate(project.id);
  } catch (err) {
    toast(err.message, "err");
    if (btn) { btn.disabled = false; btn.textContent = "Скачать и настроить"; }
  }
}

function updatePendingChip() {
  const chip = $("#pendingFile");
  if (!chip) return;
  if (!state.pendingFile) {
    chip.classList.add("hidden");
    chip.textContent = "";
    return;
  }
  const mb = state.pendingFile.size / (1024 * 1024);
  chip.textContent = `${state.pendingFile.name} · ${formatSize(Math.round(mb))} · убрать`;
  chip.classList.remove("hidden");
}

function uploadFile(file) {
  if (!file) return;
  const limit = Number(state.health && state.health.max_upload_bytes) || 0;
  if (limit > 0 && file.size > limit) {
    toast(`Файл больше ${formatBytes(limit)}`, "err");
    return;
  }
  state.pendingFile = file;
  const input = $("#urlInput");
  if (input) input.value = "";
  updatePendingChip();
  const hint = $("#startBtn");
  if (hint) hint.textContent = "Запустить нарезку";
  toast("Файл выбран — настройте параметры и нажмите «Запустить нарезку»");
}

async function uploadPendingExtras(projectId) {
  if (state.pendingMusic) {
    const musicForm = new FormData();
    musicForm.append("file", state.pendingMusic);
    try {
      await api(`/api/projects/${projectId}/music`, { method: "POST", body: musicForm });
    } catch (err) {
      toast("Музыка не принята: " + err.message, "err");
    }
    state.pendingMusic = null;
    const mchip = $("#pendingMusic");
    if (mchip) mchip.classList.add("hidden");
  }
  if (!state.pendingSubs) return;
  const subsForm = new FormData();
  subsForm.append("file", state.pendingSubs);
  try {
    await api(`/api/projects/${projectId}/subtitles`, { method: "POST", body: subsForm });
    toast("Субтитры приложены: распознавание речи не понадобится");
  } catch (err) {
    toast("Субтитры не приняты: " + err.message, "err");
  }
  state.pendingSubs = null;
  const chip = $("#pendingSubs");
  if (chip) chip.classList.add("hidden");
}

async function startLocalFile() {
  const file = state.pendingFile;
  if (!file) return;
  const btn = $("#startBtn");
  const label = btn ? btn.textContent : "";
  if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spinner"></span> Загружаю'; }
  try {
    const project = await api("/api/projects/draft", {
      method: "POST",
      body: JSON.stringify({ title: file.name, options: heroOptions() })
    });
    await uploadPendingExtras(project.id);
    const form = new FormData();
    form.append("file", file);
    await api(`/api/projects/${project.id}/upload`, { method: "POST", body: form });
    state.pendingFile = null;
    updatePendingChip();
    await loadProjects();
    openProject(project.id);
    openTemplate(project.id);
    toast("Файл загружен — выберите дорожку и запустите нарезку");
  } catch (e) {
    toast(e.message || "Ошибка загрузки", "err");
    if (btn) { btn.disabled = false; btn.textContent = label || "Запустить нарезку"; }
  }
}

/* ---------------- Project view ---------------- */

function openProject(id) {
  if (state.current !== id) {
    state.current = id;
    state.detail = null;
    state.mainKey = "";
    state.selectedClips = new Set();
    state.clipView = { mood: "any", type: "any", sort: "chrono" };
    history.replaceState(null, "", "#" + id);
  }
  renderSidebar();
  loadDetail(true);
  schedulePoll(80);
}

function schedulePoll(delay) {
  clearTimeout(state.pollTimer);
  state.pollTimer = setTimeout(poll, delay);
}

function isBusy(detail) {
  if (!detail) return false;
  const st = detail.project.status;
  return ["queued", "running", "preparing", "processing"].includes(st)
    || detail.clips.some((c) => c.status === "rendering");
}

async function loadDetail(force) {
  if (!state.current) return;
  try {
    const detail = await api(`/api/projects/${state.current}`);
    state.detail = detail;
    const item = state.projects.find((p) => p.id === detail.project.id);
    if (item) {
      item.status = detail.project.status;
      item.title = detail.project.title;
      item.stage = detail.project.stage;
      item.progress = detail.project.progress;
      item.meta = detail.project.meta;
    } else {
      state.projects.unshift({
        id: detail.project.id, title: detail.project.title, status: detail.project.status,
        stage: detail.project.stage, created_at: detail.project.created_at,
        meta: detail.project.meta
      });
    }
    renderSidebar();
    renderMain(force);
    return detail;
  } catch (e) {
    if (String(e.message).includes("не найден")) {
      state.current = null;
      history.replaceState(null, "", location.pathname);
      renderMain(true);
    }
  }
}

function notifyDoneChime(project) {
  try {
    const Ctx = window.AudioContext || window.webkitAudioContext;
    if (Ctx) {
      const ctx = new Ctx();
      [523.25, 659.25].forEach((freq, idx) => {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = "sine";
        osc.frequency.value = freq;
        gain.gain.setValueAtTime(0.06, ctx.currentTime + idx * 0.12);
        gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + idx * 0.12 + 0.25);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(ctx.currentTime + idx * 0.12);
        osc.stop(ctx.currentTime + idx * 0.12 + 0.26);
      });
    }
  } catch (_) {}
  try {
    if (document.hidden && "Notification" in window && Notification.permission === "granted") {
      new Notification("FrameShot — обработка завершена", { body: project.title || "Ролик готов" });
    }
  } catch (_) {}
}

async function poll() {
  if (!state.current) return;
  const wasBusy = isBusy(state.detail);
  const detail = await loadDetail(false);
  if (!detail && wasBusy) {
    schedulePoll(2500);
    return;
  }
  if (isBusy(detail)) schedulePoll(1300);
  else if (detail) {
    loadProjects();
    if (wasBusy && detail.project && detail.project.status === "done") {
      notifyDoneChime(detail.project);
    }
  }
}

function stepsHTML(project) {
  const p = project.progress || 0;
  const steps = [
    { t: "Загрузка", at: 14 },
    { t: "Распознавание речи", at: 58 },
    { t: "Поиск моментов", at: 62 },
    { t: "Рендер клипов", at: 100 }
  ];
  return steps.map((s, i) => {
    const done = p >= s.at;
    const active = !done && (i === 0 || p >= steps[i - 1].at);
    return `<div class="step ${done ? "done" : active ? "active" : ""}">
      <span class="n">${done ? "✓" : i + 1}</span>${s.t}</div>`;
  }).join("");
}

function runningHTML(project) {
  return `
  <div class="project-head">
    <div>
      <h2>${esc(project.title || project.url)}</h2>
      <div class="project-meta">
        <span>${esc(project.url.startsWith("local:") ? "загруженный файл" : project.url)}</span>
        ${project.duration ? `<span>${fmtDur(project.duration)} исходник</span>` : ""}
      </div>
    </div>
    <div class="project-actions">
      <button class="btn-ghost danger" data-action="cancel">Отменить</button>
    </div>
  </div>
  <div class="progress-card">
    <div class="progress-top">
      <div class="progress-stage" id="stageText">${esc(project.stage || "Готовим…")}</div>
      <div class="progress-pct" id="pctText">${Math.round(project.progress || 0)}%</div>
    </div>
    <div class="bar"><i id="barFill" style="width:${Math.max(2, project.progress || 0)}%"></i></div>
    <div class="steps" id="stepsRow">${stepsHTML(project)}</div>
  </div>
  <div class="section-title"><h3>Клипы</h3></div>
  <div id="clipsArea">${clipsGridHTML()}</div>`;
}

function updateLiveMeta(project) {
  const stage = $("#liveStage");
  if (!stage) return;
  const m = project.meta || {};
  stage.textContent = project.stage || "Запись";
  const dur = $("#liveDur");
  if (dur) dur.textContent = `${Math.round((m.live_duration || 0) / 60)} мин записи`;
  const bytes = $("#liveBytes");
  if (bytes) bytes.textContent = `${Math.round((m.live_bytes || 0) / 1048576)} МБ`;
  const clips = $("#liveClips");
  if (clips) clips.textContent = `клипов: ${m.live_clips || 0}`;
  const notice = $("#liveNotice");
  if (notice) {
    const html = liveNoticeHTML(project);
    if (notice.innerHTML !== html) notice.innerHTML = html;
  }
}

function updateProgress(project) {
  updateLiveMeta(project);
  const stage = $("#stageText");
  if (!stage) return;
  stage.textContent = project.stage || "Обработка…";
  $("#pctText").textContent = Math.round(project.progress || 0) + "%";
  $("#barFill").style.width = Math.max(2, project.progress || 0) + "%";
  const row = $("#stepsRow");
  if (row) {
    const html = stepsHTML(project);
    if (row.dataset.sig !== html) { row.innerHTML = html; row.dataset.sig = html; }
  }
  const clipsArea = $("#clipsArea");
  if (clipsArea) {
    const html = clipsGridHTML();
    if (clipsArea.dataset.sig !== String(state.detail.clips.length)) {
      clipsArea.dataset.sig = String(state.detail.clips.length);
      clipsArea.innerHTML = html;
      bindClips();
    }
  }
}

function cancelledHTML(project) {
  return `
  <div class="project-head">
    <div>
      <h2>${esc(project.title || project.url)}</h2>
      <div class="project-meta"><span>Загрузка отменена</span></div>
    </div>
    <div class="project-actions">
      <button class="btn-primary" data-action="retry-cancelled">Скачать заново</button>
      <button class="btn-ghost" data-action="home">${ICONS.back} Новый</button>
      <button class="btn-ghost danger" data-action="delete">${ICONS.trash} Удалить</button>
    </div>
  </div>
  <div class="error-box">Загрузка остановлена. Можно попробовать снова и выбрать качество поменьше — для длинного видео это в разы быстрее.</div>`;
}

function errorHTML(project) {
  return `
  <div class="project-head">
    <div>
      <h2>${esc(project.title || project.url)}</h2>
      <div class="project-meta"><span>${esc(project.url)}</span></div>
    </div>
    <div class="project-actions">
      <button class="btn-primary" data-action="retry">Повторить обработку</button>
      <button class="btn-ghost" data-action="home">${ICONS.back} К новому проекту</button>
      <button class="btn-ghost danger" data-action="delete">${ICONS.trash} Удалить</button>
    </div>
  </div>
  <div class="error-box"><strong>Не получилось обработать видео.</strong><br>${esc(project.error || "Неизвестная ошибка")}</div>`;
}

const MOOD_LABELS = {
  funny: "весёлое", sad: "грустное", drama: "драма", shock: "шок",
  insight: "мысль", wholesome: "тёплое", intense: "жёсткое"
};

const TYPE_LABELS = {
  story: "история", humor: "юмор", conflict: "конфликт", insight: "инсайт",
  education: "обучение", reaction: "реакция", motivation: "мотивация",
  provocation: "провокация", emotion: "эмоция", fact: "факт"
};

function filteredClips() {
  const view = state.clipView || {};
  let clips = ((state.detail && state.detail.clips) || []).slice();
  if (view.mood && view.mood !== "any") {
    clips = clips.filter((c) => (c.settings?.mood || "") === view.mood);
  }
  if (view.type && view.type !== "any") {
    clips = clips.filter((c) => (c.settings?.content_types || []).includes(view.type));
  }
  const order = view.sort || (state.detail?.project?.options?.export_order || "chrono");
  if (order === "score") {
    clips.sort((a, b) => (b.score || 0) - (a.score || 0) || (a.start || 0) - (b.start || 0));
  } else {
    clips.sort((a, b) => (a.start || 0) - (b.start || 0) || (a.idx || 0) - (b.idx || 0));
  }
  return clips;
}

function clipFilterHTML() {
  const all = (state.detail && state.detail.clips) || [];
  if (!all.length) return "";
  const view = state.clipView || {};
  const foundMoods = [];
  all.forEach((c) => {
    const m = String(c.settings?.mood || "").trim();
    if (m && !foundMoods.includes(m)) foundMoods.push(m);
  });
  const moodOptions = foundMoods.length
    ? foundMoods.map((k) => [k, MOOD_LABELS[k] || k])
    : Object.entries(MOOD_LABELS);
  return `<div class="clip-filters">
    <label class="mini-field"><span>Настроение</span>
      <select id="clipMoodFilter"><option value="any">Любое</option>${moodOptions
        .map(([k, v]) => `<option value="${esc(k)}" ${view.mood === k ? "selected" : ""}>${esc(v)}</option>`).join("")}</select>
    </label>
    <label class="mini-field"><span>Тип</span>
      <select id="clipTypeFilter"><option value="any">Любой</option>${Object.entries(TYPE_LABELS)
        .map(([k, v]) => `<option value="${k}" ${view.type === k ? "selected" : ""}>${v}</option>`).join("")}</select>
    </label>
    <label class="mini-field"><span>Сортировка</span>
      <select id="clipSort"><option value="chrono" ${view.sort === "chrono" ? "selected" : ""}>Как нашлось</option>
        <option value="score" ${view.sort === "score" ? "selected" : ""}>По оценке</option></select>
    </label>
  </div>`;
}

function audioPickHTML(project) {
  const pick = (project.meta && project.meta.audio_pick) || null;
  if (!pick || !pick.requested || pick.requested === "auto") return "";
  if (pick.reason === "fallback") {
    return `<div class="warn-box"><strong>Русская дорожка не найдена.</strong> Взята ${esc(pick.label || "другая дорожка")}. Распознавание и звук используют её — проверьте язык в настройках звука.</div>`;
  }
  if (pick.reason === "language") {
    return `<div class="opt-hint">Звук: ${esc(pick.label || "русская дорожка")}.</div>`;
  }
  return "";
}

function asrWarningHTML(project) {
  const warning = (project.meta && project.meta.asr_warning) || "";
  if (!warning) return "";
  return `<div class="warn-box"><strong>Проверьте язык распознавания.</strong> ${esc(warning)}</div>`;
}

function clipMainTag(clip) {
  const explicit = String(clip?.settings?.tag || "").trim().replace(/^#+/, "");
  if (explicit) return explicit;
  const skip = new Set(["shorts", "reels", "tiktok", "виральное", "нарезка"]);
  const matches = String(clip?.caption || "").match(/#[^\s#]+/g) || [];
  for (const m of matches) {
    const clean = m.slice(1).trim();
    if (clean && !skip.has(clean.toLowerCase())) return clean;
  }
  const firstType = (clip?.settings?.content_types || [])[0];
  if (firstType && TYPE_LABELS[firstType]) return TYPE_LABELS[firstType];
  const rawMood = String(clip?.settings?.mood || "").trim();
  return MOOD_LABELS[rawMood] || rawMood || "";
}

function clipsGridHTML() {
  const clips = filteredClips();
  const all = (state.detail && state.detail.clips) || [];
  const project = state.detail && state.detail.project;
  if (!clips.length) {
    if (all.length) {
      return `<div class="empty-clips">Под выбранные фильтры ничего не подошло. Сбросьте настроение или тип.</div>`;
    }
    return `<div class="empty-clips">Клипы появятся здесь, как только будет найден первый момент…</div>`;
  }
  const cards = clips.map((c) => {
    const dur = Math.max(0, (c.end || 0) - (c.start || 0));
    const score = Math.round((c.score || 0) * 100);
    const p = project.id;
    const url = `/media/${p}/clips/clip_${String(c.idx + 1).padStart(2, "0")}.mp4?v=${Math.round(c.updated_at || 0)}`;
    const preview = c.has_preview ? `/media/${p}/previews/${c.id}.mp4?v=${Math.round(c.updated_at || 0)}` : url;
    const thumb = c.thumb ? `/media/${p}/thumbs/${c.id}.jpg` : "";
    const asp = c.settings?.aspect || "9:16";
    const wide = asp === "16:9" ? " wide" : asp === "1:1" ? " square" : asp === "4:5" ? " portrait45" : "";
    const sp = c.settings?.score_parts || null;
    const partsLine = sp ? [
      ["хук", sp.hook], ["подача", sp.retention], ["эмоции", sp.emotion],
      ["конкретика", sp.specificity], ["завершённость", sp.completeness],
    ].filter(([, v]) => typeof v === "number")
      .map(([k, v]) => `<span>${k} ${Math.round(v * 100)}</span>`).join("") : "";
    const rawMood = String(c.settings?.mood || "").trim();
    const moodLabel = MOOD_LABELS[rawMood] || rawMood;
    const moodLine = moodLabel
      ? `<span class="mood-tag" title="Настроение момента">${esc(moodLabel)}</span>` : "";
    const mainTag = clipMainTag(c);
    const mainTagLine = mainTag
      ? `<div class="clip-main-tag" title="Основной тег клипа"><span>Тег:</span> #${esc(mainTag)}<button type="button" class="tag-copy-btn" data-action="copy-tag" data-tag="${esc(mainTag)}">копир.</button></div>` : "";
    const typeTags = (c.settings?.content_types || [])
      .map((k) => TYPE_LABELS[k]).filter(Boolean)
      .map((label) => `<span class="type-tag">${label}</span>`).join("");
    const whyLine = c.settings?.why ? `<div class="clip-why">${esc(c.settings.why)}</div>` : "";
    const approxLine = c.settings?.timing === "approx"
      ? `<div class="clip-warn" title="Слова взяты из готовых субтитров: время внутри реплики распределено ровно, точность ниже Whisper">тайминги субтитров приблизительные</div>` : "";
    if (c.status === "error") {
      return `<div class="clip-card${wide}">
        <div class="clip-media" style="display:grid;place-items:center;padding:16px;text-align:center">
          <div style="font-size:12px;color:#fca5a5;line-height:1.45">Не удалось отрендерить<br>${esc((c.error || "").slice(0, 90))}</div>
        </div>
        <div class="clip-body"><div class="clip-title">${esc(c.title || "Клип")}</div></div>
      </div>`;
    }
    if (c.status !== "ready") {
      return `<div class="clip-card${wide} rendering">
        <div class="clip-media"></div>
        <div class="clip-body"><div class="clip-title">${esc(c.title || "Клип")}</div></div>
      </div>`;
    }
    return `<div class="clip-card${wide}" data-clip="${c.id}">
      <div class="clip-media" data-action="edit">
        <label class="clip-check" title="Выбрать для пакетного действия"><input type="checkbox" data-select-clip="${c.id}" ${state.selectedClips.has(c.id) ? "checked" : ""}/></label>
        <video src="${preview}#t=0.1" ${thumb ? `poster="${thumb}"` : ""} muted loop playsinline preload="metadata"></video>
        <div class="play-hint">${ICONS.play}</div>
        <div class="score-badge ${score >= 70 ? "hot" : ""}" title="Оценка момента по структуре речи, а не прогноз просмотров">⚡ ${score}</div>
        <div class="dur-badge">${fmtDur(dur)}</div>
        <div class="clip-quick">
          <button class="glass-btn" data-action="copy" title="Копировать подпись">${ICONS.copy}</button>
          ${c.settings && c.settings.segments ? "" : `<button class="glass-btn" data-action="edit" title="Редактировать">${ICONS.edit}</button>`}
        </div>
      </div>
      <div class="clip-body">
        <div class="clip-title">${esc(c.title || "Без названия")}</div>
        ${mainTagLine}
        ${(partsLine || moodLine || typeTags) ? `<div class="clip-parts">${moodLine}${typeTags}${partsLine}</div>` : ""}
        ${whyLine}${approxLine}
        <div class="clip-tools">
          <a class="download-btn" href="/api/clips/${c.id}/download" download data-download-clip="${c.id}" title="Скачать MP4">
            ${ICONS.download}<span>Скачать MP4</span>
          </a>
          <a class="srt-btn" href="/api/clips/${c.id}/download?format=webm&loop=true&mute=true" download title="WebM петля без звука (RedGIFs)">WebM</a>
          <a class="srt-btn" href="/api/clips/${c.id}/download?format=gif&loop=true" download title="Анимированная GIF петля">GIF</a>
          <a class="srt-btn" href="/api/clips/${c.id}/subtitles.ass" download title="Скачать субтитры (ASS для монтажа)">ASS</a>
          <a class="srt-btn" href="/api/clips/${c.id}/subtitles.srt" download title="Скачать субтитры (SRT)">SRT</a>
        </div>
      </div>
    </div>`;
  });
  return `<div class="grid" id="clipsGrid">${cards.join("")}</div>`;
}

function resLabel(m) {
  const h = m.source_height || 0;
  if (!h) return "";
  const w = m.width || 0;
  return w && h > w ? `${w}×${h}` : `${h}p`;
}

function qualityText(project) {
  const m = project.meta || {};
  const parts = [];
  if (m.source_height) parts.push(resLabel(m));
  if (m.vcodec && m.vcodec !== "none") {
    const v = String(m.vcodec);
    parts.push(v.startsWith("avc") || v.startsWith("h264") ? "H.264" : v.startsWith("vp9") ? "VP9" : v.startsWith("av01") ? "AV1" : v);
  }
  if (m.download_seconds) parts.push(`${Math.round(m.download_seconds)} с`);
  if (m.avg_speed_mbps) parts.push(`${m.avg_speed_mbps} МБ/с`);
  if (m.max_height && m.source_height && m.max_height <= 720) parts.push(`максимум ${m.max_height}p`);
  return parts.join(" · ");
}

function fallbackHTML(project) {
  const m = project.meta || {};
  if (!m.fallback) return "";
  const reason = m.fallback_reason ? esc(String(m.fallback_reason)) : "источник отклонил загрузку";
  return `<div class="warn-box"><strong>1080p не удалось.</strong> ${reason}. Сейчас используется ${m.source_height || "?"}p.
    <button class="link-btn" data-action="retry-hd">Повторить в 1080p</button></div>`;
}

function streamHomeHTML() {
  const streams = state.projects.filter((p) => p.meta && p.meta.live);
  return `
  <section class="hero">
    <div class="eyebrow">${ICONS.spark} Прямой эфир</div>
    <h1 class="hero-title">Нарезки <span class="grad">по ходу стрима</span></h1>
    <p class="hero-sub">Вставьте ссылку на идущий эфир (Twitch, Kick). Приложение запишет его локально и будет находить моменты каждые несколько минут — клипы появятся до конца трансляции.</p>
    <div class="url-box">
      <input id="streamInput" type="text" placeholder="https://www.twitch.tv/канал или https://kick.com/канал" autocomplete="off" spellcheck="false" />
      <button class="btn-primary" id="streamStartBtn">Записать и нарезать</button>
    </div>
    <div id="streamSourceNote" class="source-note hidden"></div>
  </section>
  <div class="tt-card" style="max-width:860px;margin:0 auto 18px">
    <div class="section-title" style="margin:0"><h3>Параметры нарезки эфира</h3></div>
    <div class="tt-grid">
      <label class="mini-field"><span>Клипов за окно (1–10)</span>
        <input type="number" id="liveCount" min="1" max="10" value="3" />
      </label>
      <label class="mini-field"><span>Макс. клипов всего (0 = без лимита)</span>
        <input type="number" id="liveMaxClips" min="0" max="200" value="0" />
      </label>
      <label class="mini-field"><span>Мин. рейтинг момента (%)</span>
        <input type="number" id="liveMinScore" min="0" max="95" step="5" value="0" />
      </label>
      <label class="mini-field"><span>Интервал анализа (мин)</span>
        <select id="liveWindowMin">
          <option value="0" selected>Авто (3–5 мин)</option>
          <option value="3">Каждые 3 мин</option>
          <option value="5">Каждые 5 мин</option>
          <option value="10">Каждые 10 мин</option>
          <option value="15">Каждые 15 мин</option>
        </select>
      </label>
      <label class="mini-field"><span>Мин. длительность (с)</span>
        <input type="number" id="liveMinDur" min="8" max="60" value="15" />
      </label>
      <label class="mini-field"><span>Макс. длительность (с)</span>
        <input type="number" id="liveMaxDur" min="15" max="90" value="60" />
      </label>
    </div>
  </div>
  <div class="section-title"><h3>Активные записи</h3></div>
  <div class="project-list" id="streamList">${
    streams.length ? streams.map((p) => `
      <button class="project-item" data-project="${p.id}">
        <span class="status-dot live"></span>
        <span class="pi-title">${esc(p.title || p.url)}</span>
        <span class="pi-sub">${esc(p.stage || "")} · ${Math.round((p.meta.live_duration || 0) / 60)} мин${
          streamHint(p.meta) ? ` · ${streamHint(p.meta)}` : ""}</span>
      </button>`).join("") : `<div class="empty-clips">Записей пока нет — вставьте ссылку на эфир.</div>`
  }</div>`;
}

function streamHint(meta) {
  const m = meta || {};
  if (m.live_status === "offline") return "ждём эфир";
  if (m.live_status === "reconnecting") return "нет связи";
  return "";
}

function liveNoticeHTML(project) {
  const m = project.meta || {};
  const warnings = [];
  if (m.live_status === "offline") {
    warnings.push(`<div class="warn-box"><strong>Эфир ещё не идёт.</strong>
      Запись начнётся автоматически, как только канал выйдет в эфир. Можно оставить окно
      открытым или остановить запись.</div>`);
  }
  if (m.live_error && m.live_status !== "live" && m.live_status !== "offline") {
    warnings.push(`<div class="warn-box"><strong>Подключение:</strong> ${esc(String(m.live_error))}</div>`);
  }
  if (project.error) {
    warnings.push(`<div class="warn-box"><strong>Ошибка:</strong> ${esc(String(project.error))}</div>`);
  }
  return warnings.join("");
}

function streamHTML(project) {
  const m = project.meta || {};
  const mb = Math.round((m.live_bytes || 0) / 1048576);
  return `
  <div class="project-head">
    <div>
      <h2>${esc(project.title || project.url)}</h2>
      <div class="project-meta"><span class="status-dot live"></span><span id="liveStage">${esc(project.stage || "Запись")}</span><span id="liveDur">${Math.round((m.live_duration || 0) / 60)} мин записи</span><span id="liveBytes">${mb} МБ</span><span id="liveClips">клипов: ${m.live_clips || 0}</span></div>
    </div>
    <div class="project-actions">
      <button class="btn-ghost danger" data-action="stop-live">Остановить</button>
      <button class="btn-ghost danger" data-action="delete">${ICONS.trash} Удалить</button>
    </div>
  </div>
  <div id="liveNotice">${liveNoticeHTML(project)}</div>
  <div class="section-title"><h3>Клипы по ходу эфира</h3></div>
  <div id="clipsArea">${clipsGridHTML()}</div>`;
}

function reviewHTML(project) {
  const m = project.meta || {};
  const meta = [
    m.segments_mode ? "экономный режим" : resLabel(m),
    project.duration ? fmtDur(project.duration) : "",
    m.pending ? `найдено ${m.pending} моментов` : "",
    m.download_seconds ? `скачано за ${Math.round(m.download_seconds)} с` : ""
  ].filter(Boolean).join(" · ");
  return `
  <div class="project-head">
    <div>
      <h2>${esc(project.title || project.url)}</h2>
      <div class="project-meta"><span>${m.segments_mode ? "Моменты найдены" : "Видео готово"}</span><span>${esc(meta)}</span></div>
    </div>
    <div class="project-actions">
      <button class="btn-primary" data-action="setup">Настроить субтитры</button>
      <button class="btn-ghost" data-action="home">${ICONS.back} Новый</button>
      <button class="btn-ghost danger" data-action="delete">${ICONS.trash} Удалить</button>
    </div>
  </div>
  ${asrWarningHTML(project)}
  <div class="review-card">
    ${project.source_url ? `<video src="${project.source_url}" controls muted playsinline></video>` : ""}
    <div>
      <div class="review-title">Шаблон ещё не выбран</div>
      <p class="review-text">Откройте настройку, посмотрите пример субтитров на видео, выберите шрифт, размер, цвет и положение. Нарезка начнётся после подтверждения.</p>
      <button class="btn-primary" data-action="setup">Открыть настройку</button>
    </div>
  </div>`;
}

function resultsHTML() {
  const { project, clips } = state.detail;
  if (project.options?.task_mode === "highlight" || project.highlight_url) {
    return highlightResultsHTML(project, clips);
  }
  const ready = clips.filter((c) => c.status === "ready");
  return `
  <div class="project-head">
    <div>
      <h2>${esc(project.title || project.url)}</h2>
      <div class="project-meta">
        <span>${ready.length} ${plural(ready.length, "клип", "клипа", "клипов")}</span>
        ${project.duration ? `<span>${fmtDur(project.duration)} исходник</span>` : ""}
        ${qualityText(project) ? `<span>${esc(qualityText(project))}</span>` : ""}
        ${project.language ? `<span>язык: ${esc(project.language)}</span>` : ""}
        ${project.meta?.elapsed ? `<span>обработано за ${Math.round(project.meta.elapsed)} с</span>` : ""}
      </div>
    </div>
    <div class="project-actions">
      <label class="mini-field" style="min-width:160px">
        <span>Порядок экспорта</span>
        <select id="exportOrder">
          <option value="chrono" ${(project.options?.export_order || "chrono") === "chrono" ? "selected" : ""}>По хронологии</option>
          <option value="score" ${project.options?.export_order === "score" ? "selected" : ""}>Топ моменты</option>
        </select>
      </label>
      ${ready.length ? `<a class="btn-primary" href="/api/projects/${project.id}/zip" data-download-zip="${project.id}" style="display:inline-flex;align-items:center;gap:7px">${ICONS.zip} Скачать всё</a>` : ""}
      <button class="btn-ghost" data-action="folder" title="Открыть папку с готовыми MP4">${ICONS.folder} Открыть папку</button>
      ${ready.length ? `<button class="btn-ghost" data-action="smart-all">Пересобрать в умный кроп</button>` : ""}
      <button class="btn-ghost" data-action="home">${ICONS.back} Новый</button>
      <button class="btn-ghost danger" data-action="delete">${ICONS.trash} Удалить</button>
    </div>
  </div>
  ${fallbackHTML(project)}
  ${asrWarningHTML(project)}
  ${audioPickHTML(project)}
  ${project.error ? `<div class="error-box">${esc(project.error)}</div>` : ""}
  ${clipFilterHTML()}
  ${resultsToolbarHTML(ready)}
  <div id="clipsArea">${clipsGridHTML()}</div>`;
}

function highlightResultsHTML(project, clips) {
  const hl = project.meta?.highlight || {};
  const hlUrl = project.highlight_url || "";
  const includedCount = clips.filter((c) => c.settings?.included !== false).length;
  const hlDur = Number(hl.duration || 0);
  const durText = hlDur > 0 ? `${Math.floor(hlDur / 60)}:${String(Math.round(hlDur % 60)).padStart(2, "0")}` : "";
  return `
  <div class="project-head">
    <div>
      <h2>${esc(project.title || project.url)}</h2>
      <div class="project-meta">
        <span>Хайлайт · ${includedCount} из ${clips.length} сцен</span>
        ${durText ? `<span>итого ${durText}</span>` : ""}
        ${project.duration ? `<span>${fmtDur(project.duration)} исходник</span>` : ""}
        ${project.meta?.elapsed ? `<span>обработано за ${Math.round(project.meta.elapsed)} с</span>` : ""}
      </div>
    </div>
    <div class="project-actions">
      ${hlUrl ? `<a class="btn-primary" href="${esc(hlUrl)}" download="highlight.mp4" style="display:inline-flex;align-items:center;gap:7px">Скачать хайлайт</a>` : ""}
      ${hlUrl ? `<button type="button" class="btn-ghost" id="hlTikTokBtn">В очередь TikTok</button>` : ""}
      <button type="button" class="btn-ghost" id="hlChaptersBtn" title="Скопировать таймкоды для YouTube">Главы (YouTube)</button>
      <a class="btn-ghost" href="/api/projects/${project.id}/highlight/edl" download="highlight_${project.id}.edl" style="display:inline-flex;align-items:center">Экспорт EDL</a>
      <button type="button" class="btn-ghost" id="hlGenCopyBtn">Заголовки (AI)</button>
      <button class="btn-ghost" data-action="folder" title="Открыть папку с готовым MP4">${ICONS.folder} Открыть папку</button>
      <button class="btn-ghost" data-action="home">${ICONS.back} Новый</button>
      <button class="btn-ghost danger" data-action="delete">${ICONS.trash} Удалить</button>
    </div>
  </div>
  ${fallbackHTML(project)}
  ${asrWarningHTML(project)}
  ${project.error ? `<div class="error-box">${esc(project.error)}</div>` : ""}
  <div id="hlCopyBox" class="hl-copy-box hidden"></div>
  <div class="hl-wrap">
    <div class="hl-player-box">
      ${hlUrl ? `<video id="hlVideo" class="hl-player" controls preload="metadata" src="${esc(hlUrl)}"></video>` : `<div class="empty-box">Видео хайлайта не найдено.</div>`}
    </div>
    <div class="hl-scenes-box">
      <div class="hl-scenes-head">
        <b>Отобранные сцены (хронология)</b>
        <button type="button" class="btn-primary" id="hlRebuildBtn">Пересобрать хайлайт</button>
      </div>
      <div class="hl-search-row">
        <input type="text" id="hlTranscriptSearch" placeholder="Поиск по расшифровке фильма / стрима…" />
        <button type="button" class="mini-btn" id="hlSearchBtn">Найти</button>
      </div>
      <div id="hlSearchResults" class="hl-search-results hidden"></div>
      <div class="hl-scenes" id="hlScenesList">
        ${clips.map((c, idx) => {
          const checked = c.settings?.included !== false;
          const why = c.settings?.why || c.why || "";
          return `
            <div class="hl-scene ${checked ? "" : "is-off"}" data-id="${esc(c.id)}" data-start="${Number(c.start)}" data-end="${Number(c.end)}">
              <input type="checkbox" class="hl-scene-chk" data-id="${esc(c.id)}" ${checked ? "checked" : ""}/>
              <div class="hl-scene-body">
                <div class="hl-scene-top">
                  <span class="hl-scene-idx">#${idx + 1}</span>
                  <span class="hl-scene-time">${fmtTime(c.start)} – ${fmtTime(c.end)}</span>
                  <span class="hl-scene-dur">${Math.round(c.end - c.start)}с</span>
                </div>
                <div class="hl-scene-title">${esc(c.title || `Сцена ${idx + 1}`)}</div>
                ${why ? `<div class="hl-scene-why">${esc(why)}</div>` : ""}
                <div class="hl-scene-tools">
                  <button type="button" class="mini-btn" data-trim="start:-1" title="Начало на 1с раньше">←1с</button>
                  <button type="button" class="mini-btn" data-trim="start:1" title="Начало на 1с позже">+1с→</button>
                  <button type="button" class="mini-btn" data-trim="end:-1" title="Конец на 1с раньше">−1с←</button>
                  <button type="button" class="mini-btn" data-trim="end:1" title="Конец на 1с позже">→+1с</button>
                  <button type="button" class="mini-btn" data-extract="${esc(c.id)}" title="Вырезать эту сцену как отдельный клип">В клип</button>
                </div>
              </div>
            </div>`;
        }).join("")}
      </div>
    </div>
  </div>`;
}

function bindHighlight() {
  const btn = $("#hlRebuildBtn");
  if (!btn || !state.detail) return;
  const pid = state.detail.project.id;
  const list = $("#hlScenesList");
  if (list) {
    list.addEventListener("change", (e) => {
      const chk = e.target.closest(".hl-scene-chk");
      if (!chk) return;
      const row = chk.closest(".hl-scene");
      if (row) row.classList.toggle("is-off", !chk.checked);
    });
    list.addEventListener("click", async (e) => {
      const trimBtn = e.target.closest("button[data-trim]");
      if (trimBtn) {
        const row = trimBtn.closest(".hl-scene");
        if (!row) return;
        const [field, deltaStr] = trimBtn.dataset.trim.split(":");
        const delta = Number(deltaStr);
        let st = Number(row.dataset.start);
        let en = Number(row.dataset.end);
        if (field === "start") st = Math.max(0, Math.min(en - 1, st + delta));
        else en = Math.max(st + 1, en + delta);
        row.dataset.start = String(st);
        row.dataset.end = String(en);
        const tEl = row.querySelector(".hl-scene-time");
        const dEl = row.querySelector(".hl-scene-dur");
        if (tEl) tEl.textContent = `${fmtTime(st)} – ${fmtTime(en)}`;
        if (dEl) dEl.textContent = `${Math.round(en - st)}с`;
        return;
      }
      const extBtn = e.target.closest("button[data-extract]");
      if (extBtn) {
        const cid = extBtn.dataset.extract;
        extBtn.disabled = true;
        const orig = extBtn.textContent;
        extBtn.textContent = "Рендер…";
        try {
          const res = await api(`/api/projects/${pid}/highlight/extract-clip`, {
            method: "POST",
            body: JSON.stringify({ clip_id: cid }),
          });
          toast("Отдельный клип готов");
          if (res.url) window.open(res.url, "_blank", "noopener");
        } catch (err) {
          toast(err.message || "Не удалось вырезать клип", "err");
        } finally {
          extBtn.disabled = false;
          extBtn.textContent = orig;
        }
      }
    });
  }

  const chapBtn = $("#hlChaptersBtn");
  if (chapBtn) {
    chapBtn.addEventListener("click", async () => {
      try {
        const res = await api(`/api/projects/${pid}/highlight/chapters`);
        if (!res.text) { toast("Нет сцен для глав", "err"); return; }
        await navigator.clipboard.writeText(res.text);
        toast("Таймкоды глав скопированы в буфер");
      } catch (err) {
        toast(err.message || "Не удалось скопировать главы", "err");
      }
    });
  }

  const ttBtn = $("#hlTikTokBtn");
  if (ttBtn) {
    ttBtn.addEventListener("click", () => {
      openTikTokEnqueueModal(state.detail.project, []);
    });
  }

  const genBtn = $("#hlGenCopyBtn");
  if (genBtn) {
    genBtn.addEventListener("click", async () => {
      genBtn.disabled = true;
      const orig = genBtn.textContent;
      genBtn.textContent = "Генерирую…";
      try {
        const res = await api(`/api/projects/${pid}/generate-copy`, { method: "POST" });
        const box = $("#hlCopyBox");
        if (box) {
          box.innerHTML = `
            <div class="hl-copy-head"><b>Варианты заголовков и описания (${esc(res.provider || "AI")})</b>
              <button type="button" class="mini-btn" id="hlCopyClose">×</button>
            </div>
            <div class="hl-copy-titles">${(res.titles || []).map((t) => `<div class="hl-copy-item"><span>${esc(t)}</span></div>`).join("")}</div>
            ${res.description ? `<p class="hl-copy-desc">${esc(res.description)}</p>` : ""}
            ${(res.hashtags || []).length ? `<div class="hl-copy-tags">${esc(res.hashtags.join(" "))}</div>` : ""}`;
          box.classList.remove("hidden");
          const cls = $("#hlCopyClose");
          if (cls) cls.addEventListener("click", () => box.classList.add("hidden"));
        }
      } catch (err) {
        toast(err.message || "Не удалось сгенерировать", "err");
      } finally {
        genBtn.disabled = false;
        genBtn.textContent = orig;
      }
    });
  }

  const runSearch = async () => {
    const q = ($("#hlTranscriptSearch") || {}).value || "";
    const box = $("#hlSearchResults");
    if (!box) return;
    try {
      const res = await api(`/api/projects/${pid}/transcript?q=${encodeURIComponent(q.trim())}`);
      const segs = res.segments || [];
      if (!segs.length) {
        box.innerHTML = `<div class="opt-hint">Ничего не найдено</div>`;
      } else {
        box.innerHTML = segs.slice(0, 15).map((s) => `
          <div class="hl-search-item">
            <span><b>${fmtTime(s.start)}</b> ${esc(s.text)}</span>
            <button type="button" class="mini-btn" data-add-start="${s.start}" data-add-end="${Math.max(s.start + 12, s.end)}" data-add-title="${esc(s.text.slice(0, 50))}">+ В хайлайт</button>
          </div>`).join("");
      }
      box.classList.remove("hidden");
    } catch (err) {
      toast(err.message || "Ошибка поиска", "err");
    }
  };
  const sBtn = $("#hlSearchBtn");
  const sInp = $("#hlTranscriptSearch");
  if (sBtn) sBtn.addEventListener("click", runSearch);
  if (sInp) sInp.addEventListener("keydown", (e) => { if (e.key === "Enter") runSearch(); });
  const sBox = $("#hlSearchResults");
  if (sBox) {
    sBox.addEventListener("click", async (e) => {
      const addBtn = e.target.closest("button[data-add-start]");
      if (!addBtn) return;
      try {
        await api(`/api/projects/${pid}/highlight/add-scene`, {
          method: "POST",
          body: JSON.stringify({
            start: Number(addBtn.dataset.addStart),
            end: Number(addBtn.dataset.addEnd),
            title: addBtn.dataset.addTitle || "",
          }),
        });
        toast("Сцена добавлена — нажмите «Пересобрать хайлайт»");
        await openProject(pid);
      } catch (err) {
        toast(err.message || "Не удалось добавить сцену", "err");
      }
    });
  }

  btn.addEventListener("click", async () => {
    const edits = $$(".hl-scene").map((row) => ({
      id: row.dataset.id,
      start: Number(row.dataset.start),
      end: Number(row.dataset.end),
      included: Boolean(row.querySelector(".hl-scene-chk")?.checked),
    }));
    if (!edits.some((e) => e.included)) {
      toast("Выберите хотя бы одну сцену", "err");
      return;
    }
    btn.disabled = true;
    const origText = btn.textContent;
    btn.textContent = "Пересобираю…";
    try {
      const res = await api(`/api/projects/${pid}/highlight/rebuild`, {
        method: "POST",
        body: JSON.stringify({ edits }),
      });
      if (res.highlight_url) {
        const video = $("#hlVideo");
        if (video) { video.src = res.highlight_url; video.load(); }
      }
      await openProject(pid);
      toast("Хайлайт пересобран");
    } catch (err) {
      toast(err.message || "Не удалось пересобрать хайлайт", "err");
    } finally {
      btn.disabled = false;
      btn.textContent = origText;
    }
  });
}

function resultsToolbarHTML(ready) {
  if (!ready || !ready.length) return "";
  const selCount = ready.filter((c) => state.selectedClips.has(c.id)).length;
  const batchBar = selCount ? `
    <div class="batch-bar" id="batchBar">
      <b>Выбрано: ${selCount}</b>
      <select id="batchActionPreset">
        <option value="subs-on">Включить субтитры</option>
        <option value="subs-off">Убрать субтитры</option>
        <option value="trim-bars">Убрать чёрные полосы</option>
        <option value="mode-auto">Умный кроп</option>
        <option value="mode-blur">Размытый фон</option>
      </select>
      <button type="button" class="btn-primary" data-action="batch-apply">Применить к выбранным</button>
      <button type="button" class="mini-btn" data-action="tiktok-enqueue">В очередь TikTok</button>
      <button type="button" class="btn-ghost danger" data-action="batch-delete">Удалить выбранные</button>
      <button type="button" class="btn-ghost" data-action="select-none">Снять выделение</button>
    </div>` : "";
  return `
    <div class="results-toolbar">
      <button type="button" class="mini-btn" data-action="select-all">Выбрать все (${ready.length})</button>
      <button type="button" class="mini-btn" data-action="open-review">Быстрый отсмотр (клавиши)</button>
      <button type="button" class="mini-btn" data-action="tiktok-enqueue-all">Все клипы в TikTok</button>
    </div>
    ${batchBar}`;
}

function renderMain(force) {
  const main = $("#main");
  if (!state.current || !state.detail) {
    if (!state.current) {
      main.innerHTML = heroHTML();
      bindHero();
      state.mainKey = "hero";
    }
    return;
  }
  const project = state.detail.project;
  const clips = state.detail.clips;
  const running = ["queued", "running", "preparing", "processing"].includes(project.status);
  const key = `${project.id}:${project.status}:${clips.length}:${clips.map((c) => c.status).join("")}`;
  if (!force && running && state.mainKey === key) {
    updateProgress(project);
    return;
  }
  state.mainKey = key;
  if (running) {
    main.innerHTML = (project.meta && project.meta.live) ? streamHTML(project) : runningHTML(project);
    bindClips();
    updateProgress(project);
  } else if (project.status === "review") {
    main.innerHTML = reviewHTML(project);
  } else if (project.status === "cancelled") {
    main.innerHTML = cancelledHTML(project);
  } else if (project.status === "error") {
    main.innerHTML = errorHTML(project);
  } else {
    main.innerHTML = resultsHTML();
    if (project.options?.task_mode === "highlight" || project.highlight_url) {
      bindHighlight();
    } else {
      bindClips();
    }
  }
}

function bindClips() {
  const orderSelect = $("#exportOrder");
  if (orderSelect) {
    orderSelect.addEventListener("change", async () => {
      if (!state.detail) return;
      try {
        await api(`/api/projects/${state.detail.project.id}/options`, {
          method: "POST",
          body: JSON.stringify({ options: { export_order: orderSelect.value } })
        });
        state.detail.project.options = {
          ...(state.detail.project.options || {}),
          export_order: orderSelect.value
        };
        if (state.clipView) state.clipView.sort = orderSelect.value;
        const area = $("#clipsArea");
        if (area) area.innerHTML = clipsGridHTML();
        toast(orderSelect.value === "score" ? "Порядок: топ моменты" : "Порядок: по хронологии");
      } catch (err) {
        toast(err.message, "err");
      }
    });
  }
  const applyView = () => {
    const area = $("#clipsArea");
    if (area) {
      area.innerHTML = clipsGridHTML();
      bindClipGrid();
    }
  };
  const viewFields = [["clipMoodFilter", "mood"], ["clipTypeFilter", "type"], ["clipSort", "sort"]];
  viewFields.forEach(([id, key]) => {
    const el = $("#" + id);
    if (!el || el.dataset.bound === "1") return;
    el.dataset.bound = "1";
    el.addEventListener("change", () => {
      state.clipView = { ...(state.clipView || {}), [key]: el.value };
      applyView();
    });
  });
  bindClipGrid();
}

function bindClipGrid() {
  const grid = $("#clipsGrid");
  if (grid && grid.dataset.bound !== "1") {
    grid.dataset.bound = "1";
    grid.addEventListener("pointerover", (e) => {
      const media = e.target.closest(".clip-media");
      if (!media) return;
      const v = media.querySelector("video");
      if (v) v.play().catch(() => {});
    });
    grid.addEventListener("pointerout", (e) => {
      const media = e.target.closest(".clip-media");
      if (!media) return;
      if (media.contains(e.relatedTarget)) return;
      const v = media.querySelector("video");
      if (v) { v.pause(); try { v.currentTime = 0.1; } catch (_) {} }
    });
  }
}

/* ---------------- Sidebar ---------------- */

$("#projectList").addEventListener("click", (e) => {
  const btn = e.target.closest("[data-project]");
  if (btn) openProject(btn.dataset.project);
});

/* ---------------- Main delegated actions ---------------- */

$("#main").addEventListener("change", (e) => {
  const cb = e.target.closest("[data-select-clip]");
  if (!cb) return;
  if (cb.checked) state.selectedClips.add(cb.dataset.selectClip);
  else state.selectedClips.delete(cb.dataset.selectClip);
  renderMain(true);
});

$("#main").addEventListener("click", async (e) => {
  if (e.target.closest(".clip-check")) return;
  const projBtn = e.target.closest("[data-project]");
  if (projBtn) { openProject(projBtn.dataset.project); return; }

  const dlClip = e.target.closest("[data-download-clip]");
  if (dlClip) {
    const native = window.pywebview && window.pywebview.api && window.pywebview.api.save_clip;
    if (native) {
      e.preventDefault();
      try {
        const res = await window.pywebview.api.save_clip(dlClip.dataset.downloadClip);
        if (res && res.ok) toast(`Сохранено: ${res.path || res.folder || "файл"}`);
        else if (res && res.cancelled) { /* диалог закрыт — ничего не говорим */ }
        else toast((res && res.error) || "Не удалось сохранить", "err");
      } catch (err) { toast(err.message || "Не удалось сохранить", "err"); }
    }
    return;
  }

  const dlZip = e.target.closest("[data-download-zip]");
  if (dlZip) {
    const native = window.pywebview && window.pywebview.api && window.pywebview.api.save_zip;
    if (native) {
      e.preventDefault();
      try {
        const res = await window.pywebview.api.save_zip(dlZip.dataset.downloadZip);
        if (res && res.ok) toast(`Архив сохранён: ${res.path || res.folder || "файл"}`);
        else if (res && res.cancelled) { /* диалог закрыт */ }
        else toast((res && res.error) || "Не удалось сохранить архив", "err");
      } catch (err) { toast(err.message || "Не удалось сохранить архив", "err"); }
    }
    return;
  }

  const actionEl = e.target.closest("[data-action]");
  if (!actionEl) return;
  const action = actionEl.dataset.action;

  if (action === "home") {
    state.current = null;
    state.detail = null;
    state.mainKey = "";
    history.replaceState(null, "", location.pathname);
    clearTimeout(state.pollTimer);
    renderMain(true);
    renderSidebar();
    return;
  }

  if (action === "smart-all") {
    if (!state.detail) return;
    const ready = state.detail.clips.filter((c) => c.status === "ready" || c.status === "error");
    if (!ready.length) return;
    toast(`Пересобираю ${ready.length} клипов с умным кропом…`);
    for (const clip of ready) {
      api(`/api/clips/${clip.id}/rerender`, {
        method: "POST",
        body: JSON.stringify({ mode: "auto" })
      }).catch(() => {});
    }
    setTimeout(() => { loadDetail(true); schedulePoll(800); }, 700);
    return;
  }

  if (action === "stop-live") {
    if (!state.detail) return;
    try {
      await api(`/api/streams/${state.detail.project.id}/stop`, { method: "POST" });
      toast("Запись остановлена");
      schedulePoll(800);
    } catch (err) { toast(err.message, "err"); }
    return;
  }

  if (action === "cancel") {
    if (!state.detail) return;
    const pid = state.detail.project.id;
    try {
      await api(`/api/projects/${pid}/cancel`, { method: "POST" });
      if (state.tmplPid === pid) closeTemplate(true);
      toast("Загрузка отменена");
      await loadDetail(true);
      schedulePoll(600);
    } catch (err) { toast(err.message, "err"); }
    return;
  }

  if (action === "retry-cancelled") {
    if (!state.detail) return;
    const pid = state.detail.project.id;
    try {
      await api(`/api/projects/${pid}/retry`, { method: "POST", body: JSON.stringify({ prepare_only: true }) });
      await loadDetail(true);
      openTemplate(pid);
      schedulePoll(600);
    } catch (err) { toast(err.message, "err"); }
    return;
  }

  if (action === "folder") {
    if (!state.detail) return;
    const native = window.pywebview && window.pywebview.api && window.pywebview.api.open_project_folder;
    if (native) {
      try { await window.pywebview.api.open_project_folder(state.detail.project.id); }
      catch (err) { toast(err.message, "err"); }
    } else {
      try {
        await api(`/api/projects/open-folder?pid=${encodeURIComponent(state.detail.project.id)}`, { method: "POST" });
      } catch (err) {
        toast(err.message || "Не удалось открыть папку", "err");
      }
    }
    return;
  }

  if (action === "setup") {
    if (!state.detail) return;
    openTemplate(state.detail.project.id);
    return;
  }

  if (action === "retry-hd") {
    if (!state.detail) return;
    try {
      toast("Повторяю загрузку в 1080p…");
      await api(`/api/projects/${state.detail.project.id}/retry`, {
        method: "POST",
        body: JSON.stringify({ force_hd: true })
      });
      await loadDetail(true);
      schedulePoll(600);
    } catch (err) { toast(err.message, "err"); }
    return;
  }

  if (action === "retry") {
    if (!state.detail) return;
    if (!(await whisperStartWarning(state.detail.project.options || {}))) return;
    try {
      await api(`/api/projects/${state.detail.project.id}/retry`, { method: "POST" });
      toast("Запускаю обработку заново");
      await loadDetail(true);
      schedulePoll(600);
    } catch (err) { toast(err.message, "err"); }
    return;
  }

  if (action === "delete") {
    if (!state.detail) return;
    if (!confirm("Удалить проект и все клипы? Файлы будут стёрты с диска.")) return;
    try {
      await api(`/api/projects/${state.detail.project.id}`, { method: "DELETE" });
      state.projects = state.projects.filter((p) => p.id !== state.detail.project.id);
      state.current = null;
      state.detail = null;
      state.mainKey = "";
      clearTimeout(state.pollTimer);
      history.replaceState(null, "", location.pathname);
      renderSidebar();
      renderMain(true);
      toast("Проект удалён");
    } catch (err) { toast(err.message, "err"); }
    return;
  }

  if (action === "copy-tag") {
    const tag = actionEl.dataset.tag ? `#${actionEl.dataset.tag}` : "";
    if (tag) {
      navigator.clipboard.writeText(tag).then(() => toast(`Тег ${tag} скопирован`))
        .catch(() => toast("Не удалось скопировать", "err"));
    }
    return;
  }

  if (action === "select-all" && state.detail) {
    state.detail.clips.filter((c) => c.status === "ready").forEach((c) => state.selectedClips.add(c.id));
    renderMain(true);
    return;
  }

  if (action === "select-none") {
    state.selectedClips.clear();
    renderMain(true);
    return;
  }

  if (action === "open-review") {
    openReviewModal();
    return;
  }

  if (action === "batch-apply" && state.detail) {
    const ids = [...state.selectedClips];
    if (!ids.length) return;
    const kind = ($("#batchActionPreset") || {}).value || "subs-on";
    const map = {
      "subs-on": { subtitles: true },
      "subs-off": { subtitles: false },
      "trim-bars": { auto_trim_bars: true },
      "mode-auto": { mode: "auto" },
      "mode-blur": { mode: "blur" }
    };
    const patch = map[kind];
    if (!patch) return;
    try {
      const res = await api(`/api/projects/${state.detail.project.id}/clips/batch-rerender`, {
        method: "POST",
        body: JSON.stringify({ clip_ids: ids, patch })
      });
      toast(`Отправлено в перерендер: ${res.queued || 0}`);
      state.selectedClips.clear();
      await loadDetail(true);
      schedulePoll(700);
    } catch (err) { toast(err.message, "err"); }
    return;
  }

  if (action === "tiktok-enqueue" && state.detail) {
    const ids = [...state.selectedClips];
    if (ids.length) openTikTokEnqueueModal(state.detail.project, ids);
    return;
  }

  if (action === "tiktok-enqueue-all" && state.detail) {
    const readyIds = filteredClips().filter((c) => c.status === "ready").map((c) => c.id);
    if (readyIds.length) openTikTokEnqueueModal(state.detail.project, readyIds);
    return;
  }

  if (action === "batch-delete" && state.detail) {
    const ids = [...state.selectedClips];
    if (!ids.length) return;
    if (!confirm(`Удалить выбранные клипы (${ids.length})?`)) return;
    try {
      await api(`/api/projects/${state.detail.project.id}/clips/batch-delete`, {
        method: "POST",
        body: JSON.stringify({ clip_ids: ids })
      });
      state.selectedClips.clear();
      toast("Выбранные клипы удалены");
      await loadDetail(true);
    } catch (err) { toast(err.message, "err"); }
    return;
  }

  const card = actionEl.closest("[data-clip]");
  const clipId = card && card.dataset.clip;

  if (action === "copy" && clipId) {
    const clip = state.detail.clips.find((c) => c.id === clipId);
    try {
      await navigator.clipboard.writeText(clip.caption || clip.title || "");
      toast("Подпись с хештегами скопирована");
    } catch (_) { toast("Не удалось скопировать", "err"); }
    return;
  }

  if (action === "edit" && clipId) {
    openEditor(clipId);
  }
});

/* ---------------- Template preview ---------------- */

function templateDefaults(project) {
  const o = project.options || {};
  return {
    font: o.sub_font || "montserrat",
    size: Number(o.sub_size || 118),
    pos: o.sub_position || "bottom",
    offset: Number(o.sub_offset || 0),
    speed: o.sub_speed || "calm",
    accent: o.accent || "yellow",
    uppercase: o.uppercase !== false,
    showHook: o.show_hook !== false,
    subtitles: o.subtitles !== false,
    audio: Number(o.audio_track == null ? -1 : o.audio_track),
    audioLang: o.audio_lang || "auto",
    externalAudio: !!o.external_audio,
    externalTrack: Number(o.external_audio_track == null ? -1 : o.external_audio_track),
    audioOffset: Number(o.audio_offset || 0),
    exportOrder: o.export_order || "chrono"
  };
}

function templateOptions() {
  const base = (state.tmplDetail && state.tmplDetail.project.options) || {};
  const audioEl = $("#tpAudio");
  const dubUse = $("#tpDubUse");
  const dubTrack = $("#tpDubTrack");
  const dubOffset = $("#tpDubOffset");
  return {
    ...base,
    ...(state.tmplUniq || {}),
    sub_font: $("#tpFont").value,
    sub_size: Number($("#tpSize").value),
    sub_position: $("#tpPos").value,
    sub_offset: Number($("#tpOffset").value),
    sub_speed: ($("#tpSpeed .active") || {}).dataset?.val || "calm",
    subtitles: $("#tpSubs").checked,
    accent: state.tmplAccent,
    uppercase: $("#tpUpper").checked,
    show_hook: $("#tpHook").checked,
    audio_track: audioEl && audioEl.value !== "" ? Number(audioEl.value) : -1,
    audio_lang: $("#tpAudioLang") ? $("#tpAudioLang").value : (base.audio_lang || "auto"),
    external_audio: dubUse ? !!dubUse.checked : !!base.external_audio,
    external_audio_track: dubTrack && dubTrack.value !== "" ? Number(dubTrack.value) : -1,
    audio_offset: dubOffset && dubOffset.value !== "" ? Number(dubOffset.value) : 0,
    export_order: $("#tpExportOrder") ? $("#tpExportOrder").value : "chrono"
  };
}

function renderDub(project) {
  const name = $("#tpDubName");
  const use = $("#tpDubUse");
  const del = $("#tpDubDel");
  const btn = $("#tpDubBtn");
  const field = $("#tpDubField");
  const trackField = $("#tpDubTrackField");
  const track = $("#tpDubTrack");
  const offset = $("#tpDubOffset");
  const hint = $("#tpDubHint");
  if (!name || !use || !btn) return;
  if (field) {
    // Экономный режим качает только выбранные куски: общей дорожки там нет.
    field.style.display = (project && project.meta && project.meta.segments_mode) ? "none" : "";
  }
  const dub = project && project.dub;
  const o = (project && project.options) || {};
  if (!dub) {
    name.textContent = "не подключена";
    name.classList.add("muted");
    use.checked = false;
    use.disabled = true;
    if (del) del.classList.add("hidden");
    btn.textContent = "подключить";
    if (trackField) trackField.style.display = "none";
    if (offset) { offset.value = "0"; offset.disabled = true; }
    if (hint) hint.textContent = "Подключите отдельный аудиофайл или контейнер с русской дорожкой — он заменит звук оригинала. Положительный сдвиг задерживает звук, если голос опережает картинку.";
    const noDubSubs = $("#tpDubSubs");
    if (noDubSubs) {
      const attached = Number(((project && project.meta) || {}).subtitles_attached || 0);
      noDubSubs.textContent = attached ? `свои субтитры: ${attached} реплик` : "субтитры не приложены";
      noDubSubs.classList.toggle("muted", !attached);
    }
    return;
  }
  name.textContent = `${dub.name || "файл"} · ${fmtDur(dub.duration || 0)}`;
  name.classList.remove("muted");
  use.disabled = false;
  use.checked = !!o.external_audio;
  if (del) del.classList.remove("hidden");
  btn.textContent = "заменить";
  const tracks = Array.isArray(dub.audio_tracks) ? dub.audio_tracks : [];
  const selected = Number(o.external_audio_track == null ? -1 : o.external_audio_track);
  if (trackField && track) {
    if (tracks.length > 1) {
      track.innerHTML = `<option value="-1">По умолчанию</option>` + tracks.map((t) =>
        `<option value="${t.index}">${esc(audioTrackLabel(t))}</option>`).join("");
      track.value = tracks.some((t) => Number(t.index) === selected) ? String(selected) : "-1";
      trackField.style.display = "";
    } else {
      trackField.style.display = "none";
    }
  }
  if (offset) {
    offset.disabled = false;
    offset.value = String(Number(o.audio_offset || 0));
  }
  if (hint) {
    const known = Number((project && project.duration) || 0);
    const gap = known > 0 ? Math.abs(Number(dub.duration || 0) - known) : 0;
    hint.textContent = gap > 2
      ? `Длительности отличаются на ${gap.toFixed(1)} с — если голос разъехался с картинкой, поправьте сдвиг.`
      : "Дубляж заменит звук оригинала. Если голос отстаёт — увеличьте сдвиг, если спешит — уменьшите.";
  }
  const subsChip = $("#tpDubSubs");
  if (subsChip) {
    const attached = Number(((project && project.meta) || {}).subtitles_attached || 0);
    subsChip.textContent = attached ? `свои субтитры: ${attached} реплик` : "субтитры не приложены";
    subsChip.classList.toggle("muted", !attached);
  }
}

async function uploadDub(file) {
  if (!state.tmplPid || !file) return;
  const form = new FormData();
  form.append("file", file);
  try {
    const res = await api(`/api/projects/${state.tmplPid}/dub`, { method: "POST", body: form });
    if (state.tmplDetail && state.tmplDetail.project) {
      state.tmplDetail.project.dub = res.dub;
      state.tmplDetail.project.options = {
        ...(state.tmplDetail.project.options || {}),
        external_audio: true
      };
      renderDub(state.tmplDetail.project);
      const use = $("#tpDubUse");
      if (use) use.checked = true;
    }
    toast("Дубляж подключён — звук клипов заменится");
  } catch (err) {
    toast("Дубляж не принят: " + err.message, "err");
  }
}

async function deleteDub() {
  if (!state.tmplPid) return;
  try {
    await api(`/api/projects/${state.tmplPid}/dub`, { method: "DELETE" });
    if (state.tmplDetail && state.tmplDetail.project) {
      state.tmplDetail.project.dub = null;
      state.tmplDetail.project.options = {
        ...(state.tmplDetail.project.options || {}),
        external_audio: false
      };
      renderDub(state.tmplDetail.project);
    }
    toast("Дубляж убран — звук снова из оригинала");
  } catch (err) { toast(err.message, "err"); }
}

function renderAudioTracks(project, selected) {
  const field = $("#tpAudioField");
  const select = $("#tpAudio");
  if (!field || !select) return;
  const tracks = project.audio_tracks || (project.meta && project.meta.audio_tracks) || [];
  if ((project.meta && project.meta.segments_mode) || !Array.isArray(tracks) || tracks.length < 2) {
    field.style.display = "none";
    select.innerHTML = "";
    return;
  }
  const current = Number(selected);
  const fallback = tracks.find((t) => t.default) || tracks[0];
  const value = tracks.some((t) => Number(t.index) === current) ? current : Number(fallback.index);
  select.innerHTML = tracks.map((t) =>
    `<option value="${t.index}">${esc(audioTrackLabel(t))}</option>`
  ).join("");
  select.value = String(value);
  field.style.display = "";
}

function applyTemplateUniq(key) {
  const preset = UNIQ_PRESETS.find((p) => p.key === key);
  if (!preset) return;
  const o = preset.opts;
  state.tmplUniq = {
    hflip: o.hflip,
    tilt: o.tilt,
    speed: o.speed,
    pitch: o.pitch,
    jump_cuts: o.jumpCuts,
    cut_zoom: o.cutZoom
  };
  $$("#tpUniqPresets .preset-chip").forEach((b) => b.classList.toggle("active", b.dataset.uniq === key));
}

function markTemplateUniq() {
  const current = state.tmplUniq || {};
  const match = UNIQ_PRESETS.find((p) => {
    const o = p.opts;
    return !!current.hflip === o.hflip &&
      Number(current.tilt || 0) === o.tilt &&
      Number(current.speed || 1) === o.speed &&
      Number(current.pitch || 1) === o.pitch &&
      !!current.jump_cuts === o.jumpCuts &&
      !!current.cut_zoom === o.cutZoom;
  });
  $$("#tpUniqPresets .preset-chip").forEach((b) =>
    b.classList.toggle("active", !!match && b.dataset.uniq === match.key)
  );
}

function updateTemplatePreview() {
  const stage = $("#tmplStage");
  const cap = $("#tmplCaption");
  if (!stage || !cap) return;
  const font = $("#tpFont").value;
  const size = Number($("#tpSize").value);
  const pos = $("#tpPos").value;
  const offset = Number($("#tpOffset").value);
  const upper = $("#tpUpper").checked;
  const accent = state.tmplAccent || "yellow";
  const width = stage.clientWidth || 340;
  const px = Math.max(10, Math.round(size * 0.45 * (width / 1080)));
  cap.style.fontFamily = FONT_CSS[font] || "VCMontserrat";
  cap.style.fontSize = px + "px";
  cap.style.textTransform = upper ? "uppercase" : "none";
  cap.style.setProperty("--hl", ACCENT_HEX[accent] || ACCENT_HEX.yellow);
  const offsetPct = (offset / 1920) * 100;
  cap.style.transform = "";
  if (pos === "top") {
    cap.style.top = `${pxClamp(13.5 - offsetPct, 1, 90)}%`;
    cap.style.bottom = "auto";
    cap.style.transform = "translateY(0)";
  } else if (pos === "middle") {
    cap.style.top = `${pxClamp(50 - offsetPct, 2, 96)}%`;
    cap.style.bottom = "auto";
    cap.style.transform = "translateY(-50%)";
  } else {
    cap.style.top = "auto";
    cap.style.bottom = `${pxClamp(17.7 + offsetPct, 1, 90)}%`;
    cap.style.transform = "";
  }
  $("#tpSizeVal").textContent = size;
  $("#tpOffsetVal").textContent = offset;
  startCaptionPreview();
}

function startCaptionPreview() {
  clearInterval(state.tmplAnim);
  const cap = $("#tmplCaption");
  if (!cap) return;
  const words = $$(".w", cap);
  if (!words.length) return;
  const speed = (($("#tpSpeed .active") || {}).dataset || {}).val || "calm";
  let index = 0;
  const tick = () => {
    words.forEach((w, i) => w.classList.toggle("hl", i === index));
    index = (index + 1) % words.length;
  };
  tick();
  state.tmplAnim = setInterval(tick, SPEED_MS[speed] || SPEED_MS.calm);
}

function applyPreset(key) {
  const preset = STYLE_PRESETS.find((p) => p.key === key);
  if (!preset || !state.tmplDetail) return;
  const t = preset.opts;
  $("#tpFont").value = t.subFont;
  $("#tpSize").value = t.subSize;
  $("#tpPos").value = t.subPos;
  $("#tpOffset").value = t.subOffset;
  state.tmplAccent = t.accent;
  $("#tpUpper").checked = t.uppercase;
  $$("#tpAccents .swatch").forEach((b) => b.classList.toggle("active", b.dataset.val === t.accent));
  updateTemplatePreview();
}

function closeTemplate(keepProject) {
  const pid = state.tmplPid;
  clearTimeout(state.tmplTimer);
  clearInterval(state.tmplAnim);
  state.tmplTimer = null;
  state.tmplAnim = null;
  state.tmplPid = null;
  state.tmplDetail = null;
  state.subsToTemplate = false;
  $("#modal").classList.add("hidden");
  $("#modal").innerHTML = "";
  if (!keepProject) {
    // после закрытия окна возвращаем к проекту: там есть кнопка настроек
    if (pid) openProject(pid);
    else renderSidebar();
  }
}

function openTemplate(pid) {
  if (state.tmplPid === pid) return;
  clearTimeout(state.tmplTimer);
  state.tmplPid = pid;
  state.tmplDetail = null;
  clearInterval(state.tmplAnim);
  state.tmplAccent = "yellow";
  state.tmplUniq = null;
  state.tmplReady = false;

  $("#modal").innerHTML = `
    <div class="modal-backdrop" data-close="tmpl"></div>
    <div class="modal-panel tmpl-panel">
      <div class="modal-head">
        <h3>Настройка субтитров</h3>
        <button class="icon-btn" data-close="tmpl" aria-label="Закрыть" title="Закрыть">${ICONS.close}</button>
      </div>
      <div class="tmpl-body">
        <div class="tmpl-left">
          <div class="tmpl-stage" id="tmplStage">
            <video id="tmplVideo" muted loop playsinline></video>
            <div class="tmpl-caption" id="tmplCaption"><span class="w hl">ПРИМЕР</span> <span class="w">СУБТИТРОВ</span></div>
            <div class="tmpl-veil" id="tmplVeil">
              <span class="spinner"></span>
              <div id="tmplStageText">Загрузка видео…</div>
              <div class="tmpl-bar"><i id="tmplBar" style="width:2%"></i></div>
            </div>
          </div>
          <div class="tmpl-hint">Так будет выглядеть вертикальный кадр. Видео можно поставить на паузу.</div>
        </div>
        <div class="tmpl-right">
          <div class="field">
            <label>Шаблоны</label>
            <div class="preset-row">
              ${STYLE_PRESETS.map((p) => `<button class="preset-chip" data-preset="${p.key}">${p.label}</button>`).join("")}
            </div>
          </div>
          <div class="field" id="tpAudioField" style="display:none">
            <label>Дорожка звука</label>
            <select id="tpAudio"></select>
          </div>
          <div class="field">
            <label>Язык звука</label>
            <select id="tpAudioLang">
              <option value="auto">Как в источнике</option>
              <option value="ru">Русский</option>
              <option value="uk">Украинский</option>
              <option value="en">Английский</option>
              <option value="de">Немецкий</option>
              <option value="es">Испанский</option>
            </select>
            <span class="opt-hint">Для нового скачивания: если у источника несколько дорожек, возьмём дорожку этого языка. Ручной выбор ниже сильнее. Старые проекты не меняются.</span>
          </div>
          <div class="field" id="tpDubField">
            <label>Внешняя дорожка (дубляж)</label>
            <div class="dub-row">
              <span id="tpDubName" class="pending-file">не подключена</span>
              <button type="button" class="link-btn" id="tpDubBtn">подключить</button>
              <button type="button" class="link-btn hidden" id="tpDubDel">убрать</button>
            </div>
            <label class="toggle"><input type="checkbox" id="tpDubUse" disabled/><span class="track"></span><span>Заменить звук дубляжом</span></label>
            <div class="row2">
              <div class="field" id="tpDubTrackField" style="display:none">
                <label>Дорожка в файле</label>
                <select id="tpDubTrack"></select>
              </div>
              <div class="field">
                <label>Сдвиг звука, с</label>
                <input type="number" id="tpDubOffset" min="-300" max="300" step="0.1" value="0" />
              </div>
            </div>
            <span class="opt-hint" id="tpDubHint">Подключите отдельный аудиофайл или контейнер с русской дорожкой — он заменит звук оригинала. Положительный сдвиг задерживает звук, если голос опережает картинку.</span>
            <div class="dub-row">
              <span id="tpDubSubs" class="pending-file muted">субтитры не приложены</span>
              <button type="button" class="link-btn" id="tpSubsBtn">приложить субтитры</button>
            </div>
          </div>
          <div class="field">
            <label>Порядок экспорта</label>
            <select id="tpExportOrder">
              <option value="chrono">По хронологии</option>
              <option value="score">Топ моменты</option>
            </select>
          </div>
          <div class="field">
            <label>Уникализация</label>
            <div class="preset-row" id="tpUniqPresets">
              ${UNIQ_PRESETS.map((p) => `<button class="preset-chip" data-uniq="${p.key}">${p.label}</button>`).join("")}
            </div>
          </div>
          <div class="row2">
            <div class="field">
              <label>Шрифт</label>
              <div class="font-pick">
                <select id="tpFont">
                  ${fontOptionsHTML("")}
                </select>
                <button type="button" class="font-add" id="tpFontAdd" title="Загрузить свой шрифт">＋</button>
              </div>
            </div>
            <div class="field">
              <label>Положение</label>
              <select id="tpPos">
                ${SUB_POSITIONS.map(([k, label]) => `<option value="${k}">${label}</option>`).join("")}
              </select>
            </div>
          </div>
          <div class="row2">
            <div class="field">
              <label>Размер <b id="tpSizeVal">118</b></label>
              <input type="range" id="tpSize" min="70" max="180" step="2" value="118" />
            </div>
            <div class="field">
              <label title="Двигает субтитры по всей высоте кадра: от низа до верха">Сдвиг по вертикали <b id="tpOffsetVal">0</b></label>
              <input type="range" id="tpOffset" min="${SUB_OFFSET_MIN}" max="${SUB_OFFSET_MAX}" step="10" value="0" />
            </div>
          </div>
          <div class="field">
            <label>Темп субтитров</label>
            <div class="seg" id="tpSpeed">
              ${SUB_SPEEDS.map(([k, label]) => `<button data-val="${k}" class="active">${label}</button>`).join("")}
            </div>
          </div>
          <div class="field">
            <label>Цвет подсветки</label>
            <div class="swatches" id="tpAccents">
              ${swatchesHTML(state.tmplAccent || "yellow")}
            </div>
          </div>
          <div class="field">
            <label>Оформление</label>
            <div style="display:flex;gap:14px;flex-wrap:wrap">
              <label class="toggle"><input type="checkbox" id="tpSubs" checked/><span class="track"></span><span>Субтитры</span></label>
              <label class="toggle"><input type="checkbox" id="tpUpper" checked/><span class="track"></span><span>КАПСОМ</span></label>
              <label class="toggle"><input type="checkbox" id="tpHook" checked/><span class="track"></span><span>Хук сверху</span></label>
            </div>
          </div>
          <div class="tmpl-meta" id="tmplMeta"></div>
        </div>
      </div>
      <div class="modal-foot">
        <button class="btn-ghost" data-close="tmpl">Отмена</button>
        <button class="btn-primary" id="tmplStart" disabled>Сделать нарезки</button>
      </div>
    </div>`;

  $("#modal").classList.remove("hidden");
  updateTemplatePreview();

  $("#tpFont").addEventListener("change", updateTemplatePreview);
  const tpFontAdd = $("#tpFontAdd");
  if (tpFontAdd) tpFontAdd.addEventListener("click", () => {
    state.fontTarget = "#tpFont";
    $("#fontInput").click();
  });
  $("#tpSpeed").addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-val]");
    if (!btn) return;
    $$("#tpSpeed button").forEach((b) => b.classList.toggle("active", b === btn));
    startCaptionPreview();
  });
  $("#tpSize").addEventListener("input", updateTemplatePreview);
  $("#tpPos").addEventListener("change", updateTemplatePreview);
  $("#tpOffset").addEventListener("input", updateTemplatePreview);
  $("#tpUpper").addEventListener("change", updateTemplatePreview);
  const tpSubs = $("#tpSubs");
  if (tpSubs) tpSubs.addEventListener("change", () => {
    document.querySelectorAll(".tmpl-sub-control").forEach((el) => {
      el.style.opacity = tpSubs.checked ? "1" : "0.45";
    });
    updateTemplatePreview();
  });
  $("#tpAccents").addEventListener("click", (e) => {
    const b = e.target.closest(".swatch");
    if (!b) return;
    state.tmplAccent = b.dataset.val;
    $$("#tpAccents .swatch").forEach((x) => x.classList.toggle("active", x === b));
    updateTemplatePreview();
  });
  $$(".preset-chip[data-preset]", $("#modal")).forEach((btn) => btn.addEventListener("click", () => {
    $$(".preset-chip[data-preset]", $("#modal")).forEach((b) => b.classList.toggle("active", b === btn));
    applyPreset(btn.dataset.preset);
  }));
  $$("#tpUniqPresets .preset-chip").forEach((btn) => btn.addEventListener("click", () => {
    applyTemplateUniq(btn.dataset.uniq);
    updateTemplatePreview();
  }));
  $("#tmplStart").addEventListener("click", startFromTemplate);

  $("#tpDubBtn").addEventListener("click", () => $("#dubInput").click());
  const tpDubDel = $("#tpDubDel");
  if (tpDubDel) tpDubDel.addEventListener("click", deleteDub);
  const tpSubsBtn = $("#tpSubsBtn");
  if (tpSubsBtn) tpSubsBtn.addEventListener("click", () => {
    state.subsToTemplate = true;
    $("#subsInput").click();
  });

  tmplPoll();
}

async function tmplPoll() {
  if (!state.tmplPid) return;
  try {
    const detail = await api(`/api/projects/${state.tmplPid}`);
    state.tmplDetail = detail;
    const project = detail.project;
    const veil = $("#tmplVeil");
    const text = $("#tmplStageText");
    if (!veil) return;

    if (["preparing", "queued", "running", "processing"].includes(project.status)) {
      veil.classList.remove("hidden");
      text.textContent = project.stage || "Загрузка видео…";
      $("#tmplBar").style.width = Math.max(2, project.progress || 0) + "%";
      state.tmplTimer = setTimeout(tmplPoll, 1200);
      return;
    }
    if (project.status === "cancelled") {
      veil.classList.remove("hidden");
      veil.innerHTML = `<div class="tmpl-error">Обработка отменена</div>
        <button class="btn-ghost" id="tmplRetry">Начать заново</button>`;
      $("#tmplRetry").addEventListener("click", async () => {
        await api(`/api/projects/${project.id}/retry`, {
          method: "POST",
          body: JSON.stringify({ force_hd: false, prepare_only: true })
        });
        openTemplate(project.id);
      });
      return;
    }
    if (project.status === "error") {
      veil.classList.remove("hidden");
      veil.innerHTML = `<div class="tmpl-error">${esc(project.error || "Не удалось загрузить видео")}</div>
        <button class="btn-ghost" id="tmplRetry">Повторить загрузку</button>`;
      $("#tmplRetry").addEventListener("click", async () => {
        await api(`/api/projects/${project.id}/retry`, { method: "POST", body: JSON.stringify({ force_hd: false, prepare_only: true }) });
        openTemplate(project.id);
      });
      return;
    }
    if (project.status === "draft" || project.status === "review") {
      const defaults = templateDefaults(project);
      $("#tpFont").value = defaults.font;
      $("#tpSize").value = defaults.size;
      $("#tpPos").value = defaults.pos;
      $("#tpOffset").value = defaults.offset;
      $("#tpSubs").checked = defaults.subtitles !== false;
  $("#tpUpper").checked = defaults.uppercase;
      $("#tpHook").checked = defaults.showHook;
      const tpExportOrder = $("#tpExportOrder");
      if (tpExportOrder) tpExportOrder.value = defaults.exportOrder;
      $$("#tpSpeed button").forEach((b) => b.classList.toggle("active", b.dataset.val === defaults.speed));
      state.tmplAccent = defaults.accent;
      $$("#tpAccents .swatch").forEach((b) => b.classList.toggle("active", b.dataset.val === defaults.accent));
      renderAudioTracks(project, defaults.audio);
      const tpAudioLang = $("#tpAudioLang");
      if (tpAudioLang) tpAudioLang.value = defaults.audioLang;
      renderDub(project);
      if (state.tmplUniq === null) {
        const o = project.options || {};
        state.tmplUniq = {
          hflip: !!o.hflip,
          tilt: Number(o.tilt || 0),
          speed: Number(o.speed || 1),
          pitch: Number(o.pitch || 1),
          jump_cuts: !!o.jump_cuts,
          cut_zoom: !!o.cut_zoom
        };
      }
      markTemplateUniq();
      updateTemplatePreview();

      const video = $("#tmplVideo");
      if (project.source_url && video.getAttribute("src") !== project.source_url) {
        video.setAttribute("src", project.source_url);
        video.play().catch(() => {});
      }
      veil.classList.add("hidden");
      const startBtn = $("#tmplStart");
      if (project.status === "draft") {
        startBtn.disabled = false;
        startBtn.textContent = state.pendingFile ? "Загрузить и нарезать" : "Выбрать файл";
        const pendingName = state.pendingFile ? state.pendingFile.name : "файл не выбран";
        $("#tmplMeta").textContent = `Файл ещё не загружен · ${pendingName}`;
        return;
      }
      startBtn.disabled = false;
      startBtn.textContent = "Сделать нарезки";
      const m = project.meta || {};
      $("#tmplMeta").textContent = [
        m.segments_mode ? "Экономный режим: видео качается только для выбранных моментов" : "",
        m.pending ? `Найдено моментов: ${m.pending}` : "",
        !m.segments_mode && m.source_height ? `Источник: ${resLabel(m)}` : "",
        project.duration ? `Длительность: ${fmtDur(project.duration)}` : ""
      ].filter(Boolean).join(" · ");
      return;
    }
    if (project.status === "done") {
      closeTemplate(true);
      openProject(project.id);
    }
  } catch (err) {
    state.tmplTimer = setTimeout(tmplPoll, 1500);
  }
}

async function startFromTemplate() {
  if (!state.tmplPid || !state.tmplDetail) return;
  const btn = $("#tmplStart");
  btn.disabled = true;
  btn.innerHTML = '<span class="spinner"></span> Запуск';
  try {
    const project = state.tmplDetail.project;
    if (!["draft", "review"].includes(project.status)) {
      toast("Это видео уже обработано или ещё не готово к запуску", "err");
      btn.disabled = false;
      return;
    }
    const runOptions = templateOptions();
    if (!(await whisperStartWarning(runOptions))) {
      btn.disabled = false;
      btn.textContent = "Сделать нарезки";
      return;
    }
    if (project.status === "draft" && project.url === "local:source") {
      if (!state.pendingFile) {
        btn.disabled = false;
        btn.textContent = "Выбрать файл";
        $("#fileInput").click();
        return;
      }
      btn.innerHTML = '<span class="spinner"></span> Загружаю файл';
      const form = new FormData();
      form.append("file", state.pendingFile);
      await api(`/api/projects/${project.id}/upload`, { method: "POST", body: form });
      state.pendingFile = null;
      state.tmplDetail = await api(`/api/projects/${project.id}`);
    } else if (project.status === "draft") {
      btn.innerHTML = '<span class="spinner"></span> Запускаю';
      await api(`/api/projects/${project.id}/retry`, {
        method: "POST",
        body: JSON.stringify({ force_hd: false, prepare_only: false, options: runOptions })
      });
      tmplPoll();
      return;
    }
    await api(`/api/projects/${project.id}/start`, {
      method: "POST",
      body: JSON.stringify({ options: runOptions })
    });
    const pid = project.id;
    closeTemplate(true);
    toast("Шаблон применён — нарезаю видео");
    await loadProjects();
    openProject(pid);
    schedulePoll(500);
  } catch (err) {
    toast(err.message, "err");
    btn.disabled = false;
    btn.textContent = "Сделать нарезки";
  }
}

/* ---------------- Editor ---------------- *//* ---------------- Editor ---------------- */

function clipUrl(clip) {
  const p = state.detail.project.id;
  return `/media/${p}/clips/clip_${String(clip.idx + 1).padStart(2, "0")}.mp4?v=${Math.round(clip.updated_at || 0)}`;
}

function openEditor(clipId) {
  if (!state.detail || !state.detail.clips) return;
  const clip = state.detail.clips.find((c) => c.id === clipId);
  if (!clip) return;
  const project = state.detail.project;
  const liveDur = (project.meta && project.meta.live_duration) || 0;
  const knownDur = Number(project.duration || liveDur || 0);
  const maxT = knownDur > 0 ? Math.max(1, knownDur - 0.2) : Math.max(1, clip.end + 120);
  const s = clip.settings || {};
  const accent = s.accent || "yellow";
  const fontKey = s.sub_font || "montserrat";
  const fontSize = Number(s.sub_size || 118);
  const fontPos = s.sub_position || "bottom";
  const fontOffset = Number(s.sub_offset || 0);
  const subSpeed = s.sub_speed || "calm";
  let editorSplit = Number(s.split_ratio || 0.5);
  let editorPodcastRatio = Number(s.podcast_ratio || 0.5);
  let editorAdhdBg = String(s.adhd_bg || "");
  let adAssets = [];
  let adSelected = "";
  let adEvents = JSON.parse(JSON.stringify(s.ad_events || []));
  let adLayout = null;
  let promoSelected = String(s.promo_footage || "");
  const adhdSplitMin = Math.min(adhdLimits().min, Math.round(editorSplit * 100));
  const adhdSplitMax = adhdLimits().max;

  $("#modal").innerHTML = `
    <div class="modal-backdrop" data-close></div>
    <div class="modal-panel editor-modal">
      <div class="modal-head">
        <h3>Редактировать клип</h3>
        <button class="icon-btn" data-close aria-label="Закрыть" title="Закрыть">${ICONS.close}</button>
      </div>
      <div class="modal-body editor-body">
        <div class="editor-preview">
          <div class="ed-pv-head">
            <div class="ed-pv-tabs" id="edPvTabs">
              <button type="button" data-pv="live" class="active">Живой макет</button>
              <button type="button" data-pv="video">Готовый клип</button>
            </div>
            <span class="ed-aspect-tag" id="edAspectBadge">${esc(s.aspect || "9:16")}</span>
          </div>
          <div class="ed-stage-wrap" id="edStageWrap">
            <div class="ed-stage" id="edStage">
              <canvas id="edCanvas"></canvas>
              <div class="ed-promo-ov hidden" id="edPromoOv"></div>
              <div class="ed-hook" id="edHookView"></div>
              <div class="ed-sub" id="edSubView"></div>
              <div class="ed-stage-hint" id="edStageHint">Беру кадр из видео…</div>
            </div>
          </div>
          <div class="ed-seek-row" id="edSeekRow">
            <span>Кадр: <b id="edSeekVal">0.3</b> с</span>
            <input type="range" id="edPreviewSeek" min="0" max="10" step="0.1" value="0.3" />
          </div>
          <div class="ed-video-wrap hidden" id="edVideoWrap">
            <video id="edVideo" class="ed-video-small" src="${clipUrl(clip)}" controls playsinline></video>
          </div>
          <video id="edSrc" class="hidden" muted playsinline preload="auto" src="${project.source_url || ""}"></video>
        </div>

        <div class="editor-right">
          <div class="ed-tabs" id="edTabs">
            <button type="button" class="ed-tab active" data-edtab="frame">Кадр</button>
            <button type="button" class="ed-tab" data-edtab="subs">Субтитры</button>
            <button type="button" class="ed-tab" data-edtab="ads">Реклама</button>
            <button type="button" class="ed-tab" data-edtab="trim">Обрезка и звук</button>
          </div>

          <div class="ed-tab-panels">
            <div class="ed-pane" data-edpane="frame">
              <div class="row2">
                <div class="field">
                  <label>Формат кадра</label>
                  <select id="edAspect">
                    ${Object.entries(ASPECT_META).map(([a, m]) => `<option value="${a}" ${(s.aspect || "9:16") === a ? "selected" : ""}>${a} — ${m.short}</option>`).join("")}
                  </select>
                  <span class="opt-hint hidden" id="edAspectHint">При раскладке СДВГ/стрима или нижней врезке баннера формат фиксируется 9:16.</span>
                </div>
                <div class="field">
                  <label>Кадрирование</label>
                  <select id="edMode">
                    <option value="auto" ${s.mode === "auto" ? "selected" : ""}>Умный кроп (по лицу)</option>
                    <option value="blur" ${s.mode === "blur" || !s.mode ? "selected" : ""}>Размытый фон</option>
                    <option value="crop" ${s.mode === "crop" ? "selected" : ""}>По центру (обрезка)</option>
                  </select>
                </div>
                <div class="field">
                  <label>Площадка (безопасная зона)</label>
                  <select id="edPlatform">
                    ${PLATFORM_OPTIONS.map(([k, v]) => `<option value="${k}" ${(s.platform || "universal") === k ? "selected" : ""}>${v}</option>`).join("")}
                  </select>
                </div>
                <div class="field">
                  <label>Раскладка экрана</label>
                  <select id="edLayout">
                    <option value="" ${!s.layout ? "selected" : ""}>Обычная</option>
                    <option value="band" ${s.layout === "band" ? "selected" : ""}>Лицо крупно снизу</option>
                    <option value="band_top" ${s.layout === "band_top" ? "selected" : ""}>Лицо крупно сверху</option>
                    <option value="adhd" ${s.layout === "adhd" ? "selected" : ""}>Сплит-скрин (СДВГ)</option>
                    <option value="podcast" ${s.layout === "podcast" ? "selected" : ""}>Подкаст (два собеседника)</option>
                  </select>
                </div>
              </div>
              <div class="field ${s.mode === "auto" ? "" : "hidden"}" id="edCropSmoothField">
                <label>Плавность трекинга</label>
                <select id="edCropSmooth" data-schema="crop_smooth">
                  ${cropSmoothChoices().map(([k, v]) => `<option value="${k}" ${(s.crop_smooth || "off") === k ? "selected" : ""}>${v}</option>`).join("")}
                </select>
                <span class="opt-hint">Работает в режиме «Умный кроп»: убирает дрожание головы, но мгновенно переключается на резких склейках.</span>
              </div>
              <div class="row2 ed-adhd ${s.layout === "adhd" ? "" : "hidden"}" id="edAdhd">
                <div class="field">
                  <label>Основное видео <b id="edSplitVal">${Math.round(editorSplit * 100)}</b>%</label>
                  <input type="range" id="edSplit" min="${adhdSplitMin}" max="${adhdSplitMax}" step="1" value="${Math.round(editorSplit * 100)}" />
                  <span class="opt-hint">Границу можно тянуть прямо в превью.</span>
                </div>
                <div class="field">
                  <label>Нижний ролик</label>
                  <select id="edAdhdBg"><option value="">Случайный</option></select>
                  <button type="button" class="link-btn" id="edAdhdUploadBtn">загрузить своё видео</button>
                  <input type="file" id="edAdhdInput" class="hidden" accept="video/*" />
                </div>
                <div class="field"><label>Верх: заполнение</label>
                  <select id="edTopFill"><option value="cover" ${s.adhd_top_fill !== "contain" ? "selected" : ""}>Заполнить</option><option value="contain" ${s.adhd_top_fill === "contain" ? "selected" : ""}>Вписать целиком</option></select>
                </div>
                <div class="field"><label>Низ: заполнение</label>
                  <select id="edBottomFill"><option value="cover" ${s.adhd_bottom_fill !== "contain" ? "selected" : ""}>Заполнить</option><option value="contain" ${s.adhd_bottom_fill === "contain" ? "selected" : ""}>Вписать целиком</option></select>
                </div>
                <div class="field"><label>Верх: масштаб <b id="edTopScaleVal">${Math.round(Number(s.adhd_top_scale || 1) * 100)}</b>%</label>
                  <input type="range" id="edTopScale" data-schema="adhd_top_scale" data-schema-scale="100" min="50" max="200" step="5" value="${Math.round(Number(s.adhd_top_scale || 1) * 100)}" />
                </div>
                <div class="field"><label>Низ: масштаб <b id="edBottomScaleVal">${Math.round(Number(s.adhd_bottom_scale || 1) * 100)}</b>%</label>
                  <input type="range" id="edBottomScale" data-schema="adhd_bottom_scale" data-schema-scale="100" min="50" max="200" step="5" value="${Math.round(Number(s.adhd_bottom_scale || 1) * 100)}" />
                </div>
                <div class="field"><label>Низ: скорость <b id="edBottomSpeedVal">${Number(s.adhd_bottom_speed || 1).toFixed(2)}</b>×</label>
                  <input type="range" id="edBottomSpeed" data-schema="adhd_bottom_speed" data-schema-scale="100" min="25" max="400" step="5" value="${Math.round(Number(s.adhd_bottom_speed || 1) * 100)}" />
                </div>
                <div class="field"><label>Низ: звук <b id="edBottomVolumeVal">${Math.round(Number(s.adhd_bottom_volume || 0))}</b>%</label>
                  <input type="range" id="edBottomVolume" data-schema="adhd_bottom_volume" min="0" max="50" step="1" value="${Math.round(Number(s.adhd_bottom_volume || 0))}" />
                </div>
              </div>
              <div class="row2 ed-podcast ${s.layout === "podcast" ? "" : "hidden"}" id="edPodcast">
                <div class="field">
                  <label>Верхний собеседник <b id="edPodcastRatioVal">${Math.round(editorPodcastRatio * 100)}</b>%</label>
                  <input type="range" id="edPodcastRatio" data-schema="podcast_ratio" data-schema-scale="100" min="30" max="70" step="1" value="${Math.round(editorPodcastRatio * 100)}" />
                  <span class="opt-hint">Делит исходный горизонтальный кадр на две половины друг над другом.</span>
                </div>
                <div class="field">
                  <label>Диаризация</label>
                  <div style="display:flex;align-items:center;gap:14px;flex-wrap:wrap">
                    <label class="toggle"><input type="checkbox" id="edPodcastSwap" ${s.podcast_swap ? "checked" : ""}/><span class="track"></span><span>Поменять местами</span></label>
                    <label class="toggle"><input type="checkbox" id="edSpeakerFocus" ${s.speaker_focus ? "checked" : ""}/><span class="track"></span><span>Приглушать молчащего</span></label>
                    <label class="toggle"><input type="checkbox" id="edSpeakerLabels" ${s.speaker_labels ? "checked" : ""}/><span class="track"></span><span>Подписи A/B</span></label>
                  </div>
                  <span class="opt-hint">Нужны две аудиодорожки в исходнике: громкость каждой дорожки показывает, кто говорит.</span>
                </div>
              </div>
              <div class="row2">
                <div class="field">
                  <label>Уникализация кадра</label>
                  <div style="display:flex;align-items:center;gap:14px;flex-wrap:wrap">
                    <label class="toggle"><input type="checkbox" id="edHflip" ${s.hflip ? "checked" : ""}/><span class="track"></span><span>Зеркало</span></label>
                    <label class="toggle"><input type="checkbox" id="edCutZoom" ${s.cut_zoom ? "checked" : ""}/><span class="track"></span><span>Зум на склейках</span></label>
                    <label class="toggle"><input type="checkbox" id="edAutoTrimBars" ${s.auto_trim_bars ? "checked" : ""}/><span class="track"></span><span>Убирать чёрные полосы</span></label>
                  </div>
                </div>
                <div class="field">
                  <label>Наклон <b id="edTiltVal">${Number(s.tilt || 0)}</b>°</label>
                  <input type="range" id="edTilt" data-schema="tilt" min="0" max="3" step="0.5" value="${Number(s.tilt || 0)}" />
                </div>
              </div>
              <div class="row2">
                <div class="field">
                  <label>Область вебки (x,y,w,h)</label>
                  <input type="text" id="edFacecamRect" placeholder="0.02,0.02,0.22,0.22" value="${esc(s.facecam_rect || "")}" />
                </div>
                <div class="field">
                  <label>Область фильма/игры (x,y,w,h)</label>
                  <div style="display:flex;gap:6px;align-items:center">
                    <input type="text" id="edContentRect" placeholder="0.20,0.00,0.80,1.00" value="${esc(s.content_rect || "")}" style="flex:1" />
                    <button type="button" class="mini-btn" id="edPickRoiBtn">Мышкой</button>
                  </div>
                </div>
              </div>
            </div>

            <div class="ed-pane hidden" data-edpane="subs">
              <div class="field">
                <div style="display:flex;align-items:center;gap:16px;flex-wrap:wrap">
                  <label class="toggle"><input type="checkbox" id="edSubs" ${s.subtitles !== false ? "checked" : ""}/><span class="track"></span><span>Показывать субтитры</span></label>
                  <label class="toggle"><input type="checkbox" id="edUpper" ${s.uppercase !== false ? "checked" : ""}/><span class="track"></span><span>КАПСОМ</span></label>
                  <label class="toggle"><input type="checkbox" id="edShowHook" ${s.show_hook !== false ? "checked" : ""}/><span class="track"></span><span>Хук сверху</span></label>
                </div>
              </div>
              <div class="field">
                <label>Заголовок на видео (хук)</label>
                <input type="text" id="edHook" maxlength="90" value="${esc(clip.hook || clip.title || "")}" />
              </div>
              <div class="field">
                <label>Текст субтитров <span style="color:var(--muted-2);font-weight:400">— правьте слова, длинные фразы сами влезут в экран</span></label>
                <textarea id="edText" rows="3" style="width:100%;resize:vertical">${esc((clip.words || []).map((w) => w.word).join(" "))}</textarea>
              </div>
              <div class="row2">
                <div class="field">
                  <label>Шрифт субтитров</label>
                  <div class="font-pick">
                    <select id="edFont">${fontOptionsHTML(fontKey)}</select>
                    <button type="button" class="font-add" id="edFontAdd" title="Загрузить свой шрифт">＋</button>
                  </div>
                  <div class="font-sample ed-sample" id="edFontSample" style="font-family:${FONT_CSS[fontKey] || "VCMontserrat"}">ПРИМЕР СУБТИТРОВ</div>
                </div>
                <div class="field">
                  <label>Базовое положение</label>
                  <select id="edPos">
                    ${SUB_POSITIONS.map(([k, label]) => `<option value="${k}" ${fontPos === k ? "selected" : ""}>${label}</option>`).join("")}
                  </select>
                </div>
              </div>
              <div class="row2">
                <div class="field">
                  <label>Размер <b id="edSizeVal">${fontSize}</b></label>
                  <input type="range" id="edSize" data-schema="sub_size" min="70" max="180" step="2" value="${fontSize}" />
                </div>
                <div class="field">
                  <label title="Двигает субтитры по всей высоте кадра: от низа до верха">Сдвиг по вертикали <b id="edOffVal">${fontOffset}</b></label>
                  <input type="range" id="edOffset" data-schema="sub_offset" min="${SUB_OFFSET_MIN}" max="${SUB_OFFSET_MAX}" step="10" value="${fontOffset}" />
                </div>
                <div class="field">
                  <label>Межстрочный интервал <b id="edLineGapVal">${Number(s.line_gap || 0)}</b></label>
                  <input type="range" id="edLineGap" data-schema="line_gap" min="0" max="80" step="2" value="${Number(s.line_gap || 0)}" />
                </div>
                <div class="field">
                  <label>Темп субтитров</label>
                  <div class="seg" id="edSpeed">
                    ${SUB_SPEEDS.map(([k, label]) => `<button data-val="${k}" class="${subSpeed === k ? "active" : ""}">${label}</button>`).join("")}
                  </div>
                </div>
              </div>
              <div class="field">
                <label>Цвет подсветки</label>
                <div class="swatches" id="edAccents">${swatchesHTML(accent)}</div>
              </div>
            </div>

            <div class="ed-pane hidden" data-edpane="ads" id="edAdsBlock">
              <div class="promo-head">
                <label class="toggle"><input type="checkbox" id="edAdsEnabled" ${s.ads_enabled !== false ? "checked" : ""}/><span class="track"></span><span>Показывать рекламный баннер</span></label>
                <button type="button" class="link-btn" id="edPromoUpload">+ загрузить баннер (.mp4, .mov, .webm, .gif, .png)</button>
                <input type="file" id="edAdInput" class="hidden" accept="image/*,.gif,video/mp4,video/webm,video/quicktime"/>
              </div>
              <div class="layers-row" id="edLayers" title="Порядок слоёв снизу вверх"></div>
              <div class="ad-assets" id="edAdAssets">Загрузка библиотеки баннеров…</div>
              <div class="promo-box" id="edPromoBox">
                <div class="row2">
                  <div class="field">
                    <label>Баннер клипа</label>
                    <div class="promo-pick">
                      <select id="edPromoSelect" data-schema="promo_footage">
                        <option value="">Не выбран</option>
                        <option value="random">Случайный (видео / GIF)</option>
                      </select>
                      <button type="button" class="icon-btn hidden" id="edPromoDel" title="Удалить баннер из библиотеки">×</button>
                    </div>
                  </div>
                  <div class="field">
                    <label>Как вклеить баннер</label>
                    <select id="edPromoMode" data-schema="promo_mode">
                      <option value="overlay" ${s.promo_mode !== "split_bottom" ? "selected" : ""}>Поверх видео (наложение)</option>
                      <option value="split_bottom" ${s.promo_mode === "split_bottom" ? "selected" : ""}>Нижняя врезка под видео</option>
                    </select>
                  </div>
                  <div class="field">
                    <label>Удаление фона (хромакей)</label>
                    <select id="edPromoKey" data-schema="promo_key_color">
                      <option value="none" ${(s.promo_key_color || "none") === "none" ? "selected" : ""}>Нет (как есть / альфа)</option>
                      <option value="green" ${s.promo_key_color === "green" ? "selected" : ""}>Убрать зелёный экран</option>
                      <option value="black" ${s.promo_key_color === "black" ? "selected" : ""}>Убрать чёрный фон</option>
                    </select>
                  </div>
                  <div class="field">
                    <label>Звук баннера <b id="edPromoAudioVolVal">${Math.round(Number(s.promo_audio_vol || 0))}</b>%</label>
                    <input type="range" id="edPromoAudioVol" data-schema="promo_audio_vol" min="0" max="100" step="1" value="${Math.round(Number(s.promo_audio_vol || 0))}" />
                  </div>
                </div>
                <div class="row2 ${s.promo_mode === "split_bottom" ? "hidden" : ""}" id="edPromoOverlayOpts">
                  <div class="field">
                    <label>Ширина баннера <b id="edPromoScaleVal">${Math.round(Number(s.promo_scale || 60))}</b>%</label>
                    <input type="range" id="edPromoScale" data-schema="promo_scale" min="30" max="100" step="1" value="${Math.round(Number(s.promo_scale || 60))}" />
                  </div>
                  <div class="field">
                    <label>Позиция на экране</label>
                    <select id="edPromoPos" data-schema="promo_pos">
                      <option value="bottom" ${(s.promo_pos || "bottom") === "bottom" ? "selected" : ""}>Снизу над интерфейсом</option>
                      <option value="top" ${s.promo_pos === "top" ? "selected" : ""}>Сверху</option>
                      <option value="center" ${s.promo_pos === "center" ? "selected" : ""}>По центру</option>
                      <option value="custom" ${s.promo_pos === "custom" ? "selected" : ""}>Точная X/Y</option>
                    </select>
                  </div>
                </div>
                <div class="row2 ${s.promo_mode !== "split_bottom" && s.promo_pos === "custom" ? "" : "hidden"}" id="edPromoCustomPos">
                  <div class="field">
                    <label>Координата X <b id="edPromoXVal">${Number(s.promo_x ?? 0.5).toFixed(2)}</b></label>
                    <input type="range" id="edPromoX" data-schema="promo_x" min="0" max="1" step="0.01" value="${Number(s.promo_x ?? 0.5)}" />
                  </div>
                  <div class="field">
                    <label>Координата Y <b id="edPromoYVal">${Number(s.promo_y ?? 0.5).toFixed(2)}</b></label>
                    <input type="range" id="edPromoY" data-schema="promo_y" min="0" max="1" step="0.01" value="${Number(s.promo_y ?? 0.5)}" />
                  </div>
                </div>
                <div class="row2 ${s.promo_mode === "split_bottom" ? "" : "hidden"}" id="edPromoSplitOpts">
                  <div class="field">
                    <label>Доля основного видео <b id="edPromoSplitVal">${Math.round(Number(s.promo_split_ratio || 0.7) * 100)}</b>%</label>
                    <input type="range" id="edPromoSplitRatio" data-schema="promo_split_ratio" data-schema-scale="100" min="40" max="85" step="1" value="${Math.round(Number(s.promo_split_ratio || 0.7) * 100)}" />
                  </div>
                  <div class="field">
                    <label>Заполнение нижней области</label>
                    <select id="edPromoFill" data-schema="promo_fill">
                      <option value="cover" ${s.promo_fill !== "contain" ? "selected" : ""}>Заполнить (с обрезкой)</option>
                      <option value="contain" ${s.promo_fill === "contain" ? "selected" : ""}>Вписать целиком</option>
                    </select>
                  </div>
                  <span class="opt-hint ${s.layout === "adhd" ? "" : "hidden"}" id="edPromoAdhdHint">Нижняя врезка баннера заменит ролик СДВГ в этом клипе.</span>
                </div>
                <div class="row2" id="edPromoTimingOpts">
                  <div class="field">
                    <label>Когда показывать</label>
                    <select id="edPromoTiming" data-schema="promo_timing" ${s.promo_mode === "split_bottom" ? 'disabled title="В режиме снизу баннер всегда играет весь клип"' : ""}>
                      <option value="loop" ${(s.promo_timing || "loop") === "loop" ? "selected" : ""}>Весь клип (цикл)</option>
                      <option value="start" ${s.promo_timing === "start" ? "selected" : ""}>Один раз со старта</option>
                      <option value="periodic" ${s.promo_timing === "periodic" ? "selected" : ""}>Каждые N секунд</option>
                      <option value="end" ${s.promo_timing === "end" ? "selected" : ""}>В конце клипа</option>
                    </select>
                    <span class="opt-hint ${s.promo_mode === "split_bottom" ? "" : "hidden"}" id="edPromoTimingNote">В режиме «Нижняя врезка» баннер всегда идёт весь клип.</span>
                  </div>
                  <div class="field" id="edPromoStartWrap">
                    <label>Старт, с</label>
                    <input type="number" id="edPromoStartSec" data-schema="promo_start_sec" min="0" max="7200" step="0.5" value="${Number(s.promo_start_sec ?? 2)}" />
                  </div>
                  <div class="field" id="edPromoDurWrap">
                    <label>Длительность, с</label>
                    <input type="number" id="edPromoDurSec" data-schema="promo_duration_sec" min="0.5" max="300" step="0.5" value="${Number(s.promo_duration_sec ?? 4)}" />
                  </div>
                  <div class="field" id="edPromoPeriodWrap">
                    <label>Период, с</label>
                    <input type="number" id="edPromoPeriodSec" data-schema="promo_period_sec" min="2" max="600" step="1" value="${Number(s.promo_period_sec ?? 20)}" />
                  </div>
                </div>
              </div>
              <div class="ad-timeline" id="edAdTimeline"></div>
              <details ${adEvents.length ? "open" : ""}>
                <summary class="opt-hint" style="cursor:pointer">Точечные вставки с паузой клипа на таймлайне (${adEvents.length})</summary>
                <div style="display:flex;flex-direction:column;gap:8px;margin-top:8px">
                  <div class="ad-actions">
                    <button type="button" class="mini-btn" id="edAdReplaceBtn">Вклеить с паузой (в текущий момент)</button>
                    <button type="button" class="mini-btn" id="edAdOverlayBtn">Наложить по времени</button>
                  </div>
                  <div class="ad-list" id="edAdList"></div>
                </div>
              </details>
            </div>

            <div class="ed-pane hidden" data-edpane="trim">
              <div class="row2">
                <div class="field">
                  <label>Начало клипа, с</label>
                  <div class="range-row">
                    <input type="range" id="edStart" min="0" max="${maxT}" step="0.1" value="${clip.start}" />
                    <input type="number" id="edStartNum" min="0" max="${maxT}" step="0.1" value="${clip.start.toFixed(1)}" />
                  </div>
                  <div class="nudge-row">
                    <button type="button" class="mini-btn" data-nudge="start:-1">−1 с</button>
                    <button type="button" class="mini-btn" data-nudge="start:-0.2">−0.2</button>
                    <button type="button" class="mini-btn" data-nudge="start:0.2">+0.2</button>
                    <button type="button" class="mini-btn" data-nudge="start:1">+1 с</button>
                    <button type="button" class="mini-btn" data-nudge="start:word">к слову</button>
                  </div>
                </div>
                <div class="field">
                  <label>Конец клипа, с</label>
                  <div class="range-row">
                    <input type="range" id="edEnd" min="0" max="${maxT}" step="0.1" value="${clip.end}" />
                    <input type="number" id="edEndNum" min="0" max="${maxT}" step="0.1" value="${clip.end.toFixed(1)}" />
                  </div>
                  <div class="nudge-row">
                    <button type="button" class="mini-btn" data-nudge="end:-1">−1 с</button>
                    <button type="button" class="mini-btn" data-nudge="end:-0.2">−0.2</button>
                    <button type="button" class="mini-btn" data-nudge="end:0.2">+0.2</button>
                    <button type="button" class="mini-btn" data-nudge="end:1">+1 с</button>
                    <button type="button" class="mini-btn" data-nudge="end:word">к слову</button>
                  </div>
                  <div class="ed-dur" id="edDur"></div>
                </div>
              </div>
              <div class="row2">
                <div class="field">
                  <label>Монтаж и ритм</label>
                  <label class="toggle"><input type="checkbox" id="edJumpCuts" ${s.jump_cuts ? "checked" : ""}/><span class="track"></span><span>Вырезать паузы</span></label>
                  <label class="toggle"><input type="checkbox" id="edCensorEnabled" ${s.censor_enabled ? "checked" : ""}/><span class="track"></span><span>Запикивать мат и стоп-слова</span></label>
                  <div class="row2 ${s.censor_enabled ? "" : "hidden"}" id="edCensorBox">
                    <div class="field"><label>Режим цензуры</label><select id="edCensorMode">
                      <option value="beep" ${s.censor_mode !== "mute" ? "selected" : ""}>Бип 1000 Гц</option>
                      <option value="mute" ${s.censor_mode === "mute" ? "selected" : ""}>Тишина</option>
                    </select></div>
                    <div class="field"><label>Свои стоп-слова</label><input type="text" id="edCensorWords" value="${esc(s.censor_words || "")}" placeholder="через запятую" /></div>
                  </div>
                  <label class="toggle"><input type="checkbox" id="edFillerCuts" ${s.filler_cuts ? "checked" : ""}/><span class="track"></span><span>Вырезать паразитов</span></label>
                  <label class="toggle"><input type="checkbox" id="edSceneCuts" ${s.scene_cuts ? "checked" : ""}/><span class="track"></span><span>Склейки по сценам</span></label>
                </div>
                <div class="field">
                  <label>Скорость <b id="edSpeedRVal">${Number(s.speed || 1).toFixed(2)}</b>×</label>
                  <input type="range" id="edSpeedR" data-schema="speed" min="1" max="1.1" step="0.01" value="${Number(s.speed || 1)}" />
                </div>
                <div class="field">
                  <label>Питч звука <b id="edPitchVal">${Number(s.pitch || 1).toFixed(2)}</b>×</label>
                  <input type="range" id="edPitch" data-schema="pitch" min="0.95" max="1.05" step="0.01" value="${Number(s.pitch || 1)}" />
                </div>
                <div class="field">
                  <label>Сдвиг дубляжа, с</label>
                  <input type="number" id="edDubOffset" min="-300" max="300" step="0.1" value="${Number(s.audio_offset || 0)}" ${project.dub ? "" : "disabled"} />
                </div>
              </div>
              <div class="field">
                <label class="toggle"><input type="checkbox" id="edDub" ${s.external_audio ? "checked" : ""} ${project.dub ? "" : "disabled"}/><span class="track"></span><span>Дубляж вместо оригинала</span></label>
                ${project.dub ? "" : `<span class="opt-hint">Дубляж не подключён — добавьте файл в настройке проекта.</span>`}
              </div>
              <div class="field">
                <label>Подпись для публикации</label>
                <textarea id="edCaption">${esc(clip.caption || "")}</textarea>
              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="modal-foot">
        <button class="btn-ghost" data-close>Отмена</button>
        <button class="btn-primary" id="edSave">Перерендерить</button>
      </div>
    </div>`;

  $("#modal").classList.remove("hidden");

  /* --- Переключение вкладок редактора и режима превью --- */
  $$("#edTabs .ed-tab").forEach((tab) => tab.addEventListener("click", () => {
    const key = tab.dataset.edtab;
    $$("#edTabs .ed-tab").forEach((t) => t.classList.toggle("active", t === tab));
    $$(".ed-pane").forEach((p) => p.classList.toggle("hidden", p.dataset.edpane !== key));
  }));
  $$("#edPvTabs button").forEach((btn) => btn.addEventListener("click", () => {
    const modePv = btn.dataset.pv;
    $$("#edPvTabs button").forEach((b) => b.classList.toggle("active", b === btn));
    const showVideo = modePv === "video";
    $("#edStageWrap").classList.toggle("hidden", showVideo);
    $("#edSeekRow").classList.toggle("hidden", showVideo);
    $("#edVideoWrap").classList.toggle("hidden", !showVideo);
    if (!showVideo) requestAnimationFrame(() => { drawFrame(); updateEditorPreview(); });
  }));

  let chosenAccent = accent;
  $("#edAccents").addEventListener("click", (e) => {
    const b = e.target.closest(".swatch");
    if (!b) return;
    chosenAccent = b.dataset.val;
    $$(".swatch", $("#edAccents")).forEach((x) => x.classList.toggle("active", x === b));
    updateEditorPreview();
  });

  /* --- Живой предпросмотр: формат, кадрирование, субтитры, баннер --- */
  const stage = $("#edStage");
  const canvas = $("#edCanvas");
  const srcVideo = $("#edSrc");
  const subView = $("#edSubView");
  const hookView = $("#edHookView");
  const stageHint = $("#edStageHint");
  const promoOv = $("#edPromoOv");

  const effectiveAspect = () => {
    const layout = $("#edLayout") ? $("#edLayout").value : "";
    const promoOn = !$("#edAdsEnabled") || $("#edAdsEnabled").checked;
    const promoVal = $("#edPromoSelect") ? $("#edPromoSelect").value : promoSelected;
    const promoSplit = promoOn && Boolean(promoVal) && $("#edPromoMode") && $("#edPromoMode").value === "split_bottom";
    const forced = promoSplit || layout === "adhd" || layout === "band" || layout === "band_top";
    return { aspect: forced ? "9:16" : ($("#edAspect") ? $("#edAspect").value : "9:16"), forced };
  };

  const syncStageGeometry = () => {
    if (!stage) return { w: 1080, h: 1920, aspect: "9:16" };
    const { aspect, forced } = effectiveAspect();
    const px = ASPECT_PX[aspect] || ASPECT_PX["9:16"];
    const [aw, ah] = aspect.split(":").map(Number);
    stage.style.aspectRatio = `${aw} / ${ah}`;
    stage.classList.toggle("is-wide", aw >= ah);
    stage.classList.toggle("is-tall", aw < ah);
    const badge = $("#edAspectBadge");
    if (badge) badge.textContent = forced ? `${aspect} (раскладка)` : aspect;
    const ahint = $("#edAspectHint");
    if (ahint) ahint.classList.toggle("hidden", !forced);
    return { w: px.w, h: px.h, aspect };
  };

  const drawCover = (ctx, video, dx, dy, dw, dh) => {
    const vw = video.videoWidth, vh = video.videoHeight;
    if (!vw || !vh) return;
    const scale = Math.max(dw / vw, dh / vh);
    const sw = dw / scale, sh = dh / scale;
    const sx = (vw - sw) / 2, sy = (vh - sh) / 2;
    ctx.drawImage(video, sx, sy, sw, sh, dx, dy, dw, dh);
  };

  const drawContain = (ctx, video, dx, dy, dw, dh) => {
    const vw = video.videoWidth, vh = video.videoHeight;
    if (!vw || !vh) return;
    const scale = Math.min(dw / vw, dh / vh);
    const tw = vw * scale, th = vh * scale;
    ctx.drawImage(video, 0, 0, vw, vh, dx + (dw - tw) / 2, dy + (dh - th) / 2, tw, th);
  };

  const drawFacecam = (ctx, fc, dx, dy, dw, dh, rounded) => {
    if (!fc) return;
    ctx.save();
    if (rounded) {
      const r = Math.min(dw, dh) * 0.08;
      ctx.beginPath();
      ctx.moveTo(dx + r, dy);
      ctx.arcTo(dx + dw, dy, dx + dw, dy + dh, r);
      ctx.arcTo(dx + dw, dy + dh, dx, dy + dh, r);
      ctx.arcTo(dx, dy + dh, dx, dy, r);
      ctx.arcTo(dx, dy, dx + dw, dy, r);
      ctx.closePath();
      ctx.clip();
    }
    const vw = srcVideo.videoWidth, vh = srcVideo.videoHeight;
    const fx = Math.max(0, fc.x), fy = Math.max(0, fc.y);
    const fw = Math.min(fc.w, vw - fx), fh = Math.min(fc.h, vh - fy);
    const scale = Math.max(dw / fw, dh / fh);
    const sw = dw / scale, sh = dh / scale;
    ctx.drawImage(srcVideo, fx + (fw - sw) / 2, fy + (fh - sh) / 2, sw, sh, dx, dy, dw, dh);
    ctx.restore();
  };

  const drawFrame = () => {
    const geom = syncStageGeometry();
    if (!stage || !canvas || !srcVideo || !srcVideo.videoWidth) return;
    const dpr = window.devicePixelRatio || 1;
    const w = Math.max(1, Math.round(stage.clientWidth * dpr));
    const h = Math.max(1, Math.round(stage.clientHeight * dpr));
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
    const mirror = $("#edHflip") ? $("#edHflip").checked : false;
    const tiltDeg = $("#edTilt") ? Number($("#edTilt").value) : 0;
    const parts = [];
    if (tiltDeg > 0) parts.push("scale(1.06)", `rotate(${tiltDeg}deg)`);
    if (mirror) parts.push("scaleX(-1)");
    canvas.style.transform = parts.join(" ");
    const ctx = canvas.getContext("2d");
    const layout = $("#edLayout") ? $("#edLayout").value : "";
    const cropMode = $("#edMode") ? $("#edMode").value : "auto";
    const fc = (s && s.facecam) || null;
    const k = w / geom.w;
    const promoOn = !$("#edAdsEnabled") || $("#edAdsEnabled").checked;
    const promoVal = $("#edPromoSelect") ? $("#edPromoSelect").value : promoSelected;
    const promoSplit = promoOn && Boolean(promoVal) && $("#edPromoMode") && $("#edPromoMode").value === "split_bottom";

    ctx.clearRect(0, 0, w, h);
    if (promoSplit) {
      const pRatio = $("#edPromoSplitRatio") ? Number($("#edPromoSplitRatio").value) / 100 : 0.7;
      const geometry = window.VCGeometry
        ? VCGeometry.splitGeometry(w, h, pRatio)
        : { top_h: Math.round(h * pRatio), bottom_h: h - Math.round(h * pRatio) };
      const topH = geometry.top_h;
      drawCover(ctx, srcVideo, 0, 0, w, topH);
      ctx.fillStyle = "#101116";
      ctx.fillRect(0, topH, w, h - topH);
      ctx.fillStyle = "rgba(250,204,21,0.72)";
      ctx.textAlign = "center";
      ctx.font = `${Math.max(9, Math.round(22 * k))}px VCMontserrat, sans-serif`;
      ctx.fillText("рекламный баннер", w / 2, topH + (h - topH) / 2);
      ctx.textAlign = "start";
      stage.style.cursor = "";
      ctx.strokeStyle = "rgba(250,204,21,0.4)";
      ctx.lineWidth = Math.max(1, Math.round(2 * k));
      ctx.beginPath(); ctx.moveTo(0, topH); ctx.lineTo(w, topH); ctx.stroke();
    } else if (layout === "band" && fc) {
      const topH = Math.round(h * 1280 / 1920);
      drawCover(ctx, srcVideo, 0, 0, w, topH);
      ctx.fillStyle = "#000";
      ctx.fillRect(0, topH, w, h - topH);
      drawFacecam(ctx, fc, 0, topH, w, h - topH, false);
    } else if (layout === "band_top" && fc) {
      const bandH = Math.round(h * 640 / 1920);
      drawFacecam(ctx, fc, 0, 0, w, bandH, false);
      drawCover(ctx, srcVideo, 0, bandH, w, h - bandH);
    } else if (layout === "adhd") {
      const geometry = window.VCGeometry
        ? VCGeometry.splitGeometry(w, h, editorSplit)
        : { top_h: Math.round(h * editorSplit), bottom_h: h - Math.round(h * editorSplit) };
      const topH = geometry.top_h;
      drawCover(ctx, srcVideo, 0, 0, w, topH);
      ctx.fillStyle = "#101116";
      ctx.fillRect(0, topH, w, h - topH);
      ctx.fillStyle = "rgba(255,255,255,0.38)";
      ctx.textAlign = "center";
      ctx.font = `${Math.max(9, Math.round(22 * k))}px VCMontserrat, sans-serif`;
      ctx.fillText("нижний ролик", w / 2, topH + (h - topH) / 2);
      ctx.textAlign = "start";
      stage.style.cursor = "ns-resize";
      ctx.strokeStyle = "rgba(255,255,255,0.18)";
      ctx.lineWidth = Math.max(1, Math.round(2 * k));
      ctx.beginPath(); ctx.moveTo(0, topH); ctx.lineTo(w, topH); ctx.stroke();
    } else if (cropMode === "blur") {
      ctx.save();
      ctx.filter = "blur(16px) brightness(0.72)";
      drawCover(ctx, srcVideo, -w * 0.06, -h * 0.06, w * 1.12, h * 1.12);
      ctx.restore();
      drawContain(ctx, srcVideo, 0, 0, w, h);
    } else {
      drawCover(ctx, srcVideo, 0, 0, w, h);
    }
    if (stageHint) stageHint.classList.add("hidden");
  };

  const updatePromoOverlayPreview = (geom) => {
    if (!promoOv || !stage) return;
    const adsOn = !$("#edAdsEnabled") || $("#edAdsEnabled").checked;
    const val = $("#edPromoSelect") ? $("#edPromoSelect").value : promoSelected;
    const mode = ($("#edPromoMode") || {}).value || "overlay";
    if (!adsOn || !val || mode !== "overlay") {
      promoOv.classList.add("hidden");
      promoOv.innerHTML = "";
      return;
    }
    const scalePct = Math.max(30, Math.min(100, Number(($("#edPromoScale") || {}).value || 60)));
    const pos = ($("#edPromoPos") || {}).value || "bottom";
    const px = Math.max(0, Math.min(1, Number(($("#edPromoX") || {}).value ?? 0.5)));
    const py = Math.max(0, Math.min(1, Number(($("#edPromoY") || {}).value ?? 0.5)));
    const zone = PLATFORM_ZONES[$("#edPlatform") ? $("#edPlatform").value : "universal"] || PLATFORM_ZONES.universal;
    const topPct = Math.max(24, Math.round(zone.top * geom.h / 1920)) / geom.h * 100;
    const botPct = Math.max(24, Math.round(zone.bottom * geom.h / 1920)) / geom.h * 100;
    const assetObj = adAssets.find((a) => a.id === val);
    const ratio = (assetObj && assetObj.width && assetObj.height)
      ? (assetObj.height / assetObj.width) : 0.42;
    const stageW = Math.max(1, stage.clientWidth);
    const stageH = Math.max(1, stage.clientHeight);
    const boxW = stageW * (scalePct / 100);
    const boxH = Math.min(stageH * 0.45, Math.max(22, boxW * ratio));

    promoOv.classList.remove("hidden");
    promoOv.style.width = `${scalePct}%`;
    promoOv.style.height = `${Math.round(boxH)}px`;
    promoOv.style.transform = "";
    promoOv.style.top = "";
    promoOv.style.bottom = "";
    promoOv.style.left = "";

    if (pos === "center") {
      promoOv.style.left = "50%";
      promoOv.style.top = "50%";
      promoOv.style.transform = "translate(-50%, -50%)";
    } else if (pos === "top") {
      promoOv.style.left = "50%";
      promoOv.style.top = `${topPct}%`;
      promoOv.style.transform = "translateX(-50%)";
    } else if (pos === "custom") {
      const leftPx = Math.max(0, Math.min(stageW - boxW, stageW * px - boxW / 2));
      const topPx = Math.max(0, Math.min(stageH - boxH, stageH * py - boxH / 2));
      promoOv.style.left = `${Math.round(leftPx)}px`;
      promoOv.style.top = `${Math.round(topPx)}px`;
    } else {
      promoOv.style.left = "50%";
      promoOv.style.bottom = `${botPct}%`;
      promoOv.style.transform = "translateX(-50%)";
    }
    if (assetObj && assetObj.kind !== "video" && assetObj.url) {
      promoOv.innerHTML = `<img src="${assetObj.url}" alt="">`;
    } else {
      const label = val === "random" ? "Случайный баннер" : (assetObj ? assetObj.name : "Баннер");
      promoOv.innerHTML = `<span>${esc(label)}</span>`;
    }
  };

  const previewSeek = $("#edPreviewSeek");
  const updatePreviewSeekRange = () => {
    if (!previewSeek) return;
    const a = Number($("#edStart") ? $("#edStart").value : clip.start);
    const b = Number($("#edEnd") ? $("#edEnd").value : clip.end);
    previewSeek.min = String(a);
    previewSeek.max = String(Math.max(a + 0.5, b));
    const cur = Number(previewSeek.value);
    if (cur < a || cur > b) previewSeek.value = String(Math.min(b, a + 0.3).toFixed(1));
    const lbl = $("#edSeekVal");
    if (lbl) lbl.textContent = (Number(previewSeek.value) - a).toFixed(1);
  };
  const seekSource = () => {
    if (!srcVideo || !srcVideo.src) return;
    updatePreviewSeekRange();
    const target = Math.max(0, Number(previewSeek ? previewSeek.value : (Number(start.value) + 0.3)));
    try {
      if (Math.abs(srcVideo.currentTime - target) > 0.25) srcVideo.currentTime = target;
      else drawFrame();
    } catch (_) {}
  };
  if (previewSeek) previewSeek.addEventListener("input", () => {
    const a = Number($("#edStart") ? $("#edStart").value : clip.start);
    const lbl = $("#edSeekVal");
    if (lbl) lbl.textContent = Math.max(0, Number(previewSeek.value) - a).toFixed(1);
    seekSource();
  });

  if (srcVideo) {
    srcVideo.addEventListener("loadeddata", seekSource);
    srcVideo.addEventListener("seeked", drawFrame);
    if (srcVideo.readyState >= 2) seekSource();
  }

  const updateEditorPreview = () => {
    const geom = syncStageGeometry();
    if (!stage || !subView) return;
    const W = stage.clientWidth || 1;
    const stageH = Math.max(1, stage.clientHeight);
    const k = W / geom.w;
    const yScale = geom.h / 1920;
    const resScale = (geom.w === 1080 && geom.h === 1920)
      ? 1.0 : Math.max(0.66, Math.min(geom.w / 1080, geom.h / 1920));
    const zone = PLATFORM_ZONES[$("#edPlatform") ? $("#edPlatform").value : "universal"] || PLATFORM_ZONES.universal;
    let size = Number($("#edSize") ? $("#edSize").value : 118) * 0.45 * k * resScale;
    const position = $("#edPos") ? $("#edPos").value : "bottom";
    const offset = Number($("#edOffset") ? $("#edOffset").value : 0);
    const lineGap = Number($("#edLineGap") ? $("#edLineGap").value : 0);
    const upper = $("#edUpper") ? $("#edUpper").checked : true;
    const showSubs = $("#edSubs") ? $("#edSubs").checked : true;
    const showHook = $("#edShowHook") ? $("#edShowHook").checked : true;
    const fontKey = $("#edFont") ? $("#edFont").value : "montserrat";

    const rawText = (($("#edText") ? $("#edText").value : "") || "").trim() || "Пример субтитров";
    const words = rawText.split(/\s+/).filter(Boolean).slice(0, 6);
    const displayWords = words.map((w) => (upper ? w.toUpperCase() : w));
    const lineHtml = displayWords.map((w, i) => `<span class="w ${i === 0 ? "hl" : ""}">${esc(w)}</span>`).join(" ");

    subView.style.fontFamily = FONT_CSS[fontKey] || "VCMontserrat";
    subView.style.fontSize = size + "px";
    subView.innerHTML = lineHtml;
    subView.style.display = showSubs && words.length ? "block" : "none";
    subView.style.lineHeight = (1.15 + lineGap / 90).toFixed(2);
    // Подгоняем размер в превью, если одиночное длинное слово шире сцены.
    const maxSafePx = W * 0.86;
    if (showSubs && words.length) {
      let longestPx = 0;
      $$(".w", subView).forEach((el) => {
        longestPx = Math.max(longestPx, el.getBoundingClientRect().width);
      });
      if (longestPx > maxSafePx && longestPx > 0) {
        size = Math.max(8, size * (maxSafePx / longestPx));
        subView.style.fontSize = size + "px";
      }
    }

    subView.style.top = "";
    subView.style.bottom = "";
    subView.style.transform = "";
    if (position === "top") {
      const y = ((zone.top + 120) * yScale - offset * yScale) * (stageH / geom.h);
      subView.style.top = pxClamp(y, 8, stageH - 8) + "px";
    } else if (position === "middle") {
      const y = stageH / 2 - (offset * yScale) * (stageH / geom.h);
      subView.style.top = pxClamp(y, 8, stageH - 8) + "px";
      subView.style.transform = "translateY(-50%)";
    } else {
      const layoutNow = $("#edLayout") ? $("#edLayout").value : "";
      const bandLift = (layoutNow === "band") ? 640 * yScale : 0;
      const promoOn = !$("#edAdsEnabled") || $("#edAdsEnabled").checked;
      const promoVal = $("#edPromoSelect") ? $("#edPromoSelect").value : promoSelected;
      const promoSplit = promoOn && Boolean(promoVal) && $("#edPromoMode") && $("#edPromoMode").value === "split_bottom";
      const splitRatio = $("#edPromoSplitRatio") ? Number($("#edPromoSplitRatio").value) / 100 : 0.7;
      const splitReserve = promoSplit ? Math.round(1920 * (1 - splitRatio)) : 0;
      const baseBottom = Math.max(320, zone.bottom + 60, splitReserve + 60) * yScale;
      const fromBottom = (baseBottom + offset * yScale + bandLift) * (stageH / geom.h);
      subView.style.bottom = pxClamp(fromBottom, 8, stageH - 8) + "px";
    }
    subView.style.setProperty("--hl", ACCENT_HEX[chosenAccent] || ACCENT_HEX.yellow);

    const hookText = ($("#edHook") ? $("#edHook").value : "").trim();
    if (hookView) {
      hookView.textContent = upper ? hookText.toUpperCase() : hookText;
      hookView.style.fontFamily = FONT_CSS[fontKey] || "VCMontserrat";
      hookView.style.fontSize = Math.max(9, size * 0.8) + "px";
      const layoutNow = $("#edLayout") ? $("#edLayout").value : "";
      const hookLift = layoutNow === "band_top" ? 640 * yScale * (stageH / geom.h) : 0;
      hookView.style.top = Math.max(6, (zone.top + 40) * yScale * (stageH / geom.h) + hookLift) + "px";
      hookView.style.display = showHook && showSubs && hookText ? "block" : "none";
      hookView.style.lineHeight = (1.1 + lineGap / 110).toFixed(2);
    }
    updatePromoOverlayPreview(geom);
  };

  const edCensorEl = $("#edCensorEnabled");
  if (edCensorEl) edCensorEl.addEventListener("change", () => {
    const box = $("#edCensorBox");
    if (box) box.classList.toggle("hidden", !edCensorEl.checked);
  });
  const edModeEl = $("#edMode");
  const syncCropSmoothField = () => {
    const f = $("#edCropSmoothField");
    if (f && edModeEl) f.classList.toggle("hidden", edModeEl.value !== "auto");
  };
  if (edModeEl) edModeEl.addEventListener("change", syncCropSmoothField);

  ["edText", "edHook", "edFont", "edSize", "edPos", "edOffset", "edLineGap",
   "edUpper", "edSubs", "edShowHook", "edPlatform", "edLayout", "edAspect", "edMode",
   "edHflip", "edTilt"]
    .forEach((id) => {
      const el = $("#" + id);
      if (!el) return;
      el.addEventListener("input", () => { drawFrame(); updateEditorPreview(); });
      el.addEventListener("change", () => {
        drawFrame();
        requestAnimationFrame(() => { drawFrame(); updateEditorPreview(); });
      });
    });

  const edSplit = $("#edSplit");
  const setEditorSplit = (value) => {
    const min = edSplit ? Number(edSplit.min) / 100 : 0.25;
    editorSplit = Math.min(adhdLimits().max / 100, Math.max(min, Math.round(value * 100) / 100));
    if (edSplit) edSplit.value = String(Math.round(editorSplit * 100));
    const label = $("#edSplitVal");
    if (label) label.textContent = String(Math.round(editorSplit * 100));
  };
  if (edSplit) edSplit.addEventListener("input", () => {
    setEditorSplit(Number(edSplit.value) / 100);
    drawFrame();
  });
  let draggingSplit = false;
  const splitFromEvent = (ev) => {
    if (!$("#edAdhd") || $("#edAdhd").classList.contains("hidden")) return;
    const rect = stage.getBoundingClientRect();
    if (!rect.height) return;
    setEditorSplit((ev.clientY - rect.top) / rect.height);
    drawFrame();
  };
  stage.addEventListener("pointerdown", (ev) => {
    if (!$("#edAdhd") || $("#edAdhd").classList.contains("hidden")) return;
    draggingSplit = true;
    try { stage.setPointerCapture(ev.pointerId); } catch (_) {}
    splitFromEvent(ev);
  });
  stage.addEventListener("pointermove", (ev) => { if (draggingSplit) splitFromEvent(ev); });
  const stopSplitDrag = () => { draggingSplit = false; };
  stage.addEventListener("pointerup", stopSplitDrag);
  stage.addEventListener("pointercancel", stopSplitDrag);
  const edLayoutNow = $("#edLayout");
  if (edLayoutNow) edLayoutNow.addEventListener("change", () => {
    const block = $("#edAdhd");
    if (block) block.classList.toggle("hidden", edLayoutNow.value !== "adhd");
    stage.style.cursor = edLayoutNow.value === "adhd" ? "ns-resize" : "";
    drawFrame();
    updateEditorPreview();
  });
  ["edTopScale", "edBottomScale", "edBottomSpeed", "edBottomVolume"].forEach((id) => {
    const el = $("#" + id);
    if (!el) return;
    const label = $("#" + id + "Val");
    el.addEventListener("input", () => {
      if (label) label.textContent = id === "edBottomSpeed"
        ? Number(el.value / 100).toFixed(2) : el.value;
    });
  });
  if (stage) {
    stage.style.cursor = ($("#edLayout") && $("#edLayout").value === "adhd") ? "ns-resize" : "";
  }
  api("/api/adhd-bg").then((data) => {
    const select = $("#edAdhdBg");
    if (!select) return;
    const files = (data && data.files) || [];
    const local = editorAdhdBg.startsWith("local:") ? editorAdhdBg : "";
    select.innerHTML = `<option value="">Случайный</option>`
      + (local && project.adhd_bg_url ? `<option value="${local}">Своё видео проекта</option>` : "")
      + files.map((f) => `<option value="${esc(f.name)}">${esc(f.name)}</option>`).join("");
    select.value = files.some((f) => f.name === editorAdhdBg) || local ? editorAdhdBg : "";
    select.addEventListener("change", () => { editorAdhdBg = select.value; });
  }).catch(() => {});
  const adhdUpload = $("#edAdhdUploadBtn");
  if (adhdUpload) adhdUpload.addEventListener("click", () => $("#edAdhdInput").click());
  const adhdInput = $("#edAdhdInput");
  if (adhdInput) adhdInput.addEventListener("change", async (ev) => {
    const file = ev.target.files && ev.target.files[0];
    ev.target.value = "";
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    try {
      const res = await api(`/api/projects/${project.id}/adhd-bg`, { method: "POST", body: form });
      editorAdhdBg = `local:${res.name}`;
      const select = $("#edAdhdBg");
      if (select) {
        select.insertAdjacentHTML("afterbegin", `<option value="${editorAdhdBg}">Своё видео проекта</option>`);
        select.value = editorAdhdBg;
      }
      toast("Нижнее видео загружено");
    } catch (err) { toast(err.message, "err"); }
  });

  /* --- Рекламные баннеры партнёрок --- */
  const renderAdAssets = () => {
    const box = $("#edAdAssets");
    if (!box) return;
    if (!adAssets.length) {
      box.innerHTML = `<div class="opt-hint">Библиотека пуста: загрузите баннер (.mp4, .mov, .webm, .gif, .png).</div>`;
      return;
    }
    box.innerHTML = adAssets.map((a) => `<div class="ad-asset ${a.id === promoSelected || a.id === adSelected ? "active" : ""}" data-ad="${a.id}" title="Выбрать: ${esc(a.name)}">
      ${a.kind === "video" ? `<span class="ad-kind">▶</span>` : `<img src="${a.url}" alt="">`}
      <span>${esc(a.name)}</span>
      <button type="button" class="ad-asset-del" data-addel-asset="${a.id}" title="Удалить из библиотеки">×</button>
    </div>`).join("");
    $$("[data-ad]", box).forEach((card) => card.addEventListener("click", (ev) => {
      if (ev.target.closest("[data-addel-asset]")) return;
      const id = card.dataset.ad;
      adSelected = id;
      promoSelected = id;
      renderPromoSelect();
      renderAdAssets();
      syncPromoUi();
    }));
    $$("[data-addel-asset]", box).forEach((btn) => btn.addEventListener("click", async (ev) => {
      ev.stopPropagation();
      const id = btn.dataset.addelAsset;
      try {
        await api(`/api/ads/${encodeURIComponent(id)}`, { method: "DELETE" });
        adAssets = adAssets.filter((a) => a.id !== id);
        if (adSelected === id) adSelected = adAssets[0] ? adAssets[0].id : "";
        if (promoSelected === id) promoSelected = "";
        renderPromoSelect();
        renderAdAssets();
        syncPromoUi();
        toast("Баннер удалён из библиотеки");
      } catch (err) { toast(err.message, "err"); }
    }));
  };
  const adAssetName = (id) => (adAssets.find((a) => a.id === id) || {}).name || id;
  const renderAdList = () => {
    const box = $("#edAdList");
    if (!box) return;
    if (!adEvents.length) { box.innerHTML = `<div class="opt-hint">Точечных вставок нет.</div>`; return; }
    const byId = {};
    ((adLayout && adLayout.events) || []).forEach((e) => { byId[e.id] = e; });
    box.innerHTML = adEvents.map((e, i) => {
      const mapped = byId[e.id] || {};
      const startT = mapped.start_final == null ? "?" : Number(mapped.start_final).toFixed(2);
      const endT = mapped.end_final == null ? "?" : Number(mapped.end_final).toFixed(2);
      return `<div class="ad-row" data-adrow="${i}">
        <b>${e.kind === "replace" ? "врезка" : "наложение"}</b>
        <span>${esc(adAssetName(e.asset))}</span>
        <span class="muted">${startT}–${endT} с</span>
        <button type="button" class="icon-btn" data-addel="${i}" title="Удалить">×</button></div>`;
    }).join("");
    $$("button[data-addel]", box).forEach((b) => b.addEventListener("click", () => {
      adEvents.splice(Number(b.dataset.addel), 1);
      refreshAdTimeline();
    }));
  };
  const promoWindowsPreview = (dur) => {
    const asset = $("#edPromoSelect") ? $("#edPromoSelect").value : promoSelected;
    const adsOn = $("#edAdsEnabled") ? $("#edAdsEnabled").checked : true;
    if (!adsOn || !asset || dur < 0.2) return [];
    const mode = $("#edPromoMode") ? $("#edPromoMode").value : "overlay";
    if (mode === "split_bottom") return [[0, dur]];
    const timing = $("#edPromoTiming") ? $("#edPromoTiming").value : "loop";
    if (timing === "loop") return [[0, dur]];
    const len = Math.max(0.2, Number(($("#edPromoDurSec") || {}).value || 4));
    const st = Math.max(0, Number(($("#edPromoStartSec") || {}).value || 2));
    if (timing === "start") {
      const e = Math.min(dur, st + len);
      return e - st >= 0.2 ? [[st, e]] : [];
    }
    if (timing === "end") {
      const s0 = Math.max(0, dur - len);
      return dur - s0 >= 0.2 ? [[s0, dur]] : [];
    }
    if (timing === "periodic") {
      const period = Math.max(0.5, Number(($("#edPromoPeriodSec") || {}).value || 20));
      const eff = Math.min(len, period);
      const out = [];
      for (let c = st; c < dur - 0.05 && out.length < 200; c += period) {
        const e = Math.min(dur, c + eff);
        if (e - c >= 0.2) out.push([c, e]);
      }
      return out;
    }
    return [[0, dur]];
  };
  const renderAdTimeline = () => {
    const bar = $("#edAdTimeline");
    if (!bar) return;
    const total = Math.max(0.5, Number(adLayout && adLayout.duration) || (clip.end - clip.start));
    const items = (adLayout && adLayout.events) || [];
    const promoWins = promoWindowsPreview(total);
    const promoHtml = promoWins.map(([ws, we]) => {
      const left = Math.max(0, Math.min(100, ws / total * 100));
      const width = Math.max(2, Math.min(100 - left, (we - ws) / total * 100));
      return `<span class="ad-block promo" style="left:${left}%;width:${width}%" title="Баннер: ${ws.toFixed(2)}–${we.toFixed(2)} с">баннер</span>`;
    }).join("");
    bar.innerHTML = promoHtml + items.map((e) => {
      const left = Math.max(0, Math.min(100, Number(e.start_final || 0) / total * 100));
      const width = Math.max(2, Math.min(100 - left, (Number(e.end_final || 0) - Number(e.start_final || 0)) / total * 100));
      return `<button type="button" class="ad-block ${e.kind === "replace" ? "replace" : "overlay"}" data-adblock="${esc(e.id)}" style="left:${left}%;width:${width}%" title="${esc(adAssetName(e.asset))}: ${Number(e.start_final).toFixed(2)}–${Number(e.end_final).toFixed(2)} с">${e.kind === "replace" ? "врезка" : "наложение"}</button>`;
    }).join("");
    $$("button[data-adblock]", bar).forEach((block) => {
      let dragging = false;
      block.addEventListener("pointerdown", (ev) => {
        dragging = true;
        try { block.setPointerCapture(ev.pointerId); } catch (_) {}
      });
      block.addEventListener("pointermove", async (ev) => {
        if (!dragging) return;
        const rect = bar.getBoundingClientRect();
        const finalTime = Math.max(0, Math.min(total, (ev.clientX - rect.left) / rect.width * total));
        try {
          const res = await api(`/api/clips/${clip.id}/ad-map`, { method: "POST", body: JSON.stringify({ time: finalTime, direction: "to_source", events: adEvents }) });
          const event = adEvents.find((x) => x.id === block.dataset.adblock);
          if (event) event.start = Number(res.time);
        } catch (_) {}
      });
      block.addEventListener("pointerup", () => { dragging = false; refreshAdTimeline(); });
    });
  };
  const refreshAdTimeline = async () => {
    renderAdList();
    try {
      adLayout = await api(`/api/clips/${clip.id}/ad-timeline?events=${encodeURIComponent(JSON.stringify(adEvents))}`);
    } catch (_) { adLayout = null; }
    renderAdTimeline();
    renderAdList();
  };
  const renderPromoSelect = () => {
    const sel = $("#edPromoSelect");
    if (!sel) return;
    const prev = promoSelected || sel.value || "";
    const opts = [
      `<option value="">Не выбран</option>`,
      `<option value="random">Случайный (видео / GIF)</option>`,
    ];
    adAssets.forEach((a) => {
      const kind = a.kind === "video" ? "видео" : a.animated ? "GIF" : "картинка";
      opts.push(`<option value="${esc(a.id)}">${esc(a.name)} (${kind})</option>`);
    });
    sel.innerHTML = opts.join("");
    if (prev && (prev === "random" || adAssets.some((a) => a.id === prev))) {
      sel.value = prev;
    } else {
      sel.value = "";
      promoSelected = "";
    }
    const delBtn = $("#edPromoDel");
    if (delBtn) delBtn.classList.toggle("hidden", !sel.value || sel.value === "random");
  };
  const syncPromoUi = () => {
    const mode = ($("#edPromoMode") || {}).value || "overlay";
    const pos = ($("#edPromoPos") || {}).value || "bottom";
    const timing = ($("#edPromoTiming") || {}).value || "loop";
    const isSplit = mode === "split_bottom";
    const ov = $("#edPromoOverlayOpts");
    if (ov) ov.classList.toggle("hidden", isSplit);
    const sp = $("#edPromoSplitOpts");
    if (sp) sp.classList.toggle("hidden", !isSplit);
    const cp = $("#edPromoCustomPos");
    if (cp) cp.classList.toggle("hidden", isSplit || pos !== "custom");
    const ah = $("#edPromoAdhdHint");
    if (ah) ah.classList.toggle("hidden", !isSplit || ($("#edLayout") || {}).value !== "adhd");
    const tm = $("#edPromoTiming");
    if (tm) {
      tm.disabled = isSplit;
      tm.title = isSplit ? "В режиме нижней врезки баннер всегда играет весь клип" : "";
    }
    const tn = $("#edPromoTimingNote");
    if (tn) tn.classList.toggle("hidden", !isSplit);
    const sw = $("#edPromoStartWrap");
    if (sw) sw.classList.toggle("hidden", isSplit || (timing !== "start" && timing !== "periodic"));
    const dw = $("#edPromoDurWrap");
    if (dw) dw.classList.toggle("hidden", isSplit || timing === "loop");
    const pw = $("#edPromoPeriodWrap");
    if (pw) pw.classList.toggle("hidden", isSplit || timing !== "periodic");
    const sv = $("#edPromoScaleVal");
    if (sv && $("#edPromoScale")) sv.textContent = $("#edPromoScale").value;
    const vv = $("#edPromoAudioVolVal");
    if (vv && $("#edPromoAudioVol")) vv.textContent = $("#edPromoAudioVol").value;
    const srv = $("#edPromoSplitVal");
    if (srv && $("#edPromoSplitRatio")) srv.textContent = $("#edPromoSplitRatio").value;
    const xv = $("#edPromoXVal");
    if (xv && $("#edPromoX")) xv.textContent = Number($("#edPromoX").value).toFixed(2);
    const yv = $("#edPromoYVal");
    if (yv && $("#edPromoY")) yv.textContent = Number($("#edPromoY").value).toFixed(2);
    const delBtn = $("#edPromoDel");
    if (delBtn && $("#edPromoSelect")) {
      const v = $("#edPromoSelect").value;
      delBtn.classList.toggle("hidden", !v || v === "random");
    }
    renderAdTimeline();
    drawFrame();
    updateEditorPreview();
  };
  api("/api/ads").then((data) => {
    adAssets = (data && data.assets) || [];
    if (!adSelected && adAssets.length) adSelected = adAssets[0].id;
    renderAdAssets();
    renderPromoSelect();
    syncPromoUi();
  }).catch(() => {});
  const addAdEvent = async (kind) => {
    if (!adSelected) { toast("Выберите баннер из библиотеки", "err"); return; }
    const videoEl = $("#edVideo");
    const at = videoEl ? videoEl.currentTime : 0;
    let sourceTime = at;
    try {
      const res = await api(`/api/clips/${clip.id}/ad-map`, { method: "POST", body: JSON.stringify({ time: at, direction: "to_source", events: adEvents }) });
      sourceTime = Number(res.time);
    } catch (_) {}
    const duration = kind === "replace" ? 2.0 : 3.0;
    adEvents.push({
      id: "e" + Math.random().toString(36).slice(2, 10), asset: adSelected, kind,
      start: sourceTime, duration,
      x: kind === "replace" ? 0 : 0.66, y: kind === "replace" ? 0 : 0.05,
      w: 0.28, h: kind === "replace" ? 1 : 0.2, opacity: 1,
      anim_in: "fade", anim_out: "fade", anim_dur: 0.3, z: 0,
      volume: 1
    });
    refreshAdTimeline();
  };
  const overlayBtn = $("#edAdOverlayBtn");
  if (overlayBtn) overlayBtn.addEventListener("click", () => addAdEvent("overlay"));
  const replaceBtn = $("#edAdReplaceBtn");
  if (replaceBtn) replaceBtn.addEventListener("click", () => addAdEvent("replace"));
  const promoUploadBtn = $("#edPromoUpload");
  if (promoUploadBtn) promoUploadBtn.addEventListener("click", () => $("#edAdInput").click());
  const promoDelBtn = $("#edPromoDel");
  if (promoDelBtn) promoDelBtn.addEventListener("click", async () => {
    const id = ($("#edPromoSelect") || {}).value || "";
    if (!id || id === "random") return;
    try {
      await api(`/api/ads/${encodeURIComponent(id)}`, { method: "DELETE" });
      adAssets = adAssets.filter((a) => a.id !== id);
      if (adSelected === id) adSelected = adAssets[0] ? adAssets[0].id : "";
      promoSelected = "";
      renderAdAssets();
      renderPromoSelect();
      syncPromoUi();
      toast("Баннер удалён из библиотеки");
    } catch (err) { toast(err.message, "err"); }
  });
  const adInput = $("#edAdInput");
  if (adInput) adInput.addEventListener("change", async (ev) => {
    const file = ev.target.files && ev.target.files[0];
    ev.target.value = "";
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    try {
      const res = await api("/api/ads", { method: "POST", body: form });
      adAssets = [res.asset, ...adAssets];
      adSelected = res.asset.id;
      promoSelected = res.asset.id;
      renderAdAssets();
      renderPromoSelect();
      syncPromoUi();
      toast("Баннер добавлен и выбран");
    } catch (err) { toast(err.message, "err"); }
  });
  ["edPromoSelect", "edPromoMode", "edPromoKey", "edPromoAudioVol", "edPromoScale",
   "edPromoPos", "edPromoX", "edPromoY", "edPromoFill", "edPromoSplitRatio",
   "edPromoTiming", "edPromoStartSec", "edPromoDurSec", "edPromoPeriodSec",
   "edAdsEnabled"]
    .forEach((id) => {
      const el = $("#" + id);
      if (!el) return;
      el.addEventListener("input", () => {
        if (id === "edPromoSelect") promoSelected = el.value;
        renderAdAssets();
        syncPromoUi();
      });
      el.addEventListener("change", () => {
        if (id === "edPromoSelect") promoSelected = el.value;
        renderAdAssets();
        syncPromoUi();
      });
    });
  syncPromoUi();

  const renderLayerChips = (items) => {
    const box = $("#edLayers");
    if (!box) return;
    box.innerHTML = (items || []).map((layer) =>
      `<span class="layer-chip ${layer.active ? "on" : ""}" title="${esc(layer.title)}${layer.kind === "audio" ? " · звук" : ""}">${esc(layer.title)}</span>`).join("");
  };
  api(`/api/clips/${clip.id}/composition`).then((data) => renderLayerChips(data.layers)).catch(() => {});
  refreshAdTimeline();
  window.addEventListener("resize", () => { drawFrame(); updateEditorPreview(); });
  setTimeout(() => { updateEditorPreview(); seekSource(); }, 60);

  applyCompositionSchema($("#modal"));
  $("#edSize").addEventListener("input", (e) => { $("#edSizeVal").textContent = e.target.value; });
  $("#edFont").addEventListener("change", () => {
    const sample = $("#edFontSample");
    if (sample) sample.style.fontFamily = FONT_CSS[$("#edFont").value] || "VCMontserrat";
  });
  const edFontAdd = $("#edFontAdd");
  if (edFontAdd) edFontAdd.addEventListener("click", () => {
    state.fontTarget = "#edFont";
    $("#fontInput").click();
  });
  $("#edSpeed").addEventListener("click", (e) => {
    const btn = e.target.closest("button[data-val]");
    if (!btn) return;
    $$("#edSpeed button").forEach((b) => b.classList.toggle("active", b === btn));
  });
  $("#edOffset").addEventListener("input", (e) => { $("#edOffVal").textContent = e.target.value; });
  $("#edTilt").addEventListener("input", (e) => { $("#edTiltVal").textContent = e.target.value; });
  const edPickRoiBtn = $("#edPickRoiBtn");
  if (edPickRoiBtn) edPickRoiBtn.addEventListener("click", () => {
    const imgUrl = `/api/projects/${project.id}/frame.jpg?t=${encodeURIComponent(clip.start || 0)}&w=1280`;
    openRoiPickerModal(imgUrl, ($("#edFacecamRect") || {}).value || "", ($("#edContentRect") || {}).value || "", (res) => {
      if ($("#edFacecamRect")) $("#edFacecamRect").value = res.facecam_rect || "";
      if ($("#edContentRect")) $("#edContentRect").value = res.content_rect || "";
    });
  });
  $("#edSpeedR").addEventListener("input", (e) => {
    $("#edSpeedRVal").textContent = Number(e.target.value).toFixed(2);
  });
  $("#edPitch").addEventListener("input", (e) => {
    $("#edPitchVal").textContent = Number(e.target.value).toFixed(2);
  });
  $("#edLineGap").addEventListener("input", (e) => { $("#edLineGapVal").textContent = e.target.value; });

  const start = $("#edStart"), end = $("#edEnd");
  const startNum = $("#edStartNum"), endNum = $("#edEndNum");
  const video = $("#edVideo");
  if (video) {
    video.volume = 0.5;
    video.addEventListener("loadedmetadata", () => { video.volume = 0.5; });
  }

  const durLabel = $("#edDur");
  const syncNumbers = () => {
    startNum.value = Number(start.value).toFixed(1);
    endNum.value = Number(end.value).toFixed(1);
    if (durLabel) {
      const dur = Math.max(0, Number(end.value) - Number(start.value));
      durLabel.textContent = `Длительность: ${dur.toFixed(1)} с`;
    }
    updatePreviewSeekRange();
  };
  syncNumbers();

  const words = clip.words || [];
  const snapToWord = (value, edge) => {
    let best = value, bestDist = Infinity;
    for (const w of words) {
      const candidate = edge === "start" ? Number(w.start) : Number(w.end);
      const dist = Math.abs(candidate - value);
      if (dist < bestDist) { bestDist = dist; best = candidate; }
    }
    return bestDist < 2.0 ? best : value;
  };

  $$("#modal .nudge-row button").forEach((btn) => btn.addEventListener("click", () => {
    const [field, kind] = btn.dataset.nudge.split(":");
    const el = field === "start" ? start : end;
    const prev = Number(el.value);
    let value = prev;
    value = kind === "word" ? snapToWord(value, field) : value + Number(kind);
    value = Math.max(0, Math.min(maxT, value));
    if (kind !== "word" && Number(kind) > 0 && value <= prev + 1e-4 && prev >= maxT - 0.05) {
      toast(`Достигнут конец исходного видео (${maxT.toFixed(1)} с)`);
    }
    el.value = value;
    el.dispatchEvent(new Event("input"));
  }));
  start.addEventListener("input", () => {
    if (Number(start.value) > Number(end.value) - 3) start.value = Math.max(0, Number(end.value) - 3);
    syncNumbers();
    try { video.currentTime = Number(start.value); } catch (_) {}
  });
  end.addEventListener("input", () => {
    if (Number(end.value) < Number(start.value) + 3) end.value = Math.min(maxT, Number(start.value) + 3);
    syncNumbers();
  });
  startNum.addEventListener("change", () => { start.value = startNum.value; start.dispatchEvent(new Event("input")); });
  endNum.addEventListener("change", () => { end.value = endNum.value; end.dispatchEvent(new Event("input")); });

  $("#edSave").addEventListener("click", async () => {
    const btn = $("#edSave");
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> Рендер…';
    const payload = {
      start: Number(start.value),
      end: Number(end.value),
      hook: $("#edHook").value,
      caption: $("#edCaption").value,
      text: (() => {
        const box = $("#edText");
        const before = (clip.words || []).map((w) => w.word).join(" ");
        return box && box.value.trim() !== before.trim() ? box.value.trim() : undefined;
      })(),
      aspect: $("#edAspect").value,
      mode: $("#edMode").value,
      crop_smooth: $("#edCropSmooth") ? $("#edCropSmooth").value : "off",
      platform: $("#edPlatform").value,
      layout: $("#edLayout").value,
      split_ratio: editorSplit,
      adhd_bg: editorAdhdBg,
      adhd_top_fill: $("#edTopFill").value,
      adhd_bottom_fill: $("#edBottomFill").value,
      adhd_top_scale: Number($("#edTopScale").value) / 100,
      adhd_bottom_scale: Number($("#edBottomScale").value) / 100,
      adhd_bottom_speed: Number($("#edBottomSpeed").value) / 100,
      adhd_bottom_volume: Number($("#edBottomVolume").value),
      ads_enabled: $("#edAdsEnabled").checked,
      ad_events: adEvents,
      promo_footage: $("#edPromoSelect") ? $("#edPromoSelect").value : "",
      promo_mode: $("#edPromoMode") ? $("#edPromoMode").value : "overlay",
      promo_scale: $("#edPromoScale") ? Number($("#edPromoScale").value) : 60,
      promo_pos: $("#edPromoPos") ? $("#edPromoPos").value : "bottom",
      promo_x: $("#edPromoX") ? Number($("#edPromoX").value) : 0.5,
      promo_y: $("#edPromoY") ? Number($("#edPromoY").value) : 0.5,
      promo_fill: $("#edPromoFill") ? $("#edPromoFill").value : "cover",
      promo_key_color: $("#edPromoKey") ? $("#edPromoKey").value : "none",
      promo_timing: $("#edPromoTiming") ? $("#edPromoTiming").value : "loop",
      promo_start_sec: $("#edPromoStartSec") ? Number($("#edPromoStartSec").value) : 2.0,
      promo_duration_sec: $("#edPromoDurSec") ? Number($("#edPromoDurSec").value) : 4.0,
      promo_period_sec: $("#edPromoPeriodSec") ? Number($("#edPromoPeriodSec").value) : 20.0,
      promo_audio_vol: $("#edPromoAudioVol") ? Number($("#edPromoAudioVol").value) : 0,
      promo_split_ratio: $("#edPromoSplitRatio") ? Number($("#edPromoSplitRatio").value) / 100 : 0.7,
      subtitles: $("#edSubs").checked,
      uppercase: $("#edUpper").checked,
      show_hook: $("#edShowHook").checked,
      accent: chosenAccent,
      sub_font: $("#edFont").value,
      sub_size: Number($("#edSize").value),
      sub_position: $("#edPos").value,
      sub_offset: Number($("#edOffset").value),
      line_gap: Number($("#edLineGap").value),
      sub_speed: ($("#edSpeed .active") || {}).dataset?.val || "calm",
      hflip: $("#edHflip").checked,
      jump_cuts: $("#edJumpCuts").checked,
      censor_enabled: $("#edCensorEnabled") ? $("#edCensorEnabled").checked : false,
      censor_mode: $("#edCensorMode") ? $("#edCensorMode").value : "beep",
      censor_words: $("#edCensorWords") ? $("#edCensorWords").value : "", 
      filler_cuts: $("#edFillerCuts").checked,
      scene_cuts: $("#edSceneCuts").checked,
      cut_zoom: $("#edCutZoom").checked,
      auto_trim_bars: $("#edAutoTrimBars") ? $("#edAutoTrimBars").checked : undefined,
      facecam_rect: $("#edFacecamRect") ? $("#edFacecamRect").value.trim() : undefined,
      content_rect: $("#edContentRect") ? $("#edContentRect").value.trim() : undefined,
      tilt: Number($("#edTilt").value),
      speed: Number($("#edSpeedR").value),
      pitch: Number($("#edPitch").value),
      external_audio: $("#edDub") ? $("#edDub").checked : undefined,
      audio_offset: $("#edDubOffset") ? Number($("#edDubOffset").value) : undefined
    };
    try {
      await api(`/api/clips/${clip.id}/rerender`, { method: "POST", body: JSON.stringify(payload) });
      closeModal();
      toast("Клип перерендеривается");
      await loadDetail(true);
      schedulePoll(900);
    } catch (e) {
      toast(e.message, "err");
      btn.disabled = false;
      btn.textContent = "Перерендерить";
    }
  });
}

function closeModal() {
  $("#modal").classList.add("hidden");
  $("#modal").innerHTML = "";
}

$("#modal").addEventListener("click", (e) => {
  if (!e.target.closest("[data-close]")) return;
  if (state.probeOpen) closeProbe();
  else if (state.tmplPid) closeTemplate();
  else closeModal();
});
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || $("#modal").classList.contains("hidden")) return;
  if (state.probeOpen) closeProbe();
  else if (state.tmplPid) closeTemplate();
  else closeModal();
});

/* ---------------- Boot ---------------- */

$("#newBtn").addEventListener("click", () => {
  state.current = null;
  state.detail = null;
  state.mainKey = "";
  state.homeView = "";
  clearTimeout(state.pollTimer);
  clearTimeout(state.tiktokPoll);
  history.replaceState(null, "", location.pathname);
  renderMain(true);
  renderSidebar();
  const input = $("#urlInput");
  if (input) input.focus();
});

$("#streamBtn")?.addEventListener("click", () => {
  state.current = null;
  state.detail = null;
  state.homeView = "streams";
  clearTimeout(state.pollTimer);
  clearTimeout(state.tiktokPoll);
  history.replaceState(null, "", location.pathname);
  renderMain(true);
});

$("#tiktokBtn")?.addEventListener("click", () => {
  state.current = null;
  state.detail = null;
  state.homeView = "tiktok";
  clearTimeout(state.pollTimer);
  clearTimeout(state.tiktokPoll);
  history.replaceState(null, "", location.pathname);
  renderMain(true);
  loadTikTokState();
});

$("#main").addEventListener("input", (e) => {
  if (e.target.id !== "streamInput") return;
  const note = $("#streamSourceNote");
  if (!note) return;
  const html = sourceNetworkWarning(e.target.value);
  note.innerHTML = html;
  note.classList.toggle("hidden", !html);
});

$("#main").addEventListener("click", async (e) => {
  if (e.target.closest("#streamStartBtn")) {
    const input = $("#streamInput");
    const url = (input && input.value || "").trim();
    if (!url) { toast("Вставьте ссылку на эфир", "err"); return; }
    const streamOpts = {
      ...heroOptions(),
      live_count: Number(($("#liveCount") || {}).value || 3),
      live_max_clips: Number(($("#liveMaxClips") || {}).value || 0),
      min_score: Math.max(0, Math.min(1, Number(($("#liveMinScore") || {}).value || 0) / 100)),
      live_window_min: Number(($("#liveWindowMin") || {}).value || 0),
      min_dur: Number(($("#liveMinDur") || {}).value || 15),
      max_dur: Number(($("#liveMaxDur") || {}).value || 60),
    };
    if (!(await whisperStartWarning(streamOpts))) return;
    try {
      const project = await api("/api/streams", { method: "POST", body: JSON.stringify({ url, options: streamOpts }) });
      await loadProjects();
      openProject(project.id);
    } catch (err) { toast(err.message, "err"); }
    return;
  }
});

// Список проектов обновляем сам: видно стадию, процент и полоску прогресса,
// даже если проект запущен не из этого окна.
setInterval(() => {
  if (!state.current) loadProjects();
}, 2500);

$("#adhdBgInput").addEventListener("change", async (e) => {
  const file = e.target.files && e.target.files[0];
  e.target.value = "";
  if (!file) return;
  if (!/\.(mp4|webm|mov|mkv|m4v)$/i.test(file.name)) {
    toast("Нужен видеофайл: mp4, webm, mov, mkv", "err");
    return;
  }
  const form = new FormData();
  form.append("file", file);
  try {
    const res = await api("/api/adhd-bg", { method: "POST", body: form });
    state.opts.bgVideo = res.name;
    state.opts.adhdBg = res.name;
    await loadAdhdBgs();
    const select = $("#bgSelect");
    if (select) select.value = res.name;
    toast("Фон добавлен: " + res.name);
  } catch (err) {
    toast("Фон не принят: " + err.message, "err");
  }
});

$("#musicInput").addEventListener("change", (e) => {
  const file = e.target.files && e.target.files[0];
  e.target.value = "";
  if (!file) return;
  if (!/\.(mp3|m4a|aac|wav|ogg|flac|opus)$/i.test(file.name)) {
    toast("Нужен аудиофайл: mp3, m4a, wav, ogg", "err");
    return;
  }
  state.pendingMusic = file;
  const chip = $("#pendingMusic");
  if (chip) {
    chip.textContent = `${file.name} · убрать`;
    chip.classList.remove("hidden");
    chip.onclick = () => { state.pendingMusic = null; chip.classList.add("hidden"); };
  }
  toast("Музыка приложена — подмешается тихо под голос");
});

$("#subsInput").addEventListener("change", (e) => {
  const file = e.target.files && e.target.files[0];
  e.target.value = "";
  if (!file) return;
  if (!/\.(srt|ass|ssa|vtt)$/i.test(file.name)) {
    toast("Нужен файл .srt, .ass или .vtt", "err");
    return;
  }
  if (state.subsToTemplate && state.tmplPid) {
    // В окне настройки свои субтитры сразу уходят в проект: они важнее Whisper.
    state.subsToTemplate = false;
    const form = new FormData();
    form.append("file", file);
    api(`/api/projects/${state.tmplPid}/subtitles`, { method: "POST", body: form })
      .then((res) => {
        if (state.tmplDetail && state.tmplDetail.project) {
          state.tmplDetail.project.meta = {
            ...(state.tmplDetail.project.meta || {}),
            subtitles_attached: res.segments || 1
          };
          renderDub(state.tmplDetail.project);
        }
        toast(`Субтитры подключены: ${file.name}`);
      })
      .catch((err) => toast("Субтитры не приняты: " + err.message, "err"));
    return;
  }
  state.pendingSubs = file;
  const chip = $("#pendingSubs");
  if (chip) {
    chip.textContent = `${file.name} · убрать`;
    chip.classList.remove("hidden");
  }
  toast("Субтитры приложены — текст возьмётся из файла");
});

$("#dubInput").addEventListener("change", (e) => {
  const file = e.target.files && e.target.files[0];
  e.target.value = "";
  if (!file) return;
  if (!/\.(mka|mkv|mp4|m4v|mov|webm|mp3|m4a|aac|wav|ogg|flac|opus|ac3|eac3|dts|ts)$/i.test(file.name)) {
    toast("Нужен аудиофайл или контейнер: mka, mkv, mp4, mp3, aac…", "err");
    return;
  }
  uploadDub(file);
});

$("#fileInput").addEventListener("change", (e) => {
  const files = [...(e.target.files || [])];
  e.target.value = "";
  if (!files.length) return;
  handlePickedFiles(files);
});

(() => {
  const mainEl = $(".main");
  if (!mainEl) return;
  let dragDepth = 0;
  mainEl.addEventListener("dragenter", (e) => {
    if (!e.dataTransfer || !Array.from(e.dataTransfer.types || []).includes("Files")) return;
    e.preventDefault();
    dragDepth += 1;
    mainEl.classList.add("is-dragover");
  });
  mainEl.addEventListener("dragover", (e) => {
    if (!e.dataTransfer || !Array.from(e.dataTransfer.types || []).includes("Files")) return;
    e.preventDefault();
  });
  mainEl.addEventListener("dragleave", () => {
    dragDepth = Math.max(0, dragDepth - 1);
    if (!dragDepth) mainEl.classList.remove("is-dragover");
  });
  mainEl.addEventListener("drop", (e) => {
    dragDepth = 0;
    mainEl.classList.remove("is-dragover");
    const files = [...((e.dataTransfer && e.dataTransfer.files) || [])];
    if (!files.length) return;
    e.preventDefault();
    handlePickedFiles(files);
  });
})();

$("#fontInput").addEventListener("change", (e) => {
  const file = e.target.files && e.target.files[0];
  e.target.value = "";
  uploadFont(file);
});

document.addEventListener("click", (e) => {
  const link = e.target.closest("a[data-external]");
  if (!link) return;
  e.preventDefault();
  const ext = (link.getAttribute("data-external") || "").trim();
  const url = /^https?:\/\//i.test(ext) ? ext : (link.getAttribute("href") || "");
  if (!url) return;
  const api = window.pywebview && window.pywebview.api;
  if (api && api.open_url) {
    api.open_url(url).catch(() => { try { window.open(url, "_blank", "noopener"); } catch (_) {} });
  } else {
    try { window.open(url, "_blank", "noopener"); } catch (_) {}
  }
});

async function checkSystem() {
  try {
    const data = await api("/api/system");
    state.system = data;
    renderSystem(data);
  } catch (_) { /* панель датчиков не критична */ }
}

function setMetric(barId, valueId, value) {
  const bar = $(barId);
  const label = $(valueId);
  if (!bar || !label) return;
  const num = Number(value);
  if (value == null || !Number.isFinite(num)) {
    bar.style.width = "0%";
    label.textContent = "—";
    return;
  }
  const pct = Math.max(0, Math.min(100, num));
  bar.style.width = pct + "%";
  label.textContent = Math.round(pct) + "%";
}

function renderSystem(data) {
  const box = $("#sysmon");
  if (!box) return;
  box.hidden = false;
  setMetric("#cpuBar", "#cpuVal", data?.cpu?.percent);
  setMetric("#gpuBar", "#gpuVal", data?.gpu?.util);
  setMetric("#encBar", "#encVal", data?.gpu?.encoder);
  const cpuLabel = $("#cpuVal");
  if (cpuLabel) {
    cpuLabel.title = data?.memory ? `RAM ${Math.round(data.memory.percent)}% · ${data.memory.used_gb} из ${data.memory.total_gb} ГБ` : "";
  }
  const temp = data?.gpu?.temp;
  const tempEl = $("#gpuTemp");
  if (tempEl) {
    tempEl.textContent = temp == null ? "—" : `${Math.round(temp)}°C`;
    tempEl.classList.toggle("hot", temp != null && temp >= 80);
    tempEl.title = temp == null ? "Температура GPU недоступна" : "Температура GPU";
  }
  const nameEl = $("#gpuName");
  if (nameEl) {
    nameEl.textContent = data?.gpu?.name || "GPU не найден";
    nameEl.title = data?.gpu?.name || "";
  }
  const diskEl = $("#sysDisk");
  if (diskEl) {
    const disk = data?.disk;
    diskEl.textContent = disk ? `${Math.round(disk.free_gb)} ГБ свободно` : "—";
    diskEl.title = disk ? `Проекты: ${disk.path} · всего ${Math.round(disk.total_gb)} ГБ` : "";
  }
}

function _b64Brand() {
  const d = (arr) => arr.map((c) => String.fromCharCode(c)).join("");
  return {
    app: d([70, 114, 97, 109, 101, 83, 104, 111, 116]),
    author: d([64, 115, 117, 108, 105, 110, 101, 116, 122]),
    url: d([104, 116, 116, 112, 115, 58, 47, 47, 116, 46, 109, 101, 47, 115, 117, 108, 105, 110, 101, 116, 122])
  };
}

function ensureCreatorAttribution(brand) {
  const b = (brand && brand.url && brand.author) ? brand : _b64Brand();
  state.brand = b;
  const titleEl = $("#brandTitle");
  if (titleEl && titleEl.textContent !== b.app) titleEl.textContent = b.app;
  if (!document.title.includes(b.app)) {
    document.title = `${b.app} — вертикальные клипы из длинных видео`;
  }
  const foot = document.querySelector(".side-foot");
  if (!foot) return;
  let link = $("#creatorLink");
  if (!link) {
    link = document.createElement("a");
    link.id = "creatorLink";
    link.className = "creator-link";
    foot.appendChild(link);
  }
  link.href = b.url;
  link.setAttribute("data-external", "1");
  link.target = "_blank";
  link.setAttribute("rel", "noopener");
  link.textContent = `Создал ${b.author} · Telegram`;
  const tipsBtn = $("#tipsBtn");
  if (tipsBtn && !tipsBtn.dataset.bound) {
    tipsBtn.dataset.bound = "1";
    tipsBtn.addEventListener("click", () => openTipsModal(state.brand || b));
  }
  const pfBtn = $("#projectsFolderBtn");
  if (pfBtn && !pfBtn.dataset.bound) {
    pfBtn.dataset.bound = "1";
    pfBtn.addEventListener("click", async () => {
      try {
        await api("/api/projects/open-folder", { method: "POST" });
      } catch (err) {
        toast(err.message || "Не удалось открыть папку проектов", "err");
      }
    });
  }
}

function openTipsModal(brand) {
  const b = brand || state.brand || _b64Brand();
  const tipsUrl = String(b.tips_url || "").trim();
  const sberUrl = String(b.sber_tips_url || "").trim();
  const boostyUrl = String(b.boosty_url || "https://boosty.to/frameshot/donate").trim();
  const usdt = String(b.usdt_trc20 || "TWLVMzu3WeXdoNQXwMpwZrRwSgKgct5aje").trim();
  $("#modal").innerHTML = `
    <div class="modal-backdrop" data-close="1"></div>
    <div class="modal-panel" style="width:min(620px,95vw)">
      <div class="modal-head">
        <h3>Поддержать автора (${esc(b.app || "FrameShot")})</h3>
        <button class="icon-btn" data-close="1" aria-label="Закрыть" title="Закрыть">${ICONS.close}</button>
      </div>
      <div class="modal-body" style="display:flex;flex-direction:column;gap:14px">
        <div class="opt-hint">Программа бесплатна и работает локально без подписок. Если она экономит вам время — можно отправить чаевые автору (${esc(b.author || "@sulinetz")}) любым удобным способом:</div>
        <div class="tips-grid">
          <div class="tips-card">
            <b>DonationAlerts</b>
            <span>Карты РФ, СБП и кошельки</span>
            <div class="tips-qr"><img src="/static/qr-dalink.png?v=1" alt="QR DonationAlerts" /></div>
            ${tipsUrl ? `<a class="btn-primary" href="${esc(tipsUrl)}" data-external="1" target="_blank" rel="noopener">Открыть DonationAlerts</a>` : ""}
          </div>
          <div class="tips-card">
            <b>Сбер / СБП</b>
            <span>Прямой перевод по QR или ссылке</span>
            <div class="tips-qr"><img src="/static/qr-sber.jpg?v=1" alt="QR Сбер" /></div>
            ${sberUrl ? `<a class="btn-ghost" href="${esc(sberUrl)}" data-external="1" target="_blank" rel="noopener">Открыть в Сбере / СБП</a>` : ""}
          </div>
        </div>
        ${usdt ? `
        <div class="tips-card" style="padding:12px 14px;gap:8px;align-items:stretch;text-align:left">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <b>Крипта · USDT (TRC-20 / Tron)</b>
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              ${boostyUrl ? `<a class="mini-btn" href="${esc(boostyUrl)}" data-external="1" target="_blank" rel="noopener">Boosty (Cards)</a>` : ""}
              <button type="button" class="mini-btn" id="copyUsdtBtn">Скопировать адрес</button>
            </div>
          </div>
          <code style="font-size:12.5px;word-break:break-all;opacity:.9">${esc(usdt)}</code>
        </div>` : ""}
      </div>
      <div class="modal-foot">
        <a class="btn-ghost" href="${esc(b.url)}" data-external="1" target="_blank" rel="noopener">Telegram ${esc(b.author || "@sulinetz")}</a>
        <button type="button" class="btn-ghost" data-close="1">Закрыть</button>
      </div>
    </div>`;
  $("#modal").classList.remove("hidden");
  const copyBtn = $("#copyUsdtBtn");
  if (copyBtn && usdt) {
    copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(usdt);
        toast("Адрес USDT (TRC-20) скопирован");
      } catch (_) {
        toast(usdt);
      }
    });
  }
}

async function checkHealth() {
  loadCompositionSchema();
  try {
    const h = await api("/api/health");
    state.health = h;
    ensureCreatorAttribution(h && h.brand);
    const el = $("#health");
    el.classList.toggle("ok", !!h.ok);
    el.classList.toggle("bad", !h.ok);
    $("#healthText").textContent = h.ok
      ? (h.model === false
          ? "Готов · модель скачается при первом видео"
          : `Движок готов · ffmpeg${h.whisper ? " · Whisper" : " · без Whisper"}`)
      : "ffmpeg не найден";
    applyWhisperInfo(h.model_info || null);
    renderWhisperBanner();
  } catch (_) {
    $("#health").classList.add("bad");
    $("#healthText").textContent = "Сервер недоступен";
  }
}

async function checkUpdates() {
  try {
    const res = await fetch("/api/update");
    if (!res.ok) return;
    renderUpdate(await res.json());
  } catch (_) { /* офлайн — просто не показываем */ }
}

function renderUpdate(data) {
  const card = $("#updateCard");
  if (!card) return;
  const dismissed = localStorage.getItem("frameshot_dismissed_update");
  if (!data || !data.available || !data.latest || dismissed === data.latest) {
    card.hidden = true;
    return;
  }
  const url = data.url || "https://github.com/sulinetz/frameshot/releases/latest";
  state._updateInfo = data;
  card.dataset.version = data.latest;
  card.href = url;
  card.setAttribute("data-external", url);
  card.target = "_blank";
  $("#updateTitle").textContent = `Доступен FrameShot ${data.latest}`;
  const note = String(data.notes_short || data.notes || "").split("\n").map((l) => l.replace(/^#+\s*/, "").trim()).find(Boolean);
  $("#updateSub").textContent = note ? `Скачать · ${note.slice(0, 56)}` : "Скачать с GitHub";
  card.hidden = false;
  if (localStorage.getItem("vcUpdateSeen") !== data.latest) {
    localStorage.setItem("vcUpdateSeen", data.latest);
    toast(`Доступен FrameShot ${data.latest}`);
  }
}

function bindUpdateCard() {
  const card = $("#updateCard");
  if (!card) return;
  const hide = $("#updateHide");
  if (hide) {
    hide.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const title = $("#updateTitle").textContent || "";
      const version = card.dataset.version || title.replace(/^[^\d]*/, "").trim();
      if (version) localStorage.setItem("frameshot_dismissed_update", version);
      card.hidden = true;
    });
  }
}

window.addEventListener("hashchange", () => {
  const id = location.hash.replace("#", "");
  if (id && id !== state.current) {
    openProject(id);
  } else if (!id && state.current) {
    state.current = null;
    state.detail = null;
    state.mainKey = "";
    clearTimeout(state.pollTimer);
    renderMain(true);
    renderSidebar();
  }
});

(async function boot() {
  bindUpdateCard();
  ensureCreatorAttribution();
  checkUpdates();
  await checkHealth();
  checkSystem();
  await loadFontCatalog();
  await loadUserPresets();
  await loadProjects();
  const hash = location.hash.replace("#", "");
  if (hash && state.projects.some((p) => p.id === hash)) {
    openProject(hash);
  } else {
    renderMain(true);
  }
  setInterval(checkHealth, 20000);
  setInterval(() => { if (!document.hidden) checkSystem(); }, 3000);
})();

/* ---------------- Профили, пакетные загрузки, быстрый отсмотр и ROI ---------------- */

async function loadUserPresets() {
  try {
    const data = await api("/api/presets");
    state.customPresets = (data && data.presets) || [];
    if (!state.current && state.mainKey === "hero") renderMain(true);
  } catch (_) {}
}

function applyBuiltInProfile(key) {
  const prof = WORKFLOW_PROFILES.find((p) => p.key === key);
  if (!prof) return;
  state.activeProfile = key;
  Object.assign(state.opts, prof.opts);
  if (prof.opts.dur) state.opts.count = 0;
  renderMain(true);
  toast(`Профиль: ${prof.label}`);
}

function applyServerPreset(preset) {
  if (!preset || !preset.options) return;
  state.activeProfile = "custom:" + preset.id;
  const o = preset.options;
  const durEntry = Object.entries(DUR_PRESETS).find(([, v]) =>
    Number(v.min) === Number(o.min_dur) && Number(v.max) === Number(o.max_dur));
  Object.assign(state.opts, {
    dur: durEntry ? durEntry[0] : state.opts.dur,
    count: Number(o.count ?? state.opts.count),
    aspect: o.aspect || "9:16",
    mode: o.mode || "auto",
    cropSmooth: o.crop_smooth || "off",
    select: o.select || "smart",
    layout: o.layout || "",
    subtitles: o.subtitles !== undefined ? Boolean(o.subtitles) : true,
    showHook: o.show_hook !== undefined ? Boolean(o.show_hook) : true,
    exportSubs: Boolean(o.export_subs),
    autoTrimBars: Boolean(o.auto_trim_bars),
    facecamRect: o.facecam_rect || "",
    contentRect: o.content_rect || "",
    platform: o.platform || "universal"
  });
  renderMain(true);
  toast(`Пресет «${preset.name}» применён`);
}

async function saveCurrentPreset() {
  const name = prompt("Название пресета:", "Мой пресет");
  if (!name || !name.trim()) return;
  try {
    const res = await api("/api/presets", {
      method: "POST",
      body: JSON.stringify({ name: name.trim(), options: heroOptions() })
    });
    state.customPresets = res.presets || [];
    if (res.preset) state.activeProfile = "custom:" + res.preset.id;
    renderMain(true);
    toast(`Пресет «${name.trim()}» сохранён`);
  } catch (err) { toast(err.message, "err"); }
}

const SUBTITLE_EXTS = [".ass", ".srt", ".ssa", ".vtt"];
const AUDIO_EXTS = [".mka", ".ac3", ".aac", ".mp3", ".flac", ".ogg", ".m4a", ".wav"];
const fileExtMatch = (f, exts) => {
  const name = String((f && f.name) || "").toLowerCase();
  return exts.some((ext) => name.endsWith(ext));
};
const isSubtitleFile = (f) => fileExtMatch(f, SUBTITLE_EXTS);
const isAudioFile = (f) => fileExtMatch(f, AUDIO_EXTS);
state.batchQueue = state.batchQueue || [];
state.batchRunning = false;
let _batchSeq = 1;

async function matchMediaToQueue(subFiles, audioFiles) {
  if (!state.batchQueue.length || (!subFiles.length && !audioFiles.length)) return { subs: 0, audio: 0 };
  const videos = state.batchQueue.map((item) => item.name);
  let res = {};
  try {
    res = await api("/api/batch/match-media", {
      method: "POST",
      body: JSON.stringify({
        videos,
        subtitles: subFiles.map((f) => f.name),
        audio: audioFiles.map((f) => f.name)
      })
    });
  } catch (_) {
    res = {};
  }
  const subByName = new Map();
  for (const sf of subFiles) if (!subByName.has(sf.name)) subByName.set(sf.name, sf);
  const audioByName = new Map();
  for (const af of audioFiles) if (!audioByName.has(af.name)) audioByName.set(af.name, af);

  let subsBound = 0;
  let audioBound = 0;
  const subMap = (res && res.subtitles) || {};
  const audioMap = (res && res.audio) || {};
  for (const item of state.batchQueue) {
    const sName = subMap[item.name];
    if (sName && subByName.has(sName)) {
      const sf = subByName.get(sName);
      item.subFile = sf.file || sf;
      item.subPath = sf.path || "";
      item.subName = sf.name;
      subsBound += 1;
    }
    const aName = audioMap[item.name];
    if (aName && audioByName.has(aName)) {
      const af = audioByName.get(aName);
      item.audioFile = af.file || af;
      item.audioPath = af.path || "";
      item.audioName = af.name;
      audioBound += 1;
    }
  }
  return { subs: subsBound, audio: audioBound };
}

async function discoverSidecarsForQueue() {
  const withPaths = state.batchQueue.filter((x) => x.path);
  if (!withPaths.length) return { subs: 0, audio: 0 };
  let res = {};
  try {
    res = await api("/api/batch/discover-sidecars", {
      method: "POST",
      body: JSON.stringify({ videos: withPaths.map((x) => x.path) })
    });
  } catch (_) {
    return { subs: 0, audio: 0 };
  }
  const byPath = new Map(withPaths.map((x) => [x.path, x]));
  let subs = 0;
  let audio = 0;
  for (const row of (res && res.items) || []) {
    const item = byPath.get(row.video);
    if (!item) continue;
    if (row.subtitle && !item.subFile && !item.subPath) {
      item.subPath = row.subtitle;
      item.subName = row.subtitle.split(/[\/]/).pop();
      subs += 1;
    }
    if (row.audio && !item.audioFile && !item.audioPath) {
      item.audioPath = row.audio;
      item.audioName = row.audio.split(/[\/]/).pop();
      audio += 1;
    }
  }
  return { subs, audio };
}

async function addBatchFiles(files) {
  const list = [...(files || [])].filter(Boolean);
  if (!list.length) return { addedVideos: 0, matchedSubs: 0, matchedAudio: 0 };
  const videos = list.filter((f) => !isSubtitleFile(f) && !isAudioFile(f));
  const subs = list.filter((f) => isSubtitleFile(f));
  const audio = list.filter((f) => isAudioFile(f));
  let addedVideos = 0;
  const addedItems = [];
  for (const vf of videos) {
    const vName = vf.name;
    const vSize = vf.size || 0;
    const vPath = vf.path || "";
    const dup = state.batchQueue.some((x) => (vPath && x.path === vPath) || (x.name === vName && x.size === vSize));
    if (dup) continue;
    const item = {
      id: `b_${_batchSeq++}`,
      file: vf instanceof File ? vf : null,
      path: vPath,
      name: vName,
      size: vSize,
      subFile: null,
      subPath: "",
      subName: "",
      audioFile: null,
      audioPath: "",
      audioName: ""
    };
    state.batchQueue.push(item);
    addedItems.push(item);
    addedVideos += 1;
  }
  const disc = addedItems.some((x) => x.path) ? await discoverSidecarsForQueue() : { subs: 0, audio: 0 };
  const matched = (subs.length || audio.length) ? await matchMediaToQueue(subs, audio) : { subs: 0, audio: 0 };
  return {
    addedVideos,
    matchedSubs: disc.subs + matched.subs,
    matchedAudio: disc.audio + matched.audio
  };
}

async function pickNativeBatchFiles() {
  const apiBridge = window.pywebview && window.pywebview.api;
  if (!apiBridge || !apiBridge.select_batch_files) return false;
  try {
    const res = await apiBridge.select_batch_files();
    if (!res || !res.ok) {
      if (res && !res.cancelled) toast(res.error || "Не удалось выбрать файлы", "err");
      return false;
    }
    const r = await addBatchFiles(res.files || []);
    const parts = [];
    if (r.matchedSubs) parts.push(`субтитров: ${r.matchedSubs}`);
    if (r.matchedAudio) parts.push(`озвучки: ${r.matchedAudio}`);
    if (parts.length) toast(`Автоподбор — ${parts.join(", ")}`);
    return true;
  } catch (err) {
    toast(err.message || "Не удалось выбрать файлы", "err");
    return false;
  }
}

async function handlePickedFiles(files) {
  const list = [...(files || [])].filter(Boolean);
  if (!list.length) return;
  const videos = list.filter((f) => !isSubtitleFile(f) && !isAudioFile(f));
  const subs = list.filter((f) => isSubtitleFile(f));
  const audio = list.filter((f) => isAudioFile(f));
  if (videos.length === 1 && !subs.length && !audio.length && !state.batchQueue.length) {
    uploadFile(videos[0]);
    return;
  }
  if (!videos.length && !state.batchQueue.length) {
    toast("Выберите видеофайлы вместе с субтитрами/озвучкой или сначала добавьте видео", "err");
    return;
  }
  const r = await addBatchFiles(list);
  const parts = [];
  if (r.matchedSubs) parts.push(`субтитров: ${r.matchedSubs}`);
  if (r.matchedAudio) parts.push(`озвучки: ${r.matchedAudio}`);
  if (parts.length) toast(`Привязано ${parts.join(", ")}`);
  else if (r.addedVideos) toast(`В пакете файлов: ${state.batchQueue.length}`);
  const useWiz = (typeof window.openBatchWizard === "function")
    && (localStorage.getItem("vertcut.interface") || "wizard") !== "classic";
  if (useWiz) window.openBatchWizard();
  else renderMain(true);
}

async function runBatchQueue(opts, onProgress) {
  if (state.batchRunning || !state.batchQueue.length) return 0;
  if (!(await whisperStartWarning(opts))) return 0;
  state.batchRunning = true;
  const items = [...state.batchQueue];
  let ok = 0;
  let firstPid = null;
  try {
    for (let i = 0; i < items.length; i += 1) {
      const item = items[i];
      if (onProgress) onProgress(i + 1, items.length, item.name);
      const hasAudio = Boolean(item.audioFile || item.audioPath);
      const itemOpts = hasAudio ? { ...opts, external_audio: true } : { ...opts };
      try {
        const proj = await api("/api/projects/draft", {
          method: "POST",
          body: JSON.stringify({ title: item.name, options: itemOpts })
        });
        if (item.path) {
          await api(`/api/projects/${proj.id}/attach-local`, {
            method: "POST",
            body: JSON.stringify({
              video_path: item.path,
              subs_path: (opts.subtitles !== false && opts.subtitle_source !== "whisper") ? (item.subPath || "") : "",
              dub_path: item.audioPath || ""
            })
          });
        } else if (item.file) {
          const form = new FormData();
          form.append("file", item.file);
          await api(`/api/projects/${proj.id}/upload`, { method: "POST", body: form });
        }
        if (item.subFile && opts.subtitles !== false && opts.subtitle_source !== "whisper") {
          const sf = new FormData();
          sf.append("file", item.subFile);
          await api(`/api/projects/${proj.id}/subtitles`, { method: "POST", body: sf });
        }
        if (item.audioFile) {
          const af = new FormData();
          af.append("file", item.audioFile);
          await api(`/api/projects/${proj.id}/dub`, { method: "POST", body: af });
        }
        await api(`/api/projects/${proj.id}/start`, {
          method: "POST",
          body: JSON.stringify({ options: itemOpts })
        });
        if (!firstPid) firstPid = proj.id;
        ok += 1;
      } catch (err) {
        toast(`${item.name}: ${err.message}`, "err");
      }
    }
    if (ok > 0) state.batchQueue = [];
    await loadProjects();
    if (ok) toast(`Запущено проектов: ${ok} из ${items.length}`);
    if (firstPid && typeof openProject === "function") openProject(firstPid);
    return ok;
  } finally {
    state.batchRunning = false;
  }
}

window.VCBatch = {
  getQueue: () => state.batchQueue,
  isRunning: () => state.batchRunning,
  addFiles: addBatchFiles,
  matchMedia: matchMediaToQueue,
  pickNative: pickNativeBatchFiles,
  setItemSub: (id, file) => {
    const it = state.batchQueue.find((x) => x.id === id);
    if (!it) return;
    it.subFile = file || null;
    it.subPath = "";
    it.subName = file ? file.name : "";
  },
  setItemAudio: (id, file) => {
    const it = state.batchQueue.find((x) => x.id === id);
    if (!it) return;
    it.audioFile = file || null;
    it.audioPath = "";
    it.audioName = file ? file.name : "";
  },
  removeItem: (id) => {
    state.batchQueue = state.batchQueue.filter((x) => x.id !== id);
  },
  clear: () => { state.batchQueue = []; },
  run: runBatchQueue,
  isSubtitleFile,
  isAudioFile,
  renderSubBadge: (item, opts) => {
    const o = opts || {};
    if (o.subtitles === false) return "без субтитров";
    if (o.subtitle_source === "whisper") return "Whisper";
    if (item && item.subName) return item.subName;
    if (o.subtitle_source === "embedded") return "вшитые";
    return "вшитые / Whisper";
  },
  renderAudioBadge: (item) => (item && item.audioName ? item.audioName : "оригинал")
};

function openBatchUrlsModal() {
  $("#modal").innerHTML = `
    <div class="modal-backdrop" data-close="1"></div>
    <div class="modal-panel" style="width:min(620px,95vw)">
      <div class="modal-head">
        <h3>Пакет ссылок (очередь)</h3>
        <button class="icon-btn" data-close="1" aria-label="Закрыть" title="Закрыть">${ICONS.close}</button>
      </div>
      <div class="modal-body" style="display:flex;flex-direction:column;gap:12px">
        <div class="opt-hint">Вставьте до 20 ссылок (по одной на строке). Все они запустятся по очереди с выбранным сейчас профилем и настройками.</div>
        <textarea id="batchUrlsInput" rows="7" placeholder="https://youtube.com/watch?v=...\nhttps://www.twitch.tv/videos/..."></textarea>
        <div id="batchSourceNote" class="source-note hidden"></div>
      </div>
      <div class="modal-foot">
        <button type="button" class="btn-ghost" data-close="1">Отмена</button>
        <button type="button" class="btn-primary" id="batchUrlsGo">Запустить очередь</button>
      </div>
    </div>`;
  $("#modal").classList.remove("hidden");
  const batchInput = $("#batchUrlsInput");
  const batchNote = $("#batchSourceNote");
  const renderBatchNote = () => {
    const urls = String((batchInput && batchInput.value) || "");
    const names = [...new Set(urls.split(/\r?\n/).map((s) => limitedSource(s)).filter(Boolean))];
    if (!names.length) {
      batchNote.classList.add("hidden");
      batchNote.innerHTML = "";
      return;
    }
    batchNote.innerHTML = `<div class="warn-box"><strong>${names.join(" и ")} в России замедлены.</strong>
      Без VPN часть ссылок может не скачаться или оборваться на середине.
      Если очередь встанет — включите VPN/прокси и повторите.</div>`;
    batchNote.classList.remove("hidden");
  };
  if (batchInput) batchInput.addEventListener("input", renderBatchNote);
  $("#batchUrlsGo").addEventListener("click", async () => {
    const raw = ($("#batchUrlsInput") || {}).value || "";
    const urls = raw.split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
    if (!urls.length) { toast("Добавьте хотя бы одну ссылку", "err"); return; }
    if (!(await whisperStartWarning(heroOptions()))) return;
    const btn = $("#batchUrlsGo");
    btn.disabled = true;
    try {
      const res = await api("/api/projects/batch", {
        method: "POST",
        body: JSON.stringify({ urls, options: heroOptions() })
      });
      closeModal();
      await loadProjects();
      if (res.projects && res.projects[0]) openProject(res.projects[0].id);
      toast(`Добавлено в очередь: ${(res.projects || []).length}`);
    } catch (err) {
      toast(err.message, "err");
      btn.disabled = false;
    }
  });
}

function openReviewModal(startIdx = 0) {
  if (!state.detail) return;
  let clips = filteredClips().filter((c) => c.status === "ready");
  if (!clips.length) { toast("Нет готовых клипов для отсмотра", "err"); return; }
  let idx = Math.max(0, Math.min(clips.length - 1, startIdx));
  const pid = state.detail.project.id;

  const paint = () => {
    const c = clips[idx];
    if (!c) { closeModal(); return; }
    const tag = clipMainTag(c);
    const preview = c.has_preview ? `/media/${pid}/previews/${c.id}.mp4?v=${Math.round(c.updated_at || 0)}`
      : `/media/${pid}/clips/clip_${String(c.idx + 1).padStart(2, "0")}.mp4?v=${Math.round(c.updated_at || 0)}`;
    $("#modal").innerHTML = `
      <div class="modal-backdrop" data-close="1"></div>
      <div class="modal-panel review-modal">
        <div class="modal-head">
          <h3>Быстрый отсмотр (${idx + 1} / ${clips.length})</h3>
          <button class="icon-btn" data-close="1" aria-label="Закрыть" title="Закрыть">${ICONS.close}</button>
        </div>
        <div class="modal-body">
          <div class="review-stage">
            <video id="revVideo" class="review-video" src="${preview}" controls autoplay loop playsinline></video>
            <div class="review-info">
              <div style="font-size:17px;font-weight:700">${esc(c.title || "Без названия")}</div>
              <div class="muted">${fmtDur(Math.max(0, (c.end || 0) - (c.start || 0)))} · ⚡ ${Math.round((c.score || 0) * 100)} ${tag ? `· #${esc(tag)}` : ""}</div>
              <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:4px">
                <button type="button" class="mini-btn" id="revPrev">← Предыдущий</button>
                <button type="button" class="mini-btn" id="revNext">Следующий →</button>
                <button type="button" class="mini-btn" id="revEdit">Редактор (E)</button>
                <button type="button" class="btn-ghost danger" id="revDel">Удалить (Del)</button>
              </div>
              <div style="display:flex;flex-wrap:wrap;gap:8px">
                <a class="download-btn" href="/api/clips/${c.id}/download" download>MP4</a>
                <a class="srt-btn" href="/api/clips/${c.id}/download?format=webm&loop=true&mute=true" download>WebM петля</a>
                <a class="srt-btn" href="/api/clips/${c.id}/download?format=gif&loop=true" download>GIF</a>
              </div>
              <div class="review-keys">Горячие клавиши: <b>← / →</b> — навигация · <b>Пробел</b> — пауза · <b>E</b> — редактор · <b>Delete / D</b> — удалить клип · <b>Esc</b> — закрыть</div>
            </div>
          </div>
        </div>
      </div>`;
    $("#modal").classList.remove("hidden");
    $("#revPrev").addEventListener("click", () => { idx = (idx - 1 + clips.length) % clips.length; paint(); });
    $("#revNext").addEventListener("click", () => { idx = (idx + 1) % clips.length; paint(); });
    $("#revEdit").addEventListener("click", () => { cleanup(); openEditor(c.id); });
    $("#revDel").addEventListener("click", async () => {
      try {
        await api(`/api/clips/${c.id}`, { method: "DELETE" });
        clips.splice(idx, 1);
        toast("Клип удалён");
        await loadDetail(true);
        if (!clips.length) { cleanup(); closeModal(); }
        else { idx = Math.min(idx, clips.length - 1); paint(); }
      } catch (err) { toast(err.message, "err"); }
    });
  };

  const onKey = (ev) => {
    if ($("#modal").classList.contains("hidden") || !$("#revVideo")) { cleanup(); return; }
    if (ev.key === "ArrowRight") { ev.preventDefault(); $("#revNext")?.click(); }
    else if (ev.key === "ArrowLeft") { ev.preventDefault(); $("#revPrev")?.click(); }
    else if (ev.key === " ") {
      ev.preventDefault();
      const v = $("#revVideo");
      if (v) v.paused ? v.play().catch(() => {}) : v.pause();
    } else if (ev.key === "e" || ev.key === "E" || ev.key === "у" || ev.key === "У") {
      ev.preventDefault(); $("#revEdit")?.click();
    } else if (ev.key === "Delete" || ev.key === "d" || ev.key === "D") {
      ev.preventDefault(); $("#revDel")?.click();
    } else if (ev.key === "Escape") {
      cleanup(); closeModal();
    }
  };
  const cleanup = () => document.removeEventListener("keydown", onKey);
  document.addEventListener("keydown", onKey);
  paint();
}

window.openRoiPickerModal = function openRoiPickerModal(imgUrl, initFacecam, initContent, onSave) {
  let layer = document.getElementById("roiModal");
  if (!layer) {
    layer = document.createElement("div");
    layer.id = "roiModal";
    layer.className = "modal modal-top hidden";
    document.body.appendChild(layer);
  }
  const parseRect = (s) => {
    const p = String(s || "").split(",").map(Number);
    if (p.length !== 4 || p.some((x) => !Number.isFinite(x)) || p[2] < 0.02 || p[3] < 0.02) return null;
    return { x: p[0], y: p[1], w: p[2], h: p[3] };
  };
  const fmtRect = (r) => r ? `${r.x.toFixed(4)},${r.y.toFixed(4)},${r.w.toFixed(4)},${r.h.toFixed(4)}` : "";
  let fc = parseRect(initFacecam);
  let ct = parseRect(initContent);
  let active = "facecam";

  layer.innerHTML = `
    <div class="modal-backdrop" id="roiBack"></div>
    <div class="modal-panel" style="width:min(820px,95vw)">
      <div class="modal-head">
        <h3>Разметка области на исходном кадре</h3>
        <button type="button" class="icon-btn" id="roiClose" aria-label="Закрыть" title="Закрыть">${ICONS.close}</button>
      </div>
      <div class="modal-body" style="display:flex;flex-direction:column;gap:12px">
        <div style="display:flex;flex-wrap:wrap;gap:8px;align-items:center">
          <button type="button" class="mini-btn active" id="roiModeFacecam">Рисовать вебку (голубой)</button>
          <button type="button" class="mini-btn" id="roiModeContent">Рисовать экран / фильм (красный)</button>
          <button type="button" class="btn-ghost" id="roiResetBtn" style="margin-left:auto">Сбросить</button>
        </div>
        <div class="roi-stage" id="roiStage">
          <img id="roiImg" src="${imgUrl}" alt="исходный кадр" />
          <div class="roi-box facecam hidden" id="roiBoxFace">Вебка</div>
          <div class="roi-box content hidden" id="roiBoxCont">Фильм / Игра</div>
        </div>
        <div class="opt-hint">Проведите рамку мышкой по кадру. Пустые поля останутся в автоматическом режиме.</div>
      </div>
      <div class="modal-foot">
        <button type="button" class="btn-ghost" id="roiCancel">Отмена</button>
        <button type="button" class="btn-primary" id="roiApply">Сохранить области</button>
      </div>
    </div>`;
  layer.classList.remove("hidden");

  const img = document.getElementById("roiImg");
  const stage = document.getElementById("roiStage");
  const boxF = document.getElementById("roiBoxFace");
  const boxC = document.getElementById("roiBoxCont");

  const renderBoxes = () => {
    const ir = img.getBoundingClientRect();
    const sr = stage.getBoundingClientRect();
    const ox = ir.left - sr.left;
    const oy = ir.top - sr.top;
    const paintBox = (el, r) => {
      if (!r || !ir.width || !ir.height) { el.classList.add("hidden"); return; }
      el.classList.remove("hidden");
      el.style.left = `${ox + r.x * ir.width}px`;
      el.style.top = `${oy + r.y * ir.height}px`;
      el.style.width = `${r.w * ir.width}px`;
      el.style.height = `${r.h * ir.height}px`;
    };
    paintBox(boxF, fc);
    paintBox(boxC, ct);
  };
  img.onload = renderBoxes;
  setTimeout(renderBoxes, 60);

  const setActive = (m) => {
    active = m;
    document.getElementById("roiModeFacecam").classList.toggle("active", m === "facecam");
    document.getElementById("roiModeContent").classList.toggle("active", m === "content");
  };
  document.getElementById("roiModeFacecam").addEventListener("click", () => setActive("facecam"));
  document.getElementById("roiModeContent").addEventListener("click", () => setActive("content"));
  document.getElementById("roiResetBtn").addEventListener("click", () => { fc = null; ct = null; renderBoxes(); });

  let startPt = null;
  const relPt = (ev) => {
    const r = img.getBoundingClientRect();
    return {
      x: Math.max(0, Math.min(1, (ev.clientX - r.left) / Math.max(1, r.width))),
      y: Math.max(0, Math.min(1, (ev.clientY - r.top) / Math.max(1, r.height)))
    };
  };
  stage.addEventListener("pointerdown", (ev) => {
    ev.preventDefault();
    startPt = relPt(ev);
    try { stage.setPointerCapture(ev.pointerId); } catch (_) {}
  });
  stage.addEventListener("pointermove", (ev) => {
    if (!startPt) return;
    const cur = relPt(ev);
    const box = {
      x: Math.min(startPt.x, cur.x),
      y: Math.min(startPt.y, cur.y),
      w: Math.max(0.03, Math.abs(cur.x - startPt.x)),
      h: Math.max(0.03, Math.abs(cur.y - startPt.y))
    };
    if (active === "facecam") fc = box;
    else ct = box;
    renderBoxes();
  });
  stage.addEventListener("pointerup", () => { startPt = null; });

  const hide = () => { layer.classList.add("hidden"); layer.innerHTML = ""; };
  document.getElementById("roiBack").addEventListener("click", hide);
  document.getElementById("roiClose").addEventListener("click", hide);
  document.getElementById("roiCancel").addEventListener("click", hide);
  document.getElementById("roiApply").addEventListener("click", () => {
    if (onSave) onSave({ facecam_rect: fmtRect(fc), content_rect: fmtRect(ct) });
    hide();
  });
};

/* ---------------- Автопостинг TikTok ---------------- */

function guessSeriesTag(raw) {
  const s = String(raw || "").trim();
  if (!s) return "";
  let m = s.match(/(?:^|[^a-zA-Z0-9])s0*(\d{1,3})\s*(?:se|e|ep)0*(\d{1,4})(?:[^a-zA-Z0-9]|$)/i);
  if (m) return `s${Number(m[1])}se${Number(m[2])}`;
  m = s.match(/(?:^|[^a-zA-Z0-9])(\d{1,2})\s*[xх]\s*0*(\d{1,4})(?:[^a-zA-Z0-9]|$)/i);
  if (m) return `s${Number(m[1])}se${Number(m[2])}`;
  m = s.match(/(\d{1,2})\s*сезон\D{0,6}(\d{1,4})\s*сери/i) || s.match(/сезон\s*(\d{1,2})\D{0,6}сери[яи]\s*(\d{1,4})/i);
  if (m) return `s${Number(m[1])}se${Number(m[2])}`;
  m = s.match(/(?:серия|ep|episode)\s*#?\s*0*(\d{1,4})/i);
  if (m) return `se${Number(m[1])}`;
  return "";
}

function fmtSlotDate(ts) {
  if (!ts) return "—";
  const d = new Date(Number(ts) * 1000);
  return d.toLocaleString("ru-RU", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}

function toDatetimeLocalValue(ts) {
  if (!ts) return "";
  const d = new Date(Number(ts) * 1000);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

const TT_STATUS_LABEL = {
  ready: "Готов",
  needs_login: "Нужен вход",
  queued: "В очереди",
  waiting_window: "Ждёт окна >10д",
  uploading: "Заливается…",
  needs_captcha: "Нужна проверка",
  uploaded: "Залито",
  failed: "Ошибка",
  timeout: "Таймаут",
};

async function loadTikTokState() {
  try {
    const data = await api("/api/tiktok");
    const nextKey = JSON.stringify({
      acc: data.account?.status,
      sum: data.summary,
      wr: data.worker_running,
      ws: data.worker_status,
      lr: data.login_running,
      ll: data.last_login,
      jobs: (data.jobs || []).map((j) => [j.id, j.status, j.scheduled_at, j.error, j.caption]),
    });
    const changed = state._tiktokKey !== nextKey;
    state._tiktokKey = nextKey;
    state.tiktok = data;
    const activeEl = document.activeElement;
    const editingInsideMain = activeEl && $("#main")?.contains(activeEl) && /^(INPUT|TEXTAREA|SELECT)$/.test(activeEl.tagName);
    if (state.homeView === "tiktok" && !state.current && changed && !editingInsideMain) {
      renderMain(true);
    }
    if (state.homeView === "tiktok" && (data.worker_running || data.login_running)) {
      clearTimeout(state.tiktokPoll);
      state.tiktokPoll = setTimeout(loadTikTokState, 2200);
    }
  } catch (err) {
    toast(err.message || "Не удалось загрузить данные TikTok", "err");
  }
}

function parseTimesList(raw) {
  const parts = String(raw || "").split(/[,;\s]+/).map((s) => s.trim()).filter(Boolean);
  const out = [];
  const seen = new Set();
  for (const p of parts) {
    const m = p.match(/^(\d{1,2})[:.](\d{1,2})$/);
    if (!m) continue;
    const hh = Number(m[1]);
    const mm = Number(m[2]);
    if (hh >= 0 && hh <= 23 && mm >= 0 && mm <= 59) {
      const val = `${String(hh).padStart(2, "0")}:${String(mm).padStart(2, "0")}`;
      if (!seen.has(val)) { seen.add(val); out.push(val); }
    }
  }
  return out.sort();
}

function ttSlotPillsHTML(selectedTimes) {
  const active = new Set(parseTimesList(selectedTimes));
  const hours = [];
  for (let h = 0; h < 24; h++) {
    const label = `${String(h).padStart(2, "0")}:00`;
    hours.push(`<button type="button" class="tt-slot-pill${active.has(label) ? " active" : ""}" data-tt-hour="${label}">${label}</button>`);
  }
  return hours.join("");
}

function ttAttentionJobs(jobs) {
  return (jobs || []).filter((j) => ["needs_captcha", "needs_login", "timeout", "failed"].includes(j.status));
}

function tiktokHomeHTML() {
  const data = state.tiktok;
  if (!data) {
    return `<div class="tt-wrap"><div class="tt-card"><span class="spinner"></span> Загружаю очередь и настройки TikTok…</div></div>`;
  }
  const acc = data.account || {};
  const cfg = acc.settings || {};
  const sum = data.summary || {};
  const jobs = data.jobs || [];
  const accBadge = TT_STATUS_LABEL[acc.status] || acc.status || "—";
  const lastLogin = data.last_login;
  const attention = ttAttentionJobs(jobs);
  const hasCaptchaOrLogin = acc.status === "needs_login" || attention.some((j) => j.status === "needs_captcha" || j.status === "needs_login");
  const hasTimeoutOrFail = attention.some((j) => j.status === "timeout" || j.status === "failed");
  const alertParts = [];
  if (hasCaptchaOrLogin) alertParts.push("<b>Требуется внимание в браузере:</b> TikTok запросил вход или капчу — окно Chrome автоматически разворачивается для проверки.");
  if (hasTimeoutOrFail) alertParts.push(`<b>Обнаружены сбои (${attention.filter((j) => j.status === "timeout" || j.status === "failed").length}):</b> проверьте статус задач ниже и нажмите «Повторить».`);

  return `
  <div class="tt-wrap">
    <div class="tt-head">
      <div>
        <div class="eyebrow">${ICONS.spark} Автопостинг TikTok Studio</div>
        <h1 class="hero-title" style="margin:6px 0 4px;font-size:clamp(26px,3.2vw,36px)">Очередь и <span class="grad">расписание</span></h1>
        <p class="hero-sub" style="margin:0;text-align:left">Постоянная база заливки, серии с номером части и отложенная публикация (окно TikTok — до 10 дней вперёд).</p>
      </div>
      <div class="tt-actions">
        <span class="tt-badge ${esc(acc.status || "needs_login")}">${esc(accBadge)}</span>
        <button type="button" class="btn-ghost" id="ttLoginChromeBtn">${data.login_running ? "Окно открыто…" : "Войти в Chrome"}</button>
        <button type="button" class="btn-ghost" id="ttCookiesBtn">Вставить cookies</button>
        <button type="button" class="btn-ghost" id="ttOpenCalendarBtn">Календарь слотов</button>
        <button type="button" class="btn-primary" id="ttRunBtn" ${data.worker_running || !sum.queued ? "disabled" : ""}>${data.worker_running ? "Заливка идёт…" : `Запустить заливку (${sum.queued || 0})`}</button>
      </div>
    </div>

    ${lastLogin && !lastLogin.ok && lastLogin.message ? `<div class="warn-box">${esc(lastLogin.message)}</div>` : ""}
    ${alertParts.length ? `
      <div class="tt-alert">
        <div>${alertParts.join("<br>")}</div>
        <div class="tt-actions">
          ${hasCaptchaOrLogin ? `<button type="button" class="mini-btn" id="ttAlertLoginBtn">Открыть вход</button>` : ""}
          ${attention.length ? `<button type="button" class="mini-btn" id="ttRetryAllBtn">Повторить сбойные (${attention.length})</button>` : ""}
        </div>
      </div>` : ""}
    ${data.worker_running && data.worker_status ? `<div class="success-box">${esc(data.worker_status)}</div>` : ""}

    <div class="tt-stats">
      <div class="tt-stat">
        <small>Залито вперёд</small>
        <b>${sum.uploaded_days_ahead || 0} дн.</b>
        <span>${sum.uploaded_until_ts ? `до ${fmtSlotDate(sum.uploaded_until_ts)}` : `готовых заливок: ${sum.uploaded || 0}`}</span>
      </div>
      <div class="tt-stat">
        <small>Занято по базе</small>
        <b>${sum.booked_days_ahead || 0} дн.</b>
        <span>${sum.booked_until_ts ? `до ${fmtSlotDate(sum.booked_until_ts)}` : "слоты ещё не заняты"}</span>
      </div>
      <div class="tt-stat">
        <small>В очереди сейчас</small>
        <b>${sum.queued || 0}</b>
        <span>ждут окна &gt;10 дн.: ${sum.waiting_window || 0}</span>
      </div>
      <div class="tt-stat">
        <small>Требуют внимания</small>
        <b>${(sum.failed || 0) + (sum.timeout || 0) + (sum.needs_captcha || 0) + (sum.needs_login || 0)}</b>
        <span>сбои/таймаут: ${(sum.failed || 0) + (sum.timeout || 0)} · капча/вход: ${(sum.needs_captcha || 0) + (sum.needs_login || 0)}</span>
      </div>
    </div>

    <div class="tt-card">
      <div class="section-title" style="margin:0"><h3>Настройки заливки и хештегов</h3></div>
      <div class="tt-slot-box">
        <div class="tt-slot-head">
          <span style="font-size:12px;font-weight:600;color:var(--muted)">Окошки времени в сутки (нажмите для выбора или впишите точные минуты ниже)</span>
          <button type="button" class="mini-btn" id="ttOpenCalendarBtn2">Выбрать на датах в календаре</button>
        </div>
        <div class="tt-slot-pills" id="ttSlotPills">${ttSlotPillsHTML(cfg.times || ["14:00", "19:00"])}</div>
      </div>
      <div class="tt-grid">
        <label class="mini-field"><span>Слоты времени (через запятую)</span>
          <input type="text" id="ttTimes" value="${esc((cfg.times || ["14:00", "19:00"]).join(", "))}" placeholder="14:00, 19:00" />
        </label>
        <label class="mini-field"><span>Разброс слота (± мин)</span>
          <input type="number" id="ttJitter" min="0" max="60" value="${Number(cfg.jitter_min ?? 12)}" />
        </label>
        <label class="mini-field"><span>Режим по умолчанию</span>
          <select id="ttMode">
            <option value="schedule" ${cfg.mode !== "publish" ? "selected" : ""}>Отложенная публикация (Schedule)</option>
            <option value="publish" ${cfg.mode === "publish" ? "selected" : ""}>Опубликовать сразу</option>
          </select>
        </label>
        <label class="mini-field"><span>Стиль серии и части</span>
          <select id="ttPartStyle">
            <option value="underscore" ${cfg.series_part_style === "underscore" ? "selected" : ""}>#s1se2 #s1se2_1</option>
            <option value="part" ${cfg.series_part_style === "part" ? "selected" : ""}>#s1se2 #ч1</option>
            <option value="none" ${cfg.series_part_style === "none" ? "selected" : ""}>Только #s1se2</option>
          </select>
        </label>
        <label class="mini-field"><span>Макс. хештегов</span>
          <input type="number" id="ttMaxTags" min="1" max="20" value="${Number(cfg.max_tags ?? 8)}" />
        </label>
        <label class="mini-field"><span>Пауза между роликами (с)</span>
          <input type="number" id="ttDelay" min="5" max="600" value="${Number(cfg.delay_sec ?? 45)}" />
        </label>
        <label class="mini-field"><span>Таймаут ролика (мин)</span>
          <input type="number" id="ttTimeoutMin" min="2" max="60" value="${Number(cfg.job_timeout_min ?? 8)}" />
        </label>
      </div>
      <label class="tt-check-row">
        <input type="checkbox" id="ttMinimized" ${cfg.browser_minimized ? "checked" : ""} />
        <span>Запускать браузер свёрнутым (не мешает смотреть видео; при капче/входе развернётся сам)</span>
      </label>
      <div class="row2">
        <div class="field"><label>Постоянные хештеги</label>
          <input type="text" id="ttFixedTags" value="${esc(cfg.fixed_tags || "")}" placeholder="#рек #нарезки #клипы" />
        </div>
        <div class="field"><label>Шаблон описания</label>
          <textarea id="ttTemplate" rows="2">${esc(cfg.template || "{title}\n\n{tags}")}</textarea>
          <div class="opt-hint">Переменные: {title}, {hook}, {series}, {part}, {tag}, {tags}</div>
        </div>
      </div>
      <div class="wz-actions">
        <button type="button" class="btn-primary" id="ttSaveSettings">Сохранить настройки</button>
        <button type="button" class="btn-ghost" id="ttRescheduleBtn" ${(sum.queued || 0) + (sum.waiting_window || 0) === 0 ? "disabled" : ""}>Пересчитать очередь под слоты</button>
      </div>
    </div>

    <div class="section-title"><h3>Очередь и история (${jobs.length})</h3></div>
    <div class="tt-jobs" id="ttJobsList">
      ${jobs.length ? jobs.map((j) => `
        <div class="tt-job" data-tt-job="${j.id}">
          <div class="tt-job-top">
            <div class="tt-job-title">
              <b>${esc(j.clip_title || `Клип #${(j.clip_idx || 0) + 1}`)}</b>
              <span>${esc(j.project_title || "")}${j.series_tag ? ` · #${esc(j.series_tag)} ч.${j.part_num || 1}` : ` · ч.${j.part_num || 1}`}</span>
            </div>
            <span class="tt-badge ${esc(j.status)}">${esc(TT_STATUS_LABEL[j.status] || j.status)}</span>
          </div>
          ${j.error ? `<div class="error-box" style="margin:0">${esc(j.error)}</div>` : ""}
          <div class="tt-job-controls">
            <label class="mini-field grow" style="min-width:260px"><span>Подпись и хештеги</span>
              <textarea class="tt-job-caption" ${j.status === "uploaded" ? "disabled" : ""}>${esc(j.caption || "")}</textarea>
            </label>
            <label class="mini-field" style="min-width:190px"><span>Время публикации</span>
              <input type="datetime-local" class="tt-job-dt" value="${toDatetimeLocalValue(j.scheduled_at)}" ${j.status === "uploaded" ? "disabled" : ""} />
            </label>
            <div class="tt-actions">
              ${j.status !== "uploaded" ? `<button type="button" class="mini-btn" data-tt-cal="${j.id}">Календарь</button>` : ""}
              ${["failed", "timeout", "needs_captcha", "needs_login"].includes(j.status) ? `<button type="button" class="mini-btn" data-tt-retry="${j.id}">Повторить</button>` : ""}
              ${j.status !== "uploaded" ? `<button type="button" class="mini-btn" data-tt-save="${j.id}">Сохранить</button>` : ""}
              <button type="button" class="btn-ghost danger" data-tt-del="${j.id}">Удалить</button>
            </div>
          </div>
        </div>
      `).join("") : `<div class="empty-clips">Очередь пуста. Откройте любой проект, отметьте клипы (или нажмите «Все клипы в TikTok») и добавьте их в расписание.</div>`}
    </div>
  </div>`;
}

function syncSlotPillsFromInput() {
  const active = new Set(parseTimesList(($("#ttTimes") || {}).value || ""));
  document.querySelectorAll("#ttSlotPills [data-tt-hour]").forEach((btn) => {
    btn.classList.toggle("active", active.has(btn.dataset.ttHour));
  });
}

async function retryTikTokJobs(jobList) {
  let updated = 0;
  for (const job of jobList) {
    const res = await api(`/api/tiktok/jobs/${job.id}`, {
      method: "PATCH",
      body: JSON.stringify({ scheduled_at: job.scheduled_at })
    });
    state.tiktok = res;
    updated += 1;
  }
  return updated;
}

function bindTikTokHome() {
  const triggerLogin = async () => {
    try {
      const res = await api("/api/tiktok/login", { method: "POST", body: JSON.stringify({ timeout_sec: 180 }) });
      state.tiktok = res;
      renderMain(true);
      toast("Открыто окно Chrome для входа в TikTok Studio");
      clearTimeout(state.tiktokPoll);
      state.tiktokPoll = setTimeout(loadTikTokState, 2200);
    } catch (err) { toast(err.message, "err"); }
  };

  $("#ttLoginChromeBtn")?.addEventListener("click", triggerLogin);
  $("#ttAlertLoginBtn")?.addEventListener("click", triggerLogin);

  $("#ttCookiesBtn")?.addEventListener("click", openTikTokCookiesModal);
  $("#ttOpenCalendarBtn")?.addEventListener("click", () => openTikTokCalendarModal(null));
  $("#ttOpenCalendarBtn2")?.addEventListener("click", () => openTikTokCalendarModal(null));

  $("#ttRetryAllBtn")?.addEventListener("click", async () => {
    const list = ttAttentionJobs((state.tiktok && state.tiktok.jobs) || []);
    if (!list.length) return;
    try {
      const cnt = await retryTikTokJobs(list);
      toast(`Возвращено в очередь: ${cnt}`);
      renderMain(true);
    } catch (err) { toast(err.message, "err"); }
  });

  $("#ttSlotPills")?.addEventListener("click", (e) => {
    const pill = e.target.closest("[data-tt-hour]");
    if (!pill) return;
    const hour = pill.dataset.ttHour;
    const input = $("#ttTimes");
    if (!input) return;
    const list = parseTimesList(input.value);
    const idx = list.indexOf(hour);
    if (idx >= 0) {
      if (list.length === 1) { toast("Оставьте хотя бы одно время публикации", "err"); return; }
      list.splice(idx, 1);
    } else {
      list.push(hour);
      list.sort();
    }
    input.value = list.join(", ");
    syncSlotPillsFromInput();
  });

  $("#ttTimes")?.addEventListener("input", syncSlotPillsFromInput);

  $("#ttRunBtn")?.addEventListener("click", async () => {
    try {
      const res = await api("/api/tiktok/run", { method: "POST", body: JSON.stringify({ limit: 20 }) });
      state.tiktok = res;
      renderMain(true);
      toast(res.started ? "Запущена заливка очереди в TikTok" : "Заливка уже идёт");
      clearTimeout(state.tiktokPoll);
      state.tiktokPoll = setTimeout(loadTikTokState, 2200);
    } catch (err) { toast(err.message, "err"); }
  });

  const collectSettingsBody = () => ({
    times: ($("#ttTimes") || {}).value || "",
    jitter_min: Number(($("#ttJitter") || {}).value || 12),
    mode: ($("#ttMode") || {}).value || "schedule",
    series_part_style: ($("#ttPartStyle") || {}).value || "underscore",
    max_tags: Number(($("#ttMaxTags") || {}).value || 8),
    delay_sec: Number(($("#ttDelay") || {}).value || 45),
    job_timeout_min: Number(($("#ttTimeoutMin") || {}).value || 8),
    browser_minimized: Boolean(($("#ttMinimized") || {}).checked),
    fixed_tags: ($("#ttFixedTags") || {}).value || "",
    template: ($("#ttTemplate") || {}).value || "",
  });

  $("#ttSaveSettings")?.addEventListener("click", async () => {
    try {
      const res = await api("/api/tiktok/settings", {
        method: "POST",
        body: JSON.stringify(collectSettingsBody())
      });
      state.tiktok = res;
      toast("Настройки автопостинга сохранены");
      renderMain(true);
    } catch (err) { toast(err.message, "err"); }
  });

  $("#ttRescheduleBtn")?.addEventListener("click", async () => {
    try {
      await api("/api/tiktok/settings", {
        method: "POST",
        body: JSON.stringify(collectSettingsBody())
      });
      const res = await api("/api/tiktok/reschedule", { method: "POST" });
      state.tiktok = res;
      toast(`Пересчитано задач в очереди: ${res.rescheduled || 0}`);
      renderMain(true);
    } catch (err) { toast(err.message, "err"); }
  });

  $("#ttJobsList")?.addEventListener("click", async (e) => {
    const calBtn = e.target.closest("[data-tt-cal]");
    if (calBtn) {
      openTikTokCalendarModal(calBtn.dataset.ttCal);
      return;
    }
    const retryBtn = e.target.closest("[data-tt-retry]");
    if (retryBtn) {
      const jid = retryBtn.dataset.ttRetry;
      const job = ((state.tiktok && state.tiktok.jobs) || []).find((x) => x.id === jid);
      if (!job) return;
      try {
        await retryTikTokJobs([job]);
        toast("Задача возвращена в очередь");
        renderMain(true);
      } catch (err) { toast(err.message, "err"); }
      return;
    }
    const saveBtn = e.target.closest("[data-tt-save]");
    if (saveBtn) {
      const jid = saveBtn.dataset.ttSave;
      const card = saveBtn.closest("[data-tt-job]");
      const caption = card.querySelector(".tt-job-caption")?.value || "";
      const dtVal = card.querySelector(".tt-job-dt")?.value || "";
      const ts = dtVal ? Math.floor(new Date(dtVal).getTime() / 1000) : undefined;
      try {
        const res = await api(`/api/tiktok/jobs/${jid}`, {
          method: "PATCH",
          body: JSON.stringify({ caption, scheduled_at: ts })
        });
        state.tiktok = res;
        toast("Задача обновлена");
        renderMain(true);
      } catch (err) { toast(err.message, "err"); }
      return;
    }
    const delBtn = e.target.closest("[data-tt-del]");
    if (delBtn) {
      const jid = delBtn.dataset.ttDel;
      try {
        const res = await api(`/api/tiktok/jobs/${jid}`, { method: "DELETE" });
        state.tiktok = res;
        toast("Удалено из очереди");
        renderMain(true);
      } catch (err) { toast(err.message, "err"); }
    }
  });
}

function openTikTokCalendarModal(targetJobId) {
  const data = state.tiktok || {};
  const acc = data.account || {};
  const cfg = acc.settings || {};
  const jobs = data.jobs || [];
  const editableJobs = jobs.filter((j) => j.status !== "uploaded");
  let activeJobId = targetJobId || (editableJobs[0] ? editableJobs[0].id : "");

  const dailyTimes = parseTimesList(cfg.times || ["14:00", "19:00"]);
  const baseTimes = dailyTimes.length ? dailyTimes : ["14:00", "19:00"];
  const nowSec = Math.floor(Date.now() / 1000);
  const minLeadSec = Number(cfg.min_lead_min || 25) * 60;

  const renderCalendarBody = () => {
    const activeJob = jobs.find((j) => j.id === activeJobId) || null;
    const days = [];
    const startDay = new Date();
    startDay.setHours(0, 0, 0, 0);

    for (let dOffset = 0; dOffset < 10; dOffset++) {
      const day = new Date(startDay.getTime() + dOffset * 86400000);
      const dayTitle = dOffset === 0 ? "Сегодня" : dOffset === 1 ? "Завтра" : day.toLocaleDateString("ru-RU", { day: "2-digit", month: "short" });
      const weekday = day.toLocaleDateString("ru-RU", { weekday: "short" });

      const slotTimes = new Set(baseTimes);
      jobs.forEach((j) => {
        if (!j.scheduled_at) return;
        const jd = new Date(Number(j.scheduled_at) * 1000);
        if (jd.getFullYear() === day.getFullYear() && jd.getMonth() === day.getMonth() && jd.getDate() === day.getDate()) {
          slotTimes.add(`${String(jd.getHours()).padStart(2, "0")}:${String(jd.getMinutes()).padStart(2, "0")}`);
        }
      });

      const sortedSlots = [...slotTimes].sort();
      const slotsHTML = sortedSlots.map((hhmm) => {
        const [hh, mm] = hhmm.split(":").map(Number);
        const slotDate = new Date(day.getFullYear(), day.getMonth(), day.getDate(), hh, mm, 0, 0);
        const slotTs = Math.floor(slotDate.getTime() / 1000);
        const isPast = slotTs < nowSec + minLeadSec;
        const occupant = jobs.find((j) => j.scheduled_at && Math.abs(Number(j.scheduled_at) - slotTs) < 1200);
        const isSelected = activeJob && activeJob.scheduled_at && Math.abs(Number(activeJob.scheduled_at) - slotTs) < 1200;

        let cls = "free";
        let meta = "Свободно";
        if (occupant) {
          cls = occupant.status === "uploaded" ? "uploaded" : "busy";
          const tag = occupant.series_tag ? `#${occupant.series_tag} ч.${occupant.part_num || 1}` : (occupant.clip_title || "Занято");
          meta = `${occupant.status === "uploaded" ? "Залито" : "Очередь"}: ${tag}`;
        }
        if (isSelected) cls += " selected";
        if (isPast) cls += " past";

        return `<button type="button" class="tt-cal-slot ${cls}" data-cal-ts="${slotTs}" ${isPast || !activeJob ? "disabled" : ""}>
          <span class="tt-cal-slot-time">${esc(hhmm)}</span>
          <span class="tt-cal-slot-meta" title="${esc(meta)}">${esc(meta)}</span>
        </button>`;
      }).join("");

      days.push(`
        <div class="tt-cal-day">
          <div class="tt-cal-day-head">
            <b>${esc(dayTitle)}</b>
            <span>${esc(weekday)}</span>
          </div>
          <div class="tt-cal-slots">${slotsHTML}</div>
        </div>`);
    }

    return `
      <div class="modal-backdrop" data-close="1"></div>
      <div class="modal-panel" style="width:min(940px,96vw)">
        <div class="modal-head">
          <h3>Календарь слотов (10 дней TikTok Studio)</h3>
          <button class="icon-btn" data-close="1" aria-label="Закрыть" title="Закрыть">${ICONS.close}</button>
        </div>
        <div class="modal-body" style="display:flex;flex-direction:column;gap:12px">
          ${editableJobs.length ? `
            <div class="row2" style="align-items:end">
              <div class="field" style="margin:0"><label>Назначить время для клипа</label>
                <select id="ttCalJobSelect">
                  ${editableJobs.map((j) => `<option value="${j.id}" ${j.id === activeJobId ? "selected" : ""}>${esc(j.clip_title || `Клип #${(j.clip_idx || 0) + 1}`)} (${fmtSlotDate(j.scheduled_at)})</option>`).join("")}
                </select>
              </div>
              <div class="opt-hint" style="margin:0">Кликните по любому свободному или нужному окошку ниже, чтобы сразу перенести публикацию.</div>
            </div>` : `<div class="opt-hint">В очереди нет незалитых клипов — показана занятость на ближайшие 10 дней.</div>`}
          <div class="tt-cal-grid">${days.join("")}</div>
        </div>
        <div class="modal-foot">
          <button type="button" class="btn-ghost" data-close="1">Закрыть</button>
        </div>
      </div>`;
  };

  $("#modal").innerHTML = renderCalendarBody();
  $("#modal").classList.remove("hidden");

  const bindCalEvents = () => {
    $("#ttCalJobSelect")?.addEventListener("change", (e) => {
      activeJobId = e.target.value;
      $("#modal").innerHTML = renderCalendarBody();
      bindCalEvents();
    });
    $("#modal").querySelectorAll("[data-cal-ts]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        if (!activeJobId) return;
        const ts = Number(btn.dataset.calTs);
        btn.disabled = true;
        try {
          const res = await api(`/api/tiktok/jobs/${activeJobId}`, {
            method: "PATCH",
            body: JSON.stringify({ scheduled_at: ts })
          });
          state.tiktok = res;
          closeModal();
          toast(`Слот обновлён: ${fmtSlotDate(ts)}`);
          renderMain(true);
        } catch (err) {
          toast(err.message, "err");
          btn.disabled = false;
        }
      });
    });
  };
  bindCalEvents();
}

function openTikTokCookiesModal() {
  $("#modal").innerHTML = `
    <div class="modal-backdrop" data-close="1"></div>
    <div class="modal-panel" style="width:min(620px,95vw)">
      <div class="modal-head">
        <h3>Вставить cookies TikTok (JSON)</h3>
        <button class="icon-btn" data-close="1" aria-label="Закрыть" title="Закрыть">${ICONS.close}</button>
      </div>
      <div class="modal-body" style="display:flex;flex-direction:column;gap:12px">
        <div class="opt-hint">Экспортируйте cookies с <b>tiktok.com</b> в формате JSON (например, через расширение Cookie-Editor) и вставьте массив ниже. Мы сразу загрузим их в постоянный профиль Chrome и проверим страницу TikTok Studio.</div>
        <textarea id="ttCookiesJson" rows="8" placeholder='[{"name":"sessionid","value":"...","domain":".tiktok.com"}]'></textarea>
      </div>
      <div class="modal-foot">
        <button type="button" class="btn-ghost" data-close="1">Отмена</button>
        <button type="button" class="btn-primary" id="ttCookiesApply">Проверить и сохранить</button>
      </div>
    </div>`;
  $("#modal").classList.remove("hidden");
  $("#ttCookiesApply")?.addEventListener("click", async () => {
    const raw = ($("#ttCookiesJson") || {}).value || "";
    if (!raw.trim()) { toast("Вставьте JSON cookies", "err"); return; }
    const btn = $("#ttCookiesApply");
    btn.disabled = true;
    btn.textContent = "Проверяю…";
    try {
      const res = await api("/api/tiktok/login", {
        method: "POST",
        body: JSON.stringify({ cookies_json: raw, timeout_sec: 25 })
      });
      state.tiktok = res;
      closeModal();
      if (res.ok) toast("TikTok Studio подключён");
      else toast((res.result && res.result.message) || "Сессия не подтвердилась", "err");
      renderMain(true);
    } catch (err) {
      toast(err.message, "err");
      btn.disabled = false;
      btn.textContent = "Проверить и сохранить";
    }
  });
}

function openTikTokEnqueueModal(project, clipIds) {
  const autoSeries = guessSeriesTag(project.title || project.source || "");
  $("#modal").innerHTML = `
    <div class="modal-backdrop" data-close="1"></div>
    <div class="modal-panel" style="width:min(540px,95vw)">
      <div class="modal-head">
        <h3>Добавить в очередь TikTok (${clipIds.length})</h3>
        <button class="icon-btn" data-close="1" aria-label="Закрыть" title="Закрыть">${ICONS.close}</button>
      </div>
      <div class="modal-body" style="display:flex;flex-direction:column;gap:12px">
        <div class="row2">
          <div class="field"><label>Код серии (для хештегов)</label>
            <input type="text" id="ttEnqSeries" value="${esc(autoSeries)}" placeholder="Например: s1se2" />
          </div>
          <div class="field"><label>Начать с части №</label>
            <input type="number" id="ttEnqPart" min="1" max="999" value="1" />
          </div>
        </div>
        <div class="field"><label>Режим публикации</label>
          <select id="ttEnqMode">
            <option value="schedule">По расписанию (отложенная публикация)</option>
            <option value="publish">Опубликовать сразу</option>
          </select>
        </div>
        <div class="opt-hint">К каждому клипу добавится серия и номер части (например <code>#${esc(autoSeries || "s1se2")} #${esc(autoSeries || "s1se2")}_1</code>) и свободный слот вперёд от последней занятой даты в базе.</div>
      </div>
      <div class="modal-foot">
        <button type="button" class="btn-ghost" data-close="1">Отмена</button>
        <button type="button" class="btn-primary" id="ttEnqSubmit">Добавить в очередь</button>
      </div>
    </div>`;
  $("#modal").classList.remove("hidden");
  $("#ttEnqSubmit")?.addEventListener("click", async () => {
    const btn = $("#ttEnqSubmit");
    btn.disabled = true;
    try {
      const res = await api("/api/tiktok/enqueue", {
        method: "POST",
        body: JSON.stringify({
          project_id: project.id,
          clip_ids: clipIds,
          series_tag: ($("#ttEnqSeries") || {}).value || "",
          start_part: Number(($("#ttEnqPart") || {}).value || 1),
          mode: ($("#ttEnqMode") || {}).value || "schedule",
        })
      });
      state.selectedClips.clear();
      closeModal();
      const s = res.summary || {};
      toast(`Добавлено в очередь: ${res.queued} · занято на ${s.booked_days_ahead || 0} дн. вперёд`);
      renderMain(true);
    } catch (err) {
      toast(err.message, "err");
      btn.disabled = false;
    }
  });
}
