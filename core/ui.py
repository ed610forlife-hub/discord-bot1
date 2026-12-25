from __future__ import annotations

import discord
from discord import ui

DARK_ACCENT = discord.Colour.from_rgb(75, 75, 82)


class V2Panel(ui.LayoutView):
    def __init__(self, title: str, body: str, *, accent: discord.Colour = DARK_ACCENT):
        super().__init__(timeout=180)
        container = ui.Container(accent_colour=accent)
        body = "\n".join(lines)
        content = f"**Centre aide**\n\n**{title}**\n\n{body}\n\n━━━━━━━━━━━━━━━━━━━━\nCatégorie **{self.index + 1}/{len(self.categories)}**"
        if len(content) > 3900:
            content = content[:3880].rsplit("\n", 1)[0] + "\n… descriptions raccourcies pour respecter la limite Discord."
        container.add_item(ui.TextDisplay(content))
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
