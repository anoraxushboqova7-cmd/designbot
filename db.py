import json
from datetime import datetime, timedelta, timezone

import aiosqlite

import config

_db: aiosqlite.Connection | None = None
BANNED: set[int] = set()
_lang_cache: dict[int, str] = {}
TZ = timezone(timedelta(hours=5))  # Toshkent


def today() -> str:
    return datetime.now(TZ).strftime("%Y-%m-%d")


async def init():
    global _db
    _db = await aiosqlite.connect(config.DB_PATH)
    await _db.execute("PRAGMA journal_mode=WAL")
    await _db.execute("PRAGMA synchronous=NORMAL")
    await _db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY, name TEXT, lang TEXT DEFAULT 'uz',
            banned INTEGER DEFAULT 0, blocked INTEGER DEFAULT 0,
            created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS designs (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, kind TEXT, file_id TEXT,
            created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS ix_designs_user ON designs(user_id, id);
        CREATE TABLE IF NOT EXISTS drafts (user_id INTEGER PRIMARY KEY, data TEXT, updated TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS usage (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, day TEXT, type TEXT);
        CREATE INDEX IF NOT EXISTS ix_usage ON usage(user_id, day, type);
        """
    )
    await _db.commit()
    cur = await _db.execute("SELECT id FROM users WHERE banned=1")
    BANNED.update(r[0] for r in await cur.fetchall())


async def close():
    if _db:
        await _db.close()


# ---------- foydalanuvchilar ----------
async def upsert_user(uid: int, name: str) -> bool:
    """Yangi foydalanuvchi bo'lsa True qaytaradi."""
    cur = await _db.execute("INSERT OR IGNORE INTO users (id, name) VALUES (?, ?)", (uid, name))
    is_new = cur.rowcount == 1
    await _db.execute("UPDATE users SET name=?, blocked=0 WHERE id=?", (name, uid))
    await _db.commit()
    return is_new


async def get_lang(uid: int) -> str:
    if uid in _lang_cache:
        return _lang_cache[uid]
    cur = await _db.execute("SELECT lang FROM users WHERE id=?", (uid,))
    row = await cur.fetchone()
    lang = row[0] if row and row[0] else "uz"
    _lang_cache[uid] = lang
    return lang


async def set_lang(uid: int, lang: str):
    _lang_cache[uid] = lang
    await _db.execute("UPDATE users SET lang=? WHERE id=?", (lang, uid))
    await _db.commit()


async def set_banned(uid: int, value: bool):
    await _db.execute("INSERT OR IGNORE INTO users (id, name) VALUES (?, '')", (uid,))
    await _db.execute("UPDATE users SET banned=? WHERE id=?", (int(value), uid))
    await _db.commit()
    (BANNED.add if value else BANNED.discard)(uid)


async def mark_blocked(uid: int):
    await _db.execute("UPDATE users SET blocked=1 WHERE id=?", (uid,))
    await _db.commit()


async def all_user_ids() -> list[int]:
    cur = await _db.execute("SELECT id FROM users WHERE blocked=0 AND banned=0")
    return [r[0] for r in await cur.fetchall()]


# ---------- dizaynlar ----------
async def add_design(uid: int, kind: str, file_id: str):
    await _db.execute("INSERT INTO designs (user_id, kind, file_id) VALUES (?, ?, ?)", (uid, kind, file_id))
    await _db.commit()


async def last_designs(uid: int, limit: int = 8):
    cur = await _db.execute("SELECT kind, file_id FROM designs WHERE user_id=? ORDER BY id DESC LIMIT ?", (uid, limit))
    return await cur.fetchall()


async def save_draft(uid: int, data: dict):
    await _db.execute(
        "INSERT INTO drafts (user_id, data, updated) VALUES (?, ?, CURRENT_TIMESTAMP) "
        "ON CONFLICT(user_id) DO UPDATE SET data=excluded.data, updated=CURRENT_TIMESTAMP",
        (uid, json.dumps(data, ensure_ascii=False)),
    )
    await _db.commit()


async def get_draft(uid: int) -> dict | None:
    cur = await _db.execute("SELECT data FROM drafts WHERE user_id=?", (uid,))
    row = await cur.fetchone()
    return json.loads(row[0]) if row else None


# ---------- limitlar va statistika ----------
async def add_usage(uid: int, kind: str):
    await _db.execute("INSERT INTO usage (user_id, day, type) VALUES (?, ?, ?)", (uid, today(), kind))
    await _db.commit()


async def count_usage(uid: int, kind: str) -> int:
    cur = await _db.execute("SELECT COUNT(*) FROM usage WHERE user_id=? AND day=? AND type=?", (uid, today(), kind))
    return (await cur.fetchone())[0]


async def stats() -> dict:
    async def one(sql, args=()):
        cur = await _db.execute(sql, args)
        return (await cur.fetchone())[0]

    d = today()
    return {
        "users": await one("SELECT COUNT(*) FROM users"),
        "new_today": await one("SELECT COUNT(*) FROM users WHERE date(created)=date('now')"),
        "active_today": await one("SELECT COUNT(DISTINCT user_id) FROM usage WHERE day=?", (d,)),
        "blocked": await one("SELECT COUNT(*) FROM users WHERE blocked=1"),
        "banned": await one("SELECT COUNT(*) FROM users WHERE banned=1"),
        "previews_today": await one("SELECT COUNT(*) FROM usage WHERE day=? AND type='render'", (d,)),
        "files_total": await one("SELECT COUNT(*) FROM designs"),
        "ai_today": await one("SELECT COUNT(*) FROM usage WHERE day=? AND type='ai'", (d,)),
        "ai_total": await one("SELECT COUNT(*) FROM usage WHERE type='ai'"),
        "bg_today": await one("SELECT COUNT(*) FROM usage WHERE day=? AND type='bg'", (d,)),
    }
