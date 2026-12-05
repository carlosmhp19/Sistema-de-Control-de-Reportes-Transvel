# Sistema TransVel - Departamento de Sistemas

Aplicacion de escritorio para controlar solicitudes de soporte, inventario de
activos, correcciones, mantenimiento preventivo, notas internas y reportes de
TransVel C.A., La Caramuca. Se utiliza Tkinter para abrir una ventana local y
PostgreSQL para conservar registros, roles y bitacoras.

## Funcionalidad disponible

- Login obligatorio y alta controlada del primer administrador (cedula
  reservada `28779488`); contrasenas almacenadas como hash.
- Roles verificados contra PostgreSQL. El Administrador gestiona cuentas,
  activos, solicitudes, correcciones, mantenimiento y reportes. El Usuario
  normal crea y consulta unicamente sus solicitudes, adjunta evidencia,
  elimina sus propias solicitudes y califica tickets cerrados.
- Inventario con ficha tecnica y cronologia de tickets/correcciones/
  mantenimientos.
- Tickets con prioridades, flujo de estados, asignacion de administrador,
  historial de cambios, adjuntos y calificacion.
- Correcciones por error de usuario, ajuste administrativo o correccion de
  sistema, evidencias antes/despues y exportacion de caso en PDF.
- Planes de mantenimiento preventivo con ejecuciones y checklist requerido
  antes de completarlas.
- Notas internas, articulos de conocimiento con control de publicacion,
  metricas mensuales, fallas recurrentes, salud del inventario y exportacion
  tabular CSV.
- Eliminacion logica con motivo y autor; el historial no se borra. La cuenta
  del usuario se desactiva al eliminarla y no se permite desactivar al ultimo
  administrador.

El esquema no inserta usuarios, activos ni tickets de demostracion. Solo crea
catalogos fijos requeridos por el sistema.

## Requisitos

- Windows 10/11.
- Python 3.10+ con Tcl/Tk.
- PostgreSQL 12+.

## Instalacion y primer inicio

Desde PowerShell, en la carpeta del proyecto:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -e .
```

1. Crea una base de datos vacia llamada `transvel_sistemas` con pgAdmin o
   PostgreSQL. Por ejemplo, si `psql` esta en el `PATH`:

   ```powershell
   psql -U postgres -c "CREATE DATABASE transvel_sistemas;"
   ```

2. Crea la configuracion local fuera del repositorio y edita su conexion:

   ```powershell
   New-Item -ItemType Directory -Force "$env:APPDATA\TransVel"
   Copy-Item .\.env.example "$env:APPDATA\TransVel\.env"
   notepad "$env:APPDATA\TransVel\.env"
   ```

   Sustituye `DATABASE_URL` por las credenciales de un usuario PostgreSQL con
   permisos para crear las tablas del esquema. No compartas ese archivo ni
   incluyas credenciales en el codigo fuente.

3. Instala el esquema inicial. El comando se niega a instalarlo si ya encuentra
   tablas principales del sistema; nunca elimina ni reinicializa datos:

   ```powershell
   py -m mantenimiento.db.initialize
   ```

4. Inicia la aplicacion:

   ```powershell
   py -m mantenimiento.ui.desktop
   ```

5. En la pantalla inicial, selecciona **Configuracion inicial del
   administrador**. La cedula `28779488` se asigna automaticamente. Luego el
   administrador inicia sesion y crea las cuentas de los usuarios normales y
   demas administradores. Cada cedula debe tener exactamente ocho digitos.

Tambien estan disponibles los comandos instalados `transvel` y
`transvel-init-db`.

## Archivos y responsabilidades

- `database/schema_transvel.sql`: tablas, relaciones, catalogos, restricciones,
  vistas, reglas de integridad, trazabilidad y triggers PostgreSQL.
- `src/mantenimiento/db/initialize.py`: instalacion explicita del esquema sobre
  una base vacia, sin borrar datos.
- `src/mantenimiento/config.py`: carga `DATABASE_URL` desde
  `%APPDATA%\TransVel\.env`, el directorio del ejecutable o el `.env` local.
- `src/mantenimiento/repositories/`: SQL parametrizado y acceso a PostgreSQL.
- `src/mantenimiento/services/`: autenticacion, permisos, validaciones,
  almacenamiento de adjuntos y generacion de PDF.
- `src/mantenimiento/domain/`: identidad autenticada y estados/prioridades de
  tickets.
- `src/mantenimiento/ui/desktop.py`: punto de entrada; siempre muestra primero
  el login.
- `src/mantenimiento/ui/login_window.py`: seleccion de rol, autenticacion y
  alta del primer administrador.
- `src/mantenimiento/ui/main_window.py`: paneles separados por rol y formularios
  de trabajo.
- `src/mantenimiento/ui/assets/`: identidad grafica TransVel suministrada.

## Adjuntos

Se permiten JPG, JPEG, PNG, PDF, TXT, DOCX, XLSX y CSV, con maximo de 25 MB por
archivo. El binario se guarda con un nombre generado por la aplicacion y la
base conserva metadatos y SHA-256. Por defecto se usa
`%APPDATA%\TransVel\files`. En un despliegue con varias estaciones configura
`TRANSVEL_ATTACHMENTS_DIR` en `.env` con una carpeta compartida accesible desde
todos los equipos; la base de datos por si sola no comparte archivos locales.

## Crear el ejecutable en el Escritorio

Instala el extra de empaquetado:

```powershell
py -m pip install -e ".[build]"
```

Genera un ejecutable de un solo archivo, con el SQL y el logo incluidos, sin
incorporar credenciales:

```powershell
pyinstaller --noconfirm --clean --onefile --windowed `
  --name TransVel `
  --paths .\src `
  --distpath "$env:USERPROFILE\Desktop" `
  --workpath .\build\pyinstaller `
  --specpath .\build\pyinstaller `
  --add-data ".\database\schema_transvel.sql;database" `
  --add-data ".\src\mantenimiento\ui\assets;mantenimiento\ui\assets" `
  --collect-all reportlab `
  .\src\mantenimiento\ui\desktop.py
```

El resultado es `%USERPROFILE%\Desktop\TransVel.exe`. Configura
`%APPDATA%\TransVel\.env` en el equipo antes de iniciar el ejecutable.

## Pruebas

```powershell
py -m unittest discover -s tests -v
```

Las pruebas unitarias no requieren PostgreSQL. En este proyecto la ejecucion
contra un servidor real es una validacion de despliegue separada: antes de uso
diario, instala el esquema en la base de pruebas e inspecciona el flujo con una
cuenta de cada rol.
