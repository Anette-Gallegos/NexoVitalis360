import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("citas", "0002_cmp_opcional"),
        ("finanzas", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="cita",
            name="sesion_descontada",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="cita",
            name="liquidacion",
            field=models.ForeignKey(
                blank=True, null=True, db_column="id_liquidacion", on_delete=django.db.models.deletion.PROTECT,
                related_name="citas", to="finanzas.liquidacionhonorarios",
            ),
        ),
        # 1) Fija el nombre de columna actual (sin cambio en BD, conserva el índice).
        migrations.AlterField(
            model_name="cita",
            name="id_paquete_usado",
            field=models.UUIDField(blank=True, null=True, db_index=True, db_column="id_paquete_usado"),
        ),
        # 2) Renombra el atributo (misma columna: sin cambio en BD).
        migrations.RenameField(model_name="cita", old_name="id_paquete_usado", new_name="paquete_usado"),
        # 3) UUID suelto -> FK real a TB_PAQUETES_SESIONES (solo añade la restricción).
        migrations.AlterField(
            model_name="cita",
            name="paquete_usado",
            field=models.ForeignKey(
                blank=True, null=True, db_column="id_paquete_usado", on_delete=django.db.models.deletion.SET_NULL,
                related_name="citas", to="finanzas.paquetesesiones",
            ),
        ),
    ]
