from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from typing import Dict, Any
from .graph import agent_workflow
import aiohttp
import os

router = APIRouter()

# WAHA Webhook Payload genérico
class WahaWebhookPayload(BaseModel):
    event: str
    payload: Dict[str, Any]

@router.post("/webhook/waha")
async def waha_webhook(data: WahaWebhookPayload):
    # Asegurarnos de que sea un mensaje entrante
    if data.event != "message":
        return {"status": "ignored", "reason": "Not a message event"}

    mensaje_data = data.payload
    texto_mensaje = mensaje_data.get("body", "")
    from_chat = mensaje_data.get("from", "")
    is_group = mensaje_data.get("isGroupMsg", False)
    
    # Ignorar mensajes multimedia puros sin texto o sistema
    if not texto_mensaje or "Multimedia omitido" in texto_mensaje:
        return {"status": "ignored", "reason": "Multimedia or empty"}

    # 1. Invocamos al Agente LangGraph
    try:
        resultado = await agent_workflow.ainvoke(
            {"mensaje_original": texto_mensaje}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    respuesta_agente = resultado.get("mensaje_respuesta", "")

    # 2. Si el agente generó una respuesta (sea éxito o error), la enviamos por WAHA
    if respuesta_agente and not respuesta_agente.startswith("Ignorado"):
        await enviar_mensaje_waha(from_chat, respuesta_agente)

    return {
        "status": "processed",
        "valid": resultado.get("es_valido", False),
        "extracted_data": resultado.get("datos_extraidos")
    }

async def enviar_mensaje_waha(chat_id: str, texto: str):
    """Llama a la API de WAHA para enviar un mensaje de vuelta al grupo"""
    waha_url = os.getenv("WAHA_API_URL", "http://waha_api:3000") # Asumiendo red docker
    endpoint = f"{waha_url}/api/sendText"
    
    payload = {
        "chatId": chat_id,
        "text": texto,
        "session": "default"
    }
    
    async with aiohttp.ClientSession() as session:
        try:
            async with session.post(endpoint, json=payload) as resp:
                if resp.status != 201 and resp.status != 200:
                    print(f"Error enviando WAHA: {await resp.text()}")
        except Exception as e:
            print(f"Error de conexión con WAHA: {e}")