import asyncio
import logging
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path

import aiosqlite

from config import config

logger = logging.getLogger(__name__)


_SCHEMA_VERSION = 3  # Bump when adding migrations that recreate tables


class Database:
    """Two long-lived SQLite connections: one writer + one reader.

    WAL mode allows concurrent reads while writes run on the writer connection.
    Separating locks (`_write_lock` vs `_read_lock`) lets SELECT-heavy traffic
    overlap with INSERT/UPDATE paths instead of queueing behind every commit.

    Writes remain serialized on a single connection (SQLite rule).
    """

    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._write_conn: aiosqlite.Connection | None = None
        self._read_conn: aiosqlite.Connection | None = None
        self._write_lock = asyncio.Lock()
        self._read_lock = asyncio.Lock()

    async def init(self) -> None:
        self._write_conn = await aiosqlite.connect(self.path, timeout=30)
        self._write_conn.row_factory = aiosqlite.Row
        # WAL → concurrent reads; NORMAL sync → safe + fast on crash-only (not power loss)
        await self._write_conn.execute("PRAGMA journal_mode = WAL")
        await self._write_conn.execute("PRAGMA synchronous = NORMAL")
        await self._write_conn.execute("PRAGMA foreign_keys = ON")
        await self._write_conn.execute("PRAGMA busy_timeout = 15000")
        await self._write_conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                is_blocked INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS admins (
                id INTEGER PRIMARY KEY,
                username TEXT,
                full_name TEXT,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS cartoons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT UNIQUE NOT NULL,
                title TEXT NOT NULL,
                description TEXT,
                is_serial INTEGER DEFAULT 0,
                file_id TEXT,
                caption TEXT,
                views INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_cartoons_code ON cartoons(code);

            CREATE TABLE IF NOT EXISTS episodes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cartoon_id INTEGER NOT NULL,
                episode_number INTEGER NOT NULL,
                file_id TEXT NOT NULL,
                caption TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (cartoon_id) REFERENCES cartoons(id) ON DELETE CASCADE,
                UNIQUE(cartoon_id, episode_number)
            );
            CREATE INDEX IF NOT EXISTS idx_episodes_cartoon ON episodes(cartoon_id);

            CREATE TABLE IF NOT EXISTS subscriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT NOT NULL CHECK (type IN ('channel', 'group', 'instagram', 'bot', 'url')),
                title TEXT NOT NULL,
                link TEXT NOT NULL,
                chat_id TEXT,
                subscription_level INTEGER DEFAULT 1 CHECK (subscription_level IN (1, 2)),
                target_count INTEGER DEFAULT NULL,
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_subs_active ON subscriptions(is_active);

            CREATE TABLE IF NOT EXISTS subscription_join_requests (
                chat_id TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (chat_id, user_id)
            );
            CREATE INDEX IF NOT EXISTS idx_join_requests_user ON subscription_join_requests(user_id);

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                text TEXT NOT NULL,
                is_read INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_messages_unread ON messages(is_read);

            CREATE TABLE IF NOT EXISTS post_channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                chat_id TEXT NOT NULL UNIQUE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            """
        )
        await self._migrate_schema()
        await self._write_conn.commit()

        self._read_conn = await aiosqlite.connect(self.path, timeout=30)
        self._read_conn.row_factory = aiosqlite.Row
        await self._read_conn.execute("PRAGMA journal_mode = WAL")
        await self._read_conn.execute("PRAGMA busy_timeout = 15000")
        try:
            await self._read_conn.execute("PRAGMA query_only = ON")
        except Exception:
            logger.warning("PRAGMA query_only not supported; read connection could theoretically mutate SQL")

        logger.info("Database initialized at %s (WAL, read/write split)", self.path)

    async def _migrate_schema(self) -> None:
        if self._write_conn is None:
            raise RuntimeError("Database not initialized")

        cur = await self._write_conn.execute("PRAGMA user_version")
        current_version = (await cur.fetchone())[0]

        # ── Column-level migrations (idempotent, always safe to run) ──
        user_cols = await self._table_columns("users")
        if user_cols and "is_blocked" not in user_cols:
            await self._write_conn.execute(
                "ALTER TABLE users ADD COLUMN is_blocked INTEGER DEFAULT 0"
            )
            user_cols = await self._table_columns("users")
        if "code_search_count" not in user_cols:
            await self._write_conn.execute(
                "ALTER TABLE users ADD COLUMN code_search_count INTEGER DEFAULT 0"
            )

        sub_cols = await self._table_columns("subscriptions")
        if sub_cols and "subscription_level" not in sub_cols:
            await self._write_conn.execute(
                "ALTER TABLE subscriptions ADD COLUMN subscription_level INTEGER DEFAULT 1"
            )
            sub_cols = await self._table_columns("subscriptions")
        if sub_cols and "subscription_level" in sub_cols:
            await self._write_conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_subs_level ON subscriptions(subscription_level)"
            )
        if sub_cols and "target_count" not in sub_cols:
            await self._write_conn.execute(
                "ALTER TABLE subscriptions ADD COLUMN target_count INTEGER DEFAULT NULL"
            )

        # ── Table-recreate migration (expensive — run ONCE) ──
        if current_version < _SCHEMA_VERSION:
            logger.info("Migrating schema from v%s to v%s …", current_version, _SCHEMA_VERSION)
            await self._write_conn.executescript(
                """
                DROP TABLE IF EXISTS _subs_new;
                CREATE TABLE _subs_new (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    type TEXT NOT NULL CHECK (type IN ('channel', 'group', 'instagram', 'bot', 'url')),
                    title TEXT NOT NULL,
                    link TEXT NOT NULL,
                    chat_id TEXT,
                    subscription_level INTEGER DEFAULT 1 CHECK (subscription_level IN (1, 2)),
                    target_count INTEGER DEFAULT NULL,
                    is_active INTEGER DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                INSERT OR IGNORE INTO _subs_new
                    SELECT id, type, title, link, chat_id, subscription_level, target_count, is_active, created_at
                    FROM subscriptions;
                DROP TABLE subscriptions;
                ALTER TABLE _subs_new RENAME TO subscriptions;
                CREATE INDEX IF NOT EXISTS idx_subs_active ON subscriptions(is_active);
                CREATE INDEX IF NOT EXISTS idx_subs_level ON subscriptions(subscription_level);
                """
            )
            await self._write_conn.execute(f"PRAGMA user_version = {_SCHEMA_VERSION}")
            await self._write_conn.commit()

        # ── Index migrations (idempotent) ──
        if user_cols and "is_blocked" in user_cols:
            try:
                await self._write_conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_users_unblocked_id ON users(id) WHERE is_blocked = 0"
                )
            except sqlite3.OperationalError as e:
                logger.warning(
                    "Partial index idx_users_unblocked_id skipped (%s); using fallback index",
                    e,
                )
                await self._write_conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_users_blocked_id ON users(is_blocked, id)"
                )

    async def _table_columns(self, table: str) -> set[str]:
        if self._write_conn is None:
            raise RuntimeError("Database not initialized")
        cur = await self._write_conn.execute(f"PRAGMA table_info({table})")
        rows = await cur.fetchall()
        return {row["name"] for row in rows}

    async def close(self) -> None:
        if self._read_conn is not None:
            await self._read_conn.close()
            self._read_conn = None
        if self._write_conn is not None:
            await self._write_conn.close()
            self._write_conn = None

    @asynccontextmanager
    async def read(self):
        """Single SELECT statements — overlaps with writes under WAL."""
        if self._read_conn is None:
            raise RuntimeError("Database not initialized — call init() first")
        async with self._read_lock:
            yield self._read_conn

    @asynccontextmanager
    async def tx(self):
        """Writes and multi-step atomic operations."""
        if self._write_conn is None:
            raise RuntimeError("Database not initialized — call init() first")
        async with self._write_lock:
            try:
                yield self._write_conn
                await self._write_conn.commit()
            except Exception:
                await self._write_conn.rollback()
                raise


db = Database(config.DATABASE_PATH)
