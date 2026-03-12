"""
Router del agente LinkedIn Creator.

Expone el endpoint para crear posts de LinkedIn personalizados
basados en URLs (YouTube/Web), imágenes y contexto del usuario.
"""

import re
import base64
import httpx
from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from rich.console import Console
from rich.panel import Panel

from app.core import database
from .graph import linkedin_creator_workflow

router = APIRouter()
console = Console()


# ========================================
# MODELOS DE ENTRADA
# ========================================

class TelegramInput(BaseModel):
    """
    Input desde Telegram/n8n.
    Soporta texto, URLs de contenido y URL de imagen subida.
    """
    text: str = Field(..., min_length=1, description="Texto del mensaje o URLs")
    thread_id: str = Field(..., description="ID único de conversación")
    file_url: Optional[str] = Field(None, description="URL de imagen en S3 (si el usuario subió foto)")


class InputData(BaseModel):
    """Input genérico para el agente."""
    query: str = Field(..., min_length=1, description="Consulta o URLs")
    thread_id: str = Field(..., description="ID único de conversación")
    file_url: Optional[str] = Field(None, description="URL de imagen en S3 (opcional)")


# ========================================
# FUNCIONES AUXILIARES
# ========================================

def extract_urls(text: str) -> list[str]:
    """
    Extrae URLs HTTP/HTTPS de un texto.
    """
    pattern = r'https?://[^\s]+'
    return re.findall(pattern, text)


async def fetch_image_from_s3(s3_url: str) -> Optional[str]:
    """
    Descarga una imagen desde URL (presumiblemente S3) y la convierte a base64.

    Args:
        s3_url: URL pública o presignada de la imagen

    Returns:
        String base64 de la imagen o None si falla
    """
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(s3_url)
            if response.status_code == 200:
                return base64.b64encode(response.content).decode('utf-8')
            else:
                console.print(
                    Panel(
                        f"❌ Error descargando imagen: HTTP {response.status_code}",
                        title="[red]Error[/red]",
                        border_style="red"
                    )
                )
                return None
    except Exception as e:
        console.print(
            Panel(
                f"❌ Error descargando imagen: {str(e)}",
                title="[red]Error[/red]",
                border_style="red"
            )
        )
        return None


# ========================================
# ENDPOINTS
# ========================================

@router.post("/run")
async def run_linkedin_creator(data: InputData):
    """
    Ejecuta el agente LinkedIn Creator.

    Flujo:
    1. Extrae URLs del texto (YouTube, artículos web)
    2. Si hay file_url, descarga la imagen y la convierte a base64
    3. Ejecuta el grafo LangGraph con memoria
    4. Retorna respuesta estructurada con estado actual

    Args:
        data: InputData con query, thread_id y file_url (opcional)

    Returns:
        Dict con:
            - response_text: Último mensaje del agente
            - current_status: Estado actual del flujo
            - draft_content: Borrador del post (si existe)
            - image_url: URL de imagen generada (si existe)
            - thread_id: ID de la conversación
    """
    # Validar base de datos
    if not database.checkpointer:
        console.print(Panel("Database checkpointer no inicializado", style="red"))
        raise HTTPException(status_code=500, detail="Database not initialized")

    # Extraer URLs del input
    input_urls = extract_urls(data.query)
    user_text = data.query

    # Remover URLs del texto para obtener el mensaje "limpio"
    for url in input_urls:
        user_text = user_text.replace(url, "").strip()

    # Descargar imagen si se proporcionó file_url
    image_base64 = None
    if data.file_url:
        console.print(
            Panel(
                f"📥 Descargando imagen desde: {data.file_url}",
                title="[cyan]Input[/cyan]",
                border_style="cyan"
            )
        )
        image_base64 = await fetch_image_from_s3(data.file_url)

    # --- COMPILAR CON POSTGRESQL CHECKPOINTER ---
    # El workflow se importa SIN compilar desde graph.py
    # Aquí lo compilamos con database.checkpointer (PostgreSQL) para persistencia
    app = linkedin_creator_workflow.compile(checkpointer=database.checkpointer)
    config = {"configurable": {"thread_id": data.thread_id}}

    # Estado inicial: Solo campos NUEVOS (no reseteamos estado persistente)
    # El checkpointer restaurará: scraped_content, draft_text, status, etc.
    initial_state = {
        "thread_id": data.thread_id,
        "input_urls": input_urls,  # Solo si hay URLs nuevas
    }

    # Solo agregamos image_data si se proporcionó una nueva imagen
    if image_base64:
        initial_state["image_data"] = image_base64

    # Si hay texto del usuario (además de URLs), agregarlo como mensaje
    if user_text:
        from langchain_core.messages import HumanMessage
        initial_state["messages"] = [HumanMessage(content=user_text)]

    try:
        console.print(
            Panel(
                f"🚀 Ejecutando LinkedIn Creator\n[dim]Thread: {data.thread_id}[/dim]\n[dim]URLs: {len(input_urls)}[/dim]\n[dim]Imagen: {'Sí' if image_base64 else 'No'}[/dim]",
                title="[green]LinkedIn Creator[/green]",
                border_style="green"
            )
        )

        # Ejecutar grafo
        result = await app.ainvoke(initial_state, config=config)

        # Extraer último mensaje
        last_message = ""
        if result.get("messages"):
            from langchain_core.messages import AIMessage
            for msg in reversed(result["messages"]):
                if isinstance(msg, AIMessage):
                    last_message = msg.content
                    break

        # Construir respuesta estructurada
        response_data = {
            "response_text": last_message,
            "current_status": result.get("status", "unknown"),
            "draft_content": result.get("draft_text"),
            "image_url": result.get("generated_image_url"),
            "thread_id": data.thread_id,
            "has_image": bool(result.get("image_intent") == "use_user_photo" or result.get("generated_image_url")),
            "urls_processed": len(input_urls),
            "image_provided": bool(image_base64)
        }

        console.print(
            Panel(
                f"✅ Agente completado\n[green]Estado: {result.get('status')}[/green]",
                title="[green]Completado[/green]",
                border_style="green"
            )
        )

        return response_data

    except Exception as e:
        console.print(
            Panel(
                f"❌ Error en agente LinkedIn Creator: {str(e)}",
                title="[red]Error[/red]",
                border_style="red"
            )
        )
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/telegram")
async def run_from_telegram(data: TelegramInput):
    """
    Endpoint para integración con Telegram vía n8n.

    Wrapper simplificado que mapea TelegramInput al formato interno.

    Args:
        data: TelegramInput con text, thread_id, file_url

    Returns:
        Misma respuesta que /run pero con estructura compatible Telegram
    """
    # Convertir TelegramInput a InputData
    input_data = InputData(
        query=data.text,
        thread_id=data.thread_id,
        file_url=data.file_url
    )

    # Ejecutar endpoint principal
    result = await run_linkedin_creator(input_data)

    # Adaptar respuesta para Telegram
    telegram_response = {
        "text": result["response_text"],
        "status": result["current_status"],
        "draft": result.get("draft_content"),
        "thread_id": result["thread_id"]
    }

    return telegram_response


@router.get("/health")
async def health_check():
    """Health check del endpoint."""
    return {
        "agent": "linkedin_creator",
        "status": "online",
        "memory": "PostgreSQL (via database.checkpointer)",
        "checkpointer_type": "postgres_saver",
        "checkpointer_active": bool(database.checkpointer)
    }
