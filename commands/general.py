import discord
from discord.ext import commands


class General(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    # =====================================================
    # !ping
    # =====================================================

    @commands.command(
        name="ping",
        help="Kiểm tra bot có đang hoạt động hay không."
    )
    async def ping(self, ctx):

        latency = round(
            self.bot.latency * 1000
        )

        await ctx.send(
            f"🏓 Pong! `{latency}ms`"
        )

    # =====================================================
    # !help
    # =====================================================

    @commands.command(
        name="help",
        help="Hiển thị danh sách các lệnh."
    )
    async def help_command(self, ctx):

        embed = discord.Embed(
            title="🤖 TÔM BOT",
            description="Danh sách các lệnh của bot",
            color=discord.Color.blue()
        )

        # =================================================
        # GROUP COMMANDS BY COG
        # =================================================

        cogs = {}

        for command in self.bot.commands:

            # Không hiển thị command bị ẩn
            if command.hidden:
                continue

            # Bỏ !help khỏi danh sách tự động
            if command.name == "help":
                continue

            cog_name = command.cog_name or "Khác"

            if cog_name not in cogs:
                cogs[cog_name] = []

            cogs[cog_name].append(command)

        # =================================================
        # CATEGORY NAME
        # =================================================

        category_info = {
            "General": "🔧 Lệnh cơ bản",
            "Voice": "🔊 Voice",
            "Music": "🎵 Music"
        }

        # =================================================
        # ADD COMMANDS TO EMBED
        # =================================================

        for cog_name, command_list in cogs.items():

            category_name = category_info.get(
                cog_name,
                f"📁 {cog_name}"
            )

            command_text = ""

            for command in sorted(
                command_list,
                key=lambda cmd: cmd.name
            ):

                # =========================================
                # COMMAND USAGE
                # =========================================

                usage = command.name

                if command.signature:
                    usage += f" {command.signature}"

                # =========================================
                # DESCRIPTION
                # =========================================

                description = (
                    command.help
                    or "Chưa có mô tả."
                )

                command_text += (
                    f"`!{usage}`\n"
                    f"→ {description}\n\n"
                )

            # Xóa khoảng trắng / xuống dòng cuối
            command_text = command_text.rstrip()

            embed.add_field(
                name=category_name,
                value=command_text,
                inline=False
            )

        # =================================================
        # FOOTER
        # =================================================

        total_commands = len([
            command
            for command in self.bot.commands
            if not command.hidden
            and command.name != "help"
        ])

        embed.set_footer(
            text=(
                f"Tôm Bot • "
                f"{total_commands} lệnh • "
                f"Sử dụng !help để xem danh sách lệnh"
            )
        )

        await ctx.send(embed=embed)


# =========================================================
# SETUP
# =========================================================

async def setup(bot):

    await bot.add_cog(
        General(bot)
    )