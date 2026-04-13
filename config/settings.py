"""
Django settings for config project.
"""

import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent


def load_env_file(env_path: Path) -> None:
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue

        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return int(value)


def env_optional_int(name: str) -> int | None:
    value = os.getenv(name)
    if value is None or not value.strip():
        return None
    return int(value)


def env_float(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    return float(value)


def env_list(name: str, default: list[str] | None = None) -> list[str]:
    value = os.getenv(name)
    if value is None or not value.strip():
        return list(default or [])
    return [item.strip() for item in value.split(",") if item.strip()]


load_env_file(BASE_DIR / ".env")


APP_DOMAIN = os.getenv("APP_DOMAIN", "").strip()

SECRET_KEY = os.getenv(
    "SECRET_KEY",
    "django-insecure-l4@4wf0yy0h=i!se4&t@a1wg&(w*4$osuv!+gydq1=5&arx79+",
)
DEBUG = env_bool("DEBUG", True)

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", ["127.0.0.1", "localhost", "testserver"])
if APP_DOMAIN and APP_DOMAIN not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(APP_DOMAIN)

CSRF_TRUSTED_ORIGINS = env_list(
    "CSRF_TRUSTED_ORIGINS",
    [f"https://{APP_DOMAIN}"] if APP_DOMAIN else [],
)


INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "legacy_data.apps.LegacyDataConfig",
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
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


DB_NAME = os.getenv("DB_NAME", os.getenv("POSTGRES_DB", "face_db"))
DB_USER = os.getenv("DB_USER", os.getenv("POSTGRES_USER", "postgres"))
DB_PASSWORD = os.getenv("DB_PASSWORD", os.getenv("POSTGRES_PASSWORD", "1995"))
DB_HOST = os.getenv("DB_HOST", os.getenv("POSTGRES_HOST", "127.0.0.1"))
DB_PORT = os.getenv("DB_PORT", os.getenv("POSTGRES_PORT", "5432"))

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": DB_NAME,
        "USER": DB_USER,
        "PASSWORD": DB_PASSWORD,
        "HOST": DB_HOST,
        "PORT": DB_PORT,
        "CONN_MAX_AGE": env_int("DB_CONN_MAX_AGE", 60),
    }
}


AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


LANGUAGE_CODE = "uz"
TIME_ZONE = "Asia/Tashkent"
USE_I18N = True
USE_TZ = False


STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
USE_X_FORWARDED_HOST = env_bool("USE_X_FORWARDED_HOST", True)
SESSION_COOKIE_SECURE = env_bool("SESSION_COOKIE_SECURE", not DEBUG)
CSRF_COOKIE_SECURE = env_bool("CSRF_COOKIE_SECURE", not DEBUG)
SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", False)


FACE_RECOGNITION_STREAM_URL = os.getenv(
    "FACE_RECOGNITION_STREAM_URL",
    "",
)
CAMERA_STREAM_BASE_URL = os.getenv(
    "CAMERA_STREAM_BASE_URL",
    "https://edu-api.devel.uz",
)
FACE_RECOGNITION_BACKEND = os.getenv("FACE_RECOGNITION_BACKEND", "arcface")
FACE_RECOGNITION_CAMERA_ID = env_optional_int("FACE_RECOGNITION_CAMERA_ID")
FACE_RECOGNITION_BACKEND_THRESHOLDS = {
    "arcface": env_float("FACE_RECOGNITION_ARCFACE_THRESHOLD", 0.35),
    "sface": env_float("FACE_RECOGNITION_SFACE_THRESHOLD", 0.45),
}
FACE_RECOGNITION_OUTPUT_FPS = env_float("FACE_RECOGNITION_OUTPUT_FPS", 12.0)
FACE_RECOGNITION_GALLERY_REFRESH_SECONDS = env_int(
    "FACE_RECOGNITION_GALLERY_REFRESH_SECONDS",
    120,
)
FACE_RECOGNITION_CAPTURE_RETRY_SECONDS = env_float(
    "FACE_RECOGNITION_CAPTURE_RETRY_SECONDS",
    1.5,
)
FACE_RECOGNITION_USE_CAMERA_ROI = env_bool(
    "FACE_RECOGNITION_USE_CAMERA_ROI",
    True,
)
FACE_RECOGNITION_DRAW_CAMERA_ROI = env_bool(
    "FACE_RECOGNITION_DRAW_CAMERA_ROI",
    True,
)
FACE_TRACKING_MAX_MISSED_FRAMES = env_int("FACE_TRACKING_MAX_MISSED_FRAMES", 12)
FACE_TRACKING_IOU_THRESHOLD = env_float("FACE_TRACKING_IOU_THRESHOLD", 0.25)
FACE_TRACKING_VOTE_WINDOW = env_int("FACE_TRACKING_VOTE_WINDOW", 12)
FACE_TRACKING_MIN_VOTES = env_int("FACE_TRACKING_MIN_VOTES", 3)
FACE_TRACKING_RECOGNITION_INTERVAL = env_int(
    "FACE_TRACKING_RECOGNITION_INTERVAL",
    3,
)

FACE_ATTENDANCE_WRITE_ENABLED = env_bool("FACE_ATTENDANCE_WRITE_ENABLED", True)
FACE_ATTENDANCE_WRITE_COOLDOWN_SECONDS = env_int(
    "FACE_ATTENDANCE_WRITE_COOLDOWN_SECONDS",
    120,
)
FACE_ATTENDANCE_LATE_GRACE_MINUTES = env_int(
    "FACE_ATTENDANCE_LATE_GRACE_MINUTES",
    5,
)
FACE_ATTENDANCE_ACTIVE_WINDOW_BEFORE_MINUTES = env_int(
    "FACE_ATTENDANCE_ACTIVE_WINDOW_BEFORE_MINUTES",
    5,
)
FACE_ATTENDANCE_ACTIVE_WINDOW_AFTER_MINUTES = env_int(
    "FACE_ATTENDANCE_ACTIVE_WINDOW_AFTER_MINUTES",
    10,
)
FACE_ATTENDANCE_WEEKDAY_TEMPLATE_FALLBACK_ENABLED = env_bool(
    "FACE_ATTENDANCE_WEEKDAY_TEMPLATE_FALLBACK_ENABLED",
    True,
)
FACE_ATTENDANCE_REQUIRE_MAPPED_CAMERA = env_bool(
    "FACE_ATTENDANCE_REQUIRE_MAPPED_CAMERA",
    True,
)
FACE_ATTENDANCE_TEMPLATE_FALLBACK_REVIEW = env_bool(
    "FACE_ATTENDANCE_TEMPLATE_FALLBACK_REVIEW",
    False,
)
FACE_ATTENDANCE_GROUP_FALLBACK_ANY_AUDITORIUM = env_bool(
    "FACE_ATTENDANCE_GROUP_FALLBACK_ANY_AUDITORIUM",
    False,
)
FACE_ATTENDANCE_GROUP_FALLBACK_REVIEW = env_bool(
    "FACE_ATTENDANCE_GROUP_FALLBACK_REVIEW",
    True,
)
FACE_ATTENDANCE_FORCE_WRITE_WITH_LATEST_SCHEDULE = env_bool(
    "FACE_ATTENDANCE_FORCE_WRITE_WITH_LATEST_SCHEDULE",
    False,
)
FACE_ATTENDANCE_FORCE_WRITE_REVIEW = env_bool(
    "FACE_ATTENDANCE_FORCE_WRITE_REVIEW",
    True,
)
FACE_ATTENDANCE_KEEP_BASE64 = env_bool(
    "FACE_ATTENDANCE_KEEP_BASE64",
    True,
)
FACE_ATTENDANCE_MINIO_ENABLED = env_bool(
    "FACE_ATTENDANCE_MINIO_ENABLED",
    False,
)
FACE_ATTENDANCE_SNAPSHOT_MAX_SIDE = env_int("FACE_ATTENDANCE_SNAPSHOT_MAX_SIDE", 240)
FACE_ATTENDANCE_SNAPSHOT_JPEG_QUALITY = env_int(
    "FACE_ATTENDANCE_SNAPSHOT_JPEG_QUALITY",
    80,
)
FACE_ATTENDANCE_SNAPSHOT_BBOX_PADDING = env_float(
    "FACE_ATTENDANCE_SNAPSHOT_BBOX_PADDING",
    0.22,
)
MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "").strip()
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "").strip()
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "").strip()
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "attendance-snapshots").strip()
MINIO_SECURE = env_bool("MINIO_SECURE", False)
MINIO_REGION = os.getenv("MINIO_REGION", "").strip()
MINIO_AUTO_CREATE_BUCKET = env_bool("MINIO_AUTO_CREATE_BUCKET", True)
MINIO_SNAPSHOT_PREFIX = os.getenv("MINIO_SNAPSHOT_PREFIX", "attendance").strip()
