# SQL Chatbot API — Monitoreo de Redes

API REST con FastAPI para interactuar con el chatbot de monitoreo de redes SD-WAN. Consulta incidencias, alertas y estadísticas de red mediante lenguaje natural, con soporte de streaming en tiempo real.

## 🚀 Características

- **Agente SQL con LangGraph**: Agente ReAct que genera y ejecuta consultas SQL automáticamente sobre Azure SQL Server
- **Streaming SSE**: Respuestas en tiempo real mediante Server-Sent Events
- **Persistencia de Conversaciones**: Historial almacenado en Azure SQL (no en memoria); conversaciones sobreviven reinicios
- **Threads por Usuario**: Generación determinista de Thread ID por `user_id` + fecha, permitiendo continuidad diaria
- **Sistema de Cuotas**: Control de interacciones mensuales con reset automático el 1° de cada mes
- **Async/Await**: Todas las operaciones son asíncronas; operaciones bloqueantes en threadpool
- **Validación Pydantic**: Validación automática de requests/responses
- **LangSmith Integration**: Trazabilidad opcional de conversaciones

## 📁 Estructura del Proyecto

```
.
├── src/
│   ├── __init__.py
│   ├── router.py              # Endpoints de la API
│   ├── schemas.py             # Modelos Pydantic
│   ├── service.py             # Lógica de negocio (singleton)
│   ├── dependencies.py        # Dependencias de rutas
│   ├── constants.py           # Códigos de error
│   ├── quota_service.py       # Lógica de cuotas
│   ├── quota_repository.py    # Acceso a datos de cuotas
│   ├── quota_exceptions.py    # Excepciones de cuotas
│   └── check_db_connection.py # Validación de conexión DB
├── sql_agent/
│   ├── agent.py               # Inicialización del agente LangGraph
│   ├── llm.py                 # Inicialización del LLM
│   ├── db.py                  # Pool de conexiones Azure SQL
│   ├── prompts.py             # System prompt del agente
│   ├── thread_manager.py      # Gestión de threads y checkpoints
│   ├── checkpoint_config.py   # AzureSQLCheckpointSaver
│   ├── langsmith_config.py    # Configuración de trazabilidad
│   └── SQL/
│       ├── config_sql.py      # Configuración de conexión SQL
│       └── init_db.py         # Inicialización de tablas
├── config.py                  # AppConfig (Pydantic BaseSettings)
├── settings.py                # Settings del agente SQL
├── main.py                    # Lifespan, inicialización FastAPI
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

## 🛠️ Instalación

### 1. Instalar dependencias

```bash
pip install -r requirements.txt
```

### 2. Configurar variables de entorno

Crear archivo `.env` en la raíz del proyecto:

```env
# --- OpenAI / Azure OpenAI (requerido uno de los dos) ---
OPENAI_API_KEY=your-api-key

# Azure OpenAI (opcional, tiene prioridad si se configura)
AZURE_OPENAI_ENDPOINT=https://your-endpoint.openai.azure.com/
AZURE_OPENAI_DEPLOYMENT_NAME=your-deployment
OPENAI_API_VERSION=2024-02-15-preview

# --- Modelo ---
LC_MODEL=gpt-4.1
LC_TEMPERATURE=0
REASONING_EFFORT=low

# --- Azure SQL (requerido) ---
AZURE_SQL_SERVER=your-server.database.windows.net
AZURE_SQL_DATABASE=your-database
AZURE_SQL_USER=your-user
AZURE_SQL_PASSWORD=your-password
AZURE_SQL_PORT=1433
AZURE_SQL_SCHEMA=dbo
# AZURE_SQL_TABLE=Consolidado_Incidencias   # Opcional: limitar a una tabla

# --- Agente SQL ---
SQL_AGENT_TOP_K=7

# --- Checkpoints (persistencia de conversaciones) ---
CHECKPOINT_SCHEMA=PERSISTENCE_IA
CHECKPOINT_TABLE_NAME=CHECKPOINTS
CHECKPOINT_BLOBS_TABLE_NAME=CHECKPOINT_BLOBS
CHECKPOINT_WRITES_TABLE_NAME=CHECKPOINT_WRITES

# --- LangSmith (opcional) ---
LANGSMITH_TRACING=false
LANGSMITH_API_KEY=your-langsmith-key
LANGSMITH_PROJECT=sql-chatbot-monitoring
LANGSMITH_ENDPOINT=https://api.smith.langchain.com

# --- App ---
APP_HOST=0.0.0.0
APP_PORT=8000
APP_RELOAD=false
LOG_LEVEL=info
API_V1_PREFIX=/api/v1
```

### 3. Iniciar el servidor

```bash
python main.py
```

O con uvicorn directamente:

```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

> **Nota:** El servicio realiza inicialización asíncrona al arrancar (conexión a Azure SQL, carga de metadata de tablas, configuración del agente). Durante ese período el endpoint `/health` devuelve `"status": "starting"`. El servicio estará listo cuando devuelva `"status": "healthy"`.

## 📚 Documentación Interactiva

Una vez iniciado el servidor:

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
- **OpenAPI JSON**: http://localhost:8000/openapi.json

---

## 🔐 Autenticación

Todos los endpoints salvo `GET /api/v1/health` y `POST /api/v1/auth/token` exigen un **Bearer token**
(OAuth2 client credentials, JWT HS256, dura `AUTH_TOKEN_TTL_SECONDS`, por defecto 1 hora).

```bash
# 1. Pedir token
curl -X POST http://localhost:8000/api/v1/auth/token   -d grant_type=client_credentials -d client_id=$AUTH_CLIENT_ID -d client_secret=$AUTH_CLIENT_SECRET
# → {"access_token": "eyJ...", "token_type": "bearer", "expires_in": 3600}

# 2. Usarlo
curl http://localhost:8000/api/v1/threads/list -H "Authorization: Bearer eyJ..."
```

- **Recargar:** pedir otro token antes de que venza (`expires_in`). Si llega `401` con `TOKEN_EXPIRED`, pedir uno nuevo y reintentar.
- **Errores:** `401` (`UNAUTHORIZED`, `INVALID_TOKEN`, `TOKEN_EXPIRED`, `INVALID_CLIENT`), `503` `AUTH_NOT_CONFIGURED` si faltan `AUTH_*` en el `.env` (la API nunca queda abierta).
- En `/docs`, botón **Authorize** → pegar el `access_token`.
- Variables: `AUTH_CLIENT_ID`, `AUTH_CLIENT_SECRET`, `AUTH_JWT_SECRET` (≥ 32 caracteres), `AUTH_TOKEN_TTL_SECONDS`. Código: `app/core/security.py`.

## 🔌 Endpoints

Todos los endpoints están bajo el prefijo `/api/v1` (configurable con `API_V1_PREFIX`).

### `GET /` — Raíz

```json
{
  "message": "SQL Chatbot API",
  "version": "1.0.0",
  "docs": "/docs",
  "health": "/api/v1/health"
}
```

---

### `GET /api/v1/health` — Health Check

Devuelve el estado del servicio.

**Response `200`:**
```json
{
  "status": "healthy",
  "timestamp": "2024-01-14T15:30:00Z",
  "version": "1.0.0"
}
```

- `status`: `"healthy"` cuando la inicialización completó, `"starting"` mientras inicializa.

---

### `POST /api/v1/threads/create` — Crear Thread

Crea un thread de conversación con un nombre opcional.

**Request:**
```json
{
  "thread_name": "session-user-123"
}
```

- `thread_name` (opcional): 1–128 caracteres, solo `[A-Za-z0-9-_]`.

**Response `201`:**
```json
{
  "thread_id": "550e8400-e29b-41d4-a716-446655440000",
  "thread_name": "session-user-123",
  "created_at": "2024-01-14T15:30:00Z"
}
```

---

### `GET /api/v1/threads/list` — Listar Threads

Devuelve los threads activos en la sesión actual (mapeados en memoria).

**Response `200`:**
```json
{
  "threads": {
    "session-user-123": "550e8400-e29b-41d4-a716-446655440000",
    "conversation-1": "660e8400-e29b-41d4-a716-446655440001"
  },
  "count": 2
}
```

---

### `POST /api/v1/chat/message` — Enviar Mensaje (Respuesta Completa)

Envía un mensaje al agente y espera la respuesta completa.

**Request:**
```json
{
  "message": "¿Cuántas alertas se generaron este mes?",
  "thread_name": "session-user-123",
  "user_id": "usuario@empresa.com"
}
```

| Campo | Tipo | Requerido | Descripción |
|-------|------|-----------|-------------|
| `message` | string | Sí | Consulta en lenguaje natural (1–4000 chars) |
| `thread_id` | string (UUID) | No | Referencia directa a un thread existente |
| `thread_name` | string | No | Nombre del thread (1–128 chars, `[A-Za-z0-9-_]`) |
| `user_id` | string | No | ID de usuario (3–256 chars). Genera thread determinista por `user_id + fecha` |

> Si se especifica `user_id`, el sistema genera un `thread_id` determinista (UUID5) basado en `user_id` + la fecha actual. Esto permite que el mismo usuario retome su conversación del día sin necesidad de recordar el `thread_id`.

**Response `200`:**
```json
{
  "content": "Durante este mes se registraron 87 incidencias...",
  "thread_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

**Error `429` — Cuota excedida:**
```json
{
  "detail": "Monthly interaction quota exceeded. Quota resets on the 1st of next month.",
  "code": "QUOTA_EXCEEDED",
  "Interacciones_Restantes": 0
}
```

**Error `503` — Servicio inicializando:**
```json
{
  "detail": "Service is still initializing. Please retry in a few seconds.",
  "code": "SERVICE_INITIALIZING"
}
```

---

### `POST /api/v1/chat/stream` — Enviar Mensaje (Streaming SSE)

Misma lógica que `/chat/message` pero devuelve la respuesta como stream de Server-Sent Events.

**Request:** Idéntico a `/chat/message`.

**Response `200` — `text/event-stream`:**

Headers incluidos: `Cache-Control: no-cache`, `Connection: keep-alive`, `X-Accel-Buffering: no`.

```
data: {"type":"start","thread_id":"550e8400-e29b-41d4-a716-446655440000"}

data: {"type":"token","content":"Durante"}

data: {"type":"token","content":" este mes"}

data: {"type":"token","content":" se registraron 87 incidencias"}

data: {"type":"end","thread_id":"550e8400-e29b-41d4-a716-446655440000"}
```

| `type` | Campos adicionales | Descripción |
|--------|-------------------|-------------|
| `start` | `thread_id` | Inicio del stream |
| `token` | `content` | Fragmento de texto incremental |
| `end` | `thread_id` | Fin del stream |
| `error` | `error` | Error durante el procesamiento |

---

### `GET /api/v1/chat/history` — Obtener Historial

Recupera el historial de mensajes de un thread desde los checkpoints persistentes.

**Query Parameters:**

| Parámetro | Tipo | Descripción |
|-----------|------|-------------|
| `user_id` | string | Recupera el thread del día para este usuario |
| `thread_id` | string (UUID) | Thread específico por ID |
| `thread_name` | string | Thread por nombre |

**Response `200`:**
```json
{
  "messages": [
    {
      "type": "human",
      "content": "¿Cuántas alertas hubo ayer?",
      "timestamp": "2024-01-14T15:30:00Z"
    },
    {
      "type": "ai",
      "content": "Ayer se registraron 23 alertas...",
      "timestamp": "2024-01-14T15:30:05Z"
    }
  ],
  "thread_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

- `type`: `"human"` | `"ai"` | `"system"` | `"tool"`
- Los mensajes de herramienta y mensajes AI vacíos son filtrados automáticamente.

---

### `GET /api/v1/quota` — Consultar Cuota Global

Devuelve el estado de la cuota mensual global de interacciones.

**Response `200`:**
```json
{
  "Interacciones_Restantes": 43,
  "Limite_Interacciones": 50,
  "Inicio_Cuota_Mensual": "2024-01-01",
  "Ultima_Actualizacion": "2024-01-14T15:30:00Z"
}
```

**Error `404`:** Si el registro de cuota global no existe.

---

### `PATCH /api/v1/quota` — Actualizar Cuota Global

Permite ajustar el límite mensual o las interacciones restantes.

**Request:**
```json
{
  "Limite_Interacciones": 100,
  "Interacciones_Restantes": 75
}
```

- Al menos uno de los dos campos es requerido.
- `Limite_Interacciones`: entero ≥ 1
- `Interacciones_Restantes`: entero ≥ 0

**Response `200`:** `QuotaResponse` actualizado.

---

## 📋 Códigos de Error

| Código | HTTP | Descripción |
|--------|------|-------------|
| `THREAD_NOT_FOUND` | 404 | Thread no encontrado por ID o nombre |
| `INVALID_MESSAGE` | 400 | Mensaje inválido o vacío |
| `AGENT_ERROR` | 500 | Error durante el procesamiento del agente |
| `INTERNAL_ERROR` | 500 | Error interno del servidor |
| `VALIDATION_ERROR` | 400 | Error de validación del request |
| `QUOTA_EXCEEDED` | 429 | Cuota mensual de interacciones agotada |
| `SERVICE_INITIALIZING` | 503 | El servicio todavía está inicializando |
| `SERVICE_NOT_READY` | 503 | El servicio no está disponible aún |

---

## 💻 Ejemplos de Uso

### Python — Respuesta completa

```python
import requests

# Enviar mensaje con user_id (thread determinista por día)
response = requests.post(
    "http://localhost:8000/api/v1/chat/message",
    json={
        "message": "¿Cuántas incidencias críticas hubo este mes?",
        "user_id": "usuario@empresa.com"
    }
)
data = response.json()
print(data["content"])
print("Thread ID:", data["thread_id"])
```

### Python — Streaming SSE

```python
import requests
import json

response = requests.post(
    "http://localhost:8000/api/v1/chat/stream",
    json={
        "message": "Dame un resumen de las alertas de la semana pasada",
        "user_id": "usuario@empresa.com"
    },
    stream=True
)

for line in response.iter_lines():
    if line:
        line_str = line.decode("utf-8")
        if line_str.startswith("data: "):
            data = json.loads(line_str[6:])
            if data["type"] == "token":
                print(data["content"], end="", flush=True)
            elif data["type"] == "end":
                print(f"\n\nThread: {data['thread_id']}")
            elif data["type"] == "error":
                print(f"\nError: {data['error']}")
```

### JavaScript — Fetch API con SSE

```javascript
const response = await fetch("http://localhost:8000/api/v1/chat/stream", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    message: "¿Cuántas alertas SD-WAN hubo este mes?",
    user_id: "usuario@empresa.com"
  })
});

const reader = response.body.getReader();
const decoder = new TextDecoder();

while (true) {
  const { done, value } = await reader.read();
  if (done) break;

  const chunk = decoder.decode(value);
  for (const line of chunk.split("\n")) {
    if (line.startsWith("data: ")) {
      const data = JSON.parse(line.slice(6));
      if (data.type === "token") process.stdout.write(data.content);
    }
  }
}
```

### cURL

```bash
# Health check
curl http://localhost:8000/api/v1/health

# Crear thread
curl -X POST "http://localhost:8000/api/v1/threads/create" \
  -H "Content-Type: application/json" \
  -d '{"thread_name": "test-session"}'

# Enviar mensaje
curl -X POST "http://localhost:8000/api/v1/chat/message" \
  -H "Content-Type: application/json" \
  -d '{"message": "¿Cuántas alertas hay?", "thread_name": "test-session"}'

# Streaming
curl -N -X POST "http://localhost:8000/api/v1/chat/stream" \
  -H "Content-Type: application/json" \
  -d '{"message": "Resumen de incidencias del mes", "user_id": "usuario@empresa.com"}'

# Consultar cuota
curl http://localhost:8000/api/v1/quota

# Actualizar límite de cuota
curl -X PATCH "http://localhost:8000/api/v1/quota" \
  -H "Content-Type: application/json" \
  -d '{"Limite_Interacciones": 100}'
```

---

## ⚙️ Sistema de Cuotas

El sistema controla las interacciones mensuales globales. La cuota se almacena en la tabla `PERSISTENCE_IA.USER_QUOTAS` en Azure SQL.

- **Límite por defecto:** 50 interacciones por mes
- **Reset automático:** El 1° de cada mes la cuota se restaura al límite completo
- **Reserva atómica:** Antes de procesar cada mensaje se decrementa en 1; si falla el agente, se hace rollback
- **Ajuste manual:** Vía `PATCH /api/v1/quota`

---

## 💾 Persistencia de Conversaciones

El historial se almacena en Azure SQL mediante `AzureSQLCheckpointSaver` (compatible con LangGraph).

**Tablas utilizadas** (esquema `PERSISTENCE_IA`):

| Tabla | Descripción |
|-------|-------------|
| `CHECKPOINTS` | Estado del agente por thread |
| `CHECKPOINT_BLOBS` | Datos binarios de los checkpoints |
| `CHECKPOINT_WRITES` | Registro de escrituras |
| `USER_QUOTAS` | Cuotas de interacción |

Estas tablas se crean automáticamente en el arranque si no existen.

---

## 🗄️ Conexión a Base de Datos

- **Driver:** `pymssql` con pool de conexiones (mín: 2, máx: 5)
- **Timeout de consulta:** 30 segundos
- **Timeout de login:** 15 segundos
- **Health check:** `SELECT 1` al recuperar cada conexión del pool
- **ORM:** SQLAlchemy (`mssql+pymssql://...`) para el agente SQL
- **Soporte de vistas:** Habilitado (`view_support=True`)

---

## 🐳 Docker

### Build y Run

```bash
# Build
docker build -t chatbot-api .

# Run
docker run -p 8000:8000 --env-file .env chatbot-api
```

### Docker Compose

```bash
docker-compose up -d
```

El `Dockerfile` usa Python 3.11-slim. El healthcheck interno espera hasta 120 segundos para la inicialización (la carga del agente, metadata SQL y conexión a Azure SQL tarda ~30–60 s en frío).

---

## ☁️ Despliegue en Azure App Service

### Variables de entorno requeridas

En **Azure Portal > Configuration > Application settings**:

```
OPENAI_API_KEY=<tu-api-key>
AZURE_OPENAI_ENDPOINT=https://<tu-endpoint>.openai.azure.com/
AZURE_OPENAI_DEPLOYMENT_NAME=<tu-deployment>
OPENAI_API_VERSION=2024-02-15-preview
AZURE_SQL_SERVER=<tu-server>.database.windows.net
AZURE_SQL_DATABASE=<tu-database>
AZURE_SQL_USER=<tu-usuario>
AZURE_SQL_PASSWORD=<tu-password>
WEBSITES_PORT=8000
```

### Configuración adicional

```bash
# Exponer el puerto correcto
az webapp config appsettings set \
  --resource-group <rg> --name <app-name> \
  --settings WEBSITES_PORT=8000

# Aumentar startup timeout (el agente necesita ~60s para inicializar)
az webapp config set \
  --resource-group <rg> --name <app-name> \
  --startup-timeout 180
```

### Health Check Path

En **Azure Portal > Health check**:
- **Path**: `/api/v1/health`

### Troubleshooting Azure

**"Site failed to startup after X seconds"**

1. `WEBSITES_PORT` no configurado → la app escucha en 8000, Azure espera 80
2. Inicialización lenta → aumentar startup timeout a 180s
3. Variables de entorno faltantes → verificar en Application settings

```bash
# Ver logs en tiempo real
az webapp log tail --name <app-name> --resource-group <rg>
```

**Error 503 "Service Initializing"**

Normal durante los primeros 30–60 segundos. El servicio está cargando la conexión a Azure SQL, metadata de tablas y el agente LangGraph. Reintentar tras 1 minuto.

---

## 🧠 Agente SQL — Comportamiento

- **Framework:** LangGraph (ReAct agent)
- **Herramienta:** `QuerySQLDataBaseTool` (solo `SELECT`, sin DML)
- **Rango de fechas por defecto:** Últimos 6 meses si el usuario no especifica
- **Límite de resultados:** Configurable con `SQL_AGENT_TOP_K` (default: 7 filas)
- **Intentos máximos:** 2 ejecuciones de SQL antes de rendirse
- **Idioma:** Responde en el idioma del usuario
- **Vista principal:** `Consolidado_Incidencias` (columnas: `Id_Incidencia`, `Categoria_Incidencia`, `Estado_Actual`, `Nivel_Prioridad`, `Fecha_Apertura`, `Fecha_Cierre`, `Dispositivo_Afectado`, `Descripcion_Problema`, `Nombre_Sucursal`, `Region_Sucursal`, `Zona_Sucursal`, `Tecnico_Asignado`, entre otras)

---

## 🔧 Configuración Avanzada

### Cambiar Puerto

```env
APP_PORT=3000
```

### CORS Personalizado

```env
CORS_ORIGINS=["https://myapp.com","http://localhost:3000"]
```

### Nivel de Logs

```bash
# Debug
uvicorn main:app --log-level debug

# Producción
uvicorn main:app --log-level warning --no-access-log
```

---

## 📦 Dependencias Principales

| Paquete | Versión | Uso |
|---------|---------|-----|
| `fastapi` | ≥0.109.0 | Framework web |
| `uvicorn[standard]` | ≥0.27.0 | ASGI server |
| `pydantic` | ≥2.5.0 | Validación de datos |
| `pydantic-settings` | ≥2.1.0 | Gestión de settings |
| `langchain` | ≥1.2.0,<2.0 | Framework LLM |
| `langchain-community` | ≥0.3.0,<1.0 | Integraciones (SQL, etc.) |
| `langchain-openai` | ≥0.3.0,<1.0 | Integración OpenAI |
| `langgraph` | latest | Orquestación del agente |
| `langsmith` | ≥0.4.25 | Trazabilidad LLM |
| `openai` | ≥1.0.0,<2.0 | SDK OpenAI |
| `pymssql` | ≥2.2.0 | Driver Azure SQL Server |
| `sqlalchemy` | ≥2.0.0 | ORM / abstracción SQL |
| `python-dotenv` | latest | Carga de `.env` |

---

## 🚨 Troubleshooting

### Error: "Module not found"
```bash
pip install -r requirements.txt
```

### Error: "Port already in use"
```bash
uvicorn main:app --port 8001
```

### Streaming no funciona
- Verificar que el cliente soporte SSE
- Verificar header `Content-Type: text/event-stream` en la respuesta
- Usar `stream=True` en `requests` (Python)

### El servicio responde 503 al arrancar
Normal. Esperar a que `/health` devuelva `"status": "healthy"` (puede tardar hasta 60s en frío).

### Cuota agotada antes de fin de mes
Ajustar el límite con:
```bash
curl -X PATCH "http://localhost:8000/api/v1/quota" \
  -H "Content-Type: application/json" \
  -d '{"Limite_Interacciones": 200}'
```

---

## 🤝 Agregar Nuevos Endpoints

1. Definir schemas en `src/schemas.py`
2. Agregar lógica en `src/service.py`
3. Crear endpoint en `src/router.py`
4. Documentar en este README
