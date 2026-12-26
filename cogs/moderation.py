from __future__ import annotations

import discord
import logging
from datetime import timedelta
from discord.ext import commands

from core.modlog import send_modlog
from core.permissions import permission_level
from core.ui import V2Panel


class RaidBanConfirmView(discord.ui.View):
    def __init__(self, cog: "Moderation", ctx: commands.Context, targets: list[discord.Member], role: discord.Role):
        super().__init__(timeout=60)
        self.cog = cog
        self.ctx = ctx
        self.targets = targets
        self.role = role
        self.finished = False

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Seule la personne ayant lancé la commande peut confirmer.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Confirmer les bannissements", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.finished = True
        await interaction.response.defer()
        banned = 0
        failed = 0
        for member in self.targets:
            try:
                if member.id == self.ctx.guild.owner_id or member.bot:
                    continue
                if member.top_role >= self.ctx.guild.me.top_role:
                    failed += 1
                    continue
                if await self.cog.bot.db.is_trusted(self.ctx.guild.id, member.id):
                    continue
                await member.ban(reason=f"Bannissement d’urgence du rôle {self.role.name}, confirmé par {self.ctx.author} ({self.ctx.author.id})", delete_message_seconds=0)
                banned += 1
            except (discord.Forbidden, discord.HTTPException):
                failed += 1
        for child in self.children:
            child.disabled = True
        await interaction.edit_original_response(
            content=f"Bannissement du rôle **{self.role.name}** terminé. **{banned}** membre(s) banni(s), **{failed}** échec(s). Les bots, membres Trust, propriétaire et rôles supérieurs au bot sont exclus.",
            embed=None, view=self
        )

    @discord.ui.button(label="Annuler", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        self.finished = True
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(content="Procédure anti-raid annulée. Aucun bannissement effectué.", embed=None, view=self)

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True
        try:
            await self.message.edit(content="Confirmation expirée. Aucun bannissement effectué.", embed=None, view=self)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException, AttributeError):
            pass


class UnbanAllConfirmView(discord.ui.View):
    def __init__(self, ctx: commands.Context, entries: list):
        super().__init__(timeout=60)
        self.ctx = ctx
        self.entries = entries
        self.message = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Seule la personne ayant lancé la commande peut confirmer.", ephemeral=True)
            return False
        return True

    @discord.ui.button(label="Confirmer tous les débannissements", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        success = failed = 0
        for entry in self.entries:
            try:
                await self.ctx.guild.unban(entry.user, reason=f"Débannissement massif confirmé par {self.ctx.author} ({self.ctx.author.id})")
                success += 1
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                failed += 1
        for child in self.children:
            child.disabled = True
        await interaction.edit_original_response(content=f"Débannissement massif terminé : **{success}** utilisateur(s) débanni(s), **{failed}** échec(s).", embed=None, view=self)

    @discord.ui.button(label="Annuler", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        for child in self.children:
            child.disabled = True
        await interaction.response.edit_message(content="Débannissement massif annulé. Aucun utilisateur n'a été débanni.", embed=None, view=self)

    async def on_timeout(self):
        for child in self.children:
            child.disabled = True
        try:
            await self.message.edit(content="Confirmation expirée. Aucun utilisateur n'a été débanni.", embed=None, view=self)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException, AttributeError):
            pass


class Moderation(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self._clear_locks: set[int] = set()

    async def _record(self, ctx: commands.Context, member: discord.Member, kind: str, reason: str):
        await self.bot.db.add_infraction(ctx.guild.id, member.id, ctx.author.id, kind, reason)
        await send_modlog(self.bot, ctx.guild, f"Sanction : {kind}",
                          f"Membre : {member.mention} (`{member.id}`)\nModérateur : {ctx.author.mention}\nMotif : {reason}")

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
        await ctx.send(view=V2Panel("Historique mis à jour", f"{count} sanction(s) désactivée(s) pour {member.mention}."))

    @commands.command(name="kick")
    @permission_level(4)
    @commands.guild_only()
    @commands.bot_has_permissions(kick_members=True)
    async def kick(self, ctx: commands.Context, member: discord.Member, *, reason: str = "Aucun motif fourni"):
        if member == ctx.author or member.top_role >= ctx.author.top_role:
            await ctx.send(view=V2Panel("Action refusée", "Tu ne peux pas expulser ce membre."))
            return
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
                    await ctx.send(view=V2Panel("Utilisation", f"Utilise {ctx.prefix}ban @membre [motif], ou réponds au message du membre avec {ctx.prefix}ban [motif]."))
                    return
                reason = arguments

        if member is None:
            reference = ctx.message.reference
            if reference is None or reference.message_id is None:
                await ctx.send(view=V2Panel("Membre manquant", f"Mentionne un membre ou réponds à l'un de ses messages avec {ctx.prefix}ban."))
                return
            try:
                replied_message = reference.resolved
                if not isinstance(replied_message, discord.Message):
                    replied_message = await ctx.channel.fetch_message(reference.message_id)
                if replied_message.guild is None or replied_message.guild.id != ctx.guild.id:
                    await ctx.send(view=V2Panel("Message invalide", "Le message auquel tu réponds ne vient pas de ce serveur."))
                    return
                member = replied_message.author
                if not isinstance(member, discord.Member):
                    member = ctx.guild.get_member(member.id) or await ctx.guild.fetch_member(member.id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                await ctx.send(view=V2Panel("Membre introuvable", "Impossible de récupérer l'auteur du message auquel tu réponds."))
                return

        if member.bot or member == ctx.author or member.id == ctx.guild.owner_id:
            await ctx.send(view=V2Panel("Action refusée", "Tu ne peux pas bannir ce membre."))
            return
        if member.top_role >= ctx.author.top_role and ctx.author.id != ctx.guild.owner_id:
            await ctx.send(view=V2Panel("Action refusée", "Tu ne peux pas bannir un membre ayant un rôle égal ou supérieur au tien."))
            return
        if member.top_role >= ctx.guild.me.top_role:
            await ctx.send(view=V2Panel("Action refusée", "Le rôle du bot est trop bas pour bannir ce membre."))
            return

        await member.ban(reason=f"{ctx.author} : {reason}", delete_message_seconds=0)
        await self._record(ctx, member, "Bannissement", reason)
        await ctx.send(view=V2Panel("Membre banni", f"{member} a été banni.\\nMotif : {reason}"))


    @commands.command(name="banall")
    @commands.guild_only()
    @commands.bot_has_permissions(ban_members=True)
    async def banall(self, ctx: commands.Context, role: discord.Role):
        """Bannit les membres possédant le rôle indiqué, après confirmation."""
        if ctx.author.id != ctx.guild.owner_id and not await self.bot.is_owner(ctx.author):
            await ctx.send(view=V2Panel("Accès refusé", "Cette procédure d'urgence est réservée au propriétaire du serveur ou du bot."))
            return
        if role.is_default() or role.managed:
            await ctx.send(view=V2Panel("Rôle invalide", "Tu ne peux pas cibler @everyone ni un rôle géré par une intégration."))
            return
        if role >= ctx.guild.me.top_role:
            await ctx.send(view=V2Panel("Hiérarchie insuffisante", "Le rôle ciblé doit être inférieur au rôle le plus élevé du bot."))
            return

        targets = []
        try:
            async for member in ctx.guild.fetch_members(limit=None):
                if role not in member.roles or member.bot:
                    continue
                if member.id == ctx.guild.owner_id or member.top_role >= ctx.guild.me.top_role:
                    continue
                if await self.bot.db.is_trusted(ctx.guild.id, member.id):
                    continue
                targets.append(member)
        except (discord.Forbidden, discord.HTTPException):
            await ctx.send(view=V2Panel("Erreur de récupération", "Impossible de récupérer tous les membres. Vérifie l'intention Membres et réessaie. Aucun bannissement effectué."))
            return

        if not targets:
            await ctx.send(view=V2Panel("Aucun membre ciblé", f"Aucun membre bannissable ne possède le rôle {role.mention}. Aucun bannissement effectué."))
            return

        view = RaidBanConfirmView(self, ctx, targets, role)
        embed = discord.Embed(
            title="⚠️ Confirmation du bannissement par rôle",
            description=(
                f"Rôle ciblé : {role.mention} (`{role.id}`)\\n"
                f"**{len(targets)}** membre(s) possédant ce rôle seront bannis.\\n\\n"
                "Les bots, membres Trust, propriétaire du serveur et membres au-dessus de la hiérarchie du bot sont exclus.\\n"
                "**Cette action est irréversible. Vérifie soigneusement le rôle avant de confirmer.**"
            ),
            colour=discord.Colour.red()
        )
        message = await ctx.send(embed=embed, view=view)
        view.message = message

    @commands.command(name="unban")
    @permission_level(7)
    @commands.guild_only()
    @commands.bot_has_permissions(ban_members=True)
    async def unban(self, ctx: commands.Context, user_id: int, *, reason: str = "Aucun motif fourni"):
        user = await self.bot.fetch_user(user_id)
        await ctx.guild.unban(user, reason=f"{ctx.author} : {reason}")
        await send_modlog(self.bot, ctx.guild, "Débannissement", f"Utilisateur : {user} (`{user.id}`)\nModérateur : {ctx.author.mention}\nMotif : {reason}")
        await ctx.send(view=V2Panel("Débannissement effectué", f"{user} a été débanni."))

    @commands.command(name="unbanall")
    @commands.guild_only()
    @commands.bot_has_permissions(ban_members=True)
    async def unbanall(self, ctx: commands.Context):
        """Débannit tous les utilisateurs après confirmation."""
        if ctx.author.id != ctx.guild.owner_id and not await self.bot.is_owner(ctx.author):
            await ctx.send(view=V2Panel("Accès refusé", "Cette commande est réservée au propriétaire du serveur ou du bot."))
            return
        try:
            entries = [entry async for entry in ctx.guild.bans(limit=None)]
        except (discord.Forbidden, discord.HTTPException):
            await ctx.send(view=V2Panel("Erreur", "Impossible de récupérer la liste des bannissements."))
            return
        if not entries:
            await ctx.send(view=V2Panel("Aucun bannissement", "La liste des utilisateurs bannis est déjà vide."))
            return
        view = UnbanAllConfirmView(ctx, entries)
        embed = discord.Embed(
            title="⚠️ Confirmation du débannissement massif",
            description=(
                f"**{len(entries)}** utilisateur(s) seront débannis de ce serveur.\n\n"
                "Cette action retirera tous les bannissements Discord de ce serveur.\n"
                "**Vérifie soigneusement avant de confirmer.**"
            ),
            colour=discord.Colour.orange()
        )
        view.message = await ctx.send(embed=embed, view=view)


    @commands.command(
        name="clear",
        help="Supprime le nombre de messages indiqué dans le salon actuel. Syntaxe : clear [membre] <nombre>. Si un membre est précisé, seuls ses messages sont supprimés."
    )
    @permission_level(4)
    @commands.guild_only()
    @commands.bot_has_permissions(manage_messages=True, read_message_history=True)
    async def clear(self, ctx: commands.Context, *, arguments: str):
        if ctx.channel.id in self._clear_locks:
            await ctx.send(view=V2Panel("Nettoyage déjà en cours", "Un nettoyage est déjà lancé dans ce salon. Attends qu'il se termine."))
            return

        parts = arguments.split()
        member = None
        if len(parts) == 1:
            amount_text = parts[0]
        elif len(parts) == 2:
            try:
                member = await commands.MemberConverter().convert(ctx, parts[0])
            except commands.MemberNotFound:
                await ctx.send(view=V2Panel("Utilisation", f"Utilise {ctx.prefix}clear [membre] <nombre>."))
                return
            amount_text = parts[1]
        else:
            await ctx.send(view=V2Panel("Utilisation", f"Utilise {ctx.prefix}clear [membre] <nombre>."))
            return

        try:
            amount = int(amount_text)
        except ValueError:
            await ctx.send(view=V2Panel("Quantité invalide", "Le dernier argument doit être un nombre."))
            return
        if not 1 <= amount <= 1000:
            await ctx.send(view=V2Panel("Quantité invalide", "Choisis un nombre entre 1 et 1000."))
            return

        self._clear_locks.add(ctx.channel.id)
        try:
            # Supprime immédiatement le message qui lance la commande.
            try:
                await ctx.message.delete()
            except discord.HTTPException:
                pass

            # Aucun message de progression : la confirmation est envoyée uniquement à la fin.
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
                recent = [m for m in matched_messages if (discord.utils.utcnow() - m.created_at).days < 14]
                old = [m for m in matched_messages if (discord.utils.utcnow() - m.created_at).days >= 14]

                for offset in range(0, len(recent), 100):
                    batch = recent[offset:offset + 100]
                    if len(batch) == 1:
                        await batch[0].delete()
                        deleted_count += 1
                    elif batch:
                        await ctx.channel.delete_messages(batch)
                        deleted_count += len(batch)

                for message in old:
                    await message.delete()
                    deleted_count += 1

            target = f" de {member.display_name}" if member else ""
            try:
                await send_modlog(
                    self.bot, ctx.guild, "Messages supprimés",
                    f"Salon : {ctx.channel.mention}\\nModérateur : {ctx.author.mention}\\nNombre : {deleted_count}{target}"
                )
            except Exception:
                logging.exception("Échec du journal de modération pour clear")

            result_message = await ctx.send(
                view=V2Panel(
                    "Nettoyage effectué",
                    f"**{deleted_count}** message(s){target} supprimé(s).\\nRecherche limitée aux 1 000 messages les plus récents."
                ),
                allowed_mentions=discord.AllowedMentions.none()
            )
            await result_message.delete(delay=5)
        except discord.Forbidden:
            await ctx.send(view=V2Panel("Permissions manquantes", "Le bot doit avoir **Gérer les messages** et **Lire l’historique des messages** dans ce salon."))
        except discord.HTTPException as error:
            logging.exception("Erreur Discord pendant clear")
            await ctx.send(view=V2Panel("Nettoyage interrompu", f"Discord a limité ou refusé l’opération (erreur {error.status}). Réessaie dans quelques instants."))
        except Exception:
            logging.exception("Erreur inattendue pendant clear")
            await ctx.send(view=V2Panel("Erreur du nettoyage", "Une erreur inattendue est survenue. Consulte les journaux du bot."))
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
        await ctx.send(view=V2Panel("Pseudo modifié", f"Nouveau pseudo : **{nickname or member.name}**"))


    @commands.command(name="softban")
    @permission_level(7)
    @commands.guild_only()
    @commands.bot_has_permissions(ban_members=True)
    async def softban(self, ctx: commands.Context, member: discord.Member, *, reason: str = "Aucun motif fourni"):
        if member == ctx.author or member.top_role >= ctx.author.top_role or member.top_role >= ctx.guild.me.top_role:
            await ctx.send(view=V2Panel("Action refusée", "Hiérarchie de rôles insuffisante."))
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
        await ctx.guild.ban(user, reason=f"Hackban par {ctx.author} : {reason}", delete_message_seconds=0)
        await send_modlog(self.bot, ctx.guild, "Hackban", f"Utilisateur : {user} (`{user.id}`)\\nModérateur : {ctx.author.mention}\\nMotif : {reason}")
        await ctx.send(view=V2Panel("Hackban effectué", f"{user} (`{user.id}`) a été banni."))

    @commands.command(name="deafen")
    @permission_level(7)
    @commands.guild_only()
    async def deafen(self, ctx: commands.Context, member: discord.Member):
        if member.voice is None or member.top_role >= ctx.author.top_role or member.top_role >= ctx.guild.me.top_role:
            await ctx.send(view=V2Panel("Action refusée", "Membre non connecté ou hiérarchie insuffisante."))
            return
        await member.edit(deafen=True, reason=f"Rendu sourd par {ctx.author}")
        await ctx.send(view=V2Panel("Membre rendu sourd", member.mention))

    @commands.command(name="undeafen")
    @permission_level(7)
    @commands.guild_only()
    async def undeafen(self, ctx: commands.Context, member: discord.Member):
        if member.voice is None or member.top_role >= ctx.author.top_role or member.top_role >= ctx.guild.me.top_role:
            await ctx.send(view=V2Panel("Action refusée", "Membre non connecté ou hiérarchie insuffisante."))
            return
        await member.edit(deafen=False, reason=f"Rendu audible par {ctx.author}")
        await ctx.send(view=V2Panel("Sourdine vocale retirée", member.mention))

    @commands.command(name="voicekick")
    @permission_level(7)
    @commands.guild_only()
    async def voicekick(self, ctx: commands.Context, member: discord.Member):
        if member.voice is None or member.top_role >= ctx.author.top_role or member.top_role >= ctx.guild.me.top_role:
            await ctx.send(view=V2Panel("Action refusée", "Membre non connecté ou hiérarchie insuffisante."))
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
            f"Membre : <@{row['user_id']}>\\nType : **{row['kind']}**\\nMotif : {row['reason']}\\n"
            f"Modérateur : <@{row['moderator_id']}>\\nDate : {row['created_at']}\\nActive : {bool(row['active'])}"))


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
