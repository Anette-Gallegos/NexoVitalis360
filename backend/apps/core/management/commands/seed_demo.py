"""
Management command idempotente para poblar NexoVitalis360 con datos sintéticos
realistas (ambientados en Perú) cubriendo los paquetes PKG-01 a PKG-06 y
auditoría forense.

Uso:
    python manage.py seed_demo
    python manage.py seed_demo --reset
"""
from __future__ import annotations

import hashlib
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import connection, transaction
from django.db.models import Max
from django.utils import timezone

from apps.citas import constants as C_CITAS
from apps.citas.models import (
    Cita,
    EnlaceVideoconferencia,
    Especialidad,
    Especialista,
    HistorialCita,
    Horario,
    NotificacionCita,
)
from apps.core import audit
from apps.core.models import (
    AuditoriaLog,
    Permiso,
    Persona,
    Rol,
    RolPermiso,
    Usuario,
)
from apps.filiacion import constants as C_FIL
from apps.filiacion.models import (
    Apoderado,
    CampanaSalud,
    Consentimiento,
    Paciente,
    Pretriaje,
)
from apps.filiacion.rules import calcular_imc
from apps.finanzas import constants as C_FIN
from apps.finanzas import services as S_FIN
from apps.finanzas.models import (
    ComprobantePago,
    ConvenioDescuento,
    LiquidacionHonorarios,
    PagoVoucher,
    PaqueteSesiones,
    SecuenciaComprobante,
)
from apps.historia_clinica import constants as C_HC
from apps.historia_clinica.models import (
    DerivacionClinica,
    DiagnosticoCIE10,
    EvolucionSesion,
    HistoriaClinica,
    RecetaMedica,
)
from apps.telemedicina import constants as C_TELE
from apps.telemedicina.models import EncuestaSatisfaccion

PASSWORD_DEMO = "Demo2026*"

DEMO_USERNAMES = [
    "admin.demo",
    "esp.neuropediatria",
    "esp.lenguaje",
    "esp.psicologia",
    "esp.ocupacional",
    "esp.psicopedagogia",
    "esp.pediatria",
    "esp.nutricion",
    "admision.lima",
    "admision.arequipa",
]

DEMO_DNIS = [
    # Staff (10)
    "40112233",
    "41223344",
    "42334455",
    "43445566",
    "44556677",
    "45667788",
    "46112233",
    "46223344",
    "46334455",
    "46445566",
    # Apoderados (25)
    *(f"461000{i:02d}" for i in range(1, 26)),
    # Pacientes (40)
    *(f"701000{i:02d}" for i in range(1, 41)),
]

DEMO_ESPECIALIDADES = [
    "Neuropediatría",
    "Terapia de Lenguaje",
    "Psicología Infantil",
    "Terapia Ocupacional",
    "Psicopedagogía",
    "Pediatría General",
    "Nutrición Infantil",
]


class Command(BaseCommand):
    help = "Puebla la base de datos con datos sintéticos de demostración (PKG-01 a PKG-06)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Elimina los datos de demostración previos antes de volver a poblar.",
        )

    def handle(self, *args, **options):
        if options["reset"]:
            self._reset_demo_data()

        token = audit.iniciar_contexto(ip="127.0.0.1", usuario=None)
        try:
            with transaction.atomic():
                roles = self._seed_roles_y_permisos()
                usuarios, especialistas = self._seed_usuarios_y_especialistas(roles)
                admin_user = usuarios["admin.demo"]
                audit.asignar_usuario(admin_user)

                horarios_map = self._seed_horarios(especialistas)
                apoderados, pacientes, campana = self._seed_filiacion(usuarios)
                citas = self._seed_citas(
                    pacientes, especialistas, horarios_map, usuarios
                )
                self._seed_historia_clinica(citas, especialistas, usuarios)
                self._seed_telemedicina(citas, apoderados)
                self._seed_finanzas(
                    pacientes, especialistas, citas, campana, usuarios
                )
                self._seed_auditoria_extra(usuarios)
        finally:
            audit.finalizar_contexto(token)

        self._imprimir_resumen(usuarios, pacientes, citas)

    # ───────────────────────── RESET ─────────────────────────
    def _reset_demo_data(self):
        self.stdout.write(self.style.WARNING("Limpiando datos de demostración previos..."))
        persona_ids = list(
            Persona.all_objects.filter(nro_documento__in=DEMO_DNIS).values_list(
                "id_persona", flat=True
            )
        )
        usuario_ids = list(
            Usuario.all_objects.filter(username__in=DEMO_USERNAMES).values_list(
                "id_usuario", flat=True
            )
        )
        cita_ids = list(
            Cita.all_objects.filter(codigo_cita__startswith="CIT-DEMO-").values_list(
                "id_cita", flat=True
            )
        )
        historia_ids = list(
            HistoriaClinica.all_objects.filter(
                nro_expediente_clinico__startswith="HC-DEMO-"
            ).values_list("id_historia", flat=True)
        )
        evol_ids = list(
            EvolucionSesion.all_objects.filter(
                historia_id__in=historia_ids
            ).values_list("id_evolucion", flat=True)
        )
        paquete_ids = list(
            PaqueteSesiones.all_objects.filter(
                paciente_id__in=persona_ids
            ).values_list("id_paquete", flat=True)
        )
        pago_ids = list(
            PagoVoucher.all_objects.filter(
                nro_operacion_bancaria__startswith="OP-DEMO-"
            ).values_list("id_pago", flat=True)
        )

        # Eliminación física ordenada de datos demo (no toca TB_AUDITORIA_LOGS porque es append-only)
        with transaction.atomic():
            with connection.cursor() as cursor:
                def delete_in(table, col, ids):
                    if not ids:
                        return
                    placeholders = ",".join(["%s"] * len(ids))
                    cursor.execute(
                        f'DELETE FROM "{table}" WHERE "{col}" IN ({placeholders})',
                        [str(x) for x in ids],
                    )

                delete_in("TB_ENCUESTAS_SATISFACCION", "id_cita", cita_ids)
                delete_in("TB_ENLACES_VIDEOCONFERENCIA", "id_cita", cita_ids)
                delete_in("TB_NOTIFICACIONES_CITAS", "id_cita", cita_ids)
                delete_in("TB_DIAGNOSTICOS_CIE10", "id_evolucion", evol_ids)
                delete_in("TB_RECETAS_MEDICAS", "id_evolucion", evol_ids)
                delete_in("TB_DOCUMENTOS_COMPLEMENTARIOS", "id_historia", historia_ids)
                delete_in("TB_DERIVACIONES_CLINICAS", "id_evolucion", evol_ids)
                delete_in("TB_EVOLUCIONES_SESION", "id_historia", historia_ids)
                delete_in("TB_HISTORIAS_CLINICAS", "id_historia", historia_ids)
                delete_in("TB_HISTORIAL_CITAS", "id_cita", cita_ids)
                delete_in("TB_COMPROBANTES_PAGO", "id_pago", pago_ids)
                delete_in("TB_PAGOS_VOUCHER", "id_pago", pago_ids)
                delete_in("TB_CITAS", "id_cita", cita_ids)
                delete_in("TB_LIQUIDACION_HONORARIOS", "id_especialista", persona_ids)
                delete_in("TB_PAQUETES_SESIONES", "id_paquete", paquete_ids)
                cursor.execute(
                    'DELETE FROM "TB_CONVENIOS_DESCUENTO" WHERE "institucion_aliada" LIKE %s',
                    ["%[DEMO]%"],
                )
                delete_in("TB_HORARIOS", "id_especialista", persona_ids)
                delete_in("TB_PRETRIAJE_CLINICO", "id_paciente", persona_ids)
                delete_in("TB_CONSENTIMIENTOS", "id_paciente", persona_ids)
                cursor.execute(
                    'DELETE FROM "TB_CAMPANAS_SALUD" WHERE "nombre" LIKE %s',
                    ["%[DEMO]%"],
                )
                delete_in("TB_PACIENTES", "id_paciente", persona_ids)
                delete_in("TB_APODERADOS", "id_apoderado", persona_ids)
                delete_in("TB_ESPECIALISTAS", "id_especialista", persona_ids)
                # No eliminamos TB_USUARIOS (ni sus TB_PERSONAS) si están referenciados por TB_AUDITORIA_LOGS
                cursor.execute(
                    """
                    DELETE FROM "TB_PERSONAS"
                    WHERE "nro_documento" = ANY(%s)
                      AND "id_persona" NOT IN (
                          SELECT "id_persona" FROM "TB_USUARIOS" WHERE "id_persona" IS NOT NULL
                      )
                    """,
                    [DEMO_DNIS],
                )

        self.stdout.write(self.style.SUCCESS("Datos de demostración previos limpiados."))

    # ───────────────────────── PKG-06: ROLES, PERMISOS, USUARIOS ─────────────────────────
    def _seed_roles_y_permisos(self) -> dict[str, Rol]:
        roles_def = (
            ("Gerente General", 100, "Acceso total a BI, auditoría, finanzas y configuración global."),
            ("Admin Medicina", 80, "Gestión de especialistas, agendas y supervisión clínica del área Medicina."),
            ("Admin Nutrición", 80, "Gestión de especialistas, agendas y supervisión clínica del área Nutrición."),
            ("Admin Psicología", 80, "Gestión de especialistas, agendas y supervisión clínica del área Psicología."),
            ("Administrador/Secretaria", 60, "Filiación, agendas, caja y facturación. Sin lectura de notas clínicas."),
            ("Especialista Clínico", 50, "Atención de sus propias citas, historia clínica, recetas y derivaciones."),
            ("Apoderado/Paciente", 10, "Portal restringido a sus menores vinculados."),
        )
        roles: dict[str, Rol] = {}
        for nombre, nivel, desc in roles_def:
            rol, _ = Rol.all_objects.get_or_create(
                nombre_rol=nombre,
                defaults={"nivel_acceso": nivel, "descripcion": desc},
            )
            if rol.eliminacion_logica:
                rol.eliminacion_logica = False
                rol.save(update_fields=["eliminacion_logica"])
            roles[nombre] = rol

        permisos_def = {
            "PKG-01.acceso": ("PKG-01", "Acceso a Filiación y Pre-triaje"),
            "PKG-02.acceso": ("PKG-02", "Acceso a Citas y agendas"),
            "PKG-03.acceso": ("PKG-03", "Acceso a Historia clínica"),
            "PKG-04.acceso": ("PKG-04", "Acceso a telemedicina y calidad"),
            "PKG-05.acceso": ("PKG-05", "Acceso a Finanzas"),
            "PKG-06.seguridad": ("PKG-06", "Gestión de usuarios y permisos"),
            "PKG-06.auditoria": ("PKG-06", "Consulta de auditoría forense"),
            "PKG-06.notificaciones": ("PKG-06", "Monitor de notificaciones"),
            "PKG-06.bi": ("PKG-06", "Reportes gerenciales"),
        }
        permisos: dict[str, Permiso] = {}
        for codigo, (modulo, desc) in permisos_def.items():
            perm, _ = Permiso.all_objects.get_or_create(
                codigo_permiso=codigo,
                defaults={"modulo": modulo, "descripcion": desc},
            )
            permisos[codigo] = perm

        matriz = {
            "Gerente General": list(permisos.keys()),
            "Admin Medicina": ["PKG-01.acceso", "PKG-02.acceso", "PKG-03.acceso", "PKG-04.acceso", "PKG-05.acceso", "PKG-06.bi"],
            "Admin Nutrición": ["PKG-01.acceso", "PKG-02.acceso", "PKG-03.acceso", "PKG-04.acceso", "PKG-05.acceso", "PKG-06.bi"],
            "Admin Psicología": ["PKG-01.acceso", "PKG-02.acceso", "PKG-03.acceso", "PKG-04.acceso", "PKG-05.acceso", "PKG-06.bi"],
            "Administrador/Secretaria": ["PKG-01.acceso", "PKG-02.acceso", "PKG-05.acceso", "PKG-06.notificaciones"],
            "Especialista Clínico": ["PKG-01.acceso", "PKG-02.acceso", "PKG-03.acceso", "PKG-04.acceso"],
            "Apoderado/Paciente": ["PKG-01.acceso", "PKG-02.acceso", "PKG-04.acceso"],
        }
        for nombre_rol, codigos in matriz.items():
            rol = roles[nombre_rol]
            for cod in codigos:
                RolPermiso.objects.get_or_create(rol=rol, permiso=permisos[cod])
            if not rol.matriz_configurada:
                rol.matriz_configurada = True
                rol.save(update_fields=["matriz_configurada"])

        return roles

    def _get_or_create_persona(self, dni: str, defaults: dict) -> Persona:
        persona, creado = Persona.all_objects.get_or_create(
            nro_documento=dni,
            defaults={"tipo_documento": Persona.TipoDocumento.DNI, **defaults},
        )
        if not creado and persona.eliminacion_logica:
            persona.eliminacion_logica = False
            persona.save(update_fields=["eliminacion_logica"])
        return persona

    def _get_or_create_usuario(self, username: str, email: str, rol: Rol, persona: Persona) -> Usuario:
        usuario = Usuario.all_objects.filter(username=username).first()
        if usuario is None:
            usuario = Usuario.objects.create_user(
                username=username,
                email=email,
                password=PASSWORD_DEMO,
                rol=rol,
                persona=persona,
            )
        else:
            changed = False
            if usuario.eliminacion_logica:
                usuario.eliminacion_logica = False
                changed = True
            if usuario.rol_id != rol.pk:
                usuario.rol = rol
                changed = True
            if usuario.persona_id != persona.pk:
                usuario.persona = persona
                changed = True
            if not usuario.activo:
                usuario.activo = True
                changed = True
            if changed:
                usuario.save()
        return usuario

    def _seed_usuarios_y_especialistas(
        self, roles: dict[str, Rol]
    ) -> tuple[dict[str, Usuario], dict[str, Especialista]]:
        esp_defs = [
            ("Neuropediatría", C_CITAS.AreaClinica.MEDICINA, 45),
            ("Terapia de Lenguaje", C_CITAS.AreaClinica.LENGUAJE, 45),
            ("Psicología Infantil", C_CITAS.AreaClinica.PSICOLOGIA, 45),
            ("Terapia Ocupacional", C_CITAS.AreaClinica.ESTIMULACION, 45),
            ("Psicopedagogía", C_CITAS.AreaClinica.PSICOLOGIA, 45),
            ("Pediatría General", C_CITAS.AreaClinica.MEDICINA, 45),
            ("Nutrición Infantil", C_CITAS.AreaClinica.NUTRICION, 45),
        ]
        especialidades: dict[str, Especialidad] = {}
        for nombre, area, duracion in esp_defs:
            esp_obj, _ = Especialidad.objects.get_or_create(
                nombre=nombre,
                defaults={"area_clinica": area, "duracion_default_min": duracion},
            )
            especialidades[nombre] = esp_obj

        staff_specs = [
            {
                "username": "admin.demo",
                "email": "admin.demo@nexovitalis360.pe",
                "rol": "Gerente General",
                "dni": "40112233",
                "nombres": "Carlos Eduardo",
                "apellidos": "Mendoza Quispe",
                "sexo": "M",
                "fecha_nacimiento": date(1982, 5, 14),
                "telefono": "+51 999111222",
                "direccion": "Av. Javier Prado Este 1450, San Isidro, Lima",
            },
            {
                "username": "esp.neuropediatria",
                "email": "valeria.paredes@nexovitalis360.pe",
                "rol": "Especialista Clínico",
                "dni": "41223344",
                "nombres": "Valeria Sofía",
                "apellidos": "Paredes Huamán",
                "sexo": "F",
                "fecha_nacimiento": date(1985, 8, 22),
                "telefono": "+51 988222333",
                "direccion": "Calle Los Pinos 312, Miraflores, Lima",
                "especialidad": "Neuropediatría",
                "cmp": "CMP-054321",
                "rne": "RNE-028910",
                "tarifa": Decimal("180.00"),
                "honorario": Decimal("65.00"),
            },
            {
                "username": "esp.lenguaje",
                "email": "sofia.ramirez@nexovitalis360.pe",
                "rol": "Especialista Clínico",
                "dni": "42334455",
                "nombres": "Sofía Luciana",
                "apellidos": "Ramírez Chávez",
                "sexo": "F",
                "fecha_nacimiento": date(1990, 3, 10),
                "telefono": "+51 977333444",
                "direccion": "Av. Benavides 2140, Santiago de Surco, Lima",
                "especialidad": "Terapia de Lenguaje",
                "cmp": "CTMP-08412",
                "rne": "RNE-TL-412",
                "tarifa": Decimal("120.00"),
                "honorario": Decimal("60.00"),
            },
            {
                "username": "esp.psicologia",
                "email": "diego.fernandez@nexovitalis360.pe",
                "rol": "Especialista Clínico",
                "dni": "43445566",
                "nombres": "Diego Alejandro",
                "apellidos": "Fernández Salazar",
                "sexo": "M",
                "fecha_nacimiento": date(1987, 11, 4),
                "telefono": "+51 966444555",
                "direccion": "Av. Ejército 710, Yanahuara, Arequipa",
                "especialidad": "Psicología Infantil",
                "cmp": "CPsP-19402",
                "rne": "RNE-PI-105",
                "tarifa": Decimal("140.00"),
                "honorario": Decimal("60.00"),
            },
            {
                "username": "admision.lima",
                "email": "lucia.torres@nexovitalis360.pe",
                "rol": "Administrador/Secretaria",
                "dni": "44556677",
                "nombres": "Lucía Andrea",
                "apellidos": "Torres Vargas",
                "sexo": "F",
                "fecha_nacimiento": date(1994, 2, 19),
                "telefono": "+51 955555666",
                "direccion": "Jr. Camaná 480, Cercado de Lima, Lima",
            },
            {
                "username": "admision.arequipa",
                "email": "mateo.rojas@nexovitalis360.pe",
                "rol": "Administrador/Secretaria",
                "dni": "45667788",
                "nombres": "Mateo Sebastián",
                "apellidos": "Rojas Castillo",
                "sexo": "M",
                "fecha_nacimiento": date(1995, 7, 28),
                "telefono": "+51 944666777",
                "direccion": "Calle Mercaderes 225, Cercado, Arequipa",
            },
            {
                "username": "esp.ocupacional",
                "email": "mariana.castro@nexovitalis360.pe",
                "rol": "Especialista Clínico",
                "dni": "46112233",
                "nombres": "Mariana Lucía",
                "apellidos": "Castro Delgado",
                "sexo": "F",
                "fecha_nacimiento": date(1989, 4, 17),
                "telefono": "+51 933777888",
                "direccion": "Av. Angamos Oeste 620, Miraflores, Lima",
                "especialidad": "Terapia Ocupacional",
                "cmp": "CTMP-11204",
                "rne": "RNE-TO-204",
                "tarifa": Decimal("130.00"),
                "honorario": Decimal("60.00"),
            },
            {
                "username": "esp.psicopedagogia",
                "email": "andres.vargas@nexovitalis360.pe",
                "rol": "Especialista Clínico",
                "dni": "46223344",
                "nombres": "Andrés Felipe",
                "apellidos": "Vargas Mendoza",
                "sexo": "M",
                "fecha_nacimiento": date(1986, 9, 12),
                "telefono": "+51 922888999",
                "direccion": "Calle Los Sauces 415, San Borja, Lima",
                "especialidad": "Psicopedagogía",
                "cmp": "CPsP-22180",
                "rne": "RNE-PP-308",
                "tarifa": Decimal("125.00"),
                "honorario": Decimal("60.00"),
            },
            {
                "username": "esp.pediatria",
                "email": "ricardo.quispe@nexovitalis360.pe",
                "rol": "Especialista Clínico",
                "dni": "46334455",
                "nombres": "Ricardo Alonso",
                "apellidos": "Quispe Mamani",
                "sexo": "M",
                "fecha_nacimiento": date(1981, 1, 25),
                "telefono": "+51 911999000",
                "direccion": "Av. Trinidad Morán 120, Cayma, Arequipa",
                "especialidad": "Pediatría General",
                "cmp": "CMP-049812",
                "rne": "RNE-024115",
                "tarifa": Decimal("150.00"),
                "honorario": Decimal("65.00"),
            },
            {
                "username": "esp.nutricion",
                "email": "claudia.herrera@nexovitalis360.pe",
                "rol": "Especialista Clínico",
                "dni": "46445566",
                "nombres": "Claudia Paola",
                "apellidos": "Herrera Soto",
                "sexo": "F",
                "fecha_nacimiento": date(1991, 6, 8),
                "telefono": "+51 900111222",
                "direccion": "Av. Petit Thouars 2840, San Isidro, Lima",
                "especialidad": "Nutrición Infantil",
                "cmp": "CNP-07654",
                "rne": "RNE-NI-118",
                "tarifa": Decimal("110.00"),
                "honorario": Decimal("60.00"),
            },
        ]

        usuarios: dict[str, Usuario] = {}
        especialistas: dict[str, Especialista] = {}
        for item in staff_specs:
            persona = self._get_or_create_persona(
                item["dni"],
                {
                    "nombres": item["nombres"],
                    "apellidos": item["apellidos"],
                    "sexo": item["sexo"],
                    "fecha_nacimiento": item["fecha_nacimiento"],
                    "telefono": item["telefono"],
                    "email": item["email"],
                    "direccion": item["direccion"],
                },
            )
            usuario = self._get_or_create_usuario(
                item["username"], item["email"], roles[item["rol"]], persona
            )
            usuarios[item["username"]] = usuario

            if "especialidad" in item:
                esp_obj, _ = Especialista.objects.get_or_create(
                    persona=persona,
                    defaults={
                        "especialidad": especialidades[item["especialidad"]],
                        "nro_colegiatura_cmp": item["cmp"],
                        "rne_subespecialidad": item["rne"],
                        "tarifa_base_consulta": item["tarifa"],
                        "porcentaje_honorario": item["honorario"],
                        "activo": True,
                    },
                )
                especialistas[item["username"]] = esp_obj

        return usuarios, especialistas

    # ───────────────────────── HORARIOS ─────────────────────────
    def _seed_horarios(
        self, especialistas: dict[str, Especialista]
    ) -> dict[tuple[str, date, time], Horario]:
        hoy = timezone.now().astimezone(C_CITAS.TZ_LIMA).date()
        dias_recientes = list(range(-6, 8))
        dias_historicos = list(range(-150, -6, 5))
        franjas_recientes = [
            (time(9, 0), time(9, 45)),
            (time(10, 0), time(10, 45)),
            (time(11, 0), time(11, 45)),
            (time(15, 0), time(15, 45)),
            (time(16, 0), time(16, 45)),
        ]
        franjas_historicas = franjas_recientes[:4]
        ubicaciones = {
            "esp.neuropediatria": "Consultorio 201 - Sede San Isidro, Lima",
            "esp.lenguaje": "Sala Terapia L-03 - Sede San Isidro, Lima",
            "esp.psicologia": "Consultorio P-02 - Sede Yanahuara, Arequipa",
            "esp.ocupacional": "Sala TO-01 - Sede San Isidro, Lima",
            "esp.psicopedagogia": "Consultorio PP-04 - Sede San Isidro, Lima",
            "esp.pediatria": "Consultorio 105 - Sede Yanahuara, Arequipa",
            "esp.nutricion": "Consultorio N-02 - Sede San Isidro, Lima",
        }
        horarios_map: dict[tuple[str, date, time], Horario] = {}
        for esp_key, esp in especialistas.items():
            for offset in dias_recientes:
                fecha = hoy + timedelta(days=offset)
                for h_ini, h_fin in franjas_recientes:
                    hor, _ = Horario.objects.get_or_create(
                        especialista=esp,
                        fecha=fecha,
                        hora_inicio=h_ini,
                        defaults={
                            "hora_fin": h_fin,
                            "consultorio_ubicacion": ubicaciones[esp_key],
                            "estado_slot": C_CITAS.EstadoSlot.LIBRE,
                        },
                    )
                    horarios_map[(esp_key, fecha, h_ini)] = hor
            for offset in dias_historicos:
                fecha = hoy + timedelta(days=offset)
                for h_ini, h_fin in franjas_historicas:
                    hor, _ = Horario.objects.get_or_create(
                        especialista=esp,
                        fecha=fecha,
                        hora_inicio=h_ini,
                        defaults={
                            "hora_fin": h_fin,
                            "consultorio_ubicacion": ubicaciones[esp_key],
                            "estado_slot": C_CITAS.EstadoSlot.LIBRE,
                        },
                    )
                    horarios_map[(esp_key, fecha, h_ini)] = hor
        return horarios_map

    # ───────────────────────── PKG-01: FILIACIÓN Y PRE-TRIAJE ─────────────────────────
    def _seed_filiacion(
        self, usuarios: dict[str, Usuario]
    ) -> tuple[dict[str, Apoderado], dict[str, Paciente], CampanaSalud]:
        hoy = timezone.now().astimezone(C_CITAS.TZ_LIMA).date()
        admision = usuarios["admision.lima"]
        esp_neuro = usuarios["esp.neuropediatria"]

        campana, _ = CampanaSalud.objects.get_or_create(
            nombre="Campaña Neurodesarrollo Lima-Arequipa 2026 [DEMO]",
            defaults={
                "descripcion": "Evaluación integral pediátrica con 15% de descuento.",
                "especialidad_objetivo": "Neuropediatría",
                "fecha_inicio": hoy - timedelta(days=15),
                "fecha_fin": hoy + timedelta(days=45),
                "descuento_porcentaje": Decimal("15.00"),
                "cupos_totales": 80,
                "activo": True,
                "registrado_por": admision,
            },
        )

        apoderados_data = [
            ("46100001", "Rosa María", "Quispe Condori", "F", "+51 981000001", "Av. Arequipa 1250, Lince, Lima", Apoderado.Vinculo.MADRE, "Contadora"),
            ("46100002", "Jorge Luis", "León Huamán", "M", "+51 981000002", "Calle Las Begonias 410, San Isidro, Lima", Apoderado.Vinculo.PADRE, "Ingeniero Civil"),
            ("46100003", "Patricia Elena", "Gutiérrez Silva", "F", "+51 981000003", "Av. Brasil 2340, Magdalena, Lima", Apoderado.Vinculo.MADRE, "Docente"),
            ("46100004", "Miguel Ángel", "Cárdenas Ramos", "M", "+51 981000004", "Urb. Cayma Mz B Lt 12, Arequipa", Apoderado.Vinculo.PADRE, "Administrador"),
            ("46100005", "Carmen Luz", "Salazar Chávez", "F", "+51 981000005", "Av. La Marina 1890, San Miguel, Lima", Apoderado.Vinculo.MADRE, "Enfermera"),
            ("46100006", "Roberto Carlos", "Espinoza Ríos", "M", "+51 981000006", "Av. Dolores 315, José Luis Bustamante, Arequipa", Apoderado.Vinculo.PADRE, "Arquitecto"),
            ("46100007", "Andrea Sofía", "Navarro Pérez", "F", "+51 981000007", "Calle Bolívar 520, Miraflores, Lima", Apoderado.Vinculo.MADRE, "Diseñadora"),
            ("46100008", "Fernando José", "Flores Mamani", "M", "+51 981000008", "Urb. Paucarpata 118, Arequipa", Apoderado.Vinculo.PADRE, "Comerciante"),
            ("46100009", "Milagros Beatriz", "Díaz Cruz", "F", "+51 981000009", "Av. Universitaria 3210, Los Olivos, Lima", Apoderado.Vinculo.MADRE, "Abogada"),
            ("46100010", "Hugo Enrique", "Morales Vega", "M", "+51 981000010", "Calle Real 890, Surco, Lima", Apoderado.Vinculo.TUTOR_LEGAL, "Economista"),
            ("46100011", "Claudia Vanessa", "Paredes Gómez", "F", "+51 981000011", "Av. Caminos del Inca 1420, Surco, Lima", Apoderado.Vinculo.MADRE, "Médico"),
            ("46100012", "Luis Alberto", "Mendoza Silva", "M", "+51 981000012", "Jr. Zepita 540, Trujillo", Apoderado.Vinculo.PADRE, "Contador"),
            ("46100013", "Sandra Paola", "Ríos Chávez", "F", "+51 981000013", "Av. Pardo 780, Miraflores, Lima", Apoderado.Vinculo.MADRE, "Psicóloga"),
            ("46100014", "Óscar Daniel", "Vega Morales", "M", "+51 981000014", "Calle Schell 310, Miraflores, Lima", Apoderado.Vinculo.PADRE, "Empresario"),
            ("46100015", "Verónica Isabel", "Castillo Núñez", "F", "+51 981000015", "Av. Salaverry 2100, Jesús María, Lima", Apoderado.Vinculo.MADRE, "Arquitecta"),
            ("46100016", "Gustavo Adolfo", "Herrera López", "M", "+51 981000016", "Urb. Magisterial B-14, Yanahuara, Arequipa", Apoderado.Vinculo.PADRE, "Ingeniero Industrial"),
            ("46100017", "Natalia Lorena", "Quispe Torres", "F", "+51 981000017", "Av. Petit Thouars 1650, Lince, Lima", Apoderado.Vinculo.MADRE, "Periodista"),
            ("46100018", "Eduardo Martín", "Soto Ramírez", "M", "+51 981000018", "Av. La Molina 980, La Molina, Lima", Apoderado.Vinculo.PADRE, "Gerente Comercial"),
            ("46100019", "Fiorella Estefanía", "Delgado Cruz", "F", "+51 981000019", "Calle Los Eucaliptos 220, San Isidro, Lima", Apoderado.Vinculo.MADRE, "Química Farmacéutica"),
            ("46100020", "Raúl Ernesto", "Campos Aguilar", "M", "+51 981000020", "Av. Ejercito 1120, Cayma, Arequipa", Apoderado.Vinculo.PADRE, "Docente Universitario"),
            ("46100021", "Karla Ximena", "Valdivia Ponce", "F", "+51 981000021", "Av. Tomás Marsano 2890, Surquillo, Lima", Apoderado.Vinculo.MADRE, "Administradora"),
            ("46100022", "César Augusto", "Ortega Medina", "M", "+51 981000022", "Calle Las Camelias 450, San Isidro, Lima", Apoderado.Vinculo.PADRE, "Abogado"),
            ("46100023", "Diana Carolina", "Rojas Benítez", "F", "+51 981000023", "Av. San Borja Sur 610, San Borja, Lima", Apoderado.Vinculo.MADRE, "Odontóloga"),
            ("46100024", "Héctor Javier", "Peña Zevallos", "M", "+51 981000024", "Av. Goyoneche 330, Cercado, Arequipa", Apoderado.Vinculo.PADRE, "Médico Veterinario"),
            ("46100025", "Mónica Gabriela", "Acosta Farfán", "F", "+51 981000025", "Av. Angamos Este 1920, Surquillo, Lima", Apoderado.Vinculo.TUTOR_LEGAL, "Educadora"),
        ]

        apoderados: dict[str, Apoderado] = {}
        for dni, nom, apl, sexo, tel, dir_, vinc, ocup in apoderados_data:
            p = self._get_or_create_persona(
                dni,
                {
                    "nombres": nom,
                    "apellidos": apl,
                    "sexo": sexo,
                    "fecha_nacimiento": date(1986, 4, 12),
                    "telefono": tel,
                    "email": f"apod.{dni}@demo.nexovitalis360.pe",
                    "direccion": dir_,
                },
            )
            apod, _ = Apoderado.objects.get_or_create(
                persona=p,
                defaults={
                    "vinculo_parentesco": vinc,
                    "ocupacion": ocup,
                    "contacto_emergencia": f"{nom} {apl} ({tel})",
                    "estado": Apoderado.Estado.ACTIVO,
                },
            )
            apoderados[dni] = apod

        # 14 pacientes pediátricos (1 a 15 años)
        # Claves especiales:
        # - 70100001: Habilitado estándar (principal para demo)
        # - 70100002: Alerta Roja activa (alerta_roja=True)
        # - 70100012: Activo SIN consentimiento firmado
        # - 70100013: Inactivo
        # - 70100014: Reingreso
        pacientes_data = [
            {
                "dni": "70100001", "cod": "PAC-DEMO-001", "apod": "46100001",
                "nom": "Thiago Alonso", "apl": "Mendoza Quispe", "sexo": "M", "edad_anios": 6,
                "sangre": "O+", "colegio": "IEP San Agustín - 1ro Primaria",
                "estado": C_FIL.ESTADO_ACTIVO, "tea": False, "tdah": True, "psic": False,
                "alerta_roja": False, "clas": C_FIL.CLAS_VERDE, "temp": Decimal("36.6"), "sat": 98,
                "peso": Decimal("21.50"), "talla": Decimal("116.00"), "fc": 92, "conds": [],
                "consentimiento": True, "tipo_cons": [Consentimiento.Tipo.GENERAL, Consentimiento.Tipo.TELECONSULTA],
            },
            {
                "dni": "70100002", "cod": "PAC-DEMO-002", "apod": "46100002",
                "nom": "Mateo Sebastián", "apl": "León Huamán", "sexo": "M", "edad_anios": 8,
                "sangre": "A+", "colegio": "Colegio Markham - 3ro Primaria",
                "estado": C_FIL.ESTADO_ACTIVO, "tea": False, "tdah": False, "psic": True,
                "alerta_roja": True, "clas": C_FIL.CLAS_ROJO, "temp": Decimal("38.8"), "sat": 90,
                "peso": Decimal("26.00"), "talla": Decimal("128.00"), "fc": 118,
                "conds": ["epilepsia_severa"],
                "consentimiento": True, "tipo_cons": [Consentimiento.Tipo.GENERAL],
            },
            {
                "dni": "70100003", "cod": "PAC-DEMO-003", "apod": "46100003",
                "nom": "Luciana Valeria", "apl": "Gutiérrez Silva", "sexo": "F", "edad_anios": 4,
                "sangre": "O+", "colegio": "Nido Pequeños Pasos - Inicial 4 años",
                "estado": C_FIL.ESTADO_ACTIVO, "tea": True, "tdah": False, "psic": False,
                "alerta_roja": False, "clas": C_FIL.CLAS_VERDE, "temp": Decimal("36.5"), "sat": 99,
                "peso": Decimal("16.40"), "talla": Decimal("103.00"), "fc": 100, "conds": [],
                "consentimiento": True, "tipo_cons": [Consentimiento.Tipo.GENERAL, Consentimiento.Tipo.TERAPIA],
            },
            {
                "dni": "70100004", "cod": "PAC-DEMO-004", "apod": "46100004",
                "nom": "Joaquín Emiliano", "apl": "Cárdenas Ramos", "sexo": "M", "edad_anios": 11,
                "sangre": "B+", "colegio": "Colegio La Salle Arequipa - 6to Primaria",
                "estado": C_FIL.ESTADO_ACTIVO, "tea": False, "tdah": True, "psic": False,
                "alerta_roja": False, "clas": C_FIL.CLAS_VERDE, "temp": Decimal("36.7"), "sat": 98,
                "peso": Decimal("36.20"), "talla": Decimal("144.00"), "fc": 84, "conds": [],
                "consentimiento": True, "tipo_cons": [Consentimiento.Tipo.GENERAL, Consentimiento.Tipo.TELECONSULTA],
            },
            {
                "dni": "70100005", "cod": "PAC-DEMO-005", "apod": "46100005",
                "nom": "Antonella Sofía", "apl": "Salazar Chávez", "sexo": "F", "edad_anios": 7,
                "sangre": "O-", "colegio": "IEP Santa Rosa - 2do Primaria",
                "estado": C_FIL.ESTADO_ACTIVO, "tea": False, "tdah": False, "psic": False,
                "alerta_roja": False, "clas": C_FIL.CLAS_AMARILLO, "temp": Decimal("37.6"), "sat": 96,
                "peso": Decimal("23.10"), "talla": Decimal("121.00"), "fc": 98, "conds": ["rinorrea_leve"],
                "consentimiento": True, "tipo_cons": [Consentimiento.Tipo.GENERAL, Consentimiento.Tipo.TELECONSULTA],
            },
            {
                "dni": "70100006", "cod": "PAC-DEMO-006", "apod": "46100006",
                "nom": "Gael Alejandro", "apl": "Espinoza Ríos", "sexo": "M", "edad_anios": 3,
                "sangre": "A+", "colegio": "Estimulación Temprana Arequipa",
                "estado": C_FIL.ESTADO_ACTIVO, "tea": True, "tdah": False, "psic": False,
                "alerta_roja": False, "clas": C_FIL.CLAS_VERDE, "temp": Decimal("36.4"), "sat": 99,
                "peso": Decimal("14.80"), "talla": Decimal("96.00"), "fc": 105, "conds": [],
                "consentimiento": True, "tipo_cons": [Consentimiento.Tipo.GENERAL, Consentimiento.Tipo.TERAPIA],
            },
            {
                "dni": "70100007", "cod": "PAC-DEMO-007", "apod": "46100001",
                "nom": "Briana Camila", "apl": "Mendoza Quispe", "sexo": "F", "edad_anios": 13,
                "sangre": "O+", "colegio": "Colegio Teresa González de Fanning - 2do Sec",
                "estado": C_FIL.ESTADO_ACTIVO, "tea": False, "tdah": False, "psic": True,
                "alerta_roja": False, "clas": C_FIL.CLAS_VERDE, "temp": Decimal("36.6"), "sat": 98,
                "peso": Decimal("45.00"), "talla": Decimal("154.00"), "fc": 78, "conds": [],
                "consentimiento": True, "tipo_cons": [Consentimiento.Tipo.GENERAL, Consentimiento.Tipo.TELECONSULTA],
            },
            {
                "dni": "70100008", "cod": "PAC-DEMO-008", "apod": "46100003",
                "nom": "Adrián Marcelo", "apl": "Gutiérrez Silva", "sexo": "M", "edad_anios": 9,
                "sangre": "AB+", "colegio": "IEP Claretiano - 4to Primaria",
                "estado": C_FIL.ESTADO_ACTIVO, "tea": False, "tdah": False, "psic": False,
                "alerta_roja": False, "clas": C_FIL.CLAS_VERDE, "temp": Decimal("36.5"), "sat": 99,
                "peso": Decimal("29.50"), "talla": Decimal("133.00"), "fc": 88, "conds": [],
                "consentimiento": True, "tipo_cons": [Consentimiento.Tipo.GENERAL],
            },
            {
                "dni": "70100009", "cod": "PAC-DEMO-009", "apod": "46100004",
                "nom": "Mía Isabella", "apl": "Cárdenas Ramos", "sexo": "F", "edad_anios": 2,
                "sangre": "O+", "colegio": "Guardería Mi Mundo - 2 años",
                "estado": C_FIL.ESTADO_ACTIVO, "tea": False, "tdah": False, "psic": False,
                "alerta_roja": False, "clas": C_FIL.CLAS_VERDE, "temp": Decimal("36.7"), "sat": 99,
                "peso": Decimal("12.20"), "talla": Decimal("87.00"), "fc": 110, "conds": [],
                "consentimiento": True, "tipo_cons": [Consentimiento.Tipo.GENERAL, Consentimiento.Tipo.TERAPIA],
            },
            {
                "dni": "70100010", "cod": "PAC-DEMO-010", "apod": "46100010",
                "nom": "Rodrigo Nicolás", "apl": "Morales Vega", "sexo": "M", "edad_anios": 14,
                "sangre": "A-", "colegio": "Colegio Inmaculada - 3ro Secundaria",
                "estado": C_FIL.ESTADO_ACTIVO, "tea": False, "tdah": True, "psic": True,
                "alerta_roja": False, "clas": C_FIL.CLAS_VERDE, "temp": Decimal("36.5"), "sat": 98,
                "peso": Decimal("51.00"), "talla": Decimal("162.00"), "fc": 76, "conds": [],
                "consentimiento": True, "tipo_cons": [Consentimiento.Tipo.GENERAL, Consentimiento.Tipo.TELECONSULTA],
            },
            {
                "dni": "70100011", "cod": "PAC-DEMO-011", "apod": "46100005",
                "nom": "Emma Fernanda", "apl": "Salazar Chávez", "sexo": "F", "edad_anios": 5,
                "sangre": "O+", "colegio": "IEI Los Jardines - Inicial 5 años",
                "estado": C_FIL.ESTADO_ACTIVO, "tea": False, "tdah": False, "psic": False,
                "alerta_roja": False, "clas": C_FIL.CLAS_VERDE, "temp": Decimal("36.6"), "sat": 99,
                "peso": Decimal("18.50"), "talla": Decimal("109.00"), "fc": 96, "conds": [],
                "consentimiento": True, "tipo_cons": [Consentimiento.Tipo.GENERAL],
            },
            {
                "dni": "70100012", "cod": "PAC-DEMO-012", "apod": "46100007",
                "nom": "Valentina Zoe", "apl": "Navarro Pérez", "sexo": "F", "edad_anios": 7,
                "sangre": "B+", "colegio": "Colegio Villa María - 2do Primaria",
                "estado": C_FIL.ESTADO_ACTIVO, "tea": False, "tdah": False, "psic": False,
                "alerta_roja": False, "clas": C_FIL.CLAS_VERDE, "temp": Decimal("36.5"), "sat": 99,
                "peso": Decimal("22.80"), "talla": Decimal("120.00"), "fc": 90, "conds": [],
                "consentimiento": False, "tipo_cons": [],
            },
            {
                "dni": "70100013", "cod": "PAC-DEMO-013", "apod": "46100008",
                "nom": "Camila Andrea", "apl": "Flores Mamani", "sexo": "F", "edad_anios": 10,
                "sangre": "O+", "colegio": "IEP Independencia - 5to Primaria",
                "estado": C_FIL.ESTADO_INACTIVO, "tea": False, "tdah": False, "psic": False,
                "alerta_roja": False, "clas": C_FIL.CLAS_VERDE, "temp": Decimal("36.6"), "sat": 98,
                "peso": Decimal("32.00"), "talla": Decimal("138.00"), "fc": 85, "conds": [],
                "consentimiento": True, "tipo_cons": [Consentimiento.Tipo.GENERAL],
            },
            {
                "dni": "70100014", "cod": "PAC-DEMO-014", "apod": "46100009",
                "nom": "Sebastián Gabriel", "apl": "Díaz Cruz", "sexo": "M", "edad_anios": 12,
                "sangre": "A+", "colegio": "Colegio San Patricio - 1ro Secundaria",
                "estado": C_FIL.ESTADO_REINGRESO, "tea": False, "tdah": True, "psic": False,
                "alerta_roja": False, "clas": C_FIL.CLAS_VERDE, "temp": Decimal("36.7"), "sat": 98,
                "peso": Decimal("41.00"), "talla": Decimal("149.00"), "fc": 80, "conds": [],
                "consentimiento": True, "tipo_cons": [Consentimiento.Tipo.GENERAL],
            },
        ]

        extra_pacientes_specs = [
            ("70100015", "46100011", "Sofía Alejandra", "Paredes Gómez", "F", 1, "O+", "Estimulación Temprana Surco", False, False, False, False, []),
            ("70100016", "46100011", "Lucas Matías", "Paredes Gómez", "M", 5, "O+", "Nido Semillitas - Inicial 5 años", True, False, False, False, []),
            ("70100017", "46100012", "Valeria Fernanda", "Mendoza Silva", "F", 9, "A+", "IEP San José - 4to Primaria", False, True, False, False, []),
            ("70100018", "46100013", "Emilio Sebastián", "Ríos Chávez", "M", 6, "B+", "Colegio Carmelitas - 1ro Primaria", False, False, True, False, []),
            ("70100019", "46100014", "Camila Lucía", "Vega Morales", "F", 15, "O-", "Colegio Pestalozzi - 4to Secundaria", False, False, True, False, []),
            ("70100020", "46100015", "Diego Alejandro", "Castillo Núñez", "M", 4, "A+", "Nido Los Álamos - Inicial 4 años", True, False, False, False, []),
            ("70100021", "46100016", "Martina Sofía", "Herrera López", "F", 8, "O+", "Colegio Prescott Arequipa - 3ro Primaria", False, False, False, True, ["asma_bronquial_severa"]),
            ("70100022", "46100017", "Benjamín Nicolás", "Quispe Torres", "M", 12, "AB+", "IEP Alfonso Ugarte - 1ro Secundaria", False, True, False, False, []),
            ("70100023", "46100018", "Isabella Victoria", "Soto Ramírez", "F", 3, "O+", "Guardería Rayito de Sol - 3 años", False, False, False, False, []),
            ("70100024", "46100019", "Santiago Gabriel", "Delgado Cruz", "M", 10, "A-", "Colegio San Agustín - 5to Primaria", False, True, False, False, []),
            ("70100025", "46100020", "Renata Jimena", "Campos Aguilar", "F", 7, "O+", "ColegioMax Uhle Arequipa - 2do Primaria", False, False, False, False, []),
            ("70100026", "46100021", "Nicolás Eduardo", "Valdivia Ponce", "M", 16, "B-", "Colegio Alexander von Humboldt - 5to Sec", False, False, True, False, []),
            ("70100027", "46100022", "Zoe Valentina", "Ortega Medina", "F", 2, "O+", "Estimulación Temprana San Isidro", False, False, False, False, []),
            ("70100028", "46100023", "Samuel Andrés", "Rojas Benítez", "M", 11, "A+", "Colegio San Ignacio - 6to Primaria", True, True, False, False, []),
            ("70100029", "46100024", "Ariana Milagros", "Peña Zevallos", "F", 6, "O+", "IEP Sagrado Corazón - 1ro Primaria", False, False, False, True, ["deshidratacion_moderada"]),
            ("70100030", "46100025", "Tomás Ignacio", "Acosta Farfán", "M", 13, "B+", "Colegio Champagnat - 2do Secundaria", False, False, True, False, []),
            ("70100031", "46100012", "Catalina Beatriz", "Mendoza Silva", "F", 5, "A+", "Nido Arcoíris - Inicial 5 años", False, False, False, False, []),
            ("70100032", "46100013", "Bruno Alonso", "Ríos Chávez", "M", 9, "O+", "Colegio Santa María - 4to Primaria", False, True, False, False, []),
            ("70100033", "46100014", "Ximena Paola", "Vega Morales", "F", 12, "O-", "Colegio Villa Alarife - 1ro Secundaria", False, False, False, False, []),
            ("70100034", "46100015", "Iker Salvador", "Castillo Núñez", "M", 3, "A+", "Nido Montessori - 3 años", True, False, False, False, []),
            ("70100035", "46100016", "Abril Daniela", "Herrera López", "F", 14, "O+", "Colegio Sophianum - 3ro Secundaria", False, False, True, False, []),
            ("70100036", "46100018", "Liam Fabricio", "Soto Ramírez", "M", 7, "O+", "Colegio Newton - 2do Primaria", False, True, False, False, []),
            ("70100037", "46100019", "Alessia Fiorella", "Delgado Cruz", "F", 4, "A-", "Nido Mi Casita - Inicial 4 años", False, False, False, False, []),
            ("70100038", "46100020", "Dante Marcelo", "Campos Aguilar", "M", 15, "O+", "Colegio San José Arequipa - 4to Sec", False, False, True, False, []),
            ("70100039", "46100021", "Elena Gabriela", "Valdivia Ponce", "F", 8, "B+", "IEP María Auxiliadora - 3ro Primaria", False, False, False, False, []),
            ("70100040", "46100023", "Rafael Joaquín", "Rojas Benítez", "M", 1, "A+", "Control Crecimiento y Desarrollo - 1 año", False, False, False, False, []),
        ]
        for idx, (dni, apod_dni, nom, apl, sexo, edad, sangre, col, tea, tdah, psic, roja, conds) in enumerate(extra_pacientes_specs, start=15):
            peso = Decimal(str(round(10.0 + edad * 3.1, 2)))
            talla = Decimal(str(round(75.0 + edad * 6.0, 2)))
            pacientes_data.append({
                "dni": dni, "cod": f"PAC-DEMO-{idx:03d}", "apod": apod_dni,
                "nom": nom, "apl": apl, "sexo": sexo, "edad_anios": edad,
                "sangre": sangre, "colegio": col,
                "estado": C_FIL.ESTADO_ACTIVE if hasattr(C_FIL, "ESTADO_ACTIVE") else C_FIL.ESTADO_ACTIVO,
                "tea": tea, "tdah": tdah, "psic": psic,
                "alerta_roja": roja,
                "clas": C_FIL.CLAS_ROJO if roja else (C_FIL.CLAS_AMARILLO if idx % 5 == 0 else C_FIL.CLAS_VERDE),
                "temp": Decimal("38.6") if roja else Decimal("36.6"),
                "sat": 91 if roja else 98,
                "peso": peso, "talla": talla,
                "fc": 115 if roja else max(75, 112 - edad * 2),
                "conds": conds,
                "consentimiento": True,
                "tipo_cons": [Consentimiento.Tipo.GENERAL, Consentimiento.Tipo.TELECONSULTA],
            })

        pacientes: dict[str, Paciente] = {}
        for item in pacientes_data:
            fnac = date(hoy.year - item["edad_anios"], 6, 15)
            apod = apoderados[item["apod"]]
            p = self._get_or_create_persona(
                item["dni"],
                {
                    "nombres": item["nom"],
                    "apellidos": item["apl"],
                    "sexo": item["sexo"],
                    "fecha_nacimiento": fnac,
                    "telefono": apod.persona.telefono,
                    "direccion": apod.persona.direccion,
                },
            )
            pac, _ = Paciente.objects.get_or_create(
                persona=p,
                defaults={
                    "apoderado": apod,
                    "codigo_paciente": item["cod"],
                    "tipo_sangre": item["sangre"],
                    "colegio_grado": item["colegio"],
                    "estado_operativo": item["estado"],
                    "fecha_reingreso": timezone.now() if item["estado"] == C_FIL.ESTADO_REINGRESO else None,
                    "es_tea": item["tea"],
                    "es_tdah": item["tdah"],
                    "caso_psicologico_complejo": item["psic"],
                    "alergias_cronicas": "Ninguna conocida" if not item["alerta_roja"] else "Crisis convulsivas febriles",
                },
            )
            pacientes[item["dni"]] = pac

            if not Pretriaje.objects.filter(paciente=pac).exists():
                Pretriaje.objects.create(
                    paciente=pac,
                    apoderado=apod,
                    peso_kg=item["peso"],
                    talla_cm=item["talla"],
                    imc=calcular_imc(item["peso"], item["talla"]),
                    temperatura_c=item["temp"],
                    presion_arterial="100/65",
                    frecuencia_cardiaca=item["fc"],
                    saturacion_o2=item["sat"],
                    clasificacion_urgencia=item["clas"],
                    alerta_roja=item["alerta_roja"],
                    condiciones_riesgo=item["conds"],
                    antecedentes="Evaluación inicial pediátrica de demostración.",
                    observaciones="Alerta roja activa: requiere atención presencial inmediata."
                    if item["alerta_roja"]
                    else "Signos vitales dentro de parámetros esperados.",
                    registrado_por=esp_neuro if item["alerta_roja"] else admision,
                )

            if item["consentimiento"]:
                for t_cons in item["tipo_cons"]:
                    Consentimiento.objects.get_or_create(
                        paciente=pac,
                        tipo_consentimiento=t_cons,
                        numero_version=1,
                        defaults={
                            "apoderado": apod,
                            "firmado": True,
                            "fecha_firma": timezone.now() - timedelta(days=10),
                            "url_documento_s3": f"consentimientos/demo/{item['cod']}_{t_cons.lower()}_v1.pdf",
                            "hash_integridad": hashlib.sha256(
                                f"{item['cod']}-{t_cons}".encode()
                            ).hexdigest(),
                            "mime_type": "application/pdf",
                            "tamano_bytes": 148200,
                            "vigente": True,
                            "registrado_por": admision,
                        },
                    )

        return apoderados, pacientes, campana

    # ───────────────────────── PKG-02: CITAS Y HISTORIAL ─────────────────────────
    def _seed_citas(
        self,
        pacientes: dict[str, Paciente],
        especialistas: dict[str, Especialista],
        horarios_map: dict[tuple[str, date, time], Horario],
        usuarios: dict[str, Usuario],
    ) -> dict[str, Cita]:
        hoy = timezone.now().astimezone(C_CITAS.TZ_LIMA).date()
        adm_lima = usuarios["admision.lima"]
        esp_neuro = usuarios["esp.neuropediatria"]
        esp_leng = usuarios["esp.lenguaje"]
        esp_psic = usuarios["esp.psicologia"]

        E = C_CITAS.EstadoCita
        M = C_CITAS.Modalidad

        # 28 citas distribuidas: semana pasada (-6..-1), hoy (0), próximos días (+1..+4)
        # Formato: (codigo, pac_dni, esp_key, offset_dias, hora_ini, modalidad, estado, motivo, usuario_cierre)
        citas_spec = [
            # ── Semana pasada: 9 ATENDIDA + 2 NO_ASISTIO + 2 CANCELADA + 2 REPROGRAMADA = 15 ──
            ("CIT-DEMO-001", "70100001", "esp.neuropediatria", -6, time(9, 0), M.PRESENCIAL, E.ATENDIDA, "Control neuropediátrico por TDAH y seguimiento escolar.", esp_neuro),
            ("CIT-DEMO-002", "70100003", "esp.lenguaje", -6, time(10, 0), M.PRESENCIAL, E.ATENDIDA, "Sesión de terapia de lenguaje expresivo (TEA leve).", esp_leng),
            ("CIT-DEMO-003", "70100004", "esp.psicologia", -5, time(9, 0), M.VIRTUAL, E.ATENDIDA, "Evaluación conductual y pautas de atención sostenida.", esp_psic),
            ("CIT-DEMO-004", "70100005", "esp.neuropediatria", -5, time(11, 0), M.VIRTUAL, E.ATENDIDA, "Control pediátrico por cefalea tensional episódica.", esp_neuro),
            ("CIT-DEMO-005", "70100006", "esp.lenguaje", -4, time(9, 0), M.PRESENCIAL, E.ATENDIDA, "Estimulación fonológica y articulación temprana.", esp_leng),
            ("CIT-DEMO-006", "70100007", "esp.psicologia", -4, time(15, 0), M.VIRTUAL, E.ATENDIDA, "Psicoterapia infantil: manejo de ansiedad escolar.", esp_psic),
            ("CIT-DEMO-007", "70100008", "esp.neuropediatria", -3, time(10, 0), M.PRESENCIAL, E.ATENDIDA, "Evaluación de aprendizaje y lectoescritura.", esp_neuro),
            ("CIT-DEMO-008", "70100009", "esp.lenguaje", -2, time(10, 0), M.PRESENCIAL, E.ATENDIDA, "Control de desarrollo del lenguaje 2 años.", esp_leng),
            ("CIT-DEMO-009", "70100010", "esp.psicologia", -1, time(16, 0), M.VIRTUAL, E.ATENDIDA, "Seguimiento adolescente: regulación emocional.", esp_psic),
            ("CIT-DEMO-010", "70100011", "esp.lenguaje", -5, time(15, 0), M.PRESENCIAL, E.NO_ASISTIO, "Evaluación de dislalia funcional.", esp_leng),
            ("CIT-DEMO-011", "70100008", "esp.psicologia", -3, time(11, 0), M.VIRTUAL, E.NO_ASISTIO, "Orientación familiar y hábitos de estudio.", esp_psic),
            ("CIT-DEMO-012", "70100005", "esp.lenguaje", -4, time(16, 0), M.PRESENCIAL, E.CANCELADA, "Sesión de terapia miofuncional.", adm_lima),
            ("CIT-DEMO-013", "70100004", "esp.neuropediatria", -2, time(15, 0), M.PRESENCIAL, E.CANCELADA, "Revisión de electroencefalograma.", adm_lima),
            ("CIT-DEMO-014", "70100001", "esp.lenguaje", -3, time(9, 0), M.PRESENCIAL, E.REPROGRAMADA, "Terapia de lenguaje reprogramada por cruce escolar.", adm_lima),
            ("CIT-DEMO-015", "70100007", "esp.psicologia", -2, time(11, 0), M.VIRTUAL, E.REPROGRAMADA, "Sesión de seguimiento reprogramada por viaje familiar.", adm_lima),

            # ── Hoy (offset 0): 1 ATENDIDA + 2 EN_ATENCION + 3 CONFIRMADA + 1 PENDIENTE = 7 ──
            ("CIT-DEMO-016", "70100003", "esp.lenguaje", 0, time(9, 0), M.PRESENCIAL, E.ATENDIDA, "Terapia de lenguaje: comunicación funcional.", esp_leng),
            ("CIT-DEMO-017", "70100001", "esp.neuropediatria", 0, time(10, 0), M.PRESENCIAL, E.EN_ATENCION, "Control de evolución neuropediátrica (en curso).", esp_neuro),
            ("CIT-DEMO-018", "70100004", "esp.psicologia", 0, time(11, 0), M.VIRTUAL, E.EN_ATENCION, "Teleconsulta psicológica infantil (en curso hoy).", esp_psic),
            ("CIT-DEMO-019", "70100005", "esp.neuropediatria", 0, time(15, 0), M.VIRTUAL, E.CONFIRMADA, "Teleconsulta pediátrica de control (hoy).", adm_lima),
            ("CIT-DEMO-020", "70100002", "esp.neuropediatria", 0, time(16, 0), M.PRESENCIAL, E.CONFIRMADA, "Atención presencial prioritaria (paciente con Alerta Roja).", adm_lima),
            ("CIT-DEMO-021", "70100006", "esp.lenguaje", 0, time(15, 0), M.PRESENCIAL, E.CONFIRMADA, "Sesión de terapia de lenguaje (hoy).", adm_lima),
            ("CIT-DEMO-022", "70100011", "esp.psicologia", 0, time(16, 0), M.VIRTUAL, E.PENDIENTE, "Evaluación psicológica inicial por confirmar.", adm_lima),

            # ── Próximos días (+1..+4): 3 CONFIRMADA + 3 PENDIENTE = 6 ──
            ("CIT-DEMO-023", "70100001", "esp.lenguaje", 1, time(9, 0), M.PRESENCIAL, E.CONFIRMADA, "Sesión reprogramada desde CIT-DEMO-014.", adm_lima),
            ("CIT-DEMO-024", "70100007", "esp.psicologia", 1, time(11, 0), M.VIRTUAL, E.CONFIRMADA, "Sesión reprogramada desde CIT-DEMO-015.", adm_lima),
            ("CIT-DEMO-025", "70100010", "esp.neuropediatria", 2, time(10, 0), M.VIRTUAL, E.CONFIRMADA, "Control neurológico virtual.", adm_lima),
            ("CIT-DEMO-026", "70100009", "esp.lenguaje", 2, time(15, 0), M.PRESENCIAL, E.PENDIENTE, "Sesión de estimulación del lenguaje.", adm_lima),
            ("CIT-DEMO-027", "70100008", "esp.psicologia", 3, time(9, 0), M.VIRTUAL, E.PENDIENTE, "Evaluación psicopedagógica.", adm_lima),
            ("CIT-DEMO-028", "70100003", "esp.neuropediatria", 4, time(11, 0), M.PRESENCIAL, E.PENDIENTE, "Control trimestral de neurodesarrollo.", adm_lima),
        ]

        # 110 citas adicionales (histórico de 5 meses + próxima semana) -> 138 citas totales
        used_slots = {(esp_k, off, h_i) for _, _, esp_k, off, h_i, _, _, _, _ in citas_spec}
        esp_keys = [
            "esp.neuropediatria",
            "esp.lenguaje",
            "esp.psicologia",
            "esp.ocupacional",
            "esp.psicopedagogia",
            "esp.pediatria",
            "esp.nutricion",
        ]
        motivos_por_esp = {
            "esp.neuropediatria": "Control neuropediátrico de seguimiento y neurodesarrollo.",
            "esp.lenguaje": "Sesión de terapia de lenguaje y articulación fonológica.",
            "esp.psicologia": "Psicoterapia infantil y regulación emocional.",
            "esp.ocupacional": "Terapia ocupacional: integración sensorial y motricidad fina.",
            "esp.psicopedagogia": "Evaluación e intervención psicopedagógica escolar.",
            "esp.pediatria": "Control de crecimiento, desarrollo y pediatría preventiva.",
            "esp.nutricion": "Evaluación nutricional pediátrica y plan alimentario.",
        }
        pac_dnis_activos = [
            f"701000{i:02d}" for i in range(1, 41) if i not in (12, 13)
        ]
        dias_hist = list(range(-150, -6, 5))
        franjas_hist = [time(9, 0), time(10, 0), time(11, 0), time(15, 0)]
        estados_hist = [
            E.ATENDIDA, E.ATENDIDA, E.ATENDIDA, E.ATENDIDA, E.ATENDIDA,
            E.ATENDIDA, E.ATENDIDA, E.NO_ASISTIO, E.CANCELADA, E.REPROGRAMADA,
        ]

        seq_cit = 29
        for idx_h in range(100):
            esp_k = esp_keys[idx_h % len(esp_keys)]
            off = dias_hist[(idx_h * 3 + idx_h // len(esp_keys)) % len(dias_hist)]
            h_i = franjas_hist[(idx_h // len(dias_hist) + idx_h) % len(franjas_hist)]
            while (esp_k, off, h_i) in used_slots:
                h_i = franjas_hist[(franjas_hist.index(h_i) + 1) % len(franjas_hist)]
                if (esp_k, off, h_i) in used_slots:
                    off = dias_hist[(dias_hist.index(off) + 1) % len(dias_hist)]
            used_slots.add((esp_k, off, h_i))
            pac_dni = pac_dnis_activos[(idx_h * 7 + 3) % len(pac_dnis_activos)]
            mod = M.VIRTUAL if idx_h % 5 in (1, 3) else M.PRESENCIAL
            est = estados_hist[idx_h % len(estados_hist)]
            usr_cierre = usuarios[esp_k] if est in (E.ATENDIDA, E.NO_ASISTIO) else adm_lima
            citas_spec.append((
                f"CIT-DEMO-{seq_cit:03d}",
                pac_dni,
                esp_k,
                off,
                h_i,
                mod,
                est,
                motivos_por_esp[esp_k],
                usr_cierre,
            ))
            seq_cit += 1

        # 10 citas adicionales para la próxima semana (+5..+7 días)
        for idx_f in range(10):
            esp_k = esp_keys[idx_f % len(esp_keys)]
            off = 5 + (idx_f % 3)
            h_i = franjas_hist[idx_f % len(franjas_hist)]
            while (esp_k, off, h_i) in used_slots:
                h_i = franjas_hist[(franjas_hist.index(h_i) + 1) % len(franjas_hist)]
            used_slots.add((esp_k, off, h_i))
            pac_dni = pac_dnis_activos[(idx_f * 5 + 1) % len(pac_dnis_activos)]
            mod = M.VIRTUAL if idx_f % 2 == 0 else M.PRESENCIAL
            est = E.CONFIRMADA if idx_f % 3 != 0 else E.PENDIENTE
            citas_spec.append((
                f"CIT-DEMO-{seq_cit:03d}",
                pac_dni,
                esp_k,
                off,
                h_i,
                mod,
                est,
                motivos_por_esp[esp_k],
                adm_lima,
            ))
            seq_cit += 1

        citas: dict[str, Cita] = {}
        reprogramaciones_origen = {
            "CIT-DEMO-023": "CIT-DEMO-014",
            "CIT-DEMO-024": "CIT-DEMO-015",
        }

        for cod, pac_dni, esp_key, offset, h_ini, mod, est, motivo, usr in citas_spec:
            fecha = hoy + timedelta(days=offset)
            horario = horarios_map[(esp_key, fecha, h_ini)]
            pac = pacientes[pac_dni]
            esp = especialistas[esp_key]
            es_alerta_roja = pac_dni == "70100002"

            cita = Cita.objects.filter(codigo_cita=cod).first()
            if cita is None:
                cita = Cita.objects.create(
                    codigo_cita=cod,
                    paciente=pac,
                    especialista=esp,
                    horario=horario,
                    cita_origen=citas.get(reprogramaciones_origen.get(cod, "")),
                    modalidad=mod,
                    estado_cita=est,
                    motivo_consulta=motivo,
                    alerta_roja_activa=es_alerta_roja,
                    elegible_liquidacion=(est == E.ATENDIDA),
                )
                # Actualizar estado del slot si la cita sigue vigente/atendida
                if est not in C_CITAS.ESTADOS_LIBERAN_SLOT and horario.estado_slot != C_CITAS.EstadoSlot.OCUPADO:
                    horario.estado_slot = C_CITAS.EstadoSlot.OCUPADO
                    horario.save(update_fields=["estado_slot"])

                self._crear_historial_cita(cita, est, adm_lima, usr)

            citas[cod] = cita

        return citas

    def _crear_historial_cita(self, cita: Cita, estado_final: str, admision: Usuario, actor: Usuario):
        E = C_CITAS.EstadoCita
        rutas = {
            E.PENDIENTE: [("", E.PENDIENTE, "Solicitud registrada por admisión.", admision)],
            E.CONFIRMADA: [
                ("", E.PENDIENTE, "Cita registrada.", admision),
                (E.PENDIENTE, E.CONFIRMADA, "Confirmada con apoderado.", admision),
            ],
            E.EN_ATENCION: [
                ("", E.PENDIENTE, "Cita registrada.", admision),
                (E.PENDIENTE, E.CONFIRMADA, "Confirmada con apoderado.", admision),
                (E.CONFIRMADA, E.EN_ATENCION, "Paciente ingresó a atención.", actor),
            ],
            E.ATENDIDA: [
                ("", E.PENDIENTE, "Cita registrada.", admision),
                (E.PENDIENTE, E.CONFIRMADA, "Confirmada con apoderado.", admision),
                (E.CONFIRMADA, E.EN_ATENCION, "Inicio de atención clínica.", actor),
                (E.EN_ATENCION, E.ATENDIDA, "Atención finalizada y registrada.", actor),
            ],
            E.CANCELADA: [
                ("", E.PENDIENTE, "Cita registrada.", admision),
                (E.PENDIENTE, E.CANCELADA, "Cancelada a solicitud del apoderado.", actor),
            ],
            E.REPROGRAMADA: [
                ("", E.PENDIENTE, "Cita registrada.", admision),
                (E.PENDIENTE, E.CONFIRMADA, "Confirmada inicialmente.", admision),
                (E.CONFIRMADA, E.REPROGRAMADA, "Reprogramada por cruce de horario escolar.", actor),
            ],
            E.NO_ASISTIO: [
                ("", E.PENDIENTE, "Cita registrada.", admision),
                (E.PENDIENTE, E.CONFIRMADA, "Confirmada por WhatsApp.", admision),
                (E.CONFIRMADA, E.NO_ASISTIO, "Paciente no se presentó tras tolerancia.", actor),
            ],
        }
        for est_ant, est_nvo, mot, usr in rutas.get(estado_final, []):
            HistorialCita.objects.create(
                cita=cita,
                estado_anterior=est_ant,
                estado_nuevo=est_nvo,
                motivo_cambio=mot,
                usuario_modifico=usr,
            )

    # ───────────────────────── PKG-03: HISTORIA CLÍNICA DIGITAL ─────────────────────────
    def _seed_historia_clinica(
        self,
        citas: dict[str, Cita],
        especialistas: dict[str, Especialista],
        usuarios: dict[str, Usuario],
    ):
        atendidas = [c for c in citas.values() if c.estado_cita == C_CITAS.EstadoCita.ATENDIDA]
        cie10_por_especialidad = {
            "Neuropediatría": [
                ("F90.0", "Perturbación de la actividad y de la atención (TDAH)", "Metilfenidato 10 mg VO c/24h (mañana) y pautas conductuales"),
                ("F84.0", "Autismo en la niñez", "Plan de intervención interdisciplinaria TEA y seguimiento trimestral"),
                ("G44.2", "Cefalea debida a tensión", "Higiene del sueño, hidratación y control neurológico"),
            ],
            "Terapia de Lenguaje": [
                ("F80.9", "Trastorno del desarrollo del habla y del lenguaje, no especificado", "Ejercicios práxicos orofaciales 15 min diarios en casa"),
                ("F80.0", "Trastorno específico de la pronunciación", "Práctica fonológica guiada 2 veces al día"),
                ("F80.1", "Trastorno del lenguaje expresivo", "Lectura dialógica y estimulación lexical en domicilio"),
            ],
            "Psicología Infantil": [
                ("F93.0", "Trastorno de ansiedad de separación en la niñez", "Terapia cognitivo-conductual semanal y registro emocional"),
                ("F91.3", "Trastorno oposicional desafiante", "Entrenamiento parental y refuerzo positivo estructurado"),
                ("F41.1", "Trastorno de ansiedad generalizada", "Técnicas de respiración diafragmática y seguimiento semanal"),
            ],
            "Terapia Ocupacional": [
                ("F82", "Trastorno específico del desarrollo de la función motriz", "Ejercicios de motricidad fina e integración sensorial en casa"),
                ("R27.8", "Otras faltas de coordinación y las no especificadas", "Actividades propioceptivas y coordinación visomotora"),
            ],
            "Psicopedagogía": [
                ("F81.0", "Trastorno específico de la lectura", "Programa de conciencia fonológica y lectura guiada diaria"),
                ("F81.2", "Trastorno específico del cálculo", "Refuerzo lógico-matemático con material concreto"),
            ],
            "Pediatría General": [
                ("Z00.1", "Control de salud de rutina del niño", "Continuar esquema de vacunación y control en 3 meses"),
                ("J06.9", "Infección aguda de las vías respiratorias superiores, no especificada", "Hidratación oral abundante y control térmico"),
                ("J45.9", "Asma, no especificada", "Evitar alérgenos y mantener plan de rescate indicado"),
            ],
            "Nutrición Infantil": [
                ("E66.0", "Obesidad debida a exceso de calorías", "Plan nutricional balanceado y 60 min de actividad física diaria"),
                ("E44.0", "Desnutrición proteicocalórica moderada", "Suplementación nutricional y fraccionamiento en 5 comidas"),
                ("Z71.3", "Consulta para instrucción y vigilancia de la dieta", "Mantener lonchera saludable y consumo de frutas/verduras"),
            ],
        }

        correlativos_hc: dict[str, HistoriaClinica] = {}
        for pac in {c.paciente for c in atendidas}:
            sufijo = pac.codigo_paciente.rsplit("-", 1)[-1]
            hc, _ = HistoriaClinica.objects.get_or_create(
                paciente=pac,
                defaults={
                    "nro_expediente_clinico": f"HC-DEMO-{sufijo}",
                    "resumen_basal": "Expediente pediátrico integral NexoVitalis360.",
                },
            )
            correlativos_hc[str(pac.pk)] = hc

        sesion_counter: dict[tuple[str, str], int] = {}
        for idx_c, cita in enumerate(sorted(atendidas, key=lambda x: x.codigo_cita)):
            if EvolucionSesion.objects.filter(cita=cita).exists():
                continue
            hc = correlativos_hc[str(cita.paciente_id)]
            esp = cita.especialista
            especialidad = esp.especialidad
            key = (str(hc.pk), str(especialidad.pk))
            if key not in sesion_counter:
                sesion_counter[key] = (
                    EvolucionSesion.objects.filter(
                        historia=hc, especialidad=especialidad
                    ).aggregate(Max("nro_sesion_consecutivo"))["nro_sesion_consecutivo__max"]
                    or 0
                )
            nro_sesion = sesion_counter[key] + 1
            sesion_counter[key] = nro_sesion

            opciones_cie = cie10_por_especialidad.get(
                especialidad.nombre,
                [("J06.9", "Infección aguda de las vías respiratorias superiores, no especificada", "Hidratación y control térmico")],
            )
            cod_cie, desc_cie, indicacion = opciones_cie[idx_c % len(opciones_cie)]
            usuario_firma = Usuario.objects.filter(persona=esp.persona).first()

            # Crear evolución abierta primero para permitir añadir Diagnóstico y Receta
            evol = EvolucionSesion.objects.create(
                historia=hc,
                cita=cita,
                especialista=esp,
                especialidad=especialidad,
                nro_sesion_consecutivo=nro_sesion,
                anamnesis=f"Motivo: {cita.motivo_consulta} Apoderado refiere evolución favorable desde última evaluación.",
                examen_fisico_mental="Paciente colaborador, orientado, contacto visual adecuado, sin signos de alarma aguda.",
                plan_terapeutico=f"Continuar plan terapéutico en {especialidad.nombre}. Próximo control en 14 días.",
                datos_estructurados={"area": especialidad.area_clinica, "adherencia": "ALTA"},
                notas_libres="Sesión completada satisfactoriamente.",
                firmado_cerrado=False,
            )

            DiagnosticoCIE10.objects.create(
                evolucion=evol,
                codigo_cie10=cod_cie,
                descripcion_cie10=desc_cie,
                tipo_diagnostico=C_HC.TipoDiagnostico.DEFINITIVO,
                sistema_codificacion=C_HC.SistemaCodificacion.CIE10,
            )
            if cita.codigo_cita == "CIT-DEMO-004":
                DiagnosticoCIE10.objects.create(
                    evolucion=evol,
                    codigo_cie10="J06.9",
                    descripcion_cie10="Rinofaringitis aguda (resfriado común)",
                    tipo_diagnostico=C_HC.TipoDiagnostico.PRESUNTIVO,
                    sistema_codificacion=C_HC.SistemaCodificacion.CIE10,
                )

            RecetaMedica.objects.create(
                evolucion=evol,
                paciente=cita.paciente,
                medicamentos_posologia=[
                    {
                        "nombre": "Indicaciones terapéuticas integrales"
                        if especialidad.area_clinica != C_CITAS.AreaClinica.MEDICINA
                        else "Paracetamol 120mg/5mL jarabe (si T > 38°C)",
                        "dosis": "Según esquema",
                        "frecuencia": "Cada 8 horas condicional"
                        if especialidad.area_clinica == C_CITAS.AreaClinica.MEDICINA
                        else "Diario en domicilio",
                        "duracion": "7 días",
                    }
                ],
                indicaciones_generales=indicacion,
                url_pdf_s3=f"recetas/demo/{cita.codigo_cita}_receta.pdf",
                firma_digital_hash=hashlib.sha256(cita.codigo_cita.encode()).hexdigest(),
            )

            # Cerrar y firmar evolución
            evol.firmado_cerrado = True
            evol.fecha_cierre = timezone.make_aware(
                datetime.combine(cita.horario.fecha, cita.horario.hora_fin),
                C_CITAS.TZ_LIMA,
            )
            evol.firmado_por = usuario_firma
            evol.save()

            # Derivación clínica de ejemplo desde Neuropediatría -> Terapia de Lenguaje
            if cita.codigo_cita == "CIT-DEMO-001":
                esp_leng_obj = Especialidad.objects.get(nombre="Terapia de Lenguaje")
                DerivacionClinica.objects.create(
                    evolucion=evol,
                    paciente=cita.paciente,
                    especialista_origen=esp,
                    especialidad_destino=esp_leng_obj,
                    motivo_derivacion="Evaluación de lenguaje expresivo complementaria al manejo de TDAH.",
                    urgencia=C_HC.Urgencia.RUTINA,
                    estado_validacion=C_HC.EstadoDerivacion.VALIDADA,
                    resuelta_por=usuarios["admin.demo"],
                    fecha_resolucion=timezone.now(),
                )

    # ───────────────────────── PKG-04: TELEMEDICINA Y CALIDAD ─────────────────────────
    def _seed_telemedicina(
        self, citas: dict[str, Cita], apoderados: dict[str, Apoderado]
    ):
        estados_enlace = {
            C_CITAS.EstadoCita.CONFIRMADA,
            C_CITAS.EstadoCita.EN_ATENCION,
            C_CITAS.EstadoCita.ATENDIDA,
        }
        virtuales = [
            c
            for c in citas.values()
            if c.modalidad == C_CITAS.Modalidad.VIRTUAL and c.estado_cita in estados_enlace
        ]
        for cita in virtuales:
            if not EnlaceVideoconferencia.objects.filter(cita=cita).exists():
                sala = f"NexoVitalis360-{cita.codigo_cita}"
                token_efimero = f"tok-{cita.codigo_cita}-sandbox"
                EnlaceVideoconferencia.objects.create(
                    cita=cita,
                    proveedor=C_TELE.PROVEEDOR_SANDBOX,
                    url_enlace_meet=f"https://meet.jit.si/{sala}",
                    codigo_sala=sala,
                    pin_acceso="482910",
                    token_sesion_hash=hashlib.sha256(token_efimero.encode()).hexdigest(),
                    estado_aprovisionamiento=C_TELE.APROV_LISTO,
                    intentos_aprovisionamiento=1,
                    inicio_real=timezone.now() - timedelta(minutes=20)
                    if cita.estado_cita in (C_CITAS.EstadoCita.EN_ATENCION, C_CITAS.EstadoCita.ATENDIDA)
                    else None,
                    fin_real=timezone.now() - timedelta(minutes=2)
                    if cita.estado_cita == C_CITAS.EstadoCita.ATENDIDA
                    else None,
                )

            if not NotificacionCita.objects.filter(cita=cita).exists():
                NotificacionCita.objects.create(
                    cita=cita,
                    canal=C_CITAS.Canal.WHATSAPP,
                    tipo_evento=C_CITAS.TipoEvento.CONFIRMACION,
                    destinatario=cita.paciente.apoderado.persona.telefono,
                    estado_envio=C_CITAS.EstadoEnvio.ENTREGADO,
                    intentos=1,
                    fecha_programada=timezone.now() - timedelta(hours=24),
                    fecha_envio=timezone.now() - timedelta(hours=24),
                    id_envio_proveedor=f"wa-{cita.codigo_cita}",
                )

        # 20 encuestas de satisfacción sobre citas ATENDIDA (incluyendo alertas de calidad <= 2)
        encuestas_spec = [
            ("CIT-DEMO-001", 5, 5, "Excelente atención de la Dra. Paredes, muy clara con las indicaciones."),
            ("CIT-DEMO-003", 5, 4, "La teleconsulta funcionó muy bien y el psicólogo fue muy empático."),
            ("CIT-DEMO-004", 2, 1, "Audio entrecortado al inicio de la videollamada y retraso de 15 minutos."),
            ("CIT-DEMO-005", 4, 5, "Buena atención en terapia de lenguaje, mi hija avanzó mucho."),
            ("CIT-DEMO-006", 5, 5, "Muy buena plataforma y trato cálido."),
            ("CIT-DEMO-007", 4, 4, "Consulta puntual y recomendaciones útiles."),
        ]
        comentarios_extra = [
            (5, 5, "Atención muy dedicada y explicaciones claras para el hogar."),
            (4, 5, "Excelente trato con el niño, se sintió muy cómodo."),
            (5, 4, "Buen seguimiento del plan terapéutico."),
            (2, 3, "Demora en sala de espera antes de iniciar la consulta."),
            (5, 5, "Especialista muy paciente y profesional."),
            (4, 4, "Recomendaciones prácticas y fáciles de aplicar."),
            (3, 2, "Inconveniente menor con el enlace de acceso al inicio."),
        ]
        atendidas_extra = [
            c for cod, c in sorted(citas.items())
            if c.estado_cita == C_CITAS.EstadoCita.ATENDIDA
            and cod not in {e[0] for e in encuestas_spec}
        ]
        for idx_e, cita_e in enumerate(atendidas_extra[:14]):
            p_a, p_p, com = comentarios_extra[idx_e % len(comentarios_extra)]
            encuestas_spec.append((cita_e.codigo_cita, p_a, p_p, com))

        for cod, p_aten, p_plat, coment in encuestas_spec:
            cita = citas.get(cod)
            if not cita or EncuestaSatisfaccion.objects.filter(cita=cita).exists():
                continue
            es_alerta = p_aten <= C_TELE.UMBRAL_ALERTA_CALIDAD or p_plat <= C_TELE.UMBRAL_ALERTA_CALIDAD
            fecha_resp = timezone.make_aware(
                datetime.combine(cita.horario.fecha, cita.horario.hora_fin),
                C_CITAS.TZ_LIMA,
            ) + timedelta(hours=2)
            if fecha_resp > timezone.now():
                fecha_resp = timezone.now() - timedelta(hours=2)
            EncuestaSatisfaccion.objects.create(
                cita=cita,
                paciente=cita.paciente,
                apoderado=cita.paciente.apoderado,
                especialista=cita.especialista,
                puntuacion_atencion=p_aten,
                puntuacion_plataforma=p_plat,
                comentario=coment,
                alerta_calidad=es_alerta,
                fecha_respuesta=fecha_resp,
            )
            if es_alerta:
                NotificacionCita.objects.create(
                    cita=cita,
                    canal=C_CITAS.Canal.EMAIL,
                    tipo_evento=C_CITAS.TipoEvento.ALERTA_CALIDAD,
                    destinatario="admin.demo@nexovitalis360.pe",
                    estado_envio=C_CITAS.EstadoEnvio.ENVIADO,
                    intentos=1,
                    fecha_programada=fecha_resp,
                    fecha_envio=fecha_resp,
                    id_envio_proveedor=f"alerta-{cod}",
                )

        # Recordatorios por correo para citas confirmadas y atendidas
        for cita in list(citas.values())[:30]:
            if cita.estado_cita in (C_CITAS.EstadoCita.CONFIRMADA, C_CITAS.EstadoCita.ATENDIDA):
                if not NotificacionCita.objects.filter(
                    cita=cita, canal=C_CITAS.Canal.EMAIL, tipo_evento=C_CITAS.TipoEvento.RECORDATORIO_24H
                ).exists():
                    fecha_prog = timezone.make_aware(
                        datetime.combine(cita.horario.fecha, cita.horario.hora_inicio),
                        C_CITAS.TZ_LIMA,
                    ) - timedelta(hours=24)
                    NotificacionCita.objects.create(
                        cita=cita,
                        canal=C_CITAS.Canal.EMAIL,
                        tipo_evento=C_CITAS.TipoEvento.RECORDATORIO_24H,
                        destinatario=cita.paciente.apoderado.persona.email or "apoderado@demo.nexovitalis360.pe",
                        estado_envio=C_CITAS.EstadoEnvio.ENVIADO,
                        intentos=1,
                        fecha_programada=fecha_prog,
                        fecha_envio=fecha_prog,
                        id_envio_proveedor=f"mail-rec-{cita.codigo_cita}",
                    )

    # ───────────────────────── PKG-05: PAGOS, PAQUETES Y FACTURACIÓN ─────────────────────────
    def _seed_finanzas(
        self,
        pacientes: dict[str, Paciente],
        especialistas: dict[str, Especialista],
        citas: dict[str, Cita],
        campana: CampanaSalud,
        usuarios: dict[str, Usuario],
    ):
        hoy = timezone.now().astimezone(C_CITAS.TZ_LIMA).date()
        admision = usuarios["admision.lima"]
        admin = usuarios["admin.demo"]

        conv_pacifico, _ = ConvenioDescuento.objects.get_or_create(
            institucion_aliada="Seguro Pacífico Salud [DEMO]",
            defaults={
                "porcentaje_descuento": Decimal("15.00"),
                "fecha_vigencia_hasta": hoy + timedelta(days=180),
                "activo": True,
            },
        )
        ConvenioDescuento.objects.get_or_create(
            institucion_aliada="Colegio Newton Lima [DEMO]",
            defaults={
                "porcentaje_descuento": Decimal("10.00"),
                "fecha_vigencia_hasta": hoy + timedelta(days=180),
                "activo": True,
            },
        )

        esp_neuro_obj = Especialidad.objects.get(nombre="Neuropediatría")
        esp_leng_obj = Especialidad.objects.get(nombre="Terapia de Lenguaje")
        esp_psic_obj = Especialidad.objects.get(nombre="Psicología Infantil")
        esp_ocup_obj = Especialidad.objects.get(nombre="Terapia Ocupacional")
        esp_pp_obj = Especialidad.objects.get(nombre="Psicopedagogía")
        esp_ped_obj = Especialidad.objects.get(nombre="Pediatría General")
        esp_nut_obj = Especialidad.objects.get(nombre="Nutrición Infantil")

        # 12 Paquetes de sesiones en distintos estados de consumo (ACTIVO, AGOTADO, VENCIDO)
        paquetes_spec = [
            (pacientes["70100001"], esp_leng_obj, "Plan Integral Lenguaje 8 Sesiones", 8, 5, Decimal("840.00"), C_FIN.EstadoPaquete.ACTIVO, 15, 75),
            (pacientes["70100004"], esp_psic_obj, "Plan Psicología Infantil 10 Sesiones", 10, 7, Decimal("1200.00"), C_FIN.EstadoPaquete.ACTIVO, 15, 75),
            (pacientes["70100003"], esp_neuro_obj, "Plan Seguimiento Neuropediatría 6 Sesiones", 6, 2, Decimal("960.00"), C_FIN.EstadoPaquete.ACTIVO, 15, 75),
            (pacientes["70100006"], esp_leng_obj, "Plan Básico Lenguaje 4 Sesiones", 4, 0, Decimal("440.00"), C_FIN.EstadoPaquete.AGOTADO, 45, 45),
            (pacientes["70100016"], esp_ocup_obj, "Plan Integración Sensorial 8 Sesiones", 8, 4, Decimal("920.00"), C_FIN.EstadoPaquete.ACTIVO, 35, 55),
            (pacientes["70100017"], esp_pp_obj, "Plan Psicopedagogía Escolar 6 Sesiones", 6, 1, Decimal("660.00"), C_FIN.EstadoPaquete.ACTIVO, 50, 40),
            (pacientes["70100018"], esp_psic_obj, "Plan Regulación Emocional 6 Sesiones", 6, 0, Decimal("750.00"), C_FIN.EstadoPaquete.AGOTADO, 95, 5),
            (pacientes["70100020"], esp_leng_obj, "Plan Estimulación Temprana 12 Sesiones", 12, 8, Decimal("1260.00"), C_FIN.EstadoPaquete.ACTIVO, 20, 70),
            (pacientes["70100022"], esp_nut_obj, "Plan Nutrición Pediátrica 4 Sesiones", 4, 2, Decimal("400.00"), C_FIN.EstadoPaquete.ACTIVO, 25, 65),
            (pacientes["70100024"], esp_neuro_obj, "Plan Control TDAH 4 Sesiones", 4, 0, Decimal("640.00"), C_FIN.EstadoPaquete.AGOTADO, 120, -10),
            (pacientes["70100025"], esp_ped_obj, "Plan Pediatría Preventiva 4 Sesiones", 4, 2, Decimal("540.00"), C_FIN.EstadoPaquete.VENCIDO, 130, -15),
            (pacientes["70100028"], esp_ocup_obj, "Plan Motricidad Fina 6 Sesiones", 6, 5, Decimal("700.00"), C_FIN.EstadoPaquete.ACTIVO, 10, 80),
        ]
        paquetes: list[PaqueteSesiones] = []
        for pac, esp_o, nombre_plan, tot, rest, precio, est, d_compra, d_venc in paquetes_spec:
            paq, _ = PaqueteSesiones.objects.get_or_create(
                paciente=pac,
                especialidad=esp_o,
                nombre_plan=nombre_plan,
                defaults={
                    "sesiones_totales": tot,
                    "sesiones_restantes": rest,
                    "precio_lista": precio,
                    "monto_pagado": precio,
                    "fecha_compra": hoy - timedelta(days=d_compra),
                    "fecha_vencimiento": hoy + timedelta(days=d_venc),
                    "estado": est,
                },
            )
            paquetes.append(paq)

        # Secuencias de comprobantes
        SecuenciaComprobante.objects.get_or_create(serie="B001", defaults={"ultimo_numero": 0})
        SecuenciaComprobante.objects.get_or_create(serie="F001", defaults={"ultimo_numero": 0})

        # Pagos + Comprobantes (Boletas con DNI y Facturas con RUC) mediante servicio real de emisión
        pagos_spec = [
            # (op, cita_cod, paquete, medio, banco, monto_base, desc_pct, tipo_comp, doc_rec, razon_social, fecha_op)
            ("OP-DEMO-0001", "CIT-DEMO-001", None, C_FIN.MedioPago.YAPE_PLIN, "Yape BCP", Decimal("180.00"), Decimal("0.00"), C_FIN.TipoComprobante.BOLETA, "46100001", "Rosa María Quispe Condori", hoy - timedelta(days=6)),
            ("OP-DEMO-0002", "CIT-DEMO-003", None, C_FIN.MedioPago.TARJETA, "Niubiz Visa", Decimal("140.00"), Decimal("15.00"), C_FIN.TipoComprobante.BOLETA, "46100004", "Miguel Ángel Cárdenas Ramos", hoy - timedelta(days=5)),
            ("OP-DEMO-0003", "CIT-DEMO-004", None, C_FIN.MedioPago.TRANSFERENCIA, "BBVA Perú", Decimal("180.00"), Decimal("0.00"), C_FIN.TipoComprobante.FACTURA, "20512345671", "INVERSIONES SALAZAR CHAVEZ S.A.C.", hoy - timedelta(days=5)),
            ("OP-DEMO-0004", "CIT-DEMO-007", None, C_FIN.MedioPago.EFECTIVO, "Caja Clínica", Decimal("180.00"), Decimal("0.00"), C_FIN.TipoComprobante.BOLETA, "46100003", "Patricia Elena Gutiérrez Silva", hoy - timedelta(days=3)),
            ("OP-DEMO-0005", None, paquetes[0], C_FIN.MedioPago.TRANSFERENCIA, "BCP", Decimal("840.00"), Decimal("0.00"), C_FIN.TipoComprobante.FACTURA, "20609876543", "CORPORACION EDUCATIVA ANDINA E.I.R.L.", hoy - timedelta(days=15)),
            ("OP-DEMO-0006", None, paquetes[1], C_FIN.MedioPago.TARJETA, "Izipay Mastercard", Decimal("1200.00"), Decimal("0.00"), C_FIN.TipoComprobante.BOLETA, "46100004", "Miguel Ángel Cárdenas Ramos", hoy - timedelta(days=15)),
        ]

        medios = [
            (C_FIN.MedioPago.YAPE_PLIN, "Yape BCP"),
            (C_FIN.MedioPago.TARJETA, "Niubiz Visa"),
            (C_FIN.MedioPago.TRANSFERENCIA, "BBVA Perú"),
            (C_FIN.MedioPago.EFECTIVO, "Caja Clínica"),
        ]
        rucs_demo = [
            ("20512345671", "INVERSIONES SALAZAR CHAVEZ S.A.C."),
            ("20609876543", "CORPORACION EDUCATIVA ANDINA E.I.R.L."),
            ("20548796321", "SERVICIOS GENERALES DEL SUR S.A.C."),
            ("20601122334", "CONSULTORA EDUCATIVA LIMA NORTE S.R.L."),
        ]

        op_seq = 7
        # Pagos y comprobantes para los demás paquetes
        for idx_p, paq in enumerate(paquetes[2:], start=1):
            op = f"OP-DEMO-{op_seq:04d}"
            op_seq += 1
            medio, banco = medios[idx_p % len(medios)]
            apod_p = paq.paciente.apoderado.persona
            es_factura = idx_p % 3 == 0
            if es_factura:
                doc_r, raz = rucs_demo[idx_p % len(rucs_demo)]
                t_comp = C_FIN.TipoComprobante.FACTURA
            else:
                doc_r = apod_p.nro_documento
                raz = f"{apod_p.nombres} {apod_p.apellidos}"
                t_comp = C_FIN.TipoComprobante.BOLETA
            pagos_spec.append((
                op, None, paq, medio, banco, paq.precio_lista, Decimal("0.00"),
                t_comp, doc_r, raz, paq.fecha_compra,
            ))

        # Pagos y comprobantes para todas las citas ATENDIDA restantes (5 meses de histórico)
        citas_ya_pagadas = {p[1] for p in pagos_spec if p[1]}
        atendidas_ordenadas = sorted(
            (c for c in citas.values() if c.estado_cita == C_CITAS.EstadoCita.ATENDIDA),
            key=lambda x: x.codigo_cita,
        )
        for idx_c, cita_a in enumerate(atendidas_ordenadas):
            if cita_a.codigo_cita in citas_ya_pagadas:
                continue
            op = f"OP-DEMO-{op_seq:04d}"
            op_seq += 1
            medio, banco = medios[idx_c % len(medios)]
            apod_p = cita_a.paciente.apoderado.persona
            es_factura = idx_c % 5 == 0
            if es_factura:
                doc_r, raz = rucs_demo[idx_c % len(rucs_demo)]
                t_comp = C_FIN.TipoComprobante.FACTURA
            else:
                doc_r = apod_p.nro_documento
                raz = f"{apod_p.nombres} {apod_p.apellidos}"
                t_comp = C_FIN.TipoComprobante.BOLETA
            d_pct = Decimal("15.00") if idx_c % 7 == 0 else Decimal("0.00")
            pagos_spec.append((
                op, cita_a.codigo_cita, None, medio, banco,
                cita_a.especialista.tarifa_base_consulta, d_pct,
                t_comp, doc_r, raz, cita_a.horario.fecha,
            ))

        for op, cod_cita, paq, medio, banco, m_base, d_pct, t_comp, doc_r, raz, fecha_op in pagos_spec:
            cita_obj = citas[cod_cita] if cod_cita else None
            if PagoVoucher.objects.filter(nro_operacion_bancaria=op).exists():
                continue
            if cita_obj and PagoVoucher.objects.filter(cita=cita_obj).exists():
                continue
            if paq and PagoVoucher.objects.filter(paquete=paq).exists():
                continue

            m_desc = C_FIN.q2(m_base * d_pct / Decimal("100"))
            m_pagado = C_FIN.q2(m_base - m_desc)
            fecha_dt = timezone.make_aware(datetime.combine(fecha_op, time(17, 0)), C_CITAS.TZ_LIMA)
            pago = PagoVoucher.objects.create(
                cita=cita_obj,
                paquete=paq,
                convenio=conv_pacifico if d_pct > 0 else None,
                campana=campana if cod_cita == "CIT-DEMO-001" else None,
                medio_pago=medio,
                entidad_bancaria=banco,
                nro_operacion_bancaria=op,
                fecha_operacion=fecha_op,
                monto_base=m_base,
                porcentaje_descuento=d_pct,
                monto_descuento=m_desc,
                monto_pagado=m_pagado,
                url_voucher_s3=f"vouchers/demo/{op}.jpg",
                mime_type="image/jpeg",
                validado=True,
                validado_por=admision,
                fecha_validacion=fecha_dt,
                registrado_por=admision,
            )
            comp = S_FIN.emitir_comprobante(
                pago_id=pago.pk,
                tipo_comprobante=t_comp,
                doc_receptor=doc_r,
                nombre_razon_social=raz,
                usuario=admision,
            )
            ComprobantePago.objects.filter(pk=comp.pk).update(fecha_emision=fecha_dt)

        # Liquidaciones de honorarios para los últimos 5 meses (4 cerradas/pagadas + mes actual)
        periodos: list[tuple[int, int, str]] = []
        anio_p, mes_p = hoy.year, hoy.month
        for _ in range(5):
            periodos.append((anio_p, mes_p, f"{anio_p:04d}-{mes_p:02d}"))
            mes_p -= 1
            if mes_p == 0:
                mes_p = 12
                anio_p -= 1

        estado_mes_actual = {
            "esp.neuropediatria": C_FIN.EstadoLiquidacion.PAGADA,
            "esp.lenguaje": C_FIN.EstadoLiquidacion.APROBADA,
            "esp.psicologia": C_FIN.EstadoLiquidacion.CALCULADA,
            "esp.ocupacional": C_FIN.EstadoLiquidacion.PAGADA,
            "esp.psicopedagogia": C_FIN.EstadoLiquidacion.APROBADA,
            "esp.pediatria": C_FIN.EstadoLiquidacion.PAGADA,
            "esp.nutricion": C_FIN.EstadoLiquidacion.CALCULADA,
        }

        for idx_per, (anio_p, mes_p, periodo) in enumerate(periodos):
            for esp_key, esp in especialistas.items():
                if LiquidacionHonorarios.objects.filter(
                    especialista=esp, periodo_mes_anio=periodo
                ).exists():
                    continue
                citas_mes = list(
                    Cita.objects.select_related("horario", "paciente__persona")
                    .filter(
                        especialista=esp,
                        estado_cita=C_CITAS.EstadoCita.ATENDIDA,
                        horario__fecha__year=anio_p,
                        horario__fecha__month=mes_p,
                    )
                    .order_by("horario__fecha", "horario__hora_inicio")
                )
                if not citas_mes:
                    continue

                pct = Decimal(esp.porcentaje_honorario)
                tarifa = Decimal(esp.tarifa_base_consulta)
                detalle = []
                bruto = Decimal("0.00")
                for c_mes in citas_mes:
                    honorario = C_FIN.q2(tarifa * pct / Decimal("100"))
                    bruto += honorario
                    detalle.append({
                        "id_cita": str(c_mes.pk),
                        "codigo_cita": c_mes.codigo_cita,
                        "fecha": c_mes.horario.fecha.isoformat(),
                        "paciente": str(c_mes.paciente.persona),
                        "modalidad": c_mes.modalidad,
                        "tarifa_aplicada": str(tarifa),
                        "porcentaje": str(pct),
                        "honorario": str(honorario),
                    })
                bruto = C_FIN.q2(bruto)
                retencion = C_FIN.q2(bruto * Decimal("0.08"))
                neto = C_FIN.q2(bruto - retencion)
                est_liq = (
                    estado_mes_actual.get(esp_key, C_FIN.EstadoLiquidacion.APROBADA)
                    if idx_per == 0
                    else C_FIN.EstadoLiquidacion.PAGADA
                )
                fecha_cierre = timezone.make_aware(
                    datetime(anio_p, mes_p, min(28, hoy.day if idx_per == 0 else 28), 18, 0),
                    C_CITAS.TZ_LIMA,
                )
                liq = LiquidacionHonorarios.objects.create(
                    especialista=esp,
                    periodo_mes_anio=periodo,
                    total_citas_atendidas=len(citas_mes),
                    monto_bruto=bruto,
                    retencion_impuesto=retencion,
                    monto_neto=neto,
                    retencion_exonerada=False,
                    detalle=detalle,
                    estado_pago=est_liq,
                    aprobada_por=admin if est_liq != C_FIN.EstadoLiquidacion.CALCULADA else None,
                    fecha_aprobacion=fecha_cierre if est_liq != C_FIN.EstadoLiquidacion.CALCULADA else None,
                    fecha_pago=fecha_cierre if est_liq == C_FIN.EstadoLiquidacion.PAGADA else None,
                )
                for c_mes in citas_mes:
                    c_mes.liquidacion = liq
                    c_mes.save(update_fields=["liquidacion"])

    # ───────────────────────── AUDITORÍA ADICIONAL ─────────────────────────
    def _seed_auditoria_extra(self, usuarios: dict[str, Usuario]):
        if AuditoriaLog.objects.filter(
            entidad_auditada="Usuario", payload_after__evento="LOGIN_EXITOSO"
        ).exists():
            return
        for uname, usr in usuarios.items():
            audit.registrar_evento(
                entidad="Usuario",
                id_registro=usr.pk,
                operacion=AuditoriaLog.Operacion.STATE_CHG,
                antes=None,
                despues={"evento": "LOGIN_EXITOSO", "username": uname, "rol": usr.rol.nombre_rol},
                usuario=usr,
            )

    # ───────────────────────── RESUMEN ─────────────────────────
    def _imprimir_resumen(
        self,
        usuarios: dict[str, Usuario],
        pacientes: dict[str, Paciente],
        citas: dict[str, Cita],
    ):
        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("=== SEED DEMO COMPLETADO ==="))
        self.stdout.write(f"Contraseña general demo: {PASSWORD_DEMO}")
        self.stdout.write("Usuarios:")
        for uname, u in usuarios.items():
            self.stdout.write(f"  - {uname} | Rol: {u.rol.nombre_rol} | ID: {u.id_usuario}")
        self.stdout.write("Pacientes clave:")
        for dni, etiqueta in [
            ("70100001", "Habilitado principal"),
            ("70100002", "Alerta Roja activa"),
            ("70100012", "Sin consentimiento firmado"),
            ("70100013", "Estado Inactivo"),
            ("70100014", "Estado Reingreso"),
        ]:
            pac = pacientes[dni]
            self.stdout.write(f"  - DNI {dni} ({etiqueta}) | {pac.codigo_paciente} | ID: {pac.pk}")
        self.stdout.write("Citas clave de hoy:")
        for cod in ("CIT-DEMO-017", "CIT-DEMO-018", "CIT-DEMO-019", "CIT-DEMO-020"):
            c = citas[cod]
            self.stdout.write(
                f"  - {cod} | {c.modalidad} | {c.estado_cita} | ID: {c.id_cita}"
            )
        self.stdout.write(f"Total registros en TB_AUDITORIA_LOGS: {AuditoriaLog.objects.count()}")
