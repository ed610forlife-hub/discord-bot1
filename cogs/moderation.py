from __future__ import annotations

import discord
import logging
from discord.ext import commands

from core.modlog import send_modlog
from core.permissions import permission_level
from core.ui import V2Panel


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
    async def ban(self, ctx: commands.Context, member: discord.Member, *, reason: str = "Aucun motif fourni"):
        if member == ctx.author or member.top_role >= ctx.author.top_role:
            await ctx.send(view=V2Panel("Action refusée", "Tu ne peux pas bannir ce membre."))
            return
        await member.ban(reason=f"{ctx.author} : {reason}", delete_message_seconds=0)
        await self._record(ctx, member, "Bannissement", reason)
        await ctx.send(view=V2Panel("Membre banni", f"{member} a été banni.\nMotif : {reason}"))

    @commands.command(name="unban")
    @permission_level(7)
    @commands.guild_only()
    @commands.bot_has_permissions(ban_members=True)
    async def unban(self, ctx: commands.Context, user_id: int, *, reason: str = "Aucun motif fourni"):
        user = await self.bot.fetch_user(user_id)
        await ctx.guild.unban(user, reason=f"{ctx.author} : {reason}")
        await send_modlog(self.bot, ctx.guild, "Débannissement", f"Utilisateur : {user} (`{user.id}`)\nModérateur : {ctx.author.mention}\nMotif : {reason}")
        await ctx.send(view=V2Panel("Débannissement effectué", f"{user} a été débanni."))

    @commands.command(name="tempmute", aliases=["timeout"])
    @permission_level(3)
    @commands.guild_only()
    @commands.bot_has_permissions(moderate_members=True)
    async def tempmute(self, ctx: commands.Context, member: discord.Member, minutes: int, *, reason: str = "Aucun motif fourni"):
        if not 1 <= minutes <= 40320:
            await ctx.send(view=V2Panel("Durée invalide", "La durée doit être comprise entre 1 minute et 28 jours."))
            return
        if member == ctx.author or member.top_role >= ctx.author.top_role:
            await ctx.send(view=V2Panel("Action refusée", "Tu ne peux pas mettre ce membre en sourdine."))
            return
        from datetime import timedelta
        await member.timeout(timedelta(minutes=minutes), reason=f"{ctx.author} : {reason}")
        await self._record(ctx, member, "Timeout", f"{minutes} min · {reason}")
        await ctx.send(view=V2Panel("Membre mis en sourdine", f"{member.mention} pendant **{minutes} minute(s)**.\nMotif : {reason}"))

    @commands.command(name="unmute", aliases=["untimeout"])
    @permission_level(3)
    @commands.guild_only()
    @commands.bot_has_permissions(moderate_members=True)
    async def unmute(self, ctx: commands.Context, member: discord.Member, *, reason: str = "Aucun motif fourni"):
        if member.top_role >= ctx.author.top_role and ctx.author.id != ctx.guild.owner_id:
            await ctx.send(view=V2Panel("Action refusée", "Tu ne peux pas retirer le timeout de ce membre."))
            return
        await member.timeout(None, reason=f"{ctx.author} : {reason}")
        await send_modlog(self.bot, ctx.guild, "Timeout retiré", f"Membre : {member.mention}\nModérateur : {ctx.author.mention}\nMotif : {reason}")
        await ctx.send(view=V2Panel("Timeout retiré", f"Le timeout de {member.mention} a été retiré."))

    @commands.command(
        name="clear",
        help="Supprime le nombre de messages indiqué dans le salon actuel. Syntaxe : clear [membre] <nombre>. Si un membre est précisé, seuls ses messages sont supprimés."
    )
    @permission_level(4)
    @commands.guild_only()
    @commands.bot_has_permissions(manage_messages=True, read_message_history=True)
    async def clear(self, ctx: commands.Context, *, arguments: str):
        # Évite plusieurs nettoyages simultanés dans le même salon.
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
        progress = None
        try:
            # Accuse réception immédiatement : parcourir un historique énorme déclenchait
            # des limitations de débit Discord et donnait l'impression que la commande était morte.
            progress = await ctx.send(view=V2Panel("Nettoyage en cours", "Recherche des messages à supprimer…"))
            try:
                await ctx.message.delete()
            except discord.HTTPException:
                pass

            matched_messages = []
            async for message in ctx.channel.history(limit=2000, oldest_first=False):
                if message.id in {ctx.message.id, progress.id}:
                    continue
                if member is not None and message.author.id != member.id:
                    continue
                matched_messages.append(message)
                if len(matched_messages) >= amount:
                    break

            deleted_count = 0
            if matched_messages:
                # Bulk delete par lots récents; les messages de plus de 14 jours sont supprimés individuellement.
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

            target = f" de {member.mention}" if member else ""
            try:
                await send_modlog(
                    self.bot, ctx.guild, "Messages supprimés",
                    f"Salon : {ctx.channel.mention}\\nModérateur : {ctx.author.mention}\\nNombre : {deleted_count}{target}"
                )
            except Exception:
                logging.exception("Échec du journal de modération pour clear")

            await progress.edit(view=V2Panel(
                "Nettoyage effectué",
                f"**{deleted_count}** message(s){target} supprimé(s).\\nRecherche limitée aux 2 000 messages les plus récents."
            ))
        except discord.Forbidden:
            panel = V2Panel("Permissions manquantes", "Le bot doit avoir **Gérer les messages** et **Lire l’historique des messages** dans ce salon.")
            try:
                if progress:
                    await progress.edit(view=panel)
                else:
                    await ctx.send(view=panel)
            except discord.NotFound:
                await ctx.send(view=panel)
        except discord.HTTPException as error:
            logging.exception("Erreur Discord pendant clear")
            panel = V2Panel("Nettoyage interrompu", f"Discord a limité ou refusé l’opération (erreur {error.status}). Réessaie dans quelques instants.")
            try:
                if progress:
                    await progress.edit(view=panel)
                else:
                    await ctx.send(view=panel)
            except discord.NotFound:
                await ctx.send(view=panel)
        except Exception:
            logging.exception("Erreur inattendue pendant clear")
            panel = V2Panel("Erreur du nettoyage", "Une erreur inattendue est survenue. Consulte les journaux du bot.")
            try:
                if progress:
                    await progress.edit(view=panel)
                else:
                    await ctx.send(view=panel)
            except discord.NotFound:
                await ctx.send(view=panel)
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
