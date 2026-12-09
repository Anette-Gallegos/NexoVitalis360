from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("citas", "0003_paquete_fk_liquidacion"),
    ]

    operations = [
        migrations.AddField(
            model_name="enlacevideoconferencia",
            name="estado_aprovisionamiento",
            field=models.CharField(
                choices=[("PENDIENTE", "Pendiente"), ("LISTO", "Listo"), ("FALLIDO", "Fallido")],
                default="LISTO",
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name="enlacevideoconferencia",
            name="intentos_aprovisionamiento",
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="enlacevideoconferencia",
            name="ultimo_error",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="enlacevideoconferencia",
            name="regenerado_veces",
            field=models.PositiveSmallIntegerField(default=0),
        ),
    ]
