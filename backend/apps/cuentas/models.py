from django.contrib.auth.models import AbstractUser


class Usuario(AbstractUser):
    """Usuario del sistema (personal de soporte).

    No es la persona a la que se asignan equipos: esas viven en el dominio de organización.
    """

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"
