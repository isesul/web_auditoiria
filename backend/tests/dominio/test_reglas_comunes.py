"""Reglas comunes de los eventos: fechas, actor y empresa atribuida (spec historial-eventos)."""

from datetime import date, timedelta

import pytest

from apps.dominio import operaciones as op
from apps.dominio.actores import Actor
from apps.dominio.errores import ReglaDeDominio
from apps.historial.models import Evento

pytestmark = pytest.mark.django_db


def test_fecha_futura(equipo, actor):
    with pytest.raises(ReglaDeDominio, match="posterior a hoy"):
        op.registrar_comentario(
            equipo, texto="x", fecha_efectiva=op.hoy() + timedelta(days=1), actor=actor
        )


def test_hecho_pasado_guarda_ambas_fechas(equipo, actor):
    evento = op.registrar_comentario(
        equipo, texto="x", fecha_efectiva=date(2026, 3, 2), actor=actor
    )
    evento.refresh_from_db()
    assert evento.fecha_efectiva == date(2026, 3, 2)
    assert evento.fecha_registro.date() >= op.hoy() - timedelta(days=1)


def test_evento_anterior_al_alta(equipo, actor):
    with pytest.raises(ReglaDeDominio, match="anterior al alta"):
        op.registrar_intervencion(
            equipo, subtipo="reparacion", fecha_efectiva=date(2025, 12, 15), actor=actor
        )


def test_evento_de_usuario_sin_usuario(equipo):
    with pytest.raises(ReglaDeDominio, match="usuario"):
        op.registrar_comentario(
            equipo, texto="x", fecha_efectiva=date(2026, 2, 1), actor=Actor("usuario")
        )


def test_evento_de_agente_sin_origen(equipo):
    with pytest.raises(ReglaDeDominio, match="origen"):
        op.registrar_comentario(
            equipo, texto="x", fecha_efectiva=date(2026, 2, 1), actor=Actor.agente("  ")
        )


def test_evento_de_importacion():
    importacion = Actor.sistema("inventario-2026.xlsx fila 42")
    equipo = op.dar_de_alta(
        tipo="notebook", marca="HP", modelo="x", fecha_efectiva=date(2026, 1, 1), actor=importacion
    )
    alta = Evento._todos.get(equipo=equipo, tipo="alta")
    assert alta.actor_tipo == "sistema"
    assert alta.actor_detalle == "inventario-2026.xlsx fila 42"
    assert alta.actor_usuario is None


def test_intervencion_de_equipo_en_stock_sin_propietaria(equipo, actor):
    evento = op.registrar_intervencion(
        equipo, subtipo="formateo", fecha_efectiva=date(2026, 2, 1), actor=actor
    )
    assert evento.empresa is None


def test_intervencion_de_equipo_con_propietaria(actor, empresa_a):
    equipo = op.dar_de_alta(
        tipo="notebook",
        marca="HP",
        modelo="x",
        fecha_efectiva=date(2026, 1, 1),
        actor=actor,
        empresa_propietaria=empresa_a,
    )
    evento = op.registrar_intervencion(
        equipo, subtipo="formateo", fecha_efectiva=date(2026, 2, 1), actor=actor
    )
    assert evento.empresa == empresa_a
