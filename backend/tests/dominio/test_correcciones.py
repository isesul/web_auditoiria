"""Correcciones de los tipos de evento sin asignaciones (spec historial-eventos)."""

from datetime import date

import pytest

from apps.dominio import operaciones as op
from apps.dominio.errores import ReglaDeDominio
from apps.dominio.vigencia import esta_anulado, valores_vigentes
from apps.historial.models import Evento
from apps.inventario.models import IdentificadorObservado

pytestmark = pytest.mark.django_db
D = date(2026, 2, 1)


def _ultimo(equipo, **filtro):
    return Evento._todos.filter(equipo=equipo, **filtro).last()


def _anular(evento, actor, motivo="error de carga"):
    return op.corregir(evento, forma="anulacion", motivo=motivo, actor=actor)


# --- reglas generales ---


def test_correccion_sin_motivo(equipo, actor):
    evento = op.registrar_comentario(equipo, texto="x", fecha_efectiva=D, actor=actor)
    with pytest.raises(ReglaDeDominio, match="motivo"):
        op.corregir(evento, forma="anulacion", motivo=" ", actor=actor)


def test_corregir_una_correccion(equipo, actor):
    evento = op.registrar_comentario(equipo, texto="x", fecha_efectiva=D, actor=actor)
    correccion = op.corregir(
        evento, forma="rectificacion", motivo="typo", actor=actor, valores={"texto": "y"}
    )
    with pytest.raises(ReglaDeDominio, match="no se corrige"):
        _anular(correccion, actor)


def test_evento_anulado_no_se_corrige_de_nuevo(equipo, actor):
    evento = op.registrar_comentario(equipo, texto="x", fecha_efectiva=D, actor=actor)
    _anular(evento, actor)
    with pytest.raises(ReglaDeDominio, match="anulado"):
        op.corregir(evento, forma="rectificacion", motivo="m", actor=actor, valores={"texto": "z"})


def test_historial_con_correccion(equipo, actor):
    intervencion = op.registrar_intervencion(
        equipo, subtipo="formateo", fecha_efectiva=D, actor=actor
    )
    op.corregir(
        intervencion,
        forma="rectificacion",
        motivo="era un respaldo",
        actor=actor,
        valores={"subtipo": "respaldo"},
    )
    intervencion.refresh_from_db()
    assert intervencion.subtipo == "formateo"  # el original queda intacto
    assert valores_vigentes(intervencion)["subtipo"] == "respaldo"
    assert Evento._todos.filter(corrige=intervencion).count() == 1


def test_rectificaciones_acumuladas(equipo, actor):
    intervencion = op.registrar_intervencion(
        equipo, subtipo="formateo", fecha_efectiva=D, actor=actor
    )
    op.corregir(
        intervencion, forma="rectificacion", motivo="m", actor=actor, valores={"ticket": "SOP-1"}
    )
    op.corregir(
        intervencion,
        forma="rectificacion",
        motivo="m",
        actor=actor,
        valores={"fecha_efectiva": date(2026, 2, 3)},
    )
    vigentes = valores_vigentes(intervencion)
    assert (vigentes["ticket"], vigentes["fecha_efectiva"]) == ("SOP-1", date(2026, 2, 3))


# --- alta y actualizaciones ---


def test_corregir_un_alta(equipo, actor):
    with pytest.raises(ReglaDeDominio, match="alta no se corrige"):
        _anular(_ultimo(equipo, tipo="alta"), actor)


def test_revertir_una_actualizacion(actor):
    equipo = op.dar_de_alta(tipo="notebook", marca="HP", modelo="X1", fecha_efectiva=D, actor=actor)
    op.actualizar_equipo(equipo, cambios={"modelo": "X2"}, fecha_efectiva=D, actor=actor)
    _anular(_ultimo(equipo, tipo="actualizacion_datos"), actor)
    equipo.refresh_from_db()
    assert equipo.modelo == "X1"


def test_revertir_una_actualizacion_superada(actor):
    equipo = op.dar_de_alta(tipo="notebook", marca="HP", modelo="X1", fecha_efectiva=D, actor=actor)
    op.actualizar_equipo(equipo, cambios={"modelo": "X2"}, fecha_efectiva=D, actor=actor)
    primera = _ultimo(equipo, tipo="actualizacion_datos")
    op.actualizar_equipo(equipo, cambios={"modelo": "X3"}, fecha_efectiva=D, actor=actor)
    with pytest.raises(ReglaDeDominio, match="cambiaron"):
        _anular(primera, actor)


def test_creacion_de_persona_no_se_anula(actor):
    persona = op.crear_persona(nombre_completo="Ana", actor=actor)
    creacion = Evento._todos.get(persona=persona, tipo="actualizacion_datos")
    with pytest.raises(ReglaDeDominio, match="registro inicial"):
        _anular(creacion, actor)


def test_anular_estado_de_identidad(equipo, actor):
    op.cambiar_estado_identidad(
        equipo, estado="pendiente", motivo="serial genérico", fecha_efectiva=D, actor=actor
    )
    _anular(_ultimo(equipo, tipo="cambio_estado_identidad"), actor)
    equipo.refresh_from_db()
    assert equipo.estado_identidad == "ok"


def test_rectificar_estado_de_identidad_no_se_admite(equipo, actor):
    op.cambiar_estado_identidad(
        equipo, estado="pendiente", motivo="m", fecha_efectiva=D, actor=actor
    )
    with pytest.raises(ReglaDeDominio, match="solo admite anulación"):
        op.corregir(
            _ultimo(equipo, tipo="cambio_estado_identidad"),
            forma="rectificacion",
            motivo="m",
            actor=actor,
            valores={"nuevo": "duplicado"},
        )


def test_anular_un_vinculo(actor, empresa_a):
    persona = op.crear_persona(nombre_completo="Ana", actor=actor)
    op.vincular(persona, empresa_a, actor=actor)
    _anular(Evento._todos.get(tipo="cambio_vinculo", persona=persona), actor)
    assert not persona.empresas.exists()


# --- identificadores y placa ---


def test_anular_un_cambio_de_placa(actor):
    equipo = op.dar_de_alta(
        tipo="notebook",
        marca="HP",
        modelo="x",
        fecha_efectiva=D,
        actor=actor,
        identificadores=[("bios_uuid", "U1")],
    )
    op.registrar_cambio_placa(equipo, fecha_efectiva=date(2026, 3, 1), actor=actor, bios_uuid="U2")
    _anular(_ultimo(equipo, tipo="cambio_placa"), actor)
    periodos = list(
        IdentificadorObservado._todos.filter(equipo=equipo, tipo="bios_uuid").order_by("id")
    )
    assert [(p.valor, p.desde, p.hasta) for p in periodos] == [
        ("u1", D, date(2026, 3, 1)),  # el período original sigue cerrado
        ("u2", date(2026, 3, 1), op.hoy()),
        ("u1", op.hoy(), None),  # U1 vuelve en un período nuevo
    ]


def test_anular_identificador_ya_cerrado(equipo, actor):
    op.cambiar_identificadores(equipo, fecha_efectiva=D, actor=actor, abrir=[("hostname", "a")])
    primero = _ultimo(equipo, tipo="cambio_identificador")
    op.cambiar_identificadores(
        equipo, fecha_efectiva=date(2026, 3, 1), actor=actor, abrir=[("hostname", "b")]
    )
    with pytest.raises(ReglaDeDominio, match="cerrado por un evento posterior"):
        _anular(primero, actor)


# --- ciclo de vida sin asignaciones ---


def test_anular_una_baja(equipo, actor):
    op.dar_de_baja(equipo, ticket="STE-1", fecha_efectiva=D, actor=actor)
    _anular(_ultimo(equipo, tipo="cambio_ciclo"), actor)
    equipo.refresh_from_db()
    assert equipo.estado_ciclo == "en_stock"


def test_anular_un_reingreso(equipo, actor):
    op.dar_de_baja(equipo, ticket="STE-1", fecha_efectiva=D, actor=actor)
    op.reingresar(equipo, ticket="STE-2", fecha_efectiva=D, actor=actor)
    _anular(_ultimo(equipo, subtipo="reingreso"), actor)
    equipo.refresh_from_db()
    assert equipo.estado_ciclo == "de_baja"


def test_anular_baja_que_no_es_la_ultima(equipo, actor):
    op.dar_de_baja(equipo, ticket="STE-1", fecha_efectiva=D, actor=actor)
    baja = _ultimo(equipo, subtipo="baja")
    op.reingresar(equipo, ticket="STE-2", fecha_efectiva=D, actor=actor)
    with pytest.raises(ReglaDeDominio, match="último cambio de ciclo"):
        _anular(baja, actor)


def test_rectificar_fecha_y_ticket_de_baja(equipo, actor):
    op.dar_de_baja(equipo, ticket="STE-1", fecha_efectiva=D, actor=actor)
    baja = _ultimo(equipo, subtipo="baja")
    op.corregir(
        baja,
        forma="rectificacion",
        motivo="fecha real",
        actor=actor,
        valores={"fecha_efectiva": date(2026, 1, 20), "ticket": "STE-9"},
    )
    vigentes = valores_vigentes(baja)
    assert (vigentes["fecha_efectiva"], vigentes["ticket"]) == (date(2026, 1, 20), "STE-9")


def test_rectificar_baja_sin_ticket(equipo, actor):
    op.dar_de_baja(equipo, ticket="STE-1", fecha_efectiva=D, actor=actor)
    with pytest.raises(ReglaDeDominio, match="ticket"):
        op.corregir(
            _ultimo(equipo, subtipo="baja"),
            forma="rectificacion",
            motivo="m",
            actor=actor,
            valores={"ticket": ""},
        )


def test_rectificar_fecha_de_ciclo_rompe_el_orden(equipo, actor):
    op.dar_de_baja(equipo, ticket="STE-1", fecha_efectiva=date(2026, 3, 1), actor=actor)
    baja = _ultimo(equipo, subtipo="baja")
    op.reingresar(equipo, ticket="STE-2", fecha_efectiva=date(2026, 4, 1), actor=actor)
    with pytest.raises(ReglaDeDominio, match="siguiente"):
        op.corregir(
            baja,
            forma="rectificacion",
            motivo="m",
            actor=actor,
            valores={"fecha_efectiva": date(2026, 5, 1)},
        )


# --- intervenciones y comentarios ---


def test_anular_intervencion(equipo, actor):
    intervencion = op.registrar_intervencion(
        equipo, subtipo="reparacion", fecha_efectiva=D, actor=actor
    )
    _anular(intervencion, actor, motivo="equipo equivocado")
    assert esta_anulado(intervencion)
    assert Evento._todos.filter(pk=intervencion.pk).exists()


def test_rectificar_un_comentario(equipo, actor):
    comentario = op.registrar_comentario(
        equipo, texto="Se quita RAM", fecha_efectiva=D, actor=actor
    )
    op.corregir(
        comentario,
        forma="rectificacion",
        motivo="faltaba detalle",
        actor=actor,
        valores={"texto": "Se quita RAM de 8 GB"},
    )
    assert valores_vigentes(comentario)["texto"] == "Se quita RAM de 8 GB"


def test_rectificacion_con_campo_no_permitido(equipo, actor):
    comentario = op.registrar_comentario(equipo, texto="x", fecha_efectiva=D, actor=actor)
    with pytest.raises(ReglaDeDominio, match="No se pueden rectificar"):
        op.corregir(
            comentario, forma="rectificacion", motivo="m", actor=actor, valores={"equipo": 1}
        )
