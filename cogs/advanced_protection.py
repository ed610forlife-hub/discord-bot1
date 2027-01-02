from __future__ import annotations

import asyncio
import logging
from collections import defaultdict, deque
from datetime import timedelta
from time import monotonic

import discord
from discord.ext import commands

from core.modlog import send_modlog
from core.permissions import permission_level
from core.ui import V2Panel


class AdvancedProtection(commands.Cog):
    """Anti-raid événementiel, rangs Owner et alertes anti-nuke."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.joins: dict[int, deque[float]] = defaultdict(deque)
        self.last_raid_alert: dict[int, float] = {}

    async def _is_owner(self, member: discord.Member) -> bool:
        return await self.bot.is_owner(member) or await self.bot.db.is_trusted(member.guild.id, member.id)

    async def _trusted(self, member: discord.Member) -> bool:
        return await self._is_owner(member) or await self.bot.db.is_trusted(member.guild.id, member.id)

    async def _prepare_dm(self, user: discord.User):
        """Ouvre le canal privé avant une sanction qui retire le serveur commun."""
        try:
            return await user.create_dm()
        except (discord.Forbidden, discord.HTTPException) as error:
            logging.warning("Impossible de préparer le MP de %s : %s", user.id, error)
            return None

    async def _notify_dm(self, user: discord.User, guild: discord.Guild, action: str, reason: str, channel=None):
        try:
            channel = channel or await user.create_dm()
            await channel.send(
                f"Vous avez été {action} du serveur **{guild.name}**.\n"
                f"Raison : {reason}",
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except (discord.Forbidden, discord.HTTPException) as error:
            logging.warning("Échec du MP de sanction à %s : %s", user.id, error)

    @commands.command(name="owner")
    @commands.guild_only()
    async def owner(self, ctx: commands.Context, member_id: str | None = None):
        if not await self.bot.is_owner(ctx.author):
            await ctx.send(view=V2Panel("Accès refusé", "La gestion des Owners est réservée au Buyer. Seul le Buyer peut modifier cette liste."))
            return
        if member_id is None:
            ids = await self.bot.db.list_trusted(ctx.guild.id)
            body = "\n".join(f"• <@{uid}> ({uid})" for uid in ids) if ids else "Aucun Owner configuré."
            await ctx.send(view=V2Panel("Owners du bot", body))
            return
        raw_id = member_id.strip().strip("<@!>")
        if not raw_id.isdigit():
            await ctx.send(view=V2Panel("ID invalide", "Utilise une mention ou un identifiant Discord valide."))
            return
        user_id = int(raw_id)
        mention = f"<@{user_id}>"
        if await self.bot.db.is_trusted(ctx.guild.id, user_id):
            await ctx.send(view=V2Panel("Déjà Owner", f"{mention} possède déjà le rang Owner. Aucun changement n’a été effectué."))
            return
        user = self.bot.get_user(user_id)
        if user is None:
            try:
                user = await self.bot.fetch_user(user_id)
            except (discord.NotFound, discord.HTTPException):
                user = None
        if user is not None and await self.bot.is_owner(user):
            await ctx.send(view=V2Panel("Owner principal", f"{mention} est le Buyer, il possède déjà tous les droits."))
            return
        await self.bot.db.trust_user(ctx.guild.id, user_id, ctx.author.id)
        await ctx.send(view=V2Panel("Owner ajouté", f"{mention} dispose maintenant du rang Owner et des accès associés au niveau Trust."))

    @commands.command(name="unowner")
    @commands.guild_only()
    async def unowner(self, ctx: commands.Context, member_id: str):
        if not await self.bot.is_owner(ctx.author):
            await ctx.send(view=V2Panel("Accès refusé", "La gestion des Owners est réservée au Buyer. Seul le Buyer peut modifier cette liste."))
            return
        raw_id = member_id.strip().strip("<@!>")
        if not raw_id.isdigit():
            await ctx.send(view=V2Panel("ID invalide", "Utilise une mention ou un identifiant Discord valide."))
            return
        user_id = int(raw_id)
        removed = await self.bot.db.untrust_user(ctx.guild.id, user_id)
        await ctx.send(view=V2Panel("Owner retiré" if removed else "Introuvable", f"Le rang Owner de <@{user_id}> a été retiré."))

    @commands.command(name="bl", usage="@id [raison]")
    @commands.guild_only()
    @permission_level(8)
    async def blacklist(self, ctx: commands.Context, user: discord.User | None = None, *, reason: str | None = None):
        """Blacklist un utilisateur sur tous les serveurs du bot."""
        if user is None:
            reference = ctx.message.reference
            if reference is not None:
                replied = reference.resolved
                if isinstance(replied, discord.Message):
                    user = replied.author
                else:
                    try:
                        replied = await ctx.channel.fetch_message(reference.message_id)
                        user = replied.author
                    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                        user = None
            if user is None:
                await ctx.send(view=V2Panel("Membre introuvable", "Mentionne un membre ou réponds à son message pour le blacklister."))
                return
        if await self.bot.is_owner(user):
            await ctx.send(view=V2Panel("Action refusée", "Le Buyer ne peut pas être ajouté à la blacklist."))
            return
        reason = reason.strip() if reason and reason.strip() else f"BL par {ctx.author} ({ctx.author.id})"
        await self.bot.db.connection.execute(
            "INSERT OR REPLACE INTO global_bot_blacklist(user_id, added_by, reason) VALUES(?,?,?)",
            (user.id, ctx.author.id, reason)
        )
        await self.bot.db.connection.commit()
        failed_guilds = []
        for guild in self.bot.guilds:
            if guild.owner_id == user.id or await self.bot.db.is_trusted(guild.id, user.id):
                continue
            me = guild.me
            if me is None or not me.guild_permissions.ban_members:
                failed_guilds.append(guild.name)
                logging.warning("Permission Ban Members absente pour appliquer la blacklist globale sur %s", guild.id)
                continue
            try:
                # Ban by user ID, not only from the member cache: the member cache
                # may be incomplete, and ban does not require role hierarchy checks.
                await guild.ban(user, reason=reason, delete_message_seconds=604800)
            except discord.NotFound:
                # The user is not in this guild; no ban is needed here.
                continue
            except (discord.Forbidden, discord.HTTPException):
                failed_guilds.append(guild.name)
                logging.warning("Impossible d’appliquer la blacklist globale à %s sur %s", user.id, guild.id, exc_info=True)
        body = (
            f"**{discord.utils.escape_markdown(str(user))}** (`{user.id}`) est blacklisté globalement. "
            "Il sera automatiquement banni s’il rejoint un serveur où le bot est présent.\n"
            f"Motif : {discord.utils.escape_markdown(reason)}"
        )
        if ctx.guild.name in failed_guilds:
            body += "\n\n⚠️ Je n’ai pas pu le bannir sur ce serveur. Vérifie que le bot possède la permission **Bannir des membres**."
        elif failed_guilds:
            body += f"\n\n⚠️ Le bannissement a échoué sur {len(failed_guilds)} autre(s) serveur(s). Vérifie les permissions du bot."
        await ctx.send(view=V2Panel("Blacklist activée", body))

    @commands.command(name="unbl", usage="all | @membre [raison]")
    @commands.guild_only()
    @permission_level(8)
    async def unblacklist(self, ctx: commands.Context, user: str, *, reason: str = "Blacklist globale levée par AngelBot"):
        if user.lower() == "all":
            async with self.bot.db.connection.execute("SELECT user_id FROM global_bot_blacklist") as cur:
                rows = await cur.fetchall()
            user_ids = [int(row["user_id"]) for row in rows]
            await self.bot.db.connection.execute("DELETE FROM global_bot_blacklist")
            await self.bot.db.connection.commit()
            unbanned = failed = 0
            for user_id in user_ids:
                target = discord.Object(id=user_id)
                for guild in self.bot.guilds:
                    if not guild.me or not guild.me.guild_permissions.ban_members:
                        continue
                    try:
                        await guild.unban(target, reason=f"Blacklist globale vidée par {ctx.author}")
                        unbanned += 1
                    except discord.NotFound:
                        pass
                    except (discord.Forbidden, discord.HTTPException):
                        failed += 1
            message = "La blacklist globale a été vidée. Tous les membres ont été retirés de la blacklist."
            if failed:
                message += f"\nÉchecs de débannissement : **{failed}**."
            await ctx.send(view=V2Panel("Blacklist globale vidée", message))
            return

        try:
            target_user = await commands.UserConverter().convert(ctx, user)
        except commands.BadArgument:
            await ctx.send(view=V2Panel("Utilisateur introuvable", "Mentionne un membre, indique son identifiant ou utilise `+unbl all` pour vider toute la blacklist globale."))
            return
        async with self.bot.db.connection.execute("SELECT 1 FROM global_bot_blacklist WHERE user_id=?", (target_user.id,)) as cur:
            exists = await cur.fetchone()
        await self.bot.db.connection.execute("DELETE FROM global_bot_blacklist WHERE user_id=?", (target_user.id,))
        await self.bot.db.connection.commit()
        unbanned = failed = 0
        for guild in self.bot.guilds:
            if not guild.me or not guild.me.guild_permissions.ban_members:
                continue
            try:
                await guild.unban(target_user, reason=f"Blacklist globale levée par {ctx.author} : {reason}")
                unbanned += 1
            except discord.NotFound:
                pass
            except (discord.Forbidden, discord.HTTPException):
                failed += 1
        await ctx.send(view=V2Panel("Blacklist globale levée" if exists else "Utilisateur absent de la blacklist",
            f"**{discord.utils.escape_markdown(str(target_user))}** (`{target_user.id}`) ne sera plus automatiquement banni. Débannissements effectués : **{unbanned}** · Échecs : **{failed}**."))

    @commands.command(name="blist")
    @commands.guild_only()
    @permission_level(8)
    async def blacklist_list(self, ctx: commands.Context):
        async with self.bot.db.connection.execute("SELECT user_id, added_by, reason, created_at FROM global_bot_blacklist ORDER BY created_at DESC") as cur:
            entries = await cur.fetchall()
        lines = [f"**<@{row['user_id']}>** (`{row['user_id']}`) · {discord.utils.escape_markdown(row['reason'])}" for row in entries[:40]]
        body = "\n".join(lines) if lines else "La blacklist globale est vide."
        await ctx.send(view=V2Panel(f"Blacklist globale ({len(entries)})", body))
    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        async with self.bot.db.connection.execute("SELECT reason FROM global_bot_blacklist WHERE user_id=?", (member.id,)) as cur:
            blacklisted = await cur.fetchone()
        if blacklisted is not None:
            if member.guild.owner_id != member.id and not await self.bot.db.is_trusted(member.guild.id, member.id):
                me = member.guild.me
                if me and me.guild_permissions.ban_members and member.top_role < me.top_role:
                    try:
                        await member.guild.ban(member, reason=f"Blacklist globale automatique : {blacklisted['reason']}", delete_message_seconds=604800)
                    except (discord.Forbidden, discord.HTTPException):
                        logging.warning("Impossible d’appliquer la blacklist globale à %s sur %s", member.id, member.guild.id)
            return
        cfg = await self.bot.db.get_protection_settings(member.guild.id)
        if not cfg["anti_raid_enabled"] or member.bot:
            return
        # Buyer et Owners ne participent pas au compteur et ne peuvent pas déclencher l'anti-raid.
        if await self._trusted(member):
            return
        now = monotonic()
        arrivals = self.joins[member.guild.id]
        window = int(cfg["raid_window"])
        while arrivals and now - arrivals[0] > window:
            arrivals.popleft()
        arrivals.append(now)
        if len(arrivals) < int(cfg["raid_limit"]):
            return
        # Une seule intervention par fenêtre de raid pour éviter les sanctions répétées.
        if now - self.last_raid_alert.get(member.guild.id, 0) < window:
            return
        self.last_raid_alert[member.guild.id] = now
        # Le timeout ne vise que les membres arrivés pendant la fenêtre détectée.
        try:
            until = discord.utils.utcnow() + timedelta(minutes=10)
            async for recent in member.guild.fetch_members(limit=100):
                if recent.bot or recent.joined_at is None or await self._trusted(recent):
                    continue
                if recent.top_role >= member.guild.me.top_role:
                    continue
                if (discord.utils.utcnow() - recent.joined_at).total_seconds() <= window:
                    await recent.timeout(until, reason="Détection anti-raid : arrivées groupées")
            await send_modlog(self.bot, member.guild, "Alerte anti-raid",
                              f"Seuil atteint : {len(arrivals)} arrivées en {window} secondes. Les nouveaux comptes présents dans la fenêtre ont reçu un timeout temporaire.")
        except (discord.Forbidden, discord.HTTPException):
            await send_modlog(self.bot, member.guild, "Alerte anti-raid",
                              f"Seuil atteint : {len(arrivals)} arrivées en {window} secondes. Le bot n'a pas pu appliquer tous les timeouts.")

    async def _audit_alert(self, guild: discord.Guild, action: discord.AuditLogAction, target_id: int, target_name: str):
        try:
            await asyncio.sleep(1)
            async for entry in guild.audit_logs(limit=3, action=action):
                if entry.target is None or getattr(entry.target, "id", None) != target_id:
                    continue
                if (discord.utils.utcnow() - entry.created_at).total_seconds() > 15:
                    continue
                # Ignore explicitement les actions effectuées par Angel Bot lui-même.
                # Elles apparaissent dans les journaux d'audit Discord comme des actions
                # sensibles, mais ne doivent jamais déclencher une alerte anti-nuke.
                if self.bot.user is not None and entry.user_id == self.bot.user.id:
                    return
                actor = guild.get_member(entry.user_id) if entry.user_id else None
                if actor is None and entry.user_id:
                    try:
                        actor = await guild.fetch_member(entry.user_id)
                    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                        return
                if actor is None or await self._trusted(actor):
                    return
                await send_modlog(self.bot, guild, "Alerte anti-nuke",
                    f"Action sensible détectée : **{target_name}**\nAuteur : {actor.mention}\nAucune sanction automatique n'a été appliquée.")
                return
        except (discord.Forbidden, discord.HTTPException):
            return

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel):
        await self._audit_alert(channel.guild, discord.AuditLogAction.channel_delete, channel.id, f"suppression du salon {channel.name}")

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role: discord.Role):
        await self._audit_alert(role.guild, discord.AuditLogAction.role_delete, role.id, f"suppression du rôle {role.name}")


async def setup(bot: commands.Bot):
    await bot.add_cog(AdvancedProtection(bot))
