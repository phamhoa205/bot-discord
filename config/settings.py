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

# Câu nói thêm vào sau tên người dùng khi họ vào Voice.
#
# Ví dụ:
# "đã sang campuchia"
# "đã nhập ngũ"
# "đã gia nhập"
#
VOICE_JOIN_MESSAGE = "đã sang campuchia"


# Ngôn ngữ TTS.
#
# "vi" = Tiếng Việt
# "en" = Tiếng Anh
#
TTS_LANGUAGE = "vi"