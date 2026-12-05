from datetime import date, timedelta
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.core.models import Rol, Usuario

from . import services
from .exceptions import AccionNoAutorizadaError, ConflictoError, ReglaNegocioError
from .models import Consentimiento, Paciente
from .rules import calcular_edad, calcular_imc, evaluar_alerta_roja

STORAGE_MEMORIA = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


def nacimiento(anios: int, meses: int = 0) -> date:
    return timezone.localdate() - timedelta(days=int(anios * 365.25 + meses * 30.5) + 5)


class ReglasPurasTests(SimpleTestCase):
    def test_edad_anios_y_meses(self):
        self.assertEqual(calcular_edad(date(2020, 1, 15), date(2024, 4, 14)), (4, 2))
        self.assertEqual(calcular_edad(date(2020, 1, 15), date(2024, 4, 15)), (4, 3))

    def test_imc(self):
        self.assertEqual(calcular_imc(Decimal("20"), Decimal("110")), Decimal("16.53"))
        self.assertIsNone(calcular_imc(None, Decimal("110")))

    def test_alerta_roja_por_condicion_critica(self):
        for condicion in ("epilepsia_severa", "crisis_sensoriales", "ideacion_suicida", "alergia_medicamentosa"):
            r = evaluar_alerta_roja(condiciones_riesgo=[condicion])
            self.assertTrue(r.alerta_roja, condicion)
            self.assertEqual(r.clasificacion_urgencia, "ROJO")

    def test_alerta_roja_por_signos_vitales(self):
        self.assertTrue(evaluar_alerta_roja(condiciones_riesgo=[], temperatura_c=Decimal("38.5")).alerta_roja)
        self.assertFalse(evaluar_alerta_roja(condiciones_riesgo=[], temperatura_c=Decimal("38.4")).alerta_roja)
        self.assertTrue(evaluar_alerta_roja(condiciones_riesgo=[], saturacion_o2=91).alerta_roja)
        self.assertFalse(evaluar_alerta_roja(condiciones_riesgo=[], saturacion_o2=92).alerta_roja)

    def test_clasificacion_no_critica(self):
        self.assertEqual(evaluar_alerta_roja(condiciones_riesgo=[]).clasificacion_urgencia, "VERDE")
        self.assertEqual(
            evaluar_alerta_roja(condiciones_riesgo=[], temperatura_c=Decimal("37.8")).clasificacion_urgencia,
            "AMARILLO",
        )

    def test_nivel_manual_solo_eleva(self):
        r = evaluar_alerta_roja(condiciones_riesgo=["epilepsia_severa"], nivel_manual="VERDE")
        self.assertEqual(r.clasificacion_urgencia, "ROJO")


@override_settings(STORAGES=STORAGE_MEMORIA)
class ServiciosTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        def crear_usuario(nombre_rol, username, nivel):
            rol = Rol(nombre_rol=nombre_rol, nivel_acceso=nivel)
            rol.save()
            u = Usuario(rol=rol, username=username, email=f"{username}@test.pe")
            u.set_password("x")
            u.save()
            return u

        cls.admision = crear_usuario("Asistente de Admisión", "admision", 2)
        cls.especialista = crear_usuario("Especialista Tratante", "especialista", 3)
        cls.admin = crear_usuario("Gerente General", "gerente", 9)

    def datos_paciente(self, **extra):
        base = {
            "nombres": "Luciana",
            "apellidos": "Quispe Rojas",
            "nro_documento": "70123456",
            "fecha_nacimiento": nacimiento(6),
            "telefono_principal": "999111222",
        }
        base.update(extra)
        return base

    def datos_apoderado(self, **extra):
        base = {
            "nro_documento": "40123456",
            "nombres": "Marta",
            "apellidos": "Rojas",
            "vinculo_parentesco": "MADRE",
            "telefono": "999000111",
        }
        base.update(extra)
        return base

    def paciente_con_apoderado(self):
        p = services.crear_paciente(self.datos_paciente(), self.admision)
        services.registrar_apoderado(p, self.datos_apoderado(), self.admision)
        return Paciente.objects.get(pk=p.pk)

    def subir_consentimiento(self, paciente):
        archivo = SimpleUploadedFile("c.pdf", b"%PDF-1.4 firmado", content_type="application/pdf")
        return services.registrar_consentimiento_firmado(paciente, archivo, "GENERAL", self.admision)

    # ── Filiación ──
    def test_crear_paciente_y_edad(self):
        p = services.crear_paciente(self.datos_paciente(), self.admision)
        self.assertEqual(p.estado_operativo, "Activo")
        self.assertEqual(p.edad_anios, 6)
        self.assertTrue(p.codigo_paciente.startswith("PAC-"))

    def test_rechaza_mayor_de_edad(self):
        with self.assertRaises(ReglaNegocioError) as ctx:
            services.crear_paciente(self.datos_paciente(fecha_nacimiento=nacimiento(18)), self.admision)
        self.assertEqual(ctx.exception.detail["codigo"], "PACIENTE_NO_MENOR")

    def test_unicidad_documento_y_nombres(self):
        services.crear_paciente(self.datos_paciente(), self.admision)
        with self.assertRaises(ConflictoError) as ctx:
            services.crear_paciente(self.datos_paciente(nombres="Otra"), self.admision)
        self.assertEqual(ctx.exception.detail["codigo"], "DOCUMENTO_DUPLICADO")
        with self.assertRaises(ConflictoError) as ctx:
            services.crear_paciente(self.datos_paciente(nro_documento="70999999", nombres="luciana"), self.admision)
        self.assertEqual(ctx.exception.detail["codigo"], "NOMBRE_DUPLICADO")

    def test_baja_logica_no_borra_fisicamente(self):
        p = services.crear_paciente(self.datos_paciente(), self.admision)
        services.baja_logica_paciente(p, self.admision)
        self.assertFalse(Paciente.objects.filter(pk=p.pk).exists())
        self.assertTrue(Paciente.all_objects.filter(pk=p.pk, eliminacion_logica=True).exists())

    # ── Bloqueo sin apoderado ──
    def test_pretriaje_bloqueado_sin_apoderado(self):
        p = services.crear_paciente(self.datos_paciente(), self.admision)
        with self.assertRaises(ReglaNegocioError) as ctx:
            services.registrar_pretriaje(p, {"temperatura_c": Decimal("36.5")}, self.admision)
        self.assertEqual(ctx.exception.detail["codigo"], "SIN_APODERADO")

    def test_consentimiento_bloqueado_sin_apoderado(self):
        p = services.crear_paciente(self.datos_paciente(), self.admision)
        with self.assertRaises(ReglaNegocioError) as ctx:
            services.generar_plantilla_consentimiento(p, "GENERAL", self.admision)
        self.assertEqual(ctx.exception.detail["codigo"], "SIN_APODERADO")
        with self.assertRaises(ReglaNegocioError):
            self.subir_consentimiento(p)

    # ── Alerta roja + RBAC ──
    def test_pretriaje_calcula_imc_y_alerta_roja(self):
        p = self.paciente_con_apoderado()
        pt = services.registrar_pretriaje(
            p,
            {
                "peso_kg": Decimal("20"),
                "talla_cm": Decimal("110"),
                "temperatura_c": Decimal("36.8"),
                "condiciones_riesgo": ["Epilepsia_Severa"],
            },
            self.admision,
        )
        self.assertEqual(pt.imc, Decimal("16.53"))
        self.assertTrue(pt.alerta_roja)
        self.assertEqual(pt.clasificacion_urgencia, "ROJO")
        self.assertEqual(pt.condiciones_riesgo, ["epilepsia_severa"])

    def test_admision_no_puede_desmarcar_alerta_roja(self):
        p = self.paciente_con_apoderado()
        pt = services.registrar_pretriaje(p, {"condiciones_riesgo": ["ideacion_suicida"]}, self.especialista)
        with self.assertRaises(AccionNoAutorizadaError):
            services.actualizar_pretriaje(pt, {"condiciones_riesgo": []}, self.admision)
        pt.refresh_from_db()
        self.assertTrue(pt.alerta_roja)
        # campos no protegidos sí se pueden editar y la alerta se mantiene
        pt = services.actualizar_pretriaje(pt, {"observaciones": "control"}, self.admision)
        self.assertTrue(pt.alerta_roja)

    def test_admision_no_limpia_alerta_con_nuevo_pretriaje(self):
        p = self.paciente_con_apoderado()
        services.registrar_pretriaje(p, {"condiciones_riesgo": ["crisis_sensoriales"]}, self.especialista)
        nuevo = services.registrar_pretriaje(p, {"temperatura_c": Decimal("36.5")}, self.admision)
        self.assertTrue(nuevo.alerta_roja)
        self.assertIn("crisis_sensoriales", nuevo.condiciones_riesgo)

    def test_especialista_puede_desmarcar_alerta_roja(self):
        p = self.paciente_con_apoderado()
        pt = services.registrar_pretriaje(p, {"condiciones_riesgo": ["epilepsia_severa"]}, self.especialista)
        pt = services.actualizar_pretriaje(pt, {"condiciones_riesgo": []}, self.especialista)
        self.assertFalse(pt.alerta_roja)
        self.assertEqual(pt.clasificacion_urgencia, "VERDE")

    # ── Estados Inactivo -> Reingreso -> Activo ──
    def test_transicion_inactivo_reingreso_activo(self):
        p = self.paciente_con_apoderado()
        services.cambiar_estado_operativo(p, "Inactivo", self.admision)

        with self.assertRaises(ReglaNegocioError) as ctx:
            services.cambiar_estado_operativo(p, "Activo", self.admision)
        self.assertEqual(ctx.exception.detail["codigo"], "TRANSICION_INVALIDA")

        services.cambiar_estado_operativo(p, "Reingreso", self.admision)
        p.refresh_from_db()
        self.assertEqual(p.estado_operativo, "Reingreso")

        with self.assertRaises(ReglaNegocioError) as ctx:
            services.cambiar_estado_operativo(p, "Activo", self.admision)
        self.assertEqual(ctx.exception.detail["codigo"], "REINGRESO_INCOMPLETO")

        services.registrar_pretriaje(p, {"temperatura_c": Decimal("36.6")}, self.admision)
        self.subir_consentimiento(p)
        services.cambiar_estado_operativo(p, "Activo", self.admision)
        p.refresh_from_db()
        self.assertEqual(p.estado_operativo, "Activo")

    def test_pretriaje_bloqueado_si_inactivo(self):
        p = self.paciente_con_apoderado()
        services.cambiar_estado_operativo(p, "Inactivo", self.admision)
        with self.assertRaises(ReglaNegocioError) as ctx:
            services.registrar_pretriaje(p, {}, self.admision)
        self.assertEqual(ctx.exception.detail["codigo"], "PACIENTE_INACTIVO")

    # ── Consentimiento versionado ──
    def test_consentimiento_versiona_y_hash(self):
        p = self.paciente_con_apoderado()
        c1 = self.subir_consentimiento(p)
        c2 = self.subir_consentimiento(p)
        c1.refresh_from_db()
        self.assertEqual((c1.version, c2.version), ("v1.0", "v2.0"))
        self.assertFalse(c1.vigente)
        self.assertTrue(c2.vigente)
        self.assertEqual(len(c2.hash_integridad), 64)
        self.assertEqual(Consentimiento.objects.filter(paciente=p, vigente=True).count(), 1)

    def test_consentimiento_rechaza_formato_y_tamano(self):
        p = self.paciente_con_apoderado()
        malo = SimpleUploadedFile("x.exe", b"MZ....", content_type="application/pdf")
        with self.assertRaises(ReglaNegocioError) as ctx:
            services.registrar_consentimiento_firmado(p, malo, "GENERAL", self.admision)
        self.assertEqual(ctx.exception.detail["codigo"], "FORMATO_INVALIDO")
        grande = SimpleUploadedFile("g.pdf", b"%PDF-" + b"0" * (10 * 1024 * 1024 + 1))
        with self.assertRaises(ReglaNegocioError) as ctx:
            services.registrar_consentimiento_firmado(p, grande, "GENERAL", self.admision)
        self.assertEqual(ctx.exception.detail["codigo"], "ARCHIVO_MUY_GRANDE")

    def test_plantilla_pdf(self):
        p = self.paciente_con_apoderado()
        pdf = services.generar_plantilla_consentimiento(p, "GENERAL", self.admision)
        self.assertTrue(pdf.startswith(b"%PDF-"))

    # ── Semáforo ──
    def test_semaforo_completo(self):
        p = services.crear_paciente(self.datos_paciente(), self.admision)
        s = services.calcular_semaforo_habilitacion(p)
        self.assertFalse(s["habilitado_citas"])
        self.assertEqual(
            {b["requisito"] for b in s["bloqueos"]},
            {"apoderado_vinculado", "pretriaje_registrado", "consentimiento_vigente"},
        )

        services.registrar_apoderado(p, self.datos_apoderado(), self.admision)
        p = Paciente.objects.get(pk=p.pk)
        services.registrar_pretriaje(p, {"condiciones_riesgo": ["epilepsia_severa"]}, self.especialista)
        self.subir_consentimiento(p)
        s = services.calcular_semaforo_habilitacion(p)
        self.assertTrue(s["habilitado_citas"] and s["habilitado_historia_clinica"])
        self.assertTrue(s["alerta_roja"])
        self.assertEqual(s["modalidades_permitidas"], ["PRESENCIAL"])


@override_settings(STORAGES=STORAGE_MEMORIA)
class ApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        def crear(nombre_rol, username):
            rol = Rol(nombre_rol=nombre_rol, nivel_acceso=1)
            rol.save()
            u = Usuario(rol=rol, username=username, email=f"{username}@t.pe")
            u.set_password("x")
            u.save()
            return u

        cls.admision = crear("Asistente de Admisión", "adm")
        cls.sin_permiso = crear("Rol Desconocido", "nadie")

    def setUp(self):
        self.client = APIClient()

    def payload(self):
        return {
            "nombres": "Mateo",
            "apellidos": "Diaz",
            "nro_documento": "71234567",
            "fecha_nacimiento": str(nacimiento(5)),
            "telefono_principal": "999888777",
            "genero": "Masculino",
        }

    def test_requiere_autenticacion(self):
        self.assertIn(self.client.get("/api/v1/filiacion/pacientes/").status_code, (401, 403))

    def test_rol_sin_permiso(self):
        self.client.force_authenticate(self.sin_permiso)
        self.assertEqual(self.client.get("/api/v1/filiacion/pacientes/").status_code, 403)

    def test_flujo_crud_y_semaforo(self):
        self.client.force_authenticate(self.admision)
        r = self.client.post("/api/v1/filiacion/pacientes/", self.payload(), format="json")
        self.assertEqual(r.status_code, 201, r.content)
        pid = r.json()["id_paciente"]
        self.assertEqual(r.json()["edad_anios"], 5)

        r = self.client.get(f"/api/v1/filiacion/pacientes/{pid}/semaforo-habilitacion/")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["habilitado_citas"])

        r = self.client.post(f"/api/v1/filiacion/pacientes/{pid}/pretriaje/", {}, format="json")
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["codigo"], "SIN_APODERADO")

        r = self.client.get("/api/v1/filiacion/pacientes/?search=mateo diaz&estado=Activo")
        self.assertEqual(r.json()["count"], 1)

        self.assertEqual(self.client.delete(f"/api/v1/filiacion/pacientes/{pid}/").status_code, 204)
        self.assertEqual(self.client.get("/api/v1/filiacion/pacientes/").json()["count"], 0)

    def test_dni_invalido(self):
        self.client.force_authenticate(self.admision)
        datos = self.payload() | {"nro_documento": "123"}
        r = self.client.post("/api/v1/filiacion/pacientes/", datos, format="json")
        self.assertEqual(r.status_code, 400)
