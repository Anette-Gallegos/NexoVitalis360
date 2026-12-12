from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.db import DatabaseError, connection, transaction
from django.test import TestCase, override_settings

from openpyxl import load_workbook
from rest_framework.test import APIClient

from apps.citas.constants import EstadoCita, EstadoEnvio, EstadoSlot, TipoEvento
from apps.citas.models import NotificacionCita
from apps.citas.services import enviar_notificacion as despachar
from apps.citas.tasks import enviar_notificacion
from apps.citas.tests.base import CitasTestMixin
from apps.core import services
from apps.core.models import AuditoriaInmutableError, AuditoriaLog, Permiso, Rol, RolPermiso, Usuario
from apps.finanzas.models import LiquidacionHonorarios

from apps.telemedicina import services as telemedicina
from apps.telemedicina.tests import TelemedicinaBase, crear_usuario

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


@override_settings(CACHES=MEMORIA, TELEMEDICINA_FRONTEND_URL="https://portal.example")
class IntegracionTelemedicinaTests(TelemedicinaBase):
    @staticmethod
    def correo(cita, evento):
        return NotificacionCita.objects.get(cita=cita, canal="EMAIL", tipo_evento=evento)

    def test_encuesta_y_alerta_se_despachan_y_el_bi_exporta_la_respuesta(self):
        gerente = crear_usuario("Gerente General", nivel=100)
        cita = self.crear_cita(estado=EstadoCita.ATENDIDA)
        encuesta, _ = telemedicina.programar_encuesta(cita.pk)
        invitacion = self.correo(cita, TipoEvento.ENCUESTA)
        despachar(invitacion.pk)
        invitacion.refresh_from_db()
        self.assertEqual(invitacion.estado_envio, EstadoEnvio.ENVIADO)
        enlace = telemedicina.construir_enlace_encuesta(encuesta)
        self.assertIn(enlace, mail.outbox[0].body)

        token = enlace.rsplit("/", 1)[-1]
        respuesta = self.client.post(
            f"/api/v1/telemedicina/encuestas/responder/{token}/",
            {"puntuacion_atencion": 2, "puntuacion_plataforma": 5, "comentario": "Comentario privado"},
            format="json",
        )
        self.assertEqual(respuesta.status_code, 201)
        alerta = self.correo(cita, TipoEvento.ALERTA_CALIDAD)
        despachar(alerta.pk)
        self.assertIn("Alerta de calidad", mail.outbox[1].subject)
        self.assertNotIn("Comentario privado", mail.outbox[1].body)

        presencial = self.crear_cita(hora=11, modalidad="PRESENCIAL", estado=EstadoCita.ATENDIDA)
        telemedicina.programar_encuesta(presencial.pk)
        self.client.force_authenticate(gerente)
        rutas = "/api/v1/gobernanza"
        monitor = self.client.get(f"{rutas}/notificaciones/", {"tipo_evento": "ENCUESTA"})
        self.assertEqual(monitor.data["count"], 4)
        filtros = {"fecha_hasta": cita.horario.fecha, "modalidad": "VIRTUAL"}
        resumen = self.client.get(f"{rutas}/bi/resumen-kpis/", filtros)
        self.assertEqual(
            tuple(resumen.data[campo] for campo in ("csat", "csat_atencion", "csat_plataforma", "encuestas_respondidas")),
            (3.5, 2, 5, 1),
        )
        filtros["modalidad"] = "PRESENCIAL"
        self.assertIsNone(self.client.get(f"{rutas}/bi/resumen-kpis/", filtros).data["csat"])
        filtros["modalidad"] = "VIRTUAL"
        excel = self.client.get(f"{rutas}/bi/exportar-reporte/", {**filtros, "formato": "xlsx"})
        hoja = load_workbook(BytesIO(excel.content), read_only=True)["Resumen"]
        self.assertEqual(dict(hoja.values)["Satisfacción (CSAT sobre 5)"], 3.5)

        pendiente = NotificacionCita.objects.get(cita=cita, canal="WHATSAPP", tipo_evento=TipoEvento.ENCUESTA)
        despachar(pendiente.pk)
        pendiente.refresh_from_db()
        self.assertEqual((pendiente.estado_envio, pendiente.intentos), (EstadoEnvio.FALLIDO, 0))
        self.assertEqual(self.client.post(f"{rutas}/notificaciones/{pendiente.pk}/reintentar/").status_code, 400)

    def test_recordatorio_virtual_envia_acceso_firmado(self):
        cita = self.preparar_sala()
        notificacion = NotificacionCita.objects.create(
            cita=cita, canal="EMAIL", tipo_evento=TipoEvento.RECORDATORIO_24H,
            destinatario=self.apoderado.persona.email, fecha_programada=cita.horario.inicio_utc,
        )
        enlace = telemedicina.enlace_de_cita(cita.pk)
        despachar(notificacion.pk)
        self.assertIn(telemedicina.construir_enlace_acceso(enlace), mail.outbox[0].body)
        self.assertNotIn(enlace.url_enlace_meet, mail.outbox[0].body)

    def test_matriz_restringe_api_privada_y_conserva_la_encuesta_publica(self):
        cita = self.crear_cita(estado=EstadoCita.ATENDIDA)
        encuesta, _ = telemedicina.programar_encuesta(cita.pk)
        token_encuesta = telemedicina.construir_enlace_encuesta(encuesta).rsplit("/", 1)[-1]
        rol = self.usr_esp.rol
        rol.matriz_configurada = True
        rol.save(update_fields=["matriz_configurada"])
        token_usuario = services.emitir_tokens(self.usr_esp)["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token_usuario}")
        endpoint = f"/api/v1/telemedicina/citas/{cita.pk}/detalle-sala/"
        self.assertEqual(self.client.get(endpoint).status_code, 403)
        publico = f"/api/v1/telemedicina/encuestas/validar-token/{token_encuesta}/"
        self.assertEqual(self.client.get(publico).status_code, 200)
        with self.captureOnCommitCallbacks(execute=True):
            RolPermiso.objects.create(rol=rol, permiso=Permiso.objects.get(codigo_permiso="PKG-04.acceso"))
        self.assertEqual(self.client.get(endpoint).status_code, 200)


@override_settings(CACHES=MEMORIA)
class BIHonorariosTests(CitasTestMixin, TestCase):
    def test_bi_resumen_y_series_soportan_detalle_sin_fecha_y_claves_alternativas(self):
        gerente = crear_usuario("Gerente General", nivel=100)
        api = APIClient()
        api.force_authenticate(gerente)

        LiquidacionHonorarios.objects.create(
            especialista=self.especialista,
            periodo_mes_anio="2026-03",
            total_citas_atendidas=3,
            monto_bruto=Decimal("300.00"),
            retencion_impuesto=Decimal("24.00"),
            monto_neto=Decimal("276.00"),
            detalle=[{"origen": "Citas atendidas demo", "cantidad": 3}],
        )
        LiquidacionHonorarios.objects.create(
            especialista=self.especialista,
            periodo_mes_anio="2026-04",
            total_citas_atendidas=3,
            monto_bruto=Decimal("300.00"),
            retencion_impuesto=Decimal("0.00"),
            monto_neto=Decimal("300.00"),
            detalle=[
                {"fecha": "2026-04-05", "modalidad": "PRESENCIAL", "honorario": "100.00"},
                {"fecha_liquidacion": "2026-04-10T11:00:00Z", "modalidad": "VIRTUAL", "honorario": "100.00"},
                {"periodo": "2026-04", "modalidad": "VIRTUAL", "honorario": "100.00"},
            ],
        )

        filtros = {"fecha_desde": date(2026, 1, 1).isoformat(), "fecha_hasta": date(2026, 4, 15).isoformat()}
        resumen = api.get("/api/v1/gobernanza/bi/resumen-kpis/", filtros)
        self.assertEqual(resumen.status_code, 200)
        self.assertEqual(Decimal(str(resumen.data["honorarios"])), Decimal("576.00"))

        series = api.get("/api/v1/gobernanza/bi/series-mensuales/", filtros)
        self.assertEqual(series.status_code, 200)
        por_mes = {fila["mes"]: Decimal(str(fila["honorarios"])) for fila in series.data["mensual"]}
        self.assertEqual(por_mes["2026-03"], Decimal("276.00"))
        self.assertEqual(por_mes["2026-04"], Decimal("300.00"))

        resumen_virtual = api.get("/api/v1/gobernanza/bi/resumen-kpis/", {**filtros, "modalidad": "VIRTUAL"})
        self.assertEqual(resumen_virtual.status_code, 200)
        self.assertEqual(Decimal(str(resumen_virtual.data["honorarios"])), Decimal("200.00"))
