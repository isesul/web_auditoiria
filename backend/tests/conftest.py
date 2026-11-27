from datetime import date

import pytest

from apps.dominio import operaciones as op
from apps.dominio.actores import Actor
from apps.dominio.escritura import habilitar_escritura


@pytest.fixture
def usuario(django_user_model):
    return django_user_model.objects.create_user(username="soporte", password="x-no-usar-123")


@pytest.fixture
def escritura():
    """Habilita la escritura directa del dominio; solo para pruebas de restricciones."""
    with habilitar_escritura():
        yield


@pytest.fixture
def actor(usuario):
    return Actor.de_usuario(usuario)


@pytest.fixture
def empresa_a(actor):
    return op.crear_empresa(nombre="Empresa A", codigo="A", actor=actor)


@pytest.fixture
def empresa_b(actor):
    return op.crear_empresa(nombre="Empresa B", codigo="B", actor=actor)


@pytest.fixture
def equipo(actor):
    return op.dar_de_alta(
        tipo="notebook", marca="HP", modelo="840 G8", fecha_efectiva=date(2026, 1, 1), actor=actor
    )
