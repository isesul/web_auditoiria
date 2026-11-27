"""Escenarios de la spec `configuracion-entorno`.

Las pruebas de arranque corren en un subproceso con un entorno controlado, para no
contaminar el proceso de pruebas y para que `.env` local no rellene lo que falta.
"""

import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from django.db import connection
from django.utils import timezone

BACKEND_DIR = Path(__file__).resolve().parent.parent
URL_POSTGRES = "postgres://u:p@127.0.0.1:5432/db"
SECRETO = "valor-secreto-que-no-debe-aparecer"

SCRIPT = (
    "import django; django.setup(); from django.conf import settings; "
    "print('DEBUG=' + str(settings.DEBUG))"
)


def arrancar(**variables: str) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "DATABASE_"))}
    env["DJANGO_SETTINGS_MODULE"] = "config.settings"
    env["DJANGO_ENV_FILE"] = str(BACKEND_DIR / "no-existe.env")
    env.update(variables)
    return subprocess.run(
        [sys.executable, "-c", SCRIPT],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_falta_clave_secreta():
    r = arrancar(DATABASE_URL=URL_POSTGRES)
    assert r.returncode != 0
    assert "DJANGO_SECRET_KEY" in r.stderr


def test_falta_conexion_sin_mostrar_otros_valores():
    r = arrancar(DJANGO_SECRET_KEY=SECRETO)
    assert r.returncode != 0
    assert "DATABASE_URL" in r.stderr
    assert SECRETO not in r.stderr
    assert SECRETO not in r.stdout


def test_sqlite_rechazado():
    r = arrancar(DJANGO_SECRET_KEY=SECRETO, DATABASE_URL="sqlite:///db.sqlite3")
    assert r.returncode != 0
    assert "solo se admite Postgres" in r.stderr


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        (None, "DEBUG=False"),
        ("quizas", "DEBUG=False"),
        ("True", "DEBUG=True"),
        ("1", "DEBUG=True"),
        ("YES", "DEBUG=True"),
    ],
)
def test_debug(valor, esperado):
    variables = {"DJANGO_SECRET_KEY": SECRETO, "DATABASE_URL": URL_POSTGRES}
    if valor is not None:
        variables["DJANGO_DEBUG"] = valor
    r = arrancar(**variables)
    assert r.returncode == 0, r.stderr
    assert esperado in r.stdout


@pytest.mark.django_db
def test_conexion_a_postgres():
    assert connection.vendor == "postgresql"
    with connection.cursor() as cursor:
        cursor.execute("select version()")
        assert cursor.fetchone()[0].startswith("PostgreSQL")


def test_hora_de_santiago():
    instante = datetime(2026, 1, 15, 15, 0, tzinfo=UTC)
    local = timezone.localtime(instante)
    assert (local.hour, local.minute) == (12, 0)
    assert str(local.tzinfo) == "America/Santiago"
