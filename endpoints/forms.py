"""
Forms for Endpoint Management and Credentials.
"""

import json
from django import forms
from endpoints.models import Endpoint, SecureCredential
from core.models import Project
from services.ssrf_guard import validate_outbound_url, SSRFSecurityError


class EndpointForm(forms.ModelForm):
    """
    Form for creating and updating API Endpoints, including headers and parameters parsing.
    """
    headers_text = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-input font-mono',
            'rows': 3,
            'placeholder': '{\n  "Accept": "application/json",\n  "X-Custom-Header": "value"\n}'
        }),
        help_text="HTTP headers as JSON object."
    )
    params_text = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-input font-mono',
            'rows': 2,
            'placeholder': '{\n  "page": "1",\n  "limit": "10"\n}'
        }),
        help_text="Query parameters as JSON object."
    )

    # Optional Credential configuration
    auth_type = forms.ChoiceField(
        choices=[
            ('NONE', 'None / Public Endpoint'),
            ('BEARER_TOKEN', 'Bearer Token (Encrypted)'),
            ('API_KEY', 'API Key Header (Encrypted)'),
            ('CUSTOM_HEADER', 'Custom Secret Header (Encrypted)'),
        ],
        required=False,
        widget=forms.Select(attrs={'class': 'form-select', 'id': 'auth_type_select'})
    )
    auth_secret = forms.CharField(
        required=False,
        widget=forms.PasswordInput(render_value=True, attrs={
            'class': 'form-input',
            'placeholder': 'Secret token or key (encrypted at rest)',
            'id': 'auth_secret_input',
            'autocomplete': 'new-password'
        }),
        help_text="Encrypted using AES-CBC with HMAC. Never logged or exposed in plaintext."
    )
    auth_header_name = forms.CharField(
        required=False,
        initial='X-API-Key',
        widget=forms.TextInput(attrs={
            'class': 'form-input',
            'placeholder': 'Header Name (e.g. X-API-Key or Authorization)',
            'id': 'auth_header_name_input'
        })
    )

    class Meta:
        model = Endpoint
        fields = [
            'project',
            'name',
            'url',
            'method',
            'body',
            'expected_status_code',
            'timeout_seconds',
            'description',
        ]
        widgets = {
            'project': forms.Select(attrs={'class': 'form-select'}),
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'e.g. Get User Profile'}),
            'url': forms.URLInput(attrs={'class': 'form-input font-mono', 'placeholder': 'https://api.example.com/v1/users/123'}),
            'method': forms.Select(attrs={'class': 'form-select'}),
            'body': forms.Textarea(attrs={
                'class': 'form-input font-mono',
                'rows': 4,
                'placeholder': '{\n  "username": "alice",\n  "role": "admin"\n}'
            }),
            'expected_status_code': forms.NumberInput(attrs={'class': 'form-input', 'min': 100, 'max': 599}),
            'timeout_seconds': forms.NumberInput(attrs={'class': 'form-input', 'min': 1, 'max': 60}),
            'description': forms.Textarea(attrs={'class': 'form-input', 'rows': 2, 'placeholder': 'Optional description of endpoint purpose'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user:
            self.fields['project'].queryset = Project.objects.filter(owner=user)
        
        # Populate headers_text and params_text if editing existing instance
        if self.instance and self.instance.pk:
            if self.instance.headers_json:
                self.fields['headers_text'].initial = json.dumps(self.instance.headers_json, indent=2)
            if self.instance.query_params_json:
                self.fields['params_text'].initial = json.dumps(self.instance.query_params_json, indent=2)
            
            # Check existing credential
            active_cred = self.instance.credentials.first()
            if active_cred:
                self.fields['auth_type'].initial = active_cred.credential_type
                self.fields['auth_header_name'].initial = active_cred.header_name
                self.fields['auth_secret'].initial = active_cred.get_decrypted_secret()

    def clean_url(self):
        url = self.cleaned_data.get('url', '').strip()
        try:
            validated_url, _ = validate_outbound_url(url)
            return validated_url
        except SSRFSecurityError as e:
            raise forms.ValidationError(f"Invalid or prohibited URL: {str(e)}")
        except Exception as e:
            raise forms.ValidationError(f"URL validation error: {str(e)}")

    def clean_headers_text(self):
        text = self.cleaned_data.get('headers_text', '').strip()
        if not text:
            return {}
        try:
            parsed = json.loads(text)
            if not isinstance(parsed, dict):
                raise forms.ValidationError("Headers must be a JSON object (key-value pairs).")
            return {str(k): str(v) for k, v in parsed.items()}
        except json.JSONDecodeError as e:
            raise forms.ValidationError(f"Invalid JSON for headers: {e}")

    def clean_params_text(self):
        text = self.cleaned_data.get('params_text', '').strip()
        if not text:
            return {}
        try:
            parsed = json.loads(text)
            if not isinstance(parsed, dict):
                raise forms.ValidationError("Query parameters must be a JSON object (key-value pairs).")
            return {str(k): str(v) for k, v in parsed.items()}
        except json.JSONDecodeError as e:
            raise forms.ValidationError(f"Invalid JSON for query parameters: {e}")

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.headers_json = self.cleaned_data.get('headers_text', {})
        instance.query_params_json = self.cleaned_data.get('params_text', {})
        
        if commit:
            instance.save()
            # Save or update credential
            auth_type = self.cleaned_data.get('auth_type')
            auth_secret = self.cleaned_data.get('auth_secret', '').strip()
            auth_header = self.cleaned_data.get('auth_header_name', '').strip()
            
            if auth_type and auth_type != 'NONE' and auth_secret:
                cred = instance.credentials.order_by('-id').first()
                if cred is None:
                    cred = SecureCredential(endpoint=instance)
                cred.credential_type = auth_type
                cred.header_name = auth_header or 'Authorization'
                cred.set_secret(auth_secret)
                cred.is_active = True
                cred.save()
            else:
                instance.credentials.all().delete()

        return instance
