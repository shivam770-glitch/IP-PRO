import asyncio
import ipaddress
import os
import re
import aiohttp
from aiohttp import web
import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()
TOKEN = (os.getenv("DISCORD_TOKEN") or "").strip()
GUILD_ID = (os.getenv("GUILD_ID") or "").strip()

COUNTRY_NAMES = {
    "IN": "India", "US": "United States", "GB": "United Kingdom", "CA": "Canada",
    "AU": "Australia", "DE": "Germany", "FR": "France", "JP": "Japan",
    "SG": "Singapore", "NL": "Netherlands", "BR": "Brazil", "RU": "Russia",
    "AE": "United Arab Emirates", "PK": "Pakistan", "BD": "Bangladesh", "NP": "Nepal",
    "LK": "Sri Lanka", "ID": "Indonesia", "MY": "Malaysia", "PH": "Philippines",
    "KR": "South Korea", "CN": "China", "HK": "Hong Kong", "IT": "Italy",
    "ES": "Spain", "SE": "Sweden", "CH": "Switzerland", "PL": "Poland",
}


def country_code_to_flag(code: str) -> str:
    if not code or len(code) != 2 or not code.isalpha():
        return ""
    return "".join(chr(127397 + ord(ch)) for ch in code.upper())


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

    ipinfo_token = (os.getenv("IPINFO_TOKEN") or "").strip()
    if not ipinfo_token:
        await interaction.response.send_message(
            "IPINFO_TOKEN Render Environment Variables me set nahi hai.",
            ephemeral=True,
        )
        return

    await interaction.response.defer()

    url = f"https://ipinfo.io/{parsed_ip}/json"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                url,
                params={"token": ipinfo_token},
                headers={"Accept": "application/json"},
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                if resp.status in (401, 403):
                    await interaction.followup.send(
                        "Invalid IPINFO_TOKEN. Render Environment me token check karke redeploy karo."
                    )
                    return
                if resp.status != 200:
                    await interaction.followup.send(
                        f"API error (HTTP {resp.status}). Thodi der baad try karo."
                    )
                    return
                data = await resp.json()
    except Exception:
        await interaction.followup.send(
            "API se data fetch karne me error aa gaya. Thodi der baad try karo."
        )
        return

    if data.get("bogon"):
        await interaction.followup.send(
            "Ye private ya reserved IP address hai (public location nahi hai)."
        )
        return

    country_code = (data.get("country") or "").upper()
    flag_emoji = country_code_to_flag(country_code)
    country_name = COUNTRY_NAMES.get(country_code, country_code) if country_code else "N/A"
    country_text = f"{flag_emoji} {country_name}".strip()

    region = data.get("region") or "N/A"
    city = data.get("city") or "N/A"
    postal = data.get("postal") or "N/A"
    timezone = data.get("timezone") or "N/A"
    ip_type = f"IPv{parsed_ip.version}"

    org = data.get("org") or ""
    isp = re.sub(r"^AS\d+\s+", "", org, flags=re.IGNORECASE).strip() or "N/A"

    loc_raw = data.get("loc") or ""
    if "," in loc_raw:
        lat, lon = (part.strip() for part in loc_raw.split(",", 1))
        coords_text = (
            f"[{lat}, {lon}](https://www.google.com/maps?q={lat},{lon})"
            if lat and lon
            else "N/A"
        )
    else:
        coords_text = "N/A"

    embed = discord.Embed(
        title=f"🌐 IP Info for: {data.get('ip', str(parsed_ip))}",
        description="— Successfully fetched IP geolocation information.",
        color=0x2B2D31,
    )
    embed.add_field(name="• 🏳️ Country", value=f"> • {country_text}", inline=False)
    embed.add_field(name="• 📍 Region", value=f"> • {region}", inline=False)
    embed.add_field(name="• 🏙️ City", value=f"> • {city}", inline=False)
    embed.add_field(name="• 📮 Postal", value=f"> • {postal}", inline=False)
    embed.add_field(name="• 🕒 Timezone", value=f"> • {timezone}", inline=False)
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
