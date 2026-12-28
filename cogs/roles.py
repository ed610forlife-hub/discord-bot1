from __future__ import annotations

import discord
from discord import ui
from discord.ext import commands

from core.permissions import permission_level, has_level
from core.ui import V2Panel


class CreateRoleModal(ui.Modal, title="Créer un rôle"):
    name = ui.TextInput(label="Nom du rôle", max_length=100)

    def __init__(self, panel):
        super().__init__()
        self.panel = panel

    async def on_submit(self, interaction: discord.Interaction):
        if not await has_level(self.panel.ctx, 8):
            await interaction.response.send_message("Permission 8 requise.", ephemeral=True)
            return
        try:
            role = await interaction.guild.create_role(name=str(self.name.value), reason=f"Créé par {interaction.user}")
            await interaction.response.send_message(view=V2Panel("Rôle créé", f"{role.mention} a été créé."), ephemeral=True)
        except discord.Forbidden:
            await interaction.response.send_message("Je n'ai pas la permission de créer ce rôle.", ephemeral=True)


class RoleColorModal(ui.Modal, title="Couleur du rôle"):
    primary = ui.TextInput(label="Couleur principale (HEX)", placeholder="#5865F2", max_length=7)
    secondary = ui.TextInput(label="Deuxième couleur (facultative)", placeholder="#EB459E", required=False, max_length=7)

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        role = panel.selected_role
        if role:
            self.primary.default = f"#{role.colour.value:06X}" if role.colour.value else "#5865F2"
            self.secondary.default = f"#{role.secondary_colour.value:06X}" if role.secondary_colour else ""

    @staticmethod
    def parse_color(value: str) -> int | None:
        value = value.strip().removeprefix("#")
        if not value:
            return None
        if len(value) != 6 or any(char not in "0123456789abcdefABCDEF" for char in value):
            raise ValueError
        return int(value, 16)

    async def on_submit(self, interaction: discord.Interaction):
        if not await has_level(self.panel.ctx, 7):
            await interaction.response.send_message("Permission 7 requise.", ephemeral=True)
            return
        role = self.panel.selected_role
        if role is None:
            await interaction.response.send_message("Sélectionne d'abord un rôle dans le panneau.", ephemeral=True)
            return
        if not self.panel.can_manage(role):
            await interaction.response.send_message("Hiérarchie de rôles insuffisante.", ephemeral=True)
            return
        try:
            primary = self.parse_color(str(self.primary.value))
            secondary = self.parse_color(str(self.secondary.value))
            if primary is None:
                raise ValueError
        except ValueError:
            await interaction.response.send_message("Code invalide. Utilise le format HEX, par exemple #5865F2.", ephemeral=True)
            return
        try:
            await role.edit(
                colour=discord.Colour(primary),
                secondary_colour=discord.Colour(secondary) if secondary is not None else None,
                reason=f"Couleur modifiée par {interaction.user}",
            )
        except discord.HTTPException:
            await interaction.response.send_message(
                "Discord a refusé le dégradé. Les dégradés nécessitent la fonctionnalité **Enhanced Role Colors** sur le serveur. Vérifie aussi les permissions du bot.",
                ephemeral=True,
            )
            return
        kind = "dégradé" if secondary is not None else "couleur unie"
        await interaction.response.send_message(view=V2Panel("Couleur modifiée", f"{kind.capitalize()} de {role.mention} mise à jour."), ephemeral=True)


class RoleIconModal(ui.Modal, title="Icône du rôle"):
    emoji = ui.TextInput(
        label="Emoji Unicode (facultatif)",
        placeholder="⭐",
        required=False,
        max_length=32,
    )
    image_url = ui.TextInput(
        label="URL d'une image (facultatif)",
        placeholder="https://exemple.com/icone.png",
        required=False,
        max_length=500,
    )

    def __init__(self, panel):
        super().__init__()
        self.panel = panel

    async def on_submit(self, interaction: discord.Interaction):
        if not await has_level(self.panel.ctx, 7):
            await interaction.response.send_message("Permission 7 requise.", ephemeral=True)
            return
        role = self.panel.selected_role
        if role is None:
            await interaction.response.send_message("Sélectionne d'abord un rôle dans le panneau.", ephemeral=True)
            return
        if not self.panel.can_manage(role):
            await interaction.response.send_message("Hiérarchie de rôles insuffisante.", ephemeral=True)
            return

        emoji_value = str(self.emoji.value).strip()
        url = str(self.image_url.value).strip()
        if emoji_value and url:
            await interaction.response.send_message("Choisis un emoji ou une image, pas les deux.", ephemeral=True)
            return

        try:
            icon_bytes = None
            unicode_emoji = None
            if emoji_value:
                parsed = discord.PartialEmoji.from_str(emoji_value)
                if parsed.id is not None:
                    server_emoji = self.panel.guild.get_emoji(parsed.id)
                    if server_emoji is None:
                        await interaction.response.send_message(
                            "Cet emoji personnalisé n'appartient pas à ce serveur ou n'est plus disponible.",
                            ephemeral=True,
                        )
                        return
                    icon_bytes = await server_emoji.url.read()
                else:
                    unicode_emoji = emoji_value
            elif url:
                import aiohttp
                timeout = aiohttp.ClientTimeout(total=12)
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.get(url, allow_redirects=True) as response:
                        if response.status != 200:
                            raise ValueError("Le téléchargement de l'image a échoué.")
                        content_type = response.headers.get("Content-Type", "").split(";")[0].lower()
                        if content_type not in ("image/png", "image/jpeg", "image/gif", "image/webp"):
                            raise ValueError("L'URL doit pointer vers une image PNG, JPEG, GIF ou WebP.")
                        icon_bytes = await response.content.read(256 * 1024 + 1)
                        if len(icon_bytes) > 256 * 1024:
                            raise ValueError("L'image ne doit pas dépasser 256 Ko.")
                        if not icon_bytes:
                            raise ValueError("L'image est vide.")

            await role.edit(
                display_icon=icon_bytes if icon_bytes is not None else unicode_emoji,
                reason=f"Icône modifiée par {interaction.user}",
            )
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)
            return
        except discord.HTTPException:
            await interaction.response.send_message(
                "Discord a refusé cette icône. Vérifie que le serveur dispose de la fonctionnalité **ROLE_ICONS** et que le bot peut gérer ce rôle.",
                ephemeral=True,
            )
            return
        except Exception:
            await interaction.response.send_message(
                "Impossible de récupérer cette image ou cet emoji. Vérifie qu'il est toujours disponible et réessaie.",
                ephemeral=True,
            )
            return

        message = f"Icône de {role.mention} mise à jour." if (emoji_value or url) else f"Icône de {role.mention} supprimée."
        await interaction.response.send_message(view=V2Panel("Icône modifiée", message), ephemeral=True)


class ServerEmojiSelectView(ui.LayoutView):
    def __init__(self, panel):
        super().__init__(timeout=180)
        self.panel = panel
        self.page = 0
        self.page_size = 25
        self.selected_emoji_id = None
        self.render()

    @property
    def emojis(self):
        return sorted(self.panel.guild.emojis, key=lambda emoji: emoji.name.casefold())

    def render(self):
        self.clear_items()
        container = ui.Container()
        emojis = self.emojis
        total_pages = max(1, (len(emojis) + self.page_size - 1) // self.page_size)
        self.page = min(self.page, total_pages - 1)
        selected = self.panel.guild.get_emoji(self.selected_emoji_id) if self.selected_emoji_id else None
        container.add_item(ui.TextDisplay(
            f"**Choisir une icône pour {self.panel.selected_role.mention}**\n"
            f"Emojis du serveur · Page {self.page + 1}/{total_pages}\n"
            f"**Sélection :** {selected if selected else 'Aucun emoji sélectionné'}"
        ))
        container.add_item(ui.Separator())

        if not emojis:
            container.add_item(ui.TextDisplay("Ce serveur ne possède aucun emoji personnalisé."))
        else:
            row = ui.ActionRow()
            options = [
                discord.SelectOption(
                    label=emoji.name[:100],
                    value=str(emoji.id),
                    emoji=emoji,
                    description="Emoji animé" if emoji.animated else "Emoji du serveur",
                    default=(emoji.id == self.selected_emoji_id),
                )
                for emoji in emojis[self.page * self.page_size:(self.page + 1) * self.page_size]
            ]
            select = ui.Select(placeholder="1. Choisir un emoji", options=options)
            async def select_cb(interaction):
                self.selected_emoji_id = int(select.values[0])
                self.render()
                await interaction.response.edit_message(view=self)
            select.callback = select_cb
            row.add_item(select)
            container.add_item(row)

        nav = ui.ActionRow()
        previous = ui.Button(label="Précédent", style=discord.ButtonStyle.secondary, disabled=self.page == 0)
        next_page = ui.Button(label="Suivant", style=discord.ButtonStyle.secondary, disabled=self.page >= total_pages - 1)
        apply_button = ui.Button(label="Appliquer l'emoji", style=discord.ButtonStyle.success, disabled=self.selected_emoji_id is None)
        clear = ui.Button(label="Retirer l'icône", style=discord.ButtonStyle.danger)
        custom = ui.Button(label="Autre icône / URL", style=discord.ButtonStyle.secondary)

        async def apply_cb(interaction):
            role = self.panel.selected_role
            emoji = self.panel.guild.get_emoji(self.selected_emoji_id) if self.selected_emoji_id else None
            if role is None or emoji is None:
                await interaction.response.send_message("Sélectionne d'abord un emoji et un rôle valide.", ephemeral=True)
                return
            if not self.panel.can_manage(role):
                await interaction.response.send_message("Hiérarchie de rôles insuffisante.", ephemeral=True)
                return
            await interaction.response.defer()
            try:
                import aiohttp
                asset_url = f"https://cdn.discordapp.com/emojis/{emoji.id}.png?size=128&quality=lossless"
                timeout = aiohttp.ClientTimeout(total=15)
                async with aiohttp.ClientSession(timeout=timeout) as session:
                    async with session.get(asset_url, allow_redirects=True) as response:
                        if response.status != 200:
                            raise RuntimeError(f"CDN Discord HTTP {response.status}")
                        image_bytes = await response.read()
                if not image_bytes or len(image_bytes) > 256 * 1024:
                    raise RuntimeError("Image vide ou supérieure à 256 Ko.")
            except Exception as error:
                import logging
                logging.getLogger(__name__).warning(
                    "Impossible de télécharger l'emoji %s (%s): %s", emoji.id, emoji.name, error
                )
                await interaction.edit_original_response(
                    view=V2Panel("Erreur", f"Téléchargement de l'emoji impossible ({type(error).__name__}).")
                )
                return
            try:
                await role.edit(
                    display_icon=image_bytes,
                    reason=f"Icône définie depuis un emoji du serveur par {interaction.user}",
                )
            except (discord.HTTPException, TypeError, ValueError) as error:
                import logging
                logging.getLogger(__name__).exception("Échec modification icône rôle %s", role.id)
                detail = f"Discord a refusé l'icône (HTTP {error.status})." if isinstance(error, discord.HTTPException) else f"Erreur de paramètre : {error}"
                await interaction.edit_original_response(
                    view=V2Panel("Impossible de modifier l'icône", f"{detail} Vérifie que le serveur possède ROLE_ICONS et que le bot peut gérer ce rôle.")
                )
                return
            await interaction.edit_original_response(
                view=V2Panel("Icône modifiée", f"L'emoji {emoji} est maintenant l'icône de {role.mention}.")
            )

        async def previous_cb(interaction):
            self.page -= 1
            self.render()
            await interaction.response.edit_message(view=self)

        async def next_cb(interaction):
            self.page += 1
            self.render()
            await interaction.response.edit_message(view=self)

        async def clear_cb(interaction):
            role = self.panel.selected_role
            if role is None or not self.panel.can_manage(role):
                await interaction.response.send_message("Sélectionne un rôle que le bot peut gérer.", ephemeral=True)
                return
            await interaction.response.defer()
            try:
                await role.edit(display_icon=None, reason=f"Icône retirée par {interaction.user}")
            except discord.HTTPException as error:
                await interaction.edit_original_response(
                    view=V2Panel("Erreur", f"Discord a refusé la suppression de l'icône (HTTP {error.status}).")
                )
                return
            await interaction.edit_original_response(view=V2Panel("Icône retirée", f"L'icône de {role.mention} a été supprimée."))

        async def custom_cb(interaction):
            await interaction.response.send_modal(RoleIconModal(self.panel))

        previous.callback = previous_cb
        next_page.callback = next_cb
        apply_button.callback = apply_cb
        clear.callback = clear_cb
        custom.callback = custom_cb
        nav.add_item(previous)
        nav.add_item(next_page)
        nav.add_item(apply_button)
        nav.add_item(clear)
        nav.add_item(custom)
        container.add_item(nav)
        self.add_item(container)


class RolePanel(ui.LayoutView):
    def __init__(self, ctx: commands.Context):
        super().__init__(timeout=600)
        self.ctx = ctx
        self.guild = ctx.guild
        self.selected_member = None
        self.selected_role = None
        self.action = "add"
        self.render()

    def can_manage(self, role: discord.Role) -> bool:
        me = self.guild.me
        return role != self.guild.default_role and not role.managed and role < me.top_role and (
            self.ctx.author.id == self.guild.owner_id or role < self.ctx.author.top_role
        )

    def render(self):
        self.clear_items()
        container = ui.Container()
        container.add_item(ui.TextDisplay("**Gestion des rôles**\nUn seul panneau pour attribuer, retirer, créer, supprimer, recolorer et consulter les rôles."))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(
            f"**Membre :** {self.selected_member.mention if self.selected_member else 'Non sélectionné'}\n"
            f"**Rôle :** {self.selected_role.mention if self.selected_role else 'Non sélectionné'}"
        ))
        row = ui.ActionRow()
        member_select = ui.UserSelect(placeholder="Choisir un membre")
        async def member_cb(interaction):
            user = member_select.values[0]
            self.selected_member = self.guild.get_member(user.id)
            self.render()
            await interaction.response.defer()
            await interaction.edit_original_response(view=self)
        member_select.callback = member_cb
        row.add_item(member_select)
        container.add_item(row)

        row = ui.ActionRow()
        role_select = ui.RoleSelect(placeholder="Choisir un rôle")
        async def role_cb(interaction):
            selected = role_select.values[0]
            role_id = getattr(selected, "id", None)
            self.selected_role = self.guild.get_role(role_id) if role_id else None
            if self.selected_role is None:
                await interaction.response.send_message("Impossible de retrouver ce rôle. Ouvre à nouveau le panneau et réessaie.", ephemeral=True)
                return
            self.render()
            await interaction.response.defer()
            await interaction.edit_original_response(view=self)
        role_select.callback = role_cb
        row.add_item(role_select)
        container.add_item(row)

        row = ui.ActionRow()
        action_select = ui.Select(placeholder="Choisir une opération", options=[
            discord.SelectOption(label="Ajouter le rôle au membre", value="add"),
            discord.SelectOption(label="Retirer le rôle du membre", value="remove"),
            discord.SelectOption(label="Supprimer le rôle", value="delete"),
            discord.SelectOption(label="Afficher les membres du rôle", value="members"),
        ])
        async def action_cb(interaction):
            self.action = action_select.values[0]
            await interaction.response.defer()
        action_select.callback = action_cb
        row.add_item(action_select)
        container.add_item(row)

        row = ui.ActionRow()
        execute = ui.Button(label="Exécuter", style=discord.ButtonStyle.primary)
        create = ui.Button(label="Créer un rôle", style=discord.ButtonStyle.success)
        color = ui.Button(label="Modifier la couleur", style=discord.ButtonStyle.secondary)
        listing = ui.Button(label="Liste des rôles", style=discord.ButtonStyle.secondary)
        execute.callback = self.execute
        create.callback = self.create
        color.callback = self.color
        listing.callback = self.list_roles
        row.add_item(execute)
        row.add_item(create)
        row.add_item(color)
        row.add_item(listing)
        container.add_item(row)

        icon_row = ui.ActionRow()
        icon_button = ui.Button(label="Modifier l'icône", style=discord.ButtonStyle.secondary)
        icon_button.callback = self.role_icon
        icon_row.add_item(icon_button)
        container.add_item(icon_row)
        self.add_item(container)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Ce panneau appartient à la personne qui l'a ouvert.", ephemeral=True)
            return False
        return True

    async def execute(self, interaction: discord.Interaction):
        role = self.selected_role
        if role is None:
            await interaction.response.send_message("Sélectionne un rôle.", ephemeral=True)
            return
        if self.action in ("add", "remove"):
            if not await has_level(self.ctx, 5):
                await interaction.response.send_message("Permission 5 requise.", ephemeral=True)
                return
            member = self.selected_member
            if member is None:
                await interaction.response.send_message("Sélectionne un membre.", ephemeral=True)
                return
            if not self.can_manage(role):
                await interaction.response.send_message("Hiérarchie de rôles insuffisante.", ephemeral=True)
                return
            try:
                if self.action == "add":
                    await member.add_roles(role, reason=f"Ajouté par {interaction.user}")
                    message = f"{role.mention} ajouté à {member.mention}."
                else:
                    await member.remove_roles(role, reason=f"Retiré par {interaction.user}")
                    message = f"{role.mention} retiré à {member.mention}."
                await interaction.response.send_message(view=V2Panel("Opération effectuée", message), ephemeral=True)
            except discord.Forbidden:
                await interaction.response.send_message("Discord a refusé cette opération. Vérifie les permissions du bot.", ephemeral=True)
        elif self.action == "delete":
            if not await has_level(self.ctx, 8):
                await interaction.response.send_message("Permission 8 requise.", ephemeral=True)
                return
            if not self.can_manage(role):
                await interaction.response.send_message("Hiérarchie de rôles insuffisante.", ephemeral=True)
                return
            name = role.name
            await role.delete(reason=f"Supprimé par {interaction.user}")
            self.selected_role = None
            self.render()
            await interaction.response.edit_message(view=self)
            await interaction.followup.send(view=V2Panel("Rôle supprimé", f"Le rôle **{name}** a été supprimé."), ephemeral=True)
        elif self.action == "members":
            if not await has_level(self.ctx, 2):
                await interaction.response.send_message("Permission 2 requise.", ephemeral=True)
                return
            names = [m.mention for m in role.members]
            body = "\n".join(names[:50]) or "Aucun membre ne possède ce rôle."
            if len(names) > 50:
                body += f"\n… et {len(names)-50} autre(s)."
            await interaction.response.send_message(view=V2Panel(f"Membres de {role.name}", body), ephemeral=True)

    async def create(self, interaction: discord.Interaction):
        if not await has_level(self.ctx, 8):
            await interaction.response.send_message("Permission 8 requise.", ephemeral=True)
            return
        await interaction.response.send_modal(CreateRoleModal(self))

    async def color(self, interaction: discord.Interaction):
        if not await has_level(self.ctx, 7):
            await interaction.response.send_message("Permission 7 requise.", ephemeral=True)
            return
        if self.selected_role is None:
            await interaction.response.send_message("Sélectionne d'abord un rôle.", ephemeral=True)
            return
        await interaction.response.send_modal(RoleColorModal(self))

    async def role_icon(self, interaction: discord.Interaction):
        if not await has_level(self.ctx, 7):
            await interaction.response.send_message("Permission 7 requise.", ephemeral=True)
            return
        if self.selected_role is None:
            await interaction.response.send_message("Sélectionne d'abord un rôle.", ephemeral=True)
            return
        view = ServerEmojiSelectView(self)
        await interaction.response.send_message(view=view, ephemeral=True)

    async def list_roles(self, interaction: discord.Interaction):
        if not await has_level(self.ctx, 2):
            await interaction.response.send_message("Permission 2 requise.", ephemeral=True)
            return
        lines = [f"• {r.mention} · {len(r.members)} membre(s)" for r in reversed(self.guild.roles) if r != self.guild.default_role]
        await interaction.response.send_message(view=V2Panel("Liste des rôles", "\n".join(lines[:60]) or "Aucun rôle."), ephemeral=True)


class RoleTools(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    def _can_manage(self, ctx: commands.Context, role: discord.Role) -> bool:
        # Même le propriétaire du serveur ne peut pas dépasser la hiérarchie du bot.
        if role == ctx.guild.default_role or role.managed or role >= ctx.guild.me.top_role:
            return False
        return ctx.author.id == ctx.guild.owner_id or role < ctx.author.top_role

    def _resolve_role(self, guild: discord.Guild, value: str) -> discord.Role | None:
        """Résout un rôle depuis une mention, un ID ou son nom exact (espaces compris)."""
        value = value.strip()
        role_id = None
        if value.startswith("<@&") and value.endswith(">"):
            value = value[3:-1]
        if value.isdigit():
            role_id = int(value)
            role = guild.get_role(role_id)
            if role is not None:
                return role
        matches = [role for role in guild.roles if role.name.casefold() == value.casefold()]
        return matches[0] if len(matches) == 1 else None

    @commands.command(name="rolepanel")
    @commands.guild_only()
    @permission_level(2)
    async def rolepanel(self, ctx: commands.Context):
        await ctx.send(view=RolePanel(ctx))

    async def _member_and_role_from_arguments(self, ctx: commands.Context, arguments: str):
        """Accepte un membre en premier argument ou le membre auquel on répond."""
        arguments = arguments.strip()
        reference = ctx.message.reference
        if reference is not None:
            replied = reference.resolved
            if isinstance(replied, discord.Message):
                target = replied.author
            elif isinstance(replied, discord.Member):
                target = replied
            else:
                replied_message = await ctx.channel.fetch_message(reference.message_id)
                target = replied_message.author
            member = target if isinstance(target, discord.Member) else ctx.guild.get_member(target.id)
            role_name = arguments
        else:
            if not arguments:
                raise commands.BadArgument("Indique un membre puis un rôle, ou réponds au message d'un membre avec le nom du rôle.")
            member_token, separator, role_name = arguments.partition(" ")
            member = await commands.MemberConverter().convert(ctx, member_token)
            role_name = role_name.strip() if separator else ""

        if member is None or member.guild.id != ctx.guild.id:
            raise commands.BadArgument("Impossible de retrouver le membre ciblé sur ce serveur.")
        if not role_name:
            raise commands.BadArgument("Indique le nom, la mention ou l'identifiant du rôle.")
        return member, role_name

    @commands.command(name="addrole", aliases=["roleadd"])
    @permission_level(5)
    @commands.guild_only()
    async def addrole(self, ctx: commands.Context, *, arguments: str):
        member, role_name = await self._member_and_role_from_arguments(ctx, arguments)
        role = self._resolve_role(ctx.guild, role_name)
        if role is None:
            await ctx.send(view=V2Panel("Rôle introuvable", f"Aucun rôle ne correspond exactement à **{discord.utils.escape_markdown(role_name)}**. Tu peux utiliser son nom, sa mention ou son ID."))
            return
        if not self._can_manage(ctx, role):
            await ctx.send(view=V2Panel("Action refusée", "Hiérarchie de rôles insuffisante."))
            return
        try:
            await member.add_roles(role, reason=f"Ajouté par {ctx.author}")
        except discord.Forbidden:
            await ctx.send(view=V2Panel("Permission insuffisante", "Discord refuse l'attribution. Vérifie la permission **Gérer les rôles** et la position du rôle de CrowBots."))
            return
        except discord.NotFound:
            await ctx.send(view=V2Panel("Élément introuvable", "Le membre ou le rôle n'existe plus sur ce serveur."))
            return
        except discord.HTTPException as error:
            await ctx.send(view=V2Panel("Erreur Discord", f"Discord n'a pas pu attribuer le rôle (code HTTP {error.status}). Réessaie."))
            return
        await ctx.send(view=V2Panel("Rôle ajouté", f"{role.mention} ajouté à {member.mention}."))

    @commands.command(name="delrole", aliases=["removerole", "role-remove"])
    @permission_level(5)
    @commands.guild_only()
    async def delrole(self, ctx: commands.Context, *, arguments: str):
        member, role_name = await self._member_and_role_from_arguments(ctx, arguments)
        role = self._resolve_role(ctx.guild, role_name)
        if role is None:
            await ctx.send(view=V2Panel("Rôle introuvable", f"Aucun rôle ne correspond exactement à **{discord.utils.escape_markdown(role_name)}**. Tu peux utiliser son nom, sa mention ou son ID."))
            return
        if not self._can_manage(ctx, role):
            await ctx.send(view=V2Panel("Action refusée", "Hiérarchie de rôles insuffisante."))
            return
        try:
            await member.remove_roles(role, reason=f"Retiré par {ctx.author}")
        except discord.Forbidden:
            await ctx.send(view=V2Panel("Permission insuffisante", "Discord refuse le retrait. Vérifie la permission **Gérer les rôles** et la position du rôle de CrowBots."))
            return
        except discord.NotFound:
            await ctx.send(view=V2Panel("Élément introuvable", "Le membre ou le rôle n'existe plus sur ce serveur."))
            return
        except discord.HTTPException as error:
            await ctx.send(view=V2Panel("Erreur Discord", f"Discord n'a pas pu retirer le rôle (code HTTP {error.status}). Réessaie."))
            return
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
        await ctx.send(view=V2Panel("Liste des rôles", "\n".join(lines[:60]) or "Aucun rôle."))


    @commands.command(name="nick")
    @commands.guild_only()
    @permission_level(7)
    @commands.has_permissions(manage_nicknames=True)
    @commands.bot_has_permissions(manage_nicknames=True)
    async def nick(self, ctx: commands.Context, member: discord.Member, *, nickname: str):
        nickname = nickname.strip()
        if not nickname or len(nickname) > 32:
            await ctx.send(view=V2Panel("Pseudo invalide", "Le pseudo doit contenir entre 1 et 32 caractères."))
            return
        try:
            await member.edit(nick=nickname, reason=f"Pseudo modifié par {ctx.author} ({ctx.author.id})")
        except discord.Forbidden:
            await ctx.send(view=V2Panel("Action refusée", "Je ne peux pas modifier le pseudo de ce membre. Vérifie la hiérarchie des rôles et les permissions."))
            return
        except discord.HTTPException:
            await ctx.send(view=V2Panel("Erreur Discord", "Impossible de modifier ce pseudo pour le moment."))
            return
        await ctx.send(view=V2Panel("Pseudo modifié", f"Le pseudo de **{discord.utils.escape_markdown(str(member))}** est maintenant **{discord.utils.escape_markdown(nickname)}**."))

    @commands.command(name="lockname")
    @commands.guild_only()
    @permission_level(8)
    @commands.has_permissions(manage_nicknames=True)
    @commands.bot_has_permissions(manage_nicknames=True)
    async def lockname(self, ctx: commands.Context, member: discord.Member, *, nickname: str):
        nickname = nickname.strip()
        if not nickname or len(nickname) > 32:
            await ctx.send(view=V2Panel("Pseudo invalide", "Le pseudo doit contenir entre 1 et 32 caractères."))
            return
        try:
            await member.edit(nick=nickname, reason=f"Pseudo verrouillé par {ctx.author} ({ctx.author.id})")
        except discord.Forbidden:
            await ctx.send(view=V2Panel("Action refusée", "Je ne peux pas modifier le pseudo de ce membre. Vérifie la hiérarchie des rôles et les permissions."))
            return
        except discord.HTTPException:
            await ctx.send(view=V2Panel("Erreur Discord", "Impossible de modifier ce pseudo pour le moment."))
            return
        await self.bot.db.set_locked_nickname(ctx.guild.id, member.id, nickname)
        await ctx.send(view=V2Panel("Pseudo verrouillé", f"**{discord.utils.escape_markdown(str(member))}** doit conserver le pseudo **{discord.utils.escape_markdown(nickname)}**."))

    @commands.command(name="unlockname")
    @commands.guild_only()
    @permission_level(8)
    @commands.has_permissions(manage_nicknames=True)
    async def unlockname(self, ctx: commands.Context, member: discord.Member):
        removed = await self.bot.db.remove_locked_nickname(ctx.guild.id, member.id)
        if not removed:
            await ctx.send(view=V2Panel("Aucun verrouillage", "Ce membre n'a pas de pseudo verrouillé."))
            return
        await ctx.send(view=V2Panel("Pseudo déverrouillé", f"Le verrouillage du pseudo de {member.mention} a été retiré. Le membre peut de nouveau choisir son pseudo."))

    @commands.command(name="locknamelist")
    @commands.guild_only()
    @permission_level(2)
    async def locknamelist(self, ctx: commands.Context):
        entries = await self.bot.db.list_locked_nicknames(ctx.guild.id)
        if not entries:
            await ctx.send(view=V2Panel("Pseudos verrouillés", "Aucun pseudo n'est actuellement verrouillé."))
            return
        lines = []
        for user_id, nickname in entries[:50]:
            lines.append(f"• <@{user_id}> : **{discord.utils.escape_markdown(nickname)}**")
        if len(entries) > 50:
            lines.append(f"… et {len(entries) - 50} autre(s).")
        await ctx.send(view=V2Panel(f"Pseudos verrouillés ({len(entries)})", "\\n".join(lines)))

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member):
        if before.nick == after.nick:
            return
        locked = await self.bot.db.get_locked_nickname(after.guild.id, after.id)
        if locked is None or after.nick == locked:
            return
        try:
            await after.edit(nick=locked, reason="Restauration automatique d'un pseudo verrouillé")
        except (discord.Forbidden, discord.HTTPException):
            return


async def setup(bot: commands.Bot):
    await bot.add_cog(RoleTools(bot))
