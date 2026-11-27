"""Restricciones de la tabla de asignaciones (spec asignaciones, design D2 y D7)."""

from datetime import date

import pytest
from django.db import IntegrityError, transaction

from apps.inventario.models import Asignacion

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("escritura")]


@pytest.fixture
def persona(actor):
    from apps.dominio import operaciones as op

    return op.crear_persona(nombre_completo="Ana", actor=actor)


@pytest.fixture
def nueva(equipo, persona, empresa_a):
    def crear(inicio, termino=None, tipo_cierre=None, anulada=False):
        if termino is not None and tipo_cierre is None:
            tipo_cierre = "devolucion"
        return Asignacion._todos.create(
            equipo=equipo,
            persona=persona,
            empresa_uso=empresa_a,
            inicio=inicio,
            termino=termino,
            tipo_cierre=tipo_cierre,
            anulada=anulada,
        )

    return crear


def _rechazada(crear, *args, **kwargs):
    with pytest.raises(IntegrityError), transaction.atomic():
        crear(*args, **kwargs)


def test_superposicion_rechazada_por_la_base(nueva):
    nueva(date(2026, 3, 1), date(2026, 3, 31))
    _rechazada(nueva, date(2026, 3, 15))


def test_dos_asignaciones_abiertas(nueva):
    nueva(date(2026, 3, 1))
    _rechazada(nueva, date(2026, 6, 1))


def test_asignaciones_contiguas(nueva):
    nueva(date(2026, 3, 1), date(2026, 3, 31))
    assert nueva(date(2026, 3, 31)).pk


def test_anulada_no_cuenta_para_la_superposicion(nueva):
    nueva(date(2026, 3, 1), anulada=True)
    assert nueva(date(2026, 3, 1)).pk


def test_termino_anterior_al_inicio(nueva):
    _rechazada(nueva, date(2026, 3, 10), date(2026, 3, 1))


def test_cerrada_sin_tipo_de_cierre(nueva):
    with pytest.raises(IntegrityError), transaction.atomic():
        Asignacion._todos.filter(pk=nueva(date(2026, 3, 1)).pk).update(termino=date(2026, 4, 1))


def test_abierta_con_tipo_de_cierre(nueva):
    _rechazada(nueva, date(2026, 3, 1), tipo_cierre="baja")
