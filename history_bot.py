import os
import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup, KeyboardButton
import threading
import time
import urllib.request
import urllib.error
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

# --- 1. שרת דמה ל-Render ---
class DummyHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header('Content-type', 'text/html')
        self.end_headers()
        self.wfile.write(b"History Bot is running!")
    def do_HEAD(self):
        self.send_response(200)
        self.send_header('Content-type', 'text/html')
        self.end_headers()

def run_dummy_server():
    port = int(os.environ.get('PORT', 8080))
    server = HTTPServer(('0.0.0.0', port), DummyHandler)
    server.serve_forever()

threading.Thread(target=run_dummy_server, daemon=True).start()

# --- 2. פינג עצמי ---
def keep_awake():
    while True:
        time.sleep(600)
        try:
            url = os.environ.get('KEEP_ALIVE_URL')
            if url:
                urllib.request.urlopen(url)
        except Exception:
            pass

threading.Thread(target=keep_awake, daemon=True).start()

# --- 3. הגדרות הבוט החדש ו-JSONBin ---
TOKEN = os.environ.get('HISTORY_BOT_TOKEN', '9261360132:AAFuB1xtrlVyjdNrOHIpheOt5mi1PGSynAo')
ADMIN_ID = str(os.environ.get('ADMIN_ID', '9117707312'))
JSONBIN_API_KEY = os.environ.get('JSONBIN_API_KEY', '$2a$10$MyiqOwUKfW/CrW9W59aL7OxMhumTrKj9bcsl3PCMPtgMEFHnr1T8q')
JSONBIN_BIN_ID = os.environ.get('JSONBIN_BIN_ID', '6a15e64c5e02c046e3196e71')

bot = telebot.TeleBot(TOKEN)
JSONBIN_URL = f"https://api.jsonbin.io/v3/b/{JSONBIN_BIN_ID}"

# --- טעינת היסטוריה מ-JSONBin ---
def load_history():
    try:
        req = urllib.request.Request(
            f"{JSONBIN_URL}/latest",
            headers={'X-Master-Key': JSONBIN_API_KEY}
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            record = data.get('record', [])
            return record if isinstance(record, list) else []
    except Exception as e:
        print(f"Error loading history: {e}")
        return None

# --- בדיקת תקינות של קישור ---
def check_url_status(url):
    try:
        req = urllib.request.Request(
            url,
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
        )
        with urllib.request.urlopen(req, timeout=10) as response:
            status_code = response.getcode()
            html = response.read().decode('utf-8', errors='ignore')
            if "החשבון חסום" in html:
                return "⛔ החשבון חסום"
            elif 200 <= status_code < 400:
                return "✅ תקין"
            else:
                return "⚠️ לא תקין"
    except urllib.error.HTTPError:
        return "❌ שגיאה באתר"
    except Exception:
        return "❌ האתר נפל"

# --- תפריט הכפתורים המצומצם ---
def get_main_menu():
    markup = ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row(
        KeyboardButton("🔍 חיפוש ובדיקת שובר"),
        KeyboardButton("🟢 בדיקת זמינות הבוט")
    )
    return markup

def get_single_check_keyboard(index, text="בדיקה 🧐"):
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton(text, callback_data=f"chk_{index}"))
    return markup

# --- פקודת /start ---
@bot.message_handler(commands=['start', 'menu'])
def send_welcome(message):
    if str(message.from_user.id) != ADMIN_ID:
        return
    bot.send_message(
        message.chat.id,
        "הבוט פעיל ומוכן!\n\n"
        "• שלח לי **מספר שובר** (או חלק מהשם) ואבדוק אותו ברקע.\n"
        "• השתמש בכפתורים למטה לבדיקת זמינות או חיפוש.",
        parse_mode="Markdown",
        reply_markup=get_main_menu()
    )

# --- כפתור 1: בדיקת זמינות הבוט ו-JSONBin ---
@bot.message_handler(func=lambda m: m.text == "🟢 בדיקת זמינות הבוט")
def check_bot_availability(message):
    if str(message.from_user.id) != ADMIN_ID:
        return
    status_msg = bot.send_message(message.chat.id, "בודק זמינות... ⏳")
    history = load_history()

    if history is not None:
        text = (
            "✅ **הבוט זמין ופעיל!**\n"
            f"• חיבור למאגר (JSONBin): תקין 🟢\n"
            f"• שוברים שמורים לבדיקה: {len(history)}"
        )
    else:
        text = (
            "⚠️ **הבוט פעיל, אבל יש בעיה בחיבור למאגר (JSONBin).**\n"
            "בדוק את ה-API Key או ה-Bin ID."
        )

    bot.edit_message_text(text, message.chat.id, status_msg.message_id, parse_mode="Markdown")

# --- כפתור 2: חיפוש ובדיקת שובר ---
@bot.message_handler(func=lambda m: m.text == "🔍 חיפוש ובדיקת שובר")
def prompt_search(message):
    if str(message.from_user.id) != ADMIN_ID:
        return
    bot.send_message(message.chat.id, "שלח לי עכשיו את **מספר השובר** (או חלק משם השובר) ואבדוק את התקינות שלו ברקע:")

# --- בדיקה חוזרת על כפתור שמתעדכן במקום ---
@bot.callback_query_handler(func=lambda call: call.data.startswith("chk_"))
def handle_check_callback(call):
    if str(call.from_user.id) != ADMIN_ID:
        bot.answer_callback_query(call.id)
        return

    idx = int(call.data.split("_", 1)[1])
    chat_id = call.message.chat.id
    message_id = call.message.message_id

    try:
        bot.edit_message_reply_markup(chat_id, message_id, reply_markup=get_single_check_keyboard(idx, "בודק... ⏳"))
    except Exception:
        pass

    history = load_history()
    if not history or idx >= len(history):
        try:
            bot.edit_message_reply_markup(chat_id, message_id, reply_markup=get_single_check_keyboard(idx, "⚠️ לא נמצא"))
        except Exception:
            pass
        bot.answer_callback_query(call.id)
        return

    result = check_url_status(history[idx]['url'])
    try:
        bot.edit_message_reply_markup(chat_id, message_id, reply_markup=get_single_check_keyboard(idx, result))
    except Exception:
        pass
    bot.answer_callback_query(call.id)

# --- חיפוש ובדיקה ברקע כששולחים מספר שובר ---
def run_background_search(chat_id, query_text, status_msg_id):
    history = load_history()
    if history is None:
        bot.edit_message_text("❌ שגיאה בחיבור למאגר (JSONBin).", chat_id, status_msg_id)
        return

    query = query_text.lower()
    matches = []
    for i, item in enumerate(history):
        item_code = str(item.get('code', '')).lower()
        item_name = str(item.get('name', '')).lower()
        if query in item_code or query in item_name:
            matches.append((i, item))

    if not matches:
        bot.edit_message_text(f"🔍 לא נמצא שובר שתואם ל: <code>{query_text}</code>", chat_id, status_msg_id, parse_mode="HTML")
        return

    try:
        bot.delete_message(chat_id, status_msg_id)
    except Exception:
        pass

    for idx, item in matches:
        status = check_url_status(item['url'])
        response = (
            f"<b>{item.get('name', 'שובר')}</b>\n"
            f"קוד: <code>{item.get('code', 'לא צוין')}</code>\n"
            f"תוקף: {item.get('expiry', 'לא צוין')}\n"
            f"סטטוס עכשיו: <b>{status}</b>\n"
            f'<a href="{item.get("url")}">###</a>'
        )
        bot.send_message(
            chat_id,
            response,
            parse_mode="HTML",
            disable_web_page_preview=True,
            reply_markup=get_single_check_keyboard(idx, status)
        )

@bot.message_handler(func=lambda message: True)
def handle_search_message(message):
    if str(message.from_user.id) != ADMIN_ID:
        return

    text = (message.text or "").strip()
    if not text:
        return

    status_msg = bot.send_message(message.chat.id, "🔍 מחפש ובודק ברקע... ⏳")
    threading.Thread(
        target=run_background_search,
        args=(message.chat.id, text, status_msg.message_id),
        daemon=True
    ).start()

if __name__ == "__main__":
    while True:
        try:
            bot.polling(none_stop=True, timeout=90, long_polling_timeout=90)
        except Exception as e:
            print(f"Connection lost: {e}")
            time.sleep(15)
