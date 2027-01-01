"""
Unit and integration tests for Demo Version, 1-Click Access, Isolation, and Safe Reset.
"""

import pytest
from django.contrib.auth.models import User
from django.urls import reverse
from core.models import Project
from endpoints.models import Endpoint


@pytest.mark.django_db
class TestDemoSystem:
    def test_one_click_demo_login(self, client):
        """Tests that /demo/login/ creates and authenticates demo_user with sample data."""
        resp = client.get(reverse('demo_login'))
        assert resp.status_code == 302
        assert resp.url == reverse('dashboard')

        demo_user = User.objects.get(username='demo_user')
        assert not demo_user.is_staff
        assert not demo_user.is_superuser
        # Verify demo project exists
        assert Project.objects.filter(owner=demo_user).exists()

    def test_demo_user_cannot_access_platform_admin(self, client):
        """Verifies demo_user cannot access administrative console or modify system configs."""
        client.get(reverse('demo_login'))
        admin_resp = client.get(reverse('admin_dashboard'))
        # Should redirect to login or deny access
        assert admin_resp.status_code == 302
        assert reverse('login') in admin_resp.url

    def test_demo_user_isolation(self, client, test_user, sample_project):
        """Verifies demo_user cannot view, edit, or delete real users' data."""
        client.get(reverse('demo_login'))
        
        # Attempt to access real user's project
        resp = client.get(reverse('project_detail', args=[sample_project.id]))
        assert resp.status_code == 404

        # Attempt to delete real user's project
        del_resp = client.post(reverse('project_delete', args=[sample_project.id]))
        assert del_resp.status_code == 404
        assert Project.objects.filter(id=sample_project.id).exists()

    def test_demo_reset_action(self, client):
        """Verifies demo user can reset demo data cleanly without touching other users."""
        client.get(reverse('demo_login'))
        demo_user = User.objects.get(username='demo_user')

        # Add ad-hoc endpoint to demo project
        proj = Project.objects.filter(owner=demo_user).first()
        Endpoint.objects.create(project=proj, name="Temporary Demo Route", url="https://httpbin.org/get")
        assert Endpoint.objects.filter(project=proj, name="Temporary Demo Route").exists()

        # Execute demo reset
        reset_resp = client.post(reverse('demo_reset'))
        assert reset_resp.status_code == 302
        assert reset_resp.url == reverse('dashboard')

        # Verification: demo project restored to baseline
        new_proj = Project.objects.filter(owner=demo_user).first()
        assert not Endpoint.objects.filter(project=new_proj, name="Temporary Demo Route").exists()
