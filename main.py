import os

import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv('DISCORD_TOKEN')


class DJCativeiro(commands.Bot):

    async def setup_hook(self):
        await self.load_extension('cogs.music')

        synced = await self.tree.sync()

        print(f'{len(synced)} comandos sincronizados!')

        for command in synced:
            print(f'/{command.name}')

    async def on_ready(self):
        print('=' * 45)
        print(f'{self.user} está online!')
        print('O cativeiro está oficialmente aberto.')
        print('=' * 45)

        await self.change_presence(
            activity=discord.Activity(
                type=discord.ActivityType.listening,
                name='Um som pros felas'
            )
        )


bot = DJCativeiro(
    command_prefix='!',
    intents=discord.Intents.default()
)


@bot.tree.command(name='ping', description='Verifica se o DJ está vivo.')
async def ping(interaction: discord.Interaction):
    latency = round(bot.latency * 1000)

    await interaction.response.send_message(
        f'Tô vivo, desgraça! Latência: {latency}ms.'
    )


if not TOKEN:
    raise RuntimeError('Token não encontrado no .env.')

bot.run(TOKEN)
