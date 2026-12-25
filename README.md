# Bot Discord — base de gestion inspirée de CrowBots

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
- **IA conversationnelle** : répond uniquement lorsqu'un membre mentionne le bot ; mémoire des 10 derniers messages de la conversation, limite de 500 tokens par réponse et cooldown de 3 secondes par membre.
- **Logs, protection, Trust et blacklist** : configuration et commandes dédiées.
- **Stockage** : SQLite pour permissions, paramètres de serveur et sanctions.
- **Interface** : panneaux Components V2 sombres.

## Installation

1. Python 3.10+ recommandé.
2. Installer les dépendances avec pip install -r requirements.txt.
3. Copier .env.example vers .env.
4. Renseigner DISCORD_TOKEN, BOT_OWNER_ID, OPENAI_API_KEY et éventuellement OPENAI_MODEL.
5. Dans le portail développeur Discord, activer Server Members Intent et Message Content Intent.
6. Inviter le bot avec les permissions nécessaires aux modules utilisés.
7. Lancer python bot.py.

## IA

Mentionne le bot dans un salon pour obtenir une réponse, par exemple : @MonBot Bonjour, peux-tu m'aider ?

Le bot ne fait aucun appel à l'API IA pour les messages qui ne le mentionnent pas. Le modèle par défaut est gpt-4.1-mini, configurable avec OPENAI_MODEL. La limite est de 500 tokens par réponse. Le contexte conversationnel conserve les 10 derniers messages échangés avec l'IA par salon, en mémoire vive uniquement. Le cooldown est de 3 secondes par membre.

La clé OPENAI_API_KEY doit être ajoutée dans les variables d'environnement de l'hébergeur. Ne la publie jamais dans le dépôt GitHub.

## Déploiement Railway

- Définir DISCORD_TOKEN, BOT_OWNER_ID, OPENAI_API_KEY et OPENAI_MODEL dans les variables du service.
- Lancer le worker avec python bot.py.
- Attacher un volume persistant si l'hébergeur le permet et conserver bot.db.
- Activer les intents privilégiés nécessaires dans le portail développeur.
