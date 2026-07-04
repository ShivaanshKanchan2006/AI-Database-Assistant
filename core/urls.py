from django.urls import path
from . import views

urlpatterns = [
    # API endpoint for AI
    path('api/execute-query/', views.execute_ai_query, name = "execute_ai_query"),

    # Frontend UI
    path('dashboard/', views.query_dashboard, name = "query_dashboard"),

    # Query history API
    path("api/query-history/", views.get_query_history, name = "query_history")
]