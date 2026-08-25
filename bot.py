import discord
from discord.ext import commands

from config.settings import TOKEN


# =========================================================
# INTENTS
# =========================================================

intents = discord.Intents.default()
intents.message_content = True


# =========================================================
# BOT
# =========================================================

bot = commands.Bot(
    command_prefix="!",
    intents=intents,
    help_command=None
)


# =========================================================
# LOAD EXTENSIONS
# =========================================================

async def load_extensions():

    await bot.load_extension("events.ready")
    await bot.load_extension("events.error")
    await bot.load_extension("commands.general")
    await bot.load_extension("commands.voice")
    await bot.load_extension("commands.music")
    await bot.load_extension("commands.music_buttons")


# =========================================================
# SETUP HOOK
# =========================================================

@bot.event
async def setup_hook():

    await load_extensions()


# =========================================================
# MESSAGE HANDLER
# =========================================================

@bot.event
async def on_message(message):

    # -----------------------------------------------------
    # Bỏ qua chính bot
    # -----------------------------------------------------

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


        # -------------------------------------------------
        # Chỉ lấy những dòng bắt đầu bằng !play
        # -------------------------------------------------

        if line.lower().startswith("!play "):

            search = line[6:].strip()

            if search:

                play_requests.append(search)


    # =====================================================
    # CÓ NHIỀU !PLAY
    # =====================================================

    if len(play_requests) > 1:

        print(
            "================================================"
        )

        print(
            "[MULTI PLAY] Phát hiện nhiều bài trong message"
        )

        print(
            f"[MULTI PLAY] Số bài yêu cầu: "
            f"{len(play_requests)}"
        )


        for index, search in enumerate(
            play_requests,
            start=1
        ):

            print(
                f"[MULTI PLAY] {index}. {search}"
            )


        print(
            "================================================"
        )


        # -------------------------------------------------
        # Lấy Music Cog
        # -------------------------------------------------

        music_cog = bot.get_cog("Music")


        if music_cog is None:

            await message.channel.send(
                "❌ Music module chưa được tải."
            )

            return


        # -------------------------------------------------
        # Chuyển đổi message thành Context (ctx) để truyền
        # đồng bộ sang Music Cog
        # -------------------------------------------------

        ctx = await bot.get_context(message)


        # -------------------------------------------------
        # Gửi danh sách cho Music Cog
        # -------------------------------------------------

        await music_cog.play_multiple(
            ctx,
            play_requests
        )


        # -------------------------------------------------
        # QUAN TRỌNG:
        # Không gọi process_commands()
        #
        # Vì nếu gọi nó sẽ xử lý lại !play đầu tiên.
        # -------------------------------------------------

        return


    # =====================================================
    # MESSAGE BÌNH THƯỜNG
    # =====================================================

    await bot.process_commands(message)


# =========================================================
# RUN
# =========================================================

bot.run(TOKEN)