# Python 3.11+ | app.py | discord.py 2.x
# Runtime: Railway — env vars: DISCORD_TOKEN, OWNER_ID

import asyncio
import random
import os
import uuid
import httpx
import json
from datetime import datetime, timedelta

import discord
from discord.ext import commands

BOT_TOKEN     = os.getenv("DISCORD_TOKEN")
OWNER_ID      = int(os.getenv("OWNER_ID", "1213584764158615674"))
KEY_FILE      = "keys.json"
COOLDOWN_FILE = "cooldowns.json"
COOLDOWN_SEC  = 14400  # 4 hours

ZENDESK_CANDIDATES = [
    "ventrica.zendesk.com",
    "mcdonaldsuk.zendesk.com",
    "mcdonalds-uk.zendesk.com",
    "mcdonalds.zendesk.com",
]
REQUESTS_URL: str = ""

AUTHED_USERS: set[int] = set()

COMPLAINTS = [
    "I visited my local McDonald's yesterday and ordered a cheeseburger which was completely cold and clearly had been sitting out for a long time. The cheese was not melted and the bun was soggy. This is unacceptable and I expect an urgent response.",
    "The fries I received were stale, cold and completely inedible. They had clearly not been freshly cooked. I paid full price for food that was not fit to serve and I expect a full refund.",
    "I ordered chicken wings which were undercooked and cold in the middle. This is a serious food quality issue and I am extremely concerned about the safety of the food being served. I expect this to be escalated immediately.",
    "My cheeseburger arrived with the wrong toppings despite my order being clearly placed. When I raised this I was told nothing could be done. The food quality was also poor — cold and unappetising. I expect a response.",
    "The chicken wings I ordered were dry, overcooked and had clearly been left sitting for far too long before being served. This is not the standard I expect and I want confirmation that this will be addressed.",
    "I ordered a cheeseburger meal and the fries were completely cold and limp. The burger itself was lukewarm at best. For the price charged this is completely unacceptable. I expect a full explanation and appropriate remedy.",
    "My order included chicken wings that were rubbery and cold. The fries accompanying the meal were stale and had no seasoning. I am very disappointed with the quality of food and expect this complaint to be taken seriously.",
    "The cheeseburger I received was falling apart and the ingredients were clearly not fresh. The fries were cold and had been sitting out for far too long. I expect confirmation that corrective action will be taken.",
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

HEADERS = {
    "Content-Type": "application/json",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
    ),
}

# ─── KEY STORE ────────────────────────────────────────────────────────────────

def load_keys() -> dict:
    if not os.path.exists(KEY_FILE):
        return {}
    with open(KEY_FILE) as f:
        return json.load(f)

def save_keys(data: dict) -> None:
    with open(KEY_FILE, "w") as f:
        json.dump(data, f, indent=2)

def gen_key() -> str:
    h = uuid.uuid4().hex.upper()
    return f"{h[0:4]}-{h[4:8]}-{h[8:13]}"

def create_key() -> str:
    key  = gen_key()
    keys = load_keys()
    keys[key] = {
        "used":        False,
        "redeemed_by": None,
        "redeemed_at": None,
        "expires_at":  (datetime.now() + timedelta(days=30)).isoformat(),
    }
    save_keys(keys)
    return key

def redeem_key(key: str, user_id: int) -> tuple[bool, str]:
    keys = load_keys()
    if key not in keys:
        return False, "invalid"
    k = keys[key]
    if k["used"]:
        return False, "used"
    if datetime.now() > datetime.fromisoformat(k["expires_at"]):
        return False, "expired"
    k["used"]        = True
    k["redeemed_by"] = user_id
    k["redeemed_at"] = datetime.now().isoformat()
    save_keys(keys)
    return True, "ok"

# ─── COOLDOWN ─────────────────────────────────────────────────────────────────

def load_cooldowns() -> dict:
    if not os.path.exists(COOLDOWN_FILE):
        return {}
    with open(COOLDOWN_FILE) as f:
        return json.load(f)

def save_cooldowns(data: dict) -> None:
    with open(COOLDOWN_FILE, "w") as f:
        json.dump(data, f, indent=2)

def check_cooldown(user_id: int) -> tuple[bool, str]:
    cds = load_cooldowns()
    uid = str(user_id)
    if uid not in cds:
        return False, ""
    last = datetime.fromisoformat(cds[uid])
    diff = (datetime.now() - last).total_seconds()
    if diff < COOLDOWN_SEC:
        rem     = COOLDOWN_SEC - diff
        hours   = int(rem // 3600)
        minutes = int((rem % 3600) // 60)
        return True, f"{hours}h {minutes}m"
    return False, ""

def set_cooldown(user_id: int) -> None:
    cds = load_cooldowns()
    cds[str(user_id)] = datetime.now().isoformat()
    save_cooldowns(cds)

def reset_cooldown(user_id: int) -> None:
    cds = load_cooldowns()
    cds.pop(str(user_id), None)
    save_cooldowns(cds)

# ─── ENDPOINT PROBE ───────────────────────────────────────────────────────────

async def probe_endpoint() -> str:
    test_payload = {
        "request": {
            "subject": "test",
            "comment": {"body": "test"},
            "requester": {"name": "test", "email": "test@test.com"},
        }
    }
    async with httpx.AsyncClient(timeout=10) as client:
        for domain in ZENDESK_CANDIDATES:
            url = f"https://{domain}/api/v2/requests.json"
            try:
                r = await client.post(url, json=test_payload, headers=HEADERS)
                if r.status_code in (200, 201, 401, 422):
                    print(f"[+] endpoint resolved: {url} ({r.status_code})")
                    return url
                print(f"[-] {domain} → {r.status_code}")
            except Exception as e:
                print(f"[-] {domain} → {e}")
    fallback = f"https://{ZENDESK_CANDIDATES[0]}/api/v2/requests.json"
    print(f"[!] no live endpoint found, falling back to {fallback}")
    return fallback

# ─── COMPLAINT ────────────────────────────────────────────────────────────────

async def run_complaint(email: str, user_id: int) -> str:
    global REQUESTS_URL
    if not REQUESTS_URL:
        return "❌ Endpoint not resolved yet — try again in 10 seconds."

    on_cd, remaining = check_cooldown(user_id)
    if on_cd:
        return f"⏳ Cooldown active — try again in **{remaining}**."

    complaint = random.choice(COMPLAINTS)
    location  = random.choice(LONDON_POSTCODES)
    name      = random.choice(FAKE_NAMES)
    price     = random.choice(ORDER_PRICES)

    payload = {
        "request": {
            "subject": f"Customer Complaint — {location}",
            "comment": {
                "body": (
                    f"{complaint}\n\n"
                    f"Location: {location}\n"
                    f"Order value: {price}\n"
                    f"Name: {name}\n"
                )
            },
            "requester": {"name": name, "email": email},
        }
    }

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(REQUESTS_URL, json=payload, headers=HEADERS)

        if resp.status_code in (200, 201):
            set_cooldown(user_id)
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
        success, reason = redeem_key(key, interaction.user.id)
        if success:
            AUTHED_USERS.add(interaction.user.id)
            await interaction.response.send_message(
                "✅ Key accepted — click **Send Complaint** to fire.", ephemeral=True
            )
        else:
            msg = {
                "invalid": "❌ Invalid key.",
                "used":    "❌ Key already used.",
                "expired": "❌ Key has expired.",
            }.get(reason, "❌ Unknown error.")
            await interaction.response.send_message(msg, ephemeral=True)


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
        result = await run_complaint(self.email.value, interaction.user.id)
        await interaction.followup.send(result, ephemeral=True)
        try:
            await interaction.user.send(f"McDonald's complaint receipt:\n{result}")
        except discord.Forbidden:
            pass


class ResetCooldownModal(discord.ui.Modal, title="Reset Cooldown"):
    user_id_input = discord.ui.TextInput(
        label="User ID",
        style=discord.TextStyle.short,
        placeholder="123456789012345678",
        required=True,
    )

    async def on_submit(self, interaction: discord.Interaction):
        try:
            uid = int(self.user_id_input.value.strip())
        except ValueError:
            await interaction.response.send_message("❌ Invalid user ID.", ephemeral=True)
            return
        reset_cooldown(uid)
        await interaction.response.send_message(
            f"✅ Cooldown reset for <@{uid}>.", ephemeral=True
        )

# ─── PANEL ────────────────────────────────────────────────────────────────────

class PanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Redeem Key", style=discord.ButtonStyle.blurple, emoji="🔑", custom_id="panel:redeem", row=0)
    async def redeem_key(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(KeyModal())

    @discord.ui.button(label="Send Complaint", style=discord.ButtonStyle.green, emoji="📧", custom_id="panel:complain", row=0)
    async def send_complaint(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id not in AUTHED_USERS:
            await interaction.response.send_message("🔑 Redeem a key first.", ephemeral=True)
            return
        await interaction.response.send_modal(EmailModal())

    @discord.ui.button(label="Generate Key (Admin)", style=discord.ButtonStyle.danger, emoji="➕", custom_id="panel:genkey", row=1)
    async def generate_key(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != OWNER_ID:
            await interaction.response.send_message("❌ Owner only.", ephemeral=True)
            return
        key     = create_key()
        expires = (datetime.now() + timedelta(days=30)).strftime("%d/%m/%Y")
        await interaction.response.send_message(
            f"✅ **Key generated:**\n`{key}`\n\nExpires: `{expires}` — one-use.",
            ephemeral=True,
        )

    @discord.ui.button(label="Reset Cooldown (Admin)", style=discord.ButtonStyle.danger, emoji="⏱️", custom_id="panel:resetcd", row=1)
    async def reset_cd(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != OWNER_ID:
            await interaction.response.send_message("❌ Owner only.", ephemeral=True)
            return
        await interaction.response.send_modal(ResetCooldownModal())

# ─── BOT ──────────────────────────────────────────────────────────────────────

intents = discord.Intents.default()
bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    global REQUESTS_URL
    bot.add_view(PanelView())
    await bot.tree.sync()
    REQUESTS_URL = await probe_endpoint()
    print(f"[+] {bot.user} ready — endpoint: {REQUESTS_URL}")

@bot.tree.command(name="panel", description="Spawn the McDonald's complaint panel")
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
