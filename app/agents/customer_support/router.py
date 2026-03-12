from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.core import database
from .graph import agent_workflow
from rich.console import Console
from rich.panel import Panel

router = APIRouter()
console = Console()

# --- MODELOS DE ENTRADA (VALIDACIÓN) ---
class EmailInput(BaseModel):
    email_content: str = Field(..., min_length=10, description="Cuerpo del correo")
    email_sender: str = Field(..., description="Dirección de correo del remitente")
    thread_id: str = Field(..., description="ID único para seguimiento de conversación")

# --- ENDPOINT ---
@router.post("/run")
async def run_customer_support_agent(data: EmailInput):
    # Validación de Base de Datos según Reglas Maestras 3.3
    if not database.checkpointer:
        console.print(Panel("Database checkpointer no inicializado", style="red"))
        raise HTTPException(status_code=500, detail="Database not initialized")

    # Compilación con Memoria (Checkpointer)
    app = agent_workflow.compile(checkpointer=database.checkpointer)
    config = {"configurable": {"thread_id": data.thread_id}}

    # Inputs iniciales del estado
    initial_state = {
        "email_content": data.email_content,
        "email_sender": data.email_sender,
        "category": None,
        "rag_context": None
    }

    try:
        console.print(Panel(f"Iniciando agente para thread_id: {data.thread_id}", style="cyan"))
        
        # Ejecución
        result = await app.ainvoke(initial_state, config=config)
        
        return {
            "response": result.get("final_response"),
            "category": result.get("category"),
            "thread_id": data.thread_id
        }
        
    except Exception as e:
        console.print(Panel(f"Error crítico en ejecución del agente: {str(e)}", style="red"))
        raise HTTPException(status_code=500, detail=str(e))
