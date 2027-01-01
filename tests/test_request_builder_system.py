"""
Unit and integration tests for Interactive Request Builder, Auth Handling,
History Persistence, and Collection Import/Export.
"""

import json
from unittest.mock import patch
import pytest
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from endpoints.models import Endpoint, RequestBuilderHistory
from services.http_client import OutboundResponse


@pytest.mark.django_db
class TestRequestBuilderSystem:
    @patch('endpoints.views.execute_http_request')
    def test_request_builder_send_get(self, mock_http, client, test_user):
        """Tests sending GET request via builder AJAX endpoint."""
        client.force_login(test_user)
        mock_http.return_value = OutboundResponse(
            status_code=200,
            elapsed_ms=45.2,
            headers={'Content-Type': 'application/json'},
            body='{"message": "success"}',
            is_json=True,
            parsed_json={'message': 'success'},
            size_bytes=24,
        )

        resp = client.post(
            reverse('request_builder_send_api'),
            data=json.dumps({
                'url': 'https://api.example.com/items',
                'method': 'GET',
                'headers': {'Accept': 'application/json'},
                'params': {'page': '1'},
            }),
            content_type='application/json'
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data['status_code'] == 200
        assert data['is_json'] is True
        assert 'history_id' in data

        # Check database history record
        hist = RequestBuilderHistory.objects.get(id=data['history_id'])
        assert hist.user == test_user
        assert hist.url == 'https://api.example.com/items'
        assert hist.method == 'GET'
        assert hist.status_code == 200

    @patch('endpoints.views.execute_http_request')
    def test_request_builder_bearer_auth(self, mock_http, client, test_user):
        """Tests Bearer token authentication injection in request builder."""
        client.force_login(test_user)
        mock_http.return_value = OutboundResponse(status_code=200, elapsed_ms=30.0)

        resp = client.post(
            reverse('request_builder_send_api'),
            data=json.dumps({
                'url': 'https://api.example.com/secure',
                'method': 'POST',
                'auth': {'type': 'BEARER', 'token': 'test_bearer_token_xyz'},
                'body_type': 'json',
                'body': '{"name": "test"}',
            }),
            content_type='application/json'
        )
        assert resp.status_code == 200

        # Verify Authorization header was passed to execute_http_request
        args, kwargs = mock_http.call_args
        headers = kwargs.get('headers') or {}
        assert headers.get('Authorization') == 'Bearer test_bearer_token_xyz'

    @patch('endpoints.views.execute_http_request')
    def test_request_builder_basic_auth(self, mock_http, client, test_user):
        """Tests Basic authentication encoding and injection."""
        client.force_login(test_user)
        mock_http.return_value = OutboundResponse(status_code=200, elapsed_ms=30.0)

        resp = client.post(
            reverse('request_builder_send_api'),
            data=json.dumps({
                'url': 'https://api.example.com/basic-auth',
                'method': 'GET',
                'auth': {'type': 'BASIC', 'username': 'admin', 'password': 'secret'},
            }),
            content_type='application/json'
        )
        assert resp.status_code == 200

        args, kwargs = mock_http.call_args
        headers = kwargs.get('headers') or {}
        assert headers.get('Authorization') == 'Basic YWRtaW46c2VjcmV0'

    def test_request_builder_save_endpoint(self, client, test_user, sample_project):
        """Tests saving builder request directly to an Endpoint in a project."""
        client.force_login(test_user)
        resp = client.post(
            reverse('request_builder_save_endpoint_api'),
            data=json.dumps({
                'project_id': sample_project.id,
                'name': 'Saved Microservice Route',
                'url': 'https://api.example.com/v2/orders',
                'method': 'POST',
                'headers': {'Content-Type': 'application/json'},
                'expected_status_code': 201,
            }),
            content_type='application/json'
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data.get('success') is True

        endpoint = Endpoint.objects.get(id=data['endpoint_id'])
        assert endpoint.name == 'Saved Microservice Route'
        assert endpoint.method == 'POST'
        assert endpoint.expected_status_code == 201

    def test_collection_export_and_import(self, client, test_user, sample_project, sample_endpoint):
        """Tests exporting a project collection and re-importing it."""
        client.force_login(test_user)

        # 1. Export collection JSON
        export_resp = client.get(reverse('export_collection', args=[sample_project.id]))
        assert export_resp.status_code == 200
        assert export_resp['Content-Type'] == 'application/json'
        collection_data = json.loads(export_resp.content.decode('utf-8'))
        assert collection_data['info']['name'] == sample_project.name
        assert len(collection_data['endpoints']) >= 1

        # 2. Import collection JSON into the same project
        import_file = SimpleUploadedFile(
            "collection.json",
            export_resp.content,
            content_type="application/json"
        )
        import_resp = client.post(
            reverse('import_collection'),
            data={'project_id': sample_project.id, 'collection_file': import_file}
        )
        assert import_resp.status_code == 302
        assert import_resp.url == reverse('project_detail', args=[sample_project.id])
