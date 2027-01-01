from django.contrib import admin
from core.models import Project, UserProfile, LoginHistory, Notification, AuditLog


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ('name', 'owner', 'created_at', 'updated_at')
    search_fields = ('name', 'owner__username')
    list_filter = ('created_at',)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'email_verified', 'phone', 'is_locked', 'failed_login_attempts', 'created_at')
    search_fields = ('user__username', 'user__email', 'phone')
    list_filter = ('email_verified', 'is_locked', 'dark_mode')


@admin.register(LoginHistory)
class LoginHistoryAdmin(admin.ModelAdmin):
    list_display = ('timestamp', 'username_attempted', 'user', 'is_successful', 'ip_address', 'failure_reason')
    list_filter = ('is_successful', 'timestamp')
    search_fields = ('username_attempted', 'ip_address', 'failure_reason')
    readonly_fields = ('timestamp',)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'level', 'is_read', 'created_at')
    list_filter = ('level', 'is_read', 'created_at')
    search_fields = ('title', 'message', 'user__username')


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ('timestamp', 'user', 'action', 'details', 'ip_address')
    search_fields = ('action', 'user__username', 'details')
    list_filter = ('action', 'timestamp')
    readonly_fields = ('timestamp',)
