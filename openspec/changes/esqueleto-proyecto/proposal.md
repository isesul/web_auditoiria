# Proposal

## Why

El repositorio está vacío. Los cambios siguientes necesitan una base común: estructura de carpetas, configuración sin secretos en el repo, Postgres, modelo de usuario propio, herramientas de prueba y estilo, y un procedimiento para respaldar y restaurar la base. Algunas de estas decisiones, como el modelo de usuario, solo pueden tomarse antes de la primera migración. Por eso este cambio va primero.

## What Changes

- Monorepo con dos raíces: `backend/` (proyecto Django) y `agent/` (módulo Go con su estructura inicial y sin lógica).
- Django fijado como `>=6.1,<6.2`, sobre Python 3.12 o superior, sin apps de dominio.
- Modelo de usuario propio (`AUTH_USER_MODEL`), definido antes de la primera migración. Los usuarios son el personal de soporte y son distintos de las personas a las que se asignan equipos.
- Zona horaria `America/Santiago` e idioma `es-cl`.
- Configuración leída exclusivamente desde variables de entorno, con un `.env.example` documentado y sin valores reales:
  - la aplicación no arranca si falta una variable obligatoria;
  - `DEBUG` queda apagado cuando la variable no existe;
  - la aplicación no arranca si la base de datos configurada no es Postgres.
- Postgres como única base de datos, también en desarrollo (sin SQLite).
- Docker Compose solo para levantar Postgres de desarrollo.
- Tailwind compilado con su CLI independiente (sin Node ni npm).
- HTMX servido como archivo local desde los estáticos, sin CDN.
- pytest con pytest-django como runner de pruebas del backend.
- Linter y formateador: Ruff para Python; `gofmt` y `go vet` para Go.
- `.gitignore` que excluye `.env`, artefactos de compilación y binarios del agente.
- README de desarrollo y README de operación. El de operación describe el respaldo y la restauración de la base en formato abierto, independiente del destino de despliegue. Es la primera pieza del requisito transversal de exportación y respaldo.

**Fuera de alcance:**
- CI.
- Despliegue y destino de producción; será un cambio aparte cuando se decida.
- Apps de dominio, pantallas y lógica del agente.
- La exportación completa de datos e historial (ver la propuesta del cambio 2).

## Capabilities

### New Capabilities
- `configuracion-entorno`: cómo obtiene el sistema su configuración y sus secretos (solo desde el entorno), qué valores seguros asume por defecto, qué base de datos acepta y con qué zona horaria e idioma opera.

### Modified Capabilities
<!-- Ninguna: no existen specs previas. -->

## Impact

- Código nuevo:
  - `backend/` y `agent/`;
  - en la raíz: `.gitignore`, `.env.example`, `docker-compose.yml` de desarrollo y los README de desarrollo y operación.
- Dependencias: Django `>=6.1,<6.2`, psycopg, dj-database-url, pytest, pytest-django, Ruff, binario de Tailwind CLI, HTMX vendorizado y toolchain de Go.
- Entorno de desarrollo: requiere Docker o una instancia de Postgres accesible.
- Secuencia de cambios:
  1. **esqueleto-proyecto** (este cambio)
  2. modelo-identidad-empresas-eventos
  3. importacion-excel
  4. enrolamiento-ingesta-agente
  5. boveda-bitlocker
  6. interfaz-soporte
  7. integracion-jira
