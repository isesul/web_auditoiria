from django.contrib import admin

from apps.dominio import consultas
from apps.dominio.admin_base import SoloLecturaDominioAdmin

from .models import Empresa, Persona, VinculoPersonaEmpresa


@admin.register(Empresa)
class EmpresaAdmin(SoloLecturaDominioAdmin):
    consulta = staticmethod(consultas.empresas)
    list_display = ["codigo", "nombre"]
    search_fields = ["codigo", "nombre"]


@admin.register(Persona)
class PersonaAdmin(SoloLecturaDominioAdmin):
    consulta = staticmethod(consultas.personas)
    list_display = ["nombre_completo", "correo", "rut"]
    search_fields = ["nombre_completo", "correo", "rut"]


@admin.register(VinculoPersonaEmpresa)
class VinculoPersonaEmpresaAdmin(SoloLecturaDominioAdmin):
    consulta = staticmethod(consultas.vinculos)
    list_display = ["persona", "empresa"]
    list_filter = ["empresa"]
