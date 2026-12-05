import itertools
from decimal import Decimal
from uuid import uuid4

from django.test import TestCase
from rest_framework.exceptions import NotFound
from rest_framework.test import APIClient

from apps.citas import constants as C
from apps.citas import services
from apps.citas.models import Especialidad, Especialista
from apps.core.models import AuditoriaLog, Persona

from .base import CitasTestMixin
from .factories import (
    crear_cita_directa,
    crear_especialidad,
    crear_especialista,
    crear_persona,
    crear_usuario,
    horario_unico,
)

BASE = "/api/v1/citas"
_seq = itertools.count(1)


def _ops(entidad, pk):
    return list(
        AuditoriaLog.objects.filter(entidad_auditada=entidad, id_registro_afectado=pk)
        .order_by("id_auditoria")
        .values_list("operacion", flat=True)
    )


class _Api(CitasTestMixin):
    def setUp(self):
        super().setUp()
        self.api = APIClient()
        self.especialidad_psi = crear_especialidad(C.AreaClinica.PSICOLOGIA)
        self.esp_b = crear_especialista(self.especialidad)  # medicina
        self.esp_psi = crear_especialista(self.especialidad_psi)  # psicología
        self.admin_med = crear_usuario(C.ROL_ADMIN_MEDICINA)
        self.admin_psi = crear_usuario(C.ROL_ADMIN_PSICOLOGIA)
        self.user_esp = crear_usuario(C.ROL_ESPECIALISTA, persona=self.especialista.persona)
        self.user_apo = crear_usuario(C.ROL_APODERADO, persona=self.apoderado.persona)

    def como(self, usuario):
        self.api.force_authenticate(user=usuario)
        return self.api

    def payload_nuevo(self, **extra):
        n = next(_seq)
        datos = {
            "persona": {
                "tipo_documento": "DNI",
                "nro_documento": f"5{n:07d}",
                "nombres": "Lucía",
                "apellidos": "Paredes",
                "email": f"lucia{n}@nexovitalis.test",
            },
            "id_especialidad": str(self.especialidad.pk),
            "nro_colegiatura_cmp": f"CMPN{n:06d}",
            "rne_subespecialidad": "RNE-1",
            "tarifa_base_consulta": "120.00",
            "porcentaje_honorario": "55.50",
        }
        datos.update(extra)
        return datos


# ═════════════════════════ Especialidades ═════════════════════════
class EspecialidadesApiTests(_Api, TestCase):
    def test_lista_sin_paginar_y_ordenada(self):
        crear_especialidad(nombre="Zeta")
        crear_especialidad(nombre="Alfa")
        r = self.como(self.user_apo).get(f"{BASE}/especialidades/")
        self.assertEqual(r.status_code, 200)
        nombres = [e["nombre"] for e in r.data]
        self.assertLess(nombres.index("Alfa"), nombres.index("Zeta"))
        self.assertIn("id_especialidad", r.data[0])

    def test_gerente_crea_y_se_audita(self):
        r = self.como(self.admin).post(
            f"{BASE}/especialidades/",
            {"nombre": "Neuropediatría", "area_clinica": "MEDICINA", "duracion_default_min": 45},
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["duracion_default_min"], 45)
        self.assertEqual(_ops("TB_ESPECIALIDADES", r.data["id_especialidad"]), ["INSERT"])

    def test_nombre_duplicado_y_area_invalida(self):
        r = self.como(self.admin).post(
            f"{BASE}/especialidades/",
            {"nombre": self.especialidad.nombre, "area_clinica": "MEDICINA"},
            format="json",
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("nombre", r.data)
        r = self.como(self.admin).post(
            f"{BASE}/especialidades/", {"nombre": "X", "area_clinica": "ASTROLOGIA"}, format="json"
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("area_clinica", r.data)

    def test_admin_de_area_solo_crea_en_su_area(self):
        r = self.como(self.admin_med).post(
            f"{BASE}/especialidades/", {"nombre": "Pediatría general", "area_clinica": "MEDICINA"}, format="json"
        )
        self.assertEqual(r.status_code, 201, r.data)
        r = self.como(self.admin_med).post(
            f"{BASE}/especialidades/", {"nombre": "Psicología infantil", "area_clinica": "PSICOLOGIA"}, format="json"
        )
        self.assertEqual(r.status_code, 403)

    def test_especialista_y_apoderado_no_crean(self):
        for usuario in (self.user_esp, self.user_apo):
            r = self.como(usuario).post(
                f"{BASE}/especialidades/", {"nombre": "Y", "area_clinica": "MEDICINA"}, format="json"
            )
            self.assertEqual(r.status_code, 403)


# ═════════════════════════ Especialistas: listado ═════════════════════════
class EspecialistasListadoTests(_Api, TestCase):
    def ids(self, r):
        return {e["id_especialista"] for e in r.data["results"]}

    def test_sin_autenticar_no_accede(self):
        anonimo = APIClient()
        self.assertIn(anonimo.get(f"{BASE}/especialistas/").status_code, (401, 403))

    def test_gerente_ve_todos_y_los_campos_de_gui_0009(self):
        r = self.como(self.admin).get(f"{BASE}/especialistas/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(
            self.ids(r), {str(self.especialista.pk), str(self.esp_b.pk), str(self.esp_psi.pk)}
        )
        e = next(x for x in r.data["results"] if x["id_especialista"] == str(self.especialista.pk))
        for campo in (
            "nombre_completo", "id_especialidad", "especialidad_nombre", "area_clinica",
            "nro_colegiatura_cmp", "rne_subespecialidad", "tarifa_base_consulta",
            "porcentaje_honorario", "activo",
        ):
            self.assertIn(campo, e)
        self.assertEqual(e["id_especialidad"], str(self.especialidad.pk))
        self.assertEqual(e["area_clinica"], C.AreaClinica.MEDICINA)

    def test_especialista_solo_se_ve_a_si_mismo(self):
        r = self.como(self.user_esp).get(f"{BASE}/especialistas/")
        self.assertEqual(self.ids(r), {str(self.especialista.pk)})

    def test_admin_de_area_solo_ve_su_area(self):
        r = self.como(self.admin_med).get(f"{BASE}/especialistas/")
        self.assertEqual(self.ids(r), {str(self.especialista.pk), str(self.esp_b.pk)})
        r = self.como(self.admin_psi).get(f"{BASE}/especialistas/")
        self.assertEqual(self.ids(r), {str(self.esp_psi.pk)})

    def test_filtros_por_especialidad_y_activo(self):
        r = self.como(self.admin).get(f"{BASE}/especialistas/", {"especialidad_id": str(self.especialidad_psi.pk)})
        self.assertEqual(self.ids(r), {str(self.esp_psi.pk)})

        self.esp_b.activo = False
        self.esp_b.save(update_fields=["activo"])
        r = self.como(self.admin).get(f"{BASE}/especialistas/", {"activo": "false"})
        self.assertEqual(self.ids(r), {str(self.esp_b.pk)})
        r = self.como(self.admin).get(f"{BASE}/especialistas/", {"activo": "true"})
        self.assertNotIn(str(self.esp_b.pk), self.ids(r))

    def test_uuid_invalido_devuelve_400(self):
        r = self.como(self.admin).get(f"{BASE}/especialistas/", {"especialidad_id": "no-es-uuid"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("especialidad_id", r.data)

    def test_porcentaje_honorario_es_reservado(self):
        r = self.como(self.user_apo).get(f"{BASE}/especialistas/")
        self.assertTrue(r.data["results"])
        for e in r.data["results"]:
            self.assertNotIn("porcentaje_honorario", e)
        r = self.como(self.user_apo).get(f"{BASE}/especialistas/{self.especialista.pk}/")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("porcentaje_honorario", r.data)
        self.assertIn("tarifa_base_consulta", r.data)

        r = self.como(self.admin_med).get(f"{BASE}/especialistas/")
        for e in r.data["results"]:
            self.assertIn("porcentaje_honorario", e)

        r = self.como(self.user_esp).get(f"{BASE}/especialistas/{self.especialista.pk}/")
        self.assertIn("porcentaje_honorario", r.data)  # el propio especialista sí


# ═════════════════════════ Especialistas: alta ═════════════════════════
class EspecialistasCrearTests(_Api, TestCase):
    def post(self, usuario, datos):
        return self.como(usuario).post(f"{BASE}/especialistas/", datos, format="json")

    def test_admin_crea_con_persona_nueva_y_audita_ambas_tablas(self):
        datos = self.payload_nuevo()
        r = self.post(self.admin, datos)
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["nro_colegiatura_cmp"], datos["nro_colegiatura_cmp"])
        self.assertEqual(r.data["nombre_completo"], "Lucía Paredes")
        self.assertEqual(r.data["id_especialidad"], str(self.especialidad.pk))
        self.assertEqual(r.data["area_clinica"], C.AreaClinica.MEDICINA)
        self.assertEqual(Decimal(str(r.data["porcentaje_honorario"])), Decimal("55.50"))
        self.assertTrue(r.data["activo"])

        esp = Especialista.objects.get(pk=r.data["id_especialista"])
        self.assertEqual(esp.persona.nro_documento, datos["persona"]["nro_documento"])
        self.assertEqual(_ops("TB_PERSONAS", esp.pk), ["INSERT"])
        self.assertEqual(_ops("TB_ESPECIALISTAS", esp.pk), ["INSERT"])

    def test_crea_con_persona_existente(self):
        persona = crear_persona()
        datos = self.payload_nuevo()
        datos.pop("persona")
        datos["id_persona"] = str(persona.pk)
        r = self.post(self.admin, datos)
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["id_especialista"], str(persona.pk))

    def test_exige_exactamente_uno_de_id_persona_o_persona(self):
        sin_ninguno = self.payload_nuevo()
        sin_ninguno.pop("persona")
        r = self.post(self.admin, sin_ninguno)
        self.assertEqual(r.status_code, 400)
        self.assertIn("non_field_errors", r.data)

        con_ambos = self.payload_nuevo(id_persona=str(crear_persona().pk))
        r = self.post(self.admin, con_ambos)
        self.assertEqual(r.status_code, 400)
        self.assertIn("non_field_errors", r.data)

    def test_cmp_duplicado_devuelve_400_y_no_crea_persona(self):
        datos = self.payload_nuevo(nro_colegiatura_cmp=self.especialista.nro_colegiatura_cmp)
        r = self.post(self.admin, datos)
        self.assertEqual(r.status_code, 400)
        self.assertIn("nro_colegiatura_cmp", r.data)
        self.assertFalse(Persona.all_objects.filter(nro_documento=datos["persona"]["nro_documento"]).exists())

    def test_documento_duplicado_devuelve_409(self):
        datos = self.payload_nuevo()
        datos["persona"]["nro_documento"] = self.especialista.persona.nro_documento
        r = self.post(self.admin, datos)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data["codigo"], "PERSONA_DUPLICADA")

    def test_persona_que_ya_es_especialista_devuelve_409(self):
        datos = self.payload_nuevo()
        datos.pop("persona")
        datos["id_persona"] = str(self.especialista.persona_id)
        r = self.post(self.admin, datos)
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data["codigo"], "ESPECIALISTA_DUPLICADO")

    def test_especialidad_inexistente_devuelve_404(self):
        datos = self.payload_nuevo(id_especialidad=str(uuid4()))
        r = self.post(self.admin, datos)
        self.assertEqual(r.status_code, 404)
        self.assertFalse(Persona.all_objects.filter(nro_documento=datos["persona"]["nro_documento"]).exists())

    def test_rangos_invalidos(self):
        for campo, valor in (
            ("porcentaje_honorario", "100.01"),
            ("porcentaje_honorario", "-1"),
            ("tarifa_base_consulta", "-5"),
        ):
            with self.subTest(campo=campo, valor=valor):
                r = self.post(self.admin, self.payload_nuevo(**{campo: valor}))
                self.assertEqual(r.status_code, 400)
                self.assertIn(campo, r.data)

    def test_rbac_de_alta(self):
        total = Especialista.objects.count()
        for usuario in (self.user_apo, self.user_esp):
            self.assertEqual(self.post(usuario, self.payload_nuevo()).status_code, 403)
        # Admin de otra área: 403; admin del área: 201
        self.assertEqual(self.post(self.admin_psi, self.payload_nuevo()).status_code, 403)
        self.assertEqual(Especialista.objects.count(), total)
        self.assertEqual(self.post(self.admin_med, self.payload_nuevo()).status_code, 201)
        anonimo = APIClient()
        self.assertIn(anonimo.post(f"{BASE}/especialistas/", self.payload_nuevo(), format="json").status_code, (401, 403))

    def test_servicio_hace_rollback_completo_si_falla_la_especialidad(self):
        datos = self.payload_nuevo()
        nro = datos["persona"]["nro_documento"]
        with self.assertRaises(NotFound):
            services.crear_especialista(
                persona=datos["persona"],
                id_especialidad=uuid4(),
                nro_colegiatura_cmp=datos["nro_colegiatura_cmp"],
                tarifa_base_consulta=Decimal("1"),
                porcentaje_honorario=Decimal("1"),
            )
        self.assertFalse(Persona.all_objects.filter(nro_documento=nro).exists())
        self.assertFalse(
            AuditoriaLog.objects.filter(entidad_auditada="TB_PERSONAS", payload_after__nro_documento=nro).exists()
        )  # la auditoría también se revirtió (misma transacción)


# ═════════════════════════ Especialistas: edición ═════════════════════════
class EspecialistasEditarTests(_Api, TestCase):
    def url(self, esp=None):
        return f"{BASE}/especialistas/{(esp or self.esp_b).pk}/"

    def patch(self, usuario, datos, esp=None):
        return self.como(usuario).patch(self.url(esp), datos, format="json")

    def test_admin_edita_tarifa_y_cmp_y_se_audita(self):
        r = self.patch(self.admin, {"tarifa_base_consulta": "95.50", "nro_colegiatura_cmp": "CMP-EDIT-01"})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(Decimal(str(r.data["tarifa_base_consulta"])), Decimal("95.50"))
        self.esp_b.refresh_from_db()
        self.assertEqual(self.esp_b.tarifa_base_consulta, Decimal("95.50"))
        self.assertEqual(self.esp_b.nro_colegiatura_cmp, "CMP-EDIT-01")

        log = AuditoriaLog.objects.filter(
            entidad_auditada="TB_ESPECIALISTAS", id_registro_afectado=self.esp_b.pk, operacion="UPDATE"
        ).latest("id_auditoria")
        self.assertEqual(log.payload_before["tarifa_base_consulta"], "80.00")
        self.assertEqual(log.payload_after["tarifa_base_consulta"], "95.50")
        self.assertEqual(log.payload_after["nro_colegiatura_cmp"], "CMP-EDIT-01")

    def test_desactivar_se_audita_como_state_chg(self):
        r = self.patch(self.admin, {"activo": False})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertFalse(r.data["activo"])
        self.assertEqual(_ops("TB_ESPECIALISTAS", self.esp_b.pk), ["INSERT", "STATE_CHG"])

    def test_cmp_duplicado_de_un_activo_devuelve_400(self):
        r = self.patch(self.admin, {"nro_colegiatura_cmp": self.especialista.nro_colegiatura_cmp})
        self.assertEqual(r.status_code, 400)
        self.assertIn("nro_colegiatura_cmp", r.data)

    def test_cmp_de_un_especialista_dado_de_baja_devuelve_400_no_500(self):
        baja = crear_especialista(self.especialidad)
        services.dar_baja_especialista(especialista=baja, usuario=self.admin)
        r = self.patch(self.admin, {"nro_colegiatura_cmp": baja.nro_colegiatura_cmp})
        self.assertEqual(r.status_code, 400)
        self.assertIn("nro_colegiatura_cmp", r.data)

    def test_conservar_el_propio_cmp_es_valido(self):
        r = self.patch(self.admin, {"nro_colegiatura_cmp": self.esp_b.nro_colegiatura_cmp, "rne_subespecialidad": "RNE-9"})
        self.assertEqual(r.status_code, 200, r.data)

    def test_rangos_invalidos(self):
        for campo, valor in (("porcentaje_honorario", "150"), ("tarifa_base_consulta", "-1")):
            with self.subTest(campo=campo):
                r = self.patch(self.admin, {campo: valor})
                self.assertEqual(r.status_code, 400)
                self.assertIn(campo, r.data)

    def test_rbac_de_edicion(self):
        for usuario in (self.user_apo, self.user_esp):
            self.assertEqual(self.patch(usuario, {"tarifa_base_consulta": "1"}).status_code, 403)
        # Admin de otra área: el especialista está fuera de su alcance → 404 (no revela su existencia)
        self.assertEqual(self.patch(self.admin_psi, {"tarifa_base_consulta": "1"}).status_code, 404)
        self.assertEqual(self.patch(self.admin_med, {"tarifa_base_consulta": "99"}).status_code, 200)

    def test_mover_a_otra_area_solo_lo_hace_quien_tiene_ambas(self):
        r = self.patch(self.admin_med, {"id_especialidad": str(self.especialidad_psi.pk)})
        self.assertEqual(r.status_code, 403)
        self.esp_b.refresh_from_db()
        self.assertEqual(self.esp_b.especialidad_id, self.especialidad.pk)

        r = self.patch(self.admin, {"id_especialidad": str(self.especialidad_psi.pk)})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["area_clinica"], C.AreaClinica.PSICOLOGIA)

    def test_inexistente_404_y_put_no_permitido(self):
        r = self.como(self.admin).patch(f"{BASE}/especialistas/{uuid4()}/", {"activo": True}, format="json")
        self.assertEqual(r.status_code, 404)
        r = self.como(self.admin).put(self.url(), {"activo": True}, format="json")
        self.assertEqual(r.status_code, 405)


# ═════════════════════════ Especialistas: baja lógica ═════════════════════════
class EspecialistasBajaTests(_Api, TestCase):
    def url(self, esp=None):
        return f"{BASE}/especialistas/{(esp or self.esp_b).pk}/"

    def test_baja_logica_sin_citas_vigentes(self):
        r = self.como(self.admin).delete(self.url())
        self.assertEqual(r.status_code, 204)

        self.assertFalse(Especialista.objects.filter(pk=self.esp_b.pk).exists())
        baja = Especialista.all_objects.get(pk=self.esp_b.pk)
        self.assertTrue(baja.eliminacion_logica)
        self.assertFalse(baja.activo)
        self.assertTrue(Persona.objects.filter(pk=self.esp_b.pk).exists())  # la persona se conserva
        self.assertEqual(
            _ops("TB_ESPECIALISTAS", self.esp_b.pk), ["INSERT", "STATE_CHG", "DELETE_LOGICO"]
        )
        self.assertEqual(self.como(self.admin).get(self.url()).status_code, 404)

    def test_baja_con_citas_vigentes_devuelve_409_y_no_cambia_nada(self):
        crear_cita_directa(
            paciente=self.paciente,
            especialista=self.esp_b,
            horario=horario_unico(self.esp_b),
            estado=C.EstadoCita.CONFIRMADA,
        )
        r = self.como(self.admin).delete(self.url())
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data["codigo"], "ESPECIALISTA_CON_CITAS")
        self.esp_b.refresh_from_db()
        self.assertTrue(self.esp_b.activo)
        self.assertFalse(self.esp_b.eliminacion_logica)

    def test_rbac_de_baja(self):
        for usuario in (self.user_apo, self.user_esp):
            self.assertEqual(self.como(usuario).delete(self.url()).status_code, 403)
        self.assertEqual(self.como(self.admin_psi).delete(self.url()).status_code, 404)
        anonimo = APIClient()
        self.assertIn(anonimo.delete(self.url()).status_code, (401, 403))
        self.assertTrue(Especialista.objects.filter(pk=self.esp_b.pk).exists())

    def test_baja_de_inexistente_devuelve_404(self):
        self.assertEqual(self.como(self.admin).delete(f"{BASE}/especialistas/{uuid4()}/").status_code, 404)
