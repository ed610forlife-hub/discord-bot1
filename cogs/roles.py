from __future__ import annotations

import discord
import asyncio
import json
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
        container = ui.Container(accent_colour=discord.Colour.from_rgb(88, 101, 242))
        emojis = self.emojis
        total_pages = max(1, (len(emojis) + self.page_size - 1) // self.page_size)
        self.page = min(self.page, total_pages - 1)
        selected = self.panel.guild.get_emoji(self.selected_emoji_id) if self.selected_emoji_id else None
        container.add_item(ui.TextDisplay(
            f"**Sélectionner une icône pour {self.panel.selected_role.mention}**\n"
            f"Emojis disponibles sur le serveur · Page {self.page + 1} sur {total_pages}\n"
            f"**Emoji choisi :** {selected if selected else 'Aucun emoji sélectionné pour le moment'}"
        ))
        container.add_item(ui.Separator())

        if not emojis:
            container.add_item(ui.TextDisplay("Aucun emoji personnalisé n’a encore été ajouté à ce serveur."))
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
                    view=V2Panel("Erreur", f"Je n’ai pas réussi à télécharger cet emoji ({type(error).__name__}). Vérifie que le bot peut accéder à l’emoji et réessaie.")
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
                    view=V2Panel("Impossible de modifier l'icône", f"{detail} Vérifie que les icônes de rôle sont activées sur le serveur et que le bot peut gérer le rôle sélectionné.")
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
                    view=V2Panel("Erreur", f"Discord n’a pas accepté la suppression de l’icône (erreur HTTP {error.status}). Vérifie les permissions du bot, puis réessaie.")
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
        container = ui.Container(accent_colour=discord.Colour.from_rgb(88, 101, 242))
        container.add_item(ui.TextDisplay("**Centre de gestion des rôles**\nChoisis un membre et un rôle pour gérer les attributions. Tu peux aussi créer ou supprimer des rôles, modifier leurs couleurs et consulter les informations disponibles."))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(
            f"**Membre ciblé :** {self.selected_member.mention if self.selected_member else 'Choisis un membre ci-dessus'}\n"
            f"**Rôle sélectionné :** {self.selected_role.mention if self.selected_role else 'Choisis un rôle ci-dessous'}"
        ))
        row = ui.ActionRow()
        member_select = ui.UserSelect(placeholder="Sélectionner le membre à gérer")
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
        role_select = ui.RoleSelect(placeholder="Sélectionner le rôle concerné")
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
                    message = f"Le rôle {role.mention} a été attribué à {member.mention}."
                else:
                    await member.remove_roles(role, reason=f"Retiré par {interaction.user}")
                    message = f"Le rôle {role.mention} a été retiré à {member.mention}."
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




class MassRolePanel(ui.LayoutView):
    _guild_locks: dict[int, asyncio.Lock] = {}

    def __init__(self, ctx, target_role, action="add", required_roles=None):
        super().__init__(timeout=900)
        self.ctx = ctx
        self.guild = ctx.guild
        self.target_role = target_role
        self.action = action
        self.required_roles = list(required_roles or [])
        self.forbidden_roles = []
        self.member_type = "humans"
        self.running = False
        self.stopped = False
        self.finished = False
        self.processed = self.changed = self.skipped = self.failed = 0
        self.total = 0
        self.message = None
        self.task = None
        self.render()

    def can_manage(self):
        me = self.guild.me
        return bool(me and self.target_role != self.guild.default_role
            and not self.target_role.managed and self.target_role < me.top_role
            and (self.ctx.author.id == self.guild.owner_id or self.target_role < self.ctx.author.top_role))

    def progress_percent(self):
        return int(self.processed * 100 / self.total) if self.total else 0

    def progress_bar(self):
        filled = min(10, self.progress_percent() // 10)
        return "[" + "█" * filled + "░" * (10 - filled) + "]"

    async def refresh_progress(self):
        if not self.message:
            return
        self.render()
        try:
            await self.message.edit(view=self)
        except discord.HTTPException:
            pass

    def render(self):
        self.clear_items()
        box = ui.Container(accent_colour=discord.Colour.from_rgb(88, 101, 242))
        action_text = "Ajouter" if self.action == "add" else "Retirer"
        box.add_item(ui.TextDisplay(
            f"**MassiveRole · {action_text}**\n"
            f"Rôle cible : {self.target_role.mention}\n"
            f"Membres : { {'humans':'Humains','bots':'Bots','all':'Tous'}[self.member_type] }\n"
            f"Rôles requis : {', '.join(r.name for r in self.required_roles) or 'Aucun'}\n"
            f"Rôles interdits : {', '.join(r.name for r in self.forbidden_roles) or 'Aucun'}\n"
            f"État : {'En cours' if self.running else 'Terminé' if self.finished else 'En attente'}\n"
            f"Progression : {self.processed}/{self.total} membres\\n"
            f"{self.progress_bar()} {self.progress_percent()}%\\n"
            f"Modifiés : {self.changed} · Ignorés : {self.skipped} · Erreurs : {self.failed}"
        ))
        box.add_item(ui.Separator())
        row = ui.ActionRow()
        member_select = ui.Select(placeholder="Type de membres", options=[
            discord.SelectOption(label="Humains (par défaut)", value="humans", default=self.member_type=="humans"),
            discord.SelectOption(label="Bots", value="bots", default=self.member_type=="bots"),
            discord.SelectOption(label="Tous", value="all", default=self.member_type=="all"),
        ], disabled=self.running or self.finished)
        async def member_cb(i):
            self.member_type = member_select.values[0]
            self.render()
            await i.response.edit_message(view=self)
        member_select.callback = member_cb
        row.add_item(member_select)
        box.add_item(row)
        row = ui.ActionRow()
        required_select = ui.RoleSelect(placeholder="Rôles requis (le membre doit tous les avoir)", min_values=0, max_values=25, disabled=self.running or self.finished)
        async def required_cb(i):
            self.required_roles = list(required_select.values)
            self.render()
            await i.response.edit_message(view=self)
        required_select.callback = required_cb
        row.add_item(required_select)
        box.add_item(row)
        row = ui.ActionRow()
        forbidden_select = ui.RoleSelect(placeholder="Rôles interdits (un seul suffit à exclure)", min_values=0, max_values=25, disabled=self.running or self.finished)
        async def forbidden_cb(i):
            self.forbidden_roles = list(forbidden_select.values)
            self.render()
            await i.response.edit_message(view=self)
        forbidden_select.callback = forbidden_cb
        row.add_item(forbidden_select)
        box.add_item(row)
        row = ui.ActionRow()
        launch = ui.Button(label="Lancer", style=discord.ButtonStyle.success, disabled=self.running or self.finished)
        stop = ui.Button(label="Arrêter", style=discord.ButtonStyle.danger, disabled=not self.running)
        async def launch_cb(i):
            if self.running or self.finished:
                await i.response.send_message("Cette opération a déjà été lancée.", ephemeral=True)
                return
            if not self.can_manage():
                await i.response.send_message("Hiérarchie insuffisante : le bot et toi devez pouvoir gérer ce rôle.", ephemeral=True)
                return
            lock = self._guild_locks.setdefault(self.guild.id, asyncio.Lock())
            if lock.locked():
                await i.response.send_message("Un MassiveRole est déjà en cours sur ce serveur.", ephemeral=True)
                return
            self.running = True
            self.render()
            await i.response.defer()
            await i.edit_original_response(view=self)
            self.task = asyncio.create_task(self.run_mass_role(lock))
        async def stop_cb(i):
            self.stopped = True
            await i.response.send_message("Arrêt demandé. Le bot termine l'action en cours puis s'arrête.", ephemeral=True)
            self.render()
            if self.message:
                try: await self.message.edit(view=self)
                except discord.HTTPException: pass
        launch.callback = launch_cb
        stop.callback = stop_cb
        row.add_item(launch)
        row.add_item(stop)
        box.add_item(row)
        self.add_item(box)

    async def run_mass_role(self, lock):
        async with lock:
            try:
                try:
                    await self.guild.chunk(cache=True)
                except (discord.Forbidden, discord.HTTPException, AttributeError):
                    pass
                members = list(self.guild.members)
                self.total = len(members)
                await self.refresh_progress()
                for member in members:
                    if self.stopped:
                        break
                    if (self.member_type == "humans" and member.bot) or (self.member_type == "bots" and not member.bot):
                        self.skipped += 1
                    else:
                        role_ids = {role.id for role in member.roles}
                        if any(role.id not in role_ids for role in self.required_roles) or any(role.id in role_ids for role in self.forbidden_roles):
                            self.skipped += 1
                        else:
                            has_target = self.target_role in member.roles
                            if (self.action == "add" and has_target) or (self.action == "remove" and not has_target):
                                self.skipped += 1
                            else:
                                try:
                                    if self.action == "add":
                                        await member.add_roles(self.target_role, reason=f"MassiveRole lancé par {self.ctx.author}")
                                    else:
                                        await member.remove_roles(self.target_role, reason=f"UnMassiveRole lancé par {self.ctx.author}")
                                    self.changed += 1
                                except (discord.Forbidden, discord.HTTPException):
                                    self.failed += 1
                    self.processed += 1
                    if self.processed % 10 == 0:
                        await self.refresh_progress()
                    await asyncio.sleep(0.15)
            finally:
                self.running = False
                self.finished = True
                await self.refresh_progress()


class RoleMenuOptionModal(ui.Modal, title="Ajouter une option"):
    role_id = ui.TextInput(label="ID du rôle", max_length=25)
    emoji = ui.TextInput(label="Emoji (facultatif)", required=False, max_length=100)
    label = ui.TextInput(label="Texte du choix (80 caractères max)", max_length=80)
    description = ui.TextInput(label="Description (facultative)", required=False, max_length=100)

    def __init__(self, panel):
        super().__init__()
        self.panel = panel

    async def on_submit(self, interaction):
        try:
            role = self.panel.guild.get_role(int(str(self.role_id.value).strip()))
        except ValueError:
            role = None
        if role is None:
            await interaction.response.send_message("ID de rôle invalide ou rôle introuvable.", ephemeral=True)
            return
        if not self.panel.can_manage(role):
            await interaction.response.send_message("Le bot doit avoir Gérer les rôles et être placé au-dessus de ce rôle.", ephemeral=True)
            return
        options = self.panel.config["options"]
        if len(options) >= 25 and not any(int(x["role_id"]) == role.id for x in options):
            await interaction.response.send_message("Maximum : 25 rôles par menu.", ephemeral=True)
            return
        item = {"role_id": role.id, "emoji": str(self.emoji.value).strip() or None,
                "label": str(self.label.value).strip() or role.name[:80],
                "description": str(self.description.value).strip() or None}
        index = next((i for i,x in enumerate(options) if int(x["role_id"]) == role.id), None)
        if index is None:
            options.append(item)
        else:
            options[index] = item
        # Reconstruire les composants pour réactiver le bouton Emoji du serveur
        # et le bouton de publication après l'ajout ou la modification d'un rôle.
        self.panel.render()
        if self.panel.message:
            await self.panel.message.edit(view=self.panel)
        await interaction.response.send_message('Option enregistrée. Le panneau a été actualisé.', ephemeral=True)



class RoleMenuEmbedModal(ui.Modal, title="Texte de l'embed"):
    title_input = ui.TextInput(label="Titre de l'embed", max_length=256, required=False)
    text_input = ui.TextInput(label="Texte / description", style=discord.TextStyle.paragraph, max_length=3500, required=False)
    footer_input = ui.TextInput(label="Pied de page (facultatif)", max_length=2048, required=False)

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.title_input.default = panel.config.get("embed_title", "Choisis tes rôles")
        self.text_input.default = panel.config.get("embed_text", "")
        self.footer_input.default = panel.config.get("embed_footer", "")

    async def on_submit(self, interaction):
        self.panel.config["embed_title"] = str(self.title_input.value).strip() or "Sélectionne les rôles que tu souhaites obtenir"
        self.panel.config["embed_text"] = str(self.text_input.value).strip()
        self.panel.config["embed_footer"] = str(self.footer_input.value).strip()
        if self.panel.message:
            await self.panel.message.edit(view=self.panel)
        await interaction.response.send_message("Texte de l'embed enregistré.", ephemeral=True)


class RoleMenuConditionsModal(ui.Modal, title="Conditions du menu"):
    required = ui.TextInput(label="Rôles requis (IDs séparés par virgules)", required=False, max_length=500)
    forbidden = ui.TextInput(label="Rôles interdits (IDs séparés par virgules)", required=False, max_length=500)

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.required.default = ", ".join(map(str, panel.config.get("required_roles", [])))
        self.forbidden.default = ", ".join(map(str, panel.config.get("forbidden_roles", [])))

    async def on_submit(self, interaction):
        def parse(value):
            result = []
            for part in str(value).split(","):
                part = part.strip()
                if not part:
                    continue
                if not part.isdigit() or self.panel.guild.get_role(int(part)) is None:
                    raise ValueError(part)
                result.append(int(part))
            return list(dict.fromkeys(result))[:25]
        try:
            self.panel.config["required_roles"] = parse(self.required.value)
            self.panel.config["forbidden_roles"] = parse(self.forbidden.value)
        except ValueError as error:
            await interaction.response.send_message(f"Rôle invalide : {error}", ephemeral=True)
            return
        if self.panel.message:
            await self.panel.message.edit(view=self.panel)
        await interaction.response.send_message('Conditions enregistrées.', ephemeral=True)



class RoleMenuEmojiSelectView(ui.LayoutView):
    def __init__(self, panel):
        super().__init__(timeout=180)
        self.panel = panel
        self.page = 0
        self.selected_role_id = None
        self.selected_emoji_id = None
        self.render()

    @property
    def emojis(self):
        return sorted(self.panel.guild.emojis, key=lambda emoji: emoji.name.casefold())

    async def _refresh(self, interaction):
        # Acknowledge immediately; editing a LayoutView can otherwise exceed
        # Discord's 3-second interaction deadline on slower clients.
        if not interaction.response.is_done():
            await interaction.response.defer()
        await interaction.edit_original_response(view=self)

    def render(self):
        self.clear_items()
        box = ui.Container(accent_colour=discord.Colour.from_rgb(88, 101, 242))
        emojis = self.emojis
        pages = max(1, (len(emojis) + 24) // 25)
        self.page = max(0, min(self.page, pages - 1))
        selected = self.panel.guild.get_emoji(self.selected_emoji_id) if self.selected_emoji_id else None
        role = self.panel.guild.get_role(self.selected_role_id) if self.selected_role_id else None
        box.add_item(ui.TextDisplay(
            "**Choisir l’emoji du rôle**\n"
            f"Rôle concerné : {role.mention if role else 'Sélectionne un rôle'}\n"
            f"Icône actuelle : {selected if selected else 'Aucun emoji sélectionné'}\n"
            f"Page {self.page + 1} sur {pages}"
        ))
        box.add_item(ui.Separator())

        role_options = [
            discord.SelectOption(
                label=(item.get("label") or str(item["role_id"]))[:100],
                value=str(item["role_id"]),
                default=int(item["role_id"]) == self.selected_role_id
            )
            for item in self.panel.config["options"][:25]
        ]
        role_select = ui.Select(placeholder="1. Choisir le rôle concerné", options=role_options)
        async def role_cb(interaction):
            self.selected_role_id = int(role_select.values[0])
            self.render()
            await self._refresh(interaction)
        role_select.callback = role_cb
        row = ui.ActionRow()
        row.add_item(role_select)
        box.add_item(row)

        if emojis:
            emoji_options = [
                discord.SelectOption(
                    label=emoji.name[:100],
                    value=str(emoji.id),
                    emoji=emoji,
                    description="Emoji animé" if emoji.animated else "Emoji du serveur",
                    default=emoji.id == self.selected_emoji_id
                )
                for emoji in emojis[self.page * 25:(self.page + 1) * 25]
            ]
            emoji_select = ui.Select(placeholder="2. Choisir un emoji", options=emoji_options)
            async def emoji_cb(interaction):
                self.selected_emoji_id = int(emoji_select.values[0])
                self.render()
                await self._refresh(interaction)
            emoji_select.callback = emoji_cb
            row = ui.ActionRow()
            row.add_item(emoji_select)
            box.add_item(row)
        else:
            box.add_item(ui.TextDisplay("Aucun emoji personnalisé n’a encore été ajouté à ce serveur."))

        row = ui.ActionRow()
        previous = ui.Button(label="Précédent", style=discord.ButtonStyle.secondary, disabled=self.page == 0)
        following = ui.Button(label="Suivant", style=discord.ButtonStyle.secondary, disabled=self.page >= pages - 1)
        apply_button = ui.Button(
            label="Appliquer",
            style=discord.ButtonStyle.success,
            disabled=self.selected_role_id is None or self.selected_emoji_id is None
        )
        async def previous_cb(interaction):
            self.page = max(0, self.page - 1)
            self.selected_emoji_id = None
            self.render()
            await self._refresh(interaction)
        async def following_cb(interaction):
            self.page = min(pages - 1, self.page + 1)
            self.selected_emoji_id = None
            self.render()
            await self._refresh(interaction)
        async def apply_cb(interaction):
            if not interaction.response.is_done():
                await interaction.response.defer(ephemeral=True)
            item = next((x for x in self.panel.config["options"] if int(x["role_id"]) == self.selected_role_id), None)
            emoji = self.panel.guild.get_emoji(self.selected_emoji_id) if self.selected_emoji_id else None
            if item is None or emoji is None:
                await interaction.edit_original_response(content="Sélection invalide. Recommence.", view=None)
                return
            item["emoji"] = str(emoji)
            self.panel.render()
            if self.panel.message:
                await self.panel.message.edit(view=self.panel)
            await interaction.edit_original_response(content="Emoji du serveur appliqué à l'option.", view=None)
        previous.callback = previous_cb
        following.callback = following_cb
        apply_button.callback = apply_cb
        row.add_item(previous)
        row.add_item(following)
        row.add_item(apply_button)
        box.add_item(row)
        self.add_item(box)


class RoleMenuPanel(ui.LayoutView):
    def __init__(self, ctx, target_id=None, config=None):
        super().__init__(timeout=600)
        self.ctx, self.guild, self.target_id = ctx, ctx.guild, target_id
        self.message = None
        self.config = config or {"style":"buttons","multiple":True,"mode":"both","options":[],"required_roles":[],"forbidden_roles":[],"embed_title":"Choisis tes rôles","embed_text":"","embed_footer":"","channel_id":ctx.channel.id}
        self.config.setdefault("channel_id", ctx.channel.id)
        self.render()

    def can_manage(self, role):
        me = self.guild.me
        return role != self.guild.default_role and not role.managed and role < me.top_role and (
            self.ctx.author.id == self.guild.owner_id or role < self.ctx.author.top_role
        )

    def render(self):
        self.clear_items()
        box = ui.Container(accent_colour=discord.Colour.from_rgb(88, 101, 242))
        lines = ["**Récapitulatif du menu de rôles**",
                 f"Style : {self.config['style']} | Plusieurs : {'oui' if self.config['multiple'] else 'non'} | Action : {self.config['mode']}",
                 f"Rôles requis : {len(self.config.get('required_roles', []))} | Interdits : {len(self.config.get('forbidden_roles', []))}",
                 "", "**Options :**"]
        for item in self.config["options"]:
            role = self.guild.get_role(int(item["role_id"]))
            lines.append(f"• {item.get('emoji') or '▫️'} {role.mention if role else 'rôle supprimé'} — {discord.utils.escape_markdown(item.get('label',''))}")
        if not self.config["options"]:
            lines.append("Aucun rôle n’a encore été ajouté à ce menu. Utilise le bouton ci-dessous pour créer la première option.")
        box.add_item(ui.TextDisplay("\n".join(lines)))
        box.add_item(ui.Separator())

        channels = [
            ch for ch in self.guild.text_channels
            if ch.permissions_for(self.guild.me).view_channel and ch.permissions_for(self.guild.me).send_messages
        ]
        channels.sort(key=lambda ch: (ch.category.position if ch.category else -1, ch.position))
        current_channel = self.guild.get_channel(int(self.config.get("channel_id", self.ctx.channel.id)))
        channel_pages = max(1, (len(channels) + 24) // 25)
        self.channel_page = max(0, min(getattr(self, "channel_page", 0), channel_pages - 1))
        page_channels = channels[self.channel_page * 25:(self.channel_page + 1) * 25]
        box.add_item(ui.TextDisplay(
            "**Destination du menu**\n"
            f"Salon sélectionné : {current_channel.mention if isinstance(current_channel, discord.TextChannel) else 'Aucun salon'}\n"
            f"Page {self.channel_page + 1}/{channel_pages} · {len(channels)} salons accessibles"
        ))
        channel_select = ui.Select(
            placeholder="Choisis le salon de publication",
            options=[
                discord.SelectOption(
                    label=f"#{ch.name}"[:100],
                    value=str(ch.id),
                    description=(ch.category.name[:100] if ch.category else "Sans catégorie"),
                    default=current_channel is not None and current_channel.id == ch.id
                )
                for ch in page_channels
            ],
            min_values=1,
            max_values=1,
            disabled=not page_channels
        )
        async def channel_cb(i):
            self.config["channel_id"] = int(channel_select.values[0])
            self.render()
            await i.response.edit_message(view=self)
        channel_select.callback = channel_cb
        row = ui.ActionRow()
        row.add_item(channel_select)
        box.add_item(row)
        row = ui.ActionRow()
        previous_channel_page = ui.Button(label="Salons précédents", style=discord.ButtonStyle.secondary, disabled=self.channel_page == 0)
        next_channel_page = ui.Button(label="Autres salons", style=discord.ButtonStyle.secondary, disabled=self.channel_page >= channel_pages - 1)
        async def previous_channel_cb(i):
            self.channel_page = max(0, self.channel_page - 1)
            self.render()
            await i.response.edit_message(view=self)
        async def next_channel_cb(i):
            self.channel_page = min(channel_pages - 1, self.channel_page + 1)
            self.render()
            await i.response.edit_message(view=self)
        previous_channel_page.callback = previous_channel_cb
        next_channel_page.callback = next_channel_cb
        row.add_item(previous_channel_page)
        row.add_item(next_channel_page)
        box.add_item(row)

        row = ui.ActionRow()
        add = ui.Button(label="Ajouter / modifier un rôle", style=discord.ButtonStyle.success)
        cond = ui.Button(label="Conditions", style=discord.ButtonStyle.secondary)
        async def add_cb(i): await i.response.send_modal(RoleMenuOptionModal(self))
        async def cond_cb(i): await i.response.send_modal(RoleMenuConditionsModal(self))
        add.callback, cond.callback = add_cb, cond_cb
        row.add_item(add); row.add_item(cond); box.add_item(row)

        server_emoji = ui.Button(label="Emoji du serveur", style=discord.ButtonStyle.secondary, disabled=not self.config["options"])
        async def server_emoji_cb(i):
            await i.response.send_message(view=RoleMenuEmojiSelectView(self), ephemeral=True)
        server_emoji.callback = server_emoji_cb
        row = ui.ActionRow()
        row.add_item(server_emoji)
        box.add_item(row)

        embed_text = ui.Button(label="Texte de l'embed", style=discord.ButtonStyle.secondary)
        async def embed_text_cb(i):
            await i.response.send_modal(RoleMenuEmbedModal(self))
        embed_text.callback = embed_text_cb
        row = ui.ActionRow()
        row.add_item(embed_text)
        box.add_item(row)

        if self.config["options"]:
            remove_select = ui.Select(placeholder="Choisir une option à supprimer", options=[
                discord.SelectOption(
                    label=(item.get("label") or str(item["role_id"]))[:100],
                    value=str(item["role_id"]),
                    description="Retirer ce rôle du menu"
                ) for item in self.config["options"][:25]
            ])
            remove_button = ui.Button(label="Supprimer l'option", style=discord.ButtonStyle.danger)
            self.selected_remove_role_id = getattr(self, "selected_remove_role_id", None)
            async def remove_select_cb(i):
                self.selected_remove_role_id = int(remove_select.values[0])
                await i.response.send_message("Option sélectionnée. Appuie sur Supprimer l'option.", ephemeral=True)
            async def remove_button_cb(i):
                if self.selected_remove_role_id is None:
                    await i.response.send_message("Sélectionne d'abord une option.", ephemeral=True)
                    return
                self.config["options"] = [x for x in self.config["options"] if int(x["role_id"]) != self.selected_remove_role_id]
                self.selected_remove_role_id = None
                self.render()
                await i.response.edit_message(view=self)
            remove_select.callback = remove_select_cb
            remove_button.callback = remove_button_cb
            row = ui.ActionRow()
            row.add_item(remove_select)
            box.add_item(row)
            row = ui.ActionRow()
            row.add_item(remove_button)
            box.add_item(row)

        style = ui.Select(placeholder="Style", options=[
            discord.SelectOption(label="Boutons",value="buttons",default=self.config["style"]=="buttons"),
            discord.SelectOption(label="Menu déroulant",value="select",default=self.config["style"]=="select"),
            discord.SelectOption(label="Réactions",value="reactions",default=self.config["style"]=="reactions")])
        async def style_cb(i):
            self.config["style"]=style.values[0]; self.render(); await i.response.edit_message(view=self)
        style.callback=style_cb
        row=ui.ActionRow(); row.add_item(style); box.add_item(row)

        mode=ui.Select(placeholder="Action",options=[
            discord.SelectOption(label="Ajouter / retirer",value="both",default=self.config["mode"]=="both"),
            discord.SelectOption(label="Ajouter uniquement",value="add",default=self.config["mode"]=="add"),
            discord.SelectOption(label="Retirer uniquement",value="remove",default=self.config["mode"]=="remove")])
        async def mode_cb(i):
            self.config["mode"]=mode.values[0]; self.render(); await i.response.edit_message(view=self)
        mode.callback=mode_cb
        row=ui.ActionRow(); row.add_item(mode); box.add_item(row)

        multi=ui.Button(label=f"Plusieurs rôles : {'oui' if self.config['multiple'] else 'non'}",style=discord.ButtonStyle.primary)
        async def multi_cb(i):
            self.config["multiple"]=not self.config["multiple"]; self.render(); await i.response.edit_message(view=self)
        multi.callback=multi_cb
        row=ui.ActionRow(); row.add_item(multi); box.add_item(row)

        publish=ui.Button(label="Valider et publier",style=discord.ButtonStyle.success,disabled=not self.config["options"])
        async def publish_cb(i):
            await i.response.defer(ephemeral=True)
            await self.publish(i)
        publish.callback=publish_cb
        row=ui.ActionRow(); row.add_item(publish); box.add_item(row)
        self.add_item(box)

    async def publish(self, interaction):
        for item in self.config["options"]:
            role=self.guild.get_role(int(item["role_id"]))
            if role is None or not self.can_manage(role):
                await interaction.followup.send("Un rôle est introuvable ou au-dessus du bot. Corrige-le avant publication.",ephemeral=True); return
        channel_id = int(self.config.get("channel_id", self.ctx.channel.id))
        channel = self.guild.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel):
            await interaction.followup.send("Le salon choisi est introuvable ou n'est pas un salon textuel.", ephemeral=True)
            return
        permissions = channel.permissions_for(self.guild.me)
        if not permissions.view_channel or not permissions.send_messages:
            await interaction.followup.send(
                f"Je ne peux pas publier dans {channel.mention}. Vérifie que je possède **Voir le salon** et **Envoyer des messages**.",
                ephemeral=True
            )
            return
        message=None
        if self.target_id:
            try: message=await channel.fetch_message(self.target_id)
            except (discord.NotFound,discord.Forbidden,discord.HTTPException): message=None
        if message and self.config["style"] in ("buttons","select") and message.author.id!=self.ctx.bot.user.id:
            await interaction.followup.send("Les boutons et les menus déroulants ne peuvent être ajoutés qu’à un message publié par le bot. Choisis un message du bot ou crée un nouveau menu.",ephemeral=True); return
        role_lines="\n".join(f"{(x.get('emoji')+' ') if x.get('emoji') else ''}**{discord.utils.escape_markdown(x['label'])}**"+(f" — {discord.utils.escape_markdown(x['description'])}" if x.get("description") else "") for x in self.config["options"])
        parts = [part for part in (self.config.get("embed_text", "").strip(), role_lines) if part]
        description = "\n\n".join(parts)
        # Les menus publiés utilisent eux aussi Components V2, sans embed classique coloré.
        title = (self.config.get("embed_title") or "Sélectionne les rôles que tu souhaites obtenir")[:256]
        panel = ui.LayoutView(timeout=None)
        container = ui.Container(accent_colour=discord.Colour.from_rgb(88, 101, 242))
        container.add_item(ui.TextDisplay(f"**{discord.utils.escape_markdown(title)}**"))
        if description:
            container.add_item(ui.Separator())
            container.add_item(ui.TextDisplay(description[:4000]))
        if self.config.get("embed_footer"):
            container.add_item(ui.Separator())
            container.add_item(ui.TextDisplay(f"*{discord.utils.escape_markdown(self.config['embed_footer'][:500])}*"))
        panel.add_item(container)
        if message is None:
            message=await channel.send(view=panel)
        elif self.config["style"] in ("buttons","select"):
            await message.edit(content=None, embeds=[], attachments=[], view=panel)
        if self.config["style"]=="reactions":
            emojis=[x.get("emoji") for x in self.config["options"]]
            if any(not x for x in emojis) or len(set(emojis))!=len(emojis):
                await interaction.followup.send("Chaque rôle doit avoir un emoji unique pour le style réactions.",ephemeral=True); return
            for emoji in emojis:
                await message.add_reaction(emoji)
        else:
            view=RoleMenuPersistentView(message.id,self.config)
            await message.edit(view=view)
            self.ctx.bot.add_view(RoleMenuPersistentView(message.id,self.config),message_id=message.id)
        await self.ctx.bot.db.connection.execute(
            "INSERT INTO role_menus(message_id,guild_id,channel_id,config_json,active,created_by) VALUES(?,?,?,?,1,?) "
            "ON CONFLICT(message_id) DO UPDATE SET config_json=excluded.config_json,active=1,channel_id=excluded.channel_id",
            (message.id,self.guild.id,channel.id,json.dumps(self.config,ensure_ascii=False),self.ctx.author.id))
        await self.ctx.bot.db.connection.commit()
        await interaction.followup.send(f"Menu publié : {message.jump_url}",ephemeral=True)
        try: await interaction.message.delete()
        except discord.HTTPException: pass


class RoleMenuPersistentView(ui.LayoutView):
    def __init__(self,message_id,config):
        super().__init__(timeout=None)
        self.config=config
        options=config.get("options",[])
        container = ui.Container(accent_colour=discord.Colour.from_rgb(88, 101, 242))
        container.add_item(ui.TextDisplay(f"**{discord.utils.escape_markdown((config.get('embed_title') or 'Sélectionne les rôles que tu souhaites obtenir')[:256])}**"))
        role_lines = "\n".join(
            f"{(item.get('emoji') + ' ') if item.get('emoji') else ''}**{discord.utils.escape_markdown(item.get('label') or 'Rôle')}**"
            + (f" — {discord.utils.escape_markdown(item['description'])}" if item.get("description") else "")
            for item in options
        )
        description_parts = [
            config.get("embed_text", "").strip(),
            role_lines,
        ]
        description = "\n\n".join(part for part in description_parts if part)
        if description:
            container.add_item(ui.TextDisplay(description[:4000]))
        if config.get("embed_footer"):
            container.add_item(ui.Separator())
            container.add_item(ui.TextDisplay(f"*{discord.utils.escape_markdown(config['embed_footer'][:500])}*"))
        if config.get("style")=="select":
            choices=[]
            for item in options[:25]:
                kwargs={}
                if item.get("emoji"):
                    try: kwargs["emoji"]=discord.PartialEmoji.from_str(item["emoji"])
                    except (ValueError,TypeError): kwargs["emoji"]=item["emoji"]
                choices.append(discord.SelectOption(label=(item.get("label") or "Rôle")[:100],value=str(item["role_id"]),description=(item.get("description") or "")[:100] or None,**kwargs))
            select=ui.Select(placeholder="Choisis tes rôles",min_values=1,max_values=max(1,len(choices)) if config.get("multiple",True) else 1,options=choices,custom_id=f"rolemenu:{message_id}:select")
            select.callback=self.select_callback
            row = ui.ActionRow()
            row.add_item(select)
            container.add_item(row)
        else:
            # Discord limits a View to 25 components; reserve one for the clear button.
            for offset in range(0, min(len(options), 24), 5):
                row = ui.ActionRow()
                for item in options[offset:offset + 5]:
                    kwargs={"label":(item.get("label") or "")[:80] or None,"style":discord.ButtonStyle.primary,"custom_id":f"rolemenu:{message_id}:{item['role_id']}"}
                    if item.get("emoji"):
                        try: kwargs["emoji"]=discord.PartialEmoji.from_str(item["emoji"])
                        except (ValueError,TypeError): kwargs["emoji"]=item["emoji"]
                    button=ui.Button(**kwargs)
                    async def cb(interaction, role_id=int(item["role_id"])):
                        await self.apply(interaction,[role_id])
                    button.callback=cb
                    row.add_item(button)
                container.add_item(row)

        clear=ui.Button(
            label="Retirer tous les rôles",
            style=discord.ButtonStyle.danger,
            custom_id=f"rolemenu:{message_id}:clear"
        )
        clear.callback=self.clear_all_callback
        clear_row = ui.ActionRow()
        clear_row.add_item(clear)
        container.add_item(clear_row)
        self.add_item(container)

    async def select_callback(self,interaction):
        await self.apply(interaction,[int(x) for x in interaction.data.get("values",[])])

    async def clear_all_callback(self,interaction):
        guild=interaction.guild
        member=interaction.user
        if guild is None or not isinstance(member,discord.Member):
            await interaction.response.send_message("Utilise ce menu sur le serveur.",ephemeral=True)
            return
        menu_ids={int(item["role_id"]) for item in self.config.get("options",[])}
        me=guild.me
        if me is None:
            await interaction.response.send_message("Je ne peux pas vérifier ma hiérarchie de rôles.",ephemeral=True)
            return
        removable=[
            role for role in member.roles
            if role.id in menu_ids and not role.managed and role < me.top_role
        ]
        if not removable:
            await interaction.response.send_message("Tu n'as aucun rôle de ce menu à retirer.",ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True,thinking=True)
        try:
            await member.remove_roles(*removable,reason="Retrait de tous les rôles du menu")
        except discord.Forbidden:
            await interaction.followup.send("Je ne peux pas gérer ces rôles. Vérifie ma permission Gérer les rôles et ma hiérarchie.",ephemeral=True)
            return
        except discord.HTTPException:
            await interaction.followup.send("Discord n'a pas pu retirer les rôles. Réessaie.",ephemeral=True)
            return
        await interaction.followup.send(f"{len(removable)} rôle(s) retiré(s).",ephemeral=True)

    async def apply(self,interaction,selected):
        guild=interaction.guild; member=interaction.user
        if guild is None or not isinstance(member,discord.Member):
            await interaction.response.send_message("Utilise ce menu sur le serveur.",ephemeral=True); return
        roles={r.id for r in member.roles}
        required=set(map(int,self.config.get("required_roles",[])))
        forbidden=set(map(int,self.config.get("forbidden_roles",[])))
        if required and not required.intersection(roles):
            await interaction.response.send_message("Tu ne possèdes aucun rôle requis.",ephemeral=True); return
        if forbidden.intersection(roles):
            await interaction.response.send_message("Tu possèdes un rôle interdit pour ce menu.",ephemeral=True); return
        all_ids={int(x["role_id"]) for x in self.config["options"]}
        selected=[x for x in selected if x in all_ids]
        mode=self.config.get("mode","both")
        add=[]; remove=[]
        for rid in selected:
            role=guild.get_role(rid)
            if role is None: continue
            if mode=="add" or (mode=="both" and role not in member.roles): add.append(role)
            elif mode=="remove" or (mode=="both" and role in member.roles): remove.append(role)
        if not self.config.get("multiple",True) and add:
            remove.extend(r for r in guild.roles if r.id in all_ids and r not in remove and r not in add and r in member.roles)
        me=guild.me
        add=[r for r in add if not r.managed and r<me.top_role]
        remove=[r for r in remove if not r.managed and r<me.top_role]
        try:
            if remove: await member.remove_roles(*remove,reason="Menu de rôles")
            if add: await member.add_roles(*add,reason="Menu de rôles")
        except discord.Forbidden:
            await interaction.response.send_message("Je ne peux pas gérer ces rôles. Vérifie Gérer les rôles et ma hiérarchie.",ephemeral=True); return
        except discord.HTTPException:
            await interaction.response.send_message("Discord n'a pas pu modifier les rôles. Réessaie.",ephemeral=True); return
        await interaction.response.send_message("Tes rôles ont été mis à jour.",ephemeral=True)


class RoleTools(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def _handle_role_reaction(self,payload,added):
        if payload.guild_id is None or self.bot.user and payload.user_id==self.bot.user.id:
            return
        async with self.bot.db.connection.execute(
            "SELECT config_json,active FROM role_menus WHERE message_id=? AND guild_id=?",
            (payload.message_id,payload.guild_id)
        ) as cur:
            row=await cur.fetchone()
        if row is None or not row["active"]:
            return
        try: config=json.loads(row["config_json"])
        except (TypeError,json.JSONDecodeError): return
        if config.get("style")!="reactions": return
        guild=self.bot.get_guild(payload.guild_id)
        if guild is None: return
        member=guild.get_member(payload.user_id)
        if member is None:
            try: member=await guild.fetch_member(payload.user_id)
            except (discord.NotFound,discord.Forbidden,discord.HTTPException): return
        if member.bot: return
        emoji=str(payload.emoji)
        option=next((x for x in config.get("options",[]) if x.get("emoji")==emoji),None)
        if option is None: return
        required=set(map(int,config.get("required_roles",[])))
        forbidden=set(map(int,config.get("forbidden_roles",[])))
        member_ids={r.id for r in member.roles}
        if (required and not required.intersection(member_ids)) or forbidden.intersection(member_ids):
            return
        role=guild.get_role(int(option["role_id"]))
        if role is None or role.managed or role>=guild.me.top_role: return
        mode=config.get("mode","both")
        should_add=(added and mode in ("add","both")) or (not added and mode=="remove")
        should_remove=(not added and mode=="both") or (added and mode=="remove")
        try:
            if should_add:
                if not config.get("multiple",True):
                    others=[guild.get_role(int(x["role_id"])) for x in config["options"] if int(x["role_id"])!=role.id]
                    others=[r for r in others if r and r in member.roles and r<guild.me.top_role]
                    if others: await member.remove_roles(*others,reason="Menu de rôles")
                if role not in member.roles: await member.add_roles(role,reason="Menu de rôles")
            elif should_remove and role in member.roles:
                await member.remove_roles(role,reason="Menu de rôles")
        except (discord.Forbidden,discord.HTTPException):
            return

    @commands.Cog.listener()
    async def on_raw_reaction_add(self,payload):
        await self._handle_role_reaction(payload,True)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self,payload):
        await self._handle_role_reaction(payload,False)

    @commands.Cog.listener()
    async def on_member_update(self,before:discord.Member,after:discord.Member):
        async with self.bot.db.connection.execute(
            "SELECT config_json FROM role_menus WHERE guild_id=? AND active=1",
            (after.guild.id,)
        ) as cur:
            rows=await cur.fetchall()
        current={role.id for role in after.roles}
        for row in rows:
            try: config=json.loads(row["config_json"])
            except (TypeError,json.JSONDecodeError): continue
            required=set(map(int,config.get("required_roles",[])))
            forbidden=set(map(int,config.get("forbidden_roles",[])))
            if (not required or required.intersection(current)) and not forbidden.intersection(current):
                continue
            menu_ids={int(item["role_id"]) for item in config.get("options",[])}
            remove=[after.guild.get_role(rid) for rid in menu_ids if rid in current]
            remove=[role for role in remove if role and not role.managed and role<after.guild.me.top_role]
            if remove:
                try: await after.remove_roles(*remove,reason="Conditions du menu de rôles non remplies")
                except (discord.Forbidden,discord.HTTPException): pass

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


    async def _mass_role_command(self, ctx, arguments, action):
        values = arguments.split()
        if not values:
            await ctx.send("Indique les membres, puis le rôle à attribuer. Exemple : `+massiverole @Membre @Vérifié`.")
            return
        roles = []
        for value in values:
            value = value.strip("<>")
            if value.startswith("@&"):
                value = value[2:]
            if value.isdigit():
                role = ctx.guild.get_role(int(value))
            else:
                role = self._resolve_role(ctx.guild, value)
            if role is None:
                await ctx.send(f"Rôle introuvable : {value}. Utilise une mention ou un ID pour les noms avec espaces.")
                return
            if role == ctx.guild.default_role or role.managed:
                await ctx.send(f"Le rôle {role.mention} ne peut pas être utilisé.")
                return
            roles.append(role)
        target, required = roles[0], roles[1:]
        if not self._can_manage(ctx, target):
            await ctx.send("Hiérarchie insuffisante : le bot et toi devez pouvoir gérer le rôle cible.")
            return
        panel = MassRolePanel(ctx, target, action=action, required_roles=required)
        panel.message = await ctx.send(view=panel)

    @commands.command(name="massiverole", aliases=["massrole", "massivrole"])
    @commands.guild_only()
    @permission_level(3)
    @commands.bot_has_guild_permissions(manage_roles=True)
    async def massiverole(self, ctx: commands.Context, *, roles: str = ""):
        await self._mass_role_command(ctx, roles, "add")

    @commands.command(name="unmassiverole", aliases=["unmassrole", "unmassivrole"])
    @commands.guild_only()
    @permission_level(3)
    @commands.bot_has_guild_permissions(manage_roles=True)
    async def unmassiverole(self, ctx: commands.Context, *, roles: str = ""):
        await self._mass_role_command(ctx, roles, "remove")

    @commands.command(name="rolemenu", aliases=["editrolemenu"])
    @commands.guild_only()
    @permission_level(3)
    @commands.bot_has_guild_permissions(manage_roles=True, add_reactions=True)
    async def rolemenu(self,ctx:commands.Context,message_id:str=""):
        target=None; config=None
        if message_id:
            value=message_id.strip("<>")
            if value.startswith("https://discord.com/channels/"): value=value.rstrip("/").split("/")[-1]
            if not value.isdigit():
                await ctx.send(view=V2Panel("ID invalide","Utilise `+rolemenu` pour ouvrir le menu de gestion, ou `+rolemenu ID_DU_MESSAGE` pour modifier un menu existant.")); return
            target=int(value)
            async with self.bot.db.connection.execute("SELECT config_json,guild_id FROM role_menus WHERE message_id=? AND active=1",(target,)) as cur:
                row=await cur.fetchone()
            if row is None or int(row["guild_id"])!=ctx.guild.id:
                await ctx.send(view=V2Panel("Menu introuvable","Je ne trouve aucun menu actif associé à cet identifiant. Vérifie l’ID du message et réessaie.")); return
            try: config=json.loads(row["config_json"])
            except (TypeError,json.JSONDecodeError):
                await ctx.send(view=V2Panel("Configuration invalide","Je n’arrive pas à lire la configuration de ce menu. Elle est peut-être incomplète ou endommagée.")); return
        panel=RoleMenuPanel(ctx,target,config)
        panel.message=await ctx.send(view=panel)

    @commands.command(name="deleterolemenu")
    @commands.guild_only()
    @permission_level(7)
    async def delete_rolemenu(self,ctx:commands.Context,message_id:str):
        value=message_id.strip("<>")
        if value.startswith("https://discord.com/channels/"): value=value.rstrip("/").split("/")[-1]
        if not value.isdigit():
            await ctx.send(view=V2Panel("ID invalide","Indique l’identifiant du message qui contient le menu de rôles à gérer.")); return
        mid=int(value)
        async with self.bot.db.connection.execute("SELECT channel_id FROM role_menus WHERE message_id=? AND guild_id=?",(mid,ctx.guild.id)) as cur:
            row=await cur.fetchone()
        if row is None:
            await ctx.send(view=V2Panel("Menu introuvable","Aucun menu de rôles n’est enregistré avec cet identifiant. Vérifie le message utilisé.")); return
        await self.bot.db.connection.execute("UPDATE role_menus SET active=0 WHERE message_id=?",(mid,))
        await self.bot.db.connection.commit()
        channel=self.bot.get_channel(int(row["channel_id"]))
        if channel:
            try: await (await channel.fetch_message(mid)).edit(view=None)
            except discord.HTTPException: pass
        await ctx.send(view=V2Panel("Menu désactivé","Le menu de rôles est désactivé. Les membres ne peuvent plus utiliser ses options."))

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
            await ctx.send(view=V2Panel("Permission insuffisante", "Discord a refusé l’attribution. Vérifie que le bot possède **Gérer les rôles** et que son rôle est placé au-dessus du rôle à attribuer."))
            return
        except discord.NotFound:
            await ctx.send(view=V2Panel("Élément introuvable", "Le membre ou le rôle ciblé n’existe plus sur ce serveur. Actualise les informations puis relance la commande."))
            return
        except discord.HTTPException as error:
            await ctx.send(view=V2Panel("Erreur Discord", f"Discord n’a pas pu attribuer le rôle (erreur HTTP {error.status}). Vérifie les permissions et la hiérarchie, puis réessaie."))
            return
        await ctx.send(view=V2Panel("Rôle ajouté", f"Le rôle {role.mention} a été attribué à {member.mention}."))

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
            await ctx.send(view=V2Panel("Permission insuffisante", "Discord a refusé le retrait. Vérifie que le bot possède **Gérer les rôles** et que son rôle est placé au-dessus du rôle ciblé."))
            return
        except discord.NotFound:
            await ctx.send(view=V2Panel("Élément introuvable", "Le membre ou le rôle ciblé n’existe plus sur ce serveur. Actualise les informations puis relance la commande."))
            return
        except discord.HTTPException as error:
            await ctx.send(view=V2Panel("Erreur Discord", f"Discord n’a pas pu retirer le rôle (erreur HTTP {error.status}). Vérifie les permissions et la hiérarchie, puis réessaie."))
            return
        await ctx.send(view=V2Panel("Rôle retiré", f"Le rôle {role.mention} a été retiré à {member.mention}."))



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
            await ctx.send(view=V2Panel("Action refusée", "Je ne peux pas modifier ce pseudo. Vérifie que le bot possède la permission Gérer les pseudos et que son rôle est assez haut dans la hiérarchie."))
            return
        except discord.HTTPException:
            await ctx.send(view=V2Panel("Erreur Discord", "Discord n’a pas accepté le changement de pseudo. Vérifie les permissions du bot et réessaie dans quelques instants."))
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
            await ctx.send(view=V2Panel("Aucun verrouillage", "Aucun verrouillage de pseudo n’est enregistré pour ce membre."))
            return
        await ctx.send(view=V2Panel("Pseudo déverrouillé", f"Le verrouillage du pseudo de {member.mention} a été retiré. Ce membre peut maintenant choisir un nouveau pseudo."))

    @commands.command(name="locknamelist")
    @commands.guild_only()
    @permission_level(2)
    async def locknamelist(self, ctx: commands.Context):
        entries = await self.bot.db.list_locked_nicknames(ctx.guild.id)
        if not entries:
            await ctx.send(view=V2Panel("Pseudos verrouillés", "Aucun membre n’a actuellement de pseudo verrouillé sur ce serveur."))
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
    async with bot.db.connection.execute("SELECT message_id,channel_id,config_json FROM role_menus WHERE active=1") as cur:
        rows=await cur.fetchall()
    import logging
    logger=logging.getLogger(__name__)
    for row in rows:
        try:
            message_id=int(row["message_id"])
            config=json.loads(row["config_json"])
            if config.get("style") not in ("buttons","select"):
                continue
            view=RoleMenuPersistentView(message_id,config)
            bot.add_view(view,message_id=message_id)
            # Keep existing published messages untouched at startup.
            # Editing a legacy embed with a Components V2 view is rejected by Discord.
        except (TypeError,ValueError,KeyError,json.JSONDecodeError):
            logger.exception("Impossible de restaurer le menu %s",row["message_id"])
