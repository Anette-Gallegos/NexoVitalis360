"""Adaptador simulado de SUNAT (PSE/OSE) en modo sandbox: XML UBL 2.1, CDR y PDF."""
import hashlib
import io
from xml.etree import ElementTree as ET

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from .constants import TZ_LIMA, TipoComprobante
from .exceptions import SunatNoDisponibleError

NS_INVOICE = "urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
NS_APPRESP = "urn:oasis:names:specification:ubl:schema:xsd:ApplicationResponse-2"
NS_CAC = "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
NS_CBC = "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2"
NS_EXT = "urn:oasis:names:specification:ubl:schema:xsd:CommonExtensionComponents-2"
NS_DS = "http://www.w3.org/2000/09/xmldsig#"

for _p, _u in (("", NS_INVOICE), ("cac", NS_CAC), ("cbc", NS_CBC), ("ext", NS_EXT), ("ds", NS_DS)):
    ET.register_namespace(_p, _u)


def _sub(padre, ns, tag, texto=None, **attrs):
    el = ET.SubElement(padre, f"{{{ns}}}{tag}", {k: str(v) for k, v in attrs.items()})
    if texto is not None:
        el.text = str(texto)
    return el


def _m(valor) -> str:
    return f"{valor:.2f}"


class SunatMockService:
    def __init__(self, simular_fallo: bool | None = None):
        if simular_fallo is None:
            simular_fallo = getattr(settings, "SIMULAR_FALLO_SUNAT", False)
        self.simular_fallo = bool(simular_fallo)

    # ── datos auxiliares ──
    @staticmethod
    def emisor() -> dict:
        datos = {"ruc": "20000000001", "razon_social": "NexoVitalis360 S.A.C.", "direccion": "Lima, Perú"}
        datos.update(getattr(settings, "FINANZAS_EMISOR", {}))
        return datos

    @staticmethod
    def descripcion(comp) -> str:
        pago = comp.pago
        if pago.paquete_id:
            return f"Paquete de sesiones: {pago.paquete.nombre_plan}"
        if pago.cita_id:
            return f"Atención de salud, cita {pago.cita.codigo_cita}"
        return "Servicios de salud"

    @staticmethod
    def _es_factura(comp) -> bool:
        return comp.tipo_comprobante == TipoComprobante.FACTURA

    # ── XML UBL 2.1 ──
    def generar_xml_ubl(self, comp) -> bytes:
        emisor = self.emisor()
        local = comp.fecha_emision.astimezone(TZ_LIMA)
        digest = hashlib.sha256(
            f"{comp.serie_correlativo}|{comp.doc_receptor}|{comp.monto_total}".encode()
        ).hexdigest()

        root = ET.Element(f"{{{NS_INVOICE}}}Invoice")
        ext = _sub(_sub(root, NS_EXT, "UBLExtensions"), NS_EXT, "UBLExtension")
        firma = _sub(_sub(ext, NS_EXT, "ExtensionContent"), NS_DS, "Signature")
        _sub(_sub(firma, NS_DS, "SignedInfo"), NS_DS, "DigestValue", digest)
        _sub(firma, NS_DS, "SignatureValue", "MOCK-X509-SANDBOX")

        _sub(root, NS_CBC, "UBLVersionID", "2.1")
        _sub(root, NS_CBC, "CustomizationID", "2.0")
        _sub(root, NS_CBC, "ID", comp.serie_correlativo)
        _sub(root, NS_CBC, "IssueDate", local.strftime("%Y-%m-%d"))
        _sub(root, NS_CBC, "IssueTime", local.strftime("%H:%M:%S"))
        _sub(root, NS_CBC, "InvoiceTypeCode", "01" if self._es_factura(comp) else "03", listID="0101")
        _sub(root, NS_CBC, "DocumentCurrencyCode", "PEN")

        prov = _sub(_sub(root, NS_CAC, "AccountingSupplierParty"), NS_CAC, "Party")
        _sub(_sub(prov, NS_CAC, "PartyIdentification"), NS_CBC, "ID", emisor["ruc"], schemeID="6")
        _sub(_sub(prov, NS_CAC, "PartyLegalEntity"), NS_CBC, "RegistrationName", emisor["razon_social"])

        cli = _sub(_sub(root, NS_CAC, "AccountingCustomerParty"), NS_CAC, "Party")
        _sub(
            _sub(cli, NS_CAC, "PartyIdentification"), NS_CBC, "ID", comp.doc_receptor,
            schemeID="6" if self._es_factura(comp) else "1",
        )
        _sub(_sub(cli, NS_CAC, "PartyLegalEntity"), NS_CBC, "RegistrationName", comp.nombre_razon_social)

        def bloque_igv(padre):
            tt = _sub(padre, NS_CAC, "TaxTotal")
            _sub(tt, NS_CBC, "TaxAmount", _m(comp.monto_igv), currencyID="PEN")
            st = _sub(tt, NS_CAC, "TaxSubtotal")
            _sub(st, NS_CBC, "TaxableAmount", _m(comp.monto_subtotal), currencyID="PEN")
            _sub(st, NS_CBC, "TaxAmount", _m(comp.monto_igv), currencyID="PEN")
            esquema = _sub(_sub(st, NS_CAC, "TaxCategory"), NS_CAC, "TaxScheme")
            _sub(esquema, NS_CBC, "ID", "1000")
            _sub(esquema, NS_CBC, "Name", "IGV")
            _sub(esquema, NS_CBC, "TaxTypeCode", "VAT")

        bloque_igv(root)
        tot = _sub(root, NS_CAC, "LegalMonetaryTotal")
        _sub(tot, NS_CBC, "LineExtensionAmount", _m(comp.monto_subtotal), currencyID="PEN")
        _sub(tot, NS_CBC, "TaxInclusiveAmount", _m(comp.monto_total), currencyID="PEN")
        _sub(tot, NS_CBC, "PayableAmount", _m(comp.monto_total), currencyID="PEN")

        linea = _sub(root, NS_CAC, "InvoiceLine")
        _sub(linea, NS_CBC, "ID", "1")
        _sub(linea, NS_CBC, "InvoicedQuantity", "1", unitCode="ZZ")
        _sub(linea, NS_CBC, "LineExtensionAmount", _m(comp.monto_subtotal), currencyID="PEN")
        bloque_igv(linea)
        _sub(_sub(linea, NS_CAC, "Item"), NS_CBC, "Description", self.descripcion(comp))
        _sub(_sub(linea, NS_CAC, "Price"), NS_CBC, "PriceAmount", _m(comp.monto_subtotal), currencyID="PEN")
        return ET.tostring(root, encoding="utf-8", xml_declaration=True)

    # ── CDR simulado ──
    def generar_cdr(self, comp) -> bytes:
        ahora = comp.fecha_emision.astimezone(TZ_LIMA)
        root = ET.Element(f"{{{NS_APPRESP}}}ApplicationResponse")
        _sub(root, NS_CBC, "UBLVersionID", "2.0")
        _sub(root, NS_CBC, "ID", f"CDR-{comp.serie_correlativo}")
        _sub(root, NS_CBC, "ResponseDate", ahora.strftime("%Y-%m-%d"))
        doc = _sub(root, NS_CAC, "DocumentResponse")
        resp = _sub(doc, NS_CAC, "Response")
        _sub(resp, NS_CBC, "ResponseCode", "0")
        _sub(resp, NS_CBC, "Description", f"El comprobante {comp.serie_correlativo} ha sido aceptado (SANDBOX)")
        _sub(_sub(doc, NS_CAC, "DocumentReference"), NS_CBC, "ID", comp.serie_correlativo)
        return ET.tostring(root, encoding="utf-8", xml_declaration=True)

    # ── PDF (representación impresa) ──
    def generar_pdf(self, comp) -> bytes:
        emisor = self.emisor()
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=A4)
        _, alto = A4
        y = alto - 50
        c.setFont("Helvetica-Bold", 14)
        c.drawString(50, y, emisor["razon_social"])
        c.setFont("Helvetica", 10)
        y -= 16
        c.drawString(50, y, f"RUC {emisor['ruc']} · {emisor['direccion']}")
        y -= 34
        c.setFont("Helvetica-Bold", 13)
        c.drawString(50, y, f"{comp.get_tipo_comprobante_display().upper()} ELECTRÓNICA {comp.serie_correlativo}")
        c.setFont("Helvetica", 10)
        y -= 24
        c.drawString(50, y, f"Fecha de emisión: {comp.fecha_emision.astimezone(TZ_LIMA):%d/%m/%Y %H:%M}")
        y -= 16
        c.drawString(50, y, f"Receptor: {comp.nombre_razon_social}")
        y -= 16
        c.drawString(50, y, f"{'RUC' if self._es_factura(comp) else 'DNI'}: {comp.doc_receptor}")
        y -= 30
        c.drawString(50, y, f"Descripción: {self.descripcion(comp)}")
        y -= 40
        for etiqueta, valor in (
            ("Subtotal", comp.monto_subtotal), ("IGV (18%)", comp.monto_igv), ("Total", comp.monto_total)
        ):
            c.drawString(360, y, f"{etiqueta}:")
            c.drawRightString(540, y, f"S/ {_m(valor)}")
            y -= 16
        c.setFont("Helvetica-Oblique", 8)
        c.drawString(50, 40, "Representación impresa — ENTORNO SANDBOX, sin validez tributaria.")
        c.showPage()
        c.save()
        return buf.getvalue()

    # ── almacenamiento y envío ──
    @staticmethod
    def guardar(nombre: str, contenido: bytes) -> str:
        return default_storage.save(f"finanzas/comprobantes/{nombre}", ContentFile(contenido))

    def asegurar_artefactos(self, comp) -> bytes:
        """Genera (una sola vez) XML y PDF; devuelve el XML. Idempotente en reintentos."""
        if comp.xml_ubl_s3:
            with default_storage.open(comp.xml_ubl_s3, "rb") as f:
                xml = f.read()
        else:
            xml = self.generar_xml_ubl(comp)
            comp.xml_ubl_s3 = self.guardar(f"{comp.serie_correlativo}.xml", xml)
        if not comp.pdf_s3:
            comp.pdf_s3 = self.guardar(f"{comp.serie_correlativo}.pdf", self.generar_pdf(comp))
        return xml

    def enviar(self, comp, xml_bytes: bytes) -> bytes:
        if self.simular_fallo:
            raise SunatNoDisponibleError("Timeout simulado al comunicarse con el PSE/OSE (sandbox).")
        return self.generar_cdr(comp)

    def guardar_cdr(self, comp, cdr: bytes) -> str:
        return self.guardar(f"CDR-{comp.serie_correlativo}.xml", cdr)
