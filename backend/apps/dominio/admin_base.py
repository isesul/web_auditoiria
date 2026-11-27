from django.contrib import admin

from . import consultas


class SoloLecturaDominioAdmin(admin.ModelAdmin):
    """Admin de un modelo del dominio: solo lectura y siempre a través de `consultas`.

    La escritura del dominio pasa por `dominio.operaciones`; el admin no la ofrece.
    Las subclases indican `consulta = staticmethod(consultas.<función>)`.
    """

    consulta = None
    actions = None

    def get_queryset(self, request):
        return self.consulta(consultas.contexto_para(request.user))

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
