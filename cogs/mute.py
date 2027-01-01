from __future__ import annotations

import logging
import re
import time
from datetime import timedelta

import discord
from discord.ext import commands, tasks

from core.modlog import send_modlog
from core.permissions import permission_level
from core.ui import V2Panel


DURATION_RE = re.compile(r"^(\d+)(s|m|h|d|j)$", re.IGNORECASE)
DURATION_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86400, "j": 86400}
MAX_MUTE_SECONDS = 365 * 86400


class Mute(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self):
        await self.bot.db.connection.execute("""
            CREATE TABLE IF NOT EXISTS temp_mutes (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,
                moderator_id INTEGER NOT NULL,
                reason TEXT NOT NULL,
                PRIMARY KEY (guild_id, user_id)
            )
        """)
        await self.bot.db.connection.commit()
        self.expiry_loop.start()

    async def cog_unload(self):
        self.expiry_loop.cancel()

    def _mute_role(self, guild: discord.Guild) -> discord.Role | None:
        return discord.utils.get(guild.roles, name="Muted")

    async def _configure_channel(self, channel, role: discord.Role):
        overwrite = channel.overwrites_for(role)
        for permission in (
            "send_messages", "add_reactions", "send_messages_in_threads",
            "create_public_threads", "create_private_threads",
            "use_application_commands", "speak", "stream", "request_to_speak",
        ):
            if hasattr(overwrite, permission):
                setattr(overwrite, permission, False)
        await channel.set_permissions(role, overwrite=overwrite, reason="Configuration du rôle Muted")

    async def _ensure_role(self, guild: discord.Guild) -> discord.Role:
        role = self._mute_role(guild)
        if role is None:
            role = await guild.create_role(
                name="Muted",
                permissions=discord.Permissions.none(),
                mentionable=False,
                hoist=False,
                reason="Création du rôle de sourdine",
            )
        else:
            await role.edit(
                permissions=discord.Permissions.none(),
                mentionable=False,
                hoist=False,
                reason="Sécurisation du rôle de sourdine",
            )
        # Configure categories and channels. Child channels keep explicit denies,
        # so a category permission sync cannot accidentally leave a bypass.
        for channel in guild.channels:
            await self._configure_channel(channel, role)
        return role

    async def _check_target(self, ctx: commands.Context, member: discord.Member) -> bool:
        if member.id == ctx.guild.owner_id or member.bot:
            await ctx.send(view=V2Panel("Action refusée", "Cette commande ne peut pas muter le propriétaire du serveur ni un bot. Choisis un membre éligible."))
            return False
        if member == ctx.author or member.top_role >= ctx.author.top_role:
            if ctx.author.id != ctx.guild.owner_id:
                await ctx.send(view=V2Panel("Action refusée", "Tu ne peux pas appliquer une sourdine à ce membre : son rôle est au même niveau ou au-dessus du tien."))
                return False
        if member.top_role >= ctx.guild.me.top_role:
            await ctx.send(view=V2Panel("Action refusée", "Place le rôle le plus élevé du bot au-dessus de celui du membre pour lui appliquer une sourdine."))
            return False
        if member.guild_permissions.administrator:
            await ctx.send(view=V2Panel("Action refusée", "Les administrateurs Discord conservent leurs permissions de salon. Le rôle Muted ne peut donc pas les empêcher de parler."))
            return False
        return True

    async def _record(self, ctx, member, kind: str, reason: str):
        await self.bot.db.add_infraction(ctx.guild.id, member.id, ctx.author.id, kind, reason)
        try:
            await send_modlog(
                self.bot, ctx.guild, f"Sourdine : {kind}",
                f"Membre : {member.mention} (`{member.id}`)\nModérateur : {ctx.author.mention}\nMotif : {reason}",
            )
        except Exception:
            logging.exception("Impossible d'envoyer le journal de sourdine")

    @commands.command(name="rolemute")
    @permission_level(8)
    @commands.guild_only()
    @commands.bot_has_permissions(manage_roles=True)
    async def rolemute(self, ctx: commands.Context):
        try:
            role = await self._ensure_role(ctx.guild)
        except discord.Forbidden:
            await ctx.send(view=V2Panel("Permissions manquantes", "Le bot doit posséder **Gérer les rôles** et son rôle doit être placé au-dessus du rôle **Muted**."))
            return
        except discord.HTTPException:
            logging.exception("Échec de configuration du rôle Muted")
            await ctx.send(view=V2Panel("Configuration interrompue", "Discord n’a pas accepté la configuration du rôle Muted. Vérifie les permissions du bot et la position du rôle, puis recommence."))
            return
        await ctx.send(view=V2Panel(
            "Rôle Muted configuré",
            f"Le rôle {role.mention} est prêt. Il bloque l'envoi de messages, les réactions, les créations de fils, les commandes d'application et la prise de parole en vocal. Les nouveaux salons seront configurés automatiquement.",
        ))

    @commands.command(name="mute")
    @permission_level(3)
    @commands.guild_only()
    @commands.bot_has_permissions(manage_roles=True)
    async def mute(self, ctx: commands.Context, member: discord.Member, *, reason: str = "Aucun motif fourni"):
        if not await self._check_target(ctx, member):
            return
        role = self._mute_role(ctx.guild)
        if role is None:
            await ctx.send(view=V2Panel("Rôle introuvable", f"Le rôle Muted n’est pas encore configuré. Lance `{ctx.prefix}rolemute` pour le créer et régler ses permissions avant de continuer."))
            return
        if role >= ctx.guild.me.top_role:
            await ctx.send(view=V2Panel("Hiérarchie insuffisante", "Déplace le rôle du bot au-dessus de **Muted** dans la hiérarchie du serveur, puis relance la commande."))
            return
        try:
            if role not in member.roles:
                await member.add_roles(role, reason=f"Mute permanent par {ctx.author}: {reason}")
            await self.bot.db.connection.execute(
                "DELETE FROM temp_mutes WHERE guild_id=? AND user_id=?", (ctx.guild.id, member.id)
            )
            await self.bot.db.connection.commit()
        except discord.Forbidden:
            await ctx.send(view=V2Panel("Permissions manquantes", "Le bot ne peut pas attribuer le rôle **Muted**. Vérifie qu’il possède **Gérer les rôles** et que son rôle est placé au-dessus de Muted."))
            return
        await self._record(ctx, member, "Mute permanent", reason)
        await ctx.send(view=V2Panel("Membre muté", f"{member.mention} a été muté sans limite de durée.\nMotif : {reason}"))

    @commands.command(name="tempmute")
    @permission_level(3)
    @commands.guild_only()
    @commands.bot_has_permissions(manage_roles=True)
    async def tempmute(self, ctx: commands.Context, member: discord.Member, duration: str, *, reason: str = "Aucun motif fourni"):
        if not await self._check_target(ctx, member):
            return
        match = DURATION_RE.fullmatch(duration.lower())
        if not match:
            await ctx.send(view=V2Panel("Durée invalide", f"Indique une durée après le membre. Utilise `s` pour les secondes, `m` pour les minutes, `h` pour les heures ou `d` pour les jours. Exemple : `{ctx.prefix}tempmute @membre 30m`."))
            return
        amount, unit = int(match.group(1)), match.group(2).lower()
        seconds = amount * DURATION_SECONDS[unit]
        if amount <= 0 or seconds > MAX_MUTE_SECONDS:
            await ctx.send(view=V2Panel("Durée invalide", "La durée doit être supérieure à zéro et ne peut pas dépasser 365 jours. Exemple : `30m`, `2h` ou `7d`."))
            return
        role = self._mute_role(ctx.guild)
        if role is None:
            await ctx.send(view=V2Panel("Rôle introuvable", f"Le rôle Muted n’est pas encore configuré. Lance `{ctx.prefix}rolemute` pour le créer et régler ses permissions avant de continuer."))
            return
        if role >= ctx.guild.me.top_role:
            await ctx.send(view=V2Panel("Hiérarchie insuffisante", "Déplace le rôle du bot au-dessus de **Muted** dans la hiérarchie du serveur, puis relance la commande."))
            return
        try:
            await member.add_roles(role, reason=f"TempMute {duration} par {ctx.author}: {reason}")
            expires_at = int(time.time()) + seconds
            await self.bot.db.connection.execute(
                """INSERT INTO temp_mutes(guild_id, user_id, expires_at, moderator_id, reason)
                   VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(guild_id, user_id) DO UPDATE SET
                   expires_at=excluded.expires_at, moderator_id=excluded.moderator_id, reason=excluded.reason""",
                (ctx.guild.id, member.id, expires_at, ctx.author.id, reason),
            )
            await self.bot.db.connection.commit()
        except discord.Forbidden:
            await ctx.send(view=V2Panel("Permissions manquantes", "Le bot ne peut pas attribuer le rôle **Muted**. Vérifie qu’il possède **Gérer les rôles** et que son rôle est placé au-dessus de Muted."))
            return
        await self._record(ctx, member, f"TempMute ({duration})", reason)
        await ctx.send(view=V2Panel("Membre temporairement muté", f"{member.mention} a été muté pendant **{duration}**.\nMotif : {reason}"))

    @commands.command(name="unmute", aliases=["untimeout"])
    @permission_level(3)
    @commands.guild_only()
    @commands.bot_has_permissions(manage_roles=True)
    async def unmute(self, ctx: commands.Context, member: discord.Member, *, reason: str = "Aucun motif fourni"):
        if member.top_role >= ctx.author.top_role and ctx.author.id != ctx.guild.owner_id:
            await ctx.send(view=V2Panel("Action refusée", "Tu n’as pas l’autorisation de retirer la sourdine de ce membre. Vérifie ton niveau d’accès et la hiérarchie des rôles."))
            return
        role = self._mute_role(ctx.guild)
        if role is None or role not in member.roles:
            await self.bot.db.connection.execute(
                "DELETE FROM temp_mutes WHERE guild_id=? AND user_id=?", (ctx.guild.id, member.id)
            )
            await self.bot.db.connection.commit()
            await ctx.send(view=V2Panel("Membre non muté", f"{member.mention} n'est pas mute."))
            return
        try:
            await member.remove_roles(role, reason=f"Unmute par {ctx.author}: {reason}")
        except discord.Forbidden:
            await ctx.send(view=V2Panel("Permissions manquantes", "Le bot ne peut pas retirer le rôle **Muted**. Vérifie ses permissions et sa position dans la hiérarchie."))
            return
        await self.bot.db.connection.execute(
            "DELETE FROM temp_mutes WHERE guild_id=? AND user_id=?", (ctx.guild.id, member.id)
        )
        await self.bot.db.connection.commit()
        await send_modlog(self.bot, ctx.guild, "Sourdine retirée", f"Membre : {member.mention}\nModérateur : {ctx.author.mention}\nMotif : {reason}")
        await ctx.send(view=V2Panel("Mute retiré", f"Le mute de {member.mention} a été enlevé."))

    @commands.command(name="unmuteall")
    @permission_level(8)
    @commands.guild_only()
    @commands.bot_has_permissions(manage_roles=True)
    async def unmuteall(self, ctx: commands.Context):
        """Retire le rôle Muted à tous les membres du serveur."""
        role = self._mute_role(ctx.guild)
        if role is None:
            await ctx.send(view=V2Panel("Rôle introuvable", "Je ne trouve aucun rôle nommé **Muted** sur ce serveur. Lance la commande de configuration du rôle Muted avant d’utiliser les commandes de sourdine."))
            return
        if role >= ctx.guild.me.top_role:
            await ctx.send(view=V2Panel("Hiérarchie insuffisante", "Déplace le rôle du bot au-dessus de **Muted** dans la hiérarchie du serveur, puis relance la commande."))
            return

        removed = 0
        failed = 0
        try:
            async for member in ctx.guild.fetch_members(limit=None):
                if role not in member.roles:
                    continue
                try:
                    await member.remove_roles(role, reason=f"Unmuteall par {ctx.author}")
                    removed += 1
                except discord.Forbidden:
                    failed += 1
                except discord.HTTPException:
                    failed += 1
        except discord.HTTPException:
            logging.exception("Impossible de récupérer tous les membres pour unmuteall")
            await ctx.send(view=V2Panel("Opération interrompue", "Discord n’a pas fourni la liste complète des membres. Vérifie les permissions et réessaie dans quelques instants."))
            return

        # Ne supprimer les échéances que si le rôle a bien été retiré de tous
        # les membres traités. Les lignes restantes restent utiles si une
        # attribution a échoué et pourront être retentées à l'expiration.
        if failed == 0:
            await self.bot.db.connection.execute(
                "DELETE FROM temp_mutes WHERE guild_id=?", (ctx.guild.id,)
            )
        else:
            # Les membres encore mutés gardent leur échéance enregistrée.
            async with self.bot.db.connection.execute(
                "SELECT user_id FROM temp_mutes WHERE guild_id=?", (ctx.guild.id,)
            ) as cursor:
                scheduled = await cursor.fetchall()
            for row in scheduled:
                member = ctx.guild.get_member(int(row["user_id"]))
                if member is None or role not in member.roles:
                    await self.bot.db.connection.execute(
                        "DELETE FROM temp_mutes WHERE guild_id=? AND user_id=?",
                        (ctx.guild.id, int(row["user_id"]))
                    )
        await self.bot.db.connection.commit()

        await send_modlog(
            self.bot, ctx.guild, "Sourdine générale retirée",
            f"Modérateur : {ctx.author.mention}\nMembres démutes : {removed}\nÉchecs : {failed}"
        )
        if failed:
            message = f"Le démute de **{removed}** membre(s) a été effectué. Impossible de retirer le mute de **{failed}** membre(s)."
        elif removed:
            message = "Tous les membres ont été unmute."
        else:
            message = "Aucun membre n'était mute."
        await ctx.send(view=V2Panel(
            "Unmuteall terminé",
            message
        ), allowed_mentions=discord.AllowedMentions.none())

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel):
        role = self._mute_role(channel.guild)
        if role is None:
            return
        try:
            await self._configure_channel(channel, role)
        except discord.HTTPException:
            logging.exception("Impossible d'appliquer les permissions Muted au nouveau salon %s", channel.id)

    @tasks.loop(seconds=15)
    async def expiry_loop(self):
        now = int(time.time())
        async with self.bot.db.connection.execute(
            "SELECT guild_id, user_id FROM temp_mutes WHERE expires_at <= ?", (now,)
        ) as cursor:
            expired = await cursor.fetchall()
        for row in expired:
            guild = self.bot.get_guild(int(row["guild_id"]))
            if guild is not None:
                member = guild.get_member(int(row["user_id"]))
                role = self._mute_role(guild)
                if member is not None and role is not None and role in member.roles:
                    try:
                        await member.remove_roles(role, reason="Fin automatique du TempMute")
                    except discord.HTTPException:
                        logging.exception("Échec du retrait automatique du rôle Muted")
                        continue
            await self.bot.db.connection.execute(
                "DELETE FROM temp_mutes WHERE guild_id=? AND user_id=? AND expires_at <= ?",
                (int(row["guild_id"]), int(row["user_id"]), now),
            )
        if expired:
            await self.bot.db.connection.commit()

    @expiry_loop.before_loop
    async def before_expiry_loop(self):
        await self.bot.wait_until_ready()


async def setup(bot: commands.Bot):
    await bot.add_cog(Mute(bot))
