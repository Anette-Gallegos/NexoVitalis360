import os
from datetime import timedelta
from pathlib import Path

from celery.schedules import crontab
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR.parent / ".env")


def env(clave: str, defecto: str | None = None) -> str | None:
    return os.environ.get(clave, defecto)


SECRET_KEY = env(
    "DJANGO_SECRET_KEY",
    "dev-only-insecure-key-cambiar-en-produccion-0123456789abcdef0123456789",
)
DEBUG = env("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",  # requerido por SimpleJWT / AbstractBaseUser
    "rest_framework",
    "apps.core",
    "apps.filiacion",
    "apps.citas",
    "apps.historia_clinica",
    "apps.finanzas",
    "apps.gobernanza",
    "apps.telemedicina",
]

AUDITORIA_PROXIES_CONFIABLES = set(filter(None, env("AUDITORIA_PROXIES_CONFIABLES", "").split(",")))

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "apps.core.middleware.AuditContextMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

AUTH_USER_MODEL = "core.Usuario"

# ── Base de datos ──
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", "Vitalis_BD"),
        "USER": env("POSTGRES_USER", "vitalis"),
        "PASSWORD": env("POSTGRES_PASSWORD", "vitalis_dev_pwd"),
        "HOST": env("POSTGRES_HOST", "localhost"),
        "PORT": env("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60,
    }
}

# ── Redis (caché, blacklist JWT, contadores de login) ──
_REDIS_URL = "redis://:{pwd}@{host}:{port}/0".format(
    pwd=env("REDIS_PASSWORD", "vitalis_redis_pwd"),
    host=env("REDIS_HOST", "localhost"),
    port=env("REDIS_PORT", "6379"),
)
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": _REDIS_URL,
        "KEY_PREFIX": "vitalis",
        "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
    }
}

# ── Contraseñas: Argon2id primero ──
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

# ── DRF + JWT ──
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.core.authentication.RedisJWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 25,
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(hours=8),
    "ROTATE_REFRESH_TOKENS": False,
    "ALGORITHM": "HS256",
    "SIGNING_KEY": SECRET_KEY,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id_usuario",
    "USER_ID_CLAIM": "user_id",
}

# ── Almacenamiento de archivos (consentimientos firmados): MinIO / S3 ──
_MINIO_ENDPOINT = env("MINIO_ENDPOINT_URL")
if _MINIO_ENDPOINT:
    STORAGES = {
        "default": {
            "BACKEND": "storages.backends.s3.S3Storage",
            "OPTIONS": {
                "bucket_name": env("MINIO_BUCKET", "vitalis-docs"),
                "endpoint_url": _MINIO_ENDPOINT,
                "access_key": env("MINIO_ACCESS_KEY"),
                "secret_key": env("MINIO_SECRET_KEY"),
                "region_name": env("MINIO_REGION", "us-east-1"),
                "addressing_style": "path",
                "signature_version": "s3v4",
                "file_overwrite": False,
                "default_acl": None,
                "querystring_auth": True,
                "querystring_expire": 300,
            },
        },
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
else:
    MEDIA_ROOT = BASE_DIR / "media"
    MEDIA_URL = "/media/"
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }

# ── Localización ──
LANGUAGE_CODE = "es-pe"
TIME_ZONE = "America/Lima"
USE_I18N = True
USE_TZ = True

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ── Celery + PKG-02 (Citas y Agendas) ──
CELERY_BROKER_URL = env("CELERY_BROKER_URL", _REDIS_URL)
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", _REDIS_URL)
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    "gobernanza-reconciliar-recordatorios": {
        "task": "apps.gobernanza.tasks.reconciliar_recordatorios",
        "schedule": crontab(minute="*/15"),
    },
    "gobernanza-verificar-entregas": {
        "task": "apps.gobernanza.tasks.verificar_entregas",
        "schedule": crontab(minute="*/5"),
    },
    "citas-despachar-notificaciones": {
        "task": "apps.citas.tasks.despachar_notificaciones_pendientes",
        "schedule": 60.0,
    },
    "citas-liberar-slots-expirados": {
        "task": "apps.citas.tasks.liberar_slots_expirados",
        "schedule": 60.0,
    },
    "finanzas-vencer-paquetes": {
        "task": "finanzas.vencer_paquetes",
        "schedule": crontab(hour=0, minute=5),
    },
}

CITAS_DISTRITOS_COBERTURA = [
    "Cercado",
    "Yanahuara",
    "Cayma",
    "Cerro Colorado",
    "José Luis Bustamante y Rivero",
]
CITAS_PRETRIAJE_VIGENCIA_DIAS = 30
CITAS_MAX_SLOTS_LOTE = 600
CITAS_PROVEEDOR_VIDEO = "apps.citas.integraciones.GoogleMeetMockProvider"
CITAS_NOTIFICADOR = env("CITAS_NOTIFICADOR", "apps.citas.integraciones.NotificadorPorDefecto")
CITAS_CANAL_TELEFONO = env("CITAS_CANAL_TELEFONO", "WHATSAPP")
PUBLIC_APP_URL = env("PUBLIC_APP_URL", "").rstrip("/")
TWILIO_ACCOUNT_SID = env("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = env("TWILIO_AUTH_TOKEN", "")
TWILIO_WHATSAPP_FROM = env("TWILIO_WHATSAPP_FROM", "")
TWILIO_SMS_FROM = env("TWILIO_SMS_FROM", "")
TWILIO_WHATSAPP_CONTENT_SID = env("TWILIO_WHATSAPP_CONTENT_SID", "")
EMAIL_HOST = env("EMAIL_HOST", "localhost")
EMAIL_PORT = int(env("EMAIL_PORT", "587"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env("EMAIL_USE_TLS", "1") == "1"
EMAIL_TIMEOUT = 8
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "notificaciones@nexovitalis.pe")
CITAS_MODELO_PAQUETES = "finanzas.PaqueteSesiones"
CITAS_MODELO_PAGOS = "finanzas.PagoVoucher"

# ── PKG-05 (Pagos, Facturación y Honorarios) ──
SIMULAR_FALLO_SUNAT = env("SIMULAR_FALLO_SUNAT", "0") in ("1", "true", "True")
FINANZAS_SANDBOX = True
FINANZAS_UMBRAL_RETENCION_4TA = env("FINANZAS_UMBRAL_RETENCION_4TA", "1500.00")
FINANZAS_TASA_RETENCION_4TA = env("FINANZAS_TASA_RETENCION_4TA", "0.08")
FINANZAS_VIGENCIA_PAQUETE_DIAS = int(env("FINANZAS_VIGENCIA_PAQUETE_DIAS", "90"))
FINANZAS_EMISOR = {
    "ruc": env("FINANZAS_EMISOR_RUC", "20000000001"),
    "razon_social": env("FINANZAS_EMISOR_RAZON_SOCIAL", "NexoVitalis360 S.A.C."),
    "direccion": env("FINANZAS_EMISOR_DIRECCION", "Lima, Perú"),
}

# ───────── PKG-04 Telemedicina ─────────
TELEMEDICINA_SANDBOX = os.environ.get("TELEMEDICINA_SANDBOX", "True").lower() in ("1", "true", "yes")
TELEMEDICINA_SANDBOX_URL_BASE = os.environ.get("TELEMEDICINA_SANDBOX_URL_BASE", "https://meet.jit.si/NexoVitalis360-")
TELEMEDICINA_FRONTEND_URL = env("TELEMEDICINA_FRONTEND_URL", PUBLIC_APP_URL or "http://localhost:5173")
TELEMEDICINA_MEET_TIMEOUT = 10
TELEMEDICINA_THROTTLE_ACCESO = "30/min"
TELEMEDICINA_THROTTLE_VALIDAR = "60/hour"
TELEMEDICINA_THROTTLE_RESPONDER = "10/hour"
# Solo con TELEMEDICINA_SANDBOX=False
GOOGLE_OAUTH_CLIENT_ID = os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "")
GOOGLE_OAUTH_CLIENT_SECRET = os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET", "")
GOOGLE_OAUTH_REFRESH_TOKEN = os.environ.get("GOOGLE_OAUTH_REFRESH_TOKEN", "")
GOOGLE_CALENDAR_ID = os.environ.get("GOOGLE_CALENDAR_ID", "primary")
