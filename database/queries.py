from collections.abc import AsyncIterator
from typing import Optional

from .db import db


# ---------------- USERS ----------------
async def add_user(user_id: int, username: Optional[str], full_name: str) -> None:
    async with db.tx() as conn:
        await conn.execute(
            """
            INSERT INTO users (id, username, full_name)
            VALUES (?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET username=excluded.username, full_name=excluded.full_name
            """,
            (user_id, username, full_name),
        )


async def get_user(user_id: int):
    async with db.read() as conn:
        cur = await conn.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        return await cur.fetchone()


async def count_users() -> int:
    async with db.read() as conn:
        cur = await conn.execute("SELECT COUNT(*) AS c FROM users")
        row = await cur.fetchone()
        return row["c"] if row else 0


async def iter_active_user_ids(batch_size: int = 500) -> AsyncIterator[int]:
    """Stream IDs with keyset pagination — bounded RAM / no OFFSET sweep."""
    last_id = 0
    while True:
        async with db.read() as conn:
            cur = await conn.execute(
                "SELECT id FROM users WHERE is_blocked = 0 AND id > ? ORDER BY id ASC LIMIT ?",
                (last_id, batch_size),
            )
            rows = await cur.fetchall()
        if not rows:
            break
        for row in rows:
            yield row["id"]
        last_id = rows[-1]["id"]


async def mark_blocked(user_id: int) -> None:
    async with db.tx() as conn:
        await conn.execute("UPDATE users SET is_blocked = 1 WHERE id = ?", (user_id,))


async def increment_code_search_count(user_id: int) -> int:
    async with db.tx() as conn:
        await conn.execute(
            "UPDATE users SET code_search_count = COALESCE(code_search_count, 0) + 1 WHERE id = ?",
            (user_id,),
        )
        cur = await conn.execute(
            "SELECT COALESCE(code_search_count, 0) AS c FROM users WHERE id = ?",
            (user_id,),
        )
        row = await cur.fetchone()
        return row["c"] if row else 0


async def get_code_search_count(user_id: int) -> int:
    async with db.read() as conn:
        cur = await conn.execute(
            "SELECT COALESCE(code_search_count, 0) AS c FROM users WHERE id = ?",
            (user_id,),
        )
        row = await cur.fetchone()
        return row["c"] if row else 0


# ---------------- ADMINS ----------------
async def add_admin(user_id: int, username: Optional[str], full_name: str) -> None:
    async with db.tx() as conn:
        await conn.execute(
            """
            INSERT INTO admins (id, username, full_name) VALUES (?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET username=excluded.username, full_name=excluded.full_name
            """,
            (user_id, username, full_name),
        )


async def remove_admin(user_id: int) -> None:
    async with db.tx() as conn:
        await conn.execute("DELETE FROM admins WHERE id = ?", (user_id,))


async def is_admin(user_id: int) -> bool:
    async with db.read() as conn:
        cur = await conn.execute("SELECT 1 FROM admins WHERE id = ?", (user_id,))
        return await cur.fetchone() is not None


async def list_admins():
    async with db.read() as conn:
        cur = await conn.execute("SELECT * FROM admins ORDER BY added_at")
        return await cur.fetchall()


# ---------------- CARTOONS ----------------
CARTOON_EDITABLE_FIELDS = frozenset({"title", "description", "code", "file_id", "caption"})


async def add_cartoon(
    code: str,
    title: str,
    description: str,
    is_serial: bool,
    file_id: Optional[str],
    caption: Optional[str],
) -> int:
    async with db.tx() as conn:
        cur = await conn.execute(
            """
            INSERT INTO cartoons (code, title, description, is_serial, file_id, caption)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (code, title, description, int(is_serial), file_id, caption),
        )
        return cur.lastrowid


async def get_cartoon_by_code(code: str):
    async with db.read() as conn:
        cur = await conn.execute("SELECT * FROM cartoons WHERE code = ?", (code,))
        return await cur.fetchone()


async def get_cartoon(cartoon_id: int):
    async with db.read() as conn:
        cur = await conn.execute("SELECT * FROM cartoons WHERE id = ?", (cartoon_id,))
        return await cur.fetchone()


async def update_cartoon(cartoon_id: int, **fields) -> None:
    if not fields:
        return
    bad = set(fields) - CARTOON_EDITABLE_FIELDS
    if bad:
        raise ValueError(f"Disallowed fields: {bad}")
    sets = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [cartoon_id]
    async with db.tx() as conn:
        await conn.execute(f"UPDATE cartoons SET {sets} WHERE id = ?", values)


async def delete_cartoon(cartoon_id: int) -> None:
    async with db.tx() as conn:
        await conn.execute("DELETE FROM cartoons WHERE id = ?", (cartoon_id,))


async def increment_views(cartoon_id: int) -> None:
    async with db.tx() as conn:
        await conn.execute("UPDATE cartoons SET views = views + 1 WHERE id = ?", (cartoon_id,))


async def count_cartoons() -> int:
    async with db.read() as conn:
        cur = await conn.execute("SELECT COUNT(*) AS c FROM cartoons")
        row = await cur.fetchone()
        return row["c"] if row else 0


async def list_cartoons(limit: int = 50):
    async with db.read() as conn:
        cur = await conn.execute(
            "SELECT * FROM cartoons ORDER BY created_at DESC LIMIT ?", (limit,)
        )
        return await cur.fetchall()


# ---------------- EPISODES ----------------
async def add_episode(cartoon_id: int, episode_number: int, file_id: str, caption: Optional[str]) -> int:
    async with db.tx() as conn:
        cur = await conn.execute(
            """
            INSERT INTO episodes (cartoon_id, episode_number, file_id, caption)
            VALUES (?, ?, ?, ?)
            """,
            (cartoon_id, episode_number, file_id, caption),
        )
        return cur.lastrowid


async def list_episodes(cartoon_id: int):
    async with db.read() as conn:
        cur = await conn.execute(
            "SELECT * FROM episodes WHERE cartoon_id = ? ORDER BY episode_number",
            (cartoon_id,),
        )
        return await cur.fetchall()


async def get_episode(cartoon_id: int, episode_number: int):
    async with db.read() as conn:
        cur = await conn.execute(
            "SELECT * FROM episodes WHERE cartoon_id = ? AND episode_number = ?",
            (cartoon_id, episode_number),
        )
        return await cur.fetchone()


async def next_episode_number(cartoon_id: int) -> int:
    async with db.read() as conn:
        cur = await conn.execute(
            "SELECT COALESCE(MAX(episode_number), 0) + 1 AS n FROM episodes WHERE cartoon_id = ?",
            (cartoon_id,),
        )
        row = await cur.fetchone()
        return row["n"] if row else 1


# ---------------- SUBSCRIPTIONS ----------------
async def add_subscription(
    stype: str,
    title: str,
    link: str,
    chat_id: Optional[str],
    subscription_level: int = 1,
    target_count: Optional[int] = None,
) -> int:
    async with db.tx() as conn:
        cur = await conn.execute(
            """
            INSERT INTO subscriptions (type, title, link, chat_id, subscription_level, target_count, is_active)
            VALUES (?, ?, ?, ?, ?, ?, 1)
            """,
            (stype, title, link, chat_id, subscription_level, target_count),
        )
        return cur.lastrowid


async def list_subscriptions(only_active: bool = False, subscription_level: int | None = None):
    async with db.read() as conn:
        q = "SELECT * FROM subscriptions"
        clauses = []
        values = []
        if only_active:
            clauses.append("is_active = 1")
        if subscription_level is not None:
            clauses.append("subscription_level = ?")
            values.append(subscription_level)
        if clauses:
            q += " WHERE " + " AND ".join(clauses)
        q += " ORDER BY id"
        cur = await conn.execute(q, values)
        return await cur.fetchall()


async def get_subscription(sub_id: int):
    async with db.read() as conn:
        cur = await conn.execute("SELECT * FROM subscriptions WHERE id = ?", (sub_id,))
        return await cur.fetchone()


async def toggle_subscription(sub_id: int) -> None:
    async with db.tx() as conn:
        await conn.execute(
            "UPDATE subscriptions SET is_active = 1 - is_active WHERE id = ?",
            (sub_id,),
        )


async def delete_subscription(sub_id: int) -> None:
    async with db.tx() as conn:
        await conn.execute("DELETE FROM subscriptions WHERE id = ?", (sub_id,))


async def update_subscription_level(sub_id: int, level: int) -> None:
    async with db.tx() as conn:
        await conn.execute(
            "UPDATE subscriptions SET subscription_level = ? WHERE id = ?",
            (level, sub_id),
        )


async def update_subscription_target(sub_id: int, target_count: int | None) -> None:
    async with db.tx() as conn:
        await conn.execute(
            "UPDATE subscriptions SET target_count = ? WHERE id = ?",
            (target_count, sub_id),
        )


async def get_subscription_join_count(chat_id: str) -> int:
    async with db.read() as conn:
        cur = await conn.execute(
            "SELECT COUNT(*) as cnt FROM subscription_join_requests WHERE chat_id = ?",
            (chat_id,),
        )
        row = await cur.fetchone()
        return row["cnt"] if row else 0


async def check_and_deactivate_subscription_if_target_reached(sub_id: int) -> bool:
    """Returns True if subscription was deactivated."""
    async with db.read() as conn:
        cur = await conn.execute(
            "SELECT target_count, chat_id FROM subscriptions WHERE id = ? AND is_active = 1",
            (sub_id,),
        )
        row = await cur.fetchone()
        if not row or row["target_count"] is None:
            return False
        target = row["target_count"]
        chat_id = row["chat_id"]
        if not chat_id:
            return False
    current = await get_subscription_join_count(chat_id)
    if current >= target:
        async with db.tx() as conn:
            await conn.execute(
                "UPDATE subscriptions SET is_active = 0 WHERE id = ?",
                (sub_id,),
            )
        return True
    return False


async def add_subscription_join_request(chat_id: str, user_id: int) -> None:
    async with db.tx() as conn:
        await conn.execute(
            """
            INSERT INTO subscription_join_requests (chat_id, user_id)
            VALUES (?, ?)
            ON CONFLICT(chat_id, user_id) DO UPDATE SET created_at=CURRENT_TIMESTAMP
            """,
            (chat_id, user_id),
        )


async def has_subscription_join_request(chat_id: str, user_id: int) -> bool:
    async with db.read() as conn:
        cur = await conn.execute(
            "SELECT 1 FROM subscription_join_requests WHERE chat_id = ? AND user_id = ?",
            (chat_id, user_id),
        )
        return await cur.fetchone() is not None


# ---------------- MESSAGES (MUROJAATLAR) ----------------
async def add_message(user_id: int, text: str) -> int:
    async with db.tx() as conn:
        cur = await conn.execute(
            "INSERT INTO messages (user_id, text) VALUES (?, ?)", (user_id, text)
        )
        return cur.lastrowid


async def list_messages(unread_only: bool = True, limit: int = 20):
    async with db.read() as conn:
        q = "SELECT m.*, u.username, u.full_name FROM messages m LEFT JOIN users u ON u.id = m.user_id"
        if unread_only:
            q += " WHERE m.is_read = 0"
        q += " ORDER BY m.created_at DESC LIMIT ?"
        cur = await conn.execute(q, (limit,))
        return await cur.fetchall()


async def mark_message_read(msg_id: int) -> None:
    async with db.tx() as conn:
        await conn.execute("UPDATE messages SET is_read = 1 WHERE id = ?", (msg_id,))


async def count_unread_messages() -> int:
    async with db.read() as conn:
        cur = await conn.execute("SELECT COUNT(*) AS c FROM messages WHERE is_read = 0")
        row = await cur.fetchone()
        return row["c"] if row else 0


# ── Post Channels ──────────────────────────────────────────────────
async def add_post_channel(title: str, chat_id: str) -> int:
    async with db.tx() as conn:
        cur = await conn.execute(
            "INSERT INTO post_channels (title, chat_id) VALUES (?, ?)",
            (title, chat_id),
        )
        return cur.lastrowid


async def list_post_channels() -> list:
    async with db.read() as conn:
        cur = await conn.execute("SELECT * FROM post_channels ORDER BY id")
        return await cur.fetchall()


async def get_post_channel(channel_id: int):
    async with db.read() as conn:
        cur = await conn.execute("SELECT * FROM post_channels WHERE id = ?", (channel_id,))
        return await cur.fetchone()


async def delete_post_channel(channel_id: int) -> None:
    async with db.tx() as conn:
        await conn.execute("DELETE FROM post_channels WHERE id = ?", (channel_id,))
