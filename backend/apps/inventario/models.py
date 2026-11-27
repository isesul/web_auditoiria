"""Equipos del inventario y sus identificadores observados.

La identidad de un equipo es su UUID interno y su etiqueta. UUID de BIOS, serie, MAC y
hostname son datos observados con historial (spec `equipos`).
"""

import re
import uuid

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField, RangeOperators
from django.db import models
from django.db.models import F, Func, Q, Value

from apps.dominio.escritura import ModeloDominio


class TipoEquipo(models.TextChoices):
    NOTEBOOK = "notebook", "Notebook"
    ESCRITORIO = "escritorio", "Escritorio"
    ALL_IN_ONE = "all-in-one", "All-in-one"
    MONITOR = "monitor", "Monitor"
    IMPRESORA = "impresora", "Impresora"
    OTRO = "otro", "Otro"


class EstadoCiclo(models.TextChoices):
    EN_STOCK = "en_stock", "En stock"
    ASIGNADO = "asignado", "Asignado"
    DEVUELTO = "devuelto", "Devuelto"
    DE_BAJA = "de_baja", "De baja"


class EstadoIdentidad(models.TextChoices):
    OK = "ok", "OK"
    PENDIENTE = "pendiente", "Pendiente de revisión"
    DUPLICADO = "duplicado", "Duplicado"


class Equipo(ModeloDominio):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    etiqueta = models.CharField(max_length=20, unique=True, editable=False)
    tipo = models.CharField(max_length=20, choices=TipoEquipo.choices)
    marca = models.CharField(max_length=100)
    modelo = models.CharField(max_length=150)
    fecha_compra = models.DateField(null=True, blank=True)
    fin_garantia = models.DateField("fin de garantía", null=True, blank=True)
    empresa_propietaria = models.ForeignKey(
        "organizacion.Empresa",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="equipos_propios",
    )
    estado_ciclo = models.CharField(
        "estado de ciclo de vida",
        max_length=20,
        choices=EstadoCiclo.choices,
        default=EstadoCiclo.EN_STOCK,
    )
    estado_identidad = models.CharField(
        max_length=20, choices=EstadoIdentidad.choices, default=EstadoIdentidad.OK
    )

    class Meta:
        verbose_name = "equipo"
        verbose_name_plural = "equipos"
        ordering = ["etiqueta"]
        constraints = [
            models.CheckConstraint(
                condition=Q(fecha_compra__isnull=True)
                | Q(fin_garantia__isnull=True)
                | Q(fin_garantia__gte=F("fecha_compra")),
                name="equipo_garantia_posterior_a_compra",
            ),
            models.CheckConstraint(
                condition=Q(tipo__in=TipoEquipo.values), name="equipo_tipo_valido"
            ),
            models.CheckConstraint(
                condition=Q(estado_ciclo__in=EstadoCiclo.values), name="equipo_estado_ciclo_valido"
            ),
            models.CheckConstraint(
                condition=Q(estado_identidad__in=EstadoIdentidad.values),
                name="equipo_estado_identidad_valido",
            ),
            models.CheckConstraint(
                condition=Q(etiqueta__regex=r"^INV-[0-9]{6,}$"), name="equipo_etiqueta_formato"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.etiqueta} {self.marca} {self.modelo}"


class TipoIdentificador(models.TextChoices):
    BIOS_UUID = "bios_uuid", "UUID de BIOS"
    SERIAL = "serial", "Número de serie"
    MAC = "mac", "MAC"
    HOSTNAME = "hostname", "Hostname"


class ValorIdentificadorInvalido(ValueError):
    pass


def normalizar_identificador(tipo: str, valor: str) -> str:
    """Forma canónica de un identificador (design D2)."""
    limpio = (valor or "").strip()
    if not limpio:
        raise ValorIdentificadorInvalido("El identificador no puede estar vacío.")
    if tipo == TipoIdentificador.MAC:
        hexa = re.sub(r"[^0-9A-Fa-f]", "", limpio).upper()
        if len(hexa) != 12 or len(re.sub(r"[0-9A-Fa-f:\-.\s]", "", limpio)) > 0:
            raise ValorIdentificadorInvalido(f"MAC inválida: {valor!r}")
        return ":".join(hexa[i : i + 2] for i in range(0, 12, 2))
    if tipo == TipoIdentificador.BIOS_UUID:
        return limpio.lower()
    if tipo == TipoIdentificador.SERIAL:
        return limpio.upper()
    if tipo == TipoIdentificador.HOSTNAME:
        return limpio.lower()
    raise ValorIdentificadorInvalido(f"Tipo de identificador desconocido: {tipo!r}")


class IdentificadorObservado(ModeloDominio):
    equipo = models.ForeignKey(Equipo, on_delete=models.PROTECT, related_name="identificadores")
    tipo = models.CharField(max_length=20, choices=TipoIdentificador.choices)
    valor = models.CharField(max_length=200)
    valor_original = models.CharField(max_length=200)
    desde = models.DateField()
    hasta = models.DateField(null=True, blank=True)

    class Meta:
        verbose_name = "identificador observado"
        verbose_name_plural = "identificadores observados"
        ordering = ["equipo", "tipo", "desde"]
        constraints = [
            models.UniqueConstraint(
                fields=["equipo", "tipo"],
                condition=Q(hasta__isnull=True) & ~Q(tipo=TipoIdentificador.MAC),
                name="identificador_vigente_unico_por_tipo",
            ),
            models.CheckConstraint(
                condition=Q(tipo__in=TipoIdentificador.values), name="identificador_tipo_valido"
            ),
            models.CheckConstraint(
                condition=Q(hasta__isnull=True) | Q(hasta__gte=F("desde")),
                name="identificador_hasta_posterior_a_desde",
            ),
        ]
        indexes = [models.Index(fields=["tipo", "valor"], name="identificador_tipo_valor")]

    def __str__(self) -> str:
        return f"{self.get_tipo_display()}: {self.valor}"

    def save(self, *args, **kwargs):
        if not self.valor_original:
            self.valor_original = self.valor
        self.valor = normalizar_identificador(self.tipo, self.valor_original)
        super().save(*args, **kwargs)


class TipoCierre(models.TextChoices):
    DEVOLUCION = "devolucion", "Devolución"
    INFERIDO = "inferido", "Término inferido"
    BAJA = "baja", "Cierre por baja"


class RangoDeFechas(Func):
    """`daterange(inicio, termino, '[)')`; un término nulo deja el rango abierto."""

    function = "DATERANGE"
    output_field = DateRangeField()


class Asignacion(ModeloDominio):
    """Entrega física de un equipo a una persona (spec asignaciones, design D2 y D7)."""

    equipo = models.ForeignKey(Equipo, on_delete=models.PROTECT, related_name="asignaciones")
    persona = models.ForeignKey(
        "organizacion.Persona", on_delete=models.PROTECT, related_name="asignaciones"
    )
    empresa_uso = models.ForeignKey(
        "organizacion.Empresa",
        on_delete=models.PROTECT,
        related_name="asignaciones_de_uso",
        verbose_name="empresa de uso",
    )
    inicio = models.DateField()
    termino = models.DateField("término", null=True, blank=True)
    # NULL mientras está abierta; el CHECK de coherencia depende de eso.
    tipo_cierre = models.CharField(  # noqa: DJ001
        max_length=15, choices=TipoCierre.choices, null=True, blank=True
    )
    anulada = models.BooleanField(default=False)
    ticket = models.CharField(max_length=50, null=True, blank=True)  # noqa: DJ001

    class Meta:
        verbose_name = "asignación"
        verbose_name_plural = "asignaciones"
        ordering = ["equipo", "inicio", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(termino__isnull=True) | Q(termino__gte=F("inicio")),
                name="asignacion_termino_posterior_a_inicio",
            ),
            models.CheckConstraint(
                # tipo_cierre IN (...) con NULL da NULL y el CHECK lo aceptaría: se exige NOT NULL.
                condition=Q(termino__isnull=True, tipo_cierre__isnull=True)
                | Q(
                    termino__isnull=False,
                    tipo_cierre__isnull=False,
                    tipo_cierre__in=TipoCierre.values,
                ),
                name="asignacion_cierre_coherente",
            ),
            models.CheckConstraint(
                condition=Q(ticket__isnull=True) | Q(ticket__regex=r"^[A-Z][A-Z0-9_]*-[0-9]+$"),
                name="asignacion_ticket_formato",
            ),
            ExclusionConstraint(
                name="asignacion_sin_superposicion",
                expressions=[
                    ("equipo", RangeOperators.EQUAL),
                    (RangoDeFechas("inicio", "termino", Value("[)")), RangeOperators.OVERLAPS),
                ],
                condition=Q(anulada=False),
            ),
        ]

    def __str__(self) -> str:
        hasta = self.termino or "…"
        return f"{self.equipo.etiqueta} → {self.persona} ({self.inicio} – {hasta})"
