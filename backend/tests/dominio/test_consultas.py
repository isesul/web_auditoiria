"""Escenarios de la spec acceso-por-empresa."""

from datetime import date

import pytest

from apps.dominio import consultas
from apps.dominio import operaciones as op
from apps.dominio.consultas import ContextoAcceso, ContextoFaltante

pytestmark = pytest.mark.django_db


@pytest.fixture
def compartido(actor, empresa_a, empresa_b):
    """Equipo de propietaria A, asignado con empresa de uso B."""
    persona = op.crear_persona(nombre_completo="Bruno", actor=actor)
    op.vincular(persona, empresa_b, actor=actor)
    equipo = op.dar_de_alta(
        tipo="notebook",
        marca="HP",
        modelo="x",
        fecha_efectiva=date(2026, 1, 1),
        actor=actor,
        empresa_propietaria=empresa_a,
    )
    op.asignar(equipo, persona, empresa_b, fecha_efectiva=date(2026, 2, 1), actor=actor)
    return equipo


def test_lectura_sin_contexto():
    for consulta in (
        consultas.equipos,
        consultas.personas,
        consultas.empresas,
        consultas.asignaciones,
        consultas.eventos,
        consultas.identificadores,
    ):
        with pytest.raises(ContextoFaltante, match="contexto"):
            consulta(None)


def test_contexto_global_de_soporte(usuario, equipo, compartido):
    contexto = consultas.contexto_para(usuario)
    assert contexto.es_global
    assert set(consultas.equipos(contexto)) == {equipo, compartido}  # incluye el sin empresa


def test_equipo_compartido(compartido, empresa_a, empresa_b):
    for empresa in (empresa_a, empresa_b):
        assert compartido in consultas.equipos(ContextoAcceso.de_empresas([empresa]))


def test_equipo_sin_empresa(equipo, empresa_a):
    assert equipo not in consultas.equipos(ContextoAcceso.de_empresas([empresa_a]))


def test_equipo_devuelto_deja_de_verse_en_la_empresa_de_uso(compartido, actor, empresa_b):
    op.registrar_devolucion(compartido, fecha_efectiva=date(2026, 3, 1), actor=actor)
    assert compartido not in consultas.equipos(ContextoAcceso.de_empresas([empresa_b]))


def test_persona_en_dos_empresas(actor, empresa_a, empresa_b):
    persona = op.crear_persona(nombre_completo="Ana", actor=actor)
    op.vincular(persona, empresa_a, actor=actor)
    op.vincular(persona, empresa_b, actor=actor)
    assert persona in consultas.personas(ContextoAcceso.de_empresas([empresa_a]))
    assert consultas.personas(ContextoAcceso.de_empresas([empresa_a])).count() == 1


def test_asignaciones_y_eventos_por_empresa(compartido, empresa_a, empresa_b):
    solo_a = ContextoAcceso.de_empresas([empresa_a])
    solo_b = ContextoAcceso.de_empresas([empresa_b])
    assert not consultas.asignaciones(solo_a).exists()
    assert consultas.asignaciones(solo_b).count() == 1
    assert consultas.eventos(solo_b).filter(tipo="asignacion").exists()


def test_identificadores_siguen_a_su_equipo(actor, empresa_a, empresa_b):
    equipo = op.dar_de_alta(
        tipo="notebook",
        marca="HP",
        modelo="x",
        fecha_efectiva=date(2026, 1, 1),
        actor=actor,
        empresa_propietaria=empresa_a,
        identificadores=[("serial", "S1")],
    )
    assert consultas.identificadores(ContextoAcceso.de_empresas([empresa_a])).count() == 1
    assert not consultas.identificadores(ContextoAcceso.de_empresas([empresa_b])).exists()
    assert equipo


def test_soporte_elige_filtrar(usuario, empresa_a):
    contexto = consultas.contexto_para(usuario, [empresa_a])
    assert contexto == ContextoAcceso.de_empresas([empresa_a])


def test_usuario_anonimo():
    from django.contrib.auth.models import AnonymousUser

    with pytest.raises(PermissionError):
        consultas.contexto_para(AnonymousUser())


def test_historial_con_valores_vigentes(equipo, actor):
    intervencion = op.registrar_intervencion(
        equipo, subtipo="formateo", fecha_efectiva=date(2026, 2, 1), actor=actor
    )
    op.corregir(
        intervencion,
        forma="rectificacion",
        motivo="era respaldo",
        actor=actor,
        valores={"subtipo": "respaldo"},
    )
    comentario = op.registrar_comentario(
        equipo, texto="x", fecha_efectiva=date(2026, 2, 2), actor=actor
    )
    op.corregir(comentario, forma="anulacion", motivo="duplicado", actor=actor)
    entradas = {e.evento.pk: e for e in consultas.historial(ContextoAcceso.global_(), equipo)}
    assert entradas[intervencion.pk].vigentes["subtipo"] == "respaldo"
    assert entradas[comentario.pk].anulado
    assert not entradas[intervencion.pk].anulado
