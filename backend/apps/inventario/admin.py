from django.contrib import admin

from apps.dominio import consultas
from apps.dominio.admin_base import SoloLecturaDominioAdmin

from .models import Asignacion, Equipo, IdentificadorObservado


@admin.register(Equipo)
class EquipoAdmin(SoloLecturaDominioAdmin):
    consulta = staticmethod(consultas.equipos)
    list_display = [
        "etiqueta",
        "tipo",
        "marca",
        "modelo",
        "estado_ciclo",
        "estado_identidad",
        "empresa_propietaria",
    ]
    list_filter = ["tipo", "estado_ciclo", "estado_identidad"]
    search_fields = ["etiqueta", "marca", "modelo"]


@admin.register(IdentificadorObservado)
class IdentificadorObservadoAdmin(SoloLecturaDominioAdmin):
    consulta = staticmethod(consultas.identificadores)
    list_display = ["equipo", "tipo", "valor", "desde", "hasta"]
    list_filter = ["tipo"]
    search_fields = ["valor"]


@admin.register(Asignacion)
class AsignacionAdmin(SoloLecturaDominioAdmin):
    consulta = staticmethod(consultas.asignaciones)
    list_display = [
        "equipo",
        "persona",
        "empresa_uso",
        "inicio",
        "termino",
        "tipo_cierre",
        "anulada",
    ]
    list_filter = ["empresa_uso", "tipo_cierre", "anulada"]
