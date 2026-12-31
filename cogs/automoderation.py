from __future__ import annotations
import re
import unicodedata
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


class PunishAddModal(discord.ui.Modal, title="Ajouter une sanction automatique"):
    threshold = discord.ui.TextInput(label="Nombre de strikes", placeholder="Ex. 3", max_length=4)
    window = discord.ui.TextInput(label="Fenêtre de temps", placeholder="Ex. 1h", max_length=16)
    action = discord.ui.TextInput(label="Action", placeholder="mute, tempmute, kick, ban ou tempban", max_length=16)
    duration = discord.ui.TextInput(label="Durée (tempban/tempmute)", placeholder="Ex. 10m, sinon 0s", default="0s", max_length=16)

    def __init__(self, panel):
        super().__init__()
        self.panel = panel

    async def on_submit(self, interaction: discord.Interaction):
        try:
            threshold = int(self.threshold.value)
            if not 1 <= threshold <= 1000:
                raise ValueError("Le nombre de strikes doit être compris entre 1 et 1000.")
            action = self.action.value.strip().lower()
            if action not in ("mute", "tempmute", "kick", "ban", "tempban"):
                raise ValueError("Action invalide. Choisis mute, tempmute, kick, ban ou tempban.")
            win = seconds(self.window.value.strip())
            dur = seconds(self.duration.value.strip()) if action in ("tempmute", "tempban") else 0
            if win < 1 or dur < 0:
                raise ValueError("Durée invalide.")
            async with self.panel.cog.bot.db.connection.execute(
                "SELECT COUNT(*) n FROM automod_punishments WHERE guild_id=?", (self.panel.ctx.guild.id,)
            ) as cur:
                count = int((await cur.fetchone())["n"])
            if count >= 5:
                raise ValueError("Maximum 5 règles de sanction. Supprime-en une avant d'en ajouter.")
            await self.panel.cog.bot.db.connection.execute(
                "INSERT INTO automod_punishments(guild_id,threshold,window_seconds,action,duration_seconds) VALUES(?,?,?,?,?)",
                (self.panel.ctx.guild.id, threshold, win, action, dur),
            )
            await self.panel.cog.bot.db.connection.commit()
        except (ValueError, TypeError) as exc:
            await interaction.response.send_message(f"Impossible d'ajouter la règle : {exc}", ephemeral=True)
            return
        await interaction.response.send_message("Règle de sanction ajoutée.", ephemeral=True)
        await self.panel.refresh()
        await self.panel.message.edit(view=self.panel)


class PunishDeleteSelect(discord.ui.Select):
    def __init__(self, panel, rows):
        self.panel = panel
        options = [
            discord.SelectOption(
                label=f"{i}. {row['threshold']} strikes / {row['window_seconds']}s",
                description=f"{row['action']} · {row['duration_seconds']}s",
                value=str(row["id"]),
            )
            for i, row in enumerate(rows, 1)
        ]
        super().__init__(placeholder="Sélectionner une règle à supprimer", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        if interaction.user.id != self.panel.ctx.author.id:
            await interaction.response.send_message("Ce panneau appartient à la personne qui l'a ouvert.", ephemeral=True)
            return
        await self.panel.cog.bot.db.connection.execute(
            "DELETE FROM automod_punishments WHERE guild_id=? AND id=?",
            (self.panel.ctx.guild.id, int(self.values[0])),
        )
        await self.panel.cog.bot.db.connection.commit()
        await interaction.response.defer()
        await self.panel.refresh()
        await self.panel.message.edit(view=self.panel)


class PunishPanel(discord.ui.LayoutView):
    def __init__(self, ctx, cog):
        super().__init__(timeout=300)
        self.ctx = ctx
        self.cog = cog
        self.message = None

    async def interaction_check(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Ce panneau appartient à la personne qui l'a ouvert.", ephemeral=True)
            return False
        return True

    async def refresh(self):
        async with self.cog.bot.db.connection.execute(
            "SELECT id, threshold, window_seconds, action, duration_seconds FROM automod_punishments WHERE guild_id=? ORDER BY threshold, window_seconds",
            (self.ctx.guild.id,),
        ) as cur:
            rows = await cur.fetchall()
        lines = []
        for i, row in enumerate(rows, 1):
            duration = f" · durée {row['duration_seconds']}s" if row["duration_seconds"] else ""
            lines.append(f"**{i}.** {row['threshold']} strike(s) en {row['window_seconds']}s → **{row['action']}**{duration}")
        body = "\n".join(lines) if lines else "Aucune règle de sanction automatique n’est enregistrée. Utilise le bouton Ajouter une règle ou choisis un préréglage pour commencer."
        container = discord.ui.Container()
        container.add_item(discord.ui.TextDisplay("**Règles de sanctions automatiques du serveur**"))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(body))
        container.add_item(discord.ui.Separator())
        row = discord.ui.ActionRow()
        add = discord.ui.Button(label="Ajouter une règle", style=discord.ButtonStyle.secondary)
        preset = discord.ui.Button(label="Préréglages", style=discord.ButtonStyle.secondary)
        add.callback = self._add
        preset.callback = self._preset
        row.add_item(add)
        row.add_item(preset)
        container.add_item(row)
        if rows:
            container.add_item(discord.ui.ActionRow(PunishDeleteSelect(self, rows)))
        self.clear_items()
        self.add_item(container)

    async def _add(self, interaction: discord.Interaction):
        await interaction.response.send_modal(PunishAddModal(self))

    async def _preset(self, interaction: discord.Interaction):
        confirm = PunishPresetConfirm(self)
        await interaction.response.send_message(
            "Remplacer toutes les règles actuelles par les deux préréglages ?",
            view=confirm,
            ephemeral=True,
        )


class PunishPresetConfirm(discord.ui.View):
    def __init__(self, panel):
        super().__init__(timeout=60)
        self.panel = panel

    @discord.ui.button(label="Confirmer", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.panel.cog._preset_punishments(self.panel.ctx)
        await interaction.response.edit_message(content="Préréglages appliqués.", view=None)
        await self.panel.refresh()
        await self.panel.message.edit(view=self.panel)

    @discord.ui.button(label="Annuler", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="Action annulée.", view=None)

NSFW_DOMAINS = re.compile(r"(?:pornhub|xvideos|xnxx|redtube|youporn|xhamster|onlyfans|rule34|e621|nhentai|hentai)\.(?:com|net|org|xxx|to)", re.I)

class NsfwActionSelect(discord.ui.Select):
    def __init__(self, panel, current):
        self.panel = panel
        opts = [discord.SelectOption(label="Supprimer uniquement", value="delete", default=current=="delete"), discord.SelectOption(label="Supprimer + avertir", value="warn", default=current=="warn"), discord.SelectOption(label="Supprimer + mute 10 min", value="mute", default=current=="mute")]
        super().__init__(placeholder="Choisir la sanction", min_values=1, max_values=1, options=opts)
    async def callback(self, interaction):
        await self.panel.cog.put(self.panel.ctx.guild.id, "antinsfw_action", self.values[0])
        await interaction.response.defer()
        await self.panel.refresh()
        await self.panel.message.edit(view=self.panel)

class NsfwPanel(discord.ui.LayoutView):
    def __init__(self, ctx, cog):
        super().__init__(timeout=300)
        self.ctx, self.cog, self.message = ctx, cog, None
    async def interaction_check(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Ce panneau appartient à la personne qui l'a ouvert.", ephemeral=True)
            return False
        return True
    async def refresh(self):
        gid = self.ctx.guild.id
        links = await self.cog.get(gid, "antinsfw_links", "on") == "on"
        media = await self.cog.get(gid, "antinsfw_media", "off") == "on"
        action = await self.cog.get(gid, "antinsfw_action", "delete")
        labels = {"delete":"Suppression seule", "warn":"Suppression + avertissement", "mute":"Suppression + mute 10 min"}
        body = f"Liens explicites : **{'Bloqués' if links else 'Autorisés'}**\nImages et vidéos : **{'Bloquées' if media else 'Autorisées'}**\nAction appliquée : **{labels.get(action, 'Suppression seule')}**\n\nÀ noter : lorsque le filtre des médias est activé, il bloque toutes les images et vidéos, pas uniquement les contenus explicites."
        box = discord.ui.Container()
        box.add_item(discord.ui.TextDisplay("**Réglages du filtre de contenus explicites**"))
        box.add_item(discord.ui.Separator())
        box.add_item(discord.ui.TextDisplay(body))
        row = discord.ui.ActionRow()
        b1 = discord.ui.Button(label="Liens : ON/OFF", style=discord.ButtonStyle.secondary)
        b2 = discord.ui.Button(label="Médias : ON/OFF", style=discord.ButtonStyle.secondary)
        b1.callback = self.toggle_links
        b2.callback = self.toggle_media
        row.add_item(b1); row.add_item(b2); box.add_item(row)
        box.add_item(discord.ui.ActionRow(NsfwActionSelect(self, action)))
        self.clear_items(); self.add_item(box)
    async def toggle_links(self, interaction):
        key = "antinsfw_links"; old = await self.cog.get(self.ctx.guild.id, key, "on")
        await self.cog.put(self.ctx.guild.id, key, "off" if old == "on" else "on")
        await interaction.response.defer(); await self.refresh(); await self.message.edit(view=self)
    async def toggle_media(self, interaction):
        key = "antinsfw_media"; old = await self.cog.get(self.ctx.guild.id, key, "off")
        await self.cog.put(self.ctx.guild.id, key, "off" if old == "on" else "on")
        await interaction.response.defer(); await self.refresh(); await self.message.edit(view=self)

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
        if await self.get(gid,"antinsfw_links","on")=="on" and NSFW_DOMAINS.search(content):
            violation="nsfw"
        if violation is None and await self.get(gid,"antinsfw_media","off")=="on":
            for attachment in msg.attachments:
                ctype=(attachment.content_type or "").lower()
                filename=attachment.filename.lower()
                if ctype.startswith(("image/","video/")) or filename.endswith((".png",".jpg",".jpeg",".gif",".webp",".mp4",".mov",".webm")):
                    violation="nsfw_media"
                    break
        if violation is None and await self.channel_enabled(gid,cid,"spam",await self.get(gid,"antispam","off")=="on"):
            q=self.spam[(gid,msg.author.id)]; now=discord.utils.utcnow()
            win=int(await self.get(gid,"spam_window",5)); limit=int(await self.get(gid,"spam_limit",5))
            while q and (now-q[0].created_at).total_seconds()>win: q.popleft()
            q.append(msg)
            if len(q)>=limit:
                violation="spam"
                filtered_ids = getattr(self.bot, "_snipe_filtered_ids", None)
                if filtered_ids is None:
                    filtered_ids = set()
                    self.bot._snipe_filtered_ids = filtered_ids
                for m in list(q):
                    filtered_ids.add(m.id)
                    try: await m.delete()
                    except discord.HTTPException: pass
                q.clear()
        if violation is None and await self.channel_enabled(gid,cid,"link",await self.get(gid,"antilink","off")=="on"):
            inv=re.search(r"(discord\.gg/|discord(?:app)?\.com/invite/)[\w-]+",content,re.I)
            url=re.search(r"https?://\S+",content,re.I)
            if inv or (await self.get(gid,"link_mode","invite")=="all" and url): violation="link"
        if violation is None and await self.get(gid,"badwords","off")=="on":
            async with self.bot.db.connection.execute(
                "SELECT word FROM automod_words WHERE guild_id=?", (gid,)
            ) as cur:
                words = [str(row["word"]).strip() for row in await cur.fetchall() if str(row["word"]).strip()]

            # Normalize Unicode so case, composed accents and emoji variation selectors
            # do not make an otherwise identical forbidden entry invisible.
            def normalize_filter_text(value: str) -> str:
                value = unicodedata.normalize("NFKC", value).casefold()
                return value.replace("\\ufe0e", "").replace("\\ufe0f", "")

            normalized_content = normalize_filter_text(content)
            for forbidden in words:
                needle = normalize_filter_text(forbidden)
                if not needle:
                    continue
                # Emoji/symbol-only entries are literal substrings. Words and phrases
                # use whole-word matching, allowing line breaks or repeated spaces.
                if not re.search(r"[\\w]", needle, re.UNICODE):
                    matched = needle in normalized_content
                else:
                    phrase_pattern = r"\\s+".join(re.escape(part) for part in needle.split())
                    matched = re.search(
                        rf"(?<!\\w){phrase_pattern}(?!\\w)",
                        normalized_content,
                        re.UNICODE,
                    ) is not None
                if matched:
                    violation = "badword"
                    break
        if violation is None and await self.get(gid,"antimassmention","off")=="on" and len(msg.mentions)>=int(await self.get(gid,"massmention_limit",6)): violation="massmention"
        if violation:
            filtered_ids = getattr(self.bot, "_snipe_filtered_ids", None)
            if filtered_ids is None:
                filtered_ids = set()
                self.bot._snipe_filtered_ids = filtered_ids
            filtered_ids.add(msg.id)
            try: await msg.delete()
            except discord.HTTPException: pass
            if violation in ("nsfw", "nsfw_media"):
                action = await self.get(gid, "antinsfw_action", "delete")
                if action == "warn":
                    try: await msg.channel.send(f"{msg.author.mention}, contenu interdit supprimé.", delete_after=6, allowed_mentions=discord.AllowedMentions.none())
                    except discord.HTTPException: pass
                elif action == "mute":
                    try: await msg.author.timeout(discord.utils.utcnow()+timedelta(minutes=10), reason="Anti-NSFW")
                    except (discord.Forbidden, discord.HTTPException): pass
            else:
                await self.strike(msg.author,violation)

    @commands.Cog.listener()
    async def on_message(self,message): await self.inspect(message)

    @commands.Cog.listener()
    async def on_message_edit(self,before,after):
        if before.content!=after.content: await self.inspect(after)

    @commands.command(name="antinsfw", aliases=["nsfw"])
    @permission_level(3)
    @commands.guild_only()
    async def antinsfw(self, ctx):
        panel = NsfwPanel(ctx, self)
        await panel.refresh()
        panel.message = await ctx.send(view=panel)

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
        await ctx.send(view=V2Panel("Mots interdits","La liste des mots interdits est maintenant vide. Tu peux ajouter de nouveaux mots à tout moment."))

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
            await ctx.send(view=V2Panel("Utilisation","Choisis `allow` pour autoriser le salon, `deny` pour appliquer le blocage ou `reset` pour revenir au réglage général du serveur.")); return
        if mode=="reset": await self.bot.db.connection.execute("DELETE FROM automod_channel_overrides WHERE guild_id=? AND channel_id=? AND protection=?",(ctx.guild.id,target.id,kind))
        else: await self.bot.db.connection.execute("INSERT INTO automod_channel_overrides(guild_id,channel_id,protection,mode) VALUES(?,?,?,?) ON CONFLICT(guild_id,channel_id,protection) DO UPDATE SET mode=excluded.mode",(ctx.guild.id,target.id,kind,mode))
        await self.bot.db.connection.commit()
        await ctx.send(view=V2Panel("Exception de salon",f"L’exception **{kind}** est maintenant réglée sur **{mode}** dans {target.mention}."))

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
        if kind not in valid or amount is None or not 0<=amount<=100: await ctx.send(view=V2Panel("Utilisation","Exemple : `+strikes spam 2 new` attribue 2 strikes à un nouveau cas de spam. Remplace les valeurs selon la règle à modifier.")); return
        suffix="new" if member_type in ("new","recent") else "old"
        await self.put(ctx.guild.id,f"strike_{kind}_{suffix}",amount)
        await ctx.send(view=V2Panel("Strikes modifiés",f"La règle **{kind}** attribuera maintenant **{amount} strike(s)** à chaque infraction détectée."))

    @commands.command(name="ancien")
    @permission_level(3)
    @commands.guild_only()
    async def ancien(self,ctx,duration):
        try: n=seconds(duration)
        except ValueError as e: await ctx.send(view=V2Panel("Durée invalide",str(e))); return
        await self.put(ctx.guild.id,"established_after",n)
        await ctx.send(view=V2Panel("Ancienneté",f"Les comptes doivent maintenant avoir au moins **{duration}** d’ancienneté pour éviter le filtre des nouveaux comptes."))


    @commands.group(name="punish", aliases=["punishment", "punishments"], invoke_without_command=True)
    @permission_level(3)
    @commands.guild_only()
    async def punish(self, ctx):
        view = PunishPanel(ctx, self)
        await view.refresh()
        view.message = await ctx.send(view=view)

    @punish.command(name="add")
    @permission_level(3)
    async def punish_add(self, ctx, threshold: int, window, action, duration="0s"):
        await self._add_punishment(ctx, threshold, window, action, duration)

    async def _add_punishment(self, ctx, threshold, window, action, duration):
        if not 1 <= threshold <= 1000 or action not in ("mute", "tempmute", "kick", "ban", "tempban"):
            await ctx.send(view=V2Panel("Paramètres invalides", "Choisis une action parmi `mute`, `tempmute`, `kick`, `ban` ou `tempban`. Une durée est nécessaire pour les sanctions temporaires."))
            return False
        try:
            win = seconds(window)
            dur = seconds(duration) if action in ("tempmute", "tempban") else 0
        except ValueError as exc:
            await ctx.send(view=V2Panel("Durée invalide", str(exc)))
            return False
        async with self.bot.db.connection.execute("SELECT COUNT(*) n FROM automod_punishments WHERE guild_id=?", (ctx.guild.id,)) as cur:
            count = int((await cur.fetchone())["n"])
        if count >= 5:
            await ctx.send(view=V2Panel("Limite atteinte", "Tu as atteint la limite de 5 règles de sanction. Supprime une règle existante avant d’en ajouter une nouvelle."))
            return False
        await self.bot.db.connection.execute(
            "INSERT INTO automod_punishments(guild_id,threshold,window_seconds,action,duration_seconds) VALUES(?,?,?,?,?)",
            (ctx.guild.id, threshold, win, action, dur),
        )
        await self.bot.db.connection.commit()
        return True

    @punish.command(name="del")
    @permission_level(3)
    async def punish_del(self, ctx, number: int):
        async with self.bot.db.connection.execute("SELECT id FROM automod_punishments WHERE guild_id=? ORDER BY threshold", (ctx.guild.id,)) as cur:
            rows = await cur.fetchall()
        if not 1 <= number <= len(rows):
            await ctx.send(view=V2Panel("Numéro invalide", "Je ne trouve pas cette règle de sanction. Vérifie son numéro dans la liste des règles configurées."))
            return
        await self.bot.db.connection.execute("DELETE FROM automod_punishments WHERE id=?", (rows[number - 1]["id"],))
        await self.bot.db.connection.commit()
        await ctx.send(view=V2Panel("Sanction supprimée", f"La règle de sanction numéro **{number}** a été supprimée. Elle ne sera plus appliquée automatiquement."))

    @commands.command(name="punishmentsetup", aliases=["punishmentssetup"])
    @permission_level(3)
    @commands.guild_only()
    async def punishmentsetup(self, ctx):
        await self._preset_punishments(ctx)
        await ctx.send(view=V2Panel("Sanctions configurées", "Les règles prédéfinies sont en place : 2 strikes en 2 heures entraînent un mute de 20 minutes, et 2 strikes en 10 minutes entraînent un bannissement d’un jour."))

    async def _preset_punishments(self, ctx):
        await self.bot.db.connection.execute("DELETE FROM automod_punishments WHERE guild_id=?", (ctx.guild.id,))
        for row in ((2, 7200, "tempmute", 1200), (2, 600, "tempban", 86400)):
            await self.bot.db.connection.execute(
                "INSERT INTO automod_punishments(guild_id,threshold,window_seconds,action,duration_seconds) VALUES(?,?,?,?,?)",
                (ctx.guild.id, *row),
            )
        await self.bot.db.connection.commit()

    @punish.command(name="setup")
    @permission_level(3)
    async def punish_setup(self, ctx):
        await self._preset_punishments(ctx)
        await ctx.send(view=V2Panel("Sanctions configurées", "Les règles prédéfinies sont en place : 2 strikes en 2 heures entraînent un mute de 20 minutes, et 2 strikes en 10 minutes entraînent un bannissement d’un jour."))

async def setup(bot):
    await bot.add_cog(Automoderation(bot))
