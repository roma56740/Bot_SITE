from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from datetime import timedelta
from django.db.models import Count, Q

from dashboard.models import (
    TelegramBot,
    BotUser,
    BotMessage,
    BotAnalytics,
    BotChat,
)


# 📊 Главная страница аналитики
@login_required
def analytics_view(request):
    bots = TelegramBot.objects.filter(owner=request.user)
    data = []

    for bot in bots:
        users_qs = BotUser.objects.filter(bot=bot)
        messages_qs = BotMessage.objects.filter(bot=bot)
        chats_qs = BotChat.objects.filter(bot=bot)

        active_users = users_qs.filter(is_recent=True).count()
        inactive_users = users_qs.filter(is_recent=False).count()

        analytics = BotAnalytics.objects.filter(bot=bot).first()

        data.append({
            "bot": bot,
            "analytics": analytics,
            "users_total": users_qs.count(),
            "messages_total": messages_qs.count(),
            "active_users": active_users,
            "inactive_users": inactive_users,
            "premium_users": users_qs.filter(is_premium=True).count(),
            "male_users": users_qs.filter(gender="male").count(),
            "female_users": users_qs.filter(gender="female").count(),
        })

    # 🏆 Топ активных пользователей (по количеству сообщений)
    top_messages = (
        BotMessage.objects
        .filter(bot__in=bots)
        .values("bot", "chat__user")
        .annotate(msg_count=Count("id"))
        .order_by("-msg_count")[:10]
    )

    top_data = []
    for t in top_messages:
        try:
            user_obj = BotUser.objects.get(id=t["chat__user"])
            bot_obj = TelegramBot.objects.get(id=t["bot"])
            top_data.append({
                "user": user_obj,
                "bot": bot_obj,
                "msg_count": t["msg_count"],
            })
        except Exception:
            continue

    return render(request, "dashboard/analytics.html", {
        "data": data,
        "top_users": top_data,
    })


# 👥 Список пользователей конкретного бота
from datetime import timedelta
from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from telegram import Bot
from dashboard.models import TelegramBot, BotUser


from datetime import timedelta
from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from telegram import Bot
from dashboard.models import TelegramBot, BotUser


@login_required
def users_list(request, bot_id):
    bot = get_object_or_404(TelegramBot, id=bot_id, owner=request.user)
    tg_bot = Bot(token=bot.token)

    now = timezone.now()
    three_days_ago = now - timedelta(days=3)

    users = BotUser.objects.filter(bot=bot)

    for user in users:
        try:
            tg_user = tg_bot.get_chat(user.chat_id)

            # обновляем профильные данные
            user.username = tg_user.username or user.username
            user.first_name = tg_user.first_name or user.first_name
            user.language_code = getattr(tg_user, "language_code", user.language_code)
            if getattr(tg_user, "is_premium", None) is True:
                user.is_premium = True
            user.description = getattr(tg_user, "bio", user.description)

            # обновляем статус активности
            user.is_recent = user.last_active >= three_days_ago
            user.status = "active" if user.is_recent else "inactive"

            # 🖼 Фото профиля
            photos = tg_bot.get_user_profile_photos(user.chat_id, limit=1)
            if photos.total_count > 0:
                file_id = photos.photos[0][-1].file_id
                file = tg_bot.get_file(file_id)
                user.profile_photo = file.file_path

            user.save()
        except Exception as e:
            print(f"⚠️ Не удалось обновить {user.chat_id}: {e}")

    users = users.order_by("-last_active")

    return render(request, "dashboard/users.html", {
        "bot": bot,
        "users": users,
    })


# 💬 Просмотр конкретного чата
@login_required
def chat_view(request, chat_id):
    chat = get_object_or_404(BotChat, id=chat_id)
    messages = BotMessage.objects.filter(chat=chat).order_by("timestamp")

    # 🔹 Список всех чатов для боковой панели
    all_chats = (
        BotChat.objects
        .filter(bot=chat.bot)
        .select_related("user")
        .order_by("-last_message_at")
    )

    return render(request, "dashboard/chat.html", {
        "chat": chat,
        "messages": messages,
        "all_chats": all_chats,
    })


import threading
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404

from dashboard.models import TelegramBot
from dashboard.services.telethon_recovery import recover_users_sync

@login_required
@require_POST
def recover_users(request, bot_id):
    bot = get_object_or_404(TelegramBot, id=bot_id, owner=request.user)

    # Запускаем синхронно (можно и в потоке, но синхронно даст сразу результат)
    try:
        result = recover_users_sync(bot)
        return JsonResponse({
            "ok": True,
            "msg": f"Готово. Чатов просмотрено: {result['chats_scanned']}, добавлено: {result['added']}, обновлено: {result['updated']}, всего уникальных: {result['seen']}"
        })
    except Exception as e:
        return JsonResponse({"ok": False, "msg": f"Ошибка восстановления: {e}"})
