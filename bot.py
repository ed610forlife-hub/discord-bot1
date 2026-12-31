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
            # Évite qu'une route Discord bloquée par un rate limit immobilise une commande pendant des dizaines de minutes.
            max_ratelimit_timeout=30.0,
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
                "Un petit instant",
                f"Cette commande vient d’être utilisée. Patiente encore **{error.retry_after:.1f} seconde(s)** avant de la relancer."
            ))
            return

        if isinstance(error, commands.NotOwner):
            await ctx.send(view=V2Panel("Accès réservé", "Seul le propriétaire du bot peut utiliser cette commande. Les autres comptes ne peuvent pas accéder à cette action."))
            return

        if isinstance(error, commands.MissingPermissions):
            permissions = ", ".join(error.missing_permissions).replace("_", " ")
            await ctx.send(view=V2Panel(
                "Permission manquante",
                f"Ton compte ne possède pas la permission Discord **{permissions}**. Demande à un administrateur de te l’accorder avant de relancer la commande."
            ))
            return

        if isinstance(error, commands.BotMissingPermissions):
            permissions = ", ".join(error.missing_permissions).replace("_", " ")
            await ctx.send(view=V2Panel(
                "Le bot n'a pas les permissions nécessaires",
                f"Le bot a besoin de **{permissions}** pour effectuer cette action. Vérifie également que son rôle est placé assez haut dans la hiérarchie du serveur."
            ))
            return

        if isinstance(error, commands.CheckFailure):
            await ctx.send(view=V2Panel(
                "Tu ne peux pas utiliser cette commande",
                "Ton niveau d’accès actuel ne permet pas d’utiliser cette commande. Consulte les permissions du serveur ou demande à un administrateur de vérifier ton accès."
            ))
            return

        command = ctx.command
        conversion_errors = (
            commands.MissingRequiredArgument,
            commands.BadArgument,
            commands.MemberNotFound,
            commands.UserNotFound,
            commands.RoleNotFound,
            commands.ChannelNotFound,
            commands.EmojiNotFound,
            commands.BadUnionArgument,
            commands.TooManyArguments,
        )
        if isinstance(error, conversion_errors):
            if command is not None:
                usage = f"{ctx.clean_prefix}{command.qualified_name}"
                if command.signature:
                    usage += f" {command.signature}"
                from cogs.management import HELP_DESCRIPTIONS
                root_name = command.qualified_name.split()[0]
                help_text = command.help or command.brief or HELP_DESCRIPTIONS.get(command.qualified_name) or HELP_DESCRIPTIONS.get(root_name) or "Cette commande attend des paramètres précis. Suis la syntaxe ci-dessous et remplace chaque exemple par une mention, un nom ou un identifiant valide."
                body = (
                    f"**À quoi sert cette commande ?**\n{help_text}\n\n"
                    f"**Comment l'utiliser**\n`{usage}`\n\n"
                    "**Exemple** : reprends la syntaxe ci-dessus en remplaçant les éléments entre crochets par tes propres valeurs.\n\n"
                    "Pour une durée, utilise par exemple `30m`, `2h` ou `7d`. Pour un membre, un rôle ou un salon, utilise une mention ou un identifiant si le nom ne suffit pas."
                )
            else:
                body = "Je n’ai pas reconnu l’un des éléments indiqués. Vérifie les mentions, les identifiants et l’ordre des paramètres, puis relance la commande."
            await ctx.send(view=V2Panel("Voici comment utiliser la commande", body))
            return

        if isinstance(error, commands.NoPrivateMessage):
            await ctx.send(view=V2Panel("À utiliser dans un serveur", "Cette commande doit être lancée dans un serveur Discord. Ouvre le serveur concerné et exécute-la depuis un salon où le bot est présent."))
            return

        if isinstance(error, commands.DisabledCommand):
            await ctx.send(view=V2Panel("Commande indisponible", "Cette commande a été désactivée par la configuration du bot. Elle ne peut pas être exécutée pour le moment."))
            return

        original = getattr(error, "original", error)
        logging.exception("Erreur de commande", exc_info=original)
        await ctx.send(view=V2Panel(
            "Impossible de terminer l'action",
            "La commande a rencontré un problème inattendu et n’a pas pu aller jusqu’au bout. Réessaie dans quelques instants. Si l’erreur revient, transmets le nom de la commande à un administrateur pour qu’il consulte les journaux du bot."
        ))


bot = ManagementBot()
bot.run(TOKEN)
