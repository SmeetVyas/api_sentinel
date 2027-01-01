"""
Background Monitoring Worker and Execution Engine for API Sentinel.

Executes automated health checks for active endpoints, records response latency
and status codes, dispatches failure alert emails and in-app notifications,
and provides both background daemon execution and CLI management command support.
"""

import logging
import threading
import time
from datetime import timedelta
from django.utils import timezone
from monitoring.models import MonitorSchedule, MonitorCheckLog
from core.models import Notification
from services.http_client import execute_http_request
from services.email_service import send_platform_email

logger = logging.getLogger(__name__)

_monitor_thread = None
_stop_event = threading.Event()


def execute_single_monitor_check(schedule: MonitorSchedule) -> MonitorCheckLog:
    """
    Executes a health check for an individual MonitorSchedule, records the log,
    and alerts on failure.
    """
    endpoint = schedule.endpoint
    now = timezone.now()

    try:
        resp = execute_http_request(
            url=endpoint.url,
            method=endpoint.method,
            headers=endpoint.get_headers(),
            params=endpoint.query_params_json,
            body=endpoint.body,
            timeout=endpoint.timeout_seconds,
            allow_redirects=False,
        )

        is_healthy = (resp.status_code == endpoint.expected_status_code) and (not resp.error)
        if is_healthy:
            msg = f"HTTP {resp.status_code} OK (Expected {endpoint.expected_status_code})"
        else:
            msg = resp.error or f"Expected status {endpoint.expected_status_code}, received {resp.status_code}"

        log_entry = MonitorCheckLog.objects.create(
            schedule=schedule,
            status_code=resp.status_code,
            elapsed_ms=resp.elapsed_ms,
            is_healthy=is_healthy,
            message=msg,
        )

        schedule.last_checked_at = now
        schedule.save(update_fields=['last_checked_at'])

        # Failure Notification & Alerts
        if not is_healthy:
            owner = endpoint.project.owner
            
            # 1. In-App Notification
            Notification.objects.create(
                user=owner,
                title=f"Health Check Failed: {endpoint.name}",
                message=f"Endpoint [{endpoint.method}] {endpoint.url} failed check. Reason: {msg}",
                level='ERROR',
                link='/monitoring/',
            )

            # 2. Email Alert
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

        return log_entry

    except Exception as exc:
        logger.error(f"Error during monitor check for schedule #{schedule.id}: {exc}")
        log_entry = MonitorCheckLog.objects.create(
            schedule=schedule,
            status_code=None,
            elapsed_ms=0.0,
            is_healthy=False,
            message=f"System check exception: {str(exc)}",
        )
        schedule.last_checked_at = now
        schedule.save(update_fields=['last_checked_at'])
        return log_entry


def run_all_due_monitors() -> int:
    """
    Finds all active schedules due for execution and checks them.
    Returns the count of executed checks.
    """
    now = timezone.now()
    active_schedules = MonitorSchedule.objects.filter(is_active=True).select_related('endpoint', 'endpoint__project', 'endpoint__project__owner')
    due_count = 0

    for schedule in active_schedules:
        interval = timedelta(minutes=schedule.interval_minutes)
        if schedule.last_checked_at and (now - schedule.last_checked_at) < interval:
            continue

        execute_single_monitor_check(schedule)
        due_count += 1

    return due_count


def _background_worker_loop(sleep_interval_sec: int = 30):
    """Internal loop for background monitoring thread."""
    logger.info("API Sentinel background monitoring worker thread started.")
    while not _stop_event.is_set():
        try:
            run_all_due_monitors()
        except Exception as e:
            logger.error(f"Error in background monitor cycle: {e}")
        time.sleep(sleep_interval_sec)
    logger.info("API Sentinel background monitoring worker thread stopped.")


def start_background_monitoring_thread(sleep_interval_sec: int = 30):
    """Spawns background thread if not already running."""
    global _monitor_thread
    if _monitor_thread and _monitor_thread.is_alive():
        return
    _stop_event.clear()
    _monitor_thread = threading.Thread(
        target=_background_worker_loop,
        args=(sleep_interval_sec,),
        daemon=True,
        name="APISentinel-MonitorWorker"
    )
    _monitor_thread.start()


def stop_background_monitoring_thread():
    """Signals background monitor thread to stop."""
    _stop_event.set()
