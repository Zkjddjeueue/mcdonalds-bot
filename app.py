# Python 3.11+ | app.py | discord.py 2.x
# Runtime: Railway — env vars: DISCORD_TOKEN, OWNER_ID
# No playwright, no Chromium — posts directly to McDonald's UK Zendesk API

import asyncio
import random
import os
import uuid
import httpx

import discord
from discord.ext import commands

# ─── CONFIG ───────────────────────────────────────────────────────────────────
BOT_TOKEN      = os.getenv("DISCORD_TOKEN")
OWNER_ID       = int(os.getenv("OWNER_ID", "1213584764158615674"))
KEY_FILE       = "keys.txt"

# McDonald's UK Zendesk subdomain — confirmed from their chat widget stack

ZENDESK_DOMAIN = "mcdonalds-uk.zendesk.com"

REQUESTS_URL   = f"https://{ZENDESK_DOMAIN}/api/v2/requests.json"
# ──────────────────────────────────────────────────────────────────────────────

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


# ─── COMPLAINT RUNNER ─────────────────────────────────────────────────────────

async def run_complaint(email: str) -> str:
    complaint = random.choice(COMPLAINTS)
    location  = random.choice(LONDON_POSTCODES)
    name      = random.choice(FAKE_NAMES)
    price     = random.choice(ORDER_PRICES)

    subject = f"Customer Complaint — {location}"
    body    = (
        f"{complaint}\n\n"
        f"Location: {location}\n"
        f"Order value: {price}\n"
        f"Name: {name}\n"
    )

    payload = {
        "request": {
            "subject": subject,
            "comment": {"body": body},
            "requester": {"name": name, "email": email},
        }
    }

    headers = {
        "Content-Type": "application/json",
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/125.0.0.0 Safari/537.36"
        ),
    }

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(REQUESTS_URL, json=payload, headers=headers)

        if resp.status_code in (200, 201):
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
        else:
            return (
                f"❌ Submission failed: HTTP {resp.status_code}\n"
                f"```{resp.text[:300]}```"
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
            f"Hang tight...",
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
