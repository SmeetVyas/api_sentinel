"""
Unit and integration tests for In-App Notification System.
"""

import pytest
from django.urls import reverse
from core.models import Notification


@pytest.mark.django_db
class TestNotificationSystem:
    def test_notification_creation_and_listing(self, client, test_user):
        """Tests creating notifications and listing them in the notification center."""
        client.force_login(test_user)

        n1 = Notification.objects.create(
            user=test_user,
            title="Endpoint Outage",
            message="Health check failed for Users API.",
            level='ERROR',
            is_read=False
        )
        n2 = Notification.objects.create(
            user=test_user,
            title="Suite Passed",
            message="All 5 regression tests passed.",
            level='SUCCESS',
            is_read=True
        )

        resp = client.get(reverse('notifications_list'))
        assert resp.status_code == 200
        content = resp.content.decode('utf-8')
        assert "Endpoint Outage" in content
        assert "Suite Passed" in content

        # Test unread filter
        resp_unread = client.get(reverse('notifications_list') + '?filter=unread')
        assert resp_unread.status_code == 200
        unread_content = resp_unread.content.decode('utf-8')
        assert "Endpoint Outage" in unread_content
        assert "Suite Passed" not in unread_content

    def test_mark_single_notification_read(self, client, test_user):
        """Tests marking a single notification as read."""
        client.force_login(test_user)
        n = Notification.objects.create(
            user=test_user,
            title="Security Alert",
            message="Password was updated.",
            is_read=False
        )

        resp = client.post(reverse('notification_mark_read', args=[n.id]))
        assert resp.status_code == 302

        n.refresh_from_db()
        assert n.is_read is True

    def test_mark_all_notifications_read(self, client, test_user):
        """Tests marking all unread notifications as read at once."""
        client.force_login(test_user)
        Notification.objects.create(user=test_user, title="N1", message="M1", is_read=False)
        Notification.objects.create(user=test_user, title="N2", message="M2", is_read=False)

        assert Notification.objects.filter(user=test_user, is_read=False).count() == 2

        resp = client.post(reverse('notification_mark_all_read'))
        assert resp.status_code == 302

        assert Notification.objects.filter(user=test_user, is_read=False).count() == 0
