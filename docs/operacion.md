# Operación

Procedimientos de respaldo y restauración de la base de datos. No dependen de dónde esté desplegado el sistema; el cambio de despliegue fijará la frecuencia, la retención y la ubicación de los respaldos.

Los respaldos contienen datos personales (personas, asignaciones). Guárdalos con el mismo cuidado que la base y nunca en el repositorio.

## Variables usadas

Los ejemplos usan las variables de `.env`:

- `POSTGRES_USER`, `POSTGRES_DB`: con el Postgres de desarrollo de Docker Compose.
- `DATABASE_URL`: con cualquier otro Postgres.

Para cargarlas en el shell:

```sh
set -a; . ./.env; set +a
```

`pg_dump` y `pg_restore` deben tener una versión igual o superior a la del servidor (hoy, Postgres 18). Con Docker Compose se usan los del contenedor, que coinciden siempre.

## Respaldo

Se generan dos archivos:

| Archivo | Formato | Para qué |
|---|---|---|
| `.dump` | custom de `pg_dump`, comprimido | restauración |
| `.sql` | SQL plano, abierto | lectura e inspección; también se puede restaurar con `psql` |

**Con Docker Compose:**

```sh
FECHA=$(date +%F)
docker compose exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc > "respaldo-$FECHA.dump"
docker compose exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner > "respaldo-$FECHA.sql"
```

**Con otro Postgres:**

```sh
pg_dump "$DATABASE_URL" -Fc -f "respaldo-$FECHA.dump"
pg_dump "$DATABASE_URL" --no-owner -f "respaldo-$FECHA.sql"
```

Comprueba que el respaldo se puede leer:

```sh
pg_restore --list "respaldo-$FECHA.dump" | head
```

## Restauración

Restaura **siempre sobre una base vacía**. Desde el cambio `modelo-identidad-empresas-eventos`, la tabla de eventos rechaza `UPDATE`, `DELETE` y `TRUNCATE`, así que no se puede "limpiar" una base existente para restaurar encima.

**Con Docker Compose** (ejemplo: base nueva `inventario_restaurada`):

```sh
docker compose exec -T db createdb -U "$POSTGRES_USER" inventario_restaurada
docker compose exec -T db pg_restore -U "$POSTGRES_USER" -d inventario_restaurada \
  --no-owner --exit-on-error < "respaldo-$FECHA.dump"
```

**Con otro Postgres:**

```sh
createdb "<base-nueva>"   # con los parámetros de conexión que correspondan
pg_restore -d "<url-de-la-base-nueva>" --no-owner --exit-on-error "respaldo-$FECHA.dump"
```

Para poner en uso la base restaurada, apunta `DATABASE_URL` a ella y reinicia la aplicación.

## Verificación posterior

Compara la base de origen con la restaurada. La cantidad de migraciones aplicadas debe coincidir:

```sh
for BASE in "$POSTGRES_DB" inventario_restaurada; do
  docker compose exec -T db psql -U "$POSTGRES_USER" -d "$BASE" -tAc \
    "select '$BASE', count(*) from django_migrations"
done
```

Además, con `DATABASE_URL` apuntando a la base restaurada:

```sh
cd backend
uv run python manage.py showmigrations --plan | grep -c '\[ \]'   # debe imprimir 0
uv run python manage.py check
```

Cuando existan datos de dominio, compara también los conteos de las tablas principales: equipos, asignaciones y eventos.

## Llave maestra de BitLocker

*Reservado.* El cambio `boveda-bitlocker` cifrará las claves de recuperación con una llave maestra que vive fuera de la base y del repositorio. Un respaldo de la base sin esa llave no permite leer las claves, así que la llave tendrá su propio procedimiento de respaldo, documentado aquí.

## Privilegios del rol de base de datos

*Pendiente del cambio de despliegue.* La aplicación debe conectarse con un rol que no sea dueño de las tablas. Sobre la tabla de eventos, ese rol solo debe tener `SELECT` e `INSERT`. Las migraciones deben ejecutarse con otro rol. Si no, el dueño puede desactivar el trigger de inmutabilidad.
