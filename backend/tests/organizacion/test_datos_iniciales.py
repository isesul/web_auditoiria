"""Requisito "Datos iniciales para lo desconocido" (spec empresas-personas, design D11)."""

import importlib
from datetime import date

import pytest
from django.db import connection
from django.db.migrations.loader import MigrationLoader

from apps.dominio import operaciones as op
from apps.dominio.consultas import SISTEMA, empresas, eventos, personas
from apps.organizacion.models import CODIGO_EMPRESA_DESCONOCIDA, NOMBRE_PERSONA_DESCONOCIDA

pytestmark = pytest.mark.django_db
migracion = importlib.import_module("apps.organizacion.migrations.0002_datos_iniciales")


def _desconocidas():
    empresa = empresas(SISTEMA).get(codigo=CODIGO_EMPRESA_DESCONOCIDA)
    persona = personas(SISTEMA).get(nombre_completo=NOMBRE_PERSONA_DESCONOCIDA)
    return empresa, persona


def test_constantes_coinciden_con_la_migracion():
    assert (CODIGO_EMPRESA_DESCONOCIDA, NOMBRE_PERSONA_DESCONOCIDA) == (
        migracion.CODIGO_EMPRESA,
        migracion.NOMBRE_PERSONA,
    )


def test_base_recien_migrada():
    empresa, persona = _desconocidas()
    assert empresa.nombre == "DESCONOCIDA"
    assert list(persona.empresas.all()) == [empresa]
    creados = eventos(SISTEMA).filter(actor_detalle=migracion.DETALLE)
    assert sorted((e.tipo, e.datos.get("entidad", "")) for e in creados) == [
        ("actualizacion_datos", "empresa"),
        ("actualizacion_datos", "persona"),
        ("cambio_vinculo", ""),
    ]
    assert {e.actor_tipo for e in creados} == {"sistema"}


def test_migracion_repetida():
    estado = MigrationLoader(connection).project_state(("organizacion", "0002_datos_iniciales"))
    migracion.crear_datos_iniciales(estado.apps, None)
    assert empresas(SISTEMA).filter(codigo=CODIGO_EMPRESA_DESCONOCIDA).count() == 1
    assert personas(SISTEMA).filter(nombre_completo=NOMBRE_PERSONA_DESCONOCIDA).count() == 1


def test_equipo_con_usuario_desconocido(equipo, actor):
    empresa, persona = _desconocidas()
    asignacion = op.asignar(equipo, persona, empresa, fecha_efectiva=date(2026, 2, 1), actor=actor)
    assert (asignacion.persona, asignacion.empresa_uso) == (persona, empresa)
