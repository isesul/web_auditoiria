# Spec Delta

## Purpose

Registra qué persona tiene cada equipo, desde y hasta cuándo, y para qué empresa lo usa. Admite devoluciones registradas mucho después de ocurrir sin perder coherencia en el historial.

## ADDED Requirements

### Requirement: Asignación como entrega física
Una asignación MUST representar la entrega física de un equipo a una persona. Su fecha efectiva de inicio es el día de la entrega. Crearla MUST cambiar el equipo de `en stock` a `asignado` y MUST registrar un evento de asignación, en la misma transacción.

#### Scenario: Entrega de equipo
- **WHEN** un usuario asigna un equipo `en stock` a una persona con fecha efectiva de ayer
- **THEN** se crea una asignación abierta con inicio ayer, el equipo queda `asignado` y queda un evento de asignación

### Requirement: Empresa de uso copiada y validada al crear
Cada asignación MUST guardar su propia copia de la empresa de uso. Al crearla, el sistema MUST verificar que la persona esté vinculada en ese momento a esa empresa. Después, la asignación MUST NOT depender de los vínculos de la persona.

#### Scenario: Empresa no vinculada
- **WHEN** se intenta asignar un equipo a una persona con una empresa de uso a la que no está vinculada
- **THEN** el sistema rechaza la asignación

#### Scenario: Vínculo eliminado después
- **GIVEN** una asignación con empresa de uso A
- **WHEN** se elimina el vínculo de la persona con A
- **THEN** la asignación sigue mostrando A como empresa de uso

### Requirement: Sin asignaciones superpuestas
Un equipo MUST NOT tener dos asignaciones no anuladas cuyos períodos efectivos se superpongan. La base de datos MUST garantizarlo con una restricción, no solo la aplicación. Una asignación que termina un día y otra que empieza ese mismo día MUST NOT considerarse superpuestas.

#### Scenario: Superposición rechazada por la base
- **GIVEN** una asignación del equipo del 1 al 31 de marzo
- **WHEN** se inserta directamente en la base otra asignación del mismo equipo que empieza el 15 de marzo
- **THEN** la base de datos rechaza la inserción

#### Scenario: Asignaciones contiguas
- **GIVEN** una asignación del equipo cerrada el 31 de marzo
- **WHEN** se crea otra asignación con inicio el 31 de marzo
- **THEN** se acepta

### Requirement: Devolución cierra la asignación
Una devolución MUST cerrar la asignación abierta del equipo con su fecha efectiva de término, cambiar el equipo de `asignado` a `devuelto` y registrar un evento de devolución, en la misma transacción. La fecha de término MUST NOT ser anterior al inicio de la asignación.

#### Scenario: Devolución registrada tarde
- **GIVEN** una asignación con inicio el 10 de enero
- **WHEN** en junio un usuario registra la devolución con fecha efectiva 2 de marzo
- **THEN** la asignación queda cerrada al 2 de marzo, el equipo queda `devuelto`, y el evento guarda la fecha efectiva de marzo y la fecha de registro de junio

#### Scenario: Devolución anterior al inicio
- **GIVEN** una asignación con inicio el 10 de enero
- **WHEN** se registra una devolución con fecha efectiva 5 de enero
- **THEN** el sistema rechaza la devolución

### Requirement: Asignaciones sin borrado
Una asignación MUST NOT eliminarse. Su fecha de término solo se asigna mediante una devolución y solo se modifica mediante una corrección. Una asignación anulada por corrección MUST conservarse, marcada como anulada.

#### Scenario: Intento de borrado
- **WHEN** se intenta eliminar una asignación
- **THEN** el sistema rechaza la operación

### Requirement: Reemplazo como asignación normal
La entrega de un equipo de reemplazo MUST registrarse como una asignación normal de otro equipo, con referencia opcional a la clave de un ticket. El sistema MUST NOT tener un tipo especial de reemplazo.

#### Scenario: Equipo de reemplazo
- **GIVEN** una persona con el equipo X asignado, que se dañó
- **WHEN** un usuario le asigna el equipo Y con la referencia `SOP-456`
- **THEN** existe una asignación normal de Y a la persona con la referencia `SOP-456`, y X sigue asignado hasta que se registre su devolución
