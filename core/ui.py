from __future__ import annotations

import discord
from discord import ui

DARK_ACCENT = discord.Colour.from_rgb(75, 75, 82)


class V2Panel(ui.LayoutView):
    def __init__(self, title: str, body: str, *, accent: discord.Colour = DARK_ACCENT):
        super().__init__(timeout=180)
        container = ui.Container(accent_colour=accent)
        container.add_item(ui.TextDisplay(f"**{title}**"))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(body))
        self.add_item(container)


class PermissionsPanel(ui.LayoutView):
    def __init__(self, permission_commands: dict[int, list[str]]):
        super().__init__(timeout=180)
        container = ui.Container(accent_colour=DARK_ACCENT)
        container.add_item(ui.TextDisplay("Voici les différentes permissions ainsi que les commandes accessibles"))
        for level, commands_list in permission_commands.items():
            container.add_item(ui.Separator())
            container.add_item(ui.TextDisplay(f"**Permission {level}**"))
            command_text = ", ".join(commands_list) if commands_list else "Niveau réservé à l'administration totale"
            container.add_item(ui.TextDisplay(f"> {command_text}"))
        self.add_item(container)


class HelpPanel(ui.LayoutView):
    """Aide paginée par catégorie avec navigation réservée à l'auteur."""

    def __init__(self, ctx: commands.Context, categories: list[tuple[str, list[str]]]):
        from discord.ext import commands as _commands
        super().__init__(timeout=180)
        self.ctx = ctx
        self.categories = categories or [("Aucune commande", ["Aucune commande accessible."])]
        self.index = 0
        self._render()

    def _render(self):
        title, lines = self.categories[self.index]
        container = ui.Container(accent_colour=DARK_ACCENT)
        container.add_item(ui.TextDisplay("**Centre d'aide**"))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(f"**{title}**"))
        body = "\n\n━━━━━━━━━━━━━━━━━━━━\n\n".join(lines)
        chunks = []
        while body:
            if len(body) <= 3900:
                chunks.append(body)
                break
            split_at = body.rfind("\n\n", 0, 3900)
            if split_at < 1:
                split_at = 3900
            chunks.append(body[:split_at])
            body = body[split_at:].lstrip()
        for chunk in chunks:
            container.add_item(ui.TextDisplay(chunk))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(f"Catégorie **{self.index + 1}/{len(self.categories)}**"))
        row = ui.ActionRow()
        previous = ui.Button(label="◀", style=discord.ButtonStyle.secondary, disabled=self.index == 0)
        next_button = ui.Button(label="▶", style=discord.ButtonStyle.secondary,
                                disabled=self.index >= len(self.categories) - 1)
        previous.callback = self._previous
        next_button.callback = self._next
        row.add_item(previous)
        row.add_item(next_button)
        container.add_item(row)
        self.clear_items()
        self.add_item(container)

    async def _move(self, interaction: discord.Interaction, delta: int):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Cette navigation appartient à la personne qui a demandé l'aide.", ephemeral=True)
            return
        self.index = max(0, min(len(self.categories) - 1, self.index + delta))
        self._render()
        await interaction.response.edit_message(view=self)

    async def _previous(self, interaction: discord.Interaction):
        await self._move(interaction, -1)

    async def _next(self, interaction: discord.Interaction):
        await self._move(interaction, 1)


from discord.ext import commands
