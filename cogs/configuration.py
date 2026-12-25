from __future__ import annotations

import discord
from discord.ext import commands

from core.permissions import permission_level
from core.ui import V2Panel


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
    async def setwelcome(self, ctx: commands.Context, channel: discord.TextChannel, *, message: str = "Bienvenue {member} sur {server} !"):
        if len(message) > 1500:
            await ctx.send(view=V2Panel("Configuration refusée", "Le message est limité à 1500 caractères."))
            return
        await self.bot.db.set_welcome(ctx.guild.id, channel.id, message)
        await ctx.send(view=V2Panel("Bienvenue configurée", f"Salon : {channel.mention}\nVariables : `{{member}}`, `{{server}}`."))

    @commands.command(name="removewelcome")
    @permission_level(8)
    @commands.guild_only()
    async def removewelcome(self, ctx: commands.Context):
        await self.bot.db.set_welcome(ctx.guild.id, None)
        await ctx.send(view=V2Panel("Bienvenue désactivée", "Les messages de bienvenue sont désactivés."))

    @commands.command(name="setprefix")
    @permission_level(9)
    @commands.guild_only()
    async def setprefix(self, ctx: commands.Context, prefix: str):
        if not 1 <= len(prefix) <= 5 or any(ch.isspace() for ch in prefix):
            await ctx.send(view=V2Panel("Préfixe invalide", "Choisis entre 1 et 5 caractères sans espace."))
            return
        assert self.bot.db.connection is not None
        await self.bot.db.connection.execute(
            "INSERT INTO guild_settings(guild_id, prefix) VALUES (?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET prefix=excluded.prefix",
            (ctx.guild.id, prefix))
        await self.bot.db.connection.commit()
        self.bot.prefix_cache[ctx.guild.id] = prefix
        await ctx.send(view=V2Panel("Préfixe modifié", f"Le nouveau préfixe est `{prefix}`. Il est actif immédiatement sur ce serveur."))

    @commands.command(name="roleinfo")
    @permission_level(1)
    @commands.guild_only()
    async def roleinfo(self, ctx: commands.Context, role: discord.Role):
        await ctx.send(view=V2Panel("Informations du rôle",
            f"**Rôle :** {role.mention}\n**ID :** `{role.id}`\n**Membres :** {len(role.members)}\n"
            f"**Couleur :** `{role.colour}`\n**Mentionnable :** {'Oui' if role.mentionable else 'Non'}"))

    @commands.command(name="channelinfo")
    @permission_level(1)
    @commands.guild_only()
    async def channelinfo(self, ctx: commands.Context, channel: discord.TextChannel | None = None):
        ch = channel or ctx.channel
        await ctx.send(view=V2Panel("Informations du salon",
            f"**Salon :** {ch.mention}\n**ID :** `{ch.id}`\n**Catégorie :** {ch.category or 'Aucune'}\n"
            f"**NSFW :** {'Oui' if ch.nsfw else 'Non'}"))

    @commands.command(name="lock")
    @permission_level(8)
    @commands.guild_only()
    async def lock(self, ctx: commands.Context, channel: discord.TextChannel | None = None):
        ch = channel or ctx.channel
        overwrite = ch.overwrites_for(ctx.guild.default_role)
        overwrite.send_messages = False
        await ch.set_permissions(ctx.guild.default_role, overwrite=overwrite, reason=f"Verrouillé par {ctx.author}")
        await ctx.send(view=V2Panel("Salon verrouillé", f"{ch.mention} est verrouillé."))

    @commands.command(name="unlock")
    @permission_level(8)
    @commands.guild_only()
    async def unlock(self, ctx: commands.Context, channel: discord.TextChannel | None = None):
        ch = channel or ctx.channel
        overwrite = ch.overwrites_for(ctx.guild.default_role)
        overwrite.send_messages = None
        await ch.set_permissions(ctx.guild.default_role, overwrite=overwrite, reason=f"Déverrouillé par {ctx.author}")
        await ctx.send(view=V2Panel("Salon déverrouillé", f"{ch.mention} est déverrouillé."))

    @commands.command(name="slowmode")
    @permission_level(7)
    @commands.guild_only()
    async def slowmode(self, ctx: commands.Context, seconds: int, channel: discord.TextChannel | None = None):
        if not 0 <= seconds <= 21600:
            await ctx.send(view=V2Panel("Valeur invalide", "Le slowmode doit être entre 0 et 21600 secondes."))
            return
        ch = channel or ctx.channel
        await ch.edit(slowmode_delay=seconds, reason=f"Slowmode réglé par {ctx.author}")
        await ctx.send(view=V2Panel("Slowmode modifié", f"{ch.mention} : **{seconds} seconde(s)**."))

    @commands.command(name="announce", aliases=["annonce"])
    @permission_level(5)
    @commands.guild_only()
    async def announce(self, ctx: commands.Context, channel: discord.TextChannel, *, message: str):
        if len(message) > 1900:
            await ctx.send(view=V2Panel("Annonce trop longue", "Limite : 1900 caractères."))
            return
        await channel.send(view=V2Panel(f"Annonce · {ctx.guild.name}", message))
        await ctx.send(view=V2Panel("Annonce envoyée", f"Message envoyé dans {channel.mention}."))


    @commands.command(name="settopic")
    @permission_level(7)
    @commands.guild_only()
    async def settopic(self, ctx: commands.Context, channel: discord.TextChannel, *, topic: str = ""):
        await channel.edit(topic=topic[:1024] or None, reason=f"Topic modifié par {ctx.author}")
        await ctx.send(view=V2Panel("Sujet modifié", f"Le sujet de {channel.mention} a été mis à jour."))

    @commands.command(name="setchannelname")
    @permission_level(8)
    @commands.guild_only()
    async def setchannelname(self, ctx: commands.Context, channel: discord.TextChannel, *, name: str):
        await channel.edit(name=name[:100], reason=f"Nom modifié par {ctx.author}")
        await ctx.send(view=V2Panel("Salon renommé", f"Nouveau nom : **{channel.name}**"))

    @commands.command(name="createchannel")
    @permission_level(8)
    @commands.guild_only()
    async def createchannel(self, ctx: commands.Context, *, name: str):
        channel = await ctx.guild.create_text_channel(name[:100], reason=f"Créé par {ctx.author}")
        await ctx.send(view=V2Panel("Salon créé", f"{channel.mention} a été créé."))

    @commands.command(name="createvoice")
    @permission_level(8)
    @commands.guild_only()
    async def createvoice(self, ctx: commands.Context, *, name: str):
        channel = await ctx.guild.create_voice_channel(name[:100], reason=f"Créé par {ctx.author}")
        await ctx.send(view=V2Panel("Salon vocal créé", f"**{channel.name}** a été créé."))

    @commands.command(name="createcategory")
    @permission_level(8)
    @commands.guild_only()
    async def createcategory(self, ctx: commands.Context, *, name: str):
        category = await ctx.guild.create_category(name[:100], reason=f"Créée par {ctx.author}")
        await ctx.send(view=V2Panel("Catégorie créée", f"**{category.name}** a été créée."))

    @commands.command(name="deletechannel")
    @permission_level(9)
    @commands.guild_only()
    async def deletechannel(self, ctx: commands.Context, channel: discord.abc.GuildChannel):
        name = channel.name
        await channel.delete(reason=f"Supprimé par {ctx.author}")
        await ctx.send(view=V2Panel("Salon supprimé", f"**{name}** a été supprimé."))

    @commands.command(name="rolehoist")
    @permission_level(7)
    @commands.guild_only()
    async def rolehoist(self, ctx: commands.Context, role: discord.Role, enabled: bool):
        if not self.bot.get_cog("RoleTools")._can_manage(ctx, role):
            await ctx.send(view=V2Panel("Action refusée", "Hiérarchie de rôles insuffisante."))
            return
        await role.edit(hoist=enabled, reason=f"Modifié par {ctx.author}")
        await ctx.send(view=V2Panel("Rôle modifié", f"Affichage séparé : **{enabled}**."))

    @commands.command(name="rolementionable")
    @permission_level(7)
    @commands.guild_only()
    async def rolementionable(self, ctx: commands.Context, role: discord.Role, enabled: bool):
        if role >= ctx.guild.me.top_role or (ctx.author.id != ctx.guild.owner_id and role >= ctx.author.top_role):
            await ctx.send(view=V2Panel("Action refusée", "Hiérarchie de rôles insuffisante."))
            return
        await role.edit(mentionable=enabled, reason=f"Modifié par {ctx.author}")
        await ctx.send(view=V2Panel("Rôle modifié", f"Mentionnable : **{enabled}**."))

    @commands.command(name="servericon")
    @permission_level(1)
    @commands.guild_only()
    async def servericon(self, ctx: commands.Context):
        if not ctx.guild.icon:
            await ctx.send(view=V2Panel("Icône du serveur", "Ce serveur n'a pas d'icône."))
            return
        await ctx.send(view=V2Panel("Icône du serveur", f"[Ouvrir l'icône]({ctx.guild.icon.url})"))

    @commands.command(name="serverbanner")
    @permission_level(1)
    @commands.guild_only()
    async def serverbanner(self, ctx: commands.Context):
        if not ctx.guild.banner:
            await ctx.send(view=V2Panel("Bannière du serveur", "Ce serveur n'a pas de bannière."))
            return
        await ctx.send(view=V2Panel("Bannière du serveur", f"[Ouvrir la bannière]({ctx.guild.banner.url})"))


    @commands.command(name="channelcount")
    @permission_level(1)
    @commands.guild_only()
    async def channelcount(self, ctx: commands.Context):
        g = ctx.guild
        await ctx.send(view=V2Panel("Nombre de salons",
            f"Textuels : **{len(g.text_channels)}**\\nVocaux : **{len(g.voice_channels)}**\\nCatégories : **{len(g.categories)}**"))

    @commands.command(name="rolecount")
    @permission_level(1)
    @commands.guild_only()
    async def rolecount(self, ctx: commands.Context):
        await ctx.send(view=V2Panel("Nombre de rôles", f"Ce serveur possède **{len(ctx.guild.roles)-1}** rôle(s) hors @everyone."))

    @commands.command(name="categoryinfo")
    @permission_level(1)
    @commands.guild_only()
    async def categoryinfo(self, ctx: commands.Context, category: discord.CategoryChannel):
        children = ", ".join(ch.mention for ch in category.channels) or "Aucun salon"
        await ctx.send(view=V2Panel("Informations de catégorie",
            f"**Nom :** {category.name}\\n**Salons :** {len(category.channels)}\\n{children[:1500]}"))

    @commands.command(name="listchannels")
    @permission_level(2)
    @commands.guild_only()
    async def listchannels(self, ctx: commands.Context):
        lines = [f"**{cat.name}**" for cat in ctx.guild.categories]
        lines += [f"• {ch.mention}" for ch in ctx.guild.text_channels if ch.category is None]
        await ctx.send(view=V2Panel("Liste des salons", "\\n".join(lines[:70]) or "Aucun salon."))

    @commands.command(name="renamechannel")
    @permission_level(8)
    @commands.guild_only()
    async def renamechannel(self, ctx: commands.Context, channel: discord.TextChannel, *, name: str):
        await channel.edit(name=name[:100], reason=f"Renommé par {ctx.author}")
        await ctx.send(view=V2Panel("Salon renommé", f"Nouveau nom : {channel.mention}"))

    @commands.command(name="clonechannel")
    @permission_level(8)
    @commands.guild_only()
    async def clonechannel(self, ctx: commands.Context, channel: discord.TextChannel | None = None):
        source = channel or ctx.channel
        clone = await source.clone(reason=f"Copié par {ctx.author}")
        await ctx.send(view=V2Panel("Salon cloné", f"Nouveau salon : {clone.mention}"))

    @commands.command(name="setnsfw")
    @permission_level(8)
    @commands.guild_only()
    async def setnsfw(self, ctx: commands.Context, channel: discord.TextChannel, enabled: bool):
        await channel.edit(nsfw=enabled, reason=f"NSFW modifié par {ctx.author}")
        await ctx.send(view=V2Panel("Paramètre NSFW modifié", f"{channel.mention} : **{enabled}**"))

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


    @commands.command(name="roleposition")
    @permission_level(8)
    @commands.guild_only()
    async def roleposition(self, ctx: commands.Context, role: discord.Role, position: int):
        if role >= ctx.guild.me.top_role or (ctx.author.id != ctx.guild.owner_id and role >= ctx.author.top_role):
            await ctx.send(view=V2Panel("Action refusée", "Hiérarchie de rôles insuffisante."))
            return
        try:
            await role.edit(position=position, reason=f"Position modifiée par {ctx.author}")
            await ctx.send(view=V2Panel("Position modifiée", f"{role.mention} est maintenant à la position **{role.position}**."))
        except discord.HTTPException:
            await ctx.send(view=V2Panel("Modification impossible", "Discord a refusé cette position."))

    @commands.command(name="channelposition")
    @permission_level(8)
    @commands.guild_only()
    async def channelposition(self, ctx: commands.Context, channel: discord.TextChannel, position: int):
        try:
            await channel.edit(position=max(0, position), reason=f"Position modifiée par {ctx.author}")
            await ctx.send(view=V2Panel("Position modifiée", f"{channel.mention} est maintenant à la position **{channel.position}**."))
        except discord.HTTPException:
            await ctx.send(view=V2Panel("Modification impossible", "Discord a refusé cette position."))

    @commands.command(name="categorylist")
    @permission_level(2)
    @commands.guild_only()
    async def categorylist(self, ctx: commands.Context):
        body = "\\n".join(f"• **{c.name}** · {len(c.channels)} salon(s)" for c in ctx.guild.categories) or "Aucune catégorie."
        await ctx.send(view=V2Panel("Catégories du serveur", body))


async def setup(bot: commands.Bot):
    await bot.add_cog(Configuration(bot))
