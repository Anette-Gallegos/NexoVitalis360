from django.db import migrations, models


MODULOS = {
    "PKG-01": "Filiación",
    "PKG-02": "Citas y agendas",
    "PKG-03": "Historia clínica",
    "PKG-05": "Finanzas",
}


def cargar_permisos(apps, schema_editor):
    Permiso = apps.get_model("core", "Permiso")
    for modulo, descripcion in MODULOS.items():
        Permiso.objects.get_or_create(
            codigo_permiso=f"{modulo}.acceso",
            defaults={"modulo": modulo, "descripcion": f"Acceso a {descripcion}"},
        )
    for codigo, descripcion in (
        ("seguridad", "Gestión de usuarios y permisos"),
        ("auditoria", "Consulta de auditoría forense"),
        ("notificaciones", "Monitor de notificaciones"),
        ("bi", "Reportes gerenciales"),
    ):
        Permiso.objects.get_or_create(
            codigo_permiso=f"PKG-06.{codigo}",
            defaults={"modulo": "PKG-06", "descripcion": descripcion},
        )


class Migration(migrations.Migration):
    dependencies = [("core", "0002_auditoria_inmutable")]
    operations = [
        migrations.AddField(
            model_name="usuario",
            name="jwt_version",
            field=models.CharField(max_length=32, default="", editable=False),
        ),
        migrations.AddField(
            model_name="rol",
            name="matriz_configurada",
            field=models.BooleanField(default=False),
        ),
        migrations.RunPython(cargar_permisos, migrations.RunPython.noop),
    ]
