"""SQLite-хранилище проектов и клипов."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from contextlib import closing
from typing import Any, Dict, List, Optional

from .config import DB_PATH

# Запись и нарезка идут в разных потоках и оба пишут meta: без блокировки
# один поток затирал live_processed/live_clips другого.
_META_LOCK = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    url TEXT NOT NULL,
    title TEXT,
    status TEXT NOT NULL DEFAULT 'queued',
    stage TEXT,
    progress REAL NOT NULL DEFAULT 0,
    error TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    duration REAL,
    language TEXT,
    source TEXT,
    thumb TEXT,
    meta TEXT,
    options TEXT
);
CREATE TABLE IF NOT EXISTS clips (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    idx INTEGER NOT NULL,
    start REAL NOT NULL,
    end REAL NOT NULL,
    score REAL NOT NULL DEFAULT 0,
    title TEXT,
    hook TEXT,
    caption TEXT,
    status TEXT NOT NULL DEFAULT 'ready',
    path TEXT,
    thumb TEXT,
    words TEXT,
    settings TEXT,
    error TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_clips_project ON clips(project_id, idx);
CREATE TABLE IF NOT EXISTS publish_accounts (
    id TEXT PRIMARY KEY,
    platform TEXT NOT NULL DEFAULT 'tiktok',
    label TEXT NOT NULL,
    profile_dir TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'needs_login',
    settings TEXT,
    last_checked_at REAL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS publish_jobs (
    id TEXT PRIMARY KEY,
    account_id TEXT NOT NULL,
    project_id TEXT NOT NULL,
    clip_id TEXT NOT NULL,
    platform TEXT NOT NULL DEFAULT 'tiktok',
    series_tag TEXT NOT NULL DEFAULT '',
    part_num INTEGER NOT NULL DEFAULT 1,
    caption TEXT NOT NULL DEFAULT '',
    mode TEXT NOT NULL DEFAULT 'schedule',
    scheduled_at REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    error TEXT,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    uploaded_at REAL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    FOREIGN KEY (account_id) REFERENCES publish_accounts(id) ON DELETE CASCADE,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (clip_id) REFERENCES clips(id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_publish_clip_account ON publish_jobs(clip_id, account_id);
CREATE INDEX IF NOT EXISTS idx_publish_account_slot ON publish_jobs(account_id, scheduled_at);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


# Точка входа миграций: первое изменение схемы не должно ломать базы
# пользователей. Сейчас схема = версия 3, дальше добавляем шаги списком.
SCHEMA_VERSION = 3


def _migrate(conn: sqlite3.Connection) -> None:
    current = int(conn.execute("PRAGMA user_version").fetchone()[0] or 0)
    if current >= SCHEMA_VERSION:
        return
    if current < 1:
        pass  # версия 1 — базовая схема
    if current < 2:
        # Раньше ретрай во время отмены мог создать вторую партию клипов с теми
        # же idx. Убираем дубли (оставляем последнюю запись) и запрещаем их схемой.
        conn.execute(
            "DELETE FROM clips WHERE rowid NOT IN ("
            " SELECT MAX(rowid) FROM clips GROUP BY project_id, idx)")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_clips_project_idx ON clips(project_id, idx)")
    if current < 3:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS publish_accounts (
                id TEXT PRIMARY KEY,
                platform TEXT NOT NULL DEFAULT 'tiktok',
                label TEXT NOT NULL,
                profile_dir TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'needs_login',
                settings TEXT,
                last_checked_at REAL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            );
            CREATE TABLE IF NOT EXISTS publish_jobs (
                id TEXT PRIMARY KEY,
                account_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                clip_id TEXT NOT NULL,
                platform TEXT NOT NULL DEFAULT 'tiktok',
                series_tag TEXT NOT NULL DEFAULT '',
                part_num INTEGER NOT NULL DEFAULT 1,
                caption TEXT NOT NULL DEFAULT '',
                mode TEXT NOT NULL DEFAULT 'schedule',
                scheduled_at REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'queued',
                error TEXT,
                attempt_count INTEGER NOT NULL DEFAULT 0,
                uploaded_at REAL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                FOREIGN KEY (account_id) REFERENCES publish_accounts(id) ON DELETE CASCADE,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY (clip_id) REFERENCES clips(id) ON DELETE CASCADE
            );
            CREATE UNIQUE INDEX IF NOT EXISTS idx_publish_clip_account ON publish_jobs(clip_id, account_id);
            CREATE INDEX IF NOT EXISTS idx_publish_account_slot ON publish_jobs(account_id, scheduled_at);
            """
        )
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def init_db() -> None:
    with closing(connect()) as conn, conn:
        conn.executescript(SCHEMA)
        _migrate(conn)


def count_projects() -> int:
    """Дешёвый счётчик для /api/health: без чтения и парсинга meta."""
    with closing(connect()) as conn, conn:
        row = conn.execute("SELECT COUNT(*) AS n FROM projects").fetchone()
    return int(row["n"] if row else 0)


def set_stage_if_active(pid: str, stage: str) -> None:
    """Обновляет этап только у проекта, который ещё не в терминальном статусе.

    Фоновый heartbeat не должен «оживлять» завершённый/упавший проект.
    """
    with closing(connect()) as conn, conn:
        conn.execute(
            "UPDATE projects SET stage=?, updated_at=? WHERE id=?"
            " AND status NOT IN ('done', 'error', 'cancelled')",
            (stage, time.time(), pid),
        )


def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    return {k: row[k] for k in row.keys()}


def create_project(url: str, options: Dict[str, Any], title: Optional[str] = None) -> Dict[str, Any]:
    pid = uuid.uuid4().hex[:12]
    now = time.time()
    with closing(connect()) as conn, conn:
        conn.execute(
            "INSERT INTO projects (id, url, title, status, stage, progress, created_at, updated_at, options)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (pid, url, title or url, "queued", "В очереди", 0, now, now, json.dumps(options, ensure_ascii=False)),
        )
    return get_project(pid)


def get_project(pid: str) -> Optional[Dict[str, Any]]:
    with closing(connect()) as conn, conn:
        row = conn.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    if not row:
        return None
    p = _row_to_dict(row)
    p["options"] = json.loads(p["options"] or "{}")
    p["meta"] = json.loads(p["meta"] or "{}")
    return p


def list_projects(limit: int = 50) -> List[Dict[str, Any]]:
    with closing(connect()) as conn, conn:
        rows = conn.execute(
            "SELECT id, url, title, status, stage, progress, created_at, duration, language, thumb, meta"
            " FROM projects ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    out = []
    for row in rows:
        item = _row_to_dict(row)
        item["meta"] = json.loads(item.get("meta") or "{}") if item.get("meta") else {}
        out.append(item)
    return out


def update_project(pid: str, **fields: Any) -> None:
    if not fields:
        return
    for key in ("meta", "options"):
        if key in fields and not isinstance(fields[key], str):
            fields[key] = json.dumps(fields[key], ensure_ascii=False)
    fields["updated_at"] = time.time()
    cols = ", ".join(f"{k}=?" for k in fields)
    with closing(connect()) as conn, conn:
        conn.execute(f"UPDATE projects SET {cols} WHERE id=?", (*fields.values(), pid))


def merge_meta(pid: str, updates: Dict[str, Any], drop: tuple = ()) -> None:
    """Атомарно добавляет ключи в meta, не затирая чужие обновления."""
    with _META_LOCK:
        with closing(connect()) as conn, conn:
            row = conn.execute("SELECT meta FROM projects WHERE id=?", (pid,)).fetchone()
            if not row:
                return
            meta = json.loads(row["meta"] or "{}")
            for key in drop:
                meta.pop(key, None)
            meta.update(updates)
            conn.execute("UPDATE projects SET meta=?, updated_at=? WHERE id=?",
                         (json.dumps(meta, ensure_ascii=False), time.time(), pid))


def set_recording_stage(pid: str, stage: str) -> None:
    """Этап записи не должен перебивать распознавание/рендер и «Останавливаю…»."""
    sql = (
        "UPDATE projects SET stage=?, updated_at=? WHERE id=? AND (stage IS NULL OR ("
        "stage NOT LIKE 'Распознавание%' AND stage NOT LIKE 'Рендер%'"
        " AND stage NOT LIKE 'Окно%' AND stage NOT LIKE 'Ошибка окна%'"
        " AND stage NOT LIKE 'Останавливаю%'))"
    )
    with closing(connect()) as conn, conn:
        conn.execute(sql, (stage, time.time(), pid))


def delete_project(pid: str) -> None:
    with closing(connect()) as conn, conn:
        conn.execute("DELETE FROM clips WHERE project_id=?", (pid,))
        conn.execute("DELETE FROM projects WHERE id=?", (pid,))


def add_clip(project_id: str, idx: int, start: float, end: float, score: float,
             title: str, hook: str, caption: str, words: List[Dict[str, Any]],
             settings: Dict[str, Any], status: str = "rendering") -> Dict[str, Any]:
    cid = uuid.uuid4().hex[:12]
    with closing(connect()) as conn, conn:
        # повторный прогон того же проекта заменяет клип с этим номером
        conn.execute("DELETE FROM clips WHERE project_id=? AND idx=?", (project_id, idx))
        conn.execute(
            "INSERT INTO clips (id, project_id, idx, start, end, score, title, hook, caption, status, words, settings, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (cid, project_id, idx, start, end, score, title, hook, caption, status,
             json.dumps(words, ensure_ascii=False), json.dumps(settings, ensure_ascii=False),
             time.time(), time.time()),
        )
    return get_clip(cid)


def get_clip(cid: str) -> Optional[Dict[str, Any]]:
    with closing(connect()) as conn, conn:
        row = conn.execute("SELECT * FROM clips WHERE id=?", (cid,)).fetchone()
    if not row:
        return None
    c = _row_to_dict(row)
    c["words"] = json.loads(c["words"] or "[]")
    c["settings"] = json.loads(c["settings"] or "{}")
    return c


def update_clip(cid: str, **fields: Any) -> None:
    if not fields:
        return
    for key in ("words", "settings"):
        if key in fields and not isinstance(fields[key], str):
            fields[key] = json.dumps(fields[key], ensure_ascii=False)
    fields["updated_at"] = time.time()
    cols = ", ".join(f"{k}=?" for k in fields)
    with closing(connect()) as conn, conn:
        conn.execute(f"UPDATE clips SET {cols} WHERE id=?", (*fields.values(), cid))


def list_clips(project_id: str) -> List[Dict[str, Any]]:
    with closing(connect()) as conn, conn:
        rows = conn.execute("SELECT * FROM clips WHERE project_id=? ORDER BY idx", (project_id,)).fetchall()
    clips = []
    for row in rows:
        c = _row_to_dict(row)
        c["words"] = json.loads(c["words"] or "[]")
        c["settings"] = json.loads(c["settings"] or "{}")
        clips.append(c)
    return clips


def clear_clips(project_id: str) -> None:
    with closing(connect()) as conn, conn:
        conn.execute("DELETE FROM clips WHERE project_id=?", (project_id,))


def delete_clip(cid: str) -> Optional[Dict[str, Any]]:
    clip = get_clip(cid)
    if not clip:
        return None
    with closing(connect()) as conn, conn:
        conn.execute("DELETE FROM clips WHERE id=?", (cid,))
    return clip


def reset_stale_jobs() -> None:
    """Помечает задачи, прерванные остановкой сервера."""
    with closing(connect()) as conn, conn:
        conn.execute(
            "UPDATE projects SET status='done', stage='Запись стрима прервана перезапуском приложения'"
            " WHERE status IN ('queued','running','preparing') AND meta LIKE '%live%true%'"
        )
        conn.execute(
            "UPDATE projects SET status='error', error='Обработка прервана перезапуском сервера',"
            " stage='Ошибка' WHERE status IN ('queued','running','preparing','processing')"
        )
        # Клипы, оставшиеся в рендере, уже никому не принадлежат: иначе в
        # интерфейсе висели бы вечные «рендерится» и повторная нарезка падала
        # бы на уникальном индексе (project_id, idx).
        conn.execute(
            "UPDATE clips SET status='error', error='прервано перезапуском',"
            " updated_at=? WHERE status='rendering'",
            (time.time(),),
        )
        conn.execute(
            "UPDATE publish_jobs SET status='queued', error='прервано перезапуском сервера',"
            " updated_at=? WHERE status='uploading'",
            (time.time(),),
        )


def _decode_account(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    if not row:
        return None
    acc = _row_to_dict(row)
    acc["settings"] = json.loads(acc.get("settings") or "{}")
    return acc


def ensure_publish_account(
    account_id: str,
    *,
    platform: str = "tiktok",
    label: str = "Основной TikTok",
    profile_dir: str = "",
    default_settings: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Создаёт аккаунт публикации по умолчанию, если его ещё нет."""
    now = time.time()
    with closing(connect()) as conn, conn:
        row = conn.execute("SELECT * FROM publish_accounts WHERE id=?", (account_id,)).fetchone()
        if not row:
            conn.execute(
                "INSERT INTO publish_accounts"
                " (id, platform, label, profile_dir, status, settings, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (
                    account_id,
                    platform,
                    label,
                    profile_dir,
                    "needs_login",
                    json.dumps(default_settings or {}, ensure_ascii=False),
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM publish_accounts WHERE id=?", (account_id,)).fetchone()
        elif profile_dir and not row["profile_dir"]:
            conn.execute(
                "UPDATE publish_accounts SET profile_dir=?, updated_at=? WHERE id=?",
                (profile_dir, now, account_id),
            )
            row = conn.execute("SELECT * FROM publish_accounts WHERE id=?", (account_id,)).fetchone()
    return _decode_account(row) or {}


def get_publish_account(account_id: str) -> Optional[Dict[str, Any]]:
    with closing(connect()) as conn:
        row = conn.execute("SELECT * FROM publish_accounts WHERE id=?", (account_id,)).fetchone()
    return _decode_account(row)


def update_publish_account(account_id: str, **fields: Any) -> Optional[Dict[str, Any]]:
    if fields:
        if "settings" in fields and not isinstance(fields["settings"], str):
            fields["settings"] = json.dumps(fields["settings"], ensure_ascii=False)
        fields["updated_at"] = time.time()
        cols = ", ".join(f"{k}=?" for k in fields)
        with closing(connect()) as conn, conn:
            conn.execute(f"UPDATE publish_accounts SET {cols} WHERE id=?", (*fields.values(), account_id))
    return get_publish_account(account_id)


def upsert_publish_job(
    account_id: str,
    project_id: str,
    clip_id: str,
    *,
    platform: str = "tiktok",
    series_tag: str = "",
    part_num: int = 1,
    caption: str = "",
    mode: str = "schedule",
    scheduled_at: float = 0.0,
    status: str = "queued",
) -> Dict[str, Any]:
    """Добавляет клип в очередь или обновляет ещё не залитую задачу (clip_id + account_id)."""
    now = time.time()
    with closing(connect()) as conn, conn:
        existing = conn.execute(
            "SELECT * FROM publish_jobs WHERE clip_id=? AND account_id=?",
            (clip_id, account_id),
        ).fetchone()
        if existing:
            jid = existing["id"]
            if existing["status"] == "uploaded":
                return _row_to_dict(existing)
            conn.execute(
                "UPDATE publish_jobs SET series_tag=?, part_num=?, caption=?, mode=?,"
                " scheduled_at=?, status=?, error=NULL, updated_at=? WHERE id=?",
                (series_tag, int(part_num), caption, mode, float(scheduled_at), status, now, jid),
            )
        else:
            jid = uuid.uuid4().hex[:12]
            conn.execute(
                "INSERT INTO publish_jobs"
                " (id, account_id, project_id, clip_id, platform, series_tag, part_num,"
                " caption, mode, scheduled_at, status, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    jid, account_id, project_id, clip_id, platform, series_tag, int(part_num),
                    caption, mode, float(scheduled_at), status, now, now,
                ),
            )
        row = conn.execute("SELECT * FROM publish_jobs WHERE id=?", (jid,)).fetchone()
    return _row_to_dict(row)


def get_publish_job(job_id: str) -> Optional[Dict[str, Any]]:
    with closing(connect()) as conn:
        row = conn.execute(
            "SELECT j.*, c.title AS clip_title, c.idx AS clip_idx, c.path AS clip_path,"
            " c.status AS clip_status, p.title AS project_title"
            " FROM publish_jobs j"
            " LEFT JOIN clips c ON c.id = j.clip_id"
            " LEFT JOIN projects p ON p.id = j.project_id"
            " WHERE j.id=?",
            (job_id,),
        ).fetchone()
    return _row_to_dict(row) if row else None


def list_publish_jobs(account_id: str = "tiktok-main", limit: int = 200) -> List[Dict[str, Any]]:
    with closing(connect()) as conn:
        rows = conn.execute(
            "SELECT j.*, c.title AS clip_title, c.idx AS clip_idx, c.path AS clip_path,"
            " c.status AS clip_status, p.title AS project_title"
            " FROM publish_jobs j"
            " LEFT JOIN clips c ON c.id = j.clip_id"
            " LEFT JOIN projects p ON p.id = j.project_id"
            " WHERE j.account_id=?"
            " ORDER BY CASE WHEN j.status='uploaded' THEN 1 ELSE 0 END, j.scheduled_at ASC, j.created_at ASC"
            " LIMIT ?",
            (account_id, limit),
        ).fetchall()
    return [_row_to_dict(r) for r in rows]


def update_publish_job(job_id: str, **fields: Any) -> Optional[Dict[str, Any]]:
    if fields:
        fields["updated_at"] = time.time()
        cols = ", ".join(f"{k}=?" for k in fields)
        with closing(connect()) as conn, conn:
            conn.execute(f"UPDATE publish_jobs SET {cols} WHERE id=?", (*fields.values(), job_id))
    return get_publish_job(job_id)


def delete_publish_job(job_id: str) -> bool:
    with closing(connect()) as conn, conn:
        cur = conn.execute("DELETE FROM publish_jobs WHERE id=?", (job_id,))
        return cur.rowcount > 0
