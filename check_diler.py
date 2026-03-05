import requests
from bs4 import BeautifulSoup
import os
import json
import hashlib

# ========== KONFIGURATION ==========
DILER_BASE = "https://diler.alemannenschule-wutoeschingen.de"
DILER_USERNAME = os.environ.get("DILER_USERNAME")
DILER_PASSWORD = os.environ.get("DILER_PASSWORD")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
# ====================================

STATE_FILE = "last_state.json"

def send_telegram(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "HTML"}
    try:
        response = requests.post(url, json=payload, timeout=10)
        print(f"Telegram Status: {response.status_code}")
        print(f"Telegram Antwort: {response.text}")
        return response.ok
    except Exception as e:
        print(f"Telegram-Fehler: {e}")
        return False

def load_last_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    return {}

def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f)

def check_diler():
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15"
    })

    # 1. Login-Seite & CSRF-Token
    login_url = f"{DILER_BASE}/index.php?option=com_users&view=login"
    try:
        resp = session.get(login_url, timeout=15)
    except Exception as e:
        print(f"Verbindung fehlgeschlagen: {e}")
        return

    soup = BeautifulSoup(resp.text, "html.parser")
    token_input = None
    for inp in soup.find_all("input", {"type": "hidden"}):
        if inp.get("name") and len(inp.get("name", "")) == 32:
            token_input = inp
            break

    if not token_input:
        print("CSRF-Token nicht gefunden.")
        send_telegram("⚠️ <b>DILER Bot Fehler:</b> CSRF-Token nicht gefunden!")
        return

    csrf_token = token_input["name"]

    # 2. Einloggen
    login_data = {
        "username": DILER_USERNAME,
        "password": DILER_PASSWORD,
        "option": "com_users",
        "task": "user.login",
        "return": "aW5kZXgucGhw",
        csrf_token: "1"
    }
    resp = session.post(login_url, data=login_data, timeout=15)
    logged_in = any(w in resp.text.lower() for w in ["abmelden", "logout", "ausloggen"])

    if not logged_in:
        print("Login fehlgeschlagen.")
        send_telegram("⚠️ <b>DILER Bot:</b> Login fehlgeschlagen!\nBitte Zugangsdaten in GitHub Secrets prüfen.")
        return
    print("Login erfolgreich!")

    # 3. Nachrichten-Seite prüfen
    messages_url = f"{DILER_BASE}/index.php?option=com_messages&view=messages"
    resp_msg = session.get(messages_url, timeout=15)
    soup_msg = BeautifulSoup(resp_msg.text, "html.parser")

    unread_msgs = soup_msg.find_all(class_=lambda c: c and "unread" in c.lower())
    msg_hash = hashlib.md5(resp_msg.text.encode()).hexdigest()

    last_state = load_last_state()
    last_hash = last_state.get("msg_hash")
    is_first_run = last_hash is None

    print(f"Ungelesene: {len(unread_msgs)}, Hash: {msg_hash[:12]}...")

    new_state = {"msg_hash": msg_hash, "unread_count": len(unread_msgs)}

    if is_first_run:
        send_telegram(
            "✅ <b>DILER Bot ist jetzt aktiv!</b>\n\n"
            "Ich überwache ab jetzt deine Nachrichten und benachrichtige dich sofort bei neuen Eingängen.\n\n"
            f"👉 <a href='{messages_url}'>DILER Nachrichten öffnen</a>"
        )
        print("Erststart-Nachricht gesendet!")
    elif msg_hash != last_hash:
        unread_count = len(unread_msgs)
        if unread_count > 0:
            text = f"📬 <b>DILER: {unread_count} neue Nachricht(en)!</b>\n\n👉 <a href='{messages_url}'>Jetzt öffnen</a>"
        else:
            text = f"🔔 <b>DILER: Dein Postfach wurde aktualisiert!</b>\n\n👉 <a href='{messages_url}'>Jetzt öffnen</a>"
        sent = send_telegram(text)
        print(f"Benachrichtigung {'gesendet' if sent else 'fehlgeschlagen'}!")
    else:
        print("Keine Änderungen.")

    save_state(new_state)

if __name__ == "__main__":
    check_diler()
