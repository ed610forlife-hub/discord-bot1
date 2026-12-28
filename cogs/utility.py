from __future__ import annotations

import discord
from discord.ext import commands

from core.ui import HelpPanel, PANEL_ONLY_COMMANDS, V2Panel
from cogs.management import HELP_DESCRIPTIONS



async def make_accessible_help_categories(bot: commands.Bot, ctx: commands.Context):
    """Retourne uniquement les commandes dont les vérifications d'accès passent pour cet utilisateur."""
    groups: dict[str, list[str]] = {}
    labels = {
        "moderation": "Modération", "mute": "Modération",
        "giveaways": "Giveaways", "logging_config": "Journalisation",
        "protection": "Protection", "advanced_protection": "Protection avancée",
        "configuration": "Configuration", "roles": "Gestion des rôles",
        "community": "Communauté", "tickets": "Tickets",
        "backup": "Sauvegardes", "utility": "Utilitaires",
        "management": "Gestion du bot", "profile_settings": "Profil et présence",
        "settings_extra": "Configuration globale", "automoderation": "Automodération",
        "logging_events": "Journalisation", "ai": "Assistant IA",
    }
    for command in bot.walk_commands():
        if command.hidden or command.qualified_name in PANEL_ONLY_COMMANDS:
            continue
        try:
            if not await command.can_run(ctx):
                continue
        except commands.CommandError:
            continue
        module = command.cog.__class__.__module__.rsplit(".", 1)[-1] if command.cog else "other"
        category = labels.get(module, "Autres commandes")
        signature = command.signature.strip()
        invocation = f"{ctx.prefix}{command.qualified_name}" + (f" {signature}" if signature else "")
        description = (command.help or command.brief or command.short_doc
                       or HELP_DESCRIPTIONS.get(command.qualified_name)
                       or HELP_DESCRIPTIONS.get(command.name)
                       or "Commande disponible.")
        description = " ".join(description.strip().split())
        if len(description) > 90:
            description = description[:87].rstrip() + "..."
        aliases = " · Alias : " + ", ".join(ctx.prefix + alias for alias in command.aliases) if command.aliases else ""
        groups.setdefault(category, []).append(
            f"**{ctx.prefix}{command.qualified_name}** · {description} · `{invocation}`{aliases}"
        )
    return [(category, sorted(entries)) for category, entries in groups.items()]


class Utility(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="ping")
    async def ping(self, ctx: commands.Context):
        await ctx.send(view=V2Panel("Latence", f"Gateway : **{round(self.bot.latency * 1000)} ms**"))

    @commands.command(name="botinfo")
    async def botinfo(self, ctx: commands.Context):
        await ctx.send(view=V2Panel("Informations du bot",
            f"**Nom :** {self.bot.user}\n**Serveurs :** {len(self.bot.guilds)}\n"
            f"**Utilisateurs visibles :** {sum(g.member_count or 0 for g in self.bot.guilds)}\n"
            f"**discord.py :** {discord.__version__}"))

    @commands.command(name="invite")
    async def invite(self, ctx: commands.Context):
        url = discord.utils.oauth_url(self.bot.user.id, permissions=discord.Permissions(
            view_channel=True, send_messages=True, read_message_history=True,
            manage_messages=True, moderate_members=True, kick_members=True, ban_members=True,
            manage_roles=True, manage_channels=True, manage_nicknames=True, view_audit_log=True))
        await ctx.send(view=V2Panel("Inviter le bot", f"[Ouvrir le lien d'invitation]({url})"))

    @commands.command(name="help")
    async def help(self, ctx: commands.Context):
        categories = await make_accessible_help_categories(self.bot, ctx)
        await ctx.send(view=HelpPanel(ctx, categories))


    @commands.command(name="emojilist")
    @commands.guild_only()
    async def emojilist(self, ctx: commands.Context):
        emojis = [str(e) for e in ctx.guild.emojis]
        body = " ".join(emojis[:80]) or "Aucun emoji personnalisé."
        await ctx.send(view=V2Panel(f"Emojis du serveur · {len(emojis)}", body))

    @commands.command(name="emojiinfo")
    @commands.guild_only()
    async def emojiinfo(self, ctx: commands.Context, emoji: discord.Emoji):
        await ctx.send(view=V2Panel("Informations emoji",
            f"**Nom :** {emoji.name}\\n**ID :** `{emoji.id}`\\n**Animé :** {emoji.animated}\\n**Géré :** {emoji.managed}"))

    @commands.command(name="randommember")
    @commands.guild_only()
    async def randommember(self, ctx: commands.Context):
        import random
        candidates = [m for m in ctx.guild.members if not m.bot]
        if not candidates:
            await ctx.send(view=V2Panel("Aucun membre", "Aucun membre humain disponible dans le cache."))
            return
        member = random.choice(candidates)
        await ctx.send(view=V2Panel("Membre aléatoire", f"Le tirage désigne {member.mention}."))

    @commands.command(name="memberid")
    @commands.guild_only()
    async def memberid(self, ctx: commands.Context, member: discord.Member):
        await ctx.send(view=V2Panel("Identifiant utilisateur", f"{member.mention} : `{member.id}`"))

    @commands.command(name="roleid")
    @commands.guild_only()
    async def roleid(self, ctx: commands.Context, role: discord.Role):
        await ctx.send(view=V2Panel("Identifiant du rôle", f"{role.mention} : `{role.id}`"))

    @commands.command(name="channelid")
    @commands.guild_only()
    async def channelid(self, ctx: commands.Context, channel: discord.TextChannel | None = None):
        target = channel or ctx.channel
        await ctx.send(view=V2Panel("Identifiant du salon", f"{target.mention} : `{target.id}`"))


    @commands.command(name="servercreated")
    @commands.guild_only()
    async def servercreated(self, ctx: commands.Context):
        await ctx.send(view=V2Panel("Date de création", discord.utils.format_dt(ctx.guild.created_at, "F")))

    @commands.command(name="onlinecount")
    @commands.guild_only()
    async def onlinecount(self, ctx: commands.Context):
        online = sum(1 for m in ctx.guild.members if m.status != discord.Status.offline)
        await ctx.send(view=V2Panel("Membres en ligne", f"**{online}** membre(s) en ligne ou absent(s) dans le cache."))

    @commands.command(name="botcount")
    @commands.guild_only()
    async def botcount(self, ctx: commands.Context):
        count = sum(1 for m in ctx.guild.members if m.bot)
        await ctx.send(view=V2Panel("Nombre de bots", f"**{count}** bot(s) en cache sur ce serveur."))

    @commands.command(name="topmembers")
    @commands.guild_only()
    async def topmembers(self, ctx: commands.Context):
        members = sorted((m for m in ctx.guild.members if not m.bot),
                         key=lambda m: (len(m.roles), m.joined_at or m.created_at), reverse=True)[:10]
        body = "\\n".join(f"{i}. {m.mention} · {len(m.roles)-1} rôle(s)" for i, m in enumerate(members, 1))
        await ctx.send(view=V2Panel("Membres avec le plus de rôles", body or "Aucun membre en cache."))


    @commands.command(name="serverowner")
    @commands.guild_only()
    async def serverowner(self, ctx: commands.Context):
        owner = ctx.guild.get_member(ctx.guild.owner_id)
        await ctx.send(view=V2Panel("Propriétaire du serveur",
            f"{owner.mention if owner else f'ID `{ctx.guild.owner_id}`'}"))

    @commands.command(name="memberroles")
    @commands.guild_only()
    async def memberroles(self, ctx: commands.Context, member: discord.Member | None = None):
        target = member or ctx.author
        roles = [r.mention for r in reversed(target.roles) if r != ctx.guild.default_role]
        await ctx.send(view=V2Panel(f"Rôles de {target.display_name}",
            "\\n".join(roles[:50]) or "Aucun rôle attribué."))

    @commands.command(name="mypermissions")
    @commands.guild_only()
    async def mypermissions(self, ctx: commands.Context):
        perms = ctx.author.guild_permissions
        active = [name.replace("_", " ").title() for name, value in perms if value]
        await ctx.send(view=V2Panel("Tes permissions Discord",
            ", ".join(active[:60]) or "Aucune permission spéciale."))


async def setup(bot: commands.Bot):
    await bot.add_cog(Utility(bot))
