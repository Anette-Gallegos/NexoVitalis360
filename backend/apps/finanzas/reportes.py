"""Exportación de liquidaciones a Excel (openpyxl) y PDF (ReportLab)."""
import io

from openpyxl import Workbook
from openpyxl.styles import Font
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

_COLS = ["Código cita", "Fecha", "Paciente", "Modalidad", "Tarifa aplicada", "% honorario", "Honorario"]


def _filas(liq):
    return [
        [d["codigo_cita"], d["fecha"], d["paciente"], d["modalidad"], d["tarifa_aplicada"],
         d["porcentaje"], d["honorario"]]
        for d in liq.detalle
    ]


def _titulo(liq) -> str:
    return f"Liquidación {liq.periodo_mes_anio} — {liq.especialista.persona}"


def liquidacion_excel(liq) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Liquidación"
    ws.append([_titulo(liq)])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append(["Estado", liq.estado_pago])
    ws.append([])
    ws.append(_COLS)
    for celda in ws[4]:
        celda.font = Font(bold=True)
    for fila in _filas(liq):
        ws.append([fila[0], fila[1], fila[2], fila[3], float(fila[4]), float(fila[5]), float(fila[6])])
    ws.append([])
    ws.append(["", "", "", "", "", "Monto bruto", float(liq.monto_bruto)])
    ws.append(["", "", "", "", "", "Retención 4ta cat.", float(liq.retencion_impuesto)])
    ws.append(["", "", "", "", "", "Monto neto", float(liq.monto_neto)])
    for col, ancho in zip("ABCDEFG", (22, 12, 30, 14, 16, 14, 14)):
        ws.column_dimensions[col].width = ancho
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def liquidacion_pdf(liq) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=30, rightMargin=30, topMargin=30, bottomMargin=30)
    estilos = getSampleStyleSheet()
    elementos = [
        Paragraph(_titulo(liq), estilos["Title"]),
        Paragraph(f"Estado: {liq.estado_pago} · Citas atendidas: {liq.total_citas_atendidas}", estilos["Normal"]),
        Spacer(1, 12),
    ]
    tabla = Table([_COLS] + _filas(liq), repeatRows=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("ALIGN", (4, 1), (-1, -1), "RIGHT"),
    ]))
    elementos += [tabla, Spacer(1, 12)]
    totales = Table([
        ["Monto bruto", f"S/ {liq.monto_bruto}"],
        ["Retención 4ta categoría", f"S/ {liq.retencion_impuesto}"],
        ["Monto neto", f"S/ {liq.monto_neto}"],
    ], colWidths=[150, 90], hAlign="RIGHT")
    totales.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 9), ("ALIGN", (1, 0), (1, -1), "RIGHT")]))
    elementos.append(totales)
    doc.build(elementos)
    return buf.getvalue()
