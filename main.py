import os, requests, time, threading
from datetime import datetime, timezone
from flask import Flask

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
API_KEY = os.environ.get("API_KEY", "") or os.environ.get("FOOTBALL_DATA_API_KEY", "")
API_URL = "https://api.football-data.org/v4/matches"
ADMIN_IDS = {7812534805}
ADMIN_ID = 7812534805
app = Flask(__name__)

@app.route("/")
def home():
  return "GoalAt60 Bot V2.9 - Live!"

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

KEYBOARD = {"keyboard": [[{"text": "🔍 Live Signals"}, {"text": "✅ Watchlist"}], [{"text": "👑 VIP"}, {"text": "❓ Help"}], [{"text": "❌ Unwatch"}]], "resize_keyboard": True, "is_persistent": True, "one_time_keyboard": False}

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
    msg = "<b>👋 Welcome to GoalAt60!</b>"
    msg = msg + "\n\n🎯 I find LIVE 2H Over 0.5 Goals signals."
    msg = msg + "\n⚽ Goal at 60' = profit. We hunt goals after 60 mins."
    msg = msg + "\n\n<b>Use the buttons below:</b>"
    msg = msg + "\n🔍 Live Signals - Check live signals now"
    msg = msg + "\n✅ Watchlist - Get auto alerts (every 15 min)"
    msg = msg + "\n❌ Unwatch - Stop alerts"
    msg = msg + "\n👑 VIP - Get Premium access"
    msg = msg + "\n❓ Help - Help"
    send_msg(chat_id, msg)
  elif cmd == "/myid":
    send_msg(chat_id, "Your ID is: " + str(chat_id) + "\nSend this ID to admin if needed.")
  elif cmd == "/help":
    msg = "🔍 Live Signals - Live signals"
    msg = msg + "\n✅ Watchlist - Auto alerts ON"
    msg = msg + "\n❌ Unwatch - Auto alerts OFF"
    msg = msg + "\n👑 VIP - Premium"
    msg = msg + "\nOr just tap the buttons below 👇"
    send_msg(chat_id, msg)
  elif cmd == "/live":
    send_msg(chat_id, "🔍 Scanning live matches... please wait 10s")
    fixtures = get_today_fixtures()
    found = []
    for f in fixtures:
      a = analyze_fixture(f)
      if a:
        found.append(a)
    if not found:
      msg = "😔 No strong 2H signals right now."
      msg = msg + "\n\nScanned: " + str(len(fixtures)) + " fixtures"
      msg = msg + "\nAPI: " + str(LAST_API_DEBUG)
      send_msg(chat_id, msg)
    else:
      for a in found[:5]:
        send_msg(chat_id, format_alert(a))
  elif cmd == "/watchlist":
    WATCHLIST.add(chat_id)
    msg = "✅ <b>You're on Watchlist!</b>"
    msg = msg + "\n\nYou'll get auto alerts every 15 mins when a strong 2H signal appears."
    send_msg(chat_id, msg)
  elif cmd == "/unwatch":
    WATCHLIST.discard(chat_id)
    send_msg(chat_id, "❌ Removed from Watchlist.")
  elif cmd == "/vip":
    if chat_id in VIP_USERS:
      send_msg(chat_id, "👑 You are already VIP! You get all signals.")
      return
    msg = "<b>👑 GoalAt60 PREMIUM</b>"
    msg = msg + "\n\n✅ All Live 2H signals"
    msg = msg + "\n✅ Auto alerts instantly"
    msg = msg + "\n✅ VIP-only high confidence picks"
    msg = msg + "\n\n💰 <b>Pay via MPESA:</b>"
    msg = msg + "\n📱 <b>+25499965646</b>"
    msg = msg + "\nName: GoalAt60"
    msg = msg + "\n\n🧾 After paying, SEND SCREENSHOT HERE in this chat."
    msg = msg + "\n\nYour ID: " + str(chat_id)
    msg = msg + "\n\n👑 Admin: @Agentt001x"
    send_msg(chat_id, msg)
  elif cmd == "/approve":
    if not is_admin:
      send_msg(chat_id, "🚫 Admin only.")
      return
    parts = text.strip().split()
    if len(parts) < 2:
      send_msg(chat_id, "Use: /approve 123456789")
      return
    target = parts[1]
    if not target.isdigit():
      send_msg(chat_id, "ID must be numbers. Use: /approve 123456789")
      return
    target_id = int(target)
    VIP_USERS.add(target_id)
    WATCHLIST.add(target_id)
    send_msg(chat_id, "✅ Approved " + target + " as VIP.")
    send_msg(target_id, "🎉 ✅ <b>You are now VIP!</b>\n\nWelcome to GoalAt60 PREMIUM. You will now get all VIP signals.")
  elif cmd == "/removevip":
    if not is_admin:
      send_msg(chat_id, "🚫 Admin only.")
      return
    parts = text.strip().split()
    if len(parts) < 2:
      send_msg(chat_id, "Use: /removevip 123456789")
      return
    target_id = int(parts[1])
    VIP_USERS.discard(target_id)
    send_msg(chat_id, "❌ Removed " + parts[1] + " from VIP.")
    send_msg(target_id, "❌ Your VIP has expired. Tap 👑 VIP to renew.")
  elif cmd == "/vipusers":
    if not is_admin:
      send_msg(chat_id, "🚫 Admin only.")
      return
    if len(VIP_USERS) == 0:
      send_msg(chat_id, "No VIP users yet.")
      return
    msg = "👑 VIP Users (" + str(len(VIP_USERS)) + "):"
    for uid in list(VIP_USERS):
      msg = msg + "\n- " + str(uid)
    send_msg(chat_id, msg)
  elif cmd == "/debug":
    if not is_admin:
      send_msg(chat_id, "🚫 Admin only.")
      return
    msg = "<b>🔧 DEBUG V2.9</b>"
    msg = msg + "\n\nTime: " + datetime.now().strftime("%H:%M:%S")
    msg = msg + "\nAPI Last: " + str(LAST_API_DEBUG)
    msg = msg + "\nWatchlist: " + str(len(WATCHLIST)) + " users"
    msg = msg + "\nVIP: " + str(len(VIP_USERS)) + " users"
    msg = msg + "\nAlerted IDs: " + str(len(ALERTED))
    msg = msg + "\nLast Alert: " + str(LAST_ALERT_SENT)
    send_msg(chat_id, msg)
  elif cmd == "/testalert" and is_admin:
    send_msg(chat_id, "🧪 Test alert...")
    test = {"league": "TEST LEAGUE", "home": "Test Home", "away": "Test Away", "score": "0-0", "elapsed": 65, "conf": 85, "reasons": ["Test"]}
    for uid in list(WATCHLIST):
      send_msg(uid, format_alert(test))
  else:
    send_msg(chat_id, "Unknown command. Tap a button below 👇 or try /help")

threading.Thread(target=auto_alert_loop, daemon=True).start()
threading.Thread(target=get_updates_loop, daemon=True).start()

if __name__ == "__main__":
  print("GOALAT60 V2.9 MAIN STARTED", flush=True)
  while True:
    time.sleep(3600)
