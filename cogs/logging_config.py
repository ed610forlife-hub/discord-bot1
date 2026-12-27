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
            await ctx.send(view=V2Panel("Utilisation", f"Utilise `+{kind}log on [#salon]` ou `+{kind}log off`."))
            return
        if mode == "off":
            await self.bot.db.set_log_channel(ctx.guild.id, kind, None)
            await ctx.send(view=V2Panel("Logs désactivés", f"Les logs {LOG_LABELS[kind]} sont désactivés."))
            return
        target = channel or ctx.channel
        if not isinstance(target, discord.TextChannel):
            await ctx.send(view=V2Panel("Salon invalide", "Choisis un salon textuel."))
            return
        perms = target.permissions_for(ctx.guild.me)
        if not perms.view_channel or not perms.send_messages:
            await ctx.send(view=V2Panel("Permissions insuffisantes", f"Je ne peux pas écrire dans {target.mention}."))
            return
        await self.bot.db.set_log_channel(ctx.guild.id, kind, target.id)
        await ctx.send(view=V2Panel("Logs configurés", f"Les logs {LOG_LABELS[kind]} seront envoyés dans {target.mention}."))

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
            raise ValueError("Joins une image ou indique un lien direct.")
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

    @commands.command(name="modlogs", aliases=["modlogsettings", "modlogsetting"])
    @permission_level(3)
    @commands.guild_only()
    async def set_modlogs(self, ctx):
        """Ouvre le panneau de configuration des journaux de modération."""
        values = await self.bot.db.get_modlog_events(ctx.guild.id)
        await ctx.send(
            "**Paramètres des logs de modération**\nActive ou désactive chaque événement, puis enregistre.",
            view=ModLogSettingsView(ctx, values),
        )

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
            await ctx.send(view=V2Panel("Utilisation", "Utilise `+nolog add [#salon]` ou `+nolog del [#salon]`."))
            return
        target = channel or ctx.channel
        if isinstance(target, discord.TextChannel):
            kind = "message"
        elif isinstance(target, (discord.VoiceChannel, discord.StageChannel)):
            kind = "voice"
        else:
            await ctx.send(view=V2Panel("Salon non pris en charge", "Seuls les salons textuels et vocaux peuvent être exclus."))
            return
        await self.bot.db.set_log_exclusion(ctx.guild.id, target.id, kind, action == "add")
        await ctx.send(view=V2Panel("Exclusion mise à jour", f"{target.mention} {'est exclu des' if action == 'add' else 'est réintégré dans les'} logs {LOG_LABELS[kind]}."))


async def setup(bot):
    await bot.add_cog(LoggingConfig(bot))
