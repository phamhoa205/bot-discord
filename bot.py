#phần code để tải các thư viện khi up lên server: Monkey Network vì phần Startup Command không edit được.
"""
# Import thư viện sys để làm việc với Python interpreter và đường dẫn module
import sys

# Import subprocess để chạy các lệnh bên ngoài, ở đây dùng để chạy pip install
import subprocess

# Import Path để xử lý đường dẫn file/thư mục
from pathlib import Path


# Lấy đường dẫn đến file requirements.txt
# __file__ là đường dẫn của file bot.py hiện tại
requirements_file = Path(__file__).parent / "requirements.txt"

# Tạo thư mục .packages để chứa các thư viện Python được cài đặt
packages_dir = Path(__file__).parent / ".packages"


# Kiểm tra xem file requirements.txt có tồn tại hay không
if requirements_file.exists():

    # Kiểm tra thư mục discord trong .packages
    # Dùng để xác định thư viện discord.py đã được cài đặt chưa
    discord_check = packages_dir / "discord"

    # Nếu chưa có thư viện discord.py thì tiến hành cài đặt
    if not discord_check.exists():

        # Hiển thị thông báo trên Console
        print("Installing required packages...")

        # Chạy lệnh pip install để cài đặt các thư viện trong requirements.txt
        subprocess.check_call([
            sys.executable,          # Sử dụng Python interpreter hiện tại
            "-m",                    # Chạy module pip
            "pip",
            "install",
            "--no-cache-dir",        # Không lưu cache để tiết kiệm dung lượng
            "--target",              # Chỉ định thư mục cài đặt
            str(packages_dir),       # Cài thư viện vào thư mục .packages
            "-r",                    # Đọc danh sách thư viện từ file
            str(requirements_file)   # Đường dẫn đến requirements.txt
        ])

    # Thêm thư mục .packages vào đường dẫn tìm kiếm module của Python
    # Nhờ đó Python có thể import các thư viện vừa cài đặt
    sys.path.insert(0, str(packages_dir))
"""

# Import thư viện discord.py sau khi đã đảm bảo thư viện được cài đặt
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