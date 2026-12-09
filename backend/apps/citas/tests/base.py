import threading
from unittest import mock

from django.db import connection
from django.test import TransactionTestCase, override_settings

from apps.citas import constants as C
from apps.citas import services

from .factories import (
    crear_especialidad,
    crear_especialista,
    crear_horario,
    crear_paciente_habilitado,
    crear_usuario,
    futuro_local,
)
from .fakes import FakeRedis, PaquetesFake


def ejecutar_en_hilo(fn):
    """Lanza fn en un hilo con su propia conexión. Devuelve (hilo, dict con 'ok' o 'exc')."""
    resultado: dict = {}

    def runner():
        try:
            resultado["ok"] = fn()
        except Exception as exc:  # noqa: BLE001 - se inspecciona en el test
            resultado["exc"] = exc
        finally:
            connection.close()

    hilo = threading.Thread(target=runner)
    hilo.start()
    return hilo, resultado


class CitasTestMixin:
    """
    Sustituye Redis (FakeRedis), PKG-05 (PaquetesFake / MagicMock de pagos) y las tareas Celery.
    Datos base: especialidad, especialista, admin (Gerente), paciente habilitado y un horario +3 días 10:00.
    """

    def setUp(self):
        super().setUp()
        self.redis = FakeRedis()
        self.paquetes = PaquetesFake()
        self.pagos = mock.MagicMock()

        ajustes = override_settings(
            CITAS_DISTRITOS_COBERTURA=["Yanahuara", "Cercado", "José Luis Bustamante y Rivero"],
            CITAS_PRETRIAJE_VIGENCIA_DIAS=30,
            CITAS_MAX_SLOTS_LOTE=600,
            CITAS_OMITIR_RESPALDO_FINANCIERO=False,   # <-- nueva: el .env de desarrollo no debe afectar a los tests
            CITAS_PROVEEDOR_VIDEO="apps.citas.integraciones.GoogleMeetMockProvider",
            CITAS_NOTIFICADOR="apps.citas.integraciones.NotificadorPorDefecto",
        )
        ajustes.enable()
        self.addCleanup(ajustes.disable)

        self.mock_enviar = self._parchar("apps.citas.tasks.enviar_notificacion")
        self.mock_meet = self._parchar("apps.citas.tasks.aprovisionar_enlace_meet")
        self._parchar("apps.citas.locks._conn", return_value=self.redis)
        self._parchar("apps.citas.services.PaquetesSesiones", self.paquetes)
        self._parchar("apps.citas.services.PagosVoucher", self.pagos)

        self.especialidad = crear_especialidad()
        self.especialista = crear_especialista(self.especialidad)
        self.admin = crear_usuario(C.ROL_GERENTE)
        self.paciente, self.apoderado = crear_paciente_habilitado()
        self.horario = crear_horario(self.especialista, futuro_local(dias=3, hora=10))

        from datetime import timedelta
        from django.utils import timezone
        from apps.finanzas.models import PaqueteSesiones

        paquete_real = PaqueteSesiones.objects.create(
            paciente=self.paciente,
            especialidad=self.especialidad,
            nombre_plan="Plan Test",
            sesiones_totales=10,
            sesiones_restantes=10,
            precio_lista=500,
            monto_pagado=500,
            fecha_vencimiento=timezone.now().date() + timedelta(days=90),
            estado="ACTIVO",
        )
        self.paquetes.paquete.pk = paquete_real.pk

    def _parchar(self, destino, *args, **kwargs):
        p = mock.patch(destino, *args, **kwargs)
        objeto = p.start()
        self.addCleanup(p.stop)
        return objeto

    # ───────── helpers de dominio ─────────
    def reservar(self, *, horario=None, paciente=None, usuario=None,
                 modalidad=C.Modalidad.PRESENCIAL, **extra):
        motivo = extra.pop("motivo_consulta", "Control pediátrico")
        return services.reservar_cita(
            usuario=usuario or self.admin,
            id_horario=(horario or self.horario).pk,
            id_paciente=(paciente or self.paciente).pk,
            modalidad=modalidad,
            motivo_consulta=motivo,
            **extra,
        )

    def transicionar(self, cita, estado, usuario=None, motivo=""):
        return services.transicionar_estado(
            id_cita=cita.pk, nuevo_estado=estado, usuario=usuario or self.admin, motivo=motivo
        )

    def assertCodigo(self, exc, codigo, status_code=None):
        self.assertEqual(str(exc.detail["codigo"]), codigo)
        if status_code is not None:
            self.assertEqual(exc.status_code, status_code)


class CitasTransactionTestCase(CitasTestMixin, TransactionTestCase):
    """
    TB_AUDITORIA_LOGS tiene un trigger PostgreSQL BEFORE TRUNCATE (append-only).
    En TransactionTestCase, el flush entre tests necesita deshabilitarlo temporalmente
    en la BD de pruebas para poder truncar el resto de tablas referenciadas.
    """

    def _fixture_teardown(self):
        with connection.cursor() as cursor:
            cursor.execute('ALTER TABLE "TB_AUDITORIA_LOGS" DISABLE TRIGGER trg_auditoria_no_truncate')
        try:
            super()._fixture_teardown()
        finally:
            with connection.cursor() as cursor:
                cursor.execute('ALTER TABLE "TB_AUDITORIA_LOGS" ENABLE TRIGGER trg_auditoria_no_truncate')
