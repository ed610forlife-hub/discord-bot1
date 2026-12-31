from __future__ import annotations

import discord
from discord.ext import commands

from core.permissions import permission_level
from core.ui import V2Panel
from core.welcome import WelcomePanel


class Configuration(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="serverinfo", aliases=["server", "guildinfo"])
    @permission_level(1)
    @commands.guild_only()
    async def serverinfo(self, ctx: commands.Context):
        g = ctx.guild
        text_count = sum(isinstance(c, discord.TextChannel) for c in g.channels)
        voice_count = sum(isinstance(c, discord.VoiceChannel) for c in g.channels)
        body = (f"**Nom :** {g.name}\n**ID :** `{g.id}`\n**Membres :** {g.member_count}\n"
                f"**Salons :** {text_count} textuels · {voice_count} vocaux\n"
                f"**Rôles :** {len(g.roles)}\n**Créé le :** {discord.utils.format_dt(g.created_at, 'D')}")
        await ctx.send(view=V2Panel("Informations du serveur", body))

    @commands.command(name="userinfo", aliases=["user"])
    @permission_level(1)
    @commands.guild_only()
    async def userinfo(self, ctx: commands.Context, member: discord.Member | None = None):
        m = member or ctx.author
        roles = [r.mention for r in reversed(m.roles[1:])]
        body = (f"**Utilisateur :** {m.mention}\n**ID :** `{m.id}`\n"
                f"**Compte créé :** {discord.utils.format_dt(m.created_at, 'D')}\n"
                f"**A rejoint :** {discord.utils.format_dt(m.joined_at, 'D') if m.joined_at else 'Inconnu'}\n"
                f"**Rôles :** {', '.join(roles[:15]) if roles else 'Aucun'}")
        await ctx.send(view=V2Panel("Informations utilisateur", body))

    @commands.command(name="setwelcome")
    @permission_level(8)
    @commands.guild_only()
    async def setwelcome(self, ctx: commands.Context):
        config = await self.bot.db.get_welcome(ctx.guild.id)
        panel = WelcomePanel(self.bot, ctx.guild, ctx.author.id, config)
        panel.panel_message = await ctx.send(view=panel)

    @commands.command(name="removewelcome")
    @permission_level(8)
    @commands.guild_only()
    async def removewelcome(self, ctx: commands.Context):
        await self.bot.db.set_welcome(ctx.guild.id, None)
        await ctx.send(view=V2Panel("Bienvenue désactivée", "Les messages de bienvenue ne sont plus envoyés. Tu peux les réactiver en configurant à nouveau le salon et le texte d’accueil."))

    @commands.command(name="setprefix")
    @permission_level(9)
    @commands.guild_only()
    async def setprefix(self, ctx: commands.Context, prefix: str):
        if not 1 <= len(prefix) <= 10 or any(ch.isspace() for ch in prefix):
            await ctx.send(view=V2Panel("Préfixe invalide", "Le préfixe doit contenir entre 1 et 10 caractères, sans espace. Exemple : `!` ou `cb`."))
            return
        await self.bot.db.set_prefix(ctx.guild.id, prefix)
        self.bot.prefix_cache.pop(ctx.guild.id, None)
        await ctx.send(view=V2Panel("Préfixe modifié", f"C’est enregistré. Les commandes de ce serveur utilisent maintenant `{prefix}`."))

    @commands.command(name="roleinfo")
    @permission_level(1)
    @commands.guild_only()
    async def roleinfo(self, ctx: commands.Context, role: discord.Role):
        await ctx.send(view=V2Panel("Informations du rôle",
            f"**Rôle :** {role.mention}\n**ID :** `{role.id}`\n**Membres :** {len(role.members)}\n"
            f"**Couleur :** `{role.colour}`\n**Mentionnable :** {'Oui' if role.mentionable else 'Non'}"))

    @commands.command(name="lock")
    @permission_level(8)
    @commands.guild_only()
    async def lock(self, ctx: commands.Context, channel: discord.TextChannel | None = None):
        ch = channel or ctx.channel
        overwrite = ch.overwrites_for(ctx.guild.default_role)
        overwrite.send_messages = False
        await ch.set_permissions(ctx.guild.default_role, overwrite=overwrite, reason=f"Verrouillé par {ctx.author}")
        await ctx.send(view=V2Panel("Salon verrouillé", f"L’envoi de messages est maintenant bloqué dans {ch.mention}."))

    @commands.command(name="unlock")
    @permission_level(8)
    @commands.guild_only()
    async def unlock(self, ctx: commands.Context, channel: discord.TextChannel | None = None):
        ch = channel or ctx.channel
        overwrite = ch.overwrites_for(ctx.guild.default_role)
        overwrite.send_messages = None
        await ch.set_permissions(ctx.guild.default_role, overwrite=overwrite, reason=f"Déverrouillé par {ctx.author}")
        await ctx.send(view=V2Panel("Salon déverrouillé", f"Les membres peuvent de nouveau envoyer des messages dans {ch.mention}."))

    @commands.command(name="slowmode")
    @permission_level(7)
    @commands.guild_only()
    async def slowmode(self, ctx: commands.Context, seconds: int, channel: discord.TextChannel | None = None):
        if not 0 <= seconds <= 21600:
            await ctx.send(view=V2Panel("Valeur invalide", "Indique un délai compris entre 0 et 21 600 secondes. La valeur `0` désactive le slowmode."))
            return
        ch = channel or ctx.channel
        await ch.edit(slowmode_delay=seconds, reason=f"Slowmode réglé par {ctx.author}")
        await ctx.send(view=V2Panel("Slowmode modifié", f"Le délai entre deux messages dans {ch.mention} est maintenant de **{seconds} seconde(s)**."))

    @commands.command(name="announce", aliases=["annonce"])
    @permission_level(5)
    @commands.guild_only()
    async def announce(self, ctx: commands.Context, channel: discord.TextChannel, *, message: str):
        if len(message) > 1900:
            await ctx.send(view=V2Panel("Annonce trop longue", "Ton annonce dépasse la limite de 1 900 caractères. Raccourcis le texte avant de la publier."))
            return
        await channel.send(view=V2Panel(f"Annonce · {ctx.guild.name}", message))
        await ctx.send(view=V2Panel("Annonce envoyée", f"Ton annonce a bien été publiée dans {channel.mention}."))


    @commands.command(name="settopic")
    @permission_level(7)
    @commands.guild_only()
    async def settopic(self, ctx: commands.Context, channel: discord.TextChannel, *, topic: str = ""):
        await channel.edit(topic=topic[:1024] or None, reason=f"Topic modifié par {ctx.author}")
        await ctx.send(view=V2Panel("Sujet modifié", f"Le sujet de {channel.mention} a été modifié. Les membres verront désormais le nouveau texte en haut du salon."))

    @commands.command(name="rolehoist")
    @permission_level(7)
    @commands.guild_only()
    async def rolehoist(self, ctx: commands.Context, role: discord.Role, enabled: bool):
        if not self.bot.get_cog("RoleTools")._can_manage(ctx, role):
            await ctx.send(view=V2Panel("Action refusée", "Le rôle du bot doit être placé au-dessus du rôle concerné pour modifier son affichage. Vérifie également la hiérarchie de ton propre rôle."))
            return
        await role.edit(hoist=enabled, reason=f"Modifié par {ctx.author}")
        await ctx.send(view=V2Panel("Rôle modifié", f"Affichage séparé : **{enabled}**."))

    @commands.command(name="servericon")
    @permission_level(1)
    @commands.guild_only()
    async def servericon(self, ctx: commands.Context):
        if not ctx.guild.icon:
            await ctx.send(view=V2Panel("Icône du serveur", "Ce serveur n’a pas d’icône définie pour le moment."))
            return
        await ctx.send(view=V2Panel("Icône du serveur", f"[Ouvrir l'icône]({ctx.guild.icon.url})"))

    @commands.command(name="serverbanner")
    @permission_level(1)
    @commands.guild_only()
    async def serverbanner(self, ctx: commands.Context):
        if not ctx.guild.banner:
            await ctx.send(view=V2Panel("Bannière du serveur", "Ce serveur n’a pas de bannière définie pour le moment."))
            return
        await ctx.send(view=V2Panel("Bannière du serveur", f"[Ouvrir la bannière]({ctx.guild.banner.url})"))


    @commands.command(name="rolecount")
    @permission_level(1)
    @commands.guild_only()
    async def rolecount(self, ctx: commands.Context):
        await ctx.send(view=V2Panel("Nombre de rôles", f"Ce serveur possède **{len(ctx.guild.roles)-1}** rôle(s) hors @everyone."))

    @commands.command(name="listchannels")
    @permission_level(2)
    @commands.guild_only()
    async def listchannels(self, ctx: commands.Context):
        lines = [f"**{cat.name}**" for cat in ctx.guild.categories]
        lines += [f"• {ch.mention}" for ch in ctx.guild.text_channels if ch.category is None]
        await ctx.send(view=V2Panel("Liste des salons", "\\n".join(lines[:70]) or "Aucun salon textuel n’a été trouvé sur ce serveur."))

    @commands.command(name="setnsfw")
    @permission_level(8)
    @commands.guild_only()
    async def setnsfw(self, ctx: commands.Context, channel: discord.TextChannel, enabled: bool):
        await channel.edit(nsfw=enabled, reason=f"NSFW modifié par {ctx.author}")
        await ctx.send(view=V2Panel("Paramètre NSFW modifié", f"Le mode NSFW est maintenant **{'activé' if enabled else 'désactivé'}** dans {channel.mention}."))

    @commands.command(name="memberage")
    @permission_level(2)
    @commands.guild_only()
    async def memberage(self, ctx: commands.Context, member: discord.Member):
        now = discord.utils.utcnow()
        days = (now - member.created_at).days
        joined = (now - member.joined_at).days if member.joined_at else None
        await ctx.send(view=V2Panel("Ancienneté du membre",
            f"{member.mention}\\nCompte créé il y a **{days} jours**.\\n"
            f"Présent sur le serveur depuis **{joined} jours**." if joined is not None else f"{member.mention}\\nCompte créé il y a **{days} jours**."))

    @commands.command(name="rolecheck")
    @permission_level(3)
    @commands.guild_only()
    async def rolecheck(self, ctx: commands.Context, role: discord.Role):
        risky = [name for name, enabled in (("Administrateur", role.permissions.administrator),
            ("Gérer le serveur", role.permissions.manage_guild), ("Gérer les rôles", role.permissions.manage_roles),
            ("Gérer les salons", role.permissions.manage_channels), ("Bannir", role.permissions.ban_members),
            ("Expulser", role.permissions.kick_members), ("Gérer les webhooks", role.permissions.manage_webhooks)) if enabled]
        await ctx.send(view=V2Panel("Audit rapide du rôle",
            f"{role.mention}\\nPermissions sensibles : {', '.join(risky) if risky else 'Aucune détectée'}"))



async def setup(bot: commands.Bot):
    await bot.add_cog(Configuration(bot))
