"""CHECK e índices de la tabla de eventos (design D5)."""

from datetime import date, datetime, timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.historial.models import Evento

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("escritura")]


@pytest.fixture
def base(usuario):
    return {
        "tipo": "comentario",
        "fecha_efectiva": date(2026, 1, 10),
        "actor_tipo": "usuario",
        "actor_usuario": usuario,
        "datos": {"texto": "hola"},
    }


def _crear(**campos):
    evento = Evento(**campos)
    evento.save()
    return evento


def _rechazado(**campos):
    with pytest.raises(IntegrityError), transaction.atomic():
        _crear(**campos)


def test_evento_valido(base):
    evento = _crear(**base)
    evento.refresh_from_db()
    assert evento.pk and evento.fecha_registro is not None


def test_tipo_desconocido(base):
    _rechazado(**{**base, "tipo": "entrega"})


def test_actor_usuario_sin_usuario(base):
    _rechazado(**{**base, "actor_usuario": None})


def test_actor_agente_sin_detalle(base):
    _rechazado(**{**base, "actor_tipo": "agente", "actor_usuario": None})


def test_evento_de_importacion_con_detalle(base):
    evento = _crear(
        **{
            **base,
            "actor_tipo": "sistema",
            "actor_usuario": None,
            "actor_detalle": "inventario-2026.xlsx fila 42",
        }
    )
    assert evento.actor_detalle == "inventario-2026.xlsx fila 42"


def test_correccion_sin_motivo(base):
    original = _crear(**base)
    _rechazado(
        **{**base, "tipo": "correccion", "corrige": original, "forma_correccion": "anulacion"}
    )


def test_correccion_sin_referencia(base):
    _rechazado(**{**base, "tipo": "correccion", "forma_correccion": "anulacion", "motivo": "x"})


def test_referencia_en_evento_que_no_es_correccion(base):
    original = _crear(**base)
    _rechazado(**{**base, "corrige": original})


def test_una_sola_anulacion_por_evento(base):
    original = _crear(**base)
    anulacion = {
        **base,
        "tipo": "correccion",
        "corrige": original,
        "forma_correccion": "anulacion",
        "motivo": "error",
    }
    _crear(**anulacion)
    _rechazado(**anulacion)


def test_subtipo_de_intervencion(base):
    _rechazado(**{**base, "tipo": "intervencion", "subtipo": "baja"})
    assert _crear(**{**base, "tipo": "intervencion", "subtipo": "formateo"}).pk


def test_subtipo_en_tipo_que_no_lo_admite(base):
    _rechazado(**{**base, "subtipo": "formateo"})


@pytest.mark.parametrize("ticket", ["ticket 789", "sop-1", "SOP-", "-12"])
def test_ticket_mal_formado(base, ticket):
    _rechazado(**{**base, "ticket": ticket})


def test_ticket_valido(base):
    assert _crear(**{**base, "ticket": "SOP-789"}).ticket == "SOP-789"


def test_fecha_de_registro_impuesta_se_ignora(base):
    impuesta = timezone.make_aware(datetime(2001, 1, 1))
    evento = _crear(**{**base, "fecha_registro": impuesta})
    evento.refresh_from_db()
    assert abs(evento.fecha_registro - timezone.now()) < timedelta(minutes=5)
