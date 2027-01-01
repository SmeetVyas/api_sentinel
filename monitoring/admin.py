from django.contrib import admin
from monitoring.models import MonitorSchedule, MonitorCheckLog


class MonitorCheckLogInline(admin.TabularInline):
    model = MonitorCheckLog
    extra = 0
    readonly_fields = ('status_code', 'elapsed_ms', 'is_healthy', 'message', 'checked_at')
    can_delete = False


@admin.register(MonitorSchedule)
class MonitorScheduleAdmin(admin.ModelAdmin):
    list_display = ('endpoint', 'interval_minutes', 'is_active', 'last_checked_at', 'notify_email_on_failure')
    list_filter = ('is_active', 'interval_minutes')
    search_fields = ('endpoint__name', 'endpoint__url')
    inlines = [MonitorCheckLogInline]


@admin.register(MonitorCheckLog)
class MonitorCheckLogAdmin(admin.ModelAdmin):
    list_display = ('schedule', 'is_healthy', 'status_code', 'elapsed_ms', 'checked_at')
    list_filter = ('is_healthy', 'checked_at')
