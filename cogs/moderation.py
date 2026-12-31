from __future__ import annotations

import asyncio
import discord
import logging
from time import monotonic
from datetime import timedelta
from discord.ext import commands

from core.modlog import send_modlog
from core.permissions import permission_level
from core.ui import V2Panel



class BanListView(discord.ui.LayoutView):
    PAGE_SIZE = 10

    def __init__(self, ctx: commands.Context, entries: list):
        super().__init__(timeout=180)
        self.ctx = ctx
        self.entries = entries
        self.page = 0
        self.message = None
        self._render()

    def _render(self):
        total_pages = max(1, (len(self.entries) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        start = self.page * self.PAGE_SIZE
        page_entries = self.entries[start:start + self.PAGE_SIZE]
        lines = []
        for index, entry in enumerate(page_entries, start + 1):
            reason = entry.reason or "Aucun motif indiqué"
            if len(reason) > 160:
                reason = reason[:157] + "..."
            lines.append(f"**{index}. {discord.utils.escape_markdown(str(entry.user))}** · `{entry.user.id}`\nMotif : {discord.utils.escape_markdown(reason)}")
        body = "\n\n".join(lines) if lines else "Aucun utilisateur ne figure actuellement dans la liste des bannissements."
        container = discord.ui.Container()
        container.add_item(discord.ui.TextDisplay("**Bannissements du serveur**"))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(f"**Total : {len(self.entries)}**\n\n{body}\n\nPage {self.page + 1}/{total_pages}"))
        row = discord.ui.ActionRow()
        previous = discord.ui.Button(label="◀", style=discord.ButtonStyle.secondary, disabled=self.page == 0)
        following = discord.ui.Button(label="▶", style=discord.ButtonStyle.secondary, disabled=self.page >= total_pages - 1)
        previous.callback = self._previous
        following.callback = self._next
        row.add_item(previous)
        row.add_item(following)
        container.add_item(row)
        self.clear_items()
        self.add_item(container)

    async def interaction_check(self, interaction: discord.Interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Seule la personne qui a ouvert cette liste peut utiliser les boutons de navigation.", ephemeral=True)
            return False
        return True

    async def _move(self, interaction, delta):
        total_pages = max(1, (len(self.entries) + self.PAGE_SIZE - 1) // self.PAGE_SIZE)
        self.page = max(0, min(total_pages - 1, self.page + delta))
        self._render()
        await interaction.response.edit_message(view=self)

    async def _previous(self, interaction):
        await self._move(interaction, -1)

    async def _next(self, interaction):
        await self._move(interaction, 1)




class BanAllConfirmView(discord.ui.LayoutView):
    def __init__(self, ctx: commands.Context, members: list[discord.Member]):
        super().__init__(timeout=60)
        self.ctx, self.members, self.message = ctx, members, None
        container = discord.ui.Container()
        container.add_item(discord.ui.TextDisplay("**Vérification avant bannissement massif**"))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(
            f"**{len(members)}** membre(s) seront bannis.\\n\\n"
            "Le propriétaire du serveur, le Buyer, les Owners autorisés, les bots et toi-même sont protégés. "
            "Les membres hors de portée hiérarchique du bot seront ignorés.\\n"
            "**Cette opération est irréversible pour les membres concernés. Vérifie la liste avant de confirmer.**"
        ))
        row = discord.ui.ActionRow()
        confirm = discord.ui.Button(label="Confirmer le bannissement", style=discord.ButtonStyle.danger)
        cancel = discord.ui.Button(label="Annuler", style=discord.ButtonStyle.secondary)
        confirm.callback, cancel.callback = self._confirm, self._cancel
        row.add_item(confirm)
        row.add_item(cancel)
        container.add_item(row)
        self.add_item(container)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Seule la personne ayant lancé la commande peut confirmer.", ephemeral=True)
            return False
        return True

    async def _confirm(self, interaction: discord.Interaction):
        await interaction.response.defer()
        success = failed = 0
        for member in self.members:
            try:
                await self.ctx.guild.ban(member, reason=f"Banall confirmé par {self.ctx.author} ({self.ctx.author.id})", delete_message_seconds=0)
                success += 1
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                failed += 1
        await interaction.edit_original_response(view=V2Panel(
            "Bannissement massif terminé",
            f"**{success}** membre(s) banni(s), **{failed}** échec(s)."
        ))

    async def _cancel(self, interaction: discord.Interaction):
        await interaction.response.edit_message(view=V2Panel("Bannissement massif annulé", "L’opération est terminée sans bannissement. Aucun membre n’a été sanctionné."))

    async def on_timeout(self):
        if self.message:
            try:
                await self.message.edit(view=V2Panel("Confirmation expirée", "L’opération est terminée sans bannissement. Aucun membre n’a été sanctionné."))
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass


class UnbanAllConfirmView(discord.ui.LayoutView):
    def __init__(self, ctx: commands.Context, entries: list):
        super().__init__(timeout=60)
        self.ctx = ctx
        self.entries = entries
        self.message = None
        container = discord.ui.Container()
        container.add_item(discord.ui.TextDisplay("**Vérification avant débannissement massif**"))
        container.add_item(discord.ui.Separator())
        container.add_item(discord.ui.TextDisplay(
            f"**{len(entries)}** utilisateur(s) seront débannis de ce serveur.\n\n"
            "Cette action retirera tous les bannissements Discord de ce serveur.\n"
            "**Vérifie la liste avant de confirmer cette opération.**"
        ))
        row = discord.ui.ActionRow()
        confirm = discord.ui.Button(label="Confirmer tous les débannissements", style=discord.ButtonStyle.danger)
        cancel = discord.ui.Button(label="Annuler", style=discord.ButtonStyle.secondary)
        confirm.callback = self._confirm
        cancel.callback = self._cancel
        row.add_item(confirm)
        row.add_item(cancel)
        container.add_item(row)
        self.add_item(container)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Seule la personne ayant lancé la commande peut confirmer.", ephemeral=True)
            return False
        return True

    async def _confirm(self, interaction: discord.Interaction):
        await interaction.response.defer()
        success = failed = 0
        for entry in self.entries:
            try:
                await self.ctx.guild.unban(entry.user, reason=f"Débannissement massif confirmé par {self.ctx.author} ({self.ctx.author.id})")
                success += 1
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                failed += 1
        await interaction.edit_original_response(view=V2Panel(
            "Débannissement massif terminé",
            f"**{success}** utilisateur(s) débanni(s), **{failed}** échec(s)."
        ))

    async def _cancel(self, interaction: discord.Interaction):
        await interaction.response.edit_message(view=V2Panel(
            "Débannissement massif annulé",
            "L’opération est terminée sans débannissement. Aucun utilisateur n’a été retiré de la liste."
        ))

    async def on_timeout(self):
        if self.message:
            try:
                await self.message.edit(view=V2Panel("Confirmation expirée", "L’opération est terminée sans débannissement. Aucun utilisateur n’a été retiré de la liste."))
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                pass


class Moderation(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._clear_locks: set[int] = set()

    async def _record(self, ctx: commands.Context, member: discord.Member, kind: str, reason: str):
        await self.bot.db.add_infraction(ctx.guild.id, member.id, ctx.author.id, kind, reason)
        await send_modlog(self.bot, ctx.guild, f"Sanction : {kind}",
                          f"Membre : {member.mention} (`{member.id}`)\nModérateur : {ctx.author.mention}\nMotif : {reason}")

    async def _prepare_dm(self, user: discord.User):
        """Ouvre le canal privé avant une sanction qui retire le serveur commun."""
        try:
            return await user.create_dm()
        except (discord.Forbidden, discord.HTTPException) as error:
            logging.warning("Impossible de préparer le MP de %s : %s", user.id, error)
            return None

    async def _notify_dm(self, user: discord.User, guild: discord.Guild, action: str, reason: str, channel=None):
        try:
            channel = channel or await user.create_dm()
            await channel.send(
                f"Vous avez été {action} du serveur **{guild.name}**.\n"
                f"Raison : {reason}",
                allowed_mentions=discord.AllowedMentions.none(),
            )
        except (discord.Forbidden, discord.HTTPException) as error:
            logging.warning("Échec du MP de sanction à %s : %s", user.id, error)

    @commands.command(name="sync")
    @commands.guild_only()
    @permission_level(7)
    @commands.bot_has_permissions(manage_channels=True)
    async def sync_permissions(self, ctx: commands.Context, *, target: str = ""):
        """Synchronise les permissions d'un salon avec sa catégorie."""
        guild = ctx.guild
        target = target.strip()

        supported = (discord.TextChannel, discord.VoiceChannel,
                     discord.StageChannel, discord.ForumChannel)
        if not target:
            channel = ctx.channel
            if not isinstance(channel, supported):
                await ctx.send(view=V2Panel("Synchronisation impossible", "Ce salon ne prend pas en charge la synchronisation des permissions. Choisis un salon textuel ou vocal compatible."))
                return
            channels = [channel]
            scope = channel.mention
        elif target.lower() == "all":
            channels = [
                channel for channel in guild.channels
                if isinstance(channel, supported)
                and channel.category is not None
                and not channel.permissions_synced
            ]
            scope = "tous les salons ayant une catégorie"
        else:
            cleaned = target.strip("<#>")
            category = None
            if cleaned.isdigit():
                candidate = guild.get_channel(int(cleaned))
                if isinstance(candidate, discord.CategoryChannel):
                    category = candidate
            if category is None:
                category = discord.utils.find(
                    lambda item: item.name.casefold() == target.lstrip("#").casefold(),
                    guild.categories
                )
            if category is not None:
                channels = [
                    channel for channel in category.channels
                    if isinstance(channel, supported) and not channel.permissions_synced
                ]
                scope = f"la catégorie {category.name}"
            else:
                channel = guild.get_channel(int(cleaned)) if cleaned.isdigit() else None
                if channel is None:
                    channel = discord.utils.find(
                        lambda item: item.name.casefold() == target.lstrip("#").casefold(),
                        guild.channels
                    )
                if not isinstance(channel, supported):
                    await ctx.send(view=V2Panel("Salon ou catégorie introuvable", "Utilise `+sync` pour synchroniser le salon actuel, `+sync all` pour tout le serveur, `+sync #salon` pour un salon précis ou `+sync nom-de-catégorie` pour une catégorie."))
                    return
                channels = [channel]
                scope = channel.mention

        if not channels:
            await ctx.send(view=V2Panel("Aucune modification nécessaire", f"Aucune synchronisation n’était nécessaire dans {scope}. Les permissions sont déjà identiques ou aucun salon compatible n’a été trouvé."))
            return

        synced = failed = 0
        for channel in channels:
            try:
                await channel.edit(
                    sync_permissions=True,
                    reason=f"Synchronisation des permissions demandée par {ctx.author} ({ctx.author.id})"
                )
                synced += 1
            except (discord.Forbidden, discord.HTTPException, TypeError):
                failed += 1

        await ctx.send(view=V2Panel(
            "Synchronisation terminée",
            f"Cible : {scope}\nSalons synchronisés : **{synced}**\nÉchecs : **{failed}**"
        ))

    @commands.command(name="warn", aliases=["avert"])
    @permission_level(4)
    @commands.guild_only()
    async def warn(self, ctx: commands.Context, member: discord.Member, *, reason: str = "Aucun motif fourni"):
        await self._record(ctx, member, "Avertissement", reason)
        try:
            await member.send(view=V2Panel("Avertissement", f"Tu as reçu un avertissement sur **{ctx.guild.name}**.\nMotif : {reason}"))
        except discord.HTTPException:
            pass
        await ctx.send(view=V2Panel("Avertissement ajouté", f"{member.mention} a reçu un avertissement.\nMotif : {reason}"))

    @commands.command(name="warnings", aliases=["avertissements", "sanctions"])
    @permission_level(3)
    @commands.guild_only()
    async def warnings(self, ctx: commands.Context, member: discord.Member):
        rows = await self.bot.db.get_infractions(ctx.guild.id, member.id)
        if not rows:
            body = f"Aucune sanction enregistrée pour {member.mention}."
        else:
            lines = [f"**#{r['id']} · {r['kind']}** — {r['reason']}\n<text>Modérateur : <@{r['moderator_id']}> · {r['created_at']}</text>" for r in rows]
            body = f"Historique de {member.mention}\n\n" + "\n\n".join(lines)
        await ctx.send(view=V2Panel("Historique des sanctions", body))

    @commands.command(name="clearwarnings", aliases=["clearwarns"])
    @permission_level(7)
    @commands.guild_only()
    async def clearwarnings(self, ctx: commands.Context, member: discord.Member):
        count = await self.bot.db.clear_infractions(ctx.guild.id, member.id)
        await ctx.send(view=V2Panel("Historique mis à jour", f"Le dossier de {member.mention} a été mis à jour : **{count} sanction(s)** ont été désactivées."))

    @commands.command(name="kick")
    @permission_level(4)
    @commands.guild_only()
    @commands.bot_has_permissions(kick_members=True)
    async def kick(self, ctx: commands.Context, member: discord.Member, *, reason: str = "Aucun motif fourni"):
        if member == ctx.author or member.top_role >= ctx.author.top_role:
            await ctx.send(view=V2Panel("Action refusée", "Tu n’as pas le droit d’expulser ce membre. Vérifie la hiérarchie des rôles et tes permissions."))
            return
        await self._notify_dm(member, ctx.guild, "expulsé", reason)
        await member.kick(reason=f"{ctx.author} : {reason}")
        await self._record(ctx, member, "Expulsion", reason)
        await ctx.send(view=V2Panel("Membre expulsé", f"{member} a été expulsé.\nMotif : {reason}"))

    @commands.command(name="ban")
    @permission_level(7)
    @commands.guild_only()
    @commands.bot_has_permissions(ban_members=True)
    async def ban(self, ctx: commands.Context, *, arguments: str = ""):
        """Bannit un membre mentionné ou l'auteur du message auquel la commande répond."""
        member = None
        reason = "Aucun motif fourni"

        parts = arguments.split(maxsplit=1) if arguments.strip() else []
        if parts:
            try:
                member = await commands.MemberConverter().convert(ctx, parts[0])
                if len(parts) > 1:
                    reason = parts[1]
            except commands.MemberNotFound:
                if ctx.message.reference is None:
                    await ctx.send(view=V2Panel("Utilisation", f"Pour bannir un membre, utilise `{ctx.prefix}ban @membre [motif]`. Tu peux aussi répondre à l’un de ses messages avec `{ctx.prefix}ban [motif]`. Le motif est facultatif."))
                    return
                reason = arguments

        if member is None:
            reference = ctx.message.reference
            if reference is None or reference.message_id is None:
                await ctx.send(view=V2Panel("Membre manquant", f"Mentionne le membre à bannir, ou réponds à l’un de ses messages avec `{ctx.prefix}ban`."))
                return
            try:
                replied_message = reference.resolved
                if not isinstance(replied_message, discord.Message):
                    replied_message = await ctx.channel.fetch_message(reference.message_id)
                if replied_message.guild is None or replied_message.guild.id != ctx.guild.id:
                    await ctx.send(view=V2Panel("Message invalide", "Le message auquel tu réponds ne provient pas de ce serveur. Réponds à un message publié ici ou mentionne directement le membre."))
                    return
                member = replied_message.author
                if not isinstance(member, discord.Member):
                    member = ctx.guild.get_member(member.id) or await ctx.guild.fetch_member(member.id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                await ctx.send(view=V2Panel("Membre introuvable", "Je n’arrive pas à identifier l’auteur du message. Mentionne directement le membre à bannir, puis réessaie."))
                return

        if member.bot or member == ctx.author or member.id == ctx.guild.owner_id:
            await ctx.send(view=V2Panel("Action refusée", "Tu ne peux pas bannir ce membre. Vérifie ton niveau d’accès et la hiérarchie des rôles."))
            return
        if member.top_role >= ctx.author.top_role and ctx.author.id != ctx.guild.owner_id:
            await ctx.send(view=V2Panel("Action refusée", "Tu ne peux pas bannir un membre dont le rôle est au même niveau ou au-dessus du tien."))
            return
        if member.top_role >= ctx.guild.me.top_role:
            await ctx.send(view=V2Panel("Action refusée", "Le rôle le plus élevé du bot doit être placé au-dessus de celui de ce membre pour autoriser le bannissement."))
            return

        await self._notify_dm(member, ctx.guild, "banni", reason)
        await member.ban(reason=f"{ctx.author} : {reason}", delete_message_seconds=0)
        await self._record(ctx, member, "Bannissement", reason)
        await ctx.send(view=V2Panel("Membre banni", f"{member} a été banni.\nMotif : {reason}"))



    @commands.command(name="banlist")
    @permission_level(7)
    @commands.guild_only()
    @commands.bot_has_permissions(ban_members=True)
    async def banlist(self, ctx: commands.Context):
        """Affiche la liste des utilisateurs bannis du serveur."""
        try:
            entries = [entry async for entry in ctx.guild.bans(limit=None)]
        except (discord.Forbidden, discord.HTTPException):
            await ctx.send(view=V2Panel("Erreur", "Je n’arrive pas à consulter les bannissements. Vérifie que le bot possède la permission **Bannir des membres**."))
            return
        entries.sort(key=lambda entry: (str(entry.user).lower(), entry.user.id))
        if not entries:
            await ctx.send(view=V2Panel("Liste des bannissements", "La liste des bannissements est vide. Aucun utilisateur n’est actuellement banni de ce serveur."))
            return
        view = BanListView(ctx, entries)
        view.message = await ctx.send(view=view)

    @commands.command(name="unban")
    @permission_level(7)
    @commands.guild_only()
    @commands.bot_has_permissions(ban_members=True)
    async def unban(self, ctx: commands.Context, user_id: int, *, reason: str = "Aucun motif fourni"):
        user = await self.bot.fetch_user(user_id)
        await self._notify_dm(user, ctx.guild, "va être débanni", reason)
        await ctx.guild.unban(user, reason=f"{ctx.author} : {reason}")
        await send_modlog(self.bot, ctx.guild, "Débannissement", f"Utilisateur : {user} (`{user.id}`)\nModérateur : {ctx.author.mention}\nMotif : {reason}")
        await ctx.send(view=V2Panel("Débannissement effectué", f"Le bannissement de {user} a été levé. Il peut de nouveau rejoindre le serveur."))

    @commands.command(name="banall")
    @commands.guild_only()
    @commands.bot_has_permissions(ban_members=True)
    async def banall(self, ctx: commands.Context):
        """Bannit les membres du serveur après confirmation."""
        is_buyer = await self.bot.is_owner(ctx.author)
        is_owner = await self.bot.db.is_trusted(ctx.guild.id, ctx.author.id)
        if not (is_buyer or is_owner):
            await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au Buyer et aux Owners du bot."))
            return
        try:
            members = [member async for member in ctx.guild.fetch_members(limit=None)]
        except (discord.Forbidden, discord.HTTPException):
            await ctx.send(view=V2Panel("Erreur", "Je ne peux pas charger la liste complète des membres. Active l’intent **Server Members** dans le portail développeur Discord et vérifie les permissions du bot."))
            return
        targets = []
        for member in members:
            if member.id in {ctx.guild.owner_id, ctx.author.id, self.bot.user.id} or member.bot:
                continue
            if await self.bot.is_owner(member) or await self.bot.db.is_trusted(ctx.guild.id, member.id):
                continue
            if member.top_role >= ctx.guild.me.top_role:
                continue
            targets.append(member)
        if not targets:
            await ctx.send(view=V2Panel("Aucun membre à bannir", "Aucun membre ne peut être banni avec les réglages actuels. Les autres membres sont protégés ou placés trop haut dans la hiérarchie du bot."))
            return
        view = BanAllConfirmView(ctx, targets)
        view.message = await ctx.send(view=view)

    @commands.command(name="unbanall")
    @commands.guild_only()
    @commands.bot_has_permissions(ban_members=True)
    async def unbanall(self, ctx: commands.Context):
        """Débannit tous les utilisateurs après confirmation."""
        is_buyer = await self.bot.is_owner(ctx.author)
        is_owner = await self.bot.db.is_trusted(ctx.guild.id, ctx.author.id)
        if not (is_buyer or is_owner):
            await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au Buyer et aux Owners du bot."))
            return
        try:
            entries = [entry async for entry in ctx.guild.bans(limit=None)]
        except (discord.Forbidden, discord.HTTPException):
            await ctx.send(view=V2Panel("Erreur", "Impossible de récupérer la liste des bannissements."))
            return
        if not entries:
            await ctx.send(view=V2Panel("Aucun bannissement", "Il n’y a aucun bannissement à retirer. La liste est déjà vide."))
            return
        view = UnbanAllConfirmView(ctx, entries)
        view.message = await ctx.send(view=view)


    @commands.command(
        name="clear",
        help="Supprime jusqu'à 1 000 messages. Syntaxe : +clear [membre] [nombre]. Exemple : +clear @membre 3. Sans nombre, la limite est de 1 000."
    )
    @permission_level(4)
    @commands.guild_only()
    @commands.bot_has_permissions(manage_messages=True, read_message_history=True)
    async def clear(self, ctx: commands.Context, *, target: str = ""):
        if ctx.channel.id in self._clear_locks:
            await ctx.send(view=V2Panel("Nettoyage déjà en cours", "Un nettoyage est déjà en cours dans ce salon. Attends sa fin avant d’en lancer un autre."))
            return

        # Le dernier argument numérique devient le nombre de messages à supprimer.
        # Le reste est converti en membre (mention, ID ou nom), si présent.
        target = target.strip()
        amount = 1000
        if target:
            parts = target.rsplit(None, 1)
            if parts[-1].isdigit():
                amount = int(parts[-1])
                target = parts[0] if len(parts) == 2 else ""
                if not 1 <= amount <= 1000:
                    await ctx.send(view=V2Panel("Nombre invalide", "Indique combien de messages supprimer. Le nombre doit être compris entre **1 et 1 000**."))
                    return

        if target.lower() == "badwords":
            await self.bot.db.connection.execute("DELETE FROM automod_words WHERE guild_id=?", (ctx.guild.id,))
            await self.bot.db.connection.commit()
            await ctx.send(view=V2Panel("Mots interdits", "La liste des mots interdits a été vidée."))
            return
        if target.lower() == "owner":
            if not await self.bot.is_owner(ctx.author):
                await ctx.send(view=V2Panel("Accès refusé", "Seul le Buyer peut supprimer tous les Owners."))
                return
            await self.bot.db.connection.execute("DELETE FROM trusted_users WHERE guild_id=?", (ctx.guild.id,))
            await self.bot.db.connection.commit()
            await ctx.send(view=V2Panel("Owners supprimés", "Le rang Owner a été retiré à tous les membres Trust de ce serveur. Le Buyer conserve ses accès."))
            return
        member = None
        if target:
            try:
                member = await commands.MemberConverter().convert(ctx, target)
            except commands.MemberNotFound:
                await ctx.send(view=V2Panel("Membre introuvable", f"Pour supprimer les messages d’un membre précis, utilise `{ctx.prefix}clear @membre`. Tu peux aussi indiquer son identifiant ou son nom. Sans membre, la commande nettoie le salon."))
                return

        self._clear_locks.add(ctx.channel.id)
        started_at = monotonic()
        try:
            # Supprime immédiatement le message qui lance la commande.
            try:
                await ctx.message.delete()
            except discord.HTTPException:
                pass

            # Recherche dans les 1 000 messages les plus récents.
            matched_messages = []
            async for message in ctx.channel.history(limit=1000, oldest_first=False):
                if message.id == ctx.message.id:
                    continue
                if member is not None and message.author.id != member.id:
                    continue
                matched_messages.append(message)
                if len(matched_messages) >= amount:
                    break

            deleted_count = 0
            if matched_messages:
                cutoff = discord.utils.utcnow() - timedelta(days=14)
                recent = [m for m in matched_messages if m.created_at > cutoff]
                old = [m for m in matched_messages if m.created_at <= cutoff]

                for offset in range(0, len(recent), 100):
                    batch = recent[offset:offset + 100]
                    if len(batch) == 1:
                        await batch[0].delete()
                        deleted_count += 1
                    elif batch:
                        await ctx.channel.delete_messages(batch)
                        deleted_count += len(batch)

                if old:
                    # Discord interdit le bulk-delete des messages de plus de 14 jours.
                    # Suppressions individuelles avec concurrence limitée.
                    semaphore = asyncio.Semaphore(5)

                    async def delete_old(message: discord.Message) -> bool:
                        async with semaphore:
                            try:
                                await message.delete()
                                return True
                            except discord.NotFound:
                                return False

                    results = await asyncio.gather(*(delete_old(message) for message in old))
                    deleted_count += sum(results)

            target_label = f" de **{discord.utils.escape_markdown(member.display_name)}**" if member else ""
            elapsed = max(0.0, monotonic() - started_at)
            elapsed_text = f"{elapsed:.1f}".replace(".", ",")
            noun = "message" if deleted_count == 1 else "messages"
            verb = "supprimé" if deleted_count == 1 else "supprimés"
            try:
                await send_modlog(
                    self.bot, ctx.guild, "Messages supprimés",
                    f"Salon : {ctx.channel.mention}\nModérateur : {ctx.author.mention}\nNombre : {deleted_count}{target_label}"
                )
            except Exception:
                logging.exception("Échec du journal de modération pour clear")

            result_message = await ctx.send(
                f"🗑️ **{deleted_count}** {noun}{target_label} {verb} en **{elapsed_text} s** "
                "(je n'en ai pas trouvé plus).",
                allowed_mentions=discord.AllowedMentions.none()
            )
            await result_message.delete(delay=5)
        except discord.Forbidden:
            await ctx.send(view=V2Panel("Permissions manquantes", "Pour supprimer les messages, le bot doit disposer des permissions **Gérer les messages** et **Lire l’historique des messages** dans ce salon."))
        except discord.HTTPException as error:
            logging.exception("Erreur Discord pendant clear")
            await ctx.send(view=V2Panel("Nettoyage interrompu", f"Discord a limité ou refusé l’opération (erreur {error.status}). Réessaie dans quelques instants."))
        except Exception:
            logging.exception("Erreur inattendue pendant clear")
            await ctx.send(view=V2Panel("Erreur du nettoyage", "Le nettoyage a rencontré un problème inattendu. Consulte les journaux du bot pour identifier l’erreur."))
        finally:
            self._clear_locks.discard(ctx.channel.id)

    @commands.command(name="nick")
    @permission_level(4)
    @commands.guild_only()
    @commands.bot_has_permissions(manage_nicknames=True)
    async def nick(self, ctx: commands.Context, member: discord.Member, *, nickname: str | None = None):
        if member.top_role >= ctx.author.top_role and ctx.author.id != ctx.guild.owner_id:
            await ctx.send(view=V2Panel("Action refusée", "Tu ne peux pas modifier le pseudo de ce membre."))
            return
        await member.edit(nick=nickname, reason=f"Pseudo modifié par {ctx.author}")
        await ctx.send(view=V2Panel("Pseudo modifié", f"Le pseudo de {member.mention} est maintenant **{nickname or member.name}**."))


    @commands.command(name="softban")
    @permission_level(7)
    @commands.guild_only()
    @commands.bot_has_permissions(ban_members=True)
    async def softban(self, ctx: commands.Context, member: discord.Member, *, reason: str = "Aucun motif fourni"):
        if member == ctx.author or member.top_role >= ctx.author.top_role or member.top_role >= ctx.guild.me.top_role:
            await ctx.send(view=V2Panel("Action refusée", "Le rôle du bot doit être placé au-dessus du membre ciblé pour effectuer cette action."))
            return
        await member.ban(reason=f"Softban par {ctx.author} : {reason}", delete_message_seconds=86400)
        await ctx.guild.unban(member, reason=f"Softban : {reason}")
        await self._record(ctx, member, "Softban", reason)
        await ctx.send(view=V2Panel("Softban effectué", f"{member} a été banni puis débanni. Ses messages des dernières 24 heures ont été supprimés."))

    @commands.command(name="hackban")
    @permission_level(8)
    @commands.guild_only()
    @commands.bot_has_permissions(ban_members=True)
    async def hackban(self, ctx: commands.Context, user_id: int, *, reason: str = "Aucun motif fourni"):
        user = await self.bot.fetch_user(user_id)
        await self._notify_dm(user, ctx.guild, "va être banni", reason)
        await ctx.guild.ban(user, reason=f"Hackban par {ctx.author} : {reason}", delete_message_seconds=0)
        await send_modlog(self.bot, ctx.guild, "Hackban", f"Utilisateur : {user} (`{user.id}`)\nModérateur : {ctx.author.mention}\nMotif : {reason}")
        await ctx.send(view=V2Panel("Hackban effectué", f"{user} (`{user.id}`) a été banni."))

    @commands.command(name="deafen")
    @permission_level(7)
    @commands.guild_only()
    async def deafen(self, ctx: commands.Context, member: discord.Member):
        if member.voice is None or member.top_role >= ctx.author.top_role or member.top_role >= ctx.guild.me.top_role:
            await ctx.send(view=V2Panel("Action refusée", "Ce membre doit être connecté à un salon vocal, et le rôle du bot doit être assez haut dans la hiérarchie pour agir sur lui."))
            return
        await member.edit(deafen=True, reason=f"Rendu sourd par {ctx.author}")
        await ctx.send(view=V2Panel("Membre rendu sourd", member.mention))

    @commands.command(name="undeafen")
    @permission_level(7)
    @commands.guild_only()
    async def undeafen(self, ctx: commands.Context, member: discord.Member):
        if member.voice is None or member.top_role >= ctx.author.top_role or member.top_role >= ctx.guild.me.top_role:
            await ctx.send(view=V2Panel("Action refusée", "Ce membre doit être connecté à un salon vocal, et le rôle du bot doit être assez haut dans la hiérarchie pour agir sur lui."))
            return
        await member.edit(deafen=False, reason=f"Rendu audible par {ctx.author}")
        await ctx.send(view=V2Panel("Sourdine vocale retirée", member.mention))

    @commands.command(name="voicekick")
    @permission_level(7)
    @commands.guild_only()
    async def voicekick(self, ctx: commands.Context, member: discord.Member):
        if member.voice is None or member.top_role >= ctx.author.top_role or member.top_role >= ctx.guild.me.top_role:
            await ctx.send(view=V2Panel("Action refusée", "Ce membre doit être connecté à un salon vocal, et le rôle du bot doit être assez haut dans la hiérarchie pour agir sur lui."))
            return
        await member.move_to(None, reason=f"Déconnecté du vocal par {ctx.author}")
        await ctx.send(view=V2Panel("Déconnexion vocale", f"{member.mention} a été déconnecté."))

    @commands.command(name="case")
    @permission_level(3)
    @commands.guild_only()
    async def case(self, ctx: commands.Context, case_id: int):
        assert self.bot.db.connection is not None
        async with self.bot.db.connection.execute(
            "SELECT * FROM infractions WHERE guild_id=? AND id=?", (ctx.guild.id, case_id)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            await ctx.send(view=V2Panel("Sanction introuvable", f"Aucun dossier numéro {case_id}."))
            return
        await ctx.send(view=V2Panel(f"Dossier #{case_id}",
            f"Membre : <@{row['user_id']}>\nType : **{row['kind']}**\nMotif : {row['reason']}\n"
            f"Modérateur : <@{row['moderator_id']}>\nDate : {row['created_at']}\nActive : {bool(row['active'])}"))


    @commands.command(name="warncount")
    @permission_level(3)
    @commands.guild_only()
    async def warncount(self, ctx: commands.Context, member: discord.Member):
        rows = await self.bot.db.get_infractions(ctx.guild.id, member.id, limit=100)
        active = sum(1 for row in rows if row["active"])
        await ctx.send(view=V2Panel("Nombre de sanctions", f"{member.mention} possède **{active}** sanction(s) active(s) dans le registre du bot."))

    @commands.command(name="unwarn")
    @permission_level(7)
    @commands.guild_only()
    async def unwarn(self, ctx: commands.Context, case_id: int):
        assert self.bot.db.connection is not None
        async with self.bot.db.connection.execute(
            "UPDATE infractions SET active=0 WHERE guild_id=? AND id=? AND active=1",
            (ctx.guild.id, case_id)) as cur:
            changed = cur.rowcount
        await self.bot.db.connection.commit()
        await ctx.send(view=V2Panel("Sanction mise à jour",
            f"Le dossier #{case_id} a été désactivé." if changed else f"Aucune sanction active trouvée pour le dossier #{case_id}."))


async def setup(bot: commands.Bot):
    await bot.add_cog(Moderation(bot))
