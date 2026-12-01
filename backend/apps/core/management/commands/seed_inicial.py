from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.core.models import Rol, Usuario

ROLES = (
    ("Gerente General", 100, "Acceso total a BI, auditoría, finanzas y configuración global."),
    ("Admin Medicina", 80, "Gestión de especialistas, agendas y supervisión clínica del área Medicina."),
    ("Admin Nutrición", 80, "Gestión de especialistas, agendas y supervisión clínica del área Nutrición."),
    ("Admin Psicología", 80, "Gestión de especialistas, agendas y supervisión clínica del área Psicología."),
    ("Administrador/Secretaria", 60, "Filiación, agendas, caja y facturación. Sin lectura de notas clínicas."),
    ("Especialista Clínico", 50, "Atención de sus propias citas, historia clínica, recetas y derivaciones."),
    ("Apoderado/Paciente", 10, "Portal restringido a sus menores vinculados."),
)


class Command(BaseCommand):
    help = "Crea los 7 roles institucionales y, opcionalmente, el usuario Gerente General inicial."

    def add_arguments(self, parser):
        parser.add_argument("--username")
        parser.add_argument("--email")
        parser.add_argument("--password")

    @transaction.atomic
    def handle(self, *args, **opciones):
        for nombre, nivel, descripcion in ROLES:
            _, creado = Rol.all_objects.get_or_create(
                nombre_rol=nombre,
                defaults={"nivel_acceso": nivel, "descripcion": descripcion},
            )
            self.stdout.write(f"{'Creado ' if creado else 'Existente'}: {nombre} ({nivel})")

        username = opciones["username"]
        if not username:
            return
        if not (opciones["email"] and opciones["password"]):
            raise CommandError("--username requiere también --email y --password.")
        if Usuario.all_objects.filter(username=username).exists():
            self.stdout.write(self.style.WARNING(f"El usuario '{username}' ya existe; no se modificó."))
            return

        Usuario.objects.create_user(
            username=username,
            email=opciones["email"],
            password=opciones["password"],
            rol=Rol.objects.get(nombre_rol="Gerente General"),
        )
        self.stdout.write(self.style.SUCCESS(f"Usuario Gerente General '{username}' creado."))