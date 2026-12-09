import logging
import re
import uuid
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.files.storage import default_storage
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.citas import constants as CC
from apps.citas.models import Cita, Especialista
from apps.filiacion import constants as FC

from . import constants as C
from .constants import q2
from .exceptions import FinanzasError, SunatNoDisponibleError
from .models import (
    ComprobantePago,
    ConvenioDescuento,
    LiquidacionHonorarios,
    PagoVoucher,
    PaqueteSesiones,
    SecuenciaComprobante,
    hoy_lima,
)
from .sunat import SunatMockService

logger = logging.getLogger(__name__)

ESTADOS_CITA_COMPROMETIDOS = (
    CC.EstadoCita.SOLICITADA, CC.EstadoCita.PENDIENTE, CC.EstadoCita.CONFIRMADA, CC.EstadoCita.EN_ATENCION,
)


def _cfg(nombre, defecto):
    return getattr(settings, nombre, defecto)


def _obtener(modelo, pk, codigo, *, lock=False, **select):
    qs = modelo.objects
    if select.get("select_related"):
        qs = qs.select_related(*select["select_related"])
    if lock:
        qs = qs.select_for_update(of=("self",))
    try:
        return qs.get(pk=pk)
    except modelo.DoesNotExist:
        raise FinanzasError(codigo, f"{modelo._meta.verbose_name} no encontrado.", status_code=404)


# ═════════════════════════ Paquetes (EDU-0024) ═════════════════════════
def crear_paquete(*, paciente, especialidad, nombre_plan, sesiones_totales, precio_lista, fecha_vencimiento=None):
    """ILA-0064. Nace PENDIENTE_PAGO; se activa al validarse su pago."""
    if paciente.estado_operativo == FC.ESTADO_INACTIVO:
        raise FinanzasError("PACIENTE_INACTIVO", "No se puede adquirir un paquete para un paciente inactivo.")
    if sesiones_totales < 1:
        raise FinanzasError("SESIONES_INVALIDAS", "El paquete debe tener al menos 1 sesión.")
    if Decimal(precio_lista) <= 0:
        raise FinanzasError("MONTO_INVALIDO", "El precio del paquete debe ser mayor que 0.")
    hoy = hoy_lima()
    fecha_vencimiento = fecha_vencimiento or hoy + timedelta(
        days=_cfg("FINANZAS_VIGENCIA_PAQUETE_DIAS", C.VIGENCIA_PAQUETE_DIAS_DEFAULT)
    )
    if fecha_vencimiento <= hoy:
        raise FinanzasError("VENCIMIENTO_INVALIDO", "La fecha de vencimiento debe ser futura.")
    paquete = PaqueteSesiones(
        paciente=paciente, especialidad=especialidad, nombre_plan=nombre_plan,
        sesiones_totales=sesiones_totales, sesiones_restantes=sesiones_totales,
        precio_lista=q2(precio_lista), monto_pagado=Decimal("0.00"), fecha_compra=hoy,
        fecha_vencimiento=fecha_vencimiento, estado=C.EstadoPaquete.PENDIENTE_PAGO,
    )
    paquete.save()
    return paquete


def validar_paquete_para_reserva(*, paquete_id, paciente_id, especialidad_id, excluir_cita_id=None):
    """F10: el paquete puede respaldar una reserva nueva (paciente, especialidad, vigencia y saldo)."""
    paquete = PaqueteSesiones.objects.filter(pk=paquete_id).first()
    if not paquete:
        raise FinanzasError("PAQUETE_NO_ENCONTRADO", "Paquete no encontrado.", status_code=404)
    if str(paquete.paciente_id) != str(paciente_id):
        raise FinanzasError("PAQUETE_OTRO_PACIENTE", "El paquete pertenece a otro paciente.")
    if str(paquete.especialidad_id) != str(especialidad_id):
        raise FinanzasError("PAQUETE_OTRA_ESPECIALIDAD", "El paquete no corresponde a la especialidad de la cita.")
    if paquete.estado != C.EstadoPaquete.ACTIVO:
        raise FinanzasError("PAQUETE_NO_ACTIVO", f"El paquete está {paquete.estado}.")
    if paquete.fecha_vencimiento < hoy_lima():
        raise FinanzasError("PAQUETE_VENCIDO", "El paquete está vencido.")
    comprometidas = (
        Cita.objects.filter(paquete_usado=paquete, estado_cita__in=ESTADOS_CITA_COMPROMETIDOS)
        .exclude(pk=excluir_cita_id)
        .count()
    )
    if paquete.sesiones_restantes <= 0 or paquete.sesiones_restantes - comprometidas <= 0:
        raise FinanzasError("SIN_SALDO", "El paquete no tiene sesiones disponibles.", status_code=409)
    return paquete


@transaction.atomic
def descontar_sesion(cita_id):
    """F11: deduce 1 sesión al pasar la cita a ATENDIDA. Atómico (FOR UPDATE) e idempotente."""
    cita = Cita.objects.select_for_update().get(pk=cita_id)
    if not cita.paquete_usado_id:
        return None
    paquete = PaqueteSesiones.all_objects.select_for_update().get(pk=cita.paquete_usado_id)
    if cita.sesion_descontada:
        return paquete
    if paquete.sesiones_restantes <= 0:
        # No se bloquea el cierre clínico; se deja constancia para conciliación manual.
        logger.warning("Paquete %s sin saldo al atender la cita %s", paquete.pk, cita.pk)
        return None
    paquete.sesiones_restantes -= 1
    if paquete.sesiones_restantes == 0:
        paquete.estado = C.EstadoPaquete.AGOTADO
    paquete.save()
    cita.sesion_descontada = True
    cita.save(update_fields=["sesion_descontada"])
    return paquete


def vencer_paquetes(hoy: date | None = None) -> int:
    """ILA-0067: marca VENCIDO los paquetes ACTIVO con fecha_vencimiento < hoy (Lima). Cada cambio queda auditado."""
    hoy = hoy or hoy_lima()
    ids = list(
        PaqueteSesiones.objects.filter(estado=C.EstadoPaquete.ACTIVO, fecha_vencimiento__lt=hoy)
        .values_list("pk", flat=True)
    )
    vencidos = 0
    for pk in ids:
        with transaction.atomic():
            p = (
                PaqueteSesiones.objects.select_for_update()
                .filter(pk=pk, estado=C.EstadoPaquete.ACTIVO, fecha_vencimiento__lt=hoy)
                .first()
            )
            if p:
                p.estado = C.EstadoPaquete.VENCIDO
                p.save()
                vencidos += 1
    return vencidos


# ═════════════════════════ Pagos y vouchers (EDU-0028) ═════════════════════════
_FIRMAS = (
    (b"%PDF-", "application/pdf", ".pdf"),
    (b"\xff\xd8\xff", "image/jpeg", ".jpg"),
    (b"\x89PNG\r\n\x1a\n", "image/png", ".png"),
)


def _validar_archivo(archivo):
    if archivo.size > C.VOUCHER_MAX_BYTES:
        raise FinanzasError("VOUCHER_MUY_GRANDE", "El voucher no puede superar 10 MB.")
    cabecera = archivo.read(8)
    archivo.seek(0)
    for firma, mime, ext in _FIRMAS:
        if cabecera.startswith(firma):
            return mime, ext
    raise FinanzasError("VOUCHER_FORMATO_INVALIDO", "El voucher debe ser PDF, JPG o PNG.")


def _mejor_descuento(convenio, campana, especialidad):
    hoy = hoy_lima()
    opciones = []
    if convenio:
        if not convenio.activo or convenio.fecha_vigencia_hasta < hoy:
            raise FinanzasError("CONVENIO_NO_VIGENTE", "El convenio no está activo o ya venció.")
        opciones.append((convenio.porcentaje_descuento, "CONVENIO"))
    if campana:
        if not campana.activo or not (campana.fecha_inicio <= hoy <= campana.fecha_fin):
            raise FinanzasError("CAMPANA_NO_VIGENTE", "La campaña no está vigente.")
        objetivo = (campana.especialidad_objetivo or "").strip().lower()
        if objetivo and objetivo != especialidad.nombre.strip().lower():
            raise FinanzasError("CAMPANA_NO_APLICA", "La campaña no aplica a esta especialidad.")
        opciones.append((campana.descuento_porcentaje, "CAMPANA"))
    if not opciones:
        return Decimal("0"), ""
    return max(opciones, key=lambda o: o[0])  # no se acumulan: gana el mayor


def _aplicar_efectos_pago(pago):
    """Pago validado ⇒ el paquete asociado pasa a ACTIVO (desbloquea F10)."""
    if pago.paquete_id:
        paquete = PaqueteSesiones.objects.select_for_update().get(pk=pago.paquete_id)
        if paquete.estado == C.EstadoPaquete.PENDIENTE_PAGO:
            paquete.estado = C.EstadoPaquete.ACTIVO
            paquete.monto_pagado = pago.monto_pagado
            paquete.save()


@transaction.atomic
def registrar_pago(
    *, usuario=None, cita=None, paquete=None, medio_pago, monto_base=None, convenio=None, campana=None,
    entidad_bancaria="", nro_operacion_bancaria="", fecha_operacion=None, archivo=None,
):
    """ILA-0077 / ILA-0078."""
    if bool(cita) == bool(paquete):
        raise FinanzasError("PAGO_OBJETIVO_INVALIDO", "El pago debe asociarse a una cita o a un paquete (solo uno).")
    if medio_pago not in C.MedioPago.values:
        raise FinanzasError("MEDIO_PAGO_INVALIDO", "Medio de pago no soportado.")
    con_voucher = medio_pago in C.MEDIOS_CON_VOUCHER
    nro = (nro_operacion_bancaria or "").strip().upper()
    entidad = (entidad_bancaria or "").strip().upper()
    if con_voucher:
        if not archivo:
            raise FinanzasError("VOUCHER_REQUERIDO", "Adjunte el comprobante del pago.")
        if not nro:
            raise FinanzasError("NRO_OPERACION_REQUERIDO", "Ingrese el número de operación.")
        if not entidad:
            raise FinanzasError("ENTIDAD_REQUERIDA", "Indique la entidad (banco, Yape, Plin).")

    if paquete:
        paquete = _obtener(PaqueteSesiones, paquete.pk, "PAQUETE_NO_ENCONTRADO", lock=True)
        if paquete.estado != C.EstadoPaquete.PENDIENTE_PAGO:
            raise FinanzasError("PAQUETE_NO_PAGABLE", "El paquete no está pendiente de pago.", status_code=409)
        if PagoVoucher.objects.filter(paquete=paquete).exists():
            raise FinanzasError("PAQUETE_YA_TIENE_PAGO", "El paquete ya tiene un pago registrado.", status_code=409)
        base, especialidad = paquete.precio_lista, paquete.especialidad
    else:
        cita = _obtener(Cita, cita.pk, "CITA_NO_ENCONTRADA", lock=True,
                        select_related=("especialista__especialidad",))
        if cita.estado_cita in (CC.EstadoCita.CANCELADA, CC.EstadoCita.REPROGRAMADA):
            raise FinanzasError("CITA_NO_PAGABLE", "La cita está cancelada o reprogramada.", status_code=409)
        if PagoVoucher.objects.filter(cita=cita).exists():
            raise FinanzasError("CITA_YA_TIENE_PAGO", "La cita ya tiene un pago registrado.", status_code=409)
        base = monto_base if monto_base is not None else cita.especialista.tarifa_base_consulta
        especialidad = cita.especialista.especialidad

    base = q2(base)
    if base <= 0:
        raise FinanzasError("MONTO_INVALIDO", "El monto base debe ser mayor que 0.")
    pct, origen = _mejor_descuento(convenio, campana, especialidad)
    convenio = convenio if origen == "CONVENIO" else None
    campana = campana if origen == "CAMPANA" else None
    descuento = q2(base * Decimal(pct) / 100)
    final = q2(base - descuento)
    if final <= 0:
        raise FinanzasError("MONTO_INVALIDO", "El monto final debe ser mayor que 0.")

    fecha_op = fecha_operacion or hoy_lima()
    ruta, mime = "", ""
    if con_voucher:
        if PagoVoucher.objects.filter(
            entidad_bancaria=entidad, nro_operacion_bancaria=nro, fecha_operacion=fecha_op
        ).exists():
            raise FinanzasError(
                "VOUCHER_DUPLICADO", "Ese número de operación ya fue registrado para la entidad y fecha.",
                status_code=409,
            )
        mime, ext = _validar_archivo(archivo)
        ruta = default_storage.save(f"finanzas/vouchers/{uuid.uuid4().hex}{ext}", archivo)

    auto = not con_voucher
    pago = PagoVoucher(
        cita=cita, paquete=paquete, convenio=convenio, campana=campana, medio_pago=medio_pago,
        entidad_bancaria=entidad, nro_operacion_bancaria=nro, fecha_operacion=fecha_op,
        monto_base=base, porcentaje_descuento=Decimal(pct), monto_descuento=descuento, monto_pagado=final,
        url_voucher_s3=ruta, mime_type=mime, validado=auto,
        validado_por=usuario if auto else None, fecha_validacion=timezone.now() if auto else None,
        registrado_por=usuario,
    )
    try:
        with transaction.atomic():
            pago.save()
    except IntegrityError:
        raise FinanzasError("VOUCHER_DUPLICADO", "Ese número de operación ya fue registrado.", status_code=409)
    if pago.validado:
        _aplicar_efectos_pago(pago)
    return pago


@transaction.atomic
def validar_voucher(*, pago_id, usuario):
    """ILA-0079: aprueba el voucher y habilita F10 (pago/paquete)."""
    pago = _obtener(PagoVoucher, pago_id, "PAGO_NO_ENCONTRADO", lock=True)
    if pago.validado:
        raise FinanzasError("PAGO_YA_VALIDADO", "El pago ya fue validado.", status_code=409)
    pago.validado = True
    pago.validado_por = usuario
    pago.fecha_validacion = timezone.now()
    pago.save()
    _aplicar_efectos_pago(pago)
    return pago


@transaction.atomic
def rechazar_voucher(*, pago_id, usuario, motivo):
    """Baja lógica de un pago no validado (libera el nro. de operación y el paquete)."""
    pago = _obtener(PagoVoucher, pago_id, "PAGO_NO_ENCONTRADO", lock=True)
    if pago.validado:
        raise FinanzasError("PAGO_YA_VALIDADO", "No se puede rechazar un pago validado.", status_code=409)
    if len((motivo or "").strip()) < 5:
        raise FinanzasError("MOTIVO_REQUERIDO", "Indique el motivo del rechazo (mín. 5 caracteres).")
    pago.motivo_rechazo = motivo.strip()
    pago.save(update_fields=["motivo_rechazo"])
    pago.delete()
    return pago


def abrir_archivo(ruta: str):
    if not ruta:
        raise FinanzasError("ARCHIVO_NO_DISPONIBLE", "El archivo solicitado no está disponible.", status_code=404)
    try:
        return default_storage.open(ruta, "rb")
    except FileNotFoundError:
        raise FinanzasError("ARCHIVO_NO_DISPONIBLE", "El archivo no existe en el almacenamiento.", status_code=404)


# ═════════════════════════ Facturación SUNAT (EDU-0037) ═════════════════════════
def calcular_igv(total) -> tuple[Decimal, Decimal]:
    """ILA-0105: subtotal = round(total/1.18, 2); igv = total - subtotal."""
    total = q2(total)
    subtotal = q2(total / C.IGV_DIVISOR)
    return subtotal, total - subtotal


def validar_receptor(tipo, doc_receptor, nombre_razon_social):
    doc = (doc_receptor or "").strip()
    nombre = (nombre_razon_social or "").strip()
    if tipo == C.TipoComprobante.BOLETA:
        if not re.fullmatch(r"\d{8}", doc):
            raise FinanzasError("DOC_BOLETA_INVALIDO", "La boleta exige un DNI de 8 dígitos.")
        if not nombre:
            raise FinanzasError("NOMBRE_REQUERIDO", "Ingrese el nombre del receptor.")
    elif tipo == C.TipoComprobante.FACTURA:
        if not re.fullmatch(r"\d{11}", doc) or doc[:2] not in ("10", "20"):
            raise FinanzasError("RUC_INVALIDO", "La factura exige un RUC de 11 dígitos que inicie con 10 o 20.")
        if not nombre:
            raise FinanzasError("RAZON_SOCIAL_REQUERIDA", "La razón social es obligatoria en facturas.")
    else:
        raise FinanzasError("TIPO_COMPROBANTE_INVALIDO", "Tipo de comprobante inválido.")
    return doc, nombre


def _siguiente_correlativo(serie: str) -> str:
    """Correlativo sin huecos: bloquea la fila de secuencia y se confirma junto con el comprobante."""
    base, _ = SecuenciaComprobante.objects.get_or_create(serie=serie)
    seq = SecuenciaComprobante.objects.select_for_update().get(pk=base.pk)
    seq.ultimo_numero += 1
    seq.save(update_fields=["ultimo_numero"])
    return f"{serie}-{seq.ultimo_numero:08d}"


def receptor_sugerido(pago):
    paciente = pago.cita.paciente if pago.cita_id else pago.paquete.paciente
    persona = paciente.apoderado.persona if paciente.apoderado_id else paciente.persona
    doc = persona.nro_documento if persona.tipo_documento == "DNI" else ""
    return doc, f"{persona.nombres} {persona.apellidos}".strip()


def _encolar_reintento(comp_id, countdown=60):
    def _enviar():
        try:
            from .tasks import reintentar_sunat_task

            reintentar_sunat_task.apply_async(args=[str(comp_id)], countdown=countdown)
        except Exception:  # broker caído: el comprobante queda PENDIENTE y se puede reintentar a mano
            logger.exception("No se pudo encolar el reintento SUNAT de %s", comp_id)

    transaction.on_commit(_enviar)


def emitir_comprobante(
    *, pago_id, tipo_comprobante, doc_receptor="", nombre_razon_social="", usuario=None, simular_fallo=None
):
    """ILA-0106. El pago validado jamás se revierte: si SUNAT falla, el comprobante queda PENDIENTE + Celery."""
    with transaction.atomic():
        pago = (
            PagoVoucher.objects.select_for_update(of=("self",))
            .select_related(
                "cita__paciente__persona", "cita__paciente__apoderado__persona",
                "paquete__paciente__persona", "paquete__paciente__apoderado__persona",
            )
            .filter(pk=pago_id)
            .first()
        )
        if not pago:
            raise FinanzasError("PAGO_NO_ENCONTRADO", "Pago no encontrado.", status_code=404)
        if not pago.validado:
            raise FinanzasError("PAGO_NO_VALIDADO", "Solo se emite comprobante sobre pagos validados.", status_code=409)
        if ComprobantePago.all_objects.filter(pago=pago).exists():
            raise FinanzasError("COMPROBANTE_EXISTENTE", "El pago ya tiene un comprobante.", status_code=409)
        if tipo_comprobante == C.TipoComprobante.BOLETA:
            sug_doc, sug_nombre = receptor_sugerido(pago)
            doc_receptor = (doc_receptor or "").strip() or sug_doc
            nombre_razon_social = (nombre_razon_social or "").strip() or sug_nombre
        doc, nombre = validar_receptor(tipo_comprobante, doc_receptor, nombre_razon_social)
        subtotal, igv = calcular_igv(pago.monto_pagado)
        serie_corr = _siguiente_correlativo(C.SERIES[tipo_comprobante])
        comp = ComprobantePago(
            pago=pago, tipo_comprobante=tipo_comprobante, serie_correlativo=serie_corr, doc_receptor=doc,
            nombre_razon_social=nombre, monto_subtotal=subtotal, monto_igv=igv, monto_total=q2(pago.monto_pagado),
            estado_sunat=C.EstadoSunat.PENDIENTE, emitido_por=usuario,
        )
        comp.save()
    # Fuera de la transacción: el correlativo y el pago ya están confirmados.
    return _enviar_o_encolar(comp.pk, simular_fallo)


def _enviar_o_encolar(comp_id, simular_fallo=None):
    try:
        procesar_envio_sunat(comp_id, simular_fallo=simular_fallo)
    except SunatNoDisponibleError:
        _encolar_reintento(comp_id)
    return ComprobantePago.objects.get(pk=comp_id)


def procesar_envio_sunat(comp_id, simular_fallo=None):
    """Idempotente: genera XML/PDF una vez y envía a SUNAT. Lanza SunatNoDisponibleError si falla."""
    svc = SunatMockService(simular_fallo=simular_fallo)
    with transaction.atomic():
        comp = _obtener(ComprobantePago, comp_id, "COMPROBANTE_NO_ENCONTRADO", lock=True,
                        select_related=("pago__paquete", "pago__cita"))
        if comp.estado_sunat == C.EstadoSunat.ACEPTADO:
            return comp
        if comp.estado_sunat == C.EstadoSunat.RECHAZADO:
            raise FinanzasError("COMPROBANTE_RECHAZADO", "SUNAT rechazó el comprobante.", status_code=409)
        xml = svc.asegurar_artefactos(comp)
        comp.intentos_sunat += 1
        comp.save()
    try:
        cdr = svc.enviar(comp, xml)
    except SunatNoDisponibleError as exc:
        with transaction.atomic():
            c = _obtener(ComprobantePago, comp_id, "COMPROBANTE_NO_ENCONTRADO", lock=True)
            c.ultimo_error = str(exc)[:500]
            c.save(update_fields=["ultimo_error"])
        raise
    with transaction.atomic():
        c = _obtener(ComprobantePago, comp_id, "COMPROBANTE_NO_ENCONTRADO", lock=True)
        if c.estado_sunat != C.EstadoSunat.ACEPTADO:
            c.cdr_sunat_s3 = svc.guardar_cdr(c, cdr)
            c.estado_sunat = C.EstadoSunat.ACEPTADO
            c.ultimo_error = ""
            c.save()
        return c


def reintentar_sunat(comp_id):
    """ILA-0107 (manual)."""
    comp = _obtener(ComprobantePago, comp_id, "COMPROBANTE_NO_ENCONTRADO")
    if comp.estado_sunat != C.EstadoSunat.PENDIENTE:
        raise FinanzasError("COMPROBANTE_NO_REINTENTABLE", f"El comprobante está {comp.estado_sunat}.", status_code=409)
    try:
        return procesar_envio_sunat(comp_id)
    except SunatNoDisponibleError:
        _encolar_reintento(comp_id)
        raise FinanzasError(
            "SUNAT_NO_DISPONIBLE", "SUNAT no respondió; el reintento quedó encolado.", status_code=503
        )


# ═════════════════════════ Honorarios (B9) ═════════════════════════
def _rango_periodo(periodo: str):
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", periodo or ""):
        raise FinanzasError("PERIODO_INVALIDO", "El periodo debe tener formato YYYY-MM.")
    anio, mes = int(periodo[:4]), int(periodo[5:])
    inicio = date(anio, mes, 1)
    fin = date(anio + (mes == 12), 1 if mes == 12 else mes + 1, 1) - timedelta(days=1)
    return inicio, fin


def _tarifa_aplicada(cita) -> Decimal:
    pago = PagoVoucher.objects.filter(cita=cita, validado=True).order_by("-fecha_pago").first()
    if pago:
        return q2(pago.monto_pagado)
    paq = cita.paquete_usado
    if paq and paq.sesiones_totales and paq.monto_pagado > 0:
        return q2(paq.monto_pagado / paq.sesiones_totales)
    return q2(cita.especialista.tarifa_base_consulta)


@transaction.atomic
def calcular_liquidacion(*, especialista_id, periodo, suspension_4ta=False):
    """ILA-0086: corte mensual sobre citas ATENDIDA aún no liquidadas (F18)."""
    esp = _obtener(Especialista, especialista_id, "ESPECIALISTA_NO_ENCONTRADO",
                   select_related=("persona", "especialidad"))
    inicio, fin = _rango_periodo(periodo)
    existente = (
        LiquidacionHonorarios.objects.select_for_update()
        .filter(especialista=esp, periodo_mes_anio=periodo)
        .first()
    )
    if existente and existente.estado_pago != C.EstadoLiquidacion.CALCULADA:
        raise FinanzasError(
            "LIQUIDACION_CERRADA", f"La liquidación del periodo ya está {existente.estado_pago}.", status_code=409
        )
    filtro_liq = Q(liquidacion__isnull=True) | (Q(liquidacion=existente) if existente else Q())
    citas = list(
        Cita.objects.select_for_update(of=("self",))
        .select_related("horario", "paciente__persona", "paquete_usado", "especialista")
        .filter(
            especialista=esp, estado_cita=CC.EstadoCita.ATENDIDA,
            horario__fecha__gte=inicio, horario__fecha__lte=fin,
        )
        .filter(filtro_liq)
        .order_by("horario__fecha", "horario__hora_inicio")
    )
    if not citas:
        raise FinanzasError("SIN_CITAS_ATENDIDAS", "No hay citas atendidas pendientes de liquidar en el periodo.")

    pct = Decimal(esp.porcentaje_honorario)
    detalle, bruto = [], Decimal("0.00")
    for c in citas:
        tarifa = _tarifa_aplicada(c)
        honorario = q2(tarifa * pct / 100)
        bruto += honorario
        detalle.append({
            "id_cita": str(c.pk), "codigo_cita": c.codigo_cita, "fecha": c.horario.fecha.isoformat(),
            "paciente": str(c.paciente.persona), "modalidad": c.modalidad,
            "tarifa_aplicada": str(tarifa), "porcentaje": str(pct), "honorario": str(honorario),
        })
    bruto = q2(bruto)
    umbral = Decimal(str(_cfg("FINANZAS_UMBRAL_RETENCION_4TA", "1500.00")))
    tasa = Decimal(str(_cfg("FINANZAS_TASA_RETENCION_4TA", "0.08")))
    retencion = Decimal("0.00") if suspension_4ta or bruto <= umbral else q2(bruto * tasa)

    liq = existente or LiquidacionHonorarios(especialista=esp, periodo_mes_anio=periodo)
    liq.total_citas_atendidas = len(citas)
    liq.monto_bruto, liq.retencion_impuesto, liq.monto_neto = bruto, retencion, bruto - retencion
    liq.retencion_exonerada = bool(suspension_4ta)
    liq.detalle = detalle
    liq.fecha_generacion = timezone.now()
    liq.save()
    for c in citas:
        if c.liquidacion_id != liq.pk:
            c.liquidacion = liq
            c.save(update_fields=["liquidacion"])
    return liq


@transaction.atomic
def aprobar_liquidacion(*, liquidacion_id, usuario):
    """ILA-0087."""
    liq = _obtener(LiquidacionHonorarios, liquidacion_id, "LIQUIDACION_NO_ENCONTRADA", lock=True)
    if liq.estado_pago != C.EstadoLiquidacion.CALCULADA:
        raise FinanzasError("TRANSICION_INVALIDA", f"No se puede aprobar una liquidación {liq.estado_pago}.", status_code=409)
    liq.estado_pago = C.EstadoLiquidacion.APROBADA
    liq.aprobada_por = usuario
    liq.fecha_aprobacion = timezone.now()
    liq.save()
    return liq


@transaction.atomic
def marcar_liquidacion_pagada(*, liquidacion_id, usuario=None):
    """ILA-0088: tras PAGADA la liquidación es inmutable."""
    liq = _obtener(LiquidacionHonorarios, liquidacion_id, "LIQUIDACION_NO_ENCONTRADA", lock=True)
    if liq.estado_pago != C.EstadoLiquidacion.APROBADA:
        raise FinanzasError("TRANSICION_INVALIDA", "Solo se paga una liquidación APROBADA.", status_code=409)
    liq.estado_pago = C.EstadoLiquidacion.PAGADA
    liq.fecha_pago = timezone.now()
    liq.save()
    return liq
