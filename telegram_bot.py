import os
import json
import asyncio
import time
from datetime import datetime

import aiohttp

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
if not TELEGRAM_TOKEN:
    print("[WARN] TELEGRAM_BOT_TOKEN not set. Telegram bot disabled.")
    exit(0)

API_URL = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}"

async def send_message(chat_id, text, reply_markup=None):
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if reply_markup:
        payload["reply_markup"] = json.dumps(reply_markup)
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(f"{API_URL}/sendMessage", json=payload) as r:
                return await r.json()
    except Exception as e:
        print(f"Send error: {e}")
        return None

async def get_updates(offset=None):
    params = {"timeout": 30}
    if offset:
        params["offset"] = offset
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(f"{API_URL}/getUpdates", params=params, timeout=35) as r:
                data = await r.json()
                return data.get("result", [])
    except Exception:
        return []

async def handle_command(chat_id, text, app_import):
    cmd = text.strip().split()
    if not cmd:
        return
    
    if cmd[0] == "/start":
        menu = {
            "inline_keyboard": [
                [{"text": "🚀 Launch Bot", "callback_data": "launch_prompt"}],
                [{"text": "📊 Status", "callback_data": "status"}],
                [{"text": "❌ Stop All", "callback_data": "stop"}]
            ]
        }
        await send_message(chat_id, "⚡ <b>XV Guild Glory Bot</b>\n\nWelcome! Choose an option:", menu)
    
    elif cmd[0] == "/status":
        state = app_import.bot_state
        msg = f"📊 <b>Status</b>\n\n"
        msg += f"👥 Total Accounts: {len(state.accounts)}\n"
        msg += f"🟢 Online: {sum(1 for a in state.accounts.values() if not a.get('is_paused'))}\n"
        msg += f"⚔️ Matches Played: {state.total_matches}\n"
        msg += f"🏆 Glory: {app_import._load_glory()}\n"
        await send_message(chat_id, msg)
    
    elif cmd[0] == "/launch":
        if len(cmd) < 4:
            await send_message(chat_id, "Usage: /launch &lt;clan_id&gt; &lt;region&gt; &lt;count&gt;\nExample: /launch 123456 BD 4")
            return
        clan_id = cmd[1]
        region = cmd[2].upper()
        try:
            count = int(cmd[3])
        except:
            count = 4
        await send_message(chat_id, f"⏳ Launching {count} bots for clan {clan_id} on {region}...")
        asyncio.create_task(app_import.create_four_accounts(region, clan_id, count))
    
    elif cmd[0] == "/stop":
        await send_message(chat_id, "🛑 Stopping all bots...")
        for uid in list(app_import.bot_state.account_workers.keys()):
            try:
                app_import.bot_state.account_workers[uid].cancel()
            except Exception:
                pass
        await send_message(chat_id, "✅ All stopped.")

async def telegram_polling_loop(app_import):
    offset = None
    while True:
        try:
            updates = await get_updates(offset)
            for u in updates:
                offset = u["update_id"] + 1
                msg = u.get("message")
                if msg and "text" in msg:
                    await handle_command(msg["chat"]["id"], msg["text"], app_import)
                cb = u.get("callback_query")
                if cb:
                    cid = cb["message"]["chat"]["id"]
                    data = cb["data"]
                    if data == "status":
                        await handle_command(cid, "/status", app_import)
                    elif data == "stop":
                        await handle_command(cid, "/stop", app_import)
                    elif data == "launch_prompt":
                        await send_message(cid, "Send command:\n<code>/launch CLAN_ID REGION COUNT</code>\nExample: <code>/launch 123456 BD 4</code>")
        except Exception as e:
            print(f"Polling error: {e}")
        await asyncio.sleep(1)

def start_telegram_bot(app_import):
    try:
        loop = asyncio.get_event_loop()
        loop.create_task(telegram_polling_loop(app_import))
        print("[TELEGRAM] Bot polling started")
    except Exception as e:
        print(f"[TELEGRAM] Failed: {e}")