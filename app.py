import asyncio
import random
import discord
import os
import uuid
from discord.ext import commands
from discord import app_commands
from datetime import datetime, timedelta
from playwright.async_api import async_playwright, Frame

# ─── FILL THIS IN ─────────────────────────────────────────────────────────────
# These securely read from your Railway Variables
BOT_TOKEN = os.getenv("DISCORD_TOKEN")
OWNER_ID = int(os.getenv("OWNER_ID", 1213584764158615674)) # Fallback to your ID
# ──────────────────────────────────────────────────────────────────────────────

KEY_FILE = "keys.txt"
URL = "https://customerservices.mcdonalds.co.uk/hc/en-gb/articles/360019681978-Customer-Services"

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

# ─── KEY DATABASE ─────────────────────────────────────────────────────────────
def load_keys():
    if not os.path.exists(KEY_FILE):
        return []
    with open(KEY_FILE, "r") as f:
        return f.read().splitlines()

def save_key(key):
    with open(KEY_FILE, "a") as f:
        f.write(f"{key}\n")

def remove_key(key):
    keys = load_keys()
    if key in keys:
        keys.remove(key)
        with open(KEY_FILE, "w") as f:
            f.write("\n".join(keys))
        return True
    return False

# ─── PLAYWRIGHT AUTOMATION HELPERS ────────────────────────────────────────────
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
    hour = random.randint(10, 20)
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
            context = await browser.new_context()
            page    = await context.new_page()

            # FIXED: Changed wait_until to domcontentloaded and increased timeout
            await page.goto(URL, wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(3)

            try:
                await page.evaluate("() => { if(window.$zopim) window.$zopim.livechat.window.show(); }")
            except Exception:
                pass
            await asyncio.sleep(2)

            chat = await get_chat_frame(page)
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

# ─── DISCORD UI (MODALS & BUTTONS) ────────────────────────────────────────────

class KeyModal(discord.ui.Modal, title='Redeem Key'):
    key_input = discord.ui.TextInput(
        label='Enter your Access Key',
        style=discord.TextStyle.short,
        placeholder='XXXX-XXXX-XXXX',
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        entered_key = self.key_input.value.strip()
        keys = load_keys()
        
        if entered_key in keys:
            remove_key(entered_key)
            await interaction.response.send_message("✅ Key accepted! You can now click 'Send Complaint'.", ephemeral=True)
        else:
            await interaction.response.send_message("❌ Invalid or already used key. Please contact the admin.", ephemeral=True)

class EmailModal(discord.ui.Modal, title='Send McDonald\'s Complaint'):
    email = discord.ui.TextInput(
        label='Email Address',
        style=discord.TextStyle.short,
        placeholder='Type your email here...',
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.send_message(f"🍟 Firing complaint to McDonald's — replies go to `{self.email.value}`\nThis will take about 30-60 seconds, hang tight...", ephemeral=True)
        
        result = await run_complaint(self.email.value)
        
        await interaction.followup.send(result, ephemeral=True)
        
        try:
            await interaction.user.send(f"Here is your receipt from the McDonald's bot:\n{result}")
        except discord.Forbidden:
            await interaction.followup.send("⚠️ I tried to DM you the receipt, but your DMs are closed. Please enable DMs from server members.", ephemeral=True)

class PanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None) 

    @discord.ui.button(label="Redeem Key", style=discord.ButtonStyle.blurple, emoji="🔑")
    async def redeem_key(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(KeyModal())

    @discord.ui.button(label="Send Complaint", style=discord.ButtonStyle.green, emoji="📧")
    async def send_complaint(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(EmailModal())

    @discord.ui.button(label="Generate Key (Admin)", style=discord.ButtonStyle.danger, emoji="➕")
    async def generate_key(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != OWNER_ID:
            await interaction.response.send_message("❌ Only the bot owner can generate keys.", ephemeral=True)
            return

        new_key = str(uuid.uuid4()).upper()[:14]
        new_key = f"{new_key[0:4]}-{new_key[5:9]}-{new_key[9:14]}"
        
        save_key(new_key)
        await interaction.response.send_message(f"✅ **New Key Generated:**\n`{new_key}`\n\nGive this to your client. It can only be used once.", ephemeral=True)

# ─── BOT SETUP ────────────────────────────────────────────────────────────────
intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    await bot.tree.sync()
    print(f"[+] Logged in as {bot.user}")

@bot.tree.command(name="panel", description="Spawn the complaint panel")
async def panel(interaction: discord.Interaction):
    # 1. Acknowledge immediately (this stops the 3-second timeout)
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
        color=discord.Color.dark_gold()
    )
    
    # 2. Send the panel using followup
    await interaction.followup.send(embed=embed, view=PanelView())

# Start the bot
if not BOT_TOKEN:
    print("❌ ERROR: DISCORD_TOKEN is not set in Railway Variables!")
else:
    bot.run(BOT_TOKEN)
