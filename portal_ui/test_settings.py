"""
Dedicated settings for isolated automated testing.
"""

import os

# Prevent production configuration from being loaded.
os.environ["DJANGO_DEBUG"] = "True"
os.environ["DATABASE_URL"] = ""
os.environ["REDIS_URL"] = ""
os.environ["DJANGO_SECRET_KEY"] = "django-insecure-placementhub-testing-only"

os.environ["SUPABASE_STORAGE_ENABLED"] = "False"

from .settings import *

# Test environment
DEBUG = False

ALLOWED_HOSTS = [
    "testserver",
    "localhost",
    "127.0.0.1",
]

# Isolated in-memory database
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
        "TEST": {
            "NAME": ":memory:",
        },
    },
}

# Isolated local cache
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "placementhub-isolated-test-cache",
        "KEY_PREFIX": "placementhub-test",
        "TIMEOUT": 300,
    },
}

# Prevent real email delivery
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

# Test-only reCAPTCHA configuration
RECAPTCHA_PUBLIC_KEY = "6LeIxAcTAAAAAJcZVRqyHh71UMIEGNQ_MXjiZKhI"
RECAPTCHA_PRIVATE_KEY = "6LeIxAcTAAAAAGG-vFI1TnRWxMZNFuojJ4WifJWe"
RECAPTCHA_TESTING = True

SILENCED_SYSTEM_CHECKS = [
    "django_recaptcha.recaptcha_test_key_error",
]

# Allow local HTTP testing
SECURE_SSL_REDIRECT = False
SECURE_PROXY_SSL_HEADER = None

SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False

SECURE_HSTS_SECONDS = 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False