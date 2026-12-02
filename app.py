# Python 3.11+ | app.py | discord.py 2.x | requests
# Runtime: Railway — env vars: DISCORD_TOKEN, OWNER_ID

import sys
import asyncio
import random
import os
import uuid
import requests
from datetime import datetime, timedelta

import discord
from discord.ext import commands

# ─── CONFIG ───────────────────────────────────────────────────────────────────
BOT_TOKEN = os.getenv("DISCORD_TOKEN")
OWNER_ID  = int(os.getenv("OWNER_ID", "1213584764158615674"))
KEY_FILE  = "keys.txt"

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/125.0.0.0 Safari/537.36"
)

ZENDESK_SUBDOMAIN = "customerservices-mcdonalds"  # FILL: verify from network tab on the page
ZENDESK_FORM_ID   = "360019681978"                 # FILL: verify — currently pulled from the article URL
# endpoint shape: https://{ZENDESK_SUBDOMAIN}.zendesk.com/api/v2/requests.json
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


# ─── ZENDESK REQUEST HELPER ───────────────────────────────────────────────────

def build_body(complaint: str, location: str, name: str, price: str, email: str) -> dict:
    """
    Zendesk /api/v2/requests.json payload.
    requester.name + requester.email populate the ticket submitter.
    custom_fields list maps field IDs to values — IDs below are placeholders.
    FILL: open DevTools → Network → submit the real form once → copy the JSON body.
    The field IDs will be 7–10 digit integers specific to this Zendesk instance.
    """
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%d/%m/%Y")
    hour      = random.randint(10, 20)
    minute    = random.choice(["00", "15", "30", "45"])
    visit_time = f"{hour:02d}:{minute}"

    first, *rest = name.split()
    last = " ".join(rest) if rest else first

    return {
        "request": {
            "requester": {
                "name":  name,
                "email": email,
            },
            "subject": "Customer Complaint",
            "comment": {
                "body": (
                    f"{complaint}\n\n"
                    f"Location (postcode): {location}\n"
                    f"Order value: {price}\n"
                    f"Visit date: {yesterday} at {visit_time}\n"
                    f"Order type: Instore — Front Counter"
                )
            },
            "ticket_form_id": ZENDESK_FORM_ID,
            "custom_fields": [
                # FILL: replace 0000000 with real field IDs from DevTools
                {"id": 0000001, "value": location},
                {"id": 0000002, "value": price},
                {"id": 0000003, "value": yesterday},
                {"id": 0000004, "value": visit_time},
                {"id": 0000005, "value": "instore"},
                {"id": 0000006, "value": "front_counter"},
                {"id": 0000007, "value": first},
                {"id": 0000008, "value": last},
            ],
        }
    }


def _get_csrf_token(session: requests.Session) -> str | None:
    """
    Pull the Zendesk CSRF token from the help-centre page.
    Zendesk embeds it as <meta name="csrf-token" content="..."> or
    sets it in a cookie named _zendesk_csrf_token.
    Returns the token string or None if not found.
    """
    try:
        r = session.get(
            f"https://{ZENDESK_SUBDOMAIN}.zendesk.com/hc/en-gb",
            headers={"User-Agent": UA},
            timeout=15,
        )
        # cookie path (most common on modern Zendesk)
        token = session.cookies.get("_zendesk_csrf_token")
        if token:
            return token
        # meta-tag fallback
        import re
        m = re.search(r'<meta name="csrf-token"\s+content="([^"]+)"', r.text)
        if m:
            return m.group(1)
    except Exception as e:
        print(f"[csrf] {e}")
    return None


async def run_complaint(email: str) -> str:
    complaint = random.choice(COMPLAINTS)
    location  = random.choice(LONDON_POSTCODES)
    name      = random.choice(FAKE_NAMES)
    price     = random.choice(ORDER_PRICES)

    loop = asyncio.get_event_loop()
    result = await loop.run_in_executor(None, _submit_complaint,
                                        email, complaint, location, name, price)
    return result


def _submit_complaint(
    email: str,
    complaint: str,
    location: str,
    name: str,
    price: str,
) -> str:
    """
    Synchronous worker — runs in a thread via run_in_executor.
    1. Opens a session to pick up cookies + CSRF token.
    2. POSTs to the Zendesk requests endpoint.
    """
    session = requests.Session()
    session.headers.update({
        "User-Agent":   UA,
        "Accept":       "application/json",
        "Content-Type": "application/json",
        "Referer":      f"https://{ZENDESK_SUBDOMAIN}.zendesk.com/hc/en-gb",
        "Origin":       f"https://{ZENDESK_SUBDOMAIN}.zendesk.com",
    })

    csrf = _get_csrf_token(session)
    if csrf:
        session.headers["X-CSRF-Token"] = csrf

    payload = build_body(complaint, location, name, price, email)
    endpoint = f"https://{ZENDESK_SUBDOMAIN}.zendesk.com/api/v2/requests.json"

    try:
        r = session.post(endpoint, json=payload, timeout=30)
        r.raise_for_status()
        data     = r.json()
        req_id   = data.get("request", {}).get("id", "unknown")
        req_url  = data.get("request", {}).get("url", "")
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%d/%m/%Y")
        return (
            f"✅ **Complaint submitted!**\n"
            f"```\n"
            f"Ticket   : #{req_id}\n"
            f"Name     : {name}\n"
            f"Location : {location}\n"
            f"Price    : {price}\n"
            f"Email    : {email}\n"
            f"Date     : {yesterday}\n"
            f"Complaint: {complaint[:80]}...\n"
            f"```"
        )
    except requests.HTTPError as e:
        return f"❌ HTTP {e.response.status_code}: `{e.response.text[:300]}`"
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
            f"Hang tight, 5–10 seconds...",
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
