# menu-bot

Telegram bot that posts the daily lunch menus from Juvenes (Foobar, Kerttu, Voltti, Mara) and Sodexo Mustikka & Hilla.

## Setup

```
pip install -r requirements.txt
cp .env.example .env   # then put your bot token in .env
python bot.py
```

## Commands

- `/start` subscribe this chat to the daily menu (sent at 09:00, server time)
- `/stop` unsubscribe
- `/menu` get today's menu now
