# Design

## Context

Este cambio parte del proyecto que deja `esqueleto-proyecto`: Django 6.1, Postgres 18, el modelo `cuentas.Usuario` y pytest. Todavía no hay apps de dominio. La motivación está en `proposal.md`, sección Why. El comportamiento está definido en `specs/`:
- `equipos`
- `empresas-personas`
- `asignaciones`
- `intervenciones`
- `historial-eventos`
- `acceso-por-empresa`

Este documento explica cómo se cumplen esas specs.

Restricciones que condicionan el diseño:
- El historial solo crece.
- Los hechos pueden registrarse meses después de ocurrir.
- La base de datos, y no solo Django, debe proteger la inmutabilidad y la no superposición.
- Los cambios 3, 4 y 7 escriben sobre este modelo con actores distintos de un usuario (importación y agente).

## Goals / Non-Goals

**Goals:**
- Un solo camino de escritura y un solo camino de lectura para el dominio, con verificaciones automáticas que detecten a quien los salte.
- Invariantes críticos garantizados en la base: inmutabilidad de eventos, no superposición, unicidad de etiquetas e identificadores vigentes.
- Un modelo relacional documentado y exportable sin transformaciones opacas.

**Non-Goals:**
- Event sourcing. El estado vigente se guarda en tablas y no se reconstruye desde los eventos.
- Pantallas de escritura. El admin queda en solo lectura para todo el dominio; la escritura llega con `interfaz-soporte`.
- Seguridad por empresa. La capa filtra, pero no impide el acceso.
- Privilegios del rol de base de datos en producción, que corresponden al cambio de despliegue (ver Risks).

## Decisions

### D1. Apps y modelos

```
apps/organizacion   Empresa, Persona, VinculoPersonaEmpresa (through explícito)
apps/inventario     Equipo, IdentificadorObservado, Asignacion
apps/historial      Evento
apps/dominio        operaciones (vía única de escritura) + consultas (capa de lectura)
```

```
 Empresa 1---N VinculoPersonaEmpresa N---1 Persona
    ^                                        ^
    | propietaria (null)                     |
 Equipo 1---N IdentificadorObservado         |
    |                                        |
    +--1---N Asignacion N--------------------+
    |           | empresa_uso ---> Empresa
    |           |
    +---- Evento (equipo?, asignacion?, persona?, empresa?, corrige?)
```

**Vínculo persona-empresa:** se modela con un through explícito y no con un `ManyToManyField` implícito. Así, agregar y quitar vínculos pasa por los mismos guardas que el resto del dominio y la operación puede registrar su evento.

### D2. Columnas principales

**Equipo:**
- `id`: UUID v4 generado por la app; clave primaria.
- `etiqueta`: única.
- `tipo`: TextChoices (`notebook`, `escritorio`, `all-in-one`, `monitor`, `impresora`, `otro`).
- `marca`, `modelo`.
- `fecha_compra` y `fin_garantia`: nulos permitidos, con CHECK `fin_garantia >= fecha_compra`.
- `empresa_propietaria`: nula permitida.
- `estado_ciclo` y `estado_identidad`: TextChoices, cada uno con su CHECK.

**IdentificadorObservado:**
- `equipo`, `tipo` (`bios_uuid`, `serial`, `mac`, `hostname`), `valor` normalizado, `valor_original`, `desde`, `hasta` (nulo = vigente).
- Índice único parcial `(equipo, tipo) WHERE hasta IS NULL AND tipo <> 'mac'`.
- Índice `(tipo, valor)`. No es único, porque los duplicados entre equipos son válidos.

Normalización de valores:

| Tipo | Forma canónica |
|---|---|
| UUID de BIOS | minúsculas con guiones |
| MAC | `AA:BB:CC:DD:EE:FF` |
| serial | mayúsculas, sin espacios en los extremos |
| hostname | minúsculas |

**Asignacion:**
- `equipo`, `persona`, `empresa_uso` (FK, copiada), `inicio`, `termino` (nulo = abierta), `anulada`, `ticket`.
- `tipo_cierre`: TextChoices (`devolucion`, `inferido`, `baja`), nulo mientras está abierta.
- CHECK `termino >= inicio`.
- CHECK `(termino IS NULL) = (tipo_cierre IS NULL)`: una asignación cerrada siempre dice cómo se cerró.

**Evento:** ver D5.

**Fechas efectivas:** son `DATE`. Los hechos se declaran por día, y los rangos de fechas simplifican la restricción de exclusión. Las fechas de registro son `timestamptz`.

### D3. Etiqueta por secuencia

**Decisión:**
1. Una migración crea `CREATE SEQUENCE inventario_etiqueta_seq`.
2. La operación de alta obtiene `nextval()` dentro de su transacción y formatea `INV-%06d`. Por encima de 999999 el número simplemente crece de largo.
3. Una restricción `UNIQUE` sobre `etiqueta` es la garantía final.

Los saltos (por transacciones revertidas) son aceptables según la spec.

**Alternativa descartada:** calcular la etiqueta con `db_default` en SQL. `LPAD` trunca los números largos y la expresión queda menos legible.

**Nota para `importacion-excel`:** si hay que conservar etiquetas existentes, la importación las inserta tal cual y ajusta la secuencia con `setval` por encima del máximo importado.

### D4. Vía única de escritura y misma transacción

**Decisión:**
- Toda escritura del dominio es una función de `dominio.operaciones` (`dar_de_alta`, `asignar`, `registrar_devolucion`, `registrar_intervencion`, `corregir`, ...).
- Cada función se decora con `@operacion`, que:
  1. abre `transaction.atomic()`;
  2. activa un `ContextVar` que habilita la escritura;
  3. bloquea con `SELECT ... FOR UPDATE` la fila del equipo afectado, lo que serializa las operaciones concurrentes sobre un mismo equipo;
  4. exige que la función registre exactamente un evento antes de salir. Si no lo hace, lanza un error y revierte.
- Los modelos del dominio heredan de `ModeloDominio`, que sobrescribe `save()` y `delete()`. Su manager usa un QuerySet que sobrescribe `update()`, `delete()`, `bulk_create()` y `bulk_update()`. Todos lanzan `EscrituraFueraDeOperacion` si el `ContextVar` no está activo.

**Prueba de la regla "un evento por operación":** una prueba parametrizada recorre todas las operaciones públicas y verifica que cada una deja exactamente un evento nuevo, del tipo correcto. Otra prueba introduce una falla en el guardado del evento y verifica que no queda el cambio de estado. Ambas usan la transacción normal de pytest-django con savepoints, sin `transaction=True` (ver D6).

**Alternativas descartadas:**
- Señales `post_save`: son implícitas, se saltan con `update()` y no garantizan un evento por operación.
- Triggers que generen los eventos: llevarían la lógica de dominio a SQL y no conocen al actor.

### D5. Modelo de Evento

**Columnas:**
- `id`, `tipo` (CHECK con la lista de la spec).
- `fecha_efectiva` (`date`) y `fecha_registro` (`timestamptz`, `db_default=Now()`). Ninguna operación acepta la fecha de registro como parámetro.
- `actor_tipo` (`usuario`, `agente`, `sistema`), `actor_usuario` (FK nula) y `actor_detalle` (texto).
- `equipo`, `asignacion`, `persona` y `empresa`: FK nulas, todas `PROTECT`.
- `subtipo`, para intervenciones y para el cambio de ciclo (`preparado`, `baja`, `reingreso`).
- `ticket`: texto validado con `^[A-Z][A-Z0-9_]*-[0-9]+$`, sin FK.
- `motivo`: texto.
- `corrige` (FK a evento, nula) y `forma_correccion` (`rectificacion` o `anulacion`).
- `datos`: `jsonb` con la información propia de cada tipo:
  - valores antes y después en actualizaciones;
  - identificadores abiertos y cerrados;
  - valores corregidos completos en rectificaciones;
  - `estado_previo` en asignaciones y cambios de ciclo de vida, para que una anulación sepa a qué estado volver;
  - `asignacion_cerrada` en asignaciones con cierre inferido y en bajas de equipos asignados, para poder reabrirla si se anulan;
  - `texto` en comentarios.

**Reglas de la operación, no de la base:**
- La baja, el reingreso y la asignación de un equipo de baja exigen `ticket`.
- El comentario exige `datos.texto` no vacío.

**CHECK en la base:**
- Si `actor_tipo = 'usuario'`, entonces `actor_usuario` no es nulo.
- Si el actor no es un usuario, `actor_detalle` no está vacío.
- Si `tipo = 'correccion'`, `corrige` no es nulo y `motivo` no está vacío.

**Índices:**
- Único parcial `(corrige) WHERE forma_correccion = 'anulacion'`: como máximo una anulación por evento.
- `(equipo, fecha_efectiva)` para el historial.

**Empresas y personas:** crearlas o editarlas también pasa por una operación, que registra un evento `actualizacion_datos` con `datos.entidad` (`empresa` o `persona`), `antes` y `despues`. En la creación, `antes` queda vacío. Esa creación no se anula, igual que un alta; un error se corrige con otra actualización.

**Valores vigentes de un evento:** la capa de consulta los calcula al leer. Son los de la última rectificación, si existe. El evento queda marcado como anulado si tiene una anulación. Como cada rectificación guarda los valores completos y no diferencias, siempre gana la última.

**Alternativa descartada:** una tabla por tipo de evento. Daría más tipado, pero el historial unificado y la inmutabilidad necesitarían un trigger por tabla.

### D6. Inmutabilidad: trigger con TRUNCATE incluido

**Decisión:** una migración `RunSQL` crea la función `historial_evento_inmutable()`, que lanza una excepción, y dos triggers:
- `BEFORE UPDATE OR DELETE ... FOR EACH ROW`;
- `BEFORE TRUNCATE ... FOR EACH STATEMENT`.

El `reverse_sql` elimina ambos triggers y la función, así que la migración es reversible.

**Sí se cubre TRUNCATE.** Es la forma más rápida de borrar todo el historial, y dejarla abierta haría inútil la protección de fila.

**Consecuencia:** `manage.py flush` y las pruebas con `transaction=True` (que vacían las tablas) fallan sobre esta tabla. Por eso las pruebas usan solo el fixture transaccional normal (rollback). Una regla del proyecto, verificada por una prueba que inspecciona los marcadores, prohíbe `transaction=True`.

**Protección en Django:**
- `Evento.save()` lanza un error si la instancia ya existe en la base.
- `Evento.delete()` y los `update()` y `delete()` del QuerySet siempre lanzan error.
- El admin de `Evento` usa `has_add/change/delete_permission = False`.

**Pruebas:** UPDATE, DELETE y TRUNCATE con `connection.cursor()` esperan un error de base de datos con el mensaje del trigger. El trigger usa el código `restrict_violation`, que Django reporta como `IntegrityError`. Para que el TRUNCATE choque con el trigger y no con las FK diferidas de Django pendientes en la transacción de prueba, la prueba ejecuta antes `SET CONSTRAINTS ALL IMMEDIATE`. La modificación desde el ORM espera la excepción de dominio.

### D7. Coherencia temporal y no superposición

**No superposición:** `ExclusionConstraint` sobre `Asignacion` con:
- `(equipo WITH =, daterange(inicio, termino, '[)') WITH &&)`;
- `condition = anulada = false`;
- la extensión `btree_gist`, creada en la migración.

El rango semiabierto hace que las asignaciones contiguas no choquen, y `termino` nulo equivale a un rango abierto.

**Reglas que verifican las operaciones** (con el equipo bloqueado):
- la fecha efectiva no puede ser posterior a hoy en hora de Santiago;
- la fecha efectiva no puede ser anterior al alta;
- en eventos de ciclo de vida, la fecha efectiva no puede ser anterior al último evento de ciclo de vida no anulado del equipo;
- el término de una asignación no puede ser anterior a su inicio. Esto lo refuerza también el CHECK de la base.

**Cierre inferido:** dentro de la misma transacción, `asignar` primero cierra la asignación abierta (`termino = inicio` de la nueva, `tipo_cierre = 'inferido'`) y después inserta la nueva. Así los rangos quedan contiguos (`[inicio_anterior, inicio_nuevo)` y `[inicio_nuevo, ∞)`) y la restricción de exclusión se cumple sin excepciones. La baja de un equipo asignado hace lo mismo con `tipo_cierre = 'baja'` y la fecha de la baja.

**Correcciones:** una corrección se verifica simulando el estado resultante y aplicando las mismas reglas. Para reabrir una asignación cerrada por inferencia o por baja, se usa `datos.asignacion_cerrada` del evento anulado: se vuelven a poner en nulo `termino` y `tipo_cierre`.

### D8. Empresa atribuida al evento

Se calcula en la operación según la regla de la spec `historial-eventos` y se copia en `Evento.empresa`.

Se eligió la empresa de uso por delante de la propietaria porque la propietaria es casi nominal. La empresa de uso dice para quién se hizo el trabajo, que es lo que necesitará un filtro por empresa o un informe de costos.

### D9. Capa de consulta: cómo se evita saltarla

**Decisión:**
1. **Ningún modelo del dominio tiene `objects`.** Su único manager se llama `_todos`, y lo usa exclusivamente `dominio.consultas`. Escribir `Equipo.objects` lanza `AttributeError`.
2. **`ContextoAcceso`** es un objeto inmutable: `global` o `empresas={...}`. Todas las funciones de `consultas` lo exigen como primer argumento. Pasar `None` lanza `ContextoFaltante`.
3. **Punto único de decisión:** `consultas.contexto_para(usuario, empresas_solicitadas=None)`. En el MVP devuelve el contexto solicitado, o el global si no se solicita nada. Restringir por empresa más adelante solo cambia esta función.
4. **Verificación automática:** una prueba recorre con `ast` los archivos `.py` de `backend/apps/` y falla con archivo y línea si encuentra, fuera de `dominio/` y de `migrations/`:
   - `._todos`, `._default_manager` o `._base_manager`;
   - `.raw(` o `connection.cursor` sobre el dominio.
5. **Admin:** `get_queryset` de cada `ModelAdmin` del dominio llama a `consultas` con contexto global. Todo el dominio queda en solo lectura en el admin, porque la escritura debe pasar por las operaciones.
6. **Operaciones:** las operaciones leen mediante `consultas` con un contexto de sistema.

**Lo que no cubre:**
- Los managers de relaciones (`equipo.asignaciones.all()`) parten de un objeto ya obtenido por la capa y no se vuelven a filtrar. Es aceptable mientras la empresa sea solo un filtro (ver Risks).
- El SQL ejecutado fuera de `apps/`.

**Alternativas consideradas:**
- Un manager por defecto que lance error sin contexto: rompe validaciones internas de Django que usan `_default_manager`, como la validación de unicidad en formularios.
- Row Level Security de Postgres: es la opción correcta cuando la empresa pase a ser un límite de seguridad, pero hoy es prematura.

### D10. Exportabilidad

Todo vive en tablas relacionales con FKs explícitas. `docs/modelo-datos.md` documenta cada tabla y el esquema de `datos` para cada tipo de evento. Con eso, una exportación completa (CSV por tabla o un volcado SQL) puede reconstruir el historial sin código de la aplicación.

### D11. Datos iniciales: empresa DESCONOCIDA y persona Desconocido

**Decisión:** una migración de datos (`organizacion/0002_datos_iniciales`) crea la empresa `DESCONOCIDA`, la persona `Desconocido` y su vínculo. También escribe los tres eventos que habrían dejado las operaciones: dos `actualizacion_datos` de creación y un `cambio_vinculo`. El actor es `sistema`, con el detalle `datos iniciales (organizacion.0002)`.

**Por qué una migración y no un comando:** así los datos existen en toda base migrada, incluida la de pruebas, y el cambio 3 (`importacion-excel`) puede contar con ellos.

**Por qué no llama a `dominio.operaciones`:** las migraciones trabajan con modelos históricos, que no tienen los guardas ni las operaciones del código actual. La migración reproduce la estructura de eventos documentada en `docs/modelo-datos.md`.

**Idempotencia y reversión:** si la empresa `DESCONOCIDA` ya existe, la migración no hace nada. Revertirla tampoco hace nada, porque los eventos no se borran; volver a aplicarla no duplica las filas.

**Referencias en código:** `organizacion.models` expone `CODIGO_EMPRESA_DESCONOCIDA` y `NOMBRE_PERSONA_DESCONOCIDA`, para no repetir los literales.

## Risks / Trade-offs

- **[Riesgo] El dueño de las tablas puede saltarse el trigger.** Puede hacer `DROP TRIGGER`, `DROP TABLE` o, como superusuario, cambiar `session_replication_role`. → **Mitigación:** el cambio de despliegue debe usar un rol de aplicación que no sea dueño de las tablas y que solo tenga `SELECT, INSERT` sobre `historial_evento`, con las migraciones ejecutadas por otro rol. Queda anotado en `docs/operacion.md`.
- **[Trade-off] Sin `transaction=True` en las pruebas.** Las pruebas que dependen de commits reales, como `on_commit`, no son posibles. → **Mitigación:** usar `django_capture_on_commit_callbacks`. Las pruebas de concurrencia de `FOR UPDATE` quedan fuera.
- **[Riesgo] Las rectificaciones reescriben tablas de estado** (por ejemplo, el inicio de una asignación). La tabla deja de mostrar el valor original. → **Mitigación:** el valor original sigue en el evento original, y el historial muestra ambos.
- **[Riesgo] Las cadenas largas de correcciones son difíciles de deshacer**, porque hay que corregir en orden inverso. → **Mitigación:** el rechazo explica qué evento posterior bloquea la corrección. En la práctica afecta a pocos casos.
- **[Trade-off] Los managers de relaciones no filtran por empresa.** → **Mitigación:** se acepta en el MVP. Al convertir la empresa en un límite de seguridad, evaluar RLS.
- **[Riesgo] La verificación AST no detecta accesos dinámicos** (`getattr(modelo, "_todos")`). → **Mitigación:** revisión de código. La verificación apunta a errores comunes, no a evasión deliberada.
- **[Trade-off] `tipo` de equipo como TextChoices.** Agregar un tipo requiere una migración. → **Mitigación:** existe `otro`, y los tipos cambian poco.

## Migration Plan

No hay datos previos. Las migraciones siguen el orden de los hitos:
1. `organizacion`
2. `inventario` (equipos, identificadores y secuencia).
3. `historial`, con el trigger.
4. `inventario` (asignaciones, `btree_gist` y la exclusión) y, en una migración aparte de `historial`, la FK `Evento.asignacion`: en Django cada migración pertenece a una sola app.

Todas son reversibles. La reversión de `historial` elimina primero el trigger y luego la tabla.
