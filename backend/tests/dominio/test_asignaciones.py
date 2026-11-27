"""Escenarios de asignaciones, devoluciones y cierres (specs asignaciones, equipos e
historial-eventos)."""

from datetime import date

import pytest

from apps.dominio import operaciones as op
from apps.dominio.errores import ReglaDeDominio
from apps.dominio.escritura import EscrituraFueraDeOperacion
from apps.dominio.vigencia import valores_vigentes
from apps.historial.models import Evento
from apps.inventario.models import Asignacion

pytestmark = pytest.mark.django_db


@pytest.fixture
def ana(actor, empresa_a):
    persona = op.crear_persona(nombre_completo="Ana", actor=actor)
    op.vincular(persona, empresa_a, actor=actor)
    return persona


@pytest.fixture
def bruno(actor, empresa_a, empresa_b):
    persona = op.crear_persona(nombre_completo="Bruno", actor=actor)
    op.vincular(persona, empresa_a, actor=actor)
    op.vincular(persona, empresa_b, actor=actor)
    return persona


def _estado(equipo):
    equipo.refresh_from_db()
    return equipo.estado_ciclo


def _evento(equipo, tipo):
    return Evento._todos.filter(equipo=equipo, tipo=tipo).last()


def _anular(evento, actor):
    return op.corregir(evento, forma="anulacion", motivo="error de carga", actor=actor)


# --- asignación ---


def test_entrega_de_equipo(equipo, ana, empresa_a, actor):
    asignacion = op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 2, 10), actor=actor)
    assert (asignacion.inicio, asignacion.termino) == (date(2026, 2, 10), None)
    assert _estado(equipo) == "asignado"
    evento = _evento(equipo, "asignacion")
    assert (evento.asignacion, evento.persona, evento.empresa) == (asignacion, ana, empresa_a)
    assert evento.datos == {"estado_previo": "en_stock", "asignacion_cerrada": None}


def test_empresa_no_vinculada(equipo, ana, empresa_b, actor):
    with pytest.raises(ReglaDeDominio, match="no está vinculada"):
        op.asignar(equipo, ana, empresa_b, fecha_efectiva=date(2026, 2, 10), actor=actor)


def test_vinculo_eliminado_despues(equipo, ana, empresa_a, actor):
    asignacion = op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 2, 10), actor=actor)
    op.desvincular(ana, empresa_a, actor=actor)
    asignacion.refresh_from_db()
    assert asignacion.empresa_uso == empresa_a


def test_asignacion_a_persona_de_otra_empresa(actor, bruno, empresa_a, empresa_b):
    equipo = op.dar_de_alta(
        tipo="notebook",
        marca="HP",
        modelo="x",
        fecha_efectiva=date(2026, 1, 1),
        actor=actor,
        empresa_propietaria=empresa_a,
    )
    op.asignar(equipo, bruno, empresa_b, fecha_efectiva=date(2026, 2, 1), actor=actor)
    assert _estado(equipo) == "asignado"


def test_intervencion_de_equipo_asignado_atribuida_a_la_empresa_de_uso(
    actor, bruno, empresa_a, empresa_b
):
    equipo = op.dar_de_alta(
        tipo="notebook",
        marca="HP",
        modelo="x",
        fecha_efectiva=date(2026, 1, 1),
        actor=actor,
        empresa_propietaria=empresa_a,
    )
    op.asignar(equipo, bruno, empresa_b, fecha_efectiva=date(2026, 2, 1), actor=actor)
    evento = op.registrar_intervencion(
        equipo, subtipo="reparacion", fecha_efectiva=date(2026, 3, 1), actor=actor
    )
    assert evento.empresa == empresa_b
    assert _estado(equipo) == "asignado"


def test_equipo_de_reemplazo(actor, ana, empresa_a):
    x = op.dar_de_alta(
        tipo="notebook", marca="HP", modelo="X", fecha_efectiva=date(2026, 1, 1), actor=actor
    )
    y = op.dar_de_alta(
        tipo="notebook", marca="HP", modelo="Y", fecha_efectiva=date(2026, 1, 1), actor=actor
    )
    op.asignar(x, ana, empresa_a, fecha_efectiva=date(2026, 2, 1), actor=actor)
    reemplazo = op.asignar(
        y, ana, empresa_a, fecha_efectiva=date(2026, 5, 1), actor=actor, ticket="SOP-456"
    )
    assert reemplazo.ticket == "SOP-456"
    assert _estado(x) == "asignado"  # X sigue asignado hasta su devolución


def test_asignar_un_equipo_devuelto(equipo, ana, bruno, empresa_a, actor):
    op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 2, 1), actor=actor)
    op.registrar_devolucion(equipo, fecha_efectiva=date(2026, 3, 1), actor=actor)
    op.asignar(equipo, bruno, empresa_a, fecha_efectiva=date(2026, 4, 1), actor=actor)
    assert _evento(equipo, "asignacion").datos["estado_previo"] == "devuelto"


def test_devolucion_nunca_avisada(equipo, ana, bruno, empresa_a, actor):
    de_ana = op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 1, 10), actor=actor)
    de_bruno = op.asignar(equipo, bruno, empresa_a, fecha_efectiva=date(2026, 8, 15), actor=actor)
    de_ana.refresh_from_db()
    assert (de_ana.termino, de_ana.tipo_cierre) == (date(2026, 8, 15), "inferido")
    assert de_bruno.termino is None
    evento = _evento(equipo, "asignacion")
    assert (evento.asignacion, evento.datos["asignacion_cerrada"]) == (de_bruno, de_ana.pk)
    assert Evento._todos.filter(equipo=equipo, tipo="devolucion").count() == 0


def test_nueva_asignacion_anterior_a_la_abierta(equipo, ana, bruno, empresa_a, actor):
    op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 1, 10), actor=actor)
    with pytest.raises(ReglaDeDominio):
        op.asignar(equipo, bruno, empresa_a, fecha_efectiva=date(2026, 1, 5), actor=actor)


def test_recuperacion_por_asignacion(equipo, ana, empresa_a, actor):
    op.dar_de_baja(equipo, ticket="STE-1", fecha_efectiva=date(2026, 2, 1), actor=actor)
    op.asignar(
        equipo, ana, empresa_a, fecha_efectiva=date(2026, 3, 1), actor=actor, ticket="STE-404"
    )
    assert _estado(equipo) == "asignado"
    assert _evento(equipo, "asignacion").datos["estado_previo"] == "de_baja"


def test_recuperacion_sin_ticket(equipo, ana, empresa_a, actor):
    op.dar_de_baja(equipo, ticket="STE-1", fecha_efectiva=date(2026, 2, 1), actor=actor)
    with pytest.raises(ReglaDeDominio, match="ticket"):
        op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 3, 1), actor=actor)


def test_intento_de_borrado(equipo, ana, empresa_a, actor):
    asignacion = op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 2, 1), actor=actor)
    with pytest.raises(EscrituraFueraDeOperacion):
        asignacion.delete()
    assert Asignacion._todos.filter(pk=asignacion.pk).exists()


# --- devolución y baja ---


def test_devolucion_registrada_tarde(equipo, ana, empresa_a, actor):
    asignacion = op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 1, 10), actor=actor)
    op.registrar_devolucion(equipo, fecha_efectiva=date(2026, 3, 2), actor=actor)
    asignacion.refresh_from_db()
    assert (asignacion.termino, asignacion.tipo_cierre) == (date(2026, 3, 2), "devolucion")
    assert _estado(equipo) == "devuelto"
    evento = _evento(equipo, "devolucion")
    assert evento.fecha_efectiva == date(2026, 3, 2)
    assert evento.fecha_registro.date() > date(2026, 3, 2)
    assert (evento.persona, evento.empresa) == (ana, empresa_a)


def test_devolucion_anterior_al_inicio(equipo, ana, empresa_a, actor):
    op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 1, 10), actor=actor)
    with pytest.raises(ReglaDeDominio):
        op.registrar_devolucion(equipo, fecha_efectiva=date(2026, 1, 5), actor=actor)


def test_devolver_un_equipo_en_stock(equipo, actor):
    with pytest.raises(ReglaDeDominio, match="asignado"):
        op.registrar_devolucion(equipo, fecha_efectiva=date(2026, 2, 1), actor=actor)


def test_devolucion_despues_de_una_intervencion(equipo, ana, empresa_a, actor):
    op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 1, 10), actor=actor)
    op.registrar_intervencion(
        equipo, subtipo="reparacion", fecha_efectiva=date(2026, 2, 1), actor=actor
    )
    op.registrar_devolucion(equipo, fecha_efectiva=date(2026, 2, 1), actor=actor)
    assert _estado(equipo) == "devuelto"


def test_preparacion_terminada(equipo, ana, empresa_a, actor):
    op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 1, 10), actor=actor)
    op.registrar_devolucion(equipo, fecha_efectiva=date(2026, 3, 2), actor=actor)
    op.registrar_intervencion(
        equipo, subtipo="formateo", fecha_efectiva=date(2026, 6, 1), actor=actor
    )
    assert _estado(equipo) == "devuelto"  # la intervención no cambia el ciclo
    op.marcar_preparado(equipo, fecha_efectiva=date(2026, 6, 10), actor=actor)
    assert _estado(equipo) == "en_stock"


def test_asignacion_anterior_a_la_ultima_preparacion(equipo, ana, bruno, empresa_a, actor):
    op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 1, 10), actor=actor)
    op.registrar_devolucion(equipo, fecha_efectiva=date(2026, 3, 2), actor=actor)
    op.marcar_preparado(equipo, fecha_efectiva=date(2026, 6, 10), actor=actor)
    with pytest.raises(ReglaDeDominio, match="último cambio de ciclo"):
        op.asignar(equipo, bruno, empresa_a, fecha_efectiva=date(2026, 6, 1), actor=actor)


def test_robo_de_equipo_asignado(equipo, ana, empresa_a, actor):
    asignacion = op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 1, 10), actor=actor)
    op.dar_de_baja(equipo, ticket="STE-202", fecha_efectiva=date(2026, 5, 3), actor=actor)
    asignacion.refresh_from_db()
    assert (asignacion.termino, asignacion.tipo_cierre) == (date(2026, 5, 3), "baja")
    assert _estado(equipo) == "de_baja"
    baja = Evento._todos.get(equipo=equipo, subtipo="baja")
    assert baja.datos == {"estado_previo": "asignado", "asignacion_cerrada": asignacion.pk}
    assert baja.empresa == empresa_a


# --- correcciones ---


def test_anular_asignacion_abierta(equipo, ana, empresa_a, actor):
    asignacion = op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 2, 1), actor=actor)
    _anular(_evento(equipo, "asignacion"), actor)
    asignacion.refresh_from_db()
    assert asignacion.anulada
    assert _estado(equipo) == "en_stock"
    # deja de contar para la superposición
    op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 2, 1), actor=actor)


def test_anular_asignacion_con_cierre_inferido(equipo, ana, bruno, empresa_a, actor):
    de_ana = op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 1, 10), actor=actor)
    op.asignar(equipo, bruno, empresa_a, fecha_efectiva=date(2026, 8, 15), actor=actor)
    _anular(_evento(equipo, "asignacion"), actor)
    de_ana.refresh_from_db()
    assert (de_ana.termino, de_ana.tipo_cierre) == (None, None)
    assert _estado(equipo) == "asignado"


def test_anular_asignacion_cerrada(equipo, ana, empresa_a, actor):
    op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 2, 1), actor=actor)
    asignacion_evento = _evento(equipo, "asignacion")
    op.registrar_devolucion(equipo, fecha_efectiva=date(2026, 3, 1), actor=actor)
    with pytest.raises(ReglaDeDominio, match="anula primero"):
        _anular(asignacion_evento, actor)


def test_anular_devolucion(equipo, ana, empresa_a, actor):
    asignacion = op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 2, 1), actor=actor)
    op.registrar_devolucion(equipo, fecha_efectiva=date(2026, 3, 1), actor=actor)
    _anular(_evento(equipo, "devolucion"), actor)
    asignacion.refresh_from_db()
    assert asignacion.termino is None
    assert _estado(equipo) == "asignado"


def test_anular_devolucion_ya_superada(equipo, ana, bruno, empresa_a, actor):
    op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 2, 1), actor=actor)
    op.registrar_devolucion(equipo, fecha_efectiva=date(2026, 3, 1), actor=actor)
    devolucion = _evento(equipo, "devolucion")
    op.asignar(equipo, bruno, empresa_a, fecha_efectiva=date(2026, 4, 1), actor=actor)
    with pytest.raises(ReglaDeDominio, match="último cambio de ciclo"):
        _anular(devolucion, actor)


def test_rectificar_fecha_de_devolucion(equipo, ana, empresa_a, actor):
    asignacion = op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 1, 10), actor=actor)
    op.registrar_devolucion(equipo, fecha_efectiva=date(2026, 3, 2), actor=actor)
    op.corregir(
        _evento(equipo, "devolucion"),
        forma="rectificacion",
        motivo="fecha real",
        actor=actor,
        valores={"fecha_efectiva": date(2026, 2, 20)},
    )
    asignacion.refresh_from_db()
    assert asignacion.termino == date(2026, 2, 20)


def test_anular_la_baja_de_un_equipo_asignado(equipo, ana, empresa_a, actor):
    asignacion = op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 1, 10), actor=actor)
    op.dar_de_baja(equipo, ticket="STE-202", fecha_efectiva=date(2026, 5, 3), actor=actor)
    _anular(Evento._todos.get(equipo=equipo, subtipo="baja"), actor)
    asignacion.refresh_from_db()
    assert (asignacion.termino, asignacion.tipo_cierre) == (None, None)
    assert _estado(equipo) == "asignado"


def test_rectificar_fecha_de_baja_ajusta_la_asignacion(equipo, ana, empresa_a, actor):
    asignacion = op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 1, 10), actor=actor)
    op.dar_de_baja(equipo, ticket="STE-202", fecha_efectiva=date(2026, 5, 3), actor=actor)
    op.corregir(
        Evento._todos.get(equipo=equipo, subtipo="baja"),
        forma="rectificacion",
        motivo="se robó antes",
        actor=actor,
        valores={"fecha_efectiva": date(2026, 4, 28)},
    )
    asignacion.refresh_from_db()
    assert asignacion.termino == date(2026, 4, 28)


def test_rectificar_inicio_con_superposicion(equipo, ana, bruno, empresa_a, actor):
    op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 1, 10), actor=actor)
    op.registrar_devolucion(equipo, fecha_efectiva=date(2026, 3, 1), actor=actor)
    op.asignar(equipo, bruno, empresa_a, fecha_efectiva=date(2026, 4, 1), actor=actor)
    with pytest.raises(ReglaDeDominio):
        op.corregir(
            _evento(equipo, "asignacion"),
            forma="rectificacion",
            motivo="m",
            actor=actor,
            valores={"fecha_efectiva": date(2026, 2, 15)},
        )


def test_rectificar_inicio_ajusta_el_cierre_inferido(equipo, ana, bruno, empresa_a, actor):
    de_ana = op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 1, 10), actor=actor)
    de_bruno = op.asignar(equipo, bruno, empresa_a, fecha_efectiva=date(2026, 8, 15), actor=actor)
    op.corregir(
        _evento(equipo, "asignacion"),
        forma="rectificacion",
        motivo="se entregó antes",
        actor=actor,
        valores={"fecha_efectiva": date(2026, 8, 1)},
    )
    de_ana.refresh_from_db()
    de_bruno.refresh_from_db()
    assert (de_ana.termino, de_bruno.inicio) == (date(2026, 8, 1), date(2026, 8, 1))


def test_rectificar_persona_y_empresa(equipo, ana, bruno, empresa_a, empresa_b, actor):
    asignacion = op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 2, 1), actor=actor)
    evento = _evento(equipo, "asignacion")
    op.corregir(
        evento,
        forma="rectificacion",
        motivo="era para Bruno",
        actor=actor,
        valores={"persona": bruno, "empresa_uso": empresa_b},
    )
    asignacion.refresh_from_db()
    assert (asignacion.persona, asignacion.empresa_uso) == (bruno, empresa_b)
    vigentes = valores_vigentes(evento)
    assert (vigentes["persona"], vigentes["empresa_uso"]) == (bruno.pk, empresa_b.pk)


def test_rectificar_empresa_no_vinculada(equipo, ana, empresa_a, empresa_b, actor):
    op.asignar(equipo, ana, empresa_a, fecha_efectiva=date(2026, 2, 1), actor=actor)
    with pytest.raises(ReglaDeDominio, match="no está vinculada"):
        op.corregir(
            _evento(equipo, "asignacion"),
            forma="rectificacion",
            motivo="m",
            actor=actor,
            valores={"empresa_uso": empresa_b},
        )
