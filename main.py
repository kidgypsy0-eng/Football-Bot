import os
import requests
import time
import threading
from datetime import datetime, timedelta, timezone
from flask import Flask

# ================= CONFIG - NO SECRETS IN CODE =================
# Set these in Render -> Environment Variables
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
API_KEY = os.environ.get("API_KEY", "")
API_HOST = "v3.football.api-sports.io"
API_URL = f"https://{API_HOST}/fixtures"
ADMIN_IDS = [7812543805]
PAYBILL = "522522"
ACCOUNT = "1350293835"

app = Flask(__name__)
@app.route("/")
def home():
    return "BeepBet Bot V2.3 is Live!"

def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port, threaded=True, use_reloader=False)

threading.Thread(target=run_web, daemon=True).start()

# ================= STATE =================
LAST_API_DEBUG = {"time": "never", "status": "not called yet", "fixtures": 0, "errors": ""}
LAST_API_ERROR = ""
LAST_ALERT_SENT = "none yet"
ALERTED = set()
WATCHLIST = set()
LAST_ALERT_TIME = 0

# ================= API =================
def get_today_fixtures():
    global LAST_API_DEBUG, LAST_API_ERROR
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).strftime("%Y-%m-%d")
    headers = {"x-rapidapi-key": API_KEY, "x-rapidapi-host": API_HOST}
    attempts = [
        {"date": today, "live": "all"},
        {"date": tomorrow, "live": "all"},
        {"from": today, "to": tomorrow, "live": "all"},
    ]
    for i, params in enumerate(attempts):
        try:
            r = requests.get(API_URL, headers=headers, params=params, timeout=20)
            data = r.json()
            results = data.get("results", 0)
            errors = data.get("errors", {})
            fixtures = data.get("response", [])
            LAST_API_DEBUG = {"time": datetime.now().strftime("%H:%M:%S"), "status": r.status_code, "fixtures": results, "errors": str(errors)[:200]}
            if errors:
                LAST_API_ERROR = str(errors)[:300]
            if results > 0:
                print(f"API TRY {i+1} OK: {results} fixtures", flush=True)
                return fixtures
        except Exception as e:
            LAST_API_DEBUG = {"time": datetime.now().strftime("%H:%M:%S"), "status": "EXCEPTION", "fixtures": 0, "errors": str(e)[:200]}
            LAST_API_ERROR = str(e)[:300]
            print(f"API TRY {i+1} FAIL: {e}", flush=True)
    return []

def send_msg(chat_id, text):
    try:
        requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json={"chat_id": chat_id, "text": text, "parse_mode": "HTML"}, timeout=15)
    except Exception as e:
        print(f"SEND FAIL: {e}", flush=True)

# ================= LOGIC =================
def analyze_fixture(f):
    try:
        league = f["league"]["name"]
        home = f["teams"]["home"]["name"]
        away = f["teams"]["away"]["name"]
        status = f["fixture"]["status"]["short"]
        elapsed = f["fixture"]["status"]["elapsed"] or 0
        hg = f["goals"]["home"] or 0
        ag = f["goals"]["away"] or 0
        total = hg + ag
        if status not in ["2H", "HT"]:
            return None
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
        if "Premier" in league or "La Liga" in league or "Serie A" in league or "Bundesliga" in league or "Ligue 1" in league:
            confidence += 10
            reasons.append("Top league quality")
        if confidence >= 65:
            return {"league": league, "home": home, "away": away, "score": f"{hg}-{ag}", "elapsed": elapsed, "conf": min(confidence, 92), "reasons": reasons, "fid": f["fixture"]["id"]}
        return None
    except Exception as e:
        print(f"ANALYZE FAIL: {e}", flush=True)
        return None

def format_alert(a):
    return f"""🚨 <b>LIVE 2H SIGNAL</b> 🚨

🏆 {a['league']}
⚽ {a['home']} vs {a['away']}
📊 Score: {a['score']} | ⏱️ {a['elapsed']}'
🎯 <b>Pick: Over 0.5 Goals 2H</b>
🔥 Confidence: {a['conf']}%

💡 Why: {', '.join(a['reasons'])}

⚠️ Bet responsibly. Stake small.
💎 BeepBet Premium"""

# ================= LOOPS =================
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
    cmd = text.strip().lower()
    is_admin = chat_id in ADMIN_IDS
    if cmd == "/start":
        send_msg(chat_id, """👋 <b>Welcome to BeepBet!</b>

🎯 I find LIVE 2H Over 0.5 Goals signals.

<b>Commands:</b>
/live - Check live signals now
/watchlist - Get auto alerts (every 15 min)
/unwatch - Stop alerts
/vip - Get Premium access
/help - Help""")
    elif cmd == "/help":
        send_msg(chat_id, "/live - Live signals\n/watchlist - Auto alerts ON\n/unwatch - Auto alerts OFF\n/vip - Premium\n/debug - Admin only")
    elif cmd == "/live":
        send_msg(chat_id, "🔍 Scanning live matches... please wait 10s")
        fixtures = get_today_fixtures()
        found = []
        for f in fixtures:
            a = analyze_fixture(f)
            if a:
                found.append(a)
        if not found:
            send_msg(chat_id, f"😔 No strong 2H signals right now.\n\nScanned: {len(fixtures)} fixtures\nAPI: {LAST_API_DEBUG}\n\nTry /watchlist for auto alerts when a signal appears.")
        else:
            for a in found[:5]:
                send_msg(chat_id, format_alert(a))
    elif cmd == "/watchlist":
        WATCHLIST.add(chat_id)
        send_msg(chat_id, f"✅ <b>You're on Watchlist!</b>\n\nYou'll get auto alerts every 15 mins when a strong 2H signal appears.\nWatching: {len(WATCHLIST)} users\n\nSend /unwatch to stop.")
    elif cmd == "/unwatch":
        WATCHLIST.discard(chat_id)
        send_msg(chat_id, "❌ Removed from Watchlist.")
    elif cmd == "/vip":
        send_msg(chat_id, f"""💎 <b>BeepBet PREMIUM</b>

✅ All Live 2H signals
✅ Auto alerts instantly
✅ VIP-only high confidence picks

💰 <b>Pay:</b>
Paybill: <b>{PAYBILL}</b>
Account: <b>{ACCOUNT}</b>

📩 After paying, send screenshot here.

👑 Admin: @BeepBetAdmin""")
    elif cmd == "/debug":
        if not is_admin:
            send_msg(chat_id, "⛔ Admin only.")
            return
        send_msg(chat_id, f"""🔧 <b>DEBUG V2.3</b>

Time: {datetime.now().strftime('%H:%M:%S')}
API Last: {LAST_API_DEBUG}
API Error: {LAST_API_ERROR or 'none'}
Watchlist: {len(WATCHLIST)} users
Alerted IDs: {len(ALERTED)}
Last Alert: {LAST_ALERT_SENT}
""")
    elif cmd == "/testalert" and is_admin:
        send_msg(chat_id, "🧪 Test alert...")
        test = {"league": "TEST LEAGUE", "home": "Test Home", "away": "Test Away", "score": "0-0", "elapsed": 65, "conf": 85, "reasons": ["Test signal"]}
        for uid in list(WATCHLIST) or [chat_id]:
            send_msg(uid, format_alert(test))
    else:
        send_msg(chat_id, "Unknown command. Try /help")

threading.Thread(target=auto_alert_loop, daemon=True).start()
threading.Thread(target=get_updates_loop, daemon=True).start()

if __name__ == "__main__":
    print("BEEPBET V2.3 MAIN STARTED", flush=True)
    while True:
        time.sleep(3600)
