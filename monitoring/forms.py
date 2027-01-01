"""
Forms for Monitoring and Health Check Schedules.
"""

from django import forms
from endpoints.models import Endpoint
from monitoring.models import MonitorSchedule


class MonitorScheduleForm(forms.ModelForm):
    """Configuration form for endpoint uptime monitoring."""
    class Meta:
        model = MonitorSchedule
        fields = ['endpoint', 'interval_minutes', 'is_active', 'notify_email_on_failure', 'notification_email']
        widgets = {
            'endpoint': forms.Select(attrs={'class': 'form-select'}),
            'interval_minutes': forms.Select(attrs={'class': 'form-select'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-checkbox'}),
            'notify_email_on_failure': forms.CheckboxInput(attrs={'class': 'form-checkbox', 'id': 'notify_email_checkbox'}),
            'notification_email': forms.EmailInput(attrs={
                'class': 'form-input',
                'placeholder': 'alerts@yourteam.com',
                'id': 'notification_email_input'
            }),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user:
            # Only allow monitoring endpoints owned by this user
            self.fields['endpoint'].queryset = Endpoint.objects.filter(project__owner=user)

    def clean(self):
        cleaned_data = super().clean()
        notify = cleaned_data.get('notify_email_on_failure')
        email = cleaned_data.get('notification_email')
        if notify and not email:
            self.add_error('notification_email', "Please provide an email address when failure notifications are enabled.")
        return cleaned_data
