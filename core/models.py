"""
Core Models for API Sentinel: Project ownership, user profiles, audit logging,
login history tracking, and in-app notifications.
"""

import uuid
from datetime import timedelta
from django.db import models
from django.contrib.auth.models import User
from django.utils.text import slugify
from django.utils import timezone
from django.db.models.signals import post_save
from django.dispatch import receiver


class Project(models.Model):
    """
    Top-level organizational unit.
    All endpoints, test suites, runs, and monitors belong to a project.
    Strictly owned by a single User to ensure complete tenant isolation.
    """
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='projects')
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, blank=True)
    description = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        unique_together = ('owner', 'name')

    def save(self, *args, **kwargs):
        if not self.slug:
            base_slug = slugify(self.name) or "project"
            self.slug = base_slug
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.owner.username})"

    def get_stats(self):
        """
        Calculates real-time project metrics directly from the database.
        """
        endpoints_count = self.endpoints.count()
        suites_count = self.test_suites.count()
        total_runs = self.test_runs.count()
        
        passed_runs = self.test_runs.filter(status='PASSED').count()
        failed_runs = self.test_runs.filter(status__in=['FAILED', 'ERROR']).count()
        pass_rate = round((passed_runs / total_runs * 100), 1) if total_runs > 0 else 0.0

        # Avg response time across last 20 runs
        recent_runs = self.test_runs.all()[:20]
        avg_latency = 0.0
        if recent_runs:
            durations = [r.total_duration_ms for r in recent_runs if r.total_duration_ms > 0]
            if durations:
                avg_latency = round(sum(durations) / len(durations), 1)

        return {
            'endpoints_count': endpoints_count,
            'suites_count': suites_count,
            'total_runs': total_runs,
            'passed_runs': passed_runs,
            'failed_runs': failed_runs,
            'pass_rate': pass_rate,
            'avg_latency': avg_latency,
        }


class UserProfile(models.Model):
    """
    Extended user profile for API Sentinel users.
    Tracks email verification, security lockouts, notification preferences, and bio.
    """
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    phone = models.CharField(max_length=30, blank=True, default='')
    bio = models.TextField(blank=True, default='')
    dark_mode = models.BooleanField(default=False)
    
    # Email verification
    email_verified = models.BooleanField(default=False)
    verification_token = models.CharField(max_length=100, blank=True, default='')
    verification_token_created_at = models.DateTimeField(null=True, blank=True)
    
    # Password reset
    password_reset_token = models.CharField(max_length=100, blank=True, default='')
    password_reset_token_created_at = models.DateTimeField(null=True, blank=True)
    
    # Account security & failed login tracking
    failed_login_attempts = models.PositiveIntegerField(default=0)
    last_failed_login = models.DateTimeField(null=True, blank=True)
    is_locked = models.BooleanField(default=False)
    
    # Preferences
    email_notifications_enabled = models.BooleanField(default=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Profile for {self.user.username} (Verified: {self.email_verified})"

    def generate_verification_token(self) -> str:
        """Generates a secure unique token for email verification."""
        token = uuid.uuid4().hex
        self.verification_token = token
        self.verification_token_created_at = timezone.now()
        self.save(update_fields=['verification_token', 'verification_token_created_at'])
        return token

    def is_verification_token_valid(self, token: str, expiry_hours: int = 24) -> bool:
        """Validates if verification token matches and has not expired."""
        if not self.verification_token or self.verification_token != token:
            return False
        if not self.verification_token_created_at:
            return False
        cutoff = timezone.now() - timedelta(hours=expiry_hours)
        return self.verification_token_created_at >= cutoff

    def generate_password_reset_token(self) -> str:
        """Generates a secure token for password reset."""
        token = uuid.uuid4().hex
        self.password_reset_token = token
        self.password_reset_token_created_at = timezone.now()
        self.save(update_fields=['password_reset_token', 'password_reset_token_created_at'])
        return token

    def is_password_reset_token_valid(self, token: str, expiry_hours: int = 2) -> bool:
        """Validates if password reset token matches and has not expired."""
        if not self.password_reset_token or self.password_reset_token != token:
            return False
        if not self.password_reset_token_created_at:
            return False
        cutoff = timezone.now() - timedelta(hours=expiry_hours)
        return self.password_reset_token_created_at >= cutoff


@receiver(post_save, sender=User)
def create_or_update_user_profile(sender, instance, created, **kwargs):
    """Ensures every User has a matching UserProfile record."""
    if created:
        UserProfile.objects.get_or_create(user=instance)


class LoginHistory(models.Model):
    """
    Audit log of user login events (both successful and failed).
    Records IP address, user-agent, timestamp, and failure reason.
    """
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='login_history', null=True, blank=True)
    username_attempted = models.CharField(max_length=150)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=500, blank=True, default='')
    is_successful = models.BooleanField(default=False)
    failure_reason = models.CharField(max_length=255, blank=True, default='')
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        status = "SUCCESS" if self.is_successful else f"FAILED ({self.failure_reason})"
        return f"[{self.timestamp.strftime('%Y-%m-%d %H:%M:%S')}] {self.username_attempted}: {status}"


class Notification(models.Model):
    """
    In-app notification for critical platform events:
    monitoring alerts, test failures, account security notices, and welcome guides.
    """
    LEVEL_CHOICES = [
        ('INFO', 'Information'),
        ('SUCCESS', 'Success'),
        ('WARNING', 'Warning'),
        ('ERROR', 'Critical / Error'),
    ]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=200)
    message = models.TextField()
    level = models.CharField(max_length=20, choices=LEVEL_CHOICES, default='INFO')
    link = models.CharField(max_length=500, blank=True, default='')
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.level}] {self.user.username}: {self.title}"


class AuditLog(models.Model):
    """
    Audit log tracking critical operations (e.g. project deletion, credentials modification).
    """
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='audit_logs')
    action = models.CharField(max_length=100)
    details = models.TextField(blank=True, default='')
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-timestamp']

    def __str__(self):
        return f"[{self.timestamp.strftime('%Y-%m-%d %H:%M')}] {self.user.username}: {self.action}"
