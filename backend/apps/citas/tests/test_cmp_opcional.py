from django.test import TestCase

from apps.citas.models import Especialista

from .test_especialistas_api import _Api

BASE = "/api/v1/citas"


class CmpOpcionalTests(_Api, TestCase):
    def test_alta_sin_cmp_dos_veces_no_choca(self):
        for _ in range(2):
            datos = self.payload_nuevo()
            datos.pop("nro_colegiatura_cmp")
            r = self.como(self.admin).post(f"{BASE}/especialistas/", datos, format="json")
            self.assertEqual(r.status_code, 201, r.data)
            self.assertIsNone(r.data["nro_colegiatura_cmp"])

    def test_alta_con_cmp_vacio_se_guarda_como_null(self):
        r = self.como(self.admin).post(
            f"{BASE}/especialistas/", self.payload_nuevo(nro_colegiatura_cmp=""), format="json"
        )
        self.assertEqual(r.status_code, 201, r.data)
        self.assertIsNone(Especialista.objects.get(pk=r.data["id_especialista"]).nro_colegiatura_cmp)

    def test_vaciar_el_cmp_por_patch(self):
        for esp in (self.esp_b, self.especialista):  # dos vacíos a la vez: no deben chocar
            r = self.como(self.admin).patch(
                f"{BASE}/especialistas/{esp.pk}/", {"nro_colegiatura_cmp": ""}, format="json"
            )
            self.assertEqual(r.status_code, 200, r.data)
            self.assertIsNone(r.data["nro_colegiatura_cmp"])
            esp.refresh_from_db()
            self.assertIsNone(esp.nro_colegiatura_cmp)

    def test_un_cmp_informado_sigue_siendo_unico(self):
        r = self.como(self.admin).post(
            f"{BASE}/especialistas/",
            self.payload_nuevo(nro_colegiatura_cmp=self.especialista.nro_colegiatura_cmp),
            format="json",
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("nro_colegiatura_cmp", r.data)