# Secuencia para las etiquetas INV-000123 (design D3).

from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("inventario", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql="CREATE SEQUENCE inventario_etiqueta_seq START WITH 1 INCREMENT BY 1 NO CYCLE;",
            reverse_sql="DROP SEQUENCE IF EXISTS inventario_etiqueta_seq;",
        ),
    ]
