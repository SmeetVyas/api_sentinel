"""
Views for Core application: Authentication, User Profiles, Notifications,
Custom Admin Dashboard, Projects, and Developer Workspace.
"""

from datetime import timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate, update_session_auth_hash
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required, user_passes_test
from django.contrib import messages
from django.http import JsonResponse, HttpResponseForbidden
from django.views.decorators.http import require_POST
from django.db.models import Avg, Count, Q
from django.conf import settings
from django.utils import timezone
from django.core.management import call_command
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from core.models import Project, UserProfile, LoginHistory, Notification, AuditLog
from core.forms import (
    UserRegisterForm,
    CustomLoginForm,
    UserProfileForm,
    CustomPasswordChangeForm,
    ForgotPasswordForm,
    ResetPasswordForm,
    ProjectForm,
)
from endpoints.models import Endpoint, RequestBuilderHistory
from testing_engine.models import TestSuite, TestCase, TestRun, TestResult
from monitoring.models import MonitorSchedule, MonitorCheckLog
from services.email_service import send_platform_email


def get_client_ip(request) -> str:
    """Safely extracts client IP address from proxy headers or remote address."""
    xff = request.META.get('HTTP_X_FORWARDED_FOR')
    if xff:
        return xff.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', '')


# ==========================================
# AUTHENTICATION & USER MANAGEMENT
# ==========================================

def register_view(request):
    """Handles new user registration with verification token generation and welcome email."""
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = UserRegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            ip = get_client_ip(request)

            # Ensure profile exists and generate verification token
            profile, _ = UserProfile.objects.get_or_create(user=user)
            token = profile.generate_verification_token()

            # Create default starter project for the user
            default_proj = Project.objects.create(
                owner=user,
                name="Default API Workspace",
                description="Default workspace automatically provisioned for your API testing."
            )
            request.session['active_project_id'] = str(default_proj.id)

            # Create welcome in-app notification
            Notification.objects.create(
                user=user,
                title="Welcome to API Sentinel!",
                message="Your workspace is ready. You can start creating endpoints or building automated test suites right away.",
                level='SUCCESS',
                link='/projects/'
            )

            # Record audit log
            AuditLog.objects.create(
                user=user,
                action='USER_REGISTERED',
                details=f"Account created for {user.username} ({user.email})",
                ip_address=ip or None,
            )

            # Send verification / welcome email
            verification_url = request.build_absolute_uri(reverse('verify_email', args=[token]))
            send_platform_email(
                to_email=user.email,
                subject="Welcome to API Sentinel — Verify Your Account",
                template_name="welcome_email",
                context={
                    'user': user,
                    'verification_url': verification_url,
                }
            )

            # Automatically log in the user
            login(request, user)
            messages.success(request, f"Welcome to API Sentinel, {user.username}! A verification email has been sent to {user.email}.")
            return redirect('dashboard')
        else:
            messages.error(request, "Please correct the registration errors below.")
    else:
        form = UserRegisterForm()

    return render(request, 'auth/register.html', {'form': form})


def verify_email_view(request, token):
    """Verifies a user's email address using their one-time activation token."""
    profile = get_object_or_404(UserProfile, verification_token=token)
    if profile.is_verification_token_valid(token):
        profile.email_verified = True
        profile.verification_token = ""
        profile.verification_token_created_at = None
        profile.save()

        Notification.objects.create(
            user=profile.user,
            title="Email Verified",
            message="Your email address has been successfully verified.",
            level='SUCCESS'
        )

        messages.success(request, "Your email address has been successfully verified! Thank you.")
    else:
        messages.error(request, "This verification link has expired or is invalid. Please request a new one from your profile.")

    if request.user.is_authenticated:
        return redirect('profile')
    return redirect('login')


def resend_verification_email_view(request):
    """Allows authenticated user to request a fresh verification link."""
    if not request.user.is_authenticated:
        return redirect('login')

    profile = getattr(request.user, 'profile', None)
    if not profile:
        profile = UserProfile.objects.create(user=request.user)

    if profile.email_verified:
        messages.info(request, "Your email is already verified.")
        return redirect('profile')

    token = profile.generate_verification_token()
    verification_url = request.build_absolute_uri(reverse('verify_email', args=[token]))
    send_platform_email(
        to_email=request.user.email,
        subject="Confirm your API Sentinel email address",
        template_name="email_verification",
        context={
            'user': request.user,
            'verification_url': verification_url,
        }
    )
    messages.success(request, f"A fresh verification link was dispatched to {request.user.email}.")
    return redirect('profile')


def login_view(request):
    """User login view with security error feedback, login history tracking, and lockouts."""
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = CustomLoginForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data['username'].strip()
            password = form.cleaned_data['password']
            remember_me = form.cleaned_data['remember_me']
            ip = get_client_ip(request)
            user_agent = request.META.get('HTTP_USER_AGENT', '')[:500]

            # Check if user exists
            try:
                candidate_user = User.objects.get(username__iexact=username)
            except User.DoesNotExist:
                candidate_user = None

            if candidate_user and hasattr(candidate_user, 'profile') and candidate_user.profile.is_locked:
                LoginHistory.objects.create(
                    user=candidate_user,
                    username_attempted=username,
                    ip_address=ip or None,
                    user_agent=user_agent,
                    is_successful=False,
                    failure_reason="Account is locked due to excessive failed attempts",
                )
                messages.error(request, "Account is temporarily locked due to excessive failed attempts. Please use Forgot Password to reset.")
                return render(request, 'auth/login.html', {'form': form})

            user = authenticate(request, username=username, password=password)

            if user is not None:
                if not user.is_active:
                    messages.error(request, "This account is inactive. Please contact an administrator.")
                    return render(request, 'auth/login.html', {'form': form})

                # Reset failed login count on profile
                if hasattr(user, 'profile'):
                    user.profile.failed_login_attempts = 0
                    user.profile.is_locked = False
                    user.profile.save(update_fields=['failed_login_attempts', 'is_locked'])

                login(request, user)

                # Session management for remember_me
                if remember_me:
                    request.session.set_expiry(1209600)  # 2 weeks
                else:
                    request.session.set_expiry(0)  # Expires on browser close

                # Record successful login history
                LoginHistory.objects.create(
                    user=user,
                    username_attempted=username,
                    ip_address=ip or None,
                    user_agent=user_agent,
                    is_successful=True,
                    failure_reason="",
                )

                messages.success(request, f"Welcome back, {user.username}!")
                next_url = request.GET.get('next') or ''
                if not next_url or not url_has_allowed_host_and_scheme(
                    next_url,
                    allowed_hosts={request.get_host()},
                    require_https=request.is_secure(),
                ):
                    next_url = 'dashboard'
                return redirect(next_url)
            else:
                # Failed login
                if candidate_user:
                    profile = getattr(candidate_user, 'profile', None)
                    if not profile:
                        profile = UserProfile.objects.create(user=candidate_user)
                    profile.failed_login_attempts += 1
                    profile.last_failed_login = timezone.now()
                    if profile.failed_login_attempts >= 5:
                        profile.is_locked = True
                    profile.save()

                    LoginHistory.objects.create(
                        user=candidate_user,
                        username_attempted=username,
                        ip_address=ip or None,
                        user_agent=user_agent,
                        is_successful=False,
                        failure_reason=f"Invalid password (attempt #{profile.failed_login_attempts})",
                    )
                else:
                    LoginHistory.objects.create(
                        user=None,
                        username_attempted=username,
                        ip_address=ip or None,
                        user_agent=user_agent,
                        is_successful=False,
                        failure_reason="User does not exist",
                    )

                messages.error(request, "Invalid username or password.")
        else:
            messages.error(request, "Please enter both username and password.")
    else:
        form = CustomLoginForm()

    return render(request, 'auth/login.html', {'form': form})


def demo_login_view(request):
    """
    One-click public demonstration access.
    Logs user into the isolated demo account with realistic sample projects, endpoints, and test suites.
    """
    demo_username = "demo_user"

    try:
        user = User.objects.get(username=demo_username)
    except User.DoesNotExist:
        # Seed demo data automatically if demo_user does not exist
        call_command('seed_demo_data')
        user = User.objects.get(username=demo_username)

    # Ensure demo_user is not staff/superuser
    if user.is_staff or user.is_superuser:
        user.is_staff = False
        user.is_superuser = False
        user.save()

    # Log in as demo user
    login(request, user)
    request.session.set_expiry(86400) # 1 day session for demo

    # Record login
    ip = get_client_ip(request)
    LoginHistory.objects.create(
        user=user,
        username_attempted=demo_username,
        ip_address=ip or None,
        user_agent=request.META.get('HTTP_USER_AGENT', '')[:500],
        is_successful=True,
        failure_reason="Demo 1-Click Access",
    )

    messages.info(request, "You are now logged into the API Sentinel Public Demo workspace. Feel free to explore all features!")
    return redirect('dashboard')


@login_required
@require_POST
def demo_reset_view(request):
    """
    Resets demo data for the demo user only, restoring baseline sample endpoints and test suites.
    Real user data is strictly untouched.
    """
    if request.user.username != 'demo_user':
        messages.error(request, "The demo reset action is only available in demo mode.")
        return redirect('dashboard')

    # Delete existing demo user's test data
    user = request.user
    Project.objects.filter(owner=user).delete()
    RequestBuilderHistory.objects.filter(user=user).delete()
    Notification.objects.filter(user=user).delete()

    # Re-run seed command
    call_command('seed_demo_data')
    messages.success(request, "Demo workspace has been reset to pristine baseline demonstration data.")
    return redirect('dashboard')


def logout_view(request):
    """Logs out user and clears session."""
    logout(request)
    messages.info(request, "You have been safely signed out.")
    return redirect('login')


def forgot_password_view(request):
    """Allows user to request password reset instructions via email."""
    if request.method == 'POST':
        form = ForgotPasswordForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data['email'].strip().lower()
            users = User.objects.filter(email__iexact=email)
            if users.exists():
                user = users.first()
                profile = getattr(user, 'profile', None)
                if not profile:
                    profile = UserProfile.objects.create(user=user)
                token = profile.generate_password_reset_token()
                reset_url = request.build_absolute_uri(reverse('reset_password', args=[token]))

                send_platform_email(
                    to_email=user.email,
                    subject="Reset Your API Sentinel Password",
                    template_name="password_reset",
                    context={
                        'user': user,
                        'reset_url': reset_url,
                    }
                )
            # Display same message regardless to prevent user enumeration
            messages.success(request, "If an account matches that email address, password reset instructions have been sent.")
            return redirect('login')
    else:
        form = ForgotPasswordForm()

    return render(request, 'auth/forgot_password.html', {'form': form})


def reset_password_view(request, token):
    """Allows user to set a new password using a valid reset token."""
    profile = get_object_or_404(UserProfile, password_reset_token=token)
    if not profile.is_password_reset_token_valid(token):
        messages.error(request, "This password reset link has expired or is invalid. Please submit a new request.")
        return redirect('forgot_password')

    user = profile.user

    if request.method == 'POST':
        form = ResetPasswordForm(user, request.POST)
        if form.is_valid():
            new_password = form.cleaned_data['new_password']
            user.set_password(new_password)
            user.save()

            # Clear reset token and reset failed attempts
            profile.password_reset_token = ""
            profile.password_reset_token_created_at = None
            profile.failed_login_attempts = 0
            profile.is_locked = False
            profile.save()

            ip = get_client_ip(request)
            AuditLog.objects.create(
                user=user,
                action='PASSWORD_RESET_COMPLETED',
                details="Password was reset via one-time email token",
                ip_address=ip or None,
            )

            # Send confirmation email
            send_platform_email(
                to_email=user.email,
                subject="Security Alert: Your API Sentinel Password Was Changed",
                template_name="password_changed",
                context={
                    'user': user,
                    'timestamp': timezone.now().strftime('%Y-%m-%d %H:%M:%S UTC'),
                    'ip_address': ip or 'Unknown',
                }
            )

            messages.success(request, "Your password has been reset successfully. You can now sign in with your new password.")
            return redirect('login')
    else:
        form = ResetPasswordForm(user)

    return render(request, 'auth/reset_password.html', {'form': form, 'user': user})


@login_required
def change_password_view(request):
    """Allows authenticated user to change their account password."""
    user = request.user
    if user.username == 'demo_user':
        messages.warning(request, "Password change is disabled for the public demo account.")
        return redirect('profile')

    if request.method == 'POST':
        form = CustomPasswordChangeForm(user, request.POST)
        if form.is_valid():
            new_password = form.cleaned_data['new_password']
            user.set_password(new_password)
            user.save()
            update_session_auth_hash(request, user)

            ip = get_client_ip(request)
            AuditLog.objects.create(
                user=user,
                action='PASSWORD_CHANGED',
                details="User changed account password",
                ip_address=ip or None,
            )

            Notification.objects.create(
                user=user,
                title="Password Updated",
                message="Your account password was updated successfully.",
                level='INFO'
            )

            send_platform_email(
                to_email=user.email,
                subject="Security Alert: Your API Sentinel Password Was Changed",
                template_name="password_changed",
                context={
                    'user': user,
                    'timestamp': timezone.now().strftime('%Y-%m-%d %H:%M:%S UTC'),
                    'ip_address': ip or 'Unknown',
                }
            )

            messages.success(request, "Your password has been changed successfully.")
            return redirect('profile')
    else:
        form = CustomPasswordChangeForm(user)

    return render(request, 'auth/change_password.html', {'form': form})


@login_required
def profile_view(request):
    """User profile overview displaying account details, verification badge, and recent login history."""
    user = request.user
    profile = getattr(user, 'profile', None)
    if not profile:
        profile = UserProfile.objects.create(user=user)

    login_history = LoginHistory.objects.filter(user=user)[:15]
    last_successful_login = LoginHistory.objects.filter(user=user, is_successful=True).order_by('-timestamp')
    last_login_record = last_successful_login[1] if last_successful_login.count() > 1 else last_successful_login.first()

    return render(request, 'auth/profile.html', {
        'profile': profile,
        'login_history': login_history,
        'last_login_record': last_login_record,
    })


@login_required
def edit_profile_view(request):
    """Edit user email, phone, bio, and preferences."""
    user = request.user
    profile = getattr(user, 'profile', None)
    if not profile:
        profile = UserProfile.objects.create(user=user)

    if request.method == 'POST':
        form = UserProfileForm(request.POST, instance=profile, user=user)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated successfully.")
            return redirect('profile')
    else:
        form = UserProfileForm(instance=profile, user=user)

    return render(request, 'auth/edit_profile.html', {'form': form})


# ==========================================
# NOTIFICATION SYSTEM
# ==========================================

@login_required
def notifications_list_view(request):
    """Displays user notification center with read/unread filter."""
    filter_type = request.GET.get('filter', 'all')
    notifications = Notification.objects.filter(user=request.user)

    if filter_type == 'unread':
        notifications = notifications.filter(is_read=False)

    return render(request, 'notifications/list.html', {
        'notifications': notifications,
        'filter_type': filter_type,
    })


@login_required
@require_POST
def notification_mark_read_view(request, pk):
    """Marks a single notification as read."""
    notification = get_object_or_404(Notification, pk=pk, user=request.user)
    notification.is_read = True
    notification.save()

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.GET.get('ajax'):
        return JsonResponse({'success': True, 'id': pk})

    next_url = request.META.get('HTTP_REFERER') or ''
    if not next_url or not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        next_url = reverse('notifications_list')
    return redirect(next_url)


@login_required
@require_POST
def notification_mark_all_read_view(request):
    """Marks all unread notifications for the user as read."""
    Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.GET.get('ajax'):
        return JsonResponse({'success': True})

    messages.success(request, "All notifications marked as read.")
    next_url = request.META.get('HTTP_REFERER') or ''
    if not next_url or not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        next_url = reverse('notifications_list')
    return redirect(next_url)


# ==========================================
# PROFESSIONAL ADMIN DASHBOARD
# ==========================================

def is_admin_or_staff(user):
    return user.is_authenticated and (user.is_staff or user.is_superuser)


@user_passes_test(is_admin_or_staff, login_url='login')
def admin_dashboard_view(request):
    """
    Comprehensive platform admin dashboard:
    - User management, activation/deactivation, deletion
    - System health metrics, error logs, audit events
    - Real database statistics and analytics charts
    """
    # 1. User Statistics
    total_users = User.objects.count()
    active_users = User.objects.filter(is_active=True).count()
    inactive_users = User.objects.filter(is_active=False).count()

    # 2. Workload & Testing Statistics
    total_projects = Project.objects.count()
    total_endpoints = Endpoint.objects.count()
    total_suites = TestSuite.objects.count()
    total_test_runs = TestRun.objects.count()

    successful_runs = TestRun.objects.filter(status='PASSED').count()
    failed_runs = TestRun.objects.filter(status__in=['FAILED', 'ERROR']).count()
    overall_pass_rate = round((successful_runs / total_test_runs * 100), 1) if total_test_runs > 0 else 0.0

    # 3. Request Builder & Monitor Statistics
    total_builder_requests = RequestBuilderHistory.objects.count()
    total_monitors = MonitorSchedule.objects.count()
    active_monitors = MonitorSchedule.objects.filter(is_active=True).count()
    total_monitor_checks = MonitorCheckLog.objects.count()

    # 4. Filterable User Table
    user_query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', 'all')
    users_qs = User.objects.all().select_related('profile').order_by('-date_joined')

    if user_query:
        users_qs = users_qs.filter(
            Q(username__icontains=user_query) | Q(email__icontains=user_query)
        )

    if status_filter == 'active':
        users_qs = users_qs.filter(is_active=True)
    elif status_filter == 'inactive':
        users_qs = users_qs.filter(is_active=False)

    users_list = users_qs[:30]

    # 5. Recent System Activities and Logins
    recent_audits = AuditLog.objects.select_related('user').order_by('-timestamp')[:15]
    recent_logins = LoginHistory.objects.select_related('user').order_by('-timestamp')[:15]

    # 6. Database and Server Overview
    import sys
    import django
    db_engine = settings.DATABASES['default']['ENGINE'].split('.')[-1]

    # 7. Chart data: registrations by date (last 7 days)
    now = timezone.now()
    dates = [(now - timedelta(days=i)).date() for i in range(6, -1, -1)]
    reg_counts = [User.objects.filter(date_joined__date=d).count() for d in dates]
    date_labels = [d.strftime('%b %d') for d in dates]

    context = {
        'total_users': total_users,
        'active_users': active_users,
        'inactive_users': inactive_users,
        'total_projects': total_projects,
        'total_endpoints': total_endpoints,
        'total_suites': total_suites,
        'total_test_runs': total_test_runs,
        'successful_runs': successful_runs,
        'failed_runs': failed_runs,
        'overall_pass_rate': overall_pass_rate,
        'total_builder_requests': total_builder_requests,
        'total_monitors': total_monitors,
        'active_monitors': active_monitors,
        'total_monitor_checks': total_monitor_checks,
        'users_list': users_list,
        'user_query': user_query,
        'status_filter': status_filter,
        'recent_audits': recent_audits,
        'recent_logins': recent_logins,
        'python_version': sys.version.split()[0],
        'django_version': django.get_version(),
        'db_engine': db_engine,
        'date_labels': date_labels,
        'reg_counts': reg_counts,
    }
    return render(request, 'admin/custom_dashboard.html', context)


@user_passes_test(is_admin_or_staff, login_url='login')
@require_POST
def admin_user_toggle_active_view(request, user_id):
    """Allows platform admins to activate or deactivate a user account."""
    target_user = get_object_or_404(User, id=user_id)
    if target_user == request.user:
        messages.error(request, "You cannot deactivate your own account.")
        return redirect('admin_dashboard')

    target_user.is_active = not target_user.is_active
    target_user.save()

    status_str = "activated" if target_user.is_active else "deactivated"
    AuditLog.objects.create(
        user=request.user,
        action='ADMIN_USER_STATUS_CHANGE',
        details=f"Admin {request.user.username} {status_str} account {target_user.username}",
        ip_address=get_client_ip(request) or None,
    )
    messages.success(request, f"User {target_user.username} has been {status_str}.")
    return redirect('admin_dashboard')


@user_passes_test(is_admin_or_staff, login_url='login')
def admin_user_delete_view(request, user_id):
    """Allows platform admins to delete a user account with explicit confirmation."""
    target_user = get_object_or_404(User, id=user_id)
    if target_user == request.user:
        messages.error(request, "You cannot delete your own account.")
        return redirect('admin_dashboard')

    if target_user.is_superuser:
        messages.error(request, "Superusers cannot be deleted via the custom admin dashboard.")
        return redirect('admin_dashboard')

    if request.method == 'POST':
        uname = target_user.username
        target_user.delete()
        AuditLog.objects.create(
            user=request.user,
            action='ADMIN_USER_DELETED',
            details=f"Admin {request.user.username} deleted account {uname}",
            ip_address=get_client_ip(request) or None,
        )
        messages.success(request, f"User '{uname}' and all associated tenant data were permanently deleted.")
        return redirect('admin_dashboard')

    return render(request, 'admin/confirm_user_delete.html', {'target_user': target_user})


# ==========================================
# WORKSPACE DASHBOARD & PROJECTS
# ==========================================

@login_required
def dashboard_view(request):
    """
    Main developer QA dashboard displaying real database-backed metrics,
    latency trends, pass/fail distribution, and recent test runs.
    """
    user = request.user
    raw_project_id = request.GET.get('project') or request.session.get('active_project_id')
    try:
        project_id = int(raw_project_id) if raw_project_id not in (None, '') else None
    except (TypeError, ValueError):
        project_id = None

    # Base querysets isolated by user ownership
    projects = Project.objects.filter(owner=user)
    active_project = None
    if project_id is not None:
        try:
            active_project = projects.get(id=project_id)
        except Project.DoesNotExist:
            active_project = None

    if active_project:
        endpoints_qs = Endpoint.objects.filter(project=active_project)
        suites_qs = TestSuite.objects.filter(project=active_project)
        runs_qs = TestRun.objects.filter(project=active_project)
    else:
        endpoints_qs = Endpoint.objects.filter(project__owner=user)
        suites_qs = TestSuite.objects.filter(project__owner=user)
        runs_qs = TestRun.objects.filter(project__owner=user)

    total_endpoints = endpoints_qs.count()
    total_suites = suites_qs.count()
    total_runs = runs_qs.count()

    passed_runs_count = runs_qs.filter(status='PASSED').count()
    failed_runs_count = runs_qs.filter(status__in=['FAILED', 'ERROR']).count()
    pass_rate = round((passed_runs_count / total_runs * 100), 1) if total_runs > 0 else 0.0

    # Calculate average latency from completed runs
    avg_latency_dict = runs_qs.filter(total_duration_ms__gt=0).aggregate(Avg('total_duration_ms'))
    avg_latency = round(avg_latency_dict['total_duration_ms__avg'] or 0.0, 1)

    # Recent test runs
    recent_runs = runs_qs.select_related('project', 'suite').order_by('-started_at')[:8]

    # Slowest endpoints across test results
    slowest_endpoints = (
        TestResult.objects.filter(endpoint__project__owner=user)
        .values('endpoint__name', 'endpoint__method', 'endpoint__url')
        .annotate(avg_latency=Avg('elapsed_ms'), total_checks=Count('id'))
        .order_by('-avg_latency')[:5]
    )

    # Chart Data Preparation (Last 10 runs latency trend)
    trend_runs = list(runs_qs.order_by('-started_at')[:10])
    trend_runs.reverse()
    chart_labels = [r.started_at.strftime('%m/%d %H:%M') for r in trend_runs]
    chart_latencies = [round(r.total_duration_ms, 1) for r in trend_runs]

    context = {
        'active_project': active_project,
        'user_projects': projects,
        'total_endpoints': total_endpoints,
        'total_suites': total_suites,
        'total_runs': total_runs,
        'passed_runs_count': passed_runs_count,
        'failed_runs_count': failed_runs_count,
        'pass_rate': pass_rate,
        'avg_latency': avg_latency,
        'recent_runs': recent_runs,
        'slowest_endpoints': slowest_endpoints,
        'chart_labels': chart_labels,
        'chart_latencies': chart_latencies,
    }
    return render(request, 'dashboard/index.html', context)


@login_required
def project_list_view(request):
    """Lists all projects owned by the authenticated user."""
    projects = Project.objects.filter(owner=request.user).order_by('-created_at')
    return render(request, 'projects/list.html', {'projects': projects})


@login_required
def project_create_view(request):
    """Creates a new Project owned by the logged-in user."""
    if request.method == 'POST':
        form = ProjectForm(request.POST)
        if form.is_valid():
            project = form.save(commit=False)
            project.owner = request.user
            project.save()
            request.session['active_project_id'] = str(project.id)
            messages.success(request, f"Project '{project.name}' created successfully.")
            AuditLog.objects.create(
                user=request.user,
                action='PROJECT_CREATED',
                details=f"Created project: {project.name}",
                ip_address=get_client_ip(request) or None,
            )
            return redirect('project_detail', pk=project.pk)
    else:
        form = ProjectForm()

    return render(request, 'projects/form.html', {'form': form, 'title': 'Create New Project'})


@login_required
def project_detail_view(request, pk):
    """Detailed overview of a project: endpoints, suites, runs, and stats."""
    project = get_object_or_404(Project, pk=pk, owner=request.user)
    request.session['active_project_id'] = str(project.id)

    endpoints = project.endpoints.all()
    test_suites = project.test_suites.all()
    recent_runs = project.test_runs.order_by('-started_at')[:6]
    stats = project.get_stats()

    context = {
        'project': project,
        'endpoints': endpoints,
        'test_suites': test_suites,
        'recent_runs': recent_runs,
        'stats': stats,
    }
    return render(request, 'projects/detail.html', context)


@login_required
def project_update_view(request, pk):
    """Updates an existing project."""
    project = get_object_or_404(Project, pk=pk, owner=request.user)
    if request.method == 'POST':
        form = ProjectForm(request.POST, instance=project)
        if form.is_valid():
            form.save()
            messages.success(request, f"Project '{project.name}' updated.")
            return redirect('project_detail', pk=project.pk)
    else:
        form = ProjectForm(instance=project)

    return render(request, 'projects/form.html', {'form': form, 'project': project, 'title': f'Edit {project.name}'})


@login_required
def project_delete_view(request, pk):
    """Deletes a project with confirmation."""
    project = get_object_or_404(Project, pk=pk, owner=request.user)
    if request.method == 'POST':
        name = project.name
        project.delete()
        if request.session.get('active_project_id') == str(pk):
            request.session.pop('active_project_id', None)
        messages.success(request, f"Project '{name}' and all associated test data were permanently deleted.")
        AuditLog.objects.create(
            user=request.user,
            action='PROJECT_DELETED',
            details=f"Deleted project: {name}",
            ip_address=get_client_ip(request) or None,
        )
        return redirect('project_list')

    return render(request, 'projects/confirm_delete.html', {'project': project})


@login_required
def switch_project_view(request):
    """Sets the active project in session and redirects back."""
    project_id = request.POST.get('project_id') or request.GET.get('project_id')
    if project_id == 'all' or not project_id:
        request.session.pop('active_project_id', None)
    else:
        try:
            proj = Project.objects.get(id=int(project_id), owner=request.user)
            request.session['active_project_id'] = str(proj.id)
        except (Project.DoesNotExist, TypeError, ValueError):
            request.session.pop('active_project_id', None)

    next_url = request.META.get('HTTP_REFERER') or ''
    if not next_url or not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        next_url = 'dashboard'
    return redirect(next_url)


@login_required
def settings_view(request):
    """Displays platform security configuration, encryption status, and audit logs."""
    audit_logs = AuditLog.objects.filter(user=request.user)[:20]
    has_key = bool(getattr(settings, 'FIELD_ENCRYPTION_KEY', ''))
    ssrf_strict = getattr(settings, 'SSRF_STRICT_MODE', True)
    timeout = getattr(settings, 'HTTP_CLIENT_TIMEOUT', 10)
    max_bytes = getattr(settings, 'HTTP_MAX_RESPONSE_BYTES', 1048576)

    context = {
        'audit_logs': audit_logs,
        'has_key': has_key,
        'ssrf_strict': ssrf_strict,
        'timeout': timeout,
        'max_bytes': max_bytes,
    }
    return render(request, 'settings/index.html', context)


# ==========================================
# CUSTOM ERROR VIEWS
# ==========================================

def error_400_view(request, exception=None):
    """Custom 400 Bad Request error view."""
    return render(request, '400.html', status=400)


def error_403_view(request, exception=None):
    """Custom 403 Forbidden error view."""
    return render(request, '403.html', status=403)


def error_404_view(request, exception=None):
    """Custom 404 Not Found error view."""
    return render(request, '404.html', status=404)


def error_500_view(request):
    """Custom 500 Server Error view."""
    return render(request, '500.html', status=500)
