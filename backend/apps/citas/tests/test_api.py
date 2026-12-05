import threading

from django.test import TestCase
from rest_framework.test import APIClient

from apps.citas import constants as C
from apps.citas.models import Cita

from .base import CitasTestMixin, CitasTransactionTestCase, ejecutar_en_hilo
from .factories import (
    crear_cita_directa,
    crear_especialidad,
    crear_especialista,
    crear_paciente_habilitado,
    crear_usuario,
    horario_unico,
)

E = C.EstadoCita
BASE = "/api/v1/citas"


def ids(response):
    return {r["id_cita"] for r in response.data["results"]}


class ApiRbacTests(CitasTestMixin, TestCase):
    """Aislamiento por especialista / área / apoderado y permisos por acción."""

    def setUp(self):
        super().setUp()
        self.api = APIClient()

        # Medicina: especialista A (de la base) y B
        self.esp_a = self.especialista
        self.esp_b = crear_especialista(self.especialidad)
        self.pac_b, self.apo_b = crear_paciente_habilitado()
        # Psicología
        self.esp_psi = crear_especialista(crear_especialidad(C.AreaClinica.PSICOLOGIA))
        self.pac_c, _ = crear_paciente_habilitado()

        self.cita_a = crear_cita_directa(
            paciente=self.paciente, especialista=self.esp_a, horario=horario_unico(self.esp_a)
        )
        self.cita_b = crear_cita_directa(
            paciente=self.pac_b, especialista=self.esp_b, horario=horario_unico(self.esp_b)
        )
        self.cita_psi = crear_cita_directa(
            paciente=self.pac_c, especialista=self.esp_psi, horario=horario_unico(self.esp_psi)
        )

        self.user_a = crear_usuario(C.ROL_ESPECIALISTA, persona=self.esp_a.persona)
        self.user_b = crear_usuario(C.ROL_ESPECIALISTA, persona=self.esp_b.persona)
        self.user_apo = crear_usuario(C.ROL_APODERADO, persona=self.apoderado.persona)
        self.user_apo_b = crear_usuario(C.ROL_APODERADO, persona=self.apo_b.persona)
        self.admin_med = crear_usuario(C.ROL_ADMIN_MEDICINA)
        self.admin_psi = crear_usuario(C.ROL_ADMIN_PSICOLOGIA)

    def como(self, usuario):
        self.api.force_authenticate(user=usuario)
        return self.api

    # ───────── lectura ─────────
    def test_sin_autenticar_no_accede(self):
        anonimo = APIClient()
        self.assertIn(anonimo.get(f"{BASE}/reservas/").status_code, (401, 403))

    def test_gerente_ve_todas_las_citas(self):
        r = self.como(self.admin).get(f"{BASE}/reservas/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(ids(r), {str(self.cita_a.pk), str(self.cita_b.pk), str(self.cita_psi.pk)})

    def test_especialista_solo_ve_su_agenda(self):
        r = self.como(self.user_a).get(f"{BASE}/reservas/")
        self.assertEqual(ids(r), {str(self.cita_a.pk)})

    def test_especialista_no_ve_detalle_de_otro(self):
        r = self.como(self.user_a).get(f"{BASE}/reservas/{self.cita_b.pk}/")
        self.assertEqual(r.status_code, 404)

    def test_apoderado_solo_ve_citas_de_su_hijo(self):
        r = self.como(self.user_apo).get(f"{BASE}/reservas/")
        self.assertEqual(ids(r), {str(self.cita_a.pk)})
        r = self.como(self.user_apo).get(f"{BASE}/reservas/{self.cita_b.pk}/")
        self.assertEqual(r.status_code, 404)

    def test_admin_de_area_solo_ve_su_area(self):
        r = self.como(self.admin_med).get(f"{BASE}/reservas/")
        self.assertEqual(ids(r), {str(self.cita_a.pk), str(self.cita_b.pk)})
        r = self.como(self.admin_psi).get(f"{BASE}/reservas/")
        self.assertEqual(ids(r), {str(self.cita_psi.pk)})

    def test_especialista_solo_ve_sus_horarios(self):
        r = self.como(self.user_a).get(f"{BASE}/horarios/")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["results"])
        self.assertEqual({h["id_especialista"] for h in r.data["results"]}, {str(self.esp_a.pk)})

    def test_detalle_incluye_historial(self):
        r = self.como(self.admin).get(f"{BASE}/reservas/{self.cita_a.pk}/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("historial", r.data)
        self.assertIn("enlace", r.data)

    # ───────── transiciones ─────────
    def test_especialista_puede_iniciar_atencion_en_su_cita(self):
        r = self.como(self.user_a).post(
            f"{BASE}/reservas/{self.cita_a.pk}/transicionar-estado/",
            {"estado_nuevo": E.EN_ATENCION}, format="json",
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["estado_cita"], E.EN_ATENCION)
        self.assertEqual(r.data["historial"][-1]["estado_nuevo"], E.EN_ATENCION)

    def test_especialista_no_puede_cancelar(self):
        r = self.como(self.user_a).post(
            f"{BASE}/reservas/{self.cita_a.pk}/transicionar-estado/",
            {"estado_nuevo": E.CANCELADA, "motivo_cambio": "x"}, format="json",
        )
        self.assertEqual(r.status_code, 403)

    def test_especialista_no_transiciona_citas_ajenas(self):
        r = self.como(self.user_a).post(
            f"{BASE}/reservas/{self.cita_b.pk}/transicionar-estado/",
            {"estado_nuevo": E.EN_ATENCION}, format="json",
        )
        self.assertEqual(r.status_code, 404)

    def test_apoderado_puede_cancelar_con_motivo(self):
        r = self.como(self.user_apo).post(
            f"{BASE}/reservas/{self.cita_a.pk}/transicionar-estado/",
            {"estado_nuevo": E.CANCELADA, "motivo_cambio": "No podremos asistir"}, format="json",
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["estado_cita"], E.CANCELADA)

    def test_cancelar_sin_motivo_devuelve_422(self):
        r = self.como(self.user_apo).post(
            f"{BASE}/reservas/{self.cita_a.pk}/transicionar-estado/",
            {"estado_nuevo": E.CANCELADA}, format="json",
        )
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.data["codigo"], "MOTIVO_OBLIGATORIO")

    def test_apoderado_no_puede_confirmar(self):
        r = self.como(self.user_apo).post(
            f"{BASE}/reservas/{self.cita_a.pk}/transicionar-estado/",
            {"estado_nuevo": E.EN_ATENCION}, format="json",
        )
        self.assertEqual(r.status_code, 403)

    def test_transicion_invalida_devuelve_409(self):
        cita = crear_cita_directa(
            paciente=self.paciente, especialista=self.esp_a, horario=horario_unico(self.esp_a),
            estado=E.ATENDIDA,
        )
        r = self.como(self.admin).post(
            f"{BASE}/reservas/{cita.pk}/transicionar-estado/",
            {"estado_nuevo": E.CANCELADA, "motivo_cambio": "x"}, format="json",
        )
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data["codigo"], "TRANSICION_INVALIDA")

    def test_transicionar_a_reprogramada_redirige_al_endpoint_correcto(self):
        r = self.como(self.admin).post(
            f"{BASE}/reservas/{self.cita_a.pk}/transicionar-estado/",
            {"estado_nuevo": E.REPROGRAMADA}, format="json",
        )
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.data["codigo"], "USAR_REPROGRAMAR")

    # ───────── reprogramar ─────────
    def test_admin_reprograma_con_mas_de_24h(self):
        nuevo = horario_unico(self.esp_a)
        r = self.como(self.admin).post(
            f"{BASE}/reservas/{self.cita_a.pk}/reprogramar/",
            {"id_nuevo_horario": str(nuevo.pk), "motivo_cambio": "Cambio solicitado"}, format="json",
        )
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.data["id_cita_origen"], str(self.cita_a.pk))
        self.assertEqual(r.data["id_horario"], str(nuevo.pk))
        self.cita_a.refresh_from_db()
        self.assertEqual(self.cita_a.estado_cita, E.REPROGRAMADA)

    def test_especialista_no_puede_reprogramar(self):
        nuevo = horario_unico(self.esp_a)
        r = self.como(self.user_a).post(
            f"{BASE}/reservas/{self.cita_a.pk}/reprogramar/",
            {"id_nuevo_horario": str(nuevo.pk), "motivo_cambio": "Cambio solicitado"}, format="json",
        )
        self.assertEqual(r.status_code, 403)

    # ───────── reservar / precondiciones ─────────
    def _payload(self, paciente, horario, **extra):
        datos = {
            "id_paciente": str(paciente.pk),
            "id_horario": str(horario.pk),
            "modalidad": "PRESENCIAL",
            "motivo_consulta": "Control pediátrico",
        }
        datos.update(extra)
        return datos

    def test_apoderado_reserva_para_su_hijo(self):
        r = self.como(self.user_apo).post(
            f"{BASE}/reservas/", self._payload(self.paciente, self.horario), format="json"
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["estado_cita"], E.PENDIENTE)

    def test_apoderado_no_reserva_para_paciente_ajeno(self):
        r = self.como(self.user_apo).post(
            f"{BASE}/reservas/", self._payload(self.pac_b, self.horario), format="json"
        )
        self.assertEqual(r.status_code, 403)
        self.assertFalse(Cita.objects.filter(horario=self.horario).exists())

    def test_alerta_roja_virtual_devuelve_422(self):
        p, _ = crear_paciente_habilitado(alerta_roja=True, consentimiento_teleconsulta=True)
        r = self.como(self.admin).post(
            f"{BASE}/reservas/", self._payload(p, self.horario, modalidad="VIRTUAL"), format="json"
        )
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.data["codigo"], "ALERTA_ROJA_MODALIDAD")

    def test_domicilio_sin_direccion_devuelve_400(self):
        r = self.como(self.admin).post(
            f"{BASE}/reservas/", self._payload(self.paciente, self.horario, modalidad="DOMICILIO"),
            format="json",
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("direccion_domicilio", r.data)

    def test_validar_precondiciones_devuelve_semaforo(self):
        p, _ = crear_paciente_habilitado(apoderado_vinculado=False)
        r = self.como(self.admin).post(
            f"{BASE}/reservas/validar-precondiciones/",
            {"id_paciente": str(p.pk), "id_horario": str(self.horario.pk), "modalidad": "PRESENCIAL"},
            format="json",
        )
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.data["ok"])
        self.assertIn("SIN_APODERADO", [v["codigo"] for v in r.data["verificaciones"] if not v["ok"]])

    # ───────── horarios / especialistas ─────────
    def test_apoderado_obtiene_y_libera_lock_temporal(self):
        r = self.como(self.user_apo).post(f"{BASE}/horarios/{self.horario.pk}/lock-temporal/")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(595 <= r.data["ttl_segundos"] <= 600)

        r = self.como(self.user_apo_b).post(f"{BASE}/horarios/{self.horario.pk}/lock-temporal/")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data["codigo"], "HORARIO_LOCK_AJENO")

        r = self.como(self.user_apo).delete(f"{BASE}/horarios/{self.horario.pk}/lock-temporal/")
        self.assertEqual(r.status_code, 204)
        self.horario.refresh_from_db()
        self.assertEqual(self.horario.estado_slot, C.EstadoSlot.LIBRE)

    def test_solo_administrativos_generan_lote_y_bloquean(self):
        cuerpo = {
            "id_especialista": str(self.esp_a.pk),
            "fecha_inicio": "2030-01-07",
            "fecha_fin": "2030-01-13",
            "dias_semana": ["LUN"],
            "hora_inicio_jornada": "08:00",
            "hora_fin_jornada": "10:00",
            "duracion_bloque_min": 30,
        }
        self.assertEqual(
            self.como(self.user_a).post(f"{BASE}/horarios/generar-lote/", cuerpo, format="json").status_code, 403
        )
        r = self.como(self.admin_med).post(f"{BASE}/horarios/generar-lote/", cuerpo, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["total_creados"], 4)

        r = self.como(self.user_a).patch(
            f"{BASE}/horarios/{self.horario.pk}/bloquear/", {"bloquear": True}, format="json"
        )
        self.assertEqual(r.status_code, 403)

    def test_admin_de_otra_area_no_gestiona_horarios_ajenos(self):
        cuerpo = {
            "id_especialista": str(self.esp_a.pk),
            "fecha_inicio": "2030-01-07",
            "fecha_fin": "2030-01-07",
            "dias_semana": ["LUN"],
            "hora_inicio_jornada": "08:00",
            "hora_fin_jornada": "09:00",
            "duracion_bloque_min": 30,
        }
        r = self.como(self.admin_psi).post(f"{BASE}/horarios/generar-lote/", cuerpo, format="json")
        self.assertEqual(r.status_code, 403)

    def test_apoderado_no_crea_especialidades_ni_especialistas(self):
        r = self.como(self.user_apo).post(
            f"{BASE}/especialidades/", {"nombre": "X", "area_clinica": "MEDICINA"}, format="json"
        )
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.como(self.user_apo).get(f"{BASE}/especialidades/").status_code, 200)

    def test_listado_de_citas_pagina_a_25(self):
        for _ in range(27):
            crear_cita_directa(
                paciente=self.paciente, especialista=self.esp_a, horario=horario_unico(self.esp_a)
            )
        r = self.como(self.admin).get(f"{BASE}/reservas/", {"page_size": 100})
        self.assertEqual(r.status_code, 200)
        self.assertLessEqual(len(r.data["results"]), 25)


class ApiConcurrenciaTests(CitasTransactionTestCase):
    """HTTP 409 bajo concurrencia real contra PostgreSQL."""

    def _post(self, usuario, paciente, horario):
        api = APIClient()
        api.force_authenticate(user=usuario)
        return api.post(
            f"{BASE}/reservas/",
            {
                "id_paciente": str(paciente.pk),
                "id_horario": str(horario.pk),
                "modalidad": "PRESENCIAL",
                "motivo_consulta": "Control pediátrico",
            },
            format="json",
        )

    def test_segunda_reserva_sobre_franja_ocupada_devuelve_409(self):
        p2, _ = crear_paciente_habilitado()
        otro = crear_usuario(C.ROL_GERENTE)
        r1 = self._post(self.admin, self.paciente, self.horario)
        self.assertEqual(r1.status_code, 201, r1.data)
        r2 = self._post(otro, p2, self.horario)
        self.assertEqual(r2.status_code, 409)
        self.assertEqual(r2.data["codigo"], "HORARIO_NO_DISPONIBLE")
        self.assertEqual(Cita.objects.filter(horario=self.horario).count(), 1)

    def test_post_simultaneos_producen_un_201_y_el_resto_409(self):
        n = 5
        participantes = [(crear_usuario(C.ROL_GERENTE), crear_paciente_habilitado()[0]) for _ in range(n)]
        barrera = threading.Barrier(n)

        def intento(usuario, paciente):
            def _f():
                barrera.wait(timeout=15)
                return self._post(usuario, paciente, self.horario).status_code

            return _f

        hilos = [ejecutar_en_hilo(intento(u, p)) for u, p in participantes]
        for hilo, _ in hilos:
            hilo.join(timeout=60)

        codigos = sorted(r.get("ok") for _, r in hilos if "ok" in r)
        errores = [r["exc"] for _, r in hilos if "exc" in r]
        self.assertFalse(errores, errores)
        self.assertEqual(codigos, [201] + [409] * (n - 1))
        self.assertEqual(Cita.objects.filter(horario=self.horario).count(), 1)
