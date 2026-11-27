"""Eventos inmutables del inventario (spec historial-eventos, design D5 y D6).

Un evento nunca se modifica ni se borra: la base lo impide con un trigger y la aplicación
con las protecciones de este módulo. Los errores se corrigen con un evento de corrección.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.expressions import DatabaseDefault
from django.db.models.functions import Now

from apps.dominio.escritura import exigir_escritura

REGEX_TICKET = r"^[A-Z][A-Z0-9_]*-[0-9]+$"


class TipoEvento(models.TextChoices):
    ALTA = "alta", "Alta"
    ACTUALIZACION_DATOS = "actualizacion_datos", "Actualización de datos"
    CAMBIO_IDENTIFICADOR = "cambio_identificador", "Cambio de identificador"
    CAMBIO_PLACA = "cambio_placa", "Cambio de placa"
    CAMBIO_ESTADO_IDENTIDAD = "cambio_estado_identidad", "Cambio de estado de identidad"
    ASIGNACION = "asignacion", "Asignación"
    DEVOLUCION = "devolucion", "Devolución"
    CAMBIO_CICLO = "cambio_ciclo", "Cambio de ciclo de vida"
    INTERVENCION = "intervencion", "Intervención"
    COMENTARIO = "comentario", "Comentario"
    CAMBIO_VINCULO = "cambio_vinculo", "Cambio de vínculo"
    CORRECCION = "correccion", "Corrección"


class SubtipoIntervencion(models.TextChoices):
    REPARACION = "reparacion", "Reparación"
    RESPALDO = "respaldo", "Respaldo de datos"
    FORMATEO = "formateo", "Formateo"
    OTRO = "otro", "Otro"


class SubtipoCiclo(models.TextChoices):
    PREPARADO = "preparado", "Preparación terminada"
    BAJA = "baja", "Baja"
    REINGRESO = "reingreso", "Reingreso"


class TipoActor(models.TextChoices):
    USUARIO = "usuario", "Usuario"
    AGENTE = "agente", "Agente"
    SISTEMA = "sistema", "Sistema/importación"


class FormaCorreccion(models.TextChoices):
    RECTIFICACION = "rectificacion", "Rectificación"
    ANULACION = "anulacion", "Anulación"


class EventoInmutable(Exception):
    """Se intentó modificar o borrar un evento."""


class EventoQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise EventoInmutable("Los eventos no se modifican.")

    def delete(self):
        raise EventoInmutable("Los eventos no se borran.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise EventoInmutable("Los eventos no se modifican.")

    def bulk_create(self, objs, *args, **kwargs):
        # bulk_create se salta Evento.save(); los eventos se crean uno a uno en operaciones.
        raise EventoInmutable("Los eventos se registran uno a uno mediante operaciones.")


class Evento(models.Model):
    tipo = models.CharField(max_length=30, choices=TipoEvento.choices)
    subtipo = models.CharField(max_length=20, blank=True, default="")
    fecha_efectiva = models.DateField()
    fecha_registro = models.DateTimeField(db_default=Now(), editable=False)

    actor_tipo = models.CharField(max_length=10, choices=TipoActor.choices)
    actor_usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    actor_detalle = models.CharField(max_length=300, blank=True, default="")

    equipo = models.ForeignKey(
        "inventario.Equipo", on_delete=models.PROTECT, null=True, blank=True, related_name="eventos"
    )
    persona = models.ForeignKey(
        "organizacion.Persona",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="eventos",
    )
    empresa = models.ForeignKey(
        "organizacion.Empresa",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="eventos",
    )
    asignacion = models.ForeignKey(
        "inventario.Asignacion",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="eventos",
    )

    # NULL significa "no aplica"; los CHECK y el índice parcial de anulación dependen de eso.
    ticket = models.CharField(max_length=50, null=True, blank=True)  # noqa: DJ001
    motivo = models.TextField(blank=True, default="")
    corrige = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="correcciones"
    )
    forma_correccion = models.CharField(  # noqa: DJ001
        max_length=15, choices=FormaCorreccion.choices, null=True, blank=True
    )
    datos = models.JSONField(default=dict, blank=True)

    _todos = EventoQuerySet.as_manager()

    class Meta:
        verbose_name = "evento"
        verbose_name_plural = "eventos"
        ordering = ["fecha_efectiva", "id"]
        indexes = [models.Index(fields=["equipo", "fecha_efectiva"], name="evento_equipo_fecha")]
        constraints = [
            models.CheckConstraint(condition=Q(tipo__in=TipoEvento.values), name="evento_tipo"),
            models.CheckConstraint(
                condition=Q(actor_tipo__in=TipoActor.values), name="evento_actor_tipo"
            ),
            models.CheckConstraint(
                condition=~Q(actor_tipo=TipoActor.USUARIO) | Q(actor_usuario__isnull=False),
                name="evento_actor_usuario_requerido",
            ),
            models.CheckConstraint(
                condition=Q(actor_tipo=TipoActor.USUARIO) | ~Q(actor_detalle=""),
                name="evento_actor_detalle_requerido",
            ),
            models.CheckConstraint(
                condition=(
                    Q(tipo=TipoEvento.CORRECCION)
                    & Q(corrige__isnull=False)
                    & Q(forma_correccion__isnull=False)
                    & ~Q(motivo="")
                )
                | (
                    ~Q(tipo=TipoEvento.CORRECCION)
                    & Q(corrige__isnull=True)
                    & Q(forma_correccion__isnull=True)
                ),
                name="evento_correccion_coherente",
            ),
            models.CheckConstraint(
                condition=(
                    Q(tipo=TipoEvento.INTERVENCION) & Q(subtipo__in=SubtipoIntervencion.values)
                )
                | (Q(tipo=TipoEvento.CAMBIO_CICLO) & Q(subtipo__in=SubtipoCiclo.values))
                | (~Q(tipo__in=[TipoEvento.INTERVENCION, TipoEvento.CAMBIO_CICLO]) & Q(subtipo="")),
                name="evento_subtipo_coherente",
            ),
            models.CheckConstraint(
                condition=Q(ticket__isnull=True) | Q(ticket__regex=REGEX_TICKET),
                name="evento_ticket_formato",
            ),
            models.UniqueConstraint(
                fields=["corrige"],
                condition=Q(forma_correccion=FormaCorreccion.ANULACION),
                name="evento_una_anulacion",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.get_tipo_display()} {self.fecha_efectiva} #{self.pk}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise EventoInmutable("Los eventos no se modifican.")
        exigir_escritura()
        # La fecha de registro la pone siempre la base, aunque se haya indicado otra.
        self.fecha_registro = self._meta.get_field("fecha_registro").get_default()
        if not isinstance(self.fecha_registro, DatabaseDefault):
            raise RuntimeError("fecha_registro debe tomar el valor por defecto de la base.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise EventoInmutable("Los eventos no se borran.")
