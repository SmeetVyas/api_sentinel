"""
Views for Endpoint Management, Interactive API Request Builder, History, and Collection Import/Export.
"""

import base64
import json
import urllib.parse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse, HttpResponse
from django.views.decorators.http import require_POST
from django.core.paginator import Paginator
from django.db.models import Q

from core.models import Project
from endpoints.models import Endpoint, SecureCredential, RequestBuilderHistory
from endpoints.forms import EndpointForm
from services.http_client import execute_http_request
from services.test_runner import execute_adhoc_endpoint_test


@login_required
def endpoint_list_view(request):
    """Lists endpoints owned by the current user, filterable by project, method, and search."""
    user = request.user
    project_id = request.GET.get('project') or request.session.get('active_project_id')
    query = request.GET.get('q', '').strip()
    method_filter = request.GET.get('method', '').strip()

    endpoints_qs = Endpoint.objects.filter(project__owner=user).select_related('project')

    if project_id and project_id != 'all':
        try:
            endpoints_qs = endpoints_qs.filter(project_id=int(project_id))
        except (TypeError, ValueError):
            pass

    if query:
        endpoints_qs = endpoints_qs.filter(Q(name__icontains=query) | Q(url__icontains=query))

    if method_filter:
        endpoints_qs = endpoints_qs.filter(method=method_filter.upper())

    # Pagination: 15 per page
    paginator = Paginator(endpoints_qs, 15)
    page_number = request.GET.get('page')
    endpoints = paginator.get_page(page_number)

    projects = Project.objects.filter(owner=user)

    context = {
        'endpoints': endpoints,
        'projects': projects,
        'selected_project_id': project_id,
        'query': query,
        'method_filter': method_filter,
    }
    return render(request, 'endpoints/list.html', context)


@login_required
def endpoint_create_view(request):
    """Creates a new Endpoint under a user's project."""
    user = request.user
    initial_data = {}
    
    # Pre-select project if present in query params or session
    project_id = request.GET.get('project') or request.session.get('active_project_id')
    if project_id:
        try:
            initial_data['project'] = Project.objects.get(id=int(project_id), owner=user)
        except (Project.DoesNotExist, TypeError, ValueError):
            pass

    # Pre-fill from request builder if redirected
    if 'from_builder' in request.GET:
        initial_data['url'] = request.GET.get('url', '')
        initial_data['method'] = request.GET.get('method', 'GET')
        initial_data['name'] = request.GET.get('name', 'New Endpoint')

    if request.method == 'POST':
        form = EndpointForm(request.POST, user=user)
        if form.is_valid():
            endpoint = form.save()
            messages.success(request, f"Endpoint '{endpoint.name}' created successfully.")
            return redirect('endpoint_list')
    else:
        form = EndpointForm(initial=initial_data, user=user)

    return render(request, 'endpoints/form.html', {'form': form, 'title': 'Create New Endpoint'})


@login_required
def endpoint_update_view(request, pk):
    """Updates an existing endpoint and its credentials."""
    endpoint = get_object_or_404(Endpoint, pk=pk, project__owner=request.user)

    if request.method == 'POST':
        form = EndpointForm(request.POST, instance=endpoint, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, f"Endpoint '{endpoint.name}' updated.")
            return redirect('endpoint_list')
    else:
        form = EndpointForm(instance=endpoint, user=request.user)

    return render(request, 'endpoints/form.html', {'form': form, 'endpoint': endpoint, 'title': f'Edit {endpoint.name}'})


@login_required
def endpoint_delete_view(request, pk):
    """Deletes an endpoint with confirmation."""
    endpoint = get_object_or_404(Endpoint, pk=pk, project__owner=request.user)
    if request.method == 'POST':
        name = endpoint.name
        endpoint.delete()
        messages.success(request, f"Endpoint '{name}' deleted.")
        return redirect('endpoint_list')

    return render(request, 'endpoints/confirm_delete.html', {'endpoint': endpoint})


@login_required
@require_POST
def endpoint_duplicate_view(request, pk):
    """Duplicates an existing endpoint."""
    original = get_object_or_404(Endpoint, pk=pk, project__owner=request.user)
    new_endpoint = Endpoint.objects.create(
        project=original.project,
        name=f"{original.name} (Copy)",
        url=original.url,
        method=original.method,
        headers_json=original.headers_json,
        query_params_json=original.query_params_json,
        body=original.body,
        expected_status_code=original.expected_status_code,
        timeout_seconds=original.timeout_seconds,
        description=original.description,
    )
    # Copy credentials
    for cred in original.credentials.all():
        SecureCredential.objects.create(
            endpoint=new_endpoint,
            credential_type=cred.credential_type,
            header_name=cred.header_name,
            encrypted_value=cred.encrypted_value,
            masked_preview=cred.masked_preview,
            is_active=cred.is_active,
        )
    messages.success(request, f"Duplicated endpoint as '{new_endpoint.name}'.")
    return redirect('endpoint_update', pk=new_endpoint.pk)


@login_required
def endpoint_test_direct_view(request, pk):
    """Triggers an immediate ad-hoc test on the endpoint and redirects to result."""
    endpoint = get_object_or_404(Endpoint, pk=pk, project__owner=request.user)
    test_run, result = execute_adhoc_endpoint_test(endpoint, user=request.user)
    
    if result.passed:
        messages.success(request, f"Direct test passed! HTTP {result.status_code} in {result.elapsed_ms:.1f}ms")
    else:
        messages.warning(request, f"Direct test completed with failure: {result.error_message}")
        
    return redirect('test_run_detail', pk=test_run.pk)


# ==========================================
# INTERACTIVE REQUEST BUILDER
# ==========================================

@login_required
def request_builder_view(request):
    """Interactive API Request Builder with Auth, Form-Data, History, and Save modals."""
    user = request.user
    projects = Project.objects.filter(owner=user)
    
    # Pre-populate from endpoint if id provided
    endpoint_id = request.GET.get('from_endpoint')
    history_id = request.GET.get('from_history')
    prefill = {}

    if endpoint_id:
        try:
            ep = Endpoint.objects.get(id=int(endpoint_id), project__owner=user)
            prefill = {
                'url': ep.url,
                'method': ep.method,
                'name': ep.name,
                'headers': ep.get_headers(),
                'params': ep.query_params_json,
                'body': ep.body,
                'timeout': ep.timeout_seconds,
                'project_id': ep.project_id,
            }
        except (Endpoint.DoesNotExist, TypeError, ValueError):
            pass
    elif history_id:
        try:
            hist = RequestBuilderHistory.objects.get(id=int(history_id), user=user)
            prefill = {
                'url': hist.url,
                'method': hist.method,
                'headers': hist.headers_json,
                'params': hist.query_params_json,
                'body': hist.body,
                'auth_type': hist.auth_type,
                'auth_config': hist.auth_config,
                'body_type': hist.body_type,
                'project_id': hist.project_id,
            }
        except (RequestBuilderHistory.DoesNotExist, TypeError, ValueError):
            pass

    # Recent history records
    recent_history = RequestBuilderHistory.objects.filter(user=user).order_by('-created_at')[:20]

    return render(request, 'endpoints/request_builder.html', {
        'projects': projects,
        'prefill': prefill,
        'recent_history': recent_history,
    })


@login_required
@require_POST
def request_builder_send_api(request):
    """
    AJAX endpoint for the interactive request builder.
    Supports GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS.
    Supports Auth (Bearer, Basic, API Key), JSON & Form-Data bodies,
    records execution in RequestBuilderHistory, and enforces SSRF protection.
    """
    try:
        data = json.loads(request.body)
    except Exception:
        return JsonResponse({'error': 'Invalid JSON request format.'}, status=400)

    url = (data.get('url') or '').strip()
    method = (data.get('method') or 'GET').upper().strip()
    headers_raw = data.get('headers') or {}
    params_raw = data.get('params') or {}
    auth_data = data.get('auth') or {}
    body_type = data.get('body_type') or 'none'
    body_raw = data.get('body') or ""
    timeout_raw = data.get('timeout') or 10
    project_id = data.get('project_id')

    if not url:
        return JsonResponse({'error': 'Target URL is required.'}, status=400)

    try:
        timeout = max(1, min(60, int(timeout_raw)))
    except (ValueError, TypeError):
        timeout = 10

    # Ensure headers is dict
    if isinstance(headers_raw, str):
        try:
            headers_dict = json.loads(headers_raw) if headers_raw.strip() else {}
        except Exception:
            return JsonResponse({'error': 'Headers must be valid JSON object.'}, status=400)
    else:
        headers_dict = dict(headers_raw)

    # Ensure params is dict
    if isinstance(params_raw, str):
        try:
            params_dict = json.loads(params_raw) if params_raw.strip() else {}
        except Exception:
            return JsonResponse({'error': 'Query parameters must be valid JSON object.'}, status=400)
    else:
        params_dict = dict(params_raw)

    # 1. Handle Authentication Configuration
    auth_type = (auth_data.get('type') or 'NONE').upper()
    if auth_type == 'BEARER':
        token = auth_data.get('token', '').strip()
        if token:
            headers_dict['Authorization'] = f"Bearer {token}"
    elif auth_type == 'BASIC':
        username = auth_data.get('username', '')
        password = auth_data.get('password', '')
        userpass = f"{username}:{password}".encode('utf-8')
        encoded = base64.b64encode(userpass).decode('utf-8')
        headers_dict['Authorization'] = f"Basic {encoded}"
    elif auth_type == 'API_KEY':
        key_name = auth_data.get('key_name', '').strip()
        key_val = auth_data.get('key_value', '').strip()
        add_to = auth_data.get('add_to', 'header')
        if key_name and key_val:
            if add_to == 'query':
                params_dict[key_name] = key_val
            else:
                headers_dict[key_name] = key_val

    # 2. Handle Body Formatting
    final_body = ""
    if method in ('POST', 'PUT', 'PATCH', 'DELETE'):
        if body_type == 'formdata' and isinstance(body_raw, dict):
            # Form-encoded
            final_body = urllib.parse.urlencode(body_raw)
            if 'Content-Type' not in headers_dict:
                headers_dict['Content-Type'] = 'application/x-www-form-urlencoded'
        elif body_type == 'json':
            if isinstance(body_raw, (dict, list)):
                final_body = json.dumps(body_raw)
            else:
                final_body = str(body_raw)
            if 'Content-Type' not in headers_dict:
                headers_dict['Content-Type'] = 'application/json'
        else:
            final_body = str(body_raw)

    # 3. Associate project if provided
    project = None
    if project_id:
        try:
            project = Project.objects.get(id=project_id, owner=request.user)
        except Project.DoesNotExist:
            project = None

    # 4. Execute Outbound Request
    response = execute_http_request(
        url=url,
        method=method,
        headers=headers_dict,
        params=params_dict,
        body=final_body,
        timeout=timeout,
        allow_redirects=False,
    )

    # 5. Persist into RequestBuilderHistory
    body_preview = (response.body or '')[:4000]
    history_entry = RequestBuilderHistory.objects.create(
        user=request.user,
        project=project,
        url=url,
        method=method,
        headers_json=headers_dict,
        query_params_json=params_dict,
        auth_type=auth_type,
        auth_config=auth_data,
        body_type=body_type,
        body=final_body,
        status_code=response.status_code,
        elapsed_ms=response.elapsed_ms,
        response_headers=dict(response.headers),
        response_body_preview=body_preview,
        size_bytes=response.size_bytes,
        error_message=response.error or '',
    )

    res_dict = response.to_dict()
    res_dict['history_id'] = history_entry.id
    return JsonResponse(res_dict)


@login_required
def request_builder_history_api(request, pk=None):
    """Returns JSON details of past request executions for reloading into builder."""
    if pk:
        entry = get_object_or_404(RequestBuilderHistory, pk=pk, user=request.user)
        return JsonResponse({
            'id': entry.id,
            'url': entry.url,
            'method': entry.method,
            'headers': entry.headers_json,
            'params': entry.query_params_json,
            'auth_type': entry.auth_type,
            'auth_config': entry.auth_config,
            'body_type': entry.body_type,
            'body': entry.body,
            'status_code': entry.status_code,
            'elapsed_ms': entry.elapsed_ms,
            'size_bytes': entry.size_bytes,
            'created_at': entry.created_at.strftime('%Y-%m-%d %H:%M:%S'),
        })
    else:
        history_list = (
            RequestBuilderHistory.objects.filter(user=request.user)
            .order_by('-created_at')[:25]
            .values('id', 'method', 'url', 'status_code', 'elapsed_ms', 'created_at')
        )
        return JsonResponse({'history': list(history_list)})


@login_required
@require_POST
def request_builder_save_endpoint_api(request):
    """Saves a request directly from the builder into a selected project as an Endpoint."""
    try:
        data = json.loads(request.body)
    except Exception:
        return JsonResponse({'error': 'Invalid JSON format.'}, status=400)

    project_id = data.get('project_id')
    name = (data.get('name') or '').strip()
    url = (data.get('url') or '').strip()
    method = (data.get('method') or 'GET').upper().strip()
    headers = data.get('headers') or {}
    params = data.get('params') or {}
    body = data.get('body') or ""
    try:
        expected_status = int(data.get('expected_status_code') or 200)
    except (TypeError, ValueError):
        return JsonResponse({'error': 'Expected status code must be a valid integer.'}, status=400)

    if not name or not url:
        return JsonResponse({'error': 'Name and Target URL are required.'}, status=400)

    try:
        project_id = int(project_id)
    except (TypeError, ValueError):
        return JsonResponse({'error': 'A valid project is required.'}, status=400)

    project = get_object_or_404(Project, id=project_id, owner=request.user)

    endpoint, created = Endpoint.objects.get_or_create(
        project=project,
        name=name,
        defaults={
            'url': url,
            'method': method,
            'headers_json': headers,
            'query_params_json': params,
            'body': body,
            'expected_status_code': expected_status,
        }
    )

    if not created:
        endpoint.url = url
        endpoint.method = method
        endpoint.headers_json = headers
        endpoint.query_params_json = params
        endpoint.body = body
        endpoint.expected_status_code = expected_status
        endpoint.save()

    return JsonResponse({
        'success': True,
        'endpoint_id': endpoint.id,
        'message': f"Endpoint '{endpoint.name}' saved to project '{project.name}'."
    })


# ==========================================
# COLLECTION IMPORT & EXPORT
# ==========================================

@login_required
def export_collection_view(request, project_id):
    """
    Exports a project's endpoints and test suites as a standardized JSON collection file.
    """
    project = get_object_or_404(Project, pk=project_id, owner=request.user)

    collection = {
        'info': {
            'name': project.name,
            'description': project.description,
            'schema': 'https://apisentinel.dev/schema/v1/collection.json',
            'exported_by': request.user.username,
        },
        'endpoints': [],
        'test_suites': [],
    }

    for ep in project.endpoints.all():
        collection['endpoints'].append({
            'name': ep.name,
            'url': ep.url,
            'method': ep.method,
            'headers': ep.headers_json,
            'params': ep.query_params_json,
            'body': ep.body,
            'expected_status_code': ep.expected_status_code,
            'timeout_seconds': ep.timeout_seconds,
            'description': ep.description,
        })

    for suite in project.test_suites.all():
        suite_data = {
            'name': suite.name,
            'description': suite.description,
            'test_cases': [],
        }
        for case in suite.test_cases.all():
            case_data = {
                'name': case.name,
                'endpoint_name': case.endpoint.name if case.endpoint else '',
                'custom_body_override': case.custom_body_override,
                'custom_headers_override': case.custom_headers_override,
                'order': case.order,
                'assertions': [
                    {
                        'assertion_type': a.assertion_type,
                        'target_property': a.target_property,
                        'expected_value': a.expected_value,
                    }
                    for a in case.assertions.filter(is_active=True)
                ]
            }
            suite_data['test_cases'].append(case_data)
        collection['test_suites'].append(suite_data)

    payload = json.dumps(collection, indent=2)
    filename = f"apisentinel_{project.slug or 'project'}_collection.json"
    response = HttpResponse(payload, content_type='application/json')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@login_required
@require_POST
def import_collection_view(request):
    """
    Imports endpoints and test cases from an uploaded JSON collection
    (supports both native API Sentinel collection and Postman Collection v2.1 format).
    """
    project_id = request.POST.get('project_id')
    try:
        project_id = int(project_id)
    except (TypeError, ValueError):
        messages.error(request, "A valid target project is required for collection import.")
        return redirect('project_list')
    project = get_object_or_404(Project, id=project_id, owner=request.user)

    uploaded_file = request.FILES.get('collection_file')
    if not uploaded_file:
        messages.error(request, "Please choose a JSON collection file to import.")
        return redirect('project_detail', pk=project.pk)

    try:
        content = json.loads(uploaded_file.read().decode('utf-8'))
    except Exception as e:
        messages.error(request, f"Failed to parse JSON file: {e}")
        return redirect('project_detail', pk=project.pk)

    imported_count = 0

    # 1. Native API Sentinel format
    if 'endpoints' in content and isinstance(content['endpoints'], list):
        for item in content['endpoints']:
            name = item.get('name') or 'Imported Endpoint'
            url = item.get('url') or ''
            if not url:
                continue
            Endpoint.objects.update_or_create(
                project=project,
                name=name,
                defaults={
                    'url': url,
                    'method': (item.get('method') or 'GET').upper(),
                    'headers_json': item.get('headers') or {},
                    'query_params_json': item.get('params') or {},
                    'body': item.get('body') or '',
                    'expected_status_code': item.get('expected_status_code') or 200,
                    'timeout_seconds': item.get('timeout_seconds') or 10,
                    'description': item.get('description') or '',
                }
            )
            imported_count += 1

    # 2. Postman Collection v2.1 format
    elif 'item' in content and isinstance(content['item'], list):
        for postman_item in content['item']:
            name = postman_item.get('name') or 'Imported Endpoint'
            req = postman_item.get('request', {})
            method = req.get('method', 'GET').upper()
            
            raw_url = ""
            url_obj = req.get('url', {})
            if isinstance(url_obj, str):
                raw_url = url_obj
            elif isinstance(url_obj, dict):
                raw_url = url_obj.get('raw', '')

            if not raw_url:
                continue

            # Extract headers
            headers = {}
            for h in req.get('header', []):
                if isinstance(h, dict) and h.get('key'):
                    headers[h['key']] = h.get('value', '')

            body_str = ""
            body_obj = req.get('body', {})
            if isinstance(body_obj, dict):
                body_str = body_obj.get('raw', '')

            Endpoint.objects.update_or_create(
                project=project,
                name=name,
                defaults={
                    'url': raw_url,
                    'method': method,
                    'headers_json': headers,
                    'body': body_str,
                    'expected_status_code': 200,
                }
            )
            imported_count += 1

    messages.success(request, f"Successfully imported {imported_count} endpoint(s) into project '{project.name}'.")
    return redirect('project_detail', pk=project.pk)
