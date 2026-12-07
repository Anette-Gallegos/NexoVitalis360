"""
Reglas de negocio del PKG-03. Toda mutación corre en transaction.atomic() y pasa por
AuditableModel.save(), que registra payload_before/payload_after en TB_AUDITORIA_LOGS
(usuario e IP los fija AuditViewMixin en la vista).

Los servicios reciben un `Actor` (usuario + perfil de especialista + rol).
"""
import hashlib
import logging
import re
import uuid

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import connection, transaction
from django.db.models import Count, Q
from django.db.models.functions import Length
from django.utils import timezone

from apps.citas.models import Cita, Especialidad
from apps.filiacion.models import Consentimiento, Paciente, Pretriaje

from . import catalogo_cie10, pdf, plantillas
from . import constants as C
from .exceptions import ErrorNegocio, conflicto, invalido, no_encontrado, prohibido
from .models import (
    DerivacionClinica,
    DiagnosticoCIE10,
    DocumentoComplementario,
    EvolucionSesion,
    HistoriaClinica,
    RecetaMedica,
)
from .permissions import COMPLETO, DENEGADO, METADATA, Actor, modo_paciente
from .signals import evolucion_cerrada

logger = logging.getLogger(__name__)

CAMPOS_EVOLUCION_EDITABLES = (
    "anamnesis", "examen_fisico_mental", "plan_terapeutico", "datos_estructurados", "notas_libres",
)
_OBLIGATORIOS_CIERRE = (
    ("anamnesis", "anamnesis"),
    ("examen_fisico_mental", "examen físico / mental"),
    ("plan_terapeutico", "plan terapéutico"),
)
_RE_CODIGO_CIE10 = re.compile(r"^[A-Z]\d{2}(\.[0-9A-Z]{1,4})?$")
_FIRMAS_ARCHIVO = (
    (b"%PDF-", "application/pdf", "pdf"),
    (b"\xff\xd8\xff", "image/jpeg", "jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
)


# ═════════════════════════ Utilidades ═════════════════════════
def tiene_consentimiento_vigente(paciente) -> bool:
    return Consentimiento.objects.filter(
        paciente=paciente, tipo_consentimiento="GENERAL", firmado=True, vigente=True
    ).exists()


def _bloquear_evolucion(evolucion_id) -> EvolucionSesion:
    evo = (
        EvolucionSesion.objects.select_for_update(of=("self",))
        .select_related("historia__paciente__persona", "especialidad", "especialista__persona", "cita")
        .filter(pk=evolucion_id)
        .first()
    )
    if evo is None:
        raise no_encontrado("EVOLUCION_NO_ENCONTRADA", "La evolución no existe.")
    return evo


def _exigir_autor(evo: EvolucionSesion, actor: Actor) -> None:
    if not actor.es_especialista or evo.especialista_id != actor.especialista.pk:
        raise prohibido(
            "NO_ES_AUTOR",
            "Solo el especialista que atendió la sesión puede modificar esta evolución.",
        )


def _exigir_editable(evo: EvolucionSesion, actor: Actor) -> None:
    """Orden: cerrada → ventana 72 h → autoría. Ningún rol (ni Administrador) escapa a esto."""
    if evo.firmado_cerrado:
        raise prohibido(
            "EVOLUCION_CERRADA",
            "La evolución está firmada y cerrada. Para corregirla cree una nota aclaratoria en una nueva evolución.",
        )
    if not evo.ventana_vigente:
        raise prohibido(
            "VENTANA_72H_VENCIDA",
            f"Transcurrieron más de {C.VENTANA_EDICION_HORAS} horas desde el registro; la evolución ya no puede editarse.",
            {"vencio_en": evo.ventana_edicion_vence.isoformat()},
        )
    _exigir_autor(evo, actor)


def _sha256(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()


def _borrar_archivo(ruta: str) -> None:
    try:
        default_storage.delete(ruta)
    except Exception:  # noqa: BLE001 — limpieza best-effort
        logger.exception("No se pudo limpiar el archivo huérfano %s", ruta)


def _leer_archivo(ruta: str) -> bytes:
    try:
        with default_storage.open(ruta, "rb") as fh:
            return fh.read()
    except Exception as exc:  # noqa: BLE001
        logger.exception("Archivo no disponible en el almacenamiento: %s", ruta)
        raise no_encontrado("ARCHIVO_NO_DISPONIBLE", "El archivo no está disponible en el almacenamiento.") from exc


# ═════════════════════════ Historia clínica ═════════════════════════
def _siguiente_codigo_expediente() -> str:
    """HC-YYYY-XXXX. El lock consultivo serializa la generación del correlativo anual."""
    with connection.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(%s)", [C.LOCK_EXPEDIENTE_KEY])
    anio = timezone.now().astimezone(C.TZ_LIMA).year
    prefijo = f"HC-{anio}-"
    ultimo = (
        HistoriaClinica.all_objects.filter(nro_expediente_clinico__startswith=prefijo)
        .order_by(Length("nro_expediente_clinico").desc(), "-nro_expediente_clinico")
        .values_list("nro_expediente_clinico", flat=True)
        .first()
    )
    n = int(ultimo.rsplit("-", 1)[1]) + 1 if ultimo else 1
    return f"{prefijo}{n:04d}"


@transaction.atomic
def abrir_historia(paciente: Paciente) -> tuple[HistoriaClinica, bool]:
    """Aperturo automático e idempotente del expediente único del paciente (1:1)."""
    # Serializa aperturas concurrentes del mismo paciente.
    Paciente.objects.select_for_update(of=("self",)).get(pk=paciente.pk)
    existente = HistoriaClinica.objects.filter(paciente_id=paciente.pk).first()
    if existente:
        return existente, False
    if not tiene_consentimiento_vigente(paciente):
        raise conflicto(
            "SIN_CONSENTIMIENTO_VIGENTE",
            "No se puede aperturar la historia clínica: el paciente no tiene consentimiento informado vigente y firmado.",
        )
    historia = HistoriaClinica.objects.create(
        paciente=paciente, nro_expediente_clinico=_siguiente_codigo_expediente()
    )
    return historia, True


@transaction.atomic
def actualizar_resumen_basal(*, actor: Actor, paciente_id, resumen: str) -> HistoriaClinica:
    if not actor.relacionado_con(paciente_id):
        raise prohibido("SIN_RELACION_CLINICA", "Solo un especialista con atención al paciente puede actualizar el resumen basal.")
    historia = HistoriaClinica.objects.select_for_update().filter(paciente_id=paciente_id).first()
    if historia is None:
        raise conflicto("SIN_HISTORIA", "El paciente aún no tiene historia clínica; se abre con la primera evolución.")
    historia.resumen_basal = resumen
    historia.save(update_fields=["resumen_basal"])
    return historia


def construir_expediente(actor: Actor, paciente_id) -> dict:
    paciente = Paciente.objects.select_related("persona").filter(pk=paciente_id).first()
    if paciente is None:
        raise no_encontrado("PACIENTE_NO_ENCONTRADO", "El paciente no existe.")
    modo = modo_paciente(actor, paciente_id)
    if modo == DENEGADO:
        raise prohibido("SIN_RELACION_CLINICA", "No tiene acceso al expediente de este paciente.")

    historia = HistoriaClinica.objects.filter(paciente=paciente).first()
    ultimo = Pretriaje.objects.filter(paciente=paciente).order_by("-fecha_registro").first()
    persona = paciente.persona

    evos = EvolucionSesion.objects.filter(historia=historia) if historia else EvolucionSesion.objects.none()
    if actor.areas_admin is not None:
        evos = evos.filter(especialidad__area_clinica__in=actor.areas_admin)
    agg = evos.aggregate(
        total=Count("pk"),
        borradores=Count("pk", filter=Q(firmado_cerrado=False)),
        cerradas=Count("pk", filter=Q(firmado_cerrado=True)),
    )
    conteos = {
        "evoluciones": agg["total"],
        "borradores": agg["borradores"],
        "cerradas": agg["cerradas"],
        "recetas": RecetaMedica.objects.filter(evolucion__in=evos.values("pk")).count(),
        "derivaciones_pendientes": DerivacionClinica.objects.filter(
            paciente=paciente, estado_validacion=C.EstadoDerivacion.PENDIENTE
        ).count(),
    }
    clinico = modo == COMPLETO
    if clinico:
        conteos["documentos"] = (
            DocumentoComplementario.objects.filter(historia=historia).count() if historia else 0
        )

    alerta = {"activa": bool(ultimo and ultimo.alerta_roja)}
    if clinico and ultimo:
        alerta.update(
            clasificacion_urgencia=ultimo.clasificacion_urgencia,
            fecha_registro=ultimo.fecha_registro,
            signos_vitales={
                "peso_kg": ultimo.peso_kg, "talla_cm": ultimo.talla_cm, "temperatura_c": ultimo.temperatura_c,
                "presion_arterial": ultimo.presion_arterial, "frecuencia_cardiaca": ultimo.frecuencia_cardiaca,
                "saturacion_o2": ultimo.saturacion_o2,
            },
        )

    cabecera = {
        "id_paciente": paciente.pk,
        "codigo_paciente": paciente.codigo_paciente,
        "nombre_completo": f"{persona.nombres} {persona.apellidos}",
        "tipo_documento": persona.tipo_documento,
        "nro_documento": persona.nro_documento,
        "edad": paciente.edad_calculada,
        "caso_psicologico_complejo": paciente.caso_psicologico_complejo,
        "nro_expediente_clinico": historia.nro_expediente_clinico if historia else None,
    }
    if clinico:
        cabecera.update(tipo_sangre=paciente.tipo_sangre, alergias_cronicas=paciente.alergias_cronicas)

    return {
        "contenido": modo,
        "tiene_historia": historia is not None,
        "fecha_apertura": historia.fecha_apertura if historia else None,
        "cabecera": cabecera,
        "alerta_roja": alerta,
        "resumen_basal": (historia.resumen_basal if historia else "") if clinico else None,
        "conteos": conteos,
    }


# ═════════════════════════ Evoluciones ═════════════════════════
@transaction.atomic
def crear_evolucion(
    *, actor: Actor, paciente_id, id_cita, anamnesis="", examen_fisico_mental="", plan_terapeutico="",
    datos_estructurados=None, notas_libres="", id_evolucion_origen=None,
) -> EvolucionSesion:
    if not actor.es_especialista:
        raise prohibido("SIN_PERFIL_ESPECIALISTA", "Solo un especialista clínico activo puede registrar evoluciones.")
    esp = actor.especialista

    cita = (
        Cita.objects.select_for_update(of=("self",)).select_related("paciente__persona").filter(pk=id_cita).first()
    )
    if cita is None:
        raise no_encontrado("CITA_NO_ENCONTRADA", "La cita no existe.")
    if cita.paciente_id != paciente_id:
        raise conflicto("CITA_NO_CORRESPONDE_PACIENTE", "La cita pertenece a otro paciente.")
    if cita.especialista_id != esp.pk:
        raise prohibido("CITA_AJENA", "Solo puede registrar evoluciones sobre sus propias citas.")
    if cita.estado_cita not in C.ESTADOS_CITA_VINCULABLES:
        raise conflicto(
            "CITA_NO_VINCULABLE",
            "La evolución solo se vincula a citas en estado EN_ATENCION o ATENDIDA.",
            {"estado_cita": cita.estado_cita},
        )
    paciente = cita.paciente
    if not tiene_consentimiento_vigente(paciente):
        raise conflicto(
            "SIN_CONSENTIMIENTO_VIGENTE",
            "El paciente no tiene consentimiento informado vigente y firmado.",
        )
    if EvolucionSesion.all_objects.filter(cita=cita).exists():
        raise conflicto("EVOLUCION_YA_EXISTE", "La cita ya tiene una evolución registrada.")

    historia, _ = abrir_historia(paciente)
    datos = plantillas.validar_datos_estructurados(esp.especialidad.area_clinica, datos_estructurados)

    origen = None
    if id_evolucion_origen:
        origen = EvolucionSesion.objects.filter(pk=id_evolucion_origen, historia=historia).first()
        if origen is None:
            raise no_encontrado("EVOLUCION_ORIGEN_NO_ENCONTRADA", "La evolución a aclarar no existe en este expediente.")
        if not origen.firmado_cerrado:
            raise invalido("ORIGEN_NO_CERRADA", "Solo se aclaran evoluciones ya cerradas; la actual aún puede editarse.")

    # Paciente bloqueado en abrir_historia ⇒ el conteo es seguro frente a concurrencia.
    nro = EvolucionSesion.objects.filter(historia=historia, especialidad=esp.especialidad).count() + 1
    return EvolucionSesion.objects.create(
        historia=historia, cita=cita, especialista=esp, especialidad=esp.especialidad,
        evolucion_origen=origen, nro_sesion_consecutivo=nro, anamnesis=anamnesis,
        examen_fisico_mental=examen_fisico_mental, plan_terapeutico=plan_terapeutico,
        datos_estructurados=datos, notas_libres=notas_libres,
    )


@transaction.atomic
def actualizar_evolucion(*, actor: Actor, evolucion_id, cambios: dict) -> EvolucionSesion:
    evo = _bloquear_evolucion(evolucion_id)
    _exigir_editable(evo, actor)  # 403 si cerrada, fuera de 72 h o no es el autor

    campos = []
    for campo in CAMPOS_EVOLUCION_EDITABLES:
        if campo not in cambios:
            continue
        valor = cambios[campo]
        if campo == "datos_estructurados":
            valor = plantillas.validar_datos_estructurados(evo.especialidad.area_clinica, valor)
        setattr(evo, campo, valor)
        campos.append(campo)
    if campos:
        # AuditableModel.save() guarda la versión anterior en payload_before.
        evo.save(update_fields=campos)
    return evo


@transaction.atomic
def firmar_cerrar(*, actor: Actor, evolucion_id) -> EvolucionSesion:
    evo = _bloquear_evolucion(evolucion_id)
    if evo.firmado_cerrado:
        raise prohibido("EVOLUCION_CERRADA", "La evolución ya está firmada y cerrada.")
    # Firmar no modifica contenido, por eso sigue permitido pasadas las 72 h
    # (si no, un borrador vencido dejaría la cita sin poder pasar a ATENDIDA).
    _exigir_autor(evo, actor)

    faltantes = [etq for campo, etq in _OBLIGATORIOS_CIERRE if not (getattr(evo, campo) or "").strip()]
    if faltantes:
        raise invalido(
            "CAMPOS_OBLIGATORIOS_INCOMPLETOS",
            "Complete los campos obligatorios antes de firmar: " + ", ".join(faltantes) + ".",
            {"campos": faltantes},
        )
    if not DiagnosticoCIE10.objects.filter(evolucion=evo).exists():
        raise conflicto("DIAGNOSTICO_REQUERIDO", "Registre al menos un diagnóstico CIE-10 antes de firmar y cerrar.")

    evo.firmado_cerrado = True
    evo.fecha_cierre = timezone.now()
    evo.firmado_por = actor.user
    evo.save(update_fields=["firmado_cerrado", "fecha_cierre", "firmado_por"])

    transaction.on_commit(
        lambda: evolucion_cerrada.send(sender=EvolucionSesion, evolucion=evo, usuario=actor.user)
    )
    return evo


# ═════════════════════════ Diagnósticos ═════════════════════════
@transaction.atomic
def asignar_diagnostico(
    *, actor: Actor, evolucion_id, codigo_cie10, descripcion_cie10, tipo_diagnostico, sistema_codificacion="CIE10"
) -> DiagnosticoCIE10:
    evo = _bloquear_evolucion(evolucion_id)
    _exigir_editable(evo, actor)

    codigo = (codigo_cie10 or "").strip().upper()
    if not _RE_CODIGO_CIE10.match(codigo):
        raise invalido("CODIGO_CIE10_INVALIDO", "El código no tiene formato CIE-10 (ej. F84.0).")
    descripcion = (descripcion_cie10 or "").strip() or catalogo_cie10.descripcion_de(codigo)
    if not descripcion:
        raise invalido("DESCRIPCION_REQUERIDA", "Indique la descripción del diagnóstico (código fuera del catálogo).")
    if DiagnosticoCIE10.objects.filter(evolucion=evo, codigo_cie10=codigo).exists():
        raise conflicto("DIAGNOSTICO_DUPLICADO", "Ese código ya está asignado a la evolución.")
    return DiagnosticoCIE10.objects.create(
        evolucion=evo, codigo_cie10=codigo, descripcion_cie10=descripcion[:255],
        tipo_diagnostico=tipo_diagnostico, sistema_codificacion=sistema_codificacion,
    )


@transaction.atomic
def quitar_diagnostico(*, actor: Actor, evolucion_id, diagnostico_id) -> None:
    evo = _bloquear_evolucion(evolucion_id)
    _exigir_editable(evo, actor)
    diag = DiagnosticoCIE10.objects.filter(pk=diagnostico_id, evolucion=evo).first()
    if diag is None:
        raise no_encontrado("DIAGNOSTICO_NO_ENCONTRADO", "El diagnóstico no existe en esta evolución.")
    diag.delete()  # baja lógica auditada


# ═════════════════════════ Recetas ═════════════════════════
@transaction.atomic
def emitir_receta(*, actor: Actor, evolucion_id, medicamentos: list, indicaciones: str) -> RecetaMedica:
    evo = _bloquear_evolucion(evolucion_id)
    _exigir_editable(evo, actor)

    es_prescriptor = evo.especialidad.area_clinica == C.AREA_MEDICINA
    if medicamentos and not es_prescriptor:
        raise prohibido(
            "NO_PRESCRIPTOR",
            "Solo Medicina/Pediatría/Psiquiatría emite recetas farmacológicas; su especialidad emite indicaciones terapéuticas.",
        )
    paciente = evo.historia.paciente
    id_receta = uuid.uuid4()
    ahora = timezone.now()
    codigo = f"RX-{id_receta.hex[:8].upper()}"

    contenido = pdf.generar_receta_pdf(
        codigo=codigo, fecha_emision=ahora, paciente=paciente, especialista=evo.especialista,
        medicamentos=medicamentos, indicaciones=indicaciones, es_farmacologica=bool(medicamentos),
    )
    digest = _sha256(contenido)
    ruta = default_storage.save(
        f"historia_clinica/recetas/{paciente.pk}/{id_receta}.pdf", ContentFile(contenido)
    )
    try:
        return RecetaMedica.objects.create(
            id_receta=id_receta, evolucion=evo, paciente=paciente, medicamentos_posologia=medicamentos,
            indicaciones_generales=indicaciones, url_pdf_s3=ruta, firma_digital_hash=digest,
        )
    except Exception:
        _borrar_archivo(ruta)
        raise


def _receta_con_relaciones(receta_id):
    return (
        RecetaMedica.all_objects.select_related("evolucion__historia__paciente", "evolucion__especialidad")
        .filter(pk=receta_id)
        .first()
    )


def descargar_receta(*, actor: Actor, receta_id) -> tuple[bytes, str]:
    from .permissions import modo_evolucion

    receta = _receta_con_relaciones(receta_id)
    if receta is None:
        raise no_encontrado("RECETA_NO_ENCONTRADA", "La receta no existe.")
    if modo_evolucion(actor, receta.evolucion) not in (COMPLETO, METADATA):
        raise prohibido("SIN_ACCESO_CLINICO", "No tiene acceso a esta receta.")
    if receta.eliminacion_logica:
        raise conflicto("RECETA_ANULADA", "La receta fue anulada.")
    contenido = _leer_archivo(receta.url_pdf_s3)
    if _sha256(contenido) != receta.firma_digital_hash:
        logger.error("Integridad comprometida en receta %s", receta.pk)
        raise conflicto("INTEGRIDAD_COMPROMETIDA", "El PDF no coincide con su hash SHA-256 registrado.")
    return contenido, f"receta_{receta.pk.hex[:8]}.pdf"


@transaction.atomic
def anular_receta(*, actor: Actor, receta_id, motivo: str) -> RecetaMedica:
    receta = _receta_con_relaciones(receta_id)
    if receta is None:
        raise no_encontrado("RECETA_NO_ENCONTRADA", "La receta no existe.")
    evo = _bloquear_evolucion(receta.evolucion_id)
    _exigir_editable(evo, actor)  # tras el cierre ni la receta puede anularse
    if receta.eliminacion_logica:
        raise conflicto("RECETA_YA_ANULADA", "La receta ya estaba anulada.")
    receta.motivo_anulacion = motivo
    receta.eliminacion_logica = True
    receta.save(update_fields=["motivo_anulacion", "eliminacion_logica"])
    return receta


# ═════════════════════════ Documentos complementarios ═════════════════════════
def _detectar_archivo(contenido: bytes):
    for firma, mime, ext in _FIRMAS_ARCHIVO:
        if contenido.startswith(firma):
            return mime, ext
    return None


@transaction.atomic
def subir_documento(*, actor: Actor, paciente_id, tipo_documento, titulo, archivo, id_evolucion=None):
    if modo_paciente(actor, paciente_id) != COMPLETO:
        raise prohibido("SIN_ACCESO_CLINICO", "No tiene permiso para adjuntar documentos clínicos a este paciente.")
    historia = HistoriaClinica.objects.filter(paciente_id=paciente_id).first()
    if historia is None:
        raise conflicto("SIN_HISTORIA", "El paciente aún no tiene historia clínica.")
    evo = None
    if id_evolucion:
        evo = EvolucionSesion.objects.filter(pk=id_evolucion, historia=historia).first()
        if evo is None:
            raise no_encontrado("EVOLUCION_NO_ENCONTRADA", "La evolución indicada no pertenece a este expediente.")

    if archivo.size > C.MAX_DOCUMENTO_BYTES:
        raise ErrorNegocio("ARCHIVO_DEMASIADO_GRANDE", "El archivo supera los 15 MB.", http_status=413)
    contenido = archivo.read()
    tipo = _detectar_archivo(contenido[:16])
    if tipo is None:
        raise invalido("TIPO_ARCHIVO_NO_PERMITIDO", "Solo se admiten archivos PDF, JPG o PNG (verificado por firma real).")
    mime, ext = tipo

    id_doc = uuid.uuid4()
    ruta = default_storage.save(f"historia_clinica/documentos/{historia.pk}/{id_doc}.{ext}", ContentFile(contenido))
    try:
        return DocumentoComplementario.objects.create(
            id_documento=id_doc, historia=historia, evolucion=evo, tipo_documento=tipo_documento,
            titulo=titulo, url_archivo_s3=ruta, mime_type=mime, tamano_bytes=len(contenido),
            hash_integridad=_sha256(contenido), subido_por=actor.user,
        )
    except Exception:
        _borrar_archivo(ruta)
        raise


def descargar_documento(*, actor: Actor, documento_id) -> tuple[bytes, str, str]:
    doc = DocumentoComplementario.objects.select_related("historia").filter(pk=documento_id).first()
    if doc is None:
        raise no_encontrado("DOCUMENTO_NO_ENCONTRADO", "El documento no existe.")
    if modo_paciente(actor, doc.historia.paciente_id) != COMPLETO:
        raise prohibido("SIN_ACCESO_CLINICO", "No tiene acceso a este documento.")
    contenido = _leer_archivo(doc.url_archivo_s3)
    if doc.hash_integridad and _sha256(contenido) != doc.hash_integridad:
        raise conflicto("INTEGRIDAD_COMPROMETIDA", "El archivo no coincide con su hash SHA-256 registrado.")
    ext = "pdf" if doc.mime_type == "application/pdf" else doc.url_archivo_s3.rsplit(".", 1)[-1]
    return contenido, doc.mime_type, f"{doc.titulo[:80]}.{ext}"


@transaction.atomic
def baja_documento(*, actor: Actor, documento_id) -> None:
    doc = DocumentoComplementario.objects.select_for_update(of=("self",)).filter(pk=documento_id).first()
    if doc is None:
        raise no_encontrado("DOCUMENTO_NO_ENCONTRADO", "El documento no existe.")
    if not (actor.es_gerente or doc.subido_por_id == actor.user.pk):
        raise prohibido("NO_ES_AUTOR", "Solo quien subió el documento o el Gerente General puede darlo de baja.")
    doc.delete()  # baja lógica; el objeto en el storage se conserva para la bitácora forense


# ═════════════════════════ Derivaciones ═════════════════════════
@transaction.atomic
def generar_derivacion(
    *, actor: Actor, evolucion_id, id_especialidad_destino, urgencia, motivo
) -> DerivacionClinica:
    evo = _bloquear_evolucion(evolucion_id)
    _exigir_autor(evo, actor)  # la derivación es posterior al cierre, por eso no exige borrador
    destino = Especialidad.objects.filter(pk=id_especialidad_destino).first()
    if destino is None:
        raise no_encontrado("ESPECIALIDAD_NO_ENCONTRADA", "La especialidad de destino no existe.")
    if destino.pk == evo.especialidad_id:
        raise invalido("DESTINO_IGUAL_ORIGEN", "La derivación debe dirigirse a una especialidad distinta de la actual.")
    if DerivacionClinica.objects.filter(
        evolucion=evo, especialidad_destino=destino,
        estado_validacion__in=[C.EstadoDerivacion.PENDIENTE, C.EstadoDerivacion.VALIDADA],
    ).exists():
        raise conflicto("DERIVACION_DUPLICADA", "Ya existe una derivación activa hacia esa especialidad.")
    return DerivacionClinica.objects.create(
        evolucion=evo, paciente=evo.historia.paciente, especialista_origen=evo.especialista,
        especialidad_destino=destino, motivo_derivacion=motivo, urgencia=urgencia,
    )


def _es_gestion_de(actor: Actor, area_destino: str) -> bool:
    if actor.es_gerente or actor.es_secretaria:
        return True
    return actor.areas_admin is not None and area_destino in actor.areas_admin


@transaction.atomic
def cambiar_estado_derivacion(
    *, actor: Actor, derivacion_id, nuevo_estado, motivo: str = "", id_cita=None
) -> DerivacionClinica:
    der = (
        DerivacionClinica.objects.select_for_update(of=("self",))
        .select_related("especialidad_destino", "paciente")
        .filter(pk=derivacion_id)
        .first()
    )
    if der is None:
        raise no_encontrado("DERIVACION_NO_ENCONTRADA", "La derivación no existe.")

    area = der.especialidad_destino.area_clinica
    es_gestion = _es_gestion_de(actor, area)
    es_destino = actor.es_especialista and actor.especialista.especialidad_id == der.especialidad_destino_id
    E = C.EstadoDerivacion
    autorizado = es_gestion if nuevo_estado == E.VALIDADA else (es_gestion or es_destino)
    if not autorizado:
        raise prohibido("SIN_PERMISO_DERIVACION", "Su rol no puede aplicar este cambio de estado.")

    if nuevo_estado not in C.TRANSICIONES_DERIVACION.get(der.estado_validacion, set()):
        raise conflicto(
            "TRANSICION_INVALIDA",
            f"No se puede pasar de {der.estado_validacion} a {nuevo_estado}.",
            {"permitidas": sorted(C.TRANSICIONES_DERIVACION.get(der.estado_validacion, set()))},
        )

    if nuevo_estado == E.RECHAZADA:
        if len((motivo or "").strip()) < 5:
            raise invalido("MOTIVO_REQUERIDO", "Indique el motivo del rechazo (mínimo 5 caracteres).")
        der.motivo_rechazo = motivo.strip()
    if nuevo_estado == E.ATENDIDA:
        if not id_cita:
            raise invalido("CITA_REQUERIDA", "Para marcarla ATENDIDA vincule la cita ejecutada.")
        cita = Cita.objects.select_related("especialista").filter(pk=id_cita).first()
        if cita is None:
            raise no_encontrado("CITA_NO_ENCONTRADA", "La cita no existe.")
        if cita.paciente_id != der.paciente_id:
            raise conflicto("CITA_NO_CORRESPONDE_PACIENTE", "La cita pertenece a otro paciente.")
        if cita.especialista.especialidad_id != der.especialidad_destino_id:
            raise conflicto("CITA_OTRA_ESPECIALIDAD", "La cita no es de la especialidad de destino.")
        if cita.estado_cita not in C.ESTADOS_CITA_VINCULABLES:
            raise conflicto("CITA_NO_EJECUTADA", "La cita debe estar EN_ATENCION o ATENDIDA.")
        der.cita_atencion = cita

    der.estado_validacion = nuevo_estado
    if nuevo_estado in (E.ATENDIDA, E.RECHAZADA):
        der.fecha_resolucion = timezone.now()
    der.resuelta_por = actor.user
    der.save()
    return der
