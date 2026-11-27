# Spec Delta

## Purpose

Centraliza todo acceso de lectura a los datos del inventario en una capa que entiende de empresas. En el MVP solo filtra, pero permite restringir el acceso por empresa más adelante sin reescribir las consultas.

## ADDED Requirements

### Requirement: Capa de consulta única
Toda lectura de equipos, identificadores, personas, asignaciones y eventos desde el código de la aplicación MUST pasar por la capa de consulta y MUST declarar un contexto de acceso: global o limitado a una o más empresas. Una lectura sin contexto declarado MUST fallar.

#### Scenario: Lectura sin contexto
- **WHEN** el código consulta equipos sin declarar un contexto de acceso
- **THEN** la consulta falla con un error que indica que falta el contexto

#### Scenario: Contexto global de soporte
- **WHEN** un usuario de soporte consulta equipos con contexto global
- **THEN** obtiene los equipos de todas las empresas, incluidos los que no tienen empresa

### Requirement: Pertenencia de cada registro a empresas
La capa MUST determinar a qué empresas pertenece cada tipo de registro, así:
- **equipo**: su empresa propietaria y la empresa de uso de su asignación abierta;
- **persona**: las empresas a las que está vinculada;
- **asignación**: su empresa de uso;
- **evento**: su empresa atribuida;
- **identificador**: las empresas de su equipo.

Un registro sin empresa MUST verse solo en contexto global.

#### Scenario: Equipo compartido
- **GIVEN** un equipo de propietaria A asignado con empresa de uso B
- **WHEN** se consulta con contexto limitado a B
- **THEN** el equipo aparece

#### Scenario: Equipo sin empresa
- **GIVEN** un equipo `en stock` sin empresa propietaria
- **WHEN** se consulta con contexto limitado a A
- **THEN** el equipo no aparece

#### Scenario: Persona en dos empresas
- **GIVEN** una persona vinculada a A y a B
- **WHEN** se consulta con contexto limitado a A
- **THEN** la persona aparece

### Requirement: Filtro sin restricción en el MVP
En el MVP, cualquier usuario autenticado de soporte MUST poder usar el contexto global. La capa MUST obtener el contexto permitido a partir del usuario mediante un único punto. Así, restringir por empresa más adelante solo requiere cambiar ese punto.

#### Scenario: Soporte elige filtrar
- **WHEN** un usuario de soporte pide ver solo la empresa A
- **THEN** la capa aplica el contexto limitado a A

#### Scenario: Punto único de decisión
- **WHEN** se cambia la regla que asigna contextos a los usuarios
- **THEN** todas las consultas de la aplicación respetan la nueva regla sin otros cambios

### Requirement: Accesos directos detectados
El proyecto MUST incluir una verificación automática que falle cuando código de la aplicación fuera de la capa de consulta lea modelos del dominio por un acceso sin filtro. Las migraciones y la propia capa MUST quedar exentas.

#### Scenario: Acceso directo introducido
- **WHEN** un desarrollador agrega en una vista una consulta directa a equipos que no pasa por la capa
- **THEN** la verificación automática del proyecto falla e indica el archivo y la línea
