from datetime import timedelta
from unittest import mock
from uuid import uuid4

from django.test import TestCase
from django.utils import timezone
from rest_framework.exceptions import NotFound

from apps.citas import constants as C
from apps.citas import services
from apps.citas.exceptions import ConflictoConcurrenciaError, ReglaNegocioError
from apps.citas.locks import SlotLock
from apps.citas.models import Cita, EnlaceVideoconferencia, HistorialCita, Horario
from apps.citas.signals import alerta_roja_detectada
from apps.core.models import AuditoriaLog
from apps.filiacion.models import Consentimiento, Paciente, Pretriaje

from .base import CitasTestMixin, CitasTransactionTestCase
from .factories import (
    crear_cita_directa,
    crear_paciente_habilitado,
    horario_unico,
)


class PrecondicionesTests(CitasTestMixin, TestCase):
    """ILA-0017 / ILA-0020: validaciones previas obligatorias."""

    def fallos(self, paciente=None, **kw):
        args = dict(
            paciente=paciente or self.paciente,
            especialidad=self.especialidad,
            modalidad=C.Modalidad.PRESENCIAL,
        )
        args.update(kw)
        return [v.codigo for v in services.evaluar_precondiciones(**args).fallos]

    def test_paciente_habilitado_no_tiene_fallos(self):
        self.assertEqual(self.fallos(), [])

    def test_paciente_inactivo(self):
        p, _ = crear_paciente_habilitado(estado=Paciente.EstadoOperativo.INACTIVO)
        self.assertEqual(self.fallos(p), ["PACIENTE_NO_HABILITADO"])

    def test_paciente_reingreso_es_valido(self):
        p, _ = crear_paciente_habilitado(estado=Paciente.EstadoOperativo.REINGRESO)
        self.assertEqual(self.fallos(p), [])

    def test_sin_apoderado_vinculado(self):
        p, _ = crear_paciente_habilitado(apoderado_vinculado=False)
        self.assertEqual(self.fallos(p), ["SIN_APODERADO"])

    def test_apoderado_inactivo(self):
        self.apoderado.estado = self.apoderado.Estado.INACTIVO
        self.apoderado.save(update_fields=["estado"])
        self.paciente.refresh_from_db()
        self.assertIn("SIN_APODERADO", self.fallos(self.paciente))

    def test_sin_consentimiento(self):
        p, _ = crear_paciente_habilitado(consentimiento_general=False)
        self.assertEqual(self.fallos(p), ["SIN_CONSENTIMIENTO"])

    def test_consentimiento_no_firmado(self):
        Consentimiento.objects.filter(paciente=self.paciente).update(firmado=False)
        self.assertEqual(self.fallos(), ["SIN_CONSENTIMIENTO"])

    def test_consentimiento_no_vigente(self):
        Consentimiento.objects.filter(paciente=self.paciente).update(vigente=False)
        self.assertEqual(self.fallos(), ["SIN_CONSENTIMIENTO"])

    def test_virtual_exige_consentimiento_teleconsulta(self):
        self.assertEqual(self.fallos(modalidad=C.Modalidad.VIRTUAL), ["SIN_CONSENTIMIENTO"])
        p, _ = crear_paciente_habilitado(consentimiento_teleconsulta=True)
        self.assertEqual(self.fallos(p, modalidad=C.Modalidad.VIRTUAL), [])

    def test_sin_pretriaje(self):
        p, _ = crear_paciente_habilitado(pretriaje=False)
        self.assertEqual(self.fallos(p), ["SIN_PRETRIAJE"])

    def test_pretriaje_vencido(self):
        Pretriaje.objects.filter(paciente=self.paciente).update(
            fecha_registro=timezone.now() - timedelta(days=31)
        )
        self.assertEqual(self.fallos(), ["SIN_PRETRIAJE"])

    def test_alerta_roja_bloquea_virtual_y_domicilio(self):
        p, _ = crear_paciente_habilitado(alerta_roja=True, consentimiento_teleconsulta=True)
        self.assertEqual(self.fallos(p, modalidad=C.Modalidad.VIRTUAL), ["ALERTA_ROJA_MODALIDAD"])
        self.assertEqual(
            self.fallos(p, modalidad=C.Modalidad.DOMICILIO, direccion_domicilio="Calle 1, Yanahuara"),
            ["ALERTA_ROJA_MODALIDAD"],
        )
        self.assertEqual(self.fallos(p, modalidad=C.Modalidad.PRESENCIAL), [])

    def test_alerta_roja_detectada_por_clasificacion_rojo(self):
        p, _ = crear_paciente_habilitado(alerta_roja=False, clasificacion=Pretriaje.Clasificacion.ROJO)
        r = services.evaluar_precondiciones(
            paciente=p, especialidad=self.especialidad, modalidad=C.Modalidad.VIRTUAL
        )
        self.assertTrue(r.alerta_roja)
        self.assertIn("ALERTA_ROJA_MODALIDAD", [v.codigo for v in r.fallos])

    def test_domicilio_sin_direccion(self):
        self.assertEqual(
            self.fallos(modalidad=C.Modalidad.DOMICILIO, direccion_domicilio="  "),
            ["DOMICILIO_SIN_DIRECCION"],
        )

    def test_domicilio_fuera_de_cobertura(self):
        self.assertEqual(
            self.fallos(modalidad=C.Modalidad.DOMICILIO, direccion_domicilio="Av. Principal 1, Mollendo"),
            ["DOMICILIO_SIN_COBERTURA"],
        )

    def test_domicilio_con_cobertura_ignora_tildes_y_mayusculas(self):
        self.assertEqual(
            self.fallos(
                modalidad=C.Modalidad.DOMICILIO,
                direccion_domicilio="Calle Los Pinos 12, JOSE LUIS BUSTAMANTE Y RIVERO",
            ),
            [],
        )

    def test_domicilio_sin_distritos_configurados_falla_cerrado(self):
        with self.settings(CITAS_DISTRITOS_COBERTURA=[]):
            self.assertEqual(
                self.fallos(modalidad=C.Modalidad.DOMICILIO, direccion_domicilio="Calle 1, Yanahuara"),
                ["DOMICILIO_SIN_COBERTURA"],
            )

    def test_sin_respaldo_financiero(self):
        self.paquetes.disponible = False
        self.assertEqual(self.fallos(), ["SIN_RESPALDO_FINANCIERO"])

    def test_paquete_con_otro_id_no_sirve(self):
        self.assertEqual(self.fallos(id_paquete=uuid4()), ["SIN_RESPALDO_FINANCIERO"])

    def test_pago_validado_reemplaza_al_paquete(self):
        self.paquetes.disponible = False
        self.pagos.pago_disponible.return_value = object()
        self.assertEqual(self.fallos(id_pago=uuid4()), [])

    def test_pago_no_validado(self):
        self.pagos.pago_disponible.return_value = None
        self.assertEqual(self.fallos(id_pago=uuid4()), ["PAGO_NO_VALIDADO"])

    def test_exigir_lista_todos_los_fallos(self):
        p, _ = crear_paciente_habilitado(apoderado_vinculado=False, pretriaje=False)
        r = services.evaluar_precondiciones(
            paciente=p, especialidad=self.especialidad, modalidad=C.Modalidad.PRESENCIAL
        )
        with self.assertRaises(ReglaNegocioError) as cm:
            r.exigir()
        self.assertCodigo(cm.exception, "SIN_APODERADO", 422)
        self.assertEqual(len(cm.exception.detail["fallos"]), 2)


class ReservaTests(CitasTestMixin, TestCase):
    def test_reserva_presencial_exitosa(self):
        cita = self.reservar()
        self.horario.refresh_from_db()

        self.assertEqual(cita.estado_cita, C.EstadoCita.PENDIENTE)
        self.assertTrue(cita.codigo_cita.startswith("CIT-"))
        self.assertEqual(self.horario.estado_slot, C.EstadoSlot.OCUPADO)
        self.assertEqual(cita.id_paquete_usado, self.paquetes.paquete.pk)
        self.assertFalse(cita.alerta_roja_activa)

        historial = list(HistorialCita.objects.filter(cita=cita))
        self.assertEqual(len(historial), 1)
        self.assertEqual((historial[0].estado_anterior, historial[0].estado_nuevo), ("", "PENDIENTE"))
        self.assertEqual(historial[0].usuario_modifico_id, self.admin.pk)

        self.assertGreaterEqual(AuditoriaLog.objects.filter(id_registro_afectado=cita.pk).count(), 1)

    def test_reserva_ignora_direccion_si_no_es_domicilio(self):
        cita = self.reservar(direccion_domicilio="Calle 1, Yanahuara")
        self.assertIsNone(cita.direccion_domicilio)

    def test_reserva_domicilio_guarda_direccion(self):
        cita = self.reservar(
            modalidad=C.Modalidad.DOMICILIO, direccion_domicilio="Calle Mercaderes 123, Cercado"
        )
        self.assertEqual(cita.direccion_domicilio, "Calle Mercaderes 123, Cercado")

    def test_reserva_en_alerta_roja_presencial_marca_bandera_y_emite_f17(self):
        p, _ = crear_paciente_habilitado(alerta_roja=True)
        recibidos = []

        def receptor(sender, **kw):
            recibidos.append(kw)

        alerta_roja_detectada.connect(receptor, weak=False)
        self.addCleanup(alerta_roja_detectada.disconnect, receptor)

        with self.captureOnCommitCallbacks(execute=True):
            cita = self.reservar(paciente=p)

        self.assertTrue(cita.alerta_roja_activa)
        self.assertEqual(len(recibidos), 1)
        self.assertEqual(recibidos[0]["id_cita"], cita.pk)
        self.assertEqual(recibidos[0]["id_especialista"], self.especialista.pk)

    def test_alerta_roja_rechaza_virtual_sin_crear_cita(self):
        p, _ = crear_paciente_habilitado(alerta_roja=True, consentimiento_teleconsulta=True)
        with self.assertRaises(ReglaNegocioError) as cm:
            self.reservar(paciente=p, modalidad=C.Modalidad.VIRTUAL)
        self.assertCodigo(cm.exception, "ALERTA_ROJA_MODALIDAD", 422)
        self.assertEqual(Cita.objects.count(), 0)
        self.horario.refresh_from_db()
        self.assertEqual(self.horario.estado_slot, C.EstadoSlot.LIBRE)

    def test_reserva_virtual_crea_enlace(self):
        p, _ = crear_paciente_habilitado(consentimiento_teleconsulta=True)
        cita = self.reservar(paciente=p, modalidad=C.Modalidad.VIRTUAL)
        enlace = EnlaceVideoconferencia.objects.get(cita=cita)
        self.assertTrue(enlace.url_enlace_meet.startswith("https://meet.google.com/"))
        self.assertEqual(len(enlace.pin_acceso), 6)
        self.assertEqual(len(enlace.token_sesion_hash), 64)
        self.mock_meet.delay.assert_not_called()

    def test_reserva_presencial_no_crea_enlace(self):
        cita = self.reservar()
        self.assertFalse(EnlaceVideoconferencia.objects.filter(cita=cita).exists())

    def test_reserva_con_pago_validado_vincula_pago_y_no_usa_paquete(self):
        self.pagos.pago_disponible.return_value = object()
        id_pago = uuid4()
        cita = self.reservar(id_pago=id_pago)
        self.assertIsNone(cita.id_paquete_usado)
        self.pagos.vincular.assert_called_once_with(id_pago, cita)

    def test_reserva_con_pago_no_validado(self):
        self.pagos.pago_disponible.return_value = None
        with self.assertRaises(ReglaNegocioError) as cm:
            self.reservar(id_pago=uuid4())
        self.assertCodigo(cm.exception, "PAGO_NO_VALIDADO")

    def test_paquete_de_una_sesion_no_admite_sobreventa(self):
        self.paquetes.paquete.sesiones_restantes = 1
        self.reservar()
        with self.assertRaises(ReglaNegocioError) as cm:
            self.reservar(horario=horario_unico(self.especialista))
        self.assertCodigo(cm.exception, "SIN_RESPALDO_FINANCIERO")

    def test_horario_pasado(self):
        pasado = horario_unico(self.especialista, futuro=False)
        with self.assertRaises(ReglaNegocioError) as cm:
            self.reservar(horario=pasado)
        self.assertCodigo(cm.exception, "HORARIO_PASADO")

    def test_especialista_inactivo(self):
        self.especialista.activo = False
        self.especialista.save(update_fields=["activo"])
        with self.assertRaises(ReglaNegocioError) as cm:
            self.reservar()
        self.assertCodigo(cm.exception, "ESPECIALISTA_INACTIVO")

    def test_slot_bloqueado_devuelve_409_y_libera_lock(self):
        Horario.objects.filter(pk=self.horario.pk).update(estado_slot=C.EstadoSlot.BLOQUEADO)
        with self.assertRaises(ConflictoConcurrenciaError) as cm:
            self.reservar()
        self.assertCodigo(cm.exception, "HORARIO_NO_DISPONIBLE", 409)
        self.assertIsNone(SlotLock.propietario(self.horario.pk))

    def test_slot_ocupado_devuelve_409(self):
        crear_cita_directa(
            paciente=self.paciente, especialista=self.especialista, horario=self.horario
        )
        p2, _ = crear_paciente_habilitado()
        with self.assertRaises(ConflictoConcurrenciaError) as cm:
            self.reservar(paciente=p2)
        self.assertEqual(cm.exception.status_code, 409)
        self.assertEqual(Cita.objects.count(), 1)

    def test_horario_inexistente(self):
        with self.assertRaises(NotFound):
            services.reservar_cita(
                usuario=self.admin,
                id_horario=uuid4(),
                id_paciente=self.paciente.pk,
                modalidad=C.Modalidad.PRESENCIAL,
                motivo_consulta="Control",
            )

    def test_slot_reservado_temp_por_el_mismo_usuario_se_puede_reservar(self):
        services.bloquear_slot_temporal(id_horario=self.horario.pk, usuario=self.admin)
        cita = self.reservar()
        self.horario.refresh_from_db()
        self.assertEqual(self.horario.estado_slot, C.EstadoSlot.OCUPADO)
        self.assertEqual(cita.estado_cita, C.EstadoCita.PENDIENTE)

    def test_fallo_interno_hace_rollback_completo_y_libera_lock(self):
        with mock.patch.object(services, "_registrar_historial", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                self.reservar()
        self.assertEqual(Cita.objects.count(), 0)
        self.assertEqual(HistorialCita.objects.count(), 0)
        self.horario.refresh_from_db()
        self.assertEqual(self.horario.estado_slot, C.EstadoSlot.LIBRE)
        self.assertIsNone(SlotLock.propietario(self.horario.pk))


class MeetTests(CitasTransactionTestCase):
    """F12/F13: si Google falla, la cita y el slot se conservan y se encola el reintento."""

    def test_fallo_de_google_meet_conserva_slot_y_encola_reintento(self):
        p, _ = crear_paciente_habilitado(consentimiento_teleconsulta=True)
        with mock.patch(
            "apps.citas.integraciones.obtener_proveedor", side_effect=RuntimeError("Google caído")
        ):
            cita = self.reservar(paciente=p, modalidad=C.Modalidad.VIRTUAL)

        self.horario.refresh_from_db()
        self.assertEqual(self.horario.estado_slot, C.EstadoSlot.OCUPADO)
        self.assertEqual(cita.estado_cita, C.EstadoCita.PENDIENTE)
        self.assertFalse(EnlaceVideoconferencia.objects.filter(cita=cita).exists())
        self.mock_meet.delay.assert_called_once_with(str(cita.pk))

    def test_reintento_posterior_crea_el_enlace_y_es_idempotente(self):
        p, _ = crear_paciente_habilitado(consentimiento_teleconsulta=True)
        with mock.patch(
            "apps.citas.integraciones.obtener_proveedor", side_effect=RuntimeError("Google caído")
        ):
            cita = self.reservar(paciente=p, modalidad=C.Modalidad.VIRTUAL)

        primero = services.aprovisionar_enlace(cita.pk)
        segundo = services.aprovisionar_enlace(cita.pk)
        self.assertTrue(primero.url_enlace_meet.startswith("https://meet.google.com/"))
        self.assertEqual(primero.pk, segundo.pk)
        self.assertEqual(primero.url_enlace_meet, segundo.url_enlace_meet)
        self.assertEqual(EnlaceVideoconferencia.objects.filter(cita=cita).count(), 1)

    def test_no_se_aprovisiona_enlace_para_cita_cancelada(self):
        p, _ = crear_paciente_habilitado(consentimiento_teleconsulta=True)
        cita = self.reservar(paciente=p, modalidad=C.Modalidad.VIRTUAL)
        EnlaceVideoconferencia.all_objects.filter(cita=cita).delete()  # QuerySet.delete físico solo en test
        self.transicionar(cita, C.EstadoCita.CANCELADA, motivo="Ya no requiere")
        self.assertIsNone(services.aprovisionar_enlace(cita.pk))
