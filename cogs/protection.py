from __future__ import annotations

from collections import defaultdict, deque
from time import monotonic
from datetime import timedelta

import discord
from discord.ext import commands

from core.modlog import send_modlog
from core.permissions import permission_level
from core.ui import V2Panel


class Protection(commands.Cog):
    """Protection événementielle légère : aucun polling ou tâche permanente."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.message_times: dict[tuple[int, int], deque[float]] = defaultdict(deque)
        self.recent_actions: dict[tuple[int, int], float] = {}
        self.enabled_cache: dict[int, bool] = {}

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.guild is None or message.author.bot or not isinstance(message.author, discord.Member):
            return
        enabled = self.enabled_cache.get(message.guild.id)
        if enabled is None:
            settings = await self.bot.db.get_settings(message.guild.id)
            enabled = bool(settings.get("anti_spam_enabled"))
            self.enabled_cache[message.guild.id] = enabled
        if not enabled:
            return
        settings = await self.bot.db.get_settings(message.guild.id)
        if await self.bot.is_owner(message.author):
            return
        key = (message.guild.id, message.author.id)
        now = monotonic()
        timestamps = self.message_times[key]
        window = int(settings.get("anti_spam_window", 8))
        limit = int(settings.get("anti_spam_limit", 6))
        while timestamps and now - timestamps[0] > window:
            timestamps.popleft()
        timestamps.append(now)
        if len(timestamps) < limit:
            return
        # Évite de répéter les sanctions sur chaque message du même burst.
        if now - self.recent_actions.get(key, 0) < 30:
            return
        self.recent_actions[key] = now
        try:
            await message.author.timeout(discord.utils.utcnow() + timedelta(minutes=1), reason="Anti-spam automatique")
            await send_modlog(self.bot, message.guild, "Anti-spam déclenché",
                              f"Membre : {message.author.mention}\nSalon : {message.channel.mention}\nAction : timeout 1 minute")
        except (discord.Forbidden, discord.HTTPException):
            return



async def setup(bot: commands.Bot):
    await bot.add_cog(Protection(bot))
