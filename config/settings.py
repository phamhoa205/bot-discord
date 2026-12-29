import os

from dotenv import load_dotenv


# =========================================================
# ENV
# =========================================================

load_dotenv()


# =========================================================
# DISCORD
# =========================================================

TOKEN = os.getenv("DISCORD_TOKEN")


if TOKEN is None:
    raise ValueError(
        "Không tìm thấy DISCORD_TOKEN trong file .env"
    )


# =========================================================
# LAVALINK v4 CONFIG
# =========================================================

# Node công cộng Lavalink v4 mặc định (dự phòng khi chưa cấu hình ENV).
# Khuyến nghị đặt LAVALINK_URI và LAVALINK_PASSWORD trong .env hoặc
# tab Biến môi trường trên Wispbyte.
#
LAVALINK_URI = (
    os.getenv(
        "LAVALINK_URI",
        "https://lava-v4.ajieblogs.eu.org:443",
    ).strip()
)

LAVALINK_PASSWORD = (
    os.getenv(
        "LAVALINK_PASSWORD",
        "https://dsc.gg/ajidevserver",
    ).strip()
)


# =========================================================
# VOICE / TTS CONFIG
# =========================================================

# Ngôn ngữ TTS.
#
# "vi" = Tiếng Việt
# "en" = Tiếng Anh
#
TTS_LANGUAGE = "vi"
