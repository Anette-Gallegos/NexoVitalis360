from django.test import TestCase, override_settings

from apps.citas import constants as C
from apps.citas.checks import verificar_respaldo_financiero
from apps.citas.exceptions import ReglaNegocioError

from .base import CitasTestMixin

E = C.EstadoCita


class OmitirRespaldoFinancieroTests(CitasTestMixin, TestCase):
    """Bypass de desarrollo mientras PKG-05 no exista."""

    def test_por_defecto_sin_paquete_ni_pago_no_se_puede_reservar(self):
        self.paquetes.disponible = False
        with self.assertRaises(ReglaNegocioError) as cm:
            self.reservar()
        self.assertCodigo(cm.exception, "SIN_RESPALDO_FINANCIERO")

    @override_settings(CITAS_OMITIR_RESPALDO_FINANCIERO=True)
    def test_con_el_flag_reserva_sin_respaldo_y_no_toca_paquetes_ni_pagos(self):
        self.paquetes.disponible = False
        cita = self.reservar()
        self.assertIsNone(cita.id_paquete_usado)
        self.pagos.vincular.assert_not_called()

    @override_settings(CITAS_OMITIR_RESPALDO_FINANCIERO=True)
    def test_con_el_flag_el_ciclo_completo_no_descuenta_sesiones(self):
        self.paquetes.disponible = False
        cita = self.reservar()
        for estado in (E.CONFIRMADA, E.EN_ATENCION, E.ATENDIDA):
            self.transicionar(cita, estado)
        cita.refresh_from_db()
        self.assertEqual(cita.estado_cita, E.ATENDIDA)
        self.assertTrue(cita.elegible_liquidacion)
        self.assertEqual(self.paquetes.descuentos, [])

    def test_el_check_de_despliegue_marca_el_flag_como_error(self):
        with override_settings(CITAS_OMITIR_RESPALDO_FINANCIERO=True):
            self.assertEqual([e.id for e in verificar_respaldo_financiero(None)], ["citas.E001"])
        with override_settings(CITAS_OMITIR_RESPALDO_FINANCIERO=False):
            self.assertEqual(verificar_respaldo_financiero(None), [])
