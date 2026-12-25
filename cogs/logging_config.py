from __future__ import annotations

import discord
from discord.ext import commands

from core.permissions import permission_level
from core.ui import V2Panel


class LoggingConfig(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="setmodlog", aliases=["modlog"])
    @permission_level(8)
    @commands.guild_only()
    async def setmodlog(self, ctx: commands.Context, channel: discord.TextChannel | None = None):
        await self.bot.db.set_modlog(ctx.guild.id, channel.id if channel else None)
        if channel:
            await ctx.send(view=V2Panel("Salon de logs configuré", f"Les événements de modération seront envoyés dans {channel.mention}."))
        else:
            await ctx.send(view=V2Panel("Logs désactivés", "Le salon de logs de modération a été désactivé."))


async def setup(bot: commands.Bot):
    await bot.add_cog(LoggingConfig(bot))
