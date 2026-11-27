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
Cada equipo MUST estar en exactamente uno de estos estados: `en stock`, `asignado`, `devuelto` o `de baja`. Un equipo nuevo empieza `en stock`. `De baja` MUST ser terminal. No existen estados de reparación ni de reserva.

#### Scenario: Estado inicial
- **WHEN** se da de alta un equipo
- **THEN** su estado de ciclo de vida es `en stock`

### Requirement: Transiciones permitidas
El sistema MUST aceptar solo estas transiciones:
- `en stock` a `asignado` (asignación);
- `asignado` a `devuelto` (devolución);
- `devuelto` a `en stock` (preparación terminada);
- `en stock` o `devuelto` a `de baja` (baja).

Cualquier otra transición MUST rechazarse. Cada transición MUST registrar su evento.

#### Scenario: Preparación terminada
- **WHEN** un usuario marca como preparado un equipo `devuelto`
- **THEN** pasa a `en stock` y queda un evento de cambio de ciclo de vida

#### Scenario: Asignar un equipo devuelto
- **WHEN** se intenta asignar un equipo en estado `devuelto`
- **THEN** el sistema rechaza la asignación, porque primero hay que marcar la preparación como terminada

#### Scenario: Baja de equipo asignado
- **WHEN** se intenta dar de baja un equipo `asignado`
- **THEN** el sistema rechaza la baja, porque primero hay que registrar la devolución

#### Scenario: Operar sobre equipo de baja
- **WHEN** se intenta asignar o devolver un equipo `de baja`
- **THEN** el sistema rechaza la operación

### Requirement: Baja con motivo
La baja MUST exigir un motivo y una fecha efectiva. Un equipo dado de baja MUST conservar todo su historial y MUST NOT eliminarse.

#### Scenario: Baja registrada
- **WHEN** un usuario da de baja un equipo `en stock` con el motivo "daño irreparable"
- **THEN** el equipo queda `de baja`, conserva su etiqueta e historial, y queda un evento de cambio de ciclo de vida con el motivo

#### Scenario: Eliminar un equipo
- **WHEN** se intenta eliminar un equipo
- **THEN** el sistema rechaza la operación
