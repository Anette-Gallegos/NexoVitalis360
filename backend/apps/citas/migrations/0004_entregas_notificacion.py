from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("citas", "0003_paquete_fk_liquidacion")]
    operations = [
        migrations.AddField(
            model_name="notificacioncita", name="id_envio_proveedor",
            field=models.CharField(max_length=64, blank=True, default=""),
        ),
        migrations.AddField(
            model_name="notificacioncita", name="ultima_consulta_entrega",
            field=models.DateTimeField(null=True, blank=True),
        ),
    ]
