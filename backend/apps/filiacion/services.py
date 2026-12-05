"""
Lógica de negocio de PKG-01.

Toda escritura ocurre dentro de transaction.atomic(). La auditoría en TB_AUDITORIA_LOGS la
registra AuditableModel.save() (core) dentro de la misma transacción; las bajas lógicas pasan
por SoftDeleteModel.delete(), por lo que ningún DELETE físico es posible.
"""
from __future__ import annotations

import hashlib
import logging

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import connection, transaction
from django.db.models import Max
from django.utils import timezone

from apps.core.models import Persona

from . import constants as C
from .exceptions import AccionNoAutorizadaError, ConflictoError, ReglaNegocioError
from .models import Apoderado, Consentimiento, Paciente, Pretriaje
from .pdf import generar_pdf_consentimiento
from .permissions import rol_de
from .rules import (
    calcular_imc,
    es_menor_de_edad,
    evaluar_alerta_roja,
    normalizar_condiciones,
)
from .signals import alerta_roja_activada

logger = logging.getLogger(__name__)

PERSONA_MAP = {
    "nombres": "nombres",
    "apellidos": "apellidos",
    "nro_documento": "nro_documento",
    "fecha_nacimiento": "fecha_nacimiento",
    "telefono_principal": "telefono",
    "correo": "email",
    "direccion": "direccion",
}
PACIENTE_CAMPOS = (
    "telefono_secundario",
    "es_tea",
    "es_tdah",
    "caso_psicologico_complejo",
    "comorbilidades",
    "tipo_sangre",
    "alergias_cronicas",
    "antecedentes_perinatales",
    "colegio_grado",
)
PRETRIAJE_CAMPOS = (
    "peso_kg",
    "talla_cm",
    "temperatura_c",
    "presion_arterial",
    "frecuencia_cardiaca",
    "saturacion_o2",
    "antecedentes",
    "observaciones",
)


# ───────────────────────── Utilidades internas ─────────────────────────
def _usuario_o_none(usuario):
    return usuario if getattr(usuario, "pk", None) else None


def _limpiar(texto: str) -> str:
    return " ".join((texto or "").split())


def _bloquear(*claves: str) -> None:
    """Advisory locks transaccionales (orden canónico) contra carreras de unicidad."""
    if connection.vendor != "postgresql":
        return
    with connection.cursor() as cur:
        for clave in sorted(claves):
            cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [clave])


def _bloquear_paciente(pk) -> Paciente:
    return Paciente.objects.select_for_update(of=("self",)).select_related("persona").get(pk=pk)


def _aplicar(instancia, valores: dict) -> bool:
    cambiado = False
    for campo, valor in valores.items():
        if getattr(instancia, campo) != valor:
            setattr(instancia, campo, valor)
            cambiado = True
    return cambiado


def _validar_fecha_nacimiento_menor(fecha) -> None:
    try:
        menor = es_menor_de_edad(fecha)
    except ValueError as exc:
        raise ReglaNegocioError(str(exc), "FECHA_NACIMIENTO_INVALIDA") from exc
    if not menor:
        raise ReglaNegocioError(
            "El paciente debe ser menor de 18 años.", "PACIENTE_NO_MENOR"
        )


def _exigir_documento_disponible(nro: str, excluir_persona_pk=None) -> None:
    qs = Persona.all_objects.filter(nro_documento=nro)
    if excluir_persona_pk:
        qs = qs.exclude(pk=excluir_persona_pk)
    existente = qs.first()
    if existente is None:
        return
    if existente.eliminacion_logica:
        raise ConflictoError(
            "El documento pertenece a un registro dado de baja. Contacte a un administrador.",
            "DOCUMENTO_EN_BAJA",
        )
    raise ConflictoError("Ya existe una persona activa con ese documento.", "DOCUMENTO_DUPLICADO")


def _exigir_nombre_disponible(nombres: str, apellidos: str, excluir_pk=None) -> None:
    qs = Paciente.objects.filter(
        persona__nombres__iexact=nombres,
        persona__apellidos__iexact=apellidos,
        persona__eliminacion_logica=False,
    )
    if excluir_pk:
        qs = qs.exclude(pk=excluir_pk)
    if qs.exists():
        raise ConflictoError(
            "Ya existe un paciente activo con los mismos nombres y apellidos.",
            "NOMBRE_DUPLICADO",
        )


def _exigir_apoderado_activo(paciente: Paciente) -> Apoderado:
    apoderado = paciente.apoderado
    if apoderado is None or not apoderado.esta_activo:
        raise ReglaNegocioError(
            "El paciente no tiene un apoderado activo vinculado.", "SIN_APODERADO"
        )
    return apoderado


def _exigir_paciente_operativo(paciente: Paciente) -> None:
    if paciente.estado_operativo == C.ESTADO_INACTIVO:
        raise ReglaNegocioError(
            "El paciente está Inactivo: debe pasar primero a Reingreso.", "PACIENTE_INACTIVO"
        )


# ───────────────────────── Semáforo de habilitación ─────────────────────────
def _evaluar_requisitos(paciente: Paciente, referencia=None) -> dict:
    """
    referencia: instante a partir del cual pre-triaje y consentimiento deben ser posteriores
    (solo aplica cuando el paciente está en Reingreso).
    """
    apoderado = paciente.apoderado
    apoderado_ok = bool(apoderado and apoderado.esta_activo)

    ultimo = Pretriaje.objects.filter(paciente=paciente).order_by("-fecha_registro").first()
    pretriaje_ok = bool(ultimo) and (referencia is None or ultimo.fecha_registro >= referencia)

    consentimiento = (
        Consentimiento.objects.filter(
            paciente=paciente,
            tipo_consentimiento=Consentimiento.Tipo.GENERAL,
            firmado=True,
            vigente=True,
        )
        .order_by("-fecha_firma")
        .first()
    )
    consentimiento_ok = bool(consentimiento) and (
        referencia is None or (consentimiento.fecha_firma and consentimiento.fecha_firma >= referencia)
    )

    estado_ok = paciente.estado_operativo in (C.ESTADO_ACTIVO, C.ESTADO_REINGRESO)

    def detalle(ok, msg_ok, msg_error):
        return {"cumple": bool(ok), "detalle": msg_ok if ok else msg_error}

    sufijo = " posterior al reingreso" if referencia else ""
    return {
        "requisitos": {
            "paciente_activo": detalle(
                estado_ok,
                f"Paciente en estado {paciente.estado_operativo}.",
                "Paciente Inactivo: debe pasar por Reingreso.",
            ),
            "apoderado_vinculado": detalle(
                apoderado_ok,
                "Apoderado legal activo vinculado.",
                "Sin apoderado legal activo vinculado.",
            ),
            "pretriaje_registrado": detalle(
                pretriaje_ok,
                "Pre-triaje registrado.",
                f"No hay pre-triaje registrado{sufijo}.",
            ),
            "consentimiento_vigente": detalle(
                consentimiento_ok,
                "Consentimiento informado firmado y vigente.",
                f"No hay consentimiento firmado y vigente{sufijo}.",
            ),
        },
        "alerta_roja": bool(ultimo and ultimo.alerta_roja),
    }


def calcular_semaforo_habilitacion(paciente: Paciente) -> dict:
    referencia = (
        paciente.fecha_reingreso if paciente.estado_operativo == C.ESTADO_REINGRESO else None
    )
    evaluacion = _evaluar_requisitos(paciente, referencia)
    requisitos = evaluacion["requisitos"]
    habilitado = all(r["cumple"] for r in requisitos.values())
    alerta = evaluacion["alerta_roja"]
    return {
        "id_paciente": str(paciente.pk),
        "estado_operativo": paciente.estado_operativo,
        "habilitado_citas": habilitado,  # F7 / F8 hacia B4
        "habilitado_historia_clinica": habilitado,  # B7
        "alerta_roja": alerta,
        "modalidades_permitidas": list(
            C.MODALIDADES_CON_ALERTA_ROJA if alerta else C.MODALIDADES
        ),
        "requisitos": requisitos,
        "bloqueos": [
            {"requisito": nombre, "motivo": datos["detalle"]}
            for nombre, datos in requisitos.items()
            if not datos["cumple"]
        ],
    }


# ───────────────────────── Pacientes ─────────────────────────
@transaction.atomic
def crear_paciente(datos: dict, usuario) -> Paciente:
    nombres, apellidos = _limpiar(datos["nombres"]), _limpiar(datos["apellidos"])
    dni = datos["nro_documento"]

    estado = datos.get("estado_operativo", C.ESTADO_ACTIVO)
    if estado != C.ESTADO_ACTIVO:
        raise ReglaNegocioError(
            "Un paciente nuevo solo puede crearse en estado Activo.", "ESTADO_INICIAL_INVALIDO"
        )

    _bloquear(f"paciente-doc:{dni}", f"paciente-nombre:{nombres.lower()}|{apellidos.lower()}")
    _validar_fecha_nacimiento_menor(datos["fecha_nacimiento"])
    _exigir_documento_disponible(dni)
    _exigir_nombre_disponible(nombres, apellidos)

    apoderado = None
    if datos.get("apoderado_id"):
        apoderado = Apoderado.objects.filter(
            pk=datos["apoderado_id"], estado=Apoderado.Estado.ACTIVO
        ).first()
        if apoderado is None:
            raise ReglaNegocioError("El apoderado indicado no existe o no está activo.", "APODERADO_INVALIDO")

    persona = Persona(
        tipo_documento=Persona.TipoDocumento.DNI,
        nro_documento=dni,
        nombres=nombres,
        apellidos=apellidos,
        fecha_nacimiento=datos["fecha_nacimiento"],
        sexo=C.GENERO_A_SEXO.get(datos.get("genero", ""), ""),
        telefono=datos["telefono_principal"],
        email=datos.get("correo", ""),
        direccion=datos.get("direccion", ""),
    )
    persona.save()

    paciente = Paciente(
        persona=persona,
        apoderado=apoderado,
        estado_operativo=C.ESTADO_ACTIVO,
        **{c: datos[c] for c in PACIENTE_CAMPOS if c in datos},
    )
    paciente.save()
    return paciente


@transaction.atomic
def actualizar_paciente(paciente: Paciente, datos: dict, usuario) -> Paciente:
    paciente = _bloquear_paciente(paciente.pk)
    persona = paciente.persona

    nombres = _limpiar(datos.get("nombres", persona.nombres))
    apellidos = _limpiar(datos.get("apellidos", persona.apellidos))
    dni = datos.get("nro_documento", persona.nro_documento)

    _bloquear(f"paciente-doc:{dni}", f"paciente-nombre:{nombres.lower()}|{apellidos.lower()}")
    if dni != persona.nro_documento:
        _exigir_documento_disponible(dni, excluir_persona_pk=persona.pk)
    if (nombres.lower(), apellidos.lower()) != (persona.nombres.lower(), persona.apellidos.lower()):
        _exigir_nombre_disponible(nombres, apellidos, excluir_pk=paciente.pk)
    if "fecha_nacimiento" in datos:
        _validar_fecha_nacimiento_menor(datos["fecha_nacimiento"])

    valores_persona = {
        destino: datos[origen] for origen, destino in PERSONA_MAP.items() if origen in datos
    }
    if "nombres" in datos:
        valores_persona["nombres"] = nombres
    if "apellidos" in datos:
        valores_persona["apellidos"] = apellidos
    if "genero" in datos:
        valores_persona["sexo"] = C.GENERO_A_SEXO.get(datos["genero"], "")
    if _aplicar(persona, valores_persona):
        persona.save()

    if _aplicar(paciente, {c: datos[c] for c in PACIENTE_CAMPOS if c in datos}):
        paciente.save()

    if "estado_operativo" in datos:
        cambiar_estado_operativo(paciente, datos["estado_operativo"], usuario)
    return paciente


@transaction.atomic
def cambiar_estado_operativo(paciente: Paciente, nuevo: str, usuario) -> Paciente:
    """Inactivo -> Reingreso -> Activo. Reingreso -> Activo exige datos actualizados."""
    actual = paciente.estado_operativo
    if nuevo == actual:
        return paciente
    if nuevo not in C.TRANSICIONES_ESTADO.get(actual, frozenset()):
        raise ReglaNegocioError(
            f"Transición inválida {actual} -> {nuevo}. "
            "Un paciente Inactivo debe pasar por Reingreso antes de volver a Activo.",
            "TRANSICION_INVALIDA",
        )

    if nuevo == C.ESTADO_REINGRESO:
        paciente.fecha_reingreso = timezone.now()
    elif nuevo == C.ESTADO_ACTIVO:
        requisitos = _evaluar_requisitos(paciente, paciente.fecha_reingreso)["requisitos"]
        faltantes = {
            n: d["detalle"] for n, d in requisitos.items() if n != "paciente_activo" and not d["cumple"]
        }
        if faltantes:
            raise ReglaNegocioError(
                "No se puede consolidar el reingreso: faltan requisitos actualizados.",
                "REINGRESO_INCOMPLETO",
                extra={"faltantes": faltantes},
            )
    paciente.estado_operativo = nuevo
    paciente.save()
    return paciente


@transaction.atomic
def baja_logica_paciente(paciente: Paciente, usuario) -> None:
    paciente = _bloquear_paciente(paciente.pk)
    persona = paciente.persona
    paciente.delete()  # eliminacion_logica = True (auditado)
    persona.delete()


# ───────────────────────── Apoderados ─────────────────────────
@transaction.atomic
def registrar_apoderado(paciente: Paciente, datos: dict, usuario) -> Apoderado:
    paciente = _bloquear_paciente(paciente.pk)
    nro = datos["nro_documento"]
    _bloquear(f"persona-doc:{nro}")

    if datos.get("fecha_nacimiento") and es_menor_de_edad(datos["fecha_nacimiento"]):
        raise ReglaNegocioError("El apoderado debe ser mayor de edad.", "APODERADO_MENOR")

    persona = Persona.all_objects.filter(nro_documento=nro).first()
    if persona is not None and persona.eliminacion_logica:
        raise ConflictoError(
            "El documento pertenece a un registro dado de baja. Contacte a un administrador.",
            "DOCUMENTO_EN_BAJA",
        )
    if persona is not None and Paciente.objects.filter(pk=persona.pk).exists():
        raise ReglaNegocioError("Un paciente menor no puede ser apoderado.", "PACIENTE_COMO_APODERADO")

    valores_persona = {
        "tipo_documento": datos.get("tipo_documento", Persona.TipoDocumento.DNI),
        "nombres": _limpiar(datos["nombres"]),
        "apellidos": _limpiar(datos["apellidos"]),
        "telefono": datos.get("telefono", ""),
        "email": datos.get("correo", ""),
        "direccion": datos.get("direccion", ""),
    }
    if datos.get("fecha_nacimiento"):
        valores_persona["fecha_nacimiento"] = datos["fecha_nacimiento"]

    if persona is None:
        persona = Persona(nro_documento=nro, **valores_persona)
        persona.save()
    elif _aplicar(persona, valores_persona):
        persona.save()

    apoderado = Apoderado.all_objects.filter(pk=persona.pk).first()
    valores_apoderado = {
        "vinculo_parentesco": datos["vinculo_parentesco"],
        "ocupacion": datos.get("ocupacion", ""),
        "contacto_emergencia": datos.get("contacto_emergencia", ""),
        "estado": Apoderado.Estado.ACTIVO,
        "eliminacion_logica": False,
    }
    if apoderado is None:
        apoderado = Apoderado(persona=persona, **valores_apoderado)
        apoderado.save()
    elif _aplicar(apoderado, valores_apoderado):
        apoderado.save()

    if paciente.apoderado_id != apoderado.pk:
        paciente.apoderado = apoderado
        paciente.save()
    return apoderado


@transaction.atomic
def actualizar_apoderado(apoderado: Apoderado, datos: dict, usuario) -> Apoderado:
    apoderado = Apoderado.objects.select_for_update(of=("self",)).select_related("persona").get(pk=apoderado.pk)
    persona = apoderado.persona

    for campo in ("nro_documento", "tipo_documento"):
        if campo in datos and datos[campo] != getattr(persona, campo):
            raise ReglaNegocioError(
                "El documento del apoderado no puede modificarse.", "DOCUMENTO_INMUTABLE"
            )
    if datos.get("fecha_nacimiento") and es_menor_de_edad(datos["fecha_nacimiento"]):
        raise ReglaNegocioError("El apoderado debe ser mayor de edad.", "APODERADO_MENOR")

    valores_persona = {
        destino: datos[origen]
        for origen, destino in {
            "nombres": "nombres",
            "apellidos": "apellidos",
            "fecha_nacimiento": "fecha_nacimiento",
            "telefono": "telefono",
            "correo": "email",
            "direccion": "direccion",
        }.items()
        if origen in datos
    }
    if _aplicar(persona, valores_persona):
        persona.save()
    valores_apoderado = {
        c: datos[c] for c in ("vinculo_parentesco", "ocupacion", "contacto_emergencia") if c in datos
    }
    if _aplicar(apoderado, valores_apoderado):
        apoderado.save()
    return apoderado


@transaction.atomic
def baja_logica_apoderado(apoderado: Apoderado, usuario) -> None:
    apoderado = Apoderado.objects.select_for_update(of=("self",)).get(pk=apoderado.pk)
    apoderado.estado = Apoderado.Estado.INACTIVO
    apoderado.save()
    apoderado.delete()


# ───────────────────────── Pre-triaje (ILA-0058..0063) ─────────────────────────
def _emitir_alerta_roja(pretriaje: Pretriaje, paciente: Paciente, usuario) -> None:
    transaction.on_commit(
        lambda: alerta_roja_activada.send_robust(
            sender=Pretriaje, pretriaje=pretriaje, paciente=paciente, usuario=usuario
        )
    )


@transaction.atomic
def registrar_pretriaje(paciente: Paciente, datos: dict, usuario) -> Pretriaje:
    paciente = _bloquear_paciente(paciente.pk)
    _exigir_paciente_operativo(paciente)
    apoderado = _exigir_apoderado_activo(paciente)

    previo = Pretriaje.objects.filter(paciente=paciente).order_by("-fecha_registro").first()
    alerta_previa = bool(previo and previo.alerta_roja)
    autorizado = rol_de(usuario) in C.ROLES_EDITAN_ALERTA_ROJA
    mantener = alerta_previa and not autorizado

    condiciones = normalizar_condiciones(datos.get("condiciones_riesgo", []))
    if mantener:  # un rol no autorizado no puede "limpiar" condiciones críticas ya activas
        for c in previo.condiciones_riesgo:
            if c in C.CONDICIONES_CRITICAS and c not in condiciones:
                condiciones.append(c)

    resultado = evaluar_alerta_roja(
        condiciones_riesgo=condiciones,
        temperatura_c=datos.get("temperatura_c"),
        saturacion_o2=datos.get("saturacion_o2"),
        nivel_manual=datos.get("nivel_riesgo"),
        mantener_alerta=mantener,
    )
    pretriaje = Pretriaje(
        paciente=paciente,
        apoderado=apoderado,
        condiciones_riesgo=condiciones,
        clasificacion_urgencia=resultado.clasificacion_urgencia,
        alerta_roja=resultado.alerta_roja,
        registrado_por=_usuario_o_none(usuario),
        **{c: datos[c] for c in PRETRIAJE_CAMPOS if c in datos},
    )
    pretriaje.imc = calcular_imc(pretriaje.peso_kg, pretriaje.talla_cm)
    pretriaje.save()

    if resultado.alerta_roja and not alerta_previa:
        _emitir_alerta_roja(pretriaje, paciente, usuario)
    return pretriaje


@transaction.atomic
def actualizar_pretriaje(pretriaje: Pretriaje, datos: dict, usuario) -> Pretriaje:
    pretriaje = Pretriaje.objects.select_for_update().get(pk=pretriaje.pk)
    autorizado = rol_de(usuario) in C.ROLES_EDITAN_ALERTA_ROJA
    bloqueado = pretriaje.alerta_roja and not autorizado

    if bloqueado:
        tocados = sorted(C.CAMPOS_PROTEGIDOS_ALERTA & set(datos))
        if tocados:
            raise AccionNoAutorizadaError(
                "Con alerta roja activa solo un Especialista tratante o un Administrador "
                "puede editar o desmarcar condiciones críticas.",
                "ALERTA_ROJA_BLOQUEADA",
                extra={"campos": tocados},
            )

    alerta_antes = pretriaje.alerta_roja
    for campo in PRETRIAJE_CAMPOS:
        if campo in datos:
            setattr(pretriaje, campo, datos[campo])
    if "condiciones_riesgo" in datos:
        pretriaje.condiciones_riesgo = normalizar_condiciones(datos["condiciones_riesgo"])

    pretriaje.imc = calcular_imc(pretriaje.peso_kg, pretriaje.talla_cm)
    resultado = evaluar_alerta_roja(
        condiciones_riesgo=pretriaje.condiciones_riesgo,
        temperatura_c=pretriaje.temperatura_c,
        saturacion_o2=pretriaje.saturacion_o2,
        nivel_manual=datos.get("nivel_riesgo"),
        mantener_alerta=bloqueado,
    )
    pretriaje.alerta_roja = resultado.alerta_roja
    pretriaje.clasificacion_urgencia = resultado.clasificacion_urgencia
    pretriaje.save()

    if resultado.alerta_roja and not alerta_antes:
        _emitir_alerta_roja(pretriaje, pretriaje.paciente, usuario)
    return pretriaje


# ───────────────────────── Consentimiento informado (EDU-0029) ─────────────────────────
_FIRMAS_ARCHIVO = (
    (b"%PDF-", "application/pdf", "pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png", "png"),
    (b"\xff\xd8\xff", "image/jpeg", "jpg"),
)


def _siguiente_version(paciente: Paciente, tipo: str) -> int:
    maximo = Consentimiento.all_objects.filter(paciente=paciente, tipo_consentimiento=tipo).aggregate(
        m=Max("numero_version")
    )["m"]
    return (maximo or 0) + 1


def _validar_tipo_consentimiento(tipo: str) -> None:
    if tipo not in Consentimiento.Tipo.values:
        raise ReglaNegocioError("Tipo de consentimiento inválido.", "TIPO_CONSENTIMIENTO_INVALIDO")


def generar_plantilla_consentimiento(paciente: Paciente, tipo: str, usuario) -> bytes:
    """Paso 1: PDF prellenado (datos del menor + apoderado activo). No persiste filas."""
    _validar_tipo_consentimiento(tipo)
    _exigir_paciente_operativo(paciente)
    apoderado = _exigir_apoderado_activo(paciente)
    return generar_pdf_consentimiento(
        paciente=paciente,
        apoderado=apoderado,
        tipo=tipo,
        version=f"v{_siguiente_version(paciente, tipo)}.0",
        fecha_emision=timezone.now(),
    )


def registrar_consentimiento_firmado(paciente: Paciente, archivo, tipo: str, usuario) -> Consentimiento:
    """Paso 2: sube el documento firmado a S3/MinIO, calcula SHA-256 y crea una nueva versión."""
    _validar_tipo_consentimiento(tipo)
    if archivo.size > C.MAX_TAMANO_CONSENTIMIENTO:
        raise ReglaNegocioError("El archivo excede el máximo de 10 MB.", "ARCHIVO_MUY_GRANDE")
    contenido = archivo.read()
    if not contenido:
        raise ReglaNegocioError("El archivo está vacío.", "ARCHIVO_VACIO")
    firma = next((f for f in _FIRMAS_ARCHIVO if contenido.startswith(f[0])), None)
    if firma is None:
        raise ReglaNegocioError("Formato no permitido. Use PDF, JPG o PNG.", "FORMATO_INVALIDO")
    _, mime, extension = firma
    sha256 = hashlib.sha256(contenido).hexdigest()

    with transaction.atomic():
        paciente = _bloquear_paciente(paciente.pk)  # serializa versiones por paciente
        _exigir_paciente_operativo(paciente)
        apoderado = _exigir_apoderado_activo(paciente)

        numero = _siguiente_version(paciente, tipo)
        ruta = f"consentimientos/{paciente.pk}/{tipo.lower()}/v{numero}.0_{sha256[:12]}.{extension}"
        clave = default_storage.save(ruta, ContentFile(contenido))
        try:
            for previo in Consentimiento.objects.filter(
                paciente=paciente, tipo_consentimiento=tipo, vigente=True
            ):
                previo.vigente = False
                previo.save()

            consentimiento = Consentimiento(
                paciente=paciente,
                apoderado=apoderado,
                tipo_consentimiento=tipo,
                numero_version=numero,
                firmado=True,
                fecha_firma=timezone.now(),
                url_documento_s3=clave,
                hash_integridad=sha256,
                mime_type=mime,
                tamano_bytes=len(contenido),
                vigente=True,
                registrado_por=_usuario_o_none(usuario),
            )
            consentimiento.save()
        except Exception:
            # Limpieza de huérfano en el storage (no es un registro de BD).
            try:
                default_storage.delete(clave)
            except Exception:  # pragma: no cover
                logger.exception("No se pudo limpiar el archivo huérfano %s", clave)
            raise
    return consentimiento


@transaction.atomic
def anular_consentimiento(consentimiento: Consentimiento, usuario) -> None:
    """ILA-0085: anulación lógica; el historial de versiones permanece."""
    consentimiento = Consentimiento.objects.select_for_update().get(pk=consentimiento.pk)
    if consentimiento.vigente:
        consentimiento.vigente = False
        consentimiento.save()
    consentimiento.delete()
