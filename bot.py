import asyncio
import ipaddress
import os
import aiohttp
from aiohttp import web
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = os.getenv("GUILD_ID")


class IPInfoBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        super().__init__(command_prefix="!", intents=intents)

    async def setup_hook(self):
        if GUILD_ID:
            guild = discord.Object(id=int(GUILD_ID))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            print(f"Slash commands server {GUILD_ID} me sync ho gaye!")
        else:
            await self.tree.sync()
            print("Global sync complete (show hone me up to 1 hour lag sakta hai).")


bot = IPInfoBot()


@bot.event
async def on_ready():
    print(f"Bot online hai: {bot.user}")


@bot.tree.command(name="ipinfo", description="Kisi IP address ki geolocation details fetch karo")
@app_commands.describe(ip="IPv4 ya IPv6 address daalo (jaise: 8.8.8.8)")
async def ipinfo(interaction: discord.Interaction, ip: str):
    try:
        parsed_ip = ipaddress.ip_address(ip.strip())
    except ValueError:
        await interaction.response.send_message(
            "Valid IPv4 ya IPv6 address daalo (jaise `8.8.8.8`).",
            ephemeral=True,
        )
        return

    await interaction.response.defer()

    url = f"https://ipwho.is/{parsed_ip}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                if resp.status != 200:
                    await interaction.followup.send(f"API error (HTTP {resp.status}). Thodi der baad try karo.")
                    return
                data = await resp.json()
    except Exception:
        await interaction.followup.send("API se data fetch karne me error aa gaya. Thodi der baad try karo.")
        return

    if not data.get("success", False):
        msg = data.get("message", "Unknown error")
        await interaction.followup.send(f"Lookup fail hua: `{msg}`")
        return

    country = data.get("country") or "N/A"
    flag_emoji = (data.get("flag") or {}).get("emoji") or ""
    country_text = f"{flag_emoji} {country}".strip()

    region = data.get("region") or "N/A"
    city = data.get("city") or "N/A"
    postal = data.get("postal") or "N/A"
    continent = data.get("continent") or "N/A"
    ip_type = data.get("type") or "N/A"
    lat = data.get("latitude")
    lon = data.get("longitude")
    isp = (data.get("connection") or {}).get("isp") or "N/A"

    if lat is not None and lon is not None:
        coords_text = f"[{lat}, {lon}](https://www.google.com/maps?q={lat},{lon})"
    else:
        coords_text = "N/A"

    embed = discord.Embed(
        title=f"🌐 IP Info for: {data.get('ip', parsed_ip)}",
        description="— Successfully fetched IP geolocation information.",
        color=0x2B2D31,
    )
    embed.add_field(name="• 🏳️ Country", value=f"> • {country_text}", inline=False)
    embed.add_field(name="• 📍 Region", value=f"> • {region}", inline=False)
    embed.add_field(name="• 🏙️ City", value=f"> • {city}", inline=False)
    embed.add_field(name="• 📮 Postal", value=f"> • {postal}", inline=False)
    embed.add_field(name="• 🌍 Continent", value=f"> • {continent}", inline=False)
    embed.add_field(name="• 📡 Type", value=f"> • {ip_type}", inline=False)
    embed.add_field(name="• 🗺️ Coordinates", value=f"> • {coords_text}", inline=False)
    embed.add_field(name="• 🔌 Connection", value=f"> • **ISP:** {isp}", inline=False)

    await interaction.followup.send(embed=embed)


async def start_health_server():
    app = web.Application()

    async def handle_health(request):
        return web.Response(text="Bot is running!")

    app.router.add_get("/", handle_health)
    app.router.add_get("/healthz", handle_health)

    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.environ.get("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    print(f"Health server running on 0.0.0.0:{port}")
    return runner


async def main():
    runner = await start_health_server()
    try:
        async with bot:
            await bot.start(TOKEN)
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    if not TOKEN:
        raise RuntimeError("DISCORD_TOKEN environment variable set nahi hai!")
    asyncio.run(main())