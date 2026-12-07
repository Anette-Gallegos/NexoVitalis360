"""Generación de la receta en PDF con ReportLab (Python puro, sin dependencias GTK)."""
from io import BytesIO
from xml.sax.saxutils import escape

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import constants as C

AZUL = colors.HexColor("#0F4C81")
GRIS = colors.HexColor("#F1F5F9")


def _p(texto, estilo):
    limpio = escape(str(texto)) if texto not in (None, "") else "-"
    return Paragraph(limpio.replace("\n", "<br/>"), estilo)


def generar_receta_pdf(
    *, codigo, fecha_emision, paciente, especialista, medicamentos, indicaciones, es_farmacologica
) -> bytes:
    base = getSampleStyleSheet()
    normal = ParagraphStyle("n", parent=base["Normal"], fontSize=9.5, leading=13)
    celda = ParagraphStyle("c", parent=normal, fontSize=8.5, leading=11)
    cabecera = ParagraphStyle("h", parent=celda, textColor=colors.white, fontName="Helvetica-Bold")
    titulo = ParagraphStyle("t", parent=base["Title"], fontSize=17, textColor=AZUL, spaceAfter=2)
    seccion = ParagraphStyle("s", parent=base["Heading3"], textColor=AZUL, spaceBefore=10, spaceAfter=4)

    persona = paciente.persona
    esp_persona = especialista.persona
    emitida = timezone.localtime(fecha_emision, C.TZ_LIMA)

    historia = [
        _p("NexoVitalis360 - Centro clínico pediátrico", normal),
        Paragraph(
            "RECETA MÉDICA" if es_farmacologica else "INDICACIONES Y PAUTAS TERAPÉUTICAS", titulo
        ),
        _p(f"N.º {codigo}  ·  Emitida: {emitida:%d/%m/%Y %H:%M} (hora de Lima)", normal),
        Spacer(1, 8),
    ]

    datos = [
        ["Paciente", f"{persona.nombres} {persona.apellidos}", "Documento", f"{persona.tipo_documento} {persona.nro_documento}"],
        ["Edad", paciente.edad_calculada or "-", "Tipo de sangre", paciente.tipo_sangre or "-"],
        ["Alergias crónicas", paciente.alergias_cronicas or "Ninguna registrada", "", ""],
    ]
    tabla_datos = Table(
        [[_p(c, celda) for c in fila] for fila in datos], colWidths=[3 * cm, 6.2 * cm, 3 * cm, 4.8 * cm]
    )
    tabla_datos.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), GRIS),
                ("BACKGROUND", (2, 0), (2, 1), GRIS),
                ("SPAN", (1, 2), (3, 2)),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    historia += [tabla_datos]

    if medicamentos:
        historia.append(Paragraph("Medicamentos", seccion))
        filas = [[_p(h, cabecera) for h in ("#", "Medicamento", "Dosis", "Frecuencia", "Duración", "Vía")]]
        for i, m in enumerate(medicamentos, 1):
            filas.append(
                [
                    _p(i, celda),
                    _p(f"{m['nombre_generico']} {m['concentracion']} ({m['forma_farmaceutica']})", celda),
                    _p(m["dosis"], celda),
                    _p(m["frecuencia"], celda),
                    _p(f"{m['duracion_dias']} día(s)", celda),
                    _p(m["via_administracion"], celda),
                ]
            )
        tabla = Table(filas, colWidths=[0.8 * cm, 6.4 * cm, 2.6 * cm, 3 * cm, 2.2 * cm, 2 * cm], repeatRows=1)
        tabla.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), AZUL),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, GRIS]),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        historia.append(tabla)

    historia += [Paragraph("Indicaciones generales y signos de alarma", seccion), _p(indicaciones, normal)]

    cmp_txt = especialista.nro_colegiatura_cmp or "-"
    rne_txt = especialista.rne_subespecialidad or "-"
    historia += [
        Spacer(1, 40),
        _p("_______________________________", normal),
        _p(f"{esp_persona.nombres} {esp_persona.apellidos}", normal),
        _p(f"{especialista.especialidad.nombre}  ·  CMP: {cmp_txt}  ·  RNE: {rne_txt}", celda),
    ]

    def pie(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(
            2 * cm, 1.2 * cm,
            f"Documento generado por NexoVitalis360 · Código de verificación {codigo} · Integridad SHA-256 registrada en el sistema",
        )
        canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Pág. {doc.page}")
        canvas.restoreState()

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
        title=f"Receta {codigo}", author="NexoVitalis360",
    )
    doc.build(historia, onFirstPage=pie, onLaterPages=pie)
    return buffer.getvalue()
