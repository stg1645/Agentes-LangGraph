# 🤖 AI Agents Core API

Backend en FastAPI que orquesta agentes inteligentes utilizando LangGraph, integrando capacidades multimodales y automatización de procesos.

## 🌟 Agentes Principales

* **Agente de Remesas (WhatsApp):** Extrae de forma estructurada (JSON) datos financieros, montos, monedas y detalles bancarios desde mensajes de WhatsApp (vía WAHA y n8n). Tolerante a errores tipográficos y jerga financiera.
* **Agente de Clonación de Voz:** Integración con Alibaba Cloud DashScope (CosyVoice) y AWS (S3, EventBridge, Lambda) para generar respuestas de audio utilizando un catálogo de voces personalizadas por usuario.

## 🏗️ Arquitectura y Tecnologías

* **Framework:** FastAPI (Python 3.10+)
* **Orquestación de Agentes:** LangGraph / LangChain
* **Modelos de IA:** Alibaba Cloud Qwen (`qwen-max`, `qwen-turbo`) y CosyVoice.
* **Infraestructura Cloud:** AWS (S3, Lambda, EventBridge)
* **Base de Datos:** PostgreSQL (pgvector) y Redis
* **Telemetría:** LangSmith (OpenTelemetry)

## 📂 Estructura del Proyecto

\`\`\`text
app/
├── agents/          # Lógica de LangGraph (grafos, nodos, estado)
│   ├── extractor/   # Agente de remesas
│   └── locutor/     # Agente de voz
├── routers/         # Endpoints de FastAPI (qwen.py, events.py, etc.)
├── services/        # Integraciones externas (alibaba_qwen.py, aws_s3.py)
├── tools/           # Herramientas para los LLMs (voice_management.py)
└── main.py          # Punto de entrada de la aplicación
\`\`\`

## ⚙️ Configuración Local

El servicio está diseñado para ejecutarse mediante Docker. Requiere un archivo `.env` en la raíz (ver `docker-compose.yml` en la infraestructura principal para las variables requeridas).
