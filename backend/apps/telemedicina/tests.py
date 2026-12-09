import itertools
from datetime import datetime, time, timedelta
from datetime import timezone as dt_timezone
from unittest import mock

from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.citas import constants as CC
from apps.citas.models import (
    Cita, Especialidad, Especialista, EnlaceVideoconferencia, HistorialCita, Horario, NotificacionCita,
)
from apps.core.models import AuditoriaLog, Persona, Rol, Usuario
from apps.filiacion.models import Apoderado, Consentimiento, Paciente, Pretriaje

from . import constants as K
from . import rules, services, tokens
from .models import EncuestaInmutableError, EncuestaSatisfaccion

_N = itertools.count(1)
BASE = "/api/v1/telemedicina"
DIA = datetime(2026, 12, 10, tzinfo=CC.TZ_LIMA)

THROTTLES = dict(
    TELEMEDICINA_THROTTLE_ACCESO="100000/hour",
    TELEMEDICINA_THROTTLE_VALIDAR="100000/hour",
    TELEMEDICINA_THROTTLE_RESPONDER="100000/hour",
)


def crear_persona(**extra):
    n = next(_N)
    datos = dict(
        tipo_documento="DNI", nro_documento=f"{70000000 + n}", nombres=f"Nombre{n}", apellidos="Prueba",
    )
    datos.update(extra)
    return Persona.objects.create(**datos)


def crear_usuario(rol_nombre, persona=None, nivel=10):
    rol, _ = Rol.objects.get_or_create(nombre_rol=rol_nombre, defaults={"nivel_acceso": nivel})
    n = next(_N)
    usuario = Usuario(username=f"user{n}", email=f"user{n}@test.pe", rol=rol, persona=persona)
    usuario.set_password("Test_12345!")
    usuario.save()
    return usuario


@override_settings(**THROTTLES)
class TelemedicinaBase(TestCase):
    def setUp(self):
        patcher = mock.patch.object(services, "TELEMEDICINA_SANDBOX", True)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.especialidad = Especialidad.objects.create(
            nombre=f"Pediatría {next(_N)}", area_clinica="MEDICINA", duracion_default_min=30
        )
        self.persona_esp = crear_persona()
        self.especialista = Especialista.objects.create(
            persona=self.persona_esp, especialidad=self.especialidad,
            tarifa_base_consulta=100, porcentaje_honorario=50,
        )
        self.usr_esp = crear_usuario(K.ROL_ESPECIALISTA, self.persona_esp)

        persona_apo = crear_persona(email="mama@test.pe", telefono="999888777")
        self.apoderado = Apoderado.objects.create(persona=persona_apo, vinculo_parentesco="MADRE")
        persona_pac = crear_persona(fecha_nacimiento=datetime(2018, 5, 1).date())
        self.paciente = Paciente.objects.create(persona=persona_pac, apoderado=self.apoderado)

        self.client = APIClient()

    # ── helpers ──
    def crear_cita(self, hora=10, estado=K.CITA_CONFIRMADA, modalidad="VIRTUAL"):
        horario = Horario.objects.create(
            especialista=self.especialista, fecha=DIA.date(),
            hora_inicio=time(hora, 0), hora_fin=time(hora, 30), estado_slot="OCUPADO",
        )
        return Cita.objects.create(
            paciente=self.paciente, especialista=self.especialista, horario=horario,
            modalidad=modalidad, estado_cita=estado, motivo_consulta="Control",
        )

    def dar_consentimiento(self, tipo="TELECONSULTA"):
        return Consentimiento.objects.create(
            paciente=self.paciente, apoderado=self.apoderado, tipo_consentimiento=tipo,
            numero_version=1, firmado=True, fecha_firma=timezone.now(), vigente=True,
        )

    def crear_pretriaje(self, alerta_roja=False):
        return Pretriaje.objects.create(
            paciente=self.paciente, apoderado=self.apoderado, alerta_roja=alerta_roja,
            clasificacion_urgencia="ROJO" if alerta_roja else "VERDE",
        )

    def preparar_sala(self, **kw):
        cita = self.crear_cita(**kw)
        self.dar_consentimiento()
        services.aprovisionar_sala(cita)
        return cita

    @staticmethod
    def inicio(cita):
        return cita.horario.inicio_utc

    @staticmethod
    def en(momento):
        return mock.patch("apps.telemedicina.rules.ahora", return_value=momento)

    def como_especialista(self):
        self.client.force_authenticate(user=self.usr_esp)


# ═════════════════════ Bloqueo por Alerta Roja (ILA-0062) ═════════════════════
class AlertaRojaTests(TelemedicinaBase):
    def test_aprovisionar_bloqueado_por_pretriaje_con_alerta_roja(self):
        cita = self.crear_cita()
        self.crear_pretriaje(alerta_roja=True)
        self.como_especialista()
        resp = self.client.post(f"{BASE}/citas/{cita.pk}/aprovisionar-sala/")
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.json()["codigo"], "ALERTA_ROJA_ACTIVA")
        self.assertFalse(EnlaceVideoconferencia.objects.filter(cita=cita).exists())

    def test_aprovisionar_bloqueado_por_flag_de_la_cita(self):
        cita = self.crear_cita()
        cita.alerta_roja_activa = True
        cita.save()
        self.como_especialista()
        resp = self.client.post(f"{BASE}/citas/{cita.pk}/aprovisionar-sala/")
        self.assertEqual(resp.status_code, 403)

    def test_alerta_posterior_bloquea_inicio_de_sesion(self):
        cita = self.preparar_sala()
        self.crear_pretriaje(alerta_roja=True)  # más reciente que cualquier pre-triaje previo
        self.como_especialista()
        with self.en(self.inicio(cita)):
            resp = self.client.post(f"{BASE}/citas/{cita.pk}/iniciar-sesion/")
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.json()["codigo"], "ALERTA_ROJA_ACTIVA")
        cita.refresh_from_db()
        self.assertEqual(cita.estado_cita, K.CITA_CONFIRMADA)

    def test_alerta_posterior_bloquea_acceso_publico(self):
        cita = self.preparar_sala()
        enlace = services.enlace_de_cita(cita.pk)
        token = tokens.firmar_acceso(cita.pk, enlace.token_sesion_hash)
        self.crear_pretriaje(alerta_roja=True)
        with self.en(self.inicio(cita)):
            resp = APIClient().get(f"{BASE}/acceso-publico/{token}/")
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.json()["codigo"], "ALERTA_ROJA_ACTIVA")

    def test_signal_no_crea_sala_con_alerta_roja(self):
        self.crear_pretriaje(alerta_roja=True)
        cita = self.crear_cita(estado=K.CITA_PENDIENTE)
        with self.captureOnCommitCallbacks(execute=True):
            cita.estado_cita = K.CITA_CONFIRMADA
            cita.save()
        self.assertFalse(EnlaceVideoconferencia.objects.filter(cita=cita).exists())


# ═════════════════════ Consentimiento ═════════════════════
class ConsentimientoTests(TelemedicinaBase):
    def test_sin_consentimiento_no_inicia(self):
        cita = self.crear_cita()
        services.aprovisionar_sala(cita)
        self.como_especialista()
        with self.en(self.inicio(cita)):
            resp = self.client.post(f"{BASE}/citas/{cita.pk}/iniciar-sesion/")
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.json()["codigo"], "SIN_CONSENTIMIENTO_TELECONSULTA")

    def test_consentimiento_general_cubre_atencion_remota(self):
        cita = self.crear_cita()
        self.dar_consentimiento("GENERAL")
        services.aprovisionar_sala(cita)
        self.como_especialista()
        with self.en(self.inicio(cita)):
            resp = self.client.post(f"{BASE}/citas/{cita.pk}/iniciar-sesion/")
        self.assertEqual(resp.status_code, 200)


# ═════════════════════ Ventana horaria [-15, +30] (ILA-0049) ═════════════════════
class VentanaHorariaTests(TelemedicinaBase):
    def test_limites_de_la_ventana(self):
        cita = self.crear_cita()
        inicio, fin = self.inicio(cita), self.inicio(cita) + timedelta(minutes=30)
        casos = [
            (inicio - timedelta(minutes=15, seconds=1), False),
            (inicio - timedelta(minutes=15), True),
            (inicio, True),
            (fin + timedelta(minutes=30), True),
            (fin + timedelta(minutes=30, seconds=1), False),
        ]
        for momento, esperado in casos:
            with self.subTest(momento=momento):
                self.assertEqual(rules.estado_ventana(cita, momento)["abierta"], esperado)

    def test_iniciar_fuera_de_ventana_403(self):
        cita = self.preparar_sala()
        self.como_especialista()
        with self.en(self.inicio(cita) - timedelta(minutes=16)):
            resp = self.client.post(f"{BASE}/citas/{cita.pk}/iniciar-sesion/")
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(resp.json()["codigo"], "FUERA_DE_VENTANA")

    def test_iniciar_en_el_limite_registra_inicio_real_y_transiciona(self):
        cita = self.preparar_sala()
        momento = self.inicio(cita) - timedelta(minutes=15)
        self.como_especialista()
        with self.en(momento):
            resp = self.client.post(f"{BASE}/citas/{cita.pk}/iniciar-sesion/")
        self.assertEqual(resp.status_code, 200)
        cita.refresh_from_db()
        self.assertEqual(cita.estado_cita, K.CITA_EN_ATENCION)
        self.assertEqual(services.enlace_de_cita(cita.pk).inicio_real, momento)
        historial = HistorialCita.objects.get(cita=cita)
        self.assertEqual(
            (historial.estado_anterior, historial.estado_nuevo, historial.usuario_modifico_id),
            (K.CITA_CONFIRMADA, K.CITA_EN_ATENCION, self.usr_esp.pk),
        )

    def test_iniciar_es_idempotente(self):
        cita = self.preparar_sala()
        self.como_especialista()
        with self.en(self.inicio(cita)):
            self.client.post(f"{BASE}/citas/{cita.pk}/iniciar-sesion/")
            resp = self.client.post(f"{BASE}/citas/{cita.pk}/iniciar-sesion/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(HistorialCita.objects.filter(cita=cita).count(), 1)

    def test_despues_de_la_ventana_no_se_puede_iniciar(self):
        cita = self.preparar_sala()
        self.como_especialista()
        with self.en(self.inicio(cita) + timedelta(minutes=61)):
            resp = self.client.post(f"{BASE}/citas/{cita.pk}/iniciar-sesion/")
        self.assertEqual(resp.status_code, 403)

    def test_finalizar_registra_fin_real_y_duracion(self):
        cita = self.preparar_sala()
        self.como_especialista()
        with self.en(self.inicio(cita)):
            self.client.post(f"{BASE}/citas/{cita.pk}/iniciar-sesion/")
        with self.en(self.inicio(cita) + timedelta(minutes=25)):
            resp = self.client.post(f"{BASE}/citas/{cita.pk}/finalizar-sesion/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["duracion_min"], 25)
        self.assertTrue(resp.json()["habilita_evolucion"])
        with self.en(self.inicio(cita) + timedelta(minutes=26)):
            again = self.client.post(f"{BASE}/citas/{cita.pk}/finalizar-sesion/")
        self.assertEqual(again.status_code, 409)

    def test_finalizar_sin_iniciar_409(self):
        cita = self.preparar_sala()
        self.como_especialista()
        resp = self.client.post(f"{BASE}/citas/{cita.pk}/finalizar-sesion/")
        self.assertEqual(resp.status_code, 409)

    def test_apoderado_entra_por_token_solo_dentro_de_la_ventana(self):
        cita = self.preparar_sala()
        token = tokens.firmar_acceso(cita.pk, services.enlace_de_cita(cita.pk).token_sesion_hash)
        publico = APIClient()
        with self.en(self.inicio(cita) - timedelta(minutes=20)):
            self.assertEqual(publico.get(f"{BASE}/acceso-publico/{token}/").status_code, 403)
        with self.en(self.inicio(cita) - timedelta(minutes=10)):
            resp = publico.get(f"{BASE}/acceso-publico/{token}/")
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json()["redirect_url"].startswith("https://meet.jit.si/NexoVitalis360-"))


# ═════════════════════ Aprovisionamiento / Sandbox / Contingencia ═════════════════════
class AprovisionamientoTests(TelemedicinaBase):
    def test_sandbox_genera_sala_pin_y_token(self):
        cita = self.crear_cita()
        enlace = services.aprovisionar_sala(cita)
        self.assertEqual(enlace.estado_aprovisionamiento, K.APROV_LISTO)
        self.assertRegex(enlace.pin_acceso, r"^\d{6}$")
        self.assertTrue(enlace.url_enlace_meet.startswith("https://meet.jit.si/NexoVitalis360-"))
        self.assertTrue(enlace.codigo_sala.startswith("NexoVitalis360-"))
        self.assertEqual(len(enlace.token_sesion_hash), 64)

    def test_aprovisionar_es_idempotente(self):
        cita = self.crear_cita()
        a = services.aprovisionar_sala(cita)
        b = services.aprovisionar_sala(cita)
        self.assertEqual((a.pk, a.codigo_sala), (b.pk, b.codigo_sala))
        self.assertEqual(EnlaceVideoconferencia.objects.filter(cita=cita).count(), 1)

    def test_cita_no_virtual_rechazada(self):
        cita = self.crear_cita(modalidad="PRESENCIAL")
        self.como_especialista()
        resp = self.client.post(f"{BASE}/citas/{cita.pk}/aprovisionar-sala/")
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()["codigo"], "CITA_NO_VIRTUAL")

    def test_signal_aprovisiona_al_confirmar_cita_virtual(self):
        cita = self.crear_cita(estado=K.CITA_PENDIENTE)
        with self.captureOnCommitCallbacks(execute=True):
            cita.estado_cita = K.CITA_CONFIRMADA
            cita.save()
        self.assertEqual(
            services.enlace_de_cita(cita.pk).estado_aprovisionamiento, K.APROV_LISTO
        )

    def test_regenerar_invalida_token_anterior_y_audita(self):
        cita = self.preparar_sala()
        enlace = services.enlace_de_cita(cita.pk)
        token_viejo = tokens.firmar_acceso(cita.pk, enlace.token_sesion_hash)
        codigo_viejo = enlace.codigo_sala

        self.como_especialista()
        resp = self.client.post(
            f"{BASE}/citas/{cita.pk}/regenerar-enlace/", {"motivo": "Caída técnica de la sala"}, format="json"
        )
        self.assertEqual(resp.status_code, 200)
        nuevo = services.enlace_de_cita(cita.pk)
        self.assertNotEqual(nuevo.codigo_sala, codigo_viejo)
        self.assertEqual(nuevo.regenerado_veces, 1)

        with self.en(self.inicio(cita)):
            viejo = APIClient().get(f"{BASE}/acceso-publico/{token_viejo}/")
        self.assertEqual(viejo.status_code, 403)
        self.assertEqual(viejo.json()["codigo"], "TOKEN_INVALIDO")

        self.assertTrue(
            AuditoriaLog.objects.filter(
                entidad_auditada="TB_ENLACES_VIDEOCONFERENCIA",
                id_registro_afectado=nuevo.pk,
                payload_after__evento="ENLACE_REGENERADO_CONTINGENCIA",
            ).exists()
        )

    def test_regenerar_exige_motivo(self):
        cita = self.preparar_sala()
        self.como_especialista()
        resp = self.client.post(f"{BASE}/citas/{cita.pk}/regenerar-enlace/", {"motivo": "x"}, format="json")
        self.assertEqual(resp.status_code, 400)

    def test_secretaria_no_puede_regenerar(self):
        cita = self.preparar_sala()
        self.client.force_authenticate(user=crear_usuario(K.ROL_SECRETARIA))
        resp = self.client.post(
            f"{BASE}/citas/{cita.pk}/regenerar-enlace/", {"motivo": "Caída técnica de la sala"}, format="json"
        )
        self.assertEqual(resp.status_code, 403)

    def test_especialista_ajeno_no_ve_la_cita(self):
        cita = self.preparar_sala()
        otra = crear_persona()
        Especialista.objects.create(
            persona=otra, especialidad=self.especialidad, tarifa_base_consulta=80, porcentaje_honorario=40
        )
        self.client.force_authenticate(user=crear_usuario(K.ROL_ESPECIALISTA, otra))
        self.assertEqual(self.client.get(f"{BASE}/citas/{cita.pk}/detalle-sala/").status_code, 404)

    def test_fallo_transitorio_no_revierte_cita_y_encola_reintento(self):
        cita = self.crear_cita()
        with mock.patch.object(services, "TELEMEDICINA_SANDBOX", False), mock.patch.object(
            services.GoogleMeetService, "_crear_sala_oauth2",
            side_effect=services.ProveedorTransitorioError("HTTP 503"),
        ), mock.patch.object(services, "_encolar_reintento") as encolar:
            enlace = services.aprovisionar_sala(cita)
        self.assertEqual(enlace.estado_aprovisionamiento, K.APROV_PENDIENTE)
        self.assertEqual(enlace.intentos_aprovisionamiento, 1)
        encolar.assert_called_once()
        cita.refresh_from_db()
        self.assertEqual(cita.estado_cita, K.CITA_CONFIRMADA)

    def test_quinto_fallo_transitorio_marca_fallido(self):
        cita = self.crear_cita()
        enlace = EnlaceVideoconferencia.objects.create(
            cita=cita, estado_aprovisionamiento=K.APROV_PENDIENTE,
            intentos_aprovisionamiento=K.MAX_INTENTOS_PROVISION - 1,
        )
        with mock.patch.object(services, "TELEMEDICINA_SANDBOX", False), mock.patch.object(
            services.GoogleMeetService, "_crear_sala_oauth2",
            side_effect=services.ProveedorTransitorioError("timeout"),
        ):
            with self.assertRaises(services.ProveedorTransitorioError):
                services.intentar_aprovisionamiento(cita)
        enlace.refresh_from_db()
        self.assertEqual(enlace.estado_aprovisionamiento, K.APROV_FALLIDO)
        self.assertEqual(enlace.intentos_aprovisionamiento, K.MAX_INTENTOS_PROVISION)

    def test_backoff_exponencial(self):
        self.assertEqual([services.calcular_espera(i) for i in (1, 2, 3, 4)], [30, 60, 120, 240])


# ═════════════════════ Encuestas (EDU-0036) ═════════════════════
class EncuestaTests(TelemedicinaBase):
    def crear_encuesta(self):
        cita = self.crear_cita(estado=K.CITA_ATENDIDA)
        encuesta, _ = services.programar_encuesta(cita.pk)
        return cita, encuesta, tokens.firmar_encuesta(encuesta.pk)

    def responder(self, token, a=5, p=5, comentario=""):
        return APIClient().post(
            f"{BASE}/encuestas/responder/{token}/",
            {"puntuacion_atencion": a, "puntuacion_plataforma": p, "comentario": comentario},
            format="json",
        )

    def test_unicidad_1_a_1_por_cita(self):
        cita, encuesta, _ = self.crear_encuesta()
        with self.assertRaises(IntegrityError), transaction.atomic():
            EncuestaSatisfaccion.objects.create(
                cita=cita, paciente=self.paciente, apoderado=self.apoderado, especialista=self.especialista
            )

    def test_programar_encuesta_es_idempotente_y_notifica_por_canal(self):
        cita = self.crear_cita(estado=K.CITA_ATENDIDA)
        _, creada1 = services.programar_encuesta(cita.pk)
        _, creada2 = services.programar_encuesta(cita.pk)
        self.assertEqual((creada1, creada2), (True, False))
        self.assertEqual(EncuestaSatisfaccion.objects.filter(cita=cita).count(), 1)
        notifs = NotificacionCita.objects.filter(cita=cita, tipo_evento=K.TIPO_EVENTO_ENCUESTA)
        self.assertEqual(set(notifs.values_list("canal", flat=True)), {"WHATSAPP", "EMAIL"})

    def test_no_se_programa_si_la_cita_no_esta_atendida(self):
        cita = self.crear_cita(estado=K.CITA_CONFIRMADA)
        self.assertEqual(services.programar_encuesta(cita.pk), (None, False))

    def test_signal_encola_encuesta_al_pasar_a_atendida(self):
        cita = self.crear_cita(estado=K.CITA_EN_ATENCION)
        with mock.patch("apps.telemedicina.signals.programar_encuesta_task") as tarea:
            with self.captureOnCommitCallbacks(execute=True):
                cita.estado_cita = K.CITA_ATENDIDA
                cita.save()
        tarea.delay.assert_called_once_with(str(cita.pk))

    def test_validar_token_no_expone_datos_del_paciente(self):
        _, _, token = self.crear_encuesta()
        resp = APIClient().get(f"{BASE}/encuestas/validar-token/{token}/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(set(resp.json()), {"valida", "especialidad", "fecha_atencion", "especialista", "vence_en"})

    def test_responder_una_sola_vez(self):
        _, encuesta, token = self.crear_encuesta()
        self.assertEqual(self.responder(token, 4, 5, "Muy bien").status_code, 201)
        encuesta.refresh_from_db()
        self.assertEqual((encuesta.puntuacion_atencion, encuesta.puntuacion_plataforma), (4, 5))
        self.assertIsNotNone(encuesta.fecha_respuesta)
        segundo = self.responder(token, 1, 1)
        self.assertEqual(segundo.status_code, 409)
        self.assertEqual(segundo.json()["codigo"], "ENCUESTA_YA_RESPONDIDA")
        encuesta.refresh_from_db()
        self.assertEqual(encuesta.puntuacion_atencion, 4)
        self.assertEqual(APIClient().get(f"{BASE}/encuestas/validar-token/{token}/").status_code, 409)

    def test_encuesta_respondida_es_inmutable_en_el_modelo(self):
        _, encuesta, token = self.crear_encuesta()
        self.responder(token)
        encuesta.refresh_from_db()
        encuesta.comentario = "editado"
        with self.assertRaises(EncuestaInmutableError):
            encuesta.save()

    def test_token_vence_a_las_72_horas(self):
        _, encuesta, token = self.crear_encuesta()
        encuesta.fecha_envio = timezone.now() - timedelta(hours=73)
        encuesta.save()
        resp = APIClient().get(f"{BASE}/encuestas/validar-token/{token}/")
        self.assertEqual(resp.status_code, 410)
        self.assertEqual(self.responder(token).status_code, 410)

    def test_token_manipulado_403(self):
        self.assertEqual(APIClient().get(f"{BASE}/encuestas/validar-token/abc.def/").status_code, 403)

    def test_puntuaciones_y_comentario_validados(self):
        _, _, token = self.crear_encuesta()
        self.assertEqual(self.responder(token, 0, 5).status_code, 400)
        self.assertEqual(self.responder(token, 5, 6).status_code, 400)
        self.assertEqual(self.responder(token, 5, 5, "x" * 1001).status_code, 400)

    def test_baja_calificacion_notifica_a_administradores(self):
        gerente = crear_usuario(K.ROL_GERENTE, nivel=100)
        admin_med = crear_usuario(K.ROL_ADMIN_MEDICINA, nivel=80)
        crear_usuario(K.ROL_ADMIN_NUTRICION, nivel=80)  # otra área: no debe recibir
        cita, encuesta, token = self.crear_encuesta()
        self.assertEqual(self.responder(token, 2, 5).status_code, 201)
        encuesta.refresh_from_db()
        self.assertTrue(encuesta.alerta_calidad)
        destinatarios = set(
            NotificacionCita.objects.filter(cita=cita, tipo_evento=K.TIPO_EVENTO_ALERTA_CALIDAD)
            .values_list("destinatario", flat=True)
        )
        self.assertEqual(destinatarios, {gerente.email, admin_med.email})

    def test_baja_calificacion_de_plataforma_tambien_alerta(self):
        crear_usuario(K.ROL_GERENTE, nivel=100)
        cita, encuesta, token = self.crear_encuesta()
        self.responder(token, 5, 1)
        encuesta.refresh_from_db()
        self.assertTrue(encuesta.alerta_calidad)

    def test_calificacion_alta_no_alerta(self):
        crear_usuario(K.ROL_GERENTE, nivel=100)
        cita, encuesta, token = self.crear_encuesta()
        self.responder(token, 3, 4)
        encuesta.refresh_from_db()
        self.assertFalse(encuesta.alerta_calidad)
        self.assertFalse(
            NotificacionCita.objects.filter(cita=cita, tipo_evento=K.TIPO_EVENTO_ALERTA_CALIDAD).exists()
        )

    def test_metricas_para_gerente(self):
        gerente = crear_usuario(K.ROL_GERENTE, nivel=100)
        _, _, token1 = self.crear_encuesta()
        cita2 = self.crear_cita(hora=11, estado=K.CITA_ATENDIDA)
        enc2, _ = services.programar_encuesta(cita2.pk)
        self.crear_cita(hora=12, estado=K.CITA_ATENDIDA)  # sin encuesta programada aún
        self.responder(token1, 5, 4, "Excelente")
        self.responder(tokens.firmar_encuesta(enc2.pk), 1, 3, "Demoró el inicio")

        self.client.force_authenticate(user=gerente)
        resp = self.client.get(f"{BASE}/encuestas/metricas/")
        self.assertEqual(resp.status_code, 200)
        kpis = resp.json()["kpis"]
        self.assertEqual(kpis["csat_atencion"], 3.0)
        self.assertEqual(kpis["csat_plataforma"], 3.5)
        self.assertEqual(kpis["encuestas_enviadas"], 2)
        self.assertEqual(kpis["tasa_respuesta_pct"], 100.0)
        self.assertEqual(kpis["alertas_calidad"], 1)
        alertas = self.client.get(f"{BASE}/encuestas/metricas/?solo_alertas=true").json()
        self.assertEqual(alertas["comentarios"]["total"], 1)
        self.assertTrue(alertas["comentarios"]["resultados"][0]["alerta_calidad"])

    def test_metricas_denegadas_a_especialista(self):
        self.como_especialista()
        self.assertEqual(self.client.get(f"{BASE}/encuestas/metricas/").status_code, 403)

    def test_metricas_requieren_autenticacion(self):
        self.assertEqual(APIClient().get(f"{BASE}/encuestas/metricas/").status_code, 401)
