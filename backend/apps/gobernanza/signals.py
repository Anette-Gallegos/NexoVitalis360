from django.db import transaction
from django.dispatch import receiver
from django.utils import timezone

from apps.citas import constants as C
from apps.citas.models import Cita
from apps.citas.services import _crear_notificaciones
from apps.core import audit
from apps.core.models import Persona, Usuario
from apps.filiacion.signals import alerta_roja_activada

from apps.core.rbac import AREAS, RECEPCION


@receiver(alerta_roja_activada, dispatch_uid="gobernanza.alerta_roja")
@transaction.atomic
def avisar_alerta_roja(sender, *, pretriaje, paciente, usuario, **kwargs):
    ahora = timezone.localtime(timezone.now(), C.TZ_LIMA)
    citas = Cita.objects.filter(
        paciente=paciente,
        estado_cita__in=C.ESTADOS_AGENDA_VIGENTE,
        horario__fecha__gte=ahora.date(),
    ).select_related("horario", "especialista__especialidad", "especialista__persona").order_by(
        "horario__fecha", "horario__hora_inicio"
    )
    contexto = audit.iniciar_contexto(usuario=usuario)
    avisados = set()
    try:
        for cita in citas:
            if cita.horario.fin_local < ahora:
                continue
            area = cita.especialista.especialidad.area_clinica
            roles = [RECEPCION, *(nombre for nombre, valor in AREAS.items() if valor == area)]
            coordinadores = Usuario.objects.filter(rol__nombre_rol__in=roles, activo=True).select_related("persona")
            personas = [cita.especialista.persona]
            personas.extend(
                Persona(email=cuenta.persona.email or cuenta.email, telefono=cuenta.persona.telefono)
                if cuenta.persona else Persona(email=cuenta.email)
                for cuenta in coordinadores
            )
            for persona in personas:
                email = persona.email if persona.email.lower() not in avisados else ""
                telefono = persona.telefono if persona.telefono not in avisados else ""
                if email or telefono:
                    _crear_notificaciones(cita, C.TipoEvento.ALERTA_ROJA, Persona(email=email, telefono=telefono))
                    avisados.update((email.lower(), telefono))
    finally:
        audit.finalizar_contexto(contexto)
