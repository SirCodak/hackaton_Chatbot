# Track Plata (Payku) — Hack Infra Futuro 2026

> **Propósito de este documento:** Transcripción integral, estructurada y fiel al 100% del brief oficial del track **Plata** patrocinado por **Payku** para **Hack Infra Futuro 2026**, formateada para servir como documento de contexto técnico y de producto.

---

## 1. Metadatos del Evento y del Track

- **Evento:** Hack Infra Futuro 2026
- **Track / Categoría:** Plata (`Plata (Payku)`)
- **Sponsor / Proveedor de infraestructura:** Payku
- **Cuándo:** 5 y 6 de diciembre de 2026
- **Dónde:** Santiago, Chile
- **Formato:** Hackathon de 24 horas
- **Páginas del documento original:** 3 páginas
- **Enlaces oficiales incluidos en el PDF:**
  - Sitio Payku: https://payku.com/
  - Sitio Hackathon: https://hackinfrafuturo.cl/
  - Documentación Payku: https://docs.payku.com/
  - Documentación en Markdown para LLM: https://docs.payku.com/ai/payku-docs-es.md
  - Base URL de Sandbox: `https://des.payku.cl/api`

---

## 2. Planteamiento del Problema y Consigna Principal

### Problema central (texto literal)
> Pagarle a alguien todavía empieza con un **“pásame tus datos”**, y cobrarle a un cliente termina en una planilla.

*(En la portada, este problema se acompaña visualmente de una burbuja de chat con el mensaje `“pásame tus datos”` seguido de un indicador de escritura `...`, ilustrando la fricción manual de transferir o cobrar hoy en día).*

### Consigna / Desafío (texto literal)
> Construye software que haga más fácil y más seguro mover y entender la plata, para personas, negocios o agentes de IA.

### Segmentos objetivo (listados en portada)
1. **01 — Personas**
2. **02 — Negocios**
3. **03 — Agentes de IA**

---

## 3. Alcance: Qué encaja vs. Qué no encaja

### 3.1. Qué encaja

**Regla general:**
> En general, cualquier software que haga más fácil o más seguro mover o entender la plata.

Categorías y ejemplos concretos presentados en el brief:

| Categoría | Descripción y ejemplos literales del brief |
| :--- | :--- |
| **Pagos entre personas** | Dividir gastos, cobros grupales, pagarle a alguien con un alias o su número. |
| **La plata de pymes e independientes** | Cobranza, facturas, ventas por chat, fiado. |
| **Agentes de IA que manejan plata** | Pagan o cobran por alguien, se pagan entre ellos, negocian un precio. |
| **Fraude y estafas** | Suplantación, cuentas mula, el cuento del tío por WhatsApp, prompt injection en agentes que pagan. |
| **Entender la propia plata** | Gastos, deudas, ahorro, cartolas. |
| **Infraestructura financiera** | Conciliación, conectar bancos, finanzas abiertas, APIs de cobro y pago. |

### 3.2. Qué no encaja (exclusiones explícitas)

1. **Ideas vagas de fintech sin un flujo de plata concreto.**
2. **Un ChatGPT con un prompt de asesor financiero.**
3. **Bots de trading o promesas de ganar plata invirtiendo.**

---

## 4. Stack e Infraestructura: "Con qué construir"

> *Lo que Payku pone sobre la mesa. Qué haces con eso lo decides tú.*

### 4.1. Primitivas y recursos entregados por Payku

| Recurso | Función / Descripción literal | Endpoint / URL |
| :--- | :--- | :--- |
| **PayIn** | Cobra con un link de pago y recibe la confirmación en tu webhook. | `POST /api/transaction` |
| **PayOut** | Paga a una cuenta bancaria desde tu wallet y sigue el estado del pago. | `POST /api/wallet/payout` |
| **Sandbox** | Prueba todo sin plata real, con las tarjetas de prueba de la documentación. | `https://des.payku.cl/api` |
| **Docs para tu LLM** | Toda la documentación en un Markdown y una colección de Postman que firma por ti. | https://docs.payku.com/ai/payku-docs-es.md (`docs.payku.com/ai/payku-docs-es.md`) |

### 4.2. Separación clave de responsabilidades (Qué trae Payku vs. qué construyes tú)

- **Payku provee:**
  - Cobros mediante link de pago + notificaciones de confirmación por webhook (`PayIn` — `POST /api/transaction`).
  - Transferencias/pagos hacia cuentas bancarias desde una wallet + seguimiento de estado (`PayOut` — `POST /api/wallet/payout`).
  - Entorno de pruebas sin dinero real (`https://des.payku.cl/api`) con tarjetas de prueba documentadas.
  - Documentación consolidada en Markdown (`https://docs.payku.com/ai/payku-docs-es.md`) y una colección de Postman que gestiona la firma de requests por ti.
- **Payku NO provee (capa a construir por el participante):**
  - Sistema de alias, identidades, directorio usuario↔teléfono↔cuenta bancaria, lógica de invitación/onboarding por chat, orquestación con agentes, conciliación, reglas antifraude o UI/bot.
  - Texto literal del brief: *"La API de Payku no trae alias. Esa capa la inventas tú, encima de PayIn y PayOut."*

---

## 5. Caso / Arquitectura de Referencia: "Así se suma alguien nuevo"

El brief incluye un flujo ilustrativo de crecimiento viral sin fricción basado en alias y WhatsApp:

> *Una idea con alias: el ecosistema crece con cada pago. Nadie llena un formulario.*

### Flujo paso a paso (1 → 4)

1. **Paso 1 — El pago**
   - `@cami le paga a un número sin registro.`
2. **Paso 2 — La invitación**
   - `Le avisan por WhatsApp que tiene plata esperando.`
3. **Paso 3 — La respuesta**
   - `Contesta con su cuenta bancaria. Sin formularios.`
4. **Paso 4 — El alias** *(estado final activo)*
   - `Recibe su plata y ya puede cobrar y pagar.`

### Implicancias técnicas implícitas en este flujo de referencia
- Un usuario existente (ej. `@cami`) puede iniciar un pago referenciando un número telefónico (o alias) de un destinatario que aún no está registrado en la plataforma.
- El sistema realiza el cobro al pagador (`PayIn`) o retiene la intención de pago y dispara un mensaje proactivo por WhatsApp al destinatario invitándolo a reclamar los fondos (requiere contemplar plantillas/mensajería saliente oficial si el usuario nunca ha escrito antes al bot).
- El destinatario responde en el mismo chat con los datos de su cuenta bancaria, evitando formularios web tradicionales.
- El sistema vincula el alias/identidad al número de WhatsApp que respondió, ejecuta la dispersión hacia su cuenta (`PayOut`) y deja al usuario habilitado para cobrar y pagar en el sistema.

---

## 6. Preguntas Guía: "Preguntas para partir"

> **Nota del documento:** *No son requisitos* (funcionan como disparadores de diseño e ingeniería para explorar problemas reales).

- **01:** ¿Y si pagarle a alguien fuera tan fácil como mencionarlo en un chat?
- **02:** ¿Qué tan corto puede ser el camino entre recibir un mensaje y tener un alias?
- **03:** ¿Cómo le llega la invitación a alguien que nunca le ha escrito a tu bot?
- **04:** ¿Cómo sabe un agente quién es quién y cuánta plata puede mover?
- **05:** ¿Cómo se ve una confirmación de pago que un agente no pueda saltarse?
- **06:** ¿Qué necesita un almacén para cobrar por WhatsApp sin instalar nada?

### Temas de diseño que sugieren estas preguntas
- **UX conversacional y menciones (`01`, `02`, `06`):** Pagos iniciados desde mensajes o menciones (`@alias`), onboarding en pocos mensajes, y cobro en comercios de barrio/almacenes únicamente vía WhatsApp sin apps ni hardware adicional.
- **Mensajería saliente en WhatsApp (`03`):** Manejo de primer contacto con usuarios que no han iniciado conversación previa con el bot (en el marco de WhatsApp Cloud API / plantillas).
- **Seguridad e identidad en Agentes de IA (`04`, `05`):** Autenticación/identificación de usuarios y permisos/límites de gasto para agentes, más verificación criptográfica o determinística de confirmaciones de pago (por ejemplo, vía webhook de `PayIn` y no solo por texto del chat o del LLM) para evitar bypass o *prompt injection*.

---

## 7. Reglas y Consideraciones Obligatorias: "A tener en cuenta"

El documento cierra con tres lineamientos clave en tarjetas destacadas:

1. **Solo sandbox**
   - `Sin plata real, sin tarjetas reales y sin datos de terceros.`
   - Toda la demo y desarrollo debe operar contra el ambiente sandbox (`https://des.payku.cl/api`) usando tarjetas de prueba y datos ficticios/propios de prueba.
2. **Canal oficial**
   - `WhatsApp por la Cloud API de Meta o un proveedor autorizado.`
   - Si la solución usa WhatsApp, debe integrarse mediante la API oficial (Meta WhatsApp Cloud API o BSP/proveedor autorizado), no mediante automatizaciones no oficiales o scraping.
3. **El alias tiene dueño**
   - `Queda ligado al número de WhatsApp que respondió.`
   - Principio de seguridad y propiedad de identidad: el alias no es libre ni suplantable; su titularidad queda atada al número de WhatsApp verificado que completó la respuesta/registro.

---

## 8. Mapa Rápido para Usar como Contexto de Proyecto

- **Objetivo de negocio/producto:** Eliminar la fricción de *"pásame tus datos"* al pagar y de llevar la cobranza *"en una planilla"* al cobrar.
- **Actores posibles:** Personas, Pymes/Independientes (ej. almacenes), Agentes de IA, o infraestructura/antifraude que los habilite.
- **Core API disponible:**
  - Entrada de dinero: `POST /api/transaction` (`PayIn` + webhook de confirmación).
  - Salida de dinero: `POST /api/wallet/payout` (`PayOut` + seguimiento de estado).
  - Ambiente: `https://des.payku.cl/api` (Sandbox).
  - Referencia API completa para LLM: https://docs.payku.com/ai/payku-docs-es.md
- **Líneas rojas (qué evitar):** Ideas fintech abstractas sin flujo real de dinero, wrappers genéricos de asesor financiero con ChatGPT, y bots de trading o promesas de rentabilidad.
- **Restricciones técnicas/operativas:** Usar solo Sandbox (sin dinero, tarjetas reales ni datos de terceros), usar WhatsApp oficial (Cloud API de Meta o proveedor autorizado) si se usa WhatsApp, y asegurar la propiedad del alias vinculada al número que responde.
