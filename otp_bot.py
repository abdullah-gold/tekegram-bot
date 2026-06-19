"""
NOX SMS — OTP Bot with Admin Panel + Range Management
======================================================
Install:  pip install "python-telegram-bot==20.3" requests
Run:      py -3.11 otp_bot.py
"""

import re, logging, threading, time, json, os, requests, uuid
from datetime import datetime
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import ApplicationBuilder, MessageHandler, CommandHandler, CallbackQueryHandler, ContextTypes, filters

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────
BOT_TOKEN      = "8552766921:AAFG_7knD0fJl0ryXZy1gco_N8wcEUpTX5w"
ADMIN_CHAT_ID  = "8484930932"
OTP_GROUP_ID   = "-1003923598919"
OTP_GROUP_LINK = "https://t.me/nox_otp"

GET_NUMBER_LINK      = "https://t.me/noxsms_panel_bot"
COMMUNITY_GROUP_LINK = "https://t.me/nox_community_hub"

FASTX_BASE = "https://fastxotps.com/api"
FASTX_KEY  = "MURAD_E308F86FCAA765EFF1553B1B"
STEX_BASE  = "https://api.2oo9.cloud/MXS47FLFX0U/tness/@public/api"
STEX_KEY   = "MQIL0TNUSWZ"

OTP_PATTERN     = re.compile(r"\b(\d{4,8})\b")
RANGES_FILE     = "ranges.json"
group_sent_otps = set()

NUMBERS_PER_BATCH = 3

SERVICES = {
    "Facebook":  "📘",
    "Instagram": "📸",
    "WhatsApp":  "💬",
    "Telegram":  "✈️",
}
PANELS = ["FastX", "Stex"]

logging.basicConfig(format="%(asctime)s | %(levelname)s | %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# RANGE STORAGE  { "Facebook": [{"panel":"FastX","country":"BD","range":"880177XXX"}, ...] }
# ─────────────────────────────────────────────
def load_ranges():
    if os.path.exists(RANGES_FILE):
        try:
            return json.load(open(RANGES_FILE, encoding="utf-8"))
        except:
            pass
    return {}

def save_ranges(data):
    json.dump(data, open(RANGES_FILE, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

# ─────────────────────────────────────────────
# API HELPERS
# ─────────────────────────────────────────────
def fastx_get_number(rng):
    try:
        h = {"mauthapi": FASTX_KEY, "Authorization": f"Bearer {FASTX_KEY}", "Content-Type": "application/json"}
        r = requests.post(f"{FASTX_BASE}/getnum", json={"range": rng}, headers=h, timeout=15)
        d = r.json()
        logger.info(f"[FastX getnum] {d}")
        number = (d.get("number") or d.get("full_number") or
                  (d.get("data") or {}).get("full_number") or
                  (d.get("data") or {}).get("number"))
        country = (d.get("country") or (d.get("data") or {}).get("country", "Unknown"))
        if number:
            return {"number": number, "country": country, "source": "FastX"}
        return None
    except Exception as e:
        logger.error(f"❌ FastX getnum: {e}")
        return None

def stex_get_number(rid):
    try:
        rid_clean = rid.replace("X","").replace("x","")
        h = {"mauthapi": STEX_KEY, "Content-Type": "application/json"}
        r = requests.post(f"{STEX_BASE}/getnum", json={"rid": rid_clean}, headers=h, timeout=15)
        d = r.json()
        logger.info(f"[Stex getnum] {d}")
        if (d.get("meta") or {}).get("code") == 200:
            pd = d.get("data") or {}
            return {"number": pd.get("full_number"), "country": pd.get("country","Unknown"), "source": "Stex"}
        return None
    except Exception as e:
        logger.error(f"❌ Stex getnum: {e}")
        return None

def get_number(panel, rng):
    if panel == "FastX":
        return fastx_get_number(rng)
    return stex_get_number(rng)

def get_numbers_batch(panel, rng, count=NUMBERS_PER_BATCH):
    """Allocate up to `count` numbers from the same panel+range."""
    results = []
    for _ in range(count):
        r = get_number(panel, rng)
        if r and r.get("number"):
            results.append(r)
        else:
            break
    return results

def fastx_get_otps():
    try:
        h = {"mauthapi": FASTX_KEY, "Authorization": f"Bearer {FASTX_KEY}"}
        r = requests.get(f"{FASTX_BASE}/otps", headers=h, timeout=15)
        d = r.json()
        if (d.get("meta") or {}).get("code") == 200:
            return (d.get("data") or {}).get("otps") or []
        return (d.get("otps") or (d.get("data") or {}).get("otps") or [])
    except Exception as e:
        logger.error(f"❌ FastX otps: {e}")
        return []

def stex_get_otps():
    try:
        r = requests.get(f"{STEX_BASE}/success-otp", headers={"mauthapi": STEX_KEY}, timeout=15)
        d = r.json()
        return (d.get("data") or {}).get("otps") or []
    except Exception as e:
        logger.error(f"❌ Stex otps: {e}")
        return []

def fastx_get_console():
    try:
        h = {"mauthapi": FASTX_KEY, "Authorization": f"Bearer {FASTX_KEY}"}
        r = requests.get(f"{FASTX_BASE}/console", headers=h, timeout=15)
        d = r.json()
        return (d.get("hits") or (d.get("data") or {}).get("hits") or [])
    except Exception as e:
        logger.error(f"❌ FastX console: {e}")
        return []

def stex_get_console():
    try:
        r = requests.get(f"{STEX_BASE}/console", headers={"mauthapi": STEX_KEY}, timeout=15)
        d = r.json()
        return (d.get("data") or {}).get("hits") or []
    except Exception as e:
        logger.error(f"❌ Stex console: {e}")
        return []

def fastx_liveaccess():
    try:
        h = {"mauthapi": FASTX_KEY, "Authorization": f"Bearer {FASTX_KEY}"}
        r = requests.get(f"{FASTX_BASE}/liveaccess", headers=h, timeout=15)
        d = r.json()
        return (d.get("services") or (d.get("data") or {}).get("services") or [])
    except Exception as e:
        logger.error(f"❌ FastX liveaccess: {e}")
        return []

def stex_liveaccess():
    try:
        r = requests.get(f"{STEX_BASE}/liveaccess", headers={"mauthapi": STEX_KEY}, timeout=15)
        d = r.json()
        return (d.get("data") or {}).get("services") or []
    except Exception as e:
        logger.error(f"❌ Stex liveaccess: {e}")
        return []

def mask_number(n):
    c = re.sub(r'\D','',str(n))
    return ("+" + c[:6] + "-NOX-" + c[-4:]) if len(c) > 4 else str(n)

# ─────────────────────────────────────────────
# COUNTRY NAME → FLAG EMOJI (auto-detect)
# ─────────────────────────────────────────────
COUNTRY_TO_ISO = {
    "afghanistan":"AF","albania":"AL","algeria":"DZ","argentina":"AR","armenia":"AM",
    "australia":"AU","austria":"AT","azerbaijan":"AZ","bahrain":"BH","bangladesh":"BD",
    "belarus":"BY","belgium":"BE","benin":"BJ","bolivia":"BO","bosnia":"BA","botswana":"BW",
    "brazil":"BR","brunei":"BN","bulgaria":"BG","burkina faso":"BF","burundi":"BI",
    "cambodia":"KH","cameroon":"CM","canada":"CA","chad":"TD","chile":"CL","china":"CN",
    "colombia":"CO","congo":"CG","costa rica":"CR","croatia":"HR","cuba":"CU","cyprus":"CY",
    "czech republic":"CZ","czechia":"CZ","denmark":"DK","djibouti":"DJ",
    "dominican republic":"DO","ecuador":"EC","egypt":"EG","el salvador":"SV",
    "estonia":"EE","ethiopia":"ET","finland":"FI","france":"FR","gabon":"GA",
    "gambia":"GM","georgia":"GE","germany":"DE","ghana":"GH","greece":"GR",
    "guatemala":"GT","guinea":"GN","haiti":"HT","honduras":"HN","hong kong":"HK",
    "hungary":"HU","iceland":"IS","india":"IN","indonesia":"ID","iran":"IR","iraq":"IQ",
    "ireland":"IE","israel":"IL","italy":"IT","ivory coast":"CI","cote d'ivoire":"CI",
    "côte d'ivoire":"CI","jamaica":"JM","japan":"JP","jordan":"JO","kazakhstan":"KZ",
    "kenya":"KE","kuwait":"KW","kyrgyzstan":"KG","laos":"LA","latvia":"LV","lebanon":"LB",
    "liberia":"LR","libya":"LY","lithuania":"LT","luxembourg":"LU","madagascar":"MG",
    "malawi":"MW","malaysia":"MY","maldives":"MV","mali":"ML","malta":"MT",
    "mauritania":"MR","mauritius":"MU","mexico":"MX","moldova":"MD","mongolia":"MN",
    "montenegro":"ME","morocco":"MA","mozambique":"MZ","myanmar":"MM","namibia":"NA",
    "nepal":"NP","netherlands":"NL","new zealand":"NZ","nicaragua":"NI","niger":"NE",
    "nigeria":"NG","north korea":"KP","north macedonia":"MK","norway":"NO","oman":"OM",
    "pakistan":"PK","panama":"PA","papua new guinea":"PG","paraguay":"PY","peru":"PE",
    "philippines":"PH","poland":"PL","portugal":"PT","qatar":"QA","romania":"RO",
    "russia":"RU","rwanda":"RW","saudi arabia":"SA","senegal":"SN","serbia":"RS",
    "sierra leone":"SL","singapore":"SG","slovakia":"SK","slovenia":"SI",
    "somalia":"SO","south africa":"ZA","south korea":"KR","south sudan":"SS",
    "spain":"ES","sri lanka":"LK","sudan":"SD","sweden":"SE","switzerland":"CH",
    "syria":"SY","taiwan":"TW","tajikistan":"TJ","tanzania":"TZ","thailand":"TH",
    "togo":"TG","tunisia":"TN","turkey":"TR","turkmenistan":"TM","uganda":"UG",
    "ukraine":"UA","united arab emirates":"AE","uae":"AE",
    "united kingdom":"GB","uk":"GB","united states":"US","usa":"US","us":"US",
    "uruguay":"UY","uzbekistan":"UZ","venezuela":"VE","vietnam":"VN","yemen":"YE",
    "zambia":"ZM","zimbabwe":"ZW",
    "central african republic":"CF","congo dr":"CD","democratic republic of congo":"CD",
    "equatorial guinea":"GQ","eritrea":"ER","eswatini":"SZ","fiji":"FJ",
    "guinea-bissau":"GW","lesotho":"LS","liechtenstein":"LI","macau":"MO",
    "monaco":"MC","san marino":"SM","seychelles":"SC","timor-leste":"TL",
    "vatican":"VA","western sahara":"EH",
}

def country_to_flag(country_name):
    """Convert a country name typed by the admin into a flag emoji automatically."""
    key = (country_name or "").strip().lower()
    iso = COUNTRY_TO_ISO.get(key)
    if not iso:
        return "🌍"
    return "".join(chr(0x1F1E6 + ord(c) - ord('A')) for c in iso)

def lookup_range_info(service, number):
    """Find the matching range entry for a service+number to get its flag."""
    rd = load_ranges()
    entries = rd.get(service, [])
    clean = re.sub(r'\D', '', str(number))
    best = None
    for e in entries:
        prefix = re.sub(r'[Xx]+$', '', e.get("range", ""))
        prefix = re.sub(r'\D', '', prefix)
        if prefix and clean.startswith(prefix):
            if best is None or len(prefix) > len(re.sub(r'[Xx]+$','',re.sub(r'\D','',best.get("range","")))):
                best = e
    return best

def send_sync(chat_id, text, parse_mode=None, reply_markup=None):
    try:
        payload = {"chat_id": str(chat_id), "text": text}
        if parse_mode: payload["parse_mode"] = parse_mode
        if reply_markup: payload["reply_markup"] = reply_markup
        r = requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json=payload, timeout=10)
        res = r.json()
        if res.get("error_code") == 429:
            time.sleep(res.get("parameters",{}).get("retry_after",5)+1)
            requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json=payload, timeout=10)
    except Exception as e:
        logger.error(f"❌ send_sync: {e}")

# ─────────────────────────────────────────────
# OTP MESSAGE FORMAT — two bubbles:
#   Bubble 1: Service • Flag Number
#   Bubble 2: OTP (tap to copy via <code>)
# ─────────────────────────────────────────────
def otp_bubbles(service, flag, number, otp):
    top_msg = f"📱 {service} • {flag} <code>{number}</code>"
    otp_msg = f"🔑 <code>{otp}</code>"
    return top_msg, otp_msg

# ─────────────────────────────────────────────
# ACTIVE WATCH SESSIONS — one per "Get Number" press
# session_id -> {"numbers":[...], "panel":..., "service":..., "country":...,
#                "flag":..., "user_chat_id":..., "active": bool}
# ─────────────────────────────────────────────
watch_sessions = {}

def numbers_kb(session_id, numbers, flag):
    buttons = []
    for n in numbers:
        buttons.append([InlineKeyboardButton(
            f"{flag} {n}",
            callback_data=f"copynum:{session_id}:{n}"
        )])
    buttons.append([
        InlineKeyboardButton("🔄 CHANGE", callback_data=f"change:{session_id}"),
        InlineKeyboardButton("📨 VIEW OTP", url=OTP_GROUP_LINK),
    ])
    return InlineKeyboardMarkup(buttons)

def numbers_header(service, flag, country):
    return (
        f"{flag} <b>{country} Allocated</b> {SERVICES.get(service,'📱')} {service}\n\n"
        f"⏳ Waiting for OTP....."
    )

# ─────────────────────────────────────────────
# OTP POLLING — watches ALL numbers in one session at once
# ─────────────────────────────────────────────
def poll_session(session_id):
    sess = watch_sessions.get(session_id)
    if not sess:
        return

    start = time.time()
    sent  = set()
    clean_numbers = {re.sub(r'\D', '', n) for n in sess["numbers"]}

    logger.info(f"🔍 Watching session {session_id}: {sess['numbers']} [{sess['service']}/{sess['panel']}]")

    while time.time() - start < 600:
        sess = watch_sessions.get(session_id)
        if not sess or not sess.get("active"):
            logger.info(f"⏹️ Session {session_id} stopped (superseded or expired)")
            return

        try:
            otps = fastx_get_otps() if sess["panel"] == "FastX" else stex_get_otps()
            for item in otps:
                num = re.sub(r'\D', '', str(item.get("number", "")))
                if num not in clean_numbers:
                    continue
                msg_text = item.get("message", "")

                otp = None
                raw_otp = item.get("otp", "")
                if raw_otp:
                    digits = re.sub(r'\D', '', raw_otp)
                    if len(digits) >= 4:
                        otp = digits
                if not otp:
                    msg_no_space = re.sub(r'(\d+)\s(\d+)', r'\1\2', msg_text)
                    m = OTP_PATTERN.search(msg_no_space) or OTP_PATTERN.search(msg_text)
                    if not m:
                        continue
                    otp = m.group(1)

                key = f"{num}:{otp}:{msg_text}"
                if key in sent:
                    continue
                sent.add(key)

                full_number = next((n for n in sess["numbers"] if re.sub(r'\D','',n) == num), num)
                top_msg, otp_msg = otp_bubbles(sess["service"], sess["flag"], full_number, otp)

                send_sync(sess["user_chat_id"], top_msg, "HTML")
                send_sync(sess["user_chat_id"], otp_msg, "HTML")
                if str(sess["user_chat_id"]) != str(ADMIN_CHAT_ID):
                    send_sync(ADMIN_CHAT_ID, top_msg, "HTML")
                    send_sync(ADMIN_CHAT_ID, otp_msg, "HTML")
                logger.info(f"✅ OTP {otp} → {full_number} (session {session_id})")

            time.sleep(3)
        except Exception as e:
            logger.error(f"❌ poll error ({session_id}): {e}")
            time.sleep(3)

    logger.info(f"⌛ Session {session_id} timed out")

# ─────────────────────────────────────────────
# GROUP FORWARDER
# ─────────────────────────────────────────────
ALLOWED_SIDS = {"facebook","instagram","whatsapp","telegram"}

def group_forwarder_loop():
    logger.info("🚀 Group forwarder started!")
    while True:
        try:
            hits = []
            for h in fastx_get_console(): hits.append({**h,"panel":"FastX"})
            for h in stex_get_console():  hits.append({**h,"panel":"Stex"})
            logger.info(f"Group scan: {len(hits)} hits (FastX+Stex)")

            for hit in hits:
                msg_text = hit.get("message","")
                m = OTP_PATTERN.search(msg_text)
                if not m: continue
                otp     = m.group(1)
                number  = hit.get("number") or hit.get("range","")
                service = hit.get("sid","Unknown")

                if service.lower() not in ALLOWED_SIDS:
                    continue

                key = f"{number}:{otp}:{msg_text}"
                if key in group_sent_otps: continue
                group_sent_otps.add(key)

                masked = mask_number(number) if number else "Unknown"
                logger.info(f"✅ Group OTP: {otp} for {masked} ({service})")

                info = lookup_range_info(service, number) or {}
                flag = info.get("flag", "🌍")

                top_msg, otp_msg = otp_bubbles(service, flag, masked, otp)

                markup = {"inline_keyboard": [[
                    {"text": "📞 Get Number",      "url": GET_NUMBER_LINK},
                    {"text": "🌐 Community Group", "url": COMMUNITY_GROUP_LINK},
                ]]}
                send_sync(OTP_GROUP_ID, top_msg, parse_mode="HTML")
                send_sync(OTP_GROUP_ID, otp_msg, parse_mode="HTML", reply_markup=markup)
                time.sleep(1.2)

            if len(group_sent_otps) > 2000: group_sent_otps.clear()
            time.sleep(5)
        except Exception as e:
            logger.error(f"❌ Group forwarder: {e}")
            time.sleep(5)

# ─────────────────────────────────────────────
# KEYBOARDS
# ─────────────────────────────────────────────
def main_keyboard():
    return ReplyKeyboardMarkup([
        [KeyboardButton("📞 Get Number"), KeyboardButton("💰 My Balance")],
        [KeyboardButton("📊 Status"),     KeyboardButton("💸 Withdraw")],
        [KeyboardButton("ℹ️ Help")],
    ], resize_keyboard=True)

def admin_keyboard():
    return ReplyKeyboardMarkup([
        [KeyboardButton("➕ Add Range"),    KeyboardButton("📋 List Ranges")],
        [KeyboardButton("❌ Delete Range"), KeyboardButton("🔙 Back")],
    ], resize_keyboard=True)

def service_kb(ranges_data):
    buttons = []
    for svc, emoji in SERVICES.items():
        has = svc in ranges_data and len(ranges_data[svc]) > 0
        label = f"{emoji} {svc}" + ("" if has else " ⚠️")
        buttons.append([InlineKeyboardButton(label, callback_data=f"svc:{svc}")])
    return InlineKeyboardMarkup(buttons)

def country_kb(service, ranges_data):
    entries = ranges_data.get(service, [])
    buttons = []
    for i, e in enumerate(entries):
        flag = e.get("flag", "🌍")
        label = f"{flag} {e['country']}  [{e['panel']}]"
        buttons.append([InlineKeyboardButton(label, callback_data=f"num:{service}:{i}")])
    buttons.append([InlineKeyboardButton("⬅️ Back", callback_data="back")])
    return InlineKeyboardMarkup(buttons)

# ─────────────────────────────────────────────
# ADMIN ADD-RANGE STATE
# ─────────────────────────────────────────────
admin_state = {}

# ─────────────────────────────────────────────
# BOT HANDLERS
# ─────────────────────────────────────────────
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name = update.effective_user.first_name or "there"
    await update.message.reply_text(
        f"Welcome To NOX SMS, {name}!\nYour Bot is active now.",
        reply_markup=main_keyboard()
    )

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = str(update.effective_chat.id)
    text    = (update.message.text or "").strip()

    # ── ADMIN FLOW ──
    if chat_id in admin_state:
        state = admin_state[chat_id]

        if state["step"] == "wait_service":
            svc = next((s for s in SERVICES if s.lower() == text.lower()), None)
            if not svc:
                await update.message.reply_text(f"❌ Unknown service. Choose:\n" + "\n".join(SERVICES.keys()))
                return
            state["data"]["service"] = svc
            state["step"] = "wait_panel"
            await update.message.reply_text(
                "2️⃣ Panel name?\n\nReply: FastX  or  Stex",
                reply_markup=ReplyKeyboardMarkup([[KeyboardButton("FastX"), KeyboardButton("Stex")]], resize_keyboard=True)
            )
            return

        if state["step"] == "wait_panel":
            panel = next((p for p in PANELS if p.lower() == text.lower()), None)
            if not panel:
                await update.message.reply_text("❌ Choose: FastX  or  Stex")
                return
            state["data"]["panel"] = panel
            state["step"] = "wait_country"
            await update.message.reply_text("3️⃣ Country name?\n\nExample: Bangladesh", reply_markup=admin_keyboard())
            return

        if state["step"] == "wait_country":
            state["data"]["country"] = text
            state["step"] = "wait_range"
            await update.message.reply_text(
                f"4️⃣ Range number?\n\nExample: 880177XXX\n(Add XXX at the end for wildcards)",
                reply_markup=admin_keyboard()
            )
            return

        if state["step"] == "wait_range":
            rng = text.strip()
            d   = state["data"]
            flag = country_to_flag(d["country"])
            ranges_data = load_ranges()
            ranges_data.setdefault(d["service"], []).append({
                "panel":   d["panel"],
                "country": d["country"],
                "flag":    flag,
                "range":   rng,
            })
            save_ranges(ranges_data)
            del admin_state[chat_id]
            await update.message.reply_text(
                f"✅ Range added!\n\n"
                f"📱 Service: {d['service']}\n"
                f"🌐 Panel: {d['panel']}\n"
                f"{flag} Country: {d['country']}\n"
                f"🔢 Range: {rng}",
                reply_markup=admin_keyboard()
            )
            return

    # ── REGULAR BUTTONS ──
    if text == "📞 Get Number":
        ranges_data = load_ranges()
        await update.message.reply_text("📱 Select a Service:", reply_markup=service_kb(ranges_data))

    elif text == "💰 My Balance":
        await update.message.reply_text("💰 My Balance\n\n✅ Status: Running", reply_markup=main_keyboard())

    elif text == "📊 Status":
        rd = load_ranges()
        svc_list = "\n".join([f"  {SERVICES[s]} {s}: {len(v)} ranges" for s,v in rd.items()]) or "  None"
        await update.message.reply_text(
            f"📊 Bot Status\n\n✅ Running\n🌐 FastX + Stex connected\n\n📋 Ranges:\n{svc_list}",
            reply_markup=main_keyboard()
        )

    elif text == "💸 Withdraw":
        await update.message.reply_text("💸 Not configured yet.", reply_markup=main_keyboard())

    elif text == "ℹ️ Help":
        await update.message.reply_text(
            "ℹ️ Help\n\n1️⃣ Get Number\n2️⃣ Pick service\n3️⃣ Pick country\n4️⃣ OTP auto-forwarded!\n\nAdmin: /admin",
            reply_markup=main_keyboard()
        )

    elif text == "➕ Add Range" and chat_id == ADMIN_CHAT_ID:
        admin_state[chat_id] = {"step": "wait_service", "data": {}}
        await update.message.reply_text(
            "➕ Add Range — Step 1/4\n\n1️⃣ Service name?\n\nFacebook / Instagram / WhatsApp / Telegram",
            reply_markup=ReplyKeyboardMarkup(
                [[KeyboardButton(s) for s in list(SERVICES.keys())[:2]],
                 [KeyboardButton(s) for s in list(SERVICES.keys())[2:]]],
                resize_keyboard=True
            )
        )

    elif text == "📋 List Ranges" and chat_id == ADMIN_CHAT_ID:
        rd = load_ranges()
        if not rd:
            await update.message.reply_text("No ranges yet.", reply_markup=admin_keyboard())
            return
        lines = []
        for svc, entries in rd.items():
            lines.append(f"\n{SERVICES[svc]} {svc}:")
            for i, e in enumerate(entries):
                flag = e.get("flag", "🌍")
                lines.append(f"  {i}. {flag} {e['country']} | {e['panel']} | {e['range']}")
        await update.message.reply_text("📋 All Ranges:\n" + "\n".join(lines), reply_markup=admin_keyboard())

    elif text == "❌ Delete Range" and chat_id == ADMIN_CHAT_ID:
        rd = load_ranges()
        if not rd:
            await update.message.reply_text("No ranges to delete.", reply_markup=admin_keyboard())
            return
        buttons = []
        for svc, entries in rd.items():
            for i, e in enumerate(entries):
                flag = e.get("flag", "🌍")
                label = f"{SERVICES[svc]} {svc} | {flag} {e['country']} | {e['range']}"
                buttons.append([InlineKeyboardButton(label, callback_data=f"del:{svc}:{i}")])
        await update.message.reply_text("❌ Choose range to delete:", reply_markup=InlineKeyboardMarkup(buttons))

    elif text == "🔙 Back":
        admin_state.pop(chat_id, None)
        await update.message.reply_text("👈 Back to main menu.", reply_markup=main_keyboard())

    elif text == "/admin" or text == "⚙️ Admin":
        if chat_id != ADMIN_CHAT_ID:
            await update.message.reply_text("❌ Admin only.")
            return
        await update.message.reply_text("⚙️ Admin Panel", reply_markup=admin_keyboard())

async def fetch_and_show_numbers(query, service, entry, edit=True):
    """Fetches a fresh batch of numbers and renders/edits the message with the buttons UI."""
    target_text = "⏳ Getting your numbers, please wait..."
    if edit:
        await query.edit_message_text(target_text)
    else:
        await query.message.reply_text(target_text)

    result = [None]
    def fetch():
        result[0] = get_numbers_batch(entry["panel"], entry["range"], NUMBERS_PER_BATCH)
    t = threading.Thread(target=fetch)
    t.start()
    t.join(timeout=30)

    numbers_data = result[0] or []
    if not numbers_data:
        text = "⚠️ Out of stock for this range.\nTry another country."
        if edit:
            await query.edit_message_text(text)
        return

    numbers = [n["number"] for n in numbers_data]
    country = numbers_data[0].get("country", entry["country"])
    flag    = entry.get("flag", "🌍")
    service_name = entry.get("_service")

    session_id = uuid.uuid4().hex[:10]
    watch_sessions[session_id] = {
        "numbers": numbers,
        "panel": entry["panel"],
        "service": service_name,
        "country": country,
        "flag": flag,
        "user_chat_id": query.message.chat.id,
        "active": True,
    }

    header = numbers_header(service_name, flag, country)
    markup = numbers_kb(session_id, numbers, flag)

    if edit:
        await query.edit_message_text(header, parse_mode="HTML", reply_markup=markup)
    else:
        await query.message.reply_text(header, parse_mode="HTML", reply_markup=markup)

    threading.Thread(target=poll_session, args=(session_id,), daemon=True).start()

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data  = query.data

    if data == "back":
        await query.answer()
        rd = load_ranges()
        await query.edit_message_text("📱 Select a Service:", reply_markup=service_kb(rd))
        return

    if data.startswith("svc:"):
        await query.answer()
        svc = data[4:]
        rd  = load_ranges()
        entries = rd.get(svc, [])
        if not entries:
            await query.edit_message_text(
                f"⚠️ No ranges for {svc} yet.\nAdmin needs to add ranges first.",
                reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ Back", callback_data="back")]])
            )
            return
        await query.edit_message_text(
            f"{SERVICES[svc]} {svc} — Select a country:",
            reply_markup=country_kb(svc, rd)
        )
        return

    if data.startswith("num:"):
        await query.answer()
        _, svc, idx_str = data.split(":", 2)
        idx = int(idx_str)
        rd  = load_ranges()
        entries = rd.get(svc, [])
        if idx >= len(entries):
            await query.edit_message_text("⚠️ Range not found.")
            return
        entry = dict(entries[idx])
        entry["_service"] = svc
        await fetch_and_show_numbers(query, svc, entry, edit=True)
        return

    if data.startswith("change:"):
        await query.answer("Getting new numbers...")
        session_id = data.split(":", 1)[1]
        old = watch_sessions.get(session_id)
        if not old:
            await query.edit_message_text("⚠️ Session expired. Please use 📞 Get Number again.")
            return
        old["active"] = False  # stop the old polling thread

        rd = load_ranges()
        entries = rd.get(old["service"], [])
        entry = next((e for e in entries if e["panel"] == old["panel"]), None)
        if not entry:
            await query.edit_message_text("⚠️ Range no longer available.")
            return
        entry = dict(entry)
        entry["_service"] = old["service"]
        await fetch_and_show_numbers(query, old["service"], entry, edit=True)
        return

    if data.startswith("copynum:"):
        _, session_id, number = data.split(":", 2)
        await query.answer(f"📋 Copied: {number}", show_alert=False)
        return

    if data.startswith("del:"):
        await query.answer()
        _, svc, idx_str = data.split(":", 2)
        idx = int(idx_str)
        rd  = load_ranges()
        if svc in rd and idx < len(rd[svc]):
            removed = rd[svc].pop(idx)
            if not rd[svc]: del rd[svc]
            save_ranges(rd)
            await query.edit_message_text(
                f"✅ Deleted:\n{svc} | {removed['country']} | {removed['range']}"
            )
        else:
            await query.edit_message_text("❌ Not found.")
        return

    await query.answer()

async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("📊 Bot running!\n🌐 FastX + Stex connected.", reply_markup=main_keyboard())

async def admin_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if str(update.effective_chat.id) != ADMIN_CHAT_ID:
        await update.message.reply_text("❌ Admin only.")
        return
    await update.message.reply_text("⚙️ Admin Panel", reply_markup=admin_keyboard())

# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────
def main():
    threading.Thread(target=group_forwarder_loop, daemon=True).start()

    app = ApplicationBuilder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start",  start))
    app.add_handler(CommandHandler("status", status_cmd))
    app.add_handler(CommandHandler("admin",  admin_cmd))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("🤖 NOX SMS Bot running!")
    app.run_polling(drop_pending_updates=True, allowed_updates=['message', 'callback_query'])

if __name__ == "__main__":
    main()