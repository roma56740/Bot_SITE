import requests
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from .models import TelegramBot


@login_required(login_url='/')
def dashboard_view(request):
    user = request.user
    bots = TelegramBot.objects.filter(owner=user)

    bots_with_stats = []
    for bot in bots:
        users_count = bot.botuser_set.count()
        msgs_count = bot.botmessage_set.count()
        bots_with_stats.append({
            "bot": bot,
            "users": users_count,
            "messages": msgs_count,
            "status": bot.status,
        })

    # возвращаем и старый список, и новый
    return render(request, 'dashboard/dashboard.html', {
        'user': user,
        'bots': bots,
        'bots_with_stats': bots_with_stats
    })


from django.http import HttpResponseNotFound

@login_required(login_url='/')
def builder_view(request, bot_id):
    user = request.user
    try:
        bot = TelegramBot.objects.get(id=bot_id, owner=user)
    except TelegramBot.DoesNotExist:
        return HttpResponseNotFound("Такого бота не существует или он вам не принадлежит.")

    return render(request, 'dashboard/builder.html', {'bot': bot})



import requests
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import TelegramBot

@login_required(login_url='/')
def create_bot_view(request):
    if request.method == 'POST':
        token = request.POST.get('token', '').strip()

        # Проверяем токен
        if not token:
            messages.error(request, "Введите токен бота.")
            return redirect('/dashboard/create/')

        # Проверка существования токена у этого пользователя
        if TelegramBot.objects.filter(owner=request.user, token=token).exists():
            messages.error(request, "Такой бот уже добавлен.")
            return redirect('/dashboard/create/')

        try:
            resp = requests.get(f'https://api.telegram.org/bot{token}/getMe', timeout=5)
            data = resp.json()
        except Exception:
            messages.error(request, "Ошибка соединения с Telegram API.")
            return redirect('/dashboard/create/')

        if not data.get('ok'):
            messages.error(request, "Неверный токен. Проверьте токен, выданный BotFather.")
            return redirect('/dashboard/create/')

        # Достаём данные бота
        bot_info = data['result']
        bot = TelegramBot.objects.create(
            owner=request.user,
            name=bot_info.get('first_name', 'Без имени'),
            username=bot_info.get('username', ''),
            token=token,
            status='DRAFT'
        )
        messages.success(request, f"Бот {bot.username} успешно создан!")
        return redirect(f'/dashboard/builder/{bot.id}/')

    return render(request, 'dashboard/create_bot.html')


from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponseNotFound
from .models import TelegramBot, BotFlow
import json

@login_required(login_url='/')
def builder_view(request, bot_id):
    user = request.user
    try:
        bot = TelegramBot.objects.get(id=bot_id, owner=user)
    except TelegramBot.DoesNotExist:
        return HttpResponseNotFound("Такого бота нет или он не принадлежит вам.")

    flow, _ = BotFlow.objects.get_or_create(bot=bot)

    return render(request, 'dashboard/builder.html', {
        'bot': bot,
        'flow': json.dumps(flow.data or {})
    })


@login_required(login_url='/')
def save_flow_view(request, bot_id):
    if request.method == 'POST':
        user = request.user
        try:
            bot = TelegramBot.objects.get(id=bot_id, owner=user)
        except TelegramBot.DoesNotExist:
            return JsonResponse({'ok': False, 'error': 'Бот не найден.'})

        data = json.loads(request.body.decode('utf-8'))
        flow, _ = BotFlow.objects.get_or_create(bot=bot)
        flow.data = data
        flow.save()
        return JsonResponse({'ok': True})
    return JsonResponse({'ok': False, 'error': 'Неверный метод'})
