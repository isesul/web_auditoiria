"""Escenarios de las specs equipos y empresas-personas que no dependen de asignaciones."""

from datetime import date

import pytest

from apps.dominio import operaciones as op
from apps.dominio.actores import Actor
from apps.dominio.errores import ReglaDeDominio
from apps.dominio.escritura import EscrituraFueraDeOperacion
from apps.historial.models import Evento
from apps.inventario.models import Equipo, IdentificadorObservado

pytestmark = pytest.mark.django_db
D = date(2026, 2, 1)


def _eventos(equipo, tipo):
    return list(Evento._todos.filter(equipo=equipo, tipo=tipo))


# --- equipos: identidad y datos ---


def test_alta_de_equipo(equipo):
    assert equipo.id
    assert equipo.estado_ciclo == "en_stock" and equipo.estado_identidad == "ok"
    (alta,) = _eventos(equipo, "alta")
    assert alta.datos["etiqueta"] == equipo.etiqueta


def test_altas_consecutivas(actor):
    a = op.dar_de_alta(tipo="notebook", marca="HP", modelo="x", fecha_efectiva=D, actor=actor)
    b = op.dar_de_alta(tipo="notebook", marca="HP", modelo="x", fecha_efectiva=D, actor=actor)
    assert a.etiqueta != b.etiqueta and int(b.etiqueta[4:]) > int(a.etiqueta[4:])


def test_alta_con_identificadores(actor):
    equipo = op.dar_de_alta(
        tipo="notebook",
        marca="HP",
        modelo="x",
        fecha_efectiva=D,
        actor=actor,
        identificadores=[("serial", "5cg1"), ("mac", "aa-bb-cc-dd-ee-ff")],
    )
    assert set(equipo.identificadores.values_list("valor", flat=True)) == {
        "5CG1",
        "AA:BB:CC:DD:EE:FF",
    }


def test_garantia_anterior_a_la_compra(actor):
    with pytest.raises(ReglaDeDominio, match="garantía"):
        op.dar_de_alta(
            tipo="notebook",
            marca="HP",
            modelo="x",
            fecha_efectiva=D,
            actor=actor,
            fecha_compra=date(2025, 5, 1),
            fin_garantia=date(2025, 4, 1),
        )


def test_correccion_de_modelo(equipo, actor):
    op.actualizar_equipo(equipo, cambios={"modelo": "840 G9"}, fecha_efectiva=D, actor=actor)
    equipo.refresh_from_db()
    assert equipo.modelo == "840 G9"
    (evento,) = _eventos(equipo, "actualizacion_datos")
    assert evento.datos["antes"] == {"modelo": "840 G8"}
    assert evento.datos["despues"] == {"modelo": "840 G9"}


def test_cambio_de_empresa_propietaria(equipo, actor, empresa_a):
    op.actualizar_equipo(
        equipo, cambios={"empresa_propietaria": empresa_a}, fecha_efectiva=D, actor=actor
    )
    (evento,) = _eventos(equipo, "actualizacion_datos")
    assert evento.datos["antes"] == {"empresa_propietaria": None}
    assert evento.datos["despues"] == {"empresa_propietaria": empresa_a.pk}


def test_actualizacion_sin_cambios(equipo, actor):
    with pytest.raises(ReglaDeDominio, match="No hay cambios"):
        op.actualizar_equipo(equipo, cambios={"marca": "HP"}, fecha_efectiva=D, actor=actor)


def test_eliminar_un_equipo(equipo):
    with pytest.raises(EscrituraFueraDeOperacion):
        equipo.delete()
    assert Equipo._todos.filter(pk=equipo.pk).exists()


# --- identificadores y placa ---


def test_cambio_de_hostname(equipo, actor):
    op.cambiar_identificadores(
        equipo, fecha_efectiva=D, actor=actor, abrir=[("hostname", "PC-ANA")]
    )
    op.cambiar_identificadores(
        equipo, fecha_efectiva=date(2026, 3, 1), actor=actor, abrir=[("hostname", "PC-BRUNO")]
    )
    hostnames = IdentificadorObservado._todos.filter(equipo=equipo, tipo="hostname").order_by("id")
    assert [(h.valor, h.hasta) for h in hostnames] == [
        ("pc-ana", date(2026, 3, 1)),
        ("pc-bruno", None),
    ]


def test_placa_reemplazada(actor):
    equipo = op.dar_de_alta(
        tipo="notebook",
        marca="HP",
        modelo="x",
        fecha_efectiva=D,
        actor=actor,
        identificadores=[("bios_uuid", "U1")],
    )
    etiqueta, uuid_interno = equipo.etiqueta, equipo.id
    op.registrar_cambio_placa(
        equipo, fecha_efectiva=date(2026, 4, 1), actor=actor, bios_uuid="U2", ticket="SOP-123"
    )
    equipo.refresh_from_db()
    assert (equipo.etiqueta, equipo.id) == (etiqueta, uuid_interno)
    uuids = {i.valor: i.hasta for i in equipo.identificadores.filter(tipo="bios_uuid")}
    assert uuids == {"u1": date(2026, 4, 1), "u2": None}
    (evento,) = _eventos(equipo, "cambio_placa")
    assert evento.ticket == "SOP-123"


def test_agente_intenta_cambio_de_placa(equipo):
    with pytest.raises(ReglaDeDominio, match="usuario"):
        op.registrar_cambio_placa(
            equipo, fecha_efectiva=D, actor=Actor.agente("equipo INV-1"), bios_uuid="U9"
        )


# --- estado de identidad ---


def test_marcar_pendiente(equipo, actor):
    op.cambiar_estado_identidad(
        equipo, estado="pendiente", motivo="serial genérico", fecha_efectiva=D, actor=actor
    )
    equipo.refresh_from_db()
    assert equipo.estado_identidad == "pendiente"
    (evento,) = _eventos(equipo, "cambio_estado_identidad")
    assert evento.motivo == "serial genérico"


def test_cambio_de_estado_de_identidad_sin_motivo(equipo, actor):
    with pytest.raises(ReglaDeDominio, match="motivo"):
        op.cambiar_estado_identidad(
            equipo, estado="pendiente", motivo=" ", fecha_efectiva=D, actor=actor
        )


def test_estado_de_identidad_no_bloquea(equipo, actor):
    op.cambiar_estado_identidad(
        equipo, estado="duplicado", motivo="UUID clonado", fecha_efectiva=D, actor=actor
    )
    op.registrar_intervencion(equipo, subtipo="formateo", fecha_efectiva=D, actor=actor)


# --- ciclo de vida sin asignaciones ---


def test_baja_de_equipo_en_stock(equipo, actor):
    op.dar_de_baja(equipo, ticket="STE-101", fecha_efectiva=D, actor=actor)
    equipo.refresh_from_db()
    assert equipo.estado_ciclo == "de_baja"
    (baja,) = _eventos(equipo, "cambio_ciclo")
    assert (baja.subtipo, baja.ticket, baja.datos["estado_previo"]) == (
        "baja",
        "STE-101",
        "en_stock",
    )
    assert Evento._todos.filter(equipo=equipo).count() == 2  # el historial se conserva


def test_baja_sin_ticket(equipo, actor):
    with pytest.raises(ReglaDeDominio, match="ticket"):
        op.dar_de_baja(equipo, ticket="", fecha_efectiva=D, actor=actor)


def test_reingreso_a_stock(equipo, actor):
    op.dar_de_baja(equipo, ticket="STE-101", fecha_efectiva=D, actor=actor)
    op.reingresar(equipo, ticket="STE-303", fecha_efectiva=date(2026, 5, 1), actor=actor)
    equipo.refresh_from_db()
    assert equipo.estado_ciclo == "en_stock"
    reingreso = Evento._todos.get(equipo=equipo, subtipo="reingreso")
    assert reingreso.ticket == "STE-303"


def test_reingreso_sin_ticket(equipo, actor):
    op.dar_de_baja(equipo, ticket="STE-101", fecha_efectiva=D, actor=actor)
    with pytest.raises(ReglaDeDominio, match="ticket"):
        op.reingresar(equipo, ticket=None, fecha_efectiva=D, actor=actor)


def test_cambio_de_ciclo_anterior_al_ultimo(equipo, actor):
    op.dar_de_baja(equipo, ticket="STE-101", fecha_efectiva=date(2026, 5, 1), actor=actor)
    with pytest.raises(ReglaDeDominio, match="último cambio de ciclo"):
        op.reingresar(equipo, ticket="STE-102", fecha_efectiva=date(2026, 4, 1), actor=actor)


# --- empresas y personas ---


def test_codigo_de_empresa_duplicado(actor, empresa_a):
    with pytest.raises(ReglaDeDominio):
        op.crear_empresa(nombre="Otra", codigo="a", actor=actor)


def test_empresa_con_historial_no_se_elimina(empresa_a):
    with pytest.raises(EscrituraFueraDeOperacion):
        empresa_a.delete()


def test_persona_sin_cuenta(actor):
    persona = op.crear_persona(nombre_completo="Ana Pérez", actor=actor)
    assert persona.pk and not hasattr(persona, "user")


def test_rut_duplicado(actor):
    op.crear_persona(nombre_completo="Ana", rut="12.345.678-5", actor=actor)
    with pytest.raises(ReglaDeDominio):
        op.crear_persona(nombre_completo="Otra", rut="12345678-5", actor=actor)


def test_actualizar_persona(actor):
    persona = op.crear_persona(nombre_completo="Ana", actor=actor)
    op.actualizar_persona(persona, cambios={"correo": "Ana@Ejemplo.cl"}, actor=actor)
    evento = Evento._todos.filter(persona=persona, tipo="actualizacion_datos").last()
    assert evento.datos["despues"] == {"correo": "ana@ejemplo.cl"}


def test_persona_en_dos_empresas(actor, empresa_a, empresa_b):
    persona = op.crear_persona(nombre_completo="Ana", actor=actor)
    op.vincular(persona, empresa_a, actor=actor)
    op.vincular(persona, empresa_b, actor=actor)
    assert set(persona.empresas.values_list("codigo", flat=True)) == {"A", "B"}


def test_quitar_un_vinculo(actor, empresa_b):
    persona = op.crear_persona(nombre_completo="Ana", actor=actor)
    op.vincular(persona, empresa_b, actor=actor)
    op.desvincular(persona, empresa_b, actor=actor)
    assert not persona.empresas.exists()
    evento = Evento._todos.filter(tipo="cambio_vinculo").last()
    assert (evento.datos["operacion"], evento.persona, evento.empresa) == (
        "quitar",
        persona,
        empresa_b,
    )
    assert evento.actor_usuario == actor.usuario


def test_vinculo_repetido(actor, empresa_a):
    persona = op.crear_persona(nombre_completo="Ana", actor=actor)
    op.vincular(persona, empresa_a, actor=actor)
    with pytest.raises(ReglaDeDominio, match="ya está vinculada"):
        op.vincular(persona, empresa_a, actor=actor)
