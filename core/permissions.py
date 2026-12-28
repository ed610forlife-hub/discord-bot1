from __future__ import annotations

from discord.ext import commands


PERMISSION_COMMANDS: dict[int, list[str]] = {
    1: [
        "help", "helpall", "perms", "ping", "botinfo", "invite", "serverinfo",
        "userinfo", "roleinfo", "avatar", "banner", "membercount",
        "servericon", "serverbanner", "rolecount",
        "servercreated", "onlinecount", "botcount", "randommember", "memberid",
        "roleid", "channelid", "serverowner", "memberroles", "mypermissions", "emojilist", "ticket", "ticketclose", "emojiinfo", "poll", "suggest",
    ],
    2: ["rolepanel", "rolelist", "rolemembers", "listchannels", "memberage", "topmembers"],
    3: ["soutien", "soutient", "antinsfw", "nsfw", "sanctions", "warnings", "mute", "tempmute", "unmute", "staffcheck", "find", "vc", "case", "warncount", "rolecheck", "modlog", "messagelog", "voicelog", "boostlog", "rolelog", "nolog", "set", "antispam", "antilink", "badwords", "badword", "antibadword", "antibadwords", "clearbadwords", "spam", "link", "strikes", "strike", "ancien", "punish", "punishment", "punishments", "punishmentsetup"],
    4: ["warn", "avert", "clearwarnings", "kick", "nick", "clear"],
    5: ["addrole", "delrole", "removerole", "say", "giveaway", "gaw"],
    6: ["adminlist", "allbots"],
    7: ["ban", "unban", "slowmode", "rolecolor", "deleterole", "deafen", "undeafen",
        "voicekick", "unwarn", "unbanall", "banlist"],
    8: [
        "bl", "unbl", "blist", "protect", "protect on", "protect off",
        "protect info", "setwelcome", "removewelcome",
        "lock", "unlock", "ticketsetup", "voicemove", "create", "settopic",
        "rolehoist", "setnsfw", "ticketadd", "ticketremove", "ticketrename",
        "ticketclaim", "tickettranscript", "rolemute", "unmuteall",
    ],
    9: [
        "setpermrole", "setprefix", "backup", "backuprestore", "softban", "hackban",
        "profile", "profile profil", "profile name", "profile pic",
        "setserver", "setserver profil", "setserver name",
        "playto", "watch", "listen", "compet", "activity", "removeactivity",
        "online", "idle", "dnd", "invisible", "settings",
        "prefix", "mainprefix", "alias", "alias add", "alias del", "theme", "reset", "resetall",
        "set profil", "set name", "set pic", "set banner", "set server",
        "set server profil", "set server name", "set server banner",
    ],
}


def required_level(command_name: str) -> int:
    normalized = command_name.lower().strip()
    for level, names in PERMISSION_COMMANDS.items():
        if normalized in names:
            return level
    return 1


async def get_member_level(ctx: commands.Context) -> int:
    if ctx.guild is None:
        return 0

    bot = ctx.bot
    # Buyer (BOT_OWNER_ID) et Owners (membres Trust) ont tous les droits.
    if await bot.is_owner(ctx.author):
        return 9

    if await bot.db.is_trusted(ctx.guild.id, ctx.author.id):
        return 9

    if await bot.db.is_blacklisted(ctx.guild.id, ctx.author.id):
        return 0

    role_levels = await bot.db.get_role_levels(ctx.guild.id)
    member_role_ids = {role.id for role in getattr(ctx.author, "roles", [])}
    levels = [level for level, role_ids in role_levels.items()
              if any(role_id in member_role_ids for role_id in role_ids)]
    return max(levels, default=0)


async def has_level(ctx: commands.Context, level: int) -> bool:
    return await get_member_level(ctx) >= level


def permission_level(level: int):
    async def predicate(ctx: commands.Context) -> bool:
        if await has_level(ctx, level):
            return True
        raise commands.CheckFailure(f"Cette commande nécessite la permission {level}.")
    return commands.check(predicate)
