import discord
import wavelink


# =========================================================
# MUSIC CONTROL VIEW (WAVELINK v3)
# =========================================================

class MusicControlView(discord.ui.View):

    def __init__(self, bot, guild_id=None):
        super().__init__(timeout=None)
        self.bot = bot
        self.guild_id = guild_id
        self.update_pause_button()

    # =====================================================
    # HELPERS
    # =====================================================

    def get_guild_id(self, interaction=None):
        if interaction and interaction.guild:
            return interaction.guild.id
        return self.guild_id

    def get_music(self):
        return self.bot.get_cog("Music")

    def get_guild(self, interaction=None):
        guild_id = self.get_guild_id(interaction)
        if guild_id is None:
            return None
        return self.bot.get_guild(guild_id)

    def get_player(self, interaction=None) -> wavelink.Player | None:
        guild = self.get_guild(interaction)
        if guild is None:
            return None
        vc = guild.voice_client
        if isinstance(vc, wavelink.Player):
            return vc
        return None

    def update_pause_button(self):
        player = self.get_player()

        for item in self.children:
            if not isinstance(item, discord.ui.Button):
                continue
            if item.custom_id != "music_pause_resume":
                continue

            if player and player.paused:
                item.label = "Resume"
                item.emoji = "▶️"
                item.style = discord.ButtonStyle.success
            else:
                item.label = "Pause"
                item.emoji = "⏸️"
                item.style = discord.ButtonStyle.secondary

    async def check_user_voice(self, interaction: discord.Interaction) -> bool:
        player = self.get_player(interaction)

        if player is None or player.channel is None:
            await interaction.response.defer(ephemeral=True)
            return False

        if interaction.user.voice is None:
            await interaction.response.defer(ephemeral=True)
            return False

        if interaction.user.voice.channel != player.channel:
            await interaction.response.defer(ephemeral=True)
            return False

        return True

    # =====================================================
    # PAUSE / RESUME
    # =====================================================

    @discord.ui.button(
        label="Pause",
        emoji="⏸️",
        style=discord.ButtonStyle.secondary,
        custom_id="music_pause_resume",
    )
    async def pause_resume_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        if not await self.check_user_voice(interaction):
            return

        player = self.get_player(interaction)
        if player is None or player.current is None:
            await interaction.response.defer(ephemeral=True)
            return

        if player.paused:
            await player.pause(False)
        elif player.playing:
            await player.pause(True)
        else:
            await interaction.response.defer(ephemeral=True)
            return

        await interaction.response.defer()
        await self.update_panel(interaction)

    # =====================================================
    # SKIP
    # =====================================================

    @discord.ui.button(
        label="Skip",
        emoji="⏭️",
        style=discord.ButtonStyle.primary,
        custom_id="music_skip",
    )
    async def skip_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        if not await self.check_user_voice(interaction):
            return

        player = self.get_player(interaction)
        if player is None or (not player.playing and not player.paused):
            await interaction.response.defer()
            return

        if not player.queue.is_empty:
            next_track = await player.queue.get_wait()
            await player.play(next_track, replace=True)
        else:
            await player.skip(force=True)

        await interaction.response.defer()
        await self.update_panel(interaction)

    # =====================================================
    # LOOP
    # =====================================================

    @discord.ui.button(
        label="Loop",
        emoji="🔁",
        style=discord.ButtonStyle.secondary,
        custom_id="music_loop",
    )
    async def loop_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        if not await self.check_user_voice(interaction):
            return

        music = self.get_music()
        player = self.get_player(interaction)

        if music is None or player is None or player.current is None:
            await interaction.response.defer()
            return

        music.toggle_loop(player)
        await interaction.response.defer()
        await self.update_panel(interaction)

    # =====================================================
    # QUEUE
    # =====================================================

    @discord.ui.button(
        label="Queue",
        emoji="📋",
        style=discord.ButtonStyle.secondary,
        custom_id="music_queue",
    )
    async def queue_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        if not await self.check_user_voice(interaction):
            return

        music = self.get_music()
        player = self.get_player(interaction)

        await interaction.response.defer(ephemeral=True)

        if (
            music is None
            or player is None
            or (player.current is None and player.queue.is_empty)
        ):
            await interaction.followup.send(
                "📋 Hàng đợi hiện đang trống.",
                ephemeral=True,
            )
            return

        embed = discord.Embed(
            title="🎵 Music Queue",
            color=discord.Color.blue(),
        )

        if player.current is not None:
            embed.add_field(
                name="▶️ Đang phát",
                value=f"**{player.current.title}**",
                inline=False,
            )

        embed.add_field(
            name="Loop",
            value="🔁 Đang bật" if music.is_looping(player) else "➡️ Đang tắt",
            inline=True,
        )

        if not player.queue.is_empty:
            lines = [
                f"`{index}.` {track.title}"
                for index, track in enumerate(player.queue, start=1)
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
        await interaction.followup.send(embed=embed, ephemeral=True)

    # =====================================================
    # STOP
    # =====================================================

    @discord.ui.button(
        label="Stop",
        emoji="⏹️",
        style=discord.ButtonStyle.danger,
        custom_id="music_stop",
    )
    async def stop_button(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        if not await self.check_user_voice(interaction):
            return

        music = self.get_music()
        player = self.get_player(interaction)
        guild_id = self.get_guild_id(interaction)

        if music is None or player is None or guild_id is None:
            await interaction.response.defer(ephemeral=True)
            return

        async with music.guild_locks[guild_id]:
            player.queue.clear()
            player.queue.mode = wavelink.QueueMode.normal
            if player.playing or player.paused:
                await player.stop()

        await interaction.response.defer()
        await self.update_panel(interaction)

    # =====================================================
    # UPDATE PANEL
    # =====================================================

    async def update_panel(self, interaction: discord.Interaction):
        try:
            message = interaction.message
            if message is None:
                return

            guild_id = self.get_guild_id(interaction)
            self.guild_id = guild_id
            music = self.get_music()

            if music is None or guild_id is None:
                return

            embed = music.create_nowplaying_embed(guild_id)
            new_view = MusicControlView(self.bot, guild_id)

            await message.edit(embed=embed, view=new_view)
            music.music_panels[guild_id] = message
        except Exception as error:
            print(f"[MUSIC PANEL ERROR] {error}")


# =========================================================
# SETUP
# =========================================================

async def setup(bot):
    bot.add_view(MusicControlView(bot))
