/**
 * API Sentinel — Interactive Request Builder Engine
 * Enables live testing of public APIs with pre-flight SSRF protection,
 * multi-scheme auth (Bearer, Basic, API Key), form-data/JSON body builders,
 * history reloading, and project endpoint saving.
 */

document.addEventListener('DOMContentLoaded', function () {
  const sendBtn = document.getElementById('rbSendBtn');
  const methodSelect = document.getElementById('rbMethod');
  const urlInput = document.getElementById('rbUrl');
  const bodyInput = document.getElementById('rbBody');
  const formatJsonBtn = document.getElementById('rbFormatJsonBtn');
  const authTypeSelect = document.getElementById('rbAuthType');

  // Response UI elements
  const respEmptyState = document.getElementById('respEmptyState');
  const respLoadingState = document.getElementById('respLoadingState');
  const respContainer = document.getElementById('respContainer');
  const respStatusBadge = document.getElementById('respStatusBadge');
  const respLatencyBadge = document.getElementById('respLatencyBadge');
  const respSizeBadge = document.getElementById('respSizeBadge');
  const respBodyViewer = document.getElementById('respBodyViewer');
  const respHeadersViewer = document.getElementById('respHeadersViewer');
  const copyRespBtn = document.getElementById('copyRespBtn');

  // Modal elements
  const saveModal = document.getElementById('saveEndpointModal');
  const saveModalBtn = document.getElementById('rbSaveEndpointModalBtn');
  const modalSaveConfirmBtn = document.getElementById('modalSaveConfirmBtn');
  const modalProjectSelect = document.getElementById('modalProjectSelect');
  const modalEndpointName = document.getElementById('modalEndpointName');
  const modalExpectedStatus = document.getElementById('modalExpectedStatus');

  const historyModal = document.getElementById('historyModal');
  const openHistoryBtn = document.getElementById('rbOpenHistoryBtn');

  // CSRF token helper
  function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
      const cookies = document.cookie.split(';');
      for (let i = 0; i < cookies.length; i++) {
        const cookie = cookies[i].trim();
        if (cookie.substring(0, name.length + 1) === (name + '=')) {
          cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
          break;
        }
      }
    }
    return cookieValue;
  }

  // Auth Type Toggle
  if (authTypeSelect) {
    authTypeSelect.addEventListener('change', function () {
      const val = this.value;
      const bearerSec = document.getElementById('authBearerSection');
      const basicSec = document.getElementById('authBasicSection');
      const apiKeySec = document.getElementById('authApiKeySection');

      if (bearerSec) bearerSec.style.display = (val === 'BEARER') ? 'block' : 'none';
      if (basicSec) basicSec.style.display = (val === 'BASIC') ? 'block' : 'none';
      if (apiKeySec) apiKeySec.style.display = (val === 'API_KEY') ? 'block' : 'none';
    });
  }

  // Body Type Radio Toggle
  document.querySelectorAll('input[name="bodyType"]').forEach(radio => {
    radio.addEventListener('change', function () {
      const val = this.value;
      const textSec = document.getElementById('bodyTextSection');
      const formSec = document.getElementById('bodyFormSection');
      const formatBtn = document.getElementById('rbFormatJsonBtn');

      if (val === 'none') {
        if (textSec) textSec.style.display = 'none';
        if (formSec) formSec.style.display = 'none';
        if (formatBtn) formatBtn.style.display = 'none';
      } else if (val === 'formdata') {
        if (textSec) textSec.style.display = 'none';
        if (formSec) formSec.style.display = 'block';
        if (formatBtn) formatBtn.style.display = 'none';
      } else {
        if (textSec) textSec.style.display = 'block';
        if (formSec) formSec.style.display = 'none';
        if (formatBtn) formatBtn.style.display = (val === 'json') ? 'block' : 'none';
      }
    });
  });

  // Format JSON button handler
  if (formatJsonBtn && bodyInput) {
    formatJsonBtn.addEventListener('click', function () {
      try {
        const raw = bodyInput.value.trim();
        if (!raw) return;
        const parsed = JSON.parse(raw);
        bodyInput.value = JSON.stringify(parsed, null, 2);
      } catch (err) {
        alert('Invalid JSON syntax: ' + err.message);
      }
    });
  }

  // Key-Value Rows Management (DOM-built to avoid injecting untrusted values as HTML)
  window.addKeyValueRow = function (containerId, key = '', val = '') {
    const container = document.getElementById(containerId);
    if (!container) return;
    const row = document.createElement('div');
    row.className = 'key-value-row';
    row.style.cssText = 'display: flex; gap: 8px; margin-bottom: 8px; align-items: center;';

    const keyInput = document.createElement('input');
    keyInput.type = 'text';
    keyInput.className = 'form-input row-key font-mono';
    keyInput.placeholder = 'Key';
    keyInput.value = key;
    keyInput.style.flex = '1';

    const valInput = document.createElement('input');
    valInput.type = 'text';
    valInput.className = 'form-input row-val font-mono';
    valInput.placeholder = 'Value';
    valInput.value = val;
    valInput.style.flex = '2';

    const removeBtn = document.createElement('button');
    removeBtn.type = 'button';
    removeBtn.className = 'btn btn-secondary btn-sm';
    removeBtn.title = 'Remove';
    removeBtn.textContent = '✕';
    removeBtn.addEventListener('click', function () { row.remove(); });

    row.appendChild(keyInput);
    row.appendChild(valInput);
    row.appendChild(removeBtn);
    container.appendChild(row);
  };

  function collectKeyValues(containerId) {
    const container = document.getElementById(containerId);
    const result = {};
    if (!container) return result;
    const rows = container.querySelectorAll('.key-value-row');
    rows.forEach(r => {
      const k = r.querySelector('.row-key').value.trim();
      const v = r.querySelector('.row-val').value.trim();
      if (k) result[k] = v;
    });
    return result;
  }

  // Collect Auth Data
  function collectAuthData() {
    if (!authTypeSelect) return { type: 'NONE' };
    const type = authTypeSelect.value;
    if (type === 'BEARER') {
      return {
        type: 'BEARER',
        token: (document.getElementById('rbBearerToken')?.value || '').trim()
      };
    } else if (type === 'BASIC') {
      return {
        type: 'BASIC',
        username: (document.getElementById('rbBasicUsername')?.value || '').trim(),
        password: (document.getElementById('rbBasicPassword')?.value || '')
      };
    } else if (type === 'API_KEY') {
      return {
        type: 'API_KEY',
        key_name: (document.getElementById('rbApiKeyName')?.value || '').trim(),
        key_value: (document.getElementById('rbApiKeyValue')?.value || '').trim(),
        add_to: document.getElementById('rbApiKeyAddTo')?.value || 'header'
      };
    }
    return { type: 'NONE' };
  }

  // Send Outbound Request
  if (sendBtn) {
    sendBtn.addEventListener('click', async function () {
      const url = (urlInput.value || '').trim();
      if (!url) {
        alert('Please enter a target URL.');
        urlInput.focus();
        return;
      }

      const method = methodSelect.value;
      const headers = collectKeyValues('headersContainer');
      const params = collectKeyValues('paramsContainer');
      const auth = collectAuthData();

      const bodyTypeRadio = document.querySelector('input[name="bodyType"]:checked');
      const bodyType = bodyTypeRadio ? bodyTypeRadio.value : 'none';

      let bodyData = "";
      if (bodyType === 'formdata') {
        bodyData = collectKeyValues('formDataContainer');
      } else if (bodyType !== 'none') {
        bodyData = bodyInput ? bodyInput.value : '';
      }

      // Update UI to loading
      respEmptyState.style.display = 'none';
      respContainer.style.display = 'none';
      respLoadingState.style.display = 'block';
      sendBtn.disabled = true;
      sendBtn.innerHTML = `Sending...`;

      try {
        const csrftoken = getCookie('csrftoken') || '';
        const resp = await fetch('/endpoints/builder/send/', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': csrftoken,
          },
          body: JSON.stringify({
            url: url,
            method: method,
            headers: headers,
            params: params,
            auth: auth,
            body_type: bodyType,
            body: bodyData,
          })
        });

        const data = await resp.json();
        renderResponse(data);
      } catch (err) {
        renderResponse({
          error: 'Client Network Error: Failed to contact API Sentinel execution engine. (' + err.message + ')',
          status_code: null,
          elapsed_ms: 0,
          headers: {},
          body: '',
        });
      } finally {
        respLoadingState.style.display = 'none';
        sendBtn.disabled = false;
        sendBtn.innerHTML = `Send`;
      }
    });
  }

  function renderResponse(res) {
    respContainer.style.display = 'block';

    if (res.error) {
      respStatusBadge.className = 'badge-status badge-failed';
      respStatusBadge.textContent = 'ERROR / BLOCKED';
      respLatencyBadge.textContent = `${res.elapsed_ms || 0}ms`;
      respSizeBadge.textContent = '0 B';
      respBodyViewer.textContent = res.error;
      respHeadersViewer.textContent = JSON.stringify(res.headers || {}, null, 2);
      return;
    }

    const statusCode = res.status_code || 0;
    const isSuccess = statusCode >= 200 && statusCode < 400;
    respStatusBadge.className = isSuccess ? 'badge-status badge-passed' : 'badge-status badge-failed';
    respStatusBadge.textContent = `${statusCode} ${getStatusText(statusCode)}`;

    respLatencyBadge.textContent = `${res.elapsed_ms}ms`;
    respSizeBadge.textContent = formatBytes(res.size_bytes || 0);

    // Formatted Body
    if (res.is_json && res.parsed_json !== null && res.parsed_json !== undefined) {
      respBodyViewer.textContent = JSON.stringify(res.parsed_json, null, 2);
    } else {
      respBodyViewer.textContent = res.body || '(Empty Response Body)';
    }

    // Headers
    respHeadersViewer.textContent = JSON.stringify(res.headers || {}, null, 2);

    // Copy Response Handler
    if (copyRespBtn) {
      copyRespBtn.onclick = function () {
        window.copyToClipboard(respBodyViewer.textContent, copyRespBtn);
      };
    }
  }

  // Modals management
  window.closeSaveModal = function () {
    if (saveModal) saveModal.style.display = 'none';
  };

  window.closeHistoryModal = function () {
    if (historyModal) historyModal.style.display = 'none';
  };

  if (saveModalBtn) {
    saveModalBtn.addEventListener('click', function () {
      if (saveModal) {
        saveModal.style.display = 'flex';
        if (modalEndpointName && !modalEndpointName.value) {
          modalEndpointName.value = `${methodSelect.value} ${urlInput.value.split('/').pop() || 'Endpoint'}`;
        }
      }
    });
  }

  if (openHistoryBtn) {
    openHistoryBtn.addEventListener('click', function () {
      if (historyModal) historyModal.style.display = 'flex';
    });
  }

  // Save Endpoint via Modal
  if (modalSaveConfirmBtn) {
    modalSaveConfirmBtn.addEventListener('click', async function () {
      const projId = modalProjectSelect.value;
      const name = modalEndpointName.value.trim();
      const status = modalExpectedStatus.value;
      const url = urlInput.value.trim();
      const method = methodSelect.value;
      const headers = collectKeyValues('headersContainer');
      const params = collectKeyValues('paramsContainer');
      const body = bodyInput ? bodyInput.value : '';

      if (!name || !url) {
        alert('Please specify endpoint name and valid URL.');
        return;
      }

      modalSaveConfirmBtn.disabled = true;
      modalSaveConfirmBtn.textContent = 'Saving...';

      try {
        const csrftoken = getCookie('csrftoken') || '';
        const resp = await fetch('/endpoints/builder/save/', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': csrftoken,
          },
          body: JSON.stringify({
            project_id: projId,
            name: name,
            url: url,
            method: method,
            headers: headers,
            params: params,
            body: body,
            expected_status_code: status,
          })
        });

        const res = await resp.json();
        if (res.success) {
          alert(res.message);
          closeSaveModal();
        } else {
          alert('Error: ' + (res.error || 'Failed to save endpoint'));
        }
      } catch (e) {
        alert('Request failed: ' + e.message);
      } finally {
        modalSaveConfirmBtn.disabled = false;
        modalSaveConfirmBtn.textContent = 'Save Endpoint';
      }
    });
  }

  // Load Past History Record
  window.loadHistoryItem = async function (id) {
    try {
      const resp = await fetch(`/endpoints/builder/history/${id}/`);
      const item = await resp.json();

      urlInput.value = item.url;
      methodSelect.value = item.method;
      if (bodyInput) bodyInput.value = item.body || '';

      // Populate headers container
      const hContainer = document.getElementById('headersContainer');
      if (hContainer) {
        hContainer.innerHTML = '';
        const hdrs = item.headers || {};
        for (const [k, v] of Object.entries(hdrs)) {
          window.addKeyValueRow('headersContainer', k, v);
        }
      }

      // Populate params container
      const pContainer = document.getElementById('paramsContainer');
      if (pContainer) {
        pContainer.innerHTML = '';
        const prms = item.params || {};
        for (const [k, v] of Object.entries(prms)) {
          window.addKeyValueRow('paramsContainer', k, v);
        }
      }

      closeHistoryModal();
    } catch (e) {
      alert('Failed to load history record: ' + e.message);
    }
  };

  function formatBytes(bytes) {
    if (!bytes || bytes <= 0) return '0 B';
    const k = 1024;
    const sizes = ['B', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
  }

  function getStatusText(code) {
    const textMap = {
      200: 'OK', 201: 'Created', 204: 'No Content',
      301: 'Moved Permanently', 302: 'Found',
      400: 'Bad Request', 401: 'Unauthorized', 403: 'Forbidden', 404: 'Not Found', 405: 'Method Not Allowed',
      500: 'Internal Server Error', 502: 'Bad Gateway', 503: 'Service Unavailable', 504: 'Gateway Timeout'
    };
    return textMap[code] || '';
  }

  // Initialize tabs in builder
  if (window.initTabs) {
    window.initTabs('.rb-tabs-container');
    window.initTabs('.resp-tabs-container');
  }
});
