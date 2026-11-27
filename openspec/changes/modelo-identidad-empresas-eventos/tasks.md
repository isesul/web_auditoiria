# Tasks

Cada hito termina con un commit propio. Las pruebas usan solo el fixture transaccional normal de pytest-django, nunca `transaction=True` (ver design D6).

## 1. Hito: empresas y personas

- [x] 1.1 Crear la app `apps/organizacion` con `Empresa` (nombre y código únicos), `Persona` (nombre completo; correo y RUT opcionales, únicos si existen) y `VinculoPersonaEmpresa` como through explícito con unicidad `(persona, empresa)`. Usar el manager `_todos` y no `objects` (design D9). Verificar: `makemigrations --check` limpio tras generar la migración y `migrate` aplica sin errores.
- [x] 1.2 Escribir pruebas de las restricciones en la base: código de empresa duplicado, RUT y correo duplicados, vínculo repetido y borrado de empresa o persona con vínculos (`PROTECT`). Verificar: `uv run pytest apps/organizacion` pasa.
- [x] 1.3 Commit del hito "empresas y personas". Verificar: `ruff check`, `ruff format --check` y `pytest` en verde antes del commit.

## 2. Hito: equipos e identificadores

- [x] 2.1 Crear la app `apps/inventario` con `Equipo` según design D2: UUID, etiqueta única, tipo, marca, modelo, fechas opcionales con CHECK, propietaria nula, `estado_ciclo` y `estado_identidad` con CHECK. Verificar: la migración aplica y `\d inventario_equipo` muestra los CHECK.
- [x] 2.2 Agregar en una migración la secuencia `inventario_etiqueta_seq` con reverso, y la función de dominio que obtiene la siguiente etiqueta `INV-%06d` (design D3). Verificar con pruebas: dos llamadas dan etiquetas crecientes, una etiqueta duplicada es rechazada por la base, y la migración se revierte y se vuelve a aplicar sin errores.
- [x] 2.3 Crear `IdentificadorObservado` con su normalización por tipo, el índice único parcial de vigentes (excepto MAC) y el índice `(tipo, valor)`. Verificar con pruebas: un segundo serial vigente es rechazado por la base; dos MAC vigentes y el mismo UUID de BIOS en dos equipos se aceptan; las variantes de formato de una MAC se normalizan al mismo valor.
- [x] 2.4 Commit del hito "equipos e identificadores". Verificar: lint, formato y `pytest` en verde.

## 3. Hito: eventos e inmutabilidad

- [x] 3.1 Crear la app `apps/historial` con `Evento` según design D5: columnas, CHECK de actor y de corrección, CHECK de tipos, índice único parcial de anulación, `fecha_registro` con `db_default=Now()` y validación del formato de ticket. Verificar: pruebas de los CHECK con inserciones inválidas que esperan `IntegrityError`.
- [x] 3.2 Agregar la migración `RunSQL` con la función y los triggers de UPDATE/DELETE (por fila) y TRUNCATE (por sentencia), con `reverse_sql` (design D6). Verificar con pruebas: UPDATE, DELETE y TRUNCATE con `connection.cursor()` esperan error; `migrate historial <anterior>` y luego `migrate` funcionan.
- [x] 3.3 Proteger `Evento` en Django: `save()` sobre una instancia existente, `delete()` y el `update()`/`delete()` del QuerySet lanzan error. Registrar el admin en solo lectura. Verificar: una prueba carga un evento, cambia un campo, intenta guardar y espera la excepción; otra prueba del admin verifica que no hay permisos de agregar, cambiar ni borrar.
- [x] 3.4 Crear `apps/dominio` con `ModeloDominio` (guardas de escritura por `ContextVar`) y el decorador `@operacion` (transacción atómica, bloqueo del equipo, exactamente un evento), según design D4. Migrar `Empresa`, `Persona`, `VinculoPersonaEmpresa`, `Equipo` e `IdentificadorObservado` a `ModeloDominio`. Verificar con pruebas: `save()` fuera de una operación lanza `EscrituraFueraDeOperacion`; una operación que no registra evento se revierte.
- [x] 3.5 Implementar las reglas comunes de fechas (no futura en hora de Santiago, no anterior al alta), el cálculo de la empresa atribuida (design D8) y la validación del actor. Verificar con pruebas de los escenarios de `historial-eventos`: fecha futura, evento anterior al alta, evento de usuario sin usuario, evento de importación con detalle, e intervención de equipo en stock sin propietaria sin empresa atribuida.
- [x] 3.6 Implementar las operaciones de organización y equipos: alta y actualización de empresas y personas; agregar y quitar vínculos; dar de alta un equipo (en stock, estado `ok`); actualizar datos (incluida la propietaria, guardando antes y después); cambio de identificador; cambio de placa (rechazado si el actor es el agente); cambio de estado de identidad con motivo; preparación terminada; baja desde `en stock` o `devuelto` con ticket obligatorio (la baja de un equipo asignado llega en 4.3); reingreso de `de baja` a `en stock` con ticket. Todas guardan `estado_previo`. Verificar con pruebas de los escenarios de `equipos` y `empresas-personas` que no dependen de asignaciones.
- [x] 3.7 Implementar la operación de intervención (subtipo, descripción obligatoria para `otro`, ticket como texto, rechazo sobre `de baja`) y la operación `registrar_comentario` (texto obligatorio, ticket opcional, permitida en cualquier estado). Verificar con pruebas de los escenarios de `intervenciones`, incluido el retiro de una pieza de un equipo de baja.
- [x] 3.8 Implementar la operación `corregir` y la semántica para los tipos existentes hasta aquí: alta no corregible; anulación de actualización, estado de identidad y vínculo con verificación del valor vigente; anulación de identificador y cambio de placa con período nuevo; corrección de ciclo de vida (preparación, baja sin asignación y reingreso, con rectificación de fecha y ticket); rectificación y anulación de intervención y de comentario. Incluir el rechazo de corregir una corrección o un evento anulado, y el cálculo de los valores vigentes del evento. Verificar con pruebas de los escenarios de corrección correspondientes de `historial-eventos`.
- [x] 3.9 Agregar una prueba parametrizada sobre todas las operaciones públicas: cada una deja exactamente un evento del tipo esperado. Agregar una prueba que fuerza una falla en el guardado del evento y verifica que no persiste el cambio de estado. Agregar una prueba que falla si algún test usa `transaction=True`. Verificar: `pytest` pasa.
- [x] 3.10 Escribir `docs/modelo-datos.md` con las tablas creadas hasta aquí y el esquema de `datos` para cada tipo de evento (design D10). Verificar: revisión de que cada tipo de evento implementado está documentado.
- [x] 3.11 Commit del hito "eventos e inmutabilidad". Verificar: lint, formato y `pytest` en verde.

## 4. Hito: asignaciones

- [x] 4.1 Crear `Asignacion` como `ModeloDominio` según design D2: `tipo_cierre`, CHECK `termino >= inicio`, CHECK de coherencia entre `termino` y `tipo_cierre`, extensión `btree_gist` y `ExclusionConstraint` con condición `anulada = false`. Agregar en la misma migración la FK `Evento.asignacion`. Verificar con pruebas: la inserción superpuesta directa es rechazada por la base; las asignaciones contiguas y las anuladas superpuestas se aceptan; una asignación cerrada sin `tipo_cierre` es rechazada; la migración es reversible.
- [x] 4.2 Implementar la operación `asignar` desde cualquier estado: empresa de uso validada contra los vínculos vigentes y copiada; ticket opcional, salvo obligatorio si el equipo está `de baja`; cierre inferido de la asignación abierta (design D7); `estado_previo` y `asignacion_cerrada` en `datos`; coherencia temporal y paso a `asignado`. Verificar con pruebas de los escenarios de `asignaciones` y `equipos`: entrega, empresa no vinculada, vínculo eliminado después, reemplazo con ticket, asignación de un equipo devuelto, devolución nunca avisada, nueva asignación anterior a la abierta, recuperación por asignación y recuperación sin ticket.
- [x] 4.3 Implementar la operación `registrar_devolucion` (cierra la asignación abierta con `tipo_cierre = 'devolucion'`, término no anterior al inicio, paso a `devuelto`) y extender la baja a equipos `asignados` (cierre por baja con la fecha de la baja). Verificar con pruebas: devolución registrada tarde (fecha efectiva y de registro distintas), devolución anterior al inicio rechazada, devolución de un equipo en stock rechazada, robo de equipo asignado y devolución después de una intervención aceptada.
- [x] 4.4 Extender `corregir` a asignación, devolución y baja de equipo asignado:
  - asignación: rectificación de persona, empresa, inicio o ticket; anulación solo si está abierta, con vuelta al estado previo y reapertura de la asignación cerrada por inferencia;
  - devolución: rectificación de fecha, y anulación solo si es el último evento de ciclo;
  - baja de un equipo asignado: anulación que reabre la asignación.

  Verificar con pruebas de los escenarios de corrección de asignación, devolución y ciclo de vida, y de "Rectificar inicio con superposición".
- [x] 4.5 Agregar las nuevas operaciones a la prueba parametrizada de un evento por operación y actualizar `docs/modelo-datos.md`. Verificar: `pytest` pasa y la documentación cubre asignación y devolución.
- [x] 4.6 Commit del hito "asignaciones". Verificar: lint, formato y `pytest` en verde.

## 5. Hito: capa de consulta

- [x] 5.1 Implementar `dominio.consultas` con `ContextoAcceso`, `contexto_para(usuario, empresas_solicitadas)` y funciones de lectura para equipos, identificadores, personas, asignaciones, eventos e historial (con valores vigentes y marca de anulado). Aplicar las reglas de pertenencia de `acceso-por-empresa`. Verificar con pruebas: lectura sin contexto, contexto global, equipo compartido, equipo sin empresa y persona en dos empresas.
- [x] 5.2 Cambiar las operaciones del dominio para que lean mediante `consultas` con contexto de sistema, y el `get_queryset` de los `ModelAdmin` del dominio para que use contexto global. Dejar todo el dominio en solo lectura en el admin. Verificar: `pytest` sigue en verde y una prueba del admin confirma que no hay permisos de escritura en los modelos del dominio.
- [x] 5.3 Agregar la prueba AST que detecta accesos directos fuera de `dominio/` y `migrations/` (design D9), con archivo y línea en el mensaje. Verificar: pasa sobre el código actual y falla sobre un archivo de ejemplo con `Equipo._todos.all()` creado dentro de la prueba.
- [x] 5.4 Commit del hito "capa de consulta". Verificar: lint, formato y `pytest` en verde.

## 6. Datos iniciales

- [x] 6.1 Agregar `CODIGO_EMPRESA_DESCONOCIDA` y `NOMBRE_PERSONA_DESCONOCIDA` en `organizacion.models`, y la migración de datos `organizacion/0002_datos_iniciales` según design D11 (idempotente, con reverso nulo). Verificar con pruebas de los escenarios "Base recién migrada", "Migración repetida" (ejecutando de nuevo la función de la migración) y "Equipo con usuario desconocido"; además, `migrate organizacion 0001` seguido de `migrate` no duplica los datos.
- [x] 6.2 Documentar los datos iniciales en `docs/modelo-datos.md` y hacer el commit "datos iniciales". Verificar: lint, formato y `pytest` en verde.

## Workflow follow-up

- Revisar el cambio y archivarlo con `openspec archive modelo-identidad-empresas-eventos`.
- Antes de crear `importacion-excel`, revisar la nota de design D3 sobre etiquetas existentes y `setval`.
