import os
from fastapi import APIRouter, HTTPException, UploadFile, File, Form
from pydantic import BaseModel
from .graph import agent

router = APIRouter()

# --- CORRECCIÓN: IDs MANUALES ---
# Ponemos los IDs directamente para evitar errores de variables de entorno
TELEGRAM_USERS = {
    "1239199263": "PersonaA",  # <--- ID DAVID 
    "1348540085": "PersonaB"   # <--- ID SANTIAGO 
}

@router.post("/process")
async def process_receipt_endpoint(
    file: UploadFile = File(...),
    sender_id: str = Form(...)
):
    try:
        # Identificar Usuario por ID
        usuario = TELEGRAM_USERS.get(str(sender_id), "Desconocido")

        if usuario == "Desconocido":
            return {"status": "error", "message": f"Usuario no autorizado (ID: {sender_id})"}

        # Leer archivo
        content = await file.read()
        
        # Invocar al Agente
        result = agent.process_transaction(
            image_bytes=content, 
            filename=file.filename, 
            usuario=usuario
        )
        
        return result

    except Exception as e:
        print(f"❌ Error Contable: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


# --- ENDPOINTS PARA COMANDOS ---

class CommandRequest(BaseModel):
    valor: float        
    usuario: str = "Sistema"

@router.post("/set-commission")
async def set_commission(data: CommandRequest):
    """Cambia el porcentaje de comisión (ej: 1.5)"""
    try:
        msg = agent.set_commission_rate(data.valor)
        return {"mensaje_usuario": msg}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@router.post("/reset-balance")
async def reset_balance(data: CommandRequest):
    """Fuerza el saldo a un monto específico (ej: 0)"""
    try:
        msg = agent.reset_balance(data.valor, data.usuario)
        return {"mensaje_usuario": msg}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
