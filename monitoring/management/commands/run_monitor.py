"""
Management command: run_monitor

Checks all active endpoint monitoring schedules whose interval has elapsed.
Records latency and health logs, and optionally dispatches failure email alerts.
"""

import time
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from monitoring.models import MonitorSchedule
from services.monitor_worker import execute_single_monitor_check


class Command(BaseCommand):
    help = "Executes due health checks for all active endpoint monitors."

    def add_arguments(self, parser):
        parser.add_argument(
            '--loop',
            action='store_true',
            help='Run continuously in a background loop instead of exiting after one check cycle.'
        )
        parser.add_argument(
            '--sleep',
            type=int,
            default=30,
            help='Seconds to sleep between cycles when --loop is enabled (default: 30).'
        )

    def handle(self, *args, **options):
        loop_mode = options['loop']
        sleep_sec = options['sleep']

        self.stdout.write(self.style.SUCCESS("Starting API Sentinel Scheduled Monitor Engine..."))
        
        while True:
            self.run_checks()
            if not loop_mode:
                break
            time.sleep(sleep_sec)

    def run_checks(self):
        now = timezone.now()
        active_schedules = MonitorSchedule.objects.filter(is_active=True).select_related('endpoint')
        due_count = 0

        for schedule in active_schedules:
            endpoint = schedule.endpoint
            interval = timedelta(minutes=schedule.interval_minutes)

            # Check if execution is due
            if schedule.last_checked_at and (now - schedule.last_checked_at) < interval:
                continue

            due_count += 1
            self.stdout.write(f"Checking [{endpoint.method}] {endpoint.name} ({endpoint.url})...")
            log = execute_single_monitor_check(schedule)

            if log.is_healthy:
                self.stdout.write(self.style.SUCCESS(f"  -> OK: HTTP {log.status_code} in {log.elapsed_ms:.1f}ms"))
            else:
                self.stdout.write(self.style.WARNING(f"  -> FAIL: {log.message}"))

        if due_count == 0:
            self.stdout.write("No monitoring schedules due for execution at this time.")
