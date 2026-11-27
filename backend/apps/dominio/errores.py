class ReglaDeDominio(Exception):
    """Una operación viola una regla del dominio. El mensaje es apto para el usuario."""


class OperacionSinEvento(Exception):
    """Una operación terminó sin registrar exactamente un evento."""
