import discord


# =========================================================
# MUSIC CONTROL VIEW
# =========================================================

class MusicControlView(
    discord.ui.View
):

    def __init__(
        self,
        bot,
        guild_id=None
    ):

        super().__init__(
            timeout=None
        )

        self.bot = bot

        # -------------------------------------------------
        # guild_id có thể None khi persistent View được
        # đăng ký lúc bot khởi động.
        #
        # Khi button được click, ta lấy guild_id
        # trực tiếp từ interaction.guild.id
        # -------------------------------------------------

        self.guild_id = guild_id

        self.update_pause_button()


    # =====================================================
    # GET GUILD ID
    # =====================================================

    def get_guild_id(
        self,
        interaction=None
    ):

        if (
            interaction
            and interaction.guild
        ):

            return interaction.guild.id

        return self.guild_id


    # =====================================================
    # GET MUSIC
    # =====================================================

    def get_music(self):

        return self.bot.get_cog(
            "Music"
        )


    # =====================================================
    # GET GUILD
    # =====================================================

    def get_guild(
        self,
        interaction=None
    ):

        guild_id = self.get_guild_id(
            interaction
        )

        if guild_id is None:
            return None

        return self.bot.get_guild(
            guild_id
        )


    # =====================================================
    # GET VOICE CLIENT
    # =====================================================

    def get_voice_client(
        self,
        interaction=None
    ):

        guild = self.get_guild(
            interaction
        )

        if guild is None:
            return None

        return guild.voice_client


    # =====================================================
    # UPDATE PAUSE / RESUME BUTTON
    # =====================================================

    def update_pause_button(
        self
    ):

        voice_client = None

        if self.guild_id is not None:

            guild = self.bot.get_guild(
                self.guild_id
            )

            if guild:

                voice_client = (
                    guild.voice_client
                )

        # -------------------------------------------------
        # Tìm button Pause/Resume
        # -------------------------------------------------

        for item in self.children:

            if (
                not isinstance(
                    item,
                    discord.ui.Button
                )
            ):

                continue

            if item.custom_id != (
                "music_pause_resume"
            ):

                continue

            # -------------------------------------------------
            # Đang pause -> Resume
            # -------------------------------------------------

            if (
                voice_client
                and voice_client.is_paused()
            ):

                item.label = "Resume"

                item.emoji = "▶️"

                item.style = (
                    discord.ButtonStyle.success
                )

            # -------------------------------------------------
            # Đang phát -> Pause
            # -------------------------------------------------

            else:

                item.label = "Pause"

                item.emoji = "⏸️"

                item.style = (
                    discord.ButtonStyle.secondary
                )


    # =====================================================
    # CHECK USER VOICE
    # =====================================================

    async def check_user_voice(
        self,
        interaction
    ):

        guild = self.get_guild(
            interaction
        )

        if guild is None:
            return False

        voice_client = (
            guild.voice_client
        )

        if voice_client is None:

            await interaction.response.defer(
                ephemeral=True
            )

            return False

        # -------------------------------------------------
        # User phải ở Voice
        # -------------------------------------------------

        if interaction.user.voice is None:

            await interaction.response.defer(
                ephemeral=True
            )

            return False

        # -------------------------------------------------
        # User phải cùng channel
        # -------------------------------------------------

        if (
            interaction.user.voice.channel
            != voice_client.channel
        ):

            await interaction.response.defer(
                ephemeral=True
            )

            return False

        return True


    # =====================================================
    # PAUSE / RESUME
    #
    # CHỈ 1 BUTTON
    # =====================================================

    @discord.ui.button(
        label="Pause",
        emoji="⏸️",
        style=discord.ButtonStyle.secondary,
        custom_id="music_pause_resume"
    )
    async def pause_resume_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):

        if not await self.check_user_voice(
            interaction
        ):

            return

        music = self.get_music()

        voice_client = (
            self.get_voice_client(
                interaction
            )
        )

        if music is None:

            await interaction.response.defer(
                ephemeral=True
            )

            return

        if voice_client is None:

            await interaction.response.defer(
                ephemeral=True
            )

            return

        # -------------------------------------------------
        # Đang pause -> RESUME
        # -------------------------------------------------

        if voice_client.is_paused():

            voice_client.resume()

        # -------------------------------------------------
        # Đang play -> PAUSE
        # -------------------------------------------------

        elif voice_client.is_playing():

            voice_client.pause()

        # -------------------------------------------------
        # Không có nhạc
        # -------------------------------------------------

        else:

            await interaction.response.defer(
                ephemeral=True
            )

            return

        # -------------------------------------------------
        # Không gửi message
        #
        # Chỉ ACK interaction.
        # -------------------------------------------------

        await interaction.response.defer()

        # -------------------------------------------------
        # Cập nhật button
        # -------------------------------------------------

        if voice_client.is_paused():

            button.label = "Resume"

            button.emoji = "▶️"

            button.style = (
                discord.ButtonStyle.success
            )

        else:

            button.label = "Pause"

            button.emoji = "⏸️"

            button.style = (
                discord.ButtonStyle.secondary
            )

        # -------------------------------------------------
        # Update panel
        # -------------------------------------------------

        await self.update_panel(
            interaction
        )


    # =====================================================
    # SKIP
    # =====================================================

    @discord.ui.button(
        label="Skip",
        emoji="⏭️",
        style=discord.ButtonStyle.primary,
        custom_id="music_skip"
    )
    async def skip_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):

        if not await self.check_user_voice(
            interaction
        ):

            return

        music = self.get_music()

        voice_client = (
            self.get_voice_client(
                interaction
            )
        )

        guild_id = self.get_guild_id(
            interaction
        )

        if music is None:

            await interaction.response.defer(
                ephemeral=True
            )

            return

        if voice_client is None:

            await interaction.response.defer(
                ephemeral=True
            )

            return

        queue = music.get_queue(
            guild_id
        )

        if (
            not voice_client.is_playing()
            and not voice_client.is_paused()
        ):

            await interaction.response.defer()

            return

        if not queue:

            await interaction.response.defer()

            return

        # -------------------------------------------------
        # Mark SKIP
        # -------------------------------------------------

        music.manual_actions[
            guild_id
        ].add(
            "skip"
        )

        # -------------------------------------------------
        # Stop
        # -------------------------------------------------

        voice_client.stop()

        # -------------------------------------------------
        # Không gửi message
        # -------------------------------------------------

        await interaction.response.defer()

        # -------------------------------------------------
        # Panel sẽ tự refresh thông qua callback
        # -------------------------------------------------

        await self.update_panel(
            interaction
        )


    # =====================================================
    # LOOP
    # =====================================================

    @discord.ui.button(
        label="Loop",
        emoji="🔁",
        style=discord.ButtonStyle.secondary,
        custom_id="music_loop"
    )
    async def loop_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):

        if not await self.check_user_voice(
            interaction
        ):

            return

        music = self.get_music()

        voice_client = (
            self.get_voice_client(
                interaction
            )
        )

        guild_id = self.get_guild_id(
            interaction
        )

        if music is None:

            await interaction.response.defer(
                ephemeral=True
            )

            return

        if voice_client is None:

            await interaction.response.defer(
                ephemeral=True
            )

            return

        if (
            not voice_client.is_playing()
            and not voice_client.is_paused()
        ):

            await interaction.response.defer()

            return

        # -------------------------------------------------
        # Toggle loop
        # -------------------------------------------------

        music.loop_modes[
            guild_id
        ] = not music.loop_modes[
            guild_id
        ]

        # -------------------------------------------------
        # Không gửi message
        # -------------------------------------------------

        await interaction.response.defer()

        await self.update_panel(
            interaction
        )


    # =====================================================
    # QUEUE
    # =====================================================

    @discord.ui.button(
        label="Queue",
        emoji="📋",
        style=discord.ButtonStyle.secondary,
        custom_id="music_queue"
    )
    async def queue_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):

        if not await self.check_user_voice(
            interaction
        ):

            return

        music = self.get_music()

        guild_id = self.get_guild_id(
            interaction
        )

        if music is None:

            await interaction.response.defer(
                ephemeral=True
            )

            return

        queue = music.get_queue(
            guild_id
        )

        current_song = (
            music.current_songs.get(
                guild_id
            )
        )

        # -------------------------------------------------
        # ACK
        # -------------------------------------------------

        await interaction.response.defer(
            ephemeral=True
        )

        if (
            current_song is None
            and not queue
        ):

            await interaction.followup.send(
                "📋 Hàng đợi hiện đang trống.",
                ephemeral=True
            )

            return

        embed = discord.Embed(
            title="🎵 Music Queue",
            color=discord.Color.blue()
        )

        # -------------------------------------------------
        # Current
        # -------------------------------------------------

        if current_song:

            embed.add_field(
                name="▶️ Đang phát",
                value=(
                    f"**{current_song['title']}**"
                ),
                inline=False
            )

        # -------------------------------------------------
        # Loop
        # -------------------------------------------------

        loop_status = (

            "🔁 Đang bật"
            if music.loop_modes[
                guild_id
            ]

            else

            "➡️ Đang tắt"
        )

        embed.add_field(
            name="Loop",
            value=loop_status,
            inline=True
        )

        # -------------------------------------------------
        # Queue
        # -------------------------------------------------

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

        await interaction.followup.send(
            embed=embed,
            ephemeral=True
        )


    # =====================================================
    # STOP
    # =====================================================

    @discord.ui.button(
        label="Stop",
        emoji="⏹️",
        style=discord.ButtonStyle.danger,
        custom_id="music_stop"
    )
    async def stop_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button
    ):

        if not await self.check_user_voice(
            interaction
        ):

            return

        music = self.get_music()

        voice_client = (
            self.get_voice_client(
                interaction
            )
        )

        guild_id = self.get_guild_id(
            interaction
        )

        if music is None:

            await interaction.response.defer(
                ephemeral=True
            )

            return

        # -------------------------------------------------
        # Lock
        # -------------------------------------------------

        async with music.guild_locks[
            guild_id
        ]:

            music.queues[
                guild_id
            ].clear()

            music.current_songs.pop(
                guild_id,
                None
            )

            music.loop_modes[
                guild_id
            ] = False

            if voice_client:

                if (
                    voice_client.is_playing()
                    or voice_client.is_paused()
                ):

                    music.manual_actions[
                        guild_id
                    ].add(
                        "stop"
                    )

                    voice_client.stop()

        # -------------------------------------------------
        # ACK only
        # -------------------------------------------------

        await interaction.response.defer()

        await self.update_panel(
            interaction
        )


    # =====================================================
    # UPDATE PANEL
    # =====================================================

    async def update_panel(
        self,
        interaction
    ):

        try:

            message = (
                interaction.message
            )

            if message is None:
                return

            # -------------------------------------------------
            # Đồng bộ guild
            # -------------------------------------------------

            self.guild_id = (
                interaction.guild.id
                if interaction.guild
                else self.guild_id
            )

            # -------------------------------------------------
            # Embed mới
            # -------------------------------------------------

            embed = (
                await self.create_panel_embed(
                    interaction
                )
            )

            # -------------------------------------------------
            # View mới
            #
            # Giúp Pause/Resume luôn đúng.
            # -------------------------------------------------

            new_view = MusicControlView(
                self.bot,
                self.guild_id
            )

            await message.edit(
                embed=embed,
                view=new_view
            )

            # -------------------------------------------------
            # Đồng bộ music panel dictionary
            # -------------------------------------------------

            music = self.get_music()

            if music:

                music.music_panels[
                    self.guild_id
                ] = message

        except Exception as error:

            print(
                f"[MUSIC PANEL ERROR] "
                f"{error}"
            )


    # =====================================================
    # CREATE PANEL EMBED
    # =====================================================

    async def create_panel_embed(
        self,
        interaction=None
    ):

        music = self.get_music()

        guild = self.get_guild(
            interaction
        )

        guild_id = self.get_guild_id(
            interaction
        )

        embed = discord.Embed(
            title="🎵 Tôm Bot Music",
            color=discord.Color.blue()
        )

        if (
            music is None
            or guild is None
            or guild_id is None
        ):

            embed.description = (
                "❌ Music module chưa được tải."
            )

            return embed

        current_song = (
            music.current_songs.get(
                guild_id
            )
        )

        queue = music.get_queue(
            guild_id
        )

        voice_client = (
            guild.voice_client
        )

        # -------------------------------------------------
        # Current song
        # -------------------------------------------------

        if current_song:

            title = current_song.get(
                "title",
                "Unknown"
            )

            if (
                voice_client
                and voice_client.is_paused()
            ):

                status = (
                    "⏸️ Đang tạm dừng"
                )

            elif (
                voice_client
                and voice_client.is_playing()
            ):

                status = "▶️ Đang phát"

            else:

                status = "⏹️ Đã dừng"

            embed.add_field(
                name="▶️ Đang phát",
                value=(
                    f"**{title}**\n"
                    f"{status}"
                ),
                inline=False
            )

            # -------------------------------------------------
            # Requester
            # -------------------------------------------------

            requester = (
                current_song.get(
                    "requester"
                )
            )

            if requester:

                embed.add_field(
                    name="👤 Requester",
                    value=requester.mention,
                    inline=True
                )

        else:

            embed.add_field(
                name="▶️ Đang phát",
                value="Không có bài nào.",
                inline=False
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
        # Loop
        # -------------------------------------------------

        loop_status = (

            "🔁 Bật"

            if music.loop_modes[
                guild_id
            ]

            else

            "➡️ Tắt"
        )

        embed.add_field(
            name="Loop",
            value=loop_status,
            inline=True
        )

        # -------------------------------------------------
        # Footer
        # -------------------------------------------------

        embed.set_footer(
            text="Tôm Bot • Music Control"
        )

        return embed


# =========================================================
# STANDALONE SEND PANEL
# =========================================================

async def send_music_panel(
    channel,
    bot,
    guild_id
):

    view = MusicControlView(
        bot,
        guild_id
    )

    embed = await view.create_panel_embed()

    message = await channel.send(
        embed=embed,
        view=view
    )

    music = bot.get_cog(
        "Music"
    )

    if music:

        music.music_panels[
            guild_id
        ] = message

    return message


# =========================================================
# SETUP
# =========================================================

async def setup(bot):

    # -----------------------------------------------------
    # Persistent View
    #
    # guild_id=None vì View này sẽ lấy guild_id
    # từ interaction khi người dùng click button.
    # -----------------------------------------------------

    bot.add_view(
        MusicControlView(
            bot
        )
    )