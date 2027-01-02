from __future__ import annotations

import json
import asyncio
import discord
from discord.ext import commands

from core.permissions import permission_level
from core.ui import V2Panel



class BackupRenameModal(discord.ui.Modal, title="Renommer la sauvegarde"):
    new_name = discord.ui.TextInput(label="Nouveau nom", placeholder="Nom de la sauvegarde", max_length=80)

    def __init__(self, cog, ctx, current_name):
        super().__init__()
        self.cog = cog
        self.ctx = ctx
        self.new_name.default = current_name

    async def on_submit(self, interaction: discord.Interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Ce panneau ne t'appartient pas.", ephemeral=True)
            return
        name = self.new_name.value.strip()
        if not name:
            await interaction.response.send_message("Le nom ne peut pas être vide.", ephemeral=True)
            return
        async with self.cog.bot.db.connection.execute(
            "SELECT backup_json FROM guild_backups WHERE guild_id=0"
        ) as cur:
            row = await cur.fetchone()
        if not row:
            await interaction.response.send_message("La sauvegarde n'existe plus.", ephemeral=True)
            return
        data = json.loads(row["backup_json"])
        data["backup_name"] = name
        await self.cog.bot.db.connection.execute(
            "UPDATE guild_backups SET backup_json=? WHERE guild_id=0",
            (json.dumps(data, ensure_ascii=False, indent=2),)
        )
        await self.cog.bot.db.connection.commit()
        await interaction.response.send_message(view=BackupPanel(self.cog, self.ctx, data, "Nom de sauvegarde modifié."))


class BackupPanel(discord.ui.LayoutView):
    def __init__(self, cog, ctx, data, notice=""):
        super().__init__(timeout=300)
        self.cog = cog
        self.ctx = ctx
        self.data = data
        self.selected = False

        container = discord.ui.Container(accent_colour=discord.Colour.from_rgb(88, 101, 242))
        container.add_item(discord.ui.TextDisplay("**Importer une sauvegarde**\nSélectionne un fichier JSON créé par le bot pour consulter son contenu avant de lancer la restauration."))
        container.add_item(discord.ui.Separator())
        intro = (
            "Une sauvegarde centrale est disponible pour ce serveur.\n"
            "Sélectionne-la pour consulter son contenu, puis choisis de la restaurer, de la renommer ou de la supprimer."
        )
        if notice:
            intro = f"**{discord.utils.escape_markdown(notice)}**\n\n" + intro
        container.add_item(discord.ui.TextDisplay(intro))

        name = discord.utils.escape_markdown(str(data.get("backup_name") or data.get("guild_name") or "Sauvegarde sans nom"))
        self.file_select = discord.ui.Select(
            placeholder="Choisir une sauvegarde enregistrée",
            min_values=1,
            max_values=1,
            options=[
                discord.SelectOption(
                    label=name[:100],
                    description=f"Serveur : {str(data.get('guild_name', 'Inconnu'))[:100]}",
                    value="backup"
                )
            ]
        )
        self.file_select.callback = self.select_backup
        select_row = discord.ui.ActionRow()
        select_row.add_item(self.file_select)
        container.add_item(select_row)

        self.details = discord.ui.TextDisplay(
            "**Aucune sauvegarde sélectionnée.**\nSélectionne le fichier dans la liste pour consulter les détails avant de le restaurer ou de le gérer."
        )
        container.add_item(self.details)

        row = discord.ui.ActionRow()
        self.load_button = discord.ui.Button(label="Charger", style=discord.ButtonStyle.success, disabled=True)
        self.rename_button = discord.ui.Button(label="Renommer", style=discord.ButtonStyle.secondary, disabled=True)
        self.delete_button = discord.ui.Button(label="Supprimer", style=discord.ButtonStyle.danger, disabled=True)
        close_button = discord.ui.Button(label="Fermer", style=discord.ButtonStyle.secondary)
        self.load_button.callback = self.load_backup
        self.rename_button.callback = self.rename_backup
        self.delete_button.callback = self.delete_backup
        close_button.callback = self.close_panel
        row.add_item(self.load_button)
        row.add_item(self.rename_button)
        row.add_item(self.delete_button)
        row.add_item(close_button)
        container.add_item(row)
        self.add_item(container)

    async def _authorized(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Ce panneau appartient à la personne qui a lancé +backup.", ephemeral=True)
            return False
        return True

    async def select_backup(self, interaction: discord.Interaction):
        if not await self._authorized(interaction):
            return
        self.selected = True
        name = discord.utils.escape_markdown(str(self.data.get("backup_name") or self.data.get("guild_name") or "Sauvegarde sans nom"))
        source = discord.utils.escape_markdown(str(self.data.get("guild_name", "Inconnu")))
        self.details.content = (
            f"**Sauvegarde sélectionnée :** {name}\n"
            f"**Serveur source :** {source}\n"
            f"**Rôles :** {len(self.data.get('roles', []))}\n"
            f"**Catégories :** {len(self.data.get('categories', []))}\n"
            f"**Salons textuels :** {len(self.data.get('text_channels', []))}\n"
            f"**Salons vocaux :** {len(self.data.get('voice_channels', []))}"
        )
        self.load_button.disabled = False
        self.rename_button.disabled = False
        self.delete_button.disabled = False
        await interaction.response.edit_message(view=self)

    async def load_backup(self, interaction: discord.Interaction):
        if not await self._authorized(interaction):
            return
        if not self.selected:
            await interaction.response.send_message("Choisis d'abord une sauvegarde.", ephemeral=True)
            return
        await interaction.response.send_message(view=BackupConfirmPanel(self.cog, self.ctx, self.data))

    async def rename_backup(self, interaction: discord.Interaction):
        if not await self._authorized(interaction):
            return
        if not self.selected:
            await interaction.response.send_message("Choisis d'abord une sauvegarde.", ephemeral=True)
            return
        await interaction.response.send_modal(BackupRenameModal(self.cog, self.ctx, self.data.get("backup_name") or self.data.get("guild_name", "Sauvegarde")))

    async def delete_backup(self, interaction: discord.Interaction):
        if not await self._authorized(interaction):
            return
        if not self.selected:
            await interaction.response.send_message("Choisis d'abord une sauvegarde.", ephemeral=True)
            return
        await interaction.response.send_message(view=BackupDeleteConfirmPanel(self.cog, self.ctx))

    async def close_panel(self, interaction: discord.Interaction):
        if not await self._authorized(interaction):
            return
        await interaction.response.edit_message(view=V2Panel("Importateur fermé", "Le panneau de sauvegarde est fermé. Aucune autre action ne sera effectuée depuis cette fenêtre."))


class BackupConfirmPanel(discord.ui.LayoutView):
    def __init__(self, cog, ctx, data):
        super().__init__(timeout=90)
        self.cog, self.ctx, self.data = cog, ctx, data
        container = discord.ui.Container(accent_colour=discord.Colour.from_rgb(88, 101, 242))
        container.add_item(discord.ui.TextDisplay(
            "**Confirmer le chargement**\\nCette action supprime les salons, catégories et rôles actuels que le bot peut gérer, puis recrée ceux de la sauvegarde. Les messages et l'historique ne sont pas sauvegardés. Les permissions individuelles et dérogations sont restaurées lorsque leurs rôles ou membres sont retrouvés."
        ))
        row = discord.ui.ActionRow()
        confirm = discord.ui.Button(label="Confirmer le chargement", style=discord.ButtonStyle.danger)
        cancel = discord.ui.Button(label="Annuler", style=discord.ButtonStyle.secondary)
        confirm.callback = self.confirm
        cancel.callback = self.cancel
        row.add_item(confirm)
        row.add_item(cancel)
        container.add_item(row)
        self.add_item(container)

    async def confirm(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Ce panneau ne t'appartient pas.", ephemeral=True)
            return
        await interaction.response.edit_message(view=V2Panel("Restauration en cours", "La restauration a démarré. Les rôles, catégories et salons vont être recréés à partir de cette sauvegarde."))
        await self.cog._replace_server(self.ctx, self.data)

    async def cancel(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Ce panneau ne t'appartient pas.", ephemeral=True)
            return
        await interaction.response.edit_message(view=V2Panel("Chargement annulé", "La restauration a été annulée avant toute modification. Ton serveur reste inchangé."))


class BackupDeleteConfirmPanel(discord.ui.LayoutView):
    def __init__(self, cog, ctx):
        super().__init__(timeout=60)
        self.cog, self.ctx = cog, ctx
        container = discord.ui.Container(accent_colour=discord.Colour.from_rgb(88, 101, 242))
        container.add_item(discord.ui.TextDisplay("**Supprimer définitivement cette sauvegarde ?**\\nLe fichier sera effacé et ne pourra plus être utilisé pour restaurer un serveur. Cette action est irréversible."))
        row = discord.ui.ActionRow()
        confirm = discord.ui.Button(label="Supprimer définitivement", style=discord.ButtonStyle.danger)
        cancel = discord.ui.Button(label="Annuler", style=discord.ButtonStyle.secondary)
        confirm.callback = self.confirm
        cancel.callback = self.cancel
        row.add_item(confirm)
        row.add_item(cancel)
        container.add_item(row)
        self.add_item(container)

    async def confirm(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Ce panneau ne t'appartient pas.", ephemeral=True)
            return
        await self.cog.bot.db.connection.execute("DELETE FROM guild_backups WHERE guild_id=0")
        await self.cog.bot.db.connection.commit()
        await interaction.response.edit_message(view=V2Panel("Sauvegarde supprimée", "La sauvegarde centrale a été supprimée. Cette suppression est définitive et le fichier ne pourra plus être restauré."))

    async def cancel(self, interaction):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Ce panneau ne t'appartient pas.", ephemeral=True)
            return
        await interaction.response.edit_message(view=V2Panel("Suppression annulée", "La suppression a été annulée. Ta sauvegarde est toujours disponible."))


class Backup(commands.Cog):
    """Sauvegarde JSON et restauration non destructive des éléments manquants."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    def _serialize_overwrites(self, channel: discord.abc.GuildChannel) -> list[dict]:
        saved = []
        for target, overwrite in channel.overwrites.items():
            if isinstance(target, discord.Role):
                kind = "everyone" if target.is_default() else "role"
                target_name = target.name
                target_id = None
            else:
                kind = "member"
                target_name = None
                target_id = target.id
            saved.append({
                "kind": kind,
                "name": target_name,
                "id": target_id,
                "allow": overwrite.pair()[0].value,
                "deny": overwrite.pair()[1].value,
            })
        return saved

    def _restore_overwrites(self, guild: discord.Guild, entries: list[dict], role_map: dict[str, discord.Role]) -> dict:
        restored = {}
        for item in entries or []:
            target = None
            if item.get("kind") == "everyone":
                target = guild.default_role
            elif item.get("kind") == "role":
                target = role_map.get(item.get("name"))
            elif item.get("kind") == "member" and item.get("id"):
                target = guild.get_member(int(item["id"]))
            if target is None:
                continue
            allow = discord.Permissions(int(item.get("allow", 0)))
            deny = discord.Permissions(int(item.get("deny", 0)))
            restored[target] = discord.PermissionOverwrite.from_pair(allow, deny)
        return restored

    def _build_backup(self, guild: discord.Guild) -> dict:
        return {
            "format": 2,
            "guild_id": guild.id,
            "guild_name": guild.name,
            "guild_settings": {
                "name": guild.name,
                "verification_level": guild.verification_level.value,
                "default_notifications": guild.default_notifications.value,
                "explicit_content_filter": guild.explicit_content_filter.value,
                "afk_timeout": guild.afk_timeout,
                "description": guild.description,
            },
            "roles": [
                {"name": r.name, "permissions": r.permissions.value, "colour": r.colour.value,
                 "hoist": r.hoist, "mentionable": r.mentionable, "position": r.position}
                for r in guild.roles if r != guild.default_role and not r.managed
            ],
            "categories": [
                {"name": cat.name, "position": cat.position,
                 "overwrites": self._serialize_overwrites(cat)}
                for cat in guild.categories
            ],
            "text_channels": [
                {"name": ch.name, "topic": ch.topic, "nsfw": ch.nsfw,
                 "slowmode": ch.slowmode_delay, "category": ch.category.name if ch.category else None,
                 "position": ch.position, "overwrites": self._serialize_overwrites(ch)}
                for ch in guild.text_channels
            ],
            "voice_channels": [
                {"name": ch.name, "bitrate": ch.bitrate, "user_limit": ch.user_limit,
                 "category": ch.category.name if ch.category else None, "position": ch.position,
                 "overwrites": self._serialize_overwrites(ch)}
                for ch in guild.voice_channels
            ],
        }

    async def _replace_server(self, ctx: commands.Context, data: dict):
        guild = ctx.guild
        reason = f"Restauration de sauvegarde par {ctx.author}"
        warnings = []
        semaphore = asyncio.Semaphore(4)

        async def limited(label, operation):
            async with semaphore:
                for attempt in range(3):
                    try:
                        result = await operation()
                        return result if result is not None else True
                    except discord.errors.RateLimited as error:
                        # discord.py peut lever RateLimited au lieu d'attendre lui-même
                        # lorsque Discord impose une longue pause. On attend puis on retente.
                        retry_after = max(1, float(getattr(error, "retry_after", 1)))
                        warnings.append(f"{label} : limitation Discord, nouvelle tentative dans {int(retry_after)} s.")
                        await asyncio.sleep(retry_after + 1)
                    except Exception as error:
                        warnings.append(f"{label} : {type(error).__name__} - {error}")
                        return None
                warnings.append(f"{label} : abandonné après 3 tentatives à cause des limites Discord.")
                return None

        # Suppression en parallèle : les éléments déjà absents ou non supprimables sont ignorés.
        channels_to_delete = list(guild.channels)
        deleted_results = await asyncio.gather(*[
            limited(f"Suppression du salon {channel.name}", lambda channel=channel: channel.delete(reason=reason))
            for channel in channels_to_delete
        ], return_exceptions=True)
        deleted_channels = sum(result is not None and not isinstance(result, BaseException) for result in deleted_results)
        for result in deleted_results:
            if isinstance(result, BaseException):
                warnings.append(f"Suppression d'un salon : {type(result).__name__} - {result}")

        # Salon privé de suivi, créé après le nettoyage pour ne pas être supprimé
        # avec les anciens salons. Seul l'auteur et le bot peuvent le voir.
        progress_channel = None
        try:
            overwrites = {
                guild.default_role: discord.PermissionOverwrite(view_channel=False),
                ctx.author: discord.PermissionOverwrite(view_channel=True, send_messages=False, read_message_history=True),
                guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            }
            progress_channel = await guild.create_text_channel(
                "restauration-en-cours",
                overwrites=overwrites,
                reason=reason,
            )
        except Exception as error:
            warnings.append(f"Salon de suivi : {type(error).__name__} - {error}")

        progress_message = None
        async def update_progress(stage: str, detail: str):
            nonlocal progress_message
            if progress_channel is None:
                return
            body = (
                f"**Restauration de sauvegarde**\n"
                f"Étape : **{discord.utils.escape_markdown(stage)}**\n"
                f"{discord.utils.escape_markdown(detail)}\n\n"
                "Ce salon est privé : seul l'auteur de la restauration et le bot peuvent le voir."
            )
            try:
                if progress_message is None:
                    progress_message = await progress_channel.send(body)
                else:
                    await progress_message.edit(content=body)
            except Exception:
                # Le suivi ne doit pas bloquer la restauration.
                pass

        await update_progress("Suppression", f"{deleted_channels}/{len(channels_to_delete)} anciens salons traités.")

        roles_to_delete = [
            role for role in sorted(guild.roles, key=lambda r: r.position, reverse=True)
            if not role.is_default() and not role.managed and guild.me is not None and role < guild.me.top_role
        ]
        deleted_role_results = await asyncio.gather(*[
            limited(f"Suppression du rôle {role.name}", lambda role=role: role.delete(reason=reason))
            for role in roles_to_delete
        ], return_exceptions=True)
        deleted_roles = sum(result is not None and not isinstance(result, BaseException) for result in deleted_role_results)
        for result in deleted_role_results:
            if isinstance(result, BaseException):
                warnings.append(f"Suppression d'un rôle : {type(result).__name__} - {result}")
        await update_progress("Rôles", f"{deleted_roles}/{len(roles_to_delete)} anciens rôles supprimés. Création des rôles de la sauvegarde en cours.")

        role_map = {}
        role_positions = {}
        roles_created = 0
        saved_roles = sorted(
            data.get("roles", []),
            key=lambda item: int(item.get("position", 1))
        )
        for item in saved_roles:
            name = str(item.get("name", ""))[:100]
            if not name:
                continue
            role = await limited(
                f"Création du rôle {name}",
                lambda item=item, name=name: guild.create_role(
                    name=name,
                    permissions=discord.Permissions(int(item.get("permissions", 0))),
                    colour=discord.Colour(int(item.get("colour", 0))),
                    hoist=bool(item.get("hoist", False)),
                    mentionable=bool(item.get("mentionable", False)),
                    reason=reason,
                )
            )
            if role is not None and role is not True:
                roles_created += 1
                role_map[name] = role
                role_positions[role] = roles_created
            elif role is True:
                # create_role retourne toujours un objet Role ; True signale un résultat vide inattendu.
                warnings.append(f"Création du rôle {name} : réponse Discord vide.")

        await update_progress("Rôles recréés", f"{roles_created}/{len(saved_roles)} rôles recréés. Création des catégories en cours.")

        if role_positions:
            try:
                await guild.edit_role_positions(positions=role_positions, reason=reason)
            except Exception as error:
                warnings.append(f"Ordre des rôles : {type(error).__name__} - {error}")

        categories = {}
        category_positions = {}
        async def create_category(item):
            name = str(item.get("name", ""))[:100]
            if not name:
                return
            category = await guild.create_category(
                name,
                overwrites=self._restore_overwrites(guild, item.get("overwrites", []), role_map),
                reason=reason,
            )
            categories[name] = category
            category_positions[category] = int(item.get("position", 0))
            return category

        category_results = await asyncio.gather(*[
            limited(f"Création de la catégorie {item.get('name', 'inconnue')}", lambda item=item: create_category(item))
            for item in data.get("categories", [])
        ], return_exceptions=True)
        categories_created = sum(category is not None and not isinstance(category, BaseException) for category in category_results)
        for result in category_results:
            if isinstance(result, BaseException):
                warnings.append(f"Création d'une catégorie : {type(result).__name__} - {result}")
        await update_progress("Catégories", f"{categories_created}/{len(data.get('categories', []))} catégories recréées. Création des salons en cours.")

        created_channels = []
        async def create_text(item):
            name = str(item.get("name", ""))[:100]
            if not name:
                return
            channel = await guild.create_text_channel(
                name,
                category=categories.get(item.get("category")),
                overwrites=self._restore_overwrites(guild, item.get("overwrites", []), role_map),
                topic=item.get("topic"),
                nsfw=bool(item.get("nsfw", False)),
                slowmode_delay=max(0, min(21600, int(item.get("slowmode", 0)))),
                reason=reason,
            )
            created_channels.append((channel, int(item.get("position", 0))))
            return channel

        async def create_voice(item):
            name = str(item.get("name", ""))[:100]
            if not name:
                return
            channel = await guild.create_voice_channel(
                name,
                category=categories.get(item.get("category")),
                overwrites=self._restore_overwrites(guild, item.get("overwrites", []), role_map),
                bitrate=max(8000, min(guild.bitrate_limit, int(item.get("bitrate", 64000)))),
                user_limit=max(0, min(99, int(item.get("user_limit", 0)))),
                reason=reason,
            )
            created_channels.append((channel, int(item.get("position", 0))))
            return channel

        channel_jobs = []
        channel_jobs.extend(
            limited(f"Création du salon textuel {item.get('name', 'inconnu')}", lambda item=item: create_text(item))
            for item in data.get("text_channels", [])
        )
        channel_jobs.extend(
            limited(f"Création du salon vocal {item.get('name', 'inconnu')}", lambda item=item: create_voice(item))
            for item in data.get("voice_channels", [])
        )
        channel_results = await asyncio.gather(*channel_jobs, return_exceptions=True)
        channels_created = sum(channel is not None and not isinstance(channel, BaseException) for channel in channel_results)
        for result in channel_results:
            if isinstance(result, BaseException):
                warnings.append(f"Création d'un salon : {type(result).__name__} - {result}")
        await update_progress("Salons", f"{channels_created}/{len(channel_jobs)} salons recréés. Restauration des positions et paramètres en cours.")

        position_jobs = []
        for category, position in category_positions.items():
            position_jobs.append(limited(
                f"Position de la catégorie {category.name}",
                lambda category=category, position=position: category.edit(position=position, reason=reason)
            ))
        for channel, position in created_channels:
            position_jobs.append(limited(
                f"Position du salon {channel.name}",
                lambda channel=channel, position=position: channel.edit(position=position, reason=reason)
            ))
        if position_jobs:
            await asyncio.gather(*position_jobs, return_exceptions=True)

        settings = data.get("guild_settings", {})
        try:
            await guild.edit(
                name=str(settings.get("name") or guild.name)[:100],
                verification_level=discord.VerificationLevel(int(settings.get("verification_level", guild.verification_level.value))),
                default_notifications=discord.NotificationLevel(int(settings.get("default_notifications", guild.default_notifications.value))),
                explicit_content_filter=discord.ContentFilter(int(settings.get("explicit_content_filter", guild.explicit_content_filter.value))),
                afk_timeout=int(settings.get("afk_timeout", guild.afk_timeout)),
                description=settings.get("description"),
                reason=reason,
            )
        except Exception as error:
            warnings.append(f"Paramètres du serveur : {type(error).__name__} - {error}")

        destination = next(iter(guild.text_channels), None)
        message = (
            f"Restauration terminée.\nRôles supprimés : **{deleted_roles}** | "
            f"Rôles recréés : **{roles_created}**\n"
            f"Salons/catégories supprimés : **{deleted_channels}** | "
            f"Salons/catégories recréés : **{categories_created + channels_created}**\n"
            "Les positions, permissions et paramètres ont été restaurés lorsque Discord l'a permis. "
            "Les messages et l'historique ne sont pas sauvegardés."
        )
        if warnings:
            preview = "\n".join(f"• {discord.utils.escape_markdown(item)}" for item in warnings[:12])
            remaining = len(warnings) - min(len(warnings), 12)
            message += f"\n\n**Éléments ignorés ou non restaurés : {len(warnings)}**\n" + preview
            if remaining:
                message += f"\n… et {remaining} autre(s)."
        else:
            message += "\n\n**Aucun échec détecté pendant la restauration.**"
        if progress_channel:
            await update_progress("Terminée", message)
        if destination and destination.id != getattr(progress_channel, "id", None):
            try:
                await destination.send(view=V2Panel("Restauration terminée", message))
            except Exception:
                pass

    @commands.command(name="backup")
    @permission_level(9)
    @commands.guild_only()
    async def backup(self, ctx: commands.Context, action: str = "create", confirmation: str = ""):
        guild = ctx.guild
        action = action.lower()
        if action in ("create", "save"):
            data = self._build_backup(guild)
            data["backup_name"] = guild.name
            payload_text = json.dumps(data, ensure_ascii=False, indent=2)
            await self.bot.db.connection.execute(
                "INSERT INTO guild_backups(guild_id, backup_json, created_at) VALUES (0, ?, CURRENT_TIMESTAMP) "
                "ON CONFLICT(guild_id) DO UPDATE SET backup_json=excluded.backup_json, created_at=CURRENT_TIMESTAMP",
                (payload_text,)
            )
            await self.bot.db.connection.commit()
            await ctx.send(view=V2Panel(
                "Sauvegarde terminée",
                f"La configuration complète de **{discord.utils.escape_markdown(guild.name)}** a été enregistrée.\n\n"
                f"**{len(data.get('roles', []))} rôles** · **{len(data.get('categories', []))} catégories** · "
                f"**{len(data.get('text_channels', []))} salons textuels** · **{len(data.get('voice_channels', []))} salons vocaux**\n\n"
                "Les couleurs, permissions, hiérarchie, dérogations et paramètres enregistrés sont inclus. "
                "Les messages et leur historique ne sont pas sauvegardés.\n\n"
                "Utilise `+backup list` pour gérer ou restaurer cette sauvegarde."
            ))
            return

        if action == "list":
            async with self.bot.db.connection.execute(
                "SELECT backup_json FROM guild_backups WHERE guild_id=0"
            ) as cur:
                row = await cur.fetchone()
            if not row:
                await ctx.send(view=V2Panel("Aucune sauvegarde", "Je ne trouve aucune sauvegarde centrale. Lance `+backup` sur le serveur source pour en créer une avant de tenter une restauration."))
                return
            try:
                data = json.loads(row["backup_json"])
                if data.get("format") not in (1, 2) or not isinstance(data.get("roles"), list):
                    raise ValueError("Format invalide")
            except (ValueError, TypeError, json.JSONDecodeError):
                await ctx.send(view=V2Panel("Sauvegarde invalide", "Je n’arrive pas à lire la sauvegarde centrale. Le fichier est peut-être incomplet ou endommagé."))
                return
            await ctx.send(view=BackupPanel(self, ctx, data))
            return

        if action == "load":
            async with self.bot.db.connection.execute(
                "SELECT backup_json, created_at FROM guild_backups WHERE guild_id=0"
            ) as cur:
                row = await cur.fetchone()
            if not row:
                await ctx.send(view=V2Panel("Aucune sauvegarde", "Je ne trouve aucune sauvegarde centrale. Commence par lancer `+backup` sur le serveur qui contient les rôles et les salons à copier."))
                return
            try:
                data = json.loads(row["backup_json"])
                if data.get("format") not in (1, 2) or not isinstance(data.get("roles"), list):
                    raise ValueError("Format invalide")
            except (ValueError, TypeError, json.JSONDecodeError):
                await ctx.send(view=V2Panel("Sauvegarde invalide", "La dernière sauvegarde ne peut pas être utilisée. Vérifie qu’il s’agit bien d’un fichier JSON créé par le système de sauvegarde du bot."))
                return
            if confirmation.lower() != "confirm":
                await ctx.send(view=V2Panel(
                    "Confirmation requise",
                    "La restauration va supprimer les salons, catégories et rôles actuels que le bot peut gérer, puis reconstruire la structure enregistrée dans la dernière sauvegarde. "
                    "Les rôles gérés par des intégrations et ceux placés au-dessus du rôle du bot seront conservés. "
                    "Les messages et l’historique ne sont pas sauvegardés. Les permissions particulières seront restaurées lorsque les rôles ou membres concernés seront retrouvés. "
                    "Si tu as vérifié le serveur cible et que tu souhaites continuer, exécute **+backup load confirm**."
                ))
                return
            await self._replace_server(ctx, data)
            return

        await ctx.send(view=V2Panel("Commande incorrecte", "Utilise `+backup` pour créer une sauvegarde. Pour afficher les sauvegardes disponibles et les gérer, lance `+backup list`."))

    @commands.command(name="reversehierarchy", aliases=["inverthierarchy", "reverse_roles"])
    @permission_level(9)
    @commands.guild_only()
    async def reverse_role_hierarchy(self, ctx: commands.Context):
        guild = ctx.guild
        bot_member = guild.me
        if bot_member is None or not bot_member.guild_permissions.manage_roles:
            await ctx.send(view=V2Panel("Permission manquante", "Le bot a besoin de la permission **Gérer les rôles** pour modifier l’ordre des rôles. Vérifie ses permissions dans les paramètres du serveur."))
            return

        movable = [
            role for role in guild.roles
            if not role.is_default() and not role.managed and role < bot_member.top_role
        ]
        movable.sort(key=lambda role: role.position)
        if len(movable) < 2:
            await ctx.send(view=V2Panel("Hiérarchie inchangée", "Il faut au moins deux rôles modifiables par le bot pour inverser la hiérarchie. Les rôles gérés par des intégrations et ceux placés au-dessus du bot sont ignorés."))
            return

        positions = sorted(role.position for role in movable)
        reversed_roles = list(reversed(movable))
        mapping = {
            role: position
            for role, position in zip(reversed_roles, positions)
        }
        try:
            await guild.edit_role_positions(positions=mapping, reason=f"Inversion de la hiérarchie par {ctx.author}")
        except discord.Forbidden:
            await ctx.send(view=V2Panel("Action refusée", "Discord a refusé le changement d’ordre. Place le rôle du bot au-dessus des rôles à déplacer et vérifie qu’il possède **Gérer les rôles**."))
            return
        except discord.HTTPException as error:
            await ctx.send(view=V2Panel("Erreur Discord", f"L'inversion de la hiérarchie a échoué : {error}"))
            return

        await ctx.send(view=V2Panel(
            "Hiérarchie inversée",
            f"Les **{len(movable)} rôles** que le bot peut gérer ont été inversés du plus bas au plus haut. "
            "Les rôles d'intégration et ceux placés au-dessus du bot n'ont pas été modifiés."
        ))


async def setup(bot: commands.Bot):
    await bot.add_cog(Backup(bot))
