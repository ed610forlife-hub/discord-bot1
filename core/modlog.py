from __future__ import annotations

import discord
from core.ui import V2Panel


async def send_modlog(bot, guild: discord.Guild, title: str, body: str) -> None:
    settings = await bot.db.get_settings(guild.id)
    enabled = await bot.db.get_modlog_events(guild.id)
    event_key = "antiraid" if "raid" in title.lower() else "antinuke" if "nuke" in title.lower() else "sanctions"
    if not enabled.get(event_key, True):
        return
    channels = await bot.db.get_log_channels(guild.id)
    channel_id = (channels.get("antiraid") if event_key == "antiraid" else channels.get("mod")) or (settings.get("modlog_channel_id") if event_key != "antiraid" else None)
    if not channel_id:
        return
    channel = guild.get_channel(int(channel_id))
    if channel is None:
        return
    try:
        await channel.send(view=V2Panel(title, body))
    except (discord.Forbidden, discord.HTTPException):
        return
