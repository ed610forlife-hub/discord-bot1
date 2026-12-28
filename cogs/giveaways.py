from __future__ import annotations

import json
import logging
import random
import re
from datetime import timedelta

import discord
from discord import ui
from discord.ext import commands, tasks

from core.permissions import permission_level


def parse_duration(value: str) -> int:
    match = re.fullmatch(r"\s*(\d+)\s*(s|m|h|d)\s*", value.lower())
    if not match:
        raise ValueError("Format attendu : 30m, 1h, 2d.")
    amount = int(match.group(1))
    seconds = amount * {"s": 1, "m": 60, "h": 3600, "d": 86400}[match.group(2)]
    if not 60 <= seconds <= 365 * 86400:
        raise ValueError("La durée doit être comprise entre 1 minute et 365 jours.")
    return seconds


class GiveawayConfigModal(ui.Modal, title="Paramètres du giveaway"):
    prize = ui.TextInput(label="Gain", placeholder="Ex. : Deco (4.99€)", max_length=150)
    duration = ui.TextInput(label="Durée", placeholder="1h, 30m, 2d", default="1h", max_length=10)
    channel = ui.TextInput(label="Salon (mention ou ID)", placeholder="#giveaway ou ID")
    winners = ui.TextInput(label="Nombre de gagnants", default="1", max_length=3)
    emoji = ui.TextInput(label="Emoji de participation", default="🎉", max_length=30)

    def __init__(self, panel: "GiveawaySetupView"):
        super().__init__()
        self.panel = panel
        self.prize.default = panel.prize
        self.duration.default = panel.duration
        self.channel.default = str(panel.channel_id) if panel.channel_id else ""
        self.winners.default = str(panel.winners)
        self.emoji.default = panel.emoji

    async def on_submit(self, interaction: discord.Interaction):
        try:
            seconds = parse_duration(str(self.duration.value))
            count = int(self.winners.value)
            if not 1 <= count <= 20:
                raise ValueError("Le nombre de gagnants doit être compris entre 1 et 20.")
            match = re.search(r"(\d{15,22})", str(self.channel.value))
            if not match:
                raise ValueError("Indique le salon avec #mention ou son ID.")
            channel = interaction.guild.get_channel(int(match.group(1)))
            if not isinstance(channel, discord.TextChannel):
                raise ValueError("Le salon indiqué est introuvable ou n'est pas textuel.")
            if not channel.permissions_for(interaction.guild.me).send_messages:
                raise ValueError("Le bot ne peut pas écrire dans ce salon.")
            emoji = str(self.emoji.value).strip() or "🎁"
            if len(emoji) > 30:
                raise ValueError("Emoji invalide.")
            self.panel.prize = str(self.prize.value).strip()
            if not self.panel.prize:
                raise ValueError("Le gain ne peut pas être vide.")
            self.panel.duration = str(self.duration.value).strip()
            self.panel.duration_seconds = seconds
            self.panel.channel_id = channel.id
            self.panel.winners = count
            self.panel.emoji = emoji
            await self.panel.refresh(interaction, "Paramètres enregistrés.")
        except ValueError as error:
            await interaction.response.send_message(str(error), ephemeral=True)


class GiveawayConditionsModal(ui.Modal, title="Conditions de participation"):
    conditions = ui.TextInput(label="Conditions", style=discord.TextStyle.paragraph,
                              placeholder="JSON : required_roles, forbidden_roles, required_servers, forced_winners, voice", required=False,
                              max_length=800)

    def __init__(self, panel: "GiveawaySetupView"):
        super().__init__()
        self.panel = panel
        self.conditions.default = panel.conditions

    async def on_submit(self, interaction: discord.Interaction):
        raw = str(self.conditions.value).strip()
        try:
            data = json.loads(raw) if raw else {}
            if not isinstance(data, dict):
                raise ValueError()
            for key in ("required_roles", "forbidden_roles", "required_servers", "forced_winners"):
                values = data.get(key, [])
                if not isinstance(values, list) or len(values) > 25:
                    raise ValueError()
                data[key] = [int(value) for value in values]
            data["voice"] = bool(data.get("voice", False))
            self.panel.conditions = json.dumps(data)
        except (ValueError, TypeError, json.JSONDecodeError):
            await interaction.response.send_message("JSON invalide. Listes d'IDs limitées à 25 éléments.", ephemeral=True)
            return
        await self.panel.refresh(interaction, "Conditions mises à jour.")


class GiveawaySetupView(ui.View):
    def __init__(self, cog: "Giveaways", ctx: commands.Context):
        super().__init__(timeout=600)
        self.cog = cog
        self.ctx = ctx
        self.prize = "À définir"
        self.duration = "10h"
        self.duration_seconds = 36000
        self.channel_id = ctx.channel.id
        self.winners = 1
        self.emoji = "🎉"
        self.conditions = ""
        self.button_mode = True
        self.edit_message_id: int | None = None
        self.message: discord.Message | None = None

    def preview(self) -> discord.Embed:
        channel = self.ctx.guild.get_channel(self.channel_id)
        embed = discord.Embed(title="Paramètre du giveaway", colour=discord.Colour.default())
        embed.add_field(name="Gain", value=self.prize, inline=False)
        embed.add_field(name="Durée", value=f"{self.duration}\nFin : {discord.utils.format_dt(discord.utils.utcnow() + timedelta(seconds=self.duration_seconds), 'F')}", inline=False)
        embed.add_field(name="Salon", value=channel.mention if channel else "Non défini", inline=False)
        embed.add_field(name="Nombre de gagnants", value=str(self.winners), inline=False)
        embed.add_field(name="Emoji", value=self.emoji, inline=False)
        embed.add_field(name="Participation", value="Bouton" if self.button_mode else "Réaction", inline=False)
        embed.add_field(name="Conditions", value=(self.conditions[:1000] if self.conditions else "Aucune"), inline=False)
        return embed

    async def refresh(self, interaction: discord.Interaction, note: str | None = None):
        await interaction.response.edit_message(embed=self.preview(), view=self)
        if note:
            try:
                await interaction.followup.send(note, ephemeral=True)
            except discord.HTTPException:
                pass

    @ui.button(label="Modifier les paramètres", emoji="✏️", style=discord.ButtonStyle.secondary, row=0)
    async def edit_settings(self, interaction: discord.Interaction, button: ui.Button):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Seule la personne qui a lancé la configuration peut la modifier.", ephemeral=True)
            return
        await interaction.response.send_modal(GiveawayConfigModal(self))

    @ui.button(label="Conditions de participation", emoji="🛠️", style=discord.ButtonStyle.secondary, row=1)
    async def edit_conditions(self, interaction: discord.Interaction, button: ui.Button):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Cette configuration ne t'appartient pas.", ephemeral=True)
            return
        await interaction.response.send_modal(GiveawayConditionsModal(self))

    @ui.button(label="Passer en mode bouton", style=discord.ButtonStyle.secondary, row=1)
    async def toggle_mode(self, interaction: discord.Interaction, button: ui.Button):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Cette configuration ne t'appartient pas.", ephemeral=True)
            return
        self.button_mode = not self.button_mode
        button.label = "Passer en mode réaction" if self.button_mode else "Passer en mode bouton"
        await interaction.response.edit_message(embed=self.preview(), view=self)

    @ui.button(label="Valider", style=discord.ButtonStyle.success, row=0)
    async def confirm(self, interaction: discord.Interaction, button: ui.Button):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Cette configuration ne t'appartient pas.", ephemeral=True)
            return
        if self.prize == "À définir":
            await interaction.response.send_message("Configure d'abord le gain avec ✏️.", ephemeral=True)
            return
        channel = interaction.guild.get_channel(self.channel_id)
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message("Le salon est introuvable.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True)
        end_at = discord.utils.utcnow() + timedelta(seconds=self.duration_seconds)
        embed = discord.Embed(title=f"Giveaway: {self.prize}", colour=discord.Colour.default())
        embed.description = (
            f"Cliquez sur le bouton {self.emoji} pour participer.\n" if self.button_mode
            else f"Réagis avec {self.emoji} pour participer.\n"
        )
        embed.description += f"\n\n**Nombre de gagnants :** {self.winners}\n**Participants :** 0"
        if self.conditions:
            embed.add_field(name="Conditions de participation", value=self.conditions, inline=False)
        embed.add_field(name="Fin du giveaway", value=f"Dans {discord.utils.format_dt(end_at, 'R')}", inline=False)
        view = GiveawayJoinView(self.cog, 0, self.emoji) if self.button_mode else None
        if self.edit_message_id:
            try:
                message = await channel.fetch_message(self.edit_message_id)
                await message.edit(embed=embed, view=view)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                await interaction.followup.send("Impossible de modifier ce giveaway.", ephemeral=True)
                return
        else:
            message = await channel.send(embed=embed, view=view)
        if self.button_mode:
            view.message_id = message.id
            # add_view est synchrone; l'enregistrement est fait après la sauvegarde SQL.
        else:
            try:
                await message.add_reaction(self.emoji)
            except discord.HTTPException:
                await message.delete()
                await interaction.followup.send("Je n'ai pas pu ajouter l'emoji. Vérifie que le bot peut ajouter des réactions et utiliser cet emoji.", ephemeral=True)
                return
        assert self.cog.bot.db.connection is not None
        if self.edit_message_id:
            await self.cog.bot.db.connection.execute(
                "UPDATE giveaways SET channel_id=?,prize=?,winners=?,emoji=?,ends_at=?,conditions=?,button_mode=? WHERE message_id=? AND status='active'",
                (channel.id, self.prize, self.winners, self.emoji, end_at.isoformat(), self.conditions, int(self.button_mode), message.id)
            )
        else:
            await self.cog.bot.db.connection.execute(
                "INSERT INTO giveaways(message_id,guild_id,channel_id,host_id,prize,winners,emoji,ends_at,conditions,button_mode,entries,status) VALUES(?,?,?,?,?,?,?,?,?,?,?, 'active')",
                (message.id, interaction.guild.id, channel.id, interaction.user.id, self.prize,
                 self.winners, self.emoji, end_at.isoformat(), self.conditions, int(self.button_mode), "[]")
            )
        await self.cog.bot.db.connection.commit()
        if self.button_mode:
            self.cog.bot.add_view(GiveawayJoinView(self.cog, message.id, self.emoji))
        self.stop()
        await interaction.edit_original_response(content=f"Giveaway publié dans {channel.mention}.", embed=None, view=None)


class GiveawayJoinView(ui.View):
    def __init__(self, cog: "Giveaways", message_id: int, emoji: str = "🎁"):
        super().__init__(timeout=None)
        self.cog = cog
        self.message_id = message_id
        self.emoji = emoji

    @ui.button(label="Participer / Se retirer", style=discord.ButtonStyle.primary,
               custom_id="crowbots:giveaway:join")
    async def join(self, interaction: discord.Interaction, button: ui.Button):
        row = await self.cog.get_giveaway(interaction.message.id)
        if row is None:
            await interaction.response.send_message("Ce giveaway n'est plus actif.", ephemeral=True)
            return
        if interaction.user.id not in set(json.loads(row["entries"])):
            ok, reason = await self.cog.check_conditions(interaction.guild, interaction.user.id, row["conditions"], False)
            if not ok:
                await interaction.response.send_message(reason, ephemeral=True)
                return
        entered = await self.cog.toggle_entry(interaction.message.id, interaction.user.id)
        await interaction.response.send_message("Ta participation est enregistrée 🎁" if entered else "Ta participation a été retirée.", ephemeral=True)


class GiveawayChooseView(ui.View):
    def __init__(self, cog, ctx, prize, channel):
        super().__init__(timeout=600)
        self.cog, self.ctx, self.prize, self.channel = cog, ctx, prize, channel
        self.winners, self.emoji, self.conditions = 1, "🎉", ""

    def preview(self):
        embed = discord.Embed(title="Tirage instantané", colour=discord.Colour.default())
        embed.add_field(name="Gain", value=self.prize)
        embed.add_field(name="Salon d'annonce", value=getattr(self.channel, "mention", "Salon actuel"))
        embed.add_field(name="Nombre de gagnants", value=str(self.winners))
        embed.add_field(name="Emoji à compter", value=self.emoji)
        embed.add_field(name="Conditions", value=self.conditions or "Aucune", inline=False)
        embed.set_footer(text="Valide puis envoie l'ID du message à tirer.")
        return embed

    @ui.button(label="Modifier", emoji="✏️", style=discord.ButtonStyle.secondary)
    async def edit(self, interaction, button):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Seule la personne ayant lancé le tirage peut le modifier.", ephemeral=True)
            return
        await interaction.response.send_modal(GiveawayChooseModal(self))

    @ui.button(label="Conditions", emoji="🛠️", style=discord.ButtonStyle.secondary)
    async def conditions_button(self, interaction, button):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Cette configuration ne t'appartient pas.", ephemeral=True)
            return
        await interaction.response.send_modal(GiveawayChooseConditionsModal(self))

    @ui.button(label="Valider", style=discord.ButtonStyle.success)
    async def validate(self, interaction, button):
        if interaction.user.id != self.ctx.author.id:
            await interaction.response.send_message("Seule la personne ayant lancé le tirage peut valider.", ephemeral=True)
            return
        await interaction.response.send_message("Envoie l'ID du message contenant les réactions dans ce salon.", ephemeral=True)
        self.stop()
        def check(message):
            return message.author.id == self.ctx.author.id and message.channel.id == self.ctx.channel.id and message.content.isdigit()
        try:
            response = await self.cog.bot.wait_for("message", check=check, timeout=120)
            await self.cog.draw_message(self.ctx, int(response.content), self.prize, self.winners, self.emoji, self.conditions, self.channel)
        except TimeoutError:
            await self.ctx.send("Temps écoulé. Relance +choose.")

class GiveawayChooseModal(ui.Modal, title="Paramètres du tirage"):
    prize = ui.TextInput(label="Gain", max_length=150)
    winners = ui.TextInput(label="Nombre de gagnants", default="1", max_length=2)
    emoji = ui.TextInput(label="Emoji à compter", default="🎉", max_length=30)

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.prize.default = panel.prize
        self.winners.default = str(panel.winners)
        self.emoji.default = panel.emoji

    async def on_submit(self, interaction):
        try:
            count = int(self.winners.value)
            if not 1 <= count <= 20:
                raise ValueError()
        except ValueError:
            await interaction.response.send_message("Le nombre de gagnants doit être compris entre 1 et 20.", ephemeral=True)
            return
        self.panel.prize = str(self.prize.value).strip()
        self.panel.winners = count
        self.panel.emoji = str(self.emoji.value).strip() or "🎉"
        await interaction.response.edit_message(embed=self.panel.preview(), view=self.panel)

class GiveawayChooseConditionsModal(ui.Modal, title="Conditions du tirage"):
    conditions = ui.TextInput(label="Conditions JSON", style=discord.TextStyle.paragraph, required=False, max_length=800)

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.conditions.default = panel.conditions

    async def on_submit(self, interaction):
        raw = str(self.conditions.value).strip()
        try:
            data = json.loads(raw) if raw else {}
            if not isinstance(data, dict):
                raise ValueError()
            for key in ("required_roles", "forbidden_roles", "required_servers", "forced_winners"):
                values = data.get(key, [])
                if not isinstance(values, list) or len(values) > 25:
                    raise ValueError()
                data[key] = [int(value) for value in values]
            data["voice"] = bool(data.get("voice", False))
            self.panel.conditions = json.dumps(data)
        except (ValueError, TypeError, json.JSONDecodeError):
            await interaction.response.send_message("JSON invalide. Listes d'IDs limitées à 25 éléments.", ephemeral=True)
            return
        await interaction.response.edit_message(embed=self.panel.preview(), view=self.panel)


class Giveaways(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.finish_due.start()

    async def cog_load(self):
        assert self.bot.db.connection is not None
        await self.bot.db.connection.execute("""
            CREATE TABLE IF NOT EXISTS giveaways (
                message_id INTEGER PRIMARY KEY, guild_id INTEGER NOT NULL, channel_id INTEGER NOT NULL,
                host_id INTEGER NOT NULL, prize TEXT NOT NULL, winners INTEGER NOT NULL,
                emoji TEXT NOT NULL, ends_at TEXT NOT NULL, conditions TEXT NOT NULL DEFAULT '',
                button_mode INTEGER NOT NULL DEFAULT 0, entries TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL DEFAULT 'active'
            )
        """)
        await self.bot.db.connection.commit()

        # One-time recovery for the giveaway message sent before the previous
        # button-registration crash. Its Snowflake timestamp is 20:04:47 CET;
        # the screenshot showed 27 minutes remaining at 20:07, confirming 30m.
        recovery_message_id = 1587184557998874737
        async with self.bot.db.connection.execute(
            "SELECT 1 FROM giveaways WHERE message_id=?", (recovery_message_id,)
        ) as cur:
            recovery_row = await cur.fetchone()
        if recovery_row is None:
            recovery_guild = self.bot.get_guild(1582373518484439102)
            recovery_channel = self.bot.get_channel(1585709591675805756)
            if recovery_guild is not None and isinstance(recovery_channel, discord.TextChannel):
                try:
                    recovery_message = await recovery_channel.fetch_message(recovery_message_id)
                    recovery_embed = recovery_message.embeds[0] if recovery_message.embeds else None
                    if recovery_embed and recovery_embed.title:
                        recovery_prize = recovery_embed.title.removeprefix("Giveaway: ").strip()
                        recovery_end = recovery_message.created_at + timedelta(minutes=30)
                        await self.bot.db.connection.execute(
                            "INSERT OR IGNORE INTO giveaways(message_id,guild_id,channel_id,host_id,prize,winners,emoji,ends_at,conditions,button_mode,entries,status) VALUES(?,?,?,?,?,?,?,?,?,?,?, 'active')",
                            (recovery_message_id, recovery_guild.id, recovery_channel.id,
                             self.bot.owner_id or 0, recovery_prize, 1, "🎁",
                             recovery_end.isoformat(), "", 1, "[]")
                        )
                        await self.bot.db.connection.commit()
                        logging.warning("Recovered giveaway %s from its Discord message.", recovery_message_id)
                except (discord.NotFound, discord.Forbidden, discord.HTTPException, IndexError):
                    logging.exception("Could not recover giveaway message %s", recovery_message_id)

        async with self.bot.db.connection.execute(
            "SELECT message_id,emoji FROM giveaways WHERE status='active' AND button_mode=1"
        ) as cur:
            rows = await cur.fetchall()
        for row in rows:
            self.bot.add_view(GiveawayJoinView(self, int(row["message_id"]), str(row["emoji"])))

    async def cog_unload(self):
        self.finish_due.cancel()

    @commands.command(name="giveaway", aliases=["gaw"])
    @commands.guild_only()
    @permission_level(5)
    async def giveaway(self, ctx: commands.Context, message_id: int | None = None):
        view = GiveawaySetupView(self, ctx)
        if message_id is not None:
            async with self.bot.db.connection.execute(
                "SELECT * FROM giveaways WHERE message_id=? AND guild_id=? AND status='active'",
                (message_id, ctx.guild.id)
            ) as cur:
                row = await cur.fetchone()
            if row is None:
                await ctx.send("Aucun giveaway actif trouvé avec cet identifiant.")
                return
            view.prize = row["prize"]
            remaining = max(60, int((discord.utils.parse_time(row["ends_at"]) - discord.utils.utcnow()).total_seconds()))
            view.duration_seconds = remaining
            view.duration = f"{remaining}s"
            view.channel_id = int(row["channel_id"])
            view.winners = int(row["winners"])
            view.emoji = row["emoji"]
            view.conditions = row["conditions"]
            view.button_mode = bool(row["button_mode"])
            view.edit_message_id = message_id
        message = await ctx.send(embed=view.preview(), view=view)
        view.message = message

    async def get_giveaway(self, message_id: int):
        async with self.bot.db.connection.execute("SELECT * FROM giveaways WHERE message_id=?", (message_id,)) as cur:
            return await cur.fetchone()

    async def check_conditions(self, guild: discord.Guild, user_id: int, raw: str, drawing: bool = False):
        try:
            data = json.loads(raw) if raw else {}
        except (ValueError, TypeError):
            data = {}
        member = guild.get_member(user_id)
        if member is None:
            try:
                member = await guild.fetch_member(user_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                return False, "Tu dois être membre du serveur."
        role_ids = {role.id for role in member.roles}
        required = {int(x) for x in data.get("required_roles", [])}
        forbidden = {int(x) for x in data.get("forbidden_roles", [])}
        if required and not role_ids.intersection(required):
            return False, "Tu dois posséder au moins un des rôles requis."
        if role_ids.intersection(forbidden):
            return False, "Tu possèdes un rôle interdit pour ce giveaway."
        if drawing and data.get("voice") and not (member.voice and member.voice.channel):
            return False, "Tu dois être connecté en vocal au moment du tirage."
        for server_id in data.get("required_servers", []):
            other = self.bot.get_guild(int(server_id))
            if other is None:
                return False, "Le bot n'a pas accès à un serveur requis."
            try:
                await other.fetch_member(user_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                return False, "Tu dois également être membre des serveurs requis."
        return True, ""

    async def toggle_entry(self, message_id: int, user_id: int) -> bool:
        assert self.bot.db.connection is not None
        async with self.bot.db.connection.execute(
            "SELECT entries,status FROM giveaways WHERE message_id=?", (message_id,)
        ) as cur:
            row = await cur.fetchone()
        if row is None or row["status"] != "active":
            return False
        entries = set(json.loads(row["entries"]))
        entered = user_id not in entries
        if entered:
            entries.add(user_id)
        else:
            entries.remove(user_id)
        await self.bot.db.connection.execute(
            "UPDATE giveaways SET entries=? WHERE message_id=?", (json.dumps(sorted(entries)), message_id)
        )
        await self.bot.db.connection.commit()
        await self.refresh_participant_count(message_id)
        return entered

    async def refresh_participant_count(self, message_id: int):
        row = await self.get_giveaway(message_id)
        if row is None or row["status"] != "active":
            return
        channel = self.bot.get_channel(int(row["channel_id"]))
        if not isinstance(channel, discord.TextChannel):
            return
        try:
            message = await channel.fetch_message(message_id)
            if not message.embeds:
                return
            embed = message.embeds[0]
            count = len(json.loads(row["entries"]))
            embed.description = re.sub(r"\*\*Participants :\*\* \d+", f"**Participants :** {count}", embed.description or "")
            await message.edit(embed=embed)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            logging.warning("Impossible de rafraîchir le compteur du giveaway %s", message_id)

    @commands.Cog.listener()
    async def on_raw_reaction_remove(self, payload: discord.RawReactionActionEvent):
        if self.bot.user and payload.user_id == self.bot.user.id:
            return
        async with self.bot.db.connection.execute("SELECT emoji,status,entries FROM giveaways WHERE message_id=? AND button_mode=0", (payload.message_id,)) as cur:
            row = await cur.fetchone()
        if row and row["status"] == "active" and str(payload.emoji) == row["emoji"]:
            entries = set(json.loads(row["entries"]))
            entries.discard(payload.user_id)
            await self.bot.db.connection.execute("UPDATE giveaways SET entries=? WHERE message_id=?", (json.dumps(sorted(entries)), payload.message_id))
            await self.bot.db.connection.commit()
            await self.refresh_participant_count(payload.message_id)

    @commands.Cog.listener()
    async def on_raw_reaction_add(self, payload: discord.RawReactionActionEvent):
        if self.bot.user and payload.user_id == self.bot.user.id:
            return
        assert self.bot.db.connection is not None
        async with self.bot.db.connection.execute(
            "SELECT emoji,status,entries FROM giveaways WHERE message_id=? AND button_mode=0",
            (payload.message_id,)
        ) as cur:
            row = await cur.fetchone()
        if row and row["status"] == "active":
            if str(payload.emoji) == row["emoji"]:
                guild = self.bot.get_guild(payload.guild_id) if payload.guild_id else None
                member = payload.member or (guild.get_member(payload.user_id) if guild else None)
                if member is None and guild is not None:
                    try:
                        member = await guild.fetch_member(payload.user_id)
                    except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                        return
                if member is not None and not member.bot:
                    full = await self.get_giveaway(payload.message_id)
                    ok, reason = await self.check_conditions(guild, payload.user_id, full["conditions"] if full else "", False)
                    if not ok:
                        try:
                            channel = self.bot.get_channel(payload.channel_id)
                            msg = await channel.fetch_message(payload.message_id)
                            await msg.remove_reaction(payload.emoji, member)
                            await member.send(f"Tu ne peux pas participer au giveaway de {guild.name} : {reason}")
                        except (discord.Forbidden, discord.HTTPException, AttributeError):
                            pass
                        return
                    entries = set(json.loads(row["entries"]))
                    entries.add(payload.user_id)
                    await self.bot.db.connection.execute("UPDATE giveaways SET entries=? WHERE message_id=?", (json.dumps(sorted(entries)), payload.message_id))
                    await self.bot.db.connection.commit()
                    await self.refresh_participant_count(payload.message_id)

    @tasks.loop(seconds=15)
    async def finish_due(self):
        try:
            assert self.bot.db.connection is not None
            async with self.bot.db.connection.execute(
                "SELECT * FROM giveaways WHERE status='active' AND ends_at<=?",
                (discord.utils.utcnow().isoformat(),)
            ) as cur:
                rows = await cur.fetchall()
            for row in rows:
                try:
                    await self.finish_one(dict(row))
                except Exception:
                    logging.exception("Échec du tirage du giveaway %s", row["message_id"])
        except Exception:
            logging.exception("Erreur dans la vérification des giveaways terminés")

    async def finish_one(self, giveaway: dict):
        assert self.bot.db.connection is not None
        channel = self.bot.get_channel(giveaway["channel_id"])
        if not isinstance(channel, discord.TextChannel):
            return
        try:
            message = await channel.fetch_message(giveaway["message_id"])
        except discord.NotFound:
            await self.bot.db.connection.execute(
                "UPDATE giveaways SET status='finished' WHERE message_id=?", (giveaway["message_id"],)
            )
            await self.bot.db.connection.commit()
            return
        except (discord.Forbidden, discord.HTTPException):
            logging.warning("Impossible de récupérer le message du giveaway %s ; nouvel essai prévu.", giveaway["message_id"])
            return
        entries = set(json.loads(giveaway["entries"]))
        if not giveaway["button_mode"]:
            try:
                reaction = discord.utils.get(message.reactions, emoji=giveaway["emoji"])
                if reaction:
                    async for user in reaction.users():
                        if not user.bot:
                            entries.add(user.id)
            except discord.HTTPException:
                pass
        conditions = {}
        try:
            conditions = json.loads(giveaway.get("conditions") or "{}")
        except (ValueError, TypeError):
            pass
        guild = self.bot.get_guild(int(giveaway["guild_id"]))
        eligible = []
        if guild:
            for uid in entries:
                valid, _ = await self.check_conditions(guild, uid, giveaway.get("conditions", ""), True)
                if valid:
                    eligible.append(uid)
        forced_ids = [int(uid) for uid in conditions.get("forced_winners", [])]
        for uid in forced_ids:
            if uid not in eligible and guild:
                valid, _ = await self.check_conditions(guild, uid, giveaway.get("conditions", ""), True)
                if valid:
                    eligible.append(uid)
        forced = [uid for uid in forced_ids if uid in eligible]
        pool = [uid for uid in eligible if uid not in forced]
        remaining = max(0, int(giveaway["winners"]) - len(forced))
        winners = forced + (random.sample(pool, min(remaining, len(pool))) if pool and remaining else [])
        if winners:
            result = " ".join(f"<@{uid}>" for uid in winners)
            await channel.send(f"🎉 Félicitations {result} ! Vous avez gagné **{giveaway['prize']}**.")
        else:
            await channel.send(f"Le giveaway **{giveaway['prize']}** est terminé : aucune participation.")
        try:
            embed = message.embeds[0]
            embed.title = f"Giveaway terminé : {giveaway['prize']}"
            embed.colour = discord.Colour.default()
            embed.add_field(name="Gagnant(s)", value=", ".join(f"<@{uid}>" for uid in winners) if winners else "Aucun gagnant", inline=False)
            await message.edit(embed=embed, view=None)
        except (discord.HTTPException, IndexError):
            pass
        await self.bot.db.connection.execute(
            "UPDATE giveaways SET entries=?,status='finished' WHERE message_id=? AND status='active'",
            (json.dumps(sorted(entries)), giveaway["message_id"])
        )
        await self.bot.db.connection.commit()


    @commands.command(name="participant", aliases=["participants"])
    @commands.guild_only()
    @permission_level(5)
    async def participant(self, ctx: commands.Context, message_id: int):
        async with self.bot.db.connection.execute(
            "SELECT entries FROM giveaways WHERE message_id=? AND guild_id=?",
            (message_id, ctx.guild.id)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            await ctx.send("Aucun giveaway trouvé avec cet identifiant.")
            return
        ids = json.loads(row["entries"])
        shown = [f"<@{uid}>" for uid in ids[:50]]
        embed = discord.Embed(title="Participants du giveaway", description="\\n".join(shown) if shown else "Aucun participant.", colour=discord.Colour.default())
        embed.add_field(name="Total", value=str(len(ids)))
        await ctx.send(embed=embed)

    @commands.group(name="end", invoke_without_command=True)
    @commands.guild_only()
    @permission_level(5)
    async def end(self, ctx: commands.Context):
        await ctx.send("Utilisation : +end giveaway <ID>")

    @end.command(name="giveaway")
    @commands.guild_only()
    @permission_level(5)
    async def end_giveaway(self, ctx: commands.Context, message_id: int):
        async with self.bot.db.connection.execute(
            "SELECT * FROM giveaways WHERE message_id=? AND guild_id=? AND status='active'",
            (message_id, ctx.guild.id)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            await ctx.send("Giveaway actif introuvable.")
            return
        await self.finish_one(dict(row))
        await ctx.send("Le giveaway a été terminé.")

    @commands.command(name="reroll")
    @commands.guild_only()
    @permission_level(5)
    async def reroll(self, ctx: commands.Context):
        async with self.bot.db.connection.execute(
            "SELECT * FROM giveaways WHERE guild_id=? AND status='finished' ORDER BY ends_at DESC LIMIT 1",
            (ctx.guild.id,)
        ) as cur:
            row = await cur.fetchone()
        if row is None:
            await ctx.send("Aucun giveaway terminé à relancer.")
            return
        entries = json.loads(row["entries"])
        guild = ctx.guild
        eligible = []
        for uid in entries:
            valid, _ = await self.check_conditions(guild, uid, row["conditions"], True)
            if valid:
                eligible.append(uid)
        data = json.loads(row["conditions"]) if row["conditions"] else {}
        forced_ids = [int(uid) for uid in data.get("forced_winners", [])]
        forced = []
        for uid in forced_ids:
            valid, _ = await self.check_conditions(guild, uid, row["conditions"], True)
            if valid:
                forced.append(uid)
        pool = [uid for uid in eligible if uid not in forced]
        winners = forced + (random.sample(pool, min(max(0, int(row["winners"]) - len(forced)), len(pool))) if pool else [])
        result = ", ".join(f"<@{uid}>" for uid in winners) if winners else "Aucun participant valide."
        await ctx.send(f"🎉 Nouveau tirage pour **{row['prize']}** : {result}")


    @commands.command(name="choose")
    @commands.guild_only()
    @permission_level(5)
    async def choose(self, ctx: commands.Context, *, args: str = ""):
        channel = ctx.channel
        prize = "Tirage"
        parts = args.split()
        if parts and parts[-1].startswith("<#") and parts[-1].endswith(">"):
            candidate = ctx.guild.get_channel(int(parts.pop() [2:-1]))
            if candidate:
                channel = candidate
        if parts:
            prize = " ".join(parts)
        view = GiveawayChooseView(self, ctx, prize, channel)
        await ctx.send(embed=view.preview(), view=view)

    async def draw_message(self, ctx: commands.Context, message_id: int, prize: str, winners_count: int,
                           emoji: str, conditions: str, target: discord.abc.Messageable):
        message = None
        for source_channel in ctx.guild.text_channels:
            try:
                message = await source_channel.fetch_message(message_id)
                break
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                continue
        if message is None:
            await ctx.send("Message introuvable dans les salons accessibles de ce serveur.")
            return
        reaction = next((item for item in message.reactions if str(item.emoji) == emoji), None)
        if reaction is None:
            await ctx.send(f"Aucune réaction {emoji} trouvée sur ce message.")
            return
        entrants = []
        async for user in reaction.users():
            if user.bot:
                continue
            valid, _ = await self.check_conditions(ctx.guild, user.id, conditions, True)
            if valid:
                entrants.append(user.id)
        data = json.loads(conditions) if conditions else {}
        forced = []
        for uid in [int(value) for value in data.get("forced_winners", [])]:
            valid, _ = await self.check_conditions(ctx.guild, uid, conditions, True)
            if valid:
                forced.append(uid)
        pool = [uid for uid in set(entrants) if uid not in forced]
        remaining = max(0, winners_count - len(forced))
        selected = forced + (random.sample(pool, min(remaining, len(pool))) if pool and remaining else [])
        result = ", ".join(f"<@{uid}>" for uid in selected) if selected else "Aucun participant éligible."
        await target.send(f"🎉 Tirage **{prize}** : {result}")

    @finish_due.before_loop
    async def before_finish_due(self):
        await self.bot.wait_until_ready()

        # Retry the one-time recovery only after Discord's guild/channel cache is ready.
        recovery_message_id = 1587184557998874737
        async with self.bot.db.connection.execute(
            "SELECT 1 FROM giveaways WHERE message_id=?", (recovery_message_id,)
        ) as cur:
            recovery_row = await cur.fetchone()
        if recovery_row is None:
            recovery_guild = self.bot.get_guild(1582373518484439102)
            recovery_channel = self.bot.get_channel(1585709591675805756)
            if recovery_guild is None or not isinstance(recovery_channel, discord.TextChannel):
                logging.error("Giveaway recovery: guild/channel unavailable for %s", recovery_message_id)
            else:
                try:
                    recovery_message = await recovery_channel.fetch_message(recovery_message_id)
                    recovery_embed = recovery_message.embeds[0] if recovery_message.embeds else None
                    if recovery_embed and recovery_embed.title:
                        recovery_prize = recovery_embed.title.removeprefix("Giveaway: ").strip()
                        recovery_end = recovery_message.created_at + timedelta(minutes=30)
                        await self.bot.db.connection.execute(
                            "INSERT OR IGNORE INTO giveaways(message_id,guild_id,channel_id,host_id,prize,winners,emoji,ends_at,conditions,button_mode,entries,status) VALUES(?,?,?,?,?,?,?,?,?,?,?, 'active')",
                            (recovery_message_id, recovery_guild.id, recovery_channel.id,
                             self.bot.owner_id or 0, recovery_prize, 1, "🎁",
                             recovery_end.isoformat(), "", 1, "[]")
                        )
                        await self.bot.db.connection.commit()
                        logging.warning("Recovered giveaway %s from its Discord message.", recovery_message_id)
                    else:
                        logging.error("Giveaway recovery: message %s has no usable embed", recovery_message_id)
                except (discord.NotFound, discord.Forbidden, discord.HTTPException, IndexError):
                    logging.exception("Could not recover giveaway message %s", recovery_message_id)


async def setup(bot: commands.Bot):
    await bot.add_cog(Giveaways(bot))
