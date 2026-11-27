# Inventario TI

Sistema de inventario de equipos para un holding (varias empresas).
Backend Django, interfaz de soporte con Django + HTMX + Tailwind,
agente ejecutable en Go (Windows primero).

## Reglas
- Identidad: cada equipo tiene un UUID interno inmutable y una etiqueta de inventario; UUID de BIOS, serie, MAC y hostname son identificadores observados con historial, no la identidad.
- Historial de asignaciones e intervenciones: solo se agrega, nunca se sobrescribe.
- Las claves de recuperación de BitLocker no van en logs, ni en el admin, ni en el inventario general.
- Ningún secreto en el repo.
- Cada cambio pasa por OpenSpec: proponer, revisar, implementar, archivar.