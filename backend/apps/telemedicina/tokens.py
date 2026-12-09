import hashlib
import hmac
import secrets

from django.conf import settings
from django.core import signing

SALT_ACCESO = "telemedicina.acceso.v1"
SALT_ENCUESTA = "telemedicina.encuesta.v1"


def generar_hash_sesion(cita_id) -> str:
    """
    Identificador opaco de sesión (TB_ENLACES_VIDEOCONFERENCIA.token_sesion_hash).
    Regenerarlo invalida todo token firmado emitido antes.
    """
    nonce = secrets.token_hex(32)
    return hmac.new(
        settings.SECRET_KEY.encode(), f"{cita_id}:{nonce}".encode(), hashlib.sha256
    ).hexdigest()


def hash_coincide(a: str, b: str) -> bool:
    return bool(a) and bool(b) and hmac.compare_digest(a, b)


def firmar_acceso(cita_id, hash_sesion: str) -> str:
    return signing.dumps({"c": str(cita_id), "h": hash_sesion}, salt=SALT_ACCESO, compress=True)


def leer_acceso(token: str) -> dict | None:
    try:
        data = signing.loads(token, salt=SALT_ACCESO)
    except (signing.BadSignature, ValueError):
        return None
    if not isinstance(data, dict) or "c" not in data or "h" not in data:
        return None
    return data


def firmar_encuesta(id_encuesta) -> str:
    return signing.dumps({"e": str(id_encuesta)}, salt=SALT_ENCUESTA)


def leer_encuesta(token: str) -> str | None:
    """La vigencia de 72 h se valida contra fecha_envio en BD, no contra el token."""
    try:
        data = signing.loads(token, salt=SALT_ENCUESTA)
    except (signing.BadSignature, ValueError):
        return None
    if not isinstance(data, dict) or "e" not in data:
        return None
    return data["e"]
