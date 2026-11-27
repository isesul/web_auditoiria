# Tasks

## 1. Base del repositorio

- [x] 1.1 Crear `.gitignore` en la raíz (excluye `.env`, `backend/static/css/`, binarios de Tailwind y del agente, caches de Python y Go). Verificar: `git check-ignore .env` devuelve la ruta.
- [x] 1.2 Crear `.env.example` con `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `DATABASE_URL` y las credenciales de Postgres de desarrollo, todas con valores de ejemplo no reales y un comentario cada una. Verificar: revisión manual; no contiene secretos reales.

## 2. Postgres de desarrollo

- [x] 2.1 Crear `docker-compose.yml` con `postgres:18`, puerto solo en `127.0.0.1`, volumen nombrado y credenciales desde `.env`. Verificar: `docker compose up -d` y `docker compose exec db psql -U <usuario> -c "select version()"` responde con PostgreSQL 18.
- [x] 2.2 Agregar `restart: unless-stopped` al servicio `db` para que el contenedor vuelva solo cuando arranque el daemon de Docker tras un reinicio de WSL. Verificar: `docker compose config` muestra la política y, tras `docker compose up -d`, `docker inspect` reporta `unless-stopped`.

## 3. Proyecto Django y configuración

- [x] 3.1 Crear `backend/pyproject.toml` con uv: Django `>=6.1,<6.2`, psycopg, dj-database-url y python-dotenv; en dependencias de desarrollo, pytest, pytest-django y Ruff. Python `>=3.12`. Generar el lockfile. Verificar: `uv sync` termina sin errores.
- [x] 3.2 Crear el proyecto en `backend/config/`, con settings que lean el entorno según `specs/configuracion-entorno`: obligatorias, `DEBUG` por defecto apagado, rechazo de motores que no sean Postgres, `America/Santiago` y `es-cl`, `USE_TZ=True`. Verificar: `uv run python manage.py check` pasa con un `.env` válido.
- [x] 3.3 Crear la app `apps/cuentas` con `Usuario(AbstractUser)`, declararla en `AUTH_USER_MODEL` y generar la migración inicial antes de cualquier otra. Verificar: `manage.py migrate` aplica `cuentas.0001` y `manage.py createsuperuser` funciona.
- [x] 3.4 Escribir pruebas con pytest para los escenarios de `configuracion-entorno`. Las de arranque se ejecutan en subproceso: clave faltante, `DATABASE_URL` faltante sin filtrar otros valores, SQLite rechazado, `DEBUG` ausente o no reconocido o explícito, y conexión a Postgres. Agregar una prueba de conversión a hora de Santiago. Verificar: `uv run pytest` pasa.

## 4. Interfaz base: Tailwind y HTMX

- [x] 4.1 Agregar los scripts `scripts/tailwind.ps1` y `scripts/tailwind.sh`, que descargan una versión fijada del CLI standalone y verifican su checksum. Agregar la entrada en `backend/static_src/`. Verificar: el script compila `backend/static/css/app.css`.
- [x] 4.2 Versionar `htmx.min.js` (2.x fijada) en `backend/static/vendor/htmx/` con su archivo `VERSION`. Crear `templates/base.html`, que carga HTMX y el CSS solo desde `{% static %}`. Verificar: una prueba renderiza la plantilla base y comprueba que no hay URL `http(s)://` externas en los `<script>` ni en los `<link>`.

## 5. Agente Go

- [x] 5.1 Crear `agent/go.mod` y `agent/cmd/agente/main.go`, que solo imprime la versión. Verificar: `go build ./...`, `gofmt -l .` sin salida y `go vet ./...` sin errores.

## 6. Calidad de código

- [x] 6.1 Configurar Ruff (lint y formato) en `pyproject.toml`. Verificar: `uv run ruff check .` y `uv run ruff format --check .` pasan sobre todo `backend/`.

## 7. Documentación

- [x] 7.1 Escribir `README.md` de desarrollo: requisitos, copia de `.env`, compose, `uv sync`, migraciones, Tailwind, pruebas, lint y alternativa sin Docker. Verificar: seguir el README desde un clon limpio deja el servidor corriendo y `pytest` en verde.
- [x] 7.2 Escribir `docs/operacion.md` con respaldo (`pg_dump` en formato custom y en SQL plano), restauración (`pg_restore` sobre una base vacía) y verificación posterior. Dejar reservada la sección del respaldo de la llave de BitLocker. Verificar: ejecutar el procedimiento contra el Postgres de desarrollo y confirmar que la base restaurada tiene las mismas migraciones aplicadas.
- [x] 7.3 Agregar al README la sección "Problemas frecuentes en local": cuando WSL reinicia la distribución y el daemon de Docker no arranca solo, hay que diagnosticarlo (`docker info`, `docker compose ps`) y resolverlo (`sudo systemctl start docker`, o `enable --now` para dejarlo permanente, y luego `docker compose up -d --wait`). Incluir el síntoma en Django (`connection timeout expired`). Verificar: los comandos documentados, ejecutados en AlmaLinux, levantan `db` en estado healthy.

## Workflow follow-up

- Revisar el cambio, archivarlo con `openspec archive esqueleto-proyecto` y verificar que `openspec/specs/configuracion-entorno/spec.md` quedó creado.
