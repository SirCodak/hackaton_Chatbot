# PLAN HACKATON — "Habla con tu cuenta Payku"

> Handoff para cualquier agente/dev que tome esta parte. Leer completo antes de tocar código.
> Contexto del track: [payku-plata-hack-infra-futuro-2026.md](payku-plata-hack-infra-futuro-2026.md) · API: [payku-docs-es.md](payku-docs-es.md)

## 1. Idea en una línea

El usuario (persona o pyme) le pregunta en lenguaje natural a su cuenta Payku y el agente responde con datos reales de la API:
"¿cuánto vendí esta semana?", "¿quién no me ha pagado?", "¿cuánta plata tengo en la wallet?", "¿llegó el pago de la orden 5696?", "cóbrale 15 lucas a juan@mail.cl".

Encaja en el track en **"Entender la propia plata"** y **"pymes: cobranza"**. NO es "un ChatGPT asesor financiero" (está excluido): no damos consejos, solo leemos la cuenta y creamos cobros.

## 2. Reglas de trabajo (OBLIGATORIAS)

1. **Convención `_HACKATON`**: nunca se edita un archivo original. Si hay que cambiarlo, se copia a `<nombre>_HACKATON.<ext>` al lado del original y se edita la copia. Los archivos nuevos también llevan el sufijo. Así se sabe qué es de la hackatón.
2. **Variables de entorno: los nombres no se tocan.** `AZURE_SQL_*` ahora apuntan a **Supabase (Postgres)**. Solo se agregan las `PAYKU_*` nuevas.
3. **Solo sandbox** (`https://des.payku.cl/api`). Nada de plata real, tarjetas reales ni datos de terceros.
4. **Las cuentas las hace Python, no el LLM.** Las tools devuelven totales ya calculados + pocas filas de ejemplo. El LLM nunca suma 400 transacciones.
5. Las tools no lanzan excepciones al LLM: devuelven `{"error": "..."}` legible. Payku responde errores con HTTP 200 y `status: "failed"`, siempre revisar el campo `status`.

## 3. Qué se deja de usar (en el flujo HACKATON)

| Pieza actual | Por qué sale | Reemplazo |
|---|---|---|
| `SQLDatabase` + `QuerySQLDatabaseTool` ([db.py](../app/services/agent/db.py), [tools.py](../app/services/agent/tools.py)) | Ya no hay una BD que consultar, la fuente es la API de Payku | Tools HTTP a Payku |
| `AzureSQLCheckpointSaver` ([checkpoint.py](../app/services/agent/checkpoint.py), 358 líneas en T-SQL: `TOP`, `[checkpoint]`, `CONVERT varbinary`) | No corre en Postgres | `PostgresSaver` de `langgraph-checkpoint-postgres` (librería oficial, crea sus propias tablas con `.setup()`); `MemorySaver` como fallback |
| Cuota + log de uso ([quota_service.py](../app/services/quota_service.py), [log_usage_service.py](../app/services/log_usage_service.py), modelos) | Están acoplados a MSSQL y no le aportan nada a la demo | Nada. Se agrega después si se necesita |
| Ticketera ([ticketera.py](../app/api/v1/endpoints/ticketera.py), [ticketera_service.py](../app/services/ticketera_service.py)) | Es de otro proyecto | Nada |
| `tenant_router.py`, `pymssql` | Es MSSQL | Nada |
| Prompts de monitoreo SD-WAN ([prompts.py](../app/services/agent/prompts.py)) | Otro dominio | `prompts_HACKATON.py` |

**Se reutiliza tal cual:** [llm.py](../app/services/agent/llm.py) (Azure OpenAI), [langsmith_config.py](../app/services/agent/langsmith_config.py), [repositories/thread.py](../app/repositories/thread.py) (thread_id determinístico por usuario y día), schemas de chat, endpoints `health` y `threads`.

## 4. Endpoints de Payku elegidos

Ordenados por cuánto valor dan en la demo. Base: `PAYKU_BASE_URL=https://des.payku.cl/api`.

| # | Tool | Endpoint | Firma `Sign` | Preguntas que responde |
|---|---|---|---|---|
| 1 | `resumen_ventas(desde, hasta, estado?)` | `GET /transaction?date_init&date_end&success=true…&page&per_page` | No | "¿cuánto vendí?", "¿cuántos pagos fallaron?", "¿con qué medio me pagan más?" |
| 2 | `ver_transaccion(id)` | `GET /transaction/{id}` | No | "¿se pagó la orden X?" |
| 3 | `saldo_wallet()` | `GET /wallet` | Sí | "¿cuánta plata tengo?" |
| 4 | `movimientos_wallet()` | `GET /wallet/list?page&per_page` | Sí | "¿en qué se me fue la plata?", ingresos vs egresos |
| 5 | `ver_payout(id)` | `GET /payoutv3/{id}` (trae motivo de rechazo) | Sí | "¿llegó la transferencia que hice?" |
| 6 | `conciliacion(desde, hasta)` | `POST /conciliation` (rango ≤ 30 días) | No | "¿cuánto me depositó Payku y cuándo?" |
| 7 | `crear_link_cobro(email, monto, asunto)` | `POST /transaction` | No | "cóbrale 15 lucas a juan" → devuelve URL de pago |

- **Fuera de alcance por ahora: `POST /wallet/payout`** (mueve plata). Si se agrega, tiene que tener una confirmación que el LLM no pueda saltarse, por ejemplo un botón en la UI o un código, nunca solo texto del chat. Es la pregunta 05 del brief.
- Campos útiles de `GET /transaction`: `status`, `created_at`, `email`, `amount`, `order`, `subject`, `payment.media`, `payment.deposit_date`. Máximo 4000 registros por página.
- Para probar payouts en sandbox: los montos 1000, 2000 y 3000 se aprueban; 1500, 2500 y 3500 se rechazan.

### Firma (implementada en `payku_HACKATON.sign`, testeada con el vector de la doc `c9c862…bb`)

Se replica el script de la **colección Postman oficial**, que difiere de la doc en dos detalles:
- Se firma el path **plantilla** con `/api`: `/api/payoutv3/{identificadorPayout}`, no el id real.
- Solo entra el **body**; la query (`page`, `per_page`) no. Con body vacío se firma solo el path, **sin `&`**.
- Si el sandbox responde 401 por firma en un GET con id, probar firmando el path real: es lo único sin confirmar contra Payku.

## 5. Archivos (IMPLEMENTADO)

Todos `_HACKATON`, al lado de su original:

```
main_HACKATON.py                          # entrada: uvicorn main_HACKATON:app --reload
front_hackaton/index.html                 # front de prueba (chat + tools + endpoints), servido en /front/
app/api/v1/endpoints/payku_HACKATON.py    # REST, uno por tool: GET /payku/ventas, /wallet/saldo, /wallet/movimientos,
                                          #   /transacciones/{id}, /payouts/{id}, /conciliacion; POST /payku/cobros
mcp_payku_HACKATON.py                     # servidor MCP (stdio) con las mismas 7 tools
requirements_HACKATON.txt                 # sin pymssql/sqlalchemy; + httpx, psycopg, checkpoint-postgres, tzdata, mcp
.env.example_HACKATON                     # variables nuevas/cambiadas
tests/test_payku_HACKATON.py              # firma + agregaciones, sin red: python -m tests.test_payku_HACKATON
app/core/config_HACKATON.py               # config + PAYKU_* + build_postgres_url()
app/api/dependencies_HACKATON.py          # solo ServiceDep (sin cuota/ticketera)
app/api/v1/router_HACKATON.py             # health (original), threads_HACKATON, chat_HACKATON
app/api/v1/endpoints/chat_HACKATON.py     # /message, /stream, /history sin cuota ni log_usage
app/api/v1/endpoints/threads_HACKATON.py  # igual al original, otra dependencia
app/services/chat_service_HACKATON.py     # usa thread_manager_HACKATON
app/services/agent/payku_HACKATON.py      # cliente HTTP + firma + agregaciones + 7 tools
app/services/agent/llm_HACKATON.py        # Gemini si hay GEMINI_API_KEY; si no, Azure/OpenAI como el original
app/services/agent/prompts_HACKATON.py    # prompt Payku con fecha de hoy (se arma en cada turno)
app/services/agent/thread_manager_HACKATON.py  # create_agent + PostgresSaver (Supabase) | InMemorySaver
```

Estado verificado: tests pasan; API levantada con LLM real + Payku simulado responde saldo, ventas de "esta semana", cobros pendientes, crea link, streaming e historial OK; si Supabase falla cae a memoria.
**Pendiente:** probar contra el sandbox real (faltan tokens) y contra Supabase real (el wrapper async de `PostgresSaver` no se probó con una BD).

Variables nuevas en `.env`:

```env
PAYKU_BASE_URL=https://des.payku.cl/api
PAYKU_PUBLIC_TOKEN=
PAYKU_PRIVATE_TOKEN=
```

Supabase con los nombres de siempre (usar el **session pooler**, puerto 5432, para que `PostgresSaver` no choque con los prepared statements):

```env
AZURE_SQL_SERVER=aws-0-<region>.pooler.supabase.com
AZURE_SQL_DATABASE=postgres
AZURE_SQL_USER=postgres.<project-ref>
AZURE_SQL_PASSWORD=...
AZURE_SQL_PORT=5432
```

`build_postgres_url()` → `postgresql://{user}:{pass}@{server}:{port}/{db}?sslmode=require` (encodear el password con `quote_plus`).

## 6. Prompt (puntos clave para `prompts_HACKATON.py`)

- Rol: asistente de la cuenta Payku del usuario. Responde en el idioma del usuario, corto, montos en CLP con separador de miles (`$15.000`).
- Sin fecha → usa "hoy" para saldo y "últimos 30 días" para ventas. Inyectar la fecha actual en el prompt (si no, el LLM no sabe qué es "esta semana").
- Usa siempre una tool; nunca inventar cifras. Si la tool devuelve error, decirlo claro.
- Nada de recomendaciones financieras ni de inversión.
- `crear_link_cobro`: si falta email, monto o motivo, se pregunta; si están, se crea directo y se repite monto y destinatario. Un link no mueve plata, el que paga decide.

## 7. Orden de ejecución (time-boxed)

1. **(30 min)** `payku_HACKATON.py`: firma + `saldo_wallet` + `resumen_ventas`, probado con `curl`/script contra el sandbox. **Este es el mayor riesgo, va primero.**
2. **(30 min)** `thread_manager_HACKATON` + `prompts_HACKATON` con `MemorySaver`, probado por consola.
3. **(30 min)** Cadena FastAPI: `main_HACKATON` → `router_HACKATON` → `chat_HACKATON`. Correr con `uvicorn main_HACKATON:app`.
4. **(30 min)** Resto de las tools (2, 4, 5, 6, 7).
5. **(20 min)** Supabase + `PostgresSaver` (si falla, se queda `MemorySaver`; para la demo da igual).
6. **Opcional (15 min)** Exponer las mismas funciones como **servidor MCP** (`FastMCP` del SDK `mcp`, un `@mcp.tool()` por función) para que cualquier agente (Claude, otro GPT) se conecte a Payku. Cubre el segmento "Agentes de IA" sin reescribir nada.

## 8. Preguntas de demo (checklist)

- [ ] ¿Cuánta plata tengo en mi wallet?
- [ ] ¿Cuánto vendí este mes? ¿Y la semana pasada?
- [ ] ¿Cuántos pagos se rechazaron y de quién?
- [ ] ¿Por qué medio me pagan más?
- [ ] ¿Se pagó la orden 5696?
- [ ] ¿Cuáles fueron mis últimos 5 movimientos?
- [ ] Cóbrale 15.000 a juan@test.cl por "almuerzo" → devuelve el link → pagar con la VISA de prueba `4051 8856 0044 6623` → preguntar "¿ya me pagó Juan?"

## 9. Rendimiento (medido 06-12-2026)

| Cambio | Dónde | Efecto |
|---|---|---|
| `stream_mode="messages"` (antes `"values"`) + evento SSE `tool` | `chat_service_HACKATON.stream_message`, `chat_HACKATON` | Streaming real del LLM; el front muestra "Revisando tu saldo…" a ~1 s |
| `durability="exit"` | `thread_manager_HACKATON.DURABILITY` | 1 escritura a Supabase por turno en vez de ~10 (cada una 300-900 ms) |
| Pool sin `check` por checkout, reciclado por `max_idle`/`max_lifetime` | `build_checkpointer` | −1 viaje a Supabase por operación |
| `httpx.Client` compartido (keep-alive) | `payku_HACKATON._http` | Payku ~0,5 s → ~0,27 s por llamada |
| Warmup de Gemini + Payku antes de `ready` | `ThreadManager.warmup`, `main_HACKATON` | La primera pregunta del usuario no paga el arranque |

Turno típico con tool: ~2-4 s (2 llamadas a Gemini + Payku). Lo que queda es latencia de Gemini (1er token entre 0,5 y 3 s, variable).

## 10. Seguridad (general: app original y HACKATON)

OAuth2 client credentials → JWT HS256 de 1 h (`app/core/security.py`, endpoint `app/api/v1/endpoints/auth.py`).
Protegido todo salvo `/health`, `/auth/token`, `/front/` y `/docs`. Falla cerrado (503) sin `AUTH_*`.
El front pide token con `client_id`/`client_secret`, lo renueva 60 s antes de vencer y reintenta 1 vez ante 401.
Check: `python -m tests.test_auth`. Detalle de uso en `README_API.md` → Autenticación.

## 11. Cobros con tarjeta de confirmación

El agente **no** crea cobros: `proponer_cobro` (en `app/services/acciones_HACKATON.py`) guarda una propuesta y el stream SSE emite
`{"type":"card","card":{…}}`. El link solo se crea cuando el usuario confirma por REST (el LLM no puede):

| Endpoint (`/api/v1/chat`) | Qué hace |
|---|---|
| `GET /acciones/{id}` | Estado de la tarjeta; si ya hay link, consulta a Payku y pasa a `pagado` / `fallido` |
| `PATCH /acciones/{id}` `{monto?, asunto?}` | Edita antes de confirmar (reinicia los 10 min de vida) |
| `POST /acciones/{id}/confirmar` | `crear_link_cobro` con lo guardado en el servidor. Idempotente |
| `POST /acciones/{id}/rechazar` | Descarta la propuesta |

Estados: `propuesta → esperando_pago → pagado | fallido`, o `propuesta → rechazado | expirado`.
Al confirmar o rechazar se deja una nota `[sistema]` en el hilo para que el agente sepa el id del cobro ("¿ya me pagó Juan?").
Las acciones viven en memoria (se pierden al reiniciar). `crear_link_cobro` sigue en el MCP y en `POST /payku/cobros`, pero no está entre las tools del agente.
Check: `python -m tests.test_acciones_HACKATON`.
