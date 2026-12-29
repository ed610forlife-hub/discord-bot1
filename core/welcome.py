from __future__ import annotations

import discord
import json
from discord import ui

WELCOME_DEFAULT = "Bienvenue {MemberMention} sur {ServerName} !"
WELCOME_VARIABLES = {
    "{MemberMention}": "mention du membre",
    "{MemberName}": "nom d'utilisateur",
    "{MemberDisplayName}": "nom affiché",
    "{MemberID}": "identifiant du membre",
    "{ServerName}": "nom du serveur",
    "{ServerID}": "identifiant du serveur",
    "{MemberCount}": "nombre de membres",
    "{MemberAvatar}": "URL de l'avatar",
    "{MemberCreatedAt}": "date de création du compte",
    "{MemberJoinedAt}": "date d'arrivée",
    "{ServerCreatedAt}": "date de création du serveur",
}

def render_welcome_message(template: str, member: discord.Member) -> str:
    values = {
        "{MemberMention}": member.mention,
        "{MemberName}": member.name,
        "{MemberDisplayName}": member.display_name,
        "{MemberID}": str(member.id),
        "{ServerName}": member.guild.name,
        "{ServerID}": str(member.guild.id),
        "{MemberCount}": str(member.guild.member_count or len(member.guild.members)),
        "{MemberAvatar}": member.display_avatar.url,
        "{MemberCreatedAt}": discord.utils.format_dt(member.created_at, "D"),
        "{MemberJoinedAt}": discord.utils.format_dt(member.joined_at, "D") if member.joined_at else "Date inconnue",
        "{ServerCreatedAt}": discord.utils.format_dt(member.guild.created_at, "D"),
        "{member}": member.mention,
        "{server}": member.guild.name,
    }
    for key, value in values.items():
        template = template.replace(key, value)
    return template

class WelcomeMessageModal(ui.Modal, title="Modifier le message de bienvenue"):
    message = ui.TextInput(label="Message de bienvenue", style=discord.TextStyle.paragraph,
        placeholder="Bienvenue {MemberMention} sur {ServerName} !", max_length=2000)

    def __init__(self, panel: "WelcomePanel"):
        super().__init__()
        self.panel = panel
        self.message.default = panel.message[:2000]

    async def on_submit(self, interaction: discord.Interaction):
        self.panel.message = str(self.message.value)
        await self.panel.save()
        await interaction.response.send_message("Message de bienvenue enregistré.", ephemeral=True)
        await self.panel.refresh_message()

class WelcomeDMModal(ui.Modal, title="Modifier le message privé"):
    message = ui.TextInput(label="Message privé", style=discord.TextStyle.paragraph, max_length=2000)

    def __init__(self, panel: "WelcomePanel"):
        super().__init__()
        self.panel = panel
        self.message.default = panel.dm_message[:2000]

    async def on_submit(self, interaction: discord.Interaction):
        self.panel.dm_message = str(self.message.value)
        await self.panel.save()
        await interaction.response.send_message("Message privé enregistré.", ephemeral=True)
        await self.panel.refresh_message()

class WelcomePanel(ui.LayoutView):
    def __init__(self, bot, guild: discord.Guild, owner_id: int, config: dict | None):
        super().__init__(timeout=900)
        self.bot, self.guild_id, self.owner_id = bot, guild.id, owner_id
        self.panel_message: discord.Message | None = None
        cfg = config or {}
        self.channel_id = cfg.get("channel_id")
        self.member_role_id = cfg.get("member_role_id")
        self.message = str(cfg.get("message") or WELCOME_DEFAULT)
        self.dm_enabled = bool(cfg.get("dm_enabled", 0))
        self.dm_message = str(cfg.get("dm_message") or "Bienvenue sur {ServerName}, {MemberName} !")
        self.delete_after = int(cfg.get("delete_after") or 0)
        self.ghostping_count = max(0, min(int(cfg.get("ghostping_count") or 0), 5))
        try:
            self.ghostping_channel_ids = [int(x) for x in json.loads(cfg.get("ghostping_channel_ids") or "[]")][:5]
        except (TypeError, ValueError, json.JSONDecodeError):
            self.ghostping_channel_ids = []
        self._render()

    async def save(self):
        await self.bot.db.set_welcome_config(self.guild_id, self.channel_id, self.message,
            self.member_role_id, self.dm_enabled, self.dm_message, self.delete_after, self.ghostping_count, json.dumps(self.ghostping_channel_ids))

    async def refresh_message(self):
        self._render()
        if self.panel_message:
            try:
                await self.panel_message.edit(view=self)
            except discord.HTTPException:
                pass

    def _render(self):
        self.clear_items()
        guild = self.bot.get_guild(self.guild_id)
        channel = guild.get_channel(int(self.channel_id)) if guild and self.channel_id else None
        role = guild.get_role(int(self.member_role_id)) if guild and self.member_role_id else None
        container = ui.Container()
        container.add_item(ui.TextDisplay("**Configuration des messages de bienvenue**"))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(f"**Salon du message de bienvenue**\n{channel.mention if channel else 'Non configuré'}"))
        row = ui.ActionRow()
        select = ui.ChannelSelect(placeholder="Choisir le salon de bienvenue", channel_types=[discord.ChannelType.text])
        async def channel_cb(i):
            self.channel_id = select.values[0].id
            await self.save()
            await i.response.edit_message(view=self._render_and_return())
        select.callback = channel_cb
        row.add_item(select)
        container.add_item(row)

        container.add_item(ui.TextDisplay(f"**Rôle membre**\n{role.mention if role else 'Aucun rôle attribué'}"))
        row = ui.ActionRow()
        role_select = ui.RoleSelect(placeholder="Choisir le rôle à attribuer")
        async def role_cb(i):
            self.member_role_id = role_select.values[0].id
            await self.save()
            await i.response.edit_message(view=self._render_and_return())
        role_select.callback = role_cb
        row.add_item(role_select)
        container.add_item(row)

        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(f"**Message de bienvenue**\n{self.message[:700]}"))
        row = ui.ActionRow()
        edit = ui.Button(label="Modifier le message", style=discord.ButtonStyle.primary)
        preview = ui.Button(label="Aperçu", style=discord.ButtonStyle.secondary)
        async def edit_cb(i):
            await i.response.send_modal(WelcomeMessageModal(self))
        async def preview_cb(i):
            sample = render_welcome_message(self.message, i.user) if isinstance(i.user, discord.Member) else self.message
            await i.response.send_message(sample[:2000], ephemeral=True, allowed_mentions=discord.AllowedMentions.none())
        edit.callback, preview.callback = edit_cb, preview_cb
        row.add_item(edit); row.add_item(preview)
        container.add_item(row)
        container.add_item(ui.TextDisplay("**Variables disponibles**\n" + " · ".join(f"`{x}`" for x in WELCOME_VARIABLES)))

        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(f"**Message privé de bienvenue**\n{'Activé' if self.dm_enabled else 'Désactivé'}\n{self.dm_message[:400]}"))
        row = ui.ActionRow()
        toggle_dm = ui.Button(label="Activer MP" if not self.dm_enabled else "Désactiver MP", style=discord.ButtonStyle.secondary)
        edit_dm = ui.Button(label="Modifier le MP", style=discord.ButtonStyle.secondary)
        async def toggle_cb(i):
            self.dm_enabled = not self.dm_enabled
            await self.save()
            await i.response.edit_message(view=self._render_and_return())
        async def edit_dm_cb(i):
            await i.response.send_modal(WelcomeDMModal(self))
        toggle_dm.callback, edit_dm.callback = toggle_cb, edit_dm_cb
        row.add_item(toggle_dm); row.add_item(edit_dm)
        container.add_item(row)

        container.add_item(ui.TextDisplay(f"**Supprimer le message de bienvenue automatiquement**\n{'Désactivé' if not self.delete_after else f'Après {self.delete_after} secondes'}"))
        row = ui.ActionRow()
        delete_select = ui.Select(placeholder="Délai de suppression", options=[
            discord.SelectOption(label="Ne pas supprimer", value="0"),
            discord.SelectOption(label="Après 5 secondes", value="5"),
            discord.SelectOption(label="Après 10 secondes", value="10"),
            discord.SelectOption(label="Après 30 secondes", value="30"),
            discord.SelectOption(label="Après 60 secondes", value="60"),
        ])
        async def delete_cb(i):
            self.delete_after = int(delete_select.values[0])
            await self.save()
            await i.response.edit_message(view=self._render_and_return())
        delete_select.callback = delete_cb
        row.add_item(delete_select)
        container.add_item(row)

        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(
            f"**Ghostping des nouveaux membres**\\n"
            f"{self.ghostping_count} mention(s) envoyée(s) puis supprimée(s) à chaque arrivée."
        ))
        current_ghost_channels = [
            guild.get_channel(channel_id) for channel_id in self.ghostping_channel_ids
        ] if guild else []
        current_ghost_channels = [channel for channel in current_ghost_channels if channel]
        container.add_item(ui.TextDisplay(
            "**Salons des ghostpings**\\n"
            + (", ".join(channel.mention for channel in current_ghost_channels) if current_ghost_channels else "Aucun salon choisi (le salon de bienvenue sera utilisé).")
            + "\\nTu peux sélectionner jusqu'à 5 salons."
        ))
        row = ui.ActionRow()
        ghostping_channels = ui.ChannelSelect(
            placeholder="Choisir les salons des ghostpings",
            channel_types=[discord.ChannelType.text],
            min_values=0,
            max_values=5
        )
        async def ghostping_channels_cb(i):
            self.ghostping_channel_ids = [channel.id for channel in ghostping_channels.values][:5]
            await self.save()
            await i.response.edit_message(view=self._render_and_return())
        ghostping_channels.callback = ghostping_channels_cb
        row.add_item(ghostping_channels)
        container.add_item(row)

        row = ui.ActionRow()
        ghostping_select = ui.Select(placeholder="Nombre de ghostpings par nouvel arrivant", options=[
            discord.SelectOption(label="Désactivé", value="0", default=self.ghostping_count == 0),
            discord.SelectOption(label="1 ghostping", value="1", default=self.ghostping_count == 1),
            discord.SelectOption(label="2 ghostpings", value="2", default=self.ghostping_count == 2),
            discord.SelectOption(label="3 ghostpings", value="3", default=self.ghostping_count == 3),
            discord.SelectOption(label="4 ghostpings", value="4", default=self.ghostping_count == 4),
            discord.SelectOption(label="5 ghostpings", value="5", default=self.ghostping_count == 5),
        ])
        async def ghostping_cb(i):
            self.ghostping_count = int(ghostping_select.values[0])
            await self.save()
            await i.response.edit_message(view=self._render_and_return())
        ghostping_select.callback = ghostping_cb
        row.add_item(ghostping_select)
        container.add_item(row)

        row = ui.ActionRow()
        disable = ui.Button(label="Désactiver les messages de bienvenue", style=discord.ButtonStyle.danger)
        async def disable_cb(i):
            self.channel_id = None
            await self.save()
            await i.response.edit_message(view=self._render_and_return())
        disable.callback = disable_cb
        row.add_item(disable)
        container.add_item(row)
        self.add_item(container)

    def _render_and_return(self):
        self._render()
        return self

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message("Seule la personne ayant ouvert ce panneau peut le modifier.", ephemeral=True)
            return False
        return True
