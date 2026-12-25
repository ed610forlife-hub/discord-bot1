from __future__ import annotations

import discord
from discord import ui


WELCOME_DEFAULT = "Bienvenue {MemberMention} sur {ServerName} !"

WELCOME_VARIABLES = {
    "{MemberMention}": "mention du nouveau membre",
    "{MemberName}": "nom d'utilisateur",
    "{MemberDisplayName}": "nom affiché",
    "{MemberID}": "identifiant du membre",
    "{ServerName}": "nom du serveur",
    "{ServerID}": "identifiant du serveur",
    "{MemberCount}": "nombre de membres",
    "{MemberAvatar}": "lien vers l'avatar du membre",
    "{MemberCreatedAt}": "date de création du compte",
    "{MemberJoinedAt}": "date d'arrivée sur le serveur",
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
        # Compatibilité avec les anciennes configurations.
        "{member}": member.mention,
        "{server}": member.guild.name,
    }
    for variable, value in values.items():
        template = template.replace(variable, value)
    return template


class WelcomeMessageModal(ui.Modal):
    def __init__(self, panel: "WelcomePanel"):
        super().__init__(title="Modifier le message de bienvenue", timeout=300)
        self.panel = panel
        self.message_input = ui.TextInput(
            label="Message de bienvenue",
            style=discord.TextStyle.paragraph,
            default=panel.message[:2000],
            max_length=2000,
            required=True,
            placeholder="Bienvenue {MemberMention} sur {ServerName} !",
        )
        self.add_item(self.message_input)

    async def on_submit(self, interaction: discord.Interaction):
        self.panel.message = str(self.message_input.value)
        await self.panel.bot.db.set_welcome(
            self.panel.guild_id, self.panel.channel_id, self.panel.message
        )
        self.panel._render()
        await interaction.response.send_message(
            "Le message de bienvenue a été enregistré.", ephemeral=True
        )
        if self.panel.panel_message is not None:
            await self.panel.panel_message.edit(view=self.panel)


class WelcomePanel(ui.LayoutView):
    def __init__(
        self,
        bot,
        guild: discord.Guild,
        owner_id: int,
        config: dict | None,
    ):
        super().__init__(timeout=600)
        self.bot = bot
        self.guild_id = guild.id
        self.owner_id = owner_id
        self.panel_message: discord.Message | None = None
        self.channel_id = int(config["channel_id"]) if config and config.get("channel_id") else None
        self.message = str(config.get("message") or WELCOME_DEFAULT) if config else WELCOME_DEFAULT
        self._render()

    def _render(self):
        self.clear_items()
        channel = self.guild_id and self.bot.get_guild(self.guild_id)
        selected_channel = channel.get_channel(self.channel_id) if channel and self.channel_id else None
        channel_label = selected_channel.mention if selected_channel else "Aucun salon sélectionné"
        preview = self.message
        if len(preview) > 900:
            preview = preview[:897] + "..."

        container = ui.Container()
        container.add_item(ui.TextDisplay("**Configuration des messages de bienvenue**"))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(
            f"**Salon du message de bienvenue**\n{channel_label}"
        ))

        channel_row = ui.ActionRow()
        channel_select = ui.ChannelSelect(
            placeholder="Choisir le salon de bienvenue",
            channel_types=[discord.ChannelType.text],
            min_values=1,
            max_values=1,
        )

        async def channel_changed(interaction: discord.Interaction):
            if interaction.user.id != self.owner_id:
                await interaction.response.send_message(
                    "Seule la personne ayant ouvert ce panel peut le modifier.", ephemeral=True
                )
                return
            selected = channel_select.values[0]
            self.channel_id = selected.id
            await self.bot.db.set_welcome(self.guild_id, self.channel_id, self.message)
            self._render()
            await interaction.response.edit_message(view=self)

        channel_select.callback = channel_changed
        channel_row.add_item(channel_select)
        container.add_item(channel_row)

        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(
            f"**Message de bienvenue**\n{preview}\n\n"
            "**Variables disponibles**\n"
            + " · ".join(f"`{key}`" for key in WELCOME_VARIABLES)
        ))

        buttons = ui.ActionRow()
        edit_button = ui.Button(label="Modifier le message", style=discord.ButtonStyle.primary)
        preview_button = ui.Button(label="Aperçu", style=discord.ButtonStyle.secondary)
        disable_button = ui.Button(label="Désactiver", style=discord.ButtonStyle.danger)

        async def edit_message(interaction: discord.Interaction):
            if interaction.user.id != self.owner_id:
                await interaction.response.send_message(
                    "Seule la personne ayant ouvert ce panel peut le modifier.", ephemeral=True
                )
                return
            await interaction.response.send_modal(WelcomeMessageModal(self))

        async def show_preview(interaction: discord.Interaction):
            if interaction.user.id != self.owner_id:
                await interaction.response.send_message(
                    "Seule la personne ayant ouvert ce panel peut utiliser cet aperçu.", ephemeral=True
                )
                return
            if not isinstance(interaction.user, discord.Member):
                await interaction.response.send_message("Aperçu indisponible.", ephemeral=True)
                return
            sample = render_welcome_message(self.message, interaction.user)
            await interaction.response.send_message(
                content=f"**Aperçu du message (exemple avec ton compte) :**\n{sample}",
                ephemeral=True,
                allowed_mentions=discord.AllowedMentions.none(),
            )

        async def disable_welcome(interaction: discord.Interaction):
            if interaction.user.id != self.owner_id:
                await interaction.response.send_message(
                    "Seule la personne ayant ouvert ce panel peut modifier la configuration.", ephemeral=True
                )
                return
            self.channel_id = None
            await self.bot.db.set_welcome(self.guild_id, None, self.message)
            self._render()
            await interaction.response.edit_message(view=self)

        edit_button.callback = edit_message
        preview_button.callback = show_preview
        disable_button.callback = disable_welcome
        buttons.add_item(edit_button)
        buttons.add_item(preview_button)
        buttons.add_item(disable_button)
        container.add_item(buttons)
        self.add_item(container)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Ce panneau appartient à la personne qui a lancé la commande.", ephemeral=True
            )
            return False
        return True
