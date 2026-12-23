import asyncio
from typing import List
from telethon import TelegramClient
from telethon.errors import FloodWaitError
from telethon.tl.types import PeerChannel


def _parse_target(raw: str):
    cleaned = (raw or "").strip()
    if not cleaned:
        return None
    if cleaned.lstrip("-").isdigit():
        return int(cleaned)
    return cleaned


async def _resolve_entity(client: TelegramClient, target_clean: str):
    peer = _parse_target(target_clean)
    if peer is None:
        raise ValueError("Пустая цель для парсинга")

    try:
        return await client.get_entity(peer)
    except Exception:
        if isinstance(peer, int):
            raw_str = str(peer)
            if raw_str.startswith("-100") and len(raw_str) > 4:
                channel_id = int(raw_str[4:])
                return await client.get_entity(PeerChannel(channel_id))
            if peer < 0:
                return await client.get_entity(PeerChannel(abs(peer)))
        raise


async def run_parser(
    clients: List[TelegramClient],
    targets: List[str],
    parser_mode: str = "active",
    limit: int = 500,
):
    """
    Полный боевой модуль парсера GHOSTCORE:
    - Поддерживает @username, ссылки t.me/... и числовые ID вида -100...
    - Режим "all": собирает участников открытого чата до указанного лимита.
    - Режим "active": сканирует заданное количество сообщений (limit) и собирает авторов.
    - Корректно обрабатывает скрытые списки участников и пустые выборки.
    """
    results = {
        "success": 0,
        "failed": 0,
        "total_parsed": 0,
        "users": [],
        "details": [],
    }

    if not clients or not targets:
        return {"error": "Нет активных аккаунтов или не указаны чаты для парсинга!"}

    client = clients[0]
    collected_users = set()
    safe_limit = max(1, int(limit or 500))

    for target in targets:
        target_clean = (target or "").strip()
        if not target_clean:
            continue

        try:
            entity = await _resolve_entity(client, target_clean)

            if parser_mode == "active":
                checked = 0
                matched = 0
                async for message in client.iter_messages(entity, limit=safe_limit):
                    checked += 1
                    sender = message.sender
                    if sender and not getattr(sender, "bot", False) and not getattr(sender, "deleted", False):
                        username = getattr(sender, "username", None)
                        identifier = f"@{username}" if username else str(sender.id)
                        collected_users.add(identifier)
                        matched += 1

                if checked == 0:
                    results["failed"] += 1
                    results["details"].append({
                        "chat": target_clean,
                        "error": "В чате нет доступных сообщений для сбора активных",
                    })
                else:
                    results["success"] += 1
                    results["details"].append({
                        "chat": target_clean,
                        "status": "active_parsed",
                        "messages_checked": checked,
                        "users_found": matched,
                    })
            else:
                try:
                    count = 0
                    async for user in client.iter_participants(entity):
                        if not user or getattr(user, "bot", False) or getattr(user, "deleted", False):
                            continue
                        username = getattr(user, "username", None)
                        identifier = f"@{username}" if username else str(user.id)
                        collected_users.add(identifier)
                        count += 1

                        if count >= safe_limit:
                            break

                    results["success"] += 1
                    results["details"].append({
                        "chat": target_clean,
                        "status": "all_parsed",
                        "count": count,
                    })
                except Exception:
                    results["failed"] += 1
                    results["details"].append({
                        "chat": target_clean,
                        "error": "Список участников скрыт. Переключитесь на режим «Активные (по смс)».",
                    })

        except FloodWaitError as e:
            results["failed"] += 1
            results["details"].append({"chat": target_clean, "error": f"FloodWait {e.seconds}s"})
            await asyncio.sleep(e.seconds)
            break

        except Exception as e:
            results["failed"] += 1
            results["details"].append({"chat": target_clean, "error": str(e) or type(e).__name__})

    results["users"] = sorted(collected_users)
    results["total_parsed"] = len(results["users"])

    return results
