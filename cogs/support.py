from __future__ import annotations

import re
import time
import discord
from discord.ext import commands

from core.permissions import permission_level
from core.ui import V2Panel


INVITE_RE = re.compile(r"(?:https?://)?(?:www\.)?(?:discord\.gg/|discord(?:app)?\.com/invite/)([A-Za-z0-9-]+)", re.I)


class PhraseModal(discord.ui.Modal, title="Ajouter un texte accepté"):
    phrase = discord.ui.TextInput(label="Texte à détecter dans le statut", max_length=128, placeholder="Ex. discord.gg/monserveur")

    def __init__(self, panel):
        super().__init__()
        self.panel = panel

    async def on_submit(self, interaction: discord.Interaction):
        value = self.phrase.value.strip()
        if not value:
            await interaction.response.send_message("Le texte ne peut pas être vide.", ephemeral=True)
            return
        await self.panel.cog.db.connection.execute(
            "INSERT OR IGNORE INTO support_phrases(guild_id,phrase) VALUES(?,?)",
            (self.panel.ctx.guild.id, value),
        )
        await self.panel.cog.db.connection.commit()
        await interaction.response.send_message(f"Texte ajouté : **{discord.utils.escape_markdown(value)}**", ephemeral=True)
        await self.panel.refresh()
        await self.panel.message.edit(view=self.panel)


class SupportRoleSelect(discord.ui.RoleSelect):
    def __init__(self, panel, kind):
        self.panel = panel
        self.kind = kind
        super().__init__(placeholder="Choisir le rôle de statut" if kind == "status" else "Choisir le rôle de tag", min_values=0, max_values=1)

    async def callback(self, interaction: discord.Interaction):
        role = self.values[0] if self.values else None
        if role and not self.panel.cog.can_assign(self.panel.ctx.guild, role):
            await interaction.response.send_message("Je ne peux pas gérer ce rôle : vérifie mes permissions et la hiérarchie.", ephemeral=True)
            return
        column = "status_role_id" if self.kind == "status" else "tag_role_id"
        await self.panel.cog.db.connection.execute(
            f"INSERT INTO support_settings(guild_id,{column}) VALUES(?,?) "
            f"ON CONFLICT(guild_id) DO UPDATE SET {column}=excluded.{column}",
            (self.panel.ctx.guild.id, role.id if role else None),
        )
        await self.panel.cog.db.connection.commit()
        await interaction.response.defer()
        await self.panel.refresh()
        await self.panel.message.edit(view=self.panel)


class ForbiddenRoleSelect(discord.ui.RoleSelect):
    def __init__(self, panel):
        self.panel = panel
        super().__init__(placeholder="Ajouter des rôles qui excluent du soutien", min_values=1, max_values=10)

    async def callback(self, interaction: discord.Interaction):
        for role in self.values:
            await self.panel.cog.db.connection.execute(
                "INSERT OR IGNORE INTO support_forbidden_roles(guild_id,role_id) VALUES(?,?)",
                (self.panel.ctx.guild.id, role.id),
            )
        await self.panel.cog.db.connection.commit()
        await interaction.response.send_message("Rôles interdits mis à jour.", ephemeral=True)
        await self.panel.refresh()
        await self.panel.message.edit(view=self.panel)


class SupportPanel(discord.ui.LayoutView):
    def __init__(self, ctx, cog):
        super().__init__(timeout=600)
        self.ctx = ctx
        self.cog = cog
        self.message = None

    async def interaction_check(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Ce panneau appartient à la personne qui l'a ouvert.", ephemeral=True)
            return False
        return True

    async def refresh(self):
        guild_id = self.ctx.guild.id
        async with self.cog.db.connection.execute("SELECT * FROM support_settings WHERE guild_id=?", (guild_id,)) as cur:
            settings = await cur.fetchone()
        settings = dict(settings) if settings else {}
        async with self.cog.db.connection.execute("SELECT phrase FROM support_phrases WHERE guild_id=? ORDER BY phrase", (guild_id,)) as cur:
            phrases = [row["phrase"] for row in await cur.fetchall()]
        async with self.cog.db.connection.execute("SELECT role_id FROM support_forbidden_roles WHERE guild_id=? ORDER BY role_id", (guild_id,)) as cur:
            forbidden = [self.ctx.guild.get_role(row["role_id"]) for row in await cur.fetchall()]
        status_role = self.ctx.guild.get_role(settings.get("status_role_id") or 0)
        tag_role = self.ctx.guild.get_role(settings.get("tag_role_id") or 0)
        phrases_text = "\n".join(f"• {discord.utils.escape_markdown(p)}" for p in phrases) or "Aucun texte accepté."
        forbidden_text = ", ".join(r.mention for r in forbidden if r) or "Aucun"
        body = (
            f"**Rôle de statut :** {status_role.mention if status_role else 'Désactivé'}\n"
            f"**Rôle de tag :** {tag_role.mention if tag_role else 'Désactivé'}\n"
            f"**Invitations du serveur acceptées :** {'Oui' if settings.get('accept_invites') else 'Non'}\n"
            f"**Statut strict (aucun autre texte) :** {'Oui' if settings.get('exact_status') else 'Non'}\n\n"
            f"**Textes acceptés**\n{phrases_text}\n\n**Rôles interdits :** {forbidden_text}"
        )
        container = discord.ui.Container(accent_colour=discord.Colour.from_rgb(88, 101, 242))
        container.add_item(discord.ui.TextDisplay("**Paramètres des rôles de soutien**\nDéfinis ici les rôles qui donnent accès aux avantages et aux espaces réservés aux soutiens du serveur."))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(body))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.ActionRow(SupportRoleSelect(self, "status")))
        container.add_item(discord.ui.ActionRow(SupportRoleSelect(self, "tag")))
        container.add_item(discord.ui.ActionRow(ForbiddenRoleSelect(self)))
        buttons = discord.ui.ActionRow()
        add = discord.ui.Button(label="Ajouter un texte", style=discord.ButtonStyle.secondary)
        remove = discord.ui.Button(label="Retirer le dernier texte", style=discord.ButtonStyle.secondary, disabled=not phrases)
        invite = discord.ui.Button(label=f"Invitations : {'ON' if settings.get('accept_invites') else 'OFF'}", style=discord.ButtonStyle.secondary)
        exact = discord.ui.Button(label=f"Statut strict : {'ON' if settings.get('exact_status') else 'OFF'}", style=discord.ButtonStyle.secondary)
        clear_forbidden = discord.ui.Button(label="Vider les rôles interdits", style=discord.ButtonStyle.secondary, disabled=not any(forbidden))
        add.callback = self._add_phrase
        remove.callback = self._remove_phrase
        invite.callback = self._toggle_invites
        exact.callback = self._toggle_exact
        clear_forbidden.callback = self._clear_forbidden
        for button in (add, remove, invite, exact, clear_forbidden):
            buttons.add_item(button)
        container.add_item(buttons)
        self.clear_items()
        self.add_item(container)

    async def _add_phrase(self, interaction):
        await interaction.response.send_modal(PhraseModal(self))

    async def _remove_phrase(self, interaction):
        async with self.cog.db.connection.execute("SELECT phrase FROM support_phrases WHERE guild_id=? ORDER BY phrase", (self.ctx.guild.id,)) as cur:
            rows = await cur.fetchall()
        if not rows:
            await interaction.response.send_message("Aucun texte à retirer.", ephemeral=True)
            return
        options = [discord.SelectOption(label=row["phrase"][:100], value=row["phrase"]) for row in rows[:25]]
        select = discord.ui.Select(placeholder="Choisir le texte à retirer", options=options)
        async def callback(select_interaction):
            await self.cog.db.connection.execute("DELETE FROM support_phrases WHERE guild_id=? AND phrase=?", (self.ctx.guild.id, select.values[0]))
            await self.cog.db.connection.commit()
            await select_interaction.response.send_message("Texte supprimé.", ephemeral=True)
            await self.refresh()
            await self.message.edit(view=self)
        select.callback = callback
        view = discord.ui.View(timeout=60)
        view.add_item(select)
        await interaction.response.send_message("Quel texte retirer ?", view=view, ephemeral=True)

    async def _toggle_invites(self, interaction):
        await self.cog.db.connection.execute(
            "INSERT INTO support_settings(guild_id,accept_invites) VALUES(?,1) ON CONFLICT(guild_id) DO UPDATE SET accept_invites=1-accept_invites",
            (self.ctx.guild.id,),
        )
        await self.cog.db.connection.commit()
        await interaction.response.defer()
        await self.refresh()
        await self.message.edit(view=self)

    async def _toggle_exact(self, interaction):
        await self.cog.db.connection.execute(
            "INSERT INTO support_settings(guild_id,exact_status) VALUES(?,1) ON CONFLICT(guild_id) DO UPDATE SET exact_status=1-exact_status",
            (self.ctx.guild.id,),
        )
        await self.cog.db.connection.commit()
        await interaction.response.defer()
        await self.refresh()
        await self.message.edit(view=self)

    async def _clear_forbidden(self, interaction):
        await self.cog.db.connection.execute("DELETE FROM support_forbidden_roles WHERE guild_id=?", (self.ctx.guild.id,))
        await self.cog.db.connection.commit()
        await interaction.response.defer()
        await self.refresh()
        await self.message.edit(view=self)


class SupportRoles(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.db = bot.db
        self.invite_cache = {}

    async def cog_load(self):
        await self.db.connection.execute("""
            CREATE TABLE IF NOT EXISTS support_settings (
                guild_id INTEGER PRIMARY KEY,
                status_role_id INTEGER,
                tag_role_id INTEGER,
                accept_invites INTEGER NOT NULL DEFAULT 0,
                exact_status INTEGER NOT NULL DEFAULT 0
            )
        """)
        await self.db.connection.execute("""
            CREATE TABLE IF NOT EXISTS support_phrases (
                guild_id INTEGER NOT NULL,
                phrase TEXT NOT NULL,
                PRIMARY KEY(guild_id, phrase)
            )
        """)
        await self.db.connection.execute("""
            CREATE TABLE IF NOT EXISTS support_forbidden_roles (
                guild_id INTEGER NOT NULL,
                role_id INTEGER NOT NULL,
                PRIMARY KEY(guild_id, role_id)
            )
        """)
        await self.db.connection.commit()

    def can_assign(self, guild, role):
        me = guild.me
        return bool(me and me.guild_permissions.manage_roles and not role.managed and role != guild.default_role and role < me.top_role)

    def _status_text(self, member):
        parts = []
        for activity in getattr(member, "activities", ()):
            if isinstance(activity, discord.CustomActivity):
                value = getattr(activity, "state", None) or getattr(activity, "name", None)
                if value and value != "Custom Status":
                    parts.append(value)
        return " ".join(parts)

    async def _invite_matches(self, guild, text):
        now = time.monotonic()
        for match in INVITE_RE.finditer(text):
            code = match.group(1)
            cached = self.invite_cache.get(code)
            if cached and cached[0] > now:
                if cached[1] == guild.id:
                    return True
                continue
            try:
                invite = await self.bot.fetch_invite(code, with_counts=False)
                target_id = invite.guild.id if invite.guild else None
                self.invite_cache[code] = (now + 600, target_id)
                if target_id == guild.id:
                    return True
            except (discord.NotFound, discord.HTTPException, discord.Forbidden):
                self.invite_cache[code] = (now + 120, None)
        return False

    async def _matches_status(self, member, settings, phrases):
        text = self._status_text(member)
        if not text:
            return False
        lowered = text.casefold()
        accepted = [p for p in phrases if p]
        matched = any(p.casefold() in lowered for p in accepted)
        invite_match = bool(settings["accept_invites"]) and await self._invite_matches(member.guild, text)
        if settings["exact_status"]:
            exact_phrase = any(text.casefold() == p.casefold() for p in accepted)
            exact_invite = bool(settings["accept_invites"]) and bool(INVITE_RE.fullmatch(text.strip())) and invite_match
            return exact_phrase or exact_invite
        return matched or invite_match

    def _matches_tag(self, member, guild):
        primary = getattr(member, "primary_guild", None)
        return bool(primary and getattr(primary, "identity_enabled", False) and getattr(primary, "identity_guild_id", None) == guild.id)

    async def update_member(self, member):
        if member.bot:
            return
        guild = member.guild
        async with self.db.connection.execute("SELECT * FROM support_settings WHERE guild_id=?", (guild.id,)) as cur:
            settings = await cur.fetchone()
        if not settings:
            return
        async with self.db.connection.execute("SELECT phrase FROM support_phrases WHERE guild_id=?", (guild.id,)) as cur:
            phrases = [row["phrase"] for row in await cur.fetchall()]
        async with self.db.connection.execute("SELECT role_id FROM support_forbidden_roles WHERE guild_id=?", (guild.id,)) as cur:
            forbidden_ids = {row["role_id"] for row in await cur.fetchall()}
        if any(role.id in forbidden_ids for role in member.roles):
            status_ok = tag_ok = False
        else:
            status_ok = bool(settings["status_role_id"]) and await self._matches_status(member, settings, phrases)
            tag_ok = bool(settings["tag_role_id"]) and self._matches_tag(member, guild)
        changes = []
        for role_id, should_have in ((settings["status_role_id"], status_ok), (settings["tag_role_id"], tag_ok)):
            if not role_id:
                continue
            role = guild.get_role(role_id)
            if role is None or not self.can_assign(guild, role):
                continue
            has_role = any(r.id == role_id for r in member.roles)
            if should_have and not has_role:
                changes.append(role)
        to_remove = []
        for role_id, should_have in ((settings["status_role_id"], status_ok), (settings["tag_role_id"], tag_ok)):
            if not role_id:
                continue
            role = guild.get_role(role_id)
            if role and any(r.id == role_id for r in member.roles) and not should_have and self.can_assign(guild, role):
                to_remove.append(role)
        if changes:
            try:
                await member.add_roles(*changes, reason="Rôle de soutien : condition remplie")
            except (discord.Forbidden, discord.HTTPException):
                pass
        if to_remove:
            try:
                await member.remove_roles(*to_remove, reason="Rôle de soutien : condition non remplie")
            except (discord.Forbidden, discord.HTTPException):
                pass

    @commands.Cog.listener()
    async def on_presence_update(self, before, after):
        await self.update_member(after)

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        if getattr(before, "primary_guild", None) != getattr(after, "primary_guild", None):
            await self.update_member(after)
        elif before.roles != after.roles:
            await self.update_member(after)

    @commands.Cog.listener()
    async def on_ready(self):
        for guild in self.bot.guilds:
            for member in guild.members:
                await self.update_member(member)

    @commands.command(name="soutien", aliases=["soutient"])
    @permission_level(3)
    @commands.guild_only()
    async def soutien(self, ctx):
        if not ctx.guild.me.guild_permissions.manage_roles:
            await ctx.send(view=V2Panel("Permission manquante", "Pour attribuer les rôles de soutien, le bot doit disposer de la permission **Gérer les rôles** et être placé au-dessus des rôles concernés."))
            return
        panel = SupportPanel(ctx, self)
        await panel.refresh()
        panel.message = await ctx.send(view=panel)


async def setup(bot):
    await bot.add_cog(SupportRoles(bot))
