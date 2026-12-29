import asyncio
import os
import tempfile
import time

import discord
from discord.ext import commands
from gtts import gTTS
import wavelink

from config.settings import (
    TTS_LANGUAGE,
)


# =========================================================
# VOICE COG
# =========================================================

class Voice(commands.Cog):

    def __init__(
        self,
        bot
    ):

        self.bot = bot

        # -------------------------------------------------
        # TTS LOCK
        #
        # Chỉ cho phép một TTS chạy tại một thời điểm
        # trong toàn bộ bot.
        #
        # Ví dụ:
        #
        # User A vào Voice
        # User B vào Voice ngay sau đó
        #
        # => TTS A chạy xong
        # => TTS B mới chạy
        # -------------------------------------------------

        self.tts_lock = asyncio.Lock()

    # =====================================================
    # GET VOICE CLIENT
    # =====================================================

    def get_voice_client(
        self,
        guild
    ):

        if guild is None:
            return None

        return guild.voice_client

    def is_voice_connected(
        self,
        voice_client
    ):

        if voice_client is None:
            return False

        if isinstance(voice_client, wavelink.Player):
            return bool(voice_client.connected)

        return bool(voice_client.is_connected())

    # =====================================================
    # GET MUSIC COG
    # =====================================================

    def get_music_cog(
        self
    ):

        return self.bot.get_cog(
            "Music"
        )

    # =====================================================
    # CREATE TTS FILE
    # =====================================================

    async def create_tts_file(
        self,
        text
    ):

        loop = asyncio.get_running_loop()

        def generate():

            file = tempfile.NamedTemporaryFile(
                suffix=".mp3",
                delete=False
            )

            file_path = file.name

            file.close()

            try:

                tts = gTTS(
                    text=text,
                    lang=TTS_LANGUAGE,
                    slow=False
                )

                tts.save(
                    file_path
                )

                return file_path

            except Exception:

                try:

                    os.remove(
                        file_path
                    )

                except OSError:
                    pass

                raise

        return await loop.run_in_executor(
            None,
            generate
        )

    # =====================================================
    # SPEAK TEXT
    # =====================================================

    async def speak_text(
        self,
        guild,
        text
    ):

        if guild is None:
            return False

        # -------------------------------------------------
        # Chỉ một TTS tại một thời điểm.
        # -------------------------------------------------

        async with self.tts_lock:

            return await self._speak_text_locked(
                guild,
                text
            )

    # =====================================================
    # SPEAK TEXT - LOCKED
    # =====================================================

    async def _speak_text_locked(
        self,
        guild,
        text
    ):

        if guild is None:
            return False

        guild_id = guild.id

        # -------------------------------------------------
        # Lấy VoiceClient.
        # -------------------------------------------------

        voice_client = (
            self.get_voice_client(
                guild
            )
        )

        if voice_client is None:

            print(
                f"[TTS] Guild {guild_id}: "
                "Bot chưa ở Voice Channel."
            )

            return False

        if not self.is_voice_connected(voice_client):

            print(
                f"[TTS] Guild {guild_id}: "
                "VoiceClient chưa connected."
            )

            return False

        # -------------------------------------------------
        # Lấy Music Cog.
        # -------------------------------------------------

        music_cog = (
            self.get_music_cog()
        )

        music_state = None

        # =================================================
        # PREPARE MUSIC
        # =================================================

        if music_cog is not None:

            try:

                music_state = (
                    await music_cog.prepare_for_tts(
                        guild
                    )
                )

            except Exception as error:

                print(
                    f"[TTS] Guild {guild_id}: "
                    f"Prepare music error: {error}"
                )

                music_state = None

        # -------------------------------------------------
        # Tạo file TTS.
        # -------------------------------------------------

        file_path = None

        try:

            # =================================================
            # GENERATE TTS
            # =================================================

            start = time.perf_counter()

            file_path = (
                await self.create_tts_file(
                    text
                )
            )

            elapsed = (
                time.perf_counter()
                - start
            )

            print(
                f"[TTS] Guild {guild_id}: "
                f"Generate: {elapsed:.2f}s"
            )

            # =================================================
            # CHECK VOICE CONNECTION
            # =================================================

            voice_client = (
                self.get_voice_client(
                    guild
                )
            )

            if (
                voice_client is None
                or not voice_client.is_connected()
            ):

                print(
                    f"[TTS] Guild {guild_id}: "
                    "Voice đã disconnect."
                )

                return False

            # -------------------------------------------------
            # Nếu có audio cũ vẫn còn process:
            #
            # Chờ một chút để FFmpeg cũ terminate hoàn toàn.
            #
            # Không cần sleep dài.
            # -------------------------------------------------

            if (
                voice_client.is_playing()
                or voice_client.is_paused()
            ):

                try:

                    voice_client.stop()

                except Exception:
                    pass

                await asyncio.sleep(
                    0.05
                )

            # =================================================
            # CREATE TTS AUDIO
            # =================================================

            audio_source = (
                discord.FFmpegPCMAudio(
                    file_path,
                    before_options=(
                        "-vn"
                    ),
                    options=(
                        "-vn"
                    )
                )
            )

            # =================================================
            # FUTURE
            # =================================================

            finished = (
                self.bot.loop.create_future()
            )

            def after_tts(
                error
            ):

                if error:

                    print(
                        f"[TTS ERROR] "
                        f"Guild {guild_id}: "
                        f"{error}"
                    )

                if not finished.done():

                    self.bot.loop.call_soon_threadsafe(
                        finished.set_result,
                        error
                    )

            # =================================================
            # PLAY TTS
            # =================================================

            print(
                f"[TTS] Guild {guild_id}: "
                f'Đang nói: "{text}"'
            )

            try:

                voice_client.play(
                    audio_source,
                    after=after_tts
                )

            except Exception as error:

                print(
                    f"[TTS PLAY ERROR] "
                    f"Guild {guild_id}: "
                    f"{error}"
                )

                return False

            # =================================================
            # WAIT TTS FINISH
            # =================================================

            await finished

            print(
                f"[TTS] Guild {guild_id}: "
                "Nói xong."
            )

            return True

        except Exception as error:

            print(
                "================================================"
            )

            print(
                f"[TTS ERROR] Guild {guild_id}"
            )

            print(
                f"Text: {text}"
            )

            print(
                f"Error: {error}"
            )

            print(
                "================================================"
            )

            return False

        finally:

            # =================================================
            # DELETE TEMP FILE
            # =================================================

            if file_path:

                try:

                    if os.path.exists(
                        file_path
                    ):

                        os.remove(
                            file_path
                        )

                except OSError as error:

                    print(
                        f"[TTS] Guild {guild_id}: "
                        f"Không thể xóa file TTS: "
                        f"{error}"
                    )

            # =================================================
            # RESUME MUSIC
            # =================================================

            if (
                music_cog is not None
                and music_state is not None
            ):

                try:

                    await music_cog.resume_after_tts(
                        guild,
                        music_state
                    )

                except Exception as error:

                    print(
                        f"[TTS RESUME ERROR] "
                        f"Guild {guild_id}: "
                        f"{error}"
                    )

    # =====================================================
    # !SPEAK
    # =====================================================

    @commands.command(
        name="speak",
        help=(
            "Bot đọc lại nội dung bạn nhập. "
            "Ví dụ: !speak Xin chào mọi người"
        )
    )
    async def speak(
        self,
        ctx,
        *,
        text: str = None
    ):

        # -------------------------------------------------
        # Không có nội dung.
        # -------------------------------------------------

        if not text or not text.strip():

            return await ctx.send(
                "❌ Bạn cần nhập nội dung muốn bot nói.\n"
                "Ví dụ: `!speak Xin chào mọi người`"
            )

        # -------------------------------------------------
        # User phải ở Voice.
        # -------------------------------------------------

        if ctx.author.voice is None:

            return await ctx.send(
                "❌ Bạn chưa vào Voice Channel."
            )

        user_voice_channel = (
            ctx.author.voice.channel
        )

        # -------------------------------------------------
        # Bot phải ở Voice.
        # -------------------------------------------------

        voice_client = (
            ctx.guild.voice_client
        )

        if voice_client is None:

            return await ctx.send(
                "❌ Bot hiện chưa ở Voice Channel.\n"
                "Dùng `!join` hoặc `!play` trước."
            )

        # -------------------------------------------------
        # User và bot phải cùng channel.
        # -------------------------------------------------

        if (
            voice_client.channel
            != user_voice_channel
        ):

            return await ctx.send(
                "❌ Bạn phải ở cùng Voice Channel với bot."
            )

        # -------------------------------------------------
        # TTS
        # -------------------------------------------------

        success = await self.speak_text(
            ctx.guild,
            text.strip()
        )

        if not success:

            await ctx.send(
                "❌ Không thể phát giọng nói."
            )

    # =====================================================
    # !JOIN
    # =====================================================

    @commands.command(
        name="join",
        help="Bot vào Voice Channel của bạn."
    )
    async def join(
        self,
        ctx
    ):

        if ctx.author.voice is None:

            return await ctx.send(
                "❌ Bạn chưa vào Voice Channel."
            )

        voice_channel = (
            ctx.author.voice.channel
        )

        voice_client = (
            ctx.voice_client
        )

        # =================================================
        # BOT ĐANG Ở VOICE
        # =================================================

        if voice_client is not None:

            # -------------------------------------------------
            # Đã ở đúng channel.
            # -------------------------------------------------

            if (
                voice_client.channel
                == voice_channel
            ):

                return await ctx.send(
                    f"ℹ️ Bot đã ở "
                    f"**{voice_channel.name}**."
                )

            # -------------------------------------------------
            # Chuyển channel.
            # -------------------------------------------------

            await voice_client.move_to(
                voice_channel
            )

            return await ctx.send(
                f"🔄 Đã chuyển sang "
                f"**{voice_channel.name}**."
            )

        # =================================================
        # BOT CHƯA Ở VOICE
        # =================================================

        await voice_channel.connect()

        await ctx.send(
            f"🔊 Đã vào "
            f"**{voice_channel.name}**."
        )

    # =====================================================
    # !LEAVE
    # =====================================================

    @commands.command(
        name="leave",
        help="Bot rời Voice Channel."
    )
    async def leave(
        self,
        ctx
    ):

        voice_client = (
            ctx.voice_client
        )

        if voice_client is None:

            return await ctx.send(
                "ℹ️ Bot hiện không ở Voice Channel nào."
            )

        channel_name = (
            voice_client.channel.name
            if voice_client.channel
            else "Voice Channel"
        )

        if isinstance(voice_client, wavelink.Player):
            voice_client.queue.clear()
            voice_client.queue.mode = wavelink.QueueMode.normal

        await voice_client.disconnect()

        music_cog = self.get_music_cog()
        if music_cog is not None:
            await music_cog.refresh_music_panel(ctx.guild.id)

        await ctx.send(
            f"👋 Đã rời "
            f"**{channel_name}**."
        )


# =========================================================
# SETUP
# =========================================================

async def setup(
    bot
):

    await bot.add_cog(
        Voice(bot)
    )