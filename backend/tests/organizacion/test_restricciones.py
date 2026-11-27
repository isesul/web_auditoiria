"""Restricciones de la base para empresas, personas y vínculos (spec empresas-personas)."""

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from apps.organizacion.models import Empresa, Persona, VinculoPersonaEmpresa

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("escritura")]


def _empresa(codigo="ACME", nombre=None):
    return Empresa._todos.create(codigo=codigo, nombre=nombre or f"Empresa {codigo}")


def test_codigo_de_empresa_duplicado():
    _empresa("ACME", "Acme Uno")
    with pytest.raises(IntegrityError), transaction.atomic():
        _empresa("ACME", "Acme Dos")


def test_rut_duplicado_aun_con_otro_formato():
    Persona._todos.create(nombre_completo="Ana", rut="12.345.678-k")
    with pytest.raises(IntegrityError), transaction.atomic():
        Persona._todos.create(nombre_completo="Otra Ana", rut="12345678-K")


def test_correo_duplicado():
    Persona._todos.create(nombre_completo="Ana", correo="ana@ejemplo.cl")
    with pytest.raises(IntegrityError), transaction.atomic():
        Persona._todos.create(nombre_completo="Bruno", correo="ANA@ejemplo.cl")


def test_persona_sin_correo_ni_rut():
    ana = Persona._todos.create(nombre_completo="Ana")
    bruno = Persona._todos.create(nombre_completo="Bruno", correo="", rut="")
    for persona in (ana, bruno):
        persona.refresh_from_db()
        assert (persona.correo, persona.rut) == (None, None)


def test_persona_en_dos_empresas():
    a, b = _empresa("A"), _empresa("B")
    persona = Persona._todos.create(nombre_completo="Ana")
    VinculoPersonaEmpresa._todos.create(persona=persona, empresa=a)
    VinculoPersonaEmpresa._todos.create(persona=persona, empresa=b)
    assert set(persona.empresas.values_list("codigo", flat=True)) == {"A", "B"}


def test_vinculo_repetido():
    empresa = _empresa()
    persona = Persona._todos.create(nombre_completo="Ana")
    VinculoPersonaEmpresa._todos.create(persona=persona, empresa=empresa)
    with pytest.raises(IntegrityError), transaction.atomic():
        VinculoPersonaEmpresa._todos.create(persona=persona, empresa=empresa)


def test_no_se_borra_empresa_ni_persona_con_vinculos():
    empresa = _empresa()
    persona = Persona._todos.create(nombre_completo="Ana")
    VinculoPersonaEmpresa._todos.create(persona=persona, empresa=empresa)
    with pytest.raises(ProtectedError):
        empresa.delete()
    with pytest.raises(ProtectedError):
        persona.delete()


def test_sin_manager_objects():
    assert not hasattr(Empresa, "objects")
    assert not hasattr(Persona, "objects")
    assert not hasattr(VinculoPersonaEmpresa, "objects")
