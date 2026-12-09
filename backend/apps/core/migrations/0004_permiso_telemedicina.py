from django.db import migrations


def incorporar_permiso(apps, schema_editor):
    Permiso = apps.get_model("core", "Permiso")
    Rol = apps.get_model("core", "Rol")
    RolPermiso = apps.get_model("core", "RolPermiso")
    db = schema_editor.connection.alias
    permiso, creado = Permiso.objects.using(db).get_or_create(
        codigo_permiso="PKG-04.acceso",
        defaults={"modulo": "PKG-04", "descripcion": "Acceso a telemedicina y calidad"},
    )
    if creado:
        # Las matrices anteriores conservan el acceso que tenían a PKG-04.
        for rol in Rol.objects.using(db).filter(matriz_configurada=True, eliminacion_logica=False):
            RolPermiso.objects.using(db).create(rol=rol, permiso=permiso)


class Migration(migrations.Migration):
    dependencies = [("core", "0003_gobernanza")]
    operations = [migrations.RunPython(incorporar_permiso, migrations.RunPython.noop)]
