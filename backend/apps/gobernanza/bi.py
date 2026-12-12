from collections import Counter, defaultdict
from calendar import monthrange
from datetime import date
from decimal import Decimal
from io import BytesIO

from django.db.models import Avg, Count, Exists, OuterRef, Q, Subquery, Sum
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Spacer, Table, TableStyle
from rest_framework import serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.citas.constants import AreaClinica, EstadoCita, EstadoSlot, Modalidad
from apps.citas.models import Cita, Horario
from apps.filiacion.models import Paciente, Pretriaje
from apps.finanzas.constants import EstadoSunat
from apps.finanzas.models import ComprobantePago, LiquidacionHonorarios
from apps.telemedicina.models import EncuestaSatisfaccion

from apps.core.rbac import ALCANCES_GOBERNANZA, AREAS

from .seguridad import VistaGobernanza, rol_de


class FiltrosBI(serializers.Serializer):
    fecha_desde = serializers.DateField(required=False)
    fecha_hasta = serializers.DateField(required=False)
    area_clinica = serializers.ChoiceField(choices=AreaClinica.choices, required=False)
    id_especialidad = serializers.UUIDField(required=False)
    id_especialista = serializers.UUIDField(required=False)
    modalidad = serializers.ChoiceField(choices=Modalidad.choices, required=False)

    def validate(self, attrs):
        hoy = timezone.localdate()
        attrs.setdefault("fecha_hasta", hoy)
        attrs.setdefault("fecha_desde", date(attrs["fecha_hasta"].year, 1, 1))
        if attrs["fecha_desde"] > attrs["fecha_hasta"]:
            raise serializers.ValidationError("El rango de fechas es inválido.")
        return attrs


def filtros_especialista(filtros, prefijo=""):
    campos = {
        "area_clinica": "especialista__especialidad__area_clinica",
        "id_especialidad": "especialista__especialidad_id",
        "id_especialista": "especialista_id",
    }
    return Q(**{prefijo + campo: filtros[clave] for clave, campo in campos.items() if clave in filtros})


def porcentaje(numerador, denominador):
    return round(100 * numerador / denominador, 2) if denominador else None


def calcular(filtros):
    desde, hasta = filtros["fecha_desde"], filtros["fecha_hasta"]
    modalidad = filtros.get("modalidad")
    alcance = filtros_especialista(filtros)
    citas = Cita.objects.filter(alcance, horario__fecha__range=(desde, hasta))
    horarios = Horario.objects.filter(alcance, fecha__range=(desde, hasta)).exclude(estado_slot=EstadoSlot.BLOQUEADO)
    if modalidad:
        citas = citas.filter(modalidad=modalidad)
    ocupados = horarios.filter(estado_slot=EstadoSlot.OCUPADO)
    if modalidad:
        vigentes = citas.filter(horario_id=OuterRef("pk")).exclude(
            estado_cita__in=(EstadoCita.CANCELADA, EstadoCita.REPROGRAMADA)
        )
        ocupados = ocupados.filter(Exists(vigentes))

    estados = {fila["estado_cita"]: fila["total"] for fila in citas.values("estado_cita").annotate(total=Count("pk"))}
    ausentes = estados.get(EstadoCita.NO_ASISTIO, 0)
    demanda = list(citas.exclude(estado_cita=EstadoCita.REPROGRAMADA).values(
        "especialista__especialidad__nombre"
    ).annotate(total=Count("pk")).order_by("-total", "especialista__especialidad__nombre"))

    comprobantes = ComprobantePago.objects.filter(
        estado_sunat=EstadoSunat.ACEPTADO, fecha_emision__date__range=(desde, hasta)
    )
    if any(clave in filtros for clave in ("area_clinica", "id_especialidad", "id_especialista", "modalidad")):
        cita_pago = filtros_especialista(filtros, "pago__cita__")
        paquete_pago = Q(pago__cita__isnull=True)
        if "area_clinica" in filtros:
            paquete_pago &= Q(pago__paquete__especialidad__area_clinica=filtros["area_clinica"])
        if "id_especialidad" in filtros:
            paquete_pago &= Q(pago__paquete__especialidad_id=filtros["id_especialidad"])
        if modalidad:
            cita_pago &= Q(pago__cita__modalidad=modalidad)
        aplica_paquete = not modalidad and "id_especialista" not in filtros
        comprobantes = comprobantes.filter(cita_pago | paquete_pago if aplica_paquete else cita_pago)

    facturado = {
        fila["mes"].strftime("%Y-%m"): fila["total"]
        for fila in comprobantes.annotate(mes=TruncMonth("fecha_emision")).values("mes").annotate(total=Sum("monto_total"))
    }
    honorarios = honorarios_por_mes(alcance, desde, hasta, modalidad)

    ultimo = Pretriaje.objects.filter(paciente_id=OuterRef("paciente_id"), fecha_registro__date__lte=hasta).order_by(
        "-fecha_registro", "-pk"
    )
    alertas = Pretriaje.objects.filter(
        pk=Subquery(ultimo.values("pk")[:1]), alerta_roja=True, fecha_registro__date__gte=desde,
        paciente__estado_operativo__in=(Paciente.EstadoOperativo.ACTIVO, Paciente.EstadoOperativo.REINGRESO),
        paciente__eliminacion_logica=False,
    )
    if alcance or modalidad:
        alertas = alertas.filter(Exists(citas.filter(paciente_id=OuterRef("paciente_id"))))
    riesgos = Counter()
    total_alertas = 0
    for condiciones in alertas.values_list("condiciones_riesgo", flat=True):
        total_alertas += 1
        riesgos.update({str(condicion) for condicion in condiciones} or {"Sin condición registrada"})

    encuestas = EncuestaSatisfaccion.objects.filter(
        cita_id__in=citas.values("pk"),
        fecha_respuesta__isnull=False,
    )
    calidad = encuestas.aggregate(
        csat_atencion=Avg("puntuacion_atencion"),
        csat_plataforma=Avg("puntuacion_plataforma"),
        encuestas_respondidas=Count("pk"),
    )
    atencion, plataforma = calidad["csat_atencion"], calidad["csat_plataforma"]
    csat = None if atencion is None or plataforma is None else round((atencion + plataforma) / 2, 2)
    for campo in ("csat_atencion", "csat_plataforma"):
        if calidad[campo] is not None:
            calidad[campo] = round(calidad[campo], 2)

    return {
        "ocupacion": porcentaje(ocupados.count(), horarios.count()),
        "ausentismo": porcentaje(ausentes, ausentes + estados.get(EstadoCita.ATENDIDA, 0)),
        "ingresos": sum(facturado.values(), Decimal(0)),
        "honorarios": sum(honorarios.values(), Decimal(0)),
        "csat": csat,
        **calidad,
        "alertas_rojas": total_alertas,
        "riesgos": dict(riesgos),
        "estados": estados,
        "demanda": [{"especialidad": fila["especialista__especialidad__nombre"], "total": fila["total"]} for fila in demanda],
        "mensual": [
            {"mes": mes, "ingresos": facturado.get(mes, 0), "honorarios": honorarios.get(mes, 0)}
            for mes in sorted(facturado.keys() | honorarios.keys())
        ],
    }


def _item_en_rango(item, inicio, fin):
    for clave in ("fecha", "fecha_liquidacion", "creado_en", "periodo"):
        valor = item.get(clave)
        if valor:
            texto = str(valor)
            if len(texto) == 7:
                return inicio[:7] <= texto <= fin[:7]
            return inicio <= texto[:10] <= fin
    return True


def honorarios_por_mes(alcance, desde, hasta, modalidad):
    liquidaciones = LiquidacionHonorarios.objects.filter(
        alcance, periodo_mes_anio__range=(desde.strftime("%Y-%m"), hasta.strftime("%Y-%m"))
    )
    if not modalidad and desde.day == 1 and hasta.day == monthrange(hasta.year, hasta.month)[1]:
        return {
            fila["periodo_mes_anio"]: fila["total"]
            for fila in liquidaciones.values("periodo_mes_anio").annotate(total=Sum("monto_neto"))
        }
    totales = defaultdict(Decimal)
    inicio, fin = desde.isoformat(), hasta.isoformat()
    for fila in liquidaciones.values("periodo_mes_anio", "detalle", "monto_bruto", "monto_neto"):
        if not fila["monto_bruto"]:
            continue
        items = [
            item for item in (fila["detalle"] or [])
            if isinstance(item, dict) and "honorario" in item
        ]
        if not items:
            if not modalidad:
                totales[fila["periodo_mes_anio"]] += fila["monto_neto"]
            continue
        bruto_filtrado = sum(
            Decimal(str(item["honorario"])) for item in items
            if _item_en_rango(item, inicio, fin)
            and (not modalidad or item.get("modalidad") == modalidad)
        )
        totales[fila["periodo_mes_anio"]] += (bruto_filtrado * fila["monto_neto"] / fila["monto_bruto"]).quantize(Decimal("0.01"))
    return totales


def tablas_reporte(datos, filtros):
    return [
        [
            ("NexoVitalis360", "Reporte gerencial"),
            ("Periodo", f'{filtros["fecha_desde"]} a {filtros["fecha_hasta"]}'),
            ("Ocupación (%)", datos["ocupacion"]),
            ("Ausentismo (%)", datos["ausentismo"]),
            ("Ingresos facturados (PEN)", datos["ingresos"]),
            ("Honorarios liquidados (PEN)", datos["honorarios"]),
            ("Satisfacción (CSAT sobre 5)", datos["csat"]),
            ("CSAT de atención", datos["csat_atencion"]),
            ("CSAT de plataforma", datos["csat_plataforma"]),
            ("Encuestas respondidas", datos["encuestas_respondidas"]),
            ("Pacientes con alerta roja", datos["alertas_rojas"]),
        ],
        [("Mes", "Ingresos (PEN)", "Honorarios (PEN)")] + [
            (fila["mes"], fila["ingresos"], fila["honorarios"]) for fila in datos["mensual"]
        ],
        [("Estado de cita", "Total"), *datos["estados"].items()],
        [("Especialidad", "Demanda")] + [(fila["especialidad"], fila["total"]) for fila in datos["demanda"]],
        [("Condición de riesgo", "Pacientes"), *datos["riesgos"].items()],
    ]


def exportar(datos, filtros, formato):
    archivo = BytesIO()
    tablas = tablas_reporte(datos, filtros)
    if formato == "xlsx":
        libro = Workbook()
        libro.remove(libro.active)
        for nombre, filas in zip(("Resumen", "Mensual", "Estados", "Demanda", "Alertas"), tablas):
            hoja = libro.create_sheet(nombre)
            for fila in filas:
                hoja.append([valor if valor is not None else "No disponible" for valor in fila])
                for celda in hoja[hoja.max_row]:
                    if isinstance(celda.value, str):
                        celda.data_type = "s"
        libro.save(archivo)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        elementos = []
        for filas in tablas:
            tabla = Table([[str(valor) if valor is not None else "No disponible" for valor in fila] for fila in filas], repeatRows=1)
            tabla.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#115e59")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
            ]))
            elementos.extend([tabla, Spacer(1, 16)])
        SimpleDocTemplate(archivo, title="Reporte gerencial NexoVitalis360").build(elementos)
        mime = "application/pdf"
    return HttpResponse(
        archivo.getvalue(), content_type=mime,
        headers={"Content-Disposition": f'attachment; filename="reporte-gerencial.{formato}"'},
    )


class BI(VistaGobernanza, APIView):
    codigo_permiso = "PKG-06.bi"
    roles = ALCANCES_GOBERNANZA[codigo_permiso]
    operacion = "resumen"

    def get(self, request):
        entrada = FiltrosBI(data=request.query_params)
        entrada.is_valid(raise_exception=True)
        filtros = entrada.validated_data
        area = AREAS.get(rol_de(request.user))
        if area:
            filtros["area_clinica"] = area
        if self.operacion == "exportar":
            formato = serializers.ChoiceField(choices=("xlsx", "pdf")).run_validation(
                request.query_params.get("formato")
            )
            return exportar(calcular(filtros), filtros, formato)
        datos = calcular(filtros)
        if self.operacion == "series":
            return Response({clave: datos[clave] for clave in ("mensual", "estados", "demanda", "riesgos")})
        return Response({clave: datos[clave] for clave in (
            "ocupacion", "ausentismo", "ingresos", "honorarios", "csat", "csat_atencion",
            "csat_plataforma", "encuestas_respondidas", "alertas_rojas", "riesgos"
        )})
