import os
import requests
import time
import threading
from datetime import datetime, timedelta, timezone
from flask import Flask

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
API_KEY = os.environ.get("API_KEY", "") or os.environ.get("FOOTBALL_DATA_API_KEY", "")
API_URL = "https://api.football-data.org/v4/matches"
ADMIN_IDS = {7812534805}

app = Flask(__name__)
@app.route("/")
def home():
    return "GoalAt60 Bot V2.7 - Football-Data.org - Live!"

def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port, threaded=True, use_reloader=False)

threading.Thread(target=run_web, daemon=True).start()

LAST_API_DEBUG = "not called yet"
LAST_API_ERROR = ""
LAST_ALERT_SENT = "none yet"
ALERTED = set()
WATCHLIST = set()
LAST_ALERT_TIME = 0

def get_today_fixtures():
    global LAST_API_DEBUG, LAST_API_ERROR
    headers = {"X-Auth-Token": API_KEY}
    attempts = [{"status": "LIVE"}, {"status": "IN_PLAY,PAUSED,LIVE"}]
    for i, params in enumerate(attempts):
        try:
            r = requests.get(API_URL, headers=headers, params=params, timeout=20)
            data = r.json()
            results = len(data.get("matches", []))
            fixtures = data.get("matches", [])
            errors = data.get("message", "")
            LAST_API_DEBUG = "time=" + datetime.now().strftime("%H:%M:%S") + " status=" + str(r.status_code) + " fixtures=" + str(results) + " errors=" + str(errors)[:200]
            if errors:
                LAST_API_ERROR = str(errors)[:200]
            if results > 0:
                print("API TRY OK: " + str(results) + " fixtures", flush=True)
                return fixtures
            print("API TRY OK but 0 fixtures", flush=True)
            if r.status_code == 200:
                return []
        except Exception as e:
            LAST_API_DEBUG = "EXCEPTION: " + str(e)[:200]
            LAST_API_ERROR = str(e)[:200]
            print("API TRY FAIL: " + str(e), flush=True)
    return []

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
        requests.post("https://api.telegram.org/bot" + BOT_TOKEN + "/sendMessage", json={"chat_id": chat_id, "text": text, "parse_mode": "HTML", "reply_markup": KEYBOARD}, timeout=15)
    except Exception as e:
        print("SEND FAIL: " + str(e), flush=True)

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
