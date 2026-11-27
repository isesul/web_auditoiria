"""Escenarios de la spec intervenciones (intervenciones y comentarios)."""

from datetime import date

import pytest

from apps.dominio import operaciones as op
from apps.dominio.errores import ReglaDeDominio

pytestmark = pytest.mark.django_db
D = date(2026, 2, 1)


def test_intervencion_sin_estado_ni_efecto_en_ciclo(equipo, actor):
    evento = op.registrar_intervencion(
        equipo, subtipo="formateo", fecha_efectiva=D, actor=actor, descripcion="Windows 11"
    )
    equipo.refresh_from_db()
    assert (evento.tipo, evento.subtipo, evento.datos["descripcion"]) == (
        "intervencion",
        "formateo",
        "Windows 11",
    )
    assert equipo.estado_ciclo == "en_stock"


def test_subtipo_otro_sin_descripcion(equipo, actor):
    with pytest.raises(ReglaDeDominio, match="descripción"):
        op.registrar_intervencion(equipo, subtipo="otro", fecha_efectiva=D, actor=actor)


def test_subtipo_desconocido(equipo, actor):
    with pytest.raises(ReglaDeDominio, match="Subtipo"):
        op.registrar_intervencion(equipo, subtipo="pintura", fecha_efectiva=D, actor=actor)


def test_clave_valida(equipo, actor):
    evento = op.registrar_intervencion(
        equipo, subtipo="reparacion", fecha_efectiva=D, actor=actor, ticket="SOP-789"
    )
    assert evento.ticket == "SOP-789"


def test_clave_mal_formada(equipo, actor):
    with pytest.raises(ReglaDeDominio, match="PROYECTO-123"):
        op.registrar_intervencion(
            equipo, subtipo="reparacion", fecha_efectiva=D, actor=actor, ticket="ticket 789"
        )


def test_intervencion_sobre_equipo_de_baja(equipo, actor):
    op.dar_de_baja(equipo, ticket="STE-1", fecha_efectiva=D, actor=actor)
    with pytest.raises(ReglaDeDominio, match="baja"):
        op.registrar_intervencion(equipo, subtipo="reparacion", fecha_efectiva=D, actor=actor)


def test_baja_despues_de_una_intervencion(equipo, actor):
    op.registrar_intervencion(equipo, subtipo="reparacion", fecha_efectiva=D, actor=actor)
    op.dar_de_baja(equipo, ticket="STE-1", fecha_efectiva=D, actor=actor)
    equipo.refresh_from_db()
    assert equipo.estado_ciclo == "de_baja"


def test_retiro_de_pieza_de_un_equipo_de_baja(equipo, actor):
    op.dar_de_baja(equipo, ticket="STE-1", fecha_efectiva=D, actor=actor)
    evento = op.registrar_comentario(
        equipo,
        texto="Se quita memoria RAM para upgrade de INV-000210",
        fecha_efectiva=D,
        actor=actor,
        ticket="STE-123",
    )
    equipo.refresh_from_db()
    assert (evento.tipo, evento.ticket) == ("comentario", "STE-123")
    assert evento.datos["texto"] == "Se quita memoria RAM para upgrade de INV-000210"
    assert equipo.estado_ciclo == "de_baja"


def test_comentario_sin_texto(equipo, actor):
    with pytest.raises(ReglaDeDominio, match="vacío"):
        op.registrar_comentario(equipo, texto="  ", fecha_efectiva=D, actor=actor)
