"""Única vía de lectura del dominio (spec acceso-por-empresa, design D9).

Toda lectura declara un `ContextoAcceso`: global o limitado a un conjunto de empresas.
En el MVP la empresa es un filtro, no un límite de seguridad; quién puede usar qué
contexto se decide en un único punto, `contexto_para`.
"""

from dataclasses import dataclass

from django.db.models import Exists, OuterRef, Q, QuerySet

from apps.historial.models import Evento, FormaCorreccion
from apps.inventario.models import Asignacion, Equipo, IdentificadorObservado
from apps.organizacion.models import Empresa, Persona, VinculoPersonaEmpresa

from .vigencia import valores_vigentes


class ContextoFaltante(Exception):
    """Se intentó leer el dominio sin declarar un contexto de acceso."""


@dataclass(frozen=True)
class ContextoAcceso:
    """`empresas=None` significa contexto global."""

    empresas: frozenset[int] | None = None

    @classmethod
    def global_(cls) -> "ContextoAcceso":
        return cls(None)

    @classmethod
    def de_empresas(cls, empresas) -> "ContextoAcceso":
        ids = frozenset(e.pk if hasattr(e, "pk") else int(e) for e in empresas)
        if not ids:
            raise ValueError("Un contexto limitado debe indicar al menos una empresa.")
        return cls(ids)

    @property
    def es_global(self) -> bool:
        return self.empresas is None


# Contexto que usan las operaciones del dominio para leer lo que van a modificar.
SISTEMA = ContextoAcceso.global_()


def contexto_para(usuario, empresas_solicitadas=None) -> ContextoAcceso:
    """Punto único que decide el contexto permitido a un usuario.

    MVP: todo usuario autenticado de soporte puede usar el contexto global, o limitarlo a
    las empresas que pida. Restringir por empresa más adelante solo cambia esta función.
    """
    if usuario is None or not getattr(usuario, "is_authenticated", False):
        raise PermissionError("Solo los usuarios autenticados leen el inventario.")
    if empresas_solicitadas:
        return ContextoAcceso.de_empresas(empresas_solicitadas)
    return ContextoAcceso.global_()


def _exigir(contexto) -> ContextoAcceso:
    if not isinstance(contexto, ContextoAcceso):
        raise ContextoFaltante("Toda lectura del dominio debe declarar un contexto de acceso.")
    return contexto


def _filtrar(contexto, qs: QuerySet, condicion) -> QuerySet:
    contexto = _exigir(contexto)
    if contexto.es_global:
        return qs
    return qs.filter(condicion(contexto.empresas))


def empresas(contexto) -> QuerySet:
    return _filtrar(contexto, Empresa._todos.all(), lambda ids: Q(pk__in=ids))


def personas(contexto) -> QuerySet:
    return _filtrar(
        contexto,
        Persona._todos.all(),
        lambda ids: Q(
            Exists(VinculoPersonaEmpresa._todos.filter(persona=OuterRef("pk"), empresa__in=ids))
        ),
    )


def vinculos(contexto) -> QuerySet:
    return _filtrar(contexto, VinculoPersonaEmpresa._todos.all(), lambda ids: Q(empresa__in=ids))


def _condicion_equipo(ids):
    abierta_en_empresas = Asignacion._todos.filter(
        equipo=OuterRef("pk"), termino__isnull=True, anulada=False, empresa_uso__in=ids
    )
    return Q(empresa_propietaria__in=ids) | Q(Exists(abierta_en_empresas))


def equipos(contexto) -> QuerySet:
    """Equipos cuya propietaria o cuya empresa de uso vigente está en el contexto."""
    return _filtrar(contexto, Equipo._todos.all(), _condicion_equipo)


def identificadores(contexto) -> QuerySet:
    return _filtrar(
        contexto,
        IdentificadorObservado._todos.all(),
        lambda ids: Q(equipo__in=equipos(ContextoAcceso(ids)).values("pk")),
    )


def asignaciones(contexto) -> QuerySet:
    return _filtrar(contexto, Asignacion._todos.all(), lambda ids: Q(empresa_uso__in=ids))


def eventos(contexto) -> QuerySet:
    """Eventos cuya empresa atribuida está en el contexto, anotados con `anulado`."""
    anulacion = Evento._todos.filter(
        corrige=OuterRef("pk"), forma_correccion=FormaCorreccion.ANULACION
    )
    qs = Evento._todos.annotate(anulado=Exists(anulacion))
    return _filtrar(contexto, qs, lambda ids: Q(empresa__in=ids))


@dataclass(frozen=True)
class EntradaDeHistorial:
    evento: Evento
    vigentes: dict
    anulado: bool


def historial(contexto, equipo) -> list[EntradaDeHistorial]:
    """Historial del equipo, con los valores vigentes y la marca de anulado de cada evento."""
    filas = eventos(contexto).filter(equipo=equipo).order_by("fecha_efectiva", "id")
    return [EntradaDeHistorial(ev, valores_vigentes(ev), ev.anulado) for ev in filas]
