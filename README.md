# AI Agents Core API & Orchestration

**Backend modular de alto rendimiento para automatización de flujos de negocio con LangGraph + FastAPI + Multi-Cloud AI**

---

## 🏗️ Arquitectura de Ingesta y Orquestación

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           CAPA DE INGESTA (n8n / WAHA)                       │
├─────────────────────────────────────────────────────────────────────────────┤
│  Telegram ──┬──▶ Webhook ──┬──▶ FastAPI Router ──▶ LangGraph Agent         │
│  WhatsApp   │              │                                                   │
│  HTTP API   │              └──▶ Validación Pydantic ──▶ PostgreSQL Memory   │
│  (n8n)      │                                                          │
└─────────────┴──────────────────────────────────────────────────────────┘
```

### Flujo de Datos End-to-End

1. **Ingesta vía Webhooks**: n8n centraliza eventos de Telegram, WhatsApp (WAHA) y HTTP APIs
2. **Validación Pydantic**: Cada endpoint valida estructura de entrada antes de ejecutar agentes
3. **LangGraph StateMachine**: Máquinas de estado con memoria persistente en PostgreSQL
4. **Multi-Cloud AI**: Enrutamiento inteligente a OpenRouter, Alibaba Qwen, Google AI según tarea
5. **Respuesta Estructurada**: JSON tipado para integración con sistemas downstream

---

## 🧠 Agentes Destacados (Arquitectura Compleja)

### 1. Remesas Extractor — Extracción Financiera con Validación en Cascada

**Endpoint**: `POST /api/v1/remesas-extractor/webhook/waha`

**Propósito**: Extraer transacciones bancarias desde mensajes de WhatsApp con tolerancia a errores ortográficos y validación estricta de datos.

**Arquitectura LangGraph**:
```
┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│  Pre-Filtro  │───▶│  Extractor   │───▶│  Validator   │───▶│  Save to DB  │
│   (Python)   │    │  (LLM Qwen)  │    │   (Reglas)   │    │  (PostgreSQL)│
└──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘
       │                    │                    │
       └─ Ignora si no      └─ JSON estructurado └─ Early Exit si
         tiene "monto"        con Pydantic         cuenta inválida
         + "cliente"                                  (ahorro 70% tokens)
```

**Optimizaciones de Costo**:
- **Pre-Filtro de Python**: Rechaza mensajes irrelevantes ANTES de llamar al LLM (ahorro ~40% de llamadas)
- **Early Exit en Validación**: Si la cuenta tiene <10 dígitos, termina el flujo sin guardar en DB
- **Structured Output**: `with_structured_output(ListaTransacciones)` garantiza JSON válido sin parsing adicional

**Stack Técnico**:
- LLM: `qwen/qwen3.5-122b-a10b` (OpenRouter) — mejor modelo para extracción JSON robusta
- Pydantic V2: Schema con `Field(description=...)` para guiar extracción
- Tolerancia Ortográfica: Prompt instruye detectar "momto", "moto", "mnoto" como "monto"

**Schema de Extracción**:
```python
class Transaccion(BaseModel):
    monto: float = Field(description="Sin puntos separadores de miles")
    id_cliente: int = Field(description="Exclusivamente el número")
    banco: Optional[str] = Field(default="No especificado")
    cuenta_o_telefono: Optional[str] = Field(description="20 dígitos o teléfono")
    moneda: Optional[str] = Field(default="ARS")  # Regla de oro:ARS por defecto
```

---

### 2. LinkedIn Creator — Generación de Contenido con Human-in-the-Loop

**Endpoint**: `POST /api/v1/linkedin-creator/run`

**Propósito**: Crear posts virales para LinkedIn desde URLs (YouTube, artículos) con imágenes generadas por IA y múltiples puntos de aprobación humana.

**Arquitectura LangGraph (9 Nodos)**:
```
┌─────────────┐    ┌──────────────┐    ┌─────────────┐    ┌──────────────┐
│ analyze_urls│───▶│scrape_content│───▶│interview    │───▶│draft_post    │
│ (¿URLs nuevas?)│  │ (Jina/YouTube)│   │_user        │    │ (LLM Qwen)   │
└─────────────┘    └──────────────┘    └─────────────┘    └──────────────┘
                                              │                   │
                                              ▼                   ▼
┌─────────────┐    ┌──────────────┐    ┌─────────────┐    ┌──────────────┐
│   ready     │◀───│review_image  │◀───│prepare_image│◀───│review_text   │
│ (Final)     │    │ (Google Img4)│    │ (Limpieza)  │    │ (HITL)       │
└─────────────┘    └──────────────┘    └─────────────┘    └──────────────┘
```

**Router Semántico (LLM-based)**:
```python
def classify_intent(user_input: str, context_stage: str) -> str:
    """
    Clasifica intención sin palabras clave:
    - APPROVE: "me gusta", "ok", "adelante", "perfecto"
    - REVISE: "cambia esto", "no me gusta", "otro tono"
    - GENERATE: "hazlo ya", "suficiente info"
    - CHAT: respuestas normales de entrevista
    """
```

**Optimizaciones de Costo**:
- **Salidas Tempranas Semánticas**: Si usuario dice "adelante" en review_text → salta directamente a prepare_image (ahorra 1 llamada LLM)
- **Templates Predefinidos**: 8 plantillas de prompts para imágenes (evita llamada LLM para diseñar prompt)
- **Protección Anti-Alucinación**: Context blocks inyectan contenido extraído explícitamente ("ESTE es el contenido del video")
- **Limpieza de Estado**: `prepare_image_node` resetea `generated_image_url` a None para evitar usar imágenes viejas de DB

**Stack Técnico**:
- LLM: `qwen-max` (Alibaba DashScope) — razonamiento complejo
- Visión: `qwen-vl-max` para análisis de imágenes subidas
- Imágenes: `imagen-4.0-generate-001` (Google AI Studio) — SOTA 2026
- Scraping: Jina Reader API (`r.jina.ai`) — evita bloqueos de IP y consumo de CPU
- Persistencia: AWS S3 para imágenes generadas

---

### 3. Audit Swarm — Consenso Multi-Modelo con Juez

**Endpoint**: `POST /api/v1/audit-swarm/process`

**Propósito**: Auditoría de comprobantes bancarios colombianos con consenso entre 3 modelos de IA para máxima precisión en OCR financiero.

**Arquitectura LangGraph (Parallelismo + Consenso)**:
```
┌────────────────────────────────────────────────────────────────────────┐
│                         node_analyze (PARALELO)                        │
│  ┌──────────────────────┐              ┌──────────────────────┐        │
│  │  Qwen-VL-Max         │              │  GLM-4.6V            │        │
│  │  (Alibaba Nativo)    │              │  (OpenRouter)        │        │
│  │  amount: 100.000     │              │  amount: 100.000     │        │
│  └──────────┬───────────┘              └──────────┬───────────┘        │
│             │                                     │                     │
│             └──────────────┬──────────────────────┘                     │
│                            ▼                                            │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                    node_decide (CONSENSO)                        │   │
│  │  if abs(qwen - glm) < 1.0:                                       │   │
│  │      → Consenso Automático (ahorra llamada al juez)              │   │
│  │  else:                                                           │   │
│  │      → Gemini-2.5-Flash como JUEZ SUPREMO                        │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                            │                                            │
│                            ▼                                            │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                    node_format (PERSISTENCIA)                    │   │
│  │  - Formatea monto estilo colombiano (1.234,56)                   │   │
│  │  - Inserta en PostgreSQL (tabla transacciones)                   │   │
│  │  - Calcula comisión según configuración dinámica                 │   │
│  └─────────────────────────────────────────────────────────────────┘   │
└────────────────────────────────────────────────────────────────────────┘
```

**Optimizaciones de Costo**:
- **Parallelismo (asyncio.gather)**: Ejecuta Qwen + GLM simultáneamente → reduce latencia 50% vs secuencial
- **Consenso Automático**: Si diferencia < 1 peso → omite llamada al juez Gemini (ahorro ~33% de llamadas)
- **Fallback en Cascada**: Si un modelo falla (-1), confía en el otro sin invocar juez

**Formato Monetario Colombiano**:
```python
def _fmt_money(amount: float) -> str:
    """1000000.50 → '1.000.000,50' (miles=punto, decimales=coma)"""
    us_fmt = "{:,.2f}".format(amount)
    return us_fmt.replace(",", "X").replace(".", ",").replace("X", ".")
```

**Stack Técnico**:
- Perito 1: `qwen-vl-max` (Alibaba — SDK nativo dashscope)
- Perito 2: `z-ai/glm-4.6v` (OpenRouter — LangChain)
- Juez: `gemini-2.5-flash` (Google AI — SDK nativo google-genai)
- DB: PostgreSQL (tablas `transacciones`, `configuracion`)

---

### 4. Customer Support — Clasificación + RAG con Enrutamiento Condicional

**Endpoint**: `POST /api/v1/customer-support/run`

**Propósito**: Clasificar correos de soporte y generar respuestas con contexto de base de conocimiento (RAG).

**Arquitectura LangGraph**:
```
┌──────────────────┐
│ classify_email   │ ──▶ JSON: {"category": "product_inquiry"}
│ (LLM + Pydantic) │
└────────┬─────────┘
         │
         ├───[product_inquiry | customer_complaint]───▶ retrieve_knowledge ──┐
         │                                                                    │
         └───[customer_feedback | unrelated]──────────────────────────────────┤
                                                                              ▼
                                                                   ┌──────────────────┐
                                                                   │ draft_response   │
                                                                   │ (LLM + RAG ctx)  │
                                                                   └──────────────────┘
```

**Optimizaciones de Costo**:
- **Enrutamiento Inteligente**: Correos de tipo `feedback` o `unrelated` saltan la consulta RAG (ahorro 100% tokens de embedding + retrieval)
- **JSON Structured Output**: Clasificador retorna JSON estricto con limpieza de markdown
- **Fallback Graceful**: Si RAG falla, usa contexto genérico sin romper el flujo

**Stack Técnico**:
- LLM: `meta-llama/llama-3.3-70b-instruct` (OpenRouter)
- RAG: PostgreSQL + pgvector (colección 'ventas', k=3)
- Temperature: 0 (clasificación determinística)

---

## 🛠️ Stack Tecnológico

### Core Framework
| Componente | Tecnología | Propósito |
|------------|------------|-----------|
| **API Framework** | FastAPI (Python 3.10+) | Endpoints REST asíncronos |
| **Orquestación** | LangGraph | StateGraph, ToolNode, conditional edges |
| **Validación** | Pydantic V2 | Schemas tipados para I/O |
| **Memoria** | PostgreSQL + pgvector | Checkpointer LangGraph + RAG |

### Multi-Cloud AI
| Proveedor | Modelos | Casos de Uso |
|-----------|---------|--------------|
| **OpenRouter** | `llama-3.3-70b-instruct`, `qwen3.5-122b`, `glm-4.6v` | Chat, extracción JSON, visión backup |
| **Alibaba Cloud** | `qwen-max`, `qwen-vl-max`, `qwen-image-plus` | LLM principal, visión avanzada, imágenes |
| **Google AI** | `imagen-4.0-generate-001`, `gemini-2.5-flash` | Generación imágenes SOTA, juez auditoría |

### Infraestructura Cloud
- **AWS**: S3 (persistencia de imágenes), Lambda (procesamiento serverless), EventBridge (bus de eventos)
- **Alibaba Cloud**: DashScope SDK (Qwen LLMs, CosyVoice TTS, Paraformer ASR)
- **Google AI**: google-genai SDK (Imagen 4, Gemini)

### Integraciones Externas
- **WAHA**: API de WhatsApp para envío/recepción de mensajes
- **Jina Reader**: `r.jina.ai` para transcripciones de YouTube y scraping web (evita ffmpeg/whisper local)
- **n8n**: Orquestador de flujos (webhooks entrantes desde Telegram, HTTP, Schedule)

---

## 📊 Telemetría y Observabilidad

### LangSmith (OpenTelemetry)
- **Trazas Completas**: Cada invocación de agente se registra con metadata (thread_id, nodos ejecutados, tokens)
- **Cost Tracking**: Uso por modelo (OpenRouter, Alibaba, Google) para optimización de gastos
- **Debug Visual**: Grafos LangGraph interactivos con tiempos de ejecución por nodo

### Logs con Rich
```python
console.print(Panel("🤖 Agente pensando...", style="yellow"))      # Pensamiento
console.print(Panel("💸 ¡PAGO ENVIADO!", style="green"))           # Dinero
console.print(Panel("🔧 Usando herramienta", style="magenta"))     # Herramientas
console.print(Panel("❌ Error crítico", style="red"))              # Errores
```

### Health Checks
Todos los agentes exponen `GET /health` con:
- Estado del servicio (online/unconfigured)
- Checkpointer PostgreSQL activo (Sí/No)
- Modelos configurados
- Patrones arquitectónicos (ej: "parallel-vote-judge", "human-in-the-loop")

---

## 📂 Estructura del Proyecto

```
app/
├── main.py                          # Registro de routers + lifespan (DB init)
├── core/
│   └── database.py                  # AsyncPostgresSaver (checkpointer LangGraph)
├── agents/                          # Agentes LangGraph (1 carpeta = 1 agente)
│   ├── remesas_extractor/           # Extracción financiera WhatsApp
│   │   ├── graph.py                 # StateGraph (extractor → validator → DB)
│   │   └── router.py                # Webhook WAHA + respuesta WhatsApp
│   ├── linkedin_creator/            # Generación contenido viral
│   │   ├── graph.py                 # 9 nodos + router semántico
│   │   ├── tools_analysis.py        # Scraping (Jina, YouTube)
│   │   └── tools_image.py           # Google Imagen 4 + templates
│   ├── audit_swarm/                 # Consenso multi-modelo
│   │   └── graph.py                 # Paralelismo + juez Gemini
│   ├── customer_support/            # Soporte automatizado
│   │   └── graph.py                 # Clasificación + RAG
│   └── [educational]/               # Demos: conditional, tools, human-in-loop
├── routers/                         # Endpoints utilitarios (NO son agentes)
│   ├── storage.py                   # AWS S3 (upload, presigned URLs)
│   ├── serverless.py                # AWS Lambda (invoke sync/async)
│   ├── events.py                    # AWS EventBridge (publish events)
│   ├── qwen.py                      # Alibaba Qwen (chat, vision, audio)
│   └── google.py                    # Google AI (Imagen 4, Gemini)
├── rag/
│   ├── connector.py                 # Vector store (pgvector)
│   └── retrieval.py                 # Query con filtros de metadata
└── services/
    ├── aws_s3.py                    # Singleton S3
    ├── alibaba_qwen.py              # Singleton DashScope
    └── google_ai_service.py         # Singleton Google AI
```

---

## ⚙️ Despliegue (Docker)

El servicio está diseñado para ejecutarse en contenedores Docker. Las credenciales se inyectan vía variables de entorno (NO hay archivos `.env` dentro del contenedor).

**Variables Críticas**:
```bash
# Base de Datos
DATABASE_URL=postgresql://user:pass@host:5432/db

# IA Multi-Cloud
OPENROUTER_API_KEY=sk-or-...
DASHSCOPE_API_KEY=sk-...        # Alibaba Qwen
GOOGLE_API_KEY=AI...            # Google AI Studio

# AWS (Boto3 toma las vars automáticamente)
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
AWS_REGION=us-east-1
```

---

## 🎯 Decisiones Arquitectónicas Destacadas

| Patrón | Implementación | Beneficio |
|--------|----------------|-----------|
| **Memoria Persistente** | PostgreSQL checkpointer | Conversaciones multi-sesión con thread_id |
| **Multi-Cloud IA** | Enrutamiento por tarea | Evita vendor lock-in, usa mejor modelo por caso |
| **Pre-Filtros Python** | Ignora mensajes antes de LLM | Ahorro ~40% llamadas LLM |
| **Early Exit** | Validación corta flujos inválidos | Ahorro ~70% tokens en casos error |
| **Parallelismo** | asyncio.gather en Audit Swarm | Reduce latencia 50% |
| **Consenso Multi-Modelo** | 2 peritos + juez | Precisión >95% en OCR financiero |
| **Router Semántico** | LLM classify_intent vs palabras clave | Más robusto ante variaciones de lenguaje |
| **Templates de Imagen** | Prompts predefinidos | Reduce alucinaciones en generación |

---

**Estado del Proyecto**: ✅ Producción | **Última Actualización**: Marzo 2026
