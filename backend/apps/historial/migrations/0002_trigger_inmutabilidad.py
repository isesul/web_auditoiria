# La base rechaza UPDATE, DELETE y TRUNCATE sobre los eventos (design D6). Reversible.

from django.db import migrations

CREAR = """
CREATE FUNCTION historial_evento_inmutable() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Los eventos del historial son inmutables (% rechazado)', TG_OP
        USING ERRCODE = 'restrict_violation';
END;
$$;

CREATE TRIGGER historial_evento_sin_update_delete
    BEFORE UPDATE OR DELETE ON historial_evento
    FOR EACH ROW EXECUTE FUNCTION historial_evento_inmutable();

CREATE TRIGGER historial_evento_sin_truncate
    BEFORE TRUNCATE ON historial_evento
    FOR EACH STATEMENT EXECUTE FUNCTION historial_evento_inmutable();
"""

ELIMINAR = """
DROP TRIGGER IF EXISTS historial_evento_sin_truncate ON historial_evento;
DROP TRIGGER IF EXISTS historial_evento_sin_update_delete ON historial_evento;
DROP FUNCTION IF EXISTS historial_evento_inmutable();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("historial", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(sql=CREAR, reverse_sql=ELIMINAR),
    ]
