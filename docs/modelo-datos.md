# Modelo de datos

Referencia de las tablas del dominio y del contenido de `datos` en cada tipo de evento. Con este documento, un volcado de la base (ver [`operacion.md`](operacion.md)) o un CSV por tabla bastan para reconstruir el historial sin el código de la aplicación.

Convenciones:
- Las **fechas efectivas** son `date`: el día en que ocurrió el hecho, declarado por quien lo registra.
- Las **fechas de registro** son `timestamptz` y las pone la base.
- En `datos`, los ids de equipo son UUID en texto, los demás ids son enteros y las fechas van en ISO (`2026-03-02`).

## Organización

### `organizacion_empresa`

| Columna | Tipo | Notas |
|---|---|---|
| `id` | bigint | |
| `nombre` | texto | único, no vacío |
| `codigo` | texto | único, no vacío, en mayúsculas |

### `organizacion_persona`

Las personas reciben equipos. No son usuarios del sistema.

| Columna | Tipo | Notas |
|---|---|---|
| `id` | bigint | |
| `nombre_completo` | texto | no vacío |
| `correo` | texto, nulo | único si existe; en minúsculas |
| `rut` | texto, nulo | único si existe; sin puntos y con la K en mayúscula |

### Datos iniciales

La migración `organizacion.0002_datos_iniciales` crea, una sola vez:
- la empresa `DESCONOCIDA` (nombre y código);
- la persona `Desconocido`, vinculada a `DESCONOCIDA`.

Sirven para asignar equipos cuyo usuario o empresa reales no se conocen. Sus tres eventos (creación de la empresa, creación de la persona y vínculo) tienen `actor_tipo = sistema` y `actor_detalle = 'datos iniciales (organizacion.0002)'`. En el código se referencian con `CODIGO_EMPRESA_DESCONOCIDA` y `NOMBRE_PERSONA_DESCONOCIDA` de `organizacion.models`.

### `organizacion_vinculopersonaempresa`

Vínculo muchos a muchos sin vigencia: existe o no existe. Su historia está en los eventos `cambio_vinculo`.

| Columna | Tipo | Notas |
|---|---|---|
| `persona_id`, `empresa_id` | FK | únicos juntos |

## Inventario

### `inventario_equipo`

| Columna | Tipo | Notas |
|---|---|---|
| `id` | uuid | identidad interna, inmutable |
| `etiqueta` | texto | `INV-` y 6 o más dígitos, única; sale de la secuencia `inventario_etiqueta_seq` |
| `tipo` | texto | `notebook`, `escritorio`, `all-in-one`, `monitor`, `impresora`, `otro` |
| `marca`, `modelo` | texto | |
| `fecha_compra`, `fin_garantia` | date, nulos | `fin_garantia >= fecha_compra` |
| `empresa_propietaria_id` | FK, nulo | informativo |
| `estado_ciclo` | texto | `en_stock`, `asignado`, `devuelto`, `de_baja` |
| `estado_identidad` | texto | `ok`, `pendiente`, `duplicado` |

### `inventario_identificadorobservado`

Datos observados del equipo. No son su identidad.

| Columna | Tipo | Notas |
|---|---|---|
| `equipo_id` | FK | |
| `tipo` | texto | `bios_uuid`, `serial`, `mac`, `hostname` |
| `valor` | texto | forma canónica: UUID en minúsculas, MAC como `AA:BB:CC:DD:EE:FF`, serial en mayúsculas, hostname en minúsculas |
| `valor_original` | texto | tal como se observó |
| `desde`, `hasta` | date | `hasta` nulo significa vigente |

Por equipo hay como máximo un `bios_uuid`, un `serial` y un `hostname` vigentes; las MAC vigentes pueden ser varias. El mismo valor puede estar vigente en dos equipos.

### `inventario_asignacion`

Entrega física de un equipo a una persona. Las asignaciones no se borran.

| Columna | Tipo | Notas |
|---|---|---|
| `equipo_id`, `persona_id` | FK | |
| `empresa_uso_id` | FK | copia de la empresa de uso al crear la asignación; no depende del vínculo actual |
| `inicio` | date | día de la entrega |
| `termino` | date, nulo | nulo mientras está abierta |
| `tipo_cierre` | texto, nulo | `devolucion`, `inferido` (se asignó a otra persona sin devolución registrada) o `baja`; nulo solo si está abierta |
| `anulada` | booleano | anulada por corrección; no cuenta para la superposición |
| `ticket` | texto, nulo | clave de Jira |

Una restricción de exclusión (`btree_gist`) impide que dos asignaciones no anuladas del mismo equipo se superpongan, tomando cada período como `[inicio, termino)`. Una asignación que termina un día y otra que empieza ese mismo día no chocan.

## Historial: `historial_evento`

La tabla es inmutable: un trigger rechaza `UPDATE`, `DELETE` y `TRUNCATE`.

| Columna | Tipo | Notas |
|---|---|---|
| `id` | bigint | orden de registro |
| `tipo`, `subtipo` | texto | ver la tabla de tipos |
| `fecha_efectiva` | date | |
| `fecha_registro` | timestamptz | la pone la base |
| `actor_tipo` | texto | `usuario`, `agente`, `sistema` |
| `actor_usuario_id` | FK, nulo | obligatorio si `actor_tipo = usuario` |
| `actor_detalle` | texto | obligatorio si el actor no es un usuario (por ejemplo, archivo y fila importados) |
| `equipo_id`, `persona_id`, `empresa_id` | FK, nulos | `empresa_id` es la empresa atribuida, copiada al registrar el evento |
| `asignacion_id` | FK, nulo | en asignaciones, devoluciones y sus correcciones |
| `ticket` | texto, nulo | clave de Jira (`PROYECTO-123`); no es FK |
| `motivo` | texto | obligatorio en correcciones y en cambios de estado de identidad |
| `corrige_id`, `forma_correccion` | FK, texto | solo en correcciones; `forma_correccion` es `rectificacion` o `anulacion` |
| `datos` | jsonb | según el tipo |

### Contenido de `datos` por tipo

| Tipo | `subtipo` | `datos` |
|---|---|---|
| `alta` | — | `etiqueta`, `tipo`, `marca`, `modelo`, `identificadores_abiertos` (ids) |
| `actualizacion_datos` | — | `entidad` (`equipo`, `persona` o `empresa`), `id`, `antes` y `despues` (solo los campos que cambiaron). Si `antes` está vacío, es la creación de una persona o empresa. |
| `cambio_identificador` | — | `abiertos`, `cerrados` (ids de `identificadorobservado`) |
| `cambio_placa` | — | igual que `cambio_identificador`; `ticket` es opcional |
| `cambio_estado_identidad` | — | `anterior`, `nuevo`; el motivo va en `motivo` |
| `asignacion` | — | `estado_previo` del equipo, `asignacion_cerrada` (id de la asignación cerrada con término inferido, o nulo); `ticket` es obligatorio si el equipo estaba de baja |
| `devolucion` | — | `estado_previo` (`asignado`); la asignación cerrada va en `asignacion_id` |
| `cambio_ciclo` | `preparado`, `baja`, `reingreso` | `estado_previo`, `asignacion_cerrada` (id o nulo); `ticket` es obligatorio en `baja` y `reingreso` |
| `intervencion` | `reparacion`, `respaldo`, `formateo`, `otro` | `descripcion` (obligatoria si el subtipo es `otro`) |
| `comentario` | — | `texto` |
| `cambio_vinculo` | — | `operacion` (`agregar` o `quitar`); la persona y la empresa van en sus columnas |
| `correccion` | — | rectificación: `valores` con los valores corregidos acumulados (en asignaciones, `persona` y `empresa_uso` son ids y `fecha_efectiva` es el inicio). Anulación de identificadores: `abiertos` y `cerrados`. Otras anulaciones: vacío. |

### Valores vigentes de un evento

Para obtener los valores vigentes de un evento se toman sus columnas y `datos`, y se les superpone `datos.valores` de su última rectificación (la de mayor `id` con `corrige_id` igual al evento). Un evento está anulado si existe una corrección con `forma_correccion = 'anulacion'` que lo referencia.

### Empresa atribuida

- `asignacion` y `devolucion`: la empresa de uso de la asignación.
- `cambio_vinculo`: la empresa del vínculo.
- `correccion`: la del evento corregido.
- Resto de eventos de equipo: la empresa de uso de la asignación abierta; si no hay, la propietaria; si tampoco, nula.
