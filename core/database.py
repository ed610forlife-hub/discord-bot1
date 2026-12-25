from __future__ import annotations

import aiosqlite


class Database:
    def __init__(self, path: str = "bot.db") -> None:
        self.path = path
        self.connection: aiosqlite.Connection | None = None

    async def connect(self) -> None:
        self.connection = await aiosqlite.connect(self.path)
        self.connection.row_factory = aiosqlite.Row
        await self.connection.execute("PRAGMA journal_mode=WAL")
        await self.connection.execute("PRAGMA foreign_keys=ON")
        await self.connection.executescript("""
            CREATE TABLE IF NOT EXISTS permission_roles (
                guild_id INTEGER NOT NULL,
                level INTEGER NOT NULL CHECK(level BETWEEN 1 AND 9),
                role_id INTEGER NOT NULL,
                PRIMARY KEY (guild_id, level)
            );
            CREATE TABLE IF NOT EXISTS guild_settings (
                guild_id INTEGER PRIMARY KEY,
                prefix TEXT NOT NULL DEFAULT '&',
                modlog_channel_id INTEGER,
                anti_spam_enabled INTEGER NOT NULL DEFAULT 0,
                anti_spam_limit INTEGER NOT NULL DEFAULT 6,
                anti_spam_window INTEGER NOT NULL DEFAULT 8
            );
            CREATE TABLE IF NOT EXISTS trusted_users (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                added_by INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (guild_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS bot_blacklist (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                added_by INTEGER NOT NULL,
                reason TEXT NOT NULL DEFAULT 'Aucun motif fourni',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (guild_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS welcome_settings (
                guild_id INTEGER PRIMARY KEY,
                channel_id INTEGER,
                message TEXT NOT NULL DEFAULT 'Bienvenue {member} sur {server} !'
            );
            CREATE TABLE IF NOT EXISTS ticket_settings (
                guild_id INTEGER PRIMARY KEY,
                category_id INTEGER,
                support_role_id INTEGER,
                counter INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS protection_settings (
                guild_id INTEGER PRIMARY KEY,
                anti_raid_enabled INTEGER NOT NULL DEFAULT 0,
                raid_limit INTEGER NOT NULL DEFAULT 8,
                raid_window INTEGER NOT NULL DEFAULT 20
            );
            CREATE TABLE IF NOT EXISTS infractions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                moderator_id INTEGER NOT NULL,
                kind TEXT NOT NULL,
                reason TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                active INTEGER NOT NULL DEFAULT 1
            );
        """)
        await self.connection.commit()

    async def close(self) -> None:
        if self.connection is not None:
            await self.connection.close()
            self.connection = None

    async def set_role_level(self, guild_id: int, level: int, role_id: int) -> None:
        assert self.connection is not None
        await self.connection.execute(
            "INSERT INTO permission_roles(guild_id, level, role_id) VALUES (?, ?, ?) "
            "ON CONFLICT(guild_id, level) DO UPDATE SET role_id=excluded.role_id",
            (guild_id, level, role_id),
        )
        await self.connection.commit()

    async def get_role_levels(self, guild_id: int) -> dict[int, int]:
        assert self.connection is not None
        async with self.connection.execute(
            "SELECT level, role_id FROM permission_roles WHERE guild_id = ?", (guild_id,)
        ) as cursor:
            rows = await cursor.fetchall()
        return {int(row["level"]): int(row["role_id"]) for row in rows}

    async def set_modlog(self, guild_id: int, channel_id: int | None) -> None:
        assert self.connection is not None
        await self.connection.execute(
            "INSERT INTO guild_settings(guild_id, modlog_channel_id) VALUES (?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET modlog_channel_id=excluded.modlog_channel_id",
            (guild_id, channel_id),
        )
        await self.connection.commit()

    async def set_prefix(self, guild_id: int, prefix: str) -> None:
        assert self.connection is not None
        await self.connection.execute(
            "INSERT INTO guild_settings(guild_id, prefix) VALUES (?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET prefix=excluded.prefix",
            (guild_id, prefix),
        )
        await self.connection.commit()

    async def get_settings(self, guild_id: int) -> dict:
        assert self.connection is not None
        async with self.connection.execute(
            "SELECT * FROM guild_settings WHERE guild_id = ?", (guild_id,)
        ) as cursor:
            row = await cursor.fetchone()
        return dict(row) if row else {"guild_id": guild_id, "prefix": "&", "modlog_channel_id": None,
                                      "anti_spam_enabled": 0, "anti_spam_limit": 6, "anti_spam_window": 8}

    async def is_trusted(self, guild_id: int, user_id: int) -> bool:
        assert self.connection is not None
        async with self.connection.execute(
            "SELECT 1 FROM trusted_users WHERE guild_id=? AND user_id=?", (guild_id, user_id)
        ) as cursor:
            return await cursor.fetchone() is not None

    async def trust_user(self, guild_id: int, user_id: int, added_by: int) -> None:
        assert self.connection is not None
        await self.connection.execute(
            "INSERT OR REPLACE INTO trusted_users(guild_id,user_id,added_by) VALUES (?,?,?)",
            (guild_id, user_id, added_by),
        )
        await self.connection.commit()

    async def untrust_user(self, guild_id: int, user_id: int) -> bool:
        assert self.connection is not None
        cur = await self.connection.execute(
            "DELETE FROM trusted_users WHERE guild_id=? AND user_id=?", (guild_id, user_id)
        )
        await self.connection.commit()
        return cur.rowcount > 0

    async def list_trusted(self, guild_id: int) -> list[int]:
        assert self.connection is not None
        async with self.connection.execute(
            "SELECT user_id FROM trusted_users WHERE guild_id=? ORDER BY created_at", (guild_id,)
        ) as cur:
            rows = await cur.fetchall()
        return [int(r["user_id"]) for r in rows]

    async def blacklist_user(self, guild_id: int, user_id: int, added_by: int, reason: str) -> None:
        assert self.connection is not None
        await self.connection.execute(
            "INSERT OR REPLACE INTO bot_blacklist(guild_id,user_id,added_by,reason) VALUES (?,?,?,?)",
            (guild_id, user_id, added_by, reason),
        )
        await self.connection.commit()

    async def unblacklist_user(self, guild_id: int, user_id: int) -> bool:
        assert self.connection is not None
        cur = await self.connection.execute(
            "DELETE FROM bot_blacklist WHERE guild_id=? AND user_id=?", (guild_id, user_id)
        )
        await self.connection.commit()
        return cur.rowcount > 0

    async def is_blacklisted(self, guild_id: int, user_id: int) -> bool:
        assert self.connection is not None
        async with self.connection.execute(
            "SELECT 1 FROM bot_blacklist WHERE guild_id=? AND user_id=?", (guild_id, user_id)
        ) as cur:
            return await cur.fetchone() is not None

    async def get_protection_settings(self, guild_id: int) -> dict:
        assert self.connection is not None
        async with self.connection.execute(
            "SELECT * FROM protection_settings WHERE guild_id=?", (guild_id,)
        ) as cur:
            row = await cur.fetchone()
        return dict(row) if row else {
            "guild_id": guild_id, "anti_raid_enabled": 0, "raid_limit": 8, "raid_window": 20
        }

    async def set_antiraid(self, guild_id: int, enabled: bool) -> None:
        assert self.connection is not None
        await self.connection.execute(
            "INSERT INTO protection_settings(guild_id, anti_raid_enabled) VALUES (?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET anti_raid_enabled=excluded.anti_raid_enabled",
            (guild_id, int(enabled)),
        )
        await self.connection.commit()

    async def set_welcome(self, guild_id: int, channel_id: int | None, message: str | None = None) -> None:
        assert self.connection is not None
        await self.connection.execute(
            "INSERT INTO welcome_settings(guild_id, channel_id, message) VALUES (?, ?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET channel_id=excluded.channel_id, message=excluded.message",
            (guild_id, channel_id, message or "Bienvenue {member} sur {server} !"),
        )
        await self.connection.commit()

    async def get_welcome(self, guild_id: int) -> dict | None:
        assert self.connection is not None
        async with self.connection.execute("SELECT * FROM welcome_settings WHERE guild_id=?", (guild_id,)) as cur:
            row = await cur.fetchone()
        return dict(row) if row else None

    async def set_ticket_config(self, guild_id: int, category_id: int | None = None,
                                support_role_id: int | None = None) -> None:
        assert self.connection is not None
        await self.connection.execute(
            "INSERT INTO ticket_settings(guild_id, category_id, support_role_id) VALUES (?, ?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET category_id=COALESCE(excluded.category_id, ticket_settings.category_id), "
            "support_role_id=COALESCE(excluded.support_role_id, ticket_settings.support_role_id)",
            (guild_id, category_id, support_role_id),
        )
        await self.connection.commit()

    async def get_ticket_config(self, guild_id: int) -> dict:
        assert self.connection is not None
        async with self.connection.execute("SELECT * FROM ticket_settings WHERE guild_id=?", (guild_id,)) as cur:
            row = await cur.fetchone()
        return dict(row) if row else {"guild_id": guild_id, "category_id": None, "support_role_id": None, "counter": 0}

    async def next_ticket_number(self, guild_id: int) -> int:
        assert self.connection is not None
        await self.connection.execute(
            "INSERT INTO ticket_settings(guild_id, counter) VALUES (?, 1) "
            "ON CONFLICT(guild_id) DO UPDATE SET counter=counter+1", (guild_id,)
        )
        await self.connection.commit()
        cfg = await self.get_ticket_config(guild_id)
        return int(cfg["counter"])

    async def add_infraction(self, guild_id: int, user_id: int, moderator_id: int,
                             kind: str, reason: str) -> int:
        assert self.connection is not None
        cursor = await self.connection.execute(
            "INSERT INTO infractions(guild_id, user_id, moderator_id, kind, reason) VALUES (?, ?, ?, ?, ?)",
            (guild_id, user_id, moderator_id, kind, reason),
        )
        await self.connection.commit()
        return int(cursor.lastrowid)

    async def get_infractions(self, guild_id: int, user_id: int, limit: int = 20) -> list[dict]:
        assert self.connection is not None
        async with self.connection.execute(
            "SELECT * FROM infractions WHERE guild_id = ? AND user_id = ? ORDER BY id DESC LIMIT ?",
            (guild_id, user_id, limit),
        ) as cursor:
            rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def clear_infractions(self, guild_id: int, user_id: int) -> int:
        assert self.connection is not None
        cursor = await self.connection.execute(
            "UPDATE infractions SET active = 0 WHERE guild_id = ? AND user_id = ? AND active = 1",
            (guild_id, user_id),
        )
        await self.connection.commit()
        return cursor.rowcount
