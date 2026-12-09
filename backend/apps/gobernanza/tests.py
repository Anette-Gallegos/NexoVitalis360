from datetime import timedelta
from io import BytesIO
from unittest.mock import patch

from django.core.cache import cache
from django.db import DatabaseError, connection, transaction
from django.test import TestCase, override_settings

from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.citas.constants import EstadoCita, EstadoEnvio, EstadoSlot, TipoEvento
from apps.citas.models import NotificacionCita
from apps.citas.tasks import enviar_notificacion
from apps.citas.tests.base import CitasTestMixin
from apps.core import services
from apps.core.models import AuditoriaInmutableError, AuditoriaLog, Permiso, Rol, Usuario

from .bi import calcular
from .tasks import reconciliar_recordatorios

MEMORIA = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


@override_settings(CACHES=MEMORIA, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class GobernanzaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        gerencia = Rol.objects.create(nombre_rol="Gerente General", nivel_acceso=100)
        especialista = Rol.objects.create(nombre_rol="Especialista Clínico", nivel_acceso=50)
        cls.gerente = Usuario.objects.create_user("gerencia", "gerencia@example.org", "clave-prueba-784", gerencia)
        cls.clinico = Usuario.objects.create_user("clinico", "clinico@example.org", "clave-prueba-784", especialista)

    def setUp(self):
        cache.clear()
        self.api = APIClient()

    def iniciar(self, usuario):
        tokens = services.emitir_tokens(usuario)
        self.api.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        return tokens

    def test_bloqueo_al_quinto_fallo(self):
        for _ in range(5):
            respuesta = self.api.post("/api/v1/auth/login/", {"username": "clinico", "password": "incorrecta"})
            self.assertEqual(respuesta.status_code, 401)
        respuesta = self.api.post("/api/v1/auth/login/", {"username": "clinico", "password": "clave-prueba-784"})
        self.assertEqual(respuesta.status_code, 423)
        self.assertTrue(AuditoriaLog.objects.filter(
            id_registro_afectado=self.clinico.pk, payload_after__evento="LOGIN_BLOQUEADO"
        ).exists())

    def test_auditoria_inmutable_en_orm_y_postgresql(self):
        fila = AuditoriaLog.objects.first()
        with self.assertRaises(AuditoriaInmutableError):
            fila.delete()
        with self.assertRaises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute('UPDATE "TB_AUDITORIA_LOGS" SET operacion = %s WHERE id_auditoria = %s', ["UPDATE", fila.pk])

    def test_matriz_limita_acceso_en_siguiente_peticion(self):
        self.iniciar(self.clinico)
        self.assertEqual(self.api.get("/api/v1/gobernanza/usuarios/").status_code, 403)
        self.iniciar(self.gerente)
        rol = self.gerente.rol
        permiso = Permiso.objects.get(codigo_permiso="PKG-06.seguridad")
        url = f"/api/v1/gobernanza/roles/{rol.pk}/permisos/"
        with self.captureOnCommitCallbacks(execute=True):
            respuesta = self.api.put(url, {"permisos": [str(permiso.pk)]}, format="json")
        self.assertEqual(respuesta.status_code, 200)
        self.assertEqual(self.api.get("/api/v1/gobernanza/auditoria/").status_code, 403)
        self.assertEqual(self.api.get("/api/v1/gobernanza/usuarios/").status_code, 200)

    def test_suspension_revoca_access_y_refresh_aun_despues_de_reactivar(self):
        tokens = services.emitir_tokens(self.clinico)
        self.iniciar(self.gerente)
        url = f"/api/v1/gobernanza/usuarios/{self.clinico.pk}/toggle-activo/"
        for activo in (False, True):
            self.assertEqual(self.api.post(url, {"activo": activo}, format="json").status_code, 200)
        self.api.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        self.assertEqual(self.api.get("/api/v1/auth/me/").status_code, 401)
        self.assertEqual(self.api.post("/api/v1/auth/refresh/", {"refresh": tokens["refresh"]}).status_code, 401)

    def test_bi_sin_encuestas_y_exportacion(self):
        self.iniciar(self.gerente)
        resumen = self.api.get("/api/v1/gobernanza/bi/resumen-kpis/")
        self.assertEqual(resumen.status_code, 200)
        self.assertIsNone(resumen.data["csat"])
        url = "/api/v1/gobernanza/bi/exportar-reporte/"
        excel = self.api.get(url, {"formato": "xlsx"})
        self.assertEqual(excel.status_code, 200)
        self.assertIn("Resumen", load_workbook(BytesIO(excel.content), read_only=True).sheetnames)
        self.assertTrue(self.api.get(url, {"formato": "pdf"}).content.startswith(b"%PDF"))


class RecordatorioTests(CitasTestMixin, TestCase):
    def test_reconciliacion_es_idempotente(self):
        cita = self.reservar()
        self.transicionar(cita, EstadoCita.CONFIRMADA)
        filas = NotificacionCita.objects.filter(cita=cita, tipo_evento=TipoEvento.RECORDATORIO_24H)
        for fila in filas:
            fila.delete()
        momento = cita.horario.inicio_utc - timedelta(hours=24)
        with patch("apps.gobernanza.tasks.timezone.now", return_value=momento):
            reconciliar_recordatorios()
            self.assertGreater(filas.count(), 0)
            iniciales = list(filas.order_by("pk").values_list("pk", flat=True))
            reconciliar_recordatorios()
        self.assertEqual(list(filas.order_by("pk").values_list("pk", flat=True)), iniciales)

    def test_tarea_respeta_fecha_de_reintento(self):
        cita = self.reservar()
        self.transicionar(cita, EstadoCita.CONFIRMADA)
        fila = NotificacionCita.objects.filter(cita=cita, tipo_evento=TipoEvento.RECORDATORIO_24H).first()
        enviar_notificacion(str(fila.pk))
        fila.refresh_from_db()
        self.assertEqual(fila.estado_envio, EstadoEnvio.PENDIENTE)
        self.assertEqual(fila.intentos, 0)


    def test_bi_calcula_ocupacion_y_ausentismo_con_datos(self):
        cita = self.reservar()
        cita.estado_cita = EstadoCita.NO_ASISTIO
        cita.save(update_fields=["estado_cita"])
        cita.horario.estado_slot = EstadoSlot.OCUPADO
        cita.horario.save(update_fields=["estado_slot"])
        filtros = {
            "fecha_desde": cita.horario.fecha,
            "fecha_hasta": cita.horario.fecha,
            "id_especialista": cita.especialista_id,
        }
        datos = calcular(filtros)
        self.assertEqual(datos["ocupacion"], 100)
        self.assertEqual(datos["ausentismo"], 100)
        self.assertEqual(datos["demanda"][0]["total"], 1)
