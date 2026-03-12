# Reglas Maestras - Proyecto LangGraph + FastAPI

## 1. Arquitectura General

### 1.1 Estructura de Directorios
```
app/
├── core/           # Configuración base (DB, lifecycle)
├── rag/            # Sistema de recuperación vectorial
├── agents/         # Agentes LangGraph (uno por carpeta)
├── services/       # Integraciones Cloud (SINGLETONS)
│   ├── aws_s3.py           # Gestión de archivos y URLs firmadas
│   ├── aws_lambda.py       # Ejecución de código serverless
│   ├── aws_eventbridge.py  # Bus de eventos
│   ├── alibaba_qwen.py     # Modelos Qwen (DashScope)
│   └── google_ai_service.py # Modelos Google AI (Imagen 4, Gemini)
└── routers/        # Endpoints Utilitarios
    ├── storage.py          # API de subida de archivos
    ├── serverless.py       # API de invocación de funciones
    ├── events.py           # API de eventos EventBridge
    ├── qwen.py             # API de modelos Alibaba Cloud
    └── google.py           # API de modelos Google AI
```

### 1.2 Flujo de Datos
```
n8n → FastAPI Router → LangGraph Agent → PostgreSQL
```

### 1.3 Arquitectura Híbrida (VPS + AWS Serverless)

**Patrón:** VPS para lógica de negocio + AWS para servicios managed

```
┌─────────────────┐      ┌──────────────────┐      ┌─────────────────┐
│   Cliente VPS   │─────▶│  FastAPI Agent   │─────▶│  PostgreSQL DB  │
│   (Docker)      │      │  (LangGraph)     │      │   (Memoria)     │
└─────────────────┘      └──────────────────┘      └─────────────────┘
                                │
                                ▼
                        ┌──────────────────┐
                        │  app/services/   │
                        ├──────────────────┤
                        │ S3  → Archivos   │
                        │ Lambda → Código  │
                        │ EventBridge → E  │
                        │ Qwen  → LLMs     │
                        │ GoogleAI → Img   │
                        │ OpenRouter→LLM   │
                        └──────────────────┘
                                │
                                ▼
                        ┌──────────────────┐
                        │   AWS Cloud      │
                        │  (Serverless)    │
                        └──────────────────┘
```

**Decisiones de Arquitectura:**
- **VPS:** Agentes LangGraph, Estado (PostgreSQL), Lógica de negocio
- **AWS S3:** Almacenamiento de archivos (PDFs, imágenes, documentos)
- **AWS Lambda:** Procesamiento pesado (ETL, imágenes, emails)
- **AWS EventBridge:** Bus de eventos para workflows asíncronos

**Beneficios:**
- Costos optimizados: Paga por uso en AWS, fijo en VPS
- Escalabilidad elástica para tareas específicas
- Memoria persistente en VPS (checkpointer LangGraph)
- Desacoplamiento mediante eventos (EventBridge)

---

## 2. Endpoints Utilitarios (app/routers)

Estos endpoints NO son agentes, son servicios reutilizables:

### 2.1 Storage API (`/api/v1/storage/*`)

**Subir archivo:**
```bash
curl -X POST "http://localhost:8000/api/v1/storage/upload?folder=facturas" \
  -H "Content-Type: multipart/form-data" \
  -F "file=@documento.pdf"
```

**Generar URL temporal:**
```bash
curl "http://localhost:8000/api/v1/storage/presigned-url?object_key=facturas/doc.pdf&expiration=3600"
```

**Listar archivos:**
```bash
curl "http://localhost:8000/api/v1/storage/list?prefix=facturas/&limit=50"
```

### 2.2 Serverless API (`/api/v1/serverless/*`)

**Invocar Lambda (síncrono):**
```bash
curl -X POST "http://localhost:8000/api/v1/serverless/invoke/procesar-pago?sync=true" \
  -H "Content-Type: application/json" \
  -d '{"payload": {"monto": 100, "moneda": "USD"}}'
```

**Invocar Lambda (asíncrono):**
```bash
curl -X POST "http://localhost:8000/api/v1/serverless/invoke/enviar-email?sync=false" \
  -H "Content-Type: application/json" \
  -d '{"payload": {"to": "user@example.com"}}'
```

### 2.3 Events API (`/api/v1/events/*`)

**Publicar evento:**
```bash
curl -X POST "http://localhost:8000/api/v1/events/emit" \
  -H "Content-Type: application/json" \
  -d '{
    "source": "app.remesas",
    "type": "payment_received",
    "data": {"transaction_id": "TXN-123", "amount": 150}
  }'
```

**Publicar eventos batch:**
```bash
curl -X POST "http://localhost:8000/api/v1/events/batch" \
  -H "Content-Type: application/json" \
  -d '{
    "events": [
      {"source": "app.orders", "type": "order_created", "data": {"id": "123"}},
      {"source": "app.payments", "type": "payment_processed", "data": {"amount": 100}}
    ]
  }'
```

### 2.4 Google AI API (`/api/v1/google/*`)

**Generar imagen con Google Imagen 4:**
```bash
curl -X POST "http://localhost:8000/api/v1/google/generate-image" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Professional workspace with natural lighting, modern minimalist design",
    "aspect_ratio": "16:9",
    "negative_prompt": "blurry, low quality, watermark",
    "save_to_s3": true,
    "s3_folder": "linkedin_creator/images"
  }'
```

**Listar modelos disponibles:**
```bash
curl "http://localhost:8000/api/v1/google/models"
```

**Health check:**
```bash
curl "http://localhost:8000/api/v1/google/health"
```

---

## 3. Configuración y Seguridad (CRÍTICO)

### 3.1 🚨 Manejo de Variables de Entorno (Docker)
**Contexto:** La aplicación corre dentro de un contenedor Docker. El archivo `.env` físico reside en el host (`~/stack/.env`), **NO** dentro del contenedor.

* **Mecanismo:** Docker Compose inyecta las variables directamente en la memoria del proceso.
* **Regla:** Leer variables **EXCLUSIVAMENTE** usando `os.getenv("VARIABLE")`.
* **PROHIBIDO:**
    * ❌ Usar librerías como `python-dotenv` o `dotenv`.
    * ❌ Intentar leer archivos `.env` desde el código (`open('.env')`).
    * ❌ Hardcodear credenciales.

### 3.2 Patrones de Conexión
**MAL (Hardcoded):**
```python
DB_CONNECTION = "postgresql://user:password@host:5432/db"
```

**BIEN (Inyección):**
```python
# PostgreSQL
DB_URI = f"postgresql://{os.getenv('DB_USER')}:{os.getenv('DB_PASS')}@{os.getenv('DB_HOST')}:5432/{os.getenv('DB_NAME')}"
# AWS (Boto3 toma las vars de entorno automáticamente)
```

---

## 4. Patrones de Código

### 4.1 Estructura de un Agente LangGraph

Cada agente debe tener:
```
agents/nombre_agente/
├── __init__.py
├── graph.py          # Lógica del agente (StateGraph)
└── router.py         # Endpoints FastAPI
```

### 4.2 Plantilla de graph.py

```python
import os
from typing import TypedDict, Annotated
from langchain_core.messages import BaseMessage
from langchain_openai import ChatOpenAIfrom langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages

# Configuración
LLM_API_KEY = os.environ.get("OPENROUTER_API_KEY")
LLM_BASE_URL = "https://openrouter.ai/api/v1"

llm = ChatOpenAI(
    model="modelo/aqui",
    openai_api_key=LLM_API_KEY,
    openai_api_base=LLM_BASE_URL,
    temperature=0
)

# Estado (es de ejemplo, adaptalo al contexto)
class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]

# Nodos (es de ejemplo, adaptalo al contexto)
def nodo_principal(state: AgentState):
    response = llm.invoke(state['messages'])
    return {"messages": [response]}

# Grafo
workflow = StateGraph(AgentState)
workflow.add_node("principal", nodo_principal)
workflow.set_entry_point("principal")
workflow.add_edge("principal", END)

agent_workflow = workflow
```

### 4.3 Plantilla de router.py

```python
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from langchain_core.messages import HumanMessage, SystemMessage
from app.core import database
from .graph import agent_workflow

router = APIRouter()

##(es de ejemplo, adaptalo al contexto)
class InputData(BaseModel):
    query: str
    thread_id: str
    system_prompt: str | None = None

@router.post("/run")
async def run_agent(data: InputData):
    if not database.checkpointer:
        raise HTTPException(status_code=500, detail="Database not initialized")

    app = agent_workflow.compile(checkpointer=database.checkpointer)
    config = {"configurable": {"thread_id": data.thread_id}}

    input_messages = [HumanMessage(content=data.query)]
    if data.system_prompt:
        input_messages.insert(0, SystemMessage(content=data.system_prompt))

    try:
        result = await app.ainvoke(
            {"messages": input_messages},
            config=config
        )
        return {
            "response": result['messages'][-1].content,
            "thread_id": data.thread_id
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
```
### 4.4 Servicios Compartidos (app/services)

**Regla de Oro:** Los agentes NUNCA usan `boto3` directamente. Usan estos wrappers:

**A. Almacenamiento (S3)**
```python
from app.services.aws_s3 import S3Service
# Subir
url = await S3Service.upload_file(file_obj, folder="cliente_x")
# URL Temporal (Privada)
url = S3Service.generate_presigned_url("cliente_x/factura.pdf")
# Listar
files = S3Service.list_files("cliente_x/", max_keys=50)
```

**B. Serverless (Lambda)**
```python
from app.services.aws_lambda import LambdaService
# Síncrono (Espera respuesta)
data = LambdaService.invoke("nombre-funcion", {"param": 1}, sync=True)
# Asíncrono (Fuego y olvido)
LambdaService.invoke("nombre-funcion", {"param": 1}, sync=False)
```

**C. Eventos (EventBridge)**
```python
from app.services.aws_eventbridge import EventBridgeService
# Publicar evento de negocio
event_id = EventBridgeService.publish_event(
    source="app.agente.ventas",
    detail_type="pedido_creado",
    detail={"monto": 500, "id": "123"}
)
# Batch (máx 10 eventos)
event_ids = EventBridgeService.publish_events_batch(events=[...])
```

**D. Proveedores de Modelos IA (Multi-Cloud)**

El proyecto soporta tres proveedores principales para modelos de lenguaje e imágenes:

**D.1. Alibaba Qwen (DashScope)** - *Opción Principal*
```python
from app.services.alibaba_qwen import QwenService
# Llamada básica
result = QwenService.call_model("qwen-max", "Explica la relatividad")
print(result["output"]["text"])
# Con parámetros
result = QwenService.call_model(
    "qwen-turbo",
    "Clasifica este texto",
    parameters={"temperature": 0.1, "top_p": 0.8}
)
```

> **⚠️ NOTA CRÍTICA - REGIÓN SINGAPUR:**
> Las API Keys generadas fuera de China (ej: Región Singapur) requieren forzar el endpoint internacional en el SDK.
> En `app/services/alibaba_qwen.py` se debe configurar explícitamente:
> `dashscope.base_http_api_url = "https://dashscope-intl.aliyuncs.com/api/v1"`
> Si se elimina esta línea, el servicio fallará con `InvalidApiKey (401)`.

**D.2. Google AI (Google AI Studio)** - *Generación de Imágenes*
```python
from app.services.google_ai_service import GoogleAIService
# Generar imagen con Imagen 4
result = GoogleAIService.generate_image_3(
    prompt="Professional workspace with natural lighting",
    aspect_ratio="16:9",
    negative_prompt="blurry, low quality",
    seed=12345
)
if result["success"]:
    image_bytes = result["image_bytes"]
    # Persistir en S3
    from app.services.aws_s3 import S3Service
    s3_result = S3Service.upload_file_bytes(
        file_bytes=image_bytes,
        folder="generated_images",
        custom_filename="my_image.jpg"
    )
```
*Requiere variable de entorno:* `GOOGLE_API_KEY`

**D.3. OpenRouter** - *Aggregator Multi-Modelo*
```python
from langchain_openai import ChatOpenAI
import os

# Configuración base OpenRouter
llm = ChatOpenAI(
    model="anthropic/claude-3.5-sonnet",  # o cualquier modelo de OpenRouter
    openai_api_key=os.getenv("OPENROUTER_API_KEY"),
    openai_api_base="https://openrouter.ai/api/v1",
    temperature=0
)

# Uso en agentes LangGraph
response = llm.invoke("Hola, ¿cómo estás?")
print(response.content)
```
*Requiere variable de entorno:* `OPENROUTER_API_KEY`

**Modelos populares disponibles en OpenRouter:**
- `anthropic/claude-3.5-sonnet` - Mejor modelo generalista
- `google/gemini-2.0-flash-001` - Visión y razonamiento rápido
- `meta-llama/llama-3.3-70b-instruct` - Código y razonamiento
- `microsoft/wizardlm-2-8x22b` - Chat económico

## 5. Sistema RAG

### 5.1 Ingesta de Documentos

**Ubicación**: `app/rag/ingestion.py`
- Chunk size: 500 caracteres
- Overlap: 50 caracteres
- Metadata se propaga a todos los chunks

### 5.2 Consultas con Filtros

```python
from app.rag.retrieval import query_knowledge_base

context = query_knowledge_base(
    query="pregunta del usuario",
    collection_name="nombre_coleccion",
    filters={"empresa_id": "cliente_x"},  # Filtros de metadata
    k=4
)
```

### 5.3 Colecciones Disponibles

- `legal` - Documentos legales
- `recursos_humanos` - RRHH
- `ventas` - Ventas y comercial
- `finanzas` - Documentos financieros

---

## 6. Conexión a Base de Datos

### 6.1 Checkpointer (LangGraph Memory)

Usar `app/core/database.py`:
```python
from app.core import database

app_workflow = workflow.compile(checkpointer=database.checkpointer)
```

### 6.2 Vector Store (RAG)

Usar `app/rag/connector.py`:
```python
from app.rag.connector import get_vector_store

store = get_vector_store("nombre_coleccion")
```

### 6.3 Queries SQL Directas

```python
import psycopg
from psycopg.rows import dict_row

DB_URI = os.environ.get("DATABASE_URL")

with psycopg.connect(DB_URI, row_factory=dict_row) as conn:
    result = conn.execute("SELECT * FROM tabla").fetchall()
```

---

## 7. Registro de Nuevos Agentes

### Paso 1: Crear carpeta
```bash
mkdir app/agents/mi_agente
touch app/agents/mi_agente/__init__.py
touch app/agents/mi_agente/graph.py
touch app/agents/mi_agente/router.py
```

### Paso 2: Implementar graph.py y router.py
Usar las plantillas de la sección 4.

### Paso 3: Registrar en main.py
```python
from app.agents.mi_agente.router import router as mi_agente_router

app.include_router(mi_agente_router, prefix="/api/v1/mi-agente", tags=["Mi Agente"])
```

---

## 8. Herramientas Disponibles

### 8.1 Visión AI (Procesamiento de Imágenes)
- **Uso principal:** Extraer montos de tickets, facturas, analizar documentos
- **Modelo recomendado:** `qwen-vl-max` (Ver sección 8.2.B para detalles)

### 8.2 Catálogo de Modelos IA (Multi-Cloud)

El proyecto soporta tres proveedores de modelos IA. Usar siempre el **ID Técnico** en el código.

---

#### **Opción A: Alibaba Qwen (DashScope)** - *Proveedor Principal*

**A.1. Razonamiento Puro y Chat (LLM)**
* **`qwen-max`** (🏆 **El Cerebro**): El modelo más capaz. Usar para: orquestación de agentes, generación de código complejo, razonamiento lógico y matemáticas.
* **`qwen-plus`** (⚖️ **Balanceado**): Mejor relación costo/beneficio. Usar para: redacción de textos, resúmenes y tareas generales.
* **`qwen-turbo`** (⚡ **Velocidad**): El más rápido y económico. Usar para: clasificación simple, extracción de datos rápida y chatbots de baja latencia.

**A.2. Visión y Video (Multimodal)**
* **`qwen-vl-max`** (👁️ **Visión Avanzada**): SOTA en entendimiento visual. Capaz de:
    * Leer texto en imágenes (OCR de facturas/recibos).
    * Entender diagramas complejos.
    * **Analizar Video:** Puede procesar clips de video y responder preguntas sobre lo que sucede en ellos.
* **`qwen-vl-plus`**: Versión optimizada para tareas de visión estándar.

**A.3. Generación Creativa (Imagen)**
* **`qwen-image-plus`** (🎨 **Text-to-Image**): Generación de imágenes a partir de texto. SOTA 2026. Estilos: Fotografía, Arte Digital, Pintura al óleo.

**A.4. Audio (Voz y Escucha)**
* **`paraformer-v1`** (👂 **Speech Recognition - ASR**): El mejor para transcribir audio a texto. Alta precisión en mandatos de voz o transcripción de reuniones.
* **`cosyvoice-v1`** (🗣️ **Speech Synthesis - TTS**): El mejor para generar voz humana natural. Soporta múltiples emociones y tonos para respuestas de agentes.

---

#### **Opción B: Google AI (Google AI Studio)** - *Generación de Imágenes*

**B.1. Generación de Imágenes (Text-to-Image)**
* **`imagen-4.0-generate-001`** (🎨 **Imagen 4 - SOTA 2026**): Modelo cutting-edge de Google para generación de imágenes.
    * **Aspect Ratios:** 1:1, 3:4, 4:3, 16:9, 9:16
    * **Uso:** Marketing, assets para redes sociales, banners, mockups profesionales
    * **Persistencia:** SIEMPRE subir a S3 después de generar (ver sección 4.4.D.2)

**B.2. Visión (Multimodal)**
* **`gemini-2.0-flash-001`** (👁️ **Visión Multimodal**): Análisis de imágenes, OCR, entendimiento de diagramas. Backup de Qwen VL.

---

#### **Opción C: OpenRouter** - *Aggregator Multi-Modelo*

**C.1. Modelos Disponibles (vía OpenRouter)**
* **`anthropic/claude-3.5-sonnet`** (🏆 **Mejor Generalista**): Orquestación de agentes, razonamiento complejo, código.
* **`meta-llama/llama-3.3-70b-instruct`** (⚡ **Código y Lógica**): Generación de código, matemáticas, razonamiento técnico.
* **`google/gemini-2.0-flash-001`** (👁️ **Visión Rápida**): Análisis de imágenes con baja latencia.
* **`microsoft/wizardlm-2-8x22b`** (💰 **Chat Económico**): Chatbots, tareas simples de NLP.

**Uso de OpenRouter:**
```python
from langchain_openai import ChatOpenAI
llm = ChatOpenAI(
    model="anthropic/claude-3.5-sonnet",
    openai_api_key=os.getenv("OPENROUTER_API_KEY"),
    openai_api_base="https://openrouter.ai/api/v1"
)
```

### 8.3 Embeddings
- `text-embedding-3-small` - OpenAI vía OpenRouter

---

## 9. Validaciones Requeridas

### 9.1 Endpoints de Upload
- Validar tamaño máximo de archivo (ej: 10MB)
- Validar extensión de archivo
- Sanitizar `collection_name` (prevenir SQL injection)

---

## 10. Logging

Usar `Rich` para logs visuales:
```python
from rich.console import Console
from rich.panel import Panel

console = Console(force_terminal=True)
console.print(Panel("Mensaje aquí", style="green"))
```

Colores por contexto:
- `green` - Dinero/Negocios
- `yellow` - Pensamiento
- `magenta` - Herramientas
- `red` - Errores
- `blue` - Información

---

## 11. Checklist de Review

Antes de commitear código nuevo:

- [ ] No hay credenciales hardcodeadas
- [ ] Variables de entorno en `.env.example`
- [ ] Validaciones de inputs implementadas
- [ ] Logs con Rich incluidos
- [ ] Estructura de carpetas correcta
- [ ] Agente registrado en `main.py`
- [ ] Documentación actualizada

---

## 12. Comandos Útiles

```bash
# Levantar servidor
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Ver logs
docker-compose logs -f app

# Entrar a container
docker-compose exec app bash

# Test endpoint (es de ejemplo, adaptalo al contexto)
curl -X POST http://localhost:8000/api/v1/remesas/run \
  -H "Content-Type: application/json" \
  -d '{"query": "hola", "thread_id": "test-123"}'

# --- DIAGNÓSTICO INFRAESTRUCTURA ---

# Probar Conexión Lambda (Desde dentro del contenedor)
docker exec fastapi_ai curl -X POST "http://localhost:8000/api/v1/serverless/invoke/prueba_vps" \
  -H "Content-Type: application/json" \
  -d '{"payload": {"nombre": "Test"}}'

# Ver rutas activas en FastAPI (Detectar Zombies)
docker exec fastapi_ai curl -s http://localhost:8000/openapi.json | grep "serverless"

# Health check de servicios cloud
docker exec fastapi_ai curl http://localhost:8000/api/v1/storage/health
docker exec fastapi_ai curl http://localhost:8000/api/v1/serverless/health
docker exec fastapi_ai curl http://localhost:8000/api/v1/events/health
docker exec fastapi_ai curl http://localhost:8000/api/v1/qwen/health
docker exec fastapi_ai curl http://localhost:8000/api/v1/google/health

# --- GENERACIÓN DE IMÁGENES (Google AI) ---

# Generar imagen con Google Imagen 4
docker exec fastapi_ai curl -X POST "http://localhost:8000/api/v1/google/generate-image" \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Cinematic photography of a modern office with natural lighting",
    "aspect_ratio": "16:9",
    "negative_prompt": "blurry, low quality, watermark",
    "save_to_s3": true,
    "s3_folder": "linkedin_creator/images"
  }'

# Listar modelos disponibles
docker exec fastapi_ai curl "http://localhost:8000/api/v1/google/models"
```
---

## 13. Protocolos de Seguridad Docker (ESTRICTO)

### 13.1 PROHIBIDO usar `docker run`
NUNCA sugieras ni ejecutes `docker run` para levantar servicios que ya existen en el stack.
* ❌ INCORRECTO: `docker run -p 5678:5678 n8n...` (Esto crea contenedores huérfanos/duplicados).
* ✅ CORRECTO: `docker compose up -d n8n` (Esto usa la configuración existente).

### 13.2 Gestión de Contenedores
* Para reiniciar un servicio: Usa SIEMPRE `docker compose restart [servicio]`.
* Para ver logs: Usa `docker compose logs --tail=50 [servicio]`.
* Para actualizar: Usa `docker compose pull && docker compose up -d`.

### 13.3 Integridad del docker-compose.yml
* NO modificar `container_name`. Los nombres son fijos (ej: `n8n`, `traefik`) para que el proxy los encuentre.
* NO eliminar las `labels` de Traefik. Son necesarias para el enrutamiento HTTPS.

### 13.4 Estructura de Red
* Todos los servicios deben pertenecer a la red `default` (o `web_proxy` si es externo) para verse entre sí.


## 🛑 ZONA DE PELIGRO Y REGLAS CRÍTICAS (NO MODIFICAR)

### 1. Integración Alibaba Cloud (DashScope)
* **SDK Version:** OBLIGATORIO usar `dashscope>=1.26.0`. Versiones anteriores rompen los modelos 2026.
* **Endpoint:**  SIEMPRE configurar al inicio de `alibaba_qwen.py`:
    ```python
    dashscope.base_http_api_url = "[https://dashscope-intl.aliyuncs.com/api/v1](https://dashscope-intl.aliyuncs.com/api/v1)"
    ```
* **Modelo de Imagen:** Usar `qwen-image-plus` o `qwen-image-plus-2026-01-09`. NO usar `wanx-v1` (deprecado/regional).

### 2. Integración Google AI (Google AI Studio)
* **SDK Version:** Usar `google-genai` SDK moderno (2026). NO usar `google-generativeai` (deprecado).
* **Endpoint:** Configurar cliente con `http_options={'api_version': 'v1beta'}` para acceso a modelos cutting-edge.
* **Modelo de Imagen:** Usar `imagen-4.0-generate-001` para generación de imágenes SOTA.
* **Persistencia OBLIGATORIA:** Las imágenes generadas por Google AI se reciben como bytes. SIEMPRE persistir en S3 usando `S3Service.upload_file_bytes()`. No confiar en URLs temporales.
* **API Key:** Requiere `GOOGLE_API_KEY` en variables de entorno. Obtener desde: https://aistudio.google.com/apikey

### 3. Integración AWS S3
* **Seguridad:** NUNCA usar `ACL='public-read'` en `s3_client.upload_fileobj`.
* **Razón:** Los buckets tienen "Block Public Access" activado por defecto. Usar ACL pública provoca error `403 Forbidden`.
* **Persistencia:** Las imágenes generadas por IA deben descargarse y subirse a S3 inmediatamente. No confiar en URLs temporales de terceros.

### 4. Procesamiento de Video
* **Prohibido:** No usar `yt-dlp`, `ffmpeg` o `whisper` localmente en el VPS.
* **Razón:** Bloqueos de IP de Google y alto consumo de CPU.
* **Estándar:** Usar siempre **Jina Reader API** (`https://r.jina.ai/`) para obtener transcripciones.
.
