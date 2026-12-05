from datetime import time, timedelta

from django.test import TestCase, override_settings

from apps.citas import constants as C
from apps.citas import services
from apps.citas.exceptions import ConflictoConcurrenciaError, ReglaNegocioError
from apps.citas.models import Cita, Especialista, Horario
from apps.core.models import AuditoriaLog

from .base import CitasTestMixin
from .factories import (
    ahora_lima,
    crear_cita_directa,
    crear_especialista,
    crear_horario,
    horario_unico,
)


def proximo_lunes():
    hoy = ahora_lima().date()
    return hoy + timedelta(days=(7 - hoy.weekday()) % 7 or 7)


class GenerarLoteTests(CitasTestMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.esp = crear_especialista(self.especialidad)  # sin horarios previos
        self.lunes = proximo_lunes()

    def lote(self, **over):
        datos = dict(
            usuario=self.admin,
            id_especialista=self.esp.pk,
            fecha_inicio=self.lunes,
            fecha_fin=self.lunes + timedelta(days=6),
            dias_semana=["LUN", "MIE"],
            hora_inicio_jornada=time(8, 0),
            hora_fin_jornada=time(10, 0),
            duracion_bloque_min=30,
            consultorio_ubicacion="Consultorio 2",
        )
        datos.update(over)
        return services.generar_horarios_lote(**datos)

    def test_genera_bloques_y_audita_cada_uno(self):
        creados = self.lote()
        self.assertEqual(len(creados), 8)  # 2 días × 4 bloques
        self.assertTrue(all(h.estado_slot == C.EstadoSlot.LIBRE for h in creados))
        self.assertEqual({h.fecha.weekday() for h in creados}, {0, 2})
        manana = sorted((h for h in creados if h.fecha == self.lunes), key=lambda h: h.hora_inicio)
        self.assertEqual((manana[0].hora_inicio, manana[0].hora_fin), (time(8, 0), time(8, 30)))
        self.assertEqual((manana[-1].hora_inicio, manana[-1].hora_fin), (time(9, 30), time(10, 0)))
        self.assertGreaterEqual(
            AuditoriaLog.objects.filter(id_registro_afectado__in=[h.pk for h in creados]).count(), 8
        )

    def test_bloque_que_no_cabe_en_la_jornada_se_descarta(self):
        creados = self.lote(
            fecha_fin=self.lunes, dias_semana=["LUN"], hora_fin_jornada=time(9, 45), duracion_bloque_min=30
        )
        self.assertEqual(len(creados), 3)  # 8:00, 8:30, 9:00 (9:30–10:00 excede 9:45)

    def test_solapamiento_aborta_todo_el_lote(self):
        self.lote()
        antes = Horario.objects.filter(especialista=self.esp).count()
        with self.assertRaises(ConflictoConcurrenciaError) as cm:
            self.lote(duracion_bloque_min=60)
        self.assertCodigo(cm.exception, "HORARIO_SOLAPADO", 409)
        self.assertEqual(Horario.objects.filter(especialista=self.esp).count(), antes)

    def test_franja_adyacente_no_se_considera_solapada(self):
        self.lote()
        extra = self.lote(hora_inicio_jornada=time(10, 0), hora_fin_jornada=time(11, 0),
                          duracion_bloque_min=60)
        self.assertEqual(len(extra), 2)

    def test_lote_vacio(self):
        with self.assertRaises(ReglaNegocioError) as cm:
            self.lote(fecha_fin=self.lunes, dias_semana=["MAR"])
        self.assertCodigo(cm.exception, "LOTE_VACIO")

    @override_settings(CITAS_MAX_SLOTS_LOTE=3)
    def test_lote_excede_maximo(self):
        with self.assertRaises(ReglaNegocioError) as cm:
            self.lote()
        self.assertCodigo(cm.exception, "LOTE_EXCEDE_MAXIMO")

    def test_especialista_inactivo(self):
        self.esp.activo = False
        self.esp.save(update_fields=["activo"])
        with self.assertRaises(ReglaNegocioError) as cm:
            self.lote()
        self.assertCodigo(cm.exception, "ESPECIALISTA_INACTIVO")


class BloqueoYEliminacionTests(CitasTestMixin, TestCase):
    def test_bloquear_y_desbloquear_franja_libre(self):
        h = services.bloquear_horario(id_horario=self.horario.pk, bloquear=True, usuario=self.admin)
        self.assertEqual(h.estado_slot, C.EstadoSlot.BLOQUEADO)
        h = services.bloquear_horario(id_horario=self.horario.pk, bloquear=False, usuario=self.admin)
        self.assertEqual(h.estado_slot, C.EstadoSlot.LIBRE)

    def test_desbloquear_una_franja_que_no_esta_bloqueada(self):
        with self.assertRaises(ReglaNegocioError) as cm:
            services.bloquear_horario(id_horario=self.horario.pk, bloquear=False, usuario=self.admin)
        self.assertCodigo(cm.exception, "HORARIO_NO_BLOQUEADO")

    def test_no_se_bloquea_ni_elimina_franja_ocupada(self):
        self.reservar()
        with self.assertRaises(ConflictoConcurrenciaError) as cm:
            services.bloquear_horario(id_horario=self.horario.pk, bloquear=True, usuario=self.admin)
        self.assertCodigo(cm.exception, "HORARIO_NO_LIBRE")
        with self.assertRaises(ConflictoConcurrenciaError) as cm:
            services.eliminar_horario(id_horario=self.horario.pk, usuario=self.admin)
        self.assertCodigo(cm.exception, "HORARIO_NO_LIBRE")
        self.horario.refresh_from_db()
        self.assertEqual(self.horario.estado_slot, C.EstadoSlot.OCUPADO)

    def test_eliminar_franja_libre_es_baja_logica_y_audita(self):
        services.eliminar_horario(id_horario=self.horario.pk, usuario=self.admin)
        self.assertFalse(Horario.objects.filter(pk=self.horario.pk).exists())
        self.assertTrue(Horario.all_objects.get(pk=self.horario.pk).eliminacion_logica)
        self.assertGreaterEqual(
            AuditoriaLog.objects.filter(id_registro_afectado=self.horario.pk).count(), 2
        )  # INSERT + DELETE_LOGICO

    def test_franja_eliminada_se_puede_regenerar_sin_chocar_con_el_unique(self):
        inicio_local = self.horario.inicio_local.replace(tzinfo=None)
        services.eliminar_horario(id_horario=self.horario.pk, usuario=self.admin)
        nuevo = crear_horario(self.especialista, inicio_local)
        self.assertNotEqual(nuevo.pk, self.horario.pk)

    def test_baja_de_especialista_con_citas_vigentes_se_rechaza(self):
        crear_cita_directa(
            paciente=self.paciente, especialista=self.especialista, horario=self.horario,
            estado=C.EstadoCita.CONFIRMADA,
        )
        with self.assertRaises(ConflictoConcurrenciaError) as cm:
            services.dar_baja_especialista(especialista=self.especialista, usuario=self.admin)
        self.assertCodigo(cm.exception, "ESPECIALISTA_CON_CITAS")

    def test_baja_de_especialista_sin_citas_es_logica(self):
        esp = crear_especialista(self.especialidad)
        services.dar_baja_especialista(especialista=esp, usuario=self.admin)
        self.assertFalse(Especialista.objects.filter(pk=esp.pk).exists())
        baja = Especialista.all_objects.get(pk=esp.pk)
        self.assertTrue(baja.eliminacion_logica)
        self.assertFalse(baja.activo)

    def test_baja_de_especialista_ignora_citas_ya_terminadas(self):
        esp = crear_especialista(self.especialidad)
        crear_cita_directa(
            paciente=self.paciente, especialista=esp, horario=horario_unico(esp),
            estado=C.EstadoCita.CANCELADA,
        )
        services.dar_baja_especialista(especialista=esp, usuario=self.admin)
        self.assertEqual(Cita.objects.filter(especialista=esp).count(), 1)  # la cita se conserva
