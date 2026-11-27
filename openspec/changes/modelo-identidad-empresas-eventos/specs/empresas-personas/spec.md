# Spec Delta

## Purpose

Registra las empresas del holding y a las personas que pueden recibir equipos, con un vínculo muchos a muchos entre ambas que alimenta las asignaciones y el filtro por empresa.

## ADDED Requirements

### Requirement: Registro de empresas
El sistema MUST registrar cada empresa del holding con un nombre y un código corto únicos. Una empresa con personas vinculadas, asignaciones o eventos MUST NOT poder eliminarse.

#### Scenario: Código duplicado
- **WHEN** se intenta registrar una empresa con un código que ya existe
- **THEN** el sistema rechaza el registro

#### Scenario: Empresa con historial
- **WHEN** se intenta eliminar una empresa que tiene asignaciones o eventos
- **THEN** el sistema rechaza la eliminación

### Requirement: Registro de personas
El sistema MUST registrar a las personas que pueden recibir equipos, con nombre completo y, de forma opcional, correo y RUT. Si se informan, correo y RUT MUST ser únicos. Las personas MUST ser distintas de los usuarios del sistema. Una persona con asignaciones o eventos MUST NOT poder eliminarse.

#### Scenario: Persona sin cuenta de usuario
- **WHEN** se registra una persona que no tiene cuenta en el sistema
- **THEN** el registro se acepta y la persona puede recibir asignaciones

#### Scenario: RUT duplicado
- **WHEN** se registra una persona con un RUT que ya tiene otra persona
- **THEN** el sistema rechaza el registro

### Requirement: Vínculo muchos a muchos sin vigencia
Una persona MUST poder estar vinculada a cero o más empresas, y una empresa a cero o más personas. El vínculo MUST NOT tener fechas de vigencia: existe o no existe.

#### Scenario: Persona en dos empresas
- **WHEN** se vincula a una persona con las empresas A y B
- **THEN** la persona aparece vinculada a ambas al mismo tiempo

### Requirement: Cambios de vínculo con evento
Agregar o quitar un vínculo persona-empresa MUST registrar un evento de cambio de vínculo, en la misma transacción, con la persona, la empresa, la operación (agregar o quitar) y el actor.

#### Scenario: Quitar un vínculo
- **WHEN** un usuario quita el vínculo de una persona con la empresa B
- **THEN** el vínculo deja de existir y queda un evento de cambio de vínculo con la operación "quitar", la persona, la empresa B y el usuario

#### Scenario: Quitar un vínculo no altera asignaciones previas
- **GIVEN** una asignación creada con empresa de uso B
- **WHEN** se quita el vínculo de la persona con B
- **THEN** la asignación conserva B como empresa de uso

### Requirement: Datos iniciales para lo desconocido
Toda base migrada MUST contener la empresa `DESCONOCIDA` (nombre y código `DESCONOCIDA`) y la persona `Desconocido` vinculada a ella, para asignar equipos cuyo usuario o empresa reales no se conocen. MUST crearse una sola vez, con sus eventos registrados por el actor sistema, y repetir la migración MUST NOT duplicarlas.

#### Scenario: Base recién migrada
- **WHEN** se aplican las migraciones sobre una base vacía
- **THEN** existen la empresa `DESCONOCIDA` y la persona `Desconocido` vinculada a ella, con un evento de creación para cada una y un evento de vínculo, todos con actor sistema

#### Scenario: Migración repetida
- **GIVEN** una base que ya tiene los datos iniciales
- **WHEN** la migración de datos iniciales se ejecuta de nuevo
- **THEN** sigue habiendo una sola empresa `DESCONOCIDA` y una sola persona `Desconocido`

#### Scenario: Equipo con usuario desconocido
- **WHEN** se asigna un equipo a `Desconocido` con empresa de uso `DESCONOCIDA`
- **THEN** la asignación se acepta
