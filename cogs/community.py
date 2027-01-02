from __future__ import annotations

import discord
import json
from discord.ext import commands

from core.ui import V2Panel
from core.permissions import permission_level
from core.welcome import render_welcome_message


class Community(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        cfg = await self.bot.db.get_welcome(member.guild.id)
        if not cfg:
            return

        role_id = cfg.get("member_role_id")
        if role_id:
            role = member.guild.get_role(int(role_id))
            if role and role < member.guild.me.top_role:
                try:
                    await member.add_roles(role, reason="Attribution automatique du rôle membre")
                except (discord.Forbidden, discord.HTTPException):
                    pass

        if cfg.get("dm_enabled"):
            dm_template = str(cfg.get("dm_message") or "Bienvenue sur {ServerName}, {MemberName} !")
            dm_content = render_welcome_message(dm_template, member)[:2000]
            try:
                await member.send(dm_content, allowed_mentions=discord.AllowedMentions.none())
            except (discord.Forbidden, discord.HTTPException):
                pass

        channel_id = cfg.get("channel_id")
        if not channel_id:
            return
        channel = member.guild.get_channel(int(channel_id))
        if not isinstance(channel, discord.TextChannel):
            return

        ghostping_count = max(0, min(int(cfg.get("ghostping_count") or 0), 5))
        try:
            ghostping_channel_ids = [int(value) for value in json.loads(cfg.get("ghostping_channel_ids") or "[]")][:5]
        except (TypeError, ValueError, json.JSONDecodeError):
            ghostping_channel_ids = []
        ghostping_channels = []
        for ghost_channel_id in ghostping_channel_ids:
            ghost_channel = member.guild.get_channel(ghost_channel_id)
            if isinstance(ghost_channel, discord.TextChannel):
                ghostping_channels.append(ghost_channel)
        # Backward compatibility: if no dedicated ghostping channels were selected,
        # use the configured welcome channel as before.
        if not ghostping_channels:
            ghostping_channels = [channel]
        for ghost_channel in ghostping_channels:
            for _ in range(ghostping_count):
                try:
                    ghostping = await ghost_channel.send(
                        content=member.mention,
                        allowed_mentions=discord.AllowedMentions(users=[member], roles=False, everyone=False)
                    )
                    await ghostping.delete(delay=2)
                except (discord.Forbidden, discord.HTTPException):
                    break

        template = str(cfg.get("message") or "Bienvenue {MemberMention} sur {ServerName} !")
        content = render_welcome_message(template, member)[:2000]
        allowed_mentions = discord.AllowedMentions(
            users=[member] if "{MemberMention}" in template or "{member}" in template else False,
            roles=False, everyone=False, replied_user=False,
        )
        try:
            sent = await channel.send(content=content, allowed_mentions=allowed_mentions)
            delete_after = int(cfg.get("delete_after") or 0)
            if delete_after > 0:
                await sent.delete(delay=min(delete_after, 86400))
        except (discord.Forbidden, discord.HTTPException):
            pass

    @commands.command(name="avatar", aliases=["pic"])
    async def avatar(self, ctx: commands.Context, member: discord.Member | None = None):
        user = member or ctx.author
        embed = discord.Embed(
            colour=discord.Colour.from_rgb(76, 0, 0)
        )
        embed.title = f"<:communaute:1576003444232290338> Profil de {discord.utils.escape_markdown(user.display_name)}"\n        embed.set_author(name=user.display_name)
        embed.set_image(url=user.display_avatar.with_size(1024).url)
        await ctx.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())

    @commands.command(name="mp", help="Envoie un message privé à un membre au nom du bot.")
    @commands.guild_only()
    @permission_level(3)
    async def mp(self, ctx: commands.Context, member: discord.Member, *, message: str):
        message = message.strip()
        if not message:
            await ctx.send(view=V2Panel("Message vide", "Écris le message que le bot doit envoyer. Exemple : `+dm @membre Ton message ici`."))
            return
        try:
            await member.send(message, allowed_mentions=discord.AllowedMentions.none())
        except discord.Forbidden:
            await ctx.send(view=V2Panel("Message non envoyé", f"Je n’ai pas pu envoyer le message privé à **{discord.utils.escape_markdown(member.display_name)}**. Ses messages privés sont peut-être fermés, ou le bot est bloqué."))
            return
        except discord.HTTPException:
            await ctx.send(view=V2Panel("Erreur d'envoi", "Discord n’a pas accepté l’envoi du message privé. Vérifie que le destinataire peut recevoir des messages privés, puis réessaie."))
            return
        await ctx.send(view=V2Panel("Message privé envoyé", f"Ton message privé a bien été envoyé à **{discord.utils.escape_markdown(member.display_name)}**."))

    @commands.command(name="banner")
    async def banner(self, ctx: commands.Context, member: discord.Member | None = None):
        user = member or ctx.author
        fetched = await self.bot.fetch_user(user.id)
        if not fetched.banner:
            await ctx.send(view=V2Panel("Bannière", "Cet utilisateur n’a pas de bannière accessible publiquement sur Discord."))
            return
        await ctx.send(view=V2Panel("Bannière", f"[Ouvrir la bannière de {user}]({fetched.banner.url})"))

    @commands.command(name="say")
    @commands.guild_only()
    async def say(self, ctx: commands.Context, *, content: str):
        content = content.strip()
        if not content:
            await ctx.send(view=V2Panel("Utilisation", f"Pour envoyer un message dans le salon actuel, utilise `{ctx.prefix}say <message>`. Pour choisir un autre salon, utilise `{ctx.prefix}say #salon <message>`."))
            return

        # Le salon est facultatif : sans salon au début, le message part dans le salon actuel.
        channel = ctx.channel
        parts = content.split(maxsplit=1)
        if len(parts) == 2:
            target = parts[0]
            channel_match = None
            if target.startswith("<#") and target.endswith(">"):
                raw_id = target[2:-1]
                if raw_id.isdigit():
                    channel_match = ctx.guild.get_channel(int(raw_id))
            elif target.isdigit():
                channel_match = ctx.guild.get_channel(int(target))
            else:
                channel_match = discord.utils.get(ctx.guild.text_channels, name=target.lstrip("#"))

            if isinstance(channel_match, discord.TextChannel):
                channel = channel_match
                content = parts[1]

        if not content:
            await ctx.send(view=V2Panel("Utilisation", f"Pour envoyer un message dans le salon actuel, utilise `{ctx.prefix}say <message>`. Pour choisir un autre salon, utilise `{ctx.prefix}say #salon <message>`."))
            return
        if len(content) > 1900:
            await ctx.send(view=V2Panel("Message trop long", "Ton message dépasse la limite de 1 900 caractères. Raccourcis-le puis relance la commande."))
            return

        try:
            await channel.send(content, allowed_mentions=discord.AllowedMentions.none())
        except discord.Forbidden:
            await ctx.send(view=V2Panel("Permission manquante", "Le bot n’a pas accès à l’envoi de messages dans ce salon. Vérifie les permissions du salon et le rôle du bot."))
            return
        except discord.HTTPException:
            await ctx.send(view=V2Panel("Erreur", "Discord a refusé l’envoi du message. Vérifie que le bot peut écrire dans ce salon et réessaie."))
            return

        try:
            await ctx.message.delete()
        except discord.HTTPException:
            pass

    @commands.command(name="poll")
    @commands.guild_only()
    async def poll(self, ctx: commands.Context, *, question: str):
        if len(question) > 1500:
            await ctx.send(view=V2Panel("Sondage trop long", "Ton texte dépasse la limite de 1 500 caractères. Raccourcis-le, puis relance la commande."))
            return
        message = await ctx.send(view=V2Panel("Sondage", f"**{question}**\\n\\nVote avec 👍 pour oui ou 👎 pour non."))
        try:
            await message.add_reaction("👍")
            await message.add_reaction("👎")
        except discord.HTTPException:
            pass

    @commands.command(name="suggest")
    @commands.guild_only()
    async def suggest(self, ctx: commands.Context, *, idea: str):
        if len(idea) > 1500:
            await ctx.send(view=V2Panel("Suggestion trop longue", "Ton texte dépasse la limite de 1 500 caractères. Raccourcis-le, puis relance la commande."))
            return
        await ctx.send(view=V2Panel("Nouvelle suggestion", f"Nouvelle proposition de {ctx.author.mention}\\n\\n{idea}"))
        try:
            await ctx.message.delete()
        except discord.HTTPException:
            pass


async def setup(bot: commands.Bot):
    await bot.add_cog(Community(bot))
