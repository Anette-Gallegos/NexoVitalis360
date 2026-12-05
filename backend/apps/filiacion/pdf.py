from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

TEXTOS = {
    "GENERAL": (
        "CONSENTIMIENTO INFORMADO GENERAL",
        [
            "Declaro haber sido informado(a) de manera clara sobre los servicios de evaluación, "
            "diagnóstico y tratamiento ambulatorio que brinda NexoVitalis360 al menor identificado "
            "en este documento, incluyendo sus beneficios, limitaciones y posibles riesgos.",
            "Autorizo la atención del menor bajo mi representación legal, el registro de su historia "
            "clínica digital y el tratamiento confidencial de sus datos personales y de salud, "
            "conforme a la normativa peruana de protección de datos personales.",
            "Entiendo que puedo revocar este consentimiento en cualquier momento mediante "
            "comunicación escrita al centro.",
        ],
    ),
    "TELECONSULTA": (
        "CONSENTIMIENTO INFORMADO PARA TELECONSULTA",
        [
            "Autorizo la atención del menor mediante videoconferencia, comprendiendo que la "
            "teleconsulta tiene limitaciones frente a la atención presencial y que el especialista "
            "podrá indicar atención presencial cuando lo considere necesario.",
            "Me comprometo a garantizar un entorno privado y una conexión adecuada, y no grabar "
            "la sesión sin autorización expresa.",
        ],
    ),
    "TERAPIA": (
        "CONSENTIMIENTO INFORMADO PARA TERAPIA",
        [
            "Autorizo el inicio y la continuidad del plan terapéutico (psicología, lenguaje, "
            "nutrición o estimulación) propuesto para el menor, habiendo recibido información "
            "sobre objetivos, frecuencia estimada y criterios de alta o derivación.",
            "Entiendo que la confidencialidad podrá limitarse cuando exista riesgo para la vida "
            "o la integridad del menor o de terceros.",
        ],
    ),
}


def _fila(etiqueta: str, valor: str):
    return [etiqueta, valor or "—"]


def generar_pdf_consentimiento(*, paciente, apoderado, tipo: str, version: str, fecha_emision) -> bytes:
    titulo, parrafos = TEXTOS.get(tipo, TEXTOS["GENERAL"])
    estilos = getSampleStyleSheet()
    est_titulo = ParagraphStyle("t", parent=estilos["Title"], fontSize=15, spaceAfter=6)
    est_sub = ParagraphStyle("s", parent=estilos["Normal"], fontSize=9, textColor=colors.grey)
    est_h = ParagraphStyle("h", parent=estilos["Heading3"], spaceBefore=10)
    est_txt = ParagraphStyle("p", parent=estilos["BodyText"], leading=15, alignment=4)

    menor = paciente.persona
    adulto = apoderado.persona

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title=titulo,
        author="NexoVitalis360",
    )

    def tabla(filas):
        t = Table(filas, colWidths=[5 * cm, 12 * cm])
        t.setStyle(
            TableStyle(
                [
                    ("FONTSIZE", (0, 0), (-1, -1), 9.5),
                    ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#444444")),
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.lightgrey),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ]
            )
        )
        return t

    historia = [
        Paragraph("NexoVitalis360 · Centro Clínico Pediátrico", est_sub),
        Paragraph(escape(titulo), est_titulo),
        Paragraph(
            escape(
                f"Versión {version} · Emitido el {fecha_emision:%d/%m/%Y %H:%M} UTC · "
                f"Código de paciente {paciente.codigo_paciente}"
            ),
            est_sub,
        ),
        Paragraph("Datos del menor", est_h),
        tabla(
            [
                _fila("Nombres y apellidos", escape(f"{menor.nombres} {menor.apellidos}")),
                _fila("Documento", escape(f"{menor.tipo_documento} {menor.nro_documento}")),
                _fila(
                    "Fecha de nacimiento",
                    menor.fecha_nacimiento.strftime("%d/%m/%Y") if menor.fecha_nacimiento else "",
                ),
                _fila("Edad", escape(paciente.edad_calculada)),
            ]
        ),
        Paragraph("Datos del apoderado legal", est_h),
        tabla(
            [
                _fila("Nombres y apellidos", escape(f"{adulto.nombres} {adulto.apellidos}")),
                _fila("Documento", escape(f"{adulto.tipo_documento} {adulto.nro_documento}")),
                _fila("Vínculo", escape(apoderado.get_vinculo_parentesco_display())),
                _fila("Teléfono", escape(adulto.telefono)),
            ]
        ),
        Spacer(1, 10),
    ]
    historia += [Paragraph(escape(p), est_txt) for p in parrafos]
    historia += [
        Spacer(1, 50),
        Table(
            [
                ["_______________________________", "_______________________________"],
                ["Firma del apoderado legal", "Fecha de firma"],
            ],
            colWidths=[8.5 * cm, 8.5 * cm],
            style=TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("FONTSIZE", (0, 0), (-1, -1), 9)]),
        ),
    ]
    doc.build(historia)
    return buffer.getvalue()
