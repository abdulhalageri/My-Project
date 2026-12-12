import os
import dj_database_url

postgres_url = os.environ.get("TEST_DATABASE_URL", "")

if not postgres_url.startswith("postgresql://"):
    raise RuntimeError("TEST_DATABASE_URL is missing or invalid.")

from .test_settings import *

DATABASES = {
    "default": dj_database_url.parse(
        postgres_url,
        conn_max_age=0,
    )
}

assert DATABASES["default"]["ENGINE"] == "django.db.backends.postgresql"
assert DATABASES["default"]["NAME"] == "test_placementhub_db"

DATABASES["default"]["TEST"] = {
    "NAME": "test_placementhub_db",
}

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": "redis://127.0.0.1:6379/15",
        "KEY_PREFIX": "placementhub-pg-test",
        "TIMEOUT": 300,
    }
}
