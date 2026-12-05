import itertools
from datetime import datetime, timedelta
from decimal import Decimal

from django.utils import timezone

from apps.citas import constants as C
from apps.citas.models import Cita, Especialidad, Especialista, Horario
from apps.core.models import Persona, Rol, Usuario
from apps.filiacion.models import Apoderado, Consentimiento, Paciente, Pretriaje

_seq = itertools.count(1)
PASSWORD = "Clave-Segura-123"


def _n() -> int:
    return next(_seq)


def ahora_lima() -> datetime:
    return timezone.now().astimezone(C.TZ_LIMA)


def futuro_local(dias: int = 3, hora: int = 10, minuto: int = 0) -> datetime:
    """Datetime NAIVE en hora local de Lima, `dias` días respecto a hoy (puede ser negativo)."""
    base = ahora_lima() + timedelta(days=dias)
    return base.replace(hour=hora, minute=minuto, second=0, microsecond=0, tzinfo=None)


def pasado_local(dias: int = 1, hora: int = 9, minuto: int = 0) -> datetime:
    return futuro_local(-dias, hora, minuto)


# ───────────────────────── Seguridad / personas ─────────────────────────
def crear_persona(**extra) -> Persona:
    n = _n()
    datos = dict(
        tipo_documento=Persona.TipoDocumento.DNI,
        nro_documento=str(70000000 + n),
        nombres=f"Nombre{n}",
        apellidos=f"Apellido{n}",
    )
    datos.update(extra)
    persona = Persona(**datos)
    persona.save()
    return persona


def crear_rol(nombre: str) -> Rol:
    rol = Rol.objects.filter(nombre_rol=nombre).first()
    if rol:
        return rol
    rol = Rol(nombre_rol=nombre, nivel_acceso=1)
    rol.save()
    return rol


def crear_usuario(rol_nombre: str, persona: Persona | None = None) -> Usuario:
    n = _n()
    usuario = Usuario(
        persona=persona or crear_persona(),
        rol=crear_rol(rol_nombre),
        username=f"user{n}",
        email=f"user{n}@nexovitalis.test",
    )
    usuario.set_password(PASSWORD)
    usuario.save()
    return usuario


# ───────────────────────── Especialistas / horarios ─────────────────────────
def crear_especialidad(area: str = C.AreaClinica.MEDICINA, nombre: str | None = None) -> Especialidad:
    esp = Especialidad(nombre=nombre or f"Especialidad {_n()}", area_clinica=area, duracion_default_min=30)
    esp.save()
    return esp


def crear_especialista(especialidad: Especialidad | None = None, **persona_extra) -> Especialista:
    n = _n()
    esp = Especialista(
        persona=crear_persona(**persona_extra),
        especialidad=especialidad or crear_especialidad(),
        nro_colegiatura_cmp=f"CMP{n:06d}",
        tarifa_base_consulta=Decimal("80.00"),
        porcentaje_honorario=Decimal("60.00"),
    )
    esp.save()
    return esp


def crear_horario(
    especialista: Especialista,
    inicio_local: datetime,
    minutos: int = 30,
    estado: str = C.EstadoSlot.LIBRE,
) -> Horario:
    h = Horario(
        especialista=especialista,
        fecha=inicio_local.date(),
        hora_inicio=inicio_local.time(),
        hora_fin=(inicio_local + timedelta(minutes=minutos)).time(),
        consultorio_ubicacion="Consultorio 1",
        estado_slot=estado,
    )
    h.save()
    return h


def horario_unico(especialista: Especialista, futuro: bool = True, minutos: int = 30) -> Horario:
    """Horario a las 09:00 en una fecha distinta cada vez (evita colisiones de UNIQUE)."""
    n = _n()
    inicio = futuro_local(dias=2 + n, hora=9) if futuro else pasado_local(dias=1 + n, hora=9)
    return crear_horario(especialista, inicio, minutos)


# ───────────────────────── Filiación (PKG-01) ─────────────────────────
def crear_consentimiento(
    paciente, apoderado, tipo=Consentimiento.Tipo.GENERAL, *, firmado=True, vigente=True, version=1
) -> Consentimiento:
    c = Consentimiento(
        paciente=paciente,
        apoderado=apoderado,
        tipo_consentimiento=tipo,
        numero_version=version,
        firmado=firmado,
        fecha_firma=timezone.now() if firmado else None,
        vigente=vigente,
    )
    c.save()
    return c


def crear_paciente_habilitado(
    *,
    alerta_roja: bool = False,
    clasificacion: str | None = None,
    consentimiento_general: bool = True,
    consentimiento_teleconsulta: bool = False,
    pretriaje: bool = True,
    apoderado_vinculado: bool = True,
    contacto: bool = True,
    estado: str | None = None,
) -> tuple[Paciente, Apoderado]:
    extra = {"telefono": "999111222", "email": f"apo{_n()}@nexovitalis.test"} if contacto else {}
    apoderado = Apoderado(persona=crear_persona(**extra), vinculo_parentesco=Apoderado.Vinculo.MADRE)
    apoderado.save()

    datos = {"persona": crear_persona(), "apoderado": apoderado if apoderado_vinculado else None}
    if estado:
        datos["estado_operativo"] = estado
    paciente = Paciente(**datos)
    paciente.save()

    if consentimiento_general:
        crear_consentimiento(paciente, apoderado, Consentimiento.Tipo.GENERAL)
    if consentimiento_teleconsulta:
        crear_consentimiento(paciente, apoderado, Consentimiento.Tipo.TELECONSULTA)
    if pretriaje:
        clas = clasificacion or (
            Pretriaje.Clasificacion.ROJO if alerta_roja else Pretriaje.Clasificacion.VERDE
        )
        Pretriaje(
            paciente=paciente, apoderado=apoderado, alerta_roja=alerta_roja, clasificacion_urgencia=clas
        ).save()
    return paciente, apoderado


# ───────────────────────── Citas ─────────────────────────
def crear_cita_directa(
    *,
    paciente,
    especialista,
    horario,
    estado: str = C.EstadoCita.CONFIRMADA,
    modalidad: str = C.Modalidad.PRESENCIAL,
    id_paquete=None,
) -> Cita:
    """Inserta una cita saltándose reservar_cita (para preparar estados de partida)."""
    cita = Cita(
        paciente=paciente,
        especialista=especialista,
        horario=horario,
        modalidad=modalidad,
        estado_cita=estado,
        motivo_consulta="Control pediátrico",
        id_paquete_usado=id_paquete,
    )
    cita.save()
    horario.estado_slot = C.EstadoSlot.OCUPADO
    horario.save(update_fields=["estado_slot"])
    return cita
