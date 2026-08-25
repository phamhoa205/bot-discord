from discord.ext import commands


class ErrorHandler(commands.Cog):

    def __init__(self, bot):
        self.bot = bot


    @commands.Cog.listener()
    async def on_command_error(self, ctx, error):

        if isinstance(
            error,
            commands.CommandNotFound
        ):

            await ctx.send(
                "❌ Command không tồn tại.\n"
                "Sử dụng `!help` để xem danh sách lệnh."
            )

            return


        if isinstance(
            error,
            commands.CommandInvokeError
        ):

            print(
                f"[ERROR] {error.original}"
            )

            await ctx.send(
                "❌ Đã xảy ra lỗi khi thực hiện command."
            )

            return


        print(
            f"[ERROR] {error}"
        )


async def setup(bot):

    await bot.add_cog(
        ErrorHandler(bot)
    )