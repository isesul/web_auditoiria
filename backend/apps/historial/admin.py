from django.contrib import admin

from .models import Evento


@admin.register(Evento)
class EventoAdmin(admin.ModelAdmin):
    """Solo lectura: los eventos no se crean, editan ni borran desde el admin."""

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
    actions = None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
