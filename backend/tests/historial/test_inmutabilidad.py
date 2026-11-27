"""Inmutabilidad de los eventos en la base y en la aplicación (spec historial-eventos)."""

from datetime import date

import pytest
from django.contrib import admin
from django.db import DatabaseError, connection, transaction
from django.test import RequestFactory

from apps.historial.models import Evento, EventoInmutable

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("escritura")]


@pytest.fixture
def evento(usuario):
    nuevo = Evento(
        tipo="comentario",
        fecha_efectiva=date(2026, 1, 10),
        actor_tipo="usuario",
        actor_usuario=usuario,
        datos={"texto": "original"},
    )
    nuevo.save()
    return nuevo


def _sql_rechazado(sql, params=()):
    with (
        pytest.raises(DatabaseError) as error,
        transaction.atomic(),
        connection.cursor() as cursor,
    ):
        # Las FK de Django son diferidas; se fuerzan antes para que un TRUNCATE no
        # choque con triggers pendientes y el rechazo venga del trigger del historial.
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        cursor.execute(sql, params)
    assert "inmutables" in str(error.value)


def test_update_directo(evento):
    _sql_rechazado("UPDATE historial_evento SET motivo = 'x' WHERE id = %s", [evento.pk])


def test_delete_directo(evento):
    _sql_rechazado("DELETE FROM historial_evento WHERE id = %s", [evento.pk])


def test_truncate(evento):
    _sql_rechazado("TRUNCATE historial_evento CASCADE")
    assert Evento._todos.filter(pk=evento.pk).exists()


def test_modificacion_desde_el_orm(evento):
    evento.datos = {"texto": "cambiado"}
    with pytest.raises(EventoInmutable):
        evento.save()
    evento.refresh_from_db()
    assert evento.datos == {"texto": "original"}


def test_borrado_desde_el_orm(evento):
    with pytest.raises(EventoInmutable):
        evento.delete()
    with pytest.raises(EventoInmutable):
        Evento._todos.filter(pk=evento.pk).delete()
    with pytest.raises(EventoInmutable):
        Evento._todos.filter(pk=evento.pk).update(motivo="x")


def test_admin_solo_lectura(evento, admin_user):
    modelo_admin = admin.site._registry[Evento]
    request = RequestFactory().get("/")
    request.user = admin_user
    assert not modelo_admin.has_add_permission(request)
    assert not modelo_admin.has_change_permission(request, evento)
    assert not modelo_admin.has_delete_permission(request, evento)
    assert modelo_admin.has_view_permission(request, evento)
