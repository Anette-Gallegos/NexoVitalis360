"""Funciones puras (sin I/O) del paquete. Seguras para ejecutarse en < 50 ms."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Iterable

from django.utils import timezone

from . import constants as C


# ───────────────────────── Edad ─────────────────────────
def calcular_edad(fecha_nacimiento: date, hoy: date | None = None) -> tuple[int, int]:
    """Devuelve (años cumplidos, meses restantes)."""
    hoy = hoy or timezone.localdate()
    if fecha_nacimiento > hoy:
        raise ValueError("La fecha de nacimiento no puede ser futura.")
    meses = (hoy.year - fecha_nacimiento.year) * 12 + (hoy.month - fecha_nacimiento.month)
    if hoy.day < fecha_nacimiento.day:
        meses -= 1
    return meses // 12, meses % 12


def es_menor_de_edad(fecha_nacimiento: date, hoy: date | None = None) -> bool:
    anios, _ = calcular_edad(fecha_nacimiento, hoy)
    return anios < C.EDAD_MAXIMA_EXCLUSIVA


# ───────────────────────── IMC ─────────────────────────
def calcular_imc(peso_kg, talla_cm) -> Decimal | None:
    if peso_kg in (None, "") or talla_cm in (None, ""):
        return None
    peso, talla = Decimal(str(peso_kg)), Decimal(str(talla_cm))
    if peso <= 0 or talla <= 0:
        return None
    metros = talla / Decimal("100")
    return (peso / (metros * metros)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# ───────────────────────── Alerta roja (ILA-0062) ─────────────────────────
@dataclass(frozen=True)
class ResultadoTriaje:
    alerta_roja: bool
    clasificacion_urgencia: str
    condiciones_criticas: tuple[str, ...]
    motivos: tuple[str, ...]


def normalizar_condiciones(condiciones: Iterable[str] | None) -> list[str]:
    vistos: list[str] = []
    for item in condiciones or []:
        clave = str(item).strip().lower()
        if clave and clave not in vistos:
            vistos.append(clave)
    return vistos


def evaluar_alerta_roja(
    *,
    condiciones_riesgo: Iterable[str] | None,
    temperatura_c=None,
    saturacion_o2: int | None = None,
    nivel_manual: str | None = None,
    mantener_alerta: bool = False,
) -> ResultadoTriaje:
    """
    Evaluación determinista y síncrona.

    ROJO si: condición crítica marcada, T >= 38.5 °C, SpO2 < 92 %, criterio manual ROJO
    del clínico, o `mantener_alerta` (alerta previa que el rol actual no puede desactivar).
    AMARILLO: T >= 37.5, SpO2 < 95, cualquier otra condición marcada o criterio manual AMARILLO.
    El nivel manual solo puede ELEVAR la clasificación, nunca reducir un ROJO calculado.
    """
    condiciones = normalizar_condiciones(condiciones_riesgo)
    criticas = tuple(c for c in condiciones if c in C.CONDICIONES_CRITICAS)
    motivos: list[str] = [f"condicion:{c}" for c in criticas]

    temp = Decimal(str(temperatura_c)) if temperatura_c not in (None, "") else None
    if temp is not None and temp >= C.UMBRAL_TEMP_CRITICA:
        motivos.append("temperatura_critica")
    if saturacion_o2 is not None and saturacion_o2 < C.UMBRAL_SAT_O2_CRITICA:
        motivos.append("saturacion_critica")
    if nivel_manual == C.CLAS_ROJO:
        motivos.append("criterio_clinico_manual")
    if mantener_alerta:
        motivos.append("alerta_previa_vigente")

    if motivos:
        return ResultadoTriaje(True, C.CLAS_ROJO, criticas, tuple(motivos))

    moderada = (
        (temp is not None and temp >= C.UMBRAL_TEMP_MODERADA)
        or (saturacion_o2 is not None and saturacion_o2 < C.UMBRAL_SAT_O2_MODERADA)
        or bool(condiciones)
        or nivel_manual == C.CLAS_AMARILLO
    )
    return ResultadoTriaje(
        False, C.CLAS_AMARILLO if moderada else C.CLAS_VERDE, criticas, ()
    )
