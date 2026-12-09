from datetime import timedelta
from unittest import mock
from uuid import uuid4

from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.citas import constants as C
from apps.citas import services
from apps.citas.models import EnlaceVideoconferencia, NotificacionCita
from apps.core.models import AuditoriaLog

from .base import CitasTestMixin
from .factories import crear_especialista, crear_paciente_habilitado, horario_unico

E = C.EstadoCita
T = C.TipoEvento
CH = C.Canal


class _Utiles(CitasTestMixin):
    def confirmada(self, **kw):
        cita = self.reservar(**kw)
        self.transicionar(cita, E.CONFIRMADA)
        return cita

    def notif(self, cita, tipo, canal):
        return NotificacionCita.objects.get(cita=cita, tipo_evento=tipo, canal=canal)

    def operaciones(self, n):
        return list(
            AuditoriaLog.objects.filter(
                entidad_auditada="TB_NOTIFICACIONES_CITAS", id_registro_afectado=n.pk
            )
            .order_by("id_auditoria")
            .values_list("operacion", flat=True)
        )

    def fallar_notificador(self):
        notificador = mock.Mock()
        notificador.enviar.side_effect = RuntimeError("SMTP caído")
        p = mock.patch("apps.citas.integraciones.obtener_notificador", return_value=notificador)
        p.start()
        self.addCleanup(p.stop)
        return notificador


class EnvioTests(_Utiles, TestCase):
    def test_email_se_envia_y_queda_enviado(self):
        cita = self.confirmada()
        n = self.notif(cita, T.CONFIRMACION, CH.EMAIL)

        services.enviar_notificacion(n.pk)

        n.refresh_from_db()
        self.assertEqual(n.estado_envio, C.EstadoEnvio.ENVIADO)
        self.assertEqual(n.intentos, 1)
        self.assertIsNotNone(n.fecha_envio)
        self.assertEqual(len(mail.outbox), 1)
        msg = mail.outbox[0]
        self.assertEqual(msg.to, [n.destinatario])
        self.assertEqual(msg.subject, "NexoVitalis360 · Cita confirmada")
        self.assertIn(cita.codigo_cita, msg.body)
        self.assertIn(f"{self.horario.fecha:%d/%m/%Y}", msg.body)
        self.assertIn("10:00", msg.body)

    def test_whatsapp_usa_el_stub_y_no_envia_correo(self):
        cita = self.confirmada()
        n = self.notif(cita, T.CONFIRMACION, CH.WHATSAPP)

        with self.assertLogs("apps.citas.integraciones", level="INFO") as cm:
            services.enviar_notificacion(n.pk)

        self.assertTrue(
            any("[STUB WHATSAPP]" in linea and n.destinatario in linea for linea in cm.output)
        )
        self.assertEqual(len(mail.outbox), 0)
        n.refresh_from_db()
        self.assertEqual(n.estado_envio, C.EstadoEnvio.ENVIADO)

    def test_es_idempotente(self):
        cita = self.confirmada()
        n = self.notif(cita, T.CONFIRMACION, CH.EMAIL)
        services.enviar_notificacion(n.pk)
        services.enviar_notificacion(n.pk)
        self.assertEqual(len(mail.outbox), 1)
        n.refresh_from_db()
        self.assertEqual(n.intentos, 1)

    def test_notificacion_inexistente_no_falla(self):
        self.assertIsNone(services.enviar_notificacion(uuid4()))
        self.assertEqual(len(mail.outbox), 0)

    def test_envio_exitoso_se_audita_como_state_chg(self):
        cita = self.confirmada()
        n = self.notif(cita, T.CONFIRMACION, CH.EMAIL)
        services.enviar_notificacion(n.pk)
        self.assertEqual(self.operaciones(n), ["INSERT", "STATE_CHG"])

    # ───────── contenido por tipo de evento ─────────
    def test_recordatorio_de_cita_confirmada_se_envia(self):
        cita = self.confirmada()
        n = self.notif(cita, T.RECORDATORIO_24H, CH.EMAIL)
        services.enviar_notificacion(n.pk)
        self.assertEqual(mail.outbox[0].subject, "NexoVitalis360 · Recordatorio de cita")
        self.assertIn("Le recordamos", mail.outbox[0].body)

    def test_cancelacion_se_notifica_con_su_asunto(self):
        cita = self.confirmada()
        self.transicionar(cita, E.CANCELADA, motivo="La familia viaja")
        n = self.notif(cita, T.CANCELACION, CH.EMAIL)
        services.enviar_notificacion(n.pk)
        self.assertEqual(mail.outbox[0].subject, "NexoVitalis360 · Cita cancelada")

    @override_settings(PUBLIC_APP_URL="https://portal.example")
    def test_virtual_pendiente_incluye_el_portal_autenticado(self):
        p, _ = crear_paciente_habilitado(consentimiento_teleconsulta=True)
        cita = self.confirmada(paciente=p, modalidad=C.Modalidad.VIRTUAL)
        enlace = EnlaceVideoconferencia.objects.get(cita=cita)
        enlace.estado_aprovisionamiento = "PENDIENTE"
        enlace.save(update_fields=["estado_aprovisionamiento"])
        n = self.notif(cita, T.CONFIRMACION, CH.EMAIL)
        services.enviar_notificacion(n.pk)
        self.assertIn("https://portal.example/citas", mail.outbox[0].body)
        self.assertNotIn(enlace.url_enlace_meet, mail.outbox[0].body)

    def test_presencial_no_incluye_enlace(self):
        cita = self.confirmada()
        n = self.notif(cita, T.CONFIRMACION, CH.EMAIL)
        services.enviar_notificacion(n.pk)
        self.assertNotIn("meet.google.com", mail.outbox[0].body)

    def test_alerta_roja_notifica_al_especialista(self):
        esp = crear_especialista(self.especialidad, email="dra.rojas@nexovitalis.test")
        p, _ = crear_paciente_habilitado(alerta_roja=True)
        self.reservar(paciente=p, horario=horario_unico(esp))

        n = NotificacionCita.objects.get(tipo_evento=T.ALERTA_ROJA, canal=CH.EMAIL)
        self.assertEqual(n.destinatario, "dra.rojas@nexovitalis.test")
        services.enviar_notificacion(n.pk)
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(mail.outbox[0].subject.startswith("NexoVitalis360 · ALERTA ROJA"))

    # ───────── recordatorios de citas que ya no están confirmadas ─────────
    def test_recordatorio_de_cita_que_dejo_de_estar_confirmada_se_descarta(self):
        cita = self.confirmada()
        rec = self.notif(cita, T.RECORDATORIO_24H, CH.EMAIL)
        self.transicionar(cita, E.EN_ATENCION)  # no anula recordatorios por sí sola

        services.enviar_notificacion(rec.pk)

        self.assertFalse(NotificacionCita.objects.filter(pk=rec.pk).exists())
        self.assertTrue(NotificacionCita.all_objects.get(pk=rec.pk).eliminacion_logica)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(self.operaciones(rec), ["INSERT", "DELETE_LOGICO"])


class ReintentosTests(_Utiles, TestCase):
    def test_backoff_exponencial_y_paso_a_fallido_tras_tres_reintentos(self):
        cita = self.confirmada()
        n = self.notif(cita, T.CONFIRMACION, CH.EMAIL)
        notificador = self.fallar_notificador()

        for intento, minutos in ((1, 2), (2, 10), (3, 30)):
            antes = timezone.now()
            with self.assertLogs("apps.citas.services", level="ERROR"):
                services.enviar_notificacion(n.pk)
            n.refresh_from_db()
            espera = timedelta(minutes=minutos)
            self.assertEqual(n.intentos, intento)
            self.assertEqual(n.estado_envio, C.EstadoEnvio.PENDIENTE)
            self.assertIsNone(n.fecha_envio)
            self.assertGreaterEqual(n.fecha_programada, antes + espera)
            self.assertLess(n.fecha_programada, antes + espera + timedelta(seconds=30))

        with self.assertLogs("apps.citas.services", level="ERROR"):
            services.enviar_notificacion(n.pk)
        n.refresh_from_db()
        self.assertEqual(n.intentos, C.MAX_INTENTOS_NOTIFICACION)
        self.assertEqual(n.estado_envio, C.EstadoEnvio.FALLIDO)

        services.enviar_notificacion(n.pk)  # FALLIDO ya no se reintenta
        self.assertEqual(notificador.enviar.call_count, 4)
        self.assertEqual(self.operaciones(n), ["INSERT", "UPDATE", "UPDATE", "UPDATE", "STATE_CHG"])

    def test_un_exito_tras_un_fallo_deja_intentos_en_2(self):
        cita = self.confirmada()
        n = self.notif(cita, T.CONFIRMACION, CH.EMAIL)
        with mock.patch(
            "apps.citas.integraciones.obtener_notificador", side_effect=[RuntimeError("x")]
        ):
            with self.assertLogs("apps.citas.services", level="ERROR"):
                services.enviar_notificacion(n.pk)
        services.enviar_notificacion(n.pk)  # el notificador real (locmem) funciona
        n.refresh_from_db()
        self.assertEqual(n.estado_envio, C.EstadoEnvio.ENVIADO)
        self.assertEqual(n.intentos, 2)
        self.assertEqual(len(mail.outbox), 1)


class DespachoTests(_Utiles, TestCase):
    def test_despacha_solo_pendientes_vencidas(self):
        cita = self.confirmada()
        ya_enviada = self.notif(cita, T.CONFIRMACION, CH.WHATSAPP)
        services.enviar_notificacion(ya_enviada.pk)  # ENVIADO → no se vuelve a despachar
        self.mock_enviar.delay.reset_mock()

        total = services.despachar_notificaciones_pendientes()

        # Quedan: confirmación EMAIL (vencida) y 2 recordatorios T-24h (a futuro)
        self.assertEqual(total, 1)
        pendiente = self.notif(cita, T.CONFIRMACION, CH.EMAIL)
        self.mock_enviar.delay.assert_called_once_with(str(pendiente.pk))

    def test_notificacion_en_backoff_no_se_despacha_hasta_su_hora(self):
        cita = self.confirmada()
        n = self.notif(cita, T.CONFIRMACION, CH.EMAIL)
        self.fallar_notificador()
        with self.assertLogs("apps.citas.services", level="ERROR"):
            services.enviar_notificacion(n.pk)  # fecha_programada = ahora + 2 min
        self.mock_enviar.delay.reset_mock()

        services.despachar_notificaciones_pendientes()

        despachadas = [c.args[0] for c in self.mock_enviar.delay.call_args_list]
        self.assertNotIn(str(n.pk), despachadas)
        self.assertIn(str(self.notif(cita, T.CONFIRMACION, CH.WHATSAPP).pk), despachadas)

    def test_broker_caido_no_rompe_la_confirmacion_y_deja_pendientes(self):
        cita = self.reservar()
        self.mock_enviar.delay.side_effect = ConnectionError("broker caído")

        with self.assertLogs("apps.citas.services", level="WARNING"):
            with self.captureOnCommitCallbacks(execute=True):
                self.transicionar(cita, E.CONFIRMADA)

        cita.refresh_from_db()
        self.assertEqual(cita.estado_cita, E.CONFIRMADA)
        self.assertEqual(
            NotificacionCita.objects.filter(cita=cita, estado_envio=C.EstadoEnvio.PENDIENTE).count(), 4
        )  # Beat las recogerá
