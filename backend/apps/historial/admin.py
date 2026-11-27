from django.contrib import admin

from apps.dominio import consultas
from apps.dominio.admin_base import SoloLecturaDominioAdmin

from .models import Evento


@admin.register(Evento)
class EventoAdmin(SoloLecturaDominioAdmin):
    """Solo lectura: los eventos no se crean, editan ni borran desde el admin."""

    consulta = staticmethod(consultas.eventos)
    list_display = [
        "id",
        "tipo",
        "subtipo",
        "fecha_efectiva",
        "fecha_registro",
        "equipo",
        "actor_tipo",
    ]
    list_filter = ["tipo", "actor_tipo"]
