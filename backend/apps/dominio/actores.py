from dataclasses import dataclass
from typing import Any

from apps.historial.models import TipoActor

from .errores import ReglaDeDominio


@dataclass(frozen=True)
class Actor:
    """Quién registra un evento: un usuario, el agente o el sistema/importación."""

    tipo: str
    usuario: Any = None
    detalle: str = ""

    @classmethod
    def de_usuario(cls, usuario, detalle: str = "") -> "Actor":
        return cls(TipoActor.USUARIO, usuario, detalle)

    @classmethod
    def agente(cls, detalle: str) -> "Actor":
        return cls(TipoActor.AGENTE, None, detalle)

    @classmethod
    def sistema(cls, detalle: str) -> "Actor":
        return cls(TipoActor.SISTEMA, None, detalle)

    def validar(self) -> None:
        if self.tipo not in TipoActor.values:
            raise ReglaDeDominio(f"Tipo de actor desconocido: {self.tipo!r}.")
        if self.tipo == TipoActor.USUARIO and self.usuario is None:
            raise ReglaDeDominio("Un evento de usuario debe indicar el usuario.")
        if self.tipo != TipoActor.USUARIO and not self.detalle.strip():
            raise ReglaDeDominio("Un evento del agente o del sistema debe indicar su origen.")
