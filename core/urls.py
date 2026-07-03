from django.urls import path
from . import views

urlpatterns = [
    # API endpoint for AI
    path('api/execute-query/', views.execute_ai_query, name = "execute_ai_query"),

    # Frontend UI
    path('dashboard/', views.query_dashboard, name = "query_dashboard")
]