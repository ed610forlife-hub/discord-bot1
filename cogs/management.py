from __future__ import annotations

import discord
from discord.ext import commands

from core.permissions import PERMISSION_COMMANDS, get_member_level, permission_level
from core.ui import HelpPanel, PermissionsPanel, V2Panel


HELP_DESCRIPTIONS = {
    "trust": "Gère la liste des membres de confiance du serveur.",
    "trust add": "Ajoute un membre à la liste Trust.",
    "trust remove": "Retire un membre de la liste Trust.",
    "trust list": "Affiche les membres de confiance.",
    "bl": "Bannit un membre du serveur.",
    "unbl": "Débannit un utilisateur du serveur.",
    "blist": "Affiche la liste des membres bannis du serveur.",
    "protect": "Affiche les commandes de gestion de l'anti-raid.",
    "protect on": "Active la détection des arrivées massives.",
    "protect off": "Désactive la détection anti-raid.",
    "protect info": "Affiche l'état et les seuils de la protection anti-raid.",
    "backup": "Exporte les rôles, catégories et salons du serveur dans un fichier JSON.",
    "backuprestore": "Restaure une sauvegarde JSON sans supprimer les éléments existants.",
    "avatar": "Affiche l'avatar d'un membre ou le tien.",
    "banner": "Affiche la bannière publique d'un membre.",
    "say": "Envoie un message dans le salon indiqué.",
    "poll": "Crée un sondage avec votes positifs et négatifs.",
    "suggest": "Publie une suggestion sur le serveur.",
    "setmodlog": "Configure le salon des journaux de modération.",
    "warn": "Ajoute un avertissement au dossier d'un membre.",
    "warnings": "Affiche les avertissements enregistrés pour un membre.",
    "clearwarnings": "Efface les avertissements d'un membre.",
    "kick": "Expulse un membre du serveur.",
    "ban": "Bannit un membre du serveur.",
    "unban": "Lève le bannissement d'un utilisateur.",
    "unbanall": "Débannit tous les utilisateurs après confirmation du propriétaire.",
    "mute": "Applique une sourdine permanente avec le rôle Muted.",
    "tempmute": "Applique une sourdine temporaire avec une durée en s, m, h, d ou j.",
    "rolemute": "Crée et configure le rôle Muted sur tous les salons.",
    "unmuteall": "Retire le rôle Muted à tous les membres du serveur.",
    "unmute": "Retire le rôle Muted d'un membre.",
    "giveaway": "Crée un giveaway avec les paramètres définis.",
    "clear": "Supprime jusqu’à 1000 messages. Syntaxe : clear [membre] <nombre>. Le membre est facultatif.",
    "nick": "Modifie le surnom d'un membre.",
    "softban": "Bannit puis débannit un membre pour nettoyer ses messages récents.",
    "hackban": "Bannit un utilisateur à partir de son identifiant.",
    "deafen": "Rend un membre sourd dans le salon vocal.",
    "undeafen": "Retire la sourdine vocale d'un membre.",
    "voicekick": "Déconnecte un membre du salon vocal.",
    "case": "Affiche les détails d'un dossier de sanction.",
    "warncount": "Compte les sanctions actives d'un membre.",
    "unwarn": "Désactive une sanction enregistrée.",
    "antispam": "Active ou désactive la protection anti-spam.",
    "addrole": "Attribue un rôle à un membre.",
    "delrole": "Retire un rôle à un membre en utilisant son nom, sa mention ou son ID.",
    "create": "Crée un nouveau rôle sur le serveur.",
    "deleterole": "Supprime un rôle du serveur.",
    "rolecolor": "Modifie la couleur d'un rôle.",
    "rolelist": "Affiche les rôles du serveur et leur nombre de membres.",
    "ticketsetup": "Configure la catégorie et le rôle de support des tickets.",
    "ticket": "Ouvre un ticket privé.",
    "ticketclose": "Ferme le ticket actuel.",
    "ticketadd": "Donne à un membre l'accès au ticket actuel.",
    "ticketremove": "Retire à un membre l'accès au ticket actuel.",
    "ticketrename": "Renomme le ticket actuel.",
    "ticketclaim": "Marque le ticket comme pris en charge.",
    "tickettranscript": "Exporte l'historique du ticket dans un fichier texte.",
    "serverinfo": "Affiche les informations générales du serveur.",
    "userinfo": "Affiche les informations d'un membre ou de ton compte.",
    "setwelcome": "Configure le salon et le texte des messages de bienvenue.",
    "removewelcome": "Désactive les messages de bienvenue.",
    "setprefix": "Change le préfixe utilisé pour les commandes sur ce serveur.",
    "roleinfo": "Affiche les informations principales d'un rôle.",
    "channelinfo": "Affiche les informations d'un salon.",
    "lock": "Bloque l'envoi de messages dans un salon.",
    "unlock": "Rétablit l'autorisation d'envoyer des messages.",
    "slowmode": "Configure le délai entre deux messages.",
    "announce": "Publie une annonce dans le salon choisi.",
    "settopic": "Modifie le sujet d'un salon textuel.",
    "setchannelname": "Change le nom d'un salon textuel.",
    "createchannel": "Crée un salon textuel.",
    "createvoice": "Crée un salon vocal.",
    "createcategory": "Crée une catégorie de salons.",
    "deletechannel": "Supprime le salon choisi.",
    "rolehoist": "Active ou désactive l'affichage séparé d'un rôle.",
    "rolementionable": "Autorise ou interdit les mentions d'un rôle.",
    "servericon": "Affiche un lien vers l'icône du serveur.",
    "serverbanner": "Affiche un lien vers la bannière du serveur.",
    "channelcount": "Compte les salons textuels, vocaux et les catégories.",
    "rolecount": "Affiche le nombre de rôles du serveur.",
    "categoryinfo": "Affiche les informations d'une catégorie.",
    "listchannels": "Liste les catégories et les salons textuels sans catégorie.",
    "renamechannel": "Renomme le salon textuel indiqué.",
    "clonechannel": "Crée une copie du salon textuel indiqué.",
    "setnsfw": "Active ou désactive le paramètre NSFW d'un salon.",
    "memberage": "Affiche l'ancienneté du compte et la date d'arrivée d'un membre.",
    "rolecheck": "Signale les permissions sensibles accordées à un rôle.",
    "roleposition": "Déplace un rôle dans la hiérarchie.",
    "channelposition": "Change la position d'un salon.",
    "categorylist": "Liste les catégories et le nombre de salons qu'elles contiennent.",
    "ping": "Affiche la latence actuelle du bot avec Discord.",
    "botinfo": "Affiche les informations techniques et statistiques du bot.",
    "invite": "Génère le lien permettant d'ajouter le bot à un serveur.",
    "help": "Explique comment consulter l'aide et les permissions.",
    "emojilist": "Affiche les emojis personnalisés du serveur.",
    "emojiinfo": "Affiche les informations d'un emoji personnalisé.",
    "randommember": "Choisit au hasard un membre humain présent dans le cache.",
    "memberid": "Affiche l'identifiant Discord d'un membre.",
    "roleid": "Affiche l'identifiant Discord d'un rôle.",
    "channelid": "Affiche l'identifiant Discord d'un salon.",
    "servercreated": "Affiche la date de création du serveur.",
    "onlinecount": "Compte les membres en ligne ou absents dans le cache.",
    "botcount": "Compte les bots présents dans le cache du serveur.",
    "topmembers": "Affiche jusqu'à dix membres ayant le plus de rôles.",
    "serverowner": "Affiche le propriétaire du serveur.",
    "memberroles": "Liste les rôles attribués à un membre.",
    "mypermissions": "Affiche les permissions Discord dont tu disposes."
}


def make_help_categories(bot: commands.Bot, level: int, prefix: str):
    groups: dict[str, list[str]] = {}
    labels = {
        "moderation": "Modération",
        "mute": "Modération",
        "giveaways": "Giveaways",
        "logging_config": "Journalisation",
        "protection": "Protection",
        "advanced_protection": "Protection avancée",
        "configuration": "Configuration",
        "roles": "Gestion des rôles",
        "community": "Communauté",
        "tickets": "Tickets",
        "backup": "Sauvegardes",
        "utility": "Utilitaires",
        "management": "Gestion du bot",
    }
    for command in bot.walk_commands():
        if command.hidden:
            continue
        root_name = command.qualified_name.split(" ")[0]
        required = next((lvl for lvl, names in PERMISSION_COMMANDS.items()
                         if root_name in names or command.name in names), 1)
        if required > level:
            continue
        module = command.cog.__class__.__module__.rsplit(".", 1)[-1] if command.cog else "other"
        category = labels.get(module, "Autres commandes")
        signature = command.signature.strip()
        invocation = f"{prefix}{command.qualified_name}" + (f" {signature}" if signature else "")
        description = command.help or command.brief or command.short_doc or HELP_DESCRIPTIONS.get(command.qualified_name) or HELP_DESCRIPTIONS.get(root_name) or f"Commande du module {category.lower()}."
        short_description = ' '.join(description.strip().split())
        if len(short_description) > 90:
            short_description = short_description[:87].rstrip() + '...'
        short_invocation = invocation if len(invocation) <= 75 else invocation[:72].rstrip() + '...'
        aliases = ' · Alias : ' + ', '.join(prefix + alias for alias in command.aliases) if command.aliases else ''
        details = f'**{prefix}{command.qualified_name}** · {short_description} · `{short_invocation}`{aliases}'
        groups.setdefault(category, []).append(details)
    return [(category, sorted(entries)) for category, entries in groups.items()]


class Management(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="perms")
    @permission_level(1)
    async def perms(self, ctx: commands.Context):
        await ctx.send(view=PermissionsPanel(PERMISSION_COMMANDS))

    @commands.command(name="helpall")
    @permission_level(1)
    async def helpall(self, ctx: commands.Context):
        level = await get_member_level(ctx)
        await ctx.send(view=HelpPanel(ctx, make_help_categories(self.bot, level, ctx.prefix)))

    @commands.command(name="setpermrole")
    @permission_level(9)
    @commands.guild_only()
    async def setpermrole(self, ctx: commands.Context, first: str, second: str):
        # Accepte les deux syntaxes : setpermrole @role 8 et setpermrole 8 @role.
        if first.isdigit():
            level_text, role_text = first, second
        elif second.isdigit():
            role_text, level_text = first, second
        else:
            await ctx.send(view=V2Panel("Utilisation incorrecte", "Syntaxe : `+setpermrole @role 8` ou `+setpermrole 8 @role`."))
            return

        try:
            level = int(level_text)
        except ValueError:
            await ctx.send(view=V2Panel("Niveau invalide", "Le niveau doit être un nombre entre 1 et 9."))
            return
        if not 1 <= level <= 9:
            await ctx.send(view=V2Panel("Configuration impossible", "Le niveau doit être compris entre 1 et 9."))
            return

        try:
            role = await commands.RoleConverter().convert(ctx, role_text)
        except commands.BadArgument:
            await ctx.send(view=V2Panel("Rôle introuvable", f"Impossible de trouver le rôle `{discord.utils.escape_markdown(role_text)}`. Utilise sa mention, son ID ou son nom exact."))
            return

        await self.bot.db.set_role_level(ctx.guild.id, level, role.id)
        await ctx.send(view=V2Panel("Permission configurée", f"Le rôle {role.mention} est maintenant associé à la permission **{level}**."))


async def setup(bot: commands.Bot):
    await bot.add_cog(Management(bot))
