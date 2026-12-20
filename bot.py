import html
import json
import os
import telebot
import requests
import schedule
import time
import threading
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv('BOT_TOKEN')
if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN missing from env")

SUBSCRIBERS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'subscribers.json')
bot = telebot.TeleBot(BOT_TOKEN)
subscribers_lock = threading.Lock()


def load_subscribers():
    if not os.path.exists(SUBSCRIBERS_FILE):
        return []
    try:
        with open(SUBSCRIBERS_FILE, 'r') as f:
            return json.load(f)
    except Exception as e:
        print(f"Couldn't load subscribers: {e}")
        return []

def save_subscribers(subs):
    try:
        with open(SUBSCRIBERS_FILE, 'w') as f:
            json.dump(subs, f)
    except Exception as e:
        print(f"Couldn't save subscribers: {e}")

with subscribers_lock:
    subscribers = load_subscribers()


def scrape_juvenes_restaurant(url, restaurant_name, target_menu_ids=None):
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        data = response.json()

        if not (data and 'kitchenName' in data[0]):
            return f"⬇⬇⬇ <b>{restaurant_name}</b> ⬇⬇⬇ \n- <i>No menu data found in API</i>\n"

        menu_text = ""
        found_items = False

        for menu in data[0].get('menuTypes', []):
            menu_type_id = menu.get('menuTypeId')
            if target_menu_ids and menu_type_id not in target_menu_ids:
                continue

            # Kerttu and Voltti come in the same response
            name = restaurant_name
            if target_menu_ids:
                name = {118: "Kerttu", 119: "Voltti"}.get(menu_type_id, restaurant_name)

            menu_text += f"⬇⬇⬇ <b>{name}</b> ⬇⬇⬇ \n"

            menus = menu.get('menus', [])
            days = menus[0].get('days', []) if menus else []
            meals = days[0].get('mealoptions', []) if days else []

            for meal in meals:
                meal_name = meal.get('name', '')
                if not meal_name.upper().startswith("LOUNAS"):
                    continue
                found_items = True
                menu_text += f"\n<b>{html.escape(meal_name)}</b>\n"
                for item in meal.get('menuItems', []):
                    menu_text += f"- {html.escape(item.get('name', 'Unknown dish'))}\n"

            if target_menu_ids:
                menu_text += "\n"

        if not found_items:
            if not menu_text:
                menu_text = f"⬇⬇⬇ <b>{restaurant_name}</b> ⬇⬇⬇ \n"
            return menu_text + "- <i>No matching Lounas found for this day</i>\n"

        return menu_text.strip() + "\n"

    except requests.exceptions.RequestException as e:
        print(f"{restaurant_name}: request failed: {e}")
        return f"🍽️ <b>{restaurant_name}</b>\n- <i>Service temporarily unavailable.</i>\n"
    except json.JSONDecodeError as e:
        print(f"{restaurant_name}: bad json: {e}")
        return f"🍽️ <b>{restaurant_name}</b>\n- <i>Error parsing menu data.</i>\n"
    except Exception as e:
        print(f"{restaurant_name}: {e}")
        return f"🍽️ <b>{restaurant_name}</b>\n- <i>Service temporarily unavailable.</i>\n"


def scrape_juvenes_mara():
    url = "https://fi.jamix.cloud/apps/menuservice/rest/haku/menu/93077/49?lang=fi"
    return scrape_juvenes_restaurant(url, "Mara")

def scrape_juvenes_foobar():
    url = "https://fi.jamix.cloud/apps/menuservice/rest/haku/menu/93077/69?lang=fi"
    return scrape_juvenes_restaurant(url, "Foobar")

def scrape_juvenes_kerttu_ja_voltti():
    url = "https://fi.jamix.cloud/apps/menuservice/rest/haku/menu/93077/70?lang=fi"
    return scrape_juvenes_restaurant(url, "Kerttu & Voltti", target_menu_ids=[118, 119])

def scrape_sodexo_mustikka_hilla():
    today = datetime.now().strftime("%Y-%m-%d")
    url = f"https://www.sodexo.fi/ruokalistat/output/daily_json/3305493/{today}"

    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        data = response.json()

        menu_text = "⬇⬇⬇ <b>Sodexo</b> ⬇⬇⬇ \n"
        found_items = False
        courses = data.get('courses') or []
        if isinstance(courses, dict):
            courses = courses.values()

        for course in courses:
            title = course.get('title_fi', '')
            category = course.get('category', '')
            diets = course.get('properties', '')

            if title and category in ("FROM OUR FAVORITES", "Ravintola Mustikka Grilli"):
                found_items = True
                diet_str = f" <i>({html.escape(diets)})</i>" if diets else ""
                menu_text += f"\n<b>{html.escape(category)}</b>\n- {html.escape(title)}{diet_str}\n"

        if not found_items:
            return menu_text + "- <i>No matching Lounas found for today (might be closed)</i>\n"

        return menu_text.strip() + "\n"

    except Exception as e:
        print(f"Mustikka & Hilla: {e}")
        return "⬇⬇⬇ <b>Mustikka & Hilla</b> ⬇⬇⬇\n- <i>Service temporarily unavailable.</i>\n"

def get_all_menus():
    return "\n\n".join([
        scrape_juvenes_foobar(),
        scrape_juvenes_kerttu_ja_voltti(),
        scrape_juvenes_mara(),
        scrape_sodexo_mustikka_hilla(),
    ])

def truncate(text, limit=4000):
    # telegram caps messages at 4096 chars
    if len(text) > limit:
        return text[:limit] + "\n...[Truncated]"
    return text


@bot.message_handler(commands=['start'])
def handle_start(message):
    chat_id = message.chat.id
    with subscribers_lock:
        if chat_id in subscribers:
            reply = "ℹ️ You are already subscribed!"
        else:
            subscribers.append(chat_id)
            save_subscribers(subscribers)
            reply = (
                "✅ <b>Subscribed!</b> This chat will now receive "
                "daily menus every morning.\n\n"
                "Type /menu to fetch today's menu immediately, or /stop to unsubscribe."
            )
    bot.send_message(chat_id, reply, parse_mode='HTML')

@bot.message_handler(commands=['stop', 'unsubscribe'])
def handle_stop(message):
    chat_id = message.chat.id
    with subscribers_lock:
        if chat_id in subscribers:
            subscribers.remove(chat_id)
            save_subscribers(subscribers)
            reply = "❌ <b>Unsubscribed.</b> You will no longer receive daily automated menus."
        else:
            reply = "ℹ️ This chat is not currently subscribed."
    bot.send_message(chat_id, reply, parse_mode='HTML')

@bot.message_handler(commands=['menu'])
def send_menu_command(message):
    bot.reply_to(message, "Fetching today's campus menus directly from the sources... ⏳")
    bot.send_message(message.chat.id, truncate(get_all_menus()), parse_mode='HTML')

def broadcast_daily_menu():
    with subscribers_lock:
        current_subscribers = list(subscribers)

    if not current_subscribers:
        print("No subscribers")
        return

    today = datetime.now().strftime("%d-%m-%Y")
    msg = truncate(f"<b>Päivän {today} Lipasto Ruokalistat</b>\n\n" + get_all_menus())

    for chat_id in current_subscribers:
        try:
            bot.send_message(chat_id, msg, parse_mode='HTML')
            print(f"Sent menu to {chat_id}")
        except telebot.apihelper.ApiTelegramException as e:
            # only drop chats that are really gone, not ones hit by a bad message
            if e.error_code == 403 or "chat not found" in e.description:
                print(f"Removing {chat_id}")
                with subscribers_lock:
                    if chat_id in subscribers:
                        subscribers.remove(chat_id)
                        save_subscribers(subscribers)
            else:
                print(f"Failed to send to {chat_id}: {e}")
        except Exception as e:
            # an uncaught error here would kill the scheduler thread for good
            print(f"Failed to send to {chat_id}: {e}")

def schedule_checker():
    schedule.every().day.at("09:00").do(broadcast_daily_menu)

    while True:
        schedule.run_pending()
        time.sleep(60)

if __name__ == "__main__":
    threading.Thread(target=schedule_checker, daemon=True).start()
    print("Bot running, Ctrl+C to stop")
    bot.infinity_polling()
