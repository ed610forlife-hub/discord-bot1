from __future__ import annotations

import discord
import re
import aiohttp
from discord.ext import commands

from core.ui import HelpPanel, V2Panel
from core.permissions import permission_level
from cogs.management import HELP_DESCRIPTIONS



async def make_accessible_help_categories(bot: commands.Bot, ctx: commands.Context):
    """Retourne uniquement les commandes dont les vérifications d'accès passent pour cet utilisateur."""
    groups: dict[str, list[str]] = {}
    labels = {
        "moderation": "Modération", "mute": "Modération",
        "giveaways": "Giveaways", "logging_config": "Journalisation",
        "protection": "Protection", "advanced_protection": "Protection avancée",
        "configuration": "Configuration", "roles": "Gestion des rôles",
        "community": "Communauté", "tickets": "Tickets",
        "backup": "Sauvegardes", "utility": "Utilitaires",
        "management": "Gestion du bot", "profile_settings": "Profil et présence",
        "settings_extra": "Configuration globale", "automoderation": "Automodération",
        "logging_events": "Journalisation", "ai": "Assistant IA",
    }
    for command in bot.walk_commands():
        if command.hidden:
            continue
        try:
            if not await command.can_run(ctx):
                continue
        except commands.CommandError:
            continue
        module = command.cog.__class__.__module__.rsplit(".", 1)[-1] if command.cog else "other"
        category = labels.get(module, "Autres commandes")
        signature = command.signature.strip()
        invocation = f"{ctx.prefix}{command.qualified_name}" + (f" {signature}" if signature else "")
        description = (command.help or command.brief or command.short_doc
                       or HELP_DESCRIPTIONS.get(command.qualified_name)
                       or HELP_DESCRIPTIONS.get(command.name)
                       or "Commande disponible.")
        description = " ".join(description.strip().split())
        if len(description) > 90:
            description = description[:87].rstrip() + "..."
        aliases = " · Alias : " + ", ".join(ctx.prefix + alias for alias in command.aliases) if command.aliases else ""
        groups.setdefault(category, []).append(
            f"**{ctx.prefix}{command.qualified_name}** · {description} · `{invocation}`{aliases}"
        )
    return [(category, sorted(entries)) for category, entries in groups.items()]


class Utility(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.snipes: dict[int, dict] = {}

    @commands.Cog.listener()
    async def on_message_delete(self, message: discord.Message):
        if message.guild is None or message.author.bot:
            return
        filtered = getattr(self.bot, "_snipe_filtered_ids", set())
        if message.id in filtered:
            filtered.discard(message.id)
            return
        attachments = [
            {"filename": attachment.filename, "url": attachment.url}
            for attachment in message.attachments
        ]
        self.snipes[message.channel.id] = {
            "author": message.author,
            "content": message.content or "",
            "created_at": message.created_at,
            "attachments": attachments,
        }

    @commands.command(name="snipe", help="Affiche le dernier message supprimé dans le salon, avec ses pièces jointes.")
    @commands.guild_only()
    async def snipe(self, ctx: commands.Context):
        deleted = self.snipes.get(ctx.channel.id)
        if deleted is None:
            await ctx.send(view=V2Panel("Snipe", "Je n’ai trouvé aucun message supprimé récemment dans ce salon. Les messages supprimés avant l’activation du suivi ne sont pas disponibles."))
            return
        author = deleted["author"]
        content = discord.utils.escape_mentions(deleted["content"]) or "*Aucun contenu textuel.*"
        embed = discord.Embed(
            description=content[:4096],
            colour=discord.Colour.from_rgb(76, 0, 0),
            timestamp=deleted["created_at"],
        )
        embed.set_author(name=author.display_name, icon_url=author.display_avatar.url)
        attachments = deleted["attachments"]
        if attachments:
            links = "\n".join(f"[{discord.utils.escape_markdown(item['filename'])}]({item['url']})" for item in attachments[:10])
            if links:
                embed.description = (embed.description + "\n\n" + links)[:4096]
            image = next((item["url"] for item in attachments if item["filename"].lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp"))), None)
            if image:
                embed.set_image(url=image)
        await ctx.send(embed=embed, allowed_mentions=discord.AllowedMentions.none())

    @commands.command(name="ping")
    async def ping(self, ctx: commands.Context):
        await ctx.send(view=V2Panel("Latence", f"Temps de réponse de la connexion Discord : **{round(self.bot.latency * 1000)} ms**."))

    @commands.command(name="botinfo")
    async def botinfo(self, ctx: commands.Context):
        await ctx.send(view=V2Panel("Informations du bot",
            f"**Nom :** {self.bot.user}\n**Serveurs :** {len(self.bot.guilds)}\n"
            f"**Utilisateurs visibles :** {sum(g.member_count or 0 for g in self.bot.guilds)}\n"
            f"**discord.py :** {discord.__version__}"))

    @commands.command(name="invite")
    async def invite(self, ctx: commands.Context):
        url = discord.utils.oauth_url(self.bot.user.id, permissions=discord.Permissions(
            view_channel=True, send_messages=True, read_message_history=True,
            manage_messages=True, moderate_members=True, kick_members=True, ban_members=True,
            manage_roles=True, manage_channels=True, manage_nicknames=True, view_audit_log=True))
        await ctx.send(view=V2Panel("Inviter le bot", f"[Clique ici pour inviter le bot sur ton serveur]({url})"))

    @commands.command(name="help")
    async def help(self, ctx: commands.Context):
        categories = await make_accessible_help_categories(self.bot, ctx)
        await ctx.send(view=HelpPanel(ctx, categories))


    @commands.command(name="create", help="Crée un ou plusieurs emojis personnalisés depuis un emoji Discord, une image jointe ou un message.")
    @commands.guild_only()
    @permission_level(8)
    @commands.bot_has_guild_permissions(manage_emojis_and_stickers=True)
    async def create_emoji(self, ctx: commands.Context, *, arguments: str = ""):
        """Copie des emojis personnalisés, une image jointe ou les emojis d'un message."""
        emoji_pattern = re.compile(r"<(a?):([A-Za-z0-9_]{2,32}):(\d{15,25})>")
        supplied = emoji_pattern.findall(arguments)
        source_message = None

        if ctx.message.reference and ctx.message.reference.message_id:
            try:
                source_message = ctx.message.reference.resolved
                if source_message is None:
                    source_message = await ctx.channel.fetch_message(ctx.message.reference.message_id)
            except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                await ctx.send(view=V2Panel("Message introuvable", "Je ne peux pas accéder au message auquel tu réponds. Vérifie qu’il existe toujours et que le bot peut le lire."))
                return

        attachments = list(ctx.message.attachments)
        if not attachments and source_message is not None:
            attachments = list(source_message.attachments)

        created = []
        errors = []
        emoji_sources = []

        if supplied:
            names_after = emoji_pattern.sub(" ", arguments).strip().split()
            for index, (_, name, emoji_id) in enumerate(supplied):
                chosen_name = name
                if len(names_after) == len(supplied):
                    chosen_name = names_after[index]
                elif len(supplied) == 1 and names_after:
                    chosen_name = "_".join(names_after)
                emoji_sources.append((int(emoji_id), chosen_name, bool(supplied[index][0])))
        elif source_message is not None:
            emoji_sources = [(int(match[2]), match[1], bool(match[0])) for match in emoji_pattern.findall(source_message.content)]

        if emoji_sources:
            timeout = aiohttp.ClientTimeout(total=20)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                for emoji_id, name, animated in emoji_sources:
                    try:
                        extension = "gif" if animated else "png"
                        image_url = f"https://cdn.discordapp.com/emojis/{emoji_id}.{extension}"
                        async with session.get(image_url) as response:
                            if response.status != 200:
                                errors.append(
                                    f"{name}: Discord CDN inaccessible (HTTP {response.status}). "
                                    "L'emoji a peut-être été supprimé ou son identifiant est invalide."
                                )
                                continue
                            image_bytes = await response.read()

                        if not image_bytes:
                            errors.append(f"{name}: le fichier de l'emoji téléchargé est vide.")
                            continue

                        clean_name = re.sub(r"[^A-Za-z0-9_]", "_", name)[:32].strip("_")
                        if len(clean_name) < 2:
                            clean_name = f"emoji_{emoji_id % 100000}"

                        emoji = await ctx.guild.create_custom_emoji(
                            name=clean_name,
                            image=image_bytes,
                            reason=f"Emoji copié par {ctx.author} ({ctx.author.id})",
                        )
                        created.append(str(emoji))
                    except discord.RateLimited as error:
                        minutes = max(1, round(error.retry_after / 60))
                        errors.append(
                            f"{name}: Discord limite temporairement la création d'emojis sur ce serveur. "
                            f"Réessaie dans environ {minutes} minute(s)."
                        )
                    except discord.Forbidden:
                        errors.append(
                            f"{name}: Discord refuse la création. Vérifie la permission "
                            "**Gérer les expressions** du bot."
                        )
                    except discord.HTTPException as error:
                        detail = getattr(error, "text", None) or str(error)
                        errors.append(
                            f"{name}: Discord a refusé la création (HTTP {error.status}) : "
                            f"{detail[:180]}"
                        )
                    except (aiohttp.ClientError, TimeoutError) as error:
                        errors.append(
                            f"{name}: échec du téléchargement de l'emoji "
                            f"({type(error).__name__})."
                        )
        elif attachments:
            attachment = attachments[0]
            if attachment.size > 256 * 1024:
                await ctx.send(view=V2Panel("Image trop volumineuse", "L’image ne doit pas dépasser 256 Ko. Réduis sa taille ou choisis un fichier plus léger, puis réessaie."))
                return
            name = arguments.strip() or re.sub(r"[^A-Za-z0-9_]", "_", attachment.filename.rsplit(".", 1)[0])
            name = re.sub(r"[^A-Za-z0-9_]", "_", name)[:32]
            if len(name) < 2:
                await ctx.send(view=V2Panel("Nom invalide", "Le nom de l’emoji doit contenir entre 2 et 32 caractères. Utilise uniquement des lettres, des chiffres ou des underscores."))
                return
            try:
                image_bytes = await attachment.read()
                if len(image_bytes) > 256 * 1024:
                    await ctx.send(view=V2Panel("Image trop volumineuse", "L’image ne doit pas dépasser 256 Ko. Réduis sa taille ou choisis un fichier plus léger, puis réessaie."))
                    return
                emoji = await ctx.guild.create_custom_emoji(
                    name=name,
                    image=image_bytes,
                    reason=f"Emoji créé par {ctx.author} ({ctx.author.id})",
                )
                created.append(str(emoji))
            except discord.HTTPException as error:
                errors.append(f"{name}: création refusée par Discord (HTTP {error.status}).")
        else:
            await ctx.send(view=V2Panel(
                "Comment utiliser +create",
                "• +create <:emoji:id> nom : copie un emoji d'un autre serveur.\n"
                "• +create nom avec une image jointe : crée un emoji depuis l'image (256 Ko max).\n"
                "• Réponds à un message contenant des emojis personnalisés avec +create : ils seront tous copiés.\n"
                "Les emojis Unicode classiques ne peuvent pas être importés comme emojis personnalisés."
            ))
            return

        summary = []
        if created:
            summary.append(f"**{len(created)} emoji(s) créé(s) :** " + " ".join(created))
        if errors:
            summary.append("**Échecs :**\n" + "\n".join(errors[:10]))
        await ctx.send(view=V2Panel("Création d'emojis", "\n".join(summary) or "Aucun emoji n’a été créé. Vérifie les images, les noms et le nombre d’emplacements disponibles sur le serveur."))

    @commands.command(name="emojilist")
    @commands.guild_only()
    async def emojilist(self, ctx: commands.Context):
        emojis = [str(e) for e in ctx.guild.emojis]
        body = " ".join(emojis[:80]) or "Aucun emoji personnalisé."
        await ctx.send(view=V2Panel(f"Emojis du serveur · {len(emojis)}", body))

    @commands.command(name="emojiinfo")
    @commands.guild_only()
    async def emojiinfo(self, ctx: commands.Context, emoji: discord.Emoji):
        await ctx.send(view=V2Panel("Informations emoji",
            f"**Nom :** {emoji.name}\\n**ID :** `{emoji.id}`\\n**Animé :** {emoji.animated}\\n**Géré :** {emoji.managed}"))

    @commands.command(name="randommember")
    @commands.guild_only()
    async def randommember(self, ctx: commands.Context):
        import random
        candidates = [m for m in ctx.guild.members if not m.bot]
        if not candidates:
            await ctx.send(view=V2Panel("Aucun membre", "Je ne trouve aucun membre humain dans les données actuellement chargées."))
            return
        member = random.choice(candidates)
        await ctx.send(view=V2Panel("Membre aléatoire", f"Le membre sélectionné au hasard est {member.mention}."))

    @commands.command(name="memberid")
    @commands.guild_only()
    async def memberid(self, ctx: commands.Context, member: discord.Member):
        await ctx.send(view=V2Panel("Identifiant utilisateur", f"L’identifiant Discord de {member.mention} est `{member.id}`."))

    @commands.command(name="roleid")
    @commands.guild_only()
    async def roleid(self, ctx: commands.Context, role: discord.Role):
        await ctx.send(view=V2Panel("Identifiant du rôle", f"L’identifiant Discord du rôle {role.mention} est `{role.id}`."))

    @commands.command(name="channelid")
    @commands.guild_only()
    async def channelid(self, ctx: commands.Context, channel: discord.TextChannel | None = None):
        target = channel or ctx.channel
        await ctx.send(view=V2Panel("Identifiant du salon", f"L’identifiant Discord du salon {target.mention} est `{target.id}`."))


    @commands.command(name="servercreated")
    @commands.guild_only()
    async def servercreated(self, ctx: commands.Context):
        await ctx.send(view=V2Panel("Date de création", discord.utils.format_dt(ctx.guild.created_at, "F")))

    @commands.command(name="onlinecount")
    @commands.guild_only()
    async def onlinecount(self, ctx: commands.Context):
        online = sum(1 for m in ctx.guild.members if m.status != discord.Status.offline)
        await ctx.send(view=V2Panel("Membres en ligne", f"Le bot a actuellement **{online}** membre(s) en ligne ou absent(s) dans les données chargées."))

    @commands.command(name="botcount")
    @commands.guild_only()
    async def botcount(self, ctx: commands.Context):
        count = sum(1 for m in ctx.guild.members if m.bot)
        await ctx.send(view=V2Panel("Nombre de bots", f"**{count}** bot(s) sont actuellement présents dans les données chargées pour ce serveur."))

    @commands.command(name="topmembers")
    @commands.guild_only()
    async def topmembers(self, ctx: commands.Context):
        members = sorted((m for m in ctx.guild.members if not m.bot),
                         key=lambda m: (len(m.roles), m.joined_at or m.created_at), reverse=True)[:10]
        body = "\\n".join(f"{i}. {m.mention} · {len(m.roles)-1} rôle(s)" for i, m in enumerate(members, 1))
        await ctx.send(view=V2Panel("Membres avec le plus de rôles", body or "Aucun membre n’est disponible dans les données actuellement chargées par le bot."))


    @commands.command(name="serverowner")
    @commands.guild_only()
    async def serverowner(self, ctx: commands.Context):
        owner = ctx.guild.get_member(ctx.guild.owner_id)
        await ctx.send(view=V2Panel("Propriétaire du serveur",
            f"{owner.mention if owner else f'ID `{ctx.guild.owner_id}`'}"))

    @commands.command(name="memberroles")
    @commands.guild_only()
    async def memberroles(self, ctx: commands.Context, member: discord.Member | None = None):
        target = member or ctx.author
        roles = [r.mention for r in reversed(target.roles) if r != ctx.guild.default_role]
        await ctx.send(view=V2Panel(f"Rôles de {target.display_name}",
            "\\n".join(roles[:50]) or "Aucun rôle attribué."))

    @commands.command(name="mypermissions")
    @commands.guild_only()
    async def mypermissions(self, ctx: commands.Context):
        perms = ctx.author.guild_permissions
        active = [name.replace("_", " ").title() for name, value in perms if value]
        await ctx.send(view=V2Panel("Tes permissions Discord",
            ", ".join(active[:60]) or "Aucune permission spéciale."))


async def setup(bot: commands.Bot):
    await bot.add_cog(Utility(bot))
