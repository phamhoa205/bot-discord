import asyncio
import re
import time
from collections import defaultdict
from urllib.parse import parse_qs, quote, urlparse

import aiohttp
import discord
from discord.ext import commands
import wavelink

from .music_buttons import MusicControlView


# =========================================================
# MUSIC COG (WAVELINK v3 / LAVALINK v4)
# =========================================================

class Music(commands.Cog):

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.guild_locks = defaultdict(asyncio.Lock)
        self.music_panels: dict[int, discord.Message] = {}
        self.tts_switching: set[int] = set()
        self.tts_playing: set[int] = set()
        self.tts_done_futures: dict[int, asyncio.Future] = {}

    # =====================================================
    # HELPERS
    # =====================================================

    def get_player(
        self,
        guild: discord.Guild | None,
    ) -> wavelink.Player | None:
        if guild is None:
            return None
        vc = guild.voice_client
        if isinstance(vc, wavelink.Player):
            return vc
        return None

    def is_looping(
        self,
        player: wavelink.Player | None,
    ) -> bool:
        if player is None:
            return False
        return player.queue.mode == wavelink.QueueMode.loop

    def toggle_loop(
        self,
        player: wavelink.Player,
    ) -> bool:
        if player.queue.mode == wavelink.QueueMode.loop:
            player.queue.mode = wavelink.QueueMode.normal
            return False
        player.queue.mode = wavelink.QueueMode.loop
        return True

    def format_duration(self, ms: int | float | None) -> str:
        if not ms or ms <= 0:
            return "00:00"
        total_seconds = int(ms // 1000)
        hours, remainder = divmod(total_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        if hours > 0:
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        return f"{minutes:02d}:{seconds:02d}"

    def parse_seek_time(self, time_str: str) -> int | None:
        """Chuyển đổi '90' hoặc '1:30' hoặc '1:02:30' thành milliseconds."""
        text = time_str.strip()
        if not text:
            return None

        if text.isdigit():
            return int(text) * 1000

        parts = text.split(":")
        if len(parts) not in (2, 3):
            return None

        if not all(part.isdigit() for part in parts):
            return None

        nums = [int(part) for part in parts]
        if len(nums) == 2:
            minutes, seconds = nums
            return (minutes * 60 + seconds) * 1000

        hours, minutes, seconds = nums
        return (hours * 3600 + minutes * 60 + seconds) * 1000

    def get_requester_text(self, track: wavelink.Playable | None) -> str:
        if track is None:
            return "Không rõ"
        extras = getattr(track, "extras", None)
        if extras is not None:
            mention = getattr(extras, "requester_mention", None)
            if mention:
                return mention
        return "Không rõ"

    def attach_requester(
        self,
        track: wavelink.Playable,
        author: discord.abc.User | None,
    ) -> None:
        if author is None:
            return
        try:
            track.extras = {
                "requester_id": author.id,
                "requester_mention": author.mention,
            }
        except Exception:
            pass

    def has_connected_node(self) -> bool:
        return any(
            node.status == wavelink.NodeStatus.CONNECTED
            for node in wavelink.Pool.nodes.values()
        )

    # =====================================================
    # VOICE CONNECTION (WAVELINK PLAYER)
    # =====================================================

    async def connect_player(
        self,
        ctx: commands.Context,
    ) -> wavelink.Player | None:
        if ctx.author.voice is None or ctx.author.voice.channel is None:
            await ctx.send("❌ Bạn chưa vào Voice Channel.")
            return None

        if not self.has_connected_node():
            await ctx.send(
                "❌ Máy chủ Lavalink hiện chưa sẵn sàng. "
                "Vui lòng thử lại sau vài giây."
            )
            return None

        target_channel = ctx.author.voice.channel
        vc = ctx.guild.voice_client

        # Nếu đang kết nối bằng discord.VoiceClient thường (từ !join/TTS),
        # ngắt kết nối cũ để chuyển sang wavelink.Player mượt mà.
        if vc is not None and not isinstance(vc, wavelink.Player):
            try:
                await vc.disconnect(force=True)
                await asyncio.sleep(0.2)
            except Exception as error:
                print(f"[VOICE SWITCH ERROR] {error}")
            vc = None

        if isinstance(vc, wavelink.Player):
            if vc.channel != target_channel:
                await vc.move_to(target_channel)
            vc.autoplay = wavelink.AutoPlayMode.disabled
            return vc

        try:
            player: wavelink.Player = await target_channel.connect(
                cls=wavelink.Player,
                self_deaf=True,
            )
            player.autoplay = wavelink.AutoPlayMode.disabled
            return player
        except Exception as error:
            print(f"[LAVALINK CONNECT ERROR] Guild {ctx.guild.id}: {error}")
            await ctx.send(
                "❌ Không thể kết nối vào Voice Channel qua Lavalink."
            )
            return None

    # =====================================================
    # YOUTUBE URL CLEANER & OEMBED FALLBACK
    # =====================================================

    def clean_youtube_url(self, query: str) -> tuple[str, bool]:
        """Làm sạch link YouTube (bỏ ?si=..., &feature=..., v.v.).

        Trả về (clean_query, is_youtube_video).
        """
        text = query.strip()
        if not text.startswith(("http://", "https://")):
            return text, False

        try:
            parsed = urlparse(text)
        except Exception:
            return text, False

        host = (parsed.netloc or "").lower()
        path = parsed.path or ""

        # youtu.be/<VIDEO_ID>?si=...
        if host in ("youtu.be", "www.youtu.be"):
            video_id = path.strip("/").split("/")[0]
            if re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
                return f"https://youtu.be/{video_id}", True
            return text, False

        # youtube.com / m.youtube.com / music.youtube.com
        if host == "youtube.com" or host.endswith(".youtube.com"):
            params = parse_qs(parsed.query)

            # /watch?v=<VIDEO_ID>&...
            if path == "/watch" and "v" in params and params["v"]:
                video_id = params["v"][0]
                if re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
                    return f"https://www.youtube.com/watch?v={video_id}", True

            # /shorts/<VIDEO_ID> hoặc /live/<VIDEO_ID> hoặc /embed/<VIDEO_ID>
            match = re.match(
                r"^/(?:shorts|live|embed)/([A-Za-z0-9_-]{11})(?:/|$)",
                path,
            )
            if match:
                video_id = match.group(1)
                return f"https://www.youtube.com/watch?v={video_id}", True

            # /playlist?list=<LIST_ID>&si=...
            if path == "/playlist" and "list" in params and params["list"]:
                list_id = params["list"][0]
                return f"https://www.youtube.com/playlist?list={list_id}", False

        return text, False

    async def fetch_youtube_title(self, clean_url: str) -> str | None:
        """Lấy tiêu đề video YouTube qua YouTube oEmbed API."""
        oembed_url = (
            "https://www.youtube.com/oembed"
            f"?url={quote(clean_url, safe='')}&format=json"
        )
        timeout = aiohttp.ClientTimeout(total=8)

        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(oembed_url) as response:
                    if response.status != 200:
                        print(
                            f"[OEMBED] HTTP {response.status} cho {clean_url}"
                        )
                        return None
                    data = await response.json()
                    title = (data.get("title") or "").strip()
                    return title or None
        except Exception as error:
            print(f"[OEMBED ERROR] {clean_url}: {error}")
            return None

    # =====================================================
    # SEARCH TRACKS
    # =====================================================

    async def search_tracks(
        self,
        query: str,
    ) -> list[wavelink.Playable]:
        query = query.strip()
        if not query:
            return []

        clean_query, is_youtube_video = self.clean_youtube_url(query)
        if clean_query != query:
            print(f"[WAVELINK] Cleaned URL: {clean_query}")

        start = time.perf_counter()
        results = None

        try:
            results = await wavelink.Playable.search(clean_query)
        except Exception as error:
            print(f"[WAVELINK SEARCH ERROR] Query='{clean_query}': {error}")

        elapsed = time.perf_counter() - start

        if results:
            if isinstance(results, wavelink.Playlist):
                tracks = list(results.tracks)
                print(
                    f"[WAVELINK] Playlist ({elapsed:.2f}s): "
                    f"{results.name} ({len(tracks)} bài)"
                )
                return tracks

            track = results[0]
            print(
                f"[WAVELINK] Resolve ({elapsed:.2f}s): "
                f"{track.title} [{track.source}]"
            )
            return [track]

        # -------------------------------------------------
        # FALLBACK: Nếu link YouTube trả về rỗng (node bị chặn YouTube),
        # lấy tiêu đề qua oEmbed rồi tìm trên SoundCloud.
        # -------------------------------------------------
        if is_youtube_video:
            print(
                f"[WAVELINK FALLBACK] Không tìm được YouTube ({elapsed:.2f}s), "
                f"thử lấy tiêu đề oEmbed cho: {clean_query}"
            )
            title = await self.fetch_youtube_title(clean_query)
            if title:
                print(
                    f"[WAVELINK FALLBACK] Tìm trên SoundCloud: {title}"
                )
                try:
                    sc_results = await wavelink.Playable.search(
                        title,
                        source=wavelink.TrackSource.SoundCloud,
                    )
                    if sc_results:
                        if isinstance(sc_results, wavelink.Playlist):
                            sc_track = sc_results.tracks[0]
                        else:
                            sc_track = sc_results[0]
                        total_elapsed = time.perf_counter() - start
                        print(
                            f"[WAVELINK FALLBACK] SoundCloud OK "
                            f"({total_elapsed:.2f}s): {sc_track.title}"
                        )
                        return [sc_track]
                except Exception as error:
                    print(
                        f"[WAVELINK FALLBACK ERROR] SoundCloud '{title}': {error}"
                    )

        print(f"[WAVELINK] Không tìm thấy ({elapsed:.2f}s): {clean_query}")
        return []

    # =====================================================
    # MUSIC PANEL
    # =====================================================

    async def send_music_panel(self, ctx: commands.Context):
        guild_id = ctx.guild.id
        old_panel = self.music_panels.pop(guild_id, None)

        if old_panel is not None:
            try:
                await old_panel.delete()
            except Exception:
                pass

        view = MusicControlView(self.bot, guild_id)
        embed = self.create_nowplaying_embed(guild_id)
        message = await ctx.send(embed=embed, view=view)
        self.music_panels[guild_id] = message
        return message

    async def refresh_music_panel(self, guild_id: int):
        message = self.music_panels.get(guild_id)
        if message is None:
            return

        embed = self.create_nowplaying_embed(guild_id)
        view = MusicControlView(self.bot, guild_id)

        try:
            await message.edit(embed=embed, view=view)
        except discord.NotFound:
            self.music_panels.pop(guild_id, None)
        except discord.HTTPException as error:
            print(f"[PANEL ERROR] Guild {guild_id}: {error}")

    def create_nowplaying_embed(self, guild_id: int) -> discord.Embed:
        guild = self.bot.get_guild(guild_id)
        player = self.get_player(guild)

        if player is None or player.current is None:
            queue_len = len(player.queue) if player else 0
            loop_text = "🟢 Bật" if self.is_looping(player) else "🔴 Tắt"

            embed = discord.Embed(
                title="🎵 Tôm Bot Music",
                description="⏹️ **Hiện tại không có bài nhạc nào đang phát.**",
                color=discord.Color.blue(),
            )
            embed.add_field(name="📋 Queue", value=f"{queue_len} bài", inline=True)
            embed.add_field(name="🔁 Loop", value=loop_text, inline=True)
            embed.set_footer(text="Tôm Bot • Lavalink v4 Music Control")
            return embed

        track = player.current
        if player.paused:
            status = "⏸️ Đang tạm dừng"
        elif player.playing:
            status = "▶️ Đang phát"
        else:
            status = "⏹️ Đã dừng"

        embed = discord.Embed(
            title="🎵 Tôm Bot Music",
            description=f"{status}\n\n**{track.title}**",
            color=discord.Color.blue(),
        )
        embed.add_field(
            name="📋 Queue",
            value=f"{len(player.queue)} bài",
            inline=True,
        )
        embed.add_field(
            name="👤 Requester",
            value=self.get_requester_text(track),
            inline=True,
        )
        embed.add_field(
            name="🔁 Loop",
            value="🟢 Đang bật" if self.is_looping(player) else "🔴 Đang tắt",
            inline=True,
        )

        if not player.queue.is_empty:
            next_track = player.queue[0]
            embed.add_field(
                name="⏭️ Tiếp theo",
                value=f"**{next_track.title}**",
                inline=False,
            )
        else:
            embed.add_field(
                name="⏭️ Tiếp theo",
                value="Không có bài tiếp theo.",
                inline=False,
            )

        embed.set_footer(text="Tôm Bot • Lavalink v4 Music Control")
        return embed

    # =====================================================
    # WAVELINK EVENTS
    # =====================================================

    @commands.Cog.listener()
    async def on_wavelink_track_start(
        self,
        payload: wavelink.TrackStartEventPayload,
    ):
        player = payload.player
        if player is None or player.guild is None:
            return

        guild_id = player.guild.id
        if guild_id in self.tts_playing:
            return

        print(
            f"[MUSIC] Guild {guild_id}: "
            f"Đang phát: {payload.track.title} "
            f"(Queue còn {len(player.queue)} bài)"
        )
        await self.refresh_music_panel(guild_id)

    @commands.Cog.listener()
    async def on_wavelink_track_end(
        self,
        payload: wavelink.TrackEndEventPayload,
    ):
        player = payload.player
        if player is None or player.guild is None:
            return

        guild_id = player.guild.id

        # Bỏ qua khi đang tạm chuyển sang discord.VoiceClient để đọc TTS
        if guild_id in self.tts_switching:
            return

        # Nếu đang phát TTS trực tiếp trên Wavelink:
        # bỏ qua event 'replaced' của bài nhạc trước đó,
        # còn khi track TTS kết thúc thì đánh thức Future ngay lập tức.
        if guild_id in self.tts_playing:
            if payload.reason != "replaced":
                future = self.tts_done_futures.get(guild_id)
                if future is not None and not future.done():
                    future.set_result(payload.reason)
            return

        # Bỏ qua khi bài bị thay thế bằng play(..., replace=True) hoặc stop()
        if payload.reason in ("replaced", "stopped"):
            return

        print(
            f"[MUSIC] Guild {guild_id}: "
            f"Kết thúc ({payload.reason}): {payload.track.title}"
        )

        # Loop 1 bài
        if (
            self.is_looping(player)
            and payload.reason == "finished"
        ):
            print(f"[LOOP] Guild {guild_id}: Lặp lại: {payload.track.title}")
            try:
                await player.play(payload.track)
            except Exception as error:
                print(f"[LOOP ERROR] Guild {guild_id}: {error}")
            return

        # Tự động phát bài tiếp theo trong queue
        if not player.queue.is_empty:
            try:
                next_track = await player.queue.get_wait()
                await player.play(next_track)
            except Exception as error:
                print(f"[PLAY NEXT ERROR] Guild {guild_id}: {error}")
                await self.refresh_music_panel(guild_id)
            return

        print(f"[MUSIC] Guild {guild_id}: Queue đã hết.")
        await self.refresh_music_panel(guild_id)

    @commands.Cog.listener()
    async def on_wavelink_inactive_player(
        self,
        player: wavelink.Player,
    ):
        if player.guild is None:
            return
        guild_id = player.guild.id
        if guild_id in self.tts_switching:
            return

        print(f"[MUSIC] Guild {guild_id}: Player không hoạt động, tự rời Voice.")
        try:
            await player.disconnect()
        except Exception:
            pass
        await self.refresh_music_panel(guild_id)

    # =====================================================
    # TTS COORDINATION (SMOOTH SWITCH WAVELINK <-> VOICECLIENT)
    # =====================================================

    async def prepare_for_tts(self, guild: discord.Guild):
        """Tạm lưu trạng thái Wavelink Player và chuyển sang VoiceClient để đọc TTS."""
        player = self.get_player(guild)
        if player is None or player.channel is None:
            return None

        guild_id = guild.id
        self.tts_switching.add(guild_id)

        state = {
            "channel": player.channel,
            "current": player.current,
            "position": int(player.position or 0),
            "paused": player.paused,
            "queue": list(player.queue),
            "queue_mode": player.queue.mode,
            "volume": player.volume,
        }

        print(
            f"[TTS] Guild {guild_id}: Tạm ngắt Wavelink "
            f"(vị trí {state['position'] / 1000:.2f}s) để đọc TTS"
        )

        try:
            await player.disconnect()
            await asyncio.sleep(0.25)
            await state["channel"].connect()
        except Exception as error:
            print(f"[TTS PREPARE ERROR] Guild {guild_id}: {error}")
            self.tts_switching.discard(guild_id)
            return None

        return state

    async def resume_after_tts(self, guild: discord.Guild, state: dict):
        """Ngắt VoiceClient tạm và kết nối lại Wavelink Player để phát tiếp."""
        if not state:
            return

        guild_id = guild.id

        try:
            vc = guild.voice_client
            if vc is not None and not isinstance(vc, wavelink.Player):
                try:
                    await vc.disconnect(force=True)
                    await asyncio.sleep(0.25)
                except Exception as error:
                    print(f"[TTS DISCONNECT ERROR] Guild {guild_id}: {error}")

            channel = state["channel"]
            player: wavelink.Player = await channel.connect(
                cls=wavelink.Player,
                self_deaf=True,
            )
            player.autoplay = wavelink.AutoPlayMode.disabled
            player.queue.mode = state["queue_mode"]

            if state.get("volume") is not None:
                await player.set_volume(state["volume"])

            for track in state.get("queue", []):
                await player.queue.put_wait(track)

            current = state.get("current")
            if current is not None:
                await player.play(
                    current,
                    start=state["position"],
                    paused=state["paused"],
                )
                print(
                    f"[TTS] Guild {guild_id}: Đã phát lại "
                    f"{current.title} từ {state['position'] / 1000:.2f}s"
                )

            await self.refresh_music_panel(guild_id)
        except Exception as error:
            print(f"[TTS RESUME ERROR] Guild {guild_id}: {error}")
        finally:
            self.tts_switching.discard(guild_id)

    # =====================================================
    # MULTI !PLAY SUPPORT (CALLED FROM bot.py)
    # =====================================================

    async def play_multiple(
        self,
        ctx: commands.Context,
        play_requests: list[str],
    ):
        player = await self.connect_player(ctx)
        if player is None:
            return

        status_msg = await ctx.send(
            f"🔎 Đang tìm **{len(play_requests)}** bài hát qua Lavalink..."
        )

        added_tracks: list[wavelink.Playable] = []

        for query in play_requests:
            tracks = await self.search_tracks(query)
            for track in tracks:
                self.attach_requester(track, ctx.author)
                added_tracks.append(track)

        if not added_tracks:
            await status_msg.edit(
                content="❌ Không tìm thấy bài hát nào hợp lệ."
            )
            return

        async with self.guild_locks[ctx.guild.id]:
            started_now = False
            for track in added_tracks:
                if not player.playing and not player.paused and not started_now:
                    await player.play(track)
                    started_now = True
                else:
                    await player.queue.put_wait(track)

        await status_msg.edit(
            content=f"✅ Đã thêm **{len(added_tracks)}** bài vào hàng đợi."
        )
        await self.send_music_panel(ctx)

    # =====================================================
    # !PLAY
    # =====================================================

    @commands.command(
        name="play",
        help="Phát nhạc từ YouTube/Spotify/SoundCloud (link hoặc tên bài).",
    )
    async def play(
        self,
        ctx: commands.Context,
        *,
        search: str = None,
    ):
        if not search or not search.strip():
            return await ctx.send(
                "❌ Bạn cần nhập tên bài hát hoặc link.\n"
                "Ví dụ: `!play Lệ Lưu Ly`"
            )

        player = await self.connect_player(ctx)
        if player is None:
            return

        start = time.perf_counter()
        tracks = await self.search_tracks(search.strip())
        elapsed = time.perf_counter() - start

        if not tracks:
            return await ctx.send(
                f"❌ Không tìm thấy bài hát cho: `{search.strip()}`"
            )

        for track in tracks:
            self.attach_requester(track, ctx.author)

        guild_id = ctx.guild.id

        async with self.guild_locks[guild_id]:
            was_idle = not player.playing and not player.paused

            if was_idle:
                first_track = tracks[0]
                for extra_track in tracks[1:]:
                    await player.queue.put_wait(extra_track)
                await player.play(first_track)
            else:
                for track in tracks:
                    await player.queue.put_wait(track)

        if len(tracks) == 1:
            track = tracks[0]
            title_header = "🎵 Đang phát" if was_idle else "➕ Đã thêm vào hàng đợi"
            embed = discord.Embed(
                title=title_header,
                description=f"**{track.title}**",
                color=discord.Color.blue(),
            )
            embed.add_field(
                name="⏱️ Thời lượng",
                value=self.format_duration(track.length),
                inline=True,
            )
            embed.add_field(
                name="⚡ Tốc độ tìm",
                value=f"{elapsed:.2f}s",
                inline=True,
            )
            embed.add_field(
                name="👤 Yêu cầu bởi",
                value=ctx.author.mention,
                inline=True,
            )
            embed.set_footer(text="Tôm Bot • Lavalink v4")
            await ctx.send(embed=embed)
        else:
            await ctx.send(
                f"📑 Đã thêm **{len(tracks)} bài** từ playlist vào hàng đợi "
                f"(`{elapsed:.2f}s`)."
            )

        if was_idle or guild_id not in self.music_panels:
            await self.send_music_panel(ctx)
        else:
            await self.refresh_music_panel(guild_id)

    # =====================================================
    # !PAUSE
    # =====================================================

    @commands.command(
        name="pause",
        help="Tạm dừng bài nhạc đang phát.",
    )
    async def pause(self, ctx: commands.Context):
        player = self.get_player(ctx.guild)
        if player is None or not player.playing:
            return await ctx.send("❌ Hiện không có bài nhạc nào đang phát.")

        if player.paused:
            return await ctx.send("⏸️ Bài nhạc đã đang tạm dừng rồi.")

        await player.pause(True)
        await ctx.send("⏸️ Đã tạm dừng bài nhạc.")
        await self.refresh_music_panel(ctx.guild.id)

    # =====================================================
    # !RESUME
    # =====================================================

    @commands.command(
        name="resume",
        help="Tiếp tục phát bài nhạc đang tạm dừng.",
    )
    async def resume(self, ctx: commands.Context):
        player = self.get_player(ctx.guild)
        if player is None or not player.paused:
            return await ctx.send("❌ Hiện không có bài nhạc nào đang tạm dừng.")

        await player.pause(False)
        await ctx.send("▶️ Đã tiếp tục phát nhạc.")
        await self.refresh_music_panel(ctx.guild.id)

    # =====================================================
    # !SKIP
    # =====================================================

    @commands.command(
        name="skip",
        help="Chuyển sang bài nhạc tiếp theo trong hàng đợi.",
    )
    async def skip(self, ctx: commands.Context):
        player = self.get_player(ctx.guild)
        if player is None or (not player.playing and not player.paused):
            return await ctx.send("❌ Hiện không có bài nhạc nào đang phát.")

        if not player.queue.is_empty:
            next_track = await player.queue.get_wait()
            await player.play(next_track, replace=True)
            await ctx.send(f"⏭️ Đã chuyển sang: **{next_track.title}**")
        else:
            await player.skip(force=True)
            await ctx.send("⏭️ Đã bỏ qua bài hiện tại. Hàng đợi đã hết.")

        await self.refresh_music_panel(ctx.guild.id)

    # =====================================================
    # !QUEUE
    # =====================================================

    @commands.command(
        name="queue",
        aliases=["q"],
        help="Xem danh sách hàng đợi hiện tại.",
    )
    async def queue_command(self, ctx: commands.Context):
        player = self.get_player(ctx.guild)

        if player is None or (player.current is None and player.queue.is_empty):
            return await ctx.send("📋 Hàng đợi hiện đang trống.")

        embed = discord.Embed(
            title="🎵 Music Queue",
            color=discord.Color.blue(),
        )

        if player.current is not None:
            embed.add_field(
                name="▶️ Đang phát",
                value=(
                    f"**{player.current.title}** "
                    f"(`{self.format_duration(player.position)} / "
                    f"{self.format_duration(player.current.length)}`)"
                ),
                inline=False,
            )

        embed.add_field(
            name="Loop",
            value="🔁 Đang bật" if self.is_looping(player) else "➡️ Đang tắt",
            inline=True,
        )

        if not player.queue.is_empty:
            lines = [
                f"`{idx}.` {track.title} (`{self.format_duration(track.length)}`)"
                for idx, track in enumerate(player.queue, start=1)
            ]
            queue_text = "\n".join(lines)
            if len(queue_text) > 1024:
                queue_text = queue_text[:1000] + "\n..."

            embed.add_field(
                name=f"📋 Hàng đợi ({len(player.queue)} bài)",
                value=queue_text,
                inline=False,
            )
        else:
            embed.add_field(
                name="📋 Hàng đợi",
                value="Không còn bài nào.",
                inline=False,
            )

        embed.set_footer(text="Tôm Bot • Lavalink v4 Queue")
        await ctx.send(embed=embed)

    # =====================================================
    # !NOWPLAYING
    # =====================================================

    @commands.command(
        name="nowplaying",
        aliases=["np"],
        help="Xem thông tin bài nhạc đang phát.",
    )
    async def nowplaying(self, ctx: commands.Context):
        player = self.get_player(ctx.guild)
        if player is None or player.current is None:
            return await ctx.send("⏹️ Hiện không có bài nhạc nào đang phát.")

        track = player.current
        embed = discord.Embed(
            title="🎵 Đang phát",
            description=f"**{track.title}**",
            color=discord.Color.blue(),
        )
        embed.add_field(
            name="⏱️ Tiến độ",
            value=(
                f"`{self.format_duration(player.position)} / "
                f"{self.format_duration(track.length)}`"
            ),
            inline=True,
        )
        embed.add_field(
            name="👤 Requester",
            value=self.get_requester_text(track),
            inline=True,
        )
        embed.add_field(
            name="🔁 Loop",
            value="🟢 Đang bật" if self.is_looping(player) else "🔴 Đang tắt",
            inline=True,
        )
        if track.artwork:
            embed.set_thumbnail(url=track.artwork)

        embed.set_footer(text="Tôm Bot • Lavalink v4")
        await ctx.send(embed=embed)

    # =====================================================
    # !LOOP
    # =====================================================

    @commands.command(
        name="loop",
        help="Bật hoặc tắt chế độ lặp lại bài hiện tại.",
    )
    async def loop(self, ctx: commands.Context):
        player = self.get_player(ctx.guild)
        if player is None or player.current is None:
            return await ctx.send("❌ Hiện không có bài nhạc nào đang phát.")

        enabled = self.toggle_loop(player)
        if enabled:
            await ctx.send("🔁 Đã **BẬT** chế độ lặp lại bài hiện tại.")
        else:
            await ctx.send("➡️ Đã **TẮT** chế độ lặp lại.")

        await self.refresh_music_panel(ctx.guild.id)

    # =====================================================
    # !SEEK
    # =====================================================

    @commands.command(
        name="seek",
        help="Tua bài nhạc đến vị trí mong muốn. Ví dụ: !seek 1:30 hoặc !seek 90",
    )
    async def seek(
        self,
        ctx: commands.Context,
        position: str = None,
    ):
        if not position:
            return await ctx.send(
                "❌ Vui lòng nhập thời gian cần tua. Ví dụ: `!seek 1:30` hoặc `!seek 90`"
            )

        player = self.get_player(ctx.guild)
        if player is None or player.current is None:
            return await ctx.send("❌ Hiện không có bài nhạc nào đang phát.")

        if not player.current.is_seekable:
            return await ctx.send("❌ Bài này không hỗ trợ tua.")

        target_ms = self.parse_seek_time(position)
        if target_ms is None:
            return await ctx.send(
                "❌ Định dạng thời gian không hợp lệ. Dùng giây (`90`) hoặc `mm:ss` (`1:30`)."
            )

        if target_ms > player.current.length:
            return await ctx.send(
                f"❌ Thời gian tua vượt quá độ dài bài hát "
                f"(`{self.format_duration(player.current.length)}`)."
            )

        await player.seek(target_ms)
        await ctx.send(f"⏩ Đã tua tới `{self.format_duration(target_ms)}`.")

    # =====================================================
    # !STOP
    # =====================================================

    @commands.command(
        name="stop",
        help="Dừng phát nhạc và xóa toàn bộ hàng đợi.",
    )
    async def stop(self, ctx: commands.Context):
        player = self.get_player(ctx.guild)
        if player is None:
            return await ctx.send("ℹ️ Bot hiện không phát nhạc.")

        async with self.guild_locks[ctx.guild.id]:
            player.queue.clear()
            player.queue.mode = wavelink.QueueMode.normal
            if player.playing or player.paused:
                await player.stop()

        await ctx.send("⏹️ Đã dừng nhạc và xóa toàn bộ hàng đợi.")
        await self.refresh_music_panel(ctx.guild.id)


# =========================================================
# SETUP
# =========================================================

async def setup(bot: commands.Bot):
    await bot.add_cog(Music(bot))
