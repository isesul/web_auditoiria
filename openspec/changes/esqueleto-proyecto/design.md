# Design

## Context

El repositorio solo contiene `CLAUDE.md` y la estructura de OpenSpec. La motivación está en `proposal.md`, sección Why. El comportamiento observable está en `specs/configuracion-entorno/spec.md`. Este documento cubre las decisiones de herramientas y estructura que esas specs no fijan.

Restricciones que condicionan el diseño:
- No puede haber secretos en el repositorio.
- Postgres es obligatorio también en desarrollo, porque el cambio 2 usa triggers y restricciones de exclusión.
- El destino de despliegue no está decidido.
- El equipo trabaja principalmente en Windows.

## Goals / Non-Goals

**Goals:**
- Que un desarrollador nuevo levante el backend con `docker compose up`, un `.env` copiado del ejemplo y un par de comandos documentados.
- Que el modelo de usuario propio exista desde la migración inicial.
- Que pruebas, linter y formato se ejecuten igual en cualquier máquina.

**Non-Goals:**
- Separar settings por entorno (dev/prod). Un único módulo lee el entorno; las diferencias entre entornos son solo valores de variables.
- Contenedorizar el backend. Docker se usa solo para Postgres.
- Cualquier lógica en el agente Go más allá de compilar y mostrar su versión.

## Decisions

### Estructura del monorepo

```
/
+-- backend/
|   +-- pyproject.toml          (dependencias, Ruff, pytest)
|   +-- manage.py
|   +-- config/                 (settings, urls, wsgi, asgi)
|   +-- apps/
|   |   +-- cuentas/            (modelo Usuario)
|   +-- templates/base.html
|   +-- static/vendor/htmx/     (htmx.min.js versionado + VERSION)
|   +-- static_src/             (entrada de Tailwind)
|   +-- tests/
+-- agent/
|   +-- go.mod
|   +-- cmd/agente/main.go      (imprime versión)
+-- scripts/                    (descarga de Tailwind CLI)
+-- docker-compose.yml          (solo Postgres de desarrollo)
+-- .env.example
+-- README.md                   (desarrollo)
+-- docs/operacion.md           (respaldo y restauración)
```

Las apps de dominio del cambio 2 van en `backend/apps/`.

### Gestión de dependencias de Python: uv con `pyproject.toml` y lockfile

**Decisión:** usar `uv`, con un lockfile versionado.

**Por qué:** es rápido en Windows, maneja la versión de Python y fija dependencias transitivas de forma reproducible.

**Alternativa considerada:** pip con `requirements.txt` y pip-tools. Funciona, pero agrega una herramienta extra para el lock.

### Lectura del entorno

**Decisión:** `config/settings.py` lee `os.environ` mediante un helper pequeño que distingue variables obligatorias de opcionales. Una variable obligatoria ausente lanza `ImproperlyConfigured` con el nombre de la variable.

**Base de datos:** `DATABASE_URL` se interpreta con `dj-database-url`. Si el motor resultante no es `django.db.backends.postgresql`, el arranque falla.

**`.env` en desarrollo:** se carga solo si el archivo existe, con `python-dotenv` y sin sobrescribir variables ya definidas. En producción el entorno lo provee quien despliegue.

**Alternativas descartadas:**
- `django-environ`: hace más de lo necesario.
- Variables `POSTGRES_*` separadas: son más verbosas y no aportan nada sobre una URL.

### Modelo de usuario

**Decisión:** `cuentas.Usuario` extiende `AbstractUser` sin campos extra y se declara como `AUTH_USER_MODEL` antes de la primera migración.

Los usuarios son personal de soporte. Las personas que reciben equipos son otro modelo, en el cambio 2. Mezclarlos ataría el inventario a cuentas de acceso que la mayoría de los empleados nunca tendrá.

### Postgres de desarrollo

**Decisión:** `docker-compose.yml` con la imagen `postgres:18` fijada:
- puerto publicado solo en `127.0.0.1`;
- volumen nombrado para los datos;
- credenciales tomadas del `.env`.

El usuario de desarrollo puede crear bases, porque pytest-django crea la base de pruebas.

### Tailwind y HTMX

**Tailwind:** un script en `scripts/` descarga el binario standalone de una versión fijada y verifica su checksum. El binario no se versiona. La compilación (`--watch` en desarrollo y `--minify` para estáticos) escribe en `backend/static/css/`, que está en `.gitignore`.

**HTMX:** `htmx.min.js` de una versión 2.x fijada se versiona en `static/vendor/htmx/`, junto con un archivo `VERSION`. Es un solo archivo pequeño; versionarlo elimina la dependencia de red en tiempo de ejecución, como pide la spec.

### Calidad de código

**Python:** Ruff como linter y formateador, configurado en `pyproject.toml`.

**Go:** `gofmt -l` y `go vet ./...`.

Sin CI, se documentan los comandos en el README. Un hook de pre-commit queda como opcional.

### Pruebas

pytest con pytest-django usando `config.settings`. Las pruebas de arranque, como la de la variable faltante o la de SQLite rechazado, ejecutan `python -c "import django; django.setup()"` en un subproceso con un entorno controlado. Así no contaminan el proceso de pruebas.

### Respaldo y restauración

**Decisión:** `docs/operacion.md` documenta:
- el respaldo con `pg_dump` en formato custom, para restaurar;
- un volcado SQL plano como formato abierto legible;
- la restauración con `pg_restore` sobre una base vacía;
- una verificación posterior: conteo de tablas y migraciones aplicadas.

El procedimiento se valida contra el Postgres de desarrollo.

**Notas a futuro:**
- La llave maestra de BitLocker (cambio 5) tendrá un respaldo separado. El documento deja reservada esa sección.
- La exportación funcional de datos e historial no forma parte de este cambio.

## Risks / Trade-offs

- **[Riesgo] Las versiones fijadas envejecen** (Postgres, HTMX, Tailwind). → **Mitigación:** cada versión queda en un único lugar (compose, `VERSION`, script), así que actualizar es un cambio de una línea.
- **[Riesgo] `docker compose` no está disponible en todas las máquinas Windows.** → **Mitigación:** el README documenta cómo apuntar `DATABASE_URL` a un Postgres local instalado.
- **[Trade-off] Un solo módulo de settings.** No permite comportamientos distintos por entorno más allá de las variables. → **Mitigación:** es intencional; si hace falta, se agregará en el cambio de despliegue.
- **[Riesgo] WSL apaga o reinicia la distribución por inactividad.** Si Docker no está habilitado en systemd, al volver no hay daemon ni Postgres, y Django falla con `connection timeout expired` después de esperar varios minutos. → **Mitigación:** `restart: unless-stopped` en el servicio `db`, para que vuelva junto con el daemon; y una sección del README con el diagnóstico y `sudo systemctl enable --now docker`, que cada desarrollador ejecuta una vez.
- **[Riesgo] Scripts que solo funcionan en un shell.** El equipo usa Windows, pero algunas herramientas asumen sh. → **Mitigación:** los scripts tienen versión PowerShell y versión sh.

## Migration Plan

No aplica: no hay datos ni despliegue previos.
