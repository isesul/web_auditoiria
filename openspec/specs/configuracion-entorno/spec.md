# configuracion-entorno Specification

## Purpose

Define cómo obtiene el sistema su configuración y sus secretos: solo desde el entorno, con valores por defecto seguros, Postgres como única base de datos y la localización chilena.

## Requirements

### Requirement: Configuración solo desde el entorno
El sistema MUST leer sus secretos y su configuración dependiente del entorno exclusivamente desde variables de entorno. El repositorio MUST incluir un archivo de ejemplo que documente cada variable sin valores reales y MUST NOT contener secretos.

#### Scenario: Clave secreta tomada del entorno
- **WHEN** la aplicación arranca con `DJANGO_SECRET_KEY` definida
- **THEN** usa ese valor como clave secreta y no existe un valor alternativo escrito en el código

#### Scenario: Archivo de ejemplo sin secretos
- **WHEN** se revisa el archivo `.env.example` del repositorio
- **THEN** documenta todas las variables que lee la aplicación y ninguna contiene un secreto real

#### Scenario: Archivo de entorno local excluido
- **WHEN** un desarrollador crea un archivo `.env` en la raíz del repositorio
- **THEN** git lo ignora

### Requirement: Arranque rechazado si falta una variable obligatoria
El sistema MUST negarse a arrancar cuando falte una variable obligatoria (`DJANGO_SECRET_KEY` o `DATABASE_URL`). El mensaje de error MUST nombrar la variable faltante y MUST NOT mostrar el valor de ninguna otra variable.

#### Scenario: Falta la clave secreta
- **WHEN** la aplicación arranca sin `DJANGO_SECRET_KEY`
- **THEN** el proceso termina con error y el mensaje nombra `DJANGO_SECRET_KEY`

#### Scenario: Falta la conexión a la base de datos
- **WHEN** la aplicación arranca sin `DATABASE_URL`
- **THEN** el proceso termina con error, el mensaje nombra `DATABASE_URL` y no muestra el valor de otras variables

### Requirement: DEBUG apagado por defecto
El modo de depuración MUST quedar apagado cuando `DJANGO_DEBUG` no está definida o tiene un valor no reconocido. Solo `true`, `1` o `yes` (sin distinguir mayúsculas) MUST encenderlo.

#### Scenario: Variable ausente
- **WHEN** la aplicación arranca sin `DJANGO_DEBUG`
- **THEN** el modo de depuración queda apagado

#### Scenario: Valor no reconocido
- **WHEN** la aplicación arranca con `DJANGO_DEBUG=quizas`
- **THEN** el modo de depuración queda apagado

#### Scenario: Valor explícito
- **WHEN** la aplicación arranca con `DJANGO_DEBUG=True`
- **THEN** el modo de depuración queda encendido

### Requirement: Postgres como única base de datos
El sistema MUST usar Postgres en todos los entornos, incluido el desarrollo. Si `DATABASE_URL` apunta a otro motor, MUST negarse a arrancar.

#### Scenario: URL de SQLite
- **WHEN** la aplicación arranca con `DATABASE_URL=sqlite:///db.sqlite3`
- **THEN** el proceso termina con un error que indica que solo se admite Postgres

#### Scenario: URL de Postgres
- **WHEN** la aplicación arranca con una `DATABASE_URL` de Postgres válida y la base está disponible
- **THEN** la aplicación se conecta y puede ejecutar consultas

### Requirement: Localización chilena
El sistema MUST operar con zona horaria `America/Santiago` e idioma `es-cl`. Las fechas y horas MUST guardarse con zona horaria y mostrarse en hora de Santiago.

#### Scenario: Hora mostrada en Santiago
- **WHEN** se muestra al usuario un instante guardado como 2026-01-15 15:00 UTC
- **THEN** se muestra como 2026-01-15 12:00, hora de verano de Santiago

### Requirement: Recursos de interfaz servidos localmente
Las páginas del sistema MUST cargar sus scripts y hojas de estilo desde los estáticos propios y MUST NOT depender de CDN externos.

#### Scenario: Página base sin recursos externos
- **WHEN** se renderiza la plantilla base
- **THEN** HTMX y la hoja de estilos compilada se referencian desde las rutas de estáticos propias, sin URL de terceros
