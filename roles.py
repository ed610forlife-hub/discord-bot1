from __future__ import annotations

import discord
from discord.ext import commands

from core.permissions import permission_level
from core.ui import V2Panel


class RoleTools(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    def _can_manage(self, ctx: commands.Context, role: discord.Role) -> bool:
        return (ctx.author.id == ctx.guild.owner_id or
                (role < ctx.author.top_role and role < ctx.guild.me.top_role))

    @commands.command(name="addrole", aliases=["roleadd"])
    @permission_level(5)
    @commands.guild_only()
    async def addrole(self, ctx: commands.Context, member: discord.Member, role: discord.Role):
        if not self._can_manage(ctx, role):
            await ctx.send(view=V2Panel("Action refusée", "Hiérarchie de rôles insuffisante."))
            return
        await member.add_roles(role, reason=f"Ajouté par {ctx.author}")
        await ctx.send(view=V2Panel("Rôle ajouté", f"{role.mention} ajouté à {member.mention}."))

    @commands.command(name="removerole", aliases=["role-remove"])
    @permission_level(5)
    @commands.guild_only()
    async def removerole(self, ctx: commands.Context, member: discord.Member, role: discord.Role):
        if not self._can_manage(ctx, role):
            await ctx.send(view=V2Panel("Action refusée", "Hiérarchie de rôles insuffisante."))
            return
        await member.remove_roles(role, reason=f"Retiré par {ctx.author}")
        await ctx.send(view=V2Panel("Rôle retiré", f"{role.mention} retiré à {member.mention}."))

    @commands.command(name="create")
    @permission_level(8)
    @commands.guild_only()
    async def create_role(self, ctx: commands.Context, *, name: str):
        role = await ctx.guild.create_role(name=name[:100], reason=f"Créé par {ctx.author}")
        await ctx.send(view=V2Panel("Rôle créé", f"{role.mention} a été créé."))

    @commands.command(name="deleterole")
    @permission_level(8)
    @commands.guild_only()
    async def delete_role(self, ctx: commands.Context, role: discord.Role):
        if not self._can_manage(ctx, role):
            await ctx.send(view=V2Panel("Action refusée", "Je ne peux pas gérer ce rôle à cause de sa position."))
            return
        name = role.name
        await role.delete(reason=f"Supprimé par {ctx.author}")
        await ctx.send(view=V2Panel("Rôle supprimé", f"Le rôle **{name}** a été supprimé."))

    @commands.command(name="rolecolor")
    @permission_level(7)
    @commands.guild_only()
    async def rolecolor(self, ctx: commands.Context, role: discord.Role, color: str):
        if not self._can_manage(ctx, role):
            await ctx.send(view=V2Panel("Action refusée", "Hiérarchie de rôles insuffisante."))
            return
        value = color.removeprefix("#")
        if len(value) != 6 or any(c not in "0123456789abcdefABCDEF" for c in value):
            await ctx.send(view=V2Panel("Couleur invalide", "Utilise un code hexadécimal comme `#5865F2`."))
            return
        await role.edit(colour=discord.Colour(int(value, 16)), reason=f"Couleur modifiée par {ctx.author}")
        await ctx.send(view=V2Panel("Couleur modifiée", f"Couleur de {role.mention} mise à jour."))

    @commands.command(name="rolelist")
    @permission_level(2)
    @commands.guild_only()
    async def rolelist(self, ctx: commands.Context):
        lines = [f"• {r.mention} · {len(r.members)} membre(s)" for r in reversed(ctx.guild.roles) if r != ctx.guild.default_role]
        body = "\n".join(lines[:60]) or "Aucun rôle."
        await ctx.send(view=V2Panel("Liste des rôles", body))


async def setup(bot: commands.Bot):
    await bot.add_cog(RoleTools(bot))
