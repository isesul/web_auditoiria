from django.db import connection


def siguiente_etiqueta() -> str:
    """Toma el siguiente número de la secuencia y lo formatea como `INV-000123`.

    Debe llamarse dentro de la transacción del alta; si esa transacción se revierte, el
    número se pierde y la secuencia queda con un salto (aceptado por la spec).
    """
    with connection.cursor() as cursor:
        cursor.execute("SELECT nextval('inventario_etiqueta_seq')")
        (numero,) = cursor.fetchone()
    return f"INV-{numero:06d}"
