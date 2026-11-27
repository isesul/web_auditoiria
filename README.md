# Inventario TI

Inventario de equipos para las empresas del holding. Monorepo:

- `backend/`: Django 6.1 (Python 3.12+), Postgres, HTMX y Tailwind.
- `agent/`: ejecutable en Go que corre un técnico en cada equipo.
- `openspec/`: propuestas, specs y diseño de cada cambio.

Operación (respaldo y restauración): ver [`docs/operacion.md`](docs/operacion.md).

## Requisitos

- [uv](https://docs.astral.sh/uv/) (instala Python 3.12+ si hace falta).
- Docker con Compose, o un Postgres 18 accesible.
- Go 1.26+ (solo para el agente).

En Windows se recomienda trabajar dentro de WSL (por ejemplo, AlmaLinux o Ubuntu) con el repositorio clonado o montado allí. Los comandos de este README son para un shell POSIX; las variantes PowerShell se indican cuando existen.

## Puesta en marcha

1. **Variables de entorno.** Copia el ejemplo y completa los valores:

   ```sh
   cp .env.example .env
   ```

   Genera `DJANGO_SECRET_KEY` con una cadena aleatoria larga y elige una clave para Postgres. Usa la misma en `POSTGRES_PASSWORD` y en `DATABASE_URL`. `.env` nunca se sube al repositorio.

2. **Postgres de desarrollo:**

   ```sh
   docker compose up -d --wait
   ```

   El puerto queda publicado solo en `127.0.0.1`. Sin Docker, crea una base y un usuario en tu Postgres y apunta `DATABASE_URL` a ellos. El usuario necesita permiso para crear bases, porque las pruebas crean la suya.

3. **Dependencias y migraciones:**

   ```sh
   cd backend
   uv sync
   uv run python manage.py migrate
   uv run python manage.py createsuperuser
   ```

   Si el repositorio está en un disco de Windows montado en WSL (`/mnt/...`), conviene dejar el entorno virtual en el sistema de archivos de Linux, que es mucho más rápido:

   ```sh
   export UV_PROJECT_ENVIRONMENT="$HOME/.venvs/inventario-backend" UV_LINK_MODE=copy
   ```

4. **Estilos (Tailwind).** El script descarga el CLI standalone fijado, verifica su checksum y compila `backend/static/css/app.css`:

   ```sh
   scripts/tailwind.sh            # o: scripts/tailwind.sh --watch
   ```

   En PowerShell: `scripts\tailwind.ps1` (o `-Watch`).

5. **Servidor:**

   ```sh
   uv run python manage.py runserver
   ```

   El admin queda en <http://127.0.0.1:8000/admin/>.

## Pruebas y calidad

Desde `backend/`:

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Desde `agent/`:

```sh
go build ./...
gofmt -l .        # no debe listar archivos
go vet ./...
```

No hay CI: corre estos comandos antes de cada commit.

## Problemas frecuentes en local

### Postgres no responde tras un reinicio de WSL

**Síntoma:** Django tarda varios minutos y termina con `connection timeout expired`, o `docker` responde `failed to connect to the docker API at unix:///var/run/docker.sock`.

**Causa:** WSL apaga o reinicia la distribución cuando queda inactiva. Si el servicio de Docker no está habilitado en systemd, al volver no hay daemon y, por lo tanto, tampoco Postgres.

**Diagnóstico (dentro de la distribución WSL):**

```sh
docker info --format '{{.ServerVersion}}'   # error = daemon detenido
docker compose ps db                        # vacío o "exited" = Postgres detenido
```

**Solución:**

```sh
sudo systemctl start docker     # solo esta vez
docker compose up -d --wait     # levanta Postgres y espera a que esté healthy
```

Para no repetirlo, habilita Docker una sola vez. Junto con `restart: unless-stopped` en `docker-compose.yml`, Postgres vuelve solo cada vez que arranca la distribución:

```sh
sudo systemctl enable --now docker
```

## Agente

```sh
cd agent
GOOS=windows GOARCH=amd64 go build -ldflags "-X main.version=0.1.0" -o bin/agente.exe ./cmd/agente
```

## Dependencias vendorizadas

- **HTMX:** `backend/static/vendor/htmx/htmx.min.js`. La versión, la fuente y el checksum están en `VERSION` en esa misma carpeta. Para actualizar, reemplaza el archivo y actualiza `VERSION`.
- **Tailwind CLI:** la versión y los checksums están en `scripts/tailwind.sh` y `scripts/tailwind.ps1`. El binario se descarga en `bin/` y no se versiona.
