# Spec Delta

## Purpose

Define la identidad de cada equipo del inventario, sus datos descriptivos, los identificadores observados con historial, su estado de identidad y su ciclo de vida, de modo que un equipo reparado siga siendo el mismo equipo.

## ADDED Requirements

### Requirement: Identidad interna inmutable
Al dar de alta un equipo, el sistema MUST asignarle un UUID interno generado por el propio sistema. Ese UUID MUST NOT cambiar nunca y MUST NOT derivarse de ningún dato de hardware.

#### Scenario: Alta de equipo
- **WHEN** un usuario da de alta un equipo
- **THEN** el equipo recibe un UUID interno nuevo y queda un evento de alta

#### Scenario: Cambio de placa conserva la identidad
- **WHEN** se registra un cambio de placa sobre un equipo
- **THEN** el UUID interno y la etiqueta del equipo no cambian

### Requirement: Etiqueta de inventario secuencial
El sistema MUST asignar a cada equipo una etiqueta con el formato `INV-` seguido de al menos seis dígitos, tomada de una secuencia de la base de datos. La etiqueta MUST ser única y MUST NOT reutilizarse, ni siquiera tras una baja. La secuencia puede tener saltos.

#### Scenario: Altas consecutivas
- **WHEN** se dan de alta dos equipos seguidos
- **THEN** reciben etiquetas distintas y la segunda es mayor que la primera

#### Scenario: Etiqueta repetida
- **WHEN** se intenta guardar un equipo con una etiqueta que ya existe
- **THEN** la base de datos rechaza la operación

### Requirement: Datos descriptivos
Cada equipo MUST tener tipo, marca y modelo. La fecha de compra y la fecha de fin de garantía MUST ser opcionales. Si ambas existen, el fin de garantía MUST NOT ser anterior a la compra. Cada cambio de estos datos MUST registrar un evento de actualización con los valores anteriores y nuevos.

#### Scenario: Garantía anterior a la compra
- **WHEN** se registra un equipo con fin de garantía anterior a su fecha de compra
- **THEN** el sistema rechaza el registro

#### Scenario: Corrección de modelo
- **WHEN** un usuario cambia el modelo de un equipo
- **THEN** el modelo vigente cambia y queda un evento de actualización con el modelo anterior y el nuevo

### Requirement: Empresa propietaria informativa
Cada equipo MAY tener una empresa propietaria. Este dato MUST ser opcional y MUST NOT condicionar asignaciones, devoluciones ni bajas. Su cambio MUST registrarse como un evento de actualización de datos.

#### Scenario: Equipo sin propietaria
- **WHEN** se da de alta un equipo sin empresa propietaria
- **THEN** el alta se acepta

#### Scenario: Asignación a persona de otra empresa
- **GIVEN** un equipo cuya empresa propietaria es A
- **WHEN** se asigna a una persona con empresa de uso B
- **THEN** la asignación se acepta

### Requirement: Identificadores observados con historial
El sistema MUST guardar el UUID de BIOS, el número de serie, las MAC y el hostname como identificadores observados del equipo, cada uno con fecha de inicio y fecha de término. Estos identificadores MUST NOT usarse como identidad del equipo. Un identificador reemplazado MUST cerrarse, no eliminarse.

#### Scenario: Cambio de hostname
- **WHEN** se registra un hostname nuevo para un equipo
- **THEN** el hostname anterior queda con fecha de término, el nuevo queda vigente y ambos se conservan

#### Scenario: Valores normalizados
- **WHEN** se registra la MAC `aa-bb-cc-dd-ee-ff`
- **THEN** se guarda en una forma canónica única, de modo que `AA:BB:CC:DD:EE:FF` se reconozca como el mismo valor

### Requirement: Cardinalidad de identificadores vigentes
Un equipo MUST tener como máximo un UUID de BIOS, un número de serie y un hostname vigentes, y MAY tener varias MAC vigentes. El mismo valor MAY estar vigente en dos equipos distintos. El sistema MUST permitirlo, porque esos casos se resuelven con el estado de identidad.

#### Scenario: Segundo serial vigente
- **WHEN** se intenta abrir un segundo número de serie vigente para un equipo sin cerrar el anterior
- **THEN** la base de datos rechaza la operación

#### Scenario: UUID de BIOS compartido
- **WHEN** dos equipos registran el mismo UUID de BIOS vigente
- **THEN** ambos registros se aceptan

### Requirement: Cambio de placa
El sistema MUST permitir registrar un cambio de placa. Este evento cierra el UUID de BIOS y/o el número de serie vigentes, abre los nuevos y puede referenciar la clave de un ticket. Solo un usuario MUST poder registrarlo, nunca el agente.

#### Scenario: Placa reemplazada
- **WHEN** un usuario registra un cambio de placa con un nuevo UUID de BIOS y la clave `SOP-123`
- **THEN** el UUID anterior queda cerrado, el nuevo queda vigente y queda un evento de cambio de placa con la referencia `SOP-123`

#### Scenario: Agente intenta un cambio de placa
- **WHEN** se intenta registrar un cambio de placa con el agente como actor
- **THEN** el sistema rechaza la operación

### Requirement: Estado de identidad
Cada equipo MUST tener un estado de identidad: `ok`, `pendiente de revisión` o `duplicado`. Un equipo nuevo empieza en `ok`. Cada cambio de estado MUST registrar un evento con un motivo obligatorio. Un estado distinto de `ok` MUST NOT bloquear asignaciones, devoluciones ni intervenciones.

#### Scenario: Marcar pendiente
- **WHEN** un usuario marca un equipo como pendiente de revisión con el motivo "serial genérico"
- **THEN** el estado cambia y queda un evento de cambio de estado de identidad con ese motivo

#### Scenario: Cambio sin motivo
- **WHEN** se intenta cambiar el estado de identidad sin indicar motivo
- **THEN** el sistema rechaza la operación

### Requirement: Estados del ciclo de vida
Cada equipo MUST estar en exactamente uno de estos estados: `en stock`, `asignado`, `devuelto` o `de baja`. Un equipo nuevo empieza `en stock`. MUST NOT existir un estado terminal: un equipo de baja puede volver al inventario. No existen estados de reparación ni de reserva.

#### Scenario: Estado inicial
- **WHEN** se da de alta un equipo
- **THEN** su estado de ciclo de vida es `en stock`

### Requirement: Transiciones permisivas
El sistema MUST aceptar estas transiciones, cada una con su evento:
- asignación: desde cualquier estado a `asignado`;
- devolución: de `asignado` a `devuelto`;
- preparación terminada (opcional): de `devuelto` a `en stock`;
- baja: desde cualquier estado a `de baja`;
- reingreso: de `de baja` a `en stock`.

El sistema MUST rechazar la devolución de un equipo que no está `asignado`.

#### Scenario: Preparación terminada
- **WHEN** un usuario marca como preparado un equipo `devuelto`
- **THEN** pasa a `en stock` y queda un evento de cambio de ciclo de vida

#### Scenario: Asignar un equipo devuelto
- **WHEN** se asigna un equipo `devuelto` sin haber marcado su preparación
- **THEN** la asignación se acepta y el evento registra `devuelto` como estado previo

#### Scenario: Devolver un equipo en stock
- **WHEN** se intenta registrar la devolución de un equipo `en stock`
- **THEN** el sistema rechaza la operación

### Requirement: Baja con ticket
La baja MUST exigir una fecha efectiva y la clave del ticket de Jira donde se registran el motivo y el seguimiento. MUST aceptarse desde cualquier estado. Si el equipo estaba `asignado`, su asignación se cierra con la fecha de la baja. Un equipo de baja MUST conservar su historial y MUST NOT eliminarse.

#### Scenario: Baja de equipo en stock
- **WHEN** un usuario da de baja un equipo `en stock` con la clave `STE-101`
- **THEN** el equipo queda `de baja`, conserva su etiqueta e historial, y queda un evento de cambio de ciclo de vida con `STE-101`

#### Scenario: Robo de equipo asignado
- **GIVEN** un equipo `asignado` desde el 10 de enero
- **WHEN** un usuario lo da de baja con fecha efectiva 3 de mayo y la clave `STE-202`
- **THEN** la asignación queda cerrada al 3 de mayo por baja y el equipo queda `de baja`

#### Scenario: Baja sin ticket
- **WHEN** se intenta dar de baja un equipo sin clave de ticket
- **THEN** el sistema rechaza la operación

#### Scenario: Eliminar un equipo
- **WHEN** se intenta eliminar un equipo
- **THEN** el sistema rechaza la operación

### Requirement: Recuperación desde baja
Un equipo `de baja` MUST poder volver al inventario por reingreso a `en stock` o por asignación directa. En ambos casos MUST exigirse la clave de un ticket. El sistema MUST NOT evaluar si el equipo cumple condiciones mínimas: lo decide la persona a partir del historial.

#### Scenario: Reingreso a stock
- **WHEN** un usuario reingresa un equipo `de baja` con la clave `STE-303`
- **THEN** el equipo pasa a `en stock` y queda un evento de cambio de ciclo de vida de reingreso con `STE-303`

#### Scenario: Recuperación por asignación
- **WHEN** un usuario asigna un equipo `de baja` a una persona con la clave `STE-404`
- **THEN** el equipo pasa a `asignado` y el evento de asignación registra `de baja` como estado previo

#### Scenario: Recuperación sin ticket
- **WHEN** se intenta reingresar o asignar un equipo `de baja` sin clave de ticket
- **THEN** el sistema rechaza la operación
