from __future__ import annotations

import discord
from discord.ext import commands

from core.permissions import permission_level
from core.ui import V2Panel


class Tickets(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="ticketsetup")
    @permission_level(8)
    @commands.guild_only()
    async def ticketsetup(self, ctx: commands.Context, category: discord.CategoryChannel,
                          support_role: discord.Role | None = None):
        await self.bot.db.set_ticket_config(ctx.guild.id, category.id, support_role.id if support_role else None)
        await ctx.send(view=V2Panel("Tickets configurés",
            f"Catégorie : **{category.name}**\nRôle support : {support_role.mention if support_role else 'Aucun'}"))

    @commands.command(name="ticket")
    @commands.guild_only()
    async def ticket(self, ctx: commands.Context, *, reason: str = "Aucun motif fourni"):
        cfg = await self.bot.db.get_ticket_config(ctx.guild.id)
        category = ctx.guild.get_channel(int(cfg["category_id"])) if cfg.get("category_id") else None
        if category is not None and not isinstance(category, discord.CategoryChannel):
            category = None
        number = await self.bot.db.next_ticket_number(ctx.guild.id)
        overwrites = {
            ctx.guild.default_role: discord.PermissionOverwrite(view_channel=False),
            ctx.author: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            ctx.guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True, read_message_history=True),
        }
        role = ctx.guild.get_role(int(cfg["support_role_id"])) if cfg.get("support_role_id") else None
        if role:
            overwrites[role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        channel = await ctx.guild.create_text_channel(
            name=f"ticket-{number:04d}", category=category, overwrites=overwrites,
            topic=f"Ticket de {ctx.author.id} · Motif : {reason[:500]}",
            reason=f"Ticket ouvert par {ctx.author}")
        await channel.send(view=V2Panel("Ticket ouvert",
            f"Demandeur : {ctx.author.mention}\nMotif : {reason}\n\nLe support pourra répondre ici. Utilise `&ticketclose` pour fermer."))
        await ctx.send(view=V2Panel("Ticket créé", f"Ton ticket a été créé. Tu peux accéder à ton espace privé ici : {channel.mention}."))

    @commands.command(name="ticketclose")
    @commands.guild_only()
    async def ticketclose(self, ctx: commands.Context):
        if not isinstance(ctx.channel, discord.TextChannel) or not ctx.channel.name.startswith("ticket-"):
            await ctx.send(view=V2Panel("Action impossible", "Cette commande fonctionne uniquement depuis un salon de ticket. Ouvre un ticket ou utilise-la dans le ticket concerné."))
            return
        if not (ctx.author.guild_permissions.manage_channels or ctx.author.id == ctx.guild.owner_id):
            topic = ctx.channel.topic or ""
            if str(ctx.author.id) not in topic:
                await ctx.send(view=V2Panel("Accès refusé", "Seule la personne qui a ouvert le ticket ou un membre de l’équipe de support peut le fermer."))
                return
        await ctx.send(view=V2Panel("Ticket fermé", "Le ticket est fermé. Le salon sera supprimé dans 5 secondes."))
        await ctx.channel.delete(delay=5, reason=f"Ticket fermé par {ctx.author}")


    def _is_ticket_staff(self, ctx: commands.Context) -> bool:
        return bool(ctx.author.guild_permissions.manage_channels or ctx.author.id == ctx.guild.owner_id)

    @commands.command(name="ticketadd")
    @commands.guild_only()
    async def ticketadd(self, ctx: commands.Context, member: discord.Member):
        if not isinstance(ctx.channel, discord.TextChannel) or not ctx.channel.name.startswith("ticket-") or not self._is_ticket_staff(ctx):
            await ctx.send(view=V2Panel("Accès refusé", "Cette action est réservée à l’équipe de support et doit être lancée depuis le ticket concerné."))
            return
        await ctx.channel.set_permissions(member, view_channel=True, send_messages=True, read_message_history=True)
        await ctx.send(view=V2Panel("Membre ajouté", f"{member.mention} a maintenant accès à ce ticket."))

    @commands.command(name="ticketremove")
    @commands.guild_only()
    async def ticketremove(self, ctx: commands.Context, member: discord.Member):
        if not isinstance(ctx.channel, discord.TextChannel) or not ctx.channel.name.startswith("ticket-") or not self._is_ticket_staff(ctx):
            await ctx.send(view=V2Panel("Accès refusé", "Cette action est réservée à l’équipe de support et doit être lancée depuis le ticket concerné."))
            return
        await ctx.channel.set_permissions(member, overwrite=None)
        await ctx.send(view=V2Panel("Membre retiré", f"{member.mention} ne peut plus accéder à ce ticket."))

    @commands.command(name="ticketrename")
    @commands.guild_only()
    async def ticketrename(self, ctx: commands.Context, *, name: str):
        if not isinstance(ctx.channel, discord.TextChannel) or not ctx.channel.name.startswith("ticket-") or not self._is_ticket_staff(ctx):
            await ctx.send(view=V2Panel("Accès refusé", "Cette action est réservée à l’équipe de support et doit être lancée depuis le ticket concerné."))
            return
        await ctx.channel.edit(name="ticket-" + name.lower().replace(" ", "-")[:85])
        await ctx.send(view=V2Panel("Ticket renommé", f"Le ticket porte maintenant le nom **{ctx.channel.name}**."))

    @commands.command(name="ticketclaim")
    @commands.guild_only()
    async def ticketclaim(self, ctx: commands.Context):
        if not isinstance(ctx.channel, discord.TextChannel) or not ctx.channel.name.startswith("ticket-") or not self._is_ticket_staff(ctx):
            await ctx.send(view=V2Panel("Accès refusé", "Cette action est réservée à l’équipe de support et doit être lancée depuis le ticket concerné."))
            return
        topic = ctx.channel.topic or ""
        if "Pris en charge par" in topic:
            await ctx.send(view=V2Panel("Ticket déjà pris", topic))
            return
        await ctx.channel.edit(topic=(topic + f" · Pris en charge par {ctx.author.id}")[:1024])
        await ctx.send(view=V2Panel("Ticket pris en charge", f"{ctx.author.mention} est désormais responsable du suivi de ce ticket."))

    @commands.command(name="tickettranscript")
    @commands.guild_only()
    async def tickettranscript(self, ctx: commands.Context):
        if not isinstance(ctx.channel, discord.TextChannel) or not ctx.channel.name.startswith("ticket-") or not self._is_ticket_staff(ctx):
            await ctx.send(view=V2Panel("Accès refusé", "Cette action est réservée à l’équipe de support et doit être lancée depuis le ticket concerné."))
            return
        import io
        lines = []
        async for message in ctx.channel.history(limit=500, oldest_first=True):
            content = message.content or "[contenu non textuel]"
            lines.append(f"[{message.created_at.isoformat()}] {message.author} ({message.author.id}): {content}")
        payload = "\\n".join(lines).encode("utf-8")
        await ctx.send(view=V2Panel("Transcript généré", f"La transcription du ticket est prête : **{len(lines)} message(s)** ont été exportés."),
                       file=discord.File(io.BytesIO(payload), filename=f"{ctx.channel.name}.txt"))


async def setup(bot: commands.Bot):
    await bot.add_cog(Tickets(bot))
