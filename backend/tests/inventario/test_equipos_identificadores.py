"""Restricciones de equipos, etiquetas e identificadores (spec equipos)."""

from datetime import date

import pytest
from django.db import IntegrityError, transaction

from apps.dominio.etiquetas import siguiente_etiqueta
from apps.inventario.models import (
    Equipo,
    IdentificadorObservado,
    TipoIdentificador,
    ValorIdentificadorInvalido,
    normalizar_identificador,
)

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("escritura")]


def _equipo(**extra):
    datos = {"etiqueta": siguiente_etiqueta(), "tipo": "notebook", "marca": "HP", "modelo": "840"}
    datos.update(extra)
    return Equipo._todos.create(**datos)


def test_etiquetas_crecientes_con_formato():
    primera, segunda = siguiente_etiqueta(), siguiente_etiqueta()
    assert primera.startswith("INV-") and len(primera) == 10
    assert int(segunda[4:]) > int(primera[4:])


def test_etiqueta_duplicada_rechazada_por_la_base():
    equipo = _equipo()
    with pytest.raises(IntegrityError), transaction.atomic():
        Equipo._todos.create(etiqueta=equipo.etiqueta, tipo="notebook", marca="HP", modelo="x")


def test_etiqueta_con_formato_invalido():
    with pytest.raises(IntegrityError), transaction.atomic():
        Equipo._todos.create(etiqueta="ABC-1", tipo="notebook", marca="HP", modelo="x")


def test_uuid_interno_generado():
    a, b = _equipo(), _equipo()
    assert a.id and b.id and a.id != b.id


def test_garantia_anterior_a_la_compra():
    with pytest.raises(IntegrityError), transaction.atomic():
        _equipo(fecha_compra=date(2025, 5, 1), fin_garantia=date(2025, 4, 1))


def test_fechas_opcionales():
    equipo = _equipo()
    assert equipo.fecha_compra is None and equipo.fin_garantia is None
    assert equipo.empresa_propietaria is None


def test_estado_inicial():
    equipo = _equipo()
    assert equipo.estado_ciclo == "en_stock"
    assert equipo.estado_identidad == "ok"


def _identificador(equipo, tipo, valor, desde=date(2026, 1, 1), hasta=None):
    return IdentificadorObservado._todos.create(
        equipo=equipo, tipo=tipo, valor=valor, desde=desde, hasta=hasta
    )


def test_segundo_serial_vigente_rechazado():
    equipo = _equipo()
    _identificador(equipo, TipoIdentificador.SERIAL, "5CG1")
    with pytest.raises(IntegrityError), transaction.atomic():
        _identificador(equipo, TipoIdentificador.SERIAL, "5CG2")


def test_serial_cerrado_y_nuevo_vigente():
    equipo = _equipo()
    _identificador(equipo, TipoIdentificador.SERIAL, "5CG1", hasta=date(2026, 3, 1))
    _identificador(equipo, TipoIdentificador.SERIAL, "5CG2", desde=date(2026, 3, 1))
    assert equipo.identificadores.count() == 2


def test_dos_mac_vigentes():
    equipo = _equipo()
    _identificador(equipo, TipoIdentificador.MAC, "aa:bb:cc:dd:ee:01")
    _identificador(equipo, TipoIdentificador.MAC, "aa:bb:cc:dd:ee:02")
    assert equipo.identificadores.filter(hasta__isnull=True).count() == 2


def test_mismo_uuid_de_bios_en_dos_equipos():
    uuid_bios = "4C4C4544-0042-3510-8051-B4C04F4E3232"
    _identificador(_equipo(), TipoIdentificador.BIOS_UUID, uuid_bios)
    _identificador(_equipo(), TipoIdentificador.BIOS_UUID, uuid_bios)
    assert IdentificadorObservado._todos.filter(valor=uuid_bios.lower()).count() == 2


@pytest.mark.parametrize(
    "variante", ["aa-bb-cc-dd-ee-ff", "AA:BB:CC:DD:EE:FF", "aabb.ccdd.eeff", " aabbccddeeff "]
)
def test_mac_normalizada(variante):
    assert normalizar_identificador(TipoIdentificador.MAC, variante) == "AA:BB:CC:DD:EE:FF"


def test_valor_original_se_conserva():
    ident = _identificador(_equipo(), TipoIdentificador.MAC, "aa-bb-cc-dd-ee-ff")
    assert ident.valor == "AA:BB:CC:DD:EE:FF"
    assert ident.valor_original == "aa-bb-cc-dd-ee-ff"


@pytest.mark.parametrize(
    ("tipo", "entrada", "esperado"),
    [
        (TipoIdentificador.SERIAL, " 5cg1234xyz ", "5CG1234XYZ"),
        (TipoIdentificador.HOSTNAME, "PC-Ana", "pc-ana"),
        (TipoIdentificador.BIOS_UUID, "4C4C4544-AB", "4c4c4544-ab"),
    ],
)
def test_normalizacion_por_tipo(tipo, entrada, esperado):
    assert normalizar_identificador(tipo, entrada) == esperado


@pytest.mark.parametrize("valor", ["", "   ", "zz:zz:zz:zz:zz:zz", "aa:bb:cc"])
def test_valores_invalidos(valor):
    with pytest.raises(ValorIdentificadorInvalido):
        normalizar_identificador(TipoIdentificador.MAC, valor)
