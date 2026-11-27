# Spec Delta

## Purpose

Mantiene un historial inmutable de todo lo que le ocurre a equipos, asignaciones y vínculos. Cada evento registra cuándo ocurrió y cuándo se registró, quién lo hizo y a qué empresa se atribuye. Los errores se corrigen agregando eventos, nunca editando ni borrando los existentes.

## ADDED Requirements

### Requirement: Tipos de evento
El sistema MUST registrar únicamente estos tipos de evento: alta, actualización de datos, cambio de identificador, cambio de placa, cambio de estado de identidad, asignación, devolución, cambio de ciclo de vida (preparación terminada, baja o reingreso), intervención, comentario, cambio de vínculo y corrección. MUST NOT existir un tipo "entrega" separado de la asignación.

#### Scenario: Tipo desconocido
- **WHEN** se intenta registrar un evento con un tipo fuera de la lista
- **THEN** el sistema rechaza el registro

### Requirement: Fecha efectiva y fecha de registro
Cada evento MUST guardar dos fechas. La fecha efectiva es el día en que ocurrió el hecho, la declara quien registra y puede ser pasada. La fecha de registro es el instante en que el sistema guardó el evento; la pone el sistema y no puede indicarse desde fuera. La fecha efectiva MUST NOT ser posterior al día de hoy en hora de Santiago.

#### Scenario: Hecho pasado
- **WHEN** el 10 de junio un usuario registra una devolución con fecha efectiva 2 de marzo
- **THEN** el evento guarda como fecha efectiva el 2 de marzo y como fecha de registro el instante del 10 de junio

#### Scenario: Fecha futura
- **WHEN** se registra un evento con fecha efectiva de mañana
- **THEN** el sistema rechaza el registro

#### Scenario: Fecha de registro impuesta
- **WHEN** se intenta registrar un evento indicando una fecha de registro
- **THEN** el sistema ignora o rechaza ese valor y usa el instante real del registro

### Requirement: Actor del evento
Cada evento MUST identificar a su actor, que es un usuario, el agente o el sistema/importación. Si el actor es un usuario, el evento MUST referenciarlo. Si es el agente o el sistema/importación, el evento MUST incluir un detalle de origen no vacío, por ejemplo el archivo importado.

#### Scenario: Evento de usuario sin usuario
- **WHEN** se registra un evento con actor "usuario" sin referenciar a ningún usuario
- **THEN** el sistema rechaza el registro

#### Scenario: Evento de importación
- **WHEN** el proceso de importación registra un alta con el detalle "inventario-2026.xlsx fila 42"
- **THEN** el evento queda con actor sistema/importación y ese detalle

### Requirement: Empresa atribuida al evento
La empresa atribuida a un evento MUST copiarse al registrarlo y MUST NOT recalcularse después. Puede quedar vacía. Se determina así:
- asignación y devolución: la empresa de uso de su asignación;
- cambio de vínculo: la empresa del vínculo;
- corrección: la del evento original;
- resto de eventos de equipo: la empresa de uso de la asignación abierta del equipo; si no hay, la propietaria; si tampoco, ninguna.

#### Scenario: Intervención de equipo asignado
- **GIVEN** un equipo de propietaria A asignado con empresa de uso B
- **WHEN** se registra una intervención
- **THEN** el evento queda atribuido a B

#### Scenario: Intervención de equipo en stock sin propietaria
- **WHEN** se registra una intervención sobre un equipo `en stock` sin empresa propietaria
- **THEN** el evento queda sin empresa atribuida

### Requirement: Única vía de cambio, en la misma transacción
Todo cambio de estado de equipos, identificadores, asignaciones y vínculos MUST hacerse por una única vía, que registra su evento en la misma transacción. Si el evento no puede guardarse, el cambio MUST NOT persistir. Si el cambio falla, el evento tampoco persiste. Guardar uno de esos registros por fuera de esa vía MUST fallar.

#### Scenario: Falla al guardar el evento
- **WHEN** una asignación válida se procesa y el guardado de su evento falla
- **THEN** no queda ni la asignación ni el cambio de estado del equipo

#### Scenario: Guardado directo
- **WHEN** el código intenta cambiar el estado de ciclo de vida de un equipo sin pasar por la vía única
- **THEN** la operación falla

#### Scenario: Cada operación deja un evento
- **WHEN** se ejecuta cualquier operación de cambio de estado
- **THEN** la cantidad de eventos aumenta exactamente en uno, del tipo correspondiente

### Requirement: Coherencia temporal
La fecha efectiva de un evento de equipo MUST NOT ser anterior a la de su alta. La de un evento que cambia el ciclo de vida (asignación, devolución, cambio de ciclo de vida) MUST NOT ser anterior a la del último evento no anulado de esa clase en el mismo equipo. Las intervenciones, los comentarios y los cambios de identificador pueden registrarse con cualquier fecha posterior al alta.

#### Scenario: Asignación anterior a la última devolución
- **GIVEN** un equipo devuelto con fecha efectiva 2 de marzo y marcado como preparado con fecha 10 de junio
- **WHEN** se asigna con fecha efectiva 1 de junio
- **THEN** el sistema rechaza la asignación

#### Scenario: Intervención retroactiva
- **GIVEN** un equipo dado de alta el 1 de enero y asignado el 10 de enero
- **WHEN** se registra una reparación con fecha efectiva 5 de enero
- **THEN** se acepta

#### Scenario: Evento anterior al alta
- **GIVEN** un equipo dado de alta con fecha efectiva 1 de enero
- **WHEN** se registra una intervención con fecha efectiva 15 de diciembre del año anterior
- **THEN** el sistema rechaza el registro

### Requirement: Eventos inmutables en la base de datos
La base de datos MUST rechazar cualquier modificación, borrado o vaciado (TRUNCATE) de la tabla de eventos, sin importar si la operación viene de la aplicación o de una conexión directa con el usuario de la aplicación.

#### Scenario: UPDATE directo
- **WHEN** se ejecuta un UPDATE sobre un evento existente con una conexión directa a la base
- **THEN** la base de datos rechaza la operación con error

#### Scenario: DELETE directo
- **WHEN** se ejecuta un DELETE sobre un evento con una conexión directa
- **THEN** la base de datos rechaza la operación con error

#### Scenario: TRUNCATE
- **WHEN** se ejecuta TRUNCATE sobre la tabla de eventos
- **THEN** la base de datos rechaza la operación con error

### Requirement: Eventos inmutables en la aplicación
La aplicación MUST rechazar guardar de nuevo un evento existente o eliminarlo, antes de llegar a la base. El admin MUST mostrar los eventos en modo solo lectura, sin acciones de crear, editar ni borrar.

#### Scenario: Modificación desde el ORM
- **WHEN** el código carga un evento, cambia un campo e intenta guardarlo
- **THEN** la aplicación lanza un error y el evento no cambia

#### Scenario: Admin
- **WHEN** un superusuario abre un evento en el admin
- **THEN** ve sus datos sin opción de editar ni borrar

### Requirement: Corrección por evento compensatorio
Un error MUST corregirse registrando un evento de corrección. Ese evento referencia al original, exige un motivo no vacío y tiene una de dos formas:
- **rectificación**: indica los valores correctos;
- **anulación**: deja el evento original sin efecto.

El evento original MUST permanecer intacto. Una corrección MUST NOT corregirse; un evento anulado MUST NOT corregirse de nuevo.

#### Scenario: Corrección sin motivo
- **WHEN** se registra una corrección sin motivo
- **THEN** el sistema rechaza el registro

#### Scenario: Corregir una corrección
- **WHEN** se intenta registrar una corrección que referencia a otra corrección
- **THEN** el sistema rechaza el registro

#### Scenario: Historial con corrección
- **GIVEN** una intervención rectificada para cambiar su subtipo
- **WHEN** se consulta el historial del equipo
- **THEN** aparecen la intervención original y su corrección, y los valores vigentes son los rectificados


### Requirement: Correcciones coherentes
Una corrección que dejaría estados incoherentes, fechas que rompen la coherencia temporal o asignaciones superpuestas MUST rechazarse. Para corregir hechos antiguos que ya tienen hechos posteriores, primero se corrigen los posteriores, en orden inverso.

#### Scenario: Rectificar inicio con superposición
- **WHEN** se rectifica el inicio de una asignación a una fecha que la superpone con la asignación anterior
- **THEN** el sistema rechaza la corrección

### Requirement: Corrección de alta
Un evento de alta MUST NOT corregirse. Los datos descriptivos erróneos se arreglan con una actualización de datos. Un equipo dado de alta por error se retira con una baja con la clave de su ticket.

#### Scenario: Corregir un alta
- **WHEN** se intenta registrar una corrección sobre un evento de alta
- **THEN** el sistema rechaza la corrección

### Requirement: Corrección de actualización de datos, estado de identidad y vínculo
Los eventos de actualización de datos, de cambio de estado de identidad y de cambio de vínculo MUST admitir solo anulación. La anulación restaura el valor anterior, y MUST rechazarse si el valor vigente ya no es el que dejó el evento anulado.

#### Scenario: Revertir una actualización
- **GIVEN** una actualización que cambió el modelo de "X1" a "X2", y el modelo sigue siendo "X2"
- **WHEN** se anula esa actualización
- **THEN** el modelo vuelve a ser "X1"

#### Scenario: Revertir una actualización superada
- **GIVEN** una actualización de "X1" a "X2" seguida de otra de "X2" a "X3"
- **WHEN** se intenta anular la primera
- **THEN** el sistema rechaza la corrección

### Requirement: Corrección de identificadores y cambio de placa
Los eventos de cambio de identificador y de cambio de placa MUST admitir solo anulación. La anulación cierra los identificadores que el evento abrió y abre un período nuevo para los que cerró. MUST NOT reabrir períodos ya cerrados.

#### Scenario: Anular un cambio de placa
- **GIVEN** un cambio de placa que reemplazó el UUID de BIOS U1 por U2
- **WHEN** se anula ese cambio
- **THEN** U2 queda cerrado, U1 queda vigente en un período nuevo y el período original de U1 sigue cerrado

### Requirement: Corrección de asignación
Una asignación MUST admitir rectificación de persona, empresa de uso (validada contra los vínculos vigentes al corregir), fecha de inicio y clave de ticket. MUST admitir anulación solo si la asignación sigue abierta: queda marcada como anulada, deja de contar para la superposición y el equipo vuelve a su estado previo. Si la asignación cerró otra por inferencia, esa otra MUST reabrirse.

#### Scenario: Anular asignación abierta
- **GIVEN** un equipo `en stock` asignado por error
- **WHEN** se anula esa asignación
- **THEN** la asignación queda marcada como anulada, deja de contar para la superposición y el equipo vuelve a `en stock`

#### Scenario: Anular asignación con cierre inferido
- **GIVEN** una asignación a Bruno que cerró por inferencia la asignación de Ana
- **WHEN** se anula la asignación a Bruno
- **THEN** la asignación de Ana vuelve a estar abierta y el equipo sigue `asignado` a Ana

#### Scenario: Anular asignación cerrada
- **GIVEN** una asignación ya cerrada por una devolución
- **WHEN** se intenta anular la asignación
- **THEN** el sistema rechaza la corrección; primero hay que anular la devolución

### Requirement: Corrección de devolución
Una devolución MUST admitir rectificación de su fecha efectiva, respetando la coherencia temporal. MUST admitir anulación solo si es el último evento de ciclo de vida no anulado del equipo: la asignación se reabre y el equipo vuelve a `asignado`.

#### Scenario: Anular devolución
- **GIVEN** un equipo `devuelto` cuya última devolución se registró por error
- **WHEN** se anula esa devolución
- **THEN** la asignación vuelve a estar abierta y el equipo vuelve a `asignado`

#### Scenario: Anular devolución ya superada
- **GIVEN** un equipo devuelto y luego reasignado a otra persona
- **WHEN** se intenta anular la devolución anterior
- **THEN** el sistema rechaza la corrección

#### Scenario: Rectificar fecha de devolución
- **GIVEN** una devolución registrada con fecha 2 de marzo para una asignación que empezó el 10 de enero
- **WHEN** se rectifica la fecha a 20 de febrero
- **THEN** la asignación queda cerrada al 20 de febrero

### Requirement: Corrección de cambio de ciclo de vida
Un cambio de ciclo de vida (preparación terminada, baja o reingreso) MUST admitir rectificación de fecha efectiva y clave de ticket. MUST admitir anulación solo si es el último evento de ciclo de vida no anulado del equipo: el equipo vuelve al estado previo. Si la baja anulada cerró una asignación, esa asignación MUST reabrirse.

#### Scenario: Anular una baja
- **GIVEN** un equipo dado de baja por error desde `en stock`
- **WHEN** se anula ese evento de baja
- **THEN** el equipo vuelve a `en stock`

#### Scenario: Anular la baja de un equipo asignado
- **GIVEN** un equipo asignado a Ana dado de baja por error, con su asignación cerrada por baja
- **WHEN** se anula esa baja
- **THEN** la asignación de Ana vuelve a estar abierta y el equipo vuelve a `asignado`

#### Scenario: Anular un reingreso
- **WHEN** se anula el último reingreso de un equipo
- **THEN** el equipo vuelve a `de baja`

### Requirement: Corrección de intervención
Una intervención MUST admitir rectificación de subtipo, fecha efectiva, descripción y clave de ticket, y también anulación. Ninguna de las dos tiene efecto en el ciclo de vida.

#### Scenario: Anular intervención
- **WHEN** se anula una intervención registrada en el equipo equivocado
- **THEN** la intervención queda sin efecto en el historial vigente del equipo y el original se conserva

### Requirement: Corrección de comentario
Un comentario MUST admitir rectificación de texto, fecha efectiva y clave de ticket, y también anulación. Ninguna de las dos tiene efecto en el ciclo de vida.

#### Scenario: Rectificar un comentario
- **WHEN** se rectifica el texto de un comentario
- **THEN** el historial muestra el comentario original y su corrección, y el texto vigente es el rectificado
