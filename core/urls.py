"""
URL routes for Core application: Authentication, User Profiles, Notifications,
Admin Dashboard, Projects, and Global Settings.
"""

from django.urls import path
from core import views

urlpatterns = [
    # Main Dashboard
    path('', views.dashboard_view, name='dashboard'),

    # Authentication & User Management
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('register/', views.register_view, name='register'),
    path('demo/login/', views.demo_login_view, name='demo_login'),
    path('demo/reset/', views.demo_reset_view, name='demo_reset'),
    path('verify-email/<str:token>/', views.verify_email_view, name='verify_email'),
    path('verify-email/resend/', views.resend_verification_email_view, name='resend_verification'),
    path('forgot-password/', views.forgot_password_view, name='forgot_password'),
    path('reset-password/<str:token>/', views.reset_password_view, name='reset_password'),
    path('password/change/', views.change_password_view, name='change_password'),
    path('profile/', views.profile_view, name='profile'),
    path('profile/edit/', views.edit_profile_view, name='edit_profile'),

    # Notification System
    path('notifications/', views.notifications_list_view, name='notifications_list'),
    path('notifications/<int:pk>/read/', views.notification_mark_read_view, name='notification_mark_read'),
    path('notifications/mark-all-read/', views.notification_mark_all_read_view, name='notification_mark_all_read'),

    # Professional Admin Dashboard
    path('platform-admin/', views.admin_dashboard_view, name='admin_dashboard'),
    path('platform-admin/users/<int:user_id>/toggle-active/', views.admin_user_toggle_active_view, name='admin_user_toggle_active'),
    path('platform-admin/users/<int:user_id>/delete/', views.admin_user_delete_view, name='admin_user_delete'),

    # Project Workspace
    path('projects/', views.project_list_view, name='project_list'),
    path('projects/new/', views.project_create_view, name='project_create'),
    path('projects/<int:pk>/', views.project_detail_view, name='project_detail'),
    path('projects/<int:pk>/edit/', views.project_update_view, name='project_update'),
    path('projects/<int:pk>/delete/', views.project_delete_view, name='project_delete'),
    path('projects/switch/', views.switch_project_view, name='switch_project'),

    # Global Security & Settings
    path('settings/', views.settings_view, name='settings'),
]
