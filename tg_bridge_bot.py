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
from security import decrypt_secret

API_ID = int(os.getenv("GHOSTCORE_TG_API_ID", "38977487"))
API_HASH = os.getenv("GHOSTCORE_TG_API_HASH", "a6afb062a4c36f6d7b2cb87d27385672")
BOT_TOKEN = os.getenv("GHOSTCORE_BOT_TOKEN", "ВСТАВЬ_СЮДА_BOT_TOKEN")
MINI_APP_URL = os.getenv(
    "GHOSTCORE_MINI_APP_URL",
    "https://estimate-over-below-barely.trycloudflare.com/cabinet",
).strip()

init_db()
ensure_bot_schema()

bot = TelegramClient("ghostcore_bridge_bot", API_ID, API_HASH)
user_states = {}


def _unlock_session(raw: str) -> str:
    val = (raw or "").strip()
    if not val:
        return ""
    try:
        dec = decrypt_secret(val)
        return (dec or val).strip()
    except Exception:
        return val


def resolve_client_key_by_tg_id(tg_user_id: int) -> str | None:
    db = get_db()
    try:
        row = db.execute(
            """
            SELECT key_code
            FROM access_keys
            WHERE tg_user_id = ?
              AND LOWER(COALESCE(status, '')) != 'banned'
            ORDER BY id DESC
            LIMIT 1
            """,
            (int(tg_user_id),),
        ).fetchone()
        if not row:
            return None
        key = (row["key_code"] or "").strip().upper()
        return key or None
    except Exception:
        return None
    finally:
        db.close()


def fetch_active_accounts(tg_user_id: int):
    client_key = resolve_client_key_by_tg_id(tg_user_id)
    if not client_key:
        return []

    try:
        rows = get_active_client_tg_accounts(client_key)
        if rows:
            return [dict(r) for r in rows]
    except Exception:
        pass

    db = get_db()
    try:
        rows = db.execute(
            """
            SELECT id, phone, status, session_string
            FROM client_tg_accounts
            WHERE UPPER(COALESCE(client_key, '')) = ?
              AND (
                LOWER(COALESCE(status, '')) LIKE '%актив%'
                OR LOWER(COALESCE(status, '')) = 'active'
              )
            ORDER BY id DESC
            """,
            (client_key,),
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
    user_states.pop(event.sender_id, None)
    await event.respond(
        "👋 **GHOSTCORE** готов.\n"
        "Открывай мини-приложение по кнопке ниже или через меню бота.",
        buttons=main_menu_buttons(),
    )


@bot.on(events.CallbackQuery)
async def on_callback(event):
    tg_id = event.sender_id
    data = event.data or b""

    if data == b"cmd_accounts":
        accs = fetch_active_accounts(tg_id)
        if not accs:
            await event.respond(
                "К твоему Telegram не привязан ключ с активными аккаунтами. Открой мини-приложение или привяжи ключ.",
                buttons=main_menu_buttons(),
            )
            await event.answer()
            return
        lines = ["📱 **Активные аккаунты:**\n"]
        for idx, a in enumerate(accs, start=1):
            lines.append(f"{idx}. `{a.get('phone', '—')}` — {a.get('status', 'active')}")
        await event.respond("\n".join(lines), buttons=main_menu_buttons())
        await event.answer()
        return

    if data == b"cmd_send_from_acc":
        accs = fetch_active_accounts(tg_id)
        if not accs:
            await event.respond(
                "❌ Нет активных аккаунтов для твоего ключа. Сначала авторизуй аккаунт в мини-приложении.",
                buttons=main_menu_buttons(),
            )
            await event.answer()
            return

        btns = [
            [Button.inline(f"📤 {a.get('phone', a['id'])}", f"pick_acc:{a['id']}".encode())]
            for a in accs
        ]
        btns.append([Button.inline("⬅️ Назад", b"cmd_back")])
        await event.respond("Выбери аккаунт для отправки:", buttons=btns)
        await event.answer()
        return

    if data == b"cmd_back":
        user_states.pop(tg_id, None)
        await event.respond("Главное меню:", buttons=main_menu_buttons())
        await event.answer()
        return

    if data.startswith(b"pick_acc:"):
        try:
            acc_id = int(data.decode().split(":", 1)[1])
        except Exception:
            await event.answer("Некорректный ID", alert=True)
            return

        accs = fetch_active_accounts(tg_id)
        chosen = next((a for a in accs if int(a["id"]) == acc_id), None)
        if not chosen:
            await event.respond("❌ Аккаунт не найден, неактивен или принадлежит другому ключу.", buttons=main_menu_buttons())
            await event.answer()
            return

        user_states[tg_id] = {
            "step": "awaiting_peer",
            "acc": chosen,
        }
        await event.respond(
            f"Аккаунт `{chosen.get('phone', acc_id)}`.\n"
            f"Отправь `@username`, ID или ссылку `https://t.me/...` получателя:"
        )
        await event.answer()
        return

    await event.answer()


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
        acc = state.get("acc") or {}
        peer = state.get("peer")
        user_states.pop(tg_id, None)

        allowed_accs = fetch_active_accounts(tg_id)
        if not any(int(a["id"]) == int(acc.get("id", -1)) for a in allowed_accs):
            await event.respond("❌ Доступ к выбранному аккаунту потерян.", buttons=main_menu_buttons())
            return

        session_str = _unlock_session(acc.get("session_string") or "")
        if not session_str:
            await event.respond("❌ Сессия аккаунта недоступна.", buttons=main_menu_buttons())
            return

        client = TelegramClient(StringSession(session_str), API_ID, API_HASH)
        try:
            await client.connect()
            if not await client.is_user_authorized():
                await event.respond(
                    f"❌ Аккаунт `{acc.get('phone', acc.get('id'))}` не авторизован.",
                    buttons=main_menu_buttons(),
                )
                return
            await client.send_message(peer, text)
            await event.respond(
                f"✅ Отправлено от `{acc.get('phone', acc.get('id'))}` для `{peer}`.",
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
