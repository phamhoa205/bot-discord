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
# VOICE / TTS CONFIG
# =========================================================

# Ngôn ngữ TTS.
#
# "vi" = Tiếng Việt
# "en" = Tiếng Anh
#
TTS_LANGUAGE = "vi"