from __future__ import annotations

import asyncio
from collections import defaultdict, deque
from datetime import timedelta
from time import monotonic

import discord
from discord.ext import commands

from core.modlog import send_modlog
from core.permissions import permission_level
from core.ui import V2Panel


class AdvancedProtection(commands.Cog):
    """Anti-raid événementiel, listes Trust/Blacklist et alertes anti-nuke."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.joins: dict[int, deque[float]] = defaultdict(deque)
        self.last_raid_alert: dict[int, float] = {}

    async def _is_owner(self, member: discord.Member) -> bool:
        return member.id == member.guild.owner_id or await self.bot.is_owner(member)

    async def _trusted(self, member: discord.Member) -> bool:
        return await self._is_owner(member) or await self.bot.db.is_trusted(member.guild.id, member.id)

    @commands.group(name="trust", invoke_without_command=True)
    @commands.guild_only()
    @permission_level(8)
    async def trust(self, ctx: commands.Context):
        await ctx.send(view=V2Panel("Gestion Trust", "Utilisation : `&trust add @membre`, `&trust remove @membre`, `&trust list`."))

    @trust.command(name="add")
    @permission_level(8)
    async def trust_add(self, ctx: commands.Context, member: discord.Member):
        if await self._is_owner(member):
            await ctx.send(view=V2Panel("Trust", "Le propriétaire est déjà considéré comme fiable."))
            return
        await self.bot.db.trust_user(ctx.guild.id, member.id, ctx.author.id)
        await ctx.send(view=V2Panel("Trust ajouté", f"{member.mention} est maintenant dans la liste de confiance."))

    @trust.command(name="remove", aliases=["delete", "del"])
    @permission_level(8)
    async def trust_remove(self, ctx: commands.Context, member: discord.Member):
        removed = await self.bot.db.untrust_user(ctx.guild.id, member.id)
        await ctx.send(view=V2Panel("Trust retiré" if removed else "Introuvable",
                                    f"{member.mention} {'a été retiré de' if removed else 'ne figure pas dans'} la liste Trust."))

    @trust.command(name="list")
    @permission_level(8)
    async def trust_list(self, ctx: commands.Context):
        ids = await self.bot.db.list_trusted(ctx.guild.id)
        body = "\n".join(f"• <@{uid}> (`{uid}`)" for uid in ids) if ids else "La liste Trust est vide."
        await ctx.send(view=V2Panel("Membres de confiance", body))

    @commands.group(name="bl", invoke_without_command=True)
    @commands.guild_only()
    @permission_level(8)
    async def blacklist(self, ctx: commands.Context):
        await ctx.send(view=V2Panel("Blacklist", "Utilisation : `&bl add @membre [motif]`, `&bl remove @membre`, `&bl list`. La blacklist bloque l'utilisation des commandes du bot, sans bannir du serveur."))

    @blacklist.command(name="add")
    @permission_level(8)
    async def bl_add(self, ctx: commands.Context, member: discord.Member, *, reason: str = "Aucun motif fourni"):
        if await self._is_owner(member):
            await ctx.send(view=V2Panel("Action refusée", "Impossible de blacklister le propriétaire."))
            return
        await self.bot.db.blacklist_user(ctx.guild.id, member.id, ctx.author.id, reason)
        await ctx.send(view=V2Panel("Blacklist", f"{member.mention} ne pourra plus utiliser les commandes du bot sur ce serveur.\nMotif : {reason}"))

    @blacklist.command(name="remove", aliases=["del", "delete"])
    @permission_level(8)
    async def bl_remove(self, ctx: commands.Context, member: discord.Member):
        removed = await self.bot.db.unblacklist_user(ctx.guild.id, member.id)
        await ctx.send(view=V2Panel("Blacklist", f"{member.mention} : {'retiré de la blacklist' if removed else 'absent de la blacklist'}."))

    @blacklist.command(name="list")
    @permission_level(8)
    async def bl_list(self, ctx: commands.Context):
        assert self.bot.db.connection is not None
        async with self.bot.db.connection.execute(
            "SELECT user_id, reason FROM bot_blacklist WHERE guild_id=? ORDER BY created_at", (ctx.guild.id,)
        ) as cur:
            rows = await cur.fetchall()
        body = "\n".join(f"• <@{r['user_id']}> : {r['reason']}" for r in rows) if rows else "La blacklist est vide."
        await ctx.send(view=V2Panel("Blacklist du serveur", body))

    @commands.group(name="protect", invoke_without_command=True)
    @commands.guild_only()
    @permission_level(8)
    async def protect(self, ctx: commands.Context):
        await ctx.send(view=V2Panel("Protection", "Utilisation : `&protect on`, `&protect off`, `&protect info`. L'anti-raid applique un timeout temporaire aux arrivées excédant le seuil."))

    @protect.command(name="on")
    @permission_level(8)
    async def protect_on(self, ctx: commands.Context):
        await self.bot.db.set_antiraid(ctx.guild.id, True)
        await ctx.send(view=V2Panel("Anti-raid activé", "Détection active : 8 arrivées en 20 secondes déclenchent un timeout de 10 minutes sur les nouveaux arrivants de la fenêtre."))

    @protect.command(name="off")
    @permission_level(8)
    async def protect_off(self, ctx: commands.Context):
        await self.bot.db.set_antiraid(ctx.guild.id, False)
        await ctx.send(view=V2Panel("Anti-raid désactivé", "La détection automatique des arrivées est désactivée."))

    @protect.command(name="info")
    @permission_level(8)
    async def protect_info(self, ctx: commands.Context):
        cfg = await self.bot.db.get_protection_settings(ctx.guild.id)
        state = "activé" if cfg["anti_raid_enabled"] else "désactivé"
        await ctx.send(view=V2Panel("État des protections",
            f"Anti-raid : **{state}**\nSeuil : **{cfg['raid_limit']} arrivées**\nFenêtre : **{cfg['raid_window']} secondes**\nAnti-nuke : **alertes uniquement** (aucune sanction automatique)."))

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        cfg = await self.bot.db.get_protection_settings(member.guild.id)
        if not cfg["anti_raid_enabled"] or member.bot:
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
