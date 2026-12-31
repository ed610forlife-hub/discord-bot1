from __future__ import annotations

import json
from collections import defaultdict, deque
from datetime import timedelta
from time import monotonic

import discord
from discord.ext import commands

from core.ui import V2Panel


PROTECTIONS = {
    "antibot": "Antibot", "antiwebhook": "Antiwebhook", "antiupdate": "Antiupdate",
    "antichannel": "Antichannel", "antirole": "Antirole", "antiunban": "Antiunban",
    "antiban": "Antiban", "antieveryone": "Antieveryone", "antideco": "Antideco",
    "antitoken": "Antitoken", "creation_limit": "Creation limit", "blrank": "Blacklist de rang",
}
DEFAULTS = {
    "modes": {key: "off" for key in PROTECTIONS},
    "thresholds": {"antiban": [3, 60], "antieveryone": [3, 3600], "antideco": [3, 60], "antitoken": [10, 10]},
    "punishments": {"all": "kick"},
    "whitelist_users": [], "whitelist_roles": [], "blrank_users": [],
    "raid_log_channel": None, "raid_ping_role": None, "creation_limit_days": 7,
    "antirole_all": False, "blrank_all": False, "token_lock": False,
}


def duration_value(raw: str) -> int:
    raw = raw.strip().lower()
    if len(raw) < 2:
        raise ValueError
    unit = raw[-1]
    if unit not in {"s", "m", "h", "d"}:
        raise ValueError
    value = int(raw[:-1]) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[unit]
    if value < 1 or value > 31_536_000:
        raise ValueError
    return value


class ConfigModal(discord.ui.Modal, title="Sensibilité et limite de création"):
    antiban = discord.ui.TextInput(label="Antiban (ex. 3/1m)", default="3/1m", max_length=20)
    everyone = discord.ui.TextInput(label="Antieveryone (ex. 3/1h)", default="3/1h", max_length=20)
    antideco = discord.ui.TextInput(label="Antideco (ex. 3/1m)", default="3/1m", max_length=20)
    antitoken = discord.ui.TextInput(label="Antitoken (ex. 10/10s)", default="10/10s", max_length=20)
    creation = discord.ui.TextInput(label="Âge minimum (jours, 0 = désactivé)", default="7", max_length=5)

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        cfg = panel.cfg
        for field, key in ((self.antiban, "antiban"), (self.everyone, "antieveryone"),
                           (self.antideco, "antideco"), (self.antitoken, "antitoken")):
            count, seconds = cfg["thresholds"][key]
            unit = "s"
            amount = seconds
            for suffix, factor in (("d", 86400), ("h", 3600), ("m", 60)):
                if seconds % factor == 0:
                    unit, amount = suffix, seconds // factor
                    break
            field.default = f"{count}/{amount}{unit}"
        self.creation.default = str(cfg.get("creation_limit_days", 7))

    async def on_submit(self, interaction):
        try:
            values = {}
            for key, field in (("antiban", self.antiban), ("antieveryone", self.everyone),
                               ("antideco", self.antideco), ("antitoken", self.antitoken)):
                count, duration = field.value.split("/", 1)
                count = int(count)
                if count < 1 or count > 10000:
                    raise ValueError
                values[key] = [count, duration_value(duration)]
            days = int(self.creation.value)
            if not 0 <= days <= 3650:
                raise ValueError
        except (ValueError, KeyError):
            await interaction.response.send_message("Valeurs invalides. Exemple : 3/1m, 10/10s, âge entre 0 et 3650 jours.", ephemeral=True)
            return
        self.panel.cfg["thresholds"].update(values)
        self.panel.cfg["creation_limit_days"] = days
        await self.panel.cog.save_config(self.panel.guild.id, self.panel.cfg)
        await self.panel.update(interaction)


class ModeSelect(discord.ui.Select):
    def __init__(self, panel):
        self.panel = panel
        options = [discord.SelectOption(label=label, value=key, description=f"Mode : {panel.cfg['modes'].get(key, 'off')}")
                   for key, label in PROTECTIONS.items()]
        super().__init__(placeholder="Choisir une protection individuelle", min_values=1, max_values=1, options=options)

    async def callback(self, interaction):
        key = self.values[0]
        await interaction.response.send_message(
            f"Réglage de **{PROTECTIONS[key]}** :",
            view=ModeView(self.panel, key), ephemeral=True
        )


class ModeView(discord.ui.View):
    def __init__(self, panel, key):
        super().__init__(timeout=90)
        self.panel, self.key = panel, key
        for mode, label, style in (
            ("off", "Désactivé", discord.ButtonStyle.secondary),
            ("on", "Actif", discord.ButtonStyle.success),
            ("max", "Strict", discord.ButtonStyle.danger),
        ):
            button = discord.ui.Button(label=label, style=style)
            async def callback(interaction, selected=mode):
                self.panel.cfg = await self.panel.cog.get_config(self.panel.guild.id)
                self.panel.cfg["modes"][self.key] = selected
                await self.panel.cog.save_config(self.panel.guild.id, self.panel.cfg)
                await interaction.response.edit_message(content=f"{PROTECTIONS[self.key]} : **{selected}**.", view=None)
                await self.panel.refresh()
            button.callback = callback
            self.add_item(button)


class PunishmentSelect(discord.ui.Select):
    def __init__(self, panel):
        self.panel = panel
        super().__init__(placeholder="Punition par défaut", min_values=1, max_values=1, options=[
            discord.SelectOption(label="Kick", value="kick"),
            discord.SelectOption(label="Ban", value="ban"),
            discord.SelectOption(label="Derank", value="derank"),
        ])

    async def callback(self, interaction):
        self.panel.cfg["punishments"]["all"] = self.values[0]
        await self.panel.cog.save_config(self.panel.guild.id, self.panel.cfg)
        await interaction.response.send_message(f"Punition définie : **{self.values[0]}**.", ephemeral=True)
        await self.panel.refresh()


class WhitelistView(discord.ui.View):
    def __init__(self, panel):
        super().__init__(timeout=120)
        self.panel = panel
        users = discord.ui.UserSelect(placeholder="Membres autorisés (remplace la liste)", min_values=0, max_values=25)
        roles = discord.ui.RoleSelect(placeholder="Rôles autorisés (remplace la liste)", min_values=0, max_values=25)
        async def users_cb(interaction):
            self.panel.cfg["whitelist_users"] = [u.id for u in users.values]
            await self.panel.cog.save_config(self.panel.guild.id, self.panel.cfg)
            await interaction.response.send_message("Whitelist des membres enregistrée.", ephemeral=True)
            await self.panel.refresh()
        async def roles_cb(interaction):
            self.panel.cfg["whitelist_roles"] = [r.id for r in roles.values]
            await self.panel.cog.save_config(self.panel.guild.id, self.panel.cfg)
            await interaction.response.send_message("Whitelist des rôles enregistrée.", ephemeral=True)
            await self.panel.refresh()
        users.callback, roles.callback = users_cb, roles_cb
        self.add_item(users)
        self.add_item(roles)


class AlertView(discord.ui.View):
    def __init__(self, panel):
        super().__init__(timeout=120)
        self.panel = panel
        channel = discord.ui.ChannelSelect(placeholder="Salon des alertes", channel_types=[discord.ChannelType.text], min_values=0, max_values=1)
        role = discord.ui.RoleSelect(placeholder="Rôle à mentionner", min_values=0, max_values=1)
        async def channel_cb(interaction):
            self.panel.cfg["raid_log_channel"] = channel.values[0].id if channel.values else None
            await self.panel.cog.save_config(self.panel.guild.id, self.panel.cfg)
            await interaction.response.send_message("Salon d'alertes enregistré.", ephemeral=True)
            await self.panel.refresh()
        async def role_cb(interaction):
            self.panel.cfg["raid_ping_role"] = role.values[0].id if role.values else None
            await self.panel.cog.save_config(self.panel.guild.id, self.panel.cfg)
            await interaction.response.send_message("Rôle d'alerte enregistré.", ephemeral=True)
            await self.panel.refresh()
        channel.callback, role.callback = channel_cb, role_cb
        self.add_item(channel)
        self.add_item(role)


class BlrankView(discord.ui.View):
    def __init__(self, panel):
        super().__init__(timeout=120)
        self.panel = panel
        select = discord.ui.UserSelect(placeholder="Membres à protéger contre les rôles dangereux", min_values=0, max_values=25)
        async def selected(interaction):
            self.panel.cfg = await self.panel.cog.get_config(self.panel.guild.id)
            self.panel.cfg["blrank_users"] = [user.id for user in select.values]
            await self.panel.cog.save_config(self.panel.guild.id, self.panel.cfg)
            await interaction.response.send_message("Liste des membres protégés mise à jour.", ephemeral=True)
            await self.panel.refresh()
        select.callback = selected
        self.add_item(select)
        for enabled, label in ((True, "Tous les rôles"), (False, "Rôles dangereux uniquement")):
            button = discord.ui.Button(label=label, style=discord.ButtonStyle.secondary)
            async def toggle(interaction, value=enabled):
                self.panel.cfg = await self.panel.cog.get_config(self.panel.guild.id)
                self.panel.cfg["blrank_all"] = value
                await self.panel.cog.save_config(self.panel.guild.id, self.panel.cfg)
                await interaction.response.edit_message(content="Réglage de la blacklist de rang enregistré.", view=None)
                await self.panel.refresh()
            button.callback = toggle
            self.add_item(button)


class AntiRaidPanel(discord.ui.View):
    def __init__(self, cog, guild, owner_id, cfg):
        super().__init__(timeout=300)
        self.cog, self.guild, self.owner_id = cog, guild, owner_id
        self.cfg = cfg
        self.message = None
        self.add_item(ModeSelect(self))
        self.add_item(PunishmentSelect(self))

    async def interaction_check(self, interaction):
        authorized = await self.cog.bot.is_owner(interaction.user) or await self.cog.bot.db.is_trusted(self.guild.id, interaction.user.id)
        if interaction.user.id != self.owner_id or not authorized:
            await interaction.response.send_message("Ce panneau est réservé au Buyer ou à l'Owner qui l'a ouvert.", ephemeral=True)
            return False
        return True

    def panel_embed(self):
        modes = self.cfg["modes"]
        active = sum(value != "off" for value in modes.values())
        embed = discord.Embed(
            title="SECURE • Tableau de bord des protections",
            description="Surveille les activités inhabituelles et protège ton serveur contre les raids et les actions malveillantes. Chaque modification est enregistrée automatiquement.\n\n"
                        f"Protections actives : {active}/{len(PROTECTIONS)}  ·  Mode global : {self.cfg.get('master_mode', 'off').upper()}",
        )
        lines = []
        for key, label in PROTECTIONS.items():
            mode = modes.get(key, "off")
            icon = "🟢" if mode == "on" else "🟠" if mode == "max" else "⚫"
            lines.append(f"{icon} **{label}** · {mode.upper()}")
        embed.add_field(name="Protections actives", value="\n".join(lines), inline=False)
        thresholds = self.cfg["thresholds"]
        embed.add_field(
            name="Seuils de détection",
            value=(f"Blocage des bannissements : {thresholds['antiban'][0]} action(s) en {thresholds['antiban'][1]} seconde(s)\n"
                   f"Mentions massives : {thresholds['antieveryone'][0]} action(s) en {thresholds['antieveryone'][1]} seconde(s)\n"
                   f"Déconnexions : {thresholds['antideco'][0]} action(s) en {thresholds['antideco'][1]} seconde(s)\n"
                   f"Actions sensibles : {thresholds['antitoken'][0]} action(s) en {thresholds['antitoken'][1]} seconde(s)\n"
                   f"Âge minimum du compte : {self.cfg.get('creation_limit_days', 0)} jour(s)"),
            inline=True,
        )
        log_channel = f"<#{self.cfg['raid_log_channel']}>" if self.cfg.get("raid_log_channel") else "Non configuré"
        ping_role = f"<@&{self.cfg['raid_ping_role']}>" if self.cfg.get("raid_ping_role") else "Aucun"
        embed.add_field(
            name="Sanctions et notifications",
            value=(f"Sanction appliquée : {self.cfg['punishments'].get('all', 'kick')}\n"
                   f"Salon : {log_channel}\nRôle : {ping_role}\n"
                   f"Verrouillage anti-token : {'activé' if self.cfg.get('token_lock') else 'désactivé'}"),
            inline=True,
        )
        embed.add_field(name="Membres et rôles exemptés", value=f"{len(self.cfg['whitelist_users'])} membre(s) · {len(self.cfg['whitelist_roles'])} rôle(s)", inline=True)
        embed.add_field(name="Rangs surveillés", value=f"{len(self.cfg['blrank_users'])} membre(s) · {'Tous les rôles' if self.cfg.get('blrank_all') else 'Rôles à risque'}", inline=True)
        embed.set_footer(text="ON : les exemptions sont respectées · MAX : aucune exemption · OFF : protection désactivée")
        return embed

    async def update(self, interaction):
        await self.cog.save_config(self.guild.id, self.cfg)
        await interaction.response.edit_message(embed=self.panel_embed(), view=self)

    async def refresh(self):
        self.cfg = await self.cog.get_config(self.guild.id)
        if self.message:
            await self.message.edit(embed=self.panel_embed(), view=self)

    async def on_timeout(self):
        for item in self.children:
            item.disabled = True
        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass

    @discord.ui.button(label="Tout activer", style=discord.ButtonStyle.success, row=2)
    async def all_on(self, interaction, button):
        self.cfg = await self.cog.get_config(self.guild.id)
        self.cfg["master_mode"] = "on"
        self.cfg["modes"] = {key: "on" for key in PROTECTIONS}
        await self.update(interaction)

    @discord.ui.button(label="Mode strict", style=discord.ButtonStyle.danger, row=2)
    async def all_max(self, interaction, button):
        self.cfg = await self.cog.get_config(self.guild.id)
        self.cfg["master_mode"] = "max"
        self.cfg["modes"] = {key: "max" for key in PROTECTIONS}
        await self.update(interaction)

    @discord.ui.button(label="Tout désactiver", style=discord.ButtonStyle.secondary, row=2)
    async def all_off(self, interaction, button):
        self.cfg = await self.cog.get_config(self.guild.id)
        self.cfg["master_mode"] = "off"
        self.cfg["modes"] = {key: "off" for key in PROTECTIONS}
        await self.update(interaction)

    @discord.ui.button(label="Sensibilité", style=discord.ButtonStyle.primary, row=3)
    async def sensitivity(self, interaction, button):
        await interaction.response.send_modal(ConfigModal(self))

    @discord.ui.button(label="Whitelist", style=discord.ButtonStyle.secondary, row=3)
    async def whitelist(self, interaction, button):
        await interaction.response.send_message("La whitelist laisse passer les membres en mode on. En mode max, elle est ignorée.", view=WhitelistView(self), ephemeral=True)

    @discord.ui.button(label="Alertes", style=discord.ButtonStyle.secondary, row=3)
    async def alerts(self, interaction, button):
        await interaction.response.send_message("Choisis le salon et le rôle d'alerte.", view=AlertView(self), ephemeral=True)

    @discord.ui.button(label="Blacklist de rang", style=discord.ButtonStyle.secondary, row=4)
    async def blrank(self, interaction, button):
        await interaction.response.send_message(
            "Sélectionne les membres qui ne doivent pas recevoir de rôles dangereux. Le mode de protection se règle dans la liste des protections.",
            view=BlrankView(self), ephemeral=True
        )

    @discord.ui.button(label="Verrouillage antitoken", style=discord.ButtonStyle.danger, row=4)
    async def token_lock(self, interaction, button):
        self.cfg = await self.cog.get_config(self.guild.id)
        self.cfg["token_lock"] = not self.cfg.get("token_lock", False)
        await self.cog.save_config(self.guild.id, self.cfg)
        await interaction.response.edit_message(
            content=f"Verrouillage antitoken {'activé' if self.cfg['token_lock'] else 'désactivé'}.",
            view=None
        )
        await self.refresh()


class AntiRaidPanelCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.action_windows = defaultdict(deque)
        self.join_windows = defaultdict(deque)
        self.alert_cooldowns = {}

    async def cog_load(self):
        await self.bot.db.connection.execute(
            "CREATE TABLE IF NOT EXISTS antiraid_panel_config (guild_id INTEGER PRIMARY KEY, config TEXT NOT NULL)"
        )
        await self.bot.db.connection.commit()

    async def get_config(self, guild_id):
        async with self.bot.db.connection.execute(
            "SELECT config FROM antiraid_panel_config WHERE guild_id=?", (guild_id,)
        ) as cur:
            row = await cur.fetchone()
        cfg = json.loads(row["config"]) if row else {}
        merged = json.loads(json.dumps(DEFAULTS))
        for key, value in cfg.items():
            if isinstance(value, dict) and isinstance(merged.get(key), dict):
                merged[key].update(value)
            else:
                merged[key] = value
        return merged

    async def save_config(self, guild_id, cfg):
        await self.bot.db.connection.execute(
            "INSERT INTO antiraid_panel_config(guild_id, config) VALUES (?, ?) "
            "ON CONFLICT(guild_id) DO UPDATE SET config=excluded.config",
            (guild_id, json.dumps(cfg, ensure_ascii=False))
        )
        await self.bot.db.connection.commit()

    def summary(self, cfg):
        modes = cfg["modes"]
        active = sum(value != "off" for value in modes.values())
        lines = [f"**Protections actives :** {active}/{len(PROTECTIONS)}",
                 f"**Mode global :** {cfg.get('master_mode', 'off')}", ""]
        lines.extend(f"{'🟢' if modes.get(key) == 'on' else '🟠' if modes.get(key) == 'max' else '⚫'} **{label}** : {modes.get(key, 'off')}"
                     for key, label in PROTECTIONS.items())
        log_channel = f"<#{cfg['raid_log_channel']}>" if cfg.get("raid_log_channel") else "Non configuré"
        ping_role = f"<@&{cfg['raid_ping_role']}>" if cfg.get("raid_ping_role") else "Aucun"
        lines += ["", f"**Punition :** {cfg['punishments'].get('all', 'kick')}",
                  f"**Salon alertes :** {log_channel}",
                  f"**Rôle alerté :** {ping_role}",
                  f"**Whitelist :** {len(cfg['whitelist_users'])} membre(s), {len(cfg['whitelist_roles'])} rôle(s)",
                  f"**Âge minimum :** {cfg.get('creation_limit_days', 0)} jour(s)"]
        return "\n".join(lines)

    async def is_exempt(self, member, mode):
        # Buyer (propriétaire du bot), propriétaire du serveur et Owners
        # (membres Trust) ne doivent jamais subir les sanctions anti-raid.
        if await self.bot.is_owner(member) or member.id == member.guild.owner_id:
            return True
        if await self.bot.db.is_trusted(member.guild.id, member.id):
            return True
        if mode == "off":
            return True
        cfg = await self.get_config(member.guild.id)
        if mode == "on":
            if member.id in cfg["whitelist_users"]:
                return True
            if any(role.id in cfg["whitelist_roles"] for role in member.roles):
                return True
        return False

    async def alert(self, guild, title, description):
        cfg = await self.get_config(guild.id)
        channel_id = cfg.get("raid_log_channel")
        if not channel_id:
            return
        channel = guild.get_channel(channel_id)
        if channel is None:
            return
        embed = discord.Embed(
            title=title,
            description=description,
        )
        try:
            await channel.send(
                embed=embed,
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except discord.HTTPException:
            pass

    async def punish(self, guild, actor, reason, mode="on"):
        if actor is None or await self.is_exempt(actor, mode):
            return
        cfg = await self.get_config(guild.id)
        action = cfg["punishments"].get("all", "kick")
        try:
            if action == "ban":
                await guild.ban(actor, reason=f"Anti-raid: {reason}", delete_message_seconds=0)
            elif action == "derank":
                roles = [r for r in actor.roles if r != guild.default_role and r < guild.me.top_role]
                if roles:
                    await actor.remove_roles(*roles, reason=f"Anti-raid: {reason}")
            elif actor != guild.owner and actor.top_role < guild.me.top_role:
                await actor.kick(reason=f"Anti-raid: {reason}")
            await self.alert(guild, "Protection déclenchée", f"Auteur : {actor} ({actor.id})\nAction : {reason}\nPunition : {action}")
        except (discord.Forbidden, discord.HTTPException):
            await self.alert(guild, "Protection déclenchée", f"Auteur : {actor} ({actor.id})\nAction : {reason}\nPunition impossible : permissions ou hiérarchie.")

    async def audit_actor(self, guild, action, target_id):
        try:
            await discord.utils.sleep_until(discord.utils.utcnow() + timedelta(seconds=1))
            async for entry in guild.audit_logs(limit=5, action=action):
                if getattr(entry.target, "id", None) == target_id and (discord.utils.utcnow() - entry.created_at).total_seconds() < 15:
                    return guild.get_member(entry.user_id)
        except (discord.Forbidden, discord.HTTPException):
            return None
        return None

    async def check_audit(self, guild, action, target_id, mode_key, description, undo=None):
        cfg = await self.get_config(guild.id)
        mode = cfg["modes"].get(mode_key, "off")
        if mode == "off":
            return
        actor = await self.audit_actor(guild, action, target_id)
        # Les actions correctives du bot (restauration/suppression) ne doivent
        # jamais être traitées comme une nouvelle attaque anti-raid.
        if actor is None or (self.bot.user and actor.id == self.bot.user.id) or await self.is_exempt(actor, mode):
            return
        if undo:
            try:
                await undo()
            except (discord.Forbidden, discord.HTTPException):
                pass
        await self.punish(guild, actor, description, mode)

    @commands.command(name="secur", aliases=["secure"])
    @commands.guild_only()
    async def secur(self, ctx, mode: str = None):
        if not (await self.bot.is_owner(ctx.author) or await self.bot.db.is_trusted(ctx.guild.id, ctx.author.id)):
            await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au Buyer et aux Owners du bot."))
            return
        cfg = await self.get_config(ctx.guild.id)
        if mode in {"on", "max", "off"}:
            cfg["master_mode"] = mode
            cfg["modes"] = {key: mode for key in PROTECTIONS}
            await self.save_config(ctx.guild.id, cfg)
        elif mode is not None:
            await ctx.send(view=V2Panel("Utilisation", "Pour activer la protection, utilise `+secur on`. Pour le niveau maximal, `+secur max`. Pour la désactiver, `+secur off`."))
            return
        cfg = await self.get_config(ctx.guild.id)
        panel = AntiRaidPanel(self, ctx.guild, ctx.author.id, cfg)
        message = await ctx.send(embed=panel.panel_embed(), view=panel)
        panel.message = message

    @commands.command(name="wl")
    @commands.guild_only()
    async def whitelist(self, ctx, target: str = None):
        if not await self.bot.is_owner(ctx.author):
            return await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au propriétaire du bot. Les autres comptes ne peuvent pas modifier ce réglage."))
        cfg = await self.get_config(ctx.guild.id)
        if target is None:
            users = ", ".join(f"<@{uid}>" for uid in cfg["whitelist_users"]) or "Aucun membre"
            roles = ", ".join(f"<@&{rid}>" for rid in cfg["whitelist_roles"]) or "Aucun rôle"
            return await ctx.send(view=V2Panel("Whitelist anti-raid", f"**Membres exemptés :** {users}\n**Rôles exemptés :** {roles}\n\nCes membres et rôles sont ignorés par les protections lorsque le mode respecte la whitelist."))
        ident = target.strip("<@!&>")
        if not ident.isdigit():
            return await ctx.send(view=V2Panel("Format invalide", "Indique le membre ou le rôle avec une mention Discord ou son identifiant. Les noms seuls ne sont pas acceptés ici."))
        ident = int(ident)
        if target.startswith("<@&"):
            if ident not in cfg["whitelist_roles"]:
                cfg["whitelist_roles"].append(ident)
        else:
            if ident not in cfg["whitelist_users"]:
                cfg["whitelist_users"].append(ident)
        await self.save_config(ctx.guild.id, cfg)
        await ctx.send(view=V2Panel("Whitelist mise à jour", f"{ident} a été ajouté à la liste des exemptions. Les protections le laisseront passer lorsque le mode ON est actif."))

    @commands.command(name="unwl")
    @commands.guild_only()
    async def unwhitelist(self, ctx, target: str):
        if not await self.bot.is_owner(ctx.author):
            return await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au propriétaire du bot. Les autres comptes ne peuvent pas modifier ce réglage."))
        cfg = await self.get_config(ctx.guild.id)
        ident = target.strip("<@!&>")
        if not ident.isdigit():
            return await ctx.send(view=V2Panel("Format invalide", "Indique le membre ou le rôle avec une mention Discord ou son identifiant. Le nom seul ne permet pas de l’identifier sans ambiguïté."))
        ident = int(ident)
        cfg["whitelist_users"] = [x for x in cfg["whitelist_users"] if x != ident]
        cfg["whitelist_roles"] = [x for x in cfg["whitelist_roles"] if x != ident]
        await self.save_config(ctx.guild.id, cfg)
        await ctx.send(view=V2Panel("Whitelist mise à jour", f"{ident} a été retiré de la liste des exemptions. Les protections pourront désormais s’appliquer à cet élément."))

    @commands.command(name="punition")
    @commands.guild_only()
    async def punishment(self, ctx, scope: str = "all", action: str = None):
        if not await self.bot.is_owner(ctx.author):
            return await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au propriétaire du bot. Les autres comptes ne peuvent pas modifier ce réglage."))
        if action not in {"kick", "ban", "derank"} or scope not in {"all", *PROTECTIONS}:
            return await ctx.send(view=V2Panel("Utilisation", "Utilise `+punition all kick`, `+punition antiban ban` ou `+punition all derank`. Indique la portée, puis l’action à appliquer."))
        cfg = await self.get_config(ctx.guild.id)
        cfg["punishments"][scope] = action
        await self.save_config(ctx.guild.id, cfg)
        await ctx.send(view=V2Panel("Punition enregistrée", f"La sanction automatique pour la portée **{scope}** est maintenant **{action}**."))

    @commands.command(name="raidlog")
    @commands.guild_only()
    async def raidlog(self, ctx, state: str = None, channel: discord.TextChannel = None):
        if not await self.bot.is_owner(ctx.author):
            return await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au propriétaire du bot. Les autres comptes ne peuvent pas modifier ce réglage."))
        cfg = await self.get_config(ctx.guild.id)
        cfg["raid_log_channel"] = channel.id if state == "on" and channel else None
        await self.save_config(ctx.guild.id, cfg)
        await ctx.send(view=V2Panel("Alertes anti-raid", f"Les alertes anti-raid sont envoyées dans {channel.mention if cfg['raid_log_channel'] else 'aucun salon pour le moment'}. Configure un salon pour recevoir les prochaines notifications."))

    @commands.command(name="raidping")
    @commands.guild_only()
    async def raidping(self, ctx, role: discord.Role = None):
        if not await self.bot.is_owner(ctx.author):
            return await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au propriétaire du bot. Les autres comptes ne peuvent pas modifier ce réglage."))
        cfg = await self.get_config(ctx.guild.id)
        cfg["raid_ping_role"] = role.id if role else None
        await self.save_config(ctx.guild.id, cfg)
        await ctx.send(view=V2Panel("Rôle d'alerte", f"Le rôle {role.mention} sera mentionné lors des alertes." if role else "Aucun rôle ne sera mentionné dans les alertes anti-raid."))

    @commands.command(name="antibot")
    @commands.guild_only()
    async def antibot(self, ctx, mode: str = None):
        await self.set_mode_command(ctx, "antibot", mode)

    async def set_mode_command(self, ctx, key, mode):
        if not await self.bot.is_owner(ctx.author):
            return await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au propriétaire du bot. Les autres comptes ne peuvent pas modifier ce réglage."))
        if mode not in {"on", "max", "off"}:
            return await ctx.send(view=V2Panel("Utilisation", f"Utilise `+{key} on` pour activer cette protection, `+{key} max` pour appliquer le mode strict ou `+{key} off` pour la désactiver."))
        cfg = await self.get_config(ctx.guild.id)
        cfg["modes"][key] = mode
        await self.save_config(ctx.guild.id, cfg)
        await ctx.send(view=V2Panel("Protection mise à jour", f"La protection **{key}** utilise maintenant le mode **{mode}**."))

    @commands.command(name="antiwebhook")
    @commands.guild_only()
    async def antiwebhook(self, ctx, mode: str = None):
        await self.set_mode_command(ctx, "antiwebhook", mode)

    @commands.command(name="antiupdate")
    @commands.guild_only()
    async def antiupdate(self, ctx, mode: str = None):
        await self.set_mode_command(ctx, "antiupdate", mode)

    @commands.command(name="antichannel")
    @commands.guild_only()
    async def antichannel(self, ctx, mode: str = None):
        await self.set_mode_command(ctx, "antichannel", mode)

    @commands.command(name="antirole")
    @commands.guild_only()
    async def antirole(self, ctx, mode: str = None):
        await self.set_mode_command(ctx, "antirole", mode)

    @commands.command(name="antiunban")
    @commands.guild_only()
    async def antiunban(self, ctx, mode: str = None):
        await self.set_mode_command(ctx, "antiunban", mode)

    @commands.command(name="antiban")
    @commands.guild_only()
    async def antiban(self, ctx, value: str = None):
        if value in {"on", "off", "max"}:
            return await self.set_mode_command(ctx, "antiban", value)
        await self.set_threshold_command(ctx, "antiban", value)

    @commands.command(name="antieveryone")
    @commands.guild_only()
    async def antieveryone(self, ctx, value: str = None):
        if value in {"on", "off", "max"}:
            return await self.set_mode_command(ctx, "antieveryone", value)
        await self.set_threshold_command(ctx, "antieveryone", value)

    @commands.command(name="antideco")
    @commands.guild_only()
    async def antideco(self, ctx, value: str = None):
        if value in {"on", "off", "max"}:
            return await self.set_mode_command(ctx, "antideco", value)
        await self.set_threshold_command(ctx, "antideco", value)

    async def set_threshold_command(self, ctx, key, value):
        if not await self.bot.is_owner(ctx.author):
            return await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au propriétaire du bot. Les autres comptes ne peuvent pas modifier ce réglage."))
        try:
            count, duration = value.split("/", 1)
            count = int(count)
            if count < 1 or count > 10000:
                raise ValueError
            seconds = duration_value(duration)
        except (ValueError, AttributeError):
            return await ctx.send(view=V2Panel("Format invalide", f"Exemple : `+{key} 3/1m` déclenche la protection après 3 actions en une minute. Modifie le nombre et la durée selon le seuil souhaité."))
        cfg = await self.get_config(ctx.guild.id)
        cfg["thresholds"][key] = [count, seconds]
        await self.save_config(ctx.guild.id, cfg)
        await ctx.send(view=V2Panel("Sensibilité mise à jour", f"Le seuil de **{key}** est maintenant de **{count} action(s) en {seconds} seconde(s)**."))

    @commands.command(name="antitoken")
    @commands.guild_only()
    async def antitoken(self, ctx, value: str = None):
        if value in {"on", "off", "max"}:
            return await self.set_mode_command(ctx, "antitoken", value)
        if value == "lock":
            if not await self.bot.is_owner(ctx.author):
                return await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au propriétaire du bot. Les autres comptes ne peuvent pas modifier ce réglage."))
            cfg = await self.get_config(ctx.guild.id)
            cfg["token_lock"] = True
            await self.save_config(ctx.guild.id, cfg)
            return await ctx.send(view=V2Panel("Verrouillage activé", "Le verrouillage est actif : chaque nouvel arrivant sera expulsé jusqu’à ce que tu désactives cette option."))
        await self.set_threshold_command(ctx, "antitoken", value)

    @commands.command(name="creation")
    @commands.guild_only()
    async def creation(self, ctx, limit: str = None):
        if not await self.bot.is_owner(ctx.author):
            return await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au propriétaire du bot. Les autres comptes ne peuvent pas modifier ce réglage."))
        cfg = await self.get_config(ctx.guild.id)
        if limit == "limit" or limit is None:
            return await ctx.send(view=V2Panel("Limite de création", f"Les comptes doivent avoir au moins **{cfg['creation_limit_days']} jour(s)** pour rejoindre le serveur."))
        try:
            days = 0 if limit == "off" else int(limit[:-1]) if limit.endswith("d") else -1
            if not 0 <= days <= 3650:
                raise ValueError
        except ValueError:
            return await ctx.send(view=V2Panel("Format invalide", "Utilise `+creation limit 7d` pour refuser les comptes de moins de 7 jours, ou `+creation limit off` pour retirer cette limite."))
        cfg["creation_limit_days"] = days
        cfg["modes"]["creation_limit"] = "on" if days else "off"
        await self.save_config(ctx.guild.id, cfg)
        await ctx.send(view=V2Panel("Limite enregistrée", f"La limite est enregistrée : les comptes doivent maintenant avoir au moins **{days} jour(s)**."))

    @commands.command(name="blrank")
    @commands.guild_only()
    async def blrank(self, ctx, action: str = None, member: discord.Member = None):
        if not await self.bot.is_owner(ctx.author):
            return await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au propriétaire du bot. Les autres comptes ne peuvent pas modifier ce réglage."))
        cfg = await self.get_config(ctx.guild.id)
        if action in {"on", "off", "max"}:
            cfg["modes"]["blrank"] = action
        elif action == "add" and member:
            if member.id not in cfg["blrank_users"]:
                cfg["blrank_users"].append(member.id)
        elif action == "del" and member:
            cfg["blrank_users"] = [uid for uid in cfg["blrank_users"] if uid != member.id]
        elif action == "all":
            cfg["blrank_all"] = True
        elif action == "danger":
            cfg["blrank_all"] = False
        else:
            listing = "\n".join(f"<@{uid}>" for uid in cfg["blrank_users"]) or "Aucun membre"
            return await ctx.send(view=V2Panel("Blacklist de rang", listing))
        await self.save_config(ctx.guild.id, cfg)
        await ctx.send(view=V2Panel("Blacklist de rang mise à jour", "Les réglages de protection ont bien été enregistrés."))

    @commands.Cog.listener()
    async def on_member_join(self, member):
        cfg = await self.get_config(member.guild.id)
        if member.bot and cfg["modes"]["antibot"] != "off":
            mode = cfg["modes"]["antibot"]
            inviter = await self.audit_actor(member.guild, discord.AuditLogAction.bot_add, member.id)
            if inviter is None or mode == "max" or not await self.is_exempt(inviter, mode):
                try:
                    await member.kick(reason="Anti-raid : ajout de bot non autorisé")
                except discord.HTTPException:
                    pass
                await self.punish(member.guild, inviter, "Ajout d'un bot", mode)
        if cfg.get("token_lock") and not await self.is_exempt(member, "max"):
            try:
                await member.kick(reason="Anti-raid : verrouillage antitoken")
            except discord.HTTPException:
                pass
            return
        arrivals = self.join_windows[member.guild.id]
        now = monotonic()
        count, seconds = cfg["thresholds"]["antitoken"]
        while arrivals and now - arrivals[0] > seconds:
            arrivals.popleft()
        arrivals.append(now)
        mode = cfg["modes"]["antitoken"]
        if mode != "off" and len(arrivals) >= count and not await self.is_exempt(member, mode):
            try:
                await member.kick(reason="Anti-raid : arrivées massives")
            except discord.HTTPException:
                pass
            await self.alert(member.guild, "Antitoken", f"Arrivées détectées : {len(arrivals)} en {seconds}s.")
        days = cfg.get("creation_limit_days", 0)
        if cfg["modes"]["creation_limit"] != "off" and days and (discord.utils.utcnow() - member.created_at).days < days and not await self.is_exempt(member, cfg["modes"]["creation_limit"]):
            try:
                await member.kick(reason=f"Anti-raid : compte créé il y a moins de {days} jours")
            except discord.HTTPException:
                pass
            await self.alert(member.guild, "Creation limit", f"Compte récent expulsé : {member}.")

    async def restore_deleted_channel(self, channel):
        guild = channel.guild
        common = {
            "name": channel.name,
            "overwrites": channel.overwrites,
            "category": channel.category,
            "position": channel.position,
            "reason": "Anti-raid : restauration d'un salon supprimé",
        }
        try:
            if isinstance(channel, discord.CategoryChannel):
                await guild.create_category(**{k: v for k, v in common.items() if k != "category"})
            elif isinstance(channel, discord.TextChannel):
                await guild.create_text_channel(
                    topic=channel.topic, nsfw=channel.nsfw,
                    slowmode_delay=channel.slowmode_delay, **common
                )
            elif isinstance(channel, discord.VoiceChannel):
                await guild.create_voice_channel(
                    bitrate=channel.bitrate, user_limit=channel.user_limit,
                    rtc_region=channel.rtc_region, video_quality_mode=channel.video_quality_mode,
                    **common
                )
            else:
                await self.alert(guild, "Restauration partielle", f"Le salon {channel.name} a été supprimé. Son type n'est pas encore restaurable automatiquement.")
        except (discord.Forbidden, discord.HTTPException, TypeError) as exc:
            await self.alert(guild, "Échec de restauration", f"Impossible de recréer le salon {channel.name} : {exc}")

    async def restore_deleted_role(self, role):
        try:
            restored = await role.guild.create_role(
                name=role.name, permissions=role.permissions, colour=role.colour,
                hoist=role.hoist, mentionable=role.mentionable,
                reason="Anti-raid : restauration d'un rôle supprimé"
            )
            try:
                await restored.edit(position=role.position, reason="Anti-raid : restauration de la hiérarchie")
            except (discord.Forbidden, discord.HTTPException):
                pass
            await self.alert(role.guild, "Rôle restauré", f"Le rôle **{role.name}** a été recréé. Les attributions précédentes ne peuvent pas être récupérées automatiquement.")
        except (discord.Forbidden, discord.HTTPException) as exc:
            await self.alert(role.guild, "Échec de restauration", f"Impossible de recréer le rôle {role.name} : {exc}")

    @commands.Cog.listener()
    async def on_guild_channel_create(self, channel):
        async def undo():
            current = channel.guild.get_channel(channel.id)
            if current:
                await current.delete(reason="Anti-raid : annulation d'une création non autorisée")
        await self.check_audit(channel.guild, discord.AuditLogAction.channel_create, channel.id,
                               "antichannel", "Création de salon", undo=undo)

    @commands.Cog.listener()
    async def on_guild_channel_delete(self, channel):
        await self.check_audit(channel.guild, discord.AuditLogAction.channel_delete, channel.id,
                               "antichannel", "Suppression de salon",
                               undo=lambda: self.restore_deleted_channel(channel))

    @commands.Cog.listener()
    async def on_guild_role_create(self, role):
        async def undo():
            current = role.guild.get_role(role.id)
            if current:
                await current.delete(reason="Anti-raid : annulation d'une création non autorisée")
        await self.check_audit(role.guild, discord.AuditLogAction.role_create, role.id,
                               "antirole", "Création de rôle", undo=undo)

    @commands.Cog.listener()
    async def on_guild_role_delete(self, role):
        await self.check_audit(role.guild, discord.AuditLogAction.role_delete, role.id,
                               "antirole", "Suppression de rôle",
                               undo=lambda: self.restore_deleted_role(role))

    @commands.Cog.listener()
    async def on_guild_role_update(self, before, after):
        if before.position == after.position and before.permissions == after.permissions and before.name == after.name and before.colour == after.colour and before.hoist == after.hoist and before.mentionable == after.mentionable:
            return
        async def undo():
            current = after.guild.get_role(after.id)
            if current:
                await current.edit(
                    name=before.name, permissions=before.permissions, colour=before.colour,
                    hoist=before.hoist, mentionable=before.mentionable,
                    reason="Anti-raid : restauration du rôle"
                )
                if current.position != before.position:
                    await current.edit(position=before.position, reason="Anti-raid : restauration de la hiérarchie")
        await self.check_audit(after.guild, discord.AuditLogAction.role_update, after.id,
                               "antirole", "Modification ou déplacement d'un rôle", undo=undo)

    @commands.Cog.listener()
    async def on_guild_channel_update(self, before, after):
        changed = (
            before.name != after.name or before.category_id != after.category_id or
            before.overwrites != after.overwrites or
            getattr(before, "topic", None) != getattr(after, "topic", None) or
            getattr(before, "nsfw", None) != getattr(after, "nsfw", None) or
            getattr(before, "slowmode_delay", None) != getattr(after, "slowmode_delay", None) or
            getattr(before, "bitrate", None) != getattr(after, "bitrate", None) or
            getattr(before, "user_limit", None) != getattr(after, "user_limit", None) or
            before.position != after.position
        )
        if not changed:
            return
        async def undo():
            current = after.guild.get_channel(after.id)
            if current is None:
                return
            kwargs = {"name": before.name, "overwrites": before.overwrites,
                      "category": before.category, "position": before.position}
            if isinstance(before, discord.TextChannel):
                kwargs.update(topic=before.topic, nsfw=before.nsfw, slowmode_delay=before.slowmode_delay)
            elif isinstance(before, discord.VoiceChannel):
                kwargs.update(bitrate=before.bitrate, user_limit=before.user_limit)
            await current.edit(**kwargs, reason="Anti-raid : restauration du salon")
        await self.check_audit(after.guild, discord.AuditLogAction.channel_update, after.id,
                               "antichannel", "Modification ou déplacement d'un salon", undo=undo)

    @commands.Cog.listener()
    async def on_guild_update(self, before, after):
        if before.name != after.name or before.icon != after.icon or before.banner != after.banner:
            async def undo():
                kwargs = {"name": before.name, "reason": "Anti-raid : restauration des paramètres du serveur"}
                try:
                    if before.icon != after.icon:
                        kwargs["icon"] = await before.icon.read() if before.icon else None
                    if before.banner != after.banner:
                        kwargs["banner"] = await before.banner.read() if before.banner else None
                    await after.edit(**kwargs)
                except (discord.Forbidden, discord.HTTPException, AttributeError):
                    await self.alert(after, "Restauration partielle", "Impossible de restaurer automatiquement l'icône ou la bannière du serveur.")
            await self.check_audit(after, discord.AuditLogAction.guild_update, after.id,
                                   "antiupdate", "Modification des paramètres du serveur", undo=undo)

    @commands.Cog.listener()
    async def count_antiban(self, guild, target_id, description):
        cfg = await self.get_config(guild.id)
        mode = cfg["modes"]["antiban"]
        if mode == "off":
            return
        actor = await self.audit_actor(guild, discord.AuditLogAction.ban if description == "Bannissement" else discord.AuditLogAction.kick, target_id)
        if actor is None or await self.is_exempt(actor, mode):
            return
        key = (guild.id, actor.id, "antiban")
        now = monotonic()
        window = self.action_windows[key]
        count, seconds = cfg["thresholds"]["antiban"]
        while window and now - window[0] > seconds:
            window.popleft()
        window.append(now)
        if len(window) >= count:
            if description == "Bannissement":
                try:
                    user = await self.bot.fetch_user(target_id)
                    await guild.unban(user, reason="Anti-raid : annulation d'un bannissement massif")
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    pass
            await self.punish(guild, actor, f"Antiban : {len(window)} {description.lower()}s en {seconds}s", mode)

    @commands.Cog.listener()
    async def on_member_ban(self, guild, user):
        await self.count_antiban(guild, user.id, "Bannissement")

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        actor = await self.audit_actor(member.guild, discord.AuditLogAction.kick, member.id)
        if actor is not None:
            await self.count_antiban(member.guild, member.id, "Kick")

    @commands.Cog.listener()
    @commands.Cog.listener()
    async def on_member_unban(self, guild, user):
        await self.check_audit(guild, discord.AuditLogAction.unban, user.id, "antiunban", "Débannissement d'un membre")

    @commands.Cog.listener()
    @commands.Cog.listener()
    async def on_webhooks_update(self, channel):
        cfg = await self.get_config(channel.guild.id)
        mode = cfg["modes"]["antiwebhook"]
        if mode == "off":
            return
        try:
            await discord.utils.sleep_until(discord.utils.utcnow() + timedelta(seconds=1))
            async for entry in channel.guild.audit_logs(limit=5, action=discord.AuditLogAction.webhook_create):
                if (discord.utils.utcnow() - entry.created_at).total_seconds() > 15:
                    continue
                actor = channel.guild.get_member(entry.user_id)
                if actor is None or await self.is_exempt(actor, mode):
                    return
                try:
                    webhook = discord.utils.get(await channel.webhooks(), id=getattr(entry.target, "id", None))
                    if webhook:
                        await webhook.delete(reason="Anti-raid : webhook non autorisé")
                except (discord.Forbidden, discord.HTTPException):
                    pass
                await self.punish(channel.guild, actor, "Création de webhook", mode)
                return
        except (discord.Forbidden, discord.HTTPException):
            return

    @commands.Cog.listener()
    @commands.Cog.listener()
    async def on_message(self, message):
        if not message.guild or message.author.bot or not isinstance(message.author, discord.Member):
            return
        cfg = await self.get_config(message.guild.id)
        mode = cfg["modes"]["antieveryone"]
        if mode == "off" or await self.is_exempt(message.author, mode):
            return
        if message.mention_everyone:
            key = (message.guild.id, message.author.id, "antieveryone")
            now = monotonic()
            window = self.action_windows[key]
            count, seconds = cfg["thresholds"]["antieveryone"]
            while window and now - window[0] > seconds:
                window.popleft()
            window.append(now)
            if len(window) >= count:
                try:
                    await message.delete()
                except discord.HTTPException:
                    pass
                await self.punish(message.guild, message.author, "Mentions @everyone/@here répétées", mode)

    @commands.Cog.listener()
    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        if before.channel is None or after.channel is not None or member.bot:
            return
        cfg = await self.get_config(member.guild.id)
        mode = cfg["modes"]["antideco"]
        if mode == "off":
            return
        actor = await self.audit_actor(member.guild, discord.AuditLogAction.member_disconnect, member.id)
        if actor is None or await self.is_exempt(actor, mode):
            return
        key = (member.guild.id, actor.id, "antideco")
        now = monotonic()
        window = self.action_windows[key]
        count, seconds = cfg["thresholds"]["antideco"]
        while window and now - window[0] > seconds:
            window.popleft()
        window.append(now)
        if len(window) >= count:
            await self.punish(member.guild, actor, "Déconnexions vocales répétées", mode)

    @commands.Cog.listener()
    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        added = [role for role in after.roles if role not in before.roles and role != after.guild.default_role]
        if not added:
            return
        cfg = await self.get_config(after.guild.id)
        mode = cfg["modes"]["blrank"]
        if mode == "off":
            return
        forbidden = after.id in cfg["blrank_users"]
        for role in added:
            dangerous = cfg["blrank_all"] or role.permissions.administrator or role.permissions.manage_guild or role.permissions.manage_roles or role.permissions.ban_members or role.permissions.kick_members
            if forbidden and dangerous:
                actor = await self.audit_actor(after.guild, discord.AuditLogAction.member_role_update, after.id)
                if actor and not await self.is_exempt(actor, mode):
                    try:
                        await after.remove_roles(role, reason="Anti-raid : rôle interdit")
                    except discord.HTTPException:
                        pass
                    await self.punish(after.guild, actor, "Attribution d'un rang interdit", mode)
                    break


async def setup(bot):
    await bot.add_cog(AntiRaidPanelCog(bot))
