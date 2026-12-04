import os, time, threading, requests, json
from flask import Flask

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_IDS = [5350751407]

# --- PERSISTENT STORAGE (survives restart) ---
def load_json(name, default):
  try:
    if os.path.exists(name):
      with open(name, "r") as f: return json.load(f)
  except: pass
  return default

def save_json(name, data):
  try:
    with open(name, "w") as f: json.dump(data, f)
  except Exception as e: print("SAVE ERROR", e, flush=True)

VIP_USERS = set(load_json("vip.json", [5350751407]))
HISTORY = load_json("history.json", [])
SENT_SIGNALS = set(load_json("sent.json", []))
PENDING = load_json("pending.json", [])  # signals waiting for result
FORM_CACHE = {}

LEAGUES = [
  "aus.1", "jpn.1", "kor.1", "chn.1", "tha.1", "idn.1", "mys.1", "vnm.1", "ind.1", "sgp.1", "phl.1",
  "eng.1", "eng.2", "esp.1", "esp.2", "ita.1", "ita.2", "ger.1", "ger.2", "fra.1", "fra.2",
  "ned.1", "por.1", "bel.1", "sui.1", "aut.1", "sco.1", "tur.1", "gre.1", "pol.1", "ukr.1",
  "uefa.champions", "uefa.europa", "uefa.europa.conf",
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
  except Exception as e: print("SEND ERROR", e, flush=True)

def show_menu(chat_id, text):
  send_msg(chat_id, text, reply_markup=KEYBOARD)

def fetch_league(league):
  try:
    r = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/scoreboard", timeout=10)
    return r.json().get("events", [])
  except: return []

def get_team_form(team_id, league):
  if team_id in FORM_CACHE: return FORM_CACHE[team_id]
  try:
    r = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/teams/{team_id}/schedule", timeout=10)
    events = r.json().get("events", [])[:8]
    late = 0; checked = 0; goals_late = 0
    for ev in events:
      comps = ev.get("competitions", [{}])[0]
      for d in comps.get("details", []):
        try:
          clk = int(str(d.get("clock", {}).get("displayValue", "0'")).replace("'", "").replace("+", ""))
          if clk >= 60 and str(d.get("team", {}).get("id")) == str(team_id):
            goals_late += 1
        except: pass
      if ev.get("status", {}).get("type", {}).get("state") == "post":
        checked += 1
        # count game as late if that team had a late goal in details - simplified: use goals_late check per game
        # We approximate: if any detail in this game was late for this team
        has = any(str(d.get("team", {}).get("id")) == str(team_id) and int(str(d.get("clock", {}).get("displayValue", "0'")).replace("'", "").replace("+", "").split()[0] or 0) >= 60 for d in comps.get("details", []) if d.get("clock"))
        if has: late += 1
    res = (late, checked, goals_late)
    FORM_CACHE[team_id] = res
    return res
  except: return (0, 0, 0)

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
    if m["minute"] < 60 or m["minute"] > 80 or m["total"] > 1 or m["id"] in SENT_SIGNALS: continue
    hl, hn, _ = get_team_form(m["hid"], m["league"])
    al, an, _ = get_team_form(m["aid"], m["league"])
    if not (hl >= 2 or al >= 2): continue
    SENT_SIGNALS.add(m["id"]); save_json("sent.json", list(SENT_SIGNALS))
    msg = f"🚨 GOAL AT 60' SIGNAL\n\n{m['home']} {m['hs']} - {m['as']} {m['away']}\nMinute: {m['clock']} | League: {m['league']}\n\n📊 FORM (Last 5-8):\n{m['home']}: Late in {hl}/{hn}\n{m['away']}: Late in {al}/{an}\n\nStrategy: Over 0.5 Goals / Next Goal"
        HISTORY.append("Pending " + m["home"] + " vs " + m["away"] + " - 60 Signal " + str(m["hs"]) + "-" + str(m["as"]))
