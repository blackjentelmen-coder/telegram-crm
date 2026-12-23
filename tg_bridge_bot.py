import asyncio
import os
import re
from telethon import TelegramClient, events, Button
from telethon.sessions import StringSession

from database import (
    init_db,
    ensure_bot_schema,
    get_db,
    get_active_client_tg_accounts,
)

API_ID = 38977487
API_HASH = "a6afb062a4c36f6d7b2cb87d27385672"
BOT_TOKEN = os.getenv("GHOSTCORE_BOT_TOKEN", "ВСТАВЬ_СЮДА_BOT_TOKEN")
MINI_APP_URL = os.getenv(
    "GHOSTCORE_MINI_APP_URL",
    "https://estimate-over-below-barely.trycloudflare.com",
).strip()

init_db()
ensure_bot_schema()

bot = TelegramClient("ghostcore_bridge_bot", API_ID, API_HASH)
user_states = {}


def fetch_active_accounts():
    try:
        rows = get_active_client_tg_accounts("")
        if rows:
            return rows
    except Exception:
        pass

    db = get_db()
    try:
        rows = db.execute(
            """
            SELECT id, phone, status, session_string
            FROM client_tg_accounts
            WHERE LOWER(COALESCE(status, '')) LIKE '%актив%'
               OR LOWER(COALESCE(status, '')) = 'active'
            ORDER BY id DESC
            """
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        db.close()


def parse_peer_target(raw: str):
    target = (raw or "").strip()
    if target.startswith("https://t.me/") or target.startswith("http://t.me/"):
        slug = target.split("t.me/", 1)[1].split("?", 1)[0].strip("/")
        if slug.startswith("+") or slug.startswith("joinchat/"):
            return None
        return slug
    if re.fullmatch(r"-?\d+", target):
        return int(target)
    return target


def main_menu_buttons():
    rows = []
    if MINI_APP_URL.startswith("https://"):
        rows.append([Button.url("🚀 Открыть GHOSTCORE", MINI_APP_URL)])
    rows.append([Button.inline("💬 Написать с аккаунта сайта", b"cmd_send_from_acc")])
    rows.append([Button.inline("📱 Аккаунты сайта", b"cmd_accounts")])
    return rows


@bot.on(events.NewMessage(pattern=r"^/start(?:\s+(.+))?$"))
async def on_start(event):
    await event.respond(
        "👋 **GHOSTCORE** готов.\n"
        "Открывай мини-приложение по кнопке ниже или через меню бота.",
        buttons=main_menu_buttons(),
    )


@bot.on(events.CallbackQuery)
async def on_callback(event):
    tg_id = event.sender_id
    data = event.data

    if data == b"cmd_accounts":
        accs = fetch_active_accounts()
        if not accs:
            await event.respond(
                "Активных аккаунтов в базе пока нет. Открой мини-приложение и добавь их там.",
                buttons=main_menu_buttons(),
            )
            await event.answer()
            return
        lines = ["📱 **Активные аккаунты:**\n"]
        for idx, a in enumerate(accs, start=1):
            lines.append(f"{idx}. `{a['phone']}` — {a['status']}")
        await event.respond("\n".join(lines), buttons=main_menu_buttons())
        await event.answer()
        return

    if data == b"cmd_send_from_acc":
        accs = fetch_active_accounts()
        if not accs:
            await event.respond(
                "❌ Нет активных аккаунтов. Сначала авторизуй аккаунт в мини-приложении.",
                buttons=main_menu_buttons(),
            )
            await event.answer()
            return

        btns = [
            [Button.inline(f"📤 {a['phone']}", f"pick_acc:{a['id']}".encode())]
            for a in accs
        ]
        await event.respond("Выбери аккаунт для отправки:", buttons=btns)
        await event.answer()
        return

    if data.startswith(b"pick_acc:"):
        acc_id = int(data.decode().split(":", 1)[1])
        accs = fetch_active_accounts()
        chosen = next((a for a in accs if int(a["id"]) == acc_id), None)
        if not chosen:
            await event.respond("❌ Аккаунт не найден или неактивен.", buttons=main_menu_buttons())
            await event.answer()
            return

        user_states[tg_id] = {
            "step": "awaiting_peer",
            "acc": chosen,
        }
        await event.respond(
            f"Аккаунт `{chosen['phone']}`.\n"
            f"Отправь `@username`, ID или ссылку `https://t.me/...` получателя:"
        )
        await event.answer()
        return


@bot.on(events.NewMessage)
async def on_text_message(event):
    if event.text and event.text.startswith("/"):
        return

    tg_id = event.sender_id
    text = (event.raw_text or "").strip()
    if not text:
        return

    state = user_states.get(tg_id)

    if state and state.get("step") == "awaiting_peer":
        peer = parse_peer_target(text)
        if not peer:
            await event.respond("❌ Некорректный получатель. Укажи `@username`, ID или `t.me/username`.")
            return
        state["peer"] = peer
        state["step"] = "awaiting_msg_body"
        user_states[tg_id] = state
        await event.respond(f"Получатель: `{peer}`. Введи текст сообщения:")
        return

    if state and state.get("step") == "awaiting_msg_body":
        acc = state.get("acc")
        peer = state.get("peer")
        user_states.pop(tg_id, None)

        if not acc or not acc.get("session_string"):
            await event.respond("❌ Сессия аккаунта недоступна.", buttons=main_menu_buttons())
            return

        client = TelegramClient(StringSession(acc["session_string"]), API_ID, API_HASH)
        try:
            await client.connect()
            if not await client.is_user_authorized():
                await event.respond(
                    f"❌ Аккаунт `{acc['phone']}` не авторизован.",
                    buttons=main_menu_buttons(),
                )
                return
            await client.send_message(peer, text)
            await event.respond(
                f"✅ Отправлено от `{acc['phone']}` для `{peer}`.",
                buttons=main_menu_buttons(),
            )
        except Exception as e:
            await event.respond(f"❌ Ошибка отправки: {e}", buttons=main_menu_buttons())
        finally:
            try:
                await client.disconnect()
            except Exception:
                pass
        return

    await event.respond("Выбери действие:", buttons=main_menu_buttons())


async def run_bot():
    if BOT_TOKEN == "ВСТАВЬ_СЮДА_BOT_TOKEN" or not BOT_TOKEN.strip():
        raise RuntimeError("Укажите токен бота в GHOSTCORE_BOT_TOKEN или в переменной BOT_TOKEN.")
    await bot.start(bot_token=BOT_TOKEN.strip())
    print("🤖 GHOSTCORE Telegram Bridge Bot запущен")
    await bot.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(run_bot())
