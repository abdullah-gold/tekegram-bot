"""
OTP Group Forwarder
====================
Monitors stexsms.com for ANY SUCCESS OTP and forwards to OTP Group.
Run this separately alongside otp_bot.py

Install:
  pip install selenium
"""

import re
import logging
import time
import subprocess
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.edge.service import Service as EdgeService
from selenium.webdriver.edge.options import Options as EdgeOptions

# ─────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────
BOT_TOKEN      = "8552766921:AAFG_7knD0fJl0ryXZy1gco_N8wcEUpTX5w"
OTP_GROUP_ID   = "-1003923598919"
WEBSITE_GETNUM = "https://stexsms.com/mdashboard/getnum?range=225070798XXX"
EDGE_EXE       = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
EDGEDRIVER     = r"E:\telergam-bot\msedgedriver.exe"

OTP_PATTERN    = re.compile(r"\b(\d{4,8})\b")

# ─────────────────────────────────────────────
# LOGGING
# ─────────────────────────────────────────────
logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# SEND MESSAGE TO GROUP
# ─────────────────────────────────────────────
def send_to_group(text, parse_mode="HTML"):
    import urllib.request, json
    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
        payload = {"chat_id": OTP_GROUP_ID, "text": text}
        if parse_mode:
            payload["parse_mode"] = parse_mode
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url, data=data,
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read())
            if result.get("ok"):
                logger.info(f"✅ Sent to OTP Group!")
            else:
                logger.error(f"❌ API error: {result}")
    except Exception as e:
        logger.error(f"❌ Send failed: {e}")

# ─────────────────────────────────────────────
# MASK NUMBER — show only last 4 digits
# ─────────────────────────────────────────────
def mask_number(number):
    clean = number.replace("+", "")
    if len(clean) > 4:
        return "+" + clean[:6] + "-NOX-" + clean[-4:]
    return number

# ─────────────────────────────────────────────
# CONNECT TO EXISTING EDGE BROWSER
# ─────────────────────────────────────────────
def connect_browser():
    try:
        edge_options = EdgeOptions()
        edge_options.debugger_address = "127.0.0.1:9222"
        service = EdgeService(executable_path=EDGEDRIVER)
        driver = webdriver.Edge(service=service, options=edge_options)
        logger.info("✅ Connected to Edge browser!")
        return driver
    except Exception as e:
        logger.error(f"❌ Could not connect to browser: {e}")
        return None

# ─────────────────────────────────────────────
# MAIN MONITOR LOOP
# ─────────────────────────────────────────────
def monitor():
    sent_otps = set()  # Track sent OTPs to avoid duplicates
    driver = None

    logger.info("🚀 OTP Group Forwarder started!")
    logger.info(f"📤 Forwarding to group: {OTP_GROUP_ID}")

    while True:
        try:
            # Connect to browser if not connected
            if driver is None:
                time.sleep(5)
                driver = connect_browser()
                if driver is None:
                    logger.warning("⚠️ Waiting for browser to start...")
                    time.sleep(10)
                    continue

            # Make sure on getnum page
            if "getnum" not in driver.current_url:
                driver.get(WEBSITE_GETNUM)
                time.sleep(2)

            time.sleep(5)

            rows = driver.find_elements(By.XPATH, "//table//tbody/tr")
            logger.info(f"Scanning {len(rows)} rows...")

            for row in rows:
                # Get number
                try:
                    num_span = row.find_element(
                        By.XPATH,
                        ".//span[contains(@class,'font-mono') and contains(@class,'font-bold')]"
                    )
                    row_number = num_span.text.strip().replace("+", "")
                except Exception:
                    continue

                # Get status
                try:
                    status_span = row.find_element(
                        By.XPATH,
                        ".//span[contains(@class,'uppercase')]"
                    )
                    status_text = status_span.text.strip().lower()
                except Exception:
                    status_text = ""

                if "success" not in status_text:
                    continue

                # Get OTP
                otp_code = None
                try:
                    otp_span = row.find_element(
                        By.XPATH,
                        ".//span[contains(@class,'tracking-widest')]"
                    )
                    otp_text = otp_span.text.strip()
                    if otp_text and re.match(r"^\d{4,10}$", otp_text):
                        otp_code = otp_text
                    else:
                        m = OTP_PATTERN.search(otp_text)
                        if m:
                            otp_code = m.group(1)
                except Exception:
                    pass

                if not otp_code:
                    continue

                # Get full message via JS clipboard intercept
                full_message = ""
                try:
                    driver.execute_script("""
                        window._capturedClipboard = '';
                        const origWrite = navigator.clipboard.writeText.bind(navigator.clipboard);
                        navigator.clipboard.writeText = function(text) {
                            window._capturedClipboard = text;
                            return origWrite(text);
                        };
                    """)
                    copy_btn = row.find_element(
                        By.XPATH,
                        ".//button[@title='Copy Full Message']"
                    )
                    driver.execute_script("arguments[0].click();", copy_btn)
                    time.sleep(1)
                    full_message = driver.execute_script("return window._capturedClipboard || '';")
                except Exception:
                    pass

                if not full_message:
                    full_message = "N/A"

                # Escape HTML
                full_message = full_message.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

                # Get country
                try:
                    country_cell = row.find_elements(By.TAG_NAME, "td")
                    country = country_cell[1].text.strip() if len(country_cell) > 1 else "Unknown"
                except Exception:
                    country = "Unknown"

                actual_number = "+" + row_number
                masked = mask_number(actual_number)
                now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                country = country.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

                # Skip duplicates
                otp_key = f"{row_number}:{otp_code}:{full_message}"
                if otp_key in sent_otps:
                    continue

                sent_otps.add(otp_key)
                logger.info(f"✅ New OTP: {otp_code} for {masked}")

                msg = (
                    f"━━━━━━━━━━━━━━━━━━━━━\n"
                    f"🔥 OTP RECEIVED! ✨\n"
                    f"━━━━━━━━━━━━━━━━━━━━━\n"
                    f"⏰ Time: {now_str}\n"
                    f"🌍 Country: {country}\n"
                    f"📞 Number: {masked}\n"
                    f"🔑 OTP: {otp_code}\n"
                    f"━━━━━━━━━━━━━━━━━━━━━\n"
                    f"📩 Full Message:\n\n"
                    f"{full_message}\n"
                    f"━━━━━━━━━━━━━━━━━━━━━"
                )

                send_to_group(msg, parse_mode=None)

        except Exception as e:
            logger.error(f"❌ Monitor error: {e}")
            driver = None
            time.sleep(10)


if __name__ == "__main__":
    monitor()