"""
Django settings for portal_ui project.
"""

from pathlib import Path
from django.core.exceptions import ImproperlyConfigured
import os
import dj_database_url
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


# ==========================================
# ENVIRONMENT HELPERS
# ==========================================

def env_bool(name, default=False):
    value = os.getenv(name)

    if value is None:
        return default

    value = value.strip().lower()

    if value in ("true", "1", "yes", "on"):
        return True

    if value in ("false", "0", "no", "off"):
        return False

    raise ImproperlyConfigured(
        f"Invalid boolean value for {name}"
    )


def env_list(name, default=""):
    return [
        value.strip()
        for value in os.getenv(name, default).split(",")
        if value.strip()
    ]


def env_int(name, default=0):
    try:
        return int(os.getenv(name, str(default)))
    except ValueError as exc:
        raise ImproperlyConfigured(
            f"Invalid integer value for {name}"
        ) from exc


# ==========================================
# SECURITY CONFIGURATION
# ==========================================

DEBUG = env_bool("DJANGO_DEBUG", False)

LOCAL_SECRET_KEY = "django-insecure-local-development-only"

SECRET_KEY = os.getenv("DJANGO_SECRET_KEY") or LOCAL_SECRET_KEY

if not DEBUG:
    if (
        SECRET_KEY == LOCAL_SECRET_KEY
        or SECRET_KEY.startswith("django-insecure-")
        or len(SECRET_KEY) < 50
        or len(set(SECRET_KEY)) < 5
    ):
        raise ImproperlyConfigured(
            "Set a strong DJANGO_SECRET_KEY for production"
        )


ALLOWED_HOSTS = env_list(
    "DJANGO_ALLOWED_HOSTS",
    "localhost,127.0.0.1" if DEBUG else ""
)

if not DEBUG:
    if not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS:
        raise ImproperlyConfigured(
            "Set explicit DJANGO_ALLOWED_HOSTS for production"
        )


CSRF_TRUSTED_ORIGINS = env_list(
    "DJANGO_CSRF_TRUSTED_ORIGINS"
)


# ==========================================
# APPLICATIONS
# ==========================================

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    'preparation_ab',
    'django_recaptcha',
]


# ==========================================
# RECAPTCHA CONFIGURATION
# ==========================================

RECAPTCHA_PUBLIC_KEY = os.getenv(
    "RECAPTCHA_PUBLIC_KEY", ""
)

RECAPTCHA_PRIVATE_KEY = os.getenv(
    "RECAPTCHA_PRIVATE_KEY", ""
)

RECAPTCHA_TESTING = DEBUG

SILENCED_SYSTEM_CHECKS = (
    ['django_recaptcha.recaptcha_test_key_error']
    if DEBUG else []
)

if not DEBUG:
    if not RECAPTCHA_PUBLIC_KEY or not RECAPTCHA_PRIVATE_KEY:
        raise ImproperlyConfigured(
            "Configure reCAPTCHA keys for production"
        )


# ==========================================
# MIDDLEWARE
# ==========================================

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'preparation_ab.middleware.EmailVerificationMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]


ROOT_URLCONF = 'portal_ui.urls'


# ==========================================
# TEMPLATES
# ==========================================

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]


WSGI_APPLICATION = 'portal_ui.wsgi.application'


# ==========================================
# DATABASE CONFIGURATION
# ==========================================

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

if not DEBUG and not DATABASE_URL:
    raise ImproperlyConfigured(
        "DATABASE_URL is required for production"
    )

DATABASES = {
    'default': dj_database_url.parse(
        DATABASE_URL or f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=0 if DEBUG else 600,
        conn_health_checks=True,
    )
}

if not DEBUG:
    if DATABASES['default']['ENGINE'] != 'django.db.backends.postgresql':
        raise ImproperlyConfigured(
            "Production requires a PostgreSQL database"
        )


# ==========================================
# CACHE CONFIGURATION
# ==========================================

REDIS_URL = os.getenv("REDIS_URL", "").strip()

if not DEBUG and not REDIS_URL:
    raise ImproperlyConfigured(
        "REDIS_URL is required for production rate limiting"
    )

if REDIS_URL:
    if not REDIS_URL.startswith(("redis://", "rediss://")):
        raise ImproperlyConfigured(
            "REDIS_URL must use redis:// or rediss://"
        )

    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': REDIS_URL,
            'KEY_PREFIX': 'placementhub',
            'TIMEOUT': 300,
            'OPTIONS': {
                'socket_connect_timeout': 5,
                'socket_timeout': 5,
            },
        }
    }

else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'placementhub-local-cache',
            'KEY_PREFIX': 'placementhub',
            'TIMEOUT': 300,
        }
    }


# ==========================================
# CUSTOM USER MODEL
# ==========================================

AUTH_USER_MODEL = 'preparation_ab.CustomUser'


# ==========================================
# AUTHENTICATION REDIRECTS
# ==========================================

LOGIN_URL = '/login/'
LOGIN_REDIRECT_URL = '/dashboard/'
LOGOUT_REDIRECT_URL = '/login/'


# ==========================================
# PASSWORD VALIDATION
# ==========================================

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'
    },
]


# ==========================================
# INTERNATIONALIZATION
# ==========================================

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Kolkata'

USE_I18N = True
USE_TZ = True


# ==========================================
# STATIC FILES
# ==========================================

STATIC_URL = '/static/'

STATICFILES_DIRS = [
    BASE_DIR / 'static'
]

STATIC_ROOT = BASE_DIR / 'staticfiles'

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}


# ==========================================
# MEDIA FILES
# ==========================================

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Private cloud storage for resumes and interview recordings.
SUPABASE_STORAGE_ENABLED = env_bool(
    "SUPABASE_STORAGE_ENABLED", False
)

STORAGES["private_media"] = {
    "BACKEND": "preparation_ab.hybrid_storage.HybridPrivateStorage",
}

if SUPABASE_STORAGE_ENABLED:
    storage_variables = {
        "endpoint_url": "SUPABASE_S3_ENDPOINT",
        "region_name": "SUPABASE_S3_REGION",
        "bucket_name": "SUPABASE_S3_BUCKET",
        "access_key": "SUPABASE_S3_ACCESS_KEY",
        "secret_key": "SUPABASE_S3_SECRET_KEY",
    }

    storage_options = {}

    for option, variable in storage_variables.items():
        value = os.getenv(variable)

        if not value:
            raise ImproperlyConfigured(
                f"Missing required storage setting: {variable}"
            )

        storage_options[option] = value

    STORAGES["supabase"] = {
        "BACKEND": "preparation_ab.cloud_storage.PrivateCloudStorage",
        "OPTIONS": storage_options,
    }



DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# ==========================================
# GMAIL SMTP EMAIL CONFIGURATION
# ==========================================

# Configurable email delivery backend.
EMAIL_DELIVERY_MODE = os.getenv(
    "EMAIL_DELIVERY_MODE", "smtp"
).strip().lower()

BREVO_API_KEY = os.getenv(
    "BREVO_API_KEY", ""
).strip()

if EMAIL_DELIVERY_MODE == "brevo":
    if not BREVO_API_KEY.startswith("xkeysib-") or len(BREVO_API_KEY) < 30:
        raise RuntimeError(
            "A valid BREVO_API_KEY is required for Brevo email delivery."
        )

    EMAIL_BACKEND = (
        "preparation_ab.brevo_email_backend.BrevoEmailBackend"
    )

elif EMAIL_DELIVERY_MODE == "smtp":
    EMAIL_BACKEND = (
        "django.core.mail.backends.smtp.EmailBackend"
    )

else:
    raise RuntimeError(
        "EMAIL_DELIVERY_MODE must be smtp or brevo."
    )


EMAIL_HOST = os.getenv(
    "EMAIL_HOST",
    "smtp.gmail.com"
)

EMAIL_PORT = env_int("EMAIL_PORT", 587)

EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)

EMAIL_USE_SSL = False

EMAIL_HOST_USER = os.getenv(
    "EMAIL_HOST_USER",
    ""
)

EMAIL_HOST_PASSWORD = os.getenv(
    "EMAIL_HOST_PASSWORD",
    ""
)

DEFAULT_FROM_EMAIL = os.getenv(
    "DEFAULT_FROM_EMAIL",
    EMAIL_HOST_USER
)

EMAIL_TIMEOUT = 15


# ==========================================
# SESSION SECURITY
# ==========================================

SESSION_ENGINE = 'django.contrib.sessions.backends.db'

SESSION_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Lax'


# ==========================================
# CSRF SECURITY
# ==========================================

CSRF_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = 'Lax'


# ==========================================
# TRUSTED REVERSE PROXY
# ==========================================

TRUST_PROXY_SSL_HEADER = env_bool(
    "DJANGO_TRUST_PROXY_SSL_HEADER",
    False
)

SECURE_PROXY_SSL_HEADER = (
    ("HTTP_X_FORWARDED_PROTO", "https")
    if TRUST_PROXY_SSL_HEADER else None
)


# ==========================================
# HTTPS SECURITY
# ==========================================

SECURE_SSL_REDIRECT = not DEBUG

SECURE_HSTS_SECONDS = (
    0 if DEBUG
    else env_int("DJANGO_HSTS_SECONDS", 0)
)

if SECURE_HSTS_SECONDS < 0:
    raise ImproperlyConfigured(
        "DJANGO_HSTS_SECONDS cannot be negative"
    )

SECURE_HSTS_INCLUDE_SUBDOMAINS = (
    not DEBUG
    and SECURE_HSTS_SECONDS > 0
    and env_bool("DJANGO_HSTS_INCLUDE_SUBDOMAINS", False)
)

SECURE_HSTS_PRELOAD = (
    not DEBUG
    and SECURE_HSTS_SECONDS >= 31536000
    and SECURE_HSTS_INCLUDE_SUBDOMAINS
    and env_bool("DJANGO_HSTS_PRELOAD", False)
)


# ==========================================
# ADDITIONAL SECURITY HEADERS
# ==========================================

SECURE_CONTENT_TYPE_NOSNIFF = True

SECURE_REFERRER_POLICY = 'same-origin'

X_FRAME_OPTIONS = 'DENY'