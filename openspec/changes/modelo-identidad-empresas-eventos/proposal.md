# Proposal

## Why

Los equipos son un activo compartido entre las empresas del holding y cambian de manos sin que soporte siempre se entere. Cuando un empleado se va, entrega el equipo, pero a veces nadie avisa a soporte. Meses después, al llegar un empleado nuevo, se respalda y se formatea el equipo antes de entregarlo. Por eso el modelo de datos debe aceptar hechos registrados mucho después de ocurrir sin perder el historial. También debe tratar los cambios de placa madre como reparaciones del mismo equipo. Si la identidad, las fechas y el historial se definen mal desde el principio, los errores quedan grabados en los datos y cuesta corregirlos.

## What Changes

**Vocabulario.** Las specs usan estos términos de forma estricta:
- **Asignación**: el equipo se entrega físicamente a una persona. La entrega y el inicio de la asignación son el mismo hecho. No existe un estado "reservado".
- **Devolución**: la persona devuelve el equipo; cierra la asignación.
- **Intervención**: trabajo hecho sobre un equipo, como respaldo de datos, formateo o reparación. Es un hecho con fecha, no un estado. El avance del trabajo vive en Jira.
- **Comentario**: nota libre con fecha sobre un equipo, en cualquier estado. Sirve, por ejemplo, para registrar piezas retiradas de un equipo de baja.
- **Baja**: el equipo se retira del inventario (por obsolescencia, robo, pérdida u otro motivo registrado en Jira). Una baja no es una devolución y se puede revertir: el equipo vuelve con un reingreso o una asignación.

**Equipos**
- UUID interno inmutable, generado al ingresar al inventario.
- Etiqueta de inventario legible y única (ej. `INV-000123`), tomada de una secuencia de la base de datos.
- Tipo, marca y modelo. Fecha de compra y fin de garantía son opcionales.
- Identificadores observados en una tabla aparte, con fecha de inicio y término: UUID de BIOS, número de serie, MAC y hostname. No son la identidad del equipo.
- Estado de identidad: `ok`, `pendiente de revisión` o `duplicado`. Las reglas que lo asignan automáticamente pertenecen a `enrolamiento-ingesta-agente`.
- Ciclo de vida permisivo con cuatro estados: en stock, asignado, devuelto (pendiente de preparación) y de baja. Ningún estado es terminal:
  - se puede asignar desde cualquier estado;
  - se puede dar de baja desde cualquier estado, siempre con la clave del ticket de Jira;
  - un equipo de baja vuelve por reingreso o por asignación, también con ticket;
  - marcar la preparación terminada (de devuelto a en stock) es opcional.
- Empresa propietaria: dato opcional e informativo, sin reglas. Su cambio se registra como cualquier actualización de datos, sin un tipo de evento especial.

**Empresas y personas**
- Vínculo muchos a muchos simple entre personas y empresas, sin vigencia. Cada cambio de vínculo genera un evento.

**Asignaciones**
- Fechas efectivas de inicio y de término. Nunca se borran.
- Cada asignación guarda una copia de la empresa de uso. Esa empresa se valida contra los vínculos de la persona solo al crear la asignación.
- No puede haber dos asignaciones superpuestas para el mismo equipo. La base de datos lo garantiza con una restricción de exclusión.
- Una devolución no puede ser anterior al inicio de su asignación.
- Si se asigna un equipo que aún figura asignado a otra persona (porque nadie avisó la devolución), la asignación anterior se cierra con "término inferido" en la fecha de inicio de la nueva. No se inventa una fecha de devolución.
- Dar de baja un equipo asignado cierra su asignación con la fecha de la baja.
- Un equipo de reemplazo es una asignación normal de otro equipo, con la clave del ticket como referencia.

**Intervenciones**
- Se registran con:
  - fecha efectiva;
  - subtipo: reparación, respaldo de datos, formateo u otro;
  - descripción;
  - clave opcional del ticket de Jira, guardada como texto y sin vínculo con ninguna tabla.
- No cambian el ciclo de vida.
- No impiden la devolución ni la baja.
- No se registran sobre equipos de baja. Para esos equipos existen los comentarios: texto libre con ticket opcional, permitidos en cualquier estado.

**Eventos**
- Fecha efectiva declarada, que puede ser pasada, y fecha de registro puesta por el sistema.
- Actor: un usuario, el agente o el sistema/importación.
- Tipos de evento:
  - alta;
  - actualización de datos;
  - cambio de identificador;
  - cambio de placa;
  - cambio de estado de identidad;
  - asignación;
  - devolución;
  - cambio de ciclo de vida (preparación terminada, baja o reingreso);
  - intervención;
  - comentario;
  - cambio de vínculo;
  - corrección.
- Todo cambio de estado crea su evento en la misma transacción y por una única vía. Una prueba lo verifica.
- Para corregir un error se registra un evento de corrección. Ese evento referencia al evento original y exige un motivo. Lo que significa corregir cada tipo de evento está definido en las specs.
- La inmutabilidad se refuerza en tres capas:
  - un trigger de Postgres en una migración reversible, que rechaza la modificación, el borrado y el vaciado (TRUNCATE) de eventos;
  - una protección en los modelos de Django;
  - un admin de solo lectura.

**Acceso por empresa**
- Una capa de consulta única con filtro por empresa. En el MVP es solo un filtro, no un límite de seguridad, pero queda preparada para restringir el acceso más adelante.

**Exportabilidad**
- Los datos y el historial quedan en tablas relacionales documentadas, sin formatos opacos. Así, una exportación completa a formatos abiertos se puede construir sin migrar datos.
- La exportación misma no forma parte de este cambio.

**Fuera de alcance**
- Importación desde Excel.
- Reglas de identidad a) a e).
- Fusión de registros duplicados de un mismo equipo (estado "fusionado" e historial unificado), que va en `enrolamiento-ingesta-agente`.
- Enrolamiento y tokens del agente.
- Informe de equipos asignados sin actividad.
- Bóveda de BitLocker.
- Pantallas de soporte.
- Integración con Jira y copia local de tickets.
- Jira Assets como fuente de verdad.

## Capabilities

### New Capabilities
- `equipos`: identidad del equipo (UUID interno y etiqueta tomada de una secuencia), datos descriptivos, identificadores observados con historial, cambio de placa, estado de identidad, ciclo de vida con sus transiciones y empresa propietaria informativa.
- `empresas-personas`: empresas del holding, personas y su vínculo muchos a muchos sin vigencia.
- `asignaciones`: asignación y devolución de equipos a personas con fechas efectivas, empresa de uso copiada, cierre inferido y cierre por baja, sin superposición y sin borrado.
- `intervenciones`: registro de intervenciones y comentarios sobre un equipo, con clave opcional de ticket de Jira, sin efecto en el ciclo de vida.
- `historial-eventos`: eventos inmutables con fecha efectiva, fecha de registro y actor; una única vía de cambio transaccional; semántica de corrección por tipo; coherencia temporal y protección en la base y en la aplicación.
- `acceso-por-empresa`: capa de consulta única que filtra por empresa y permite restringir el acceso más adelante.

### Modified Capabilities
<!-- Ninguna: no existen specs previas. -->

## Impact

- Nuevas apps de dominio en `backend/` con sus migraciones. Incluye SQL específico de Postgres:
  - la extensión `btree_gist`;
  - la secuencia de etiquetas;
  - la restricción de exclusión;
  - el trigger de inmutabilidad.
- Admin de Django con los eventos en modo solo lectura.
- Depende de `esqueleto-proyecto`: Postgres, modelo de usuario propio, pytest y zona horaria.
- Es la base de varios cambios posteriores:
  - `importacion-excel`: usará el actor sistema/importación y las fechas efectivas pasadas;
  - `enrolamiento-ingesta-agente`: usará los identificadores observados, el estado de identidad y el actor agente;
  - `integracion-jira`: usará las claves de ticket guardadas como texto.
