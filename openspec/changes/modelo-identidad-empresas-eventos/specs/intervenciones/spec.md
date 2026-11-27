# Spec Delta

## Purpose

Registra como hechos con fecha los trabajos y comentarios sobre un equipo: intervenciones (respaldo de datos, formateo, reparación u otro) y notas libres, como el retiro de piezas de un equipo de baja. Ambos aceptan una referencia opcional a un ticket de Jira. Así se conserva qué se hizo y cuándo, sin copiar el estado de los tickets.

## ADDED Requirements

### Requirement: Intervención como hecho con fecha
Una intervención MUST registrarse como un evento sobre un equipo. Ese evento incluye una fecha efectiva, un subtipo (`reparación`, `respaldo de datos`, `formateo` u `otro`) y una descripción. Si el subtipo es `otro`, la descripción MUST ser obligatoria. Las intervenciones MUST NOT tener estado, ni inicio y cierre.

#### Scenario: Formateo antes de reasignar
- **GIVEN** un equipo `devuelto`
- **WHEN** un usuario registra una intervención de subtipo `formateo` con fecha efectiva de hoy
- **THEN** queda un evento de intervención con subtipo `formateo` y el equipo sigue `devuelto`

#### Scenario: Subtipo otro sin descripción
- **WHEN** se registra una intervención de subtipo `otro` sin descripción
- **THEN** el sistema rechaza el registro

### Requirement: Referencia a ticket como texto
Una intervención MAY incluir la clave de un ticket de Jira. La clave MUST guardarse como texto con formato de clave de Jira (`PROYECTO-123`) y MUST NOT ser una relación con ninguna tabla. El sistema MUST NOT guardar ni copiar el estado del ticket.

#### Scenario: Clave válida
- **WHEN** se registra una intervención con la clave `SOP-789`
- **THEN** el evento guarda el texto `SOP-789`

#### Scenario: Clave mal formada
- **WHEN** se registra una intervención con la clave `ticket 789`
- **THEN** el sistema rechaza el registro

### Requirement: Sin efecto en el ciclo de vida
Una intervención MUST NOT cambiar el estado de ciclo de vida del equipo y MUST NOT impedir una devolución ni una baja posteriores. MUST poder registrarse en cualquier estado salvo `de baja`.

#### Scenario: Reparación de equipo asignado
- **GIVEN** un equipo `asignado`
- **WHEN** se registra una intervención de subtipo `reparación`
- **THEN** el equipo sigue `asignado` y su asignación sigue abierta

#### Scenario: Devolución después de una intervención
- **GIVEN** un equipo `asignado` con una intervención registrada hoy
- **WHEN** se registra su devolución
- **THEN** la devolución se acepta

#### Scenario: Intervención sobre equipo de baja
- **WHEN** se registra una intervención sobre un equipo `de baja`
- **THEN** el sistema rechaza el registro

### Requirement: Comentarios sobre el equipo
El sistema MUST permitir registrar un comentario sobre un equipo en cualquier estado, incluido `de baja`. El comentario lleva fecha efectiva, texto libre obligatorio y, de forma opcional, la clave de un ticket de Jira. No distingue tipos de pieza y MUST NOT cambiar el ciclo de vida.

#### Scenario: Retiro de pieza de un equipo de baja
- **GIVEN** un equipo `de baja`
- **WHEN** un usuario registra el comentario "Se quita memoria RAM para upgrade de INV-000210" con la clave `STE-123`
- **THEN** queda un evento de comentario con ese texto y esa clave, y el equipo sigue `de baja`

#### Scenario: Comentario sin texto
- **WHEN** se registra un comentario con el texto vacío
- **THEN** el sistema rechaza el registro
