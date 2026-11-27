# Datos iniciales: empresa DESCONOCIDA y persona Desconocido (design D11).
#
# Usa modelos históricos, que no tienen los guardas ni las operaciones del dominio, así que
# escribe a mano los mismos eventos que dejarían las operaciones (docs/modelo-datos.md).
# Es idempotente; revertirla no hace nada porque los eventos no se borran.

from django.db import migrations
from django.utils import timezone

CODIGO_EMPRESA = "DESCONOCIDA"
NOMBRE_PERSONA = "Desconocido"
DETALLE = "datos iniciales (organizacion.0002)"


def crear_datos_iniciales(apps, schema_editor):
    Empresa = apps.get_model("organizacion", "Empresa")
    Persona = apps.get_model("organizacion", "Persona")
    Vinculo = apps.get_model("organizacion", "VinculoPersonaEmpresa")
    Evento = apps.get_model("historial", "Evento")

    if Empresa._default_manager.filter(codigo=CODIGO_EMPRESA).exists():
        return

    empresa = Empresa._default_manager.create(nombre=CODIGO_EMPRESA, codigo=CODIGO_EMPRESA)
    persona = Persona._default_manager.create(nombre_completo=NOMBRE_PERSONA, correo=None, rut=None)
    Vinculo._default_manager.create(persona=persona, empresa=empresa)

    comun = {
        "fecha_efectiva": timezone.localdate(),
        "actor_tipo": "sistema",
        "actor_detalle": DETALLE,
    }
    Evento._default_manager.create(
        tipo="actualizacion_datos",
        empresa=empresa,
        datos={
            "entidad": "empresa",
            "id": empresa.pk,
            "antes": {},
            "despues": {"nombre": empresa.nombre, "codigo": empresa.codigo},
        },
        **comun,
    )
    Evento._default_manager.create(
        tipo="actualizacion_datos",
        persona=persona,
        datos={
            "entidad": "persona",
            "id": persona.pk,
            "antes": {},
            "despues": {"nombre_completo": persona.nombre_completo, "correo": None, "rut": None},
        },
        **comun,
    )
    Evento._default_manager.create(
        tipo="cambio_vinculo",
        persona=persona,
        empresa=empresa,
        datos={"operacion": "agregar"},
        **comun,
    )


class Migration(migrations.Migration):
    dependencies = [
        ("organizacion", "0001_initial"),
        ("historial", "0003_evento_asignacion"),
    ]

    operations = [
        migrations.RunPython(crear_datos_iniciales, migrations.RunPython.noop),
    ]
