import asyncio
import os
import tempfile
import time

import discord
from discord.ext import commands
from gtts import gTTS

from config.settings import (
    TTS_LANGUAGE,
    VOICE_JOIN_MESSAGE,
)


# =========================================================
# VOICE COG
# =========================================================

class Voice(commands.Cog):

    def __init__(self, bot):

        self.bot = bot

        # -------------------------------------------------
        # Khóa TTS.
        #
        # Nếu nhiều người vào/rời cùng lúc hoặc có
        # !speak liên tục, bot sẽ nói lần lượt.
        # -------------------------------------------------

        self.tts_lock = asyncio.Lock()


    # =====================================================
    # GET VOICE CLIENT
    # =====================================================

    def get_voice_client(self, guild):

        if guild is None:
            return None

        return guild.voice_client


    # =====================================================
    # CREATE TTS FILE
    # =====================================================

    async def create_tts_file(self, text):

        loop = asyncio.get_running_loop()


        def generate():

            # -------------------------------------------------
            # Tạo file tạm.
            #
            # delete=False vì gTTS cần ghi file sau khi
            # file descriptor được đóng.
            # -------------------------------------------------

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

                tts.save(file_path)

                return file_path


            except Exception:

                # -------------------------------------------------
                # Nếu tạo TTS thất bại thì xóa file tạm.
                # -------------------------------------------------

                try:
                    os.remove(file_path)

                except OSError:
                    pass

                raise


        return await loop.run_in_executor(
            None,
            generate
        )


    # =====================================================
    # SPEAK TTS
    # =====================================================

    async def speak_text(self, guild, text):

        if guild is None:
            return False


        voice_client = self.get_voice_client(guild)

        if voice_client is None:

            print(
                f"[TTS] Guild {guild.id}: "
                "Bot chưa ở Voice Channel."
            )

            return False


        # -------------------------------------------------
        # Chỉ cho một TTS chạy tại một thời điểm.
        # -------------------------------------------------

        async with self.tts_lock:

            voice_client = self.get_voice_client(guild)

            if voice_client is None:
                return False


            # -------------------------------------------------
            # Lưu trạng thái nhạc trước khi TTS.
            #
            # Chỉ resume nếu trước đó thật sự đang phát.
            #
            # Nếu nhạc đang pause từ trước thì KHÔNG tự resume.
            # -------------------------------------------------

            was_playing = voice_client.is_playing()


            # -------------------------------------------------
            # PAUSE MUSIC
            # -------------------------------------------------

            if was_playing:

                print(
                    f"[TTS] Guild {guild.id}: "
                    "Pause music."
                )

                voice_client.pause()


            file_path = None


            try:

                # -------------------------------------------------
                # TẠO TTS
                # -------------------------------------------------

                start = time.perf_counter()

                file_path = await self.create_tts_file(
                    text
                )

                elapsed = time.perf_counter() - start

                print(
                    f"[TTS] Guild {guild.id}: "
                    f"Generate: {elapsed:.2f}s"
                )


                # -------------------------------------------------
                # Kiểm tra voice connection.
                # -------------------------------------------------

                if not voice_client.is_connected():

                    print(
                        f"[TTS] Guild {guild.id}: "
                        "Voice đã disconnect."
                    )

                    return False


                # -------------------------------------------------
                # Tạo audio source.
                #
                # Dùng FFmpeg giống music.py.
                # -------------------------------------------------

                audio_source = discord.FFmpegPCMAudio(
                    file_path
                )


                # -------------------------------------------------
                # FUTURE dùng để chờ TTS nói xong.
                # -------------------------------------------------

                finished = self.bot.loop.create_future()


                def after_tts(error):

                    if error:

                        print(
                            f"[TTS ERROR] "
                            f"Guild {guild.id}: "
                            f"{error}"
                        )


                    # -------------------------------------------------
                    # Callback chạy từ audio thread.
                    #
                    # Không set_result trực tiếp.
                    # -------------------------------------------------

                    if not finished.done():

                        self.bot.loop.call_soon_threadsafe(
                            finished.set_result,
                            error
                        )


                # -------------------------------------------------
                # Phát TTS
                # -------------------------------------------------

                print(
                    f"[TTS] Guild {guild.id}: "
                    f'Đang nói: "{text}"'
                )


                voice_client.play(
                    audio_source,
                    after=after_tts
                )


                # -------------------------------------------------
                # Chờ nói xong.
                # -------------------------------------------------

                await finished


                print(
                    f"[TTS] Guild {guild.id}: "
                    "Nói xong."
                )


                return True


            except Exception as error:

                print(
                    "================================================"
                )

                print(
                    f"[TTS ERROR] Guild {guild.id}"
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

                # -------------------------------------------------
                # Xóa file TTS tạm.
                # -------------------------------------------------

                if file_path:

                    try:

                        if os.path.exists(file_path):

                            os.remove(file_path)


                    except OSError as error:

                        print(
                            f"[TTS] Không thể xóa file: "
                            f"{error}"
                        )


                # -------------------------------------------------
                # RESUME MUSIC
                #
                # Chỉ resume nếu trước TTS đang phát.
                # -------------------------------------------------

                voice_client = self.get_voice_client(guild)

                if (
                    was_playing
                    and voice_client is not None
                    and voice_client.is_connected()
                    and voice_client.is_paused()
                ):

                    print(
                        f"[TTS] Guild {guild.id}: "
                        "Resume music."
                    )

                    voice_client.resume()


    # =====================================================
    # !SPEAK
    # =====================================================

    @commands.command(
        name="speak",
        help="Bot đọc lại nội dung bạn nhập. Ví dụ: !speak Xin chào mọi người"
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


        user_voice_channel = ctx.author.voice.channel


        # -------------------------------------------------
        # Bot chưa ở Voice.
        #
        # Không tự động kéo bot vào Voice khi !speak.
        # -------------------------------------------------

        voice_client = ctx.guild.voice_client

        if voice_client is None:

            return await ctx.send(
                "❌ Bot hiện chưa ở Voice Channel.\n"
                "Dùng `!join` hoặc `!play` trước."
            )


        # -------------------------------------------------
        # Bot và user phải cùng Voice Channel.
        # -------------------------------------------------

        if voice_client.channel != user_voice_channel:

            return await ctx.send(
                "❌ Bạn phải ở cùng Voice Channel với bot."
            )


        # -------------------------------------------------
        # Bắt đầu TTS.
        # -------------------------------------------------

        success = await self.speak_text(
            ctx.guild,
            text.strip()
        )


        if not success:

            return await ctx.send(
                "❌ Không thể phát giọng nói."
            )


    # =====================================================
    # USER VOICE STATE EVENT
    # =====================================================

    @commands.Cog.listener()
    async def on_voice_state_update(
        self,
        member,
        before,
        after
    ):

        # -------------------------------------------------
        # Bỏ qua bot.
        # -------------------------------------------------

        if member.bot:
            return


        # -------------------------------------------------
        # Lấy bot voice client.
        # -------------------------------------------------

        voice_client = member.guild.voice_client

        if voice_client is None:
            return


        # =================================================
        # USER RỜI VOICE
        # =================================================
        #
        # before.channel = Voice Channel
        # after.channel  = None
        #
        # Ví dụ:
        #
        # Minh Hòa đã đăng xuất khỏi server
        # =================================================

        if (
            before.channel is not None
            and after.channel is None
        ):

            # -------------------------------------------------
            # Chỉ thông báo nếu user vừa rời đúng channel
            # mà bot đang ở.
            # -------------------------------------------------

            if voice_client.channel != before.channel:
                return


            text = (
                f"{member.display_name} "
                f"đã đăng xuất khỏi server"
            )


            print(
                f"[VOICE LEAVE] "
                f"Guild {member.guild.id}: "
                f"{text}"
            )


            # -------------------------------------------------
            # Đọc thông báo.
            # -------------------------------------------------

            await self.speak_text(
                member.guild,
                text
            )


            return


        # =================================================
        # USER KHÔNG Ở VOICE
        # =================================================

        if after.channel is None:
            return


        # -------------------------------------------------
        # Nếu chỉ mute / unmute / deafen...
        # thì không xử lý.
        # -------------------------------------------------

        if before.channel == after.channel:
            return


        # =================================================
        # USER VÀO VOICE / CHUYỂN VOICE
        # =================================================

        # -------------------------------------------------
        # Chỉ thông báo nếu user vào đúng channel
        # mà bot đang ở.
        # -------------------------------------------------

        if voice_client.channel != after.channel:
            return


        # -------------------------------------------------
        # Tạo câu nói.
        #
        # Ví dụ:
        #
        # Minh Hòa đã sang campuchia
        # -------------------------------------------------

        text = (
            f"{member.display_name} "
            f"{VOICE_JOIN_MESSAGE}"
        )


        print(
            f"[VOICE JOIN] "
            f"Guild {member.guild.id}: "
            f"{text}"
        )


        # -------------------------------------------------
        # Đọc.
        # -------------------------------------------------

        await self.speak_text(
            member.guild,
            text
        )


    # =====================================================
    # !JOIN
    # =====================================================

    @commands.command()
    async def join(self, ctx):

        if ctx.author.voice is None:

            await ctx.send(
                "❌ Bạn chưa vào Voice Channel."
            )

            return


        voice_channel = ctx.author.voice.channel


        # -------------------------------------------------
        # Bot đang ở voice.
        # -------------------------------------------------

        if ctx.voice_client is not None:

            # -------------------------------------------------
            # Đã ở đúng channel.
            # -------------------------------------------------

            if ctx.voice_client.channel == voice_channel:

                await ctx.send(
                    f"ℹ️ Bot đã ở **{voice_channel.name}**."
                )

                return


            # -------------------------------------------------
            # Chuyển channel.
            # -------------------------------------------------

            await ctx.voice_client.move_to(
                voice_channel
            )

            await ctx.send(
                f"🔄 Đã chuyển sang **{voice_channel.name}**."
            )

            return


        # -------------------------------------------------
        # Bot chưa ở voice.
        # -------------------------------------------------

        await voice_channel.connect()

        await ctx.send(
            f"🔊 Đã vào **{voice_channel.name}**."
        )


    # =====================================================
    # !LEAVE
    # =====================================================

    @commands.command()
    async def leave(self, ctx):

        if ctx.voice_client is None:

            await ctx.send(
                "ℹ️ Bot hiện không ở Voice Channel nào."
            )

            return


        channel_name = ctx.voice_client.channel.name


        await ctx.voice_client.disconnect()


        await ctx.send(
            f"👋 Đã rời **{channel_name}**."
        )


# =========================================================
# SETUP
# =========================================================

async def setup(bot):

    await bot.add_cog(
        Voice(bot)
    )