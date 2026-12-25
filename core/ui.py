from __future__ import annotations

import discord
from discord import ui


DARK_ACCENT = discord.Colour.from_rgb(75, 75, 82)


class V2Panel(ui.LayoutView):
    """Panneau sombre Components V2, inspiré de la capture de référence."""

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
