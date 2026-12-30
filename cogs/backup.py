from __future__ import annotations

import json
import discord
from discord.ext import commands

from core.permissions import permission_level
from core.ui import V2Panel


class Backup(commands.Cog):
    """Sauvegarde JSON et restauration non destructive des éléments manquants."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    def _build_backup(self, guild: discord.Guild) -> dict:
        return {
            "format": 1,
            "guild_id": guild.id,
            "guild_name": guild.name,
            "roles": [
                {"name": r.name, "permissions": r.permissions.value, "colour": r.colour.value,
                 "hoist": r.hoist, "mentionable": r.mentionable, "position": r.position}
                for r in guild.roles if r != guild.default_role and not r.managed
            ],
            "categories": [{"name": c.name, "position": c.position} for c in guild.categories],
            "text_channels": [
                {"name": c.name, "topic": c.topic, "nsfw": c.nsfw,
                 "slowmode": c.slowmode_delay, "category": c.category.name if c.category else None,
                 "position": c.position}
                for c in guild.text_channels
            ],
            "voice_channels": [
                {"name": c.name, "bitrate": c.bitrate, "user_limit": c.user_limit,
                 "category": c.category.name if c.category else None, "position": c.position}
                for c in guild.voice_channels
            ],
        }

    async def _restore_data(self, ctx: commands.Context, data: dict):
        guild = ctx.guild
        created_roles = created_channels = 0
        role_names = {r.name for r in guild.roles}
        for item in data["roles"]:
            name = str(item.get("name", ""))[:100]
            if not name or name in role_names:
                continue
            try:
                safe_permissions = discord.Permissions(int(item.get("permissions", 0)))
                for flag in ("administrator", "manage_guild", "manage_roles", "manage_channels",
                             "manage_webhooks", "ban_members", "kick_members"):
                    setattr(safe_permissions, flag, False)
                await guild.create_role(name=name, permissions=safe_permissions,
                    colour=discord.Colour(int(item.get("colour", 0))), hoist=bool(item.get("hoist", False)),
                    mentionable=bool(item.get("mentionable", False)), reason=f"Restauration par {ctx.author}")
                role_names.add(name)
                created_roles += 1
            except discord.HTTPException:
                continue

        categories = {c.name: c for c in guild.categories}
        for item in data.get("categories", []):
            name = str(item.get("name", ""))[:100]
            if name and name not in categories:
                try:
                    categories[name] = await guild.create_category(name, reason=f"Restauration par {ctx.author}")
                    created_channels += 1
                except discord.HTTPException:
                    pass

        existing_text = {c.name for c in guild.text_channels}
        for item in data.get("text_channels", []):
            name = str(item.get("name", ""))[:100]
            if not name or name in existing_text:
                continue
            category = categories.get(item.get("category"))
            try:
                await guild.create_text_channel(name, category=category, topic=item.get("topic"),
                    nsfw=bool(item.get("nsfw", False)),
                    slowmode_delay=max(0, min(21600, int(item.get("slowmode", 0)))),
                    reason=f"Restauration par {ctx.author}")
                existing_text.add(name)
                created_channels += 1
            except discord.HTTPException:
                pass

        existing_voice = {c.name for c in guild.voice_channels}
        for item in data.get("voice_channels", []):
            name = str(item.get("name", ""))[:100]
            if not name or name in existing_voice:
                continue
            category = categories.get(item.get("category"))
            try:
                await guild.create_voice_channel(name, category=category,
                    bitrate=max(8000, min(guild.bitrate_limit, int(item.get("bitrate", 64000)))),
                    user_limit=max(0, min(99, int(item.get("user_limit", 0)))),
                    reason=f"Restauration par {ctx.author}")
                existing_voice.add(name)
                created_channels += 1
            except discord.HTTPException:
                pass

        await ctx.send(view=V2Panel("Restauration terminée",
            f"Rôles créés : **{created_roles}**\nSalons et catégories créés : **{created_channels}**\n"
            "Restauration non destructive : aucun rôle ou salon existant n'a été supprimé ou remplacé."))

    @commands.command(name="backup")
    @permission_level(9)
    @commands.guild_only()
    async def backup(self, ctx: commands.Context, action: str = "create"):
        guild = ctx.guild
        action = action.lower()
        if action in ("create", "save"):
            data = self._build_backup(guild)
            payload_text = json.dumps(data, ensure_ascii=False, indent=2)
            await self.bot.db.connection.execute(
                "INSERT INTO guild_backups(guild_id, backup_json, created_at) VALUES (0, ?, CURRENT_TIMESTAMP) "
                "ON CONFLICT(guild_id) DO UPDATE SET backup_json=excluded.backup_json, created_at=CURRENT_TIMESTAMP",
                (payload_text,)
            )
            await self.bot.db.connection.commit()
            await ctx.send(view=V2Panel("Sauvegarde créée",
                "La sauvegarde est enregistrée dans le stockage central du bot et peut être chargée depuis un autre serveur avec +backup load. "
                "Elle contient les rôles, catégories et salons. Les overwrites de permissions et les messages ne sont pas inclus."))
            return

        if action == "load":
            # La sauvegarde est stockée une seule fois dans la base centrale du bot.
            async with self.bot.db.connection.execute(
                "SELECT backup_json, created_at FROM guild_backups WHERE guild_id=0"
            ) as cur:
                row = await cur.fetchone()
            if not row:
                await ctx.send(view=V2Panel("Aucune sauvegarde", "Aucune sauvegarde centrale n'est disponible. Lance +backup sur le serveur source d'abord."))
                return
            try:
                data = json.loads(row["backup_json"])
                if data.get("format") != 1 or not isinstance(data.get("roles"), list):
                    raise ValueError("Format invalide")
            except (ValueError, TypeError, json.JSONDecodeError):
                await ctx.send(view=V2Panel("Sauvegarde invalide", "La dernière sauvegarde centrale est illisible ou ne correspond pas au format attendu."))
                return
            await self._restore_data(ctx, data)
            return

        await ctx.send(view=V2Panel("Commande incorrecte", "Utilise +backup pour enregistrer la sauvegarde dans le stockage central du bot, puis +backup load depuis le serveur de destination."))

    @commands.command(name="backuprestore")
    @permission_level(9)
    @commands.guild_only()
    async def backuprestore(self, ctx: commands.Context, attachment: discord.Attachment):
        if not attachment.filename.lower().endswith(".json") or attachment.size > 2_000_000:
            await ctx.send(view=V2Panel("Fichier refusé", "Fournis un fichier JSON de moins de 2 Mo."))
            return
        try:
            data = json.loads((await attachment.read()).decode("utf-8"))
            if data.get("format") != 1 or not isinstance(data.get("roles"), list):
                raise ValueError("Format non reconnu")
        except (ValueError, TypeError, UnicodeDecodeError, json.JSONDecodeError):
            await ctx.send(view=V2Panel("Sauvegarde invalide", "Le fichier ne correspond pas au format de sauvegarde attendu."))
            return
        await self._restore_data(ctx, data)


async def setup(bot: commands.Bot):
    await bot.add_cog(Backup(bot))
