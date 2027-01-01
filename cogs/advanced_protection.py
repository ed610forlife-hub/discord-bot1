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
    async def owner(self, ctx: commands.Context, member: discord.Member | None = None):
        if not await self.bot.is_owner(ctx.author):
            await ctx.send(view=V2Panel("Accès refusé", "La gestion des Owners est réservée au Buyer. Seul le Buyer peut modifier cette liste."))
            return
        if member is None:
            ids = await self.bot.db.list_trusted(ctx.guild.id)
            body = "\n".join(f"• <@{uid}> ({uid})" for uid in ids) if ids else "Aucun Owner configuré."
            await ctx.send(view=V2Panel("Owners du bot", body))
            return
        if await self.bot.is_owner(member):
            await ctx.send(view=V2Panel("Owner", "Le Buyer dispose déjà de tous les droits sur le bot. Aucun changement n’est nécessaire."))
            return
        await self.bot.db.trust_user(ctx.guild.id, member.id, ctx.author.id)
        await ctx.send(view=V2Panel("Owner ajouté", f"{member.mention} dispose maintenant du rang Owner et des accès associés au niveau Trust."))

    @commands.command(name="unowner")
    @commands.guild_only()
    async def unowner(self, ctx: commands.Context, member: discord.Member):
        if not await self.bot.is_owner(ctx.author):
            await ctx.send(view=V2Panel("Accès refusé", "La gestion des Owners est réservée au Buyer. Seul le Buyer peut modifier cette liste."))
            return
        removed = await self.bot.db.untrust_user(ctx.guild.id, member.id)
        await ctx.send(view=V2Panel("Owner retiré" if removed else "Introuvable", f"Le rang Owner de {member.mention} a été retiré."))

    @commands.command(name="bl")
    @commands.guild_only()
    @permission_level(8)
    @commands.bot_has_permissions(ban_members=True)
    async def blacklist(self, ctx: commands.Context, member: discord.Member, *, reason: str = "Blacklist par AngelBots"):
        """Bannit un membre du serveur."""
        if await self._is_owner(member):
            await ctx.send(view=V2Panel("Action refusée", "Cette personne est protégée : le propriétaire du serveur et le propriétaire du bot ne peuvent pas être bannis par cette commande."))
            return
        if member.id == ctx.author.id:
            await ctx.send(view=V2Panel("Action refusée", "Tu ne peux pas te bannir toi-même. Choisis un autre membre pour continuer."))
            return
        if member.top_role >= ctx.author.top_role and ctx.author.id != ctx.guild.owner_id:
            await ctx.send(view=V2Panel("Action refusée", "Ton rôle n’est pas assez haut pour bannir ce membre. Seuls les membres placés plus bas dans la hiérarchie peuvent être sanctionnés."))
            return
        if member.top_role >= ctx.guild.me.top_role:
            await ctx.send(view=V2Panel("Action refusée", "Le rôle le plus élevé de ce membre est au même niveau ou au-dessus de celui du bot. Place le rôle du bot plus haut pour autoriser le bannissement."))
            return
        await self._notify_dm(member, ctx.guild, "va être banni et ajouté à la blacklist", reason)
        try:
            await ctx.guild.ban(member, reason=f"{reason} | Par {ctx.author} ({ctx.author.id})", delete_message_seconds=0)
        except discord.Forbidden:
            await ctx.send(view=V2Panel("Bannissement impossible", "Discord a bloqué le bannissement. Vérifie que le bot possède la permission Bannir des membres et que son rôle est au-dessus de celui du membre."))
            return
        except discord.HTTPException:
            await ctx.send(view=V2Panel("Erreur", "Le bannissement n’a pas abouti. Vérifie les permissions du bot, puis relance la commande dans quelques instants."))
            return
        await ctx.send(view=V2Panel("Membre blacklisté", f"**{discord.utils.escape_markdown(str(member))}** a été ajouté à la blacklist et banni du serveur.\nMotif : {discord.utils.escape_markdown(reason)}"))

    @commands.command(name="unbl")
    @commands.guild_only()
    @permission_level(8)
    @commands.bot_has_permissions(ban_members=True)
    async def unblacklist(self, ctx: commands.Context, user: discord.User, *, reason: str = "Blacklist levée par AngelBots"):
        """Débannit un utilisateur du serveur."""
        await self._notify_dm(user, ctx.guild, "va être débanni et retiré de la blacklist", reason)
        try:
            await ctx.guild.unban(user, reason=f"{reason} | Par {ctx.author} ({ctx.author.id})")
        except discord.NotFound:
            await ctx.send(view=V2Panel("Utilisateur introuvable", "Cet utilisateur ne figure pas dans la liste des bannissements de ce serveur. Vérifie son identifiant ou sa mention."))
            return
        except discord.Forbidden:
            await ctx.send(view=V2Panel("Débannissement impossible", "Le bot ne dispose pas de la permission Bannir des membres, nécessaire pour lever un bannissement."))
            return
        except discord.HTTPException:
            await ctx.send(view=V2Panel("Erreur", "Le débannissement n’a pas abouti. Vérifie les permissions du bot et réessaie."))
            return
        await ctx.send(view=V2Panel("Blacklist levée", f"Le bannissement de **{discord.utils.escape_markdown(str(user))}** a été levé. Cette personne peut de nouveau rejoindre le serveur."))

    @commands.command(name="blist")
    @commands.guild_only()
    @permission_level(8)
    @commands.bot_has_permissions(ban_members=True)
    async def blacklist_list(self, ctx: commands.Context):
        """Affiche les utilisateurs bannis de ce serveur."""
        try:
            entries = [entry async for entry in ctx.guild.bans(limit=None)]
        except discord.Forbidden:
            await ctx.send(view=V2Panel("Accès refusé", "Pour afficher les bannissements, le bot doit disposer de la permission Bannir des membres."))
            return
        except discord.HTTPException:
            await ctx.send(view=V2Panel("Erreur", "Je n’ai pas réussi à récupérer la liste des bannissements. Vérifie les permissions du bot et réessaie."))
            return
        if not entries:
            body = "Aucun membre n'est actuellement banni."
        else:
            lines = []
            for entry in entries[:40]:
                reason = entry.reason or "Aucun motif"
                lines.append(f"• **{discord.utils.escape_markdown(str(entry.user))}** ({entry.user.id})\n  Motif : {discord.utils.escape_markdown(reason)[:180]}")
            if len(entries) > 40:
                lines.append(f"… et {len(entries) - 40} autre(s) bannissement(s).")
            body = "\n".join(lines)
        await ctx.send(view=V2Panel(f"Blacklist du serveur ({len(entries)})", body))

    @commands.group(name="protect", invoke_without_command=True)
    @commands.guild_only()
    @permission_level(8)
    async def protect(self, ctx: commands.Context):
        await ctx.send(view=V2Panel("Protection", "Pour gérer l’anti-raid, utilise `&protect on` pour l’activer, `&protect off` pour le désactiver ou `&protect info` pour consulter son état. Si le seuil d’arrivées est dépassé, les nouveaux membres concernés reçoivent un timeout temporaire."))

    @protect.command(name="on")
    @permission_level(8)
    async def protect_on(self, ctx: commands.Context):
        await self.bot.db.set_antiraid(ctx.guild.id, True)
        await ctx.send(view=V2Panel("Anti-raid activé", "La détection est active : lorsque 8 personnes rejoignent le serveur en 20 secondes, les nouveaux arrivants de cette période reçoivent un timeout de 10 minutes."))

    @protect.command(name="off")
    @permission_level(8)
    async def protect_off(self, ctx: commands.Context):
        await self.bot.db.set_antiraid(ctx.guild.id, False)
        await ctx.send(view=V2Panel("Anti-raid désactivé", "La surveillance des arrivées est arrêtée. Les nouveaux membres ne seront plus soumis à cette détection automatique."))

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
