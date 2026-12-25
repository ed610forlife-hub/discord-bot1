# Bot Discord — base de gestion inspirée de CrowBots

Bot Python modulaire utilisant `discord.py` 2.6+ et les Components V2.

## Modules présents

- **Gestion** : `&perms`, `&helpall`, `&setpermrole`, `&setprefix`.
- **Configuration** : informations serveur/membre/rôle/salon, verrouillage, slowmode, annonces, bienvenue.
- **Rôles** : ajout/retrait, création/suppression, couleur, liste.
- **Tickets** : configuration, ouverture et fermeture de tickets privés.
- **Sauvegarde** : export JSON et restauration non destructive des rôles/catégories/salons.
- **Communauté** : avatar, bannière, message de bienvenue.
- **Utilitaires** : ping, botinfo, invite, help, recherche membre, liste staff, membres vocaux, déplacement vocal.
- **Modération** : `&warn`, `&warnings`, `&sanctions`, `&clearwarnings`, `&kick`, `&ban`, `&unban`, `&tempmute`, `&unmute`, `&purge`, `&nick`.
- **Logs** : `&setmodlog [#salon]` pour configurer le salon des logs de modération.
- **Protection** : `&antispam on|off`, `&protect on|off|info` (anti-raid événementiel), alertes anti-nuke lors des suppressions de salons/rôles.
- **Trust** : `&trust add|remove|list` pour les auteurs considérés comme fiables lors des alertes anti-nuke.
- **Blacklist** : `&bl add|remove|list` pour bloquer l'usage des commandes du bot sur un serveur, sans bannir le membre.
- **Stockage** : SQLite pour permissions, paramètres de serveur et sanctions.
- **Interface** : panneaux Components V2 sombres, séparateurs et listes dans le style de la capture.

Aucun quiz, classement ou module musical n'est inclus.

## Installation

1. Python 3.10+ recommandé.
2. `pip install -r requirements.txt`
3. Copier `.env.example` vers `.env`.
4. Renseigner `DISCORD_TOKEN`, `BOT_OWNER_ID` et éventuellement `BOT_PREFIX`.
5. Dans le portail développeur Discord, activer **Server Members Intent** et **Message Content Intent**.
6. Inviter le bot avec les permissions nécessaires aux modules utilisés.
7. Lancer `python bot.py`.

## Commandes principales

- `&perms`
- `&helpall`
- `&setpermrole <niveau 1-9> <rôle>`
- `&warn <membre> [motif]`
- `&warnings <membre>`
- `&clearwarnings <membre>`
- `&kick <membre> [motif]`
- `&ban <membre> [motif]`
- `&unban <identifiant_utilisateur> [motif]`
- `&tempmute <membre> <minutes> [motif]`
- `&unmute <membre> [motif]`
- `&purge <1-100>`
- `&nick <membre> [nouveau_pseudo]`
- `&setmodlog [#salon]`
- `&antispam on|off`
- `&protect on|off|info`
- `&trust add|remove|list @membre`
- `&bl add|remove|list @membre`
- `&setwelcome #salon [message]` et `&removewelcome`
- `&setprefix <préfixe>` (actif immédiatement par serveur)
- `&ticketsetup <catégorie> [rôle-support]`, `&ticket`, `&ticketclose`
- `&backup` puis `&backuprestore <fichier.json>`
- `&lock`, `&unlock`, `&slowmode <secondes>`, `&announce #salon <message>`
- `&addrole`, `&removerole`, `&create`, `&deleterole`, `&rolecolor`, `&rolelist`, `&rolemembers`\n- `&membercount`, `&allbots`, `&adminlist`, `&staffcheck`, `&find`, `&vc`, `&voicemove`, `&servericon`, `&serverbanner`

## Permissions

Le propriétaire du serveur et l'identifiant configuré dans `BOT_OWNER_ID` ont le niveau 9. Les rôles des niveaux sont configurés avec `&setpermrole`.

Les niveaux attribués aux nouvelles commandes sont provisoires et doivent être validés avec la grille complète de permissions souhaitée. Le bot vérifie également les permissions Discord et les hiérarchies de rôles lorsque nécessaire.

## Sécurité et limites

- Ne partage jamais le token du bot.
- N'active que les intents nécessaires.
- Le module anti-spam est désactivé par défaut. Il applique un timeout d'une minute après détection d'un burst et nécessite la permission Discord `Moderate Members`.
- Les sanctions sont enregistrées dans SQLite. Une sauvegarde régulière du fichier `bot.db` est recommandée.
- Le bot ne promet pas une protection anti-raid complète : les protections avancées (anti-nuke, détection de raids, listes de confiance, sauvegardes de rôles/salons) seront ajoutées dans un module dédié avec des seuils configurables.

## Protection avancée — commandes ajoutées

- `&trust add @membre` / `&trust remove @membre` / `&trust list`
- `&bl add @membre [motif]` / `&bl remove @membre` / `&bl list`
- `&protect on` / `&protect off` / `&protect info`

L'anti-raid est désactivé par défaut. Lorsqu'il est activé, le seuil initial est de 8 arrivées en 20 secondes et les membres récents de la fenêtre reçoivent un timeout de 10 minutes. Le bot doit disposer de `Moderate Members` et avoir un rôle supérieur à celui des membres concernés.

L'anti-nuke de cette version envoie uniquement des alertes après suppression de salons ou de rôles par un membre non Trust. Il ne restaure pas automatiquement les éléments et ne sanctionne pas automatiquement l'auteur : cela évite les faux positifs et les dégâts causés par une mauvaise attribution d'audit log.

## Configuration Railway

- Définir `DISCORD_TOKEN` et `BOT_OWNER_ID` dans les variables du service.
- `BOT_PREFIX` est le préfixe de secours par défaut (`&`).
- Attacher un volume persistant si l'hébergeur le permet et conserver `bot.db`.
- Activer les intents `Server Members` et `Message Content` dans le portail développeur.
- Accorder uniquement les permissions Discord nécessaires. Le bot doit avoir un rôle placé au-dessus des rôles qu'il gère.

## Limites fonctionnelles connues

- L'anti-raid est une première protection heuristique, désactivée par défaut. Teste les seuils sur un serveur privé avant activation.
- L'anti-nuke envoie des alertes sur les suppressions de salons et rôles, sans restauration ni sanction automatique.
- La sauvegarde restaure les rôles et structures de salons absents. Elle ne restaure pas les messages, les membres, les webhooks ni les permissions spécifiques (overwrites) des salons.
- Les commandes de gestion de rôles sont soumises à la hiérarchie Discord.
- Le système de tickets crée des salons privés et les supprime à la fermeture. Il ne génère pas encore de transcript.
- Les composants V2 nécessitent une version récente de discord.py (2.6 ou supérieure).
- Le bot doit être testé sur un serveur de test avant toute utilisation en production.

### Commandes supplémentaires

- Modération : `&softban`, `&hackban`, `&deafen`, `&undeafen`, `&voicekick`, `&case`.
- Salons : `&settopic`, `&setchannelname`, `&createchannel`, `&createvoice`, `&createcategory`, `&deletechannel`.
- Rôles : `&rolehoist`, `&rolementionable`.

- Tickets : `&ticketadd`, `&ticketremove`, `&ticketrename`, `&ticketclaim`, `&tickettranscript`.
- Nettoyage : `&purgeuser`, `&purgebots`, `&purgecontains`, `&warncount`, `&unwarn`.
- Serveur : `&channelcount`, `&rolecount`, `&categoryinfo`, `&listchannels`, `&renamechannel`, `&clonechannel`, `&setnsfw`, `&memberage`, `&rolecheck`, `&roleposition`, `&channelposition`, `&categorylist`.
- Utilitaires : `&emojilist`, `&emojiinfo`, `&randommember`, `&memberid`, `&roleid`, `&channelid`, `&servercreated`, `&onlinecount`, `&botcount`, `&topmembers`.
- Communauté : `&poll`, `&suggest`.

- Divers : `&serverowner`, `&memberroles`, `&mypermissions`.

## Taille du projet

Le projet contient 100 commandes et sous-commandes déclarées dans les modules, organisées par permission et catégorie. Certaines commandes sont des sous-commandes de groupes (`trust`, `bl`, `protect`) et ne comptent pas comme des commandes indépendantes côté interface.

## Optimisations de consommation

- Pas de boucle de polling pour les systèmes de protection.
- Préfixe par serveur mis en cache après la première lecture.
- Activation anti-spam mise en cache par serveur ; lorsqu'elle est désactivée, le listener ne lance pas de requête SQLite à chaque message.
- Les tâches lourdes (export de sauvegarde, transcript, recherche) ne tournent qu'à la demande.

## Déploiement Railway

1. Dépose ce dossier dans un dépôt GitHub privé.
2. Dans Railway, crée un projet depuis ce dépôt.
3. Ajoute les variables `DISCORD_TOKEN`, `BOT_OWNER_ID` et `BOT_PREFIX`.
4. Pour conserver les données SQLite après un redéploiement, ajoute un volume Railway monté sur `/data` et définis `DATABASE_PATH=/data/bot.db`.
5. Le service doit être lancé comme worker, avec la commande `python bot.py` (le `Procfile` est fourni).
6. Active les intents privilégiés nécessaires dans le portail développeur Discord et vérifie les permissions du rôle du bot.

Le bot est un worker Discord : il n'a pas besoin d'un serveur web ni d'un ping HTTP artificiel.
