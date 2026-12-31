from __future__ import annotations

import discord
from discord.ext import commands

from core.permissions import permission_level
from core.ui import V2Panel


LOG_LABELS = {"mod": "modération", "message": "messages", "voice": "vocaux", "boost": "boosts", "role": "rôles"}


class ModLogSettingsView(discord.ui.View):
    OPTIONS = [("Sanctions", "sanctions"), ("Anti-raid", "antiraid"), ("Anti-nuke", "antinuke"), ("Déconnexions vocales", "voice_disconnect")]

    def __init__(self, ctx, values):
        super().__init__(timeout=300)
        self.ctx = ctx
        self.values = dict(values)
        self._render()

    def _render(self):
        self.clear_items()
        for label, key in self.OPTIONS:
            enabled = self.values.get(key, True)
            button = discord.ui.Button(
                label=f"{'✓' if enabled else '✕'} {label}",
                style=discord.ButtonStyle.success if enabled else discord.ButtonStyle.secondary,
            )
            async def toggle(interaction, k=key):
                self.values[k] = not self.values.get(k, True)
                self._render()
                await interaction.response.edit_message(view=self)
            button.callback = toggle
            self.add_item(button)
        save = discord.ui.Button(label="Enregistrer", style=discord.ButtonStyle.primary, row=2)
        async def save_values(interaction):
            await self.ctx.bot.db.set_modlog_events(self.ctx.guild.id, self.values)
            for child in self.children:
                child.disabled = True
            await interaction.response.edit_message(content="Préférences des logs de modération enregistrées.", view=self)
        save.callback = save_values
        self.add_item(save)

    async def interaction_check(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Ce panneau appartient à la personne qui l'a ouvert.", ephemeral=True)
            return False
        return True

class AutoLogConfirm(discord.ui.View):
    def __init__(self, ctx):
        super().__init__(timeout=60)
        self.ctx = ctx

    async def interaction_check(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Seule la personne ayant lancé la commande peut confirmer.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Confirmer la création", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction, button):
        guild = self.ctx.guild
        await interaction.response.defer()
        category = discord.utils.get(guild.categories, name="Logs")
        if category is None:
            overwrites = {
                guild.default_role: discord.PermissionOverwrite(view_channel=False),
                guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            }
            category = await guild.create_category("Logs", overwrites=overwrites, reason=f"Configuration par {interaction.user}")
        names = {"mod": "modération", "message": "messages", "voice": "vocaux", "boost": "boosts", "role": "rôles", "antiraid": "antiraid"}
        current = await self.ctx.bot.db.get_log_channels(guild.id)
        created = []
        for key, name in names.items():
            existing = guild.get_channel(current.get(key, 0)) if current.get(key) else None
            if existing is None:
                existing = discord.utils.get(category.text_channels, name=name)
            if existing is None:
                existing = await guild.create_text_channel(name, category=category, reason=f"Configuration par {interaction.user}")
                created.append(existing.mention)
            elif existing.category != category:
                await existing.edit(category=category)
            await self.ctx.bot.db.set_log_channel(guild.id, key, existing.id)
        for child in self.children:
            child.disabled = True
        await interaction.edit_original_response(content=f"Configuration terminée dans {category.mention}. Salons créés : {', '.join(created) if created else 'aucun (déjà présents)'}", view=self)

    @discord.ui.button(label="Annuler", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction, button):
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(content="Configuration automatique annulée.", view=self)


class LoggingConfig(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def _configure(self, ctx, kind, mode, channel):
        mode = mode.lower()
        if mode not in {"on", "off"}:
            await ctx.send(view=V2Panel("Utilisation", f"Pour activer les journaux, utilise `+{kind}log on #salon`. Pour les couper, utilise `+{kind}log off`. Remplace `#salon` par le salon où tu veux recevoir les notifications."))
            return
        if mode == "off":
            await self.bot.db.set_log_channel(ctx.guild.id, kind, None)
            await ctx.send(view=V2Panel("Logs désactivés", f"La journalisation de {LOG_LABELS[kind]} est actuellement désactivée. Active-la avec `+{kind}log on #salon` pour recommencer à recevoir ces événements."))
            return
        target = channel or ctx.channel
        if not isinstance(target, discord.TextChannel):
            await ctx.send(view=V2Panel("Salon invalide", "Sélectionne un salon textuel Discord. Les catégories et les salons vocaux ne peuvent pas recevoir ces journaux."))
            return
        perms = target.permissions_for(ctx.guild.me)
        if not perms.view_channel or not perms.send_messages:
            await ctx.send(view=V2Panel("Permissions insuffisantes", f"Je ne peux pas publier les journaux dans {target.mention}. Vérifie que le bot peut voir ce salon, envoyer des messages et intégrer des liens."))
            return
        await self.bot.db.set_log_channel(ctx.guild.id, kind, target.id)
        await ctx.send(view=V2Panel("Logs configurés", f"C’est configuré : les événements {LOG_LABELS[kind]} seront maintenant envoyés dans {target.mention}."))

    async def _read_profile_image(self, ctx, url=None):
        data = await ctx.message.attachments[0].read() if ctx.message.attachments else None
        if data is None and url:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=20)) as response:
                    if response.status != 200:
                        raise ValueError("Le lien est inaccessible.")
                    if response.content_length and response.content_length > 10_000_000:
                        raise ValueError("L'image dépasse 10 Mo.")
                    data = await response.read()
        if not data:
            raise ValueError("Ajoute une image au message ou colle un lien direct vers le fichier image, puis relance la commande.")
        if len(data) > 10_000_000:
            raise ValueError("L'image dépasse 10 Mo.")
        return data
    @commands.command(name="modlog")
    @permission_level(3)
    @commands.guild_only()
    async def modlog(self, ctx, mode: str, channel: discord.TextChannel | None = None):
        await self._configure(ctx, "mod", mode, channel)

    @commands.command(name="messagelog")
    @permission_level(3)
    @commands.guild_only()
    async def messagelog(self, ctx, mode: str, channel: discord.TextChannel | None = None):
        await self._configure(ctx, "message", mode, channel)

    @commands.command(name="voicelog")
    @permission_level(3)
    @commands.guild_only()
    async def voicelog(self, ctx, mode: str, channel: discord.TextChannel | None = None):
        await self._configure(ctx, "voice", mode, channel)

    @commands.command(name="boostlog")
    @permission_level(3)
    @commands.guild_only()
    async def boostlog(self, ctx, mode: str, channel: discord.TextChannel | None = None):
        await self._configure(ctx, "boost", mode, channel)

    @commands.command(name="rolelog")
    @permission_level(3)
    @commands.guild_only()
    async def rolelog(self, ctx, mode: str, channel: discord.TextChannel | None = None):
        await self._configure(ctx, "role", mode, channel)

    @commands.group(name="set", invoke_without_command=True)
    @permission_level(3)
    @commands.guild_only()
    async def set_group(self, ctx):
        # Le groupe sert uniquement de parent aux sous-commandes +set.
        return

    @set_group.command(name="perm")
    @commands.guild_only()
    async def set_permission(self, ctx, permission: str, target: discord.Role | discord.Member, channel: discord.TextChannel | None = None):
        if not await self.bot.is_owner(ctx.author) and not await self.bot.db.is_trusted(ctx.guild.id, ctx.author.id):
            await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au Buyer et aux Owners."))
            return
        permission = permission.lower().strip()
        if permission.isdigit():
            if not 1 <= int(permission) <= 9:
                await ctx.send(view=V2Panel("Niveau invalide", "Le niveau de permission doit être un nombre entier compris entre 1 et 9.")); return
        elif not self.bot.get_command(permission):
            await ctx.send(view=V2Panel("Commande inconnue", f"Je ne trouve pas la commande `{permission}`. Vérifie son nom avec `+helpall`, puis relance la configuration.")); return
        kind = "role" if isinstance(target, discord.Role) else "member"
        channel_id = channel.id if channel else 0
        db = self.bot.db.connection
        if kind == "role" and permission.isdigit() and not channel:
            await self.bot.db.set_role_level(ctx.guild.id, int(permission), target.id)
        else:
            await db.execute("INSERT OR REPLACE INTO permission_grants(guild_id,subject_type,subject_id,permission,channel_id) VALUES(?,?,?,?,?)",
                             (ctx.guild.id, kind, target.id, permission, channel_id))
            await db.commit()
        scope = f" uniquement dans {channel.mention}" if channel else " sur tout le serveur"
        await ctx.send(view=V2Panel("Permission attribuée", f"Le niveau d’accès **{permission}** a été attribué à {target.mention}{scope}."))

    @set_group.command(name="profil")
    @permission_level(9)
    async def set_profile(self, ctx):
        user = self.bot.user
        await ctx.send(view=V2Panel("Profil du bot",
            f"**Nom :** {user.name}\\n**Avatar :** [Ouvrir]({user.display_avatar.url})\\n\\n"
            "Le profil du bot peut être modifié avec `+set name`, `+set pic` et `+set banner`. "
            "La bio n’est pas modifiable via cette commande."))

    @set_group.command(name="name")
    @permission_level(9)
    async def set_profile_name(self, ctx, *, name: str):
        if not 2 <= len(name) <= 32:
            await ctx.send(view=V2Panel("Nom invalide", "Le nom du bot doit contenir entre 2 et 32 caractères. Modifie le texte puis réessaie.")); return
        try:
            await self.bot.user.edit(username=name)
        except discord.HTTPException as exc:
            await ctx.send(view=V2Panel("Modification refusée", f"Discord n’a pas accepté le changement de nom : {exc}. Vérifie les limites de caractères et les permissions du bot.")); return
        await ctx.send(view=V2Panel("Nom modifié", f"Le bot s'appelle maintenant **{name}**."))

    @set_group.command(name="pic")
    @permission_level(9)
    async def set_profile_pic(self, ctx, url: str | None = None):
        data = await ctx.message.attachments[0].read() if ctx.message.attachments else None
        if data is None and url:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.get(url) as response:
                    if response.status != 200 or (response.content_length and response.content_length > 8_000_000):
                        await ctx.send(view=V2Panel("Image invalide", "Je n’arrive pas à télécharger cette image. Vérifie que le lien est public et que le fichier respecte la limite de taille de Discord.")); return
                    data = await response.read()
        if not data:
            await ctx.send(view=V2Panel("Image manquante", "Ajoute une image au message ou colle un lien direct vers le fichier image, puis relance la commande.")); return
        try:
            await self.bot.user.edit(avatar=data)
        except discord.HTTPException as exc:
            await ctx.send(view=V2Panel("Avatar non modifié", f"Discord n’a pas accepté cette image : {exc}. Vérifie le format et la taille du fichier.")); return
        await ctx.send(view=V2Panel("Avatar modifié", "L’avatar du bot a bien été modifié. Le nouveau visuel est maintenant visible sur Discord."))

    @set_group.command(name="banner")
    @permission_level(9)
    async def set_profile_banner(self, ctx, url: str | None = None):
        try:
            data = await self._read_profile_image(ctx, url)
        except ValueError as exc:
            await ctx.send(view=V2Panel("Bannière manquante ou invalide", str(exc)))
            return
        try:
            await self.bot.user.edit(banner=data)
        except (discord.HTTPException, ValueError) as exc:
            await ctx.send(view=V2Panel("Bannière non modifiée", f"Discord n’a pas accepté cette bannière : {exc}. Vérifie le format et la taille de l’image."))
            return
        await ctx.send(view=V2Panel("Bannière modifiée", "La bannière globale du bot a bien été remplacée. Le changement est enregistré sur Discord."))
    @set_group.group(name="server", invoke_without_command=True)
    @permission_level(9)
    @commands.guild_only()
    async def set_server_profile(self, ctx):
        member = ctx.guild.me
        await ctx.send(view=V2Panel("Profil du bot sur ce serveur",
            f"**Surnom :** {member.display_name}\\n"
            "Utilise `+set server name <nom>` ou `+set server banner` pour personnaliser le profil du bot sur ce serveur."))

    @set_server_profile.command(name="profil")
    @permission_level(9)
    async def set_server_profile_show(self, ctx):
        member = ctx.guild.me
        await ctx.send(view=V2Panel("Profil du bot sur ce serveur",
            f"**Surnom :** {member.display_name}\\n**Avatar :** [Ouvrir]({member.display_avatar.url})"))

    @set_server_profile.command(name="name")
    @permission_level(9)
    async def set_server_profile_name(self, ctx, *, name: str):
        try:
            await ctx.guild.me.edit(nick=name[:32], reason=f"Profil modifié par {ctx.author}")
        except discord.HTTPException as exc:
            await ctx.send(view=V2Panel("Surnom non modifié", f"Discord n’a pas accepté cette modification : {exc}. Vérifie les permissions du bot et réessaie.")); return
        await ctx.send(view=V2Panel("Surnom modifié", f"Le bot apparaît maintenant sous **{name[:32]}** sur ce serveur."))

    @set_server_profile.command(name="banner")
    @permission_level(9)
    async def set_server_profile_banner(self, ctx, url: str | None = None):
        try:
            data = await self._read_profile_image(ctx, url)
        except ValueError as exc:
            await ctx.send(view=V2Panel("Bannière manquante ou invalide", str(exc)))
            return
        try:
            await ctx.guild.me.edit(banner=data, reason=f"Bannière du profil serveur modifiée par {ctx.author}")
        except (discord.HTTPException, ValueError) as exc:
            await ctx.send(view=V2Panel("Bannière non modifiée", f"Discord n’a pas accepté la bannière du profil sur ce serveur : {exc}. Vérifie le fichier et réessaie."))
            return
        await ctx.send(view=V2Panel("Bannière du serveur modifiée", "La bannière du profil du bot sur ce serveur a bien été remplacée."))
    @set_group.command(name="modlogs", aliases=["modlog", "modlogsettings", "modlogsetting"])
    @permission_level(3)
    async def set_modlogs(self, ctx):
        values = await self.bot.db.get_modlog_events(ctx.guild.id)
        await ctx.send("**Paramètres des logs de modération**\nActive ou désactive chaque événement, puis enregistre.", view=ModLogSettingsView(ctx, values))

    @commands.command(name="autoconfiglog", aliases=["autoconfiglogs"])
    @commands.guild_only()
    async def autoconfiglog(self, ctx):
        if not await self.bot.is_owner(ctx.author):
            await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au propriétaire du bot."))
            return
        await ctx.send("Cette action va créer une catégorie Logs privée et configurer les salons manquants. Confirmer ?", view=AutoLogConfirm(ctx))

    @commands.command(name="nolog")
    @permission_level(3)
    @commands.guild_only()
    async def nolog(self, ctx, action: str, channel: discord.abc.GuildChannel | None = None):
        action = action.lower()
        if action not in {"add", "del", "remove"}:
            await ctx.send(view=V2Panel("Utilisation", "Utilise `+nolog add #salon` pour exclure un salon des journaux, ou `+nolog del #salon` pour réactiver son suivi."))
            return
        target = channel or ctx.channel
        if isinstance(target, discord.TextChannel):
            kind = "message"
        elif isinstance(target, (discord.VoiceChannel, discord.StageChannel)):
            kind = "voice"
        else:
            await ctx.send(view=V2Panel("Salon non pris en charge", "Tu peux exclure un salon textuel ou vocal. Les catégories ne sont pas prises en charge par cette commande."))
            return
        await self.bot.db.set_log_exclusion(ctx.guild.id, target.id, kind, action == "add")
        await ctx.send(view=V2Panel("Exclusion mise à jour", f"{target.mention} {'ne sera plus inclus dans' if action == 'add' else 'sera de nouveau inclus dans'} les journaux {LOG_LABELS[kind]}."))


async def setup(bot):
    await bot.add_cog(LoggingConfig(bot))
