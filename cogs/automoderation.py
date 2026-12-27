from __future__ import annotations
import re
import asyncio
from collections import defaultdict, deque
from datetime import timedelta
import discord
from discord.ext import commands
from core.permissions import permission_level
from core.ui import V2Panel

def seconds(value):
    m = re.fullmatch(r"(\d+)(s|m|h|d)", value.lower())
    if not m: raise ValueError("Durée attendue : 10s, 5m, 2h ou 1d.")
    return int(m.group(1)) * {"s":1,"m":60,"h":3600,"d":86400}[m.group(2)]

class Automoderation(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.spam = defaultdict(deque)

    async def get(self, guild, key, default):
        async with self.bot.db.connection.execute("SELECT value FROM automod_settings WHERE guild_id=? AND setting=?", (guild,key)) as c:
            row = await c.fetchone()
        return str(row["value"]) if row else str(default)

    async def put(self, guild, key, value):
        await self.bot.db.connection.execute("INSERT INTO automod_settings(guild_id,setting,value) VALUES(?,?,?) ON CONFLICT(guild_id,setting) DO UPDATE SET value=excluded.value",(guild,key,str(value)))
        await self.bot.db.connection.commit()

    async def exempt(self, member):
        if await self.bot.is_owner(member) or await self.bot.db.is_trusted(member.guild.id, member.id):
            return True
        from core.permissions import get_member_level
        class Ctx:
            guild=member.guild
            author=member
            bot=self.bot
        return await get_member_level(Ctx()) >= 1

    async def strike(self, member, kind):
        fresh = member.joined_at and (discord.utils.utcnow()-member.joined_at).total_seconds() < int(await self.get(member.guild.id,"established_after",3600))
        n = int(await self.get(member.guild.id,f"strike_{kind}_{'new' if fresh else 'old'}",2 if fresh else 1))
        await self.bot.db.connection.execute("INSERT INTO automod_strikes(guild_id,user_id,trigger,strikes) VALUES(?,?,?,?)",(member.guild.id,member.id,kind,n))
        await self.bot.db.connection.commit()
        async with self.bot.db.connection.execute("SELECT threshold,window_seconds,action,duration_seconds FROM automod_punishments WHERE guild_id=? ORDER BY window_seconds ASC",(member.guild.id,)) as c:
            rows=await c.fetchall()
        for row in rows:
            async with self.bot.db.connection.execute("SELECT COALESCE(SUM(strikes),0) total FROM automod_strikes WHERE guild_id=? AND user_id=? AND created_at>=datetime('now',?)",(member.guild.id,member.id,f"-{row['window_seconds']} seconds")) as c:
                total=int((await c.fetchone())["total"])
            if total < row["threshold"]: continue
            try:
                action=row["action"]; dur=int(row["duration_seconds"]); reason=f"Automod: {kind}"
                if action in ("mute","tempmute"): await member.timeout(discord.utils.utcnow()+timedelta(seconds=dur or 2419200),reason=reason)
                elif action=="kick": await member.kick(reason=reason)
                elif action in ("ban","tempban"):
                    await member.ban(reason=reason,delete_message_seconds=0)
                    if action == "tempban" and dur > 0:
                        async def unban_later(guild_id, user_id, delay):
                            await asyncio.sleep(delay)
                            guild = self.bot.get_guild(guild_id)
                            if guild is not None:
                                try:
                                    await guild.unban(discord.Object(id=user_id), reason="Fin du bannissement temporaire Automod")
                                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                                    pass
                        asyncio.create_task(unban_later(member.guild.id, member.id, dur))
            except (discord.Forbidden,discord.HTTPException): pass
            break

    async def channel_enabled(self, guild_id, channel_id, protection, enabled):
        async with self.bot.db.connection.execute("SELECT mode FROM automod_channel_overrides WHERE guild_id=? AND channel_id=? AND protection=?", (guild_id,channel_id,protection)) as cur:
            row=await cur.fetchone()
        return row["mode"] == "deny" if row else enabled

    async def inspect(self,msg):
        if not msg.guild or msg.author.bot or not isinstance(msg.author,discord.Member) or await self.exempt(msg.author): return
        gid=msg.guild.id; cid=msg.channel.id; content=msg.content
        violation=None
        if await self.channel_enabled(gid,cid,"spam",await self.get(gid,"antispam","off")=="on"):
            q=self.spam[(gid,msg.author.id)]; now=discord.utils.utcnow()
            win=int(await self.get(gid,"spam_window",5)); limit=int(await self.get(gid,"spam_limit",5))
            while q and (now-q[0].created_at).total_seconds()>win: q.popleft()
            q.append(msg)
            if len(q)>=limit:
                violation="spam"
                for m in list(q):
                    try: await m.delete()
                    except discord.HTTPException: pass
                q.clear()
        if violation is None and await self.channel_enabled(gid,cid,"link",await self.get(gid,"antilink","off")=="on"):
            inv=re.search(r"(discord\.gg/|discord(?:app)?\.com/invite/)[\w-]+",content,re.I)
            url=re.search(r"https?://\S+",content,re.I)
            if inv or (await self.get(gid,"link_mode","invite")=="all" and url): violation="link"
        if violation is None and await self.get(gid,"badwords","off")=="on":
            async with self.bot.db.connection.execute("SELECT word FROM automod_words WHERE guild_id=?",(gid,)) as c: words=[r["word"] for r in await c.fetchall()]
            if any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)",content,re.I) for w in words): violation="badword"
        if violation is None and await self.get(gid,"antimassmention","off")=="on" and len(msg.mentions)>=int(await self.get(gid,"massmention_limit",6)): violation="massmention"
        if violation:
            try: await msg.delete()
            except discord.HTTPException: pass
            await self.strike(msg.author,violation)

    @commands.Cog.listener()
    async def on_message(self,message): await self.inspect(message)

    @commands.Cog.listener()
    async def on_message_edit(self,before,after):
        if before.content!=after.content: await self.inspect(after)

    @commands.command(name="antispam")
    @permission_level(3)
    @commands.guild_only()
    async def antispam(self,ctx,setting):
        if setting in ("on","off"): await self.put(ctx.guild.id,"antispam",setting); msg=f"Anti-spam {setting}."
        elif "/" in setting:
            try:
                n,t=setting.split("/",1); n=int(n); win=seconds(t)
                if not 1<=n<=1000 or not 1<=win<=31536000: raise ValueError()
                await self.put(ctx.guild.id,"spam_limit",n); await self.put(ctx.guild.id,"spam_window",win); await self.put(ctx.guild.id,"antispam","on")
                msg=f"Seuil configuré : {n} messages en {win} secondes."
            except ValueError: msg="Format attendu : +antispam 6/10s."
        else: msg="Utilise on/off ou un seuil comme 6/10s."
        await ctx.send(view=V2Panel("Anti-spam",msg))

    @commands.command(name="antilink")
    @permission_level(3)
    @commands.guild_only()
    async def antilink(self,ctx,setting):
        if setting in ("on","off"): await self.put(ctx.guild.id,"antilink",setting); msg=f"Anti-liens {setting}."
        elif setting in ("all","invite"): await self.put(ctx.guild.id,"link_mode",setting); msg="Mode tous les liens." if setting=="all" else "Mode invitations Discord uniquement."
        else: msg="Utilise on/off, all ou invite."
        await ctx.send(view=V2Panel("Anti-liens",msg))

    @commands.command(name="badwords",aliases=["antibadword","antibadwords","badword"])
    @permission_level(3)
    @commands.guild_only()
    async def badwords(self,ctx,action,*,word=""):
        if action in ("on","off"): await self.put(ctx.guild.id,"badwords",action); msg=f"Filtre {action}."
        elif action=="add" and word:
            await self.bot.db.connection.execute("INSERT OR IGNORE INTO automod_words(guild_id,word) VALUES(?,?)",(ctx.guild.id,word.strip())); await self.bot.db.connection.commit(); msg="Mot ou expression ajouté."
        elif action=="del" and word:
            await self.bot.db.connection.execute("DELETE FROM automod_words WHERE guild_id=? AND word=?",(ctx.guild.id,word.strip())); await self.bot.db.connection.commit(); msg="Mot ou expression retiré."
        elif action=="list":
            async with self.bot.db.connection.execute("SELECT word FROM automod_words WHERE guild_id=? ORDER BY word",(ctx.guild.id,)) as c: rows=await c.fetchall()
            msg="\n".join("• "+r["word"] for r in rows) or "Liste vide."
        else: msg="Utilise on/off, add/del <mot>, ou list."
        await ctx.send(view=V2Panel("Mots interdits",msg))

    @commands.command(name="clearbadwords")
    @permission_level(3)
    @commands.guild_only()
    async def clearbadwords(self,ctx):
        await self.bot.db.connection.execute("DELETE FROM automod_words WHERE guild_id=?",(ctx.guild.id,)); await self.bot.db.connection.commit()
        await ctx.send(view=V2Panel("Mots interdits","Liste vidée."))

    @commands.command(name="antimassmention")
    @permission_level(3)
    @commands.guild_only()
    async def antimassmention(self,ctx,setting):
        if setting in ("on","off"): await self.put(ctx.guild.id,"antimassmention",setting); msg=f"Protection {setting}."
        else:
            try:
                n=int(setting)
                if not 1<=n<=1000: raise ValueError()
                await self.put(ctx.guild.id,"massmention_limit",n); await self.put(ctx.guild.id,"antimassmention","on"); msg=f"Limite fixée à {n} mentions."
            except ValueError: msg="Utilise on/off ou un nombre de 1 à 1000."
        await ctx.send(view=V2Panel("Anti-mentions de masse",msg))

    async def channel_mode(self,ctx,kind,mode,channel):
        target=channel or ctx.channel
        if mode not in ("allow","deny","reset"):
            await ctx.send(view=V2Panel("Utilisation","Choisis allow, deny ou reset.")); return
        if mode=="reset": await self.bot.db.connection.execute("DELETE FROM automod_channel_overrides WHERE guild_id=? AND channel_id=? AND protection=?",(ctx.guild.id,target.id,kind))
        else: await self.bot.db.connection.execute("INSERT INTO automod_channel_overrides(guild_id,channel_id,protection,mode) VALUES(?,?,?,?) ON CONFLICT(guild_id,channel_id,protection) DO UPDATE SET mode=excluded.mode",(ctx.guild.id,target.id,kind,mode))
        await self.bot.db.connection.commit()
        await ctx.send(view=V2Panel("Exception de salon",f"{kind} : {mode} dans {target.mention}."))

    @commands.command(name="spam")
    @permission_level(3)
    @commands.guild_only()
    async def spam(self,ctx,mode,channel:discord.TextChannel|None=None): await self.channel_mode(ctx,"spam",mode,channel)

    @commands.command(name="link")
    @permission_level(3)
    @commands.guild_only()
    async def link(self,ctx,mode,channel:discord.TextChannel|None=None): await self.channel_mode(ctx,"link",mode,channel)

    @commands.command(name="strikes",aliases=["strike"])
    @permission_level(3)
    @commands.guild_only()
    async def strikes(self,ctx,kind="",amount:int|None=None,member_type="old"):
        valid=("spam","link","badword","massmention")
        if not kind:
            lines=[]
            for k in valid:
                lines.append(f"{k}: établi {await self.get(ctx.guild.id,'strike_'+k+'_old',1)} · nouveau {await self.get(ctx.guild.id,'strike_'+k+'_new',2)}")
            await ctx.send(view=V2Panel("Strikes", "\n".join(lines))); return
        if kind not in valid or amount is None or not 0<=amount<=100: await ctx.send(view=V2Panel("Utilisation","Exemple : +strikes spam 2 new.")); return
        suffix="new" if member_type in ("new","recent") else "old"
        await self.put(ctx.guild.id,f"strike_{kind}_{suffix}",amount)
        await ctx.send(view=V2Panel("Strikes modifiés",f"{kind} donne {amount} strike(s)."))

    @commands.command(name="ancien")
    @permission_level(3)
    @commands.guild_only()
    async def ancien(self,ctx,duration):
        try: n=seconds(duration)
        except ValueError as e: await ctx.send(view=V2Panel("Durée invalide",str(e))); return
        await self.put(ctx.guild.id,"established_after",n)
        await ctx.send(view=V2Panel("Ancienneté",f"Seuil : {duration}."))

    @commands.group(name="punish",aliases=["punishment","punishments"],invoke_without_command=True)
    @permission_level(3)
    @commands.guild_only()
    async def punish(self,ctx):
        async with self.bot.db.connection.execute("SELECT threshold,window_seconds,action,duration_seconds FROM automod_punishments WHERE guild_id=? ORDER BY threshold",(ctx.guild.id,)) as c: rows=await c.fetchall()
        body="\n".join(f"{r['threshold']} strikes / {r['window_seconds']}s : {r['action']} ({r['duration_seconds']}s)" for r in rows) or "Aucune sanction automatique."
        await ctx.send(view=V2Panel("Sanctions automatiques",body))

    @punish.command(name="add")
    @permission_level(3)
    async def punish_add(self,ctx,threshold:int,window,action,duration="0s"):
        if not 1<=threshold<=1000 or action not in ("mute","tempmute","kick","ban","tempban"):
            await ctx.send(view=V2Panel("Paramètres invalides","Actions : mute, tempmute, kick, ban, tempban.")); return
        try: win=seconds(window); dur=seconds(duration) if action in ("tempmute","tempban") else 0
        except ValueError as e: await ctx.send(view=V2Panel("Durée invalide",str(e))); return
        async with self.bot.db.connection.execute("SELECT COUNT(*) n FROM automod_punishments WHERE guild_id=?",(ctx.guild.id,)) as c: count=int((await c.fetchone())["n"])
        if count>=5: await ctx.send(view=V2Panel("Limite atteinte","Maximum 5 sanctions.")); return
        await self.bot.db.connection.execute("INSERT INTO automod_punishments(guild_id,threshold,window_seconds,action,duration_seconds) VALUES(?,?,?,?,?)",(ctx.guild.id,threshold,win,action,dur)); await self.bot.db.connection.commit()
        await ctx.send(view=V2Panel("Sanction ajoutée",f"{threshold} strikes en {window} : {action}."))

    @punish.command(name="del")
    @permission_level(3)
    async def punish_del(self,ctx,number:int):
        async with self.bot.db.connection.execute("SELECT id FROM automod_punishments WHERE guild_id=? ORDER BY threshold",(ctx.guild.id,)) as c: rows=await c.fetchall()
        if not 1<=number<=len(rows): await ctx.send(view=V2Panel("Numéro invalide","Sanction introuvable.")); return
        await self.bot.db.connection.execute("DELETE FROM automod_punishments WHERE id=?",(rows[number-1]["id"],)); await self.bot.db.connection.commit()
        await ctx.send(view=V2Panel("Sanction supprimée",f"Sanction {number} supprimée."))

    @commands.command(name="punishmentsetup",aliases=["punishmentssetup"])
    @permission_level(3)
    @commands.guild_only()
    async def punishmentsetup(self,ctx):
        await self._preset_punishments(ctx)

    async def _preset_punishments(self,ctx):
        await self.bot.db.connection.execute("DELETE FROM automod_punishments WHERE guild_id=?",(ctx.guild.id,))
        for row in ((2,7200,"tempmute",1200),(2,600,"tempban",86400)):
            await self.bot.db.connection.execute("INSERT INTO automod_punishments(guild_id,threshold,window_seconds,action,duration_seconds) VALUES(?,?,?,?,?)",(ctx.guild.id,*row))
        await self.bot.db.connection.commit()
        await ctx.send(view=V2Panel("Sanctions configurées","2 strikes en 2h : mute 20 min ; 2 strikes en 10 min : ban 1 jour."))

    @punish.command(name="setup")
    @permission_level(3)
    async def punish_setup(self,ctx):
        await self._preset_punishments(ctx)

async def setup(bot):
    await bot.add_cog(Automoderation(bot))
