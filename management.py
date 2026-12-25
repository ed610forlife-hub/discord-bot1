from __future__ import annotations

import discord
from discord.ext import commands

from core.permissions import PERMISSION_COMMANDS, get_member_level, permission_level
from core.ui import PermissionsPanel, V2Panel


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
        visible = []
        for permission, names in PERMISSION_COMMANDS.items():
            if permission <= level and names:
                for name in names:
                    # N'affiche que les commandes réellement chargées dans le bot.
                    if self.bot.get_command(name) is not None:
                        visible.append(f"`{name}`")
        body = (
            f"Niveau de permission : **{level}/9**\n\n"
            + (", ".join(visible) if visible else "Aucune commande configurée pour ce niveau.")
            + "\n\nUtilise `&perms` pour consulter la répartition des permissions."
        )
        await ctx.send(view=V2Panel("Commandes accessibles", body))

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
