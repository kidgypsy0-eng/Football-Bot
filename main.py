import os, requests, time, threading
from datetime import datetime, timezone
from flask import Flask

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
API_KEY = os.environ.get("API_KEY", "") or os.environ.get("FOOTBALL_DATA_API_KEY", "")
API_URL = "https://api.football-data.org/v4/matches"
ADMIN_IDS = {5350751407}
ADMIN_ID = 5350751407
app = Flask(__name__)

@app.route("/")
def home():
  return "GoalAt60 Bot V3.0 - Live!"

def run_web():
  port = int(os.environ.get("PORT", 10000))
  app.run(host="0.0.0.0", port=port, threaded=True, use_reloader=False)
threading.Thread(target=run_web, daemon=True).start()

LAST_API_DEBUG = "not called yet"
LAST_API_ERROR = ""
LAST_ALERT_SENT = "none yet"
ALERTED = set()
WATCHLIST = set()
VIP_USERS = set()
HISTORY = []
LAST_ALERT_TIME = 0

def get_today_fixtures():
  global LAST_API_DEBUG, LAST_API_ERROR
  headers = {"X-Auth-Token": API_KEY}
  r = requests.get(API_URL, headers=headers, params={"status": "LIVE"}, timeout=20)
  data = r.json()
  fixtures = data.get("matches", [])
  LAST_API_DEBUG = "status=" + str(r.status_code) + " fixtures=" + str(len(fixtures))
  if "message" in data:
    LAST_API_ERROR = str(data.get("message"))[:200]
  return fixtures

KEYBOARD = {"keyboard": [[{"text": "🔍 Live Signals"}, {"text": "✅ Watchlist"}], [{"text": "👑 VIP"}, {"text": "📊 History"}], [{"text": "❓ Help"}, {"text": "❌ Unwatch"}]], "resize_keyboard": True, "is_persistent": True, "one_time_keyboard": False}

def send_msg(chat_id, text):
  requests.post("https://api.telegram.org/bot" + BOT_TOKEN + "/sendMessage", json={"chat_id": chat_id, "text": text, "parse_mode": "HTML", "reply_markup": KEYBOARD}, timeout=15)

def get_elapsed(f):
  m = f.get("minute")
  if isinstance(m, int):
    return m
  if isinstance(m, str) and m.isdigit():
    return int(m)
  start_txt = f.get("utcDate", "")
  if not start_txt:
    return 0
  start = datetime.fromisoformat(start_txt.replace("Z", "+00:00"))
  diff = (datetime.now(timezone.utc) - start).total_seconds() / 60
  if diff > 60:
    diff = diff - 15
  if diff < 0:
    diff = 0
  if diff > 90:
    diff = 90
  return int(diff)

def analyze_fixture(f):
  league = f.get("competition", {}).get("name", "League")
  home = f.get("homeTeam", {}).get("name", "?")
  away = f.get("awayTeam", {}).get("name", "?")
  status = f.get("status", "")
  if status not in ["LIVE", "IN_PLAY", "PAUSED"]:
    return None
  elapsed = get_elapsed(f)
  score = f.get("score", {}).get("fullTime", {}) or {}
  hg = score.get("home", 0) or 0
  ag = score.get("away", 0) or 0
  total = hg + ag
  if elapsed < 45 or elapsed > 85:
    return None
  if total >= 2:
    return None
  confidence = 0
  reasons = []
  if total == 0:
    confidence = confidence + 55
    reasons.append("0-0 deadlock")
  if total == 1:
    confidence = confidence + 45
    reasons.append("Only 1 goal so far")
  if elapsed >= 60:
    confidence = confidence + 20
    reasons.append(str(elapsed) + "' pressure building")
  if elapsed >= 70:
    confidence = confidence + 10
    reasons.append("Late push")
  if league in ["Premier League", "La Liga", "Serie A", "Bundesliga", "Ligue 1", "UEFA Champions League", "UEFA Europa League", "Championship", "Eredivisie", "Primeira Liga"]:
    confidence = confidence + 10
    reasons.append("Top league quality")
  if confidence < 65:
    return None
  return {"league": league, "home": home, "away": away, "score": str(hg) + "-" + str(ag), "elapsed": elapsed, "conf": confidence, "fid": f.get("id"), "reasons": reasons}

def format_alert(a):
  msg = "<b>🚨 LIVE 2H SIGNAL</b> 🚨"
  msg = msg + "\n\n🏆 " + a["league"]
  msg = msg + "\n⚽ " + a["home"] + " vs " + a["away"]
  msg = msg + "\n📊 Score: " + a["score"] + " | ⏱️ " + str(a["elapsed"]) + "'"
  msg = msg + "\n🎯 <b>Pick: Over 0.5 Goals 2H</b>"
  msg = msg + "\n🔥 Confidence: " + str(a["conf"]) + "%"
  msg = msg + "\n\n💡 Why: " + ", ".join(a["reasons"])
  msg = msg + "\n\n⚠️ Bet responsibly. Stake small."
  msg = msg + "\n- GoalAt60"
  return msg

def add_to_history(a):
  entry = datetime.now().strftime("%d/%m %H:%M") + " | " + a["home"] + " vs " + a["away"] + " | " + a["score"] + " (" + str(a["elapsed"]) + "') | Over 0.5 2H | " + str(a["conf"]) + "%"
  HISTORY.insert(0, entry)
  if len(HISTORY) > 20:
    HISTORY.pop()

def auto_alert_loop():
  global LAST_ALERT_TIME, LAST_ALERT_SENT
  print("AUTO ALERT LOOP STARTED", flush=True)
  while True:
    if time.time() - LAST_ALERT_TIME < 900:
      time.sleep(60)
      continue
    fixtures = get_today_fixtures()
    for f in fixtures:
      a = analyze_fixture(f)
      if a and a["fid"] not in ALERTED:
        ALERTED.add(a["fid"])
        add_to_history(a)
        for uid in list(WATCHLIST):
          send_msg(uid, format_alert(a))
        LAST_ALERT_SENT = a["home"] + " vs " + a["away"]
        LAST_ALERT_TIME = time.time()
        break
    print("SCAN DONE: " + str(len(fixtures)) + " fixtures", flush=True)
    time.sleep(300)

def get_updates_loop():
  print("TELEGRAM POLLING STARTED", flush=True)
  offset = 0
  while True:
    r = requests.get("https://api.telegram.org/bot" + BOT_TOKEN + "/getUpdates", params={"offset": offset, "timeout": 30}, timeout=35)
    data = r.json()
    for upd in data.get("result", []):
      offset = upd["update_id"] + 1
      msg = upd.get("message", {})
      text = msg.get("text", "")
      chat_id = msg.get("chat", {}).get("id")
      if not chat_id:
        continue
      if "photo" in msg:
        send_msg(ADMIN_ID, "🧾 Payment screenshot from User ID: " + str(chat_id) + "\nCheck MPESA then approve with:\n/approve " + str(chat_id))
        send_msg(chat_id, "✅ Screenshot received! Admin will verify your MPESA and approve you soon.")
        continue
      if not text:
        continue
      handle_command(chat_id, text)

def handle_command(chat_id, text):
  t = text.strip().lower()
  if "live" in t:
    cmd = "/live"
  elif "unwatch" in t:
    cmd = "/unwatch"
  elif "watchlist" in t:
    cmd = "/watchlist"
  elif "history" in t:
    cmd = "/history"
  elif "vipusers" in t:
    cmd = "/vipusers"
  elif "approve" in t:
    cmd = "/approve"
  elif "removevip" in t:
    cmd = "/removevip"
  elif "myid" in t:
    cmd = "/myid"
  elif "vip" in t:
    cmd = "/vip"
  elif "help" in t:
    cmd = "/help"
  else:
    cmd = t
  cmd = cmd.strip().lower()
  is_admin = chat_id in ADMIN_IDS
  if cmd == "/start":
    msg = "Welcome to GoalAt60! Use buttons below."
    send_msg(chat_id, msg)
  elif cmd == "/myid":
    send_msg(chat_id, "Your ID is: " + str(chat_id) + " Admin: " + str(is_admin))
  elif cmd == "/help":
    send_msg(chat_id, "Live - signals, Watchlist - alerts ON, History - past signals, VIP - Premium")
  elif cmd == "/history":
    if len(HISTORY) == 0:
      send_msg(chat_id, "No signals yet today.")
      return
    msg = "History: " + " | ".join(HISTORY[:10])
    send_msg(chat_id, msg)
      elif cmd == "/live":
    send_msg(chat_id, "Live - signals, Watchlist, History. Use buttons below.")
  elif cmd == "/watchlist":
    send_msg(chat_id, "Watchlist: " + ", ".join(WATCHLIST))
  elif cmd == "/vip":
    if is_admin:
      send_msg(chat_id, "VIP users: " + str(VIP_USERS))
    else:
      send_msg(chat_id, "VIP is for admins only.")
  elif cmd == "/vipusers":
    if is_admin:
      send_msg(chat_id, "VIP users: " + str(VIP_USERS))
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
    send_msg(chat_id, "Use buttons: Live - Signals, Watchlist, History.")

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
