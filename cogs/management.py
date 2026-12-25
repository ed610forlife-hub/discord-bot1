from __future__ import annotations

import discord\nfrom discord.ext import commands

from core.permissions import PERMISSION_COMMANDS, get_member_level, permission_level
from core.ui import HelpPanel, PermissionsPanel, V2Panel


def make_help_categories(bot: commands.Bot, level: int):
    groups: dict[str, list[str]] = {}
    labels = {
        "moderation": "Modération",
        "logging_config": "Journalisation",
        "protection": "Protection",
        "advanced_protection": "Protection avancée",
        "configuration": "Configuration",
        "roles": "Gestion des rôles",
        "community": "Communauté",
        "tickets": "Tickets",
        "backup": "Sauvegardes",
        "utility": "Utilitaires",
        "management": "Gestion du bot",
    }
    for command in bot.walk_commands():
        if command.hidden:
            continue
        root_name = command.qualified_name.split(" ")[0]
        required = next((lvl for lvl, names in PERMISSION_COMMANDS.items()
                         if root_name in names or command.name in names), 1)
        if required > level:
            continue
        module = command.cog.__class__.__module__.rsplit(".", 1)[-1] if command.cog else "other"
        category = labels.get(module, "Autres commandes")
        entry = f"**&{command.qualified_name}**"
        if command.short_doc:
            entry += f" : {command.short_doc}"
        groups.setdefault(category, []).append(entry)
    return [(name, sorted(lines)) for name, lines in groups.items()]


class Management(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="perms")
    @permission_level(1)
    async def perms(self, ctx: commands.Context):
        await ctx.send(view=PermissionsPanel(PERMISSION_COMMANDS))

    @commands.command(name="helpall")
    @permission_level(1)
    async def helpall(self, ctx: commands.Context):
        level = await get_member_level(ctx)
        await ctx.send(view=HelpPanel(ctx, make_help_categories(self.bot, level)))

    @commands.command(name="setpermrole")
    @permission_level(9)
    @commands.guild_only()
    async def setpermrole(self, ctx: commands.Context, level: int, role: discord.Role):
        if not 1 <= level <= 9:
            await ctx.send(view=V2Panel("Configuration impossible", "Le niveau doit être compris entre 1 et 9."))
            return
        await self.bot.db.set_role_level(ctx.guild.id, level, role.id)
        await ctx.send(view=V2Panel("Permission configurée", f"Le rôle {role.mention} est maintenant associé à la permission **{level}**."))


async def setup(bot: commands.Bot):
    await bot.add_cog(Management(bot))
