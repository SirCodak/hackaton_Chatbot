# API Payku Chatbot — guía rápida

Base: `http://localhost:8000/api/v1` · Swagger: `http://localhost:8000/docs` · Front de prueba: `http://localhost:8000/front/`

## 1. Cómo se conecta todo

```
Tu app ──(1) client_id + client_secret──▶ POST /auth/token ──▶ token (dura 1 hora)
Tu app ──(2) Authorization: Bearer <token>──▶ cualquier otro endpoint
                                              ├─ /chat   → agente IA (Gemini) que usa Payku por ti
                                              └─ /payku  → Payku directo, sin IA
```

Todo es sandbox de Payku: no se mueve plata real.

## 2. Credenciales

```
client_id     = <AUTH_CLIENT_ID>
client_secret = <AUTH_CLIENT_SECRET>
```

Pedir token:

```bash
curl -X POST http://localhost:8000/api/v1/auth/token \
  -d grant_type=client_credentials -d client_id=<AUTH_CLIENT_ID> -d client_secret=<AUTH_CLIENT_SECRET>
```

Respuesta: `{"access_token": "eyJ...", "token_type": "bearer", "expires_in": 3600}`.
Usarlo en todo lo demás: `Authorization: Bearer eyJ...`. Si responde 401, pedir otro token.

## 3. Endpoints

### Públicos (sin token)

| Método | Ruta | Qué hace |
|---|---|---|
| GET | `/health` | ¿Está vivo? (`healthy` / `starting`) |
| POST | `/auth/token` | Entrega el token |

### Chat (con token)

| Método | Ruta | Body / params | Qué hace |
|---|---|---|---|
| POST | `/chat/message` | `{"message": "¿Cuánto vendí esta semana?", "user_id": "tienda-1"}` | Respuesta completa `{content, thread_id}` |
| POST | `/chat/stream` | igual que arriba | Respuesta en vivo (SSE), ver abajo |
| POST | `/chat/stream-voz` | igual + `"voz": "rapida"` o `"es"` | Igual que `/chat/stream`, pero **además habla mientras responde** (sección 5) |
| GET | `/chat/history?user_id=tienda-1` | — | Mensajes de la conversación |
| GET | `/chat/acciones/{id}` | — | Estado de una tarjeta de cobro |
| PATCH | `/chat/acciones/{id}` | `{"monto": 12000, "asunto": "Almuerzo"}` | Editar la tarjeta antes de confirmar |
| POST | `/chat/acciones/{id}/confirmar` | — | Crea el link de cobro en Payku |
| POST | `/chat/acciones/{id}/rechazar` | — | Descarta la tarjeta |
| POST | `/threads/create` | `{"thread_name": "mi-chat"}` | Crear conversación con nombre |
| GET | `/threads/list` | — | Listar conversaciones |

`user_id` = una conversación por usuario por día. Mismo `user_id` → el bot recuerda lo anterior.

### Payku directo (con token, sin IA)

| Método | Ruta | Params / body | Qué hace |
|---|---|---|---|
| GET | `/payku/ventas` | `?desde=2026-12-01&hasta=2026-12-06&estado=success` (todos opcionales) | Resumen de ventas |
| GET | `/payku/transacciones/{id}` | — | Detalle de un cobro (¿se pagó?) |
| GET | `/payku/wallet/saldo` | — | Saldo de la billetera |
| GET | `/payku/wallet/movimientos` | `?cantidad=10` | Últimos movimientos |
| GET | `/payku/payouts/{id}` | — | Estado de una transferencia |
| GET | `/payku/conciliacion` | `?desde=...&hasta=...` (máx. 30 días) | Liquidaciones y comisiones |
| POST | `/payku/cobros` | `{"email": "juan@test.cl", "monto": 15000, "asunto": "Almuerzo"}` | Crea link de cobro al tiro |

### Voz (con token)

| Método | Ruta | Body | Qué hace |
|---|---|---|---|
| POST | `/voz/transcribir` | `multipart/form-data`: `audio` (archivo, máx. 10 MB) y `idioma` (opcional, por defecto `spa`) | Devuelve `{"texto": "...", "idioma": "spa"}` |

```bash
curl -X POST http://localhost:8000/api/v1/voz/transcribir -H "Authorization: Bearer eyJ..." -F audio=@nota.webm
```

Para hablarle al bot: transcribir y mandar el `texto` a `/chat/stream`.

| Método | Ruta | Body | Qué hace |
|---|---|---|---|
| POST | `/voz/hablar` | `{"texto": "Tienes $15.000", "voz": "rapida"}` (`voz`: `rapida` o `es`) | Devuelve audio **mp3** (streaming) |

Sirve para leer un texto que ya tienes completo. Para que el bot hable **mientras** responde, usar `/chat/stream-voz`.

```bash
curl -X POST http://localhost:8000/api/v1/voz/hablar -H "Authorization: Bearer eyJ..."   -H "Content-Type: application/json" -d '{"texto":"Hola","voz":"rapida"}' -o respuesta.mp3
```

## 4. Stream del chat (`/chat/stream`)

Llegan líneas `data: {...}` con un `type`:

| type | Qué es |
|---|---|
| `start` | Empezó (trae `thread_id`) |
| `tool` | El bot está consultando algo (ej. `saldo_wallet`) → mostrar "cargando…" |
| `token` | Pedazo de texto de la respuesta → ir pegándolo |
| `card` | Tarjeta de cobro para confirmar (ver abajo) |
| `end` | Terminó |
| `error` | Falló (trae `error`) |

## 5. Que el bot hable (`/chat/stream-voz`)

Es un switch de la integración: si el usuario quiere que le lean, llamar `/chat/stream-voz`; si no, `/chat/stream`.
Mismos eventos de arriba, más dos:

| type | Qué es |
|---|---|
| `audio` | `{"type":"audio","audio":"<base64>","sample_rate":24000}`: pedazo de voz, **PCM 16 bits mono little-endian**. Llega mientras el texto se escribe: reproducir en orden, uno pegado al otro |
| `audio_error` | La voz falló (trae `error`). El texto sigue normal |

- Voz de mujer (Renata, español latino neutro). `rapida` = empieza a sonar antes y cuesta la mitad (recomendado) · `es` = pronunciación un poco más cuidada.
- Montos, fechas y emails se leen bien: `$999.999.999` → "novecientos noventa y nueve millones novecientos noventa y nueve mil novecientos noventa y nueve pesos", `06-12-2026` → "seis de diciembre de dos mil veintiséis". Los links se leen como "el link".
- El primer audio llega ~0,5 s después de la primera frase del bot.

Reproducir en navegador (Web Audio):

```js
const ctx = new AudioContext(); let t = 0;           // crear/reanudar el AudioContext en un clic del usuario
function tocar(b64, rate) {
  const bin = atob(b64), dv = new DataView(new ArrayBuffer(bin.length));
  for (let i = 0; i < bin.length; i++) dv.setUint8(i, bin.charCodeAt(i));
  const n = bin.length / 2, buf = ctx.createBuffer(1, n, rate), ch = buf.getChannelData(0);
  for (let i = 0; i < n; i++) ch[i] = dv.getInt16(i * 2, true) / 32768;
  const src = ctx.createBufferSource(); src.buffer = buf; src.connect(ctx.destination);
  t = Math.max(t, ctx.currentTime + 0.05); src.start(t); t += buf.duration;   // en cola, sin cortes
}
// en el lector SSE:  if (ev.type === "audio") tocar(ev.audio, ev.sample_rate);
```

En móvil/backend: juntar los bytes PCM y reproducirlos como audio crudo 24 kHz, 16 bits, mono (o guardarlos en un WAV).

## 6. Cobros por chat (tarjeta)

Si el usuario escribe *"Cóbrale 15.000 a juan@test.cl por el almuerzo"*, el bot **no** cobra: manda un evento `card`:

```json
{"type": "card", "card": {
  "id": "acc_x1y2z3", "estado": "propuesta",
  "campos": {"email": "juan@test.cl", "monto": 15000, "monto_fmt": "$15.000", "asunto": "Almuerzo"},
  "expira_en": 600, "acciones": ["confirmar", "editar", "rechazar"], "url": null
}}
```

Tu app muestra la tarjeta y según el botón:

1. **Editar** → `PATCH /chat/acciones/{id}`
2. **Confirmar** → `POST /chat/acciones/{id}/confirmar` → vuelve con `estado: "esperando_pago"` y `url` (el link de pago)
3. **Rechazar** → `POST /chat/acciones/{id}/rechazar`
4. Después de confirmar, consultar `GET /chat/acciones/{id}` cada pocos segundos hasta que diga `pagado` o `fallido`

Estados: `propuesta` → `esperando_pago` → `pagado` / `fallido` · o `rechazado` / `expirado` (10 min sin respuesta).

Para pagar en sandbox: VISA `4051 8856 0044 6623`, CVV `123`.

## 7. Errores

| Código | Significa |
|---|---|
| 401 | Sin token o vencido → pedir otro |
| 404 | No existe |
| 409 | La tarjeta ya no se puede tocar (ya se confirmó, rechazó o expiró) |
| 422 | Datos mal (email, monto, fecha) |
| 502 | Payku falló |
| 503 | El servidor está arrancando o falta configuración |
