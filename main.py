# main.py
# Python 3.11+ | discord.py 2.x | playwright
# requirements.txt: discord.py playwright

import asyncio
import random
import discord
from discord.ext import commands
from discord import app_commands
from datetime import datetime, timedelta
from playwright.async_api import async_playwright, Frame
import os
import uuid

# ─── CONFIG ───────────────────────────────────────────────────────────────────
BOT_TOKEN = os.getenv("DISCORD_TOKEN")
OWNER_ID  = int(os.getenv("OWNER_ID", "1213584764158615674"))
KEY_FILE  = "keys.txt"
# ──────────────────────────────────────────────────────────────────────────────

URL = "https://customerservices.mcdonalds.co.uk/hc/en-gb/articles/360019681978-Customer-Services"

AUTHED_USERS: set[int] = set()

COMPLAINTS = [
    "I visited my local McDonald's yesterday and was extremely disappointed. My Coca-Cola was completely flat and totally undrinkable. This is unacceptable for a paying customer.",
    "The cheeseburger I received was soggy and falling apart. The bun was soaked through and the cheese wasn't even melted. The quality control at this restaurant is appalling.",
    "The staff member who served me was extremely rude and dismissive. They refused to help me and spoke to me in a disrespectful manner. I will not be returning.",
    "My entire meal was served stone cold. The fries were stale and the burger was freezing. The food had clearly been sitting out for a long time before being served to me.",
    "I waited over 20 minutes for a simple order at the front counter with no explanation or apology from staff. I was ignored repeatedly. This is disgraceful service.",
    "The restaurant toilets were absolutely filthy — no paper, no soap, and the floors were soaking wet. This is a serious hygiene issue that needs to be addressed immediately.",
]

LONDON_POSTCODES = [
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
    with open(KEY_FILE) as f:
        return [ln.strip() for ln in f if ln.strip()]

def save_key(key: str):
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
    h = uuid.uuid4().hex.upper()
    return f"{h[0:4]}-{h[4:8]}-{h[8:13]}"

# ─── PLAYWRIGHT ───────────────────────────────────────────────────────────────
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
    complaint = random.choice(COMPLAINTS)
    location  = random.choice(LONDON_POSTCODES)
    name      = random.choice(FAKE_NAMES)
    price     = random.choice(ORDER_PRICES)

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-gpu",
                    "--single-process",
                    "--no-zygote",
                    "--disable-setuid-sandbox",
                    "--disable-accelerated-2d-canvas",
                    "--disable-web-security",
                ],
            )
            context = await browser.new_context(
                permissions=[],
                geolocation=None,
                locale="en-GB",
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/125.0.0.0 Safari/537.36"
                ),
            )
            page = await context.new_page()
            page.on("dialog", lambda dialog: asyncio.ensure_future(dialog.dismiss()))

            await page.goto(URL, wait_until="networkidle")
            await asyncio.sleep(3)

            try:
                await page.evaluate(
                    "() => { if(window.$zopim) window.$zopim.livechat.window.show(); }"
                )
            except Exception:
                pass
            await asyncio.sleep(2)

            chat = await get_chat_frame(page)
            if not chat:
                await browser.close()
                return "❌ Chat frame not found — McDonald's may have changed their widget."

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
            f"✅ **Complaint submitted!**\n"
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
        label="Access Key",
        style=discord.TextStyle.short,
        placeholder="XXXX-XXXX-XXXXX",
        required=True,
    )

    async def on_submit(self, interaction: discord.Interaction):
        key = self.key_input.value.strip()
        if remove_key(key):
            AUTHED_USERS.add(interaction.user.id)
            await interaction.response.send_message(
                "✅ Key accepted — click **Send Complaint** to fire.", ephemeral=True
            )
        else:
            await interaction.response.send_message(
                "❌ Invalid or already used key.", ephemeral=True
            )

class EmailModal(discord.ui.Modal, title="McDonald's Complaint"):
    email = discord.ui.TextInput(
        label="Your Email Address",
        style=discord.TextStyle.short,
        placeholder="you@example.com",
        required=True,
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.send_message(
            f"🍟 Firing complaint — replies go to `{self.email.value}`\nHang tight...",
            ephemeral=True,
        )
        result = await run_complaint(self.email.value)
        await interaction.followup.send(result, ephemeral=True)

# ─── PANEL ────────────────────────────────────────────────────────────────────
class PanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Redeem Key", style=discord.ButtonStyle.blurple, emoji="🔑", custom_id="panel:redeem")
    async def redeem_key(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(KeyModal())

    @discord.ui.button(label="Send Complaint", style=discord.ButtonStyle.green, emoji="📧", custom_id="panel:complain")
    async def send_complaint(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in AUTHED_USERS:
            await interaction.response.send_message("🔑 Redeem a key first.", ephemeral=True)
            return
        await interaction.response.send_modal(EmailModal())

    @discord.ui.button(label="Generate Key (Admin)", style=discord.ButtonStyle.danger, emoji="➕", custom_id="panel:genkey")
    async def generate_key(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != OWNER_ID:
            await interaction.response.send_message("❌ Owner only.", ephemeral=True)
            return
        key = gen_key()
        save_key(key)
        await interaction.response.send_message(
            f"✅ **Key generated:**\n`{key}`\n\nOne-use.", ephemeral=True
        )

# ─── BOT ──────────────────────────────────────────────────────────────────────
intents = discord.Intents.default()
bot  = commands.Bot(command_prefix="!", intents=intents)
tree = bot.tree

@bot.event
async def on_ready():
    bot.add_view(PanelView())
    await tree.sync()
    print(f"[+] {bot.user} ready")

@tree.command(name="panel", description="Spawn the McDonald's complaint panel")
async def panel(interaction: discord.Interaction):
    embed = discord.Embed(
        title="🍔 McDonald's UK — Complaint Tool",
        description=(
            "🔑 **Redeem Key** — activate your access\n"
            "📧 **Send Complaint** — fire a complaint to McDonald's UK\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "*Admin buttons below — only the owner can use them.*"
        ),
        color=discord.Color.dark_gold(),
    )
    await interaction.response.send_message(embed=embed, view=PanelView())

if not BOT_TOKEN:
    raise RuntimeError("DISCORD_TOKEN env var not set.")

bot.run(BOT_TOKEN)
