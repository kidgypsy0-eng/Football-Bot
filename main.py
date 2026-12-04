import os
import time
import threading
import requests
from flask import Flask
from datetime import datetime

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_IDS = [61590679411841]
WATCHLIST = ["Man City", "Arsenal", "Real Madrid", "Barcelona", "Liverpool"]
HISTORY = []
VIP_USERS = set()

def send_msg(chat_id, text):
  try:
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    requests.post(url, json={"chat_id": chat_id, "text": text}, timeout=10)
  except Exception as e:
    print("SEND ERROR", e, flush=True)

def handle_command(chat_id, text):
  cmd = text.strip().split()[0].lower()
  is_admin = chat_id in ADMIN_IDS
  if cmd == "/start":
    send_msg(chat_id, "Welcome to GOALAT60 V3.0\nUse: /live - /signals - /watchlist - /history - /myid")
  elif cmd == "/myid":
    send_msg(chat_id, f"Your ID: {chat_id}")
  elif cmd == "/help":
    send_msg(chat_id, "Commands: /live /signals /watchlist /history /myid /vip")
  elif cmd == "/live":
    send_msg(chat_id, "Live: Signals, Watchlist, History. Use buttons below.")
  elif cmd == "/signals":
    send_msg(chat_id, "Signals: Check Watchlist - Man City, Arsenal, Real Madrid. No 100% guarantee.")
  elif cmd == "/watchlist":
    send_msg(chat_id, "Watchlist: " + ", ".join(WATCHLIST))
  elif cmd == "/history":
    send_msg(chat_id, "History: " + str(HISTORY[-5:]))
  elif cmd == "/vip":
    if is_admin:
      send_msg(chat_id, "VIP users: " + str(list(VIP_USERS)))
    else:
      send_msg(chat_id, "VIP is for admins only.")
  elif cmd == "/vipusers":
    if is_admin:
      send_msg(chat_id, "VIP users: " + str(list(VIP_USERS)))
    else:
      send_msg(chat_id, "Admins only.")
  elif cmd == "/approve":
    if is_admin:
      send_msg(chat_id, "Approve: send /approve <id>")
    else:
      send_msg(chat_id, "Admins only.")
  elif cmd == "/removevip":
    if is_admin:
      send_msg(chat_id, "RemoveVIP: send /removevip <id>")
    else:
      send_msg(chat_id, "Admins only.")
  else:
    send_msg(chat_id, "Use buttons: /live - /signals - /watchlist - /history")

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
  return "GOALAT60 V3.0 RUNNING"

def keep_alive():
  threading.Thread(target=lambda: app.run(host="0.0.0.0", port=10000), daemon=True).start()

if __name__ == "__main__":
  print("GOALAT60 V3.0 MAIN STARTED", flush=True)
  keep_alive()
  poll_updates()
