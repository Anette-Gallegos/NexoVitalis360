"""
Lógica de negocio y concurrencia de PKG-02.

Orden canónico de bloqueo (anti-deadlock), en TODAS las operaciones:
    1° TB_HORARIOS  (SELECT … FOR UPDATE NOWAIT, ids ordenados)
    2° TB_CITAS     (SELECT … FOR UPDATE NOWAIT)
    3° TB_HISTORIAL_CITAS (insert)
    después: TB_PAQUETES_SESIONES / pagos (PKG-05)
"""
from __future__ import annotations

import hashlib
import logging
import secrets
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Iterable

from django.conf import settings
from django.db import IntegrityError, OperationalError, transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied

from apps.core.models import Persona
from apps.filiacion.models import Consentimiento, Paciente, Pretriaje

from . import constants as C
from . import integraciones
from .exceptions import (
    ConflictoConcurrenciaError,
    ReglaNegocioError,
    TransicionInvalidaError,
)
from .integraciones import PagosVoucher, PaquetesSesiones
from .locks import NUEVO, SlotLock
from .models import (
    Cita,
    Especialidad,
    Especialista,
    EnlaceVideoconferencia,
    HistorialCita,
    Horario,
    NotificacionCita,
)
from .signals import alerta_roja_detectada, cita_atendida, cita_en_atencion

logger = logging.getLogger(__name__)

DIAS_SEMANA = {"LUN": 0, "MAR": 1, "MIE": 2, "JUE": 3, "VIE": 4, "SAB": 5, "DOM": 6}


def _rol(usuario) -> str:
    return getattr(getattr(usuario, "rol", None), "nombre_rol", "") or ""


# ═══════════════════════════ Bloqueos pesimistas ═══════════════════════════
def _bloquear_horarios(ids: Iterable) -> dict[str, Horario]:
    """FOR UPDATE NOWAIT sobre N horarios, siempre en orden ascendente de PK."""
    ordenados = sorted({str(i) for i in ids})
    try:
        filas = list(
            Horario.objects.select_for_update(nowait=True)
            .filter(pk__in=ordenados)
            .order_by("pk")
        )
    except OperationalError as exc:
        raise ConflictoConcurrenciaError(
            "La franja está siendo modificada por otra operación. Reintente.",
            codigo="HORARIO_BLOQUEADO",
        ) from exc
    encontrados = {str(h.pk): h for h in filas}
    if set(ordenados) - set(encontrados):
        raise NotFound("Horario inexistente.")
    return encontrados


def _bloquear_cita(id_cita, extra_horarios: Iterable = ()) -> tuple[Cita, dict[str, Horario]]:
    """Horarios (propio + extra) → luego la cita. Debe llamarse dentro de atomic()."""
    horario_actual = (
        Cita.objects.filter(pk=id_cita).values_list("horario_id", flat=True).first()
    )
    if horario_actual is None:
        raise NotFound("Cita inexistente.")
    horarios = _bloquear_horarios([horario_actual, *extra_horarios])
    try:
        cita = Cita.objects.select_for_update(nowait=True).get(pk=id_cita)
    except Cita.DoesNotExist as exc:
        raise NotFound("Cita inexistente.") from exc
    except OperationalError as exc:
        raise ConflictoConcurrenciaError(
            "La cita está siendo modificada por otra operación. Reintente.",
            codigo="CITA_BLOQUEADA",
        ) from exc
    if cita.horario_id != horario_actual:
        raise ConflictoConcurrenciaError(
            "La cita cambió de franja durante la operación.", codigo="CITA_MODIFICADA"
        )
    return cita, horarios


def _registrar_historial(cita: Cita, anterior: str, nuevo: str, motivo: str, usuario) -> None:
    HistorialCita(
        cita=cita,
        estado_anterior=anterior or "",
        estado_nuevo=nuevo,
        motivo_cambio=motivo or "",
        usuario_modifico=usuario,
    ).save()


# ═══════════════════════════ Precondiciones (ILA-0017 / ILA-0020) ═══════════════════════════
@dataclass
class Verificacion:
    codigo: str
    ok: bool
    mensaje: str


@dataclass
class ResultadoPrecondiciones:
    verificaciones: list[Verificacion] = field(default_factory=list)
    pretriaje: Pretriaje | None = None
    paquete: object | None = None
    id_pago: object | None = None
    alerta_roja: bool = False

    @property
    def ok(self) -> bool:
        return all(v.ok for v in self.verificaciones)

    @property
    def fallos(self) -> list[Verificacion]:
        return [v for v in self.verificaciones if not v.ok]

    def exigir(self) -> None:
        if self.ok:
            return
        primero = self.fallos[0]
        raise ReglaNegocioError(
            primero.mensaje,
            codigo=primero.codigo,
            fallos=[f"{v.codigo}: {v.mensaje}" for v in self.fallos],
        )


def _normalizar(texto: str) -> str:
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFKD", texto.lower()) if not unicodedata.combining(c)
    )
    return " ".join(sin_tildes.split())


def _direccion_con_cobertura(direccion: str) -> bool:
    distritos = getattr(settings, "CITAS_DISTRITOS_COBERTURA", [])
    if not distritos:  # fail-closed: sin distritos configurados no hay cobertura
        return False
    texto = _normalizar(direccion)
    return any(_normalizar(d) in texto for d in distritos)


def _sesiones_comprometidas(id_paquete, excluir_cita_id=None) -> int:
    qs = Cita.objects.filter(
        paquete_usado=id_paquete, estado_cita__in=C.ESTADOS_COMPROMETEN_PAQUETE
    )
    if excluir_cita_id:
        qs = qs.exclude(pk=excluir_cita_id)
    return qs.count()


def evaluar_precondiciones(
    *,
    paciente: Paciente,
    especialidad: Especialidad,
    modalidad: str,
    direccion_domicilio: str = "",
    id_paquete=None,
    id_pago=None,
    excluir_cita_id=None,
    omitir_financiero: bool = False,
) -> ResultadoPrecondiciones:
    r = ResultadoPrecondiciones()

    def check(codigo: str, ok: bool, mensaje: str) -> None:
        r.verificaciones.append(Verificacion(codigo, ok, mensaje))

    # 1) Paciente habilitado
    estado_ok = paciente.estado_operativo in (
        Paciente.EstadoOperativo.ACTIVO,
        Paciente.EstadoOperativo.REINGRESO,
    )
    check("PACIENTE_NO_HABILITADO", estado_ok, "El paciente debe estar en estado Activo o Reingreso.")

    # 2) Apoderado legal activo
    apoderado = paciente.apoderado
    check(
        "SIN_APODERADO",
        bool(apoderado and apoderado.esta_activo),
        "El menor no tiene un apoderado legal activo vinculado.",
    )

    # 3) Consentimiento informado firmado y vigente
    tipos = [Consentimiento.Tipo.GENERAL]
    if modalidad == C.Modalidad.VIRTUAL:
        tipos.append(Consentimiento.Tipo.TELECONSULTA)
    faltantes = [
        t
        for t in tipos
        if not Consentimiento.objects.filter(
            paciente=paciente, tipo_consentimiento=t, firmado=True, vigente=True
        ).exists()
    ]
    check(
        "SIN_CONSENTIMIENTO",
        not faltantes,
        "Falta consentimiento informado firmado y vigente: " + ", ".join(faltantes)
        if faltantes
        else "",
    )

    # 4) Pre-triaje clínico activo (el más reciente dentro de la vigencia)
    pretriaje = Pretriaje.objects.filter(paciente=paciente).order_by("-fecha_registro").first()
    vigencia = timedelta(days=getattr(settings, "CITAS_PRETRIAJE_VIGENCIA_DIAS", 30))
    pre_ok = pretriaje is not None and pretriaje.fecha_registro >= timezone.now() - vigencia
    check("SIN_PRETRIAJE", pre_ok, "No existe un pre-triaje clínico vigente para el paciente.")
    r.pretriaje = pretriaje
    r.alerta_roja = bool(
        pretriaje
        and (pretriaje.alerta_roja or pretriaje.clasificacion_urgencia == Pretriaje.Clasificacion.ROJO)
    )

    # 5) Alerta Roja → solo presencial
    if r.alerta_roja:
        check(
            "ALERTA_ROJA_MODALIDAD",
            modalidad not in C.MODALIDADES_BLOQUEADAS_ALERTA_ROJA,
            "Pre-triaje en Alerta Roja: la atención debe ser PRESENCIAL.",
        )

    # 6) Cobertura domiciliaria
    if modalidad == C.Modalidad.DOMICILIO:
        check(
            "DOMICILIO_SIN_DIRECCION",
            bool((direccion_domicilio or "").strip()),
            "La dirección de domicilio es obligatoria.",
        )
        if (direccion_domicilio or "").strip():
            check(
                "DOMICILIO_SIN_COBERTURA",
                _direccion_con_cobertura(direccion_domicilio),
                "La dirección está fuera de los distritos con cobertura domiciliaria.",
            )

    # 7) Respaldo financiero (F10). El flag es solo para desarrollo mientras PKG-05 no exista.
    if not omitir_financiero and not getattr(settings, "CITAS_OMITIR_RESPALDO_FINANCIERO", False):
        if id_paquete or not id_pago:
            paquete = PaquetesSesiones.obtener_paquete_activo(
                paciente.pk, especialidad.pk, id_paquete
            )
            disponible = (
                paquete is not None
                and paquete.sesiones_restantes - _sesiones_comprometidas(paquete.pk, excluir_cita_id) > 0
            )
            check(
                "SIN_RESPALDO_FINANCIERO",
                disponible,
                "No hay un paquete activo con sesiones disponibles para la especialidad "
                "ni un pago validado.",
            )
            r.paquete = paquete if disponible else None
        else:
            pago = PagosVoucher.pago_disponible(id_pago)
            check(
                "PAGO_NO_VALIDADO",
                pago is not None,
                "El pago indicado no está validado o ya fue utilizado.",
            )
            r.id_pago = id_pago if pago is not None else None
    return r


def consultar_precondiciones(
    *, id_paciente, id_horario, modalidad, direccion_domicilio="", id_paquete=None, id_pago=None
) -> ResultadoPrecondiciones:
    """Versión no excepcional para la UI (semáforo de MDL_RESERVAR_CITA_001)."""
    paciente = _obtener_paciente(id_paciente)
    horario = _obtener_horario(id_horario)
    return evaluar_precondiciones(
        paciente=paciente,
        especialidad=horario.especialista.especialidad,
        modalidad=modalidad,
        direccion_domicilio=direccion_domicilio,
        id_paquete=id_paquete,
        id_pago=id_pago,
    )


def _obtener_paciente(id_paciente) -> Paciente:
    try:
        return Paciente.objects.select_related("persona", "apoderado__persona").get(pk=id_paciente)
    except Paciente.DoesNotExist as exc:
        raise NotFound("Paciente inexistente.") from exc


def _obtener_horario(id_horario) -> Horario:
    try:
        return Horario.objects.select_related(
            "especialista__persona", "especialista__especialidad"
        ).get(pk=id_horario)
    except Horario.DoesNotExist as exc:
        raise NotFound("Horario inexistente.") from exc


def _validar_slot_reservable(horario: Horario) -> None:
    if horario.estado_slot not in (C.EstadoSlot.LIBRE, C.EstadoSlot.RESERVADO_TEMP):
        raise ConflictoConcurrenciaError(
            "La franja ya no está disponible.", codigo="HORARIO_NO_DISPONIBLE"
        )
    if horario.inicio_utc <= timezone.now():
        raise ReglaNegocioError("La franja seleccionada ya pasó.", codigo="HORARIO_PASADO")


# ═══════════════════════════ Notificaciones (F14) ═══════════════════════════
def _persona_contacto(cita: Cita) -> Persona | None:
    apoderado = cita.paciente.apoderado
    return apoderado.persona if apoderado and apoderado.esta_activo else None


def _encolar_notificaciones(ids: list[str]) -> None:
    from . import tasks

    for id_notif in ids:
        try:
            tasks.enviar_notificacion.delay(id_notif)
        except Exception:  # broker caído: el beat las recoge igualmente
            logger.warning("No se pudo encolar notificación %s", id_notif, exc_info=True)


def _crear_notificaciones(
    cita: Cita, tipo: str, persona: Persona | None, fecha_programada: datetime | None = None
) -> list[NotificacionCita]:
    if persona is None:
        return []
    ahora = timezone.now()
    fecha = fecha_programada or ahora
    creadas: list[NotificacionCita] = []
    canal_telefono = C.Canal.SMS if settings.CITAS_CANAL_TELEFONO == "SMS" else C.Canal.WHATSAPP
    for canal, destino in ((canal_telefono, persona.telefono), (C.Canal.EMAIL, persona.email)):
        if not destino:
            continue
        n = NotificacionCita(
            cita=cita, canal=canal, tipo_evento=tipo, destinatario=destino, fecha_programada=fecha
        )
        n.save()
        creadas.append(n)
    if creadas and fecha <= ahora:
        ids = [str(n.pk) for n in creadas]
        transaction.on_commit(lambda: _encolar_notificaciones(ids))
    return creadas


def _programar_recordatorio(cita: Cita, persona: Persona | None) -> None:
    momento = cita.horario.inicio_utc - timedelta(hours=C.HORAS_MIN_REPROGRAMACION)
    if momento > timezone.now():
        _crear_notificaciones(cita, C.TipoEvento.RECORDATORIO_24H, persona, momento)


def _notificar_confirmacion(cita: Cita) -> None:
    persona = _persona_contacto(cita)
    _crear_notificaciones(cita, C.TipoEvento.CONFIRMACION, persona)
    _programar_recordatorio(cita, persona)


def _anular_recordatorios_pendientes(cita: Cita) -> None:
    pendientes = NotificacionCita.objects.filter(
        cita=cita,
        tipo_evento=C.TipoEvento.RECORDATORIO_24H,
        estado_envio=C.EstadoEnvio.PENDIENTE,
    )
    for n in pendientes:
        n.delete()  # baja lógica auditada


def _componer_mensaje(n: NotificacionCita, encuesta=None) -> tuple[str, str]:
    from apps.telemedicina import services as telemedicina

    if n.tipo_evento == C.TipoEvento.ENCUESTA:
        enlace = telemedicina.construir_enlace_encuesta(encuesta)
        return "NexoVitalis360 · Encuesta de satisfacción", f"Su opinión sobre la atención es importante. Encuesta: {enlace}"
    if n.tipo_evento == C.TipoEvento.ALERTA_CALIDAD:
        return (
            "NexoVitalis360 · Alerta de calidad",
            f"La cita {n.cita.codigo_cita} recibió una calificación baja. El detalle está disponible en Calidad y Satisfacción.",
        )

    cita = n.cita
    inicio = cita.horario.inicio_local
    cuando = f"{inicio:%d/%m/%Y} a las {inicio:%H:%M}"
    base = f"Cita {cita.codigo_cita} con {cita.especialista.persona} ({cita.modalidad.lower()})"
    cuerpo_por_tipo = {
        C.TipoEvento.CONFIRMACION: ("Cita confirmada", f"{base} confirmada para el {cuando}."),
        C.TipoEvento.RECORDATORIO_24H: ("Recordatorio de cita", f"Le recordamos: {base} es el {cuando}."),
        C.TipoEvento.REPROGRAMACION: ("Cita reprogramada", f"{base} fue reprogramada. Original: {cuando}."),
        C.TipoEvento.CANCELACION: ("Cita cancelada", f"{base} programada para el {cuando} fue cancelada."),
        C.TipoEvento.ALERTA_ROJA: (
            "ALERTA ROJA · paciente de atención prioritaria",
            f"{base} el {cuando}: el pre-triaje del paciente está en Alerta Roja.",
        ),
    }
    asunto, cuerpo = cuerpo_por_tipo[n.tipo_evento]
    if cita.modalidad == C.Modalidad.VIRTUAL and n.tipo_evento in (
        C.TipoEvento.CONFIRMACION,
        C.TipoEvento.RECORDATORIO_24H,
    ):
        acceso = telemedicina.enlace_acceso_para_notificacion(cita)
        if acceso:
            cuerpo += f" Acceso a la teleconsulta: {acceso}"
        elif settings.PUBLIC_APP_URL:
            cuerpo += f" Portal de citas: {settings.PUBLIC_APP_URL}/citas"
    elif cita.modalidad == C.Modalidad.PRESENCIAL and cita.horario.consultorio_ubicacion:
        cuerpo += f" Consultorio: {cita.horario.consultorio_ubicacion}"
    elif cita.modalidad == C.Modalidad.DOMICILIO and cita.direccion_domicilio:
        cuerpo += f" Dirección: {cita.direccion_domicilio}"
    return f"NexoVitalis360 · {asunto}", cuerpo


def programar_fallo_notificacion(notificacion: NotificacionCita) -> None:
    if notificacion.intentos >= C.MAX_INTENTOS_NOTIFICACION:
        notificacion.estado_envio = C.EstadoEnvio.FALLIDO
    else:
        indice = max(notificacion.intentos - 1, 0)
        notificacion.estado_envio = C.EstadoEnvio.PENDIENTE
        notificacion.fecha_programada = timezone.now() + timedelta(
            minutes=C.REINTENTOS_NOTIFICACION_MINUTOS[indice]
        )


def enviar_notificacion(id_notificacion, *, respetar_programacion=False) -> None:
    """Invocado por Celery. Idempotente: solo procesa notificaciones PENDIENTE."""
    with transaction.atomic():
        n = (
            NotificacionCita.objects.select_for_update(skip_locked=True, of=("self",))
            .select_related("cita__horario", "cita__paciente__persona", "cita__especialista__persona")
            .filter(pk=id_notificacion)
            .first()
        )
        if n is None or n.estado_envio != C.EstadoEnvio.PENDIENTE:
            return
        if respetar_programacion and n.fecha_programada > timezone.now():
            return
        if n.tipo_evento == C.TipoEvento.RECORDATORIO_24H and (
            n.cita.eliminacion_logica or n.cita.estado_cita != C.EstadoCita.CONFIRMADA
            or (respetar_programacion and n.cita.horario.inicio_utc <= timezone.now())
        ):
            n.delete()
            return
        encuesta = None
        if n.tipo_evento == C.TipoEvento.ENCUESTA:
            from apps.telemedicina.services import encuesta_pendiente_de_envio

            encuesta = encuesta_pendiente_de_envio(n.cita)
            if encuesta is None:
                n.estado_envio = C.EstadoEnvio.FALLIDO
                n.save(update_fields=["estado_envio"])
                return
        n.intentos += 1
        try:
            asunto, cuerpo = _componer_mensaje(n, encuesta)
            id_proveedor = integraciones.obtener_notificador().enviar(
                canal=n.canal, destinatario=n.destinatario, asunto=asunto, cuerpo=cuerpo
            )
            n.id_envio_proveedor = id_proveedor if isinstance(id_proveedor, str) else ""
            n.ultima_consulta_entrega = None
            n.estado_envio = C.EstadoEnvio.ENVIADO
            n.fecha_envio = timezone.now()
        except Exception:
            logger.exception("Fallo al enviar notificación %s (intento %s)", n.pk, n.intentos)
            programar_fallo_notificacion(n)
        n.save()


def despachar_notificaciones_pendientes() -> int:
    from . import tasks

    ids = list(
        NotificacionCita.objects.filter(
            estado_envio=C.EstadoEnvio.PENDIENTE, fecha_programada__lte=timezone.now()
        ).values_list("pk", flat=True)[:200]
    )
    for pk in ids:
        tasks.enviar_notificacion.delay(str(pk))
    return len(ids)


# ═══════════════════════════ Videoconferencia (F12 / F13) ═══════════════════════════
def aprovisionar_enlace(id_cita) -> EnlaceVideoconferencia | None:
    cita = Cita.objects.select_related("horario", "paciente__persona").get(pk=id_cita)
    if cita.modalidad != C.Modalidad.VIRTUAL or cita.estado_cita in C.ESTADOS_LIBERAN_SLOT:
        return None
    existente = EnlaceVideoconferencia.objects.filter(cita=cita).first()
    if existente and existente.url_enlace_meet:
        return existente
    sala = integraciones.obtener_proveedor().crear_sala(cita)
    token = secrets.token_urlsafe(32)
    enlace, _ = EnlaceVideoconferencia.objects.update_or_create(
        cita=cita,
        defaults={
            "proveedor": sala.proveedor,
            "url_enlace_meet": sala.url_enlace_meet,
            "codigo_sala": sala.codigo_sala,
            "pin_acceso": sala.pin_acceso,
            "token_sesion_hash": hashlib.sha256(token.encode()).hexdigest(),
        },
    )
    return enlace


def _encolar_meet(id_cita: str) -> None:
    from . import tasks

    try:
        tasks.aprovisionar_enlace_meet.delay(id_cita)
    except Exception:
        logger.error("No se pudo encolar el aprovisionamiento Meet de %s", id_cita, exc_info=True)


def _intentar_aprovisionar_meet(cita: Cita) -> None:
    """Intento síncrono fuera de la transacción; si falla, reintento inmediato en Celery."""
    try:
        aprovisionar_enlace(cita.pk)
    except Exception:
        logger.exception("Fallo al aprovisionar Meet de la cita %s; se encola reintento.", cita.pk)
        id_cita = str(cita.pk)
        transaction.on_commit(lambda: _encolar_meet(id_cita))


# ═══════════════════════════ Reservar (ILA-0017) ═══════════════════════════
def reservar_cita(
    *,
    usuario,
    id_horario,
    id_paciente,
    modalidad: str,
    motivo_consulta: str,
    direccion_domicilio: str = "",
    id_paquete=None,
    id_pago=None,
) -> Cita:
    paciente = _obtener_paciente(id_paciente)
    horario = _obtener_horario(id_horario)
    especialista = horario.especialista
    if not especialista.activo:
        raise ReglaNegocioError("El especialista no está activo.", codigo="ESPECIALISTA_INACTIVO")

    contexto = evaluar_precondiciones(
        paciente=paciente,
        especialidad=especialista.especialidad,
        modalidad=modalidad,
        direccion_domicilio=direccion_domicilio,
        id_paquete=id_paquete,
        id_pago=id_pago,
    )
    contexto.exigir()
    if horario.inicio_utc <= timezone.now():
        raise ReglaNegocioError("La franja seleccionada ya pasó.", codigo="HORARIO_PASADO")

    uid = str(usuario.pk)
    estado_lock = SlotLock.asegurar(horario.pk, uid)
    if estado_lock is None:
        raise ConflictoConcurrenciaError(
            "La franja está siendo reservada por otro usuario.", codigo="HORARIO_LOCK_AJENO"
        )

    try:
        with transaction.atomic():
            # 1° TB_HORARIOS
            h = _bloquear_horarios([horario.pk])[str(horario.pk)]
            _validar_slot_reservable(h)

            # Respaldo financiero revalidado bajo lock de fila (PKG-05)
            paquete = None
            if contexto.paquete is not None:
                paquete = PaquetesSesiones.obtener_paquete_activo(
                    paciente.pk, especialista.especialidad_id, contexto.paquete.pk, bloquear=True
                )
                if paquete is None or paquete.sesiones_restantes - _sesiones_comprometidas(paquete.pk) <= 0:
                    raise ConflictoConcurrenciaError(
                        "El paquete se quedó sin sesiones disponibles.", codigo="PAQUETE_AGOTADO"
                    )

            # 2° TB_CITAS (+ slot OCUPADO)
            cita = Cita(
                paciente=paciente,
                especialista=especialista,
                horario=h,
                id_paquete_usado=paquete.pk if paquete is not None else None,
                modalidad=modalidad,
                direccion_domicilio=(direccion_domicilio or None)
                if modalidad == C.Modalidad.DOMICILIO
                else None,
                estado_cita=C.EstadoCita.PENDIENTE,
                motivo_consulta=motivo_consulta,
                alerta_roja_activa=contexto.alerta_roja,
            )
            cita.save()
            h.estado_slot = C.EstadoSlot.OCUPADO
            h.save(update_fields=["estado_slot"])

            if contexto.id_pago is not None:
                PagosVoucher.vincular(contexto.id_pago, cita)

            # 3° TB_HISTORIAL_CITAS (la auditoría la escribe AuditableModel.save)
            _registrar_historial(cita, "", C.EstadoCita.PENDIENTE, "Reserva de cita", usuario)

            if contexto.alerta_roja:  # F17
                _crear_notificaciones(cita, C.TipoEvento.ALERTA_ROJA, especialista.persona)
                transaction.on_commit(
                    lambda: alerta_roja_detectada.send(
                        sender=Cita,
                        id_cita=cita.pk,
                        id_paciente=paciente.pk,
                        id_especialista=especialista.pk,
                    )
                )
            transaction.on_commit(lambda: SlotLock.liberar(horario.pk, uid))
    except IntegrityError as exc:
        if estado_lock == NUEVO:
            SlotLock.liberar(horario.pk, uid)
        raise ConflictoConcurrenciaError(
            "La franja ya fue reservada.", codigo="HORARIO_OCUPADO"
        ) from exc
    except Exception:
        if estado_lock == NUEVO:
            SlotLock.liberar(horario.pk, uid)
        raise

    if modalidad == C.Modalidad.VIRTUAL:
        _intentar_aprovisionar_meet(cita)
    return cita


# ═══════════════════════════ Transiciones (EDU-0013) ═══════════════════════════
def _aplicar_transicion(
    cita: Cita,
    horarios: dict[str, Horario],
    nuevo_estado: str,
    usuario,
    motivo: str,
) -> None:
    anterior = cita.estado_cita
    if nuevo_estado not in C.TRANSICIONES.get(anterior, frozenset()):
        raise TransicionInvalidaError(
            f"Transición no permitida: {anterior} → {nuevo_estado}.", codigo="TRANSICION_INVALIDA"
        )
    horario = horarios[str(cita.horario_id)]
    if nuevo_estado == C.EstadoCita.CANCELADA and not (motivo or "").strip():
        raise ReglaNegocioError("El motivo es obligatorio para cancelar.", codigo="MOTIVO_OBLIGATORIO")
    if nuevo_estado == C.EstadoCita.NO_ASISTIO and horario.inicio_utc > timezone.now():
        raise ReglaNegocioError(
            "No se puede marcar inasistencia antes de la hora de la cita.", codigo="NO_ASISTIO_PREMATURO"
        )

    campos = ["estado_cita"]
    if nuevo_estado in C.ESTADOS_LIBERAN_SLOT:
        horario.estado_slot = C.EstadoSlot.LIBRE
        horario.save(update_fields=["estado_slot"])
        _anular_recordatorios_pendientes(cita)
    if nuevo_estado == C.EstadoCita.ATENDIDA:
        if cita.id_paquete_usado:
            PaquetesSesiones.descontar_sesion(cita.id_paquete_usado)
            cita.sesion_descontada = True
            campos.append("sesion_descontada")
        cita.elegible_liquidacion = True
        campos.append("elegible_liquidacion")

    cita.estado_cita = nuevo_estado
    cita.save(update_fields=campos)
    _registrar_historial(cita, anterior, nuevo_estado, motivo, usuario)

    # Efectos colaterales
    if nuevo_estado == C.EstadoCita.CONFIRMADA:
        _notificar_confirmacion(cita)
    elif nuevo_estado == C.EstadoCita.CANCELADA:
        _crear_notificaciones(cita, C.TipoEvento.CANCELACION, _persona_contacto(cita))
    elif nuevo_estado == C.EstadoCita.REPROGRAMADA:
        _crear_notificaciones(cita, C.TipoEvento.REPROGRAMACION, _persona_contacto(cita))
    elif nuevo_estado == C.EstadoCita.EN_ATENCION:  # F15
        transaction.on_commit(
            lambda: cita_en_atencion.send(
                sender=Cita,
                id_cita=cita.pk,
                id_paciente=cita.paciente_id,
                id_especialista=cita.especialista_id,
            )
        )
    elif nuevo_estado == C.EstadoCita.ATENDIDA:  # F18
        transaction.on_commit(
            lambda: cita_atendida.send(
                sender=Cita, id_cita=cita.pk, id_especialista=cita.especialista_id
            )
        )


def transicionar_estado(*, id_cita, nuevo_estado: str, usuario, motivo: str = "") -> Cita:
    if nuevo_estado == C.EstadoCita.REPROGRAMADA:
        raise ReglaNegocioError(
            "Para reprogramar use el endpoint /reprogramar/ (requiere nueva franja).",
            codigo="USAR_REPROGRAMAR",
        )
    with transaction.atomic():
        cita, horarios = _bloquear_cita(id_cita)
        _aplicar_transicion(cita, horarios, nuevo_estado, usuario, motivo)
    return cita


# ═══════════════════════════ Reprogramación (EDU-0012) ═══════════════════════════
def _validar_ventana_reprogramacion(horario: Horario, usuario, motivo: str, ahora: datetime) -> None:
    inicio = horario.inicio_utc
    if inicio <= ahora:
        raise ReglaNegocioError("La cita ya inició o ya pasó.", codigo="CITA_YA_INICIADA")
    if inicio - ahora >= timedelta(hours=C.HORAS_MIN_REPROGRAMACION):
        return
    # Excepción de caso fortuito: mismo día de la cita y antes de las 08:00 (America/Lima)
    local = ahora.astimezone(C.TZ_LIMA)
    inicio_local = inicio.astimezone(C.TZ_LIMA)
    if local.date() != inicio_local.date() or local.time() >= C.HORA_LIMITE_EXCEPCION:
        raise ReglaNegocioError(
            "Faltan menos de 24 horas: solo se admite caso fortuito registrado antes de las "
            "08:00 a.m. del día de la cita.",
            codigo="REPROGRAMACION_FUERA_DE_VENTANA",
        )
    if len((motivo or "").strip()) < C.MIN_CARACTERES_MOTIVO_EXCEPCION:
        raise ReglaNegocioError(
            f"La excepción de caso fortuito exige un motivo de al menos "
            f"{C.MIN_CARACTERES_MOTIVO_EXCEPCION} caracteres.",
            codigo="MOTIVO_EXCEPCION_CORTO",
        )
    if _rol(usuario) not in C.ROLES_EXCEPCION_REPROGRAMACION:
        raise PermissionDenied("Su rol no puede registrar excepciones de reprogramación.")


def reprogramar_cita(*, id_cita, id_nuevo_horario, usuario, motivo_cambio: str) -> Cita:
    ahora = timezone.now()
    try:
        previa = Cita.objects.select_related(
            "horario", "paciente__persona", "paciente__apoderado__persona", "especialista"
        ).get(pk=id_cita)
    except Cita.DoesNotExist as exc:
        raise NotFound("Cita inexistente.") from exc
    if previa.estado_cita not in (C.EstadoCita.PENDIENTE, C.EstadoCita.CONFIRMADA):
        raise TransicionInvalidaError(
            f"Una cita en estado {previa.estado_cita} no puede reprogramarse.",
            codigo="TRANSICION_INVALIDA",
        )
    if str(previa.horario_id) == str(id_nuevo_horario):
        raise ReglaNegocioError("La nueva franja debe ser distinta a la actual.", codigo="MISMO_HORARIO")

    _validar_ventana_reprogramacion(previa.horario, usuario, motivo_cambio, ahora)

    nuevo_horario = _obtener_horario(id_nuevo_horario)
    if nuevo_horario.especialista.especialidad_id != previa.especialista.especialidad_id:
        raise ReglaNegocioError(
            "La nueva franja debe pertenecer a la misma especialidad.", codigo="ESPECIALIDAD_DISTINTA"
        )
    if not nuevo_horario.especialista.activo:
        raise ReglaNegocioError("El especialista destino no está activo.", codigo="ESPECIALISTA_INACTIVO")

    contexto = evaluar_precondiciones(
        paciente=previa.paciente,
        especialidad=nuevo_horario.especialista.especialidad,
        modalidad=previa.modalidad,
        direccion_domicilio=previa.direccion_domicilio or "",
        id_paquete=previa.id_paquete_usado,
        excluir_cita_id=previa.pk,
        omitir_financiero=previa.id_paquete_usado is None,  # pago ya validado en la cita origen
    )
    contexto.exigir()

    uid = str(usuario.pk)
    estado_lock = SlotLock.asegurar(nuevo_horario.pk, uid)
    if estado_lock is None:
        raise ConflictoConcurrenciaError(
            "La nueva franja está siendo reservada por otro usuario.", codigo="HORARIO_LOCK_AJENO"
        )

    try:
        with transaction.atomic():
            # 1° horarios (viejo + nuevo, orden canónico)  2° cita original
            cita, horarios = _bloquear_cita(previa.pk, extra_horarios=[nuevo_horario.pk])
            if cita.estado_cita not in (C.EstadoCita.PENDIENTE, C.EstadoCita.CONFIRMADA):
                raise TransicionInvalidaError(
                    f"La cita cambió a {cita.estado_cita} durante la operación.",
                    codigo="TRANSICION_INVALIDA",
                )
            h_nuevo = horarios[str(nuevo_horario.pk)]
            _validar_slot_reservable(h_nuevo)

            nueva = Cita(
                paciente_id=cita.paciente_id,
                especialista=nuevo_horario.especialista,
                horario=h_nuevo,
                cita_origen=cita,
                id_paquete_usado=cita.id_paquete_usado,
                modalidad=cita.modalidad,
                direccion_domicilio=cita.direccion_domicilio,
                estado_cita=cita.estado_cita,
                motivo_consulta=cita.motivo_consulta,
                alerta_roja_activa=cita.alerta_roja_activa,
            )
            nueva.save()
            h_nuevo.estado_slot = C.EstadoSlot.OCUPADO
            h_nuevo.save(update_fields=["estado_slot"])
            _registrar_historial(
                nueva,
                "",
                nueva.estado_cita,
                f"Reprogramación de {cita.codigo_cita}: {motivo_cambio}",
                usuario,
            )

            # Original → REPROGRAMADA: libera el slot anterior + historial + notificación
            _aplicar_transicion(cita, horarios, C.EstadoCita.REPROGRAMADA, usuario, motivo_cambio)

            if cita.id_paquete_usado is None:
                PagosVoucher.reasignar(cita, nueva)
            if nueva.estado_cita == C.EstadoCita.CONFIRMADA:
                _programar_recordatorio(nueva, _persona_contacto(previa))
            transaction.on_commit(lambda: SlotLock.liberar(nuevo_horario.pk, uid))
    except IntegrityError as exc:
        if estado_lock == NUEVO:
            SlotLock.liberar(nuevo_horario.pk, uid)
        raise ConflictoConcurrenciaError("La nueva franja ya fue reservada.", codigo="HORARIO_OCUPADO") from exc
    except Exception:
        if estado_lock == NUEVO:
            SlotLock.liberar(nuevo_horario.pk, uid)
        raise

    if nueva.modalidad == C.Modalidad.VIRTUAL:
        _intentar_aprovisionar_meet(nueva)
    return nueva


# ═══════════════════════════ Horarios (EDU-0017) ═══════════════════════════
def bloquear_slot_temporal(*, id_horario, usuario) -> dict:
    uid = str(usuario.pk)
    estado_lock = None
    try:
        with transaction.atomic():
            h = _bloquear_horarios([id_horario])[str(id_horario)]
            if h.estado_slot in (C.EstadoSlot.OCUPADO, C.EstadoSlot.BLOQUEADO):
                raise ConflictoConcurrenciaError(
                    "La franja no está disponible.", codigo="HORARIO_NO_DISPONIBLE"
                )
            if h.inicio_utc <= timezone.now():
                raise ReglaNegocioError("La franja seleccionada ya pasó.", codigo="HORARIO_PASADO")
            estado_lock = SlotLock.asegurar(h.pk, uid)
            if estado_lock is None:
                raise ConflictoConcurrenciaError(
                    "La franja está siendo reservada por otro usuario.", codigo="HORARIO_LOCK_AJENO"
                )
            if h.estado_slot != C.EstadoSlot.RESERVADO_TEMP:
                h.estado_slot = C.EstadoSlot.RESERVADO_TEMP
                h.save(update_fields=["estado_slot"])
    except Exception:
        if estado_lock == NUEVO:
            SlotLock.liberar(id_horario, uid)
        raise
    ttl = SlotLock.ttl(id_horario)
    return {
        "id_horario": str(id_horario),
        "estado_slot": C.EstadoSlot.RESERVADO_TEMP,
        "ttl_segundos": ttl,
        "expira_en": (timezone.now() + timedelta(seconds=ttl)).isoformat(),
    }


def liberar_slot_temporal(*, id_horario, usuario) -> None:
    uid = str(usuario.pk)
    with transaction.atomic():
        h = _bloquear_horarios([id_horario])[str(id_horario)]
        if h.estado_slot != C.EstadoSlot.RESERVADO_TEMP:
            return
        if SlotLock.propietario(h.pk) not in (uid, None):
            raise ConflictoConcurrenciaError(
                "La franja está reservada por otro usuario.", codigo="HORARIO_LOCK_AJENO"
            )
        SlotLock.liberar(h.pk, uid)
        h.estado_slot = C.EstadoSlot.LIBRE
        h.save(update_fields=["estado_slot"])


def liberar_slots_expirados() -> int:
    """Celery Beat: slots RESERVADO_TEMP cuyo lock Redis ya expiró vuelven a LIBRE."""
    liberados = 0
    candidatos = list(
        Horario.objects.filter(estado_slot=C.EstadoSlot.RESERVADO_TEMP).values_list("pk", flat=True)
    )
    for pk in candidatos:
        if SlotLock.propietario(pk) is not None:
            continue
        with transaction.atomic():
            h = (
                Horario.objects.select_for_update(skip_locked=True)
                .filter(pk=pk, estado_slot=C.EstadoSlot.RESERVADO_TEMP)
                .first()
            )
            if h is not None and SlotLock.propietario(pk) is None:
                h.estado_slot = C.EstadoSlot.LIBRE
                h.save(update_fields=["estado_slot"])
                liberados += 1
    return liberados


def bloquear_horario(*, id_horario, bloquear: bool, usuario) -> Horario:
    with transaction.atomic():
        h = _bloquear_horarios([id_horario])[str(id_horario)]
        if bloquear:
            if h.estado_slot != C.EstadoSlot.LIBRE:
                raise ConflictoConcurrenciaError(
                    "Solo se puede bloquear una franja LIBRE; cancele o reprograme la cita asociada.",
                    codigo="HORARIO_NO_LIBRE",
                )
            h.estado_slot = C.EstadoSlot.BLOQUEADO
        else:
            if h.estado_slot != C.EstadoSlot.BLOQUEADO:
                raise ReglaNegocioError("La franja no está bloqueada.", codigo="HORARIO_NO_BLOQUEADO")
            h.estado_slot = C.EstadoSlot.LIBRE
        h.save(update_fields=["estado_slot"])
    return h


def eliminar_horario(*, id_horario, usuario) -> None:
    with transaction.atomic():
        h = _bloquear_horarios([id_horario])[str(id_horario)]
        if h.estado_slot != C.EstadoSlot.LIBRE:
            raise ConflictoConcurrenciaError(
                "Solo se puede eliminar una franja LIBRE; cancele o reprograme la cita asociada.",
                codigo="HORARIO_NO_LIBRE",
            )
        h.delete()  # baja lógica auditada


def generar_horarios_lote(
    *,
    usuario,
    id_especialista,
    fecha_inicio,
    fecha_fin,
    dias_semana: list[str],
    hora_inicio_jornada,
    hora_fin_jornada,
    duracion_bloque_min: int,
    consultorio_ubicacion: str = "",
) -> list[Horario]:
    dias = {DIAS_SEMANA[d] for d in dias_semana}
    delta = timedelta(minutes=duracion_bloque_min)

    nuevos: list[tuple] = []
    dia = fecha_inicio
    while dia <= fecha_fin:
        if dia.weekday() in dias:
            cursor = datetime.combine(dia, hora_inicio_jornada)
            limite = datetime.combine(dia, hora_fin_jornada)
            while cursor + delta <= limite:
                nuevos.append((dia, cursor.time(), (cursor + delta).time()))
                cursor += delta
        dia += timedelta(days=1)

    maximo = getattr(settings, "CITAS_MAX_SLOTS_LOTE", 600)
    if not nuevos:
        raise ReglaNegocioError("El rango y los días indicados no generan ninguna franja.", codigo="LOTE_VACIO")
    if len(nuevos) > maximo:
        raise ReglaNegocioError(
            f"El lote generaría {len(nuevos)} franjas (máximo {maximo}).", codigo="LOTE_EXCEDE_MAXIMO"
        )

    with transaction.atomic():
        try:
            # Serializa generaciones concurrentes sobre el mismo especialista
            especialista = Especialista.objects.select_for_update(nowait=True).get(pk=id_especialista)
        except Especialista.DoesNotExist as exc:
            raise NotFound("Especialista inexistente.") from exc
        except OperationalError as exc:
            raise ConflictoConcurrenciaError(
                "Hay otra generación de horarios en curso para este especialista.",
                codigo="LOTE_EN_CURSO",
            ) from exc
        if not especialista.activo:
            raise ReglaNegocioError("El especialista no está activo.", codigo="ESPECIALISTA_INACTIVO")

        existentes: dict = {}
        for fecha, ini, fin in Horario.objects.filter(
            especialista=especialista, fecha__range=(fecha_inicio, fecha_fin)
        ).values_list("fecha", "hora_inicio", "hora_fin"):
            existentes.setdefault(fecha, []).append((ini, fin))

        conflictos = [
            f"{fecha} {ini:%H:%M}-{fin:%H:%M}"
            for fecha, ini, fin in nuevos
            if any(ini < e_fin and fin > e_ini for e_ini, e_fin in existentes.get(fecha, []))
        ]
        if conflictos:
            raise ConflictoConcurrenciaError(
                f"{len(conflictos)} franja(s) se solapan con horarios existentes.",
                codigo="HORARIO_SOLAPADO",
                conflictos=conflictos[:20],
            )

        creados = []
        for fecha, ini, fin in nuevos:
            h = Horario(
                especialista=especialista,
                fecha=fecha,
                hora_inicio=ini,
                hora_fin=fin,
                consultorio_ubicacion=consultorio_ubicacion,
            )
            h.save()  # una auditoría por franja (rule 3)
            creados.append(h)
    return creados


# ═══════════════════════════ Especialistas (EDU-0016) ═══════════════════════════
def crear_especialista(*, id_persona=None, persona: dict | None = None, id_especialidad, **datos) -> Especialista:
    with transaction.atomic():
        if id_persona:
            try:
                persona_obj = Persona.objects.get(pk=id_persona)
            except Persona.DoesNotExist as exc:
                raise NotFound("Persona inexistente.") from exc
        else:
            if Persona.all_objects.filter(nro_documento=persona["nro_documento"]).exists():
                raise ConflictoConcurrenciaError(
                    "Ya existe una persona con ese documento; envíe id_persona.", codigo="PERSONA_DUPLICADA"
                )
            persona_obj = Persona(**persona)
            persona_obj.save()
        if Especialista.all_objects.filter(pk=persona_obj.pk).exists():
            raise ConflictoConcurrenciaError("La persona ya es especialista.", codigo="ESPECIALISTA_DUPLICADO")
        try:
            especialidad = Especialidad.objects.get(pk=id_especialidad)
        except Especialidad.DoesNotExist as exc:
            raise NotFound("Especialidad inexistente.") from exc
        esp = Especialista(persona=persona_obj, especialidad=especialidad, **datos)
        esp.save()
    return esp


def dar_baja_especialista(*, especialista: Especialista, usuario) -> None:
    hoy = timezone.now().astimezone(C.TZ_LIMA).date()
    with transaction.atomic():
        esp = Especialista.objects.select_for_update().get(pk=especialista.pk)
        if Cita.objects.filter(
            especialista=esp, estado_cita__in=C.ESTADOS_AGENDA_VIGENTE, horario__fecha__gte=hoy
        ).exists():
            raise ConflictoConcurrenciaError(
                "El especialista tiene citas vigentes; cancélelas o reprográmelas antes de la baja.",
                codigo="ESPECIALISTA_CON_CITAS",
            )
        esp.activo = False
        esp.save(update_fields=["activo"])
        esp.delete()  # baja lógica auditada
