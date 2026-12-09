from rest_framework.exceptions import APIException


class TelemedicinaError(APIException):
    """Error de negocio con el formato {codigo, detalle, extra} usado en el resto del sistema."""

    status_code = 400
    codigo = "ERROR_TELEMEDICINA"
    detalle_default = "No se pudo completar la operación."

    def __init__(self, detalle: str | None = None, extra: dict | None = None):
        super().__init__(
            detail={
                "codigo": self.codigo,
                "detalle": detalle or self.detalle_default,
                "extra": extra or {},
            }
        )


class CitaNoEncontrada(TelemedicinaError):
    status_code = 404
    codigo = "CITA_NO_ENCONTRADA"
    detalle_default = "La cita no existe o no tiene acceso a ella."


class AccesoDenegado(TelemedicinaError):
    status_code = 403
    codigo = "ACCESO_DENEGADO"
    detalle_default = "Su rol no permite realizar esta acción sobre la cita."


class AlertaRojaBloqueaTeleconsulta(TelemedicinaError):
    status_code = 403
    codigo = "ALERTA_ROJA_ACTIVA"
    detalle_default = "El paciente tiene Alerta Roja activa: la atención debe ser presencial."


class SinConsentimientoTeleconsulta(TelemedicinaError):
    status_code = 403
    codigo = "SIN_CONSENTIMIENTO_TELECONSULTA"
    detalle_default = "No existe un consentimiento TELECONSULTA o GENERAL firmado y vigente."


class FueraDeVentana(TelemedicinaError):
    status_code = 403
    codigo = "FUERA_DE_VENTANA"
    detalle_default = "La sala solo está disponible de 15 min antes del inicio a 30 min después del fin."


class CitaNoVirtual(TelemedicinaError):
    status_code = 409
    codigo = "CITA_NO_VIRTUAL"
    detalle_default = "La cita no es de modalidad VIRTUAL."


class EstadoCitaInvalido(TelemedicinaError):
    status_code = 409
    codigo = "ESTADO_CITA_INVALIDO"
    detalle_default = "El estado actual de la cita no permite esta operación."


class SalaNoDisponible(TelemedicinaError):
    status_code = 409
    codigo = "SALA_NO_DISPONIBLE"
    detalle_default = "La sala virtual aún no está aprovisionada."


class SesionEstadoInvalido(TelemedicinaError):
    status_code = 409
    codigo = "SESION_ESTADO_INVALIDO"
    detalle_default = "El estado de la sesión no permite esta operación."


class RecursoOcupado(TelemedicinaError):
    status_code = 409
    codigo = "RECURSO_OCUPADO"
    detalle_default = "La cita está siendo modificada por otro proceso. Reintente."


class TokenInvalido(TelemedicinaError):
    status_code = 403
    codigo = "TOKEN_INVALIDO"
    detalle_default = "El enlace no es válido."


class EncuestaYaRespondida(TelemedicinaError):
    status_code = 409
    codigo = "ENCUESTA_YA_RESPONDIDA"
    detalle_default = "Esta encuesta ya fue respondida."


class EncuestaExpirada(TelemedicinaError):
    status_code = 410
    codigo = "ENCUESTA_EXPIRADA"
    detalle_default = "El enlace de la encuesta venció (vigencia de 72 horas)."
