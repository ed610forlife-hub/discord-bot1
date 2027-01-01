from __future__ import annotations
import asyncio, re
from collections import defaultdict
import discord
from discord.ext import commands
from core.permissions import permission_level
from core.ui import V2Panel

IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif")

class AutomaticChannels(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.sticky_tasks = {}

    async def cog_load(self):
        await self.bot.db.connection.executescript("""
        CREATE TABLE IF NOT EXISTS auto_reactions(guild_id INTEGER NOT NULL,channel_id INTEGER NOT NULL,emoji TEXT NOT NULL,PRIMARY KEY(guild_id,channel_id,emoji));
        CREATE TABLE IF NOT EXISTS auto_threads(guild_id INTEGER NOT NULL,channel_id INTEGER NOT NULL,PRIMARY KEY(guild_id,channel_id));
        CREATE TABLE IF NOT EXISTS auto_publish(guild_id INTEGER PRIMARY KEY,enabled INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS picture_only_channels(guild_id INTEGER NOT NULL,channel_id INTEGER NOT NULL,PRIMARY KEY(guild_id,channel_id));
        CREATE TABLE IF NOT EXISTS sticky_channels(guild_id INTEGER NOT NULL,channel_id INTEGER NOT NULL,message TEXT NOT NULL,message_id INTEGER,inactivity INTEGER NOT NULL DEFAULT 3,max_wait INTEGER NOT NULL DEFAULT 15,PRIMARY KEY(guild_id,channel_id));
        """)
        # Migrate older auto-reaction tables whose unique key did not include
        # channel_id. Without this, the same emoji in two channels can collide.
        async with self.bot.db.connection.execute("PRAGMA table_info(auto_reactions)") as cur:
            columns = await cur.fetchall()
        primary_key = [
            str(row["name"])
            for row in sorted(columns, key=lambda row: int(row["pk"]))
            if int(row["pk"]) > 0
        ]
        if primary_key != ["guild_id", "channel_id", "emoji"]:
            column_names = {str(row["name"]) for row in columns}
            if {"guild_id", "channel_id", "emoji"}.issubset(column_names):
                await self.bot.db.connection.executescript("""
                CREATE TABLE auto_reactions_new(
                    guild_id INTEGER NOT NULL,
                    channel_id INTEGER NOT NULL,
                    emoji TEXT NOT NULL,
                    PRIMARY KEY(guild_id,channel_id,emoji)
                );
                INSERT OR IGNORE INTO auto_reactions_new(guild_id,channel_id,emoji)
                    SELECT guild_id,channel_id,emoji FROM auto_reactions;
                DROP TABLE auto_reactions;
                ALTER TABLE auto_reactions_new RENAME TO auto_reactions;
                """)
        await self.bot.db.connection.commit()

    async def rows(self, sql, params=()):
        async with self.bot.db.connection.execute(sql, params) as cur:
            return await cur.fetchall()

    async def configured(self, table, guild_id, channel_id):
        return bool(await self.rows(f"SELECT 1 FROM {table} WHERE guild_id=? AND channel_id=?", (guild_id,channel_id)))

    @commands.group(name="autoreact", invoke_without_command=True)
    @commands.guild_only()
    @permission_level(8)
    async def autoreact(self, ctx):
        rows = await self.rows("SELECT channel_id,emoji FROM auto_reactions WHERE guild_id=? ORDER BY channel_id,rowid", (ctx.guild.id,))
        grouped = defaultdict(list)
        for r in rows: grouped[int(r["channel_id"])].append(str(r["emoji"]))
        body = "\n".join(f"<#{cid}> : {' '.join(es)}" for cid,es in grouped.items()) or "Aucune réaction configurée."
        await ctx.send(view=V2Panel("Réactions automatiques",body))

    @autoreact.command(name="add")
    @commands.guild_only()
    @permission_level(8)
    async def autoreact_add(self, ctx, channel: discord.TextChannel, *emojis: str):
        if not emojis:
            await ctx.send(view=V2Panel("Utilisation","Pour ajouter des réactions automatiques, utilise `+autoreact add #suggestions 👍 👎`. Remplace le salon et les emojis par ceux de ton choix.")); return
        existing = [str(r["emoji"]) for r in await self.rows("SELECT emoji FROM auto_reactions WHERE guild_id=? AND channel_id=? ORDER BY rowid", (ctx.guild.id,channel.id))]
        valid=[]
        for raw in emojis:
            try:
                em=discord.PartialEmoji.from_str(raw)
                if em.id and self.bot.get_emoji(em.id) is None: raise ValueError()
                valid.append(str(em))
            except Exception:
                await ctx.send(view=V2Panel("Emoji invalide",f"Je ne peux pas utiliser l’emoji `{raw}`. Vérifie qu’il existe et que le bot a accès au serveur qui l’héberge.")); return
        merged=list(dict.fromkeys(existing+valid))
        if len(merged)>5:
            await ctx.send(view=V2Panel("Limite atteinte","Tu peux configurer jusqu’à 5 réactions automatiques par salon. Retire-en une avant d’en ajouter une autre.")); return
        for em in valid:
            await self.bot.db.connection.execute("INSERT OR IGNORE INTO auto_reactions VALUES (?,?,?)",(ctx.guild.id,channel.id,em))
        await self.bot.db.connection.commit()
        await ctx.send(view=V2Panel("Réactions configurées",f"Les réactions {' '.join(merged)} seront ajoutées automatiquement aux nouveaux messages publiés dans {channel.mention}."))

    @autoreact.command(name="del")
    @commands.guild_only()
    @permission_level(8)
    async def autoreact_del(self,ctx,channel:discord.TextChannel,*,emoji:str):
        cur=await self.bot.db.connection.execute("DELETE FROM auto_reactions WHERE guild_id=? AND channel_id=? AND emoji=?",(ctx.guild.id,channel.id,emoji))
        await self.bot.db.connection.commit()
        await ctx.send(view=V2Panel("Réaction retirée" if cur.rowcount else "Introuvable",f"La réaction {emoji} ne sera plus ajoutée automatiquement dans {channel.mention}."))

    @commands.group(name="autothread",invoke_without_command=True)
    @commands.guild_only()
    @permission_level(8)
    async def autothread(self,ctx):
        rows=await self.rows("SELECT channel_id FROM auto_threads WHERE guild_id=?",(ctx.guild.id,))
        await ctx.send(view=V2Panel("Fils automatiques","\n".join(f"• <#{r['channel_id']}>" for r in rows) or "Aucun salon n’a encore été configuré pour cette fonctionnalité."))

    @autothread.command(name="add")
    @commands.guild_only()
    @permission_level(8)
    async def autothread_add(self,ctx,channel:discord.TextChannel=None):
        channel=channel or ctx.channel
        p=channel.permissions_for(ctx.guild.me)
        if not (p.create_public_threads and p.send_messages_in_threads and p.read_message_history):
            await ctx.send(view=V2Panel("Permissions manquantes","Pour créer les fils automatiquement, le bot doit pouvoir créer des fils publics, lire l’historique des messages et envoyer des messages dans les fils.")); return
        await self.bot.db.connection.execute("INSERT OR IGNORE INTO auto_threads VALUES (?,?)",(ctx.guild.id,channel.id))
        await self.bot.db.connection.commit()
        await ctx.send(view=V2Panel("Activé",f"C’est activé : chaque nouveau message publié dans {channel.mention} déclenchera automatiquement la création d’un fil."))

    @autothread.command(name="del")
    @commands.guild_only()
    @permission_level(8)
    async def autothread_del(self,ctx,channel:discord.TextChannel):
        await self.bot.db.connection.execute("DELETE FROM auto_threads WHERE guild_id=? AND channel_id=?",(ctx.guild.id,channel.id))
        await self.bot.db.connection.commit()
        await ctx.send(view=V2Panel("Désactivé",f"La création automatique de fils est désactivée dans {channel.mention}. Les nouveaux messages n’ouvriront plus de fil."))

    @commands.command(name="autopublish")
    @commands.guild_only()
    @permission_level(8)
    async def autopublish(self,ctx,state:str):
        if state.lower() not in ("on","off"):
            await ctx.send(view=V2Panel("Utilisation","Utilise `+autopublish on` pour publier automatiquement les annonces, ou `+autopublish off` pour désactiver cette option.")); return
        enabled=state.lower()=="on"
        await self.bot.db.connection.execute("INSERT INTO auto_publish(guild_id,enabled) VALUES (?,?) ON CONFLICT(guild_id) DO UPDATE SET enabled=excluded.enabled",(ctx.guild.id,int(enabled)))
        await self.bot.db.connection.commit()
        await ctx.send(view=V2Panel("Publication automatique","La publication automatique est activée dans les salons d’annonces." if enabled else "La fonctionnalité est désactivée. Aucun nouveau contenu ne sera traité automatiquement."))

    @commands.group(name="piconly",invoke_without_command=True)
    @commands.guild_only()
    @permission_level(8)
    async def piconly(self,ctx):
        rows=await self.rows("SELECT channel_id FROM picture_only_channels WHERE guild_id=?",(ctx.guild.id,))
        await ctx.send(view=V2Panel("Salons images uniquement","\n".join(f"• <#{r['channel_id']}>" for r in rows) or "Aucun salon n’a encore été configuré pour cette fonctionnalité."))

    @piconly.command(name="add")
    @commands.guild_only()
    @permission_level(8)
    async def piconly_add(self,ctx,channel:discord.TextChannel=None):
        channel=channel or ctx.channel
        await self.bot.db.connection.execute("INSERT OR IGNORE INTO picture_only_channels VALUES (?,?)",(ctx.guild.id,channel.id))
        await self.bot.db.connection.commit()
        await ctx.send(view=V2Panel("Activé",f"Le filtre est activé dans {channel.mention}. Tout message envoyé sans image sera automatiquement supprimé."))

    @piconly.command(name="del")
    @commands.guild_only()
    @permission_level(8)
    async def piconly_del(self,ctx,channel:discord.TextChannel):
        await self.bot.db.connection.execute("DELETE FROM picture_only_channels WHERE guild_id=? AND channel_id=?",(ctx.guild.id,channel.id))
        await self.bot.db.connection.commit()
        await ctx.send(view=V2Panel("Désactivé",f"Le filtre d’images est désactivé dans {channel.mention}. Les membres peuvent de nouveau envoyer tous les types de messages."))

    @commands.command(name="sticky")
    @commands.guild_only()
    @permission_level(8)
    async def sticky(self,ctx,action:str=None,channel:discord.TextChannel=None):
        target=channel or ctx.channel
        if action and action.lower() in ("del","remove","delete"):
            rows=await self.rows("SELECT message_id FROM sticky_channels WHERE guild_id=? AND channel_id=?",(ctx.guild.id,target.id))
            if rows and rows[0]["message_id"]:
                try: await (await target.fetch_message(int(rows[0]["message_id"]))).delete()
                except discord.HTTPException: pass
            await self.bot.db.connection.execute("DELETE FROM sticky_channels WHERE guild_id=? AND channel_id=?",(ctx.guild.id,target.id))
            await self.bot.db.connection.commit()
            await ctx.send(view=V2Panel("Sticky supprimé",f"Le sticky de {target.mention} a été retiré.")); return
        perms=target.permissions_for(ctx.guild.me)
        if not (perms.send_messages and perms.embed_links and perms.read_message_history and perms.manage_messages):
            await ctx.send(view=V2Panel("Permissions manquantes","Pour maintenir le message en bas du salon, le bot doit pouvoir envoyer des messages, intégrer des liens, lire l’historique et gérer les messages.")); return
        prompt=await ctx.send(view=V2Panel("Configurer le sticky",f"Réponds directement à ce message avec le texte que tu veux garder en bas de {target.mention}. Le bot le republiera automatiquement lorsque le salon sera actif."))
        def check(m): return m.author.id==ctx.author.id and m.channel.id==ctx.channel.id
        try: answer=await self.bot.wait_for("message",timeout=120,check=check)
        except asyncio.TimeoutError:
            await prompt.edit(view=V2Panel("Expiré","Je n’ai reçu aucun texte avant la fin du délai. Relance la commande et réponds au message de configuration sans attendre.")); return
        text=answer.content.strip()
        if not text or len(text)>1900:
            await prompt.edit(view=V2Panel("Message invalide","Le texte doit contenir entre 1 et 1 900 caractères. Modifie-le puis réponds de nouveau à la demande.")); return
        await self.bot.db.connection.execute("INSERT INTO sticky_channels(guild_id,channel_id,message,message_id) VALUES (?,?,?,NULL) ON CONFLICT(guild_id,channel_id) DO UPDATE SET message=excluded.message,message_id=NULL",(ctx.guild.id,target.id,text))
        await self.bot.db.connection.commit()
        try: await answer.delete()
        except discord.HTTPException: pass
        await self.post_sticky(target)
        await prompt.edit(view=V2Panel("Sticky enregistré",f"C’est enregistré. Le bot veillera à ce que ce message reste le dernier message visible dans {target.mention}."))

    async def post_sticky(self,channel):
        rows=await self.rows("SELECT message,message_id FROM sticky_channels WHERE guild_id=? AND channel_id=?",(channel.guild.id,channel.id))
        if not rows:return
        old_id=rows[0]["message_id"]
        if old_id:
            try: await (await channel.fetch_message(int(old_id))).delete()
            except discord.HTTPException: pass
        try: sent=await channel.send(str(rows[0]["message"]),allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException:return
        await self.bot.db.connection.execute("UPDATE sticky_channels SET message_id=? WHERE guild_id=? AND channel_id=?",(sent.id,channel.guild.id,channel.id))
        await self.bot.db.connection.commit()

    async def sticky_after_quiet(self,channel):
        try:
            await asyncio.sleep(3)
            await self.post_sticky(channel)
        except asyncio.CancelledError: pass

    async def has_picture(self,message):
        if any((a.content_type or "").startswith("image/") or a.filename.lower().endswith(IMAGE_EXTENSIONS) for a in message.attachments): return True
        if any((e.image and e.image.url) or (e.thumbnail and e.thumbnail.url) for e in message.embeds): return True
        urls=re.findall(r"https?://[^\s<>]+",message.content,re.I)
        return any(u.split("?",1)[0].lower().endswith(IMAGE_EXTENSIONS) for u in urls)

    @commands.Cog.listener()
    async def on_message(self,message):
        if message.guild is None or message.author.id==self.bot.user.id:return
        if not message.author.bot:
            rows=await self.rows("SELECT emoji FROM auto_reactions WHERE guild_id=? AND channel_id=?",(message.guild.id,message.channel.id))
            for r in rows:
                try: await message.add_reaction(str(r["emoji"]))
                except (discord.HTTPException,discord.Forbidden): pass
            if await self.configured("auto_threads",message.guild.id,message.channel.id) and not isinstance(message.channel,discord.Thread):
                try: await message.create_thread(name=message.author.display_name[:80])
                except (discord.HTTPException,discord.Forbidden):
                    await self.bot.db.connection.execute("DELETE FROM auto_threads WHERE guild_id=? AND channel_id=?",(message.guild.id,message.channel.id))
                    await self.bot.db.connection.commit()
            if await self.configured("picture_only_channels",message.guild.id,message.channel.id) and not await self.has_picture(message):
                if not (await self.bot.db.is_trusted(message.guild.id,message.author.id) or await self.bot.is_owner(message.author)):
                    try: await message.delete()
                    except (discord.HTTPException,discord.Forbidden): pass
            if await self.configured("sticky_channels",message.guild.id,message.channel.id):
                old=self.sticky_tasks.get(message.channel.id)
                if old and not old.done(): old.cancel()
                self.sticky_tasks[message.channel.id]=asyncio.create_task(self.sticky_after_quiet(message.channel))
        if message.channel.type==discord.ChannelType.news:
            rows=await self.rows("SELECT enabled FROM auto_publish WHERE guild_id=?",(message.guild.id,))
            if rows and rows[0]["enabled"]:
                try: await message.publish()
                except (discord.HTTPException,discord.Forbidden): pass

    @commands.Cog.listener()
    async def on_message_edit(self,before,after):
        if after.guild and after.channel.type==discord.ChannelType.news:
            rows=await self.rows("SELECT enabled FROM auto_publish WHERE guild_id=?",(after.guild.id,))
            if rows and rows[0]["enabled"]:
                try: await after.publish()
                except (discord.HTTPException,discord.Forbidden): pass

async def setup(bot):
    await bot.add_cog(AutomaticChannels(bot))
