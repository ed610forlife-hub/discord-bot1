from __future__ import annotations

import os
import logging

import discord
from discord.ext import commands
from dotenv import load_dotenv

from core.database import Database
from core.ui import V2Panel

load_dotenv()
logging.basicConfig(level=logging.INFO)

TOKEN = os.getenv("DISCORD_TOKEN")
PREFIX = os.getenv("BOT_PREFIX", "&")
OWNER_ID = int(os.getenv("BOT_OWNER_ID", "0") or 0)

if not TOKEN or TOKEN == "COLLE_TON_TOKEN_ICI":
    raise RuntimeError("Ajoute ton token Discord dans le fichier .env")

intents = discord.Intents.default()
intents.guilds = True
intents.members = True
intents.presences = True
intents.messages = True
intents.reactions = True
intents.message_content = True


async def dynamic_prefix(bot, message):
    if message.guild is None or not hasattr(bot, "db") or bot.db.connection is None:
        return commands.when_mentioned_or(getattr(bot, "main_prefix", PREFIX))(bot, message)
    cached = bot.prefix_cache.get(message.guild.id)
    if cached is None:
        async with bot.db.connection.execute("SELECT prefix FROM guild_settings WHERE guild_id=?", (message.guild.id,)) as cur:
            row = await cur.fetchone()
        cached = row["prefix"] if row else getattr(bot, "main_prefix", PREFIX)
        bot.prefix_cache[message.guild.id] = cached
    return commands.when_mentioned_or(cached, getattr(bot, "main_prefix", PREFIX))(bot, message)


class ManagementBot(commands.Bot):
    def __init__(self):
        super().__init__(
            command_prefix=dynamic_prefix, intents=intents, help_command=None,
            owner_id=OWNER_ID if OWNER_ID else None,
            allowed_mentions=discord.AllowedMentions.none(),
        )
        self.db = Database(os.getenv("DATABASE_PATH", "bot.db"))
        self.prefix_cache: dict[int, str] = {}

    async def setup_hook(self):
        await self.db.connect()
        for extension in ("cogs.management", "cogs.moderation", "cogs.logging_config", "cogs.automoderation", "cogs.protection",
                    "cogs.advanced_protection", "cogs.automatic_channels", "cogs.antiraid_panel", "cogs.profile_settings", "cogs.configuration", "cogs.roles",
                    "cogs.community", "cogs.tickets", "cogs.backup", "cogs.utility",
                    "cogs.giveaways", "cogs.mute", "cogs.logging_events", "cogs.support", "cogs.settings_extra"):
            await self.load_extension(extension)

    async def close(self):
        await self.db.close()
        await super().close()

    async def on_ready(self):
        logging.info("Connecté en tant que %s (%s)", self.user, self.user.id)

    async def on_command_error(self, ctx: commands.Context, error: commands.CommandError):
        if isinstance(error, commands.CommandNotFound):
            return
        if isinstance(error, commands.CommandOnCooldown):
            await ctx.send(view=V2Panel(
                "Patiente un instant",
                f"Cette commande vient d'être utilisée. Tu pourras la relancer dans **{error.retry_after:.1f} seconde(s)**."
            ))
            return
        if isinstance(error, commands.CheckFailure):
            await ctx.send(view=V2Panel(
                "Commande indisponible",
                "Tu n'as pas le niveau d'accès nécessaire pour utiliser cette commande. Si tu penses que c'est une erreur, contacte un administrateur."
            ))
            return

        command = ctx.command
        if isinstance(error, commands.MissingRequiredArgument) or isinstance(error, commands.BadArgument):
            if command is not None:
                usage = f"{ctx.clean_prefix}{command.qualified_name}"
                if command.signature:
                    usage += f" {command.signature}"
                help_text = command.help or command.brief or "Suis le format indiqué ci-dessous pour utiliser cette commande."
                body = (
                    f"**Comment l'utiliser**\n{help_text}\n\n"
                    f"**Format attendu**\n`{usage}`\n\n"
                    "Vérifie les mentions, les nombres et les options, puis réessaie."
                )
            else:
                body = "Vérifie les informations fournies et réessaie."
            await ctx.send(view=V2Panel("Comment utiliser cette commande", body))
            return

        if isinstance(error, commands.NoPrivateMessage):
            await ctx.send(view=V2Panel("Utilisation sur un serveur", "Cette commande doit être utilisée dans un serveur Discord, pas en message privé."))
            return
        if isinstance(error, commands.DisabledCommand):
            await ctx.send(view=V2Panel("Commande désactivée", "Cette commande est temporairement indisponible."))
            return

        original = getattr(error, "original", error)
        logging.exception("Erreur de commande", exc_info=original)
        await ctx.send(view=V2Panel(
            "La commande n'a pas abouti",
            "Une erreur inattendue a empêché son exécution. Réessaie dans un instant. Si le problème continue, préviens un administrateur."
        ))


bot = ManagementBot()
bot.run(TOKEN)
