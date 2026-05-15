import os
import random
import string
import re
import time
import threading
import json
import logging
from typing import Optional, Dict, List
from dataclasses import dataclass

import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# ── Config ──
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "8163388121:AAE43soZ-3VDZ2Ric7ojkON2ljh1K0CEqWY")
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID", "7247536877")


@dataclass
class AccountCredentials:
    username: str
    password: str
    email: str
    session_id: str
    csrf_token: str
    ds_user_id: str
    ig_did: str
    rur: str
    mid: str
    datr: str

    def get_cookie_string(self) -> str:
        return (
            f"datr={self.datr}; ig_did={self.ig_did}; mid={self.mid}; "
            f"csrftoken={self.csrf_token}; ds_user_id={self.ds_user_id}; "
            f"sessionid={self.session_id}; rur=\"{self.rur}\""
        )

    def __str__(self):
        return (
            f"Email: {self.email}\n"
            f"Username: {self.username}\n"
            f"Password: {self.password}\n"
            f"Cookie String:\n{self.get_cookie_string()}"
        )


def get_dot_combinations(email: str, max_count: int) -> List[str]:
    try:
        username, domain = email.split('@')
    except ValueError:
        return [email]
    username = username.replace('.', '')
    combinations = []
    positions = range(1, len(username))
    total = 1 << len(list(positions))
    positions = range(1, len(username))
    for i in range(total):
        if len(combinations) >= max_count:
            break
        parts, last = [], 0
        for j, pos in enumerate(positions):
            if (i >> j) & 1:
                parts.append(username[last:pos])
                last = pos
        parts.append(username[last:])
        combinations.append('.'.join(parts) + '@' + domain)
    return combinations


class IGCreator:
    def __init__(self):
        self.email = ""
        self.signup_code = ""
        self.csrf_token = ""
        self.mid = ""
        self.datr = ""
        self.ig_did = ""
        self.app_id = "936619743392459"
        self.rollout_hash = "1"
        self.cookies = []

    def close(self):
        pass

    def init_headers(self):
        from playwright.sync_api import sync_playwright
        import time
        max_attempts = 3
        for attempt in range(max_attempts):
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch(headless=True)
                    context = browser.new_context(
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                        viewport={'width': 1280, 'height': 720}
                    )
                    page = context.new_page()
                    page.goto("https://www.instagram.com/accounts/emailsignup/", timeout=30000)
                    page.wait_for_timeout(3000)

                    self.cookies = context.cookies()
                    self.csrf_token = next((c['value'] for c in self.cookies if c['name'] == 'csrftoken'), '')
                    self.mid = next((c['value'] for c in self.cookies if c['name'] == 'mid'), '')
                    self.datr = next((c['value'] for c in self.cookies if c['name'] == 'datr'), '')
                    self.ig_did = next((c['value'] for c in self.cookies if c['name'] == 'ig_did'), '')

                    if not self.csrf_token or not self.mid:
                        raise ValueError("Failed to extract required cookies from initial response")

                    self.app_id = str(page.evaluate('() => window._sharedData?.config?.viewerId || "936619743392459"'))
                    self.rollout_hash = str(page.evaluate('() => window.__initialData?.rollout_hash || "1"'))

                    logger.info(f"Headers generated successfully. MID: {self.mid}")
                    return True

            except Exception as e:
                logger.error(f"Error generating headers (Attempt {attempt + 1}): {e}")
                if attempt == max_attempts - 1:
                    raise
                time.sleep(2)

    def _execute_fetch(self, url, data, referer_path=None):
        from playwright.sync_api import sync_playwright
        import urllib.parse
        import json
        form_data = urllib.parse.urlencode(data)
        
        referer_js = f"window.history.pushState({{}}, '', '{referer_path}');" if referer_path else ""
        
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
                viewport={'width': 1280, 'height': 720}
            )
            if self.cookies:
                context.add_cookies(self.cookies)
                
            page = context.new_page()
            page.goto("https://www.instagram.com/accounts/emailsignup/", timeout=30000)
            
            # Simulate human behavior delay
            import random
            page.wait_for_timeout(random.randint(2500, 5500))
            
            result = page.evaluate(f'''
                async () => {{
                    {referer_js}
                    try {{
                        const res = await fetch('{url}', {{
                            method: 'POST',
                            headers: {{
                                'x-csrftoken': '{self.csrf_token}',
                                'x-ig-app-id': '{self.app_id}',
                                'content-type': 'application/x-www-form-urlencoded',
                                'x-instagram-ajax': '{self.rollout_hash}',
                                'x-requested-with': 'XMLHttpRequest'
                            }},
                            body: '{form_data}'
                        }});
                        
                        const text = await res.text();
                        return {{status: res.status, text: text}};
                    }} catch (e) {{
                        return {{error: e.toString()}};
                    }}
                }}
            ''')
            self.cookies = context.cookies()
            return result

    def send_otp(self, email):
        self.email = email
        try:
            data = {'device_id': self.mid, 'email': email}
            result = self._execute_fetch('/api/v1/accounts/send_verify_email/', data, '/accounts/emailsignup/')
            
            if 'error' in result:
                raise Exception(result['error'])
                
            response_text = result.get('text', '')
            
            if '"email_sent":true' in response_text or '"email_sent": true' in response_text:
                logger.info(f"Verification email sent successfully to {email}")
                return True, response_text
            else:
                logger.error(f"Failed to send verification email: {response_text}")
                return False, response_text
        except Exception as e:
            logger.error(f"Error sending verification email: {e}")
            return False, str(e)

    def verify_otp(self, code):
        try:
            data = {'code': code, 'device_id': self.mid, 'email': self.email}
            logger.info(f"Verifying OTP for {self.email} with code {code}...")
            
            result = self._execute_fetch('/api/v1/accounts/check_confirmation_code/', data, '/accounts/signup/emailConfirmation/')
            
            if 'error' in result:
                raise Exception(result['error'])
                
            response_text = result.get('text', '')
            logger.info(f"Verify OTP response: {response_text}")
            
            response_json = {}
            try:
                import json
                response_json = json.loads(response_text)
            except:
                pass
                
            if response_json.get('status') == 'ok' and 'signup_code' in response_json:
                self.signup_code = response_json.get('signup_code', '')
                return True, response_text
            else:
                logger.error(f"Failed to validate code: {response_text}")
                return False, response_text
        except Exception as e:
            logger.error(f"Error validating verification code: {e}")
            return False, str(e)

    def create_account(self, username, password, firstname):
        try:
            import random
            import time
            month, day, year = random.randint(1, 12), random.randint(1, 28), random.randint(1990, 2001)

            data = {
                'enc_password': f'#PWD_INSTAGRAM_BROWSER:0:{int(time.time())}:{password}',
                'email': self.email,
                'username': username,
                'first_name': firstname,
                'month': month,
                'day': day,
                'year': year,
                'client_id': self.mid,
                'seamless_login_enabled': '1',
                'tos_version': 'row',
                'force_sign_up_code': self.signup_code,
            }

            logger.info(f"Creating account with username: {username} and signup_code: {self.signup_code}")
            
            result = self._execute_fetch('/api/v1/web/accounts/web_create_ajax/', data, '/accounts/signup/username/')
            
            if 'error' in result:
                raise Exception(result['error'])
                
            response_text = result.get('text', '')
            status_code = result.get('status', 0)
            
            logger.info(f"Create response: {status_code} - {response_text[:500]}")

            if '"account_created":true' in response_text or '"account_created": true' in response_text:
                session_id = next((c['value'] for c in self.cookies if c['name'] == 'sessionid'), '')
                ds_user_id = next((c['value'] for c in self.cookies if c['name'] == 'ds_user_id'), '')
                
                if not ds_user_id:
                    try:
                        import json
                        rj = json.loads(response_text)
                        ds_user_id = str(rj.get('created_user', {}).get('pk', ''))
                    except:
                        pass
                
                creds = AccountCredentials(
                    username=username,
                    password=password,
                    email=self.email,
                    session_id=session_id,
                    csrf_token=next((c['value'] for c in self.cookies if c['name'] == 'csrftoken'), self.csrf_token),
                    ds_user_id=ds_user_id,
                    ig_did=next((c['value'] for c in self.cookies if c['name'] == 'ig_did'), self.ig_did),
                    rur=next((c['value'] for c in self.cookies if c['name'] == 'rur'), ''),
                    mid=next((c['value'] for c in self.cookies if c['name'] == 'mid'), self.mid),
                    datr=next((c['value'] for c in self.cookies if c['name'] == 'datr'), self.datr)
                )
                return True, creds
            else:
                return False, response_text

        except Exception as e:
            logger.error(f"Error creating account: {e}")
            return False, str(e)



# ── Telegram Bot ──
bot = telebot.TeleBot(TELEGRAM_TOKEN)
user_sessions = {}

INDIAN_FIRST = ["Aarav","Vihaan","Vivaan","Ananya","Diya","Advik","Kabir","Reyansh","Sai","Arjun","Ishaan","Rudra","Sia","Myra","Ayaan","Rohan","Shreya","Yash","Priya","Riya","Rahul","Amit","Pooja","Neha","Raj","Simran","Aditya","Krishna"]
INDIAN_LAST = ["Sharma","Verma","Gupta","Kumar","Singh","Patel","Reddy","Rao","Yadav","Malhotra","Mehta","Choudhary","Thakur","Mishra","Pandey","Joshi","Desai","Shah"]


def gen_username(email=None):
    if email:
        base = email.split('@')[0].replace('.', '')[:5]
        suf = ''.join(random.choices(string.ascii_lowercase + string.digits, k=3))
        return f"{base}{suf}"
    first = random.choice(INDIAN_FIRST).lower()
    last = random.choice(INDIAN_LAST).lower()
    return f"{first}{last}{random.randint(100, 9999)}"


def is_valid_email(v):
    return bool(v and re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", v))


@bot.message_handler(commands=["start"])
def start_msg(message):
    logger.info(f"/start from {message.chat.username or message.chat.id}")
    text = (
        "🔥 *PROOFY IG CREATOR* 🔥\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "🟢 *Status:* `Online & Ready`\n"
        "⚙️ *Engine:* `Web Create Ajax v2`\n"
        "🔐 *Encryption:* `AES-GCM + NaCl SealedBox`\n"
        "🌐 *TLS:* `Chrome Impersonation`\n\n"
        "⚡ _Fast • Reliable • Cookie Export_\n\n"
        "📌 *Features:*\n"
        "  ├ 🍪 Auto Cookie Extraction\n"
        "  ├ 📧 Single & Bulk Mode\n"
        "  ├ 🔄 Gmail Dot Trick Support\n"
        "  └ 💾 Auto-save to File\n\n"
        "👇 *Select an option to begin:*\n\n"
        "_Made with ❤️ by @ProofyGamerz_"
    )
    mk = InlineKeyboardMarkup(row_width=1)
    mk.add(
        InlineKeyboardButton("🚀 Create Single Account", callback_data="single"),
        InlineKeyboardButton("📦 Bulk Create (Gmail Dot Trick)", callback_data="bulk"),
        InlineKeyboardButton("ℹ️ Help & Guide", callback_data="guide"),
        InlineKeyboardButton("📢 Join Proofy Gamerz", url="https://t.me/ProofyGamerz"),
    )
    
    if str(message.chat.id) == ADMIN_CHAT_ID:
        mk.add(InlineKeyboardButton("🛡️ Admin Panel", callback_data="admin_panel"))
        
    try:
        bot.edit_message_text(text, message.chat.id, message.message_id, parse_mode="Markdown", reply_markup=mk)
    except:
        bot.send_message(message.chat.id, text, parse_mode="Markdown", reply_markup=mk)


@bot.callback_query_handler(func=lambda c: c.data == "admin_panel")
def admin_panel(call):
    if str(call.message.chat.id) != ADMIN_CHAT_ID:
        bot.answer_callback_query(call.id, "Unauthorized access.", show_alert=True)
        return
        
    account_count = 0
    try:
        with open('accounts.txt', 'r') as f:
            account_count = len([line for line in f if line.strip()])
    except:
        pass
        
    text = (
        "🛡️ *ADMIN PANEL*\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "📊 *Statistics:*\n"
        f"  ├ Total Accounts Created: `{account_count}`\n"
        "  └ Engine Status: `Active`\n\n"
        "⚙️ *System Info:*\n"
        "  ├ Server: `Railway / Local`\n"
        "  └ Browser: `Playwright Chromium`\n\n"
    )
    mk = InlineKeyboardMarkup()
    mk.add(InlineKeyboardButton("🔙 Back to Menu", callback_data="home"))
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=mk)


@bot.callback_query_handler(func=lambda c: c.data == "guide")
def show_guide(call):
    text = (
        "📖 *PROOFY IG CREATOR — GUIDE*\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "🔹 *Single Mode:*\n"
        "  ├ Send any email address\n"
        "  ├ Enter OTP from your inbox\n"
        "  └ Get account + cookies instantly!\n\n"
        "🔹 *Bulk Mode (Gmail Only):*\n"
        "  ├ Send your Gmail address\n"
        "  ├ Choose count (5/10/15/20/custom)\n"
        "  ├ Bot generates dot-trick variants\n"
        "  └ Enter OTP for each, get all accounts!\n\n"
        "💡 *What is Gmail Dot Trick?*\n"
        "`t.est@gmail.com` = `test@gmail.com`\n"
        "Gmail ignores dots, but Instagram treats them as different emails!\n\n"
        "🍪 *Cookie Format:*\n"
        "`csrftoken=xxx; sessionid=yyy; ds_user_id=zzz`\n\n"
        "_Made with ❤️ by @ProofyGamerz_"
    )
    mk = InlineKeyboardMarkup()
    mk.add(
        InlineKeyboardButton("🔙 Back to Menu", callback_data="home"),
        InlineKeyboardButton("📢 Join Proofy Gamerz", url="https://t.me/ProofyGamerz"),
    )
    bot.edit_message_text(text, call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=mk)


@bot.callback_query_handler(func=lambda c: c.data == "home")
def go_home(call):
    start_msg(call.message)


@bot.callback_query_handler(func=lambda c: c.data == "single")
def ask_email(call):
    mk = InlineKeyboardMarkup()
    mk.add(InlineKeyboardButton("🔙 Back to Menu", callback_data="home"))
    bot.edit_message_text("📧 *Send me the email address:*\n\n_Or press Back to return._", call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=mk)
    bot.register_next_step_handler(call.message, process_email)


@bot.callback_query_handler(func=lambda c: c.data == "bulk")
def ask_bulk(call):
    mk = InlineKeyboardMarkup()
    mk.add(InlineKeyboardButton("🔙 Back to Menu", callback_data="home"))
    bot.edit_message_text(
        "📦 *BULK MODE (Gmail Dot Trick)*\n\n"
        "Send your base Gmail address.\n"
        "_Example:_ `myemail@gmail.com`\n\n"
        "I'll generate dot-trick variants automatically.\n"
        "_Or press Back to return._",
        call.message.chat.id, call.message.message_id, parse_mode="Markdown", reply_markup=mk
    )
    bot.register_next_step_handler(call.message, process_bulk_email)


def process_bulk_email(message):
    email = (message.text or "").strip()
    cid = message.chat.id
    if email.startswith("/"):
        if email == "/start":
            start_msg(message)
        return
    if not is_valid_email(email) or 'gmail.com' not in email.lower():
        mk = InlineKeyboardMarkup()
        mk.add(InlineKeyboardButton("🔙 Back to Menu", callback_data="home"))
        bot.send_message(cid, "❌ *Please enter a valid Gmail address.*", parse_mode="Markdown", reply_markup=mk)
        return
    user_sessions[cid] = {'bulk_email': email}
    mk = InlineKeyboardMarkup(row_width=4)
    mk.row(
        InlineKeyboardButton("5", callback_data="bulk_count_5"),
        InlineKeyboardButton("10", callback_data="bulk_count_10"),
        InlineKeyboardButton("15", callback_data="bulk_count_15"),
        InlineKeyboardButton("20", callback_data="bulk_count_20"),
    )
    mk.row(InlineKeyboardButton("✏️ Custom Number", callback_data="bulk_count_custom"))
    mk.row(InlineKeyboardButton("🔙 Back to Menu", callback_data="home"))
    bot.send_message(cid, f"📧 Base email: `{email}`\n\n🔢 *How many accounts do you want to create?*", parse_mode="Markdown", reply_markup=mk)


@bot.callback_query_handler(func=lambda c: c.data.startswith("bulk_count_"))
def handle_bulk_count(call):
    cid = call.message.chat.id
    count_str = call.data.replace("bulk_count_", "")
    
    if count_str == "custom":
        bot.edit_message_text("✏️ *Enter the number of accounts you want:*\n_Type any number (max 50)_", cid, call.message.message_id, parse_mode="Markdown")
        bot.register_next_step_handler(call.message, process_bulk_custom_count)
        return
    
    count = int(count_str)
    base = user_sessions.get(cid, {}).get('bulk_email')
    if not base:
        bot.edit_message_text("❌ Session lost. /start again.", cid, call.message.message_id)
        return
    start_bulk_with_count(cid, call.message.message_id, base, count)


def process_bulk_custom_count(message):
    cid = message.chat.id
    try:
        count = min(max(int(message.text.strip()), 1), 50)
    except:
        mk = InlineKeyboardMarkup()
        mk.add(InlineKeyboardButton("🔙 Back to Menu", callback_data="home"))
        bot.send_message(cid, "❌ *Enter a valid number.* Try /start again.", parse_mode="Markdown", reply_markup=mk)
        return
    base = user_sessions.get(cid, {}).get('bulk_email')
    if not base:
        bot.send_message(cid, "❌ Session lost. /start again.")
        return
    msg = bot.send_message(cid, "⏳ Starting...")
    start_bulk_with_count(cid, msg.message_id, base, count)


def start_bulk_with_count(cid, mid, base_email, count):
    emails = get_dot_combinations(base_email, count)
    bot.edit_message_text(
        f"📨 Generated *{len(emails)}* email variants from `{base_email}`\n\n"
        f"⚡ _Starting creation... Each account needs an OTP from your inbox._",
        cid, mid, parse_mode="Markdown"
    )
    user_sessions[cid] = {'bulk_emails': emails, 'bulk_index': 0, 'results': []}
    start_next_bulk(cid)


def start_next_bulk(cid):
    data = user_sessions.get(cid)
    if not data or 'bulk_emails' not in data:
        return
    idx = data['bulk_index']
    emails = data['bulk_emails']
    if idx >= len(emails):
        results = data['results']
        ok = sum(1 for r in results if r['ok'])
        summary = f"✅ *BULK COMPLETE*\n\n🎯 Success: *{ok}/{len(results)}*\n"
        for r in results:
            icon = "✅" if r['ok'] else "❌"
            summary += f"\n{icon} `{r['email']}`"
        mk = InlineKeyboardMarkup()
        mk.row(
            InlineKeyboardButton("🔙 Main Menu", callback_data="home"),
            InlineKeyboardButton("📦 Bulk Again", callback_data="bulk"),
        )
        bot.send_message(cid, summary, parse_mode="Markdown", reply_markup=mk)
        return

    email = emails[idx]
    msg = bot.send_message(cid, f"⚡ *[{idx+1}/{len(emails)}]* Initializing for `{email}`...", parse_mode="Markdown")
    threading.Thread(target=bulk_init_thread, args=(cid, msg.message_id, email)).start()


def bulk_init_thread(cid, mid, email):
    try:
        ig = IGCreator()
        ig.init_headers()
        ok, _ = ig.send_otp(email)
        if ok:
            user_sessions[cid]['ig'] = ig
            bot.edit_message_text(f"📬 *OTP sent to* `{email}`\n\n_Enter the 6-digit code:_", cid, mid, parse_mode="Markdown")
            bot.register_next_step_handler_by_chat_id(cid, process_bulk_otp)
        else:
            user_sessions[cid]['results'].append({'email': email, 'ok': False})
            user_sessions[cid]['bulk_index'] += 1
            bot.edit_message_text(f"❌ Failed to send OTP to `{email}`. Skipping...", cid, mid, parse_mode="Markdown")
            time.sleep(2)
            start_next_bulk(cid)
    except Exception as e:
        logger.error(f"Bulk init error: {e}")
        user_sessions[cid]['results'].append({'email': email, 'ok': False})
        user_sessions[cid]['bulk_index'] += 1
        bot.send_message(cid, f"❌ Error for `{email}`: `{str(e)[:100]}`", parse_mode="Markdown")
        time.sleep(2)
        start_next_bulk(cid)


def process_bulk_otp(message):
    code = (message.text or "").strip()
    cid = message.chat.id
    data = user_sessions.get(cid)
    if not data or 'ig' not in data:
        bot.send_message(cid, "❌ Session lost. /start again.")
        return
    ig = data['ig']
    email = data['bulk_emails'][data['bulk_index']]

    msg = bot.send_message(cid, "🔄 *Verifying OTP...*", parse_mode="Markdown")
    ok, _ = ig.verify_otp(code)
    if not ok:
        data['results'].append({'email': email, 'ok': False})
        data['bulk_index'] += 1
        bot.edit_message_text("❌ Invalid OTP. Skipping...", cid, msg.message_id)
        time.sleep(1)
        start_next_bulk(cid)
        return

    firstname = names.get_first_name()
    username = gen_username(email)
    password = f"{firstname.strip()}@{random.randint(111,999)}"
    time.sleep(random.uniform(2, 4))

    success, result = ig.create_account(username, password, firstname)
    if success:
        creds = result
        data['results'].append({'email': email, 'ok': True})
        bot.edit_message_text(
            f"✅ *Account Created!*\n\n👤 `{creds.username}`\n🔑 `{creds.password}`\n📧 `{creds.email}`\n\n🍪 `{creds.get_cookie_string()[:200]}...`",
            cid, msg.message_id, parse_mode="Markdown"
        )
        with open("accounts.txt", "a") as f:
            f.write(f"{creds.username}:{creds.password} | {creds.get_cookie_string()}\n")
    else:
        data['results'].append({'email': email, 'ok': False})
        bot.edit_message_text(f"❌ Creation failed for `{email}`", cid, msg.message_id, parse_mode="Markdown")

    data['bulk_index'] += 1
    time.sleep(3)
    start_next_bulk(cid)


def process_email(message):
    email = (message.text or "").strip()
    cid = message.chat.id
    if email.startswith("/"):
        if email == "/start":
            start_msg(message)
        return
    if not is_valid_email(email):
        bot.send_message(cid, "❌ *Invalid email.* Try again:", parse_mode="Markdown")
        bot.register_next_step_handler(message, process_email)
        return

    msg = bot.send_message(cid, "⚡ *Initializing session...*\n`Generating TLS fingerprint...`", parse_mode="Markdown")
    try:
        ig = IGCreator()
        ig.init_headers()
        user_sessions[cid] = {'ig': ig}
        bot.edit_message_text("✅ *Session ready!*\n🔄 *Sending OTP...*", cid, msg.message_id, parse_mode="Markdown")
    except Exception as e:
        logger.error(f"Init failed: {e}")
        bot.edit_message_text(f"❌ *Session failed:* `{str(e)[:100]}`", cid, msg.message_id, parse_mode="Markdown")
        return

    time.sleep(1)
    try:
        ok, resp = ig.send_otp(email)
        if ok:
            bot.edit_message_text("✅ *OTP Sent!*\n\n📬 _Check your inbox and enter the 6-digit code:_", cid, msg.message_id, parse_mode="Markdown")
            bot.register_next_step_handler(message, process_otp)
        else:
            bot.edit_message_text(f"❌ *OTP failed.*\n`{resp[:150]}`", cid, msg.message_id, parse_mode="Markdown")
    except Exception as e:
        bot.edit_message_text(f"❌ *Error:* `{str(e)[:100]}`", cid, msg.message_id, parse_mode="Markdown")


def process_otp(message):
    code = (message.text or "").strip()
    cid = message.chat.id
    if code.startswith("/"):
        if code == "/start":
            start_msg(message)
        return
    data = user_sessions.get(cid)
    if not data or 'ig' not in data:
        bot.send_message(cid, "⚠️ *Session expired.* /start again.", parse_mode="Markdown")
        return

    ig = data['ig']
    msg = bot.send_message(cid, "🔄 *Verifying OTP...*", parse_mode="Markdown")
    try:
        ok, resp = ig.verify_otp(code)
        if ok:
            bot.edit_message_text("✅ *OTP Verified!*\n\n🎯 _Creating your account..._", cid, msg.message_id, parse_mode="Markdown")
            threading.Thread(target=create_task, args=(cid, msg.message_id, ig)).start()
        else:
            bot.edit_message_text("❌ *Invalid OTP.* /start to retry.", cid, msg.message_id, parse_mode="Markdown")
    except Exception as e:
        bot.edit_message_text(f"❌ *Error:* `{str(e)[:100]}`", cid, msg.message_id, parse_mode="Markdown")


def create_task(cid, mid, ig):
    try:
        firstname = names.get_first_name()
        username = gen_username(ig.email)
        password = f"{firstname.strip()}@{random.randint(111,999)}"

        bot.edit_message_text(
            "⚡ *Creating account...*\n\n"
            f"👤 Username: `{username}`\n"
            f"📛 Name: `{firstname}`\n\n"
            "⏳ _Please wait..._",
            cid, mid, parse_mode="Markdown"
        )
        success, result = ig.create_account(username, password, firstname)

        if success:
            creds = result
            cookie = creds.get_cookie_string()

            bot.edit_message_text(
                "🎉 *ACCOUNT CREATED SUCCESSFULLY!* 🎉\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
                "📋 *Account Details:*\n"
                f"  ├ 👤 *Username:* `{creds.username}`\n"
                f"  ├ 🔑 *Password:* `{creds.password}`\n"
                f"  └ 📧 *Email:* `{creds.email}`\n\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                "🍪 *Session Cookies:*\n"
                f"`{cookie}`\n\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
                "💾 _Auto-saved to accounts.txt_\n\n"
                "✨ *Powered by Proofy Gamerz* ✨\n"
                "📢 _Join @ProofyGamerz for more tools!_",
                cid, mid, parse_mode="Markdown"
            )

            with open("accounts.txt", "a") as f:
                f.write(f"{creds.username}:{creds.password} | {cookie}\n")

            mk = InlineKeyboardMarkup()
            mk.row(
                InlineKeyboardButton("➕ Create Another", callback_data="single"),
                InlineKeyboardButton("🔙 Main Menu", callback_data="home"),
            )
            mk.add(InlineKeyboardButton("📢 Join Proofy Gamerz", url="https://t.me/ProofyGamerz"))
            bot.send_message(cid, "👆 _Copy the cookies above!_", parse_mode="Markdown", reply_markup=mk)
        else:
            error = "Unknown error"
            try:
                ej = json.loads(result)
                error = str(ej.get("errors", ej.get("message", result[:200])))
            except:
                error = str(result)[:200]
            
            mk = InlineKeyboardMarkup()
            mk.row(
                InlineKeyboardButton("🔄 Try Again", callback_data="single"),
                InlineKeyboardButton("🔙 Main Menu", callback_data="home"),
            )
            bot.edit_message_text(
                "❌ *Creation Failed*\n"
                "━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
                f"⚠️ Error: `{error}`\n\n"
                "💡 _Try with a different email or wait a bit._\n\n"
                "_Powered by @ProofyGamerz_",
                cid, mid, parse_mode="Markdown", reply_markup=mk
            )
    except Exception as e:
        logger.error(f"Create error: {e}")
        mk = InlineKeyboardMarkup()
        mk.add(InlineKeyboardButton("🔙 Main Menu", callback_data="home"))
        bot.send_message(cid, f"❌ *Error:* `{str(e)[:100]}`\n\n_@ProofyGamerz_", parse_mode="Markdown", reply_markup=mk)


def print_banner():
    os.system('cls' if os.name == 'nt' else 'clear')
    import sys, io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    C, M, G, Y, R = '\033[96m', '\033[95m', '\033[92m', '\033[93m', '\033[0m'
    banner = f"""{C}
  ____                   __         ___ ____
 |  _ \ _ __ ___   ___  / _|_   _  |_ _/ ___|
 | |_) | '__/ _ \ / _ \| |_| | | |  | | |  _
 |  __/| | | (_) | (_) |  _| |_| |  | | |_| |
 |_|   |_|  \___/ \___/|_|  \__, | |___\____|
                             |___/
{M}        >>> PROOFY GAMERZ IG CREATOR <<<{R}
{Y}  [ AES-GCM Encrypted | Web Ajax v2 | Dot Trick ]{R}
{G}  [ Cookie Extractor | Auto-Save | Premium UI ]{R}
{C}====================================================={R}"""
    print(banner)


if __name__ == "__main__":
    print_banner()
    frames = ["[=         ]","[===       ]","[=====     ]","[=======   ]","[========= ]","[==========]"]
    for f in frames:
        time.sleep(0.08)
        print(f"\r\033[92m  Starting \033[95m{f}\033[0m", end="", flush=True)
    print(f"\n\033[92m  [OK] Proofy IG Creator Bot is LIVE!\033[0m")
    print(f"\033[93m  [*] Waiting for Telegram messages...\033[0m\n")
    try:
        bot.remove_webhook()
        bot.polling(none_stop=True)
    except Exception as e:
        if "409" in str(e):
            print("\033[93m  [!] Another instance is already running! Kill it first.\033[0m")
        else:
            print(f"\033[91m  [X] Error: {e}\033[0m")

