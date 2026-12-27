from __future__ import annotations

from discord.ext import commands


PERMISSION_COMMANDS: dict[int, list[str]] = {
    1: [
        "help", "helpall", "perms", "ping", "botinfo", "invite", "serverinfo",
        "userinfo", "roleinfo", "channelinfo", "avatar", "banner", "membercount",
        "servericon", "serverbanner", "channelcount", "rolecount", "categoryinfo",
        "servercreated", "onlinecount", "botcount", "randommember", "memberid",
        "roleid", "channelid", "serverowner", "memberroles", "mypermissions", "emojilist", "ticket", "ticketclose", "emojiinfo", "poll", "suggest",
    ],
    2: ["rolepanel", "rolelist", "rolemembers", "listchannels", "categorylist", "memberage", "topmembers"],
    3: ["sanctions", "warnings", "mute", "tempmute", "unmute", "staffcheck", "find", "vc", "case", "warncount", "rolecheck", "modlog", "messagelog", "voicelog", "boostlog", "rolelog", "nolog", "set"],
    4: ["warn", "avert", "clearwarnings", "kick", "nick", "clear"],
    5: ["addrole", "delrole", "removerole", "announce", "annonce", "say", "giveaway", "gaw"],
    6: ["adminlist", "allbots"],
    7: ["ban", "unban", "slowmode", "rolecolor", "deleterole", "deafen", "undeafen",
        "voicekick", "unwarn", "unbanall"],
    8: [
        "antispam", "bl", "unbl", "blist", "trust", "trust add",
        "trust remove", "trust list", "protect", "protect on", "protect off",
        "protect info", "setmodlog", "modlog", "setwelcome", "removewelcome",
        "lock", "unlock", "ticketsetup", "voicemove", "create", "settopic",
        "setchannelname", "createchannel", "createvoice", "createcategory",
        "rolehoist", "rolementionable", "renamechannel", "clonechannel", "setnsfw",
        "roleposition", "channelposition", "ticketadd", "ticketremove", "ticketrename",
        "ticketclaim", "tickettranscript", "rolemute", "unmuteall",
    ],
    9: ["setpermrole", "setprefix", "backup", "backuprestore", "deletechannel", "softban", "hackban"],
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
    # Seul le propriétaire du bot bénéficie du Trust automatique.
    if await bot.is_owner(ctx.author):
        return 9

    if await bot.db.is_blacklisted(ctx.guild.id, ctx.author.id):
        return 0

    # Les membres Trust disposent de tous les niveaux de commandes.
    if await bot.db.is_trusted(ctx.guild.id, ctx.author.id):
        return 9

    role_levels = await bot.db.get_role_levels(ctx.guild.id)
    member_role_ids = {role.id for role in getattr(ctx.author, "roles", [])}
    levels = [level for level, role_id in role_levels.items() if role_id in member_role_ids]
    return max(levels, default=0)


async def has_level(ctx: commands.Context, level: int) -> bool:
    return await get_member_level(ctx) >= level


def permission_level(level: int):
    async def predicate(ctx: commands.Context) -> bool:
        if await has_level(ctx, level):
            return True
        raise commands.CheckFailure(f"Cette commande nécessite la permission {level}.")
    return commands.check(predicate)
