# NexoVitalis360

Sistema integral de gestión clínica, terapéutica (pediatría, psicología, nutrición, lenguaje) y administrativa, con atención presencial, virtual y a domicilio.

Monorepo:

```
nexovitalis360/
├── docker-compose.yml     # PostgreSQL 16 + Redis 7.2
├── .env.example           # variables de entorno (copiar a .env)
├── backend/               # Django 5 + DRF + SimpleJWT
│   ├── config/            # settings, urls, asgi/wsgi, celery
│   └── apps/              # core, filiacion, citas
└── frontend/              # React 18 + TypeScript + Vite + Tailwind
    └── src/
```

## Requisitos

| Herramienta | Versión | Para qué |
| :--- | :--- | :--- |
| Docker Desktop | reciente | PostgreSQL y Redis |
| Python | 3.12 | Backend |
| Node.js | 20 LTS o superior | Frontend |
| Git | cualquiera | Control de versiones |

> En Windows, abre Docker Desktop antes de ejecutar cualquier comando `docker compose`.

---

## 1. Primera instalación (solo una vez)

Todos los comandos son para **PowerShell** en Windows. Donde veas `<RUTA_DEL_PROYECTO>`, usa la carpeta donde clonaste o copiaste el proyecto.

### 1.1 Variables de entorno

```powershell
cd <RUTA_DEL_PROYECTO>
Copy-Item .env.example .env
```

Revisa `.env` y cambia las contraseñas si lo deseas. Los valores por defecto sirven para desarrollo local.

### 1.2 Base de datos y Redis

```powershell
docker compose up -d
docker compose ps
```

Espera a que `postgres` y `redis` aparezcan como `healthy`.

### 1.3 Backend

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python --version
pip install -r requirements.txt
python manage.py check
python manage.py migrate
python manage.py seed_inicial --username admin --email admin@nexovitalis.pe --password "Cambiar_123!"
```

- `py -3.12` usa el lanzador de Python de Windows para crear el entorno con Python 3.12, aunque tengas otras versiones instaladas. `python --version` debe mostrar `3.12.x` con el entorno activado.
- Las migraciones ya vienen en el repositorio: **no** ejecutes `makemigrations` en una instalación nueva.
- `seed_inicial` crea los 7 roles institucionales y el usuario Gerente General. Es idempotente: si el usuario ya existe, no lo modifica.

Si PowerShell bloquea la activación del entorno virtual:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

### 1.4 Frontend

```powershell
cd ..\frontend
npm install
```

---

## 2. Uso diario (levantar todo)

Abre **3 terminales** de PowerShell.

**Terminal 1: PostgreSQL y Redis**

```powershell
cd <RUTA_DEL_PROYECTO>
docker compose up -d
docker compose ps
```

**Terminal 2: backend**

```powershell
cd <RUTA_DEL_PROYECTO>\backend
.venv\Scripts\Activate.ps1
python manage.py runserver 0.0.0.0:8000
```

**Terminal 3: frontend**

```powershell
cd <RUTA_DEL_PROYECTO>\frontend
npm run dev
```

Abre <http://localhost:5173> e inicia sesión.

| Dato | Valor |
| :--- | :--- |
| Usuario de desarrollo | `admin` |
| Contraseña de desarrollo | `Cambiar_123!` |
| Frontend | <http://localhost:5173> |
| API | <http://localhost:8000/api/v1/> |

Vite redirige `/api` hacia `http://localhost:8000`, por lo que no necesitas configurar CORS en desarrollo.

---

## 3. Apagar

1. En las terminales del backend y del frontend: `Ctrl + C`.
2. Desde la raíz del proyecto:

```powershell
docker compose stop
```

> **Nunca uses `docker compose down -v`.** Elimina los volúmenes y borra todos los datos (usuarios, pacientes, citas y auditoría). Usa siempre `stop`.

---

## 4. Después de actualizar el código

Cuando se añadan modelos o paquetes nuevos (por ejemplo, tras hacer `git pull`):

```powershell
cd backend
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate

cd ..\frontend
npm install
```

---

## 5. Pruebas

```powershell
cd backend
.venv\Scripts\Activate.ps1
python manage.py test
```

Notas:

- Usa `TestCase`, no `TransactionTestCase`: el `TRUNCATE` entre pruebas choca con el trigger de inmutabilidad de `TB_AUDITORIA_LOGS`.
- Para el frontend: `npm run typecheck` verifica los tipos de TypeScript.

---

## 6. Opcional

### Tareas asíncronas (Celery)

Los recordatorios y reintentos usan Celery con Redis. Solo hace falta levantarlo cuando pruebes esas funciones. En Windows, el worker necesita el pool `solo`:

```powershell
cd backend
.venv\Scripts\Activate.ps1
celery -A config worker -l info --pool=solo
```

### Almacenamiento de archivos (MinIO / S3)

Si no defines `MINIO_ENDPOINT_URL` en `.env`, los archivos (consentimientos firmados, PDF) se guardan en disco local. En ese modo el enlace "Abrir" del consentimiento no funciona, porque no hay servidor de `/media/`. Para probarlo completo, levanta MinIO y configura las variables de conexión.

---

## 7. Solución de problemas

| Síntoma | Causa probable | Solución |
| :--- | :--- | :--- |
| `docker compose` falla o no conecta | Docker Desktop no está iniciado | Abre Docker Desktop y espera a que esté en marcha |
| El backend no conecta a la base de datos | PostgreSQL aún no está `healthy` | Ejecuta `docker compose ps` y espera |
| Error de Redis al iniciar sesión | Redis apagado o contraseña distinta | Verifica `docker compose ps` y que `REDIS_PASSWORD` en `.env` coincida |
| Te redirige al login al recargar | Los tokens viven en `sessionStorage` y se pierden al cerrar la pestaña | Comportamiento esperado: inicia sesión de nuevo |
| `npm install` muestra vulnerabilidades | Provienen de herramientas de desarrollo (Vite/esbuild) | Verifica con `npm audit --omit=dev`. **No** uses `npm audit fix --force` |
| Aviso `install-scripts` de esbuild | Script `postinstall` sin aprobar | Ignóralo; si `npm run dev` falla, ejecuta `npm install-scripts approve esbuild` |
| Cuenta bloqueada (HTTP 423) | 5 intentos fallidos consecutivos | Espera 15 minutos, o borra la clave `auth:bloqueo:<usuario>` en Redis |

---

## 8. Reglas del proyecto (resumen)

- **Borrado lógico:** nunca se elimina físicamente. Todas las tablas tienen `eliminacion_logica` y los managers filtran los registros eliminados.
- **Auditoría inmutable:** toda operación CUD se registra en `TB_AUDITORIA_LOGS` dentro de `transaction.atomic()`. La tabla es append-only (ORM y triggers en PostgreSQL).
- **Usa siempre `instancia.save()`:** `bulk_create`, `bulk_update` y `QuerySet.update()` no pasan por la auditoría.
- **SQL crudo:** cita las tablas con comillas dobles (`"TB_USUARIOS"`).
- **Producción:** Django debe conectarse con un rol de base de datos distinto al propietario de las tablas, para que el `REVOKE` sobre `TB_AUDITORIA_LOGS` sea efectivo.

## 9. Gobernanza (PKG-06)

Las rutas de Gobernanza reutilizan la sesión institucional. Gerencia administra usuarios y la matriz de permisos. La matriz controla el acceso a los módulos y cada módulo conserva sus reglas por rol, área y titularidad. Al suspender una cuenta o cambiar su contraseña se revocan sus sesiones anteriores.

El monitor permite reencolar mensajes fallidos. Celery Beat concilia los recordatorios cada 15 minutos y despacha las filas pendientes cada minuto. La política aplica un primer intento y hasta tres reintentos a los 2, 10 y 30 minutos. La recepción identifica los fallos desde el monitor. Para envíos reales se configura SMTP o `apps.gobernanza.mensajeria.NotificadorTwilio` con las variables de `.env.example`. WhatsApp requiere un remitente autorizado y una plantilla institucional para los envíos que inicie la institución. El canal telefónico predeterminado es WhatsApp y puede cambiarse a SMS mediante `CITAS_CANAL_TELEFONO`. El adaptador de desarrollo simula ambos canales. Beat consulta el estado de entrega de los mensajes Twilio.

Las notificaciones virtuales incluyen el enlace firmado de PKG-04 cuando la sala está lista. Mientras se aprovisiona, pueden incluir el portal autenticado configurado en `PUBLIC_APP_URL`. `TELEMEDICINA_FRONTEND_URL` permite definir la base pública de los enlaces de teleconsulta y encuesta. El monitor también muestra invitaciones de encuesta y alertas de calidad. La auditoría usa la IP de conexión y admite la IP reenviada cuando el proxy inmediato figura en `AUDITORIA_PROXIES_CONFIABLES`.

El BI usa períodos en hora de Lima. En ocupación, un filtro de modalidad restringe los slots ocupados, cuya base son los slots habilitados. El reporte usa la fecha de emisión para comprobantes aceptados por SUNAT y el mes liquidado para honorarios. Para períodos parciales o filtros por modalidad, el neto se prorratea según los honorarios de las citas incluidas en el detalle. El CSAT combina con igual peso las puntuaciones de atención y plataforma de las encuestas respondidas. Aplica los filtros de fecha de cita, área, especialidad, especialista y modalidad del BI. El tablero y las exportaciones incluyen ambos promedios y el número de respuestas.
