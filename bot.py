import discord
from discord.ext import commands
import wavelink

from config.settings import (
    LAVALINK_PASSWORD,
    LAVALINK_URI,
    TOKEN,
)


# =========================================================
# INTENTS
# =========================================================

intents = discord.Intents.default()
intents.message_content = True


# =========================================================
# BOT CLASS
# =========================================================

class TomBot(commands.Bot):

    def __init__(self):

        super().__init__(
            command_prefix="!",
            intents=intents,
            help_command=None,
        )

    async def load_extensions(self):

        await self.load_extension("events.ready")
        await self.load_extension("events.error")
        await self.load_extension("commands.general")
        await self.load_extension("commands.voice")
        await self.load_extension("commands.music")
        await self.load_extension("commands.music_buttons")

    async def setup_hook(self):

        await self.load_extensions()

        node = wavelink.Node(
            identifier="main-lavalink",
            uri=LAVALINK_URI,
            password=LAVALINK_PASSWORD,
            retries=None,
            resume_timeout=60,
            inactive_player_timeout=300,
        )

        try:
            print(f"[LAVALINK] Đang kết nối tới node: {LAVALINK_URI}")
            await wavelink.Pool.connect(
                nodes=[node],
                client=self,
                cache_capacity=100,
            )
        except Exception as error:
            print(f"[LAVALINK ERROR] Không thể kết nối Lavalink: {error}")

    async def on_wavelink_node_ready(
        self,
        payload: wavelink.NodeReadyEventPayload,
    ):
        print(
            f"[LAVALINK] Node sẵn sàng: {payload.node.identifier} "
            f"| URI: {payload.node.uri} "
            f"| Resumed: {payload.resumed} "
            f"| Session: {payload.session_id}"
        )


bot = TomBot()


# =========================================================
# MESSAGE HANDLER
# =========================================================

@bot.event
async def on_message(message):

    # Bỏ qua chính bot
    if message.author.bot:
        return

    content = message.content.strip()

    # =====================================================
    # KIỂM TRA CÓ NHIỀU !PLAY TRONG CÙNG MESSAGE
    # =====================================================

    lines = content.splitlines()
    play_requests = []

    for line in lines:
        line = line.strip()
        if not line:
            continue

        if line.lower().startswith("!play "):
            search = line[6:].strip()
            if search:
                play_requests.append(search)

    if len(play_requests) > 1:
        print("================================================")
        print("[MULTI PLAY] Phát hiện nhiều bài trong message")
        print(f"[MULTI PLAY] Số bài yêu cầu: {len(play_requests)}")
        for index, search in enumerate(play_requests, start=1):
            print(f"[MULTI PLAY] {index}. {search}")
        print("================================================")

        music_cog = bot.get_cog("Music")

        if music_cog is None:
            await message.channel.send("❌ Music module chưa được tải.")
            return

        ctx = await bot.get_context(message)
        await music_cog.play_multiple(ctx, play_requests)
        return

    await bot.process_commands(message)


# =========================================================
# RUN
# =========================================================

bot.run(TOKEN)
