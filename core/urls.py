from django.urls import path
from . import views

urlpatterns = [
    path('api/execute-query/', views.execute_ai_query, name = "execute_ai_query"),
]