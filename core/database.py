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
            CREATE TABLE IF NOT EXISTS permission_role_bindings (
                guild_id INTEGER NOT NULL,
                level INTEGER NOT NULL CHECK(level BETWEEN 1 AND 9),
                role_id INTEGER NOT NULL,
                PRIMARY KEY (guild_id, level, role_id)
            );
            CREATE TABLE IF NOT EXISTS permission_grants (
                guild_id INTEGER NOT NULL, subject_type TEXT NOT NULL,
                subject_id INTEGER NOT NULL, permission TEXT NOT NULL,
                channel_id INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (guild_id, subject_type, subject_id, permission, channel_id)
            );
            CREATE TABLE IF NOT EXISTS permission_command_overrides (
                command_name TEXT PRIMARY KEY, permission TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS public_command_settings (
                guild_id INTEGER PRIMARY KEY, enabled INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS public_channel_overrides (
                guild_id INTEGER NOT NULL, channel_id INTEGER NOT NULL,
                mode TEXT NOT NULL CHECK(mode IN ('allow','deny')),
                PRIMARY KEY (guild_id, channel_id)
            );
            CREATE TABLE IF NOT EXISTS guild_settings (
                guild_id INTEGER PRIMARY KEY,
                prefix TEXT NOT NULL DEFAULT '&',
                modlog_channel_id INTEGER,
                anti_spam_enabled INTEGER NOT NULL DEFAULT 0,
                anti_spam_limit INTEGER NOT NULL DEFAULT 6,
                anti_spam_window INTEGER NOT NULL DEFAULT 8
            );

            CREATE TABLE IF NOT EXISTS support_settings (
                guild_id INTEGER PRIMARY KEY,
                status_role_id INTEGER,
                tag_role_id INTEGER,
                accept_invites INTEGER NOT NULL DEFAULT 0,
                exact_status INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS support_phrases (
                guild_id INTEGER NOT NULL,
                phrase TEXT NOT NULL,
                PRIMARY KEY (guild_id, phrase)
            );
            CREATE TABLE IF NOT EXISTS support_forbidden_roles (
                guild_id INTEGER NOT NULL,
                role_id INTEGER NOT NULL,
                PRIMARY KEY (guild_id, role_id)
            );
            CREATE TABLE IF NOT EXISTS locked_nicknames (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                nickname TEXT NOT NULL,
                PRIMARY KEY (guild_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS trusted_users (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                added_by INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (guild_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS automod_settings (guild_id INTEGER NOT NULL, setting TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY (guild_id, setting));
            CREATE TABLE IF NOT EXISTS automod_words (guild_id INTEGER NOT NULL, word TEXT NOT NULL, PRIMARY KEY (guild_id, word));
            CREATE TABLE IF NOT EXISTS automod_channel_overrides (guild_id INTEGER NOT NULL, channel_id INTEGER NOT NULL, protection TEXT NOT NULL, mode TEXT NOT NULL CHECK(mode IN ('allow','deny')), PRIMARY KEY (guild_id, channel_id, protection));
            CREATE TABLE IF NOT EXISTS automod_strikes (id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER NOT NULL, user_id INTEGER NOT NULL, trigger TEXT NOT NULL, strikes INTEGER NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS automod_punishments (id INTEGER PRIMARY KEY AUTOINCREMENT, guild_id INTEGER NOT NULL, threshold INTEGER NOT NULL, window_seconds INTEGER NOT NULL, action TEXT NOT NULL, duration_seconds INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS bot_blacklist (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                added_by INTEGER NOT NULL,
                reason TEXT NOT NULL DEFAULT 'Aucun motif fourni',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (guild_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS global_bot_blacklist (
                user_id INTEGER PRIMARY KEY,
                added_by INTEGER NOT NULL,
                reason TEXT NOT NULL DEFAULT 'Aucun motif fourni',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS welcome_settings (
                guild_id INTEGER PRIMARY KEY,
                channel_id INTEGER,
                message TEXT NOT NULL DEFAULT 'Bienvenue {member} sur {server} !',
                member_role_id INTEGER,
                dm_enabled INTEGER NOT NULL DEFAULT 0,
                dm_message TEXT NOT NULL DEFAULT 'Bienvenue sur {ServerName}, {MemberName} !',
                delete_after INTEGER NOT NULL DEFAULT 0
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
            CREATE TABLE IF NOT EXISTS log_channels (
                guild_id INTEGER NOT NULL,
                log_type TEXT NOT NULL,
                channel_id INTEGER,
                PRIMARY KEY (guild_id, log_type)
            );
            CREATE TABLE IF NOT EXISTS log_exclusions (
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                log_type TEXT NOT NULL,
                PRIMARY KEY (guild_id, channel_id, log_type)
            );
            CREATE TABLE IF NOT EXISTS modlog_events (
                guild_id INTEGER NOT NULL,
                event_key TEXT NOT NULL,
                enabled INTEGER NOT NULL DEFAULT 1,
                PRIMARY KEY (guild_id, event_key)
            );
            CREATE TABLE IF NOT EXISTS role_menus (
                message_id INTEGER PRIMARY KEY,
                guild_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                config_json TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1,
                created_by INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS guild_backups (
                guild_id INTEGER PRIMARY KEY,
                backup_json TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
        """)
        # Migration sans perte des anciennes configurations de bienvenue.
        async with self.connection.execute("PRAGMA table_info(welcome_settings)") as cur:
            welcome_columns = {row["name"] for row in await cur.fetchall()}
        migrations = {
            "member_role_id": "ALTER TABLE welcome_settings ADD COLUMN member_role_id INTEGER",
            "dm_enabled": "ALTER TABLE welcome_settings ADD COLUMN dm_enabled INTEGER NOT NULL DEFAULT 0",
            "dm_message": "ALTER TABLE welcome_settings ADD COLUMN dm_message TEXT NOT NULL DEFAULT 'Bienvenue sur {ServerName}, {MemberName} !'",
            "delete_after": "ALTER TABLE welcome_settings ADD COLUMN delete_after INTEGER NOT NULL DEFAULT 0",
            "ghostping_count": "ALTER TABLE welcome_settings ADD COLUMN ghostping_count INTEGER NOT NULL DEFAULT 0",
            "ghostping_channel_ids": "ALTER TABLE welcome_settings ADD COLUMN ghostping_channel_ids TEXT NOT NULL DEFAULT '[]'",
        }
        for column, statement in migrations.items():
            if column not in welcome_columns:
                await self.connection.execute(statement)
        # Migration : conserve les rôles déjà configurés et autorise plusieurs rôles par niveau.
        await self.connection.execute(
            "INSERT OR IGNORE INTO permission_role_bindings(guild_id, level, role_id) "
            "SELECT guild_id, level, role_id FROM permission_roles"
        )
        # Les Owners sont globaux : les anciens Owners de chaque serveur
        # sont conservés et reçoivent le rang Owner sur tous les serveurs.
        await self.connection.execute(
            "INSERT OR IGNORE INTO trusted_users(guild_id,user_id,added_by) "
            "SELECT 0,user_id,MIN(added_by) FROM trusted_users GROUP BY user_id"
        )
        await self.connection.commit()

    async def set_locked_nickname(self, guild_id: int, user_id: int, nickname: str) -> None:
        assert self.connection is not None
        await self.connection.execute(
            "INSERT INTO locked_nicknames(guild_id, user_id, nickname) VALUES (?, ?, ?) "
            "ON CONFLICT(guild_id, user_id) DO UPDATE SET nickname=excluded.nickname",
            (guild_id, user_id, nickname),
        )
        await self.connection.commit()

    async def get_locked_nickname(self, guild_id: int, user_id: int) -> str | None:
        assert self.connection is not None
        async with self.connection.execute(
            "SELECT nickname FROM locked_nicknames WHERE guild_id=? AND user_id=?",
            (guild_id, user_id),
        ) as cur:
            row = await cur.fetchone()
        return str(row["nickname"]) if row else None

    async def remove_locked_nickname(self, guild_id: int, user_id: int) -> bool:
        assert self.connection is not None
        cur = await self.connection.execute(
            "DELETE FROM locked_nicknames WHERE guild_id=? AND user_id=?",
            (guild_id, user_id),
        )
        await self.connection.commit()
        return cur.rowcount > 0

    async def list_locked_nicknames(self, guild_id: int) -> list[tuple[int, str]]:
        assert self.connection is not None
        async with self.connection.execute(
            "SELECT user_id, nickname FROM locked_nicknames WHERE guild_id=? ORDER BY nickname COLLATE NOCASE",
            (guild_id,),
        ) as cur:
            rows = await cur.fetchall()
        return [(int(row["user_id"]), str(row["nickname"])) for row in rows]

    async def close(self) -> None:
        if self.connection is not None:
            await self.connection.close()
            self.connection = None

    async def set_role_level(self, guild_id: int, level: int, role_id: int) -> None:
        assert self.connection is not None
        await self.connection.execute(
            "INSERT OR IGNORE INTO permission_role_bindings(guild_id, level, role_id) VALUES (?, ?, ?)",
            (guild_id, level, role_id),
        )
        # Maintient la table historique pour compatibilité avec les anciennes versions.
        await self.connection.execute(
            "INSERT INTO permission_roles(guild_id, level, role_id) VALUES (?, ?, ?) "
            "ON CONFLICT(guild_id, level) DO UPDATE SET role_id=excluded.role_id",
            (guild_id, level, role_id),
        )
        await self.connection.commit()

    async def get_role_levels(self, guild_id: int) -> dict[int, int]:
        assert self.connection is not None
        async with self.connection.execute(
            "SELECT level, role_id FROM permission_role_bindings WHERE guild_id = ? ORDER BY level, role_id",
            (guild_id,)
        ) as cursor:
            rows = await cursor.fetchall()
        return {level: [int(row["role_id"]) for row in rows if int(row["level"]) == level]
                for level in range(1, 10)}

    async def set_modlog(self, guild_id: int, channel_id: int | None) -> None:
        assert self.connection is not None
        await self.connection.execute(
            "INSERT INTO guild_settings(guild_id, modlog_channel_id) VALUES (?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET modlog_channel_id=excluded.modlog_channel_id",
            (guild_id, channel_id),
        )
        await self.connection.commit()

    async def set_log_channel(self, guild_id: int, log_type: str, channel_id: int | None) -> None:
        assert self.connection is not None
        await self.connection.execute(
            "INSERT INTO log_channels(guild_id, log_type, channel_id) VALUES (?, ?, ?) "
            "ON CONFLICT(guild_id, log_type) DO UPDATE SET channel_id=excluded.channel_id",
            (guild_id, log_type, channel_id),
        )
        if log_type == "mod":
            await self.connection.execute(
                "INSERT INTO guild_settings(guild_id, modlog_channel_id) VALUES (?, ?) "
                "ON CONFLICT(guild_id) DO UPDATE SET modlog_channel_id=excluded.modlog_channel_id",
                (guild_id, channel_id),
            )
        await self.connection.commit()

    async def get_log_channels(self, guild_id: int) -> dict[str, int]:
        assert self.connection is not None
        async with self.connection.execute(
            "SELECT log_type, channel_id FROM log_channels WHERE guild_id=? AND channel_id IS NOT NULL",
            (guild_id,),
        ) as cur:
            rows = await cur.fetchall()
        result = {str(r["log_type"]): int(r["channel_id"]) for r in rows}
        settings = await self.get_settings(guild_id)
        if settings.get("modlog_channel_id") and "mod" not in result:
            result["mod"] = int(settings["modlog_channel_id"])
        return result

    async def set_log_exclusion(self, guild_id: int, channel_id: int, log_type: str, excluded: bool) -> None:
        assert self.connection is not None
        if excluded:
            await self.connection.execute(
                "INSERT OR IGNORE INTO log_exclusions(guild_id, channel_id, log_type) VALUES (?, ?, ?)",
                (guild_id, channel_id, log_type),
            )
        else:
            await self.connection.execute(
                "DELETE FROM log_exclusions WHERE guild_id=? AND channel_id=? AND log_type=?",
                (guild_id, channel_id, log_type),
            )
        await self.connection.commit()

    async def is_log_excluded(self, guild_id: int, channel_id: int, log_type: str) -> bool:
        assert self.connection is not None
        async with self.connection.execute(
            "SELECT 1 FROM log_exclusions WHERE guild_id=? AND channel_id=? AND log_type=?",
            (guild_id, channel_id, log_type),
        ) as cur:
            return await cur.fetchone() is not None

    async def get_modlog_events(self, guild_id: int) -> dict[str, bool]:
        assert self.connection is not None
        async with self.connection.execute(
            "SELECT event_key, enabled FROM modlog_events WHERE guild_id=?", (guild_id,)
        ) as cur:
            rows = await cur.fetchall()
        defaults = {"sanctions": True, "antiraid": True, "antinuke": True, "voice_disconnect": True}
        defaults.update({str(r["event_key"]): bool(r["enabled"]) for r in rows})
        return defaults

    async def set_modlog_events(self, guild_id: int, values: dict[str, bool]) -> None:
        assert self.connection is not None
        for key, enabled in values.items():
            await self.connection.execute(
                "INSERT INTO modlog_events(guild_id, event_key, enabled) VALUES (?, ?, ?) "
                "ON CONFLICT(guild_id, event_key) DO UPDATE SET enabled=excluded.enabled",
                (guild_id, key, int(enabled)),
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
        """Vérifie le rang Owner global, indépendamment du serveur."""
        assert self.connection is not None
        async with self.connection.execute(
            "SELECT 1 FROM trusted_users WHERE user_id=? LIMIT 1", (user_id,)
        ) as cur:
            return await cur.fetchone() is not None

    async def trust_user(self, guild_id: int, user_id: int, added_by: int) -> None:
        """Accorde le rang Owner globalement, sur tous les serveurs du bot."""
        assert self.connection is not None
        await self.connection.execute(
            "INSERT OR REPLACE INTO trusted_users(guild_id,user_id,added_by) VALUES (0,?,?)",
            (user_id, added_by),
        )
        await self.connection.commit()

    async def untrust_user(self, guild_id: int, user_id: int) -> bool:
        """Retire le rang Owner globalement."""
        assert self.connection is not None
        cur = await self.connection.execute(
            "DELETE FROM trusted_users WHERE user_id=?", (user_id,)
        )
        await self.connection.commit()
        return cur.rowcount > 0

    async def list_trusted(self, guild_id: int) -> list[int]:
        """Retourne la liste globale des Owners du bot."""
        assert self.connection is not None
        async with self.connection.execute(
            "SELECT DISTINCT user_id FROM trusted_users ORDER BY user_id"
        ) as cur:
            rows = await cur.fetchall()
        return [int(row["user_id"]) for row in rows]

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
        cfg = await self.get_welcome(guild_id) or {}
        await self.set_welcome_config(
            guild_id, channel_id, message or cfg.get("message"),
            cfg.get("member_role_id"), bool(cfg.get("dm_enabled", 0)),
            cfg.get("dm_message"), int(cfg.get("delete_after") or 0), int(cfg.get("ghostping_count") or 0), str(cfg.get("ghostping_channel_ids") or "[]")
        )

    async def set_welcome_config(self, guild_id: int, channel_id: int | None, message: str | None,
                                 member_role_id: int | None, dm_enabled: bool,
                                 dm_message: str | None, delete_after: int, ghostping_count: int = 0, ghostping_channel_ids: str = "[]") -> None:
        assert self.connection is not None
        await self.connection.execute(
            "INSERT INTO welcome_settings(guild_id, channel_id, message, member_role_id, dm_enabled, dm_message, delete_after, ghostping_count, ghostping_channel_ids) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(guild_id) DO UPDATE SET "
            "channel_id=excluded.channel_id, message=excluded.message, member_role_id=excluded.member_role_id, "
            "dm_enabled=excluded.dm_enabled, dm_message=excluded.dm_message, delete_after=excluded.delete_after, "
            "ghostping_count=excluded.ghostping_count, ghostping_channel_ids=excluded.ghostping_channel_ids",
            (guild_id, channel_id, message or "Bienvenue {MemberMention} sur {ServerName} !",
             member_role_id, int(dm_enabled), dm_message or "Bienvenue sur {ServerName}, {MemberName} !",
             max(0, min(int(delete_after), 86400)), max(0, min(int(ghostping_count), 5)), ghostping_channel_ids or "[]"),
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
