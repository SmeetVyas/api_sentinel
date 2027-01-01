"""
Views for Platform Analytics, CSV & PDF QA Reports, and In-App API Documentation.
"""

import csv
from datetime import timedelta
from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, Http404
from django.utils import timezone
from django.db.models import Avg, Count
from core.models import Project
from endpoints.models import Endpoint
from testing_engine.models import TestRun, TestResult
from services.pdf_generator import generate_test_run_pdf


@login_required
def analytics_overview_view(request):
    """
    Dedicated Quality Assurance Analytics & Metrics view with project and time-window filtering.
    """
    user = request.user
    project_id = request.GET.get('project') or request.session.get('active_project_id')
    try:
        days_range = int(request.GET.get('days', 30))
    except (TypeError, ValueError):
        days_range = 30
    days_range = max(1, min(days_range, 365))

    since_date = timezone.now() - timedelta(days=days_range)

    runs_qs = TestRun.objects.filter(project__owner=user, started_at__gte=since_date)
    project_pk = None
    if project_id and project_id != 'all':
        try:
            project_pk = int(project_id)
        except (TypeError, ValueError):
            project_pk = None
    if project_pk is not None:
        runs_qs = runs_qs.filter(project_id=project_pk)

    total_runs = runs_qs.count()
    passed_runs = runs_qs.filter(status='PASSED').count()
    failed_runs = runs_qs.filter(status__in=['FAILED', 'ERROR']).count()
    pass_rate = round((passed_runs / total_runs * 100), 1) if total_runs > 0 else 0.0

    avg_latency_dict = runs_qs.filter(total_duration_ms__gt=0).aggregate(Avg('total_duration_ms'))
    avg_latency = round(avg_latency_dict['total_duration_ms__avg'] or 0.0, 1)

    # Slowest endpoints
    results_qs = TestResult.objects.filter(test_run__project__owner=user, created_at__gte=since_date)
    if project_pk is not None:
        results_qs = results_qs.filter(test_run__project_id=project_pk)

    slowest_endpoints = (
        results_qs.values('name', 'endpoint__method', 'endpoint__url')
        .annotate(avg_latency=Avg('elapsed_ms'), total_executions=Count('id'))
        .order_by('-avg_latency')[:8]
    )

    # Frequent failures
    frequent_failures = (
        results_qs.filter(passed=False)
        .values('name', 'error_message')
        .annotate(fail_count=Count('id'))
        .order_by('-fail_count')[:6]
    )

    # Timeline chart data (up to last 15 runs)
    timeline_runs = list(runs_qs.order_by('-started_at')[:15])
    timeline_runs.reverse()
    timeline_labels = [r.started_at.strftime('%m/%d %H:%M') for r in timeline_runs]
    timeline_durations = [round(r.total_duration_ms, 1) for r in timeline_runs]

    projects = Project.objects.filter(owner=user)

    return render(request, 'analytics/index.html', {
        'projects': projects,
        'selected_project_id': project_id,
        'days_range': days_range,
        'total_runs': total_runs,
        'passed_runs': passed_runs,
        'failed_runs': failed_runs,
        'pass_rate': pass_rate,
        'avg_latency': avg_latency,
        'slowest_endpoints': slowest_endpoints,
        'frequent_failures': frequent_failures,
        'timeline_labels': timeline_labels,
        'timeline_durations': timeline_durations,
    })


@login_required
def export_test_run_csv_view(request, pk):
    """
    Exports sanitized TestRun results to a CSV file.
    All secrets and sensitive parameters are excluded or redacted.
    """
    test_run = get_object_or_404(TestRun, pk=pk, project__owner=request.user)
    
    response = HttpResponse(content_type='text/csv')
    filename = f"apisentinel_run_{test_run.id}_{test_run.started_at.strftime('%Y%m%d_%H%M%S')}.csv"
    response['Content-Disposition'] = f'attachment; filename="{filename}"'

    writer = csv.writer(response)
    # Header metadata
    writer.writerow(["API Sentinel — Test Execution Report"])
    writer.writerow(["Project", test_run.project.name])
    writer.writerow(["Suite", test_run.suite.name if test_run.suite else "Ad-hoc Execution"])
    writer.writerow(["Status", test_run.status])
    writer.writerow(["Execution Time (UTC)", test_run.started_at.strftime('%Y-%m-%d %H:%M:%S')])
    writer.writerow(["Pass Rate", f"{test_run.pass_percentage}%"])
    writer.writerow(["Total Duration (ms)", test_run.total_duration_ms])
    writer.writerow([])

    # Table columns
    writer.writerow(["Test Name", "Outcome", "HTTP Status", "Latency (ms)", "Failure Reason"])

    for result in test_run.results.all():
        outcome = "PASS" if result.passed else "FAIL"
        writer.writerow([
            result.name,
            outcome,
            result.status_code or "N/A",
            result.elapsed_ms,
            result.error_message or "All assertions passed"
        ])

    return response


@login_required
def export_test_run_pdf_view(request, pk):
    """
    Generates and downloads a clean, publication-ready PDF report for a TestRun using ReportLab.
    """
    test_run = get_object_or_404(TestRun, pk=pk, project__owner=request.user)

    pdf_bytes = generate_test_run_pdf(test_run)
    filename = f"apisentinel_run_{test_run.id}.pdf"

    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


def api_docs_view(request):
    """
    In-app API documentation for API Sentinel's internal REST interfaces.
    Details endpoints, methods, parameters, and sample JSON payloads.
    """
    return render(request, 'docs/api_docs.html')
