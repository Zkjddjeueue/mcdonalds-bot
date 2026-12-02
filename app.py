# Python 3.11+ | app.py | discord.py 2.x | playwright async
# Runtime: Railway — env vars: DISCORD_TOKEN, OWNER_ID

import subprocess
import sys
import asyncio
import random
import os
import uuid
from datetime import datetime, timedelta

import discord
from discord.ext import commands
from playwright.async_api import async_playwright, Frame

# ─── RUNTIME CHROMIUM INSTALL ─────────────────────────────────────────────────
# Railway doesn't honour playwright install in Dockerfile — do it here instead.
def ensure_chromium():
    try:
        import playwright.async_api  # noqa: already imported above
        browser_path = os.path.expanduser("~/.cache/ms-playwright")
        if not os.path.exists(browser_path) or not any(
            "chromium" in d for d in os.listdir(browser_path)
        ) if os.path.exists(browser_path) else True:
            raise FileNotFoundError
    except Exception:
        print("[startup] Chromium not found — installing...")
        subprocess.run(
            [sys.executable, "-m", "playwright", "install", "chromium"],
            check=True
        )
        print("[startup] Chromium ready.")

ensure_chromium()

# ─── CONFIG ───────────────────────────────────────────────────────────────────
BOT_TOKEN = os.getenv("DISCORD_TOKEN")
OWNER_ID  = int(os.getenv("OWNER_ID", "1213584764158615674"))
KEY_FILE  = "keys.txt"
URL       = (
    "https://customerservices.mcdonalds.co.uk/hc/en-gb"
    "/articles/360019681978-Customer-Services"
)
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/125.0.0.0 Safari/537.36"
)
# ──────────────────────────────────────────────────────────────────────────────

AUTHED_USERS: set[int] = set()

COMPLAINTS = [
    "My Coca-Cola was completely flat and tasted disgusting — totally undrinkable. Very disappointed with the drink quality.",
    "My cheeseburger was absolutely soggy and falling apart. The bun was soaked through and the cheese wasn't even melted. Terrible quality control.",
    "The staff member serving me was extremely rude and dismissive. They refused to help and spoke to me in a disrespectful manner. Unacceptable.",
    "My entire meal was served stone cold. The fries were stale and the burger was freezing — food had clearly been sitting out for a long time.",
    "I waited over 20 minutes for a simple order at the counter with no explanation or apology. Staff ignored me repeatedly. Disgraceful service.",
    "The toilets were absolutely filthy — no paper, no soap, floors soaking wet. A serious hygiene issue that needs addressing immediately.",
]

LONDON_POSTCODES = [
    "E1 6RF", "SW1A 1AA", "EC1A 1BB", "W1A 0AX", "SE1 7PB",
    "N1 9GU", "NW1 4NP", "W2 1JB", "SE5 8QJ", "E14 5AB",
    "EC2A 4BX", "W8 4PT", "NW3 2RR", "SW7 2AZ", "E3 3ND",
]

FAKE_NAMES = [
    "James Mitchell", "Sarah Collins", "Daniel Hughes", "Emma Watson",
    "Mohammed Ali", "Priya Sharma", "Carlos Rivera", "Yuki Tanaka",
    "Aleksander Nowak", "Fatima Hassan", "Liam O'Brien", "Chloe Bennett",
]

ORDER_PRICES = [
    "£3.49", "£4.99", "£5.50", "£6.75", "£7.20",
    "£8.99", "£9.45", "£2.99", "£11.49", "£6.20",
]


# ─── KEY STORE ────────────────────────────────────────────────────────────────

def load_keys() -> list[str]:
    if not os.path.exists(KEY_FILE):
        return []
    with open(KEY_FILE, "r") as f:
        return [ln.strip() for ln in f if ln.strip()]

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
    h = uuid.uuid4().hex.upper()
    return f"{h[0:4]}-{h[4:8]}-{h[8:13]}"


# ─── PLAYWRIGHT HELPERS ───────────────────────────────────────────────────────

async def get_chat_frame(page):
    keywords = [
        "zendesk", "zopim", "chat", "widget", "livechat",
        "ekr.zdassets", "static.zdassets", "v2.zopim",
        "mcdonalds", "freshchat", "intercom", "tawk",
    ]
    print("[frames]")
    for frame in page.frames:
        print(f"  {frame.url}")
        if any(k in frame.url.lower() for k in keywords):
            return frame
    frames = [
        f for f in page.frames
        if f.url not in ("", "about:blank") and f != page.main_frame
    ]
    if frames:
        print(f"[fallback frame] {frames[0].url}")
        return frames[0]
    return None

async def dump_frame_text(frame: Frame):
    try:
        buttons = await frame.locator("button, [role='button'], [role='option']").all()
        texts = []
        for b in buttons:
            t = (await b.inner_text()).strip()
            if t:
                texts.append(t)
        print(f"[frame buttons] {texts}")
        all_text = await frame.locator("*").all_inner_texts()
        flat = [t.strip() for t in all_text if t.strip()][:40]
        print(f"[frame text] {flat}")
    except Exception as e:
        print(f"[dump error] {e}")

async def click_any(frame: Frame, *candidates: str, timeout: int = 15000):
    for text in candidates:
        try:
            loc = frame.locator(f"text={text}")
            await loc.first.wait_for(state="visible", timeout=3000)
            await loc.first.click()
            await asyncio.sleep(1.2)
            print(f"[clicked] '{text}'")
            return text
        except Exception:
            continue
    await dump_frame_text(frame)
    raise Exception(f"None of {candidates} found in frame")

async def type_input(frame: Frame, value: str, timeout: int = 10000):
    await frame.wait_for_selector("textarea, input[type='text']", timeout=timeout)
    box = frame.locator("textarea, input[type='text']").last
    await box.click()
    await box.fill(value)
    await asyncio.sleep(0.4)
    await box.press("Enter")
    await asyncio.sleep(1.2)

async def select_yesterday(frame: Frame):
    await click_any(frame, "Select", "Choose date", "Pick a date", "Date")
    await asyncio.sleep(1)
    yesterday = datetime.now() - timedelta(days=1)
    try:
        date_input = frame.locator("input[type='date']").first
        await date_input.fill(yesterday.strftime("%Y-%m-%d"))
        await asyncio.sleep(0.5)
        for label in ["OK", "Confirm", "Done", "Apply"]:
            try:
                await click_any(frame, label, timeout=3000)
                break
            except Exception:
                continue
    except Exception:
        await type_input(frame, yesterday.strftime("%d/%m/%Y"))
    hour   = random.randint(10, 20)
    minute = random.choice(["00", "15", "30", "45"])
    try:
        await frame.locator("input[type='time']").first.fill(f"{hour:02d}:{minute}")
    except Exception:
        pass
    await asyncio.sleep(1)


# ─── COMPLAINT RUNNER ─────────────────────────────────────────────────────────

async def run_complaint(email: str) -> str:
    complaint = random.choice(COMPLAINTS)
    location  = random.choice(LONDON_POSTCODES)
    name      = random.choice(FAKE_NAMES)
    price     = random.choice(ORDER_PRICES)

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(user_agent=UA)
            page    = await context.new_page()

            await page.goto(URL, wait_until="domcontentloaded", timeout=60000)
            await asyncio.sleep(5)

            try:
                await page.evaluate("""() => {
                    if (window.$zopim) window.$zopim.livechat.window.show();
                    if (window.zE) {
                        try { zE('webWidget', 'open'); } catch(e) {}
                        try { zE('messenger', 'open'); } catch(e) {}
                    }
                }""")
            except Exception:
                pass
            await asyncio.sleep(3)

            chat = None
            for attempt in range(10):
                chat = await get_chat_frame(page)
                if chat:
                    print(f"[chat found] attempt {attempt + 1}: {chat.url}")
                    break
                await asyncio.sleep(2)

            if not chat:
                try:
                    snippet = await page.content()
                    print("[page html snippet]", snippet[:2000])
                except Exception:
                    pass
                await browser.close()
                return "❌ Chat frame not found — check Railway logs."

            await dump_frame_text(chat)

            await click_any(chat,
                "My Order", "Order", "I have a complaint about my order",
                "Food & Drink", "Food", "Complaint"
            )
            await click_any(chat, "Yes", "I have a receipt", "Receipt")
            await type_input(chat, complaint)
            await click_any(chat,
                "Don't have", "I don't have one", "No receipt",
                "Don't have receipt", "Skip"
            )
            await click_any(chat, "No", "No order number", "I don't have it")
            await type_input(chat, location)

            await asyncio.sleep(2)
            try:
                await chat.locator("button, [role='button']").nth(0).click()
                await asyncio.sleep(1.2)
            except Exception:
                pass

            await click_any(chat, "Instore", "In store", "In-store", "Restaurant")
            await click_any(chat,
                "Front Counter", "Counter", "Till", "Walk in", "Walk-in"
            )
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
                "❌ Invalid or already used key. Contact the admin.", ephemeral=True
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
            f"🍟 Firing complaint to McDonald's — replies go to `{self.email.value}`\n"
            f"Hang tight, 30–60 seconds...",
            ephemeral=True,
        )
        result = await run_complaint(self.email.value)
        await interaction.followup.send(result, ephemeral=True)
        try:
            await interaction.user.send(f"McDonald's complaint receipt:\n{result}")
        except discord.Forbidden:
            await interaction.followup.send(
                "⚠️ DMs closed — enable DMs from server members to receive your receipt.",
                ephemeral=True,
            )


# ─── PANEL VIEW ───────────────────────────────────────────────────────────────

class PanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Redeem Key", style=discord.ButtonStyle.blurple, emoji="🔑")
    async def redeem_key(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(KeyModal())

    @discord.ui.button(label="Send Complaint", style=discord.ButtonStyle.green, emoji="📧")
    async def send_complaint(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in AUTHED_USERS:
            await interaction.response.send_message(
                "🔑 Redeem a key first.", ephemeral=True
            )
            return
        await interaction.response.send_modal(EmailModal())

    @discord.ui.button(label="Generate Key (Admin)", style=discord.ButtonStyle.danger, emoji="➕")
    async def generate_key(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != OWNER_ID:
            await interaction.response.send_message("❌ Owner only.", ephemeral=True)
            return
        key = gen_key()
        save_key(key)
        await interaction.response.send_message(
            f"✅ **Key generated:**\n`{key}`\n\nOne-use. Send to your client.",
            ephemeral=True,
        )


# ─── BOT ──────────────────────────────────────────────────────────────────────

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    await bot.tree.sync()
    print(f"[+] {bot.user} ready")

@bot.tree.command(name="panel", description="Spawn the McDonald's complaint panel")
async def panel(interaction: discord.Interaction):
    await interaction.response.defer()
    embed = discord.Embed(
        title="🍔 McDonald's UK — Complaint Tool",
        description=(
            "🔑 **Redeem Key** — activate your access\n"
            "📧 **Send Complaint** — fire a complaint to McDonald's UK\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
            "*Admin buttons below are visible to all — only the admin can use them.*\n\n"
            "**McDonald's UK Complaint Bot**"
        ),
        color=discord.Color.dark_gold(),
    )
    await interaction.followup.send(embed=embed, view=PanelView())


# ─── ENTRY ────────────────────────────────────────────────────────────────────

if not BOT_TOKEN:
    raise RuntimeError("DISCORD_TOKEN env var not set.")

bot.run(BOT_TOKEN)
