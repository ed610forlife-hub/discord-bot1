from __future__ import annotations

import discord
from discord.ext import commands
from core.ui import V2Panel


class LoggingEvents(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def _send(self, guild, kind, title, body, event_key=None):
        if event_key:
            enabled = await self.bot.db.get_modlog_events(guild.id)
            if not enabled.get(event_key, True):
                return
        channels = await self.bot.db.get_log_channels(guild.id)
        channel = guild.get_channel(channels.get(kind, 0)) if channels.get(kind) else None
        if not isinstance(channel, discord.TextChannel):
            return
        try:
            await channel.send(view=V2Panel(title, body), allowed_mentions=discord.AllowedMentions.none())
        except (discord.Forbidden, discord.HTTPException):
            return

    async def _actor_reason(self, guild, action, target_id):
        try:
            async for entry in guild.audit_logs(limit=5, action=action):
                if getattr(entry.target, "id", None) == target_id and (discord.utils.utcnow() - entry.created_at).total_seconds() <= 15:
                    return f"{entry.user.mention} (`{entry.user.id}`)", entry.reason or "Aucun motif n’a été précisé dans le journal d’audit."
        except (discord.Forbidden, discord.HTTPException):
            pass
        return "Auteur non identifié", "Aucun motif n’a été précisé dans le journal d’audit."

    @commands.Cog.listener()
    async def on_message_delete(self, message):
        if message.guild is None or message.author.bot:
            return
        if await self.bot.db.is_log_excluded(message.guild.id, message.channel.id, "message"):
            return
        content = message.content or "[Ce message ne contenait pas de texte]"
        if message.attachments:
            content += "\nPièces jointes : " + ", ".join(a.filename for a in message.attachments)
        await self._send(message.guild, "message", "Un message a été supprimé",
            f"**Auteur :** {message.author.mention} (`{message.author.id}`)\n**Salon :** {message.channel.mention}\n**Contenu :**\n{discord.utils.escape_mentions(content)[:3000]}")

    @commands.Cog.listener()
    async def on_message_edit(self, before, after):
        if before.guild is None or before.author.bot or before.content == after.content:
            return
        if await self.bot.db.is_log_excluded(before.guild.id, before.channel.id, "message"):
            return
        await self._send(before.guild, "message", "Un message a été modifié",
            f"**Auteur :** {before.author.mention} (`{before.author.id}`)\n**Salon :** {before.channel.mention}\n**Avant :**\n{discord.utils.escape_mentions(before.content or '[Vide]')[:1400]}\n\n**Après :**\n{discord.utils.escape_mentions(after.content or '[Vide]')[:1400]}")

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        if before.channel == after.channel:
            return
        for channel in (before.channel, after.channel):
            if channel and await self.bot.db.is_log_excluded(member.guild.id, channel.id, "voice"):
                return
        if before.channel is None:
            title, action = "Un membre a rejoint un salon vocal", f"a rejoint {after.channel.mention}"
        elif after.channel is None:
            title, action = "Un membre a quitté un salon vocal", f"a quitté {before.channel.mention}"
        else:
            title, action = "Un membre a changé de salon vocal", f"a quitté {before.channel.mention} pour rejoindre {after.channel.mention}"
        await self._send(member.guild, "voice", title, f"**Membre :** {member.mention} (`{member.id}`)\n**Action :** {action}", "voice_disconnect" if after.channel is None else None)

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        if before.premium_since != after.premium_since:
            if after.premium_since is not None:
                await self._send(after.guild, "boost", "Le serveur reçoit un nouveau boost", f"{after.mention} booste maintenant le serveur. Merci !")
            else:
                await self._send(after.guild, "boost", "Un boost a été retiré", f"{after.mention} ne booste plus le serveur.")
        added = [r for r in after.roles if r not in before.roles and r != after.guild.default_role]
        removed = [r for r in before.roles if r not in after.roles and r != before.guild.default_role]
        if added or removed:
            actor, reason = await self._actor_reason(after.guild, discord.AuditLogAction.member_role_update, after.id)
            for role in added:
                await self._send(after.guild, "role", "Un rôle a été attribué", f"**Membre :** {after.mention}\n**Rôle :** {role.mention}\n**Par :** {actor}\n**Motif :** {reason}")
            for role in removed:
                await self._send(after.guild, "role", "Un rôle a été retiré", f"**Membre :** {after.mention}\n**Rôle :** {role.mention}\n**Par :** {actor}\n**Motif :** {reason}")


async def setup(bot):
    await bot.add_cog(LoggingEvents(bot))
