"""
Views for Health Check Monitoring Schedules and Logs.
"""

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.utils import timezone
from endpoints.models import Endpoint
from monitoring.models import MonitorSchedule, MonitorCheckLog
from monitoring.forms import MonitorScheduleForm
from core.models import Notification
from services.http_client import execute_http_request
from services.email_service import send_platform_email


@login_required
def monitor_list_view(request):
    """Lists monitoring schedules and recent health check logs."""
    user = request.user
    schedules = MonitorSchedule.objects.filter(endpoint__project__owner=user).select_related('endpoint', 'endpoint__project')
    recent_logs = (
        MonitorCheckLog.objects.filter(schedule__endpoint__project__owner=user)
        .select_related('schedule', 'schedule__endpoint')
        .order_by('-checked_at')[:30]
    )

    return render(request, 'monitoring/list.html', {
        'schedules': schedules,
        'recent_logs': recent_logs,
    })


@login_required
def monitor_create_view(request):
    """Creates a new endpoint monitor schedule."""
    user = request.user
    initial = {}
    endpoint_id = request.GET.get('endpoint')
    if endpoint_id:
        try:
            initial['endpoint'] = Endpoint.objects.get(id=int(endpoint_id), project__owner=user)
        except (Endpoint.DoesNotExist, TypeError, ValueError):
            pass

    if request.method == 'POST':
        form = MonitorScheduleForm(request.POST, user=user)
        if form.is_valid():
            monitor = form.save()
            messages.success(request, f"Monitoring enabled for endpoint '{monitor.endpoint.name}'.")
            return redirect('monitor_list')
    else:
        form = MonitorScheduleForm(initial=initial, user=user)

    return render(request, 'monitoring/form.html', {'form': form, 'title': 'Configure Endpoint Monitor'})


@login_required
def monitor_update_view(request, pk):
    """Updates an existing monitor schedule."""
    schedule = get_object_or_404(MonitorSchedule, pk=pk, endpoint__project__owner=request.user)
    if request.method == 'POST':
        form = MonitorScheduleForm(request.POST, instance=schedule, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, f"Updated monitoring for '{schedule.endpoint.name}'.")
            return redirect('monitor_list')
    else:
        form = MonitorScheduleForm(instance=schedule, user=request.user)

    return render(request, 'monitoring/form.html', {'form': form, 'schedule': schedule, 'title': f'Edit Monitor: {schedule.endpoint.name}'})


@login_required
@require_POST
def monitor_toggle_view(request, pk):
    """Toggles active/paused state of a monitor."""
    schedule = get_object_or_404(MonitorSchedule, pk=pk, endpoint__project__owner=request.user)
    schedule.is_active = not schedule.is_active
    schedule.save()
    status_str = "resumed" if schedule.is_active else "paused"
    messages.info(request, f"Monitoring for '{schedule.endpoint.name}' {status_str}.")
    return redirect('monitor_list')


@login_required
@require_POST
def monitor_trigger_now_view(request, pk):
    """Executes an immediate manual health check for the monitor."""
    schedule = get_object_or_404(MonitorSchedule, pk=pk, endpoint__project__owner=request.user)
    endpoint = schedule.endpoint
    now = timezone.now()

    # Execute health check
    resp = execute_http_request(
        url=endpoint.url,
        method=endpoint.method,
        headers=endpoint.get_headers(),
        params=endpoint.query_params_json,
        body=endpoint.body,
        timeout=endpoint.timeout_seconds,
    )

    is_healthy = (resp.status_code == endpoint.expected_status_code) and (not resp.error)
    msg = "Status matched expected code." if is_healthy else (resp.error or f"Expected status {endpoint.expected_status_code}, got {resp.status_code}")

    MonitorCheckLog.objects.create(
        schedule=schedule,
        status_code=resp.status_code,
        elapsed_ms=resp.elapsed_ms,
        is_healthy=is_healthy,
        message=msg,
    )

    schedule.last_checked_at = now
    schedule.save()

    if is_healthy:
        messages.success(request, f"Health check healthy! HTTP {resp.status_code} in {resp.elapsed_ms:.1f}ms")
    else:
        messages.warning(request, f"Health check failed: {msg}")
        Notification.objects.create(
            user=endpoint.project.owner,
            title=f"Health Check Failed: {endpoint.name}",
            message=f"Endpoint [{endpoint.method}] {endpoint.url} failed check: {msg}",
            level='ERROR',
            link='/monitoring/',
        )
        if schedule.notify_email_on_failure and schedule.notification_email:
            send_platform_email(
                to_email=schedule.notification_email,
                subject=f"Health Check Alert: Failure on {endpoint.name}",
                template_name="monitor_alert",
                context={
                    'endpoint': endpoint,
                    'status_code': resp.status_code,
                    'latency_ms': resp.elapsed_ms,
                    'reason': msg,
                    'timestamp': now.strftime('%Y-%m-%d %H:%M:%S UTC'),
                    'dashboard_url': '/monitoring/',
                }
            )

    return redirect('monitor_list')


@login_required
def monitor_delete_view(request, pk):
    """Deletes a monitor schedule."""
    schedule = get_object_or_404(MonitorSchedule, pk=pk, endpoint__project__owner=request.user)
    if request.method == 'POST':
        name = schedule.endpoint.name
        schedule.delete()
        messages.success(request, f"Monitor schedule for '{name}' deleted.")
        return redirect('monitor_list')
    return render(request, 'monitoring/confirm_delete.html', {'schedule': schedule})
