"""Vía única de escritura (design D4; spec historial-eventos, "Única vía de cambio")."""

from datetime import date

import pytest

from apps.dominio.errores import OperacionSinEvento
from apps.dominio.escritura import EscrituraFueraDeOperacion
from apps.dominio.operaciones import operacion, registrar_evento
from apps.historial.models import Evento
from apps.inventario.models import Equipo
from apps.organizacion.models import Empresa

pytestmark = pytest.mark.django_db


def test_save_fuera_de_operacion():
    with pytest.raises(EscrituraFueraDeOperacion):
        Empresa(nombre="X", codigo="X").save()


def test_escritura_masiva_fuera_de_operacion(empresa_a):
    with pytest.raises(EscrituraFueraDeOperacion):
        Empresa._todos.filter(pk=empresa_a.pk).update(nombre="Otro")
    with pytest.raises(EscrituraFueraDeOperacion):
        Empresa._todos.filter(pk=empresa_a.pk).delete()
    with pytest.raises(EscrituraFueraDeOperacion):
        Empresa._todos.bulk_create([Empresa(nombre="Y", codigo="Y")])


def test_evento_fuera_de_operacion(usuario):
    evento = Evento(
        tipo="comentario",
        fecha_efectiva=date(2026, 1, 1),
        actor_tipo="usuario",
        actor_usuario=usuario,
    )
    with pytest.raises(EscrituraFueraDeOperacion):
        evento.save()


def test_guardado_directo_del_estado(equipo):
    equipo.estado_ciclo = "asignado"
    with pytest.raises(EscrituraFueraDeOperacion):
        equipo.save()
    equipo.refresh_from_db()
    assert equipo.estado_ciclo == "en_stock"


def test_operacion_sin_evento_se_revierte():
    @operacion
    def sin_evento():
        Empresa(nombre="Fantasma", codigo="F").save()

    with pytest.raises(OperacionSinEvento):
        sin_evento()
    assert not Empresa._todos.filter(codigo="F").exists()


def test_operacion_con_dos_eventos_se_revierte(actor):
    @operacion
    def dos_eventos():
        for _ in range(2):
            registrar_evento("comentario", actor=actor, fecha_efectiva=date(2026, 1, 1))

    antes = Evento._todos.count()
    with pytest.raises(OperacionSinEvento):
        dos_eventos()
    assert Evento._todos.count() == antes


def test_sin_manager_objects():
    assert not hasattr(Equipo, "objects")
    assert not hasattr(Evento, "objects")
