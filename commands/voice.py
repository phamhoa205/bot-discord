import asyncio
import os
import tempfile
import time
from urllib.parse import quote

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

    def __init__(self, bot):
        self.bot = bot
        self.tts_lock = asyncio.Lock()

    # =====================================================
    # HELPERS
    # =====================================================

    def get_voice_client(self, guild):
        if guild is None:
            return None
        return guild.voice_client

    def is_voice_connected(self, voice_client):
        if voice_client is None:
            return False
        if isinstance(voice_client, wavelink.Player):
            return bool(voice_client.connected)
        return bool(voice_client.is_connected())

    def get_music_cog(self):
        return self.bot.get_cog("Music")

    def split_tts_text(self, text: str, max_len: int = 180) -> list[str]:
        """Tách câu dài thành các đoạn <= 180 ký tự cho Google Translate TTS."""
        words = text.strip().split()
        if not words:
            return []

        chunks = []
        current = ""

        for word in words:
            if len(word) > max_len:
                if current:
                    chunks.append(current)
                    current = ""
                for i in range(0, len(word), max_len):
                    chunks.append(word[i : i + max_len])
                continue

            candidate = f"{current} {word}".strip() if current else word
            if len(candidate) <= max_len:
                current = candidate
            else:
                chunks.append(current)
                current = word

        if current:
            chunks.append(current)

        return chunks

    def build_google_tts_url(self, chunk: str) -> str:
        return (
            "https://translate.google.com/translate_tts"
            f"?ie=UTF-8&q={quote(chunk, safe='')}"
            f"&tl={TTS_LANGUAGE}&client=tw-ob"
        )

    # =====================================================
    # FAST PATH: SPEAK DIRECTLY VIA WAVELINK (NO DISCONNECT)
    # =====================================================

    async def speak_via_wavelink(
        self,
        guild: discord.Guild,
        player: wavelink.Player,
        text: str,
    ) -> bool:
        """Phát TTS trực tiếp qua Wavelink Player — không rời/vào lại Voice (không kêu tinh tinh)."""
        music_cog = self.get_music_cog()
        if music_cog is None:
            return False

        chunks = self.split_tts_text(text)
        if not chunks:
            return False

        start = time.perf_counter()
        tts_tracks: list[wavelink.Playable] = []

        for chunk in chunks:
            tts_url = self.build_google_tts_url(chunk)
            try:
                results = await wavelink.Playable.search(tts_url)
            except Exception as error:
                print(f"[TTS WAVELINK SEARCH ERROR] {error}")
                return False

            if not results:
                return False

            track = (
                results.tracks[0]
                if isinstance(results, wavelink.Playlist)
                else results[0]
            )
            tts_tracks.append(track)

        guild_id = guild.id
        saved_track = player.current
        saved_position = int(player.position or 0)
        saved_paused = player.paused

        music_cog.tts_playing.add(guild_id)

        try:
            elapsed = time.perf_counter() - start
            print(
                f'[TTS WAVELINK] Guild {guild_id} ({elapsed:.2f}s): '
                f'Đang nói: "{text}"'
            )

            for tts_track in tts_tracks:
                done_future = self.bot.loop.create_future()
                music_cog.tts_done_futures[guild_id] = done_future

                await player.play(tts_track, replace=True)

                try:
                    await asyncio.wait_for(done_future, timeout=30.0)
                except asyncio.TimeoutError:
                    print(f"[TTS WAVELINK] Guild {guild_id}: Timeout chờ TTS.")
                    break

            print(f"[TTS WAVELINK] Guild {guild_id}: Nói xong.")
            return True

        except Exception as error:
            print(f"[TTS WAVELINK ERROR] Guild {guild_id}: {error}")
            return False

        finally:
            music_cog.tts_done_futures.pop(guild_id, None)

            if saved_track is not None and player.connected:
                try:
                    await player.play(
                        saved_track,
                        start=saved_position,
                        paused=saved_paused,
                    )
                    print(
                        f"[TTS WAVELINK] Guild {guild_id}: "
                        f"Phát tiếp {saved_track.title} "
                        f"từ {saved_position / 1000:.2f}s"
                    )
                except Exception as error:
                    print(
                        f"[TTS WAVELINK RESUME ERROR] "
                        f"Guild {guild_id}: {error}"
                    )

            music_cog.tts_playing.discard(guild_id)

    # =====================================================
    # FALLBACK: CREATE LOCAL TTS FILE (gTTS + FFmpeg)
    # =====================================================

    async def create_tts_file(self, text):
        loop = asyncio.get_running_loop()

        def generate():
            file = tempfile.NamedTemporaryFile(
                suffix=".mp3",
                delete=False,
            )
            file_path = file.name
            file.close()

            try:
                tts = gTTS(
                    text=text,
                    lang=TTS_LANGUAGE,
                    slow=False,
                )
                tts.save(file_path)
                return file_path
            except Exception:
                try:
                    os.remove(file_path)
                except OSError:
                    pass
                raise

        return await loop.run_in_executor(None, generate)

    # =====================================================
    # SPEAK TEXT
    # =====================================================

    async def speak_text(self, guild, text):
        if guild is None:
            return False

        async with self.tts_lock:
            return await self._speak_text_locked(guild, text)

    async def _speak_text_locked(self, guild, text):
        if guild is None:
            return False

        guild_id = guild.id
        voice_client = self.get_voice_client(guild)

        if voice_client is None:
            print(f"[TTS] Guild {guild_id}: Bot chưa ở Voice Channel.")
            return False

        if not self.is_voice_connected(voice_client):
            print(f"[TTS] Guild {guild_id}: VoiceClient chưa connected.")
            return False

        # -------------------------------------------------
        # ƯU TIÊN: Nếu đang dùng Wavelink Player, phát TTS
        # trực tiếp qua Lavalink để KHÔNG kêu tinh tinh và
        # nói gần như tức thì.
        # -------------------------------------------------
        if isinstance(voice_client, wavelink.Player):
            ok = await self.speak_via_wavelink(guild, voice_client, text)
            if ok:
                return True
            print(
                f"[TTS] Guild {guild_id}: "
                "Lavalink TTS không khả dụng, chuyển sang gTTS dự phòng."
            )

        # -------------------------------------------------
        # FALLBACK: gTTS + FFmpegPCMAudio (discord.VoiceClient)
        # -------------------------------------------------
        music_cog = self.get_music_cog()
        music_state = None

        if music_cog is not None:
            try:
                music_state = await music_cog.prepare_for_tts(guild)
            except Exception as error:
                print(f"[TTS] Guild {guild_id}: Prepare music error: {error}")
                music_state = None

        file_path = None

        try:
            start = time.perf_counter()
            file_path = await self.create_tts_file(text)
            elapsed = time.perf_counter() - start
            print(f"[TTS] Guild {guild_id}: Generate: {elapsed:.2f}s")

            voice_client = self.get_voice_client(guild)
            if (
                voice_client is None
                or isinstance(voice_client, wavelink.Player)
                or not voice_client.is_connected()
            ):
                print(f"[TTS] Guild {guild_id}: Voice đã disconnect.")
                return False

            if voice_client.is_playing() or voice_client.is_paused():
                try:
                    voice_client.stop()
                except Exception:
                    pass
                await asyncio.sleep(0.05)

            audio_source = discord.FFmpegPCMAudio(
                file_path,
                before_options="-vn",
                options="-vn",
            )

            finished = self.bot.loop.create_future()

            def after_tts(error):
                if error:
                    print(f"[TTS ERROR] Guild {guild_id}: {error}")
                if not finished.done():
                    self.bot.loop.call_soon_threadsafe(
                        finished.set_result,
                        error,
                    )

            print(f'[TTS] Guild {guild_id}: Đang nói: "{text}"')

            try:
                voice_client.play(audio_source, after=after_tts)
            except Exception as error:
                print(f"[TTS PLAY ERROR] Guild {guild_id}: {error}")
                return False

            await finished
            print(f"[TTS] Guild {guild_id}: Nói xong.")
            return True

        except Exception as error:
            print(f"[TTS ERROR] Guild {guild_id} | Text: {text} | Error: {error}")
            return False

        finally:
            if file_path:
                try:
                    if os.path.exists(file_path):
                        os.remove(file_path)
                except OSError as error:
                    print(
                        f"[TTS] Guild {guild_id}: "
                        f"Không thể xóa file TTS: {error}"
                    )

            if music_cog is not None and music_state is not None:
                try:
                    await music_cog.resume_after_tts(guild, music_state)
                except Exception as error:
                    print(f"[TTS RESUME ERROR] Guild {guild_id}: {error}")

    # =====================================================
    # !SPEAK
    # =====================================================

    @commands.command(
        name="speak",
        help=(
            "Bot đọc lại nội dung bạn nhập. "
            "Ví dụ: !speak Xin chào mọi người"
        ),
    )
    async def speak(self, ctx, *, text: str = None):
        if not text or not text.strip():
            return await ctx.send(
                "❌ Bạn cần nhập nội dung muốn bot nói.\n"
                "Ví dụ: `!speak Xin chào mọi người`"
            )

        if ctx.author.voice is None:
            return await ctx.send("❌ Bạn chưa vào Voice Channel.")

        user_voice_channel = ctx.author.voice.channel
        voice_client = ctx.guild.voice_client

        if voice_client is None:
            return await ctx.send(
                "❌ Bot hiện chưa ở Voice Channel.\n"
                "Dùng `!join` hoặc `!play` trước."
            )

        if voice_client.channel != user_voice_channel:
            return await ctx.send(
                "❌ Bạn phải ở cùng Voice Channel với bot."
            )

        success = await self.speak_text(ctx.guild, text.strip())
        if not success:
            await ctx.send("❌ Không thể phát giọng nói.")

    # =====================================================
    # !JOIN
    # =====================================================

    @commands.command(
        name="join",
        help="Bot vào Voice Channel của bạn.",
    )
    async def join(self, ctx):
        if ctx.author.voice is None:
            return await ctx.send("❌ Bạn chưa vào Voice Channel.")

        voice_channel = ctx.author.voice.channel
        voice_client = ctx.voice_client

        if voice_client is not None:
            if voice_client.channel == voice_channel:
                return await ctx.send(
                    f"ℹ️ Bot đã ở **{voice_channel.name}**."
                )

            await voice_client.move_to(voice_channel)
            return await ctx.send(
                f"🔄 Đã chuyển sang **{voice_channel.name}**."
            )

        # Kết nối sẵn bằng Wavelink Player nếu Lavalink đang sẵn sàng
        # để khi dùng !play hoặc !speak không phải thoát ra vào lại.
        music_cog = self.get_music_cog()
        if music_cog is not None and music_cog.has_connected_node():
            player: wavelink.Player = await voice_channel.connect(
                cls=wavelink.Player,
                self_deaf=True,
            )
            player.autoplay = wavelink.AutoPlayMode.disabled
        else:
            await voice_channel.connect()

        await ctx.send(f"🔊 Đã vào **{voice_channel.name}**.")

    # =====================================================
    # !LEAVE
    # =====================================================

    @commands.command(
        name="leave",
        help="Bot rời Voice Channel.",
    )
    async def leave(self, ctx):
        voice_client = ctx.voice_client

        if voice_client is None:
            return await ctx.send("ℹ️ Bot hiện không ở Voice Channel nào.")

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

        await ctx.send(f"👋 Đã rời **{channel_name}**.")


# =========================================================
# SETUP
# =========================================================

async def setup(bot):
    await bot.add_cog(Voice(bot))
