SECRET_KEY = "test-only-key"
USE_TZ = True
ROOT_URLCONF = "codverts_connector.urls"
INSTALLED_APPS = ["django.contrib.auth", "django.contrib.contenttypes", "codverts_connector"]
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
