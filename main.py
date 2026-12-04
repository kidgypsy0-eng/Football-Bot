import os
import requests
import time
import threading
from datetime import datetime, timedelta, timezone
from flask import Flask

# ============ CONFIG - NO SECRETS IN CODE ============
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
# Use football-data.org key here. In Render, set API_KEY = your football-data.org key
API_KEY = os.environ.get("API_KEY", "") or os.environ.get("FOOTBALL_DATA_API_KEY", "")
API_URL = "https://api.football-data.org/v4/matches"
ADMIN_IDS = {7812534805}

app = Flask(__name__)
@app.route("/")
def home():
    return "GoalAt60 Bot V2.5 - Football-Data.org - Live!"

def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port, threaded=True, use_reloader=False)

threading.Thread(target=run_web, daemon=True).start()

# ============ STATE ============
LAST_API_DEBUG = {"time": "never", "status": "not called yet", "fixtures": 0, "errors": ""}
LAST_API_ERROR = ""
LAST_ALERT_SENT = "none yet"
ALERTED = set()
WATCHLIST = set()
LAST_ALERT_TIME = 0

# ============ API ============
def get_today_fixtures():
    global LAST_API_DEBUG, LAST_API_ERROR
    headers = {"X-Auth-Token": API_KEY}
    attempts = [
        {"status": "LIVE"},
        {"status": "IN_PLAY,PAUSED,LIVE"},
    ]
    for i, params in enumerate(attempts):
        try:
            r = requests.get(API_URL, headers=headers, params=params, timeout=20)
            data = r.json()
            results = len(data.get("matches", []))
            fixtures = data.get("matches", [])
            errors = data.get("message", "")
            LAST_API_DEBUG = {"time": datetime.now().strftime("%H:%M:%S"), "status": r.status_code, "fixtures": results, "errors": str(errors)[:300]}
            if errors:
                LAST_API_ERROR = str(errors)[:300]
            if results > 0:
                print(f"API TRY {i+1}: OK: {results} fixtures", flush=True)
                return fixtures
            print(f"API TRY {i+1}: OK but 0 fixtures, status={r.status_code}", flush=True)
            if r.status_code == 200:
                return []
        except Exception as e:
            LAST_API_DEBUG = {"time": datetime.now().strftime("%H:%M:%S"), "status": "EXCEPTION", "fixtures": 0, "errors": str(e)[:300]}
            LAST_API_ERROR = str(e)[:300]
            print(f"API TRY {i+1} FAIL: {e}", flush=True)
    return []

# ============ PERMANENT BUTTONS ============
KEYBOARD = {
    "keyboard": [
        [{"text": "🔍 Live Signals"}, {"text": "✅ Watchlist"}],
        [{"text": "👑 VIP"}, {"text": "❓ Help"}],
        [{"text": "❌ Unwatch"}]
    ],
    "resize_keyboard": True,
    "is_persistent": True,
    "one_time_keyboard": False
}

def send_msg(chat_id, text):
    try:
        requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json={"chat_id": chat_id, "text": text, "parse_mode": "HTML", "reply_markup": KEYBOARD}, timeout=15)
    except Exception as e:
        print(f"SEND FAIL: {e}", flush=True)

# ============ LOGIC ============
def get_elapsed(f):
    m = f.get("minute")
    if m:
        try:
            return int(m)
        except:
            pass
    try:
        start = datetime.fromisoformat(f.get("utcDate", "").replace("Z", "+00:00"))
        diff = (datetime.now(timezone.utc) - start).total_seconds() / 60
        if diff > 60:
            diff -= 15
        return int(max(0, min(90, diff)))
    except:
        return 0

def analyze_fixture(f):
    try:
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
            confidence += 55
            reasons.append("0-0 deadlock")
        elif total == 1:
            confidence += 45
            reasons.append("Only 1 goal so far")
        if elapsed >= 60:
            confidence += 20
            reasons.append(f"{elapsed}' pressure building")
        if elapsed >= 70:
            confidence += 10
            reasons.append("Late push")
        if any(x in league for x in ["Premier League", "La Liga", "Serie A", "Bundesliga", "Ligue 1", "Champions League", "Europa League", "Championship", "Eredivisie", "Primeira Liga"]):
            confidence += 10
            reasons.append("Top league quality")
        if confidence >= 65:
            return {"league": league, "home": home, "away": away, "score": f"{hg}-{ag}", "elapsed": elapsed, "conf": confidence, "fid": f.get("id"), "reasons": reasons}
        return None
    except Exception as e:
        print(f"ANALYZE FAIL: {e}", flush=True)
        return None

def format_alert(a):
    return f"""<b>🚨 LIVE 2H SIGNAL</b> 🚨

🏆 {a['league']}
⚽ {a['home']} vs {a['away']}
📊 Score: {a['score']} | ⏱️ {a['elapsed']}'
🎯 <b>Pick: Over 0.5 Goals 2H</b>
🔥 Confidence: {a['conf']}%

💡 Why: {', '.join(a['reasons'])}

⚠️ Bet responsibly. Stake small.
- GoalAt60"""

# ============ LOOPS ============
def auto_alert_loop():
    global LAST_ALERT_TIME, LAST_ALERT_SENT
    print("AUTO ALERT LOOP STARTED", flush=True)
    while True:
        try:
            if time.time() - LAST_ALERT_TIME < 900:
                time.sleep(60)
                continue
            fixtures = get_today_fixtures()
            found = 0
            for f in fixtures:
                a = analyze_fixture(f)
                if a and a["fid"] not in ALERTED:
                    ALERTED.add(a["fid"])
                    found += 1
                    for uid in list(WATCHLIST):
                        send_msg(uid, format_alert(a))
                    LAST_ALERT_SENT = f"{a['home']} vs {a['away']} at {datetime.now().strftime('%H:%M')}"
                    LAST_ALERT_TIME = time.time()
                    break
            if found == 0:
                print(f"SCAN DONE: {len(fixtures)} fixtures, 0 signals", flush=True)
            time.sleep(300)
        except Exception as e:
            print(f"LOOP FAIL: {e}", flush=True)
            time.sleep(60)

def get_updates_loop():
    print("TELEGRAM POLLING STARTED", flush=True)
    offset = 0
    while True:
        try:
            r = requests.get(f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates", params={"offset": offset, "timeout": 30}, timeout=35)
            data = r.json()
            for upd in data.get("result", []):
                offset = upd["update_id"] + 1
                msg = upd.get("message", {})
                text = msg.get("text", "")
                chat_id = msg.get("chat", {}).get("id")
                if not text or not chat_id:
                    continue
                handle_command(chat_id, text)
        except Exception as e:
            print(f"POLLING FAIL: {e}", flush=True)
            time.sleep(5)

def handle_command(chat_id, text):
    t = text.strip().lower()
    if "live" in t:
        cmd = "/live"
    elif "unwatch" in t:
        cmd = "/unwatch"
    elif "watchlist" in t:
        cmd = "/watchlist"
    elif "vip" in t:
        cmd = "/vip"
    elif "help" in t:
        cmd = "/help"
    else:
        cmd = t
    cmd = cmd.strip().lower()
    is_admin = chat_id in ADMIN_IDS
    if cmd == "/start":
        send_msg(chat_id, """<b>👋 Welcome to GoalAt60!</b>

🎯 I find LIVE 2H Over 0.5 Goals signals.
⚽ Goal at 60' = profit. We hunt goals after 60 mins.

<b>Use the buttons below:</b>
🔍 Live Signals - Check live signals now
✅ Watchlist - Get auto alerts (every 15 min)
❌ Unwatch - Stop alerts
👑 VIP - Get Premium access
❓ Help - Help""")
    elif cmd == "/help":
        send_msg(chat_id, "🔍 Live Signals - Live signals\n✅ Watchlist - Auto alerts ON\n❌ Unwatch - Auto alerts OFF\n👑 VIP - Premium\nOr just tap the buttons below 👇")
    elif cmd == "/live":
        send_msg(chat_id, "🔍 Scanning live matches... please wait 10s")
        fixtures = get_today_fixtures()
        found = []
        for f in fixtures:
            a = analyze_fixture(f)
            if a:
                found.append(a)
        if not found:
            send_msg(chat_id, f"😔 No strong 2H signals right now.\n\nScanned: {len(fixtures)} fixtures\nAPI: {LAST_API_DEBUG}")
        else:
            for a in found[:5]:
                send_msg(chat_id, format_alert(a))
    elif cmd == "/watchlist":
        WATCHLIST.add(chat_id)
        send_msg(chat_id, "✅ <b>You're on Watchlist!</b>\n\nYou'll get auto alerts every 15 mins when a strong 2H signal appears.")
    elif cmd == "/unwatch":
        WATCHLIST.discard(chat_id)
        send_msg(chat_id, "❌ Removed from Watchlist
