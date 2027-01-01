# Bot Discord — base de gestion inspirée de AngelBots

Bot Python modulaire utilisant discord.py 2.6+ et les Components V2.

## Modules présents

- **Gestion** : perms, helpall, setpermrole, setprefix.
- **Configuration** : informations serveur/membre/rôle/salon, verrouillage, slowmode, annonces, bienvenue.
- **Rôles** : ajout/retrait, création/suppression, couleur, liste.
- **Tickets** : configuration, ouverture et fermeture de tickets privés.
- **Sauvegarde** : export JSON et restauration non destructive des rôles/catégories/salons.
- **Communauté** : avatar, bannière, message de bienvenue.
- **Utilitaires** : ping, botinfo, invite, help, recherche membre, liste staff, membres vocaux, déplacement vocal.
- **Modération** : warn, warnings, sanctions, clearwarnings, kick, ban, unban, tempmute, unmute, clear, nick.
- **Logs, protection, Trust et blacklist** : configuration et commandes dédiées.
- **Stockage** : SQLite pour permissions, paramètres de serveur et sanctions.
- **Interface** : panneaux Components V2 sombres.

## Installation

1. Python 3.10+ recommandé.
2. Installer les dépendances avec pip install -r requirements.txt.
3. Copier .env.example vers .env.
4. Renseigner DISCORD_TOKEN et BOT_OWNER_ID.
5. Dans le portail développeur Discord, activer Server Members Intent et Message Content Intent.
6. Inviter le bot avec les permissions nécessaires aux modules utilisés.
7. Lancer python bot.py.

## Déploiement Railway

- Définir DISCORD_TOKEN et BOT_OWNER_ID dans les variables du service.
- Lancer le worker avec python bot.py.
- Attacher un volume persistant si l'hébergeur le permet et conserver bot.db.
- Activer les intents privilégiés nécessaires dans le portail développeur.
