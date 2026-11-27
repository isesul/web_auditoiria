"""Valores vigentes de un evento: los originales o los de su última rectificación (D5)."""

from datetime import date

from apps.historial.models import Evento, FormaCorreccion, TipoEvento

# Tipos que mueven el ciclo de vida; sus fechas deben ser monótonas por equipo.
TIPOS_CICLO = (
    TipoEvento.ALTA,
    TipoEvento.ASIGNACION,
    TipoEvento.DEVOLUCION,
    TipoEvento.CAMBIO_CICLO,
)


def esta_anulado(evento: Evento) -> bool:
    return Evento._todos.filter(corrige=evento, forma_correccion=FormaCorreccion.ANULACION).exists()


def ultima_rectificacion(evento: Evento) -> Evento | None:
    return (
        Evento._todos.filter(corrige=evento, forma_correccion=FormaCorreccion.RECTIFICACION)
        .order_by("-id")
        .first()
    )


def valores_vigentes(evento: Evento) -> dict:
    """Fecha efectiva, ticket, subtipo y `datos`, con la última rectificación aplicada."""
    valores = {
        "fecha_efectiva": evento.fecha_efectiva,
        "ticket": evento.ticket,
        "subtipo": evento.subtipo,
        **evento.datos,
    }
    rectificacion = ultima_rectificacion(evento)
    if rectificacion is not None:
        valores.update(rectificacion.datos.get("valores", {}))
        if isinstance(valores["fecha_efectiva"], str):
            valores["fecha_efectiva"] = date.fromisoformat(valores["fecha_efectiva"])
    return valores


def fecha_vigente(evento: Evento) -> date:
    return valores_vigentes(evento)["fecha_efectiva"]


def eventos_de_ciclo(equipo) -> list[Evento]:
    """Eventos de ciclo de vida del equipo no anulados, en orden de registro."""
    anulados = Evento._todos.filter(
        forma_correccion=FormaCorreccion.ANULACION, corrige__equipo=equipo
    ).values("corrige_id")
    return list(
        Evento._todos.filter(equipo=equipo, tipo__in=TIPOS_CICLO)
        .exclude(id__in=anulados)
        .order_by("id")
    )
