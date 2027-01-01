"""
Django settings for API Sentinel.

API Sentinel is an API testing, monitoring, and quality assurance platform.
Designed with security, SSRF hardening, and developer ergonomics in mind.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv
import dj_database_url
from django.core.exceptions import ImproperlyConfigured

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# Load environment variables from .env file
load_dotenv(BASE_DIR / '.env')

# Vercel sets VERCEL=1 / VERCEL_ENV during both build and runtime
IS_VERCEL = bool(os.getenv('VERCEL') or os.getenv('VERCEL_ENV'))

# Security settings
SECRET_KEY = (os.getenv('DJANGO_SECRET_KEY') or '').strip()
if not SECRET_KEY:
    if IS_VERCEL:
        raise ImproperlyConfigured(
            "DJANGO_SECRET_KEY is not set. Configure it in your Vercel project's "
            "Environment Variables before deploying."
        )
    SECRET_KEY = 'django-insecure-api-sentinel-fallback-dev-key-for-local-use'

_debug_env = os.getenv('DJANGO_DEBUG')
if _debug_env is None:
    DEBUG = not IS_VERCEL
else:
    DEBUG = _debug_env.strip().lower() in ('true', '1', 'yes')

ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1,testserver,*').split(',')
    if host.strip()
]


def _vercel_hostnames():
    hostnames = []
    for var_name in ('VERCEL_URL', 'VERCEL_BRANCH_URL', 'VERCEL_PROJECT_PRODUCTION_URL'):
        host = (os.getenv(var_name) or '').strip()
        if '://' in host:
            host = host.split('://', 1)[1]
        host = host.strip('/')
        if host:
            hostnames.append(host)
    return hostnames


if IS_VERCEL:
    # Keep Vercel deployment/preview hostnames allowed even when DJANGO_ALLOWED_HOSTS is restricted
    for _vercel_hostname in _vercel_hostnames():
        if _vercel_hostname not in ALLOWED_HOSTS:
            ALLOWED_HOSTS.append(_vercel_hostname)

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    # API Sentinel Platform Apps
    'core.apps.CoreConfig',
    'endpoints.apps.EndpointsConfig',
    'testing_engine.apps.TestingEngineConfig',
    'monitoring.apps.MonitoringConfig',
    'analytics.apps.AnalyticsConfig',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'apisentinel.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'core.context_processors.global_project_context',
                'core.context_processors.global_platform_context',
            ],
        },
    },
]

WSGI_APPLICATION = 'apisentinel.wsgi.application'
ASGI_APPLICATION = 'apisentinel.asgi.application'

# Database
# Local development uses SQLite by default. Vercel's serverless filesystem is
# read-only (/tmp is ephemeral), so production requires a persistent PostgreSQL
# database supplied through environment variables.
def _resolve_database_url():
    for name in (
        'DATABASE_URL',
        'POSTGRES_URL',
        'POSTGRES_URL_NON_POOLING',
        'DATABASE_URL_UNPOOLED',
        'POSTGRES_PRISMA_URL',
    ):
        value = (os.getenv(name) or '').strip().strip('"').strip("'")
        if not value:
            continue
        if IS_VERCEL and value.lower().startswith('sqlite'):
            # SQLite cannot work on Vercel; skip stale sqlite values and keep looking
            continue
        return name, value
    return None, ''


_DB_ENV_NAME, _DATABASE_URL = _resolve_database_url()

if _DATABASE_URL:
    _conn_max_age = int(os.getenv('DB_CONN_MAX_AGE', '0' if IS_VERCEL else '600'))
    DATABASES = {
        'default': dj_database_url.parse(
            _DATABASE_URL,
            conn_max_age=_conn_max_age,
            conn_health_checks=_conn_max_age > 0,
        )
    }
    if IS_VERCEL and DATABASES['default']['ENGINE'].endswith(('postgresql', 'postgres')):
        DATABASES['default'].setdefault('OPTIONS', {}).setdefault('sslmode', 'require')
elif IS_VERCEL:
    raise ImproperlyConfigured(
        "No PostgreSQL database is configured for Vercel. SQLite cannot persist on "
        "Vercel's read-only serverless filesystem. Set DATABASE_URL (or POSTGRES_URL) "
        "to your PostgreSQL connection string in Vercel's Environment Variables."
    )
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
        }
    }

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 8},
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Authentication Redirection
LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'dashboard'
LOGOUT_REDIRECT_URL = 'login'

# Session Management
SESSION_COOKIE_AGE = int(os.getenv('SESSION_COOKIE_AGE', '1209600'))  # 2 weeks default
SESSION_EXPIRE_AT_BROWSER_CLOSE = False
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = False  # Allows frontend JavaScript to read token for AJAX
X_FRAME_OPTIONS = 'DENY'

# Vercel terminates TLS at its proxy and forwards the original scheme
if IS_VERCEL:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv('DJANGO_CSRF_TRUSTED_ORIGINS', '').split(',')
    if origin.strip()
]
if IS_VERCEL:
    for _vercel_hostname in _vercel_hostnames():
        _origin = f"https://{_vercel_hostname}"
        if _origin not in CSRF_TRUSTED_ORIGINS:
            CSRF_TRUSTED_ORIGINS.append(_origin)

# Security Headers (Production)
if not DEBUG:
    SECURE_BROWSER_XSS_FILTER = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    _ssl_redirect_env = os.getenv('DJANGO_SECURE_SSL_REDIRECT')
    _ssl_redirect = (
        IS_VERCEL
        if _ssl_redirect_env is None
        else _ssl_redirect_env.strip().lower() in ('true', '1')
    )
    if _ssl_redirect:
        SECURE_SSL_REDIRECT = True
        SESSION_COOKIE_SECURE = True
        CSRF_COOKIE_SECURE = True
        SECURE_HSTS_SECONDS = 31536000
        SECURE_HSTS_INCLUDE_SUBDOMAINS = True
        SECURE_HSTS_PRELOAD = True

# Internationalization
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

# Static files (CSS, JavaScript, Images)
STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
# Use WhiteNoise's hashed/compressed storage for collectstatic and once a manifest
# exists; fall back to plain storage in dev/tests where collectstatic has not been run.
_STATICFILES_BACKEND = 'django.contrib.staticfiles.storage.StaticFilesStorage'
if 'collectstatic' in sys.argv or (STATIC_ROOT / 'staticfiles.json').exists():
    _STATICFILES_BACKEND = 'whitenoise.storage.CompressedManifestStaticFilesStorage'
STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': _STATICFILES_BACKEND,
    },
}
WHITENOISE_MANIFEST_STRICT = False
# Vercel's bundle has no collectstatic output; serve static files from finders so
# CSS/JS still load when DEBUG=False.
WHITENOISE_USE_FINDERS = IS_VERCEL

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# API Sentinel Specific Security & Request Execution Settings
FIELD_ENCRYPTION_KEY = os.getenv('FIELD_ENCRYPTION_KEY', '')
SSRF_STRICT_MODE = os.getenv('SSRF_STRICT_MODE', 'True').lower() in ('true', '1')
HTTP_CLIENT_TIMEOUT = int(os.getenv('HTTP_CLIENT_TIMEOUT', '10'))
HTTP_MAX_RESPONSE_BYTES = int(os.getenv('HTTP_MAX_RESPONSE_BYTES', '1048576')) # 1MB limit

# Email Backend Settings
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')

if EMAIL_HOST_USER:
    EMAIL_BACKEND = os.getenv('EMAIL_BACKEND', 'django.core.mail.backends.smtp.EmailBackend')
else:
    EMAIL_BACKEND = os.getenv('EMAIL_BACKEND', 'django.core.mail.backends.console.EmailBackend')

EMAIL_HOST = os.getenv('EMAIL_HOST', 'smtp.gmail.com')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '587'))
EMAIL_USE_TLS = os.getenv('EMAIL_USE_TLS', 'True').lower() in ('true', '1', 'yes')
EMAIL_USE_SSL = os.getenv('EMAIL_USE_SSL', 'False').lower() in ('true', '1', 'yes')
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', 'API Sentinel <alerts@apisentinel.dev>')

# Structured Logging
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '[{asctime}] {levelname} [{name}] {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': os.getenv('LOG_LEVEL', 'INFO'),
    },
}
