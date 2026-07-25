from django.urls import path
from django.contrib.auth import views as auth_views
from django.views.generic import RedirectView
from . import views

urlpatterns = [
    # Redirect root URL to /login
    path("", RedirectView.as_view(url = "/login/", permanent = False)),

    # Authentication
    path('login/', auth_views.LoginView.as_view(template_name = 'core/login.html'), name = 'login'),
    path('logout/', auth_views.LogoutView.as_view(), name = 'logout'),

    # API endpoint for AI
    path('api/execute-query/', views.execute_ai_query, name = 'execute_ai_query'),

    # Frontend UI
    path('dashboard/', views.query_dashboard, name = 'query_dashboard'),

    # Query history API
    path('api/query-history/', views.get_query_history, name = 'query_history')
]