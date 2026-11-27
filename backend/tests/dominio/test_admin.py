"""El admin del dominio es de solo lectura y lee a través de la capa de consulta."""

import pytest
from django.contrib import admin
from django.test import RequestFactory

from apps.dominio import consultas
from apps.dominio.admin_base import SoloLecturaDominioAdmin
from apps.historial.models import Evento
from apps.inventario.models import Asignacion, Equipo, IdentificadorObservado
from apps.organizacion.models import Empresa, Persona, VinculoPersonaEmpresa

pytestmark = pytest.mark.django_db

MODELOS_DEL_DOMINIO = [
    Empresa,
    Persona,
    VinculoPersonaEmpresa,
    Equipo,
    IdentificadorObservado,
    Asignacion,
    Evento,
]


@pytest.fixture
def request_admin(admin_user):
    request = RequestFactory().get("/admin/")
    request.user = admin_user
    return request


@pytest.mark.parametrize("modelo", MODELOS_DEL_DOMINIO, ids=lambda m: m.__name__)
def test_dominio_en_solo_lectura(modelo, request_admin):
    modelo_admin = admin.site._registry[modelo]
    assert isinstance(modelo_admin, SoloLecturaDominioAdmin)
    assert not modelo_admin.has_add_permission(request_admin)
    assert not modelo_admin.has_change_permission(request_admin)
    assert not modelo_admin.has_delete_permission(request_admin)
    assert modelo_admin.has_view_permission(request_admin)


def test_admin_lee_mediante_consultas(monkeypatch, request_admin, equipo):
    llamadas = []
    original = consultas.equipos

    def espiar(contexto):
        llamadas.append(contexto)
        return original(contexto)

    monkeypatch.setattr(admin.site._registry[Equipo], "consulta", staticmethod(espiar))
    assert list(admin.site._registry[Equipo].get_queryset(request_admin)) == [equipo]
    assert llamadas and llamadas[0].es_global


def test_paginas_del_admin_responden(client, admin_user, equipo):
    client.force_login(admin_user)
    for url in ("/admin/inventario/equipo/", f"/admin/inventario/equipo/{equipo.pk}/change/"):
        assert client.get(url).status_code == 200
