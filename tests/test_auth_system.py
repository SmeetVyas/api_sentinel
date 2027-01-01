"""
Unit and integration tests for Authentication, User Profiles, Email Verification,
Password Reset, and Login History tracking.
"""

from unittest.mock import patch
import pytest
from django.contrib.auth.models import User
from django.urls import reverse
from core.models import UserProfile, LoginHistory, Project, AuditLog


@pytest.mark.django_db
class TestAuthenticationSystem:
    def test_user_registration_flow(self, client):
        """Tests that registration creates User, UserProfile, default Project, and AuditLog."""
        resp = client.post(reverse('register'), {
            'username': 'newdeveloper',
            'email': 'newdev@example.com',
            'password1': 'SecurePass2026!#',
            'password2': 'SecurePass2026!#',
        })
        assert resp.status_code == 302
        assert resp.url == reverse('dashboard')

        user = User.objects.get(username='newdeveloper')
        assert user.email == 'newdev@example.com'
        assert hasattr(user, 'profile')
        assert user.profile.verification_token != ""
        assert not user.profile.email_verified

        # Default project automatically provisioned
        assert Project.objects.filter(owner=user).exists()
        # Audit log created
        assert AuditLog.objects.filter(user=user, action='USER_REGISTERED').exists()

    def test_email_verification(self, client, test_user):
        """Tests that valid verification token activates the user profile email."""
        profile = test_user.profile
        token = profile.generate_verification_token()

        verify_url = reverse('verify_email', args=[token])
        resp = client.get(verify_url)
        assert resp.status_code == 302

        profile.refresh_from_db()
        assert profile.email_verified is True
        assert profile.verification_token == ""

    def test_email_verification_invalid_token(self, client):
        """Tests that bogus verification token is rejected safely."""
        resp = client.get(reverse('verify_email', args=['fake_token_12345']))
        assert resp.status_code == 404

    def test_login_success_and_history(self, client, test_user):
        """Tests successful login, remember me duration, and LoginHistory record creation."""
        resp = client.post(reverse('login'), {
            'username': test_user.username,
            'password': 'ValidPassword123!',
            'remember_me': True,
        })
        assert resp.status_code == 302
        assert resp.url == reverse('dashboard')

        history_entry = LoginHistory.objects.filter(user=test_user).first()
        assert history_entry is not None
        assert history_entry.is_successful is True

    def test_failed_login_tracking_and_lockout(self, client, test_user):
        """Tests that failed login attempts increment counter and trigger temporary lockout."""
        profile = test_user.profile
        profile.failed_login_attempts = 4
        profile.save()

        # 5th failed attempt
        resp = client.post(reverse('login'), {
            'username': test_user.username,
            'password': 'WrongPassword!',
        })
        assert resp.status_code == 200

        profile.refresh_from_db()
        assert profile.failed_login_attempts == 5
        assert profile.is_locked is True

        # Next attempt blocked by lock
        resp2 = client.post(reverse('login'), {
            'username': test_user.username,
            'password': 'ValidPassword123!',
        })
        assert resp2.status_code == 200
        assert "locked" in resp2.content.decode('utf-8').lower()

    def test_forgot_and_reset_password_flow(self, client, test_user):
        """Tests requesting password reset link and completing password change."""
        # 1. Request reset
        resp = client.post(reverse('forgot_password'), {'email': test_user.email})
        assert resp.status_code == 302

        profile = test_user.profile
        profile.refresh_from_db()
        token = profile.password_reset_token
        assert token != ""

        # 2. Reset password using token
        reset_url = reverse('reset_password', args=[token])
        resp2 = client.post(reset_url, {
            'new_password': 'BrandNewPass2026!#',
            'confirm_password': 'BrandNewPass2026!#',
        })
        assert resp2.status_code == 302
        assert resp2.url == reverse('login')

        # 3. Verify user can log in with new password
        test_user.refresh_from_db()
        assert test_user.check_password('BrandNewPass2026!#')

    def test_change_password_authenticated(self, client, test_user):
        """Tests that logged-in users can update their password."""
        client.force_login(test_user)
        resp = client.post(reverse('change_password'), {
            'old_password': 'ValidPassword123!',
            'new_password': 'UpdatedPass2026!#',
            'confirm_password': 'UpdatedPass2026!#',
        })
        assert resp.status_code == 302
        assert resp.url == reverse('profile')

        test_user.refresh_from_db()
        assert test_user.check_password('UpdatedPass2026!#')

    def test_profile_edit(self, client, test_user):
        """Tests editing user bio, phone, and notifications preference."""
        client.force_login(test_user)
        resp = client.post(reverse('edit_profile'), {
            'email': 'updated_email@example.com',
            'first_name': 'Dev',
            'last_name': 'Tester',
            'phone': '+1 (555) 123-4567',
            'bio': 'API automation architect',
            'email_notifications_enabled': True,
        })
        assert resp.status_code == 302
        assert resp.url == reverse('profile')

        test_user.refresh_from_db()
        assert test_user.email == 'updated_email@example.com'
        assert test_user.profile.phone == '+1 (555) 123-4567'
        assert test_user.profile.bio == 'API automation architect'
