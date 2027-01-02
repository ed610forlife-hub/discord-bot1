from __future__ import annotations

import discord
from discord import ui
from discord.ext import commands




def _polish_panel_text(value: str) -> str:
    """Rend les formulations courtes plus naturelles dans tous les panneaux V2."""
    text = str(value)
    replacements = (
        ("Accès refusé", "Tu n'as pas accès à cette action"),
        ("Action refusée", "Cette action n'est pas possible"),
        ("Action impossible", "Impossible d'effectuer cette action"),
        ("Permission insuffisante", "Il manque une permission"),
        ("Permissions insuffisantes", "Il manque des permissions"),
        ("Permissions manquantes", "Le bot a besoin de permissions supplémentaires"),
        ("Erreur Discord", "Discord n'a pas pu terminer l'action"),
        ("Erreur", "Un problème est survenu"),
        ("Utilisation incorrecte", "Voici comment utiliser la commande"),
        ("Commande incorrecte", "Voici comment utiliser la commande"),
        ("Utilisation", "Comment utiliser la commande"),
        ("Format invalide", "Le format indiqué n'est pas correct"),
        ("ID invalide", "Cet identifiant n'est pas valide"),
        ("Valeur invalide", "La valeur indiquée n'est pas valide"),
        ("Paramètres invalides", "Certains paramètres ne sont pas valides"),
        ("Configuration invalide", "La configuration n'est pas valide"),
        ("Sauvegarde invalide", "La sauvegarde ne peut pas être lue"),
        ("Élément introuvable", "Impossible de trouver cet élément"),
        ("Utilisateur introuvable", "Impossible de trouver cet utilisateur"),
        ("Membre introuvable", "Impossible de trouver ce membre"),
        ("Rôle introuvable", "Impossible de trouver ce rôle"),
        ("Salon introuvable", "Impossible de trouver ce salon"),
        ("Menu introuvable", "Impossible de retrouver ce menu"),
        ("Commande introuvable", "Impossible de trouver cette commande"),
        ("Alias introuvable", "Impossible de retrouver cet alias"),
        ("Limite atteinte", "Tu as atteint la limite autorisée"),
        ("Hiérarchie insuffisante", "La hiérarchie des rôles ne permet pas cette action"),
        ("Hiérarchie inchangée", "L'ordre des rôles n'a pas été modifié"),
        ("Durée invalide", "La durée indiquée n'est pas valide"),
        ("Couleur invalide", "Le code couleur n'est pas valide"),
        ("Image invalide", "Cette image ne peut pas être utilisée"),
        ("Message invalide", "Ce message ne peut pas être utilisé"),
        ("Message vide", "Il manque le texte du message"),
        ("Message trop long", "Le message dépasse la longueur autorisée"),
        ("Annonce trop longue", "L'annonce dépasse la longueur autorisée"),
        ("Sondage trop long", "Le sondage dépasse la longueur autorisée"),
        ("Suggestion trop longue", "La suggestion dépasse la longueur autorisée"),
        ("Aucun résultat.", "Je n'ai trouvé aucun résultat."),
        ("Aucun rôle.", "Aucun rôle n'a été trouvé sur ce serveur."),
        ("Aucun membre.", "Aucun membre ne correspond à cette recherche."),
        ("Aucun salon.", "Aucun salon n'a été trouvé sur ce serveur."),
        ("Aucune sauvegarde", "Aucune sauvegarde disponible"),
        ("Aucun verrouillage", "Aucun verrouillage n'est actif"),
        ("Opération effectuée", "C'est fait"),
        ("Opération réussie.", "C'est fait, la modification a bien été enregistrée."),
        ("Configuration enregistrée.", "La configuration a bien été enregistrée."),
        ("Liste vidée.", "La liste ne contient plus aucun élément."),
        ("Désactivée.", "La fonctionnalité est maintenant désactivée."),
        ("Activée.", "La fonctionnalité est maintenant activée."),
        ("Le panneau de sauvegarde a été fermé.", "Le panneau est fermé. Aucun autre changement ne sera effectué."),
        ("Aucun texte reçu.", "Je n'ai reçu aucun texte avant la fin du délai. Relance la commande pour réessayer."),
    )
    for before, after in replacements:
        text = text.replace(before, after)
    return text



def _panel_emoji(title: str, body: str = "") -> str:
    """Choisit un emoji cohérent avec le sujet ou le résultat du panneau."""
    value = f"{title} {body[:180]}".casefold()
    # Les états priment sur le thème pour rendre les retours immédiatement lisibles.
    if any(word in value for word in ("erreur", "échoué", "échec", "introuvable", "invalide", "refusé", "impossible", "manquant")):
        return "<:alerte:1588800885079670835>"
    if any(word in value for word in ("terminé", "réussi", "enregistré", "envoyé", "créé", "activé", "désactivé", "restauré", "supprimé")):
        return "<:accueil:1588800883536437248>"
    if any(word in value for word in ("vocal", "vocaux", "vocales", "voix", "voice", "micro", "microphone", "audio", "salon vocal", "canal vocal")):
        return "<:micro:1588802598717358112>"
    if any(word in value for word in ("anti-raid", "antiraid", "raid", "protection", "sécurité", "antibot", "antiban", "antiwebhook", "antichannel", "antirole")):
        return "<:feu:1588800911566835724>"
    if any(word in value for word in ("blacklist", "liste noire", "verrou", "lock", "unlock", "cadenas", "sanction")):
        return "<:cadenas:1588800892050739371>"
    if any(word in value for word in ("ban", "kick", "warn", "mute", "modération", "expulsion", "bannissement", "débannissement")):
        return "<:drapeau:1588800908374835283>"
    if any(word in value for word in ("giveaway", "tirage", "gagnant", "participant", "cadeau")):
        return "<:cadeau:1588800890423214100>"
    if any(word in value for word in ("ticket", "support", "assistance")):
        return "<:ticket:1588802592819908709>"
    if any(word in value for word in ("backup", "sauvegarde", "restauration", "archive")):
        return "<:dossier:1588800906160377856>"
    if any(word in value for word in ("journal", "log", "historique", "notification", "alerte")):
        return "<:cloche:1588800896119345152>"
    if any(word in value for word in ("rôle", "role", "permission", "hiérarchie")):
        return "<:securite:1588802590580277381>"
    if any(word in value for word in ("configuration", "paramètre", "réglage", "préfixe", "setup")):
        return "<:parametres:1588802589296693258>"
    if any(word in value for word in ("annonce", "sondage", "suggestion", "message", "discussion", "chat")):
        return "<:discussion:1588800903769489408>"
    if any(word in value for word in ("communauté", "bienvenue", "membre", "partenaire", "serveur")):
        return "<:communaute:1588800898123956327>"
    if any(word in value for word in ("statistique", "compteur", "nombre", "classement", "top")):
        return "<:statistiques:1588802594615197728>"
    if any(word in value for word in ("recherche", "résultat", "trouver", "chercher", "snipe")):
        return "<:recherche:1576003504416366683>"
    if any(word in value for word in ("date", "calendrier", "durée", "programm", "rappel")):
        return "<:calendrier:1588800894080651355>"
    if any(word in value for word in ("privé", "mp", "mail", "email", "envoyer")):
        return "<:mail:1588802600936149032>"
    if any(word in value for word in ("owner", "propriétaire", "administrateur", "couronne")):
        return "<:couronne:1588800899910869153>"
    if any(word in value for word in ("premium", "premium", "boost", "diamant")):
        return "<:diamant:1576003448153837750>"
    if any(word in value for word in ("bot", "latence", "inviter", "information")):
        return "<:bot:1588800888867131414>"
    if any(word in value for word in ("automatique", "automod", "rapide", "outil", "utilitaire")):
        return "<:eclair:1588800910145097869>"
    if any(word in value for word in ("annonce", "publication")):
        return "<:annonce:1588800886509928571>"
    return "<:accueil:1588800883536437248>"


class V2Panel(ui.LayoutView):
    def __init__(self, title: str, body: str):
        super().__init__(timeout=180)
        container = ui.Container()
        container.add_item(ui.TextDisplay(f"**{_panel_emoji(title, body)} {_polish_panel_text(title)}**"))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay(_polish_panel_text(body)))
        self.add_item(container)


class PermissionsPanel(ui.LayoutView):
    def __init__(self, guild: discord.Guild, role_levels: dict[int, list[int]]):
        super().__init__(timeout=180)
        container = ui.Container()
        container.add_item(ui.TextDisplay("**<:securite:1588802590580277381> Niveaux d’accès**"))
        container.add_item(ui.TextDisplay("Chaque niveau correspond à un accès du bot. Les rôles affichés ici disposent du niveau indiqué."))
        for level in range(1, 10):
            container.add_item(ui.Separator())
            container.add_item(ui.TextDisplay(f"**Permission {level}**"))
            role_ids = role_levels.get(level, [])
            roles = [guild.get_role(role_id) for role_id in role_ids]
            role_mentions = [role.mention for role in roles if role is not None]
            content = " , ".join(role_mentions) if role_mentions else "Aucun rôle ne dispose actuellement de ce niveau d’accès."
            container.add_item(ui.TextDisplay(f"> {content}"))
        container.add_item(ui.Separator())
        container.add_item(ui.TextDisplay("Niveaux et accès associés"))
        self.add_item(container)


class HelpPanel(ui.LayoutView):
    """Navigation d'aide par catégorie."""

    def __init__(self, ctx: commands.Context, categories: list[tuple[str, list[str]]], permission_mode: bool = False):
        super().__init__(timeout=300)
        self.ctx = ctx
        self.categories = categories or [("Aucune commande", ["Aucune commande accessible."])]
        self.index = 0
        self.permission_mode = permission_mode
        self._render()

    def _render(self):
        title, lines = self.categories[self.index]
        self.clear_items()
        container = ui.Container()
        heading = "CENTRE DES PERMISSIONS" if self.permission_mode else "CENTRE D’AIDE"
        subtitle = (
            "Commandes classées selon ton niveau d’accès."
            if self.permission_mode
            else "Retrouve les commandes disponibles et leur syntaxe."
        )
        # Zone d'en-tête volontairement conservée à l'identique.
        container.add_item(ui.TextDisplay(
            f"## {heading}\n*{subtitle}*\nPréfixe actuel : `{self.ctx.prefix}`"
        ))

        container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.large))

        if self.permission_mode:
            container.add_item(ui.TextDisplay(
                "<:alerte:1588800885079670835> **À SAVOIR**\n"
                "Pour les noms contenant des espaces, utilise des guillemets. "
                'Exemple : `"Jean Pierre" spam`.'
            ))
            container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))

        category_emojis = {
            "Modération": "<:drapeau:1588800908374835283>",
            "Giveaways": "<:cadeau:1588800890423214100>",
            "Journalisation": "<:cloche:1588800896119345152>",
            "Protection": "<:securite:1588802590580277381>",
            "Protection avancée": "<:feu:1588800911566835724>",
            "Configuration": "<:couronne:1588800899910869153>",
            "Gestion des rôles": "<:securite:1588802590580277381>",
            "Communauté": "<:communaute:1588800898123956327>",
            "Tickets": "<:ticket:1588802592819908709>",
            "Sauvegardes": "<:dossier:1588800906160377856>",
            "Utilitaires": "<:accueil:1588800883536437248>",
            "Gestion du bot": "<:cloche:1588800896119345152>",
            "Vocal": "<:micro:1588802598717358112>",
            "Vocaux": "<:micro:1588802598717358112>",
            "Profil et présence": "<:couronne:1588800899910869153>",
            "Configuration globale": "<:alerte:1588800885079670835>",
            "Automodération": "<:alerte:1588800885079670835>",
            "Assistant IA": "<:cloche:1588800896119345152>",
        }
        category_emoji = (
            "<:securite:1588802590580277381>"
            if self.permission_mode
            else category_emojis.get(title, "<:accueil:1588800883536437248>")
        )
        container.add_item(ui.TextDisplay(
            f"## {category_emoji} {title}\n"
            f"-# ◈ CATÉGORIE {self.index + 1:02d}/{len(self.categories):02d}  ·  "
            f"{len(lines)} COMMANDE(S)"
        ))
        body = "\n\n".join(lines)
        body = body.replace("\\n", "\n")
        if len(body) > 3600:
            body = body[:3560].rsplit("\n\n", 1)[0] + (
                "\n\n<:alerte:1588800885079670835> *Liste raccourcie pour respecter la limite Discord.*"
            )
        container.add_item(ui.TextDisplay(body or "<:alerte:1588800885079670835> Aucune commande dans cette catégorie."))
        container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.large))
        container.add_item(ui.TextDisplay(
            f"-# <:accueil:1588800883536437248> NAVIGATION ACTIVE  ·  "
            f"PAGE {self.index + 1}/{len(self.categories)}"
        ))
        container.add_item(ui.Separator(spacing=discord.SeparatorSpacing.small))


        options = [
            discord.SelectOption(label=category[:100], value=str(index), default=index == self.index)
            for index, (category, _) in enumerate(self.categories[:25])
        ]
        category_select = ui.Select(
            placeholder="Accéder directement à une catégorie",
            options=options,
            min_values=1,
            max_values=1,
        )
        async def category_callback(interaction: discord.Interaction):
            if interaction.user.id != self.ctx.author.id:
                await interaction.response.send_message("Cette navigation appartient à la personne qui a demandé l'aide.", ephemeral=True)
                return
            self.index = int(category_select.values[0])
            self._render()
            await interaction.response.edit_message(view=self)
        category_select.callback = category_callback
        select_row = ui.ActionRow()
        select_row.add_item(category_select)
        container.add_item(select_row)

        nav_row = ui.ActionRow()
        previous = ui.Button(label="Précédent", style=discord.ButtonStyle.secondary, disabled=self.index == 0)
        following = ui.Button(label="Suivant", style=discord.ButtonStyle.primary, disabled=self.index >= len(self.categories) - 1)
        previous.callback = self._previous
        following.callback = self._next
        nav_row.add_item(previous)
        nav_row.add_item(following)
        container.add_item(nav_row)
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
