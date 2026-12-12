# -*- coding: utf-8 -*-
# ==============================================================================
#  SABBIR XYZ GLORY — Telegram Bot (Full Integration)
# ==============================================================================

import asyncio
import json
import os
import sys
import time
from datetime import datetime
from typing import Optional

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandStart, CommandObject
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
)
from aiogram.client.default import DefaultBotProperties
from aiogram.exceptions import TelegramBadRequest
from aiohttp import web

# Import main app (app.py তোমার রিপোজিটরিতে থাকতে হবে)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app as sami

# ==================== CONFIGURATION ====================
TG_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
ADMIN_IDS = {int(x) for x in os.environ.get("TELEGRAM_ADMIN_IDS", "").split(",") if x.strip().isdigit()}

# চ্যানেল সেটআপ (Render Environment থেকে নিবে)
_FORCE_RAW = os.environ.get("FORCE_CHANNELS", "").strip()
FORCE_CHANNELS = [c.strip() for c in _FORCE_RAW.split(",") if c.strip()]

_FORCE_NAMES_RAW = os.environ.get("FORCE_CHANNEL_NAMES", "").strip()
FORCE_CHANNEL_NAMES = [n.strip() for n in _FORCE_NAMES_RAW.split(",") if n.strip()]

_FORCE_LINKS_RAW = os.environ.get("FORCE_CHANNEL_LINKS", "").strip()
FORCE_CHANNEL_LINKS = [l.strip() for l in _FORCE_LINKS_RAW.split(",") if l.strip()]

LAUNCH_COST = int(os.environ.get("LAUNCH_COST", "5"))
REFER_BONUS = int(os.environ.get("REFER_BONUS", "1"))
STARTING_CREDITS = int(os.environ.get("STARTING_CREDITS", "20"))
BOTS_PER_LAUNCH = int(os.environ.get("BOTS_PER_LAUNCH", "4"))

DB_FILE = os.path.join(sami.CURRENT_DIR, "telegram_users.json")
_user_states = {}

# ==================== DATABASE ====================
def load_db() -> dict:
    if not os.path.exists(DB_FILE):
        return {"users": {}}
    try:
        with open(DB_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return {"users": {}}

def save_db(db: dict):
    with open(DB_FILE, "w", encoding="utf-8") as f:
        json.dump(db, f, indent=2, ensure_ascii=False)

def get_user(db: dict, user_id: int) -> dict:
    uid = str(user_id)
    if uid not in db["users"]:
        db["users"][uid] = {
            "id": user_id, "username": "", "first_name": "",
            "credits": STARTING_CREDITS, "referred_by": None,
            "referrals": [], "banned": False, "joined_at": time.time(),
            "bots": [],
        }
        save_db(db)
    return db["users"][uid]

def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS

# ==================== HELPERS ====================
def _channel_link(idx: int, ch: str) -> str:
    if idx < len(FORCE_CHANNEL_LINKS): return FORCE_CHANNEL_LINKS[idx]
    return f"https://t.me/{ch.lstrip('@')}" if ch.startswith("@") else "https://t.me"

def _channel_name(idx: int, ch: str) -> str:
    if idx < len(FORCE_CHANNEL_NAMES): return FORCE_CHANNEL_NAMES[idx]
    return ch.lstrip("@") or f"Channel {idx+1}"

async def check_membership(bot: Bot, user_id: int) -> tuple[bool, list]:
    if not FORCE_CHANNELS: return True, []
    missing = []
    for idx, ch in enumerate(FORCE_CHANNELS):
        try:
            m = await bot.get_chat_member(chat_id=ch, user_id=user_id)
            if m.status in ("left", "kicked"): missing.append((idx, ch))
        except TelegramBadRequest:
            missing.append((idx, ch))
        except Exception:
            missing.append((idx, ch))
    return (len(missing) == 0), missing

# ==================== KEYBOARDS ====================
def kb_main(user_id: int) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(text="🚀 Launch Bot", callback_data="launch")],
        [InlineKeyboardButton(text="👥 Refer", callback_data="refer"), InlineKeyboardButton(text="👤 Profile", callback_data="profile")],
        [InlineKeyboardButton(text="🤖 My Bot", callback_data="mybot")],
    ]
    if is_admin(user_id): rows.append([InlineKeyboardButton(text="⚙️ Admin Panel", callback_data="admin")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def kb_join(missing: list) -> InlineKeyboardMarkup:
    rows = []
    for idx, ch in missing:
        rows.append([InlineKeyboardButton(text=f"📢 {_channel_name(idx, ch)}", url=_channel_link(idx, ch))])
    rows.append([InlineKeyboardButton(text="✅ Verify Join", callback_data="verify")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def kb_regions() -> InlineKeyboardMarkup:
    regions = ["BD", "IND", "ID", "VN", "TH", "PK", "TW", "RU", "SAC", "BR", "NA", "SG", "US"]
    rows, row = [], []
    for r in regions:
        row.append(InlineKeyboardButton(text=r, callback_data=f"region_{r}"))
        if len(row) == 4: rows.append(row); row = []
    if row: rows.append(row)
    rows.append([InlineKeyboardButton(text="❌ Cancel", callback_data="cancel")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def kb_admin() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎁 Gift Credits", callback_data="admin_gift")],
        [InlineKeyboardButton(text="🚫 Ban / Unban", callback_data="admin_ban")],
        [InlineKeyboardButton(text="📊 All Users", callback_data="admin_users")],
        [InlineKeyboardButton(text="🔙 Back", callback_data="back_main")],
    ])

def kb_back_main() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 Main Menu", callback_data="back_main")]])

def kb_cancel() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="❌ Cancel", callback_data="cancel")]])

async def show_main_menu(bot: Bot, chat_id: int, user_id: int, username: str = ""):
    db = load_db()
    user = get_user(db, user_id)
    text = (
        f"👋 <b>Welcome to SABBIR XYZ GLORY!</b>\n\n"
        f"👤 <b>User:</b> {user.get('first_name') or username or 'Friend'}\n"
        f"🆔 <b>ID:</b> <code>{user_id}</code>\n"
        f"💳 <b>Credits:</b> {user['credits']}\n"
        f"👥 <b>Referrals:</b> {len(user['referrals'])}\n"
        f"🤖 <b>Bots Launched:</b> {len(user['bots'])}"
    )
    await bot.send_message(chat_id, text, reply_markup=kb_main(user_id), parse_mode="HTML")

# ==================== LAUNCH WORKER ====================
async def _launch_worker(bot: Bot, user_id: int, guild_id: str, region: str):
    try:
        accounts = await sami.create_four_accounts(region=region, clan_id=guild_id, count=BOTS_PER_LAUNCH, password_prefix="SABBIR", owner_username=str(user_id))
        if not accounts:
            db = load_db(); user = get_user(db, user_id); user["credits"] += LAUNCH_COST; save_db(db)
            await bot.send_message(user_id, f"❌ <b>Launch Failed</b>\n\n{LAUNCH_COST} credits refunded.", parse_mode="HTML", reply_markup=kb_back_main())
            return

        teams = sami.load_all_team_files()
        matching = [t for t in teams if str(t.get("clan_id")) == str(guild_id)]
        gid = max(matching, key=lambda t: t.get("created_at", 0)).get("group_id") if matching else None

        db = load_db(); user = get_user(db, user_id)
        user["bots"].append({"guild_id": guild_id, "region": region, "group_id": gid, "launched_at": time.time(), "uids": [str(a.get("uid")) for a in accounts]})
        save_db(db)

        text = f"✅ <b>Launch Successful!</b>\n\n🏰 <b>Guild:</b> <code>{guild_id}</code>\n🌍 <b>Region:</b> {region}\n🤖 <b>Bots:</b> {len(accounts)}\n\n⏳ Bots are now matchmaking."
        await bot.send_message(user_id, text, parse_mode="HTML", reply_markup=kb_back_main())
    except Exception as e:
        db = load_db(); user = get_user(db, user_id); user["credits"] += LAUNCH_COST; save_db(db)
        await bot.send_message(user_id, f"❌ <b>Error</b>\n\n{str(e)[:200]}\nCredits refunded.", parse_mode="HTML")

# ==================== HANDLERS ====================
dp = Dispatcher()

@dp.message(CommandStart(deep_link=True))
async def start_with_ref(message: Message, command: CommandObject):
    await _handle_start(message, command.args or "")

@dp.message(CommandStart())
async def start_plain(message: Message):
    await _handle_start(message, "")

async def _handle_start(message: Message, payload: str):
    bot = message.bot; user = message.from_user
    db = load_db(); u = get_user(db, user.id)
    u["username"] = user.username or ""; u["first_name"] = user.first_name or ""

    if payload and payload.startswith("ref_") and not u.get("referred_by"):
        try:
            referrer_id = int(payload[4:])
            if referrer_id != user.id and str(referrer_id) in db["users"]:
                ref_user = db["users"][str(referrer_id)]
                u["referred_by"] = referrer_id
                ref_user["credits"] += REFER_BONUS
                ref_user.setdefault("referrals", []).append(user.id)
                save_db(db)
                await bot.send_message(referrer_id, f"🎉 <b>New Referral!</b>\n+{REFER_BONUS} credits added.", parse_mode="HTML")
        except: pass

    if u.get("banned"):
        return await message.answer("🚫 You are banned from using this bot.")

    ok, missing = await check_membership(bot, user.id)
    if not ok:
        text = "🔐 <b>Join Required Channels</b>\n\nJoin these channels to use the bot:\n\n" + "\n".join(f"• {_channel_name(i, c)}" for i, c in missing) + "\n\n👇 Join all, then press Verify."
        return await message.answer(text, reply_markup=kb_join(missing), parse_mode="HTML")

    await show_main_menu(bot, message.chat.id, user.id, user.username or "")

@dp.callback_query(F.data == "verify")
async def cb_verify(cb: CallbackQuery):
    ok, missing = await check_membership(cb.bot, cb.from_user.id)
    if not ok:
        return await cb.answer(f"❌ Still missing {len(missing)} channel(s)!", show_alert=True)
    await cb.answer("✅ Verified!")
    try: await cb.message.delete()
    except: pass
    await show_main_menu(cb.bot, cb.message.chat.id, cb.from_user.id)

@dp.callback_query(F.data == "back_main")
async def cb_back_main(cb: CallbackQuery):
    _user_states.pop(cb.from_user.id, None)
    await cb.answer()
    try: await cb.message.delete()
    except: pass
    await show_main_menu(cb.bot, cb.message.chat.id, cb.from_user.id)

@dp.callback_query(F.data == "cancel")
async def cb_cancel(cb: CallbackQuery):
    _user_states.pop(cb.from_user.id, None)
    await cb.answer("Cancelled")
    try: await cb.message.delete()
    except: pass
    await show_main_menu(cb.bot, cb.message.chat.id, cb.from_user.id)

@dp.callback_query(F.data == "profile")
async def cb_profile(cb: CallbackQuery):
    db = load_db(); u = get_user(db, cb.from_user.id)
    ref_link = f"https://t.me/{(await cb.bot.me()).username}?start=ref_{cb.from_user.id}"
    text = f"👤 <b>Your Profile</b>\n\n🆔 ID: <code>{cb.from_user.id}</code>\n💳 Credits: {u['credits']}\n👥 Referrals: {len(u['referrals'])}\n🤖 Bots: {len(u['bots'])}\n\n🔗 <b>Referral Link:</b>\n<code>{ref_link}</code>"
    await cb.answer()
    try: await cb.message.edit_text(text, reply_markup=kb_back_main(), parse_mode="HTML")
    except: await cb.message.answer(text, reply_markup=kb_back_main(), parse_mode="HTML")

@dp.callback_query(F.data == "refer")
async def cb_refer(cb: CallbackQuery):
    me = await cb.bot.me(); db = load_db(); u = get_user(db, cb.from_user.id)
    ref_link = f"https://t.me/{me.username}?start=ref_{cb.from_user.id}"
    text = f"👥 <b>Refer & Earn</b>\n\nGet <b>{REFER_BONUS} credit</b> per invite!\n\n🔗 <b>Your Link:</b>\n<code>{ref_link}</code>\n\n📊 Total Referrals: {len(u['referrals'])}"
    await cb.answer()
    try: await cb.message.edit_text(text, reply_markup=kb_back_main(), parse_mode="HTML")
    except: await cb.message.answer(text, reply_markup=kb_back_main(), parse_mode="HTML")

@dp.callback_query(F.data == "launch")
async def cb_launch(cb: CallbackQuery):
    db = load_db(); u = get_user(db, cb.from_user.id)
    if u["credits"] < LAUNCH_COST: return await cb.answer(f"❌ Need {LAUNCH_COST} credits!", show_alert=True)
    if sami.bot_state.creating: return await cb.answer("⏳ System busy, try again.", show_alert=True)
    
    _user_states[cb.from_user.id] = {"state": "waiting_guild_id"}
    await cb.answer()
    try: await cb.message.edit_text(f"🚀 <b>Launch Bot</b>\n\nCost: {LAUNCH_COST} credits\nBots: {BOTS_PER_LAUNCH}\n\n📝 <b>Send Guild ID:</b>", reply_markup=kb_cancel(), parse_mode="HTML")
    except: pass

@dp.callback_query(F.data.startswith("region_"))
async def cb_region(cb: CallbackQuery):
    st = _user_states.get(cb.from_user.id)
    if not st or st["state"] != "waiting_region": return await cb.answer("Session expired.", show_alert=True)
    region = cb.data.replace("region_", ""); guild_id = st["data"]["guild_id"]
    
    db = load_db(); u = get_user(db, cb.from_user.id)
    if u["credits"] < LAUNCH_COST: return await cb.answer("❌ Insufficient credits!", show_alert=True)
    if sami.bot_state.creating: return await cb.answer("⏳ Busy.", show_alert=True)
    
    u["credits"] -= LAUNCH_COST; save_db(db); _user_states.pop(cb.from_user.id, None)
    await cb.answer("🚀 Launching...")
    try: await cb.message.edit_text(f"⏳ <b>Launching...</b>\nGuild: {guild_id}\nRegion: {region}\n\nPlease wait...", parse_mode="HTML")
    except: pass
    asyncio.create_task(_launch_worker(cb.bot, cb.from_user.id, guild_id, region))

@dp.callback_query(F.data == "mybot")
async def cb_mybot(cb: CallbackQuery):
    db = load_db(); u = get_user(db, cb.from_user.id)
    if not u["bots"]:
        await cb.answer()
        try: await cb.message.edit_text("🤖 <b>My Bots</b>\n\nNo bots launched yet.", reply_markup=kb_back_main(), parse_mode="HTML")
        except: pass
        return

    lines = ["🤖 <b>My Bots (SABBIR XYZ GLORY)</b>\n"]
    for i, b in enumerate(u["bots"][-5:][::-1], 1):
        lines.append(f"<b>#{i}</b> Guild: <code>{b.get('guild_id')}</code>\nRegion: {b.get('region')}\nGroup: <code>{b.get('group_id') or 'N/A'}</code>\n")
    await cb.answer()
    try: await cb.message.edit_text("\n".join(lines), reply_markup=kb_back_main(), parse_mode="HTML")
    except: await cb.message.answer("\n".join(lines), reply_markup=kb_back_main(), parse_mode="HTML")

# ==================== ADMIN PANEL ====================
@dp.callback_query(F.data == "admin")
async def cb_admin(cb: CallbackQuery):
    if not is_admin(cb.from_user.id): return await cb.answer("⛔ Admins only", show_alert=True)
    await cb.answer()
    try: await cb.message.edit_text("⚙️ <b>SABBIR XYZ GLORY - Admin Panel</b>", reply_markup=kb_admin(), parse_mode="HTML")
    except: pass

@dp.callback_query(F.data == "admin_gift")
async def cb_admin_gift(cb: CallbackQuery):
    if not is_admin(cb.from_user.id): return await cb.answer("⛔", show_alert=True)
    _user_states[cb.from_user.id] = {"state": "admin_gift_id"}
    await cb.answer()
    try: await cb.message.edit_text("🎁 Send target User ID:", reply_markup=kb_cancel(), parse_mode="HTML")
    except: pass

@dp.callback_query(F.data == "admin_ban")
async def cb_admin_ban(cb: CallbackQuery):
    if not is_admin(cb.from_user.id): return await cb.answer("⛔", show_alert=True)
    _user_states[cb.from_user.id] = {"state": "admin_ban_id"}
    await cb.answer()
    try: await cb.message.edit_text("🚫 Send target User ID to Ban/Unban:", reply_markup=kb_cancel(), parse_mode="HTML")
    except: pass

@dp.callback_query(F.data == "admin_users")
async def cb_admin_users(cb: CallbackQuery):
    if not is_admin(cb.from_user.id): return await cb.answer("⛔", show_alert=True)
    db = load_db(); users = db.get("users", {})
    lines = [f"📊 <b>All Users</b> ({len(users)})\n"]
    for i, u in enumerate(list(users.values())[-15:], 1):
        lines.append(f"{i}. <code>{u.get('id')}</code> | 💳 {u.get('credits', 0)} cr | 🤖 {len(u.get('bots', []))} bots")
    await cb.answer()
    try: await cb.message.edit_text("\n".join(lines), reply_markup=kb_admin(), parse_mode="HTML")
    except: pass

# ==================== TEXT INPUT ====================
@dp.message(F.text)
async def handle_text(message: Message):
    st = _user_states.get(message.from_user.id)
    if not st: return await _handle_start(message, "")

    if st["state"] == "waiting_guild_id":
        digits = "".join(ch for ch in message.text if ch.isdigit())
        if not digits: return await message.answer("❌ Invalid Guild ID. Send numbers only:", reply_markup=kb_cancel())
        st["state"] = "waiting_region"; st["data"] = {"guild_id": digits}
        return await message.answer(f"✅ Guild ID: <code>{digits}</code>\n\n🌍 Select Region:", reply_markup=kb_regions(), parse_mode="HTML")

    if st["state"] == "admin_gift_id":
        if not message.text.isdigit(): return await message.answer("❌ Numbers only:")
        st["state"] = "admin_gift_amount"; st["data"] = {"target_id": int(message.text)}
        return await message.answer(f"🎁 Target: {message.text}\n\nHow many credits to gift?", reply_markup=kb_cancel())

    if st["state"] == "admin_gift_amount":
        try: amount = int(message.text)
        except: return await message.answer("❌ Invalid number.")
        target_id = st["data"]["target_id"]; db = load_db()
        if str(target_id) in db["users"]:
            db["users"][str(target_id)]["credits"] += amount; save_db(db)
            await message.answer(f"✅ Gifted {amount} credits to {target_id}!", reply_markup=kb_back_main())
            try: await message.bot.send_message(target_id, f"🎁 Admin gifted you {amount} credits!", parse_mode="HTML")
            except: pass
        else: await message.answer("❌ User not found.", reply_markup=kb_back_main())
        _user_states.pop(message.from_user.id, None)
        return

    if st["state"] == "admin_ban_id":
        if not message.text.isdigit(): return await message.answer("❌ Numbers only:")
        target_id = int(message.text); db = load_db()
        if str(target_id) in db["users"]:
            target = db["users"][str(target_id)]
            target["banned"] = not target.get("banned", False); save_db(db)
            status = "banned" if target["banned"] else "unbanned"
            await message.answer(f"✅ User {target_id} is now {status}.", reply_markup=kb_back_main())
        else: await message.answer("❌ User not found.", reply_markup=kb_back_main())
        _user_states.pop(message.from_user.id, None)
        return

# ==================== WEB SERVER & MAIN ====================
async def auto_restart_bots():
    try:
        teams = sami.load_all_team_files()
        for t in teams:
            region = t.get("region") or "BD"; clan = t.get("clan_id"); gid = t.get("group_id") or "default"
            for acc in t.get("accounts", []):
                uid = str(acc.get("uid"))
                if not uid or not acc.get("password") or uid in sami.bot_state.account_workers: continue
                task = asyncio.create_task(sami.account_loop_guest(uid, acc["password"], region_override=region, clan_override=clan, group_id=gid))
                sami.bot_state.account_workers[uid] = task
                await asyncio.sleep(0.2)
    except Exception as e:
        print(f"[AUTO-RESTART] {e}")

def build_web_app():
    webapp = web.Application(client_max_size=1024 * 1024 * 100)
    r = webapp.router
    r.add_get("/", sami.serve_index); r.add_get("/login", sami.serve_login); r.add_get("/dashboard", sami.serve_dashboard); r.add_get("/admin", sami.serve_admin)
    r.add_get("/api/ping", sami.api_ping); r.add_get("/api/stats", sami.api_stats); r.add_get("/api/state", sami.api_state); r.add_get("/api/progress", sami.api_progress); r.add_get("/api/logs/clear", sami.api_logs_clear)
    r.add_post("/api/team/create", sami.api_create_team); r.add_post("/api/account/add", sami.api_account_add); r.add_post("/api/account/delete", sami.api_account_delete); r.add_post("/api/account/pause", sami.api_account_pause)
    return webapp

async def start_web_server():
    webapp = build_web_app()
    runner = web.AppRunner(webapp)
    await runner.setup()
    site = web.TCPSite(runner, sami.WEB_HOST, sami.WEB_PORT)
    await site.start()
    print(f"[WEB] Listening on port {sami.WEB_PORT}")

async def main():
    if not TG_TOKEN:
        print("❌ TELEGRAM_BOT_TOKEN missing!"); return

    print("="*50); print("SABBIR XYZ GLORY TELEGRAM BOT"); print("="*50)
    try: await start_web_server()
    except Exception as e: print(f"[WEB] Failed: {e}")

    asyncio.create_task(auto_restart_bots())
    
    bot = Bot(token=TG_TOKEN, default=DefaultBotProperties(parse_mode="HTML"))
    me = await bot.me()
    print(f"[TG] Logged in as @{me.username}")
    
    try: await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally: await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())