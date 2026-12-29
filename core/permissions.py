from __future__ import annotations

from discord.ext import commands

PERMISSION_COMMANDS: dict[int, list[str]] = {
    1: ["help", "helpall", "perms", "ping", "botinfo", "invite", "serverinfo", "userinfo", "roleinfo", "avatar", "banner", "membercount", "servericon", "serverbanner", "rolecount", "servercreated", "onlinecount", "botcount", "randommember", "memberid", "roleid", "channelid", "serverowner", "memberroles", "mypermissions", "emojilist", "ticket", "ticketclose", "emojiinfo", "poll", "suggest"],
    2: ["rolepanel", "rolelist", "rolemembers", "listchannels", "memberage", "topmembers"],
    3: ["mp", "public", "soutien", "soutient", "antinsfw", "nsfw", "sanctions", "warnings", "mute", "tempmute", "unmute", "staffcheck", "find", "vc", "case", "warncount", "rolecheck", "modlog", "messagelog", "voicelog", "boostlog", "rolelog", "nolog", "set", "antispam", "antilink", "badwords", "badword", "antibadword", "antibadwords", "clearbadwords", "spam", "link", "strikes", "strike", "ancien", "punish", "punishment", "punishments", "punishmentsetup"],
    4: ["warn", "avert", "clearwarnings", "kick", "nick", "clear"],
    5: ["addrole", "delrole", "removerole", "say", "giveaway", "gaw"],
    6: ["adminlist", "allbots"],
    7: ["ban", "unban", "slowmode", "rolecolor", "deleterole", "deafen", "undeafen", "voicekick", "unwarn", "unbanall", "banlist"],
    8: ["autoreact", "autoreact add", "autoreact del", "autothread", "autothread add", "autothread del", "autopublish", "piconly", "piconly add", "piconly del", "sticky", "blbot", "bl", "unbl", "blist", "protect", "protect on", "protect off", "protect info", "setwelcome", "removewelcome", "lock", "unlock", "ticketsetup", "voicemove", "create", "settopic", "rolehoist", "setnsfw", "ticketadd", "ticketremove", "ticketrename", "ticketclaim", "tickettranscript", "rolemute", "unmuteall"],
    9: ["setperm", "del perm", "delperm", "clearperms", "change", "changeall", "setprefix", "backup", "backuprestore", "softban", "hackban", "profile", "profile profil", "profile name", "profile pic", "setserver", "setserver profil", "setserver name", "playto", "watch", "listen", "compet", "activity", "removeactivity", "online", "idle", "dnd", "invisible", "settings", "prefix", "mainprefix", "alias", "alias add", "alias del", "theme", "reset", "resetall", "set profil", "set name", "set pic", "set banner", "set server", "set server profil", "set server name", "set server banner"],
}

def required_level(command_name: str) -> int:
    normalized = command_name.lower().strip()
    for level, names in PERMISSION_COMMANDS.items():
        if normalized in names:
            return level
    return 1

async def _is_owner(ctx) -> bool:
    return await ctx.bot.is_owner(ctx.author)

async def _is_trusted(ctx) -> bool:
    return ctx.guild is not None and await ctx.bot.db.is_trusted(ctx.guild.id, ctx.author.id)

async def get_member_level(ctx: commands.Context) -> int:
    if ctx.guild is None:
        return 0
    if await _is_owner(ctx) or await _is_trusted(ctx):
        return 9
    if await ctx.bot.db.is_blacklisted(ctx.guild.id, ctx.author.id):
        return 0
    db = ctx.bot.db.connection
    role_ids = [r.id for r in getattr(ctx.author, "roles", [])]
    subjects = [("member", ctx.author.id)]
    subjects.extend(("role", rid) for rid in role_ids)
    levels = []
    channel_id = getattr(getattr(ctx, "channel", None), "id", 0)
    for kind, subject_id in subjects:
        async with db.execute(
            "SELECT permission FROM permission_grants WHERE guild_id=? AND subject_type=? AND subject_id=? AND (channel_id=0 OR channel_id=?)",
            (ctx.guild.id, kind, subject_id, channel_id),
        ) as cur:
            rows = await cur.fetchall()
        for row in rows:
            if str(row["permission"]).isdigit():
                levels.append(int(row["permission"]))
    role_levels = await ctx.bot.db.get_role_levels(ctx.guild.id)
    role_set = set(role_ids)
    levels.extend(level for level, ids in role_levels.items() if any(rid in role_set for rid in ids))
    return max(levels, default=0)

async def has_level(ctx: commands.Context, level: int) -> bool:
    return await get_member_level(ctx) >= level

async def has_command_access(ctx: commands.Context, default_level: int | None = None) -> bool:
    if ctx.guild is None:
        return await _is_owner(ctx)
    if await _is_owner(ctx):
        return True
    if await _is_trusted(ctx):
        return True
    if await ctx.bot.db.is_blacklisted(ctx.guild.id, ctx.author.id):
        return False

    command_name = ctx.command.qualified_name.lower() if ctx.command else ""
    db = ctx.bot.db.connection
    async with db.execute("SELECT permission FROM permission_command_overrides WHERE command_name=?", (command_name,)) as cur:
        override = await cur.fetchone()
    permission = str(override["permission"]).lower() if override else str(default_level or required_level(command_name))

    if permission == "buyer":
        return False
    if permission == "owner":
        return False
    if permission == "off":
        return False
    if permission == "everyone":
        return True
    if permission == "public":
        return await _public_access(ctx)

    async with db.execute("SELECT enabled FROM public_command_settings WHERE guild_id=?", (ctx.guild.id,)) as cur:
        public_row = await cur.fetchone()
    async with db.execute("SELECT mode FROM public_channel_overrides WHERE guild_id=? AND channel_id=?", (ctx.guild.id, ctx.channel.id)) as cur:
        channel_row = await cur.fetchone()
    if channel_row and channel_row["mode"] == "deny":
        public_enabled = False
    elif channel_row and channel_row["mode"] == "allow":
        public_enabled = True
    else:
        public_enabled = bool(public_row and public_row["enabled"])

    # Le mode public ouvre uniquement les commandes de niveau 1 par défaut.
    if public_enabled and permission == "1" and command_name in PERMISSION_COMMANDS[1]:
        return True

    if permission.isdigit():
        needed = int(permission)
        if await get_member_level(ctx) >= needed:
            return True

    subjects = [("member", ctx.author.id)]
    subjects.extend(("role", r.id) for r in getattr(ctx.author, "roles", []))
    for kind, subject_id in subjects:
        async with db.execute(
            "SELECT 1 FROM permission_grants WHERE guild_id=? AND subject_type=? AND subject_id=? AND permission=? AND (channel_id=0 OR channel_id=?) LIMIT 1",
            (ctx.guild.id, kind, subject_id, command_name, ctx.channel.id),
        ) as cur:
            if await cur.fetchone():
                return True
    return False

async def _public_access(ctx) -> bool:
    db = ctx.bot.db.connection
    async with db.execute("SELECT enabled FROM public_command_settings WHERE guild_id=?", (ctx.guild.id,)) as cur:
        row = await cur.fetchone()
    async with db.execute("SELECT mode FROM public_channel_overrides WHERE guild_id=? AND channel_id=?", (ctx.guild.id, ctx.channel.id)) as cur:
        channel = await cur.fetchone()
    if channel:
        return channel["mode"] == "allow"
    return bool(row and row["enabled"])

def permission_level(level: int):
    async def predicate(ctx: commands.Context) -> bool:
        if await has_command_access(ctx, level):
            return True
        raise commands.CheckFailure(f"Tu n'as pas la permission d'utiliser cette commande. Niveau requis : {level}.")
    return commands.check(predicate)
