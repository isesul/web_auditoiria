"""Verificación automática de la spec acceso-por-empresa, "Accesos directos detectados".

Fuera de `apps/dominio/` y de las migraciones, el código de la aplicación no puede leer
el dominio sin pasar por `dominio.consultas` (design D9).
"""

import ast
from pathlib import Path

APPS = Path(__file__).resolve().parent.parent / "apps"
ATRIBUTOS_PROHIBIDOS = {"_todos", "_default_manager", "_base_manager"}


def _exento(ruta: Path) -> bool:
    partes = ruta.relative_to(APPS).parts
    return partes[0] == "dominio" or "migrations" in partes


def accesos_directos(fuente: str, nombre: str) -> list[str]:
    hallazgos = []
    for nodo in ast.walk(ast.parse(fuente)):
        if not isinstance(nodo, ast.Attribute):
            continue
        if nodo.attr in ATRIBUTOS_PROHIBIDOS:
            hallazgos.append(f"{nombre}:{nodo.lineno} accede a .{nodo.attr}")
        elif nodo.attr == "raw":
            hallazgos.append(f"{nombre}:{nodo.lineno} usa .raw()")
        elif nodo.attr == "cursor" and ast.unparse(nodo.value).endswith("connection"):
            hallazgos.append(f"{nombre}:{nodo.lineno} usa connection.cursor()")
    return hallazgos


def test_sin_accesos_directos_fuera_de_la_capa():
    hallazgos = []
    for archivo in sorted(APPS.rglob("*.py")):
        if _exento(archivo):
            continue
        relativo = archivo.relative_to(APPS.parent)
        hallazgos += accesos_directos(archivo.read_text(encoding="utf-8"), str(relativo))
    assert not hallazgos, "Accesos directos al dominio:\n" + "\n".join(hallazgos)


def test_detecta_un_acceso_directo_introducido(tmp_path):
    vista = tmp_path / "views.py"
    vista.write_text(
        "from apps.inventario.models import Equipo\n"
        "\n"
        "def listar(request):\n"
        "    return Equipo._todos.all()\n",
        encoding="utf-8",
    )
    hallazgos = accesos_directos(vista.read_text(encoding="utf-8"), "apps/web/views.py")
    assert hallazgos == ["apps/web/views.py:4 accede a ._todos"]


def test_detecta_sql_y_managers_internos():
    fuente = (
        "from django.db import connection\n"
        "Equipo._default_manager.all()\n"
        "Equipo._todos.raw('select 1')\n"
        "connection.cursor()\n"
    )
    assert len(accesos_directos(fuente, "x.py")) == 4
