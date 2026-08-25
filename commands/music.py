import asyncio
import time

from collections import defaultdict, deque
from urllib.parse import parse_qsl, urlparse

import discord
from discord.ext import commands
import yt_dlp

from .music_buttons import MusicControlView


# =========================================================
# YT-DLP CONFIG
# =========================================================

YTDL_OPTIONS = {
    "format": "bestaudio[ext=webm]/bestaudio/best",
    "skip_download": True,
    "quiet": True,
    "no_warnings": True,
    "default_search": "ytsearch",
    "noplaylist": True,
    "socket_timeout": 4,
    "retries": 0,
    "fragment_retries": 0,
    "source_address": "0.0.0.0",
    "writethumbnail": False,
    "writesubtitles": False,
    "writeautomaticsub": False,
    "writedescription": False,
    "writeinfojson": False,
}


# =========================================================
# YT-DLP FLAT CONFIG
# =========================================================

YTDL_FLAT_OPTIONS = {
    "quiet": True,
    "no_warnings": True,
    "default_search": "ytsearch",
    "skip_download": True,
    "extract_flat": True,
    "playlistend": None,
    "socket_timeout": 5,
    "retries": 1,
    "source_address": "0.0.0.0",
    "noplaylist": False,
}


# =========================================================
# FFMPEG CONFIG
# =========================================================

FFMPEG_OPTIONS = {
    "before_options": (
        "-reconnect 1 "
        "-reconnect_streamed 1 "
        "-reconnect_delay_max 5"
    ),
    "options": "-vn",
}


# =========================================================
# CACHE CONFIG
# =========================================================

CACHE_TTL = 300


# =========================================================
# MUSIC COG
# =========================================================

class Music(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

        # -------------------------------------------------
        # MUSIC DATA
        # -------------------------------------------------

        self.queues = defaultdict(deque)

        self.current_songs = {}

        self.loop_modes = defaultdict(
            lambda: False
        )

        # -------------------------------------------------
        # MANUAL ACTIONS
        # -------------------------------------------------

        self.manual_actions = defaultdict(set)

        # -------------------------------------------------
        # LOCK
        # -------------------------------------------------

        self.guild_locks = defaultdict(
            asyncio.Lock
        )

        # -------------------------------------------------
        # YT-DLP
        # -------------------------------------------------

        self.ytdl_semaphore = asyncio.Semaphore(8)

        # -------------------------------------------------
        # CACHE
        # -------------------------------------------------

        self.song_cache = {}

        # -------------------------------------------------
        # MUSIC PANEL
        #
        # guild_id -> Message
        # -------------------------------------------------

        self.music_panels = {}

    # =====================================================
    # QUEUE
    # =====================================================

    def get_queue(self, guild_id):

        return self.queues[guild_id]

    # =====================================================
    # MUSIC PANEL
    # =====================================================

    async def send_music_panel(self, ctx):

        guild_id = ctx.guild.id

        # -------------------------------------------------
        # Xóa panel cũ
        # -------------------------------------------------

        old_panel = self.music_panels.get(
            guild_id
        )

        if old_panel:

            try:
                await old_panel.delete()

            except Exception:
                pass

            self.music_panels.pop(
                guild_id,
                None
            )

        # -------------------------------------------------
        # Tạo View
        # -------------------------------------------------

        view = MusicControlView(
            self.bot,
            guild_id
        )

        # -------------------------------------------------
        # Embed
        # -------------------------------------------------

        embed = self.create_nowplaying_embed(
            guild_id
        )

        # -------------------------------------------------
        # Send panel
        # -------------------------------------------------

        message = await ctx.send(
            embed=embed,
            view=view
        )

        self.music_panels[guild_id] = message

        return message

    async def refresh_music_panel(
        self,
        guild_id
    ):

        message = self.music_panels.get(
            guild_id
        )

        if message is None:
            return

        embed = self.create_nowplaying_embed(
            guild_id
        )

        try:

            # -------------------------------------------------
            # Quan trọng:
            # Tạo View mới để button Pause/Resume
            # cập nhật đúng trạng thái.
            # -------------------------------------------------

            view = MusicControlView(
                self.bot,
                guild_id
            )

            await message.edit(
                embed=embed,
                view=view
            )

        except discord.NotFound:

            self.music_panels.pop(
                guild_id,
                None
            )

        except discord.HTTPException as error:

            print(
                f"[PANEL ERROR] "
                f"Guild {guild_id}: {error}"
            )

    def create_nowplaying_embed(
        self,
        guild_id
    ):

        current_song = self.current_songs.get(
            guild_id
        )

        queue = self.get_queue(
            guild_id
        )

        # -------------------------------------------------
        # Không có bài
        # -------------------------------------------------

        if current_song is None:

            embed = discord.Embed(
                title="🎵 Tôm Bot Music",
                description=(
                    "⏹️ **Hiện tại không có bài "
                    "nhạc nào đang phát.**"
                ),
                color=discord.Color.blue()
            )

            embed.add_field(
                name="📋 Queue",
                value=f"{len(queue)} bài",
                inline=True
            )

            embed.add_field(
                name="🔁 Loop",
                value=(
                    "🟢 Bật"
                    if self.loop_modes[guild_id]
                    else "🔴 Tắt"
                ),
                inline=True
            )

            embed.set_footer(
                text="Tôm Bot • Music Control Panel"
            )

            return embed

        # -------------------------------------------------
        # Voice Status
        # -------------------------------------------------

        guild = self.bot.get_guild(
            guild_id
        )

        voice_client = (
            guild.voice_client
            if guild
            else None
        )

        if voice_client:

            if voice_client.is_paused():

                status = "⏸️ Đang tạm dừng"

            elif voice_client.is_playing():

                status = "▶️ Đang phát"

            else:

                status = "⏹️ Đã dừng"

        else:

            status = "⏹️ Đã dừng"

        # -------------------------------------------------
        # Embed
        # -------------------------------------------------

        embed = discord.Embed(
            title="🎵 Tôm Bot Music",
            description=(
                f"{status}\n\n"
                f"**{current_song.get('title', 'Unknown')}**"
            ),
            color=discord.Color.blue()
        )

        # -------------------------------------------------
        # Queue
        # -------------------------------------------------

        embed.add_field(
            name="📋 Queue",
            value=f"{len(queue)} bài",
            inline=True
        )

        # -------------------------------------------------
        # Requester
        # -------------------------------------------------

        requester = current_song.get(
            "requester"
        )

        if requester:

            requester_text = requester.mention

        else:

            requester_text = "Không rõ"

        embed.add_field(
            name="👤 Requester",
            value=requester_text,
            inline=True
        )

        # -------------------------------------------------
        # Loop
        # -------------------------------------------------

        embed.add_field(
            name="🔁 Loop",
            value=(
                "🟢 Đang bật"
                if self.loop_modes[guild_id]
                else "🔴 Đang tắt"
            ),
            inline=True
        )

        # -------------------------------------------------
        # Next Song
        # -------------------------------------------------

        if queue:

            next_song = queue[0]

            embed.add_field(
                name="⏭️ Tiếp theo",
                value=(
                    f"**{next_song.get('title', 'Unknown')}**"
                ),
                inline=False
            )

        else:

            embed.add_field(
                name="⏭️ Tiếp theo",
                value="Không có bài tiếp theo.",
                inline=False
            )

        embed.set_footer(
            text="Tôm Bot • Music Control Panel"
        )

        return embed

    # =====================================================
    # CACHE
    # =====================================================

    def get_cache_key(
        self,
        search
    ):

        if (
            isinstance(search, str)
            and search.startswith("http")
        ):

            try:

                parsed = urlparse(
                    search
                )

                # -------------------------------------------------
                # youtu.be
                # -------------------------------------------------

                if "youtu.be" in parsed.netloc:

                    video_id = parsed.path.strip(
                        "/"
                    )

                    if video_id:

                        return (
                            f"youtube:{video_id}"
                        )

                # -------------------------------------------------
                # youtube.com
                # -------------------------------------------------

                if "youtube.com" in parsed.netloc:

                    query = dict(
                        parse_qsl(
                            parsed.query,
                            keep_blank_values=True
                        )
                    )

                    video_id = query.get(
                        "v"
                    )

                    if video_id:

                        return (
                            f"youtube:{video_id}"
                        )

            except Exception:
                pass

        return str(
            search
        ).strip().lower()

    def get_cached_song(
        self,
        search
    ):

        cache_key = self.get_cache_key(
            search
        )

        cached = self.song_cache.get(
            cache_key
        )

        if cached is None:
            return None

        if (
            time.time()
            - cached["time"]
            > CACHE_TTL
        ):

            self.song_cache.pop(
                cache_key,
                None
            )

            return None

        print(
            f"[CACHE] Hit: {search}"
        )

        return [
            song.copy()
            for song in cached["songs"]
        ]

    def save_cache(
        self,
        search,
        songs
    ):

        cache_key = self.get_cache_key(
            search
        )

        self.song_cache[cache_key] = {

            "time": time.time(),

            "songs": [
                song.copy()
                for song in songs
            ]
        }

    # =====================================================
    # RUN YT-DLP
    # =====================================================

    async def run_ytdlp(
        self,
        search,
        options
    ):

        loop = asyncio.get_running_loop()

        async with self.ytdl_semaphore:

            def extract():

                with yt_dlp.YoutubeDL(
                    options
                ) as ytdl:

                    return ytdl.extract_info(
                        search,
                        download=False
                    )

            try:

                data = await loop.run_in_executor(
                    None,
                    extract
                )

                return data

            except Exception as error:

                print(
                    "================================================"
                )

                print(
                    "[YT-DLP ERROR]"
                )

                print(
                    f"Search: {search}"
                )

                print(
                    f"Error: {error}"
                )

                print(
                    "================================================"
                )

                return None

    # =====================================================
    # RESOLVE SONG
    # =====================================================

    async def resolve_song(
        self,
        search
    ):

        cached = self.get_cached_song(
            search
        )

        if cached is not None:

            return cached

        start = time.perf_counter()

        data = await self.run_ytdlp(
            search,
            YTDL_OPTIONS
        )

        elapsed = (
            time.perf_counter()
            - start
        )

        print(
            f"[YT-DLP] Resolve: "
            f"{elapsed:.2f}s -> {search}"
        )

        if not data:
            return []

        # -------------------------------------------------
        # Entries
        # -------------------------------------------------

        if "entries" in data:

            entries = data.get(
                "entries"
            )

            if not entries:
                return []

            entry = next(
                (
                    item
                    for item in entries
                    if item
                ),
                None
            )

        else:

            entry = data

        if not entry:
            return []

        # -------------------------------------------------
        # Audio URL
        # -------------------------------------------------

        audio_url = entry.get(
            "url"
        )

        # -------------------------------------------------
        # Resolve lần 2
        # -------------------------------------------------

        if not audio_url:

            webpage_url = (
                entry.get("webpage_url")
                or entry.get("url")
            )

            if not webpage_url:
                return []

            data2 = await self.run_ytdlp(
                webpage_url,
                YTDL_OPTIONS
            )

            if not data2:
                return []

            if "entries" in data2:

                entries2 = data2.get(
                    "entries"
                )

                if not entries2:
                    return []

                entry = next(
                    (
                        item
                        for item in entries2
                        if item
                    ),
                    None
                )

            else:

                entry = data2

            if not entry:
                return []

            audio_url = entry.get(
                "url"
            )

        if not audio_url:
            return []

        # -------------------------------------------------
        # Song
        # -------------------------------------------------

        song = {

            "title": entry.get(
                "title",
                "Unknown"
            ),

            "url": audio_url,

            "webpage_url": entry.get(
                "webpage_url"
            ),

            "requester": None,
        }

        songs = [
            song
        ]

        self.save_cache(
            search,
            songs
        )

        return songs

    # =====================================================
    # FLAT ENTRIES
    # =====================================================

    async def get_flat_entries(
        self,
        search,
        options=None
    ):

        start = time.perf_counter()

        if options is None:

            options = YTDL_FLAT_OPTIONS

        data = await self.run_ytdlp(
            search,
            options
        )

        elapsed = (
            time.perf_counter()
            - start
        )

        print(
            f"[YT-DLP FLAT] "
            f"{elapsed:.2f}s -> {search}"
        )

        if not data:
            return []

        if "entries" in data:

            entries = data.get(
                "entries"
            )

            if not entries:
                return []

        else:

            entries = [
                data
            ]

        songs = []

        for entry in entries:

            if not entry:
                continue

            webpage_url = entry.get(
                "webpage_url"
            )

            if not webpage_url:

                entry_url = entry.get(
                    "url"
                )

                if (
                    entry_url
                    and isinstance(
                        entry_url,
                        str
                    )
                    and entry_url.startswith(
                        "http"
                    )
                ):

                    webpage_url = entry_url

            if not webpage_url:
                continue

            songs.append({

                "title": entry.get(
                    "title",
                    "Unknown"
                ),

                "webpage_url": webpage_url,

                "url": None,

                "requester": None,
            })

        return songs

    async def get_song_info(
        self,
        search
    ):

        return await self.resolve_song(
            search
        )

    # =====================================================
    # CONNECT VOICE
    # =====================================================

    async def connect_voice(
        self,
        ctx
    ):

        if ctx.author.voice is None:
            return None

        voice_channel = (
            ctx.author.voice.channel
        )

        voice_client = (
            ctx.guild.voice_client
        )

        if voice_client is None:

            start = time.perf_counter()

            voice_client = (
                await voice_channel.connect()
            )

            elapsed = (
                time.perf_counter()
                - start
            )

            print(
                f"[VOICE] Connect: "
                f"{elapsed:.2f}s"
            )

        elif (
            voice_client.channel
            != voice_channel
        ):

            start = time.perf_counter()

            await voice_client.move_to(
                voice_channel
            )

            elapsed = (
                time.perf_counter()
                - start
            )

            print(
                f"[VOICE] Move: "
                f"{elapsed:.2f}s"
            )

        return voice_client

    # =====================================================
    # PLAY SONG
    # =====================================================

    def play_song(
        self,
        ctx,
        song
    ):

        guild_id = ctx.guild.id

        voice_client = (
            ctx.guild.voice_client
        )

        if voice_client is None:

            print(
                f"[MUSIC] Guild {guild_id}: "
                f"Voice Client không tồn tại."
            )

            return False

        self.current_songs[
            guild_id
        ] = song

        try:

            audio_source = (
                discord.FFmpegPCMAudio(
                    song["url"],
                    **FFMPEG_OPTIONS
                )
            )

        except Exception as error:

            print(
                f"[FFMPEG ERROR] "
                f"Guild {guild_id}: {error}"
            )

            self.current_songs.pop(
                guild_id,
                None
            )

            asyncio.run_coroutine_threadsafe(
                self.play_next(ctx),
                self.bot.loop
            )

            return False

        # =================================================
        # CALLBACK
        # =================================================

        def after_playing(error):

            if error:

                print(
                    f"[PLAYER ERROR] "
                    f"Guild {guild_id}: {error}"
                )

            # -------------------------------------------------
            # SEEK
            # -------------------------------------------------

            if (
                "seek"
                in self.manual_actions[guild_id]
            ):

                self.manual_actions[
                    guild_id
                ].discard("seek")

                print(
                    f"[MUSIC] Guild {guild_id}: "
                    f"Callback bỏ qua sau SEEK."
                )

                return

            # -------------------------------------------------
            # STOP
            # -------------------------------------------------

            if (
                "stop"
                in self.manual_actions[guild_id]
            ):

                self.manual_actions[
                    guild_id
                ].discard("stop")

                print(
                    f"[MUSIC] Guild {guild_id}: "
                    f"Callback bỏ qua sau STOP."
                )

                return

            # -------------------------------------------------
            # SKIP
            # -------------------------------------------------

            if (
                "skip"
                in self.manual_actions[guild_id]
            ):

                self.manual_actions[
                    guild_id
                ].discard("skip")

                print(
                    f"[MUSIC] Guild {guild_id}: "
                    f"Callback bỏ qua LOOP sau SKIP."
                )

                asyncio.run_coroutine_threadsafe(
                    self.play_next(ctx),
                    self.bot.loop
                )

                return

            # -------------------------------------------------
            # KẾT THÚC BÀI
            # -------------------------------------------------

            print(
                f"[MUSIC] Guild {guild_id}: "
                f"Kết thúc: {song['title']}"
            )

            # -------------------------------------------------
            # LOOP
            # -------------------------------------------------

            if self.loop_modes[guild_id]:

                print(
                    f"[LOOP] Guild {guild_id}: "
                    f"Lặp lại: {song['title']}"
                )

                asyncio.run_coroutine_threadsafe(
                    self.play_loop_song(
                        ctx,
                        song
                    ),
                    self.bot.loop
                )

                return

            # -------------------------------------------------
            # NEXT
            # -------------------------------------------------

            asyncio.run_coroutine_threadsafe(
                self.play_next(ctx),
                self.bot.loop
            )

        # =================================================
        # PLAY
        # =================================================

        try:

            voice_client.play(
                audio_source,
                after=after_playing
            )

        except Exception as error:

            print(
                f"[VOICE PLAY ERROR] "
                f"Guild {guild_id}: {error}"
            )

            self.current_songs.pop(
                guild_id,
                None
            )

            asyncio.run_coroutine_threadsafe(
                self.play_next(ctx),
                self.bot.loop
            )

            return False

        queue = self.get_queue(
            guild_id
        )

        print(
            f"[MUSIC] Guild {guild_id}: "
            f"Đang phát: {song['title']}"
        )

        print(
            f"[MUSIC] Guild {guild_id}: "
            f"Queue còn {len(queue)} bài"
        )

        asyncio.create_task(
            self.refresh_music_panel(
                guild_id
            )
        )

        return True

    # =====================================================
    # LOOP PLAY
    # =====================================================

    async def play_loop_song(
        self,
        ctx,
        song
    ):

        await asyncio.sleep(
            0.1
        )

        voice_client = (
            ctx.guild.voice_client
        )

        if voice_client is None:
            return

        if (
            voice_client.is_playing()
            or voice_client.is_paused()
        ):

            return

        self.play_song(
            ctx,
            song
        )

    # =====================================================
    # PLAY NEXT
    # =====================================================

    async def play_next(
        self,
        ctx
    ):

        guild_id = ctx.guild.id

        queue = self.get_queue(
            guild_id
        )

        await asyncio.sleep(
            0.1
        )

        voice_client = (
            ctx.guild.voice_client
        )

        if voice_client is None:

            self.current_songs.pop(
                guild_id,
                None
            )

            await self.refresh_music_panel(
                guild_id
            )

            return

        if voice_client.is_playing():
            return

        if voice_client.is_paused():
            return

        if not queue:

            self.current_songs.pop(
                guild_id,
                None
            )

            print(
                f"[MUSIC] Guild {guild_id}: "
                f"Queue đã hết."
            )

            await self.refresh_music_panel(
                guild_id
            )

            return

        # -------------------------------------------------
        # Next song
        # -------------------------------------------------

        next_song = queue.popleft()

        print(
            "================================================"
        )

        print(
            f"[QUEUE] Guild {guild_id}"
        )

        print(
            f"[QUEUE] Next: "
            f"{next_song['title']}"
        )

        print(
            f"[QUEUE] Còn lại: "
            f"{len(queue)} bài"
        )

        print(
            "================================================"
        )

        # -------------------------------------------------
        # Lazy Load
        # -------------------------------------------------

        if not next_song.get("url"):

            webpage_url = (
                next_song.get(
                    "webpage_url"
                )
            )

            if not webpage_url:

                return await self.play_next(
                    ctx
                )

            songs = await self.resolve_song(
                webpage_url
            )

            if not songs:

                print(
                    f"[QUEUE ERROR] "
                    f"Không resolve được: "
                    f"{next_song['title']}"
                )

                return await self.play_next(
                    ctx
                )

            requester = (
                next_song.get(
                    "requester"
                )
            )

            next_song = songs[0]

            next_song["requester"] = (
                requester
                or ctx.author
            )

        self.play_song(
            ctx,
            next_song
        )

        await self.refresh_music_panel(
            guild_id
        )

    # =====================================================
    # ADD SONGS
    # =====================================================

    async def add_songs_to_queue(
        self,
        ctx,
        songs
    ):

        guild_id = ctx.guild.id

        queue = self.get_queue(
            guild_id
        )

        for song in songs:

            song["requester"] = (
                ctx.author
            )

        voice_client = (
            ctx.guild.voice_client
        )

        is_playing = (

            guild_id
            in self.current_songs

            or (

                voice_client is not None

                and (

                    voice_client.is_playing()
                    or voice_client.is_paused()
                )
            )
        )

        queue.extend(
            songs
        )

        print(
            f"[QUEUE] Guild {guild_id}: "
            f"Thêm {len(songs)} bài"
        )

        print(
            f"[QUEUE] Guild {guild_id}: "
            f"Queue = {len(queue)} bài"
        )

        if not is_playing:

            first_song = queue.popleft()

            if not first_song.get(
                "url"
            ):

                webpage_url = (
                    first_song.get(
                        "webpage_url"
                    )
                )

                if webpage_url:

                    resolved = (
                        await self.resolve_song(
                            webpage_url
                        )
                    )

                    if resolved:

                        requester = (
                            first_song.get(
                                "requester"
                            )
                        )

                        first_song = resolved[0]

                        first_song[
                            "requester"
                        ] = (
                            requester
                            or ctx.author
                        )

                    else:

                        print(
                            "[QUEUE] "
                            "Không resolve được bài đầu."
                        )

                        await self.play_next(
                            ctx
                        )

                        return None

            self.play_song(
                ctx,
                first_song
            )

            return first_song

        return None

    # =====================================================
    # !PLAY
    # =====================================================

    @commands.command(
        name="play",
        help=(
            "Phát nhạc từ URL, tên bài hát, playlist "
            "(hỗ trợ nhiều dòng/nhiều lệnh trong 1 tin nhắn)."
        )
    )
    async def play(
        self,
        ctx,
        *,
        search: str
    ):

        guild_id = ctx.guild.id

        voice_start = time.perf_counter()

        voice_client = await self.connect_voice(
            ctx
        )

        print(
            f"[PLAY] Voice connect: "
            f"{time.perf_counter() - voice_start:.2f}s"
        )

        if voice_client is None:

            return await ctx.send(
                "❌ Bạn chưa vào Voice Channel."
            )

        message = await ctx.send(
            "⚡ Đang phân tích yêu cầu..."
        )

        # -------------------------------------------------
        # Multi line
        # -------------------------------------------------

        raw_lines = search.split(
            "\n"
        )

        queries = []

        for line in raw_lines:

            line = line.strip()

            if line.lower().startswith(
                "!play "
            ):

                line = line[6:].strip()

            if line:

                queries.append(
                    line
                )

        if not queries:

            return await message.edit(
                content=(
                    "❌ Vui lòng nhập link "
                    "hoặc tên bài hát."
                )
            )

        first_resolved_song = None

        lazy_queue = []

        total_added = 0

        start_process = (
            time.perf_counter()
        )

        # -------------------------------------------------
        # Process
        # -------------------------------------------------

        for q in queries:

            is_playlist = (
                "list=" in q.lower()
                or "playlist?" in q.lower()
            )

            # -------------------------------------------------
            # Playlist
            # -------------------------------------------------

            if is_playlist:

                entries = (
                    await self.get_flat_entries(
                        q,
                        YTDL_FLAT_OPTIONS
                    )
                )

                if entries:

                    for entry in entries:

                        if not first_resolved_song:

                            resolved = (
                                await self.resolve_song(
                                    entry.get(
                                        "webpage_url"
                                    )
                                )
                            )

                            if resolved:

                                first_resolved_song = (
                                    resolved[0]
                                )

                                total_added += 1

                        else:

                            lazy_queue.append(
                                entry
                            )

                            total_added += 1

            # -------------------------------------------------
            # Single song
            # -------------------------------------------------

            else:

                if not first_resolved_song:

                    resolved = (
                        await self.resolve_song(
                            q
                        )
                    )

                    if resolved:

                        first_resolved_song = (
                            resolved[0]
                        )

                        total_added += 1

                else:

                    search_query = (
                        q
                        if q.startswith("http")
                        else f"ytsearch1:{q}"
                    )

                    entries = (
                        await self.get_flat_entries(
                            search_query,
                            YTDL_FLAT_OPTIONS
                        )
                    )

                    if entries:

                        lazy_queue.append(
                            entries[0]
                        )

                        total_added += 1

        elapsed_process = (
            time.perf_counter()
            - start_process
        )

        print(
            f"[PLAY] Tổng thời gian "
            f"xử lý metadata: "
            f"{elapsed_process:.2f}s"
        )

        # -------------------------------------------------
        # Nothing found
        # -------------------------------------------------

        if (
            not first_resolved_song
            and not lazy_queue
        ):

            return await message.edit(
                content=(
                    "❌ Không tìm thấy bài hát "
                    "hoặc playlist nào hợp lệ."
                )
            )

        # -------------------------------------------------
        # Queue
        # -------------------------------------------------

        async with self.guild_locks[
            guild_id
        ]:

            if first_resolved_song:

                first_resolved_song[
                    "requester"
                ] = ctx.author

                await self.add_songs_to_queue(
                    ctx,
                    [first_resolved_song]
                )

            if lazy_queue:

                queue = self.get_queue(
                    guild_id
                )

                for song in lazy_queue:

                    song["requester"] = (
                        ctx.author
                    )

                    queue.append(
                        song
                    )

        queue_len = len(
            self.get_queue(
                guild_id
            )
        )

        # -------------------------------------------------
        # Embed
        # -------------------------------------------------

        embed = discord.Embed(

            title=(
                "🎵 Đang phát"
                if (
                    queue_len
                    == len(lazy_queue)
                    and first_resolved_song
                )
                else
                "🎵 Đã thêm vào hàng đợi"
            ),

            description=(
                f"**{first_resolved_song['title']}**"
                if first_resolved_song
                else
                f"**{lazy_queue[0]['title']}**"
            ),

            color=(
                discord.Color.blue()
                if first_resolved_song
                else discord.Color.green()
            )
        )

        embed.add_field(
            name="⚡ Tốc độ phân tích",
            value=f"{elapsed_process:.2f}s",
            inline=True
        )

        if total_added > 1:

            embed.add_field(
                name="📋 Tổng số lượng thêm",
                value=f"{total_added} bài",
                inline=True
            )

        embed.add_field(
            name="📍 Hàng đợi hiện tại",
            value=f"{queue_len} bài",
            inline=True
        )

        embed.add_field(
            name="👤 Yêu cầu bởi",
            value=ctx.author.mention,
            inline=True
        )

        embed.set_footer(
            text=(
                "Tôm Bot • "
                "Lazy Load & Music Control"
            )
        )

        await message.edit(
            content=None,
            embed=embed
        )

        # -------------------------------------------------
        # Panel
        # -------------------------------------------------

        await self.send_music_panel(
            ctx
        )

    # =====================================================
    # !PAUSE
    # =====================================================

    @commands.command(
        name="pause",
        help="Tạm dừng bài nhạc đang phát."
    )
    async def pause(
        self,
        ctx
    ):

        voice_client = (
            ctx.guild.voice_client
        )

        if voice_client is None:

            return await ctx.send(
                "ℹ️ Bot hiện không ở Voice Channel."
            )

        if not voice_client.is_playing():

            return await ctx.send(
                "ℹ️ Hiện tại không có bài nhạc nào đang phát."
            )

        voice_client.pause()

        await self.refresh_music_panel(
            ctx.guild.id
        )

    # =====================================================
    # !RESUME
    # =====================================================

    @commands.command(
        name="resume",
        help="Tiếp tục bài nhạc đang tạm dừng."
    )
    async def resume(
        self,
        ctx
    ):

        voice_client = (
            ctx.guild.voice_client
        )

        if voice_client is None:

            return await ctx.send(
                "ℹ️ Bot hiện không ở Voice Channel."
            )

        if not voice_client.is_paused():

            return await ctx.send(
                "ℹ️ Không có bài nhạc nào đang tạm dừng."
            )

        voice_client.resume()

        await self.refresh_music_panel(
            ctx.guild.id
        )

    # =====================================================
    # !SKIP
    # =====================================================

    @commands.command(
        name="skip",
        help="Bỏ qua bài hiện tại và phát bài tiếp theo."
    )
    async def skip(
        self,
        ctx
    ):

        guild_id = ctx.guild.id

        voice_client = (
            ctx.guild.voice_client
        )

        queue = self.get_queue(
            guild_id
        )

        if voice_client is None:

            return await ctx.send(
                "ℹ️ Bot hiện không ở Voice Channel."
            )

        if (
            not voice_client.is_playing()
            and not voice_client.is_paused()
        ):

            return await ctx.send(
                "ℹ️ Hiện tại không có bài nhạc nào đang phát."
            )

        if not queue:

            return await ctx.send(
                "ℹ️ Không còn bài nào trong hàng đợi."
            )

        self.manual_actions[
            guild_id
        ].add(
            "skip"
        )

        voice_client.stop()

        await self.refresh_music_panel(
            guild_id
        )

    # =====================================================
    # !QUEUE
    # =====================================================

    @commands.command(
        name="queue",
        help="Xem danh sách nhạc đang chờ."
    )
    async def queue_command(
        self,
        ctx
    ):

        guild_id = ctx.guild.id

        queue = self.get_queue(
            guild_id
        )

        current_song = (
            self.current_songs.get(
                guild_id
            )
        )

        if (
            current_song is None
            and not queue
        ):

            return await ctx.send(
                "📋 Hàng đợi hiện đang trống."
            )

        embed = discord.Embed(
            title="🎵 Music Queue",
            color=discord.Color.blue()
        )

        if current_song:

            embed.add_field(
                name="▶️ Đang phát",
                value=(
                    f"**{current_song['title']}**"
                ),
                inline=False
            )

        loop_status = (
            "🔁 Đang bật"
            if self.loop_modes[guild_id]
            else "➡️ Đang tắt"
        )

        embed.add_field(
            name="Loop",
            value=loop_status,
            inline=True
        )

        if queue:

            queue_text = []

            for index, song in enumerate(
                queue,
                start=1
            ):

                title = song.get(
                    "title",
                    "Unknown"
                )

                queue_text.append(
                    f"`{index}.` {title}"
                )

            queue_text = "\n".join(
                queue_text
            )

            if len(queue_text) > 1024:

                queue_text = (
                    queue_text[:1000]
                    + "\n..."
                )

            embed.add_field(
                name=(
                    f"📋 Hàng đợi "
                    f"({len(queue)} bài)"
                ),
                value=queue_text,
                inline=False
            )

        else:

            embed.add_field(
                name="📋 Hàng đợi",
                value="Không còn bài nào.",
                inline=False
            )

        embed.set_footer(
            text="Tôm Bot • Music Queue"
        )

        await ctx.send(
            embed=embed
        )

    # =====================================================
    # !NOWPLAYING
    # =====================================================

    @commands.command(
        name="nowplaying",
        aliases=["np"],
        help="Xem bài nhạc hiện tại."
    )
    async def nowplaying(
        self,
        ctx
    ):

        guild_id = ctx.guild.id

        voice_client = (
            ctx.guild.voice_client
        )

        current_song = (
            self.current_songs.get(
                guild_id
            )
        )

        if voice_client is None:

            return await ctx.send(
                "ℹ️ Bot hiện không ở Voice Channel."
            )

        if current_song is None:

            return await ctx.send(
                "ℹ️ Hiện tại không có bài nhạc nào đang phát."
            )

        if voice_client.is_paused():

            status = "⏸️ Đang tạm dừng"

        elif voice_client.is_playing():

            status = "▶️ Đang phát"

        else:

            status = "⏹️ Đã dừng"

        loop_status = (
            "🔁 Bật"
            if self.loop_modes[guild_id]
            else "➡️ Tắt"
        )

        queue = self.get_queue(
            guild_id
        )

        embed = discord.Embed(
            title="🎵 Now Playing",
            description=(
                f"**{current_song['title']}**"
            ),
            color=discord.Color.blue()
        )

        embed.add_field(
            name="Trạng thái",
            value=status,
            inline=True
        )

        embed.add_field(
            name="Loop",
            value=loop_status,
            inline=True
        )

        embed.add_field(
            name="📋 Queue",
            value=f"{len(queue)} bài",
            inline=True
        )

        requester = current_song.get(
            "requester"
        )

        if requester:

            embed.add_field(
                name="👤 Yêu cầu bởi",
                value=requester.mention,
                inline=True
            )

        embed.set_footer(
            text="Tôm Bot • Now Playing"
        )

        await ctx.send(
            embed=embed
        )

    # =====================================================
    # !LOOP
    # =====================================================

    @commands.command(
        name="loop",
        help="Bật hoặc tắt lặp bài hát hiện tại."
    )
    async def loop(
        self,
        ctx
    ):

        guild_id = ctx.guild.id

        voice_client = (
            ctx.guild.voice_client
        )

        if voice_client is None:

            return await ctx.send(
                "ℹ️ Bot hiện không ở Voice Channel."
            )

        if (
            not voice_client.is_playing()
            and not voice_client.is_paused()
        ):

            return await ctx.send(
                "ℹ️ Hiện tại không có bài nhạc nào đang phát."
            )

        self.loop_modes[
            guild_id
        ] = not self.loop_modes[
            guild_id
        ]

        await self.refresh_music_panel(
            guild_id
        )

    # =====================================================
    # !SEEK
    # =====================================================

    @commands.command(
        name="seek",
        help="Tua đến thời gian. Ví dụ: !seek 1:30"
    )
    async def seek(
        self,
        ctx,
        *,
        timestamp: str
    ):

        guild_id = ctx.guild.id

        voice_client = (
            ctx.guild.voice_client
        )

        current_song = (
            self.current_songs.get(
                guild_id
            )
        )

        if voice_client is None:

            return await ctx.send(
                "ℹ️ Bot hiện không ở Voice Channel."
            )

        if current_song is None:

            return await ctx.send(
                "ℹ️ Hiện tại không có bài nào đang phát."
            )

        # -------------------------------------------------
        # Parse
        # -------------------------------------------------

        try:

            parts = (
                timestamp
                .strip()
                .split(":")
            )

            if len(parts) == 1:

                seconds = int(
                    parts[0]
                )

            elif len(parts) == 2:

                minutes = int(
                    parts[0]
                )

                secs = int(
                    parts[1]
                )

                if (
                    minutes < 0
                    or secs < 0
                    or secs >= 60
                ):

                    raise ValueError

                seconds = (
                    minutes * 60
                    + secs
                )

            elif len(parts) == 3:

                hours = int(
                    parts[0]
                )

                minutes = int(
                    parts[1]
                )

                secs = int(
                    parts[2]
                )

                if (
                    hours < 0
                    or minutes < 0
                    or secs < 0
                    or minutes >= 60
                    or secs >= 60
                ):

                    raise ValueError

                seconds = (
                    hours * 3600
                    + minutes * 60
                    + secs
                )

            else:

                raise ValueError

            if seconds < 0:
                raise ValueError

        except ValueError:

            return await ctx.send(
                "❌ Thời gian không hợp lệ.\n"
                "Ví dụ: `!seek 90`, "
                "`!seek 1:30`, "
                "`!seek 1:02:30`"
            )

        # -------------------------------------------------
        # Pause state
        # -------------------------------------------------

        was_paused = (
            voice_client.is_paused()
        )

        self.manual_actions[
            guild_id
        ].add(
            "seek"
        )

        voice_client.stop()

        # -------------------------------------------------
        # Seek FFmpeg
        # -------------------------------------------------

        seek_options = {

            "before_options": (
                f"-ss {seconds} "
                "-reconnect 1 "
                "-reconnect_streamed 1 "
                "-reconnect_delay_max 5"
            ),

            "options": "-vn"
        }

        try:

            audio_source = (
                discord.FFmpegPCMAudio(
                    current_song["url"],
                    **seek_options
                )
            )

        except Exception as error:

            self.manual_actions[
                guild_id
            ].discard(
                "seek"
            )

            print(
                f"[SEEK FFMPEG ERROR] "
                f"Guild {guild_id}: {error}"
            )

            return await ctx.send(
                "❌ Không thể tua bài hát."
            )

        # -------------------------------------------------
        # Callback
        # -------------------------------------------------

        def after_seek(error):

            if error:

                print(
                    f"[SEEK PLAYER ERROR] "
                    f"Guild {guild_id}: {error}"
                )

            self.manual_actions[
                guild_id
            ].discard(
                "seek"
            )

            asyncio.run_coroutine_threadsafe(
                self.play_next_after_seek(
                    ctx,
                    current_song
                ),
                self.bot.loop
            )

        # -------------------------------------------------
        # Play
        # -------------------------------------------------

        try:

            voice_client.play(
                audio_source,
                after=after_seek
            )

        except Exception as error:

            self.manual_actions[
                guild_id
            ].discard(
                "seek"
            )

            print(
                f"[SEEK PLAY ERROR] "
                f"Guild {guild_id}: {error}"
            )

            return await ctx.send(
                "❌ Không thể phát lại từ vị trí mới."
            )

        # -------------------------------------------------
        # Restore pause
        # -------------------------------------------------

        if was_paused:

            voice_client.pause()

        await self.refresh_music_panel(
            guild_id
        )

    async def play_next_after_seek(
        self,
        ctx,
        song
    ):

        voice_client = (
            ctx.guild.voice_client
        )

        if voice_client is None:
            return

        # -------------------------------------------------
        # Nếu loop bật:
        # phát lại chính bài hiện tại
        # -------------------------------------------------

        if self.loop_modes[
            ctx.guild.id
        ]:

            await self.play_loop_song(
                ctx,
                song
            )

            return

        await self.play_next(
            ctx
        )

    # =====================================================
    # !STOP
    # =====================================================

    @commands.command(
        name="stop",
        help="Dừng nhạc và xóa toàn bộ hàng đợi."
    )
    async def stop(
        self,
        ctx
    ):

        guild_id = ctx.guild.id

        voice_client = (
            ctx.guild.voice_client
        )

        if voice_client is None:

            return await ctx.send(
                "ℹ️ Bot hiện không ở Voice Channel."
            )

        async with self.guild_locks[
            guild_id
        ]:

            self.queues[
                guild_id
            ].clear()

            self.current_songs.pop(
                guild_id,
                None
            )

            self.loop_modes[
                guild_id
            ] = False

            if (
                voice_client.is_playing()
                or voice_client.is_paused()
            ):

                self.manual_actions[
                    guild_id
                ].add(
                    "stop"
                )

                voice_client.stop()

        await self.refresh_music_panel(
            guild_id
        )


# =========================================================
# SETUP
# =========================================================

async def setup(bot):

    await bot.add_cog(
        Music(bot)
    )