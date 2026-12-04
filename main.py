import os
import time
import threading
import requests
import json
from flask import Flask

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
ADMIN_IDS = [5350751407]

def load_json(name, default):
    try:
        if os.path.exists(name):
            with open(name, "r") as f:
                return json.load(f)
    except:
        pass
    return default

def save_json(name, data):
    try:
        with open(name, "w") as f:
            json.dump(data, f)
    except Exception as e:
        print("SAVE ERROR", e, flush=True)

VIP_USERS = set(load_json("vip.json", [5350751407]))
HISTORY = load_json("history.json", [])
SENT_SIGNALS = set(load_json("sent.json", []))
PENDING = load_json("pending.json", [])
FORM_CACHE = {}

LEAGUES = [
    "aus.1", "jpn.1", "kor.1", "chn.1", "tha.1",
    "idn.1", "mys.1", "vnm.1", "ind.1", "sgp.1",
    "eng.1", "eng.2", "esp.1", "esp.2", "ita.1",
    "ita.2", "ger.1", "ger.2", "fra.1", "fra.2",
    "ned.1", "por.1", "bel.1", "sui.1", "aut.1",
    "sco.1", "tur.1", "gre.1", "pol.1", "ukr.1",
    "uefa.champions", "uefa.europa", "uefa.europa.conf",
    "usa.1", "mex.1", "bra.1", "arg.1", "col.1", "chl.1",
]

KEYBOARD = {
    "keyboard": [
       
        [{"text": "Live"}, {"text": "Signals"}],
        [{"text": "Watchlist"}, {"text": "History"}],
        [{"text": "VIP"}, {"text": "My ID"}]
    ],
    "resize_keyboard": True,
    "is_persistent": True
}

def send_msg(chat_id, text, reply_markup=None):
    try:
        p = {"chat_id": chat_id, "text": text}
        if reply_markup:
            p["reply_markup"] = reply_markup
        requests.post(
            "https://api.telegram.org/bot" + BOT_TOKEN + "/sendMessage",
            json=p, timeout=10
        )
    except Exception as e:
        print("SEND ERROR", e, flush=True)

def show_menu(chat_id, text):
    send_msg(chat_id, text, reply_markup=KEYBOARD)

def fetch_league(league):
    try:
        url = "https://site.api.espn.com/apis/site/v2/sports/soccer/"
        url = url + league + "/scoreboard"
        r = requests.get(url, timeout=10)
        return r.json().get("events", [])
    except:
        return []

def get_team_form(team_id, league):
    if team_id in FORM_CACHE:
        return FORM_CACHE[team_id]
    try:
        url = "https://site.api.espn.com/apis/site/v2/sports/soccer/"
        url = url + league + "/teams/" + str(team_id) + "/schedule"
        r = requests.get(url, timeout=10)
        events = r.json().get("events", [])[:8]
        late = 0
        checked = 0
        for ev in events:
            comp = ev.get("competitions", [{}])[0]
            details = comp.get("details", [])
            has_late = False
            for d in details:
                try:
                    clk_txt = str(d.get("clock", {}).get("displayValue", "0"))
                    clk_txt = clk_txt.replace("'", "").replace("+", "")
                    clk = int(clk_txt.split()[0])
                    tid = str(d.get("team", {}).get("id"))
                    if clk >= 60 and tid == str(team_id):
                        has_late = True
                except:
                    pass
            state = ev.get("status", {}).get("type", {}).get("state")
            if state == "post":
                checked = checked + 1
                if has_late:
                    late = late + 1
        res = (late, checked)
        FORM_CACHE[team_id] = res
        return res
    except:
        return (0, 0)

def get_live_matches():
    matches = []
    for league in LEAGUES:
        for ev in fetch_league(league):
            st = ev.get("status", {}).get("type", {})
            if st.get("state") != "in":
                continue
            clock = ev.get("status", {}).get("displayClock", "0")
            try:
                minute = int(str(clock).replace("'", "").replace("+", "").split()[0])
            except:
                minute = 0
            comps = ev.get("competitions", [{}])[0].get("competitors", [])
            if len(comps) < 2:
                continue
            h = comps[0]
            a = comps[1]
            hn = h.get("team", {}).get("displayName", "?")
            an = a.get("team", {}).get("displayName", "?")
            hid = h.get("team", {}).get("id")
            aid = a.get("team", {}).get("id")
            hs = int(h.get("score", 0) or 0)
            ass = int(a.get("score", 0) or 0)
            m = {}
            m["id"] = ev.get("id")
            m["league"] = league
            m["home"] = hn
            m["away"] = an
            m["hid"] = hid
            m["aid"] = aid
            m["hs"] = hs
            m["as"] = ass
            m["minute"] = minute
            m["clock"] = clock
            m["total"] = hs + ass
            matches.append(m)
    return matches

def check_signals():
    for m in get_live_matches():
        minute = m["minute"]
        total = m["total"]
        mid = m["id"]
        if minute < 60 or minute > 80:
            continue
        if total > 1 or mid in SENT_SIGNALS:
            continue
        hl, hn = get_team_form(m["hid"], m["league"])
        al, an = get_team_form(m["aid"], m["league"])
        if not (hl >= 2 or al >= 2):
            continue
        SENT_SIGNALS.add(mid)
        save_json("sent.json", list(SENT_SIGNALS))
        home = m["home"]
        away = m["away"]
        hs = str(m["hs"])
        ass = str(m["as"])
        clock = m["clock"]
        league = m["league"]
        msg = "GOAL AT 60 SIGNAL\n\n"
        msg = msg + home + " " + hs + " - " + ass + " " + away + "\n"
        msg = msg + "Minute: " + clock + " | " + league + "\n\n"
        msg = msg + "FORM:\n"
        msg = msg + home + ": Late in " + str(hl) + "/" + str(hn) + "\n"
        msg = msg + away + ": Late in " + str(al) + "/" + str(an) + "\n\n"
        msg = msg + "Strategy: Over 0.5 Goals"
        HISTORY.append("Pending " + home + " vs " + away)
        save_json("history.json", HISTORY)
        p = {}
        p["id"] = mid
        p["league"] = league
        p["home"] = home
        p["away"] = away
        p["at_total"] = total
        p["at_score"] = hs + "-" + ass
        PENDING.append(p)
        save_json("pending.json", PENDING)
        for uid in list(VIP_USERS) + ADMIN_IDS:
            send_msg(uid, msg, reply_markup=KEYBOARD)

def check_results():
    if not PENDING:
        return
    still = []
    for p in PENDING:
        found = False
        done = False
        for ev in fetch_league(p["league"]):
            if str(ev.get("id")) != str(p["id"]):
                continue
            found = True
            state = ev.get("status", {}).get("type", {}).get("state")
            if state != "post":
                still.append(p)
                done = True
                break
            comps = ev.get("competitions", [{}])[0].get("competitors", [])
            hs = int(comps[0].get("score", 0) or 0)
            ass = int(comps[1].get("score", 0) or 0)
            final_total = hs + ass
            won = final_total > p["at_total"]
            if won:
                result = "WIN"
            else:
                result = "LOSS"
            line = result + " " + p["home"] + " vs " + p["away"]
            line = line + " - Signal " + p["at_score"]
            line = line + " -> Final " + str(hs) + "-" + str(ass)
            replaced = False
            for i, h in enumerate(HISTORY):
                if p["home"] in h and "Pending" in h:
                    HISTORY[i] = line
                    replaced = True
                    break
            if not replaced:
                HISTORY.append(line)
            save_json("history.json", HISTORY)
            res_msg = result + "\n\n"
            res_msg = res_msg + p["home"] + " " + str(hs)
            res_msg = res_msg + " - " + str(ass) + " " + p["away"] + "\n"
            res_msg = res_msg + "Signal was " + p["at_score"]
            for uid in list(VIP_USERS) + ADMIN_IDS:
                send_msg(uid, res_msg, reply_markup=KEYBOARD)
            done = True
            break
        if not found and not done:
            still.append(p)
    PENDING.clear()
    PENDING.extend(still)
    save_json("pending.json", PENDING)

def auto_checker():
    while True:
        try:
            check_signals()
            check_results()
        except Exception as e:
            print("AUTO ERROR", e, flush=True)
        time.sleep(60)
def handle_command(chat_id, text):
        parts = text.strip().split()
        t = text.strip().lower()
        cmd = parts[0].lower() if parts else ""
        is_admin = chat_id in ADMIN_IDS

        if cmd == "/approve" and is_admin:
        if len(parts) < 2:
            show_menu(chat_id, "Use: /approve <id>")
            return
        try:
            nid = int(parts[1])
            VIP_USERS.add(nid)
            save_json("vip.json", list(VIP_USERS))
            show_menu(chat_id, "Approved " + str(nid) + " as VIP.")
            send_msg(nid, "You have been approved for VIP.", reply_markup=KEYBOARD)
        except:
            show_menu(chat_id, "Invalid ID. Use numbers only.")
        return

    if cmd == "/removevip" and is_admin:
        if len(parts) < 2:
            show_menu(chat_id, "Use: /removevip <id>")
            return
        try:
            nid = int(parts[1])
            VIP_USERS.discard(nid)
            save_json("vip.json", list(VIP_USERS))
            show_menu(chat_id, "Removed " + str(nid) + " from VIP.")
        except:
            show_menu(chat_id, "Invalid ID.")
        return

    if cmd == "/vipusers" and is_admin:
        if VIP_USERS:
            show_menu(chat_id, "VIP Users:\n" + "\n".join([str(x) for x in VIP_USERS]))
        else:
            show_menu(chat_id, "VIP Users: None")
        return

    if cmd in ["/approve", "/removevip", "/vipusers"] and not is_admin:
        show_menu(chat_id, "Admins only.")
        return

    if t in ["/start", "start", "hi", "hello"]:
        show_menu(chat_id, "GOALAT60 V4.1\nAll leagues + Form signals + Auto results")
    elif t in ["/live", "live"]:
        ms = get_live_matches()
        if not ms:
            show_menu(chat_id, "LIVE\nNo live match right now across 35+ leagues.")
        else:
            lines = []
            for m in ms[:15]:
                line = m["home"] + " " + str(m["hs"]) + "-" + str(m["as"])
                line = line + " " + m["away"] + " - " + m["clock"]
                line = line + " [" + m["league"] + "]"
                lines.append(line)
            show_menu(chat_id, "LIVE - All Leagues\n\n" + "\n".join(lines))
    elif t in ["/signals", "signals"]:
        ms = []
        for m in get_live_matches():
            if 55 <= m["minute"] <= 80 and m["total"] <= 1:
                ms.append(m)
        if ms:
            lines = []
            for m in ms:
                hl, hn = get_team_form(m["hid"], m["league"])
                al, an = get_team_form(m["aid"], m["league"])
                line = m["home"] + " " + str(m["hs"]) + "-" + str(m["as"])
                line = line + " " + m["away"] + " " + m["clock"]
                line = line + " - Form " + str(hl) + "/" + str(hn)
                line = line + " vs " + str(al) + "/" + str(an)
                lines.append(line)
            show_menu(chat_id, "SIGNALS\n\n" + "\n".join(lines))
        else:
            show_menu(chat_id, "SIGNALS\nNo candidate right now.\nTest: /testsignal")
    elif t in ["/testsignal", "/test"]:
        if is_admin:
            show_menu(chat_id, "TEST SIGNAL\nTest FC 0-0 Late United\nMinute: 62\nForm: 3/5 vs 2/5")
        else:
            show_menu(chat_id, "Admins only.")
    elif t in ["/watchlist", "watchlist"]:
        show_menu(chat_id, "COVERAGE\nAsia early, Europe evening, Americas night.\n35+ leagues, all day.")
    elif t in ["/history", "history"]:
        if not HISTORY:
            show_menu(chat_id, "HISTORY\nNo signals yet.")
        else:
            wins = 0
            losses = 0
            for h in HISTORY:
                if h.startswith("WIN"):
                    wins = wins + 1
                if h.startswith("LOSS"):
                    losses = losses + 1
            txt = "HISTORY - " + str(wins) + "W - " + str(losses) + "L\n\n"
            txt = txt + "\n".join(HISTORY[-8:])
            show_menu(chat_id, txt)
    elif t in ["/vip", "vip"]:
        if chat_id in VIP_USERS or is_admin:
            show_menu(chat_id, "VIP ACCESS ACTIVE")
        else:
            show_menu(chat_id, "VIP only. Your ID: " + str(chat_id))
    elif t in ["/myid", "my id"]:
        show_menu(chat_id, "Your ID: " + str(chat_id))
    else:
        show_menu(chat_id, "Use buttons: Live - Signals - Watchlist - History")

def get_updates(o):
    try:
        url = "https://api.telegram.org/bot" + BOT_TOKEN + "/getUpdates"
        r = requests.get(url, params={"offset": o, "timeout": 30}, timeout=35)
        return r.json().get("result", [])
    except:
        return []

def poll_updates():
    o = 0
    while True:
        try:
            for u in get_updates(o):
                o = u["update_id"] + 1
                msg = u.get("message", {})
                cid = msg.get("chat", {}).get("id")
                txt = msg.get("text", "")
                if cid and txt:
                    handle_command(cid, txt)
        except Exception as e:
            print("POLL ERROR", e, flush=True)
        time.sleep(1)

app = Flask(__name__)

@app.route("/")
def home():
    return "GOALAT60 V4.1 RUNNING"

def keep_alive():
    port = int(os.environ.get("PORT", 10000))
    threading.Thread(target=lambda: app.run(host="0.0.0.0", port=port), daemon=True).start()

if __name__ == "__main__":
    print("GOALAT60 V4.1 STARTED", flush=True)
    keep_alive()
    threading.Thread(target=auto_checker, daemon=True).start()
    poll_updates()
