# main.py - Football Bot: football-data.org + TheSportsDB + 2nd Half Goal Alerts (60' + 75' Ladder)
import threading
import os, requests
from datetime import datetime, timedelta, timezone
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, ContextTypes
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, ContextTypes, MessageHandler, filters
from http.server import BaseHTTPRequestHandler, HTTPServer

def keep_alive():
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Bot is running")
        def log_message(self, *args):
            pass
    port = int(os.environ.get("PORT", 10000))
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()

threading.Thread(target=keep_alive, daemon=True).start()

BOT_TOKEN = os.getenv("BOT_TOKEN")
API_KEY = os.getenv("API_KEY")  # football-data.org key
ADMIN_ID = int(os.getenv("ADMIN_ID", "0") or 0)
VIP_CHAT_ID = int(os.getenv("VIP_CHAT_ID", "0") or 0)

WALLET = "0x39fe1e273d1c4233919d946f82fd7fb349ac66f8"
ADMIN_USERNAME = "@Agentt001x"  # <-- CHANGE THIS to your real @

FD_BASE = "https://api.football-data.org/v4"
FD_HEADERS = {"X-Auth-Token": API_KEY}
TSDB_BASE = "https://www.thesportsdb.com/api/v1/json/3"

# --- football-data.org: 12 FREE competitions ---
FD_LEAGUES = {
    "PL": "🏴󐁧󐁢󐁥󐁮󐁧󐁿 Premier League",
    "ELC": "🏴󐁧󐁢󐁥󐁮󐁧󐁿 Championship",
    "PD": "🇪🇸 La Liga",
    "SA": "🇮🇹 Serie A",
    "BL1": "🇩🇪 Bundesliga",
    "FL1": "🇫🇷 Ligue 1",
    "DED": "🇳🇱 Eredivisie",
    "PPL": "🇵🇹 Primeira Liga",
    "BSA": "🇧🇷 Brasileirão",
    "CL": "⭐ Champions League",
    "EC": "⭐ Euro Championship",
    "WC": "🌍 World Cup",
}
FD_CODES = "2021,2016,2014,2019,2002,2015,2003,2017,2013,2001,2018,2000"
# --- TheSportsDB: searched by name at runtime ---
TSDB_LEAGUES = {
    "SPL": ("🇸🇦 Saudi Pro League", "Saudi"),
    "ALEAGUE": ("🇦🇺 A-League", "A-League"),
    "J1": ("🇯🇵 J1 League", "J1 League"),
    "K1": ("🇰🇷 K League 1", "K League"),
    "CSL": ("🇨🇳 Chinese Super League", "Chinese Super League"),
    "ISL": ("🇮🇳 Indian Super League", "Indian Super League"),
    "MLS": ("🇺🇸 MLS", "Major League Soccer"),
    "ARG": ("🇦🇷 Argentina Primera", "Argentin"),
    "MX": ("🇲🇽 Liga MX", "Mexican Primera"),
    "TUR": ("🇹🇷 Turkish Super Lig", "Turkish Super Lig"),
    "SCO": ("🏴󐁧󐁢󐁳󐁣󐁴󐁿 Scottish Premiership", "Scottish Premier"),
    "BEL": ("🇧🇪 Belgian Pro League", "Belgian Pro League"),
    "SUI": ("🇨🇭 Swiss Super League", "Swiss Super League"),
    "AUT": ("🇦🇹 Austrian Bundesliga", "Austrian Bundesliga"),
    "LIB": ("⭐ Copa Libertadores", "Libertadores"),
}

_tsdb_id_cache = {}

def fd_get(path, params=None):
    try:
        r = requests.get(FD_BASE + path, headers=FD_HEADERS, params=params, timeout=15)
        if r.status_code != 200:
            print(f"FD {r.status_code}: {r.text[:200]}")
            return None
        return r.json()
    except Exception as e:
        print(f"FD error: {e}")
        return
        # ---------- Fetchers ----------
def fd_matches(date_from, date_to, status=None):
    out = []
    for code in FD_CODES.split(","):
        code = code.strip()
        if not code:
            continue
        params = {"competitions": code, "dateFrom": str(date_from), "dateTo": str(date_to)}
        if status:
            params["status"] = status
        data = fd_get("/matches", params)
        if data:
            out.extend(data.get("matches", []))
    return out
def tsdb_get(path, params=None):
    try:
        r = requests.get(f"https://www.thesportsdb.com/api/v1/json/3{path}", params=params, timeout=15)
        if r.ok:
            return r.json() or {}
        return {}
    except Exception:
        return {}
def tsdb_league_id(code):
    if code in _tsdb_id_cache:
        return _tsdb_id_cache[code]
    name = TSDB_LEAGUES[code][1]
    try:
        data = tsdb_get("search_all_leagues.php", {"l": name})
        leagues = (data or {}).get("leagues") or []
        for lg in leagues:
            if lg.get("strSport") == "Soccer":
                lid = lg.get("idLeague")
                _tsdb_id_cache[code] = lid
                return lid
        if leagues:
            lid = leagues[0].get("idLeague")
            _tsdb_id_cache[code] = lid
            return lid
    except Exception:
        pass
    return None
def tsdb_day(date_str):
    data = tsdb_get("/eventsday.php", {"d": date_str, "s": "Soccer"})
    events = (data or {}).get("events") or []
    out = []
    wanted_ids = {}
    for code in TSDB_LEAGUES:
        lid = tsdb_league_id(code)
        if lid: wanted_ids[str(lid)] = TSDB_LEAGUES[code][0]
    for e in events:
        if str(e.get("idLeague")) in wanted_ids:
            out.append(norm_tsdb(e, wanted_ids[str(e.get("idLeague"))]))
    return out

def tsdb_live():
    data = tsdb_get("/livescore.php", {"s": "Soccer"})
    events = (data or {}).get("events") or []
    out = []
    wanted_ids = {}
    for code in TSDB_LEAGUES:
        lid = tsdb_league_id(code)
        if lid: wanted_ids[str(lid)] = TSDB_LEAGUES[code][0]
    for e in events:
        if str(e.get("idLeague")) in wanted_ids:
            out.append(norm_tsdb(e, wanted_ids[str(e.get("idLeague"))]))
    return out

def tsdb_league_next(code, days=7):
    lid = tsdb_league_id(code)
    if not lid: return []
    data = tsdb_get("/eventsnextleague.php", {"id": lid})
    events = (data or {}).get("events") or []
    return [norm_tsdb(e, TSDB_LEAGUES[code][0]) for e in events[:20]]

# ---------- Formatting / Menu / Texts ----------
def norm_fd(m):
    sc = (m.get("score") or {}).get("fullTime") or {}
    st = m.get("status") or ""
    return {
        "id": f"FD-{m.get('id')}",
        "league": (m.get("competition") or {}).get("name", ""),
        "home": (m.get("homeTeam") or {}).get("name", "?"),
        "away": (m.get("awayTeam") or {}).get("name", "?"),
        "hs": sc.get("home") if sc.get("home") is not None else 0,
        "as": sc.get("away") if sc.get("away") is not None else 0,
        "status": "LIVE" if st in ("LIVE", "IN_PLAY", "PAUSED") else st,
        "minute": "",
        "time": (m.get("utcDate") or "")[11:16],
    }
    
def fmt(m): return f"{m['home']} {m['hs']}-{m['as']} {m['away']} ⏱️ {m['minute']}’" if m["status"] == "LIVE" else f"{m['home']} {m['hs']}-{m['as']} {m['away']} ✅ FT" if m["status"] == "FT" else f"{m['home']} vs {m['away']} 🕐 {m['time']}"
def menu(): return InlineKeyboardMarkup([[InlineKeyboardButton("⚽ Today", callback_data="today"), InlineKeyboardButton("🔴 Live", callback_data="live")], [InlineKeyboardButton("⏭️ Tomorrow", callback_data="tomorrow"), InlineKeyboardButton("🏆 Leagues", callback_data="leagues")], [InlineKeyboardButton("👑 VIP - Join", callback_data="vip"), InlineKeyboardButton("🧠 Strategy", callback_data="strategy")], [InlineKeyboardButton("💳 Pay / Activate", callback_data="pay"), InlineKeyboardButton("❓ Help", callback_data="help")]])
def main_keyboard():
    def main_keyboard(): return ReplyKeyboardMarkup([[KeyboardButton("⚽ Today"), KeyboardButton("🔴 Live")], [KeyboardButton("⏭️ Tomorrow"), KeyboardButton("🏆 Leagues")], [KeyboardButton("👑 VIP"), KeyboardButton("🧠 Strategy")], [KeyboardButton("💳 Pay"), KeyboardButton("❓ Help")]], resize_keyboard=True)
def leagues_text():
    t = "🏆 Europe (football-data.org)\n" + "\n".join(f"{k} - {v}" for k, v in FD_LEAGUES.items())
    t += "\n\n🌍 World (TheSportsDB - free)\n" + "\n".join(f"{k} - {v[0]}" for k, v in TSDB_LEAGUES.items())
    t += "\n\nSend /league PL  or  /league SPL  or  /league J1"
    return t

WELCOME_TEXT = """⚽ *Welcome to 2nd Half Goal Alerts*

We don't guess. We analyse value.

*📊 OUR STRATEGY - In 30 seconds:*
1️⃣ Form + H2H + injuries + motivation
2️⃣ We calculate our own fair odds
3️⃣ We ONLY alert when score is unchanged since HT at 60'
4️⃣ Flat staking 1-2% - no chasing, no martingale
5️⃣ Max 2-4 alerts / day. No alert = no bet.

*🆓 FREE:*
Scores, fixtures, live scores for 25+ leagues.

*⭐ VIP - What you get:*
✅ 60' 2nd Half Goal Alerts
✅ 75' Ladder Alert (2nd bet, same match, higher odds)
✅ Reasoning + exact stake + odds range to bet
✅ Live / in-play value alerts
✅ Bankroll guide + weekly review

*💰 PRICE:*
Weekly: £5
Monthly: £15 (save £5)

Tap ⭐ VIP below to join. 18+ | Bet responsibly. No pick is guaranteed."""

VIP_TEXT = """⭐ *VIP MEMBERSHIP*

*What you get:*
✅ 60' 2nd Half Goal Alert - Main bet
✅ 75' Ladder Alert - 2nd bet same match if still no 2nd half goal
✅ Reasoning + exact stake + odds range
✅ Live value alerts
✅ Bankroll tracker + weekly review

*What you DON'T get:*
❌ Guaranteed wins - nobody can guarantee that
❌ 100 odds / fixed matches - we don't do scams

*💰 PRICE:*
- Weekly - £5
- Monthly - £15 (best value)

*💳 HOW TO PAY:*
1. Send USDT (BEP20 / BSC) to:
`0x39fe1e273d1c4233919d946f82fd7fb349ac66f8`
Network: BSC - BNB Smart Chain (BEP20)
⚠️ Send ONLY USDT on BSC. Wrong network = lost funds.

2. Send to admin:
- Screenshot of payment
- TX Hash / TXID
- Weekly or Monthly?
- Your Telegram @

Admin: """ + ADMIN_USERNAME + """

3. We verify on BSCScan and activate you in under 2 hours.

Tap 💳 Pay for the wallet again."""

STRATEGY_TEXT = """📊 *OUR 2ND HALF GOAL STRATEGY*

We win long-term by finding VALUE in late goals.

*Rule:*
At 60', if score = Half-Time score (no 2nd half goal yet), we alert.

*Bet = Over (Current Total + 0.5)*
0-0 = Over 0.5
1-0 / 0-1 = Over 1.5
1-1 = Over 2.5
2-0 / 0-2 = Over 2.5
2-1 / 1-2 = Over 3.5
3-0+ = SKIP

*Odds Filter - MUST FOLLOW:*
Only bet if odds are in range. If below, SKIP.
Over 0.5: 1.40 - 2.20
Over 1.5: 1.50 - 2.40
Over 2.5: 1.60 - 2.80
Over 3.5: 1.80 - 3.50

*75' Ladder:*
If still no 2nd half goal at 75', we alert again.
Same bet, but ONLY if odds 2.00+
Stake 0.5% only - ladder, not chase.

*Staking:*
60' bet: 1% bankroll
75' ladder: 0.5% bankroll
Never chase a loss.

18+ | Gamble responsibly. Never bet money you can't afford to lose."""

PAY_TEXT = """💳 *PAY FOR VIP*

*Send USDT - BEP20 (BSC) ONLY*

Wallet:
`0x39fe1e273d1c4233919d946f82fd7fb349ac66f8`
Network: BSC - BNB Smart Chain (BEP20)

*Amounts:*
Weekly £5 = send equivalent USDT
Monthly £15 = send equivalent USDT
Check USDT/GBP rate on Binance at time of payment.

*After paying, send admin:*
1. Screenshot
2. TX Hash
3. Weekly / Monthly

Admin: """ + ADMIN_USERNAME + """

⚠️ Do NOT send on ERC20 / TRC20 - use BSC only."""
# ---------- Handlers ----------
async def start(update, context):
    await update.message.reply_text(WELCOME_TEXT, parse_mode="Markdown", reply_markup=main_keyboard())
    await update.message.reply_text("Choose below 👇", reply_markup=menu())

async def vip_cmd(update, context):
    await update.message.reply_text(VIP_TEXT, parse_mode="Markdown", reply_markup=menu())

async def strategy_cmd(update, context):
    await update.message.reply_text(STRATEGY_TEXT, parse_mode="Markdown", reply_markup=menu())

async def pay_cmd(update, context):
    await update.message.reply_text(PAY_TEXT, parse_mode="Markdown", reply_markup=menu())

async def help_cmd(update, context):
    await update.message.reply_text("❓ *HELP*\n\n📅 Today - today's fixtures\n🔴 Live - live scores\n📆 Tomorrow - tomorrow's fixtures\n🏆 Leagues - /league PL, /league SPL, /league J1\n⭐ VIP - join VIP\n📊 Strategy - how we pick\n💳 Pay - USDT payment details\n\nFor VIP activation, message admin with your TX Hash.", parse_mode="Markdown", reply_markup=menu())

async def debug(update, context):
    fd = fd_get("/competitions/PL")
    ts = tsdb_get("/searchteams.php", {"t": "Arsenal"})
    msg = ""
    msg += f"football-data.org: {'✅ OK ' + fd.get('name','') if fd else '❌ FAIL - check API_KEY in Render'}\n"
    msg += f"TheSportsDB: {'✅ OK' if ts else '❌ FAIL'}"
    await update.message.reply_text(msg)

async def handle(update, context):
    q = update.callback_query
    await q.answer()
    cmd = q.data
    today = datetime.now(timezone.utc).date()
    if cmd == "vip":
        await q.message.reply_text(VIP_TEXT, parse_mode="Markdown", reply_markup=menu()); return
    if cmd == "strategy":
        await q.message.reply_text(STRATEGY_TEXT, parse_mode="Markdown", reply_markup=menu()); return
    if cmd == "pay":
        await q.message.reply_text(PAY_TEXT, parse_mode="Markdown", reply_markup=menu()); return
    if cmd == "help":
        await q.message.reply_text("Use /help for all commands.", reply_markup=menu()); return
    if cmd == "today":
        ms = fd_matches(str(today), str(today)) + tsdb_day(str(today))
        txt = "📅 Today's Matches\n\n" + "\n\n".join(fmt(m) for m in ms[:30]) if ms else "No matches today."
        await q.message.reply_text(txt, reply_markup=menu())
    elif cmd == "tomorrow":
        t = today + timedelta(days=1)
        ms = fd_matches(str(t), str(t)) + tsdb_day(str(t))
        txt = "📆 Tomorrow\n\n" + "\n\n".join(fmt(m) for m in ms[:30]) if ms else "No matches tomorrow."
        await q.message.reply_text(txt, reply_markup=menu())
    elif cmd == "live":
        ms = fd_matches(str(today - timedelta(days=1)), str(today + timedelta(days=1)), status="LIVE")
        if not ms:
            ms = fd_matches(str(today - timedelta(days=1)), str(today + timedelta(days=1)), status="IN_PLAY")
        ms = ms + tsdb_live()
        txt = "🔴 Live\n\n" + "\n\n".join(fmt(m) for m in ms[:30]) if ms else "No live matches right now."
        await q.message.reply_text(txt, reply_markup=menu())
    elif cmd == "leagues":
        await q.message.reply_text(leagues_text(), reply_markup=menu())
    elif cmd == "world":
        txt = "🌍 World Leagues\n\n" + "\n".join(f"{k} - {v[0]}" for k, v in TSDB_LEAGUES.items())
        txt += "\n\nSend /league SPL for Saudi, /league ALEAGUE for Australia, /league J1 for Japan"
        await q.message.reply_text(txt, reply_markup=menu())

async def league_cmd(update, context):
    if not context.args:
        await update.message.reply_text(leagues_text(), reply_markup=menu()); return
    code = context.args[0].upper()
    today = datetime.now(timezone.utc).date()
    if code in FD_LEAGUES:
        data = fd_get(f"/competitions/{code}/matches", {"dateFrom": str(today), "dateTo": str(today + timedelta(days=7))})
        ms = [norm_fd(m) for m in (data or {}).get("matches", [])]
        txt = f"🏆 {FD_LEAGUES[code]}\n\n" + "\n\n".join(fmt(m) for m in ms[:20]) if ms else "No matches in next 7 days."
    elif code in TSDB_LEAGUES:
        ms = tsdb_league_next(code)
        txt = f"🌍 {TSDB_LEAGUES[code][0]}\n\n" + "\n\n".join(fmt(m) for m in ms[:20]) if ms else "No upcoming matches found (TheSportsDB may be slow, try again)."
    else:
        txt = "Unknown league code.\n\n" + leagues_text()
    await update.message.reply_text(txt, reply_markup=menu())

async def details_cmd(update, context):
    if not context.args:
        await update.message.reply_text("Usage: /details <ID> - copy ID from a match list", reply_markup=menu()); return
    mid = context.args[0].upper()
    if mid.startswith("FD-"):
        data = fd_get(f"/matches/{mid[3:]}")
        if not data: await update.message.reply_text("Match not found.", reply_markup=menu()); return
        await update.message.reply_text(fmt(norm_fd(data)), reply_markup=menu())
    elif mid.startswith("TS-"):
        data = tsdb_get("/lookupevent.php", {"id": mid[3:]})
        ev = ((data or {}).get("events") or [None])[0]
        if not ev: await update.message.reply_text("Match not found.", reply_markup=menu()); return
        await update.message.reply_text(fmt(norm_tsdb(ev)), reply_markup=menu())
    else:
        await update.message.reply_text("ID must start with FD- or TS-", reply_markup=menu())

async def myid(update, context):
    await update.message.reply_text(f"Your ID: {update.effective_user.id}")
    # ---------- 2ND HALF GOAL ALERT SYSTEM - LADDER ON ----------
ALERT_MIN_START = 58
ALERT_MIN_END = 65
LADDER_MIN_START = 73
LADDER_MIN_END = 78
LADDER_ENABLED = True  # ✅ LADDER ON
CHECK_EVERY_SECONDS = 120
tsdb_ht = {}  # mid -> (home, away) score at start of 2nd half
tsdb_alerted_75 = set()
alerted_60 = set()
pending_60 = {}
alerted_75 = set()

def get_bet_info(total_goals):
    if total_goals == 0:
        return ("Over 0.5", 1.40, 2.20, "1% bankroll")
    if total_goals == 1:
        return ("Over 1.5", 1.50, 2.40, "1% bankroll")
    if total_goals == 2:
        return ("Over 2.5", 1.60, 2.80, "1% bankroll")
    if total_goals == 3:
        return ("Over 3.5", 1.80, 3.50, "1% bankroll")
    return (None, 0, 0, "")

def get_ladder_info(total_goals):
    if total_goals == 0:
        return ("Over 0.5", 2.00, 3.50, "0.5% bankroll - ladder only")
    if total_goals == 1:
        return ("Over 1.5", 2.00, 3.80, "0.5% bankroll - ladder only")
    if total_goals == 2:
        return ("Over 2.5", 2.10, 4.00, "0.5% bankroll - ladder only")
    if total_goals == 3:
        return ("Over 3.5", 2.20, 4.50, "0.5% bankroll - ladder only")
    return (None, 0, 0, "")

def estimate_minute(utc_date_str):
    try:
        kickoff = datetime.fromisoformat(utc_date_str.replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        mins = int((now - kickoff).total_seconds() // 60)
        return mins
    except:
        return 0

async def send_alert(bot, text):
    target = VIP_CHAT_ID if VIP_CHAT_ID != 0 else ADMIN_ID
    if target == 0:
        print("No VIP_CHAT_ID / ADMIN_ID set")
        print(text)
        return
    try:
        await bot.send_message(chat_id=target, text=text, parse_mode="Markdown")
    except Exception as e:
        print(f"Alert send failed: {e}")
def tsdb_live_matches():
    try:
        r = requests.get(
            "https://www.thesportsdb.com/api/v1/json/4013017/livescore.php?s=Soccer",
            timeout=20,
        )
        data = r.json() or {}
        events = data.get("events") or []
    except Exception as e:
        print(f"TSDB live error: {e}")
        return []
    wanted = set(str(v) for v in TSDB_LEAGUES.values())
    return [ev for ev in events if str(ev.get("idLeague")) in wanted]

async def check_tsdb_second_half_alerts(context):
    for ev in tsdb_live_matches():
        try:
            minute = int(str(ev.get("strProgress") or "0").replace("'", "").strip() or 0)
        except:
            continue
        try:
            home_goals = int(ev.get("intHomeScore") or 0)
            away_goals = int(ev.get("intAwayScore") or 0)
        except:
            continue

        league_name = ev.get("strLeague") or "Football"
        home = ev.get("strHomeTeam") or "Home"
        away = ev.get("strAwayTeam") or "Away"
        mid = f"tsdb-{ev.get('idEvent')}"
        total = home_goals + away_goals

        # 1. Snapshot HT score: first time we see it in 2nd half
        if minute >= 46 and mid not in tsdb_ht:
            tsdb_ht[mid] = (home_goals, away_goals)

        if mid not in tsdb_ht:
            continue

        ht_home, ht_away = tsdb_ht[mid]

        # 2. If score changed since HT -> no alert, cancel
        if home_goals != ht_home or away_goals != ht_away:
            continue

        ht_str = f"{ht_home}-{ht_away}"
        score_str = f"{home_goals}-{away_goals}"
        bet, min_odds, max_odds, stake = get_bet_info(total)

        # 3. 60' alert - score unchanged since HT
        if 58 <= minute <= 65 and mid not in alerted_60:
            alerted_60.add(mid)
            text = f"""🚨 *{league_name}*\n\n{home} vs {away}\nScore: *{score_str}* (HT: {ht_str}) - No 2nd half goal yet\n\n🎯 *BET: {bet}*\n✅ Bet ONLY if live odds are *{min_odds} - {max_odds}*\n❌ SKIP if odds below *{min_odds}* - No value, do not force it\n💰 Stake: *{stake}*\n\n⚠️ Check odds on YOUR bookmaker now - odds move fast.\nReason: Score unchanged since HT, 2nd half underway, late goal value.\n\n18+ | Bet responsibly. 1% only."""
            await send_alert(context.bot, text)
            continue

        # 4. 75' ladder alert - still unchanged since HT
        if 73 <= minute <= 78 and mid in alerted_60 and mid not in tsdb_alerted_75:
            l_bet, l_min, l_max, l_stake = get_ladder_info(total)
            if not l_bet:
                continue
            tsdb_alerted_75.add(mid)
            text = f"""🏆 *LADDER ALERT - 75' - 2ND BET SAME MATCH*\n\n{league_name}\n{home} vs {away}\nScore: *{score_str}* (HT: {ht_str}) - Still no 2nd half goal\n\nWe already alerted this match at 60'. Still 0 goals in 2nd half.\n\n🎯 *BET AGAIN: {l_bet}*\n✅ Bet ONLY if live odds are *{l_min}+* (expect ~2.00+ now)\n❌ SKIP if odds below *{l_min}*\n💰 Stake: *{l_stake}* - Smaller on same match / same market.\n\nYou now have 2 bets running on same match / same market.\nIf 60' bet wins, you can let ladder run or cash out - your choice.\n\n18+ | Bet responsibly."""
            await send_alert(context.bot, text)
            await send_alert(context.bot, text)
async def check_second_half_alerts(context):
    today = datetime.now(timezone.utc).date()
    matches = fd_matches(str(today - timedelta(days=1)), str(today + timedelta(days=1)), status="LIVE")
    if not matches:
        matches = fd_matches(str(today - timedelta(days=1)), str(today + timedelta(days=1)), status="IN_PLAY")
    for m in matches:
        raw_id = m["id"].replace("FD-", "")
        full = fd_get(f"/matches/{raw_id}")
        if not full:
            continue
        ht = (full.get("score", {}) or {}).get("halfTime", {}) or {}
        ht_home, ht_away = ht.get("home"), ht.get("away")
        ft = (full.get("score", {}) or {}).get("fullTime", {}) or {}
        cur_home, cur_away = ft.get("home"), ft.get("away")
        if ht_home != cur_home or ht_away != cur_away: pending_60.pop(m["id"], None); continue
        
        minute = estimate_minute(full.get("utcDate", ""))
        total = cur_home + cur_away
        bet, min_odds, max_odds, stake = get_bet_info(total)
        if not bet: continue
            
        comp = full.get("competition", {}).get("name", "")
        home = full.get("homeTeam", {}).get("name", "?")
        away = full.get("awayTeam", {}).get("name", "?")
        score_str = f"{cur_home}-{cur_away}"
        ht_str = f"{ht_home}-{ht_away}"
        if ALERT_MIN_START <= minute <= ALERT_MIN_END + 2 and m["id"] not in alerted_60:
           # FIX 2: Double-confirm - need 2 polls in a row with same HT score
           count = pending_60.get(m["id"], 0) + 1
           pending_60[m["id"]] = count
           if count < 2: continue
           
           pending_60.pop(m["id"], None)
           alerted_60.add(m["id"])
           text = f"""
🏆 {comp}
{home} vs {away}
Score: *{score_str}* (HT: {ht_str} - No 2nd half goal yet)

🎯 *BET: {bet}*
✅ Bet ONLY if live odds are *{min_odds} - {max_odds}*
❌ SKIP if odds below {min_odds} - No value, do not force it
💰 Stake: *{stake}*

⚠️ Check odds on YOUR bookmaker now - odds move fast.
Reason: Score unchanged since HT, 2nd half underway, late goal value.

18+ | Bet responsibly. 1% only."""; await send_alert(context.bot,text)
        if LADDER_ENABLED and LADDER_MIN_START <= minute <= LADDER_MIN_END and m["id"] in alerted_60 and m["id"] not in alerted_75:
            alerted_75.add(m["id"])
            l_bet, l_min, l_max, l_stake = get_ladder_info(total)
            if not l_bet: continue
                
            text = f"""🪜 *LADDER ALERT - 75' - 2ND BET SAME MATCH*

🏆 {comp}
{home} vs {away}
Score: *{score_str}* (HT: {ht_str} - Still no 2nd half goal)

We already alerted this match at 60'. Still 0 goals in 2nd half.

🎯 *BET AGAIN: {l_bet}*
✅ Bet ONLY if live odds are *{l_min}+* (expect ~2.00+ now)
❌ SKIP if odds below {l_min}
💰 Stake: *{l_stake}* - Smaller stake, this is a ladder, not a chase.

You now have 2 bets running on same match / same market.
If 60' bet wins, you can let ladder run or cash out - your choice.

18+ | Bet responsibly."""
            await send_alert(context.bot, text)
    await check_tsdb_second_half_alerts(context)
async def handle_menu_text(update, context):
    text = update.message.text or ""
    today = datetime.now(timezone.utc).date()

    if "Today" in text:
        ms = fd_matches(str(today), str(today)) + tsdb_day(str(today))
        txt = "📅 Today's Matches\n\n" + "\n\n".join(fmt(m) for m in ms[:30]) if ms else "No matches today."
        await update.message.reply_text(txt, reply_markup=menu())
        return
    if "Tomorrow" in text:
        t = today + timedelta(days=1)
        ms = fd_matches(str(t), str(t)) + tsdb_day(str(t))
        txt = "📅 Tomorrow\n\n" + "\n\n".join(fmt(m) for m in ms[:30]) if ms else "No matches tomorrow."
        await update.message.reply_text(txt, reply_markup=menu())
        return
    if "Live" in text:
        ms = fd_matches(str(today - timedelta(days=1)), str(today + timedelta(days=1)), status="LIVE")
        if not ms:
            ms = fd_matches(str(today - timedelta(days=1)), str(today + timedelta(days=1)), status="IN_PLAY")
        ms = ms + tsdb_live()
        txt = "🔴 Live\n\n" + "\n\n".join(fmt(m) for m in ms[:30]) if ms else "No live matches right now."
        await update.message.reply_text(txt, reply_markup=menu())
        return
    elif "Leagues" in text:
        await league_cmd(update, context)
    elif "VIP" in text:
        await vip_cmd(update, context)
    elif "Strategy" in text:
        await strategy_cmd(update, context)
    elif "Pay" in text:
        await pay_cmd(update, context)
    elif "Help" in text:
        await help_cmd(update, context)
    elif "Settings" in text or "Profile" in text or "My ID" in text:
        await myid_cmd(update, context)
    else:
        await start(update, context)
# ---------- MAIN ----------
if __name__ == "__main__":
    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("debug", debug))
    app.add_handler(CommandHandler("league", league_cmd))
    app.add_handler(CommandHandler("details", details_cmd))
    app.add_handler(CommandHandler("myid", myid))
    app.add_handler(CommandHandler("vip", vip_cmd))
    app.add_handler(CommandHandler("strategy", strategy_cmd))
    app.add_handler(CommandHandler("pay", pay_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CallbackQueryHandler(handle))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_menu_text))
    job_queue = app.job_queue
    job_queue.run_repeating(check_second_half_alerts, interval=CHECK_EVERY_SECONDS, first=10)
    print("Bot running + 2nd Half Alert checker ON + Ladder ON...")
    app.run_polling()
