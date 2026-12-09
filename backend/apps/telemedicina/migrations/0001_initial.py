import django.core.validators
import django.db.models.deletion
import django.utils.timezone
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("citas", "0004_enlace_aprovisionamiento"),
        ("filiacion", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="EncuestaSatisfaccion",
            fields=[
                ("eliminacion_logica", models.BooleanField(default=False)),
                ("id_encuesta", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                (
                    "puntuacion_atencion",
                    models.PositiveSmallIntegerField(
                        blank=True, null=True,
                        validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(5)],
                    ),
                ),
                (
                    "puntuacion_plataforma",
                    models.PositiveSmallIntegerField(
                        blank=True, null=True,
                        validators=[django.core.validators.MinValueValidator(1), django.core.validators.MaxValueValidator(5)],
                    ),
                ),
                ("comentario", models.CharField(blank=True, default="", max_length=1000)),
                ("alerta_calidad", models.BooleanField(default=False)),
                ("fecha_envio", models.DateTimeField(default=django.utils.timezone.now, editable=False)),
                ("fecha_respuesta", models.DateTimeField(blank=True, null=True)),
                (
                    "apoderado",
                    models.ForeignKey(
                        db_column="id_apoderado", on_delete=django.db.models.deletion.PROTECT,
                        related_name="encuestas", to="filiacion.apoderado",
                    ),
                ),
                (
                    "cita",
                    models.OneToOneField(
                        db_column="id_cita", on_delete=django.db.models.deletion.PROTECT,
                        related_name="encuesta", to="citas.cita",
                    ),
                ),
                (
                    "especialista",
                    models.ForeignKey(
                        db_column="id_especialista", on_delete=django.db.models.deletion.PROTECT,
                        related_name="encuestas", to="citas.especialista",
                    ),
                ),
                (
                    "paciente",
                    models.ForeignKey(
                        db_column="id_paciente", on_delete=django.db.models.deletion.PROTECT,
                        related_name="encuestas", to="filiacion.paciente",
                    ),
                ),
            ],
            options={"db_table": "TB_ENCUESTAS_SATISFACCION"},
        ),
        migrations.AddIndex(
            model_name="encuestasatisfaccion",
            index=models.Index(fields=["especialista", "fecha_respuesta"], name="idx_enc_esp_resp"),
        ),
        migrations.AddIndex(
            model_name="encuestasatisfaccion",
            index=models.Index(fields=["fecha_envio"], name="idx_enc_envio"),
        ),
        migrations.AddConstraint(
            model_name="encuestasatisfaccion",
            constraint=models.CheckConstraint(
                check=models.Q(("puntuacion_atencion__isnull", True), models.Q(("puntuacion_atencion__gte", 1), ("puntuacion_atencion__lte", 5)), _connector="OR"),
                name="ck_encuesta_punt_atencion",
            ),
        ),
        migrations.AddConstraint(
            model_name="encuestasatisfaccion",
            constraint=models.CheckConstraint(
                check=models.Q(("puntuacion_plataforma__isnull", True), models.Q(("puntuacion_plataforma__gte", 1), ("puntuacion_plataforma__lte", 5)), _connector="OR"),
                name="ck_encuesta_punt_plataf",
            ),
        ),
        migrations.AddConstraint(
            model_name="encuestasatisfaccion",
            constraint=models.CheckConstraint(
                check=models.Q(
                    models.Q(("fecha_respuesta__isnull", True), ("puntuacion_atencion__isnull", True), ("puntuacion_plataforma__isnull", True)),
                    models.Q(("fecha_respuesta__isnull", False), ("puntuacion_atencion__isnull", False), ("puntuacion_plataforma__isnull", False)),
                    _connector="OR",
                ),
                name="ck_encuesta_respuesta_ok",
            ),
        ),
    ]
