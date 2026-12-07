"""
Tests PKG-03. Usan TestCase (no TransactionTestCase: el TRUNCATE choca con el trigger de auditoría).
Los datos se crean directamente con los modelos para no depender de las factories de otros paquetes.
"""
import hashlib
import re
from datetime import date, time, timedelta
from itertools import count

from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.citas.models import Cita, Especialidad, Especialista, HistorialCita, Horario
from apps.core.models import AuditoriaLog, Persona, Rol, Usuario
from apps.filiacion.models import Apoderado, Consentimiento, Paciente

from . import constants as C
from .models import EvolucionSesion, RecetaMedica

BASE = "/api/v1/historia-clinica"
_dni = count(10000000)
STORAGE_MEMORIA = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


def _persona(nombres="Ana", apellidos="Prueba", nacimiento=date(2018, 3, 10)):
    return Persona.objects.create(
        tipo_documento="DNI", nro_documento=str(next(_dni)), nombres=nombres, apellidos=apellidos,
        fecha_nacimiento=nacimiento,
    )


def _usuario(rol_nombre, persona=None):
    rol, _ = Rol.objects.get_or_create(nombre_rol=rol_nombre, defaults={"nivel_acceso": 10})
    n = next(_dni)
    u = Usuario(username=f"u{n}", email=f"u{n}@test.pe", rol=rol, persona=persona)
    u.set_password("Cambiar_123!")
    u.save()
    return u


def _especialista(area=C.AREA_MEDICINA, nombre="Pediatría"):
    esp_cat, _ = Especialidad.objects.get_or_create(nombre=nombre, defaults={"area_clinica": area})
    p = _persona("Dr", "Medico", date(1980, 1, 1))
    esp = Especialista.objects.create(
        persona=p, especialidad=esp_cat, nro_colegiatura_cmp=f"CMP{next(_dni)}",
        tarifa_base_consulta=80, porcentaje_honorario=60,
    )
    return esp, _usuario(C.ROL_ESPECIALISTA, p)


class Base(TestCase):
    def setUp(self):
        apoderado_p = _persona("Mamá", "Prueba", date(1990, 1, 1))
        self.apoderado = Apoderado.objects.create(persona=apoderado_p, vinculo_parentesco="MADRE")
        self.paciente = Paciente.objects.create(persona=_persona(), apoderado=self.apoderado)
        Consentimiento.objects.create(
            paciente=self.paciente, apoderado=self.apoderado, tipo_consentimiento="GENERAL",
            firmado=True, vigente=True, fecha_firma=timezone.now(),
        )
        self.esp, self.user = _especialista()
        self.cita = self._cita(self.esp)
        self.api = APIClient()
        self.api.force_authenticate(self.user)

    def _cita(self, esp, estado=C.CITA_EN_ATENCION, hora=9):
        h = Horario.objects.create(
            especialista=esp, fecha=date.today(), hora_inicio=time(hora), hora_fin=time(hora, 30)
        )
        return Cita.objects.create(
            paciente=self.paciente, especialista=esp, horario=h, modalidad="PRESENCIAL",
            estado_cita=estado, motivo_consulta="Control",
        )

    def _crear_evolucion(self, **extra):
        cuerpo = {
            "id_cita": str(self.cita.pk), "anamnesis": "Relato v1", "examen_fisico_mental": "Examen",
            "plan_terapeutico": "Plan", **extra,
        }
        return self.api.post(f"{BASE}/pacientes/{self.paciente.pk}/evoluciones/", cuerpo, format="json")

    def _diagnosticar(self, evo_id, codigo="F84.0"):
        return self.api.post(
            f"{BASE}/evoluciones/{evo_id}/diagnosticos/",
            {"codigo_cie10": codigo, "tipo_diagnostico": "PRESUNTIVO"}, format="json",
        )

    def _cerrar(self, evo_id):
        self._diagnosticar(evo_id)
        return self.api.post(f"{BASE}/evoluciones/{evo_id}/firmar-cerrar/")


class PrecondicionesTests(Base):
    def test_crea_evolucion_abre_historia_con_correlativo(self):
        r = self._crear_evolucion(datos_estructurados={"motivo_consulta": "Fiebre", "peso_kg": 18.5})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["nro_sesion_consecutivo"], 1)
        self.assertEqual(r.data["estado"], "BORRADOR")
        self.paciente.refresh_from_db()
        self.assertRegex(self.paciente.historia_clinica.nro_expediente_clinico, r"^HC-\d{4}-0001$")

    def test_sin_consentimiento_vigente_bloquea(self):
        Consentimiento.objects.filter(paciente=self.paciente).update(vigente=False)
        r = self._crear_evolucion()
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data["codigo"], "SIN_CONSENTIMIENTO_VIGENTE")

    def test_cita_debe_estar_en_atencion_o_atendida(self):
        Cita.objects.filter(pk=self.cita.pk).update(estado_cita="CONFIRMADA")
        r = self._crear_evolucion()
        self.assertEqual(r.data["codigo"], "CITA_NO_VINCULABLE")

    def test_cita_atendida_es_vinculable(self):
        Cita.objects.filter(pk=self.cita.pk).update(estado_cita="ATENDIDA")
        self.assertEqual(self._crear_evolucion().status_code, 201)

    def test_cita_de_otro_especialista_es_403(self):
        otro, _ = _especialista(nombre="Neurología")
        ajena = self._cita(otro, hora=10)
        r = self.api.post(
            f"{BASE}/pacientes/{self.paciente.pk}/evoluciones/",
            {"id_cita": str(ajena.pk)}, format="json",
        )
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.data["codigo"], "CITA_AJENA")

    def test_datos_estructurados_fuera_de_plantilla(self):
        r = self._crear_evolucion(datos_estructurados={"campo_inventado": 1})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.data["codigo"], "DATOS_ESTRUCTURADOS_INVALIDOS")

    def test_sesion_consecutiva_por_especialidad(self):
        self.assertEqual(self._crear_evolucion().data["nro_sesion_consecutivo"], 1)
        c2 = self._cita(self.esp, hora=11)
        r = self.api.post(
            f"{BASE}/pacientes/{self.paciente.pk}/evoluciones/", {"id_cita": str(c2.pk)}, format="json"
        )
        self.assertEqual(r.data["nro_sesion_consecutivo"], 2)


class InmutabilidadTests(Base):
    def test_cierre_exige_diagnostico(self):
        evo = self._crear_evolucion().data["id_evolucion"]
        r = self.api.post(f"{BASE}/evoluciones/{evo}/firmar-cerrar/")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.data["codigo"], "DIAGNOSTICO_REQUERIDO")

    def test_cierre_exige_campos_obligatorios(self):
        r0 = self.api.post(
            f"{BASE}/pacientes/{self.paciente.pk}/evoluciones/", {"id_cita": str(self.cita.pk)}, format="json"
        )
        self._diagnosticar(r0.data["id_evolucion"])
        r = self.api.post(f"{BASE}/evoluciones/{r0.data['id_evolucion']}/firmar-cerrar/")
        self.assertEqual(r.data["codigo"], "CAMPOS_OBLIGATORIOS_INCOMPLETOS")

    def test_firmada_es_inmutable_incluso_para_gerente(self):
        evo = self._crear_evolucion().data["id_evolucion"]
        r = self._cerrar(evo)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertTrue(r.data["cita_habilitada_para_atendida"])

        # autor
        r = self.api.patch(f"{BASE}/evoluciones/{evo}/", {"anamnesis": "x"}, format="json")
        self.assertEqual((r.status_code, r.data["codigo"]), (403, "EVOLUCION_CERRADA"))
        self.assertEqual(self._diagnosticar(evo, "F90.0").status_code, 403)
        r = self.api.post(
            f"{BASE}/evoluciones/{evo}/recetas/", {"indicaciones_generales": "Reposo e hidratación"}, format="json"
        )
        self.assertEqual(r.status_code, 403)

        # Gerente General: tampoco
        gerente = APIClient()
        gerente.force_authenticate(_usuario(C.ROL_GERENTE))
        r = gerente.patch(f"{BASE}/evoluciones/{evo}/", {"anamnesis": "x"}, format="json")
        self.assertEqual((r.status_code, r.data["codigo"]), (403, "EVOLUCION_CERRADA"))

    def test_modelo_rechaza_mutacion_directa_de_evolucion_cerrada(self):
        from .exceptions import EvolucionInmutableError

        evo = self._crear_evolucion().data["id_evolucion"]
        self._cerrar(evo)
        obj = EvolucionSesion.objects.get(pk=evo)
        obj.anamnesis = "manipulada"
        with self.assertRaises(EvolucionInmutableError):
            obj.save()
        with self.assertRaises(EvolucionInmutableError):
            obj.delete()

    def test_ventana_72h(self):
        evo = self._crear_evolucion().data["id_evolucion"]
        EvolucionSesion.objects.filter(pk=evo).update(fecha_registro=timezone.now() - timedelta(hours=73))
        r = self.api.patch(f"{BASE}/evoluciones/{evo}/", {"anamnesis": "tarde"}, format="json")
        self.assertEqual((r.status_code, r.data["codigo"]), (403, "VENTANA_72H_VENCIDA"))
        self.assertEqual(self._diagnosticar(evo).status_code, 403)

    def test_dentro_de_72h_edita_y_guarda_version_anterior(self):
        evo = self._crear_evolucion().data["id_evolucion"]
        EvolucionSesion.objects.filter(pk=evo).update(fecha_registro=timezone.now() - timedelta(hours=71))
        r = self.api.patch(f"{BASE}/evoluciones/{evo}/", {"anamnesis": "Relato v2"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        log = AuditoriaLog.objects.filter(id_registro_afectado=evo, operacion="UPDATE").latest("id_auditoria")
        self.assertEqual(log.payload_before["anamnesis"], "Relato v1")
        self.assertEqual(log.payload_after["anamnesis"], "Relato v2")

    def test_otro_especialista_no_edita(self):
        evo = self._crear_evolucion().data["id_evolucion"]
        _, otro_user = _especialista(nombre="Neurología")
        otro = APIClient()
        otro.force_authenticate(otro_user)
        r = otro.patch(f"{BASE}/evoluciones/{evo}/", {"anamnesis": "x"}, format="json")
        self.assertEqual((r.status_code, r.data["codigo"]), (403, "NO_ES_AUTOR"))

    def test_patch_rechaza_campos_no_editables(self):
        evo = self._crear_evolucion().data["id_evolucion"]
        r = self.api.patch(f"{BASE}/evoluciones/{evo}/", {"firmado_cerrado": False}, format="json")
        self.assertEqual((r.status_code, r.data["codigo"]), (400, "CAMPO_NO_EDITABLE"))

    def test_firmar_tras_72h_sigue_permitido(self):
        evo = self._crear_evolucion().data["id_evolucion"]
        self._diagnosticar(evo)
        EvolucionSesion.objects.filter(pk=evo).update(fecha_registro=timezone.now() - timedelta(hours=100))
        self.assertEqual(self.api.post(f"{BASE}/evoluciones/{evo}/firmar-cerrar/").status_code, 200)


@override_settings(STORAGES=STORAGE_MEMORIA)
class RecetaTests(Base):
    MED = {
        "nombre_generico": "Paracetamol", "concentracion": "120 mg/5 mL", "forma_farmaceutica": "Jarabe",
        "dosis": "5 mL", "frecuencia": "Cada 6 horas", "duracion_dias": 3, "via_administracion": "Oral",
    }

    def test_pdf_con_hash_sha256(self):
        evo = self._crear_evolucion().data["id_evolucion"]
        r = self.api.post(
            f"{BASE}/evoluciones/{evo}/recetas/",
            {"medicamentos_posologia": [self.MED], "indicaciones_generales": "Hidratación y signos de alarma"},
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        receta = RecetaMedica.objects.get(pk=r.data["id_receta"])
        with default_storage.open(receta.url_pdf_s3, "rb") as fh:
            contenido = fh.read()
        self.assertTrue(contenido.startswith(b"%PDF"))
        self.assertEqual(hashlib.sha256(contenido).hexdigest(), receta.firma_digital_hash)

        d = self.api.get(f"{BASE}/recetas/{receta.pk}/descargar-pdf/")
        self.assertEqual(d.status_code, 200)
        self.assertEqual(d["Content-Type"], "application/pdf")

    def test_terapeuta_no_emite_medicamentos(self):
        esp, user = _especialista(C.AREA_LENGUAJE, "Terapia de Lenguaje")
        cita = self._cita(esp, hora=12)
        cli = APIClient()
        cli.force_authenticate(user)
        evo = cli.post(
            f"{BASE}/pacientes/{self.paciente.pk}/evoluciones/", {"id_cita": str(cita.pk)}, format="json"
        ).data["id_evolucion"]
        r = cli.post(
            f"{BASE}/evoluciones/{evo}/recetas/",
            {"medicamentos_posologia": [self.MED], "indicaciones_generales": "Pautas en casa"}, format="json",
        )
        self.assertEqual((r.status_code, r.data["codigo"]), (403, "NO_PRESCRIPTOR"))
        ok = cli.post(
            f"{BASE}/evoluciones/{evo}/recetas/", {"indicaciones_generales": "Pautas de lenguaje en casa"}, format="json"
        )
        self.assertEqual(ok.status_code, 201, ok.data)

    def test_anular_receta_en_borrador(self):
        evo = self._crear_evolucion().data["id_evolucion"]
        rid = self.api.post(
            f"{BASE}/evoluciones/{evo}/recetas/", {"indicaciones_generales": "Reposo relativo"}, format="json"
        ).data["id_receta"]
        r = self.api.post(f"{BASE}/recetas/{rid}/anular/", {"motivo": "Error de digitación"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.api.get(f"{BASE}/recetas/{rid}/descargar-pdf/").data["codigo"], "RECETA_ANULADA")

    @override_settings(STORAGES=STORAGE_MEMORIA)
    def test_documento_valida_firma_real_del_archivo(self):
        self._crear_evolucion()
        malo = SimpleUploadedFile("x.pdf", b"no soy un pdf", content_type="application/pdf")
        r = self.api.post(
            f"{BASE}/pacientes/{self.paciente.pk}/documentos/",
            {"tipo_documento": "LABORATORIO", "titulo": "Hemograma", "archivo": malo}, format="multipart",
        )
        self.assertEqual(r.data["codigo"], "TIPO_ARCHIVO_NO_PERMITIDO")
        bueno = SimpleUploadedFile("x.pdf", b"%PDF-1.4 contenido", content_type="application/pdf")
        r = self.api.post(
            f"{BASE}/pacientes/{self.paciente.pk}/documentos/",
            {"tipo_documento": "LABORATORIO", "titulo": "Hemograma", "archivo": bueno}, format="multipart",
        )
        self.assertEqual(r.status_code, 201, r.data)


class RbacTests(Base):
    def test_secretaria_solo_metadatos(self):
        evo = self._crear_evolucion().data["id_evolucion"]
        sec = APIClient()
        sec.force_authenticate(_usuario(C.ROL_SECRETARIA))
        r = sec.get(f"{BASE}/pacientes/{self.paciente.pk}/evoluciones/")
        self.assertEqual(r.status_code, 200)
        item = r.data["results"][0]
        self.assertEqual(item["contenido"], "SOLO_METADATOS")
        for prohibido in ("anamnesis", "examen_fisico_mental", "diagnosticos", "plan_terapeutico"):
            self.assertNotIn(prohibido, item)
        self.assertEqual(sec.get(f"{BASE}/evoluciones/{evo}/diagnosticos/").status_code, 403)
        exp = sec.get(f"{BASE}/pacientes/{self.paciente.pk}/expediente/")
        self.assertIsNone(exp.data["resumen_basal"])
        self.assertNotIn("alergias_cronicas", exp.data["cabecera"])

    def test_apoderado_sin_acceso(self):
        cli = APIClient()
        cli.force_authenticate(_usuario(C.ROL_APODERADO))
        self.assertEqual(cli.get(f"{BASE}/pacientes/{self.paciente.pk}/expediente/").status_code, 403)

    def test_especialista_sin_relacion_no_accede(self):
        _, otro_user = _especialista(nombre="Dermatología")
        cli = APIClient()
        cli.force_authenticate(otro_user)
        self.assertEqual(cli.get(f"{BASE}/pacientes/{self.paciente.pk}/expediente/").status_code, 403)

    def test_resumen_ejecutivo_en_caso_psicologico_complejo(self):
        psi, psi_user = _especialista(C.AREA_PSICOLOGIA, "Psicología Infantil")
        cita_psi = self._cita(psi, hora=14)
        cli_psi = APIClient()
        cli_psi.force_authenticate(psi_user)
        cli_psi.post(
            f"{BASE}/pacientes/{self.paciente.pk}/evoluciones/",
            {"id_cita": str(cita_psi.pk), "anamnesis": "Detalle sensible"}, format="json",
        )
        Paciente.objects.filter(pk=self.paciente.pk).update(caso_psicologico_complejo=True)
        # El pediatra (otra especialidad, con cita) ve solo el resumen ejecutivo.
        r = self.api.get(f"{BASE}/pacientes/{self.paciente.pk}/evoluciones/")
        item = r.data["results"][0]
        self.assertEqual(item["contenido"], "RESUMEN_EJECUTIVO")
        self.assertNotIn("anamnesis", item)
        # El propio psicólogo ve todo.
        r = cli_psi.get(f"{BASE}/pacientes/{self.paciente.pk}/evoluciones/")
        self.assertEqual(r.data["results"][0]["anamnesis"], "Detalle sensible")


class DerivacionTests(Base):
    def test_flujo_pendiente_validada_atendida(self):
        evo = self._crear_evolucion().data["id_evolucion"]
        leng, leng_user = _especialista(C.AREA_LENGUAJE, "Terapia de Lenguaje")
        r = self.api.post(
            f"{BASE}/pacientes/{self.paciente.pk}/derivaciones/",
            {
                "id_evolucion": evo, "id_especialidad_destino": str(leng.especialidad_id),
                "urgencia": "PRIORITARIA", "motivo_derivacion": "Retraso en lenguaje expresivo",
            },
            format="json",
        )
        self.assertEqual(r.status_code, 201, r.data)
        did = r.data["id_derivacion"]

        # Misma derivación activa → duplicada
        dup = self.api.post(
            f"{BASE}/pacientes/{self.paciente.pk}/derivaciones/",
            {"id_evolucion": evo, "id_especialidad_destino": str(leng.especialidad_id),
             "motivo_derivacion": "Otra vez lo mismo aquí"}, format="json",
        )
        self.assertEqual(dup.data["codigo"], "DERIVACION_DUPLICADA")

        sec = APIClient()
        sec.force_authenticate(_usuario(C.ROL_SECRETARIA))
        url = f"{BASE}/derivaciones/{did}/estado/"
        # PENDIENTE → ATENDIDA directo no está permitido
        r = sec.patch(url, {"estado_validacion": "ATENDIDA"}, format="json")
        self.assertEqual(r.data["codigo"], "TRANSICION_INVALIDA")
        r = sec.patch(url, {"estado_validacion": "VALIDADA"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertNotIn("motivo_derivacion", r.data)  # la secretaria no ve contenido clínico

        cita_dest = self._cita(leng, hora=15)
        r = sec.patch(url, {"estado_validacion": "ATENDIDA", "id_cita": str(cita_dest.pk)}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["estado_validacion"], "ATENDIDA")

    def test_rechazo_exige_motivo(self):
        evo = self._crear_evolucion().data["id_evolucion"]
        leng, _ = _especialista(C.AREA_LENGUAJE, "Terapia de Lenguaje")
        did = self.api.post(
            f"{BASE}/pacientes/{self.paciente.pk}/derivaciones/",
            {"id_evolucion": evo, "id_especialidad_destino": str(leng.especialidad_id),
             "motivo_derivacion": "Evaluación de lenguaje"}, format="json",
        ).data["id_derivacion"]
        gerente = APIClient()
        gerente.force_authenticate(_usuario(C.ROL_GERENTE))
        r = gerente.patch(f"{BASE}/derivaciones/{did}/estado/", {"estado_validacion": "RECHAZADA"}, format="json")
        self.assertEqual(r.data["codigo"], "MOTIVO_REQUERIDO")


class CatalogoTests(Base):
    def test_busqueda_por_codigo_y_texto_sin_tildes(self):
        r = self.api.get(f"{BASE}/catalogo-cie10/?q=autismo")
        self.assertIn("F84.0", [x["codigo"] for x in r.data["resultados"]])
        r = self.api.get(f"{BASE}/catalogo-cie10/?q=f90")
        self.assertEqual(r.data["resultados"][0]["codigo"], "F90.0")


class EvolucionCierraCitaTransactionTests(TransactionTestCase):
    """Verifica con commit real (on_commit) que firmar_cerrar transiciona la cita a ATENDIDA en PKG-02."""

    def _fixture_teardown(self):
        with connection.cursor() as cursor:
            cursor.execute('ALTER TABLE "TB_AUDITORIA_LOGS" DISABLE TRIGGER trg_auditoria_no_truncate')
        try:
            super()._fixture_teardown()
        finally:
            with connection.cursor() as cursor:
                cursor.execute('ALTER TABLE "TB_AUDITORIA_LOGS" ENABLE TRIGGER trg_auditoria_no_truncate')

    def test_firmar_cerrar_dispara_on_commit_y_pasa_cita_a_atendida_idempotente(self):
        from .signals import evolucion_cerrada

        apoderado_p = _persona("Mamá", "Transaccion", date(1990, 1, 1))
        apoderado = Apoderado.objects.create(persona=apoderado_p, vinculo_parentesco="MADRE")
        paciente = Paciente.objects.create(persona=_persona("Nino", "Transaccion"), apoderado=apoderado)
        Consentimiento.objects.create(
            paciente=paciente, apoderado=apoderado, tipo_consentimiento="GENERAL",
            firmado=True, vigente=True, fecha_firma=timezone.now(),
        )
        esp, user = _especialista()
        horario = Horario.objects.create(
            especialista=esp, fecha=date.today(), hora_inicio=time(10), hora_fin=time(10, 30)
        )
        cita = Cita.objects.create(
            paciente=paciente, especialista=esp, horario=horario, modalidad="PRESENCIAL",
            estado_cita=C.CITA_EN_ATENCION, motivo_consulta="Control real",
        )

        api = APIClient()
        api.force_authenticate(user)
        evo_resp = api.post(
            f"{BASE}/pacientes/{paciente.pk}/evoluciones/",
            {
                "id_cita": str(cita.pk),
                "anamnesis": "Relato completo",
                "examen_fisico_mental": "Examen normal",
                "plan_terapeutico": "Seguimiento",
            },
            format="json",
        )
        self.assertEqual(evo_resp.status_code, 201, evo_resp.data)
        evo_id = evo_resp.data["id_evolucion"]

        diag_resp = api.post(
            f"{BASE}/evoluciones/{evo_id}/diagnosticos/",
            {"codigo_cie10": "F84.0", "tipo_diagnostico": "PRESUNTIVO"},
            format="json",
        )
        self.assertEqual(diag_resp.status_code, 201, diag_resp.data)

        cierre_resp = api.post(f"{BASE}/evoluciones/{evo_id}/firmar-cerrar/")
        self.assertEqual(cierre_resp.status_code, 200, cierre_resp.data)

        cita.refresh_from_db()
        self.assertEqual(cita.estado_cita, "ATENDIDA")
        self.assertTrue(cita.elegible_liquidacion)
        self.assertEqual(
            HistorialCita.objects.filter(
                cita=cita, estado_anterior="EN_ATENCION", estado_nuevo="ATENDIDA"
            ).count(),
            1,
        )

        # Idempotencia: re-emitir la señal no debe fallar ni duplicar historial.
        evo = EvolucionSesion.objects.get(pk=evo_id)
        evolucion_cerrada.send(sender=EvolucionSesion, evolucion=evo, usuario=user)
        self.assertEqual(
            HistorialCita.objects.filter(
                cita=cita, estado_anterior="EN_ATENCION", estado_nuevo="ATENDIDA"
            ).count(),
            1,
        )
