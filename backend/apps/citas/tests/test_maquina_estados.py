from datetime import timedelta
from itertools import product

from django.test import TestCase

from apps.citas import constants as C
from apps.citas import services
from apps.citas.exceptions import (
    ConflictoConcurrenciaError,
    ReglaNegocioError,
    TransicionInvalidaError,
)
from apps.citas.models import (
    HistorialCita,
    HistorialInmutableError,
    NotificacionCita,
)
from apps.citas.signals import cita_atendida, cita_en_atencion
from apps.core.models import AuditoriaLog

from .base import CitasTestMixin
from .factories import (
    crear_cita_directa,
    crear_paciente_habilitado,
    horario_unico,
)

E = C.EstadoCita


class GrafoDeEstadosTests(CitasTestMixin, TestCase):
    def test_los_8_estados_estan_definidos(self):
        self.assertEqual(
            set(E.values),
            {"SOLICITADA", "PENDIENTE", "CONFIRMADA", "EN_ATENCION",
             "ATENDIDA", "CANCELADA", "REPROGRAMADA", "NO_ASISTIO"},
        )

    def test_grafo_declarado_segun_especificacion(self):
        self.assertEqual(C.TRANSICIONES[E.SOLICITADA], {E.PENDIENTE, E.CONFIRMADA, E.CANCELADA})
        self.assertEqual(C.TRANSICIONES[E.PENDIENTE], {E.CONFIRMADA, E.CANCELADA, E.REPROGRAMADA})
        self.assertEqual(
            C.TRANSICIONES[E.CONFIRMADA], {E.EN_ATENCION, E.CANCELADA, E.REPROGRAMADA, E.NO_ASISTIO}
        )
        self.assertEqual(C.TRANSICIONES[E.EN_ATENCION], {E.ATENDIDA})
        for terminal in (E.ATENDIDA, E.CANCELADA, E.REPROGRAMADA, E.NO_ASISTIO):
            self.assertNotIn(terminal, C.TRANSICIONES)

    def test_matriz_completa_origen_destino(self):
        """64 pares: solo los del grafo prosperan; REPROGRAMADA siempre exige /reprogramar/."""
        for origen, destino in product(E.values, E.values):
            with self.subTest(origen=origen, destino=destino):
                cita = crear_cita_directa(
                    paciente=self.paciente,
                    especialista=self.especialista,
                    horario=horario_unico(self.especialista, futuro=False),
                    estado=origen,
                )
                kwargs = dict(id_cita=cita.pk, nuevo_estado=destino, usuario=self.admin,
                              motivo="Motivo de prueba")
                if destino == E.REPROGRAMADA:
                    with self.assertRaises(ReglaNegocioError) as cm:
                        services.transicionar_estado(**kwargs)
                    self.assertCodigo(cm.exception, "USAR_REPROGRAMAR")
                elif destino in C.TRANSICIONES.get(origen, frozenset()):
                    res = services.transicionar_estado(**kwargs)
                    self.assertEqual(res.estado_cita, destino)
                else:
                    with self.assertRaises(TransicionInvalidaError) as cm:
                        services.transicionar_estado(**kwargs)
                    self.assertCodigo(cm.exception, "TRANSICION_INVALIDA", 409)
                    cita.refresh_from_db()
                    self.assertEqual(cita.estado_cita, origen)  # sin cambios


class EfectosColateralesTests(CitasTestMixin, TestCase):
    def test_cada_transicion_registra_historial_y_auditoria(self):
        cita = self.reservar()
        secuencia = [E.CONFIRMADA, E.EN_ATENCION, E.ATENDIDA]
        for nuevo in secuencia:
            antes = AuditoriaLog.objects.filter(id_registro_afectado=cita.pk).count()
            self.transicionar(cita, nuevo, motivo=f"a {nuevo}")
            despues = AuditoriaLog.objects.filter(id_registro_afectado=cita.pk).count()
            self.assertGreater(despues, antes, f"sin auditoría al pasar a {nuevo}")

        pares = list(
            HistorialCita.objects.filter(cita=cita).values_list("estado_anterior", "estado_nuevo")
        )
        self.assertEqual(
            pares,
            [("", "PENDIENTE"), ("PENDIENTE", "CONFIRMADA"),
             ("CONFIRMADA", "EN_ATENCION"), ("EN_ATENCION", "ATENDIDA")],
        )
        ultimo = HistorialCita.objects.filter(cita=cita).last()
        self.assertEqual(ultimo.usuario_modifico_id, self.admin.pk)
        self.assertEqual(ultimo.motivo_cambio, "a ATENDIDA")

    def test_historial_es_append_only(self):
        cita = self.reservar()
        fila = HistorialCita.objects.filter(cita=cita).first()
        fila.motivo_cambio = "alterado"
        with self.assertRaises(HistorialInmutableError):
            fila.save()
        with self.assertRaises(HistorialInmutableError):
            fila.delete()

    def test_confirmar_crea_confirmacion_y_recordatorio_t24h(self):
        cita = self.reservar()
        with self.captureOnCommitCallbacks(execute=True):
            self.transicionar(cita, E.CONFIRMADA)

        notifs = NotificacionCita.objects.filter(cita=cita)
        por_tipo = {(n.tipo_evento, n.canal) for n in notifs}
        self.assertEqual(
            por_tipo,
            {
                (C.TipoEvento.CONFIRMACION, C.Canal.WHATSAPP),
                (C.TipoEvento.CONFIRMACION, C.Canal.EMAIL),
                (C.TipoEvento.RECORDATORIO_24H, C.Canal.WHATSAPP),
                (C.TipoEvento.RECORDATORIO_24H, C.Canal.EMAIL),
            },
        )
        esperado = self.horario.inicio_utc - timedelta(hours=24)
        for n in notifs.filter(tipo_evento=C.TipoEvento.RECORDATORIO_24H):
            self.assertEqual(n.fecha_programada, esperado)
        # Solo la confirmación sale ya a Celery; el recordatorio lo recoge Beat a T-24h
        self.assertEqual(self.mock_enviar.delay.call_count, 2)

    def test_cancelar_libera_slot_anula_recordatorios_y_notifica(self):
        cita = self.reservar()
        self.transicionar(cita, E.CONFIRMADA)
        self.transicionar(cita, E.CANCELADA, motivo="La familia viaja")

        self.horario.refresh_from_db()
        self.assertEqual(self.horario.estado_slot, C.EstadoSlot.LIBRE)
        self.assertEqual(
            NotificacionCita.objects.filter(cita=cita, tipo_evento=C.TipoEvento.RECORDATORIO_24H).count(), 0
        )
        self.assertEqual(
            NotificacionCita.all_objects.filter(
                cita=cita, tipo_evento=C.TipoEvento.RECORDATORIO_24H, eliminacion_logica=True
            ).count(),
            2,
        )
        self.assertTrue(
            NotificacionCita.objects.filter(cita=cita, tipo_evento=C.TipoEvento.CANCELACION).exists()
        )

    def test_cancelar_exige_motivo(self):
        cita = self.reservar()
        for motivo in ("", "   "):
            with self.assertRaises(ReglaNegocioError) as cm:
                self.transicionar(cita, E.CANCELADA, motivo=motivo)
            self.assertCodigo(cm.exception, "MOTIVO_OBLIGATORIO")
        cita.refresh_from_db()
        self.assertEqual(cita.estado_cita, E.PENDIENTE)

    def test_slot_liberado_puede_reservarse_de_nuevo(self):
        """Valida el UNIQUE parcial de TB_CITAS.id_horario (desviación documentada)."""
        primera = self.reservar()
        self.transicionar(primera, E.CANCELADA, motivo="Cancelada por la familia")
        p2, _ = crear_paciente_habilitado()
        segunda = self.reservar(paciente=p2)
        self.assertNotEqual(primera.pk, segunda.pk)
        self.horario.refresh_from_db()
        self.assertEqual(self.horario.estado_slot, C.EstadoSlot.OCUPADO)

    def test_en_atencion_emite_f15(self):
        recibidos = []

        def receptor(sender, **kw):
            recibidos.append(kw)

        cita_en_atencion.connect(receptor, weak=False)
        self.addCleanup(cita_en_atencion.disconnect, receptor)
        cita = self.reservar()
        self.transicionar(cita, E.CONFIRMADA)
        with self.captureOnCommitCallbacks(execute=True):
            self.transicionar(cita, E.EN_ATENCION)
        self.assertEqual(len(recibidos), 1)
        self.assertEqual(recibidos[0]["id_cita"], cita.pk)
        self.assertEqual(recibidos[0]["id_paciente"], self.paciente.pk)


class AtendidaYAsistenciaTests(CitasTestMixin, TestCase):
    def _llevar_a_en_atencion(self, cita):
        self.transicionar(cita, E.CONFIRMADA)
        self.transicionar(cita, E.EN_ATENCION)

    def test_atendida_descuenta_una_sesion_y_queda_elegible(self):
        self.paquetes.paquete.sesiones_restantes = 3
        cita = self.reservar()
        self._llevar_a_en_atencion(cita)
        self.assertEqual(self.paquetes.paquete.sesiones_restantes, 3)  # aún no se descuenta

        recibidos = []

        def receptor(sender, **kw):
            recibidos.append(kw)

        cita_atendida.connect(receptor, weak=False)
        self.addCleanup(cita_atendida.disconnect, receptor)
        with self.captureOnCommitCallbacks(execute=True):
            self.transicionar(cita, E.ATENDIDA)

        cita.refresh_from_db()
        self.assertEqual(self.paquetes.paquete.sesiones_restantes, 2)
        self.assertEqual(self.paquetes.descuentos, [cita.id_paquete_usado])
        self.assertTrue(cita.elegible_liquidacion)
        self.assertEqual(len(recibidos), 1)  # F18 → B9

    def test_atendida_sin_paquete_no_descuenta_pero_es_elegible(self):
        cita = crear_cita_directa(
            paciente=self.paciente,
            especialista=self.especialista,
            horario=self.horario,
            estado=E.EN_ATENCION,
            id_paquete=None,
        )
        self.transicionar(cita, E.ATENDIDA)
        cita.refresh_from_db()
        self.assertEqual(self.paquetes.descuentos, [])
        self.assertTrue(cita.elegible_liquidacion)

    def test_si_falla_el_descuento_la_cita_sigue_en_atencion(self):
        cita = self.reservar()
        self._llevar_a_en_atencion(cita)
        self.paquetes.paquete.sesiones_restantes = 0
        with self.assertRaises(ConflictoConcurrenciaError) as cm:
            self.transicionar(cita, E.ATENDIDA)
        self.assertCodigo(cm.exception, "PAQUETE_AGOTADO", 409)
        cita.refresh_from_db()
        self.assertEqual(cita.estado_cita, E.EN_ATENCION)
        self.assertFalse(cita.elegible_liquidacion)

    def test_no_asistio_antes_de_la_hora_se_rechaza(self):
        cita = self.reservar()
        self.transicionar(cita, E.CONFIRMADA)
        with self.assertRaises(ReglaNegocioError) as cm:
            self.transicionar(cita, E.NO_ASISTIO)
        self.assertCodigo(cm.exception, "NO_ASISTIO_PREMATURO")

    def test_no_asistio_pasada_la_hora_no_libera_slot_ni_descuenta(self):
        h = horario_unico(self.especialista, futuro=False)
        cita = crear_cita_directa(
            paciente=self.paciente, especialista=self.especialista, horario=h, estado=E.CONFIRMADA
        )
        self.transicionar(cita, E.NO_ASISTIO, motivo="No se presentó")
        cita.refresh_from_db()
        h.refresh_from_db()
        self.assertEqual(cita.estado_cita, E.NO_ASISTIO)
        self.assertEqual(h.estado_slot, C.EstadoSlot.OCUPADO)
        self.assertFalse(cita.elegible_liquidacion)
        self.assertEqual(self.paquetes.descuentos, [])

    def test_estados_terminales_no_admiten_cambios(self):
        cita = self.reservar()
        self.transicionar(cita, E.CANCELADA, motivo="Cancelada")
        for destino in E.values:
            with self.subTest(destino=destino):
                with self.assertRaises((TransicionInvalidaError, ReglaNegocioError)):
                    self.transicionar(cita, destino, motivo="Intento posterior")
