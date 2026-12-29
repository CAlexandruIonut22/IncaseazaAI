import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
LOCAL = os.getenv("APP_MODE", "local") == "local"
SECRET_KEY = os.getenv("SECRET_KEY", "")
if not SECRET_KEY and LOCAL:
    path = BASE_DIR / ".local" / "secret"
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        from secrets import token_urlsafe

        path.write_text(token_urlsafe(64))
    SECRET_KEY = path.read_text().strip()
if not LOCAL and (len(SECRET_KEY) < 50 or not os.getenv("ALLOWED_HOSTS")):
    raise ImproperlyConfigured("Configurează SECRET_KEY și ALLOWED_HOSTS pentru pilot.")
DEBUG = False
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
DEMO_DATE = os.getenv("DEMO_DATE", "2027-03-10") if LOCAL else ""
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "ledger",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "ledger.views.context",
            ]
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("POSTGRES_DB", "incaseaza"),
        "USER": os.getenv("POSTGRES_USER", "incaseaza"),
        "PASSWORD": os.getenv("POSTGRES_PASSWORD", ""),
        "HOST": os.getenv("POSTGRES_HOST", "127.0.0.1"),
        "PORT": os.getenv("POSTGRES_PORT", "55439"),
    }
}
if LOCAL and not DATABASES["default"]["PASSWORD"]:
    key = BASE_DIR / ".local" / "pgpass"
    if key.exists() and not os.getenv("POSTGRES_HOST"):
        DATABASES["default"]["PASSWORD"] = key.read_text().strip()
AUTH_USER_MODEL = "ledger.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation." + name}
    for name in (
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    )
]
LANGUAGE_CODE = "ro"
TIME_ZONE = "Europe/Bucharest"
USE_I18N = USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "assets"]
WHITENOISE_USE_FINDERS = LOCAL
WHITENOISE_AUTOREFRESH = LOCAL
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "/autentificare"
LOGIN_REDIRECT_URL = "/azi"
LOGOUT_REDIRECT_URL = LOGIN_URL
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024**2
FILE_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024**2
DATA_UPLOAD_MAX_NUMBER_FILES = 1
SESSION_COOKIE_AGE = 8 * 3600
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT = not LOCAL
SECURE_HSTS_SECONDS = 0 if LOCAL else 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_PRELOAD = not LOCAL
if not LOCAL:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "loggers": {
        "django": {"handlers": ["console"], "level": "WARNING", "propagate": False}
    },
}
