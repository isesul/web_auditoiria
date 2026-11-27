"""Reglas sobre las propias pruebas (design D6).

El trigger del historial rechaza TRUNCATE, y las pruebas con `transaction=True` (o el
fixture `transactional_db`) vacían las tablas con TRUNCATE. Por eso están prohibidas.
"""

import ast
from pathlib import Path

DIRECTORIO_PRUEBAS = Path(__file__).resolve().parent
FIXTURES_PROHIBIDOS = {"transactional_db", "live_server", "django_db_reset_sequences"}


def _infracciones(fuente: str, nombre: str) -> list[str]:
    encontradas = []
    for nodo in ast.walk(ast.parse(fuente)):
        if isinstance(nodo, ast.Call):
            funcion = ast.unparse(nodo.func)
            if funcion.endswith("django_db") and any(
                kw.arg in {"transaction", "reset_sequences", "serialized_rollback"}
                and isinstance(kw.value, ast.Constant)
                and kw.value.value is True
                for kw in nodo.keywords
            ):
                encontradas.append(f"{nombre}:{nodo.lineno} usa {ast.unparse(nodo)}")
        if isinstance(nodo, ast.FunctionDef | ast.AsyncFunctionDef):
            for argumento in nodo.args.args:
                if argumento.arg in FIXTURES_PROHIBIDOS:
                    encontradas.append(f"{nombre}:{nodo.lineno} usa el fixture {argumento.arg}")
    return encontradas


def test_ninguna_prueba_usa_transaction_true():
    infracciones = []
    for archivo in DIRECTORIO_PRUEBAS.rglob("*.py"):
        if archivo.resolve() == Path(__file__).resolve():
            continue
        infracciones += _infracciones(archivo.read_text(encoding="utf-8"), str(archivo))
    assert not infracciones, "\n".join(infracciones)


def test_el_detector_encuentra_infracciones():
    ejemplo = (
        "import pytest\n"
        "@pytest.mark.django_db(transaction=True)\n"
        "def test_x(transactional_db):\n"
        "    pass\n"
    )
    assert len(_infracciones(ejemplo, "ejemplo.py")) == 2
