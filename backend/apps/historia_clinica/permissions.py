"""
RBAC + aislamiento clínico del PKG-03.

Modos de contenido sobre una evolución:
  COMPLETO  → todo el contenido clínico.
  RESUMEN   → (caso psicológico complejo, otra especialidad) sin notas detalladas.
  METADATA  → Secretaria: solo metadatos administrativos.
  DENEGADO  → sin acceso.
"""
from dataclasses import dataclass, field

from rest_framework.permissions import BasePermission

from apps.citas.models import Cita, Especialista

from . import constants as C

COMPLETO = "COMPLETO"
RESUMEN = "RESUMEN_EJECUTIVO"
METADATA = "SOLO_METADATOS"
DENEGADO = "DENEGADO"


def rol_nombre(user) -> str | None:
    return getattr(getattr(user, "rol", None), "nombre_rol", None)


@dataclass
class Actor:
    user: object
    rol: str | None
    especialista: Especialista | None = None
    _relaciones: dict = field(default_factory=dict)

    @classmethod
    def desde(cls, user) -> "Actor":
        especialista = None
        persona_id = getattr(user, "persona_id", None)
        if persona_id:
            especialista = (
                Especialista.objects.select_related("persona", "especialidad")
                .filter(pk=persona_id, activo=True)
                .first()
            )
        return cls(user=user, rol=rol_nombre(user), especialista=especialista)

    @property
    def es_gerente(self) -> bool:
        return self.rol == C.ROL_GERENTE

    @property
    def es_secretaria(self) -> bool:
        return self.rol == C.ROL_SECRETARIA

    @property
    def areas_admin(self):
        """frozenset de áreas si es Admin de área; None en cualquier otro rol."""
        return C.AREAS_POR_ADMIN.get(self.rol)

    @property
    def es_especialista(self) -> bool:
        return self.rol == C.ROL_ESPECIALISTA and self.especialista is not None

    def relacionado_con(self, paciente_id) -> bool:
        """El especialista tiene (o tuvo) una cita vigente con el paciente."""
        if not self.es_especialista:
            return False
        if paciente_id not in self._relaciones:
            self._relaciones[paciente_id] = (
                Cita.objects.filter(paciente_id=paciente_id, especialista_id=self.especialista.pk)
                .exclude(estado_cita__in=C.ESTADOS_CITA_SIN_RELACION)
                .exists()
            )
        return self._relaciones[paciente_id]


def actor_de(request) -> Actor:
    actor = getattr(request, "_actor_hc", None)
    if actor is None:
        actor = Actor.desde(request.user)
        request._actor_hc = actor
    return actor


def modo_paciente(actor: Actor, paciente_id) -> str:
    if actor.es_gerente or actor.areas_admin is not None:
        return COMPLETO
    if actor.es_secretaria:
        return METADATA
    if actor.es_especialista and actor.relacionado_con(paciente_id):
        return COMPLETO
    return DENEGADO


def modo_evolucion(actor: Actor, evolucion) -> str:
    """Requiere evolucion con select_related de historia__paciente y especialidad."""
    area = evolucion.especialidad.area_clinica
    if actor.es_gerente:
        return COMPLETO
    if actor.areas_admin is not None:
        return COMPLETO if area in actor.areas_admin else DENEGADO
    if actor.es_secretaria:
        return METADATA
    if actor.es_especialista:
        if evolucion.especialista_id == actor.especialista.pk:
            return COMPLETO
        if not actor.relacionado_con(evolucion.historia.paciente_id):
            return DENEGADO
        if (
            evolucion.historia.paciente.caso_psicologico_complejo
            and area == C.AREA_PSICOLOGIA
            and actor.especialista.especialidad.area_clinica != C.AREA_PSICOLOGIA
        ):
            return RESUMEN
        return COMPLETO
    return DENEGADO


class AccesoHistoriaClinica(BasePermission):
    """Todo rol salvo Apoderado/Paciente. El detalle fino lo resuelven Actor/modo_*."""

    message = "Su rol no tiene acceso al módulo de Historia Clínica."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and rol_nombre(user) in C.ROLES_HC)
