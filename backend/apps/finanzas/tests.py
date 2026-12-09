import itertools
from datetime import date, time, timedelta
from decimal import Decimal
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from apps.citas.models import Cita, Especialidad, Especialista, Horario
from apps.core.models import Persona
from apps.filiacion.models import Apoderado, Paciente

from . import constants as C
from . import services
from .exceptions import FinanzasError, LiquidacionInmutableError
from .models import ConvenioDescuento, LiquidacionHonorarios, PaqueteSesiones, hoy_lima

D = Decimal
_n = itertools.count(1)
_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
_PDF = b"%PDF-1.4 voucher de prueba"


def _persona():
    n = next(_n)
    return Persona.objects.create(
        tipo_documento="DNI", nro_documento=f"7{n:07d}", nombres=f"Nombre{n}", apellidos=f"Apellido{n}",
        fecha_nacimiento=date(2018, 1, 1),
    )


@override_settings(STORAGES=_STORAGES, SIMULAR_FALLO_SUNAT=False)
class FinanzasBase(TestCase):
    def setUp(self):
        self.apoderado = Apoderado.objects.create(persona=_persona(), vinculo_parentesco="MADRE")
        self.paciente = Paciente.objects.create(persona=_persona(), apoderado=self.apoderado)
        self.especialidad = Especialidad.objects.create(nombre="Terapia de Lenguaje", area_clinica="LENGUAJE")
        self.especialista = self._especialista(self.especialidad, D("100.00"), D("60.00"))
        self._dia = itertools.count(1)

    def _especialista(self, especialidad, tarifa, pct):
        return Especialista.objects.create(
            persona=_persona(), especialidad=especialidad, tarifa_base_consulta=tarifa, porcentaje_honorario=pct
        )

    def _cita(self, *, fecha=None, estado="ATENDIDA", paquete=None, especialista=None):
        esp = especialista or self.especialista
        fecha = fecha or date(2026, 11, next(self._dia))
        h = Horario.objects.create(
            especialista=esp, fecha=fecha, hora_inicio=time(9, 0), hora_fin=time(9, 30), estado_slot="OCUPADO"
        )
        return Cita.objects.create(
            paciente=self.paciente, especialista=esp, horario=h, modalidad="PRESENCIAL", estado_cita=estado,
            motivo_consulta="Control", paquete_usado=paquete,
        )

    def _paquete_activo(self, sesiones=2, precio=D("200.00")):
        p = services.crear_paquete(
            paciente=self.paciente, especialidad=self.especialidad, nombre_plan=f"Plan {sesiones}",
            sesiones_totales=sesiones, precio_lista=precio,
        )
        services.registrar_pago(paquete=p, medio_pago="EFECTIVO")
        p.refresh_from_db()
        return p

    def _pago_validado(self, monto_base=None):
        return services.registrar_pago(cita=self._cita(estado="PENDIENTE"), medio_pago="EFECTIVO", monto_base=monto_base)


# ───────────────────────── IGV ─────────────────────────
class CalculoIGVTests(TestCase):
    def test_total_118_da_subtotal_100_e_igv_18(self):
        self.assertEqual(services.calcular_igv(D("118.00")), (D("100.00"), D("18.00")))

    def test_redondeo_a_dos_decimales(self):
        self.assertEqual(services.calcular_igv(D("100.00")), (D("84.75"), D("15.25")))
        self.assertEqual(services.calcular_igv(D("50.00")), (D("42.37"), D("7.63")))

    def test_subtotal_mas_igv_siempre_igual_al_total(self):
        for total in ("0.01", "9.99", "35.50", "250.00", "1234.56"):
            sub, igv = services.calcular_igv(D(total))
            self.assertEqual(sub + igv, D(total))


# ───────────────────────── Boleta vs Factura ─────────────────────────
class BoletaFacturaTests(FinanzasBase):
    def _codigo(self, tipo, doc, nombre=""):
        with self.assertRaises(FinanzasError) as cm:
            services.validar_receptor(tipo, doc, nombre)
        return cm.exception.codigo

    def test_boleta_exige_dni_de_8_digitos(self):
        for doc in ("1234567", "123456789", "1234567A", ""):
            self.assertEqual(self._codigo("BOLETA", doc, "Ana"), "DOC_BOLETA_INVALIDO")
        self.assertEqual(services.validar_receptor("BOLETA", "12345678", "Ana"), ("12345678", "Ana"))

    def test_factura_exige_ruc_11_digitos_prefijo_10_o_20_y_razon_social(self):
        self.assertEqual(self._codigo("FACTURA", "12345678", "ACME"), "RUC_INVALIDO")
        self.assertEqual(self._codigo("FACTURA", "30123456789", "ACME"), "RUC_INVALIDO")
        self.assertEqual(self._codigo("FACTURA", "20123456789", ""), "RAZON_SOCIAL_REQUERIDA")
        self.assertEqual(services.validar_receptor("FACTURA", "20123456789", "ACME SAC")[0], "20123456789")
        self.assertEqual(services.validar_receptor("FACTURA", "10123456789", "Juan")[0], "10123456789")

    def test_series_y_correlativos_sin_huecos(self):
        b1 = services.emitir_comprobante(pago_id=self._pago_validado().pk, tipo_comprobante="BOLETA", doc_receptor="12345678", nombre_razon_social="Ana")
        b2 = services.emitir_comprobante(pago_id=self._pago_validado().pk, tipo_comprobante="BOLETA", doc_receptor="12345678", nombre_razon_social="Ana")
        f1 = services.emitir_comprobante(pago_id=self._pago_validado().pk, tipo_comprobante="FACTURA", doc_receptor="20123456789", nombre_razon_social="ACME")
        self.assertEqual([b1.serie_correlativo, b2.serie_correlativo], ["B001-00000001", "B001-00000002"])
        self.assertEqual(f1.serie_correlativo, "F001-00000001")

    def test_boleta_autocompleta_receptor_con_el_apoderado(self):
        comp = services.emitir_comprobante(pago_id=self._pago_validado().pk, tipo_comprobante="BOLETA")
        self.assertEqual(comp.doc_receptor, self.apoderado.persona.nro_documento)

    def test_comprobante_calcula_igv_sobre_el_total_pagado(self):
        pago = self._pago_validado(monto_base=D("118.00"))
        comp = services.emitir_comprobante(pago_id=pago.pk, tipo_comprobante="BOLETA", doc_receptor="12345678", nombre_razon_social="Ana")
        self.assertEqual((comp.monto_subtotal, comp.monto_igv, comp.monto_total), (D("100.00"), D("18.00"), D("118.00")))


# ───────────────────────── Facturación: sandbox y resiliencia ─────────────────────────
class FacturacionSunatTests(FinanzasBase):
    def test_emision_exitosa_genera_xml_ubl_21_cdr_y_pdf(self):
        comp = services.emitir_comprobante(pago_id=self._pago_validado().pk, tipo_comprobante="BOLETA", doc_receptor="12345678", nombre_razon_social="Ana")
        self.assertEqual(comp.estado_sunat, "ACEPTADO")
        self.assertTrue(comp.cdr_sunat_s3 and comp.pdf_s3)
        xml = services.abrir_archivo(comp.xml_ubl_s3).read()
        self.assertIn(b"<?xml", xml)
        self.assertIn(b"Invoice", xml)
        self.assertIn(b"2.1", xml)

    def test_requiere_pago_validado_y_no_duplica(self):
        p = services.crear_paquete(paciente=self.paciente, especialidad=self.especialidad, nombre_plan="X", sesiones_totales=4, precio_lista=D("400"))
        pago = services.registrar_pago(
            paquete=p, medio_pago="YAPE_PLIN", entidad_bancaria="Yape", nro_operacion_bancaria="OP1",
            archivo=SimpleUploadedFile("v.pdf", _PDF),
        )
        with self.assertRaises(FinanzasError) as cm:
            services.emitir_comprobante(pago_id=pago.pk, tipo_comprobante="BOLETA", doc_receptor="12345678", nombre_razon_social="Ana")
        self.assertEqual(cm.exception.codigo, "PAGO_NO_VALIDADO")
        services.validar_voucher(pago_id=pago.pk, usuario=None)
        services.emitir_comprobante(pago_id=pago.pk, tipo_comprobante="BOLETA", doc_receptor="12345678", nombre_razon_social="Ana")
        with self.assertRaises(FinanzasError) as cm:
            services.emitir_comprobante(pago_id=pago.pk, tipo_comprobante="BOLETA", doc_receptor="12345678", nombre_razon_social="Ana")
        self.assertEqual(cm.exception.codigo, "COMPROBANTE_EXISTENTE")

    @mock.patch("apps.finanzas.tasks.reintentar_sunat_task.apply_async")
    def test_fallo_sunat_deja_pendiente_encola_y_no_revierte_el_pago(self, apply_async):
        pago = self._pago_validado()
        with self.captureOnCommitCallbacks(execute=True):
            comp = services.emitir_comprobante(
                pago_id=pago.pk, tipo_comprobante="BOLETA", doc_receptor="12345678", nombre_razon_social="Ana",
                simular_fallo=True,
            )
        pago.refresh_from_db()
        self.assertTrue(pago.validado)
        self.assertEqual(comp.estado_sunat, "PENDIENTE")
        self.assertTrue(comp.ultimo_error)
        apply_async.assert_called_once()
        # Recuperación idempotente: se reintenta con SUNAT disponible y un segundo reintento no cambia nada.
        ok = services.procesar_envio_sunat(comp.pk, simular_fallo=False)
        self.assertEqual(ok.estado_sunat, "ACEPTADO")
        cdr = ok.cdr_sunat_s3
        self.assertEqual(services.procesar_envio_sunat(comp.pk).cdr_sunat_s3, cdr)


# ───────────────────────── Paquetes (F10 / F11) ─────────────────────────
class PaqueteTests(FinanzasBase):
    def test_paquete_nace_pendiente_y_se_activa_al_validar_el_pago(self):
        p = services.crear_paquete(paciente=self.paciente, especialidad=self.especialidad, nombre_plan="8 sesiones", sesiones_totales=8, precio_lista=D("640"))
        self.assertEqual(p.estado, "PENDIENTE_PAGO")
        pago = services.registrar_pago(
            paquete=p, medio_pago="TRANSFERENCIA", entidad_bancaria="BCP", nro_operacion_bancaria="123",
            archivo=SimpleUploadedFile("v.pdf", _PDF),
        )
        self.assertFalse(pago.validado)
        p.refresh_from_db()
        self.assertEqual(p.estado, "PENDIENTE_PAGO")
        services.validar_voucher(pago_id=pago.pk, usuario=None)
        p.refresh_from_db()
        self.assertEqual((p.estado, p.monto_pagado), ("ACTIVO", D("640.00")))

    def test_deduccion_atomica_idempotente_y_agotado(self):
        p = self._paquete_activo(sesiones=2)
        c1, c2 = self._cita(paquete=p), self._cita(paquete=p)
        services.descontar_sesion(c1.pk)
        services.descontar_sesion(c1.pk)  # idempotente
        p.refresh_from_db()
        self.assertEqual((p.sesiones_restantes, p.estado), (1, "ACTIVO"))
        services.descontar_sesion(c2.pk)
        p.refresh_from_db()
        self.assertEqual((p.sesiones_restantes, p.estado), (0, "AGOTADO"))
        c1.refresh_from_db()
        self.assertTrue(c1.sesion_descontada)

    def test_cita_sin_paquete_no_descuenta(self):
        self.assertIsNone(services.descontar_sesion(self._cita().pk))

    def test_f10_valida_paciente_especialidad_estado_y_saldo(self):
        p = self._paquete_activo(sesiones=1)
        args = dict(paquete_id=p.pk, paciente_id=self.paciente.pk, especialidad_id=self.especialidad.pk)
        self.assertEqual(services.validar_paquete_para_reserva(**args).pk, p.pk)
        otra = Especialidad.objects.create(nombre="Psicología Infantil", area_clinica="PSICOLOGIA")
        with self.assertRaises(FinanzasError) as cm:
            services.validar_paquete_para_reserva(**{**args, "especialidad_id": otra.pk})
        self.assertEqual(cm.exception.codigo, "PAQUETE_OTRA_ESPECIALIDAD")
        self._cita(estado="PENDIENTE", paquete=p)  # reserva comprometida agota el saldo disponible
        with self.assertRaises(FinanzasError) as cm:
            services.validar_paquete_para_reserva(**args)
        self.assertEqual(cm.exception.codigo, "SIN_SALDO")

    def test_vencimiento_nocturno(self):
        p = self._paquete_activo()
        PaqueteSesiones.objects.filter(pk=p.pk).update(fecha_vencimiento=hoy_lima() - timedelta(days=1))
        self.assertEqual(services.vencer_paquetes(), 1)
        p.refresh_from_db()
        self.assertEqual(p.estado, "VENCIDO")
        self.assertEqual(services.vencer_paquetes(), 0)


# ───────────────────────── Vouchers y convenios ─────────────────────────
class VoucherConvenioTests(FinanzasBase):
    def _transferencia(self, nro="999", entidad="BCP"):
        return services.registrar_pago(
            cita=self._cita(estado="PENDIENTE"), medio_pago="TRANSFERENCIA", entidad_bancaria=entidad,
            nro_operacion_bancaria=nro, archivo=SimpleUploadedFile("v.pdf", _PDF),
        )

    def test_nro_operacion_unico_por_entidad_y_dia(self):
        self._transferencia()
        with self.assertRaises(FinanzasError) as cm:
            self._transferencia()
        self.assertEqual(cm.exception.codigo, "VOUCHER_DUPLICADO")
        self.assertIsNotNone(self._transferencia(entidad="INTERBANK"))  # otra entidad: permitido

    def test_transferencia_exige_voucher_y_formato_valido(self):
        with self.assertRaises(FinanzasError) as cm:
            services.registrar_pago(cita=self._cita(estado="PENDIENTE"), medio_pago="YAPE_PLIN", entidad_bancaria="Yape", nro_operacion_bancaria="1")
        self.assertEqual(cm.exception.codigo, "VOUCHER_REQUERIDO")
        with self.assertRaises(FinanzasError) as cm:
            services.registrar_pago(
                cita=self._cita(estado="PENDIENTE"), medio_pago="YAPE_PLIN", entidad_bancaria="Yape",
                nro_operacion_bancaria="2", archivo=SimpleUploadedFile("v.exe", b"MZ....."),
            )
        self.assertEqual(cm.exception.codigo, "VOUCHER_FORMATO_INVALIDO")

    def test_efectivo_nace_validado_y_aplica_convenio_vigente(self):
        conv = ConvenioDescuento.objects.create(
            institucion_aliada="Colegio X", porcentaje_descuento=D("10.00"), fecha_vigencia_hasta=hoy_lima() + timedelta(days=30)
        )
        pago = services.registrar_pago(cita=self._cita(estado="PENDIENTE"), medio_pago="EFECTIVO", convenio=conv)
        self.assertTrue(pago.validado)
        self.assertEqual((pago.monto_base, pago.monto_descuento, pago.monto_pagado), (D("100.00"), D("10.00"), D("90.00")))

    def test_convenio_vencido_se_rechaza(self):
        conv = ConvenioDescuento.objects.create(
            institucion_aliada="Colegio Y", porcentaje_descuento=D("10.00"), fecha_vigencia_hasta=hoy_lima() - timedelta(days=1)
        )
        with self.assertRaises(FinanzasError) as cm:
            services.registrar_pago(cita=self._cita(estado="PENDIENTE"), medio_pago="EFECTIVO", convenio=conv)
        self.assertEqual(cm.exception.codigo, "CONVENIO_NO_VIGENTE")

    def test_rechazar_voucher_libera_el_numero_de_operacion(self):
        pago = self._transferencia(nro="555")
        services.rechazar_voucher(pago_id=pago.pk, usuario=None, motivo="Voucher ilegible")
        self.assertIsNotNone(self._transferencia(nro="555"))


# ───────────────────────── Liquidación de honorarios ─────────────────────────
class LiquidacionTests(FinanzasBase):
    def test_corte_mensual_solo_citas_atendidas_del_periodo_y_no_liquidadas(self):
        for d in (3, 10, 20):
            self._cita(fecha=date(2026, 11, d))
        self._cita(fecha=date(2026, 10, 31))                       # otro mes
        self._cita(fecha=date(2026, 12, 1))                        # otro mes
        self._cita(fecha=date(2026, 11, 25), estado="PENDIENTE")   # no atendida
        liq = services.calcular_liquidacion(especialista_id=self.especialista.pk, periodo="2026-11")
        # 3 citas × S/100 × 60 %
        self.assertEqual((liq.total_citas_atendidas, liq.monto_bruto), (3, D("180.00")))
        self.assertEqual((liq.retencion_impuesto, liq.monto_neto, liq.estado_pago), (D("0.00"), D("180.00"), "CALCULADA"))
        self.assertEqual(len(liq.detalle), 3)
        self.assertEqual(Cita.objects.filter(liquidacion=liq).count(), 3)

    def test_recalcular_es_idempotente_e_incorpora_citas_nuevas_sin_duplicar(self):
        self._cita(fecha=date(2026, 11, 3))
        a = services.calcular_liquidacion(especialista_id=self.especialista.pk, periodo="2026-11")
        self._cita(fecha=date(2026, 11, 4))
        b = services.calcular_liquidacion(especialista_id=self.especialista.pk, periodo="2026-11")
        self.assertEqual(a.pk, b.pk)
        self.assertEqual((b.total_citas_atendidas, b.monto_bruto), (2, D("120.00")))
        self.assertEqual(LiquidacionHonorarios.objects.count(), 1)

    def test_retencion_4ta_8_por_ciento_sobre_el_umbral_y_exoneracion(self):
        esp = self._especialista(Especialidad.objects.create(nombre="Pediatría", area_clinica="MEDICINA"), D("1000.00"), D("50.00"))
        for d in (2, 3, 4, 5):
            self._cita(fecha=date(2026, 11, d), especialista=esp)
        liq = services.calcular_liquidacion(especialista_id=esp.pk, periodo="2026-11")
        self.assertEqual((liq.monto_bruto, liq.retencion_impuesto, liq.monto_neto), (D("2000.00"), D("160.00"), D("1840.00")))
        exo = services.calcular_liquidacion(especialista_id=esp.pk, periodo="2026-11", suspension_4ta=True)
        self.assertEqual((exo.retencion_impuesto, exo.monto_neto), (D("0.00"), D("2000.00")))

    def test_tarifa_aplicada_usa_el_pago_validado_de_la_cita(self):
        cita = self._cita(fecha=date(2026, 11, 3))
        services.registrar_pago(cita=cita, medio_pago="EFECTIVO", monto_base=D("80.00"))
        liq = services.calcular_liquidacion(especialista_id=self.especialista.pk, periodo="2026-11")
        self.assertEqual(liq.detalle[0]["tarifa_aplicada"], "80.00")
        self.assertEqual(liq.monto_bruto, D("48.00"))  # 80 × 60 %

    def test_flujo_de_estados_e_inmutabilidad_tras_pagada(self):
        self._cita(fecha=date(2026, 11, 3))
        liq = services.calcular_liquidacion(especialista_id=self.especialista.pk, periodo="2026-11")
        with self.assertRaises(FinanzasError) as cm:
            services.marcar_liquidacion_pagada(liquidacion_id=liq.pk)
        self.assertEqual(cm.exception.codigo, "TRANSICION_INVALIDA")
        self.assertEqual(services.aprobar_liquidacion(liquidacion_id=liq.pk, usuario=None).estado_pago, "APROBADA")
        pagada = services.marcar_liquidacion_pagada(liquidacion_id=liq.pk)
        self.assertEqual(pagada.estado_pago, "PAGADA")
        with self.assertRaises(FinanzasError) as cm:
            services.calcular_liquidacion(especialista_id=self.especialista.pk, periodo="2026-11")
        self.assertEqual(cm.exception.codigo, "LIQUIDACION_CERRADA")
        pagada.monto_bruto = D("1.00")
        with self.assertRaises(LiquidacionInmutableError):
            pagada.save()

    def test_periodo_invalido_y_sin_citas(self):
        with self.assertRaises(FinanzasError) as cm:
            services.calcular_liquidacion(especialista_id=self.especialista.pk, periodo="2026-13")
        self.assertEqual(cm.exception.codigo, "PERIODO_INVALIDO")
        with self.assertRaises(FinanzasError) as cm:
            services.calcular_liquidacion(especialista_id=self.especialista.pk, periodo="2026-11")
        self.assertEqual(cm.exception.codigo, "SIN_CITAS_ATENDIDAS")
