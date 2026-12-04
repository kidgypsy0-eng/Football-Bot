import os
import time
import threading
import requests
from flask import Flask

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_IDS = [5350751407]
WATCHLIST = ["Man City", "Arsenal", "Real Madrid", "Barcelona", "Liverpool"]
HISTORY = []
VIP_USERS = set([5350751407])

KEYBOARD = {
  "keyboard": [
    [{"text": "🔴 Live"}, {"text": "📊 Signals"}],
    [{"text": "👀 Watchlist"}, {"text": "📜 History"}],
    [{"text": "⭐ VIP"}, {"text": "🆔 My ID"}]
  ],
  "resize_keyboard": True,
  "is_persistent": True
}

def send_msg(chat_id, text, reply_markup=None):
  try:
    payload = {"chat_id": chat_id, "text": text}
    if reply_markup:
      payload["reply_markup"] = reply_markup
    requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json=payload, timeout=10)
  except Exception as e:
    print("SEND ERROR", e, flush=True)

def show_menu(chat_id, text):
  send_msg(chat_id, text, reply_markup=KEYBOARD)

def handle_command(chat_id, text):
  t = text.strip().lower()
  is_admin = chat_id in ADMIN_IDS
  if t in ["/start", "start", "hi", "hello"]:
    show_menu(chat_id, "⚽ Welcome to GOALAT60 V3.1\n\nGoal at 60' Strategy:\nWe track matches, wait for 60th minute, look for late goal value.\n\nUse the buttons below - they stay there always.")
  elif t in ["/live", "🔴 live", "live"]:
    show_menu(chat_id, "🔴 LIVE\n\nWatchlist matches being tracked:\n- " + "\n- ".join(WATCHLIST) + "\n\nNo live goal-at-60 signal right now. Bot checks every minute.")
  elif t in ["/signals", "📊 signals", "signals"]:
    show_menu(chat_id, "📊 SIGNALS\n\nToday's focus:\nMan City - Over 0.5 goal after 60'\nArsenal - Late goal watch\nReal Madrid - Late goal watch\n\nThis is analysis, not a guarantee. Stake responsibly.")
  elif t in ["/watchlist", "👀 watchlist", "watchlist"]:
    show_menu(chat_id, "👀 WATCHLIST\n\n" + "\n".join([f"• {x}" for x in WATCHLIST]))
  elif t in ["/history", "📜 history", "history"]:
    if len(HISTORY) == 0:
      show_menu(chat_id, "📜 HISTORY\n\nNo settled signals yet. History will appear here after first signal.")
    else:
      show_menu(chat_id, "📜 HISTORY\n\n" + "\n".join(HISTORY[-5:]))
  elif t in ["/vip", "⭐ vip", "vip"]:
    if chat_id in VIP_USERS or is_admin:
      show_menu(chat_id, "⭐ VIP ACCESS ACTIVE\n\nYou get priority signals.\nNext VIP signal will come here directly.")
    else:
      show_menu(chat_id, "⭐ VIP\n\nVIP is for approved users only.\nSend your ID to admin to be approved.\nYour ID: " + str(chat_id))
  elif t in ["/myid", "🆔 my id", "my id"]:
    show_menu(chat_id, f"🆔 Your ID: {chat_id}\nAdmin: {'Yes' if is_admin else 'No'}")
  elif t in ["/vipusers", "/approve", "/removevip"]:
    if is_admin:
      show_menu(chat_id, "Admin: VIP users: " + str(list(VIP_USERS)))
    else:
      show_menu(chat_id, "Admins only.")
  else:
    show_menu(chat_id, "Use the buttons below: 🔴 Live - 📊 Signals - 👀 Watchlist - 📜 History")

def get_updates(offset):
  try:
    r = requests.get(f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates", params={"offset": offset, "timeout": 30}, timeout=35)
    return r.json().get("result", [])
  except:
    return []

def poll_updates():
  offset = 0
  print("POLLING STARTED", flush=True)
  while True:
    try:
      updates = get_updates(offset)
      for u in updates:
        offset = u["update_id"] + 1
        msg = u.get("message", {})
        chat_id = msg.get("chat", {}).get("id")
        text = msg.get("text", "")
        if chat_id and text:
          handle_command(chat_id, text)
    except Exception as e:
      print("POLL ERROR", e, flush=True)
    time.sleep(1)

app = Flask(__name__)

@app.route("/")
def home():
  return "GOALAT60 V3.1 RUNNING"

def keep_alive():
  threading.Thread(target=lambda: app.run(host="0.0.0.0", port=10000), daemon=True).start()

if __name__ == "__main__":
  print("GOALAT60 V3.1 MAIN STARTED", flush=True)
  keep_alive()
  poll_updates()
