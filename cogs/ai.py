from __future__ import annotations

import asyncio
import logging
import os
import re
import time
from collections import defaultdict, deque

import discord
from discord.ext import commands
from openai import AsyncOpenAI

log = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "Tu es l'assistant IA intégré à un bot Discord. "
    "Réponds en français par défaut, de façon naturelle, claire et concise. "
    "Adapte ta langue à celle du membre. Respecte les règles de sécurité et "
    "ne prétends pas pouvoir effectuer des actions Discord que tu n'as pas réalisées."
)


class MentionAI(commands.Cog):
    """Assistant conversationnel appelé uniquement lorsqu'un membre mentionne le bot."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.api_key = os.getenv("GROQ_API_KEY")
        self.model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        self.client = (
            AsyncOpenAI(
                api_key=self.api_key,
                base_url="https://api.groq.com/openai/v1",
            )
            if self.api_key
            else None
        )
        self.cooldowns: dict[int, float] = {}
        self.histories: dict[int, deque[dict[str, str]]] = defaultdict(
            lambda: deque(maxlen=10)
        )
        self.locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)

    @commands.Cog.listener("on_message")
    async def answer_when_mentioned(self, message: discord.Message):
        if message.author.bot or self.bot.user is None:
            return
        # Déclenchement si le bot est mentionné au début OU si le membre répond
        # directement à l'un de ses messages.
        is_mention = bool(
            re.match(rf"^\s*<@!?{self.bot.user.id}>(?:\s|$)", message.content)
        )
        is_reply_to_bot = False
        replied_message = None
        if message.reference is not None:
            replied_message = message.reference.resolved
            if replied_message is None:
                try:
                    replied_message = await message.channel.fetch_message(
                        message.reference.message_id
                    )
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    replied_message = None
            is_reply_to_bot = (
                replied_message is not None
                and replied_message.author.id == self.bot.user.id
            )
        if not (is_mention or is_reply_to_bot):
            return

        # L'IA est réservée au propriétaire du bot et aux membres Trust du serveur.
        owner_id = getattr(self.bot, "owner_id", None)
        is_owner = owner_id is not None and message.author.id == owner_id
        is_trusted = False
        if message.guild is not None and not is_owner:
            is_trusted = await self.bot.db.is_trusted(message.guild.id, message.author.id)
        if not (is_owner or is_trusted):
            return

        if self.client is None:
            await message.reply(
                "L'IA n'est pas encore configurée. Ajoute GROQ_API_KEY "
                "dans les variables d'environnement du service.",
                mention_author=False,
                allowed_mentions=discord.AllowedMentions.none(),
            )
            return

        now = time.monotonic()
        last_used = self.cooldowns.get(message.author.id, 0.0)
        if now - last_used < 3:
            return

        content = re.sub(r"<@!?\d+>", "", message.content).strip()
        if not content and message.attachments:
            content = "Le membre a envoyé une pièce jointe sans texte. Demande-lui de décrire son contenu."
        if not content:
            content = "Salut !"

        channel_id = message.channel.id
        async with self.locks[channel_id]:
            now = time.monotonic()
            if now - self.cooldowns.get(message.author.id, 0.0) < 3:
                return
            self.cooldowns[message.author.id] = now

            history = list(self.histories[channel_id])
            request_messages = [{"role": "system", "content": SYSTEM_PROMPT}]
            request_messages.extend(history)
            if is_reply_to_bot and replied_message is not None:
                quoted_answer = (replied_message.content or "").strip()
                if quoted_answer:
                    request_messages.append({
                        "role": "assistant",
                        "content": quoted_answer[:4000],
                    })
            request_messages.append({
                "role": "user",
                "content": f"{message.author.display_name}: {content}",
            })

            try:
                async with message.channel.typing():
                    completion = await self.client.chat.completions.create(
                        model=self.model,
                        messages=request_messages,
                        max_tokens=500,
                        temperature=0.7,
                    )
                answer = (completion.choices[0].message.content or "").strip()
                if not answer:
                    answer = "Je n'ai pas réussi à formuler une réponse. Réessaie."
            except Exception:
                log.exception("Erreur lors de l'appel à l'API Groq")
                await message.reply(
                    "Je rencontre un problème pour répondre. Réessaie dans un instant.",
                    mention_author=False,
                    allowed_mentions=discord.AllowedMentions.none(),
                )
                return

            self.histories[channel_id].append({
                "role": "user",
                "content": f"{message.author.display_name}: {content}",
            })
            self.histories[channel_id].append({"role": "assistant", "content": answer})

            chunks = [answer[i:i + 1900] for i in range(0, len(answer), 1900)]
            for index, chunk in enumerate(chunks):
                if index == 0:
                    await message.reply(
                        chunk,
                        mention_author=False,
                        allowed_mentions=discord.AllowedMentions.none(),
                    )
                else:
                    await message.channel.send(
                        chunk,
                        allowed_mentions=discord.AllowedMentions.none(),
                    )


async def setup(bot: commands.Bot):
    await bot.add_cog(MentionAI(bot))
