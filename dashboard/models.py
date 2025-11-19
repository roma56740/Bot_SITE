from django.db import models
from django.contrib.auth.models import User


class TelegramBot(models.Model):
    STATUS_CHOICES = [
        ('DRAFT', 'Черновик'),
        ('ACTIVE', 'Активен'),
        ('STOPPED', 'Остановлен'),
    ]

    owner = models.ForeignKey(User, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    username = models.CharField(max_length=100)
    token = models.CharField(max_length=200, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='DRAFT')

    def __str__(self):
        return f"{self.username} ({self.owner.username})"


class BotFlow(models.Model):
    bot = models.OneToOneField(TelegramBot, on_delete=models.CASCADE)
    data = models.JSONField(default=dict)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Flow for {self.bot.username}"


# 👤 Пользователь Telegram, который взаимодействует с ботом
class BotUser(models.Model):
    bot = models.ForeignKey(TelegramBot, on_delete=models.CASCADE)
    chat_id = models.BigIntegerField()
    username = models.CharField(max_length=100, blank=True, null=True)
    first_name = models.CharField(max_length=100, blank=True, null=True)
    last_message = models.TextField(blank=True, null=True)
    last_active = models.DateTimeField(auto_now=True)

    # 🆕 Новые поля
    created_at = models.DateTimeField(auto_now_add=True)  # <— дата добавления
    is_recent = models.BooleanField(default=False)
    status = models.CharField(max_length=20, default="inactive")

    gender = models.CharField(max_length=10, blank=True, null=True)
    is_premium = models.BooleanField(default=False)
    language_code = models.CharField(max_length=10, blank=True, null=True)
    geo_location = models.CharField(max_length=100, blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    profile_photo = models.URLField(blank=True, null=True)

    def __str__(self):
        return f"{self.username or self.chat_id} ({self.bot.username})"




# 💬 Чат между ботом и пользователем
class BotChat(models.Model):
    bot = models.ForeignKey(TelegramBot, on_delete=models.CASCADE)
    user = models.ForeignKey(BotUser, on_delete=models.CASCADE)
    started_at = models.DateTimeField(auto_now_add=True)
    last_message_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Chat with {self.user.username or self.user.chat_id} ({self.bot.username})"


# 💭 Сообщения
class BotMessage(models.Model):
    bot = models.ForeignKey(TelegramBot, on_delete=models.CASCADE)
    chat = models.ForeignKey(BotChat, on_delete=models.CASCADE, related_name="messages")
    sender = models.CharField(max_length=10, choices=[('user', 'User'), ('bot', 'Bot')])
    text = models.TextField()
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"[{self.timestamp:%H:%M}] {self.sender}: {self.text[:40]}"


# 📊 Общая аналитика по боту
class BotAnalytics(models.Model):
    bot = models.OneToOneField(TelegramBot, on_delete=models.CASCADE, related_name="analytics")
    total_users = models.PositiveIntegerField(default=0)
    total_messages = models.PositiveIntegerField(default=0)
    active_chats = models.PositiveIntegerField(default=0)
    last_updated = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Analytics for {self.bot.username}"
