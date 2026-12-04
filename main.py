import os
import json
import time
import threading
import requests
from flask import Flask

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0") or 0)
BASE = f"https://api.telegram.org/bot{BOT_TOKEN}"

DATA_DIR = "data"
os.makedirs(DATA_DIR, exist_ok=True)
USERS_FILE = os.path.join(DATA_DIR, "users.json")
HISTORY_FILE = os.path.join(DATA_DIR, "history.json")
VIP_FILE = os.path.join(DATA_DIR, "vip.json")
WATCHLIST_FILE = os.path.join(DATA_DIR, "watchlist.json")

API_KEY = os.environ.get("API_KEY", "")
API_HOST = "api-football-v1.p.rapidapi.com"

LEAGUES = {
    "EPL": 39,
    "La Liga": 140,
    "Serie A": 135,
    "Bundesliga": 78,
    "Ligue 1": 61,
    "UCL": 2,
}

def load_json(path, default):
    try:
        if os.path.exists(path):
            with open(path, "r") as f:
                return json.load(f)
    except Exception:
        pass
    return default

def save_json(path, data):
    try:
        with open(path, "w") as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass

USERS = load_json(USERS_FILE, {})
HISTORY = load_json(HISTORY_FILE, [])
VIP_USERS = load_json(VIP_FILE, [])
WATCHLIST = load_json(WATCHLIST_FILE, {})

def save_all():
    save_json(USERS_FILE, USERS)
    save_json(HISTORY_FILE, HISTORY)
    save_json(VIP_FILE, VIP_USERS)
    save_json(WATCHLIST_FILE, WATCHLIST)

def send_msg(chat_id, text, reply_markup=None):
    try:
        payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        requests.post(f"{BASE}/sendMessage", json=payload, timeout=10)
    except Exception as e:
        print("send error:", e)

def show_menu(chat_id, text):
    kb = {
        "keyboard": [
            [{"text": "/start"}, {"text": "/today"}],
            [{"text": "/live"}, {"text": "/tomorrow"}],
            [{"text": "/leagues"}, {"text": "/watchlist"}],
            [{"text": "/history"}, {"text": "/myid"}],
        ],
        "resize_keyboard": True,
    }
    send_msg(chat_id, text, reply_markup=kb)

def fetch_league(league_id, season=2026):
    try:
        url = "https://api-football-v1.p.rapidapi.com/v3/fixtures"
        headers = {"X-RapidAPI-Key": API_KEY, "X-RapidAPI-Host": API_HOST}
        params = {"league": league_id, "season": season}
        r = requests.get(url, headers=headers, params=params, timeout=15)
        return r.json().get("response", [])
    except Exception as e:
        print("fetch_league error:", e)
        return []

def get_team_form(team_id, last=5):
    try:
        url = "https://api-football-v1.p.rapidapi.com/v3/fixtures"
        headers = {"X-RapidAPI-Key": API_KEY, "X-RapidAPI-Host": API_HOST}
        params = {"team": team_id, "last": last}
        r = requests.get(url, headers=headers, params=params, timeout=15)
        data = r.json().get("response", [])
        form = []
        for m in data:
            goals = m.get("goals", {})
            home = m.get("teams", {}).get("home", {})
            away = m.get("teams", {}).get("away", {})
            hg = goals.get("home")
            ag = goals.get("away")
            if hg is None or ag is None:
                continue
            if home.get("id") == team_id:
                if hg > ag:
                    form.append("W")
                elif hg == ag:
                    form.append("D")
                else:
                    form.append("L")
            else:
                if ag > hg:
                    form.append("W")
                elif ag == hg:
                    form.append("D")
                else:
                    form.append("L")
        return "".join(form)
    except Exception:
        return ""
def fetch_next_matches(days=3):
    out = []
    for name, lid in LEAGUES.items():
        try:
            fixtures = fetch_league(lid)
            for m in fixtures:
                fixture = m.get("fixture", {})
                status = fixture.get("status", {}).get("short", "")
                if status != "NS":
                    continue
                home = m.get("teams", {}).get("home", {})
                away = m.get("teams", {}).get("away", {})
                out.append({
                    "league": name,
                    "home": home.get("name", "?"),
                    "away": away.get("name", "?"),
                    "home_id": home.get("id"),
                    "away_id": away.get("id"),
                    "date": fixture.get("date", "")[:16].replace("T", " "),
                })
        except Exception:
            continue
    return out

def fetch_live_scores():
    out = []
    for name, lid in LEAGUES.items():
        try:
            fixtures = fetch_league(lid)
            for m in fixtures:
                fixture = m.get("fixture", {})
                status = fixture.get("status", {}).get("short", "")
                if status not in ["1H", "2H", "HT", "ET", "P", "LIVE"]:
                    continue
                home = m.get("teams", {}).get("home", {})
                away = m.get("teams", {}).get("away", {})
                goals = m.get("goals", {})
                out.append({
                    "league": name,
                    "home": home.get("name", "?"),
                    "away": away.get("name", "?"),
                    "hg": goals.get("home", 0),
                    "ag": goals.get("away", 0),
                    "minute": fixture.get("status", {}).get("elapsed", 0),
                })
        except Exception:
            continue
    return out

def fetch_team_next(team_name):
    team_name = team_name.lower()
    for name, lid in LEAGUES.items():
        fixtures = fetch_league(lid)
        for m in fixtures:
            fixture = m.get("fixture", {})
            if fixture.get("status", {}).get("short") != "NS":
                continue
            home = m.get("teams", {}).get("home", {})
            away = m.get("teams", {}).get("away", {})
            if team_name in str(home.get("name", "")).lower() or team_name in str(away.get("name", "")).lower():
                return {"league": name, "home": home.get("name"), "away": away.get("name"), "date": fixture.get("date", "")[:16].replace("T", " ")}
    return None

def handle_message(chat_id, text, user_id):
    t = text.strip()
    low = t.lower()
    is_admin = (user_id == ADMIN_ID)
    parts = t.split()
    cmd = parts[0].lower() if parts else ""
    USERS[str(chat_id)] = {"id": user_id, "last": t, "time": time.time()}
    save_all()

    if cmd == "/start":
        show_menu(chat_id, "👋 <b>Welcome to BetSignal Bot!</b>\n\nUse the menu below:\n/today - Today's matches\n/live - Live scores\n/tomorrow - Tomorrow matches\n/leagues - Leagues\n/watchlist - Your watchlist\n/history - Past predictions\n/myid - Your ID")
        return
    if cmd == "/debug":
        try:
            r = requests.get("https://api-football-v1.p.rapidapi.com/v3/status", headers={"X-RapidAPI-Key": API_KEY, "X-RapidAPI-Host": API_HOST}, timeout=10)
            show_menu(chat_id, f"API status: {r.status_code}\n{str(r.text)[:600]}")
        except Exception as e:
            show_menu(chat_id, f"Debug error: {e}")
        return
        
    if cmd == "/myid":
        show_menu(chat_id, f"🆔 Your ID: <code>{user_id}</code>\nChat ID: <code>{chat_id}</code>")
        return

    if cmd == "/today":
        ms = fetch_next_matches(1)
        if not ms:
            show_menu(chat_id, "No matches found today.")
            return
        lines = ["📅 <b>Today / Upcoming</b>\n"]
        for m in ms[:20]:
            lines.append(f"{m['league']}: {m['home']} vs {m['away']} - {m['date']}")
        show_menu(chat_id, "\n".join(lines))
        return

    if cmd == "/tomorrow":
        ms = fetch_next_matches(3)
        if not ms:
            show_menu(chat_id, "No matches found.")
            return
        lines = ["📅 <b>Upcoming</b>\n"]
        for m in ms[:20]:
            lines.append(f"{m['league']}: {m['home']} vs {m['away']} - {m['date']}")
        show_menu(chat_id, "\n".join(lines))
        return

    if cmd == "/live":
        ms = fetch_live_scores()
        if not ms:
            show_menu(chat_id, "No live matches right now.")
            return
        lines = ["🔴 <b>Live Scores</b>\n"]
        for m in ms[:20]:
            lines.append(f"{m['league']}: {m['home']} {m['hg']}-{m['ag']} {m['away']} ({m['minute']}')")
        show_menu(chat_id, "\n".join(lines))
        return

    if cmd == "/leagues":
        txt = "🏆 <b>Leagues</b>\n\n" + "\n".join([f"• {k}" for k in LEAGUES.keys()])
        show_menu(chat_id, txt)
        return
    if cmd == "/approve" and is_admin:
        if len(parts) < 2:
            show_menu(chat_id, "Usage: /approve <user_id>")
            return
        try:
            nid = int(parts[1])
            if nid not in VIP_USERS:
                VIP_USERS.append(nid)
                save_all()
            show_menu(chat_id, f"✅ Approved {nid} as VIP")
        except Exception:
            show_menu(chat_id, "Invalid ID")
        return

    if cmd == "/removevip" and is_admin:
        if len(parts) < 2:
            show_menu(chat_id, "Usage: /removevip <user_id>")
            return
        try:
            nid = int(parts[1])
            if nid in VIP_USERS:
                VIP_USERS.remove(nid)
                save_all()
            show_menu(chat_id, f"❌ Removed VIP {nid}")
        except Exception:
            show_menu(chat_id, "Invalid ID")
        return

    if cmd == "/vipusers" and is_admin:
        if VIP_USERS:
            show_menu(chat_id, "👑 VIP Users:\n" + "\n".join([str(x) for x in VIP_USERS]))
        else:
            show_menu(chat_id, "No VIP users yet.")
        return

    if cmd in ["/testsignal", "/signal", "/vip"] and is_admin:
        show_menu(chat_id, "📡 Test signal sent to VIPs (admin test).")
        return

    if cmd == "/watchlist":
        show_menu(chat_id, "⭐ Your watchlist is empty for now. Use /addwatch TeamName")
        return

    if cmd == "/history":
        if not HISTORY:
            show_menu(chat_id, "No history yet.")
        else:
            lines = ["📜 <b>History</b>\n"]
            for h in HISTORY[-10:]:
                lines.append(str(h))
            show_menu(chat_id, "\n".join(lines))
        return

    if low.startswith("/team "):
        q = t[6:].strip()
        res = fetch_team_next(q)
        if res:
            show_menu(chat_id, f"🔍 {res['home']} vs {res['away']}\nLeague: {res['league']}\nDate: {res['date']}")
        else:
            show_menu(chat_id, "Team not found in upcoming matches.")
        return

    show_menu(chat_id, "I didn't understand that. Use /start to see the menu.")

def get_updates(offset=None):
    try:
        params = {"timeout": 30}
        if offset:
            params["offset"] = offset
        r = requests.get(f"{BASE}/getUpdates", params=params, timeout=35)
        return r.json().get("result", [])
    except Exception as e:
        print("getUpdates error:", e)
        return []

def poll_updates():
    offset = None
    while True:
        try:
            updates = get_updates(offset)
            for u in updates:
                offset = u["update_id"] + 1
                msg = u.get("message", {})
                chat = msg.get("chat", {})
                chat_id = chat.get("id")
                user_id = msg.get("from", {}).get("id", chat_id)
                text = msg.get("text", "")
                if chat_id and text:
                    handle_message(chat_id, text, user_id)
        except Exception as e:
            print("poll error:", e)
        time.sleep(2)

app = Flask(__name__)

@app.route("/")
def home():
    return "Bot is running!"

def keep_alive():
    try:
        app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
    except Exception as e:
        print("flask error:", e)

if __name__ == "__main__":
    threading.Thread(target=poll_updates, daemon=True).start()
    keep_alive()
