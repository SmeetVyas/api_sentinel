"""
Endpoint and Credential Models for API Sentinel.

Stores API endpoint definitions, HTTP configurations, safe parameter parsing,
encrypted credentials (API keys, Bearer tokens), and Request Builder history.
"""

import json
from django.db import models
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from core.models import Project
from services.crypto_service import encrypt_secret, decrypt_secret, mask_secret

HTTP_METHOD_CHOICES = [
    ('GET', 'GET'),
    ('POST', 'POST'),
    ('PUT', 'PUT'),
    ('PATCH', 'PATCH'),
    ('DELETE', 'DELETE'),
    ('HEAD', 'HEAD'),
    ('OPTIONS', 'OPTIONS'),
]


class Endpoint(models.Model):
    """
    Represents an API route / URL with default headers, params, and body.
    Belongs to a Project.
    """
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name='endpoints')
    name = models.CharField(max_length=150)
    url = models.URLField(max_length=2000, help_text="Public HTTP or HTTPS endpoint URL.")
    method = models.CharField(max_length=10, choices=HTTP_METHOD_CHOICES, default='GET')
    
    # Store headers & params as JSON objects (e.g. {"Accept": "application/json"})
    headers_json = models.JSONField(default=dict, blank=True, help_text="Key-value dictionary of HTTP headers")
    query_params_json = models.JSONField(default=dict, blank=True, help_text="Key-value dictionary of query parameters")
    body = models.TextField(blank=True, default='', help_text="Optional raw or JSON payload for POST/PUT/PATCH")
    
    expected_status_code = models.PositiveIntegerField(default=200, help_text="Default expected HTTP response status code")
    timeout_seconds = models.PositiveIntegerField(default=10, help_text="Timeout threshold in seconds (max 30)")
    description = models.TextField(blank=True, default='')

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['project', 'name']
        unique_together = ('project', 'name')

    def clean(self):
        super().clean()
        if self.timeout_seconds > 60:
            raise ValidationError({'timeout_seconds': 'Timeout cannot exceed 60 seconds.'})
        # Validate body is valid JSON if provided and method sends body
        if self.body and self.body.strip():
            # If it starts with { or [, ensure valid JSON
            stripped = self.body.strip()
            if (stripped.startswith('{') and stripped.endswith('}')) or (stripped.startswith('[') and stripped.endswith(']')):
                try:
                    json.loads(stripped)
                except json.JSONDecodeError as e:
                    raise ValidationError({'body': f"Invalid JSON syntax in request body: {e}"})

    def __str__(self):
        return f"[{self.method}] {self.name} ({self.url})"

    def get_headers(self) -> dict[str, str]:
        """
        Combines standard headers with any active decrypted credentials.
        """
        headers = dict(self.headers_json or {})
        for cred in self.credentials.filter(is_active=True):
            secret = cred.get_decrypted_secret()
            if cred.credential_type == 'BEARER_TOKEN':
                headers['Authorization'] = f"Bearer {secret}"
            elif cred.credential_type == 'API_KEY':
                headers[cred.header_name or 'X-API-Key'] = secret
            elif cred.credential_type == 'CUSTOM_HEADER' and cred.header_name:
                headers[cred.header_name] = secret
        return headers


class SecureCredential(models.Model):
    """
    Encrypted storage for credentials associated with an Endpoint.
    Never stores secrets in plaintext.
    """
    CREDENTIAL_TYPES = [
        ('BEARER_TOKEN', 'Bearer Token (Authorization: Bearer <token>)'),
        ('API_KEY', 'API Key Header (e.g. X-API-Key)'),
        ('CUSTOM_HEADER', 'Custom Header'),
    ]

    endpoint = models.ForeignKey(Endpoint, on_delete=models.CASCADE, related_name='credentials')
    credential_type = models.CharField(max_length=30, choices=CREDENTIAL_TYPES, default='BEARER_TOKEN')
    header_name = models.CharField(max_length=100, blank=True, default='Authorization')
    encrypted_value = models.TextField(help_text="Fernet encrypted ciphertext")
    masked_preview = models.CharField(max_length=64, blank=True, default='', help_text="Redacted preview e.g. bear••••123")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def set_secret(self, raw_secret: str):
        """Encrypts and sets the secret ciphertext and safe masked preview."""
        if raw_secret:
            self.encrypted_value = encrypt_secret(raw_secret)
            self.masked_preview = mask_secret(raw_secret)
        else:
            self.encrypted_value = ""
            self.masked_preview = ""

    def get_decrypted_secret(self) -> str:
        """Returns the decrypted plaintext secret for outbound request execution."""
        return decrypt_secret(self.encrypted_value)

    def __str__(self):
        return f"{self.credential_type} ({self.masked_preview})"


class RequestBuilderHistory(models.Model):
    """
    Persisted history of ad-hoc requests executed in the Interactive Request Builder.
    Allows developers to browse past requests, view previous responses, and reload parameters.
    """
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='request_history')
    project = models.ForeignKey(Project, on_delete=models.SET_NULL, null=True, blank=True, related_name='request_history')
    url = models.URLField(max_length=2000)
    method = models.CharField(max_length=10, choices=HTTP_METHOD_CHOICES, default='GET')
    headers_json = models.JSONField(default=dict, blank=True)
    query_params_json = models.JSONField(default=dict, blank=True)
    auth_type = models.CharField(max_length=30, default='NONE')
    auth_config = models.JSONField(default=dict, blank=True)
    body_type = models.CharField(max_length=30, default='none')
    body = models.TextField(blank=True, default='')
    status_code = models.IntegerField(null=True, blank=True)
    elapsed_ms = models.FloatField(default=0.0)
    response_headers = models.JSONField(default=dict, blank=True)
    response_body_preview = models.TextField(blank=True, default='')
    size_bytes = models.IntegerField(default=0)
    error_message = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.method}] {self.url} ({self.status_code or 'ERR'}) - {self.created_at.strftime('%Y-%m-%d %H:%M')}"
