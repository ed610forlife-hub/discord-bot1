from __future__ import annotations

import discord
from discord.ext import commands

from core.ui import V2Panel
from core.welcome import render_welcome_message


class Community(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        cfg = await self.bot.db.get_welcome(member.guild.id)
        if not cfg or not cfg.get("channel_id"):
            return
        channel = member.guild.get_channel(int(cfg["channel_id"]))
        if not isinstance(channel, discord.TextChannel):
            return
        template = str(cfg.get("message") or "Bienvenue {MemberMention} sur {ServerName} !")
        message = render_welcome_message(template, member)[:2000]
        allowed_mentions = discord.AllowedMentions(
            users=[member] if "{MemberMention}" in template or "{member}" in template else False,
            roles=False, everyone=False, replied_user=False,
        )
        try:
            # Envoi en texte brut : aucun embed ni composant visuel.
            await channel.send(content=message, allowed_mentions=allowed_mentions)
        except (discord.Forbidden, discord.HTTPException):
            pass

    @commands.command(name="avatar", aliases=["pic"])
    async def avatar(self, ctx: commands.Context, member: discord.Member | None = None):
        user = member or ctx.author
        await ctx.send(view=V2Panel("Avatar", f"[Ouvrir l'avatar de {user}]({user.display_avatar.url})"))

    @commands.command(name="banner")
    async def banner(self, ctx: commands.Context, member: discord.Member | None = None):
        user = member or ctx.author
        fetched = await self.bot.fetch_user(user.id)
        if not fetched.banner:
            await ctx.send(view=V2Panel("Bannière", "Cet utilisateur n'a pas de bannière publique."))
            return
        await ctx.send(view=V2Panel("Bannière", f"[Ouvrir la bannière de {user}]({fetched.banner.url})"))

    @commands.command(name="say")
    @commands.guild_only()
    async def say(self, ctx: commands.Context, channel: discord.TextChannel, *, message: str):
        if not (ctx.author.guild_permissions.manage_messages or ctx.author.id == ctx.guild.owner_id):
            await ctx.send(view=V2Panel("Accès refusé", "Il faut la permission Gérer les messages."))
            return
        if len(message) > 1900:
            await ctx.send(view=V2Panel("Message trop long", "Limite : 1900 caractères."))
            return
        await channel.send(message)
        try:
            await ctx.message.delete()
        except discord.HTTPException:
            pass


    @commands.command(name="poll")
    @commands.guild_only()
    async def poll(self, ctx: commands.Context, *, question: str):
        if len(question) > 1500:
            await ctx.send(view=V2Panel("Sondage trop long", "Limite : 1500 caractères."))
            return
        message = await ctx.send(view=V2Panel("Sondage", f"**{question}**\\n\\nRéagis avec 👍 ou 👎."))
        try:
            await message.add_reaction("👍")
            await message.add_reaction("👎")
        except discord.HTTPException:
            pass

    @commands.command(name="suggest")
    @commands.guild_only()
    async def suggest(self, ctx: commands.Context, *, idea: str):
        if len(idea) > 1500:
            await ctx.send(view=V2Panel("Suggestion trop longue", "Limite : 1500 caractères."))
            return
        await ctx.send(view=V2Panel("Nouvelle suggestion", f"Proposée par {ctx.author.mention}\\n\\n{idea}"))
        try:
            await ctx.message.delete()
        except discord.HTTPException:
            pass


async def setup(bot: commands.Bot):
    await bot.add_cog(Community(bot))
