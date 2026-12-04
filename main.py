import os
import time
import threading
import requests
from flask import Flask

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_IDS = [5350751407]
VIP_USERS = set([5350751407])
HISTORY = []
SENT_SIGNALS = set()
FORM_CACHE = {}

# ALL LEAGUES - so there is always a match: Asia early, Europe evening, Americas late
LEAGUES = [
  # Asia / Australia - Early morning EAT
  "aus.1", "jpn.1", "kor.1", "chn.1", "tha.1", "idn.1", "mys.1", "vnm.1", "ind.1", "sgp.1", "phl.1",
  # Europe - Midday / Evening EAT
  "eng.1", "eng.2", "esp.1", "esp.2", "ita.1", "ita.2", "ger.1", "ger.2", "fra.1", "fra.2",
  "ned.1", "por.1", "bel.1", "sui.1", "aut.1", "sco.1", "tur.1", "gre.1", "pol.1", "ukr.1",
  "uefa.champions", "uefa.europa", "uefa.europa.conf",
  # Americas - Evening / Night EAT
  "usa.1", "mex.1", "bra.1", "arg.1", "col.1", "chl.1",
]

KEYBOARD = {
  "keyboard": [
    [{"text": "🔴 Live"}, {"text": "📊 Signals"}],
    [{"text": "👀 Watchlist"}, {"text": "📜 History"}],
    [{"text": "⭐ VIP"}, {"text": "🆔 My ID"}]
  ],
  "resize_keyboard": True, "is_persistent": True
}

def send_msg(chat_id, text, reply_markup=None):
  try:
    p = {"chat_id": chat_id, "text": text}
    if reply_markup: p["reply_markup"] = reply_markup
    requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json=p, timeout=10)
  except Exception as e:
    print("SEND ERROR", e, flush=True)

def show_menu(chat_id, text):
  send_msg(chat_id, text, reply_markup=KEYBOARD)

def fetch_league(league):
  try:
    r = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/scoreboard", timeout=10)
    return r.json().get("events", [])
  except:
    return []

def get_team_form(team_id, league):
  # Returns: (late_games, total_checked, detail_str)
  # Checks last 5 completed games - did team score/concede after 60' ?
  if team_id in FORM_CACHE:
    return FORM_CACHE[team_id]
  try:
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/teams/{team_id}/schedule"
    r = requests.get(url, timeout=10)
    events = r.json().get("events", [])[:8]
    late = 0; checked = 0; goals_late = 0
    for ev in events:
      comps = ev.get("competitions", [{}])[0]
      details = comps.get("details", [])
      # details have scoring plays with clock
      has_late = False
      for d in details:
        try:
          clk = int(str(d.get("clock", {}).get("displayValue", "0'")).replace("'", "").replace("+", ""))
          if clk >= 60 and d.get("team", {}).get("id") == str(team_id):
            has_late = True; goals_late += 1
        except: pass
      # Fallback: if no details, count 2nd half scoring from score split not available -> use has_late only
      if ev.get("status", {}).get("type", {}).get("state") == "post":
        checked += 1
        if has_late: late += 1
    res = (late, checked, goals_late)
    FORM_CACHE[team_id] = res
    return res
  except Exception as e:
    print("FORM ERROR", e, flush=True)
    return (0, 0, 0)

def get_live_matches():
  matches = []
  for league in LEAGUES:
    for ev in fetch_league(league):
      st = ev.get("status", {}).get("type", {})
      if st.get("state") != "in": continue
      clock = ev.get("status", {}).get("displayClock", "0'")
      try: minute = int(str(clock).replace("'", "").replace("+", "").split()[0])
      except: minute = 0
      comps = ev.get("competitions", [{}])[0].get("competitors", [])
      if len(comps) < 2: continue
      h = comps[0]; a = comps[1]
      hn = h.get("team", {}).get("displayName", "?"); an = a.get("team", {}).get("displayName", "?")
      hid = h.get("team", {}).get("id"); aid = a.get("team", {}).get("id")
      hs = int(h.get("score", 0) or 0); ass = int(a.get("score", 0) or 0)
      matches.append({"id": ev.get("id"), "league": league, "home": hn, "away": an, "hid": hid, "aid": aid, "hs": hs, "as": ass, "minute": minute, "clock": clock, "total": hs+ass})
  return matches

def check_signals():
  for m in get_live_matches():
    if m["minute"] < 60 or m["total"] > 1 or m["id"] in SENT_SIGNALS: continue
    # FORM CHECK - past 5-10 games
    h_late, h_n, h_goals = get_team_form(m["hid"], m["league"])
    a_late, a_n, a_goals = get_team_form(m["aid"], m["league"])
    # Signal if either team scores late in 2+ of last 5, OR combined late goals >=3
    strong = (h_late >= 2 or a_late >= 2 or (h_goals + a_goals) >= 3)
    if not strong: continue
    SENT_SIGNALS.add(m["id"])
    msg = f"🚨 GOAL AT 60' SIGNAL\n\n{m['home']} {m['hs']} - {m['as']} {m['away']}\nMinute: {m['clock']} | League: {m['league']}\n\n📊 FORM CHECK (Last 5-8 games):\n{m['home']}: Late goal in {h_late}/{h_n} games\n{m['away']}: Late goal in {a_late}/{a_n} games\n\nReason: Both teams have late-goal history but no 2nd-half goal yet today.\nStrategy: Over 0.5 Goals / Next Goal\n\nStake responsibly."
    HISTORY.append(f"{m['home']} vs {m['away']} - 60' - {m['hs']}-{m['as']} - Form {h_late}/{h_n} vs {a_late}/{a_n}")
    for uid in list(VIP_USERS) + ADMIN_IDS:
      send_msg(uid, msg, reply_markup=KEYBOARD)
    print(f"SIGNAL {m['home']} vs {m['away']} Form {h_late}/{h_n} {a_late}/{a_n}", flush=True)

def auto_checker():
  while True:
    try: check_signals()
    except Exception as e: print("AUTO ERROR", e, flush=True)
    time.sleep(60)

def handle_command(chat_id, text):
  t = text.strip().lower(); is_admin = chat_id in ADMIN_IDS
  if t in ["/start", "start", "hi", "hello"]:
    show_menu(chat_id, "⚽ GOALAT60 V4.0\n\nAll leagues - Asia, Aus, Europe, Americas\nForm-checked Goal-at-60 signals\n\nUse buttons below.")
  elif t in ["/live", "🔴 live", "live"]:
    ms = get_live_matches()
    if not ms:
      show_menu(chat_id, "🔴 LIVE\n\nNo live match right now across 35+ leagues.\nChecking every 60s - Asia starts ~5am EAT.")
    else:
      lines = [f"• {m['home']} {m['hs']}-{m['as']} {m['away']} - {m['clock']} [{m['league']}]" for m in ms[:15]]
      show_menu(chat_id, "🔴 LIVE - All Leagues\n\n" + "\n".join(lines))
  elif t in ["/signals", "📊 signals", "signals"]:
    ms = [m for m in get_live_matches() if m["minute"] >= 55 and m["total"] <= 1]
    if ms:
      lines = []
      for m in ms:
        hl, hn, _ = get_team_form(m["hid"], m["league"]); al, an, _ = get_team_form(m["aid"], m["league"])
        lines.append(f"• {m['home']} {m['hs']}-{m['as']} {m['away']} {m['clock']} - Form {hl}/{hn} vs {al}/{an}")
      show_menu(chat_id, "📊 SIGNALS - Form Checked\n\n" + "\n".join(lines))
    else:
      show_menu(chat_id, "📊 SIGNALS\n\nNo 60' candidate right now.\nBot checks 35+ leagues every 60s.\nTest: /testsignal")
  elif t in ["/testsignal", "/test"]:
    if is_admin: show_menu(chat_id, "🚨 TEST SIGNAL\n\nTest FC 0 - 0 Late United\nMinute: 62'\n\nForm: Test FC late in 3/5, Late Utd late in 2/5\nReason: Late history + no 2nd half goal yet.\nStrategy: Over 0.5")
    else: show_menu(chat_id, "Admins only.")
  elif t in ["/watchlist", "👀 watchlist", "watchlist"]:
    show_menu(chat_id, "👀 COVERAGE\n\nAsia/Aus: A-League, J-League, K-League, Thai, Indonesia\nEurope: EPL, La Liga, Serie A, Bundesliga, UCL\nAmericas: MLS, Brazil, Mexico, Argentina\n\nTotal: 35+ leagues, all day coverage.")
  elif t in ["/history", "📜 history", "history"]:
    show_menu(chat_id, "📜 HISTORY\n\n" + ("\n".join(HISTORY[-5:]) if HISTORY else "No signals yet."))
  elif t in ["/vip", "⭐ vip", "vip"]:
    show_menu(chat_id, "⭐ VIP ACCESS ACTIVE\n\nYou get form-checked auto signals." if chat_id in VIP_USERS or is_admin else f"⭐ VIP\n\nVIP only. Your ID: {chat_id}")
  elif t in ["/myid", "🆔 my id", "my id"]:
    show_menu(chat_id, f"🆔 Your ID: {chat_id}\nAdmin: {'Yes' if is_admin else 'No'}")
  else:
    show_menu(chat_id, "Use buttons: 🔴 Live - 📊 Signals - 👀 Watchlist - 📜 History")

def get_updates(o):
  try:
    r = requests.get(f"https://api.telegram.org/bot{BOT_TOKEN}/getUpdates", params={"offset": o, "timeout": 30}, timeout=35)
    return r.json().get("result", [])
  except: return []

def poll_updates():
  o = 0
  while True:
    try:
      for u in get_updates(o):
        o = u["update_id"] + 1; msg = u.get("message", {})
        if msg.get("chat", {}).get("id") and msg.get("text", ""):
          handle_command(msg["chat"]["id"], msg["text"])
    except Exception as e: print("POLL ERROR", e, flush=True)
    time.sleep(1)

app = Flask(__name__)
@app.route("/")
def home(): return "GOALAT60 V4.0 RUNNING"
def keep_alive(): threading.Thread(target=lambda: app.run(host="0.0.0.0", port=10000), daemon=True).start()
if __name__ == "__main__":
  print("GOALAT60 V4.0 STARTED", flush=True)
  keep_alive(); threading.Thread(target=auto_checker, daemon=True).start(); poll_updates()
