"""
URL routes for Monitoring schedules and checks.
"""

from django.urls import path
from monitoring import views

urlpatterns = [
    path('', views.monitor_list_view, name='monitor_list'),
    path('new/', views.monitor_create_view, name='monitor_create'),
    path('<int:pk>/edit/', views.monitor_update_view, name='monitor_update'),
    path('<int:pk>/toggle/', views.monitor_toggle_view, name='monitor_toggle'),
    path('<int:pk>/trigger/', views.monitor_trigger_now_view, name='monitor_trigger_now'),
    path('<int:pk>/delete/', views.monitor_delete_view, name='monitor_delete'),
]
