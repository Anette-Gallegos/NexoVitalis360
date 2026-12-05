import threading
from unittest import mock

from django.db import connection, transaction
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from apps.citas import constants as C
from apps.citas import services
from apps.citas.exceptions import ConflictoConcurrenciaError, ServicioNoDisponibleError
from apps.citas.locks import NUEVO, PROPIO, SlotLock
from apps.citas.models import Cita, Horario

from .base import CitasTestMixin, CitasTransactionTestCase, ejecutar_en_hilo
from .factories import crear_paciente_habilitado, crear_usuario, horario_unico


class SlotLockTests(CitasTestMixin, TestCase):
    """Lock distribuido `lock:horario:{id}` con TTL 600 s."""

    def test_adquirir_usa_ttl_600_y_clave_con_prefijo(self):
        self.assertTrue(SlotLock.adquirir(self.horario.pk, "u1"))
        self.assertEqual(set(self.redis.ex_usados), {600})
        self.assertEqual(SlotLock.propietario(self.horario.pk), "u1")
        self.assertIsNotNone(self.redis.get(f"lock:horario:{self.horario.pk}"))
        self.assertTrue(0 < SlotLock.ttl(self.horario.pk) <= 600)

    def test_segundo_usuario_no_adquiere_mientras_vive(self):
        self.assertTrue(SlotLock.adquirir(self.horario.pk, "u1"))
        self.assertFalse(SlotLock.adquirir(self.horario.pk, "u2"))
        self.assertIsNone(SlotLock.asegurar(self.horario.pk, "u2"))

    def test_asegurar_distingue_nuevo_y_propio(self):
        self.assertEqual(SlotLock.asegurar(self.horario.pk, "u1"), NUEVO)
        self.assertEqual(SlotLock.asegurar(self.horario.pk, "u1"), PROPIO)

    def test_tras_expirar_otro_usuario_puede_adquirir(self):
        SlotLock.adquirir(self.horario.pk, "u1")
        self.redis.expirar_todo()
        self.assertTrue(SlotLock.adquirir(self.horario.pk, "u2"))

    def test_liberar_es_compare_and_delete(self):
        SlotLock.adquirir(self.horario.pk, "u1")
        SlotLock.liberar(self.horario.pk, "u2")  # no es el dueño
        self.assertEqual(SlotLock.propietario(self.horario.pk), "u1")
        SlotLock.liberar(self.horario.pk, "u1")
        self.assertIsNone(SlotLock.propietario(self.horario.pk))

    def test_redis_caido_falla_cerrado_con_503(self):
        from redis.exceptions import RedisError

        self.redis.set = mock.Mock(side_effect=RedisError("down"))
        with self.assertRaises(ServicioNoDisponibleError) as cm:
            SlotLock.adquirir(self.horario.pk, "u1")
        self.assertEqual(cm.exception.status_code, 503)


class LockTemporalTests(CitasTestMixin, TestCase):
    """ILA-0017 pre-reserva de UI: RESERVADO_TEMP + lock Redis."""

    def test_bloquear_slot_temporal_marca_reservado_temp(self):
        r = services.bloquear_slot_temporal(id_horario=self.horario.pk, usuario=self.admin)
        self.horario.refresh_from_db()
        self.assertEqual(self.horario.estado_slot, C.EstadoSlot.RESERVADO_TEMP)
        self.assertEqual(r["estado_slot"], C.EstadoSlot.RESERVADO_TEMP)
        self.assertTrue(595 <= r["ttl_segundos"] <= 600)

    def test_bloquear_es_idempotente_para_el_mismo_usuario(self):
        services.bloquear_slot_temporal(id_horario=self.horario.pk, usuario=self.admin)
        r = services.bloquear_slot_temporal(id_horario=self.horario.pk, usuario=self.admin)
        self.assertEqual(r["estado_slot"], C.EstadoSlot.RESERVADO_TEMP)

    def test_otro_usuario_recibe_409_lock_ajeno(self):
        services.bloquear_slot_temporal(id_horario=self.horario.pk, usuario=self.admin)
        otro = crear_usuario(C.ROL_GERENTE)
        with self.assertRaises(ConflictoConcurrenciaError) as cm:
            services.bloquear_slot_temporal(id_horario=self.horario.pk, usuario=otro)
        self.assertCodigo(cm.exception, "HORARIO_LOCK_AJENO", 409)

    def test_otro_usuario_no_puede_reservar_slot_bloqueado_por_otro(self):
        services.bloquear_slot_temporal(id_horario=self.horario.pk, usuario=self.admin)
        otro = crear_usuario(C.ROL_GERENTE)
        p2, _ = crear_paciente_habilitado()
        with self.assertRaises(ConflictoConcurrenciaError) as cm:
            self.reservar(usuario=otro, paciente=p2)
        self.assertCodigo(cm.exception, "HORARIO_LOCK_AJENO", 409)
        self.assertEqual(Cita.objects.count(), 0)

    def test_liberar_slot_temporal_devuelve_libre(self):
        services.bloquear_slot_temporal(id_horario=self.horario.pk, usuario=self.admin)
        services.liberar_slot_temporal(id_horario=self.horario.pk, usuario=self.admin)
        self.horario.refresh_from_db()
        self.assertEqual(self.horario.estado_slot, C.EstadoSlot.LIBRE)
        self.assertIsNone(SlotLock.propietario(self.horario.pk))

    def test_no_se_puede_bloquear_franja_ocupada(self):
        self.reservar()
        otro = crear_usuario(C.ROL_GERENTE)
        with self.assertRaises(ConflictoConcurrenciaError) as cm:
            services.bloquear_slot_temporal(id_horario=self.horario.pk, usuario=otro)
        self.assertCodigo(cm.exception, "HORARIO_NO_DISPONIBLE")

    def test_slots_con_lock_expirado_vuelven_a_libre(self):
        services.bloquear_slot_temporal(id_horario=self.horario.pk, usuario=self.admin)
        self.assertEqual(services.liberar_slots_expirados(), 0)  # lock vivo
        self.redis.expirar_todo()  # simula TTL 600 s vencido
        self.assertEqual(services.liberar_slots_expirados(), 1)
        self.horario.refresh_from_db()
        self.assertEqual(self.horario.estado_slot, C.EstadoSlot.LIBRE)


class OrdenCanonicoTests(CitasTestMixin, TestCase):
    """1° TB_HORARIOS FOR UPDATE NOWAIT → 2° TB_CITAS → 3° TB_HISTORIAL_CITAS."""

    def test_orden_de_sentencias_en_reservar_cita(self):
        with CaptureQueriesContext(connection) as ctx:
            self.reservar()
        sqls = [q["sql"] for q in ctx.captured_queries]

        def primero(pred):
            return next(i for i, s in enumerate(sqls) if pred(s))

        i_lock_horario = primero(lambda s: "FOR UPDATE NOWAIT" in s and '"TB_HORARIOS"' in s)
        i_insert_cita = primero(lambda s: s.startswith('INSERT INTO "TB_CITAS"'))
        i_insert_hist = primero(lambda s: s.startswith('INSERT INTO "TB_HISTORIAL_CITAS"'))
        self.assertLess(i_lock_horario, i_insert_cita)
        self.assertLess(i_insert_cita, i_insert_hist)

    def test_bloquear_horarios_ordena_por_pk(self):
        h2 = horario_unico(self.especialista)
        with transaction.atomic(), CaptureQueriesContext(connection) as ctx:
            res = services._bloquear_horarios([h2.pk, self.horario.pk, h2.pk])
        self.assertEqual(set(res), {str(h2.pk), str(self.horario.pk)})
        sql = next(q["sql"] for q in ctx.captured_queries if "FOR UPDATE NOWAIT" in q["sql"])
        self.assertIn("ORDER BY", sql)


class ConcurrenciaRealTests(CitasTransactionTestCase):
    """Hilos reales contra PostgreSQL: requiere BD con soporte NOWAIT."""

    def test_nowait_no_espera_y_responde_409(self):
        resultado = {}

        def worker():
            try:
                with transaction.atomic():
                    services._bloquear_horarios([self.horario.pk])
            except Exception as exc:  # noqa: BLE001
                resultado["exc"] = exc
            finally:
                connection.close()

        with transaction.atomic():
            Horario.objects.select_for_update().get(pk=self.horario.pk)  # fila retenida
            hilo = threading.Thread(target=worker)
            hilo.start()
            hilo.join(timeout=10)
            self.assertFalse(hilo.is_alive(), "NOWAIT no debe quedarse esperando el lock")

        exc = resultado["exc"]
        self.assertIsInstance(exc, ConflictoConcurrenciaError)
        self.assertCodigo(exc, "HORARIO_BLOQUEADO", 409)

    def test_reservar_con_fila_retenida_devuelve_409_sin_efectos_y_libera_lock(self):
        resultado = {}

        def worker():
            try:
                services.reservar_cita(
                    usuario=self.admin,
                    id_horario=self.horario.pk,
                    id_paciente=self.paciente.pk,
                    modalidad=C.Modalidad.PRESENCIAL,
                    motivo_consulta="Control pediátrico",
                )
            except Exception as exc:  # noqa: BLE001
                resultado["exc"] = exc
            finally:
                connection.close()

        with transaction.atomic():
            Horario.objects.select_for_update().get(pk=self.horario.pk)
            hilo = threading.Thread(target=worker)
            hilo.start()
            hilo.join(timeout=10)
            self.assertFalse(hilo.is_alive())

        self.assertCodigo(resultado["exc"], "HORARIO_BLOQUEADO", 409)
        self.assertEqual(Cita.objects.count(), 0)
        self.assertIsNone(SlotLock.propietario(self.horario.pk))

    def test_n_reservas_simultaneas_una_sola_gana_aun_sin_lock_redis(self):
        """Si Redis fallara/expirara, PostgreSQL (NOWAIT + UNIQUE parcial) arbitra igualmente."""
        n = 5
        participantes = [(crear_usuario(C.ROL_GERENTE), crear_paciente_habilitado()[0]) for _ in range(n)]
        barrera = threading.Barrier(n)

        def intento(usuario, paciente):
            def _f():
                barrera.wait(timeout=15)
                return services.reservar_cita(
                    usuario=usuario,
                    id_horario=self.horario.pk,
                    id_paciente=paciente.pk,
                    modalidad=C.Modalidad.PRESENCIAL,
                    motivo_consulta="Control pediátrico",
                )

            return _f

        with mock.patch("apps.citas.services.SlotLock.asegurar", return_value=NUEVO):
            hilos = [ejecutar_en_hilo(intento(u, p)) for u, p in participantes]
            for hilo, _ in hilos:
                hilo.join(timeout=60)

        exitos = [r for _, r in hilos if "ok" in r]
        errores = [r["exc"] for _, r in hilos if "exc" in r]
        self.assertEqual(len(exitos), 1, f"errores: {errores!r}")
        self.assertEqual(len(errores), n - 1)
        for exc in errores:
            self.assertIsInstance(exc, ConflictoConcurrenciaError)
            self.assertEqual(exc.status_code, 409)
        self.assertEqual(Cita.objects.filter(horario=self.horario).count(), 1)
        self.horario.refresh_from_db()
        self.assertEqual(self.horario.estado_slot, C.EstadoSlot.OCUPADO)

    def test_lock_redis_deja_pasar_solo_a_un_usuario(self):
        n = 5
        participantes = [(crear_usuario(C.ROL_GERENTE), crear_paciente_habilitado()[0]) for _ in range(n)]
        barrera = threading.Barrier(n)

        def intento(usuario, paciente):
            def _f():
                barrera.wait(timeout=15)
                return services.reservar_cita(
                    usuario=usuario,
                    id_horario=self.horario.pk,
                    id_paciente=paciente.pk,
                    modalidad=C.Modalidad.PRESENCIAL,
                    motivo_consulta="Control pediátrico",
                )

            return _f

        hilos = [ejecutar_en_hilo(intento(u, p)) for u, p in participantes]
        for hilo, _ in hilos:
            hilo.join(timeout=60)

        exitos = [r for _, r in hilos if "ok" in r]
        errores = [r["exc"] for _, r in hilos if "exc" in r]
        self.assertEqual(len(exitos), 1, f"errores: {errores!r}")
        for exc in errores:
            self.assertIsInstance(exc, ConflictoConcurrenciaError)
        self.assertEqual(Cita.objects.filter(horario=self.horario).count(), 1)
        # El lock se libera con on_commit tras confirmar la reserva ganadora
        self.assertIsNone(SlotLock.propietario(self.horario.pk))
