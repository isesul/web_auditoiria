"""Empresas del holding, personas que reciben equipos y su vínculo muchos a muchos.

Los modelos no exponen `objects`: el único manager es `_todos` y solo lo usa la capa de
dominio (ver design D9 de modelo-identidad-empresas-eventos).
"""

import re

from django.db import models
from django.db.models import Q

from apps.dominio.escritura import ModeloDominio

# Datos iniciales (migración 0002): para equipos cuyo usuario o empresa reales no se conocen.
CODIGO_EMPRESA_DESCONOCIDA = "DESCONOCIDA"
NOMBRE_PERSONA_DESCONOCIDA = "Desconocido"


def normalizar_rut(valor: str | None) -> str | None:
    """Quita puntos y espacios y pasa la K a mayúscula: `12.345.678-k` -> `12345678-K`."""
    if valor is None:
        return None
    limpio = re.sub(r"[.\s]", "", valor).upper()
    return limpio or None


def normalizar_correo(valor: str | None) -> str | None:
    if valor is None:
        return None
    limpio = valor.strip().lower()
    return limpio or None


class Empresa(ModeloDominio):
    nombre = models.CharField(max_length=200, unique=True)
    codigo = models.CharField("código", max_length=20, unique=True)

    class Meta:
        verbose_name = "empresa"
        verbose_name_plural = "empresas"
        ordering = ["nombre"]
        constraints = [
            models.CheckConstraint(condition=~Q(codigo=""), name="empresa_codigo_no_vacio"),
            models.CheckConstraint(condition=~Q(nombre=""), name="empresa_nombre_no_vacio"),
        ]

    def __str__(self) -> str:
        return f"{self.codigo} - {self.nombre}"


class Persona(ModeloDominio):
    """Persona que puede recibir equipos. No es un usuario del sistema."""

    nombre_completo = models.CharField(max_length=200)
    correo = models.EmailField(null=True, blank=True, unique=True)
    rut = models.CharField("RUT", max_length=12, null=True, blank=True, unique=True)
    empresas = models.ManyToManyField(
        Empresa, through="VinculoPersonaEmpresa", related_name="personas"
    )

    class Meta:
        verbose_name = "persona"
        verbose_name_plural = "personas"
        ordering = ["nombre_completo"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(nombre_completo=""), name="persona_nombre_no_vacio"
            ),
            models.CheckConstraint(condition=~Q(correo=""), name="persona_correo_no_vacio"),
            models.CheckConstraint(condition=~Q(rut=""), name="persona_rut_no_vacio"),
        ]

    def __str__(self) -> str:
        return self.nombre_completo

    def save(self, *args, **kwargs):
        self.rut = normalizar_rut(self.rut)
        self.correo = normalizar_correo(self.correo)
        super().save(*args, **kwargs)


class VinculoPersonaEmpresa(ModeloDominio):
    """Vínculo simple, sin vigencia: existe o no existe."""

    persona = models.ForeignKey(Persona, on_delete=models.PROTECT, related_name="vinculos")
    empresa = models.ForeignKey(Empresa, on_delete=models.PROTECT, related_name="vinculos")

    class Meta:
        verbose_name = "vínculo persona-empresa"
        verbose_name_plural = "vínculos persona-empresa"
        constraints = [
            models.UniqueConstraint(fields=["persona", "empresa"], name="vinculo_unico"),
        ]

    def __str__(self) -> str:
        return f"{self.persona} @ {self.empresa.codigo}"
