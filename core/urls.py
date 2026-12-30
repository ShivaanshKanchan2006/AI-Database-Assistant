from django.urls import path
from django.contrib.auth import views as auth_views
from django.views.generic import RedirectView
from . import views

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="chat", permanent=False)),
    path("login/", auth_views.LoginView.as_view(template_name="core/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("dashboard/", views.query_dashboard, name="query_dashboard"),
    path("chat/", views.chat_page, name="chat"),
    path("database/", views.database_page, name="database_viewer"),
    path("settings/", views.settings_page, name="settings"),
    path("api/execute-query/", views.execute_ai_query, name="execute_ai_query"),
    path("api/query-history/", views.get_query_history, name="query_history"),
    path("api/chats/", views.conversations, name="chats"),
    path("api/chats/<int:chat_id>/", views.conversation_detail, name="chat_detail"),
    path("api/chats/send/", views.send_message, name="send_message"),
    path("api/chats/<int:chat_id>/messages/", views.send_message, name="chat_messages"),
    path("api/messages/<int:message_id>/regenerate/", views.regenerate, name="regenerate"),
    path("api/messages/<int:message_id>/feedback/", views.feedback, name="feedback"),
    path("api/database/tables/", views.tables, name="database_tables"),
    path("api/database/tables/<str:table>/schema/", views.schema, name="database_schema"),
    path("api/database/tables/<str:table>/rows/", views.table_rows, name="database_rows"),
    path("api/database/tables/<str:table>/export/", views.export_table, name="database_export"),
    path("api/health/", views.health, name="health"),
    path("api/profile/", views.profile, name="profile"),
    path("api/settings/", views.profile, name="settings_api"),
]
