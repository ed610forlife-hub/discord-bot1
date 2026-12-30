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

    async def _replace_server(self, ctx: commands.Context, data: dict):
        guild = ctx.guild
        reason = f"Restauration complète de backup par {ctx.author}"

        # Delete every regular channel/category currently present.
        deleted_channels = 0
        for channel in list(guild.channels):
            try:
                await channel.delete(reason=reason)
                deleted_channels += 1
            except discord.HTTPException:
                pass

        # Delete all non-managed roles the bot can manage.
        deleted_roles = 0
        for role in sorted(guild.roles, key=lambda r: r.position, reverse=True):
            if role.is_default() or role.managed or role >= guild.me.top_role:
                continue
            try:
                await role.delete(reason=reason)
                deleted_roles += 1
            except discord.HTTPException:
                pass

        # Recreate roles with their saved permissions and visual settings.
        roles_created = 0
        for item in data.get("roles", []):
            name = str(item.get("name", ""))[:100]
            if not name:
                continue
            try:
                role = await guild.create_role(
                    name=name,
                    permissions=discord.Permissions(int(item.get("permissions", 0))),
                    colour=discord.Colour(int(item.get("colour", 0))),
                    hoist=bool(item.get("hoist", False)),
                    mentionable=bool(item.get("mentionable", False)),
                    reason=reason,
                )
                roles_created += 1
            except discord.HTTPException:
                continue

        categories = {}
        channels_created = 0
        for item in data.get("categories", []):
            name = str(item.get("name", ""))[:100]
            if not name:
                continue
            try:
                categories[name] = await guild.create_category(name, reason=reason)
                channels_created += 1
            except discord.HTTPException:
                pass

        for item in data.get("text_channels", []):
            name = str(item.get("name", ""))[:100]
            if not name:
                continue
            try:
                await guild.create_text_channel(
                    name,
                    category=categories.get(item.get("category")),
                    topic=item.get("topic"),
                    nsfw=bool(item.get("nsfw", False)),
                    slowmode_delay=max(0, min(21600, int(item.get("slowmode", 0)))),
                    reason=reason,
                )
                channels_created += 1
            except discord.HTTPException:
                pass

        for item in data.get("voice_channels", []):
            name = str(item.get("name", ""))[:100]
            if not name:
                continue
            try:
                await guild.create_voice_channel(
                    name,
                    category=categories.get(item.get("category")),
                    bitrate=max(8000, min(guild.bitrate_limit, int(item.get("bitrate", 64000)))),
                    user_limit=max(0, min(99, int(item.get("user_limit", 0)))),
                    reason=reason,
                )
                channels_created += 1
            except discord.HTTPException:
                pass

        destination = next(iter(guild.text_channels), None)
        message = (
            f"Restauration complète terminée.\\nRôles supprimés : **{deleted_roles}** | "
            f"Rôles recréés : **{roles_created}**\\n"
            f"Salons/catégories supprimés : **{deleted_channels}** | "
            f"Salons/catégories recréés : **{channels_created}**\\n"
            "Les rôles gérés par des intégrations et ceux au-dessus du bot n'ont pas pu être supprimés. "
            "Les permissions par salon et les messages ne figurent pas dans cette sauvegarde."
        )
        if destination:
            await destination.send(view=V2Panel("Restauration complète terminée", message))

    @commands.command(name="backup")
    @permission_level(9)
    @commands.guild_only()
    async def backup(self, ctx: commands.Context, action: str = "create", confirmation: str = ""):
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
            if confirmation.lower() != "confirm":
                await ctx.send(view=V2Panel(
                    "Confirmation requise",
                    "Cette action va supprimer les salons, catégories et rôles actuels que le bot peut gérer, puis recréer la structure de la dernière sauvegarde. "
                    "Les rôles gérés par des intégrations et ceux au-dessus du bot seront conservés. "
                    "Les messages et permissions par salon ne sont pas sauvegardés. "
                    "Pour confirmer, exécute **+backup load confirm**."
                ))
                return
            await self._replace_server(ctx, data)
            return

        await ctx.send(view=V2Panel("Commande incorrecte", "Utilise +backup pour enregistrer la sauvegarde centrale, puis +backup load pour afficher l'avertissement et +backup load confirm pour remplacer la structure du serveur."))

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
