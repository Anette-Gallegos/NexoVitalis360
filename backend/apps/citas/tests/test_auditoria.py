from unittest import mock

from django.test import TestCase
from rest_framework.test import APIClient

from apps.citas import constants as C
from apps.citas import services
from apps.citas.models import EnlaceVideoconferencia
from apps.core.models import AuditoriaLog

from .base import CitasTestMixin
from .factories import crear_paciente_habilitado, horario_unico

BASE = "/api/v1/citas"


class AuditoriaApiTests(CitasTestMixin, TestCase):
    """Invariante 2 de CLAUDE.md: usuario, IP y payloads en TB_AUDITORIA_LOGS."""

    def setUp(self):
        super().setUp()
        self.api = APIClient()
        self.api.force_authenticate(user=self.admin)

    def _confirmar_por_api(self, cita):
        return self.api.post(
            f"{BASE}/reservas/{cita.pk}/transicionar-estado/",
            {"estado_nuevo": "CONFIRMADA"},
            format="json",
            REMOTE_ADDR="203.0.113.7",
        )

    def test_peticion_registra_usuario_ip_y_payloads(self):
        cita = self.reservar()
        r = self._confirmar_por_api(cita)
        self.assertEqual(r.status_code, 200, r.data)

        log = AuditoriaLog.objects.filter(
            entidad_auditada="TB_CITAS", id_registro_afectado=cita.pk, operacion="STATE_CHG"
        ).latest("id_auditoria")
        self.assertEqual(log.usuario_responsable_id, self.admin.pk)
        self.assertEqual(log.ip_origen, "203.0.113.7")
        self.assertEqual(log.payload_before["estado_cita"], "PENDIENTE")
        self.assertEqual(log.payload_after["estado_cita"], "CONFIRMADA")

        hist = AuditoriaLog.objects.filter(
            entidad_auditada="TB_HISTORIAL_CITAS",
            operacion="INSERT",
            payload_after__cita=str(cita.pk),
            payload_after__estado_nuevo="CONFIRMADA",
        ).latest("id_auditoria")
        self.assertEqual(hist.usuario_responsable_id, self.admin.pk)
        self.assertEqual(hist.ip_origen, "203.0.113.7")

    def test_el_contexto_de_una_peticion_no_contamina_operaciones_posteriores(self):
        cita = self.reservar()
        self._confirmar_por_api(cita)

        otro = horario_unico(self.especialista)
        services.bloquear_horario(id_horario=otro.pk, bloquear=True, usuario=self.admin)

        log = AuditoriaLog.objects.filter(
            entidad_auditada="TB_HORARIOS", id_registro_afectado=otro.pk, operacion="STATE_CHG"
        ).latest("id_auditoria")
        self.assertIsNone(log.usuario_responsable_id)
        self.assertIsNone(log.ip_origen)

    def test_pin_y_token_del_enlace_se_enmascaran(self):
        p, _ = crear_paciente_habilitado(consentimiento_teleconsulta=True)
        cita = self.reservar(paciente=p, modalidad=C.Modalidad.VIRTUAL)
        enlace = EnlaceVideoconferencia.objects.get(cita=cita)

        alta = AuditoriaLog.objects.filter(
            entidad_auditada="TB_ENLACES_VIDEOCONFERENCIA",
            id_registro_afectado=enlace.pk,
            operacion="INSERT",
        ).first()
        self.assertIsNotNone(alta)
        self.assertEqual(alta.payload_after["pin_acceso"], "***")
        self.assertEqual(alta.payload_after["token_sesion_hash"], "***")

        enlace.pin_acceso = "PIN-NUEVO"
        enlace.save()
        cambio = AuditoriaLog.objects.filter(
            entidad_auditada="TB_ENLACES_VIDEOCONFERENCIA",
            id_registro_afectado=enlace.pk,
            operacion="UPDATE",
        ).latest("id_auditoria")
        self.assertEqual(cambio.payload_before["pin_acceso"], "***")
        self.assertEqual(cambio.payload_after["pin_acceso"], "***[MODIFICADO]")

    def test_rollback_de_reservar_no_deja_auditoria_huerfana(self):
        antes = AuditoriaLog.objects.count()
        with mock.patch.object(services, "_registrar_historial", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                self.reservar()
        self.assertEqual(AuditoriaLog.objects.count(), antes)
