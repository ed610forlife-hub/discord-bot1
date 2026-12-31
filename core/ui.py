from __future__ import annotations

import discord
from discord import ui
from discord.ext import commands




def _polish_panel_text(value: str) -> str:
    """Harmonise les formulations répétitives des panneaux sans modifier leurs données."""
    text = str(value)
    replacements = (
        ("Une erreur est survenue pendant l'exécution de la commande.", "La commande n'a pas pu aboutir. Réessaie dans un instant."),
        ("Une erreur est survenue.", "Une erreur a empêché cette action d'aboutir. Réessaie dans un instant."),
        ("Action refusée", "Cette action n'est pas possible"),
        ("Permission insuffisante", "Permission manquante"),
        ("Élément introuvable", "Impossible de trouver cet élément"),
        ("Configuration invalide", "La configuration n'est pas valide"),
        ("Commande incorrecte", "Vérifie la commande"),
        ("Aucun résultat.", "Aucun résultat pour le moment."),
        ("Aucun rôle.", "Aucun rôle n'a été trouvé sur ce serveur."),
        ("Aucun membre.", "Aucun membre ne correspond à cette recherche."),
        ("Opération réussie.", "C'est fait, la modification a bien été enregistrée."),
    )
    for before, after in replacements:
        text = text.replace(before, after)
    return text


class V2Panel(ui.LayoutView):
    def __init__(self, title: str, body: str):
        super().__init__(timeout=180)
        container = ui.Container()
        container.add_item(ui.TextDisplay(f"**{_polish_panel_text(title)}**"))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(_polish_panel_text(body)))
        self.add_item(container)


class PermissionsPanel(ui.LayoutView):
    def __init__(self, guild: discord.Guild, role_levels: dict[int, list[int]]):
        super().__init__(timeout=180)
        container = ui.Container()
        container.add_item(ui.TextDisplay("**Permissions**"))
        container.add_item(ui.TextDisplay("Voici les différentes permissions ainsi que les rôles associés"))
        for level in range(1, 10):
            container.add_item(ui.Separator())
            container.add_item(ui.TextDisplay(f"**Permission {level}**"))
            role_ids = role_levels.get(level, [])
            roles = [guild.get_role(role_id) for role_id in role_ids]
            role_mentions = [role.mention for role in roles if role is not None]
            content = " , ".join(role_mentions) if role_mentions else "Aucun rôle associé"
            container.add_item(ui.TextDisplay(f"> {content}"))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay("Sanction"))
        self.add_item(container)


class HelpPanel(ui.LayoutView):
    """Navigation d'aide par catégorie."""

    def __init__(self, ctx: commands.Context, categories: list[tuple[str, list[str]]], permission_mode: bool = False):
        super().__init__(timeout=180)
        self.ctx = ctx
        self.categories = categories or [("Aucune commande", ["Aucune commande accessible."])]
        self.index = 0
        self.permission_mode = permission_mode
        self._render()

    def _render(self):
        title, lines = self.categories[self.index]
        container = ui.Container()
        body = "\n\n".join(lines)
        if self.permission_mode:
            intro = "Les paramètres peuvent être des noms, des mentions ou des IDs.\nUn nom avec des espaces doit être entre guillemets lorsqu’un autre paramètre le suit (ex. \\\"Jean Pierre\\\" spam). Le dernier paramètre n’en a pas besoin."
            content = f"**Liste des commandes par permissions**\n\n*{intro}*\n\n**{title}**\n\n{body}\n\nPage **{self.index + 1}/{len(self.categories)}**"
        else:
            content = f"**Centre d'aide**\n\n**{title}**\n\n{body}\n\nCatégorie **{self.index + 1}/{len(self.categories)}**"
        if len(content) > 3900:
            content = content[:3880].rsplit("\n\n", 1)[0] + "\n\n… certaines commandes sont masquées pour respecter la limite Discord."
        container.add_item(ui.TextDisplay(content))
        row = ui.ActionRow()
        previous = ui.Button(label="◀", style=discord.ButtonStyle.secondary, disabled=self.index == 0)
        next_button = ui.Button(label="▶", style=discord.ButtonStyle.secondary, disabled=self.index >= len(self.categories) - 1)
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
