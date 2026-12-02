# Python 3.11+ | bot.py | discord.py 2.x + playwright async
# Fix 1: domcontentloaded + manual $zopim trigger already present — real
#         issue is networkidle was the old wait_until, now hardened further
# Fix 2: Send Complaint now requires a redeemed key per user (in-memory set,
#         swap for persistent store if Railway redeploys often)
# Fix 3: Key generation format fixed (uuid4 slice was eating a char at [4:9])

import asyncio
import random
import discord
import os
import uuid
from discord.ext import commands
from discord import app_commands
from datetime import datetime, timedelta
from playwright.async_api import async_playwright, Frame

# ─── CONFIG ───────────────────────────────────────────────────────────────────
BOT_TOKEN  = os.getenv("DISCORD_TOKEN")
OWNER_ID   = int(os.getenv("OWNER_ID", 1213584764158615674))
# ──────────────────────────────────────────────────────────────────────────────

KEY_FILE = "keys.txt"
URL = "https://customerservices.mcdonalds.co.uk/hc/en-gb/articles/360019681978-Customer-Services"

# In-memory set of users who have redeemed a key this session.
# On Railway: persists until redeploy. For durability, back with a file/db.
AUTHED_USERS: set[int] = set()

COMPLAINTS = [
    "My Coca-Cola was completely flat and tasted disgusting, totally undrinkable. Very disappointed with the drink quality I received at this restaurant.",
    "My cheeseburger was absolutely soggy and falling apart. The bun was soaked through and the cheese wasn't even melted. Terrible quality control.",
    "The staff member serving me was extremely rude and dismissive. They spoke to me in a disrespectful manner and refused to help. Unacceptable service.",
    "My entire meal was served stone cold. The fries were stale and the burger was freezing. Food had clearly been sitting out for a long time before serving.",
]

LONDON_LOCATIONS = [
    "E1 6RF", "SW1A 1AA", "EC1A 1BB", "W1A 0AX", "SE1 7PB",
    "N1 9GU", "NW1 4NP", "W2 1JB", "SE5 8QJ", "E14 5AB",
]

FAKE_NAMES = [
    "James Mitchell", "Sarah Collins", "Daniel Hughes", "Emma Watson",
    "Mohammed Ali", "Priya Sharma", "Carlos Rivera", "Yuki Tanaka",
    "Aleksander Nowak", "Fatima Hassan",
]

ORDER_PRICES = ["£3.49", "£4.99", "£5.50", "£6.75", "£7.20", "£8.99", "£9.45", "£2.99"]


# ─── KEY STORE ────────────────────────────────────────────────────────────────

def load_keys() -> list[str]:
    if not os.path.exists(KEY_FILE):
        return []
    with open(KEY_FILE, "r") as f:
        return [line for line in f.read().splitlines() if line.strip()]

def save_key(key: str) -> None:
    with open(KEY_FILE, "a") as f:
        f.write(f"{key}\n")

def remove_key(key: str) -> bool:
    keys = load_keys()
    if key not in keys:
        return False
    keys.remove(key)
    with open(KEY_FILE, "w") as f:
        f.write("\n".join(keys) + ("\n" if keys else ""))
    return True

def gen_key() -> str:
    """XXXX-XXXX-XXXXX — fixed: old code sliced [5:9] skipping index 4."""
    raw = uuid.uuid4().hex.upper()  # 32 hex chars, no dashes
    return f"{raw[0:4]}-{raw[4:8]}-{raw[8:13]}"


# ─── PLAYWRIGHT CORE ──────────────────────────────────────────────────────────

async def get_chat_frame(page):
    keywords = ["zendesk", "zopim", "chat", "widget", "livechat"]
    for frame in page.frames:
        if any(k in frame.url.lower() for k in keywords):
            return frame
    return None

async def click_text(frame: Frame, text: str, timeout: int = 15000):
    await frame.wait_for_selector(f"text={text}", timeout=timeout)
    await frame.locator(f"text={text}").first.click()
    await asyncio.sleep(1.2)

async def type_input(frame: Frame, value: str, timeout: int = 10000):
    await frame.wait_for_selector("textarea, input[type='text']", timeout=timeout)
    box = frame.locator("textarea, input[type='text']").last
    await box.click()
    await box.fill(value)
    await asyncio.sleep(0.4)
    await box.press("Enter")
    await asyncio.sleep(1.2)

async def select_yesterday(frame: Frame):
    await click_text(frame, "Select")
    await asyncio.sleep(1)
    yesterday = datetime.now() - timedelta(days=1)
    try:
        date_input = frame.locator("input[type='date']").first
        await date_input.fill(yesterday.strftime("%Y-%m-%d"))
        await asyncio.sleep(0.5)
        for label in ["OK", "Confirm", "Done", "Apply"]:
            try:
                await click_text(frame, label, timeout=3000)
                break
            except Exception:
                continue
    except Exception:
        await type_input(frame, yesterday.strftime("%d/%m/%Y"))
    hour   = random.randint(10, 20)
    minute = random.choice(["00", "15", "30", "45"])
    try:
        time_input = frame.locator("input[type='time']").first
        await time_input.fill(f"{hour:02d}:{minute}")
    except Exception:
        pass
    await asyncio.sleep(1)

async def run_complaint(email: str) -> str:
    complaint = random.choice(COMPLAINTS)[:300]
    location  = random.choice(LONDON_LOCATIONS)
    name      = random.choice(FAKE_NAMES)
    price     = random.choice(ORDER_PRICES)

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                # Spoof a real UA so McDonald's CDN doesn't serve a bot-wall
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/125.0.0.0 Safari/537.36"
                )
            )
            page = await context.new_page()

            # domcontentloaded is fast; we then wait for the chat script manually.
            # networkidle on McD's page hits 30 s because of analytics pings — that
            # was the original crash. domcontentloaded + explicit sleep is stable.
            await page.goto(URL, wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(4)  # let $zopim / Zendesk chat widget bootstrap

            # Prod the widget open in case it's minimised
            try:
                await page.evaluate(
                    "() => { if(window.$zopim) window.$zopim.livechat.window.show(); }"
                )
            except Exception:
                pass
            await asyncio.sleep(2)

            # Poll for chat frame — widget can take a moment to inject its iframe
            chat = None
            for _ in range(6):
                chat = await get_chat_frame(page)
                if chat:
                    break
                await asyncio.sleep(2)

            if not chat:
                await browser.close()
                return "❌ Chat frame not found — McDonald's widget may have changed."

            await click_text(chat, "My Order")
            await click_text(chat, "Yes")
            await type_input(chat, complaint)
            await click_text(chat, "Don't have")
            await click_text(chat, "No")
            await type_input(chat, location)

            await asyncio.sleep(2)
            try:
                await chat.locator("button, [role='button']").nth(0).click()
                await asyncio.sleep(1.2)
            except Exception:
                pass

            await click_text(chat, "Instore")
            await click_text(chat, "Front Counter")
            await type_input(chat, price)
            await select_yesterday(chat)
            await type_input(chat, name)
            await type_input(chat, email)

            await asyncio.sleep(3)
            await browser.close()

        return (
            f"✅ **Complaint submitted to McDonald's!**\n"
            f"```\n"
            f"Name     : {name}\n"
            f"Location : {location}\n"
            f"Price    : {price}\n"
            f"Email    : {email}\n"
            f"Complaint: {complaint[:80]}...\n"
            f"```"
        )
    except Exception as e:
        return f"❌ Run failed: `{e}`"


# ─── MODALS ───────────────────────────────────────────────────────────────────

class KeyModal(discord.ui.Modal, title="Redeem Key"):
    key_input = discord.ui.TextInput(
        label="Enter your Access Key",
        style=discord.TextStyle.short,
        placeholder="XXXX-XXXX-XXXXX",
        required=True,
    )

    async def on_submit(self, interaction: discord.Interaction):
        entered = self.key_input.value.strip()
        if remove_key(entered):
            AUTHED_USERS.add(interaction.user.id)
            await interaction.response.send_message(
                "✅ Key accepted! Click **Send Complaint** to fire.", ephemeral=True
            )
        else:
            await interaction.response.send_message(
                "❌ Invalid or already used key. Contact the admin.", ephemeral=True
            )


class EmailModal(discord.ui.Modal, title="Send McDonald's Complaint"):
    email = discord.ui.TextInput(
        label="Email Address",
        style=discord.TextStyle.short,
        placeholder="your@email.com",
        required=True,
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            f"🍟 Firing complaint to McDonald's — replies go to `{self.email.value}`\n"
            f"This will take about 30-60 seconds, hang tight...",
            ephemeral=True,
        )
        result = await run_complaint(self.email.value)
        await interaction.followup.send(result, ephemeral=True)
        try:
            await interaction.user.send(
                f"Here is your receipt from the McDonald's bot:\n{result}"
            )
        except discord.Forbidden:
            await interaction.followup.send(
                "⚠️ DMs are closed — enable DMs from server members to get your receipt.",
                ephemeral=True,
            )


# ─── VIEW ─────────────────────────────────────────────────────────────────────

class PanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Redeem Key", style=discord.ButtonStyle.blurple, emoji="🔑")
    async def redeem_key(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(KeyModal())

    @discord.ui.button(label="Send Complaint", style=discord.ButtonStyle.green, emoji="📧")
    async def send_complaint(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Key-gate: user must have redeemed a key this session
        if interaction.user.id not in AUTHED_USERS:
            await interaction.response.send_message(
                "🔑 Redeem a key first before sending a complaint.", ephemeral=True
            )
            return
        await interaction.response.send_modal(EmailModal())

    @discord.ui.button(label="Generate Key (Admin)", style=discord.ButtonStyle.danger, emoji="➕")
    async def generate_key(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != OWNER_ID:
            await interaction.response.send_message(
                "❌ Owner only.", ephemeral=True
            )
            return
        key = gen_key()
        save_key(key)
        await interaction.response.send_message(
            f"✅ **New Key Generated:**\n`{key}`\n\nOne-use. Give it to your client.",
            ephemeral=True,
        )


# ─── BOT ──────────────────────────────────────────────────────────────────────

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    await bot.tree.sync()
    print(f"[+] {bot.user} online")

@bot.tree.command(name="panel", description="Spawn the complaint panel")
async def panel(interaction: discord.Interaction):
    await interaction.response.defer()
    embed = discord.Embed(
        title="🍔 McDonald's UK — Complaint Tool",
        description=(
            "🔑 **Redeem Key** — activate your access with a key\n"
            "📧 **Send Complaint** — fire an auto-written complaint to McDonald's UK\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "*Admin buttons below are visible to all — only the admin can use them.*\n\n"
            "**McDonald's UK Complaint Bot**"
        ),
        color=discord.Color.dark_gold(),
    )
    await interaction.followup.send(embed=embed, view=PanelView())

if not BOT_TOKEN:
    print("❌ ERROR: DISCORD_TOKEN not set.")
else:
    bot.run(BOT_TOKEN)
