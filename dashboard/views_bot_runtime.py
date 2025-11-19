import threading
from datetime import timedelta
from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import Updater, CommandHandler, MessageHandler, Filters, CallbackContext
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.utils import timezone

from dashboard.models import (
    TelegramBot,
    BotFlow,
    BotUser,
    BotChat,
    BotMessage,
    BotAnalytics,
)

_running_bots = {}


# ======================================================
# 📊 Сохранение сообщений + аналитика + инфо о пользователе
# ======================================================
def save_user_message(update, bot_obj, sender, text):
    """Создаёт/обновляет пользователя, чат, сообщение и аналитику."""
    chat_info = update.message.chat
    from_user = update.message.from_user

    # 1️⃣ Создаём или находим пользователя
    user, created = BotUser.objects.get_or_create(
        bot=bot_obj,
        chat_id=chat_info.id,
        defaults={
            "username": from_user.username,
            "first_name": from_user.first_name,
            "last_name": from_user.last_name,
        },
    )

    # 2️⃣ Обновляем данные пользователя
    user.username = from_user.username or user.username
    user.first_name = from_user.first_name or user.first_name
    user.last_name = from_user.last_name or user.last_name
    user.language_code = getattr(from_user, "language_code", None)
    user.is_premium = getattr(from_user, "is_premium", False)

    # Пол — по username или имени (если доступен). Можно дообучить на внешних данных.
    if user.first_name:
        if user.first_name.endswith("а") or user.first_name.endswith("я"):
            user.gender = "female"
        else:
            user.gender = "male"

    # Гео и описание (если были когда-либо добавлены)
    user.description = user.description or None
    user.geo_location = user.geo_location or None

    # 3️⃣ Проверяем активность (если писал за 3 дня — активен)
    user.last_message = text
    user.last_active = timezone.now()
    user.is_recent = True
    user.status = "active"
    user.save()

    # 4️⃣ Чат
    chat, _ = BotChat.objects.get_or_create(bot=bot_obj, user=user)
    chat.last_message_at = timezone.now()
    chat.save()

    # 5️⃣ Сообщение
    BotMessage.objects.create(bot=bot_obj, chat=chat, sender=sender, text=text)

    # 6️⃣ Обновляем аналитику
    analytics, _ = BotAnalytics.objects.get_or_create(bot=bot_obj)
    analytics.total_users = BotUser.objects.filter(bot=bot_obj).count()
    analytics.total_messages = BotMessage.objects.filter(bot=bot_obj).count()
    analytics.active_chats = BotChat.objects.filter(bot=bot_obj).count()
    analytics.save()

    # 7️⃣ Проверяем неактивных пользователей (старше 3 дней)
    three_days_ago = timezone.now() - timedelta(days=3)
    BotUser.objects.filter(bot=bot_obj, last_active__lt=three_days_ago).update(
        is_recent=False, status="inactive"
    )


# ======================================================
# 🧠 Генерация логики по JSON-схеме
# ======================================================
def build_bot_logic(flow_data, bot_obj):
    blocks_list = flow_data.get("blocks") or flow_data.get("nodes") or []
    blocks = {b["id"]: b for b in blocks_list}
    start_id = flow_data.get("start_node") or "start_block"
    main_menu = flow_data.get("main_menu", [])

    def get_reply(block_id):
        block = blocks.get(block_id)
        if not block:
            print(f"⚠️ Блок '{block_id}' не найден в JSON")
            return "Блок не найден.", None

        text = block.get("text", "")
        buttons = []

        # Кнопки текущего блока
        for btn in block.get("buttons", []):
            if btn.get("text"):
                buttons.append([btn["text"]])

        # Кнопки главного меню
        for menu in main_menu:
            if menu.get("text"):
                buttons.append([menu["text"]])

        reply_markup = ReplyKeyboardMarkup(buttons, resize_keyboard=True) if buttons else None
        return text, reply_markup

    # === Команда /start ===
    def handle_start(update: Update, context: CallbackContext):
        user_text = "/start"
        save_user_message(update, bot_obj, "user", user_text)
        text, markup = get_reply(start_id)
        update.message.reply_text(text, reply_markup=markup)
        save_user_message(update, bot_obj, "bot", text)

    # === Текстовые сообщения ===
    def handle_message(update: Update, context: CallbackContext):
        msg = update.message.text.strip()
        save_user_message(update, bot_obj, "user", msg)

        # Проверяем кнопки блоков
        for block in blocks.values():
            for btn in block.get("buttons", []):
                if btn.get("text") == msg:
                    next_block = btn.get("target")
                    text, markup = get_reply(next_block)
                    update.message.reply_text(text, reply_markup=markup)
                    save_user_message(update, bot_obj, "bot", text)
                    return

        # Проверяем главное меню
        for menu in main_menu:
            if menu.get("text") == msg:
                next_block = menu.get("target")
                text, markup = get_reply(next_block)
                update.message.reply_text(text, reply_markup=markup)
                save_user_message(update, bot_obj, "bot", text)
                return

        # Если не найдено совпадение
        update.message.reply_text("Команда не найдена.")
        save_user_message(update, bot_obj, "bot", "Команда не найдена.")

    return handle_start, handle_message


# ======================================================
# 🚀 Запуск и остановка бота
# ======================================================
def run_bot(bot_obj, flow_data):
    start_handler, msg_handler = build_bot_logic(flow_data, bot_obj)
    updater = Updater(bot_obj.token, use_context=True)
    dp = updater.dispatcher

    dp.add_handler(CommandHandler("start", start_handler))
    dp.add_handler(MessageHandler(Filters.text & ~Filters.command, msg_handler))

    _running_bots[bot_obj.username] = updater
    bot_obj.status = "ACTIVE"
    bot_obj.save(update_fields=["status"])

    print(f"🤖 @{bot_obj.username} запущен и слушает сообщения...")
    updater.start_polling()


@login_required
def start_bot(request, bot_id):
    try:
        bot = TelegramBot.objects.get(id=bot_id, owner=request.user)
        flow = BotFlow.objects.filter(bot=bot).first()
        if not flow:
            return JsonResponse({"ok": False, "msg": "У бота нет схемы!"})

        if bot.username in _running_bots:
            return JsonResponse({"ok": False, "msg": "Бот уже запущен!"})

        thread = threading.Thread(target=run_bot, args=(bot, flow.data), daemon=True)
        thread.start()
        return JsonResponse({"ok": True, "msg": f"Бот @{bot.username} запущен!"})

    except Exception as e:
        return JsonResponse({"ok": False, "msg": f"Ошибка: {e}"})


@login_required
def stop_bot(request, bot_id):
    try:
        bot = TelegramBot.objects.get(id=bot_id, owner=request.user)
        updater = _running_bots.get(bot.username)
        if updater:
            updater.stop()
            del _running_bots[bot.username]
            bot.status = "STOPPED"
            bot.save(update_fields=["status"])
            return JsonResponse({"ok": True, "msg": "Бот остановлен."})
        else:
            return JsonResponse({"ok": False, "msg": "Бот не запущен."})
    except Exception as e:
        return JsonResponse({"ok": False, "msg": str(e)})
