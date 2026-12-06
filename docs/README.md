# SQL Agent con LangChain - Documentación Completa

## Descripción General

Este proyecto implementa un **SQL Agent** usando LangChain que puede responder preguntas en lenguaje natural sobre una base de datos SQL. El agente utiliza Azure OpenAI para generar consultas SQL y proporcionar respuestas basadas en los resultados.

## Arquitectura del Proyecto

```
├── requirements.txt          # Dependencias del proyecto
├── settings.py              # Configuración centralizada (carga .env)
├── main.py                  # Punto de entrada principal
├── .env                     # Variables de entorno (ignorado por git)
├── .env.example            # Plantilla de configuración
├── .gitignore              # Archivos ignorados por git
└── sql_agent/              # Paquete principal del agente
    ├── __init__.py         # Inicialización del paquete
    ├── llm.py              # Configuración del modelo LLM
    ├── db.py               # Conexión y configuración de base de datos
    ├── prompts.py          # Prompts del sistema para el agente
    └── agent.py            # Construcción del agente SQL
```

## Análisis Detallado de Archivos

### 1. `requirements.txt`
**Qué hace:** Define las dependencias necesarias del proyecto.

**Dependencias principales:**
- `langchain>=1.2.0,<2.0` - Framework principal para agentes
- `langchain-community>=0.3.0,<1.0` - Herramientas comunitarias (SQLDatabaseToolkit)
- `langchain-openai>=0.3.0,<1.0` - Integración con Azure OpenAI
- `sqlalchemy>=2.0.0,<3.0` - ORM para conexiones de base de datos
- `openai>=1.0.0,<2.0` - Cliente OpenAI (usado internamente por langchain-openai)

### 2. `settings.py`
**Qué hace:** Centraliza toda la configuración del proyecto y carga variables de entorno.

**Funciones principales:**
- `_load_dotenv()`: Carga variables desde `.env` sin sobrescribir las del sistema
- `_normalize_provider_env()`: Mapea `OPENAI_API_KEY` a `AZURE_OPENAI_API_KEY` si falta
- `Settings`: Clase que expone todas las configuraciones como atributos

**Por qué lo hace así:**
- **Separación de configuración:** Evita hardcodear valores en el código
- **Flexibilidad:** Permite usar variables de entorno o archivo .env
- **Compatibilidad:** Mantiene retrocompatibilidad entre OpenAI y Azure OpenAI

### 3. `main.py`
**Qué hace:** Punto de entrada que maneja la interacción con el usuario.

**Modos de ejecución:**
1. **Modo comando:** `python main.py "¿Cuántos clientes hay?"`
2. **Modo interactivo:** `python main.py` (bucle de preguntas)

**Función `_extract_text()`:**
- Extrae el texto de respuesta del agente
- Maneja diferentes formatos de respuesta de LangChain
- **Por qué:** Los agentes pueden devolver estructuras complejas, necesitamos solo el texto

### 4. `sql_agent/llm.py`
**Qué hace:** Construye el modelo de lenguaje (LLM) con configuración Azure OpenAI.

**Lógica de decisión:**
```python
if (endpoint and api_version and deployment):
    # Usar Azure OpenAI
    return init_chat_model(f"azure_openai:{model}", azure_deployment=deployment)
else:
    # Fallback a OpenAI estándar
    return init_chat_model(model)
```

**Por qué esta estructura:**
- **Flexibilidad:** Permite usar Azure OpenAI o OpenAI estándar
- **Configuración automática:** LangChain maneja la autenticación internamente
- **Fail-safe:** Si falta configuración Azure, usa OpenAI normal

### 5. `sql_agent/db.py`
**Qué hace:** Maneja la conexión a la base de datos y crea datos de ejemplo.

**Funciones:**
- `_ensure_sqlite_sample_db()`: Crea una DB SQLite de ejemplo si no existe
- `build_sql_database()`: Retorna un objeto `SQLDatabase` de LangChain

**Datos de ejemplo creados:**
```sql
-- Tabla customers
CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT, country TEXT)
INSERT INTO customers VALUES (1, 'Alice', 'CL'), (2, 'Bob', 'AR')

-- Tabla orders  
CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER, amount REAL, created_at TEXT)
INSERT INTO orders VALUES (1, 1, 120.5, '2026-01-01'), (2, 1, 19.9, '2026-01-02'), (3, 2, 220.0, '2026-01-03')
```

**Por qué crear datos de ejemplo:**
- **Testing inmediato:** Permite probar el agente sin configurar una DB real
- **Demostración:** Muestra las capacidades del agente
- **Desarrollo:** Facilita el desarrollo sin dependencias externas

### 6. `sql_agent/prompts.py`
**Qué hace:** Define el prompt del sistema que guía el comportamiento del agente.

**Instrucciones clave del prompt:**
- Crear consultas SQL sintácticamente correctas para el dialecto específico
- Limitar resultados a `TOP_K` (default: 5)
- **SIEMPRE** inspeccionar tablas disponibles primero
- **NO** ejecutar comandos DML (INSERT, UPDATE, DELETE, DROP)
- Verificar consultas antes de ejecutar
- Reintentar si hay errores

**Por qué este prompt:**
- **Seguridad:** Previene modificaciones accidentales de datos
- **Eficiencia:** Limita resultados para evitar respuestas muy largas
- **Metodología:** Fuerza un flujo de trabajo estructurado (explorar → consultar → responder)

### 7. `sql_agent/agent.py`
**Qué hace:** Ensambla todos los componentes para crear el agente SQL final.

**Proceso de construcción:**
1. **LLM:** Obtiene el modelo configurado (Azure OpenAI)
2. **Database:** Obtiene la conexión a la base de datos
3. **Toolkit:** Crea `SQLDatabaseToolkit` con herramientas SQL
4. **Tools:** Extrae las herramientas del toolkit
5. **Prompt:** Genera el prompt del sistema específico para el dialecto
6. **Agent:** Usa `create_agent()` para crear el agente final

**Herramientas incluidas en SQLDatabaseToolkit:**
- `sql_db_list_tables`: Lista tablas disponibles
- `sql_db_schema`: Obtiene esquema de tablas específicas  
- `sql_db_query`: Ejecuta consultas SQL
- `sql_db_query_checker`: Valida consultas antes de ejecutar

## Configuración Actual (.env)

```bash
# Azure OpenAI
AZURE_OPENAI_ENDPOINT=https://openai-monitoreoredes.openai.azure.com/
OPENAI_API_VERSION=2024-12-01-preview
AZURE_OPENAI_DEPLOYMENT_NAME=imp-gpt-5-mini
AZURE_OPENAI_API_KEY=<tu-clave>

# Modelo
LC_MODEL=gpt-5-mini
LC_TEMPERATURE=0

# Base de datos (actual: SQLite local)
DATABASE_URI=sqlite:///sample.db
SQLITE_AUTO_CREATE_SAMPLE_DB=true

# Comportamiento del agente
SQL_AGENT_TOP_K=5
```

## Cómo Cambiar a SQL Server de Azure

### 1. Instalar Driver SQL Server

Agregar a `requirements.txt`:
```txt
pyodbc>=4.0.0,<5.0
# O alternativamente:
# pymssql>=2.2.0,<3.0
```

### 2. Actualizar Variables de Entorno

En tu `.env`:
```bash
# Cambiar de SQLite a SQL Server
DATABASE_URI=mssql+pyodbc://usuario:password@servidor.database.windows.net:1433/nombre_db?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no

# Deshabilitar creación automática de SQLite
SQLITE_AUTO_CREATE_SAMPLE_DB=false
```

### 3. Formato de Connection String para Azure SQL

**Opción 1: Autenticación SQL**
```bash
DATABASE_URI=mssql+pyodbc://usuario:password@servidor.database.windows.net:1433/basedatos?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no
```

**Opción 2: Autenticación Azure AD**
```bash
DATABASE_URI=mssql+pyodbc://servidor.database.windows.net:1433/basedatos?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=no&Authentication=ActiveDirectoryIntegrated
```

### 4. Modificar `sql_agent/db.py` (Opcional)

Si quieres agregar validación específica para SQL Server:

```python
def build_sql_database() -> SQLDatabase:
    # Solo crear SQLite de ejemplo si es SQLite
    _ensure_sqlite_sample_db()
    
    # Validar conexión SQL Server
    if settings.DATABASE_URI.startswith("mssql"):
        # Aquí podrías agregar validaciones específicas de SQL Server
        pass
    
    return SQLDatabase.from_uri(settings.DATABASE_URI)
```

## Sistema de Memoria Actual

### ⚠️ **IMPORTANTE: NO HAY MEMORIA PERSISTENTE**

El agente actual **NO mantiene memoria** entre conversaciones. Cada invocación de `agent.invoke()` es **independiente**.

### Cómo Funciona Actualmente

1. **Modo Comando:** `python main.py "pregunta"`
   - Una sola pregunta → Una sola respuesta
   - **Sin memoria**

2. **Modo Interactivo:** `python main.py`
   - Bucle de preguntas en la misma sesión
   - **Sin memoria entre preguntas**
   - Cada pregunta se procesa independientemente

### Por Qué No Hay Memoria

El código actual usa:
```python
result = agent.invoke({"messages": [HumanMessage(content=question)]})
```

Cada llamada crea un **nuevo contexto** con solo el mensaje actual, sin historial previo.

### Cómo Agregar Memoria Persistente

Para que el agente recuerde conversaciones, necesitas modificar `main.py`:

#### Opción 1: Memoria en Sesión (Temporal)
```python
from langchain.memory import ConversationBufferMemory

def main():
    agent = build_sql_agent()
    messages = []  # Historial de la sesión
    
    while True:
        question = input("> ").strip()
        if question.lower() in {"exit", "quit"}:
            return
            
        # Agregar pregunta al historial
        messages.append(HumanMessage(content=question))
        
        # Invocar con todo el historial
        result = agent.invoke({"messages": messages})
        
        # Agregar respuesta al historial
        if isinstance(result, dict) and "messages" in result:
            messages.extend(result["messages"])
            
        print(_extract_text(result))
```

#### Opción 2: Memoria Persistente con Checkpointer
```python
from langgraph.checkpoint.memory import MemorySaver

def build_sql_agent():
    model = build_llm()
    db = build_sql_database()
    toolkit = SQLDatabaseToolkit(db=db, llm=model)
    tools = toolkit.get_tools()
    system_prompt = build_system_prompt(dialect=db.dialect)
    
    return create_agent(
        model,
        tools,
        system_prompt=system_prompt,
        checkpointer=MemorySaver()  # Agregar memoria
    )

def main():
    agent = build_sql_agent()
    thread_id = "user_session_1"  # ID único por usuario
    
    while True:
        question = input("> ").strip()
        if question.lower() in {"exit", "quit"}:
            return
            
        result = agent.invoke(
            {"messages": [HumanMessage(content=question)]},
            {"configurable": {"thread_id": thread_id}}  # Mantener contexto
        )
        print(_extract_text(result))
```

### Limitaciones de Memoria

1. **Costo:** Más tokens = mayor costo en Azure OpenAI
2. **Límites de contexto:** Los modelos tienen límites de tokens
3. **Rendimiento:** Más contexto = respuestas más lentas

## Instalación y Uso

### 1. Instalar Dependencias
```bash
pip install -r requirements.txt
```

### 2. Configurar Variables
Copia `.env.example` a `.env` y completa:
```bash
cp .env.example .env
# Editar .env con tus credenciales
```

### 3. Ejecutar
```bash
# Modo comando
python main.py "¿Cuántos clientes hay en la base de datos?"

# Modo interactivo  
python main.py
```

## Integración con LangSmith

### ¿Qué es LangSmith?
LangSmith es la plataforma de observabilidad de LangChain que permite:
- **Tracing:** Visualizar cada paso del agente (prompts, tool calls, respuestas)
- **Debugging:** Identificar errores y optimizar el rendimiento
- **Monitoring:** Monitorear el uso en producción
- **Evaluation:** Evaluar la calidad de las respuestas

### Configuración de LangSmith

#### 1. Variables de Entorno
Agregar a tu `.env`:
```bash
# --- LangSmith Tracing ---
# Enable LangSmith tracing for observability and debugging
LANGSMITH_TRACING=true
# Your LangSmith API key (get from https://smith.langchain.com)
LANGSMITH_API_KEY=lsv2_pt_your_api_key_here
# Project name for organizing traces
LANGSMITH_PROJECT=sql-chatbot-monitoring
# LangSmith API endpoint (optional, defaults to https://api.smith.langchain.com)
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
```

#### 2. Obtener API Key
1. Ve a [https://smith.langchain.com](https://smith.langchain.com)
2. Crea una cuenta o inicia sesión
3. Ve a Settings → API Keys
4. Crea una nueva API key
5. Copia la key que comienza con `lsv2_pt_`

#### 3. Funcionalidades Implementadas

**Tracing Automático:**
- Todas las interacciones del agente se registran automáticamente
- Cada consulta SQL se rastrea con contexto completo
- Errores y excepciones se capturan en las trazas

**Funciones con Tracing:**
- `SQL Chatbot Session`: Sesión completa del chatbot
- `SQL Agent Query`: Procesamiento individual de consultas
- `Extract Response Text`: Extracción de respuestas del agente

#### 4. Visualización en LangSmith

Una vez configurado, podrás ver en el dashboard de LangSmith:
- **Traces:** Cada conversación con el agente
- **Runs:** Pasos individuales (tool calls, LLM calls)
- **Performance:** Latencia, tokens usados, costos
- **Errors:** Fallos y excepciones con contexto completo

#### 5. Beneficios para el Monitoreo

**Debugging:**
- Ver exactamente qué consultas SQL genera el agente
- Identificar prompts que causan errores
- Analizar el razonamiento del agente paso a paso

**Optimización:**
- Medir latencia de consultas SQL
- Optimizar prompts basado en resultados reales
- Identificar patrones de uso

**Monitoreo en Producción:**
- Alertas automáticas por errores
- Métricas de uso y rendimiento
- Análisis de conversaciones problemáticas

### Uso con LangSmith Habilitado

```bash
# El chatbot mostrará información de LangSmith al iniciar
python main.py
# Output:Starting SQL Chatbot with LangSmith project: sql-chatbot-monitoring
# Output: LangSmith tracing enabled for project: sql-chatbot-monitoring
```

## Próximos Pasos Recomendados

1. **Configurar LangSmith** para observabilidad completa
2. **Agregar memoria persistente** (como se mostró arriba)
3. **Implementar logging** para auditar consultas SQL
4. **Agregar validación de permisos** por usuario
5. **Crear tests unitarios** para cada módulo
6. **Implementar rate limiting** para evitar abuso
7. **Usar LangSmith evaluations** para medir calidad de respuestas

## Seguridad

- ✅ **Solo consultas SELECT:** El prompt prohíbe DML
- ✅ **Límite de resultados:** Máximo `TOP_K` registros
- ✅ **Validación de consultas:** Usa `sql_db_query_checker`
- ⚠️ **Falta:** Validación de permisos por tabla/usuario
- ⚠️ **Falta:** Logging de consultas ejecutadas
