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
       
