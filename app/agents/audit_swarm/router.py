"""
Router para el Agent Audit Swarm.

Endpoints para procesar imágenes mediante el swarm de análisis:
- Qwen-VL-Max y GLM-4.6V analizan en paralelo
- Gemini 2.5 Flash resuelve desacuerdos
- Integración con tabla config para comisiones
"""

import base64
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from pydantic import BaseModel
from typing import Optional

from app.core import database
from .graph import agent_workflow

router = APIRouter()

# --- CORRECCIÓN: IDs MANUALES ---
# Ponemos los IDs directamente para evitar errores de variables de entorno
TELEGRAM_USERS = {
    "1239199263": "PersonaA",  # <--- ID DAVID
    "1348540085": "PersonaB"   # <--- ID SANTIAGO
}


class ProcessResponse(BaseModel):
    """Respuesta del procesamiento."""
    status: str
    amount_raw: float
    message: str
    debug_trace: str


@router.post("/process", response_model=ProcessResponse)
async def process_audit(
    file: UploadFile = File(...),
    sender_id: str = Form(...),
    thread_id: str = Form(default="audit-session")
):
    """
    Procesa una imagen de documento financiero mediante el swarm de agentes.

    Usa Qwen-VL-Max y GLM-4.6V en paralelo, con Gemini 2.5 Flash como juez.

    Args:
        file: Archivo de imagen a analizar
        sender_id: ID del remitente (para validación de usuario autorizado)
        thread_id: ID del thread para persistencia (opcional, default: audit-session)

    Returns:
        Resultado del análisis con el monto validado
    """
    # Identificar Usuario por ID
    usuario = TELEGRAM_USERS.get(str(sender_id), "Desconocido")

    if usuario == "Desconocido":
        raise HTTPException(
            status_code=401,
            detail=f"Usuario no autorizado (ID: {sender_id})"
        )

    # Validación de imagen
    if not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="El archivo debe ser una imagen válida.")

    # Lectura y Base64
    file_bytes = await file.read()
    image_b64 = base64.b64encode(file_bytes).decode('utf-8')

    # Compilación del Grafo
    if not database.checkpointer:
        raise HTTPException(status_code=500, detail="Database not initialized")

    app = agent_workflow.compile(checkpointer=database.checkpointer)

    # Configuración requerida por el checkpointer
    config = {"configurable": {"thread_id": thread_id}}

    initial_state = {
        "image_base64": image_b64,
        "filename": file.filename,
        "usuario": usuario,  # PersonaA o PersonaB
        "results": {},
        "final_amount": 0.0,
        "decision_log": "",
        "formatted_response": ""
    }

    try:
        # Ejecución del Swarm
        result = await app.ainvoke(initial_state, config=config)

        amount = result["final_amount"]

        return ProcessResponse(
            status="success",
            amount_raw=amount,
            message=result["formatted_response"],
            debug_trace=result["decision_log"]
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error en Swarm: {str(e)}")


@router.get("/health")
async def health_check():
    """Health check del servicio."""
    return {
        "status": "healthy",
        "service": "Audit Swarm Agent",
        "workers": ["qwen-vl-max", "glm-4.6v"],
        "judge": "gemini-2.5-flash",
        "consensus_pattern": "parallel-vote-judge"
    }
