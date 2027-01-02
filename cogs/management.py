from __future__ import annotations

import discord
from discord.ext import commands

from core.permissions import PERMISSION_COMMANDS, get_member_level, permission_level, required_level
from core.ui import HelpPanel, PermissionsPanel, V2Panel


HELP_DESCRIPTIONS = {
    "bl": "Bannit un membre du serveur.",
    "unbl": "Débannit un utilisateur du serveur.",
    "blist": "Affiche la liste des membres bannis du serveur.",
    "protect off": "Désactive la détection anti-raid.",
    "set profil": "Affiche les informations du profil global du bot.",
    "set name": "Modifie le nom global du bot.",
    "set pic": "Modifie l’avatar global du bot.",
    "set banner": "Modifie la bannière globale du bot.",
    "set server": "Affiche les options du profil du bot sur ce serveur.",
    "set server profil": "Affiche le profil du bot sur ce serveur.",
    "set server name": "Modifie le surnom du bot sur ce serveur.",
    "set server banner": "Modifie la bannière du profil du bot sur ce serveur.",
    "set modlogs": "Ouvre le panneau de configuration des journaux de modération.",
    "backup": "Exporte les rôles, catégories et salons du serveur dans un fichier JSON.",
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
    "clear": "Supprime jusqu’aux 1 000 messages les plus récents. Syntaxe : clear [membre]. Le membre est facultatif.",
    "renew": "Supprime puis recrée le salon à l’identique, à la même position.",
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
    "create": "Crée un emoji personnalisé depuis un emoji Discord, une image ou un message.",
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
    "userinfo": "Affiche les informations d'un membre ou de ton compte.",
    "setwelcome": "Configure le salon et le texte des messages de bienvenue.",
    "removewelcome": "Désactive les messages de bienvenue.",
    "setprefix": "Change le préfixe utilisé pour les commandes sur ce serveur.",
    "lock": "Bloque l'envoi de messages dans un salon.",
    "unlock": "Rétablit l'autorisation d'envoyer des messages.",
    "slowmode": "Configure le délai entre deux messages.",
    "servericon": "Affiche un lien vers l'icône du serveur.",
    "serverbanner": "Affiche un lien vers la bannière du serveur.",
    "setnsfw": "Active ou désactive le paramètre NSFW d'un salon.",
    "rolecheck": "Signale les permissions sensibles accordées à un rôle.",
    "ping": "Affiche la latence actuelle du bot avec Discord.",
    "invite": "Génère le lien permettant d'ajouter le bot à un serveur.",
    "help": "Explique comment consulter l'aide et les permissions.",
    "memberid": "Affiche l'identifiant Discord d'un membre.",
    "channelid": "Affiche l'identifiant Discord d'un salon.",
    "servercreated": "Affiche la date de création du serveur.",
    "botcount": "Compte les bots présents dans le cache du serveur.",
    "topmembers": "Affiche jusqu'à dix membres ayant le plus de rôles.",
    "memberroles": "Liste les rôles attribués à un membre.",
    "mypermissions": "Affiche les permissions Discord dont tu disposes.",
    "activity": "Définit une activité personnalisée pour le bot.",
    "playto": "Définit le jeu auquel le bot indique jouer.",
    "watch": "Définit le contenu que le bot indique regarder.",
    "listen": "Définit le contenu que le bot indique écouter.",
    "compet": "Définit l'activité de compétition affichée par le bot.",
    "online": "Passe le bot en statut en ligne.",
    "idle": "Passe le bot en statut absent.",
    "dnd": "Passe le bot en mode Ne pas déranger.",
    "invisible": "Passe le bot en statut invisible.",
    "profile": "Affiche les options de personnalisation du profil du bot.",
    "profile profil": "Affiche le profil actuel du bot.",
    "profile name": "Modifie le nom d'utilisateur du bot.",
    "profile pic": "Modifie l'avatar du bot à partir d'une image jointe ou d'un lien.",
    "prefix": "Change le préfixe des commandes sur le serveur actuel.",
    "mainprefix": "Change le préfixe principal par défaut du bot.",
    "alias": "Affiche les alias d'une commande.",
    "alias add": "Ajoute un alias personnalisé à une commande.",
    "alias del": "Supprime un alias personnalisé.",
    "theme": "Modifie la couleur des panneaux du bot.",
    "reset": "Réinitialise les réglages du serveur après confirmation.",
    "resetall": "Réinitialise les réglages de tous les serveurs après confirmation.",
    "antispam": "Active ou désactive la protection anti-spam.",
    "badwords": "Configure les mots interdits et leur action.",
    "clearbadwords": "Efface la liste des mots interdits.",
    "punish add": "Ajoute une règle de sanction automatique selon un seuil et une durée.",
    "owner": "Affiche ou gère les Owners du serveur.",
    "unowner": "Retire le rang Owner à un membre.",
    "rolepanel": "Ouvre le panneau interactif de gestion des rôles.",
    "watch": "Définit le contenu que le bot indique regarder.",
    "setserver": "Affiche les commandes de personnalisation du profil du serveur.",
    "setserver profil": "Affiche le profil personnalisé du serveur.",
    "setserver name": "Modifie le nom affiché du serveur.",
    "settings": "Affiche les paramètres actuels du serveur.",
    "removeactivity": "Efface l'activité personnalisée du bot.",
    "set profil": "Affiche les options de profil du bot.",
    "set name": "Modifie le nom du profil du bot.",
    "set pic": "Modifie l'image du profil du bot.",
    "set banner": "Modifie la bannière du profil du bot.",
    "set server": "Affiche les options de personnalisation du profil du serveur.",
    "set server profil": "Affiche le profil du serveur.",
    "set server name": "Modifie le nom du profil du serveur.",
    "set server banner": "Modifie la bannière du serveur.",
    "set modlogs": "Affiche les réglages des journaux de modération.",
    "modlogs": "Ouvre le panneau pour activer ou désactiver les événements enregistrés dans les journaux de modération.",
    "modlog": "Active, désactive ou déplace le journal des actions de modération.",
    "messagelog": "Active, désactive ou déplace le journal des messages supprimés et modifiés.",
    "voicelog": "Active, désactive ou déplace le journal des événements vocaux.",
    "boostlog": "Active, désactive ou déplace le journal des boosts du serveur.",
    "rolelog": "Active, désactive ou déplace le journal des changements de rôles.",
    "autoconfiglog": "Configure automatiquement les salons de journalisation.",
    "nolog": "Exclut un salon ou une catégorie des journaux configurés.",
    "antilink": "Active ou désactive le blocage automatique des liens.",
    "antimassmention": "Active ou désactive la protection contre les mentions massives.",
    "spam": "Active ou désactive la protection anti-spam dans un salon précis.",
    "link": "Active ou désactive la protection anti-liens dans un salon précis.",
    "strikes": "Consulte ou ajuste le nombre de sanctions automatiques d'un membre.",
    "ancien": "Configure l'ancienneté minimale requise pour les nouveaux comptes.",
    "punish": "Affiche les règles de sanctions automatiques configurées.",
    "punish add": "Ajoute une règle de sanction automatique selon un seuil et une durée.",
    "punish del": "Supprime une règle de sanction automatique par son numéro.",
    "punish setup": "Ouvre le panneau de configuration des sanctions automatiques.",
    "punishmentsetup": "Ouvre le panneau de configuration des sanctions automatiques.",
    "slowmode": "Définit le délai minimum entre deux messages dans un salon.",
    "servericon": "Affiche l'icône actuelle du serveur.",
    "serverbanner": "Affiche la bannière actuelle du serveur.",
    "setnsfw": "Active ou désactive le mode NSFW d'un salon.",
    "rolecheck": "Vérifie les permissions sensibles accordées à un rôle.",
    "addrole": "Attribue un rôle à un membre. Le rôle peut être indiqué par nom, mention ou identifiant.",
    "delrole": "Retire un rôle à un membre. Le rôle peut être indiqué par nom, mention ou identifiant.",
    "create": "Crée un emoji personnalisé depuis un emoji Discord, une image ou un message.",
    "deleterole": "Supprime le rôle sélectionné du serveur.",
    "rolecolor": "Change la couleur du rôle sélectionné.",
    "rolelist": "Affiche la liste des rôles du serveur.",
    "say": "Fait envoyer un message par le bot dans le salon choisi.",
    "poll": "Crée un sondage auquel les membres peuvent répondre.",
    "suggest": "Envoie une idée ou une proposition dans le système de suggestions.",
    "ticketsetup": "Configure le système de tickets du serveur.",
    "ticket": "Ouvre un ticket privé auprès de l'équipe du serveur.",
    "ticketclose": "Ferme le ticket actuel.",
    "ticketadd": "Autorise un membre supplémentaire à voir le ticket actuel.",
    "ticketremove": "Retire à un membre l'accès au ticket actuel.",
    "ticketrename": "Change le nom du ticket actuel.",
    "ticketclaim": "Prend en charge le ticket actuel.",
    "tickettranscript": "Génère une transcription de la conversation du ticket.",
    "ping": "Affiche la latence du bot et sa connexion à Discord.",
    "invite": "Affiche le lien d'invitation du bot.",
    "memberid": "Affiche l'identifiant Discord d'un membre.",
    "channelid": "Affiche l'identifiant Discord d'un salon.",
    "servercreated": "Affiche la date de création du serveur.",
    "botcount": "Affiche le nombre de bots présents sur le serveur.",
    "topmembers": "Affiche les membres possédant le plus de rôles.",
    "memberroles": "Affiche les rôles attribués à un membre.",
    "mypermissions": "Affiche le niveau d'accès et les permissions dont tu disposes.",
    "rolemute": "Crée ou configure le rôle Muted et ses permissions dans les salons.",
    "mute": "Applique une sourdine permanente à un membre avec le rôle Muted.",
    "tempmute": "Applique une sourdine temporaire à un membre pour la durée indiquée.",
    "unmute": "Retire la sourdine d'un membre.",
    "unmuteall": "Retire le rôle Muted à tous les membres concernés.",
    "backup": "Crée un fichier JSON contenant les rôles, catégories et salons du serveur.",
    "reset": "Réinitialise les réglages du serveur après confirmation.",
    "resetall": "Réinitialise les réglages globaux du bot après confirmation.",
    "theme": "Modifie la couleur des panneaux du bot.",
    "alias": "Affiche les alias associés à une commande.",
    "alias add": "Ajoute un alias personnalisé à une commande existante.",
    "alias del": "Supprime un alias personnalisé.",
    "prefix": "Change le préfixe des commandes sur le serveur actuel.",
    "mainprefix": "Change le préfixe principal du bot.",
    "setprefix": "Change le préfixe utilisé pour les commandes sur ce serveur.",
    "bl": "Bannit un membre et l'ajoute à la blacklist du serveur.",
    "unbl": "Retire un utilisateur de la blacklist globale. Utilise `+unbl all` pour vider entièrement la blacklist et débannir les utilisateurs concernés.",
    "blist": "Affiche les utilisateurs actuellement bannis et leur motif.",
    "protect off": "Désactive la détection des arrivées massives.",
    "perms": "Affiche la grille des niveaux de permissions et les commandes accessibles.",
    "helpall": "Affiche la liste complète des commandes accessibles, classées par catégorie.",
    "setperm": "Associe un rôle du serveur à un niveau de permission du bot.",
    "blbot": "Affiche ou bloque l'accès au bot pour un membre.",
    "changeall": "Déplace toutes les commandes d'un niveau vers un autre. Réservé au Buyer.",
    "change": "Modifie le niveau d'accès requis par une commande. Réservé au Buyer.",
    "public": "Ouvre ou ferme les commandes publiques sur le serveur ou dans un salon.",
    "clearperms": "Retire toutes les permissions personnalisées du serveur.",
    "delperm": "Retire une permission personnalisée.",
    "del perm": "Retire un niveau ou une permission de commande à un rôle ou un membre, éventuellement dans un salon précis.",
    "deleterolemenu": "Supprime un menu de rôles interactif à partir de l'identifiant de son message.",
    "lockname": "Verrouille le pseudonyme d'un membre et lui attribue le pseudo indiqué.",
    "locknamelist": "Affiche les membres dont le pseudonyme est actuellement verrouillé.",
    "massiverole": "Attribue le ou les rôles indiqués aux membres ciblés par la commande.",
    "rolemenu": "Ouvre le panneau de création ou de modification d'un menu interactif de rôles. Un identifiant de message permet de modifier un menu existant.",
    "unlockname": "Retire le verrouillage du pseudonyme d'un membre.",
    "unmassiverole": "Retire le ou les rôles indiqués aux membres ciblés par la commande.",
    "autopublish": "Active ou désactive la publication automatique des messages dans les salons d'annonces avec on ou off.",
    "autoreact": "Affiche les réactions automatiques configurées et les salons auxquels elles s'appliquent.",
    "autoreact add": "Ajoute une ou plusieurs réactions automatiques aux nouveaux messages d'un salon.",
    "autoreact del": "Supprime une réaction automatique précise dans le salon indiqué.",
    "autothread": "Affiche les salons dans lesquels un fil de discussion est créé automatiquement.",
    "autothread add": "Active la création automatique d'un fil de discussion pour les nouveaux messages du salon indiqué.",
    "autothread del": "Désactive la création automatique de fils de discussion dans le salon indiqué.",
    "piconly": "Affiche les salons dans lesquels seuls les messages contenant des images sont autorisés.",
    "piconly add": "Active le mode images uniquement dans le salon indiqué.",
    "piconly del": "Désactive le mode images uniquement dans le salon indiqué.",
    "secur": "Ouvre le panneau de protection anti-raid et permet de choisir le mode de sécurité du serveur.",
    "soutien": "Ouvre le panneau de configuration des rôles et avantages réservés aux membres qui soutiennent le serveur.",
    "sticky": "Configure un message qui sera automatiquement republié en bas du salon après une période d'inactivité, ou supprime le sticky existant avec l'action del.",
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
        "profile_settings": "Profil et présence",
        "settings_extra": "Configuration globale",
        "automoderation": "Automodération",
        "logging_events": "Journalisation",
        "ai": "Assistant IA",
    }
    for command in bot.walk_commands():
        if command.hidden:
            continue
        # Masque uniquement la commande parent +set ; ses sous-commandes restent listées.
        if isinstance(command, commands.Group) and (
            command.qualified_name == "profile" or "set" in command.aliases or command.name == "set"
        ):
            continue
        root_name = command.qualified_name.split(" ")[0]
        required = required_level(command.qualified_name)
        if required == 1 and command.qualified_name != root_name:
            required = max(required_level(root_name), required_level(command.name))
        if required > level:
            continue
        module = command.cog.__class__.__module__.rsplit(".", 1)[-1] if command.cog else "other"
        category = labels.get(module, "Autres commandes")
        signature = command.signature.strip()
        invocation = f"{prefix}{command.qualified_name}" + (f" {signature}" if signature else "")
        description = command.help or command.brief or command.short_doc or HELP_DESCRIPTIONS.get(command.qualified_name) or HELP_DESCRIPTIONS.get(root_name) or f"Consulte la syntaxe `{prefix}{command.qualified_name}` pour utiliser cette commande."
        short_description = ' '.join(description.strip().split())
        if len(short_description) > 90:
            short_description = short_description[:87].rstrip() + '...'
        short_invocation = invocation if len(invocation) <= 75 else invocation[:72].rstrip() + '...'
        aliases = ' · Alias : ' + ', '.join(prefix + alias for alias in command.aliases) if command.aliases else ''
        command_emoji = {
            "ban": "<:drapeau:1588800908374835283>",
            "kick": "<:securite:1588802590580277381>",
            "unban": "<:accueil:1588800883536437248>",
            "unmute": "<:alerte:1588800885079670835>",
            "warn": "<:alerte:1588800885079670835>",
            "unlock": "<:dossier:1588800906160377856>",
            "bl": "<:alerte:1588800885079670835>",
            "owner": "<:cloche:1588800896119345152>",
            "giveaway": "<:cadeau:1588800890423214100>",
            "reroll": "<:ticket:1588802592819908709>",
            "set": "<:couronne:1588800899910869153>",
            "secur": "<:securite:1588802590580277381>",
            "online": "<:accueil:1588800883536437248>",
            "mute": "<:cadenas:1588800892050739371>",
            "partner": "<:communaute:1588800898123956327>",
            "antispam": "<:feu:1588800911566835724>",
        }
        root_key = command.qualified_name.split(" ")[0].lower()
        emoji = command_emoji.get(root_key)
        if emoji is None:
            category_emoji = {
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
                "Profil et présence": "<:couronne:1588800899910869153>",
                "Configuration globale": "<:alerte:1588800885079670835>",
                "Automodération": "<:alerte:1588800885079670835>",
            }
            emoji = category_emoji.get(category, "<:accueil:1588800883536437248>")
        details = f'{emoji} `{short_invocation}`{aliases}\n{short_description}'
        groups.setdefault(category, []).append(details)
    return [(category, sorted(entries)) for category, entries in groups.items()]


def make_permission_help_categories(bot: commands.Bot, level: int, prefix: str):
    groups = {number: [] for number in range(1, 10)}
    seen = set()
    for command in bot.walk_commands():
        if command.hidden or command.qualified_name in seen:
            continue
        if isinstance(command, commands.Group) and (
            command.qualified_name == "profile" or "set" in command.aliases or command.name == "set"
        ):
            continue
        name = command.qualified_name
        # Le groupe parent sert uniquement à afficher l'aide d'utilisation ;
        # la commande réellement disponible est +del perm.
        if name == "del":
            continue
        seen.add(name)
        required = required_level(name)
        root_name = name.split(" ")[0]
        if required == 1 and name != root_name:
            required = max(required_level(root_name), required_level(command.name))
        if required > level:
            continue
        signature = command.signature.strip()
        invocation = f"{prefix}{name}" + (f" {signature}" if signature else "")
        description = command.help or command.brief or command.short_doc or HELP_DESCRIPTIONS.get(name) or HELP_DESCRIPTIONS.get(command.name) or "Consulte la syntaxe de la commande pour connaître ses paramètres."
        description = " ".join(description.strip().split())
        if len(description) > 105:
            description = description[:102].rstrip() + "..."
        command_emoji = {
            "ban": "<:drapeau:1588800908374835283>",
            "kick": "<:securite:1588802590580277381>",
            "unban": "<:accueil:1588800883536437248>",
            "unmute": "<:alerte:1588800885079670835>",
            "warn": "<:alerte:1588800885079670835>",
            "unlock": "<:dossier:1588800906160377856>",
            "bl": "<:alerte:1588800885079670835>",
            "owner": "<:cloche:1588800896119345152>",
            "giveaway": "<:cadeau:1588800890423214100>",
            "reroll": "<:ticket:1588802592819908709>",
            "set": "<:couronne:1588800899910869153>",
            "secur": "<:securite:1588802590580277381>",
            "online": "<:accueil:1588800883536437248>",
            "mute": "<:cadenas:1588800892050739371>",
            "partner": "<:communaute:1588800898123956327>",
            "antispam": "<:feu:1588800911566835724>",
        }
        emoji = command_emoji.get(root_name.lower())
        if emoji is None:
            if root_name.lower() in {"ticket", "ticketsetup", "ticketclose", "ticketadd", "ticketremove", "ticketrename", "ticketclaim", "tickettranscript"}:
                emoji = "<:ticket:1588802592819908709>"
            elif root_name.lower() in {"role", "addrole", "delrole", "deleterole", "rolecolor", "rolemenu", "rolepanel", "massiverole", "unmassiverole"}:
                emoji = "<:securite:1588802590580277381>"
            elif root_name.lower() in {"autoreact", "autothread", "autopublish", "piconly", "sticky", "poll", "suggest", "say"}:
                emoji = "<:communaute:1588800898123956327>"
            elif root_name.lower() in {"backup", "reset", "resetall"}:
                emoji = "<:dossier:1588800906160377856>"
            elif root_name.lower() in {"prefix", "mainprefix", "setprefix", "theme", "alias", "settings", "setserver", "set"}:
                emoji = "<:couronne:1588800899910869153>"
            elif root_name.lower() in {"modlog", "modlogs", "messagelog", "voicelog", "boostlog", "rolelog", "nolog", "autoconfiglog"}:
                emoji = "<:cloche:1588800896119345152>"
            elif root_name.lower() in {"mute", "tempmute", "rolemute", "unmute", "unmuteall", "deafen", "undeafen"}:
                emoji = "<:cadenas:1588800892050739371>"
            elif root_name.lower() in {"blist", "unbl", "blbot"}:
                emoji = "<:alerte:1588800885079670835>"
            else:
                emoji = "<:accueil:1588800883536437248>"
        groups[required].append(
            f"{emoji} `{invocation}`\\n"
            f"{description}"
        )

    # Répartit toutes les commandes sur quinze pages maximum au total.
    active_groups = [
        (permission, sorted(entries, key=str.casefold))
        for permission, entries in groups.items()
        if entries
    ]
    pages = []
    if active_groups:
        target_pages = min(15, sum(len(entries) for _, entries in active_groups))
        allocations = {permission: 1 for permission, _ in active_groups}
        remaining = target_pages - len(active_groups)

        # Attribue les pages supplémentaires aux groupes les plus chargés.
        while remaining > 0:
            candidates = [
                (len(entries) / allocations[permission], permission)
                for permission, entries in active_groups
                if allocations[permission] < len(entries)
            ]
            if not candidates:
                break
            _, selected_permission = max(candidates)
            allocations[selected_permission] += 1
            remaining -= 1

        for permission, entries in active_groups:
            total_pages = allocations[permission]
            page_size = (len(entries) + total_pages - 1) // total_pages
            label = "Public" if permission == 1 else f"Permission {permission}"
            for page_index in range(total_pages):
                page_entries = entries[page_index * page_size:(page_index + 1) * page_size]
                if page_entries:
                    pages.append((f"{label} {page_index + 1}/{total_pages}", page_entries))
    return pages


class Management(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.command(name="perms")
    @permission_level(2)
    async def perms(self, ctx: commands.Context):
        role_levels = await self.bot.db.get_role_levels(ctx.guild.id)
        db = self.bot.db.connection
        async with db.execute("SELECT subject_type, subject_id, permission, channel_id FROM permission_grants WHERE guild_id=? ORDER BY permission, subject_type, subject_id", (ctx.guild.id,)) as cur:
            grants = await cur.fetchall()
        lines = []
        for grant in grants:
            target = ctx.guild.get_role(grant["subject_id"]) if grant["subject_type"] == "role" else ctx.guild.get_member(grant["subject_id"])
            target_text = target.mention if target else f"ID {grant['subject_id']}"
            channel_text = f" · <#{grant['channel_id']}>" if grant["channel_id"] else ""
            lines.append(f"{target_text} → **{grant['permission']}**{channel_text}")
        async with db.execute("SELECT enabled FROM public_command_settings WHERE guild_id=?", (ctx.guild.id,)) as cur:
            public_row = await cur.fetchone()
        public_text = "activées" if public_row and public_row["enabled"] else "désactivées"
        body = "\n".join(lines[:35]) or "Aucune permission individuelle ou limitée à un salon."
        await ctx.send(view=PermissionsPanel(ctx.guild, role_levels))
        await ctx.send(view=V2Panel("Permissions avancées", f"Commandes publiques : **{public_text}**\n\n{body}"))

    @commands.command(name="helpall")
    @permission_level(1)
    async def helpall(self, ctx: commands.Context):
        level = await get_member_level(ctx)
        await ctx.send(view=HelpPanel(ctx, make_permission_help_categories(self.bot, level, ctx.prefix), permission_mode=True))

    @commands.group(name="del", invoke_without_command=True)
    @commands.guild_only()
    async def del_group(self, ctx):
        await ctx.send(view=V2Panel("Utilisation", "Pour retirer une permission, utilise `+del perm <niveau_ou_commande> <rôle_ou_membre> [#salon]`. Tu peux indiquer le niveau ou le nom de la commande, puis le rôle ou le membre concerné."))

    @del_group.command(name="perm")
    @permission_level(9)
    async def del_permission(self, ctx, permission: str, target: discord.Role | discord.Member, channel: discord.TextChannel | None = None):
        permission = permission.lower().strip()
        kind = "role" if isinstance(target, discord.Role) else "member"
        channel_id = channel.id if channel else 0
        db = self.bot.db.connection
        cur = await db.execute("DELETE FROM permission_grants WHERE guild_id=? AND subject_type=? AND subject_id=? AND permission=? AND channel_id=?", (ctx.guild.id, kind, target.id, permission, channel_id))
        if kind == "role" and permission.isdigit() and not channel:
            await db.execute("DELETE FROM permission_role_bindings WHERE guild_id=? AND level=? AND role_id=?", (ctx.guild.id, int(permission), target.id))
            await db.execute("DELETE FROM permission_roles WHERE guild_id=? AND level=? AND role_id=?", (ctx.guild.id, int(permission), target.id))
        await db.commit()
        await ctx.send(view=V2Panel("Permission retirée" if cur.rowcount else "Aucune permission trouvée", f"L’accès **{permission}** a été retiré à {target.mention}." if cur.rowcount else "Je n’ai trouvé aucune permission personnalisée correspondant à cette cible."))
    @commands.command(name="delperm", aliases=["delpermission"])
    @permission_level(9)
    @commands.guild_only()
    async def delperm(self, ctx, permission: str, target: discord.Role | discord.Member, channel: discord.TextChannel | None = None):
        permission = permission.lower().strip()
        kind = "role" if isinstance(target, discord.Role) else "member"
        channel_id = channel.id if channel else 0
        db = self.bot.db.connection
        cur = await db.execute("DELETE FROM permission_grants WHERE guild_id=? AND subject_type=? AND subject_id=? AND permission=? AND channel_id=?", (ctx.guild.id, kind, target.id, permission, channel_id))
        if kind == "role" and permission.isdigit() and not channel:
            await db.execute("DELETE FROM permission_role_bindings WHERE guild_id=? AND level=? AND role_id=?", (ctx.guild.id, int(permission), target.id))
            await db.execute("DELETE FROM permission_roles WHERE guild_id=? AND level=? AND role_id=?", (ctx.guild.id, int(permission), target.id))
        await db.commit()
        await ctx.send(view=V2Panel("Permission retirée" if cur.rowcount else "Aucune permission trouvée", f"L’accès **{permission}** a été retiré à {target.mention}." if cur.rowcount else "Je n’ai trouvé aucune permission personnalisée correspondant à cette cible."))

    @commands.command(name="clearperms", aliases=["clearperm"])
    @permission_level(9)
    @commands.guild_only()
    async def clearperms(self, ctx):
        db = self.bot.db.connection
        for table in ("permission_grants", "permission_role_bindings", "permission_roles"):
            await db.execute(f"DELETE FROM {table} WHERE guild_id=?", (ctx.guild.id,))
        await db.commit()
        await ctx.send(view=V2Panel("Permissions effacées", "Toutes les permissions personnalisées ont été effacées sur ce serveur. Les accès du Buyer et des Owners restent inchangés."))

    @commands.command(name="public")
    @permission_level(3)
    @commands.guild_only()
    async def public(self, ctx, mode: str, channel: discord.TextChannel | None = None):
        mode = mode.lower()
        db = self.bot.db.connection
        if mode in ("on", "off") and channel is None:
            await db.execute("INSERT INTO public_command_settings(guild_id,enabled) VALUES(?,?) ON CONFLICT(guild_id) DO UPDATE SET enabled=excluded.enabled", (ctx.guild.id, int(mode == "on")))
            await db.commit()
            await ctx.send(view=V2Panel("Commandes publiques", "Les commandes publiques sont maintenant accessibles dans tous les salons du serveur, sous réserve des autres permissions configurées." if mode == "on" else "Les commandes publiques sont maintenant bloquées sur l’ensemble du serveur."))
            return
        if mode in ("allow", "deny", "reset") and channel is not None:
            if mode == "reset":
                await db.execute("DELETE FROM public_channel_overrides WHERE guild_id=? AND channel_id=?", (ctx.guild.id, channel.id))
            else:
                await db.execute("INSERT INTO public_channel_overrides(guild_id,channel_id,mode) VALUES(?,?,?) ON CONFLICT(guild_id,channel_id) DO UPDATE SET mode=excluded.mode", (ctx.guild.id, channel.id, mode))
            await db.commit()
            await ctx.send(view=V2Panel("Accès public modifié", f"Le réglage d’accès public de {channel.mention} a été mis à jour : " + {"allow":"commandes publiques autorisées","deny":"commandes publiques bloquées","reset":"hérite du réglage du serveur"}[mode] + "."))
            return
        await ctx.send(view=V2Panel("Utilisation", "Utilise `+public on` ou `+public off` pour régler tout le serveur. Pour un salon précis, utilise `+public allow #salon`, `+public deny #salon` ou `+public reset #salon`."))

    @commands.command(name="change")
    @commands.guild_only()
    async def change(self, ctx, command_name: str, permission: str | None = None):
        if not await self.bot.is_owner(ctx.author):
            await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au Buyer.")); return
        if command_name.lower() == "reset" and permission is None:
            db = self.bot.db.connection
            await db.execute("DELETE FROM permission_command_overrides")
            await db.commit()
            await ctx.send(view=V2Panel("Permissions réinitialisées", "Les niveaux d’accès de toutes les commandes ont été rétablis selon la configuration par défaut."))
            return
        if permission is None:
            await ctx.send(view=V2Panel("Utilisation", "Pour modifier l’accès à une commande, utilise `+change <commande> <niveau>`. Tu peux choisir un niveau de 1 à 9, `public`, `everyone`, `owner`, `buyer` ou `off`. Pour rétablir les réglages, utilise `+change reset`."))
            return
        command = self.bot.get_command(command_name.lower())
        if command is None:
            await ctx.send(view=V2Panel("Commande inconnue", f"Je ne trouve aucune commande appelée `{command_name}`. Vérifie son nom avec `+helpall`, puis réessaie.")); return
        permission = permission.lower()
        if permission not in {"public", "everyone", "owner", "buyer", "off"} and not (permission.isdigit() and 1 <= int(permission) <= 9):
            await ctx.send(view=V2Panel("Niveau invalide", "Indique un niveau entre 1 et 9, ou l’une des valeurs `public`, `everyone`, `owner`, `buyer` ou `off`.")); return
        db = self.bot.db.connection
        await db.execute("INSERT INTO permission_command_overrides(command_name,permission) VALUES(?,?) ON CONFLICT(command_name) DO UPDATE SET permission=excluded.permission", (command.qualified_name.lower(), permission))
        await db.commit()
        await ctx.send(view=V2Panel("Permission modifiée", f"La commande `{command.qualified_name}` demande maintenant le niveau d’accès **{permission}**."))

    @commands.command(name="changeall")
    async def changeall(self, ctx, old: str, new_level: str):
        if not await self.bot.is_owner(ctx.author):
            await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au Buyer.")); return
        if not old.isdigit() or not new_level.isdigit() or not (1 <= int(old) <= 9 and 1 <= int(new_level) <= 9):
            await ctx.send(view=V2Panel("Niveaux invalides", "Indique d’abord le niveau de départ, puis le niveau d’arrivée. Les deux valeurs doivent être comprises entre 1 et 9.")); return
        db = self.bot.db.connection
        names = set(name for names in PERMISSION_COMMANDS.values() for name in names)
        changed = 0
        for name in names:
            async with db.execute("SELECT permission FROM permission_command_overrides WHERE command_name=?", (name,)) as cur:
                row = await cur.fetchone()
            effective = row["permission"] if row else str(required_level(name))
            if effective == old:
                await db.execute("INSERT INTO permission_command_overrides(command_name,permission) VALUES(?,?) ON CONFLICT(command_name) DO UPDATE SET permission=excluded.permission", (name, new_level))
                changed += 1
        await db.commit()
        await ctx.send(view=V2Panel("Niveaux transférés", f"C’est fait : **{changed} commande(s)** ont été déplacées du niveau **{old}** vers le niveau **{new_level}**."))

    @commands.command(name="owner")
    async def owner(self, ctx: commands.Context, member: discord.User | None = None):
        if not await self.bot.is_owner(ctx.author):
            await ctx.send(view=V2Panel("Accès refusé", "Seul le Buyer peut gérer les Owners du bot."))
            return
        if member is None:
            owner_ids = await self.bot.db.list_trusted(0)
            body = "\n".join(f"• <@{user_id}> · `{user_id}`" for user_id in owner_ids) or "Aucun Owner secondaire n’est enregistré."
            await ctx.send(view=V2Panel("Owners du bot", body))
            return
        if await self.bot.db.is_trusted(0, member.id):
            await ctx.send(view=V2Panel("Déjà Owner", f"{member.mention} possède déjà le rang Owner. Aucun changement n’a été effectué."))
            return
        await self.bot.db.trust_user(0, member.id, ctx.author.id)
        await ctx.send(view=V2Panel("Owner ajouté", f"{member.mention} possède maintenant le rang Owner sur tous les serveurs du bot."))

    @commands.command(name="unowner")
    async def unowner(self, ctx: commands.Context, member: discord.User):
        if not await self.bot.is_owner(ctx.author):
            await ctx.send(view=V2Panel("Accès refusé", "Seul le Buyer peut gérer les Owners du bot."))
            return
        if not await self.bot.db.is_trusted(0, member.id):
            await ctx.send(view=V2Panel("Pas Owner", f"{member.mention} ne possède pas le rang Owner. Aucun changement n’a été effectué."))
            return
        await self.bot.db.untrust_user(0, member.id)
        await ctx.send(view=V2Panel("Owner retiré", f"Le rang Owner a été retiré à {member.mention}."))

    @commands.command(name="blbot")
    @commands.guild_only()
    async def blbot(self, ctx, action: str | None = None, member: discord.Member | None = None):
        if not await self.bot.is_owner(ctx.author) and await get_member_level(ctx) < 8:
            await ctx.send(view=V2Panel("Accès refusé", "Cette action demande le niveau de permission 8 ou le rang Owner. Vérifie ton accès avant de réessayer.")); return
        db = self.bot.db.connection
        if action is None:
            async with db.execute("SELECT user_id,reason FROM bot_blacklist WHERE guild_id=? ORDER BY created_at", (ctx.guild.id,)) as cur:
                rows = await cur.fetchall()
            body = "\n".join(f"<@{row['user_id']}> · {row['reason']}" for row in rows) or "Aucun membre bloqué."
            await ctx.send(view=V2Panel("Blacklist du bot", body)); return
        action = action.lower()
        if action == "clear":
            await db.execute("DELETE FROM bot_blacklist WHERE guild_id=?", (ctx.guild.id,)); await db.commit()
            await ctx.send(view=V2Panel("Blacklist vidée", "La blacklist du bot a été vidée. Tous les membres peuvent de nouveau accéder au bot, selon les permissions du serveur.")); return
        if member is None or action not in {"add", "del"}:
            await ctx.send(view=V2Panel("Utilisation", "Utilise `+blbot add @membre` pour bloquer un membre, `+blbot del @membre` pour lui rendre l’accès, ou `+blbot clear` pour vider toute la blacklist.")); return
        if action == "add":
            if await self.bot.db.is_trusted(ctx.guild.id, member.id) or await self.bot.is_owner(member):
                await ctx.send(view=V2Panel("Action refusée", "Les comptes Owner et Buyer sont protégés et ne peuvent pas être ajoutés à la blacklist du bot.")); return
            from types import SimpleNamespace
            target_ctx = SimpleNamespace(bot=self.bot, guild=ctx.guild, author=member, channel=ctx.channel)
            if await get_member_level(ctx) <= await get_member_level(target_ctx):
                await ctx.send(view=V2Panel("Action refusée", "Tu dois disposer d’un niveau d’accès supérieur à celui du membre ciblé pour modifier sa blacklist.")); return
            await self.bot.db.blacklist_user(ctx.guild.id, member.id, ctx.author.id, "Bloqué par blbot")
            message = f"{member.mention} ne peut plus utiliser les commandes du bot."
        else:
            found = await self.bot.db.unblacklist_user(ctx.guild.id, member.id)
            message = f"Accès restauré pour {member.mention}." if found else "Ce membre n’était pas bloqué."
        await ctx.send(view=V2Panel("Blacklist mise à jour", message))
    @commands.command(name="setperm")
    @permission_level(9)
    @commands.guild_only()
    async def setperm(self, ctx: commands.Context, first: str, second: str):
        # Accepte les deux syntaxes : setperm @role 8 et setperm 8 @role.
        if first.isdigit():
            level_text, role_text = first, second
        elif second.isdigit():
            role_text, level_text = first, second
        else:
            await ctx.send(view=V2Panel("Utilisation incorrecte", "Tu peux utiliser `+setperm @role 8` ou `+setperm 8 @role`. Indique le rôle et le niveau de permission à lui attribuer."))
            return

        try:
            level = int(level_text)
        except ValueError:
            await ctx.send(view=V2Panel("Niveau invalide", "Indique un niveau de permission sous forme de nombre entier, entre 1 et 9."))
            return
        if not 1 <= level <= 9:
            await ctx.send(view=V2Panel("Configuration impossible", "Le niveau demandé doit être compris entre 1 et 9. Choisis une valeur dans cette plage."))
            return

        try:
            role = await commands.RoleConverter().convert(ctx, role_text)
        except commands.BadArgument:
            await ctx.send(view=V2Panel("Rôle introuvable", f"Impossible de trouver le rôle `{discord.utils.escape_markdown(role_text)}`. Utilise sa mention, son ID ou son nom exact."))
            return

        await self.bot.db.set_role_level(ctx.guild.id, level, role.id)
        await ctx.send(view=V2Panel("Permission configurée", f"Le rôle {role.mention} est maintenant associé au niveau de permission **{level}**. Les autres rôles déjà affectés à ce niveau restent autorisés."))


async def setup(bot: commands.Bot):
    await bot.add_cog(Management(bot))
