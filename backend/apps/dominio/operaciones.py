"""Única vía de escritura del dominio (design D4).

Cada operación pública:
- corre en una transacción atómica con la escritura del dominio habilitada;
- bloquea la fila del equipo que modifica (`SELECT ... FOR UPDATE`);
- registra exactamente un evento; si no, falla y se revierte.
"""

import functools
import re
from contextvars import ContextVar
from datetime import date

from django.db import IntegrityError, models, transaction
from django.utils import timezone

from apps.historial.models import (
    REGEX_TICKET,
    Evento,
    FormaCorreccion,
    SubtipoCiclo,
    SubtipoIntervencion,
    TipoActor,
    TipoEvento,
)
from apps.inventario.models import (
    Asignacion,
    Equipo,
    EstadoCiclo,
    EstadoIdentidad,
    IdentificadorObservado,
    TipoCierre,
    TipoEquipo,
    TipoIdentificador,
    ValorIdentificadorInvalido,
    normalizar_identificador,
)
from apps.organizacion.models import Empresa, Persona, VinculoPersonaEmpresa

from . import consultas
from .actores import Actor
from .consultas import SISTEMA
from .errores import OperacionSinEvento, ReglaDeDominio
from .escritura import habilitar_escritura
from .etiquetas import siguiente_etiqueta
from .vigencia import (
    esta_anulado,
    eventos_de_ciclo,
    fecha_vigente,
    ultima_rectificacion,
    valores_vigentes,
)

__all__ = [
    "Actor",
    "crear_empresa",
    "actualizar_empresa",
    "crear_persona",
    "actualizar_persona",
    "vincular",
    "desvincular",
    "dar_de_alta",
    "actualizar_equipo",
    "cambiar_identificadores",
    "registrar_cambio_placa",
    "cambiar_estado_identidad",
    "marcar_preparado",
    "dar_de_baja",
    "reingresar",
    "registrar_intervencion",
    "registrar_comentario",
    "asignar",
    "registrar_devolucion",
    "corregir",
]

OPERACIONES = [nombre for nombre in __all__ if nombre != "Actor"]

_eventos_de_la_operacion: ContextVar[list | None] = ContextVar(
    "eventos_de_la_operacion", default=None
)
_CALCULAR = object()


# --- Infraestructura ----------------------------------------------------------------


def operacion(func):
    @functools.wraps(func)
    def envoltura(*args, **kwargs):
        if _eventos_de_la_operacion.get() is not None:
            raise RuntimeError("Las operaciones del dominio no se anidan.")
        registrados: list[Evento] = []
        token = _eventos_de_la_operacion.set(registrados)
        try:
            with transaction.atomic(), habilitar_escritura():
                resultado = func(*args, **kwargs)
                if len(registrados) != 1:
                    raise OperacionSinEvento(
                        f"{func.__name__} registró {len(registrados)} eventos; "
                        "debe registrar exactamente uno."
                    )
        finally:
            _eventos_de_la_operacion.reset(token)
        return resultado

    envoltura.es_operacion = True
    return envoltura


def hoy() -> date:
    """Hoy en hora de Santiago (TIME_ZONE del proyecto)."""
    return timezone.localdate()


def registrar_evento(
    tipo,
    *,
    actor: Actor,
    fecha_efectiva: date,
    equipo=None,
    persona=None,
    empresa=_CALCULAR,
    subtipo="",
    ticket=None,
    motivo="",
    corrige=None,
    forma_correccion=None,
    datos=None,
    **relaciones,
) -> Evento:
    registrados = _eventos_de_la_operacion.get()
    if registrados is None:
        raise RuntimeError("Los eventos solo se registran dentro de una operación.")
    actor.validar()
    if empresa is _CALCULAR:
        empresa = empresa_atribuida_de_equipo(equipo) if equipo is not None else None
    evento = Evento(
        tipo=tipo,
        subtipo=subtipo,
        fecha_efectiva=fecha_efectiva,
        actor_tipo=actor.tipo,
        actor_usuario=actor.usuario,
        actor_detalle=actor.detalle,
        equipo=equipo,
        persona=persona,
        empresa=empresa,
        ticket=ticket,
        motivo=motivo,
        corrige=corrige,
        forma_correccion=forma_correccion,
        datos=datos or {},
        **relaciones,
    )
    evento.save()
    registrados.append(evento)
    return evento


def _guardar(obj) -> None:
    try:
        with transaction.atomic():
            obj.save()
    except IntegrityError as error:
        raise ReglaDeDominio(f"El registro viola una restricción: {error}") from error


def _bloquear(equipo) -> Equipo:
    return consultas.equipos(SISTEMA).select_for_update().get(pk=equipo.pk)


def _validar_ticket(ticket, *, obligatorio=False) -> str | None:
    ticket = (ticket or "").strip() or None
    if ticket is None:
        if obligatorio:
            raise ReglaDeDominio("Esta operación exige la clave del ticket de Jira.")
        return None
    if not re.fullmatch(REGEX_TICKET, ticket):
        raise ReglaDeDominio(f"La clave de ticket {ticket!r} no tiene formato PROYECTO-123.")
    return ticket


def _fecha_alta(equipo) -> date | None:
    alta = consultas.eventos(SISTEMA).filter(equipo=equipo, tipo=TipoEvento.ALTA).first()
    return alta.fecha_efectiva if alta else None


def _validar_fecha(fecha, equipo=None, *, ciclo=False) -> None:
    if not isinstance(fecha, date):
        raise ReglaDeDominio("La fecha efectiva es obligatoria.")
    if fecha > hoy():
        raise ReglaDeDominio("La fecha efectiva no puede ser posterior a hoy.")
    if equipo is None:
        return
    alta = _fecha_alta(equipo)
    if alta is not None and fecha < alta:
        raise ReglaDeDominio(f"La fecha efectiva no puede ser anterior al alta ({alta}).")
    if ciclo:
        anteriores = eventos_de_ciclo(equipo)
        if anteriores and fecha < fecha_vigente(anteriores[-1]):
            raise ReglaDeDominio(
                "La fecha efectiva no puede ser anterior al último cambio de ciclo de vida "
                f"({fecha_vigente(anteriores[-1])})."
            )


def asignacion_abierta(equipo) -> Asignacion | None:
    """Asignación abierta y no anulada del equipo, bloqueada para modificarla."""
    return (
        consultas.asignaciones(SISTEMA)
        .select_for_update()
        .filter(equipo=equipo, termino__isnull=True, anulada=False)
        .first()
    )


def empresa_atribuida_de_equipo(equipo):
    """Empresa de uso de la asignación abierta; si no hay, la propietaria (D8)."""
    abierta = asignacion_abierta(equipo)
    if abierta is not None:
        return abierta.empresa_uso
    return equipo.empresa_propietaria


def _serializar(valor):
    if isinstance(valor, models.Model):
        return str(valor.pk) if not isinstance(valor.pk, int) else valor.pk
    if isinstance(valor, date):
        return valor.isoformat()
    return valor


def _valor_campo(obj, nombre):
    campo = obj._meta.get_field(nombre)
    if campo.is_relation:
        return getattr(obj, campo.attname)
    return _serializar(getattr(obj, nombre))


def _asignar_campo(obj, nombre, valor):
    campo = obj._meta.get_field(nombre)
    if campo.is_relation:
        setattr(obj, campo.attname, _serializar(valor))
    elif isinstance(campo, models.DateField) and isinstance(valor, str):
        setattr(obj, nombre, date.fromisoformat(valor))
    else:
        setattr(obj, nombre, valor)


def _aplicar_cambios(obj, cambios: dict, permitidos: set) -> tuple[dict, dict]:
    desconocidos = set(cambios) - permitidos
    if desconocidos:
        raise ReglaDeDominio(f"Campos no modificables: {', '.join(sorted(desconocidos))}.")
    antes = {nombre: _valor_campo(obj, nombre) for nombre in cambios}
    for nombre, valor in cambios.items():
        _asignar_campo(obj, nombre, valor)
    return antes, {}


def _diferencias(obj, antes: dict) -> tuple[dict, dict]:
    despues = {nombre: _valor_campo(obj, nombre) for nombre in antes}
    cambiados = [nombre for nombre in antes if antes[nombre] != despues[nombre]]
    if not cambiados:
        raise ReglaDeDominio("No hay cambios que registrar.")
    return (
        {nombre: antes[nombre] for nombre in cambiados},
        {nombre: despues[nombre] for nombre in cambiados},
    )


# --- Empresas, personas y vínculos ------------------------------------------------


@operacion
def crear_empresa(*, nombre: str, codigo: str, actor: Actor) -> Empresa:
    empresa = Empresa(nombre=nombre.strip(), codigo=codigo.strip().upper())
    _guardar(empresa)
    registrar_evento(
        TipoEvento.ACTUALIZACION_DATOS,
        actor=actor,
        fecha_efectiva=hoy(),
        empresa=empresa,
        datos={
            "entidad": "empresa",
            "id": empresa.pk,
            "antes": {},
            "despues": {"nombre": empresa.nombre, "codigo": empresa.codigo},
        },
    )
    return empresa


@operacion
def actualizar_empresa(empresa: Empresa, *, cambios: dict, actor: Actor) -> Empresa:
    empresa = consultas.empresas(SISTEMA).select_for_update().get(pk=empresa.pk)
    antes, _ = _aplicar_cambios(empresa, cambios, {"nombre", "codigo"})
    _guardar(empresa)
    antes, despues = _diferencias(empresa, antes)
    registrar_evento(
        TipoEvento.ACTUALIZACION_DATOS,
        actor=actor,
        fecha_efectiva=hoy(),
        empresa=empresa,
        datos={"entidad": "empresa", "id": empresa.pk, "antes": antes, "despues": despues},
    )
    return empresa


@operacion
def crear_persona(
    *, nombre_completo: str, actor: Actor, correo: str | None = None, rut: str | None = None
) -> Persona:
    persona = Persona(nombre_completo=nombre_completo.strip(), correo=correo, rut=rut)
    _guardar(persona)
    registrar_evento(
        TipoEvento.ACTUALIZACION_DATOS,
        actor=actor,
        fecha_efectiva=hoy(),
        persona=persona,
        empresa=None,
        datos={
            "entidad": "persona",
            "id": persona.pk,
            "antes": {},
            "despues": {
                "nombre_completo": persona.nombre_completo,
                "correo": persona.correo,
                "rut": persona.rut,
            },
        },
    )
    return persona


@operacion
def actualizar_persona(persona: Persona, *, cambios: dict, actor: Actor) -> Persona:
    persona = consultas.personas(SISTEMA).select_for_update().get(pk=persona.pk)
    antes, _ = _aplicar_cambios(persona, cambios, {"nombre_completo", "correo", "rut"})
    _guardar(persona)
    antes, despues = _diferencias(persona, antes)
    registrar_evento(
        TipoEvento.ACTUALIZACION_DATOS,
        actor=actor,
        fecha_efectiva=hoy(),
        persona=persona,
        empresa=None,
        datos={"entidad": "persona", "id": persona.pk, "antes": antes, "despues": despues},
    )
    return persona


@operacion
def vincular(
    persona: Persona, empresa: Empresa, *, actor: Actor, fecha_efectiva: date | None = None
) -> VinculoPersonaEmpresa:
    fecha = fecha_efectiva or hoy()
    _validar_fecha(fecha)
    if consultas.vinculos(SISTEMA).filter(persona=persona, empresa=empresa).exists():
        raise ReglaDeDominio(f"{persona} ya está vinculada a {empresa.codigo}.")
    vinculo = VinculoPersonaEmpresa(persona=persona, empresa=empresa)
    _guardar(vinculo)
    registrar_evento(
        TipoEvento.CAMBIO_VINCULO,
        actor=actor,
        fecha_efectiva=fecha,
        persona=persona,
        empresa=empresa,
        datos={"operacion": "agregar"},
    )
    return vinculo


@operacion
def desvincular(
    persona: Persona, empresa: Empresa, *, actor: Actor, fecha_efectiva: date | None = None
) -> None:
    fecha = fecha_efectiva or hoy()
    _validar_fecha(fecha)
    eliminados, _ = consultas.vinculos(SISTEMA).filter(persona=persona, empresa=empresa).delete()
    if not eliminados:
        raise ReglaDeDominio(f"{persona} no está vinculada a {empresa.codigo}.")
    registrar_evento(
        TipoEvento.CAMBIO_VINCULO,
        actor=actor,
        fecha_efectiva=fecha,
        persona=persona,
        empresa=empresa,
        datos={"operacion": "quitar"},
    )


# --- Equipos e identificadores ----------------------------------------------------


def _validar_datos_equipo(equipo: Equipo) -> None:
    if equipo.tipo not in TipoEquipo.values:
        raise ReglaDeDominio(f"Tipo de equipo desconocido: {equipo.tipo!r}.")
    if not (equipo.marca or "").strip() or not (equipo.modelo or "").strip():
        raise ReglaDeDominio("Marca y modelo son obligatorios.")
    if equipo.fecha_compra and equipo.fin_garantia and equipo.fin_garantia < equipo.fecha_compra:
        raise ReglaDeDominio("El fin de garantía no puede ser anterior a la fecha de compra.")


def _cerrar_identificador(ident: IdentificadorObservado, hasta: date) -> None:
    if hasta < ident.desde:
        raise ReglaDeDominio(f"No se puede cerrar {ident} antes de su inicio ({ident.desde}).")
    ident.hasta = hasta
    ident.save()


def _abrir_identificador(equipo, tipo, valor, desde) -> tuple[IdentificadorObservado, list]:
    try:
        normalizado = normalizar_identificador(tipo, valor)
    except ValorIdentificadorInvalido as error:
        raise ReglaDeDominio(str(error)) from error
    vigentes = list(consultas.identificadores(SISTEMA).filter(equipo=equipo, tipo=tipo, hasta=None))
    if any(ident.valor == normalizado for ident in vigentes):
        raise ReglaDeDominio(f"{normalizado} ya está vigente en este equipo.")
    cerrados = []
    if tipo != TipoIdentificador.MAC:
        for ident in vigentes:
            _cerrar_identificador(ident, desde)
            cerrados.append(ident.pk)
    nuevo = IdentificadorObservado(equipo=equipo, tipo=tipo, valor_original=valor, desde=desde)
    _guardar(nuevo)
    return nuevo, cerrados


@operacion
def dar_de_alta(
    *,
    tipo: str,
    marca: str,
    modelo: str,
    fecha_efectiva: date,
    actor: Actor,
    fecha_compra: date | None = None,
    fin_garantia: date | None = None,
    empresa_propietaria: Empresa | None = None,
    identificadores=(),
) -> Equipo:
    _validar_fecha(fecha_efectiva)
    equipo = Equipo(
        etiqueta=siguiente_etiqueta(),
        tipo=tipo,
        marca=(marca or "").strip(),
        modelo=(modelo or "").strip(),
        fecha_compra=fecha_compra,
        fin_garantia=fin_garantia,
        empresa_propietaria=empresa_propietaria,
    )
    _validar_datos_equipo(equipo)
    _guardar(equipo)
    abiertos = [
        _abrir_identificador(equipo, tipo_ident, valor, fecha_efectiva)[0].pk
        for tipo_ident, valor in identificadores
    ]
    registrar_evento(
        TipoEvento.ALTA,
        actor=actor,
        fecha_efectiva=fecha_efectiva,
        equipo=equipo,
        datos={
            "etiqueta": equipo.etiqueta,
            "tipo": equipo.tipo,
            "marca": equipo.marca,
            "modelo": equipo.modelo,
            "identificadores_abiertos": abiertos,
        },
    )
    return equipo


CAMPOS_EQUIPO = {"tipo", "marca", "modelo", "fecha_compra", "fin_garantia", "empresa_propietaria"}


@operacion
def actualizar_equipo(equipo: Equipo, *, cambios: dict, fecha_efectiva: date, actor: Actor):
    equipo = _bloquear(equipo)
    _validar_fecha(fecha_efectiva, equipo)
    antes, _ = _aplicar_cambios(equipo, cambios, CAMPOS_EQUIPO)
    _validar_datos_equipo(equipo)
    _guardar(equipo)
    antes, despues = _diferencias(equipo, antes)
    registrar_evento(
        TipoEvento.ACTUALIZACION_DATOS,
        actor=actor,
        fecha_efectiva=fecha_efectiva,
        equipo=equipo,
        datos={"entidad": "equipo", "id": str(equipo.pk), "antes": antes, "despues": despues},
    )
    return equipo


def _cambiar_identificadores(equipo, fecha, abrir, cerrar) -> tuple[list, list]:
    abiertos, cerrados = [], []
    for ident_id in cerrar:
        ident = (
            consultas.identificadores(SISTEMA)
            .filter(equipo=equipo, pk=ident_id, hasta=None)
            .first()
        )
        if ident is None:
            raise ReglaDeDominio(f"El identificador {ident_id} no está vigente en este equipo.")
        _cerrar_identificador(ident, fecha)
        cerrados.append(ident.pk)
    for tipo, valor in abrir:
        nuevo, cerrados_por_reemplazo = _abrir_identificador(equipo, tipo, valor, fecha)
        abiertos.append(nuevo.pk)
        cerrados.extend(cerrados_por_reemplazo)
    if not abiertos and not cerrados:
        raise ReglaDeDominio("No hay identificadores que abrir ni cerrar.")
    return abiertos, cerrados


@operacion
def cambiar_identificadores(
    equipo: Equipo, *, fecha_efectiva: date, actor: Actor, abrir=(), cerrar=()
) -> Equipo:
    equipo = _bloquear(equipo)
    _validar_fecha(fecha_efectiva, equipo)
    abiertos, cerrados = _cambiar_identificadores(equipo, fecha_efectiva, abrir, cerrar)
    registrar_evento(
        TipoEvento.CAMBIO_IDENTIFICADOR,
        actor=actor,
        fecha_efectiva=fecha_efectiva,
        equipo=equipo,
        datos={"abiertos": abiertos, "cerrados": cerrados},
    )
    return equipo


@operacion
def registrar_cambio_placa(
    equipo: Equipo,
    *,
    fecha_efectiva: date,
    actor: Actor,
    bios_uuid: str | None = None,
    serial: str | None = None,
    ticket: str | None = None,
) -> Equipo:
    if actor.tipo != TipoActor.USUARIO:
        raise ReglaDeDominio("Solo un usuario puede registrar un cambio de placa.")
    abrir = [
        (tipo, valor)
        for tipo, valor in (
            (TipoIdentificador.BIOS_UUID, bios_uuid),
            (TipoIdentificador.SERIAL, serial),
        )
        if valor
    ]
    if not abrir:
        raise ReglaDeDominio("Un cambio de placa debe indicar un nuevo UUID de BIOS o serial.")
    ticket = _validar_ticket(ticket)
    equipo = _bloquear(equipo)
    _validar_fecha(fecha_efectiva, equipo)
    abiertos, cerrados = _cambiar_identificadores(equipo, fecha_efectiva, abrir, ())
    registrar_evento(
        TipoEvento.CAMBIO_PLACA,
        actor=actor,
        fecha_efectiva=fecha_efectiva,
        equipo=equipo,
        ticket=ticket,
        datos={"abiertos": abiertos, "cerrados": cerrados},
    )
    return equipo


@operacion
def cambiar_estado_identidad(
    equipo: Equipo, *, estado: str, motivo: str, fecha_efectiva: date, actor: Actor
) -> Equipo:
    if not (motivo or "").strip():
        raise ReglaDeDominio("El cambio de estado de identidad exige un motivo.")
    if estado not in EstadoIdentidad.values:
        raise ReglaDeDominio(f"Estado de identidad desconocido: {estado!r}.")
    equipo = _bloquear(equipo)
    _validar_fecha(fecha_efectiva, equipo)
    anterior = equipo.estado_identidad
    if anterior == estado:
        raise ReglaDeDominio(f"El equipo ya está en estado {estado}.")
    equipo.estado_identidad = estado
    equipo.save()
    registrar_evento(
        TipoEvento.CAMBIO_ESTADO_IDENTIDAD,
        actor=actor,
        fecha_efectiva=fecha_efectiva,
        equipo=equipo,
        motivo=motivo.strip(),
        datos={"anterior": anterior, "nuevo": estado},
    )
    return equipo


# --- Ciclo de vida ----------------------------------------------------------------


def _cambio_de_ciclo(
    equipo, *, subtipo, estado_nuevo, fecha, actor, ticket, empresa=_CALCULAR, **datos
):
    previo = equipo.estado_ciclo
    equipo.estado_ciclo = estado_nuevo
    equipo.save()
    registrar_evento(
        TipoEvento.CAMBIO_CICLO,
        actor=actor,
        fecha_efectiva=fecha,
        equipo=equipo,
        empresa=empresa,
        subtipo=subtipo,
        ticket=ticket,
        datos={"estado_previo": previo, **datos},
    )


@operacion
def marcar_preparado(equipo: Equipo, *, fecha_efectiva: date, actor: Actor) -> Equipo:
    equipo = _bloquear(equipo)
    if equipo.estado_ciclo != EstadoCiclo.DEVUELTO:
        raise ReglaDeDominio("Solo un equipo devuelto se marca como preparado.")
    _validar_fecha(fecha_efectiva, equipo, ciclo=True)
    _cambio_de_ciclo(
        equipo,
        subtipo=SubtipoCiclo.PREPARADO,
        estado_nuevo=EstadoCiclo.EN_STOCK,
        fecha=fecha_efectiva,
        actor=actor,
        ticket=None,
    )
    return equipo


def _cerrar_asignacion(asignacion: Asignacion, termino: date, tipo_cierre: str) -> None:
    if termino < asignacion.inicio:
        raise ReglaDeDominio(
            f"El término no puede ser anterior al inicio de la asignación ({asignacion.inicio})."
        )
    asignacion.termino = termino
    asignacion.tipo_cierre = tipo_cierre
    _guardar(asignacion)


def _cerrar_asignacion_por_baja(equipo, fecha) -> int | None:
    abierta = asignacion_abierta(equipo)
    if abierta is None:
        return None
    _cerrar_asignacion(abierta, fecha, TipoCierre.BAJA)
    return abierta.pk


@operacion
def dar_de_baja(equipo: Equipo, *, ticket: str, fecha_efectiva: date, actor: Actor) -> Equipo:
    ticket = _validar_ticket(ticket, obligatorio=True)
    equipo = _bloquear(equipo)
    if equipo.estado_ciclo == EstadoCiclo.DE_BAJA:
        raise ReglaDeDominio("El equipo ya está de baja.")
    _validar_fecha(fecha_efectiva, equipo, ciclo=True)
    empresa = empresa_atribuida_de_equipo(equipo)
    asignacion_cerrada = None
    if equipo.estado_ciclo == EstadoCiclo.ASIGNADO:
        asignacion_cerrada = _cerrar_asignacion_por_baja(equipo, fecha_efectiva)
    _cambio_de_ciclo(
        equipo,
        subtipo=SubtipoCiclo.BAJA,
        estado_nuevo=EstadoCiclo.DE_BAJA,
        fecha=fecha_efectiva,
        actor=actor,
        ticket=ticket,
        empresa=empresa,
        asignacion_cerrada=asignacion_cerrada,
    )
    return equipo


@operacion
def reingresar(equipo: Equipo, *, ticket: str, fecha_efectiva: date, actor: Actor) -> Equipo:
    ticket = _validar_ticket(ticket, obligatorio=True)
    equipo = _bloquear(equipo)
    if equipo.estado_ciclo != EstadoCiclo.DE_BAJA:
        raise ReglaDeDominio("Solo un equipo de baja se reingresa.")
    _validar_fecha(fecha_efectiva, equipo, ciclo=True)
    _cambio_de_ciclo(
        equipo,
        subtipo=SubtipoCiclo.REINGRESO,
        estado_nuevo=EstadoCiclo.EN_STOCK,
        fecha=fecha_efectiva,
        actor=actor,
        ticket=ticket,
    )
    return equipo


# --- Asignaciones -----------------------------------------------------------------


def _validar_empresa_de_uso(persona_id, empresa_id) -> None:
    if (
        not consultas.vinculos(SISTEMA)
        .filter(persona_id=persona_id, empresa_id=empresa_id)
        .exists()
    ):
        raise ReglaDeDominio("La persona no está vinculada a la empresa de uso indicada.")


@operacion
def asignar(
    equipo: Equipo,
    persona: Persona,
    empresa_uso: Empresa,
    *,
    fecha_efectiva: date,
    actor: Actor,
    ticket: str | None = None,
) -> Asignacion:
    """Entrega física del equipo a una persona, desde cualquier estado.

    Si el equipo sigue asignado a otra persona, esa asignación se cierra con término
    inferido en la fecha de la nueva. Desde `de baja` se exige ticket (recuperación).
    """
    ticket = _validar_ticket(ticket)
    equipo = _bloquear(equipo)
    if equipo.estado_ciclo == EstadoCiclo.DE_BAJA and ticket is None:
        raise ReglaDeDominio("Recuperar un equipo de baja exige la clave del ticket de Jira.")
    _validar_empresa_de_uso(persona.pk, empresa_uso.pk)
    _validar_fecha(fecha_efectiva, equipo, ciclo=True)
    previo = equipo.estado_ciclo
    cerrada = asignacion_abierta(equipo)
    if cerrada is not None:
        if fecha_efectiva < cerrada.inicio:
            raise ReglaDeDominio(
                f"La nueva asignación no puede empezar antes que la abierta ({cerrada.inicio})."
            )
        _cerrar_asignacion(cerrada, fecha_efectiva, TipoCierre.INFERIDO)
    nueva = Asignacion(
        equipo=equipo,
        persona=persona,
        empresa_uso=empresa_uso,
        inicio=fecha_efectiva,
        ticket=ticket,
    )
    _guardar(nueva)
    equipo.estado_ciclo = EstadoCiclo.ASIGNADO
    equipo.save()
    registrar_evento(
        TipoEvento.ASIGNACION,
        actor=actor,
        fecha_efectiva=fecha_efectiva,
        equipo=equipo,
        persona=persona,
        empresa=empresa_uso,
        ticket=ticket,
        asignacion=nueva,
        datos={
            "estado_previo": previo,
            "asignacion_cerrada": cerrada.pk if cerrada is not None else None,
        },
    )
    return nueva


@operacion
def registrar_devolucion(equipo: Equipo, *, fecha_efectiva: date, actor: Actor) -> Asignacion:
    equipo = _bloquear(equipo)
    abierta = asignacion_abierta(equipo)
    if equipo.estado_ciclo != EstadoCiclo.ASIGNADO or abierta is None:
        raise ReglaDeDominio("Solo se registra la devolución de un equipo asignado.")
    _validar_fecha(fecha_efectiva, equipo, ciclo=True)
    _cerrar_asignacion(abierta, fecha_efectiva, TipoCierre.DEVOLUCION)
    equipo.estado_ciclo = EstadoCiclo.DEVUELTO
    equipo.save()
    registrar_evento(
        TipoEvento.DEVOLUCION,
        actor=actor,
        fecha_efectiva=fecha_efectiva,
        equipo=equipo,
        persona=abierta.persona,
        empresa=abierta.empresa_uso,
        asignacion=abierta,
        datos={"estado_previo": EstadoCiclo.ASIGNADO},
    )
    return abierta


# --- Intervenciones y comentarios ---------------------------------------------------


def _validar_intervencion(subtipo, descripcion):
    if subtipo not in SubtipoIntervencion.values:
        raise ReglaDeDominio(f"Subtipo de intervención desconocido: {subtipo!r}.")
    if subtipo == SubtipoIntervencion.OTRO and not (descripcion or "").strip():
        raise ReglaDeDominio("Una intervención de subtipo 'otro' exige descripción.")


@operacion
def registrar_intervencion(
    equipo: Equipo,
    *,
    subtipo: str,
    fecha_efectiva: date,
    actor: Actor,
    descripcion: str = "",
    ticket: str | None = None,
) -> Evento:
    _validar_intervencion(subtipo, descripcion)
    ticket = _validar_ticket(ticket)
    equipo = _bloquear(equipo)
    if equipo.estado_ciclo == EstadoCiclo.DE_BAJA:
        raise ReglaDeDominio(
            "No se registran intervenciones sobre un equipo de baja; usa un comentario."
        )
    _validar_fecha(fecha_efectiva, equipo)
    return registrar_evento(
        TipoEvento.INTERVENCION,
        actor=actor,
        fecha_efectiva=fecha_efectiva,
        equipo=equipo,
        subtipo=subtipo,
        ticket=ticket,
        datos={"descripcion": (descripcion or "").strip()},
    )


@operacion
def registrar_comentario(
    equipo: Equipo, *, texto: str, fecha_efectiva: date, actor: Actor, ticket: str | None = None
) -> Evento:
    if not (texto or "").strip():
        raise ReglaDeDominio("El comentario no puede estar vacío.")
    ticket = _validar_ticket(ticket)
    equipo = _bloquear(equipo)
    _validar_fecha(fecha_efectiva, equipo)
    return registrar_evento(
        TipoEvento.COMENTARIO,
        actor=actor,
        fecha_efectiva=fecha_efectiva,
        equipo=equipo,
        ticket=ticket,
        datos={"texto": texto.strip()},
    )


# --- Correcciones ---------------------------------------------------------------------


def _solo_anulacion(forma):
    if forma != FormaCorreccion.ANULACION:
        raise ReglaDeDominio("Este tipo de evento solo admite anulación.")


def _rectificacion(original, valores: dict, permitidos: set) -> dict:
    if not valores:
        raise ReglaDeDominio("Una rectificación debe indicar los valores correctos.")
    desconocidos = set(valores) - permitidos
    if desconocidos:
        raise ReglaDeDominio(f"No se pueden rectificar: {', '.join(sorted(desconocidos))}.")
    previa = ultima_rectificacion(original)
    acumulados = dict(previa.datos.get("valores", {})) if previa else {}
    acumulados.update({clave: _serializar(valor) for clave, valor in valores.items()})
    return {"valores": acumulados}


def _validar_fecha_en_ciclo(original, nueva: date) -> None:
    _validar_fecha(nueva, original.equipo)
    ciclo = eventos_de_ciclo(original.equipo)
    indice = next(i for i, ev in enumerate(ciclo) if ev.pk == original.pk)
    if indice > 0 and nueva < fecha_vigente(ciclo[indice - 1]):
        raise ReglaDeDominio("La nueva fecha queda antes del cambio de ciclo anterior.")
    if indice + 1 < len(ciclo) and nueva > fecha_vigente(ciclo[indice + 1]):
        raise ReglaDeDominio("La nueva fecha queda después del cambio de ciclo siguiente.")


def _es_ultimo_de_ciclo(original) -> bool:
    ciclo = eventos_de_ciclo(original.equipo)
    return bool(ciclo) and ciclo[-1].pk == original.pk


def _corregir_actualizacion(original, forma, valores):
    _solo_anulacion(forma)
    datos = original.datos
    if not datos.get("antes"):
        raise ReglaDeDominio(
            "El registro inicial no se anula; corrige sus datos con otra actualización."
        )
    consulta = {
        "empresa": consultas.empresas,
        "persona": consultas.personas,
        "equipo": consultas.equipos,
    }[datos["entidad"]]
    obj = consulta(SISTEMA).select_for_update().get(pk=datos["id"])
    actuales = {nombre: _valor_campo(obj, nombre) for nombre in datos["despues"]}
    if actuales != datos["despues"]:
        raise ReglaDeDominio(
            "Los valores cambiaron después de este evento; anula primero los posteriores."
        )
    for nombre, valor in datos["antes"].items():
        _asignar_campo(obj, nombre, valor)
    _guardar(obj)
    return {}


def _corregir_estado_identidad(original, forma, valores):
    _solo_anulacion(forma)
    equipo = original.equipo
    if equipo.estado_identidad != original.datos["nuevo"]:
        raise ReglaDeDominio("El estado de identidad cambió después de este evento.")
    equipo.estado_identidad = original.datos["anterior"]
    equipo.save()
    return {}


def _corregir_vinculo(original, forma, valores):
    _solo_anulacion(forma)
    existe = consultas.vinculos(SISTEMA).filter(persona=original.persona, empresa=original.empresa)
    if original.datos["operacion"] == "agregar":
        if not existe.exists():
            raise ReglaDeDominio("El vínculo ya no existe.")
        existe.delete()
    else:
        if existe.exists():
            raise ReglaDeDominio("El vínculo ya fue restablecido.")
        _guardar(VinculoPersonaEmpresa(persona=original.persona, empresa=original.empresa))
    return {}


def _corregir_identificadores(original, forma, valores):
    _solo_anulacion(forma)
    equipo, fecha = original.equipo, hoy()
    cerrados, abiertos = [], []
    for ident in consultas.identificadores(SISTEMA).filter(pk__in=original.datos["abiertos"]):
        if ident.hasta is not None:
            raise ReglaDeDominio(f"{ident} ya fue cerrado por un evento posterior.")
        _cerrar_identificador(ident, fecha)
        cerrados.append(ident.pk)
    for ident in consultas.identificadores(SISTEMA).filter(pk__in=original.datos["cerrados"]):
        vigentes = consultas.identificadores(SISTEMA).filter(
            equipo=equipo, tipo=ident.tipo, hasta=None
        )
        if ident.tipo != TipoIdentificador.MAC and vigentes.exists():
            raise ReglaDeDominio(f"Ya hay un {ident.get_tipo_display()} vigente distinto.")
        if vigentes.filter(valor=ident.valor).exists():
            raise ReglaDeDominio(f"{ident.valor} ya está vigente.")
        nuevo = IdentificadorObservado(
            equipo=equipo, tipo=ident.tipo, valor_original=ident.valor_original, desde=fecha
        )
        _guardar(nuevo)
        abiertos.append(nuevo.pk)
    return {"abiertos": abiertos, "cerrados": cerrados}


RESULTADO_DE_CICLO = {
    SubtipoCiclo.PREPARADO: EstadoCiclo.EN_STOCK,
    SubtipoCiclo.BAJA: EstadoCiclo.DE_BAJA,
    SubtipoCiclo.REINGRESO: EstadoCiclo.EN_STOCK,
}


def _reabrir_asignacion(asignacion_id, *, tipo_cierre: str) -> Asignacion:
    asignacion = consultas.asignaciones(SISTEMA).select_for_update().get(pk=asignacion_id)
    if asignacion.anulada or asignacion.tipo_cierre != tipo_cierre:
        raise ReglaDeDominio(
            "La asignación cerrada por este evento ya cambió; no se puede reabrir."
        )
    asignacion.termino = None
    asignacion.tipo_cierre = None
    _guardar(asignacion)
    return asignacion


def _ajustar_termino(asignacion_id, nueva_fecha: date, *, tipo_cierre: str) -> None:
    asignacion = consultas.asignaciones(SISTEMA).select_for_update().get(pk=asignacion_id)
    if asignacion.tipo_cierre != tipo_cierre:
        raise ReglaDeDominio("La asignación cerrada por este evento ya cambió.")
    _cerrar_asignacion(asignacion, nueva_fecha, tipo_cierre)


def _ajustar_termino_por_baja(asignacion_id, nueva_fecha):
    _ajustar_termino(asignacion_id, nueva_fecha, tipo_cierre=TipoCierre.BAJA)


def _corregir_ciclo(original, forma, valores):
    equipo = original.equipo
    if forma == FormaCorreccion.ANULACION:
        if not _es_ultimo_de_ciclo(original):
            raise ReglaDeDominio("Solo se anula el último cambio de ciclo de vida del equipo.")
        if equipo.estado_ciclo != RESULTADO_DE_CICLO[original.subtipo]:
            raise ReglaDeDominio("El estado del equipo no coincide con este evento.")
        if original.datos.get("asignacion_cerrada"):
            _reabrir_asignacion(original.datos["asignacion_cerrada"], tipo_cierre=TipoCierre.BAJA)
        equipo.estado_ciclo = original.datos["estado_previo"]
        equipo.save()
        return {}
    resultado = _rectificacion(original, valores, {"fecha_efectiva", "ticket"})
    if "ticket" in valores:
        obligatorio = original.subtipo in (SubtipoCiclo.BAJA, SubtipoCiclo.REINGRESO)
        resultado["valores"]["ticket"] = _validar_ticket(valores["ticket"], obligatorio=obligatorio)
    if "fecha_efectiva" in valores:
        _validar_fecha_en_ciclo(original, valores["fecha_efectiva"])
        if original.datos.get("asignacion_cerrada"):
            _ajustar_termino_por_baja(
                original.datos["asignacion_cerrada"], valores["fecha_efectiva"]
            )
    return resultado


def _corregir_intervencion(original, forma, valores):
    if forma == FormaCorreccion.ANULACION:
        return {}
    resultado = _rectificacion(
        original, valores, {"subtipo", "fecha_efectiva", "descripcion", "ticket"}
    )
    vigentes = {**valores_vigentes(original), **valores}
    _validar_intervencion(vigentes["subtipo"], vigentes.get("descripcion", ""))
    if "ticket" in valores:
        resultado["valores"]["ticket"] = _validar_ticket(valores["ticket"])
    if "fecha_efectiva" in valores:
        _validar_fecha(valores["fecha_efectiva"], original.equipo)
    return resultado


def _corregir_comentario(original, forma, valores):
    if forma == FormaCorreccion.ANULACION:
        return {}
    resultado = _rectificacion(original, valores, {"texto", "fecha_efectiva", "ticket"})
    if "texto" in valores and not (valores["texto"] or "").strip():
        raise ReglaDeDominio("El comentario no puede quedar vacío.")
    if "ticket" in valores:
        resultado["valores"]["ticket"] = _validar_ticket(valores["ticket"])
    if "fecha_efectiva" in valores:
        _validar_fecha(valores["fecha_efectiva"], original.equipo)
    return resultado


def _no_corregible(original, forma, valores):
    raise ReglaDeDominio(
        "Un alta no se corrige: arregla sus datos con una actualización o retira el equipo "
        "con una baja con su ticket."
    )


def _pk(valor):
    return valor.pk if isinstance(valor, models.Model) else valor


def _corregir_asignacion(original, forma, valores):
    asignacion = consultas.asignaciones(SISTEMA).select_for_update().get(pk=original.asignacion_id)
    equipo = original.equipo
    if forma == FormaCorreccion.ANULACION:
        if asignacion.termino is not None:
            raise ReglaDeDominio(
                "La asignación ya está cerrada; anula primero el evento que la cerró."
            )
        asignacion.anulada = True
        _guardar(asignacion)
        if original.datos.get("asignacion_cerrada"):
            _reabrir_asignacion(
                original.datos["asignacion_cerrada"], tipo_cierre=TipoCierre.INFERIDO
            )
        equipo.estado_ciclo = original.datos["estado_previo"]
        equipo.save()
        return {}

    resultado = _rectificacion(
        original, valores, {"persona", "empresa_uso", "fecha_efectiva", "ticket"}
    )
    persona_id = _pk(valores.get("persona", asignacion.persona_id))
    empresa_id = _pk(valores.get("empresa_uso", asignacion.empresa_uso_id))
    if "persona" in valores or "empresa_uso" in valores:
        _validar_empresa_de_uso(persona_id, empresa_id)
    asignacion.persona_id, asignacion.empresa_uso_id = persona_id, empresa_id
    resultado["valores"].update({"persona": persona_id, "empresa_uso": empresa_id})
    if "ticket" in valores:
        asignacion.ticket = resultado["valores"]["ticket"] = _validar_ticket(valores["ticket"])
    if "fecha_efectiva" in valores:
        nueva = valores["fecha_efectiva"]
        _validar_fecha_en_ciclo(original, nueva)
        if asignacion.termino is not None and nueva > asignacion.termino:
            raise ReglaDeDominio("El inicio no puede quedar después del término de la asignación.")
        asignacion.inicio = nueva
        if original.datos.get("asignacion_cerrada"):
            # La asignación cerrada por inferencia termina donde empieza esta.
            _ajustar_termino(
                original.datos["asignacion_cerrada"], nueva, tipo_cierre=TipoCierre.INFERIDO
            )
    _guardar(asignacion)
    return resultado


def _corregir_devolucion(original, forma, valores):
    asignacion = consultas.asignaciones(SISTEMA).select_for_update().get(pk=original.asignacion_id)
    equipo = original.equipo
    if forma == FormaCorreccion.ANULACION:
        if not _es_ultimo_de_ciclo(original) or equipo.estado_ciclo != EstadoCiclo.DEVUELTO:
            raise ReglaDeDominio("Solo se anula la devolución si es el último cambio de ciclo.")
        _reabrir_asignacion(asignacion.pk, tipo_cierre=TipoCierre.DEVOLUCION)
        equipo.estado_ciclo = EstadoCiclo.ASIGNADO
        equipo.save()
        return {}
    resultado = _rectificacion(original, valores, {"fecha_efectiva"})
    _validar_fecha_en_ciclo(original, valores["fecha_efectiva"])
    _ajustar_termino(asignacion.pk, valores["fecha_efectiva"], tipo_cierre=TipoCierre.DEVOLUCION)
    return resultado


CORRECTORES = {
    TipoEvento.ALTA: _no_corregible,
    TipoEvento.ASIGNACION: _corregir_asignacion,
    TipoEvento.DEVOLUCION: _corregir_devolucion,
    TipoEvento.ACTUALIZACION_DATOS: _corregir_actualizacion,
    TipoEvento.CAMBIO_ESTADO_IDENTIDAD: _corregir_estado_identidad,
    TipoEvento.CAMBIO_VINCULO: _corregir_vinculo,
    TipoEvento.CAMBIO_IDENTIFICADOR: _corregir_identificadores,
    TipoEvento.CAMBIO_PLACA: _corregir_identificadores,
    TipoEvento.CAMBIO_CICLO: _corregir_ciclo,
    TipoEvento.INTERVENCION: _corregir_intervencion,
    TipoEvento.COMENTARIO: _corregir_comentario,
}


@operacion
def corregir(
    evento: Evento, *, forma: str, motivo: str, actor: Actor, valores: dict | None = None
) -> Evento:
    """Registra una corrección (rectificación o anulación) del evento indicado."""
    if forma not in FormaCorreccion.values:
        raise ReglaDeDominio(f"Forma de corrección desconocida: {forma!r}.")
    if not (motivo or "").strip():
        raise ReglaDeDominio("Toda corrección exige un motivo.")
    original = consultas.eventos(SISTEMA).select_for_update().get(pk=evento.pk)
    if original.tipo == TipoEvento.CORRECCION:
        raise ReglaDeDominio("Una corrección no se corrige; corrige el evento original.")
    if esta_anulado(original):
        raise ReglaDeDominio("El evento ya está anulado.")
    if original.equipo_id is not None:
        original.equipo = _bloquear(original.equipo)
    datos = CORRECTORES[original.tipo](original, forma, valores or {})
    return registrar_evento(
        TipoEvento.CORRECCION,
        actor=actor,
        fecha_efectiva=hoy(),
        equipo=original.equipo,
        persona=original.persona,
        empresa=original.empresa,
        asignacion_id=original.asignacion_id,
        corrige=original,
        forma_correccion=forma,
        motivo=motivo.strip(),
        datos=datos,
    )
