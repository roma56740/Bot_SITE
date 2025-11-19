from django.contrib import admin
from django.urls import path
from accounts.views import auth_view, logout_view
from dashboard.views import dashboard_view, create_bot_view, builder_view
from dashboard.views_bot_runtime import start_bot, stop_bot
from dashboard import views_analytics

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', auth_view, name='auth'),
    path('logout/', logout_view, name='logout'),
    path('dashboard/', dashboard_view, name='dashboard'),
    path('dashboard/create/', create_bot_view, name='create_bot'),
    path('dashboard/builder/<int:bot_id>/', builder_view, name='builder_view'),
    path('dashboard/start_bot/<int:bot_id>/', start_bot, name='start_bot'),
    path('dashboard/stop_bot/<int:bot_id>/', stop_bot, name='stop_bot'),
]

from dashboard.views import builder_view, save_flow_view

urlpatterns += [
    path('dashboard/builder/<int:bot_id>/', builder_view, name='builder_view'),
    path('dashboard/builder/<int:bot_id>/save/', save_flow_view, name='save_flow'),
]

from dashboard.views_analytics import analytics_view, users_list, chat_view

urlpatterns += [
    # другие пути ...
    path("dashboard/analytics/", analytics_view, name="analytics"),
    path("dashboard/users/<int:bot_id>/", users_list, name="users_list"),
    path("dashboard/chat/<int:chat_id>/", chat_view, name="chat_view"),
    path("dashboard/recover_users/<int:bot_id>/", views_analytics.recover_users, name="recover_users"),
]