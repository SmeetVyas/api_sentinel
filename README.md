# API Sentinel

> **A professional API Testing & Monitoring Platform** — built with Django 6, featuring a full-stack request builder, automated test suites, real-time uptime monitoring, custom admin dashboard, and enterprise-grade security.

---

## Table of Contents

1. [Overview & Features](#1-overview--features)  
2. [Architecture](#2-architecture)  
3. [Quick Start (Local Development)](#3-quick-start-local-development)  
4. [Environment Variables](#4-environment-variables)  
5. [Production Deployment](#5-production-deployment)  
6. [Database Backup & Recovery](#6-database-backup--recovery)  
7. [Running the Test Suite](#7-running-the-test-suite)  
8. [Demo Access](#8-demo-access)  
9. [Admin Dashboard](#9-admin-dashboard)  
10. [Security Architecture](#10-security-architecture)  
11. [Project Structure](#11-project-structure)  

---

## 1. Overview & Features

API Sentinel is a fully self-hosted API testing and monitoring platform. It gives development teams a central workspace to:

- **Build & execute HTTP requests** across all 7 methods (GET, POST, PUT, PATCH, DELETE, HEAD, OPTIONS) with authentication, headers, query params, and JSON/form-data bodies — all from an Postman-style in-browser request builder.
- **Write automated test cases** with rich assertion types (status code, JSON path, response time, header values, regex) and run complete test suites on demand or via schedule.
- **Monitor API endpoints** automatically at configurable intervals (1m → 24h) with uptime tracking, response-time telemetry, failure detection, and email alerts.
- **Track analytics** — total requests, success/failure rates, average latency, slowest endpoints, daily/weekly/monthly breakdowns — all computed from real database records.
- **Manage users securely** via a custom admin console with activation/deactivation controls, login history, audit logs, and system health indicators.

### Full Feature List

| Category | Features |
|---|---|
| **Authentication** | Register, Login, Logout, Forgot Password, Reset Password via Email, Email Verification, Remember Me, Change Password, Edit Profile, Password Strength Meter, Login History, Account Lockout (5 failed attempts), Audit Logging |
| **API Request Builder** | GET/POST/PUT/PATCH/DELETE/HEAD/OPTIONS, Custom Headers, Query Params, JSON Body, Form-Data Body, Bearer/Basic/API-Key Auth, Response Viewer (status, latency, size), Copy Response, Save to Project, Request History, Import/Export Collections (API Sentinel & Postman v2.1) |
| **Testing Engine** | Test Suites, Test Cases, Assertion Engine (status code, JSON path, response time, content-type, headers, body regex), Test Run History, Pass/Fail reporting, Regression Comparison, PDF & CSV Export |
| **Monitoring** | Endpoint Monitoring, Configurable Intervals (1m/5m/15m/30m/1h/6h/24h), Health Checks, Uptime %, Failure Detection, Email Alerts, In-App Notifications, Pause/Resume, Background Daemon Worker |
| **Analytics** | Total Requests, Success Rate, Failure Rate, Avg Response Time, Slowest Endpoints, Daily/Weekly/Monthly Stats, Real-time Charts |
| **Custom Admin** | KPI Dashboard, User Management (activate/deactivate/delete), Login History Telemetry, Audit Trail, System Health, Chart.js Analytics |
| **Demo Mode** | 1-click Demo Login, Isolated Demo Data, Safe Demo Reset, No Access to Real User Data |
| **UI/UX** | Professional SaaS Design, Light/Dark Mode, Responsive (desktop → mobile), Notification Bell, Loading States, Confirmation Dialogs, Empty States |
| **Security** | SSRF Guard (private IP blocking, cloud metadata blocking, multi-hop redirect validation), CSRF on all forms/AJAX, XSS protection, Rate Limiting, Secure Cookies, HSTS, User Tenant Isolation, Credential Encryption |

---

## 2. Architecture

```
api-sentinel/
├── apisentinel/          # Django project root (settings, urls, wsgi)
├── core/                 # Users, Projects, Profiles, Notifications, Audit Logs
├── endpoints/            # Endpoint model, Request Builder, Collections
├── testing_engine/       # Test Suites, Cases, Assertions, Runs, Reports
├── monitoring/           # Monitor Schedules, Health Check Logs, Management Commands
├── analytics/            # Analytics views and aggregation
├── services/             # Shared services: http_client, email_service, monitor_worker, crypto
├── templates/            # Jinja/Django HTML templates (auth, admin, monitoring, etc.)
├── static/               # CSS, JS, images
├── tests/                # Pytest test suite (72 tests)
├── .env.example          # Environment variable reference
├── requirements.txt      # Python dependencies
└── manage.py
```

**Tech Stack:**

| Layer | Technology |
|---|---|
| Backend | Python 3.13, Django 6.1 |
| Database | SQLite (dev) / PostgreSQL (production) |
| Static Files | WhiteNoise |
| Background Tasks | Python daemon thread (`services/monitor_worker.py`) |
| Email | Django SMTP backend (Gmail compatible) |
| Charts | Chart.js (CDN) |
| Testing | pytest + pytest-django |
| Security | SSRF Guard, Fernet encryption, bcrypt password hashing |

---

## 3. Quick Start (Local Development)

### Prerequisites

- Python 3.10+ (tested on 3.13)
- pip

### Windows

```powershell
# 1. Clone / extract the project
cd "C:\Users\YourName\Projects\api-sentinel"

# 2. Create a virtual environment
python -m venv .venv
.venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
copy .env.example .env
# Edit .env — at minimum set DJANGO_SECRET_KEY

# 5. Apply database migrations
python manage.py migrate

# 6. Create a superuser (admin access)
python manage.py createsuperuser

# 7. (Optional) Load demo data
python manage.py seed_demo_data

# 8. Start the development server
python manage.py runserver
```

### Linux / macOS

```bash
# 1. Clone / extract the project
cd ~/projects/api-sentinel

# 2. Create and activate virtualenv
python3 -m venv .venv
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env — at minimum set DJANGO_SECRET_KEY

# 5. Apply database migrations
python manage.py migrate

# 6. Create a superuser
python manage.py createsuperuser

# 7. (Optional) Load demo data
python manage.py seed_demo_data

# 8. Start the dev server
python manage.py runserver
```

Open **http://127.0.0.1:8000** in your browser.

### Starting the Background Monitor Worker

The monitor worker automatically runs API health checks in the background. Start it in a separate terminal:

```bash
python manage.py run_monitor --loop
```

Or using the daemon thread approach (auto-starts with the app in production via `AppConfig.ready()`).

---

## 4. Environment Variables

All configuration is handled via environment variables. See [`.env.example`](.env.example) for the full reference with descriptions.

| Variable | Required | Default | Description |
|---|---|---|---|
| `DJANGO_SECRET_KEY` | ✅ | — | Django cryptographic secret key |
| `DJANGO_DEBUG` | No | `True` | Debug mode (set `False` in production) |
| `DJANGO_ALLOWED_HOSTS` | No | `localhost` | Comma-separated allowed hostnames |
| `DATABASE_URL` | Production | `sqlite:///db.sqlite3` (local only) | PostgreSQL connection URL. **Required on Vercel** (or use Vercel Postgres/Neon `POSTGRES_URL`) |
| `DB_CONN_MAX_AGE` | No | `0` on Vercel / `600` locally | Database connection reuse in seconds |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | No | — | Comma-separated trusted HTTPS origins (Vercel domains are added automatically) |
| `FIELD_ENCRYPTION_KEY` | No | auto | Key for encrypting stored credentials |
| `EMAIL_BACKEND` | No | `console` | Email backend class |
| `EMAIL_HOST` | No | `smtp.gmail.com` | SMTP host |
| `EMAIL_PORT` | No | `587` | SMTP port |
| `EMAIL_USE_TLS` | No | `True` | Use STARTTLS |
| `EMAIL_HOST_USER` | No | — | SMTP username |
| `EMAIL_HOST_PASSWORD` | No | — | SMTP password / app password |
| `DEFAULT_FROM_EMAIL` | No | — | Sender name and address |
| `SSRF_STRICT_MODE` | No | `True` | Block outbound requests to private IPs |
| `HTTP_CLIENT_TIMEOUT` | No | `15` | Outbound request timeout (seconds) |
| `DJANGO_SECURE_SSL_REDIRECT` | No | `False` | Force HTTPS redirect |
| `SESSION_COOKIE_AGE` | No | `3600` | Session lifetime (seconds) |
| `LOG_LEVEL` | No | `INFO` | Logging verbosity |

---

## 5. Production Deployment

### PostgreSQL Setup

```bash
# Install psycopg2
pip install psycopg2-binary

# Set DATABASE_URL
DATABASE_URL=postgres://sentinel_user:strongpassword@localhost:5432/apisentinel_db
```

### Collect Static Files

```bash
python manage.py collectstatic --noinput
```

WhiteNoise serves static files directly from Django — no separate Nginx static config needed for most deployments.

### Gunicorn

```bash
pip install gunicorn
gunicorn apisentinel.wsgi:application --workers 4 --bind 0.0.0.0:8000
```

### Production `.env` Checklist

```dotenv
DJANGO_DEBUG=False
DJANGO_SECRET_KEY=<strong-random-key>
DJANGO_ALLOWED_HOSTS=yourdomain.com,www.yourdomain.com
DATABASE_URL=postgres://user:password@host:5432/dbname
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_HOST_USER=your@email.com
EMAIL_HOST_PASSWORD=your-app-password
DJANGO_SECURE_SSL_REDIRECT=True
DJANGO_SESSION_COOKIE_SECURE=True
DJANGO_CSRF_COOKIE_SECURE=True
```

### Vercel Deployment

Vercel's serverless filesystem is read-only (`/tmp` is ephemeral and not shared between invocations), so **SQLite cannot be used in production**. API Sentinel automatically requires a PostgreSQL database whenever it detects Vercel (`VERCEL=1` / `VERCEL_ENV`); otherwise it keeps using local SQLite for development. If no PostgreSQL URL is configured on Vercel, startup fails with a clear configuration error instead of a database `OperationalError`.

#### 1. Create a PostgreSQL database

Use any managed PostgreSQL provider (Neon, Vercel Postgres/Marketplace, Supabase, etc.). If you attach Vercel Postgres or Neon through the Vercel Marketplace, Vercel injects `POSTGRES_URL` automatically and no manual `DATABASE_URL` is needed.

#### 2. Configure Vercel Environment Variables

In **Vercel → Project → Settings → Environment Variables** (Production and Preview), add:

| Variable | Required | Example / Notes |
|---|---|---|
| `DATABASE_URL` | Yes (unless `POSTGRES_URL` is provided) | `postgresql://USER:PASSWORD@HOST:5432/DB_NAME?sslmode=require` — use the pooled connection string at runtime |
| `DJANGO_SECRET_KEY` | Yes | Long random string; generate with `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"` |
| `DJANGO_DEBUG` | Recommended | `False` (defaults to `False` on Vercel when omitted) |
| `DJANGO_ALLOWED_HOSTS` | Recommended | `api-sentinel-gjfd.vercel.app` (Vercel deployment/preview hostnames are appended automatically) |
| `FIELD_ENCRYPTION_KEY` | Recommended | Stable 32+ character key used to encrypt stored API credentials; changing it makes existing stored secrets unreadable |
| `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | Optional | Only needed to send real verification/reset emails |

`POSTGRES_URL`, `POSTGRES_URL_NON_POOLING` and `DATABASE_URL_UNPOOLED` are also recognized as fallbacks. Any stale `sqlite://` value is ignored on Vercel. TLS (`sslmode=require`) is enforced automatically for PostgreSQL when not already present in the URL, and `SECURE_PROXY_SSL_HEADER`/`CSRF_TRUSTED_ORIGINS` are configured for Vercel's HTTPS proxy.

#### 3. Apply database migrations

Run migrations once against the production database from your machine (use the non-pooling/direct connection URL for migrations):

```bash
DATABASE_URL="postgresql://USER:PASSWORD@HOST:5432/DB_NAME?sslmode=require" python manage.py migrate --noinput
```

#### 4. Deploy

Push to `main` (Vercel auto-deploys) or run `vercel --prod` from the Vercel CLI. Static files are served by WhiteNoise from the bundled `static/` directory on Vercel, so no `collectstatic` step is required there.

> Never commit `.env` or paste real credentials into source files. Configure secrets only in the Vercel dashboard.

### Docker (Optional)

```dockerfile
FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
RUN python manage.py collectstatic --noinput
CMD ["gunicorn", "apisentinel.wsgi:application", "--bind", "0.0.0.0:8000"]
```

---

## 6. Database Backup & Recovery

### SQLite (Development)

```bash
# Backup
cp db.sqlite3 db.sqlite3.backup-$(date +%Y%m%d)

# Restore
cp db.sqlite3.backup-20261101 db.sqlite3
```

### PostgreSQL (Production)

```bash
# Full backup
pg_dump -U sentinel_user -d apisentinel_db -F c -f backup_$(date +%Y%m%d).dump

# Restore
pg_restore -U sentinel_user -d apisentinel_db -F c backup_20261101.dump
```

### Django Fixtures (Portable)

```bash
# Export all data
python manage.py dumpdata --natural-foreign --natural-primary -o backup.json.gz

# Import
python manage.py loaddata backup.json.gz
```

---

## 7. Running the Test Suite

```bash
# Run all tests
python -m pytest tests/

# Run with verbose output
python -m pytest tests/ -v

# Run a specific test module
python -m pytest tests/test_auth_system.py -v

# Run a specific test case
python -m pytest tests/test_auth_system.py::TestAuthenticationSystem::test_login_success_and_history -v
```

### Test Coverage Summary

| Module | Tests | Status |
|---|---|---|
| `test_auth_system.py` | 8 | ✅ All Pass |
| `test_demo_system.py` | 4 | ✅ All Pass |
| `test_admin_system.py` | 4 | ✅ All Pass |
| `test_request_builder_system.py` | 5 | ✅ All Pass |
| `test_notifications_system.py` | 3 | ✅ All Pass |
| `test_monitoring.py` | 3 | ✅ All Pass |
| `test_projects.py` | 3 | ✅ All Pass |
| `test_reports.py` | 3 | ✅ All Pass |
| `test_test_engine.py` | 3 | ✅ All Pass |
| `test_assertion_engine.py` | 10 | ✅ All Pass |
| `test_crypto_service.py` | 4 | ✅ All Pass |
| `test_http_client.py` | 4 | ✅ All Pass |
| `test_ssrf_guard.py` | 15 | ✅ All Pass |
| `test_endpoints.py` | 3 | ✅ All Pass |
| **Total** | **72** | **✅ All Pass** |

> **Note**: Tests use an isolated in-memory SQLite database. All mocked external HTTP calls use `unittest.mock.patch`. No real API requests are made during testing.

---

## 8. Demo Access

API Sentinel ships with a one-click demo mode.

### Try the Demo

1. Navigate to the **Login** page (`/login/`).
2. Click **"Try Public Demo"**.
3. You are automatically logged in as the demo user with pre-populated sample data.

### Demo Credentials (manual login)

| Field | Value |
|---|---|
| Username | `demo_user` |
| Password | `SentinelPass2026!` |

### Demo Limitations

The demo account **cannot**:
- Access the Platform Admin dashboard (`/platform-admin/`)
- View or modify other users' data
- Delete or export real user records
- Change system-wide configuration

### Reset Demo Data

On the demo user's Profile page, click **"Reset Demo Data"** to restore all sample projects, endpoints, test suites, and monitor schedules to their initial state.

---

## 9. Admin Dashboard

### Custom Platform Admin

URL: `/platform-admin/`  
Access: **Superusers and Staff users only**

Features:
- 📊 KPI cards: Total users, Active users, Total requests, Total projects, Total monitors
- 📈 Registration trend chart (Chart.js, last 30 days)
- 👥 User management table: search, filter, activate/deactivate, delete
- 🕵️ Login history telemetry per user
- 📋 Audit trail log
- 🏥 System health indicators

### Django Built-in Admin

URL: `/admin/`  
Access: Superusers only  

All models are registered and accessible via Django's standard admin interface.

### Creating an Admin User

```bash
python manage.py createsuperuser
# Follow prompts to set username, email, and password
```

---

## 10. Security Architecture

### SSRF Protection

All outbound HTTP requests pass through `services/http_client.py` → `services/ssrf_guard.py`:

- Resolves hostnames to IP addresses before making requests
- Blocks **RFC 1918 private ranges** (10.x, 172.16-31.x, 192.168.x)
- Blocks **loopback** (127.x, ::1) and **link-local** (169.254.x) addresses
- Blocks **cloud metadata** endpoints (169.254.169.254, metadata.google.internal, 100.100.100.200)
- Validates all redirect hops (up to 5) using `urllib.parse.urljoin` to prevent open redirect bypass
- Blocks non-HTTP(S) schemes: `file://`, `ftp://`, `gopher://`, etc.
- Blocks internal domain suffixes: `.local`, `.internal`, `.corp`, `.intranet`

### Authentication Security

- Passwords hashed with Django's PBKDF2-SHA256 (default) or bcrypt
- Account lockout after **5 consecutive failed login attempts** (30-minute auto-unlock)
- Login history recorded for every attempt (success + failure) with IP and user-agent
- Session tokens invalidated on logout and password change
- Secure `HttpOnly`, `SameSite=Lax` cookies in production

### Data Isolation

Every database query on user-owned resources is filtered by `request.user` or `project.owner`. Cross-user data access is impossible at the ORM level.

---

## 11. Project Structure

```
api-sentinel/
├── analytics/                  # Analytics views, URL routing, aggregation helpers
├── apisentinel/
│   ├── settings.py             # Central Django settings (env-driven)
│   ├── urls.py                 # Root URL dispatcher + error handlers
│   └── wsgi.py
├── core/
│   ├── models.py               # Project, UserProfile, LoginHistory, Notification, AuditLog
│   ├── views.py                # Auth flows, Notifications, Custom Admin, Error pages
│   ├── forms.py                # Login, Registration, Profile, Password forms
│   ├── urls.py                 # Auth, profile, notifications, admin URLs
│   ├── context_processors.py   # Global template context (unread count, demo flag)
│   └── admin.py                # Django admin registration
├── endpoints/
│   ├── models.py               # Endpoint, SecureCredential, RequestBuilderHistory
│   ├── views.py                # Request Builder execution, Collection import/export
│   └── urls.py
├── monitoring/
│   ├── models.py               # MonitorSchedule, MonitorCheckLog
│   ├── views.py                # Monitor CRUD, manual trigger, dashboard
│   └── management/commands/run_monitor.py
├── testing_engine/
│   ├── models.py               # TestSuite, TestCase, Assertion, TestRun, TestResult
│   ├── views.py                # Suite/Case management, Test execution, Reports
│   └── assertion_engine.py    # Assertion evaluation logic
├── services/
│   ├── http_client.py          # Outbound HTTP client with SSRF validation
│   ├── ssrf_guard.py           # IP blocking, scheme validation, redirect checks
│   ├── email_service.py        # HTML + plaintext multi-alternative email sender
│   ├── monitor_worker.py       # Background daemon thread for automatic checks
│   └── crypto_service.py       # Fernet-based field encryption/decryption
├── static/
│   ├── css/style.css           # Global styles, dark mode, responsive layout
│   └── js/
│       ├── app.js              # Mobile nav, modal backdrop, global UI
│       └── request_builder.js  # Auth tabs, body tabs, history drawer, save modal
├── templates/
│   ├── base.html               # Master layout (notification bell, mobile nav)
│   ├── auth/                   # Login, Register, Forgot/Reset Password, Profile
│   ├── admin/                  # Custom admin dashboard, user delete confirm
│   ├── emails/                 # HTML email templates (welcome, verify, reset, alert)
│   ├── notifications/          # Notification center
│   ├── endpoints/              # Request builder, endpoint forms
│   ├── projects/               # Project list, detail (export/import)
│   ├── monitoring/             # Monitor dashboard, schedule forms
│   └── 400.html / 403.html / 404.html / 500.html
├── tests/                      # 72 pytest test cases across 14 modules
├── .env.example                # Environment variable reference
├── requirements.txt
└── manage.py
```

---

*Developed by **Smeet Vyas**.*  
*API Sentinel — Professional API Testing & Monitoring Platform.*
"# api_sentinel" 
