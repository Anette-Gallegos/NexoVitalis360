from datetime import datetime, timedelta
from datetime import timezone as dt_timezone
from unittest import mock

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.exceptions import PermissionDenied

from apps.citas import constants as C
from apps.citas import services
from apps.citas.exceptions import (
    ConflictoConcurrenciaError,
    ReglaNegocioError,
    TransicionInvalidaError,
)
from apps.citas.locks import SlotLock
from apps.citas.models import Cita, HistorialCita, Horario, NotificacionCita

from .base import CitasTestMixin
from .factories import (
    crear_cita_directa,
    crear_especialidad,
    crear_especialista,
    crear_horario,
    crear_usuario,
    futuro_local,
    horario_unico,
)

E = C.EstadoCita
MOTIVO_LARGO = "Caso fortuito: el menor presenta fiebre alta"  # >= 15 caracteres


class ReprogramacionTests(CitasTestMixin, TestCase):
    # ───────── utilidades ─────────
    def _congelar(self, local_naive: datetime):
        """Congela timezone.now() en la hora local de Lima indicada."""
        instante = local_naive.replace(tzinfo=C.TZ_LIMA).astimezone(dt_timezone.utc)
        p = mock.patch("django.utils.timezone.now", return_value=instante)
        p.start()
        self.addCleanup(p.stop)

    def _preparar(self, *, hora_cita: int = 15, dias: int = 2, confirmar: bool = True):
        """Cita a `dias` días a las `hora_cita`:00 (reservada con el reloj real) + franja destino."""
        inicio = futuro_local(dias=dias, hora=hora_cita)
        h_origen = crear_horario(self.especialista, inicio)
        cita = self.reservar(horario=h_origen)
        if confirmar:
            self.transicionar(cita, E.CONFIRMADA)
        h_nuevo = crear_horario(self.especialista, futuro_local(dias=dias + 2, hora=16))
        return cita, h_origen, h_nuevo, inicio

    def _reprogramar(self, cita, h_nuevo, usuario=None, motivo="Solicitud de la familia"):
        return services.reprogramar_cita(
            id_cita=cita.pk,
            id_nuevo_horario=h_nuevo.pk,
            usuario=usuario or self.admin,
            motivo_cambio=motivo,
        )

    # ───────── regla general ≥ 24 h ─────────
    def test_con_mas_de_24h_reprograma_y_libera_el_slot_anterior(self):
        cita, h_origen, h_nuevo, _ = self._preparar(dias=3)
        nueva = self._reprogramar(cita, h_nuevo)

        cita.refresh_from_db()
        h_origen.refresh_from_db()
        h_nuevo.refresh_from_db()
        self.assertEqual(cita.estado_cita, E.REPROGRAMADA)
        self.assertEqual(h_origen.estado_slot, C.EstadoSlot.LIBRE)
        self.assertEqual(h_nuevo.estado_slot, C.EstadoSlot.OCUPADO)

        self.assertEqual(nueva.cita_origen_id, cita.pk)
        self.assertEqual(nueva.horario_id, h_nuevo.pk)
        self.assertEqual(nueva.estado_cita, E.CONFIRMADA)  # conserva el estado
        self.assertEqual(nueva.id_paquete_usado, cita.id_paquete_usado)
        self.assertEqual(nueva.modalidad, cita.modalidad)

    def test_historial_de_ambas_citas(self):
        cita, _, h_nuevo, _ = self._preparar(dias=3)
        nueva = self._reprogramar(cita, h_nuevo, motivo="Cambio de turno solicitado")

        ultimo = HistorialCita.objects.filter(cita=cita).last()
        self.assertEqual((ultimo.estado_anterior, ultimo.estado_nuevo), (E.CONFIRMADA, E.REPROGRAMADA))
        self.assertEqual(ultimo.motivo_cambio, "Cambio de turno solicitado")

        primero = HistorialCita.objects.filter(cita=nueva).first()
        self.assertEqual(primero.estado_anterior, "")
        self.assertIn(f"Reprogramación de {cita.codigo_cita}", primero.motivo_cambio)

    def test_notificaciones_y_recordatorios_tras_reprogramar(self):
        cita, _, h_nuevo, _ = self._preparar(dias=3)
        nueva = self._reprogramar(cita, h_nuevo)

        self.assertEqual(
            NotificacionCita.objects.filter(cita=cita, tipo_evento=C.TipoEvento.RECORDATORIO_24H).count(), 0
        )
        self.assertTrue(
            NotificacionCita.objects.filter(cita=cita, tipo_evento=C.TipoEvento.REPROGRAMACION).exists()
        )
        recordatorios = NotificacionCita.objects.filter(
            cita=nueva, tipo_evento=C.TipoEvento.RECORDATORIO_24H
        )
        self.assertEqual(recordatorios.count(), 2)
        for n in recordatorios:
            self.assertEqual(n.fecha_programada, h_nuevo.inicio_utc - timedelta(hours=24))

    def test_a_otro_especialista_de_la_misma_especialidad(self):
        cita, _, _, _ = self._preparar(dias=3)
        otro = crear_especialista(self.especialidad)
        h_otro = horario_unico(otro)
        nueva = self._reprogramar(cita, h_otro)
        self.assertEqual(nueva.especialista_id, otro.pk)

    def test_pendiente_tambien_puede_reprogramarse(self):
        cita, _, h_nuevo, _ = self._preparar(dias=3, confirmar=False)
        nueva = self._reprogramar(cita, h_nuevo)
        self.assertEqual(nueva.estado_cita, E.PENDIENTE)

    # ───────── <24 h: excepción de caso fortuito ─────────
    def test_menos_de_24h_despues_de_las_08_se_rechaza(self):
        cita, _, h_nuevo, inicio = self._preparar(hora_cita=15)
        self._congelar(inicio.replace(hour=9, minute=0))  # 6 h antes, ya pasadas las 08:00
        with self.assertRaises(ReglaNegocioError) as cm:
            self._reprogramar(cita, h_nuevo, motivo=MOTIVO_LARGO)
        self.assertCodigo(cm.exception, "REPROGRAMACION_FUERA_DE_VENTANA")
        cita.refresh_from_db()
        self.assertEqual(cita.estado_cita, E.CONFIRMADA)

    def test_justo_a_las_08_00_ya_no_aplica_la_excepcion(self):
        cita, _, h_nuevo, inicio = self._preparar(hora_cita=15)
        self._congelar(inicio.replace(hour=8, minute=0))
        with self.assertRaises(ReglaNegocioError) as cm:
            self._reprogramar(cita, h_nuevo, motivo=MOTIVO_LARGO)
        self.assertCodigo(cm.exception, "REPROGRAMACION_FUERA_DE_VENTANA")

    def test_menos_de_24h_antes_de_las_08_con_motivo_y_rol_autorizado(self):
        cita, h_origen, h_nuevo, inicio = self._preparar(hora_cita=15)
        self._congelar(inicio.replace(hour=6, minute=30))
        nueva = self._reprogramar(cita, h_nuevo, motivo=MOTIVO_LARGO)
        cita.refresh_from_db()
        h_origen.refresh_from_db()
        self.assertEqual(cita.estado_cita, E.REPROGRAMADA)
        self.assertEqual(h_origen.estado_slot, C.EstadoSlot.LIBRE)
        self.assertEqual(nueva.cita_origen_id, cita.pk)

    def test_excepcion_exige_motivo_de_15_caracteres(self):
        cita, _, h_nuevo, inicio = self._preparar(hora_cita=15)
        self._congelar(inicio.replace(hour=6, minute=30))
        with self.assertRaises(ReglaNegocioError) as cm:
            self._reprogramar(cita, h_nuevo, motivo="Fiebre alta")  # 11 caracteres
        self.assertCodigo(cm.exception, "MOTIVO_EXCEPCION_CORTO")

    def test_excepcion_requiere_rol_autorizado(self):
        cita, _, h_nuevo, inicio = self._preparar(hora_cita=15)
        apoderado = crear_usuario(C.ROL_APODERADO, persona=self.apoderado.persona)
        especialista = crear_usuario(C.ROL_ESPECIALISTA, persona=self.especialista.persona)
        self._congelar(inicio.replace(hour=6, minute=30))
        for usuario in (apoderado, especialista):
            with self.subTest(rol=usuario.rol.nombre_rol):
                with self.assertRaises(PermissionDenied):
                    self._reprogramar(cita, h_nuevo, usuario=usuario, motivo=MOTIVO_LARGO)
        cita.refresh_from_db()
        self.assertEqual(cita.estado_cita, E.CONFIRMADA)

    def test_excepcion_solo_aplica_el_mismo_dia_de_la_cita(self):
        """Víspera a las 20:00 y cita a las 07:00: faltan 11 h pero NO es el mismo día."""
        cita, _, h_nuevo, inicio = self._preparar(hora_cita=7)
        self._congelar((inicio - timedelta(days=1)).replace(hour=20, minute=0))
        with self.assertRaises(ReglaNegocioError) as cm:
            self._reprogramar(cita, h_nuevo, motivo=MOTIVO_LARGO)
        self.assertCodigo(cm.exception, "REPROGRAMACION_FUERA_DE_VENTANA")

    def test_exactamente_24h_de_anticipacion_esta_permitido(self):
        cita, _, h_nuevo, inicio = self._preparar(hora_cita=15)
        self._congelar(inicio - timedelta(hours=24))
        nueva = self._reprogramar(cita, h_nuevo)
        self.assertEqual(nueva.cita_origen_id, cita.pk)

    def test_cita_ya_iniciada_no_se_reprograma(self):
        cita, _, h_nuevo, inicio = self._preparar(hora_cita=15)
        self._congelar(inicio.replace(hour=16, minute=0))
        with self.assertRaises(ReglaNegocioError) as cm:
            self._reprogramar(cita, h_nuevo, motivo=MOTIVO_LARGO)
        self.assertCodigo(cm.exception, "CITA_YA_INICIADA")

    # ───────── validaciones de estado / destino ─────────
    def test_estado_que_no_permite_reprogramar(self):
        cita, _, h_nuevo, _ = self._preparar(dias=3)
        self.transicionar(cita, E.EN_ATENCION)
        with self.assertRaises(TransicionInvalidaError):
            self._reprogramar(cita, h_nuevo)

    def test_cita_reprogramada_no_se_vuelve_a_reprogramar(self):
        cita, _, h_nuevo, _ = self._preparar(dias=3)
        self._reprogramar(cita, h_nuevo)
        otro = horario_unico(self.especialista)
        with self.assertRaises(TransicionInvalidaError):
            self._reprogramar(cita, otro)

    def test_misma_franja_se_rechaza(self):
        cita, h_origen, _, _ = self._preparar(dias=3)
        with self.assertRaises(ReglaNegocioError) as cm:
            self._reprogramar(cita, h_origen)
        self.assertCodigo(cm.exception, "MISMO_HORARIO")

    def test_especialidad_distinta_se_rechaza(self):
        cita, _, _, _ = self._preparar(dias=3)
        psi = crear_especialista(crear_especialidad(C.AreaClinica.PSICOLOGIA))
        with self.assertRaises(ReglaNegocioError) as cm:
            self._reprogramar(cita, horario_unico(psi))
        self.assertCodigo(cm.exception, "ESPECIALIDAD_DISTINTA")

    def test_especialista_destino_inactivo(self):
        cita, _, _, _ = self._preparar(dias=3)
        otro = crear_especialista(self.especialidad)
        h_otro = horario_unico(otro)
        otro.activo = False
        otro.save(update_fields=["activo"])
        with self.assertRaises(ReglaNegocioError) as cm:
            self._reprogramar(cita, h_otro)
        self.assertCodigo(cm.exception, "ESPECIALISTA_INACTIVO")

    # ───────── atomicidad y concurrencia ─────────
    def test_franja_destino_ocupada_hace_rollback_y_libera_lock(self):
        cita, h_origen, h_nuevo, _ = self._preparar(dias=3)
        Horario.objects.filter(pk=h_nuevo.pk).update(estado_slot=C.EstadoSlot.OCUPADO)

        with self.assertRaises(ConflictoConcurrenciaError) as cm:
            self._reprogramar(cita, h_nuevo)
        self.assertCodigo(cm.exception, "HORARIO_NO_DISPONIBLE", 409)

        cita.refresh_from_db()
        h_origen.refresh_from_db()
        self.assertEqual(cita.estado_cita, E.CONFIRMADA)
        self.assertEqual(h_origen.estado_slot, C.EstadoSlot.OCUPADO)
        self.assertEqual(Cita.objects.count(), 1)
        self.assertIsNone(SlotLock.propietario(h_nuevo.pk))

    def test_franja_destino_con_lock_de_otro_usuario(self):
        cita, _, h_nuevo, _ = self._preparar(dias=3)
        SlotLock.adquirir(h_nuevo.pk, "otro-usuario")
        with self.assertRaises(ConflictoConcurrenciaError) as cm:
            self._reprogramar(cita, h_nuevo)
        self.assertCodigo(cm.exception, "HORARIO_LOCK_AJENO", 409)
        cita.refresh_from_db()
        self.assertEqual(cita.estado_cita, E.CONFIRMADA)

    def test_orden_canonico_horarios_antes_que_cita(self):
        cita, _, h_nuevo, _ = self._preparar(dias=3)
        with CaptureQueriesContext(connection) as ctx:
            self._reprogramar(cita, h_nuevo)
        sqls = [q["sql"] for q in ctx.captured_queries]

        def primero(pred):
            return next(i for i, s in enumerate(sqls) if pred(s))

        i_horarios = primero(lambda s: "FOR UPDATE NOWAIT" in s and '"TB_HORARIOS"' in s)
        i_cita = primero(lambda s: "FOR UPDATE NOWAIT" in s and '"TB_CITAS"' in s)
        i_insert = primero(lambda s: s.startswith('INSERT INTO "TB_CITAS"'))
        self.assertLess(i_horarios, i_cita)
        self.assertLess(i_cita, i_insert)

    def test_reprogramar_con_pago_reasigna_el_voucher(self):
        """Cita pagada sin paquete: el pago validado pasa a la nueva cita."""
        h_origen = horario_unico(self.especialista)
        cita = crear_cita_directa(
            paciente=self.paciente, especialista=self.especialista, horario=h_origen,
            estado=E.CONFIRMADA, id_paquete=None,
        )
        nueva = self._reprogramar(cita, horario_unico(self.especialista))
        self.pagos.reasignar.assert_called_once()
        origen, destino = self.pagos.reasignar.call_args.args
        self.assertEqual(origen.pk, cita.pk)
        self.assertEqual(destino.pk, nueva.pk)
