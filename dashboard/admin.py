from django.contrib import admin
from .models import TelegramBot, BotFlow, BotAnalytics, BotUser

@admin.register(TelegramBot)
class TelegramBotAdmin(admin.ModelAdmin):
    list_display = ('name', 'username', 'owner', 'created_at')


admin.site.register(BotFlow)
admin.site.register(BotUser)