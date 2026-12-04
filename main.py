import os
import time
import threading
import requests
from flask import Flask

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_IDS = [5350751407]
VIP_USERS = set([5350751407])
WATCHLIST = ["Man City", "Arsenal", "Real Madrid", "Barcelona", "Liverpool"]
HISTORY = []
SENT_SIGNALS = set()

LEAGUES = ["eng.1", "esp.1", "ita.1", "ger.1", "fra.1"]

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

def get_live_matches():
  matches = []
  for league in LEAGUES:
    try:
      url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/scoreboard"
      r = requests.get(url, timeout=10)
      data = r.json()
      for ev in data.get("events", []):
        status = ev.get("status", {}).get("type", {})
        state = status.get("state")
        if state != "in":
          continue
        clock = ev.get("status", {}).get("displayClock", "0'")
        try:
          minute = int(str(clock).replace("'", "").replace("+", "").split()[0])
        except:
          minute = 0
        comps = ev.get("competitions", [{}])[0].get("competitors", [])
        if len(comps) < 2:
          continue
        home = comps[0]
        away = comps[1]
        h_name = home.get("team", {}).get("displayName", "?")
        a_name = away.get("team", {}).get("displayName", "?")
        h_score = int(home.get("score", 0) or 0)
        a_score = int(away.get("score", 0) or 0)
        match_id = ev.get("id", f"{h_name}-{a_name}")
        matches.append({
          "id": match_id, "home": h_name, "away": a_name,
          "hs": h_score, "as": a_score, "minute": minute,
          "clock": clock, "total": h_score + a_score
        })
    except Exception as e:
      print("ESPN ERROR", league, e, flush=True)
  return matches

def check_goal_at_60():
  matches = get_live_matches()
  for m in matches:
    if m["minute"] >= 60 and m["total"] <= 1 and m["id"] not in SENT_SIGNALS:
      SENT_SIGNALS.add(m["id"])
      msg = f"🚨 GOAL AT 60' SIGNAL\n\n{m['home']} {m['hs']} - {m['as']} {m['away']}\nMinute: {m['clock']}\n\nStrategy: Late goal expected. Consider Over 0.5 Goals.\nTotal goals so far: {m['total']}\n\nStake responsibly."
      HISTORY.append(f"{m['home']} vs {m['away']} - 60' Signal - {m['hs']}-{m['as']}")
      for uid in list(VIP_USERS) + ADMIN_IDS:
        send_msg(uid, msg, reply_markup=KEYBOARD)
      print(f"SIGNAL SENT {m['home']} vs {m['away']}", flush=True)

def auto_checker():
  while True:
    try:
      check_goal_at_60()
    except Exception as e:
      print("AUTO CHECK ERROR", e, flush=True)
    time.sleep(60)

def handle_command(chat_id, text):
  t = text.strip().lower()
  is_admin = chat_id in ADMIN_IDS
  if t in ["/start", "start", "hi", "hello"]:
    show_menu(chat_id, "⚽ Welcome to GOALAT60 V3.2\n\nReal live data + Auto Goal-at-60 signals.\n\nUse buttons below.")
  elif t in ["/live", "🔴 live", "live"]:
    matches = get_live_matches()
    if not matches:
      show_menu(chat_id, "🔴 LIVE\n\nNo live matches right now in top 5 leagues.\nBot checks every 60 seconds.")
    else:
      lines = [f"• {m['home']} {m['hs']}-{m['as']} {m['away']} - {m['clock']}" for m in matches[:10]]
      show_menu(chat_id, "🔴 LIVE - Real Scores\n\n" + "\n".join(lines))
  elif t in ["/signals", "📊 signals", "signals"]:
    matches = get_live_matches()
    cands = [m for m in matches if m["minute"] >= 55 and m["total"] <= 1]
    if cands:
      lines = [f"• {m['home']} {m['hs']}-{m['as']} {m['away']} - {m['clock']} - Goal at 60' watch" for m in cands]
      show_menu(chat_id, "📊 SIGNALS - Live Candidates\n\n" + "\n".join(lines))
    else:
      show_menu(chat_id, "📊 SIGNALS\n\nNo 60' candidate right now.\nWatchlist: Man City, Arsenal, Real Madrid.\nBot will auto-send when a match hits 60' with 0-1 goals.")
  elif t in ["/watchlist", "👀 watchlist", "watchlist"]:
    show_menu(chat_id, "👀 WATCHLIST\n\n" + "\n".join([f"• {x}" for x in WATCHLIST]))
  elif t in ["/history", "📜 history", "history"]:
    if len(HISTORY) == 0:
      show_menu(chat_id, "📜 HISTORY\n\nNo settled signals yet.")
    else:
      show_menu(chat_id, "📜 HISTORY\n\n" + "\n".join(HISTORY[-5:]))
  elif t in ["/vip", "⭐ vip", "vip"]:
    if chat_id in VIP_USERS or is_admin:
      show_menu(chat_id, "⭐ VIP ACCESS ACTIVE\n\nYou get auto Goal-at-60 signals directly here.")
    else:
      show_menu(chat_id, f"⭐ VIP\n\nVIP only. Your ID: {chat_id}")
  elif t in ["/myid", "🆔 my id", "my id"]:
    show_menu(chat_id, f"🆔 Your ID: {chat_id}\nAdmin: {'Yes' if is_admin else 'No'}")
  else:
    show_menu(chat_id, "Use buttons: 🔴 Live - 📊 Signals - 👀 Watchlist - 📜 History")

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
  return "GOALAT60 V3.2 RUNNING"

def keep_alive():
  threading.Thread(target=lambda: app.run(host="0.0.0.0", port=10000), daemon=True).start()

if __name__ == "__main__":
  print("GOALAT60 V3.2 MAIN STARTED", flush=True)
  keep_alive()
  threading.Thread(target=auto_checker, daemon=True).start()
  poll_updates()
