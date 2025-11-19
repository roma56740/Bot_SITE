import os
import asyncio
import threading
from pathlib import Path
from typing import Set

from django.conf import settings
from django.utils import timezone

from telethon import TelegramClient
from telethon.errors import ChatAdminRequiredError, ChannelPrivateError
from telethon.tl.functions.users import GetFullUserRequest
from telethon.tl.functions.channels import GetParticipantsRequest
from telethon.tl.types import ChannelParticipantsSearch, User, Channel, Chat

from dashboard.models import BotUser, TelegramBot


# --- Папка для аватаров ---
MEDIA_AVATARS = Path(settings.MEDIA_ROOT) / "avatars"
MEDIA_AVATARS.mkdir(parents=True, exist_ok=True)

# --- Данные MTProto из .env ---
API_ID = getattr(settings, "TELEGRAM_API_ID", 0)
API_HASH = getattr(settings, "TELEGRAM_API_HASH", "")


# ---------------------------------------------------------
# Создание/обновление BotUser
# ---------------------------------------------------------
async def _upsert_user(bot_obj: TelegramBot, client: TelegramClient, u: User):
    chat_id = u.id
    username = u.username
    first_name = u.first_name or ""
    last_name = u.last_name or ""
    is_premium = bool(getattr(u, "premium", False))

    # biography
    bio = None
    try:
        fu = await client(GetFullUserRequest(u.id))
        bio = getattr(fu, "about", None)
    except:
        pass

    user, created = BotUser.objects.get_or_create(
        bot=bot_obj,
        chat_id=chat_id,
        defaults={
            "username": username,
            "first_name": first_name,
            "last_name": last_name,
            "is_premium": is_premium,
            "description": bio,
            "date_added": timezone.now(),
        },
    )

    # мягкое обновление
    if username and user.username != username:
        user.username = username
    if first_name and user.first_name != first_name:
        user.first_name = first_name
    if last_name and user.last_name != last_name:
        user.last_name = last_name
    if bio and user.description != bio:
        user.description = bio
    if is_premium and not user.is_premium:
        user.is_premium = True

    # Аватар
    avatar_path = MEDIA_AVATARS / f"{chat_id}.jpg"
    if not user.profile_photo and not avatar_path.exists():
        try:
            file_path = await client.download_profile_photo(u, file=avatar_path)
            if file_path:
                user.profile_photo = settings.MEDIA_URL + "avatars/" + avatar_path.name
        except:
            pass
    elif not user.profile_photo and avatar_path.exists():
        user.profile_photo = settings.MEDIA_URL + "avatars/" + avatar_path.name

    # дата активности
    if not user.last_active:
        user.last_active = timezone.now()

    user.save()
    return created


# ---------------------------------------------------------
# Основная асинхронная функция восстановления
# ---------------------------------------------------------
async def recover_users_async(bot_obj: TelegramBot) -> dict:
    """
    Восстановление пользователей через аккаунт, авторизованный заранее
    в auth_telethon.py (файлы сессий сохраняются в telethon_sessions/)
    """

    session_path = settings.BASE_DIR / "telethon_sessions" / "user"
    session_path.parent.mkdir(exist_ok=True, parents=True)

    # создаём клиент пользователя (НЕ бота!)
    async with TelegramClient(str(session_path), API_ID, API_HASH) as client:
        await client.connect()

        if not await client.is_user_authorized():
            raise Exception("❌ Аккаунт Telegram НЕ авторизован! Сначала запусти auth_telethon.py")

        seen_users: Set[int] = set()
        added = 0
        updated = 0
        chats_scanned = 0

        # перебор всех диалогов аккаунта
        async for dialog in client.iter_dialogs():
            entity = dialog.entity
            chats_scanned += 1

            # ——— ЛИЧНЫЙ ЧАТ ———
            if isinstance(entity, User) and not entity.bot:
                if entity.id not in seen_users:
                    created = await _upsert_user(bot_obj, client, entity)
                    seen_users.add(entity.id)
                    if created:
                        added += 1
                    else:
                        updated += 1
                continue

            # ——— ГРУППА / СУПЕРГРУППА / КАНАЛ ———
            if isinstance(entity, (Chat, Channel)):
                try:
                    offset = 0
                    limit = 200

                    while True:
                        participants = await client(GetParticipantsRequest(
                            channel=entity,
                            filter=ChannelParticipantsSearch(""),
                            offset=offset,
                            limit=limit,
                            hash=0
                        ))

                        if not participants.users:
                            break

                        for u in participants.users:
                            if isinstance(u, User) and not u.bot:
                                if u.id not in seen_users:
                                    created = await _upsert_user(bot_obj, client, u)
                                    seen_users.add(u.id)
                                    if created:
                                        added += 1
                                    else:
                                        updated += 1

                        if len(participants.users) < limit:
                            break

                        offset += len(participants.users)

                except ChatAdminRequiredError:
                    # нет прав в группе — пропускаем
                    continue
                except ChannelPrivateError:
                    # приватный канал — пропускаем
                    continue
                except Exception:
                    continue

        return {
            "added": added,
            "updated": updated,
            "seen": len(seen_users),
            "chats_scanned": chats_scanned,
        }


# ---------------------------------------------------------
# Запуск в отдельном потоке (ВАЖНО!)
# ---------------------------------------------------------
def recover_users_sync(bot_obj):
    result_container = {}

    def runner():
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            result = loop.run_until_complete(recover_users_async(bot_obj))
            result_container["result"] = result
        except Exception as e:
            # сохраняем ошибку, чтобы вернуть наверх
            result_container["error"] = str(e)
        finally:
            try:
                loop.close()
            except:
                pass

    t = threading.Thread(target=runner)
    t.start()
    t.join()

    # Если была ошибка — возвращаем её
    if "error" in result_container:
        return {"ok": False, "error": result_container["error"]}

    return result_container["result"]

