import uuid

from django.conf import settings
from django.db.models import Q
from django.http import FileResponse, HttpResponse
from django.utils.dateparse import parse_date
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.core.mixins import AuditViewMixin

from . import constants as C
from . import reportes, services
from .exceptions import FinanzasError
from .models import ComprobantePago, ConvenioDescuento, LiquidacionHonorarios, PagoVoucher, PaqueteSesiones
from .permissions import RolPorAccion, asegurar_area, filtrar_alcance
from .serializers import (
    CalcularPeriodoSerializer,
    ComprobanteSerializer,
    ConvenioSerializer,
    EmitirComprobanteSerializer,
    LiquidacionDetalleSerializer,
    LiquidacionSerializer,
    PagoCrearSerializer,
    PagoSerializer,
    PaqueteCrearSerializer,
    PaqueteSerializer,
    RechazarVoucherSerializer,
)

R_GESTION_LECTURA = C.ROLES_GESTION + (C.ROL_APODERADO,)


class PaginaFinanzas(PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100


class _Base(AuditViewMixin):
    permission_classes = [IsAuthenticated, RolPorAccion]
    pagination_class = PaginaFinanzas
    roles_por_accion: dict = {}


def _uuid(params, nombre):
    valor = params.get(nombre)
    if not valor:
        return None
    try:
        return uuid.UUID(valor)
    except ValueError:
        raise FinanzasError("PARAMETRO_INVALIDO", f"'{nombre}' no es un UUID válido.")


def _fecha(params, nombre):
    valor = params.get(nombre)
    if not valor:
        return None
    f = parse_date(valor)
    if not f:
        raise FinanzasError("PARAMETRO_INVALIDO", f"'{nombre}' debe tener formato YYYY-MM-DD.")
    return f


def _archivo(ruta, mime, nombre):
    return FileResponse(services.abrir_archivo(ruta), content_type=mime, as_attachment=True, filename=nombre)


# ═════════════ Paquetes ═════════════
class PaqueteViewSet(_Base, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = PaqueteSerializer
    roles_por_accion = {"list": R_GESTION_LECTURA, "retrieve": R_GESTION_LECTURA, "create": C.ROLES_GESTION}

    def get_queryset(self):
        qs = PaqueteSesiones.objects.select_related("paciente__persona", "especialidad").order_by(
            "-fecha_compra", "-id_paquete"
        )
        qs = filtrar_alcance(
            qs, self.request.user,
            area_lookups=("especialidad__area_clinica__in",), apoderado_lookups=("paciente__apoderado_id",),
        )
        p = self.request.query_params
        if v := _uuid(p, "paciente_id"):
            qs = qs.filter(paciente_id=v)
        if v := _uuid(p, "especialidad_id"):
            qs = qs.filter(especialidad_id=v)
        if v := p.get("estado"):
            if v not in C.EstadoPaquete.values:
                raise FinanzasError("PARAMETRO_INVALIDO", "Estado de paquete inválido.")
            qs = qs.filter(estado=v)
        return qs

    def create(self, request):
        s = PaqueteCrearSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        asegurar_area(request.user, d["especialidad"].area_clinica)
        paquete = services.crear_paquete(
            paciente=d["paciente"], especialidad=d["especialidad"], nombre_plan=d["nombre_plan"],
            sesiones_totales=d["sesiones_totales"], precio_lista=d["precio_lista"],
            fecha_vencimiento=d.get("fecha_vencimiento"),
        )
        return Response(PaqueteSerializer(paquete).data, status=status.HTTP_201_CREATED)


# ═════════════ Convenios ═════════════
class ConvenioViewSet(
    _Base, mixins.ListModelMixin, mixins.CreateModelMixin, mixins.UpdateModelMixin, mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = ConvenioSerializer
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    roles_por_accion = {"list": C.ROLES_GESTION, "*": C.ROLES_CAJA}

    def get_queryset(self):
        qs = ConvenioDescuento.objects.order_by("institucion_aliada")
        if self.request.query_params.get("activo") in ("1", "true"):
            qs = qs.filter(activo=True)
        return qs


# ═════════════ Pagos ═════════════
class PagoViewSet(_Base, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = PagoSerializer
    roles_por_accion = {
        "list": R_GESTION_LECTURA, "retrieve": R_GESTION_LECTURA, "voucher": C.ROLES_GESTION,
        "create": C.ROLES_GESTION,
        "validar_voucher": C.ROLES_CAJA, "rechazar_voucher": C.ROLES_CAJA, "emitir_comprobante": C.ROLES_CAJA,
    }

    def get_queryset(self):
        qs = PagoVoucher.objects.select_related(
            "cita__paciente__persona", "paquete__paciente__persona", "comprobante"
        ).order_by("-fecha_pago")
        qs = filtrar_alcance(
            qs, self.request.user,
            area_lookups=("cita__especialista__especialidad__area_clinica__in", "paquete__especialidad__area_clinica__in"),
            apoderado_lookups=("cita__paciente__apoderado_id", "paquete__paciente__apoderado_id"),
        )
        p = self.request.query_params
        if f := _fecha(p, "fecha_desde"):
            qs = qs.filter(fecha_pago__date__gte=f)
        if f := _fecha(p, "fecha_hasta"):
            qs = qs.filter(fecha_pago__date__lte=f)
        if v := p.get("medio_pago"):
            qs = qs.filter(medio_pago=v)
        if v := p.get("estado_validacion"):
            qs = qs.filter(validado=(v.lower() in ("validados", "validado")))
        if v := p.get("estado_sunat"):
            qs = qs.filter(comprobante__estado_sunat=v)
        if v := _uuid(p, "paciente_id"):
            qs = qs.filter(Q(cita__paciente_id=v) | Q(paquete__paciente_id=v))
        if v := _uuid(p, "paquete_id"):
            qs = qs.filter(paquete_id=v)
        if v := _uuid(p, "cita_id"):
            qs = qs.filter(cita_id=v)
        return qs

    def create(self, request):
        s = PagoCrearSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        if d.get("cita"):
            asegurar_area(request.user, d["cita"].especialista.especialidad.area_clinica)
        else:
            asegurar_area(request.user, d["paquete"].especialidad.area_clinica)
        pago = services.registrar_pago(
            usuario=request.user, cita=d.get("cita"), paquete=d.get("paquete"), medio_pago=d["medio_pago"],
            monto_base=d.get("monto_base"), convenio=d.get("convenio"), campana=d.get("campana"),
            entidad_bancaria=d.get("entidad_bancaria", ""), nro_operacion_bancaria=d.get("nro_operacion_bancaria", ""),
            fecha_operacion=d.get("fecha_operacion"), archivo=d.get("voucher"),
        )
        return Response(PagoSerializer(pago).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"], url_path="voucher")
    def voucher(self, request, pk=None):
        pago = self.get_object()
        return _archivo(pago.url_voucher_s3, pago.mime_type or "application/octet-stream", f"voucher-{pago.pk}")

    @action(detail=True, methods=["post"], url_path="validar-voucher")
    def validar_voucher(self, request, pk=None):
        pago = services.validar_voucher(pago_id=self.get_object().pk, usuario=request.user)
        return Response(PagoSerializer(pago).data)

    @action(detail=True, methods=["post"], url_path="rechazar-voucher")
    def rechazar_voucher(self, request, pk=None):
        s = RechazarVoucherSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        services.rechazar_voucher(pago_id=self.get_object().pk, usuario=request.user, motivo=s.validated_data["motivo"])
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"], url_path="emitir-comprobante")
    def emitir_comprobante(self, request, pk=None):
        s = EmitirComprobanteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        sandbox = getattr(settings, "FINANZAS_SANDBOX", True)
        comp = services.emitir_comprobante(
            pago_id=self.get_object().pk, tipo_comprobante=d["tipo_comprobante"], doc_receptor=d["doc_receptor"],
            nombre_razon_social=d["nombre_razon_social"], usuario=request.user,
            simular_fallo=True if (sandbox and d["simular_fallo"]) else None,
        )
        return Response(ComprobanteSerializer(comp).data, status=status.HTTP_201_CREATED)


# ═════════════ Comprobantes ═════════════
class ComprobanteViewSet(_Base, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = ComprobanteSerializer
    roles_por_accion = {
        "list": R_GESTION_LECTURA, "retrieve": R_GESTION_LECTURA, "descargar": R_GESTION_LECTURA,
        "reintentar_sunat": C.ROLES_CAJA,
    }
    _MIME = {"pdf": ("pdf_s3", "application/pdf"), "xml": ("xml_ubl_s3", "application/xml"),
             "cdr": ("cdr_sunat_s3", "application/xml")}

    def get_queryset(self):
        qs = ComprobantePago.objects.select_related("pago").order_by("-fecha_emision")
        qs = filtrar_alcance(
            qs, self.request.user,
            area_lookups=("pago__cita__especialista__especialidad__area_clinica__in",
                          "pago__paquete__especialidad__area_clinica__in"),
            apoderado_lookups=("pago__cita__paciente__apoderado_id", "pago__paquete__paciente__apoderado_id"),
        )
        p = self.request.query_params
        if v := p.get("estado_sunat"):
            qs = qs.filter(estado_sunat=v)
        if v := p.get("tipo_comprobante"):
            qs = qs.filter(tipo_comprobante=v)
        if f := _fecha(p, "fecha_desde"):
            qs = qs.filter(fecha_emision__date__gte=f)
        if f := _fecha(p, "fecha_hasta"):
            qs = qs.filter(fecha_emision__date__lte=f)
        return qs

    @action(detail=True, methods=["post"], url_path="reintentar-sunat")
    def reintentar_sunat(self, request, pk=None):
        comp = services.reintentar_sunat(self.get_object().pk)
        return Response(ComprobanteSerializer(comp).data)

    @action(detail=True, methods=["get"], url_path=r"descargar/(?P<formato>pdf|xml|cdr)")
    def descargar(self, request, pk=None, formato=None):
        comp = self.get_object()
        campo, mime = self._MIME[formato]
        return _archivo(getattr(comp, campo), mime, f"{comp.serie_correlativo}.{formato}")


# ═════════════ Liquidaciones ═════════════
class LiquidacionViewSet(_Base, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    _LECTURA = C.ROLES_HONORARIOS_GESTION + (C.ROL_ESPECIALISTA,)
    roles_por_accion = {
        "list": _LECTURA, "retrieve": _LECTURA, "exportar_excel": _LECTURA, "exportar_pdf": _LECTURA,
        "calcular_periodo": C.ROLES_HONORARIOS_GESTION, "aprobar": C.ROLES_HONORARIOS_GESTION,
        "marcar_pagada": C.ROLES_HONORARIOS_GESTION,
    }

    def get_serializer_class(self):
        return LiquidacionDetalleSerializer if self.action == "retrieve" else LiquidacionSerializer

    def get_queryset(self):
        qs = LiquidacionHonorarios.objects.select_related(
            "especialista__persona", "especialista__especialidad"
        ).order_by("-periodo_mes_anio", "-fecha_generacion")
        qs = filtrar_alcance(
            qs, self.request.user, area_lookups=("especialista__especialidad__area_clinica__in",),
            apoderado_lookups=(), especialista_lookups=("especialista_id",),
        )
        p = self.request.query_params
        if v := p.get("periodo"):
            qs = qs.filter(periodo_mes_anio=v)
        if v := _uuid(p, "especialista_id"):
            qs = qs.filter(especialista_id=v)
        if v := p.get("estado_pago"):
            qs = qs.filter(estado_pago=v)
        return qs

    @action(detail=False, methods=["post"], url_path="calcular-periodo")
    def calcular_periodo(self, request):
        s = CalcularPeriodoSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        asegurar_area(request.user, d["especialista"].especialidad.area_clinica)
        liq = services.calcular_liquidacion(
            especialista_id=d["especialista"].pk, periodo=d["periodo"], suspension_4ta=d["suspension_4ta"]
        )
        return Response(LiquidacionDetalleSerializer(liq).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def aprobar(self, request, pk=None):
        liq = services.aprobar_liquidacion(liquidacion_id=self.get_object().pk, usuario=request.user)
        return Response(LiquidacionSerializer(liq).data)

    @action(detail=True, methods=["post"], url_path="marcar-pagada")
    def marcar_pagada(self, request, pk=None):
        liq = services.marcar_liquidacion_pagada(liquidacion_id=self.get_object().pk, usuario=request.user)
        return Response(LiquidacionSerializer(liq).data)

    @action(detail=True, methods=["get"], url_path="exportar-excel")
    def exportar_excel(self, request, pk=None):
        liq = self.get_object()
        return HttpResponse(
            reportes.liquidacion_excel(liq),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="liquidacion-{liq.periodo_mes_anio}.xlsx"'},
        )

    @action(detail=True, methods=["get"], url_path="exportar-pdf")
    def exportar_pdf(self, request, pk=None):
        liq = self.get_object()
        return HttpResponse(
            reportes.liquidacion_pdf(liq), content_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="liquidacion-{liq.periodo_mes_anio}.pdf"'},
        )
