"""
Unit and integration tests for Professional Admin Dashboard, User Management, and Permission Controls.
"""

import pytest
from django.contrib.auth.models import User
from django.urls import reverse
from core.models import Project


@pytest.mark.django_db
class TestAdminDashboard:
    def test_standard_user_cannot_access_admin_dashboard(self, client, test_user):
        """Verifies standard non-staff user is redirected away from platform admin."""
        client.force_login(test_user)
        resp = client.get(reverse('admin_dashboard'))
        assert resp.status_code == 302
        assert reverse('login') in resp.url

    def test_staff_user_can_access_admin_dashboard(self, client):
        """Verifies staff administrator can view custom admin dashboard and telemetry."""
        admin_user = User.objects.create_user(
            username='staff_admin',
            email='admin@apisentinel.dev',
            password='AdminPass2026!#',
            is_staff=True
        )
        client.force_login(admin_user)
        resp = client.get(reverse('admin_dashboard'))
        assert resp.status_code == 200
        assert "Platform Administration" in resp.content.decode('utf-8')
        assert "User Account Management" in resp.content.decode('utf-8')

    def test_admin_toggle_user_active_status(self, client, test_user):
        """Tests that platform admin can activate/deactivate standard user accounts."""
        admin_user = User.objects.create_user(
            username='staff_admin2',
            email='admin2@apisentinel.dev',
            password='AdminPass2026!#',
            is_staff=True
        )
        client.force_login(admin_user)

        assert test_user.is_active is True
        resp = client.post(reverse('admin_user_toggle_active', args=[test_user.id]))
        assert resp.status_code == 302

        test_user.refresh_from_db()
        assert test_user.is_active is False

        # Toggle back
        client.post(reverse('admin_user_toggle_active', args=[test_user.id]))
        test_user.refresh_from_db()
        assert test_user.is_active is True

    def test_admin_delete_user(self, client):
        """Tests deleting a user account via platform admin."""
        admin_user = User.objects.create_user(
            username='staff_admin3',
            email='admin3@apisentinel.dev',
            password='AdminPass2026!#',
            is_staff=True
        )
        user_to_delete = User.objects.create_user(
            username='bad_user',
            email='bad@example.com',
            password='Password123!'
        )
        client.force_login(admin_user)

        # GET confirm delete page
        confirm_resp = client.get(reverse('admin_user_delete', args=[user_to_delete.id]))
        assert confirm_resp.status_code == 200

        # POST execute delete
        del_resp = client.post(reverse('admin_user_delete', args=[user_to_delete.id]))
        assert del_resp.status_code == 302
        assert del_resp.url == reverse('admin_dashboard')

        assert not User.objects.filter(id=user_to_delete.id).exists()
