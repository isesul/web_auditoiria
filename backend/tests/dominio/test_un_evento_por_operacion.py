"""Cada operación pública deja exactamente un evento, en la misma transacción.

Spec historial-eventos, "Única vía de cambio, en la misma transacción". Al agregar una
operación a `operaciones.__all__` hay que agregar aquí su caso; la primera prueba lo exige.
"""

from datetime import date

import pytest

from apps.dominio import operaciones as op
from apps.historial.models import Evento
from apps.inventario.models import Asignacion

pytestmark = pytest.mark.django_db
D = date(2026, 2, 1)


def _asignado(c):
    op.asignar(
        c.equipo, _persona_vinculada(c.actor, c.empresa), c.empresa, fecha_efectiva=D, actor=c.actor
    )
    return c.equipo


def _devuelto(c):
    op.registrar_devolucion(_asignado(c), fecha_efectiva=D, actor=c.actor)
    return c.equipo


def _de_baja(equipo, actor):
    op.dar_de_baja(equipo, ticket="STE-1", fecha_efectiva=D, actor=actor)
    return equipo


def _persona_vinculada(actor, empresa):
    persona = op.crear_persona(nombre_completo="Ana", actor=actor)
    op.vincular(persona, empresa, actor=actor)
    return persona


# nombre -> (preparación(ctx) -> llamada sin argumentos, tipo de evento esperado)
CASOS = {
    "crear_empresa": (
        lambda c: lambda: op.crear_empresa(nombre="Z", codigo="Z", actor=c.actor),
        "actualizacion_datos",
    ),
    "actualizar_empresa": (
        lambda c: (
            lambda: op.actualizar_empresa(c.empresa, cambios={"nombre": "Nueva"}, actor=c.actor)
        ),
        "actualizacion_datos",
    ),
    "crear_persona": (
        lambda c: lambda: op.crear_persona(nombre_completo="Bruno", actor=c.actor),
        "actualizacion_datos",
    ),
    "actualizar_persona": (
        lambda c: (
            lambda p: (
                lambda: op.actualizar_persona(
                    p, cambios={"nombre_completo": "Bruno"}, actor=c.actor
                )
            )
        )(op.crear_persona(nombre_completo="Ana", actor=c.actor)),
        "actualizacion_datos",
    ),
    "vincular": (
        lambda c: (lambda p: lambda: op.vincular(p, c.empresa, actor=c.actor))(
            op.crear_persona(nombre_completo="Ana", actor=c.actor)
        ),
        "cambio_vinculo",
    ),
    "desvincular": (
        lambda c: (lambda p: lambda: op.desvincular(p, c.empresa, actor=c.actor))(
            _persona_vinculada(c.actor, c.empresa)
        ),
        "cambio_vinculo",
    ),
    "dar_de_alta": (
        lambda c: (
            lambda: op.dar_de_alta(
                tipo="monitor", marca="LG", modelo="24", fecha_efectiva=D, actor=c.actor
            )
        ),
        "alta",
    ),
    "actualizar_equipo": (
        lambda c: (
            lambda: op.actualizar_equipo(
                c.equipo, cambios={"marca": "Dell"}, fecha_efectiva=D, actor=c.actor
            )
        ),
        "actualizacion_datos",
    ),
    "cambiar_identificadores": (
        lambda c: (
            lambda: op.cambiar_identificadores(
                c.equipo, fecha_efectiva=D, actor=c.actor, abrir=[("hostname", "pc-1")]
            )
        ),
        "cambio_identificador",
    ),
    "registrar_cambio_placa": (
        lambda c: (
            lambda: op.registrar_cambio_placa(
                c.equipo, fecha_efectiva=D, actor=c.actor, serial="S2"
            )
        ),
        "cambio_placa",
    ),
    "cambiar_estado_identidad": (
        lambda c: (
            lambda: op.cambiar_estado_identidad(
                c.equipo, estado="pendiente", motivo="m", fecha_efectiva=D, actor=c.actor
            )
        ),
        "cambio_estado_identidad",
    ),
    "marcar_preparado": (
        lambda c: (lambda e: lambda: op.marcar_preparado(e, fecha_efectiva=D, actor=c.actor))(
            _devuelto(c)
        ),
        "cambio_ciclo",
    ),
    "dar_de_baja": (
        lambda c: lambda: op.dar_de_baja(c.equipo, ticket="STE-1", fecha_efectiva=D, actor=c.actor),
        "cambio_ciclo",
    ),
    "reingresar": (
        lambda c: (
            lambda e: lambda: op.reingresar(e, ticket="STE-2", fecha_efectiva=D, actor=c.actor)
        )(_de_baja(c.equipo, c.actor)),
        "cambio_ciclo",
    ),
    "registrar_intervencion": (
        lambda c: (
            lambda: op.registrar_intervencion(
                c.equipo, subtipo="formateo", fecha_efectiva=D, actor=c.actor
            )
        ),
        "intervencion",
    ),
    "registrar_comentario": (
        lambda c: (
            lambda: op.registrar_comentario(c.equipo, texto="x", fecha_efectiva=D, actor=c.actor)
        ),
        "comentario",
    ),
    "asignar": (
        lambda c: (
            lambda p: lambda: op.asignar(c.equipo, p, c.empresa, fecha_efectiva=D, actor=c.actor)
        )(_persona_vinculada(c.actor, c.empresa)),
        "asignacion",
    ),
    "registrar_devolucion": (
        lambda c: (lambda e: lambda: op.registrar_devolucion(e, fecha_efectiva=D, actor=c.actor))(
            _asignado(c)
        ),
        "devolucion",
    ),
    "corregir": (
        lambda c: (
            lambda ev: lambda: op.corregir(ev, forma="anulacion", motivo="m", actor=c.actor)
        )(op.registrar_comentario(c.equipo, texto="x", fecha_efectiva=D, actor=c.actor)),
        "correccion",
    ),
}


class Contexto:
    def __init__(self, actor, empresa, equipo):
        self.actor, self.empresa, self.equipo = actor, empresa, equipo


def test_todas_las_operaciones_tienen_caso():
    assert set(CASOS) == set(op.OPERACIONES)
    for nombre in op.OPERACIONES:
        assert getattr(getattr(op, nombre), "es_operacion", False), nombre


@pytest.mark.parametrize("nombre", sorted(CASOS))
def test_cada_operacion_deja_un_evento(nombre, actor, empresa_a, equipo):
    preparar, tipo_esperado = CASOS[nombre]
    llamada = preparar(Contexto(actor, empresa_a, equipo))
    antes = set(Evento._todos.values_list("id", flat=True))
    llamada()
    nuevos = list(Evento._todos.exclude(id__in=antes))
    assert [e.tipo for e in nuevos] == [tipo_esperado]


def test_falla_al_guardar_el_evento(monkeypatch, equipo, actor, empresa_a):
    """Escenario de la spec: una asignación válida cuyo evento no se puede guardar."""
    persona = _persona_vinculada(actor, empresa_a)

    def fallar(self, *args, **kwargs):
        raise RuntimeError("falla simulada del guardado del evento")

    monkeypatch.setattr(Evento, "save", fallar)
    with pytest.raises(RuntimeError, match="falla simulada"):
        op.asignar(equipo, persona, empresa_a, fecha_efectiva=D, actor=actor)
    monkeypatch.undo()
    equipo.refresh_from_db()
    assert equipo.estado_ciclo == "en_stock"
    assert not Asignacion._todos.filter(equipo=equipo).exists()
