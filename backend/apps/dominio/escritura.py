"""Guardas de escritura del dominio (design D4).

Los modelos del dominio solo se escriben dentro de una operación (`dominio.operaciones`),
que habilita la escritura con un ContextVar. Fuera de ella, `save()`, `delete()` y las
escrituras masivas del QuerySet lanzan `EscrituraFueraDeOperacion`.
"""

from contextlib import contextmanager
from contextvars import ContextVar

from django.db import models

_habilitada: ContextVar[bool] = ContextVar("escritura_dominio", default=False)


class EscrituraFueraDeOperacion(Exception):
    """Se intentó escribir un modelo del dominio fuera de una operación."""


@contextmanager
def habilitar_escritura():
    token = _habilitada.set(True)
    try:
        yield
    finally:
        _habilitada.reset(token)


def exigir_escritura() -> None:
    if not _habilitada.get():
        raise EscrituraFueraDeOperacion(
            "Los modelos del dominio solo se escriben mediante dominio.operaciones."
        )


class DominioQuerySet(models.QuerySet):
    def update(self, **kwargs):
        exigir_escritura()
        return super().update(**kwargs)

    def delete(self):
        exigir_escritura()
        return super().delete()

    def bulk_create(self, objs, *args, **kwargs):
        exigir_escritura()
        return super().bulk_create(objs, *args, **kwargs)

    def bulk_update(self, objs, fields, *args, **kwargs):
        exigir_escritura()
        return super().bulk_update(objs, fields, *args, **kwargs)


class ModeloDominio(models.Model):
    """Base de los modelos del dominio: sin `objects` y con escritura guardada."""

    _todos = DominioQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        exigir_escritura()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        exigir_escritura()
        return super().delete(*args, **kwargs)
