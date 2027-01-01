from django.contrib import admin
from endpoints.models import Endpoint, SecureCredential, RequestBuilderHistory


class SecureCredentialInline(admin.TabularInline):
    model = SecureCredential
    extra = 0
    fields = ('credential_type', 'header_name', 'masked_preview', 'is_active')
    readonly_fields = ('masked_preview',)


@admin.register(Endpoint)
class EndpointAdmin(admin.ModelAdmin):
    list_display = ('name', 'method', 'url', 'project', 'expected_status_code', 'timeout_seconds')
    list_filter = ('method', 'project')
    search_fields = ('name', 'url', 'project__name')
    inlines = [SecureCredentialInline]


@admin.register(SecureCredential)
class SecureCredentialAdmin(admin.ModelAdmin):
    list_display = ('endpoint', 'credential_type', 'header_name', 'masked_preview', 'is_active', 'created_at')
    readonly_fields = ('masked_preview', 'encrypted_value')


@admin.register(RequestBuilderHistory)
class RequestBuilderHistoryAdmin(admin.ModelAdmin):
    list_display = ('method', 'url', 'status_code', 'elapsed_ms', 'user', 'created_at')
    list_filter = ('method', 'status_code', 'created_at')
    search_fields = ('url', 'user__username')
    readonly_fields = ('created_at',)
