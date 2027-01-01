from __future__ import annotations

import json

import discord
from discord.ext import commands, tasks

from core.permissions import permission_level
from core.ui import V2Panel


class ProfileSettings(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.activities: dict[str, discord.ActivityType] = {
            "playto": discord.ActivityType.playing,
            "watch": discord.ActivityType.watching,
            "listen": discord.ActivityType.listening,
            "compet": discord.ActivityType.competing,
            "activity": discord.ActivityType.custom,
        }
        self._rotation_index = 0
        self.rotate_activity.start()

    async def cog_load(self):
        db = self.bot.db.connection
        await db.execute(
            "CREATE TABLE IF NOT EXISTS bot_global_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        async with db.execute(
            "SELECT value FROM bot_global_settings WHERE key='activity_type'"
        ) as cur:
            type_row = await cur.fetchone()
        async with db.execute(
            "SELECT value FROM bot_global_settings WHERE key='activity_rotation'"
        ) as cur:
            rotation_row = await cur.fetchone()

        if type_row and rotation_row:
            try:
                kind_name = type_row["value"]
                kind = self.activities.get(kind_name)
                items = json.loads(rotation_row["value"])
                if kind is not None and isinstance(items, list) and all(
                    isinstance(item, str) and 0 < len(item) <= 128 for item in items
                ):
                    # Retire the old server/user-count activity without affecting other activities.
                    items = [
                        item for item in items
                        if item.strip().casefold() != "u.help | 5 serveurs | 372 utilisateurs.".casefold()
                    ]
                    if items:
                        self.bot._crow_activity_type = kind
                        self.bot._crow_activity_rotation = items
                        await db.execute(
                            "UPDATE bot_global_settings SET value=? WHERE key='activity_rotation'",
                            (json.dumps(items, ensure_ascii=False),)
                        )
                    else:
                        self.bot._crow_activity_rotation = []
                        await self.bot.change_presence(activity=None)
                        await db.execute(
                            "DELETE FROM bot_global_settings WHERE key IN ('activity_type', 'activity_rotation')"
                        )
                    await db.commit()
            except (TypeError, ValueError):
                pass

    def cog_unload(self):
        self.rotate_activity.cancel()

    @tasks.loop(seconds=20)
    async def rotate_activity(self):
        items = getattr(self.bot, "_crow_activity_rotation", [])
        if not items:
            return
        kind = getattr(self.bot, "_crow_activity_type", discord.ActivityType.playing)
        text = items[self._rotation_index % len(items)]
        self._rotation_index += 1
        if kind == discord.ActivityType.playing:
            activity = discord.Game(name=text)
        elif kind == discord.ActivityType.custom:
            activity = discord.CustomActivity(name=text)
        else:
            activity = discord.Activity(type=kind, name=text)
        await self.bot.change_presence(activity=activity)

    @rotate_activity.before_loop
    async def before_rotate_activity(self):
        await self.bot.wait_until_ready()

    async def _profile_image(self, ctx: commands.Context) -> bytes | None:
        if ctx.message.attachments:
            return await ctx.message.attachments[0].read()
        if ctx.message.reference and isinstance(ctx.message.reference.resolved, discord.Message):
            msg = ctx.message.reference.resolved
            if msg.attachments:
                return await msg.attachments[0].read()
        return None

    @commands.group(name="profile", invoke_without_command=True)
    @permission_level(9)
    async def set_group(self, ctx: commands.Context):
        await ctx.send(view=V2Panel("Personnalisation", "Pour consulter le profil global, utilise `+set profil`. Pour changer le nom ou l’avatar, utilise `+set name <nom>` ou `+set pic`. Pour le profil sur ce serveur, utilise `+set server profil` ou `+set server name <nom>`."))

    @set_group.command(name="profil")
    @permission_level(9)
    async def profile_panel(self, ctx: commands.Context):
        user = self.bot.user
        await ctx.send(view=V2Panel("Profil du bot",
            f"**Nom :** {user.name}\n**Avatar :** [Ouvrir]({user.display_avatar.url})\n\n"
            "Discord autorise la modification du nom et de l'avatar du bot. "
            "Les champs bannière et bio ne sont pas modifiables par l'API des bots."))

    @set_group.command(name="name")
    @permission_level(9)
    async def set_name(self, ctx: commands.Context, *, name: str):
        if not 2 <= len(name) <= 32:
            await ctx.send(view=V2Panel("Nom invalide", "Le nom doit contenir entre 2 et 32 caractères. Raccourcis-le ou complète-le avant de réessayer."))
            return
        try:
            await self.bot.user.edit(username=name)
        except discord.HTTPException as e:
            await ctx.send(view=V2Panel("Modification refusée", f"Discord n’a pas accepté le changement de nom : {e}. Vérifie les limites de caractères et réessaie."))
            return
        await ctx.send(view=V2Panel("Nom modifié", f"C’est fait, le nom du bot est maintenant **{name}**."))

    @set_group.command(name="pic")
    @permission_level(9)
    async def set_picture(self, ctx: commands.Context, url: str | None = None):
        data = await self._profile_image(ctx)
        if data is None and url:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.get(url) as response:
                    if response.status != 200 or response.content_length and response.content_length > 8_000_000:
                        await ctx.send(view=V2Panel("Image invalide", "Je ne peux pas récupérer cette image. Vérifie que le lien est public et que le fichier respecte les limites de Discord."))
                        return
                    data = await response.read()
        if not data:
            await ctx.send(view=V2Panel("Image manquante", "Ajoute une image à ton message ou indique un lien direct vers le fichier image, puis relance la commande."))
            return
        try:
            await self.bot.user.edit(avatar=data)
        except discord.HTTPException as e:
            await ctx.send(view=V2Panel("Avatar non modifié", f"Discord n’a pas accepté cette image : {e}. Vérifie le format et la taille du fichier."))
            return
        await ctx.send(view=V2Panel("Avatar modifié", "C’est fait, le nouvel avatar du bot est maintenant enregistré."))

    @commands.group(name="setserver", aliases=["set_server"], invoke_without_command=True)
    @commands.guild_only()
    @permission_level(9)
    async def set_server(self, ctx: commands.Context):
        await ctx.send(view=V2Panel("Profil du serveur", "Pour changer le surnom du bot sur ce serveur, utilise `+setserver name <nom>`, puis remplace `<nom>` par le surnom souhaité."))

    @set_server.command(name="profil")
    @permission_level(9)
    async def server_profile(self, ctx: commands.Context):
        await ctx.send(view=V2Panel("Profil sur ce serveur",
            f"**Surnom :** {ctx.guild.me.display_name}\n**Avatar :** [Ouvrir]({ctx.guild.me.display_avatar.url})\n"
            "L'API Discord des bots ne permet pas de définir une bannière ou une bio distincte par serveur."))

    @set_server.command(name="name")
    @permission_level(9)
    async def server_name(self, ctx: commands.Context, *, name: str):
        try:
            await ctx.guild.me.edit(nick=name[:32], reason=f"Profil du bot modifié par {ctx.author}")
        except discord.HTTPException as e:
            await ctx.send(view=V2Panel("Surnom non modifié", f"Discord n’a pas accepté ce surnom : {e}. Vérifie les permissions du bot et réessaie."))
            return
        await ctx.send(view=V2Panel("Surnom modifié", f"Sur ce serveur, le bot apparaît maintenant sous le nom **{name[:32]}**."))

    @commands.command(name="playto")
    @permission_level(9)
    async def playto(self, ctx: commands.Context, *, text: str):
        await self._set_activity(ctx, discord.ActivityType.playing, text)

    @commands.command(name="watch")
    @permission_level(9)
    async def watch(self, ctx: commands.Context, *, text: str):
        await self._set_activity(ctx, discord.ActivityType.watching, text)

    @commands.command(name="listen")
    @permission_level(9)
    async def listen(self, ctx: commands.Context, *, text: str):
        await self._set_activity(ctx, discord.ActivityType.listening, text)

    @commands.command(name="compet")
    @permission_level(9)
    async def compet(self, ctx: commands.Context, *, text: str):
        await self._set_activity(ctx, discord.ActivityType.competing, text)

    @commands.command(name="activity")
    @permission_level(9)
    async def activity(self, ctx: commands.Context, *, text: str):
        await self._set_activity(ctx, discord.ActivityType.custom, text)

    async def _set_activity(self, ctx, kind, text):
        parts = [p.strip() for p in text.split(",,") if p.strip()]
        if not parts or any(len(p) > 128 for p in parts):
            await ctx.send(view=V2Panel("Activité invalide", "Chaque activité doit contenir entre 1 et 128 caractères. Corrige le texte avant de l’enregistrer."))
            return
        self.bot._crow_activity_type = kind
        self.bot._crow_activity_rotation = parts
        kind_name = next((name for name, activity_type in self.activities.items() if activity_type == kind), "playto")
        db = self.bot.db.connection
        await db.execute(
            "INSERT INTO bot_global_settings(key,value) VALUES('activity_type',?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (kind_name,),
        )
        await db.execute(
            "INSERT INTO bot_global_settings(key,value) VALUES('activity_rotation',?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (json.dumps(parts, ensure_ascii=False),),
        )
        await db.commit()
        self._rotation_index = 1
        activity = (discord.Game(name=parts[0]) if kind == discord.ActivityType.playing else discord.CustomActivity(name=parts[0]) if kind == discord.ActivityType.custom else discord.Activity(type=kind, name=parts[0]))
        await self.bot.change_presence(activity=activity)
        await ctx.send(view=V2Panel("Activité modifiée", f"L’activité du bot est maintenant définie sur **{parts[0]}**." + (f"\n{len(parts)} activités enregistrées." if len(parts) > 1 else "")))

    @commands.command(name="removeactivity", aliases=["remove_activity"])
    @permission_level(9)
    async def remove_activity(self, ctx: commands.Context):
        await self.bot.change_presence(activity=None)
        self.bot._crow_activity_rotation = []
        self.bot._crow_activity_type = discord.ActivityType.playing
        db = self.bot.db.connection
        await db.execute("DELETE FROM bot_global_settings WHERE key IN ('activity_type', 'activity_rotation')")
        await db.commit()
        await ctx.send(view=V2Panel("Activité supprimée", "L’activité personnalisée a été supprimée. Le bot n’affiche plus ce statut d’activité."))

    @commands.command(name="online")
    @permission_level(9)
    async def online(self, ctx): await self._status(ctx, discord.Status.online)

    @commands.command(name="idle")
    @permission_level(9)
    async def idle(self, ctx): await self._status(ctx, discord.Status.idle)

    @commands.command(name="dnd")
    @permission_level(9)
    async def dnd(self, ctx): await self._status(ctx, discord.Status.dnd)

    @commands.command(name="invisible")
    @permission_level(9)
    async def invisible(self, ctx): await self._status(ctx, discord.Status.invisible)

    async def _status(self, ctx, status):
        await self.bot.change_presence(status=status)
        await ctx.send(view=V2Panel("Statut modifié", f"Le statut Discord du bot est maintenant **{status.name}**."))

    @commands.command(name="settings")
    @commands.guild_only()
    @permission_level(1)
    async def settings(self, ctx):
        cfg = await self.bot.db.get_settings(ctx.guild.id)
        logs = await self.bot.db.get_log_channels(ctx.guild.id)
        protection = await self.bot.db.get_protection_settings(ctx.guild.id)
        welcome = await self.bot.db.get_welcome(ctx.guild.id)
        auto = await self.bot.db.get_automod_settings(ctx.guild.id) if hasattr(self.bot.db, "get_automod_settings") else {}
        log_text = ", ".join(f"{k}: <#{v}>" for k, v in logs.items()) or "Aucun"
        body = (f"**Préfixe :** `{cfg.get('prefix', '&')}`\n"
                f"**Journalisation :** {log_text}\n"
                f"**Anti-raid :** {'Activé' if protection['anti_raid_enabled'] else 'Désactivé'} "
                f"({protection['raid_limit']} arrivées / {protection['raid_window']} s)\n"
                f"**Bienvenue :** {'Configuré' if welcome else 'Non configuré'}\n"
                f"**Anti-spam :** {'Activé' if cfg.get('anti_spam_enabled') else 'Désactivé'}\n"
                f"**Automodération :** {len(auto)} réglage(s) enregistré(s)")
        await ctx.send(view=V2Panel(f"Réglages de {ctx.guild.name}", body))


async def setup(bot: commands.Bot):
    await bot.add_cog(ProfileSettings(bot))
