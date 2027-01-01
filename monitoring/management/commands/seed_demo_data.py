"""
Management command: seed_demo_data

Seeds a complete realistic demonstration environment for API Sentinel,
including demo user, projects, endpoints, test suites, test cases, assertions,
baseline and regression test runs, and monitor logs.
"""

from datetime import timedelta
from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone
from core.models import Project
from endpoints.models import Endpoint, SecureCredential
from testing_engine.models import TestSuite, TestCase, Assertion, TestRun, TestResult
from monitoring.models import MonitorSchedule, MonitorCheckLog
from services.assertion_engine import (
    ASSERTION_STATUS_EQUALS,
    ASSERTION_MAX_LATENCY_MS,
    ASSERTION_CONTENT_TYPE_CONTAINS,
    ASSERTION_JSON_PROP_EXISTS,
    ASSERTION_JSON_VALUE_EQUALS,
)


class Command(BaseCommand):
    help = "Seeds database with realistic demo projects, endpoints, test suites, and runs."

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("Seeding API Sentinel demonstration data..."))

        # 1. Create or get Demo User
        username = "demo_user"
        email = "demo@apisentinel.dev"
        password = "SentinelPass2026!"
        user, created = User.objects.get_or_create(username=username, defaults={'email': email})
        if created:
            user.set_password(password)
            user.save()
            self.stdout.write(self.style.SUCCESS(f"Created demo user: '{username}' (Password: '{password}')"))
        else:
            self.stdout.write(f"Demo user '{username}' already exists.")

        # 2. Create Demo Project
        project, _ = Project.objects.get_or_create(
            owner=user,
            name="E-Commerce & Public APIs",
            defaults={
                'description': "Demonstration microservices suite testing public REST gateways and JSON endpoints."
            }
        )

        # 3. Create Sample Endpoints
        ep1, _ = Endpoint.objects.get_or_create(
            project=project,
            name="Get User Profile",
            defaults={
                'url': "https://jsonplaceholder.typicode.com/users/1",
                'method': "GET",
                'headers_json': {"Accept": "application/json"},
                'expected_status_code': 200,
                'timeout_seconds': 5,
                'description': "Retrieves user record 1 from dummy REST API."
            }
        )

        ep2, _ = Endpoint.objects.get_or_create(
            project=project,
            name="Create Order Post",
            defaults={
                'url': "https://jsonplaceholder.typicode.com/posts",
                'method': "POST",
                'headers_json': {"Content-Type": "application/json", "Accept": "application/json"},
                'body': '{\n  "title": "Payment Order #4092",\n  "body": "Processed via API Sentinel",\n  "userId": 1\n}',
                'expected_status_code': 201,
                'timeout_seconds': 10,
                'description': "Submits new mock order transaction."
            }
        )

        ep3, _ = Endpoint.objects.get_or_create(
            project=project,
            name="Gateway Ping & Headers",
            defaults={
                'url': "https://httpbin.org/get",
                'method': "GET",
                'headers_json': {"User-Agent": "APISentinel-Demo/1.0"},
                'expected_status_code': 200,
                'timeout_seconds': 5,
                'description': "Verifies API gateway uptime and response headers."
            }
        )

        # Encrypted credential for Gateway Ping
        if not ep3.credentials.exists():
            cred = SecureCredential(
                endpoint=ep3,
                credential_type='API_KEY',
                header_name='X-API-Key',
            )
            cred.set_secret("demo_secret_key_849204859")
            cred.save()

        # 4. Create Test Suite
        suite, _ = TestSuite.objects.get_or_create(
            project=project,
            name="Core Platform Smoke Suite",
            defaults={'description': "Verifies critical user retrieval, order creation, and gateway latency."}
        )

        # 5. Create Test Cases & Assertions
        tc1, _ = TestCase.objects.get_or_create(
            suite=suite,
            endpoint=ep1,
            name="Verify User 1 Data Structure",
            defaults={'order': 1}
        )
        if not tc1.assertions.exists():
            Assertion.objects.create(test_case=tc1, assertion_type=ASSERTION_STATUS_EQUALS, expected_value="200")
            Assertion.objects.create(test_case=tc1, assertion_type=ASSERTION_CONTENT_TYPE_CONTAINS, expected_value="application/json")
            Assertion.objects.create(test_case=tc1, assertion_type=ASSERTION_JSON_PROP_EXISTS, target_property="email", expected_value="exists")
            Assertion.objects.create(test_case=tc1, assertion_type=ASSERTION_JSON_VALUE_EQUALS, target_property="id", expected_value="1")

        tc2, _ = TestCase.objects.get_or_create(
            suite=suite,
            endpoint=ep2,
            name="Verify Order Submission Status",
            defaults={'order': 2}
        )
        if not tc2.assertions.exists():
            Assertion.objects.create(test_case=tc2, assertion_type=ASSERTION_STATUS_EQUALS, expected_value="201")
            Assertion.objects.create(test_case=tc2, assertion_type=ASSERTION_MAX_LATENCY_MS, expected_value="2000")

        tc3, _ = TestCase.objects.get_or_create(
            suite=suite,
            endpoint=ep3,
            name="Verify Gateway Health Check",
            defaults={'order': 3}
        )
        if not tc3.assertions.exists():
            Assertion.objects.create(test_case=tc3, assertion_type=ASSERTION_STATUS_EQUALS, expected_value="200")
            Assertion.objects.create(test_case=tc3, assertion_type=ASSERTION_MAX_LATENCY_MS, expected_value="1500")

        # 6. Seed Historical Test Runs for Regression Comparison & Dashboard charts
        now = timezone.now()

        # Only seed historical runs once so repeated seeding does not duplicate demo history
        if not TestRun.objects.filter(suite=suite).exists():
            # Run 1: Baseline (2 days ago - all passed)
            run1 = TestRun.objects.create(
                project=project,
                suite=suite,
                triggered_by=user,
                status='PASSED',
                total_tests=3,
                passed_tests=3,
                failed_tests=0,
                total_duration_ms=420.5,
                environment_label='Staging',
                completed_at=now - timedelta(days=2) + timedelta(seconds=1),
            )
            TestRun.objects.filter(pk=run1.pk).update(started_at=now - timedelta(days=2))
            TestResult.objects.create(
                test_run=run1, test_case=tc1, endpoint=ep1, name=tc1.name, passed=True,
                status_code=200, elapsed_ms=110.2, response_body_preview='{"id": 1, "name": "Leanne Graham", "email": "Sincere@april.biz"}'
            )
            TestResult.objects.create(
                test_run=run1, test_case=tc2, endpoint=ep2, name=tc2.name, passed=True,
                status_code=201, elapsed_ms=175.8, response_body_preview='{"id": 101, "title": "Payment Order #4092"}'
            )
            TestResult.objects.create(
                test_run=run1, test_case=tc3, endpoint=ep3, name=tc3.name, passed=True,
                status_code=200, elapsed_ms=134.5, response_body_preview='{"headers": {"Host": "httpbin.org"}}'
            )

            # Run 2: Comparison (Yesterday - 1 performance spike, 1 regression)
            run2 = TestRun.objects.create(
                project=project,
                suite=suite,
                triggered_by=user,
                status='FAILED',
                total_tests=3,
                passed_tests=2,
                failed_tests=1,
                total_duration_ms=895.0,
                environment_label='Production/Staging',
                completed_at=now - timedelta(days=1) + timedelta(seconds=2),
            )
            TestRun.objects.filter(pk=run2.pk).update(started_at=now - timedelta(days=1))
            TestResult.objects.create(
                test_run=run2, test_case=tc1, endpoint=ep1, name=tc1.name, passed=True,
                status_code=200, elapsed_ms=115.0, response_body_preview='{"id": 1, "name": "Leanne Graham", "email": "Sincere@april.biz"}'
            )
            TestResult.objects.create(
                test_run=run2, test_case=tc2, endpoint=ep2, name=tc2.name, passed=False,
                status_code=500, elapsed_ms=510.0, error_message="Expected status 201, received 500",
                response_body_preview='{"error": "Internal Database Timeout"}'
            )
            TestResult.objects.create(
                test_run=run2, test_case=tc3, endpoint=ep3, name=tc3.name, passed=True,
                status_code=200, elapsed_ms=270.0, response_body_preview='{"headers": {"Host": "httpbin.org"}}'
            )

        # 7. Create Monitor Schedule
        monitor, _ = MonitorSchedule.objects.get_or_create(
            endpoint=ep1,
            defaults={
                'interval_minutes': 15,
                'is_active': True,
                'last_checked_at': now - timedelta(minutes=10),
                'notify_email_on_failure': True,
                'notification_email': "devops@example.com"
            }
        )
        if not monitor.logs.exists():
            MonitorCheckLog.objects.create(
                schedule=monitor, status_code=200, elapsed_ms=125.4, is_healthy=True, message="Status OK"
            )
            MonitorCheckLog.objects.create(
                schedule=monitor, status_code=200, elapsed_ms=132.1, is_healthy=True, message="Status OK"
            )

        self.stdout.write(self.style.SUCCESS("Demo data seeded successfully!"))
        self.stdout.write(self.style.SUCCESS("You can log in with: Username: 'demo_user' | Password: 'SentinelPass2026!'"))
