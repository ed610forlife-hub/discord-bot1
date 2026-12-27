from __future__ import annotations

import discord
from discord.ext import commands

from core.ui import V2Panel


RESET_TABLES = (
    "permission_roles", "guild_settings", "trusted_users", "bot_blacklist",
    "welcome_settings", "ticket_settings", "protection_settings",
    "log_channels", "log_exclusions", "modlog_events",
    "automod_settings", "automod_words", "automod_channel_overrides",
    "automod_strikes", "automod_punishments",
)


class ConfirmReset(discord.ui.View):
    def __init__(self, cog, ctx, guild_id=None):
        super().__init__(timeout=45)
        self.cog, self.ctx, self.guild_id = cog, ctx, guild_id

    async def interaction_check(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Seule la personne ayant lancé la commande peut confirmer.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Confirmer la réinitialisation", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction, button):
        await interaction.response.defer()
        db = self.cog.bot.db.connection
        if self.guild_id is None:
            async with db.execute("SELECT alias FROM command_aliases") as cur:
                custom_aliases = [row["alias"] for row in await cur.fetchall()]
            for table in RESET_TABLES:
                await db.execute(f"DELETE FROM {table}")
            await db.execute("DELETE FROM command_aliases")
            await db.execute("DELETE FROM bot_global_settings")
            for alias in custom_aliases:
                command = self.cog.bot.all_commands.get(alias)
                if command and alias in command.aliases:
                    command.aliases.remove(alias)
                    self.cog.bot.all_commands.pop(alias, None)
            import os
            self.cog.bot.main_prefix = os.getenv("BOT_PREFIX", "&")
            V2Panel.theme_colour = discord.Colour.blurple()
            message = "Les réglages ont été réinitialisés sur tous les serveurs."
        else:
            for table in RESET_TABLES:
                await db.execute(f"DELETE FROM {table} WHERE guild_id=?", (self.guild_id,))
            self.cog.bot.prefix_cache.pop(self.guild_id, None)
            message = "Les réglages du serveur ont été réinitialisés."
        await db.commit()
        for child in self.children:
            child.disabled = True
        await interaction.edit_original_response(content=message, view=self)

    @discord.ui.button(label="Annuler", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction, button):
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(content="Réinitialisation annulée. Rien n'a été modifié.", view=self)


class SettingsExtra(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def cog_load(self):
        db = self.bot.db.connection
        await db.execute("CREATE TABLE IF NOT EXISTS bot_global_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        await db.execute("CREATE TABLE IF NOT EXISTS command_aliases (command_name TEXT NOT NULL, alias TEXT NOT NULL UNIQUE, PRIMARY KEY(command_name, alias))")
        async with db.execute("SELECT value FROM bot_global_settings WHERE key='main_prefix'") as cur:
            row = await cur.fetchone()
        self.bot.main_prefix = row["value"] if row else "&"
        async with db.execute("SELECT value FROM bot_global_settings WHERE key='theme_colour'") as cur:
            theme_row = await cur.fetchone()
        if theme_row:
            try:
                V2Panel.theme_colour = discord.Colour(int(theme_row["value"]))
            except (ValueError, TypeError):
                pass
        async with db.execute("SELECT command_name, alias FROM command_aliases") as cur:
            rows = await cur.fetchall()
        for row in rows:
            command = self.bot.get_command(row["command_name"])
            alias = row["alias"]
            if command and alias not in self.bot.all_commands:
                command.aliases.append(alias)
                self.bot.all_commands[alias] = command

    @commands.command(name="prefix")
    @commands.guild_only()
    async def prefix(self, ctx, prefix: str):
        if not await self.bot.is_owner(ctx.author) and await self._level(ctx) < 9:
            await ctx.send(view=V2Panel("Accès refusé", "Cette commande nécessite le rang Buyer ou Owner."))
            return
        if not 1 <= len(prefix) <= 10 or any(ch.isspace() for ch in prefix):
            await ctx.send(view=V2Panel("Préfixe invalide", "Choisis entre 1 et 10 caractères, sans espace."))
            return
        await self.bot.db.set_prefix(ctx.guild.id, prefix)
        self.bot.prefix_cache[ctx.guild.id] = prefix
        await ctx.send(view=V2Panel("Préfixe modifié", f"Les commandes de ce serveur utilisent maintenant `{prefix}`."))

    @commands.command(name="mainprefix")
    async def mainprefix(self, ctx, prefix: str):
        if not await self.bot.is_owner(ctx.author):
            await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au Buyer."))
            return
        if not 1 <= len(prefix) <= 10 or any(ch.isspace() for ch in prefix):
            await ctx.send(view=V2Panel("Préfixe invalide", "Choisis entre 1 et 10 caractères, sans espace."))
            return
        db = self.bot.db.connection
        await db.execute("INSERT INTO bot_global_settings(key,value) VALUES('main_prefix',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (prefix,))
        await db.commit()
        self.bot.main_prefix = prefix
        await ctx.send(view=V2Panel("Préfixe principal modifié", f"Le préfixe par défaut est maintenant `{prefix}` pour les nouveaux serveurs et les messages privés."))

    @commands.group(name="alias", invoke_without_command=True)
    async def alias(self, ctx, command_name: str | None = None):
        if not await self.bot.is_owner(ctx.author):
            await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au Buyer."))
            return
        if not command_name:
            await ctx.send(view=V2Panel("Alias", "Utilise `+alias <commande>`, `+alias add <commande> <nom>` ou `+alias del <nom>`."))
            return
        command = self.bot.get_command(command_name)
        if not command:
            await ctx.send(view=V2Panel("Commande introuvable", f"Aucune commande nommée `{command_name}`."))
            return
        aliases = ", ".join(f"`{x}`" for x in command.aliases) or "Aucun"
        await ctx.send(view=V2Panel(f"Alias de {command.qualified_name}", aliases))

    @alias.command(name="add")
    async def alias_add(self, ctx, command_name: str, alias: str):
        if not await self.bot.is_owner(ctx.author):
            await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au Buyer.")); return
        command = self.bot.get_command(command_name)
        alias = alias.lower().strip()
        if not command or not alias or len(alias) > 32 or " " in alias or alias in self.bot.all_commands:
            await ctx.send(view=V2Panel("Alias invalide", "Commande inconnue, alias déjà utilisé ou format invalide.")); return
        if len(command.aliases) >= 25:
            await ctx.send(view=V2Panel("Limite atteinte", "Une commande peut avoir au maximum 25 alias.")); return
        command.aliases.append(alias)
        self.bot.all_commands[alias] = command
        db = self.bot.db.connection
        await db.execute("INSERT INTO command_aliases(command_name,alias) VALUES(?,?)", (command.qualified_name, alias))
        await db.commit()
        await ctx.send(view=V2Panel("Alias ajouté", f"`{alias}` lance maintenant `{command.qualified_name}`."))

    @alias.command(name="del", aliases=["remove"])
    async def alias_del(self, ctx, alias: str):
        if not await self.bot.is_owner(ctx.author):
            await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au Buyer.")); return
        command = self.bot.all_commands.get(alias)
        if not command or alias == command.name or alias not in command.aliases:
            await ctx.send(view=V2Panel("Alias introuvable", "Cet alias ne peut pas être supprimé.")); return
        command.aliases.remove(alias)
        self.bot.all_commands.pop(alias, None)
        db = self.bot.db.connection
        await db.execute("DELETE FROM command_aliases WHERE alias=?", (alias,))
        await db.commit()
        await ctx.send(view=V2Panel("Alias supprimé", f"`{alias}` ne lance plus `{command.qualified_name}`."))

    @commands.command(name="theme")
    async def theme(self, ctx, colour: str):
        if not await self.bot.is_owner(ctx.author):
            await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au Buyer.")); return
        colours = {"red":"#ed4245","blue":"#5865f2","green":"#57f287","purple":"#9b59b6","orange":"#e67e22","yellow":"#fee75c","white":"#ffffff","black":"#23272a","pink":"#eb459e"}
        value = colours.get(colour.lower(), colour)
        try:
            parsed = discord.Colour.from_str(value)
        except (ValueError, TypeError):
            await ctx.send(view=V2Panel("Couleur invalide", "Utilise un nom reconnu ou un code hexadécimal comme `#5865f2`.")); return
        V2Panel.theme_colour = parsed
        db = self.bot.db.connection
        await db.execute("INSERT INTO bot_global_settings(key,value) VALUES('theme_colour',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(parsed.value),))
        await db.commit()
        await ctx.send(view=V2Panel("Thème modifié", f"Couleur des panneaux définie sur `#{parsed.value:06x}`."))

    @commands.command(name="reset")
    @commands.guild_only()
    async def reset(self, ctx, scope: str = ""):
        if not await self.bot.is_owner(ctx.author):
            await ctx.send(view=V2Panel("Accès refusé", "La réinitialisation est réservée au Buyer.")); return
        if scope.lower() != "server":
            await ctx.send(view=V2Panel("Utilisation", "Utilise `+reset server` pour réinitialiser les réglages de ce serveur.")); return
        await ctx.send("Cette action est irréversible. Elle effacera les permissions, journaux, protections et configurations de ce serveur. Confirmer ?", view=ConfirmReset(self, ctx, ctx.guild.id))

    @commands.command(name="resetall")
    async def resetall(self, ctx):
        if not await self.bot.is_owner(ctx.author):
            await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au Buyer.")); return
        await ctx.send("ATTENTION : cette action effacera les réglages de tous les serveurs du bot. Elle est irréversible. Confirmer ?", view=ConfirmReset(self, ctx, None))

    @commands.command(name="help")
    async def help_command(self, ctx, *, query: str = ""):
        if not query:
            command = self.bot.get_command("helpall")
            if command:
                await ctx.invoke(command)
            else:
                await ctx.send(view=V2Panel("Aide", "Utilise `+help <commande>` pour obtenir de l'aide."))
            return
        command = self.bot.get_command(query.split()[0])
        if not command:
            matches = [c for c in self.bot.walk_commands() if query.lower() in c.qualified_name.lower()]
            if len(matches) == 1:
                command = matches[0]
            elif matches:
                await ctx.send(view=V2Panel("Commandes correspondantes", ", ".join(f"`{c.qualified_name}`" for c in matches[:20])))
                return
            else:
                await ctx.send(view=V2Panel("Aide introuvable", f"Aucune commande ne correspond à `{query}`."))
                return
        aliases = ", ".join(command.aliases) or "Aucun"
        signature = f" {command.signature}" if command.signature else ""
        await ctx.send(view=V2Panel(f"Aide · {command.qualified_name}",
            f"**Utilisation :** `{ctx.prefix}{command.qualified_name}{signature}`\n"
            f"**Description :** {command.help or command.brief or command.short_doc or 'Aucune description.'}\n"
            f"**Alias :** {aliases}"))

    async def _level(self, ctx):
        from core.permissions import get_member_level
        return await get_member_level(ctx)


async def setup(bot):
    await bot.add_cog(SettingsExtra(bot))
