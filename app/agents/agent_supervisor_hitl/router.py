from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from langchain_core.messages import HumanMessage, SystemMessage
from app.core import database
from app.agents.agent_supervisor_hitl.graph import graph_def

router = APIRouter()

class InputMsg(BaseModel):
    mensaje: str
    thread_id: str

class ApprovalMsg(BaseModel):
    decision: str # "APROBADO" o "RECHAZADO"
    thread_id: str

# 1. ENDPOINT DE INICIO (Chat normal)
@router.post("/run")
async def run_chat(data: InputMsg):
    if not database.checkpointer:
        raise HTTPException(status_code=500, detail="DB Error")

    # AQUI CONFIGURAMOS LA INTERRUPCIÓN
    # Le decimos a LangGraph: "Si llegas al nodo 'HUMAN_APPROVAL', DETENTE antes de ejecutarlo."
    # O mejor: Detente DESPUES de ejecutarlo para dejar el mensaje de aviso.
    # Usaremos interrupt_after=["HUMAN_APPROVAL"] para que el bot diga "Esperando..." y pare.
    app = graph_def.compile(
        checkpointer=database.checkpointer,
        interrupt_after=["HUMAN_APPROVAL"] 
    )

    config = {"configurable": {"thread_id": data.thread_id}}

    # Ejecutamos
    # Si el bot entra a HUMAN_APPROVAL, se detendrá y la función retornará.
    final_state = await app.ainvoke(
        {"messages": [HumanMessage(content=data.mensaje)]},
        config=config
    )

    # Verificamos si quedamos pausados
    snapshot = await app.aget_state(config)
    if snapshot.next: # Si hay un paso siguiente pendiente, es que estamos pausados
        return {
            "status": "PAUSED_FOR_HUMAN",
            "respuesta": "⚠️ Transacción sensible detectada. Esperando autorización del Admin.",
            "thread_id": data.thread_id
        }
    
    return {
        "status": "COMPLETED",
        "respuesta": final_state["messages"][-1].content,
        "thread_id": data.thread_id
    }

# 2. ENDPOINT DE APROBACIÓN (El Humano interviene)
@router.post("/approve")
async def approve_action(data: ApprovalMsg):
    if not database.checkpointer:
        raise HTTPException(status_code=500, detail="DB Error")

    # Compilamos igual
    app = graph_def.compile(
        checkpointer=database.checkpointer,
        interrupt_after=["HUMAN_APPROVAL"]
    )
    
    config = {"configurable": {"thread_id": data.thread_id}}

    # INYECTAMOS LA DECISIÓN DEL HUMANO COMO UN MENSAJE FALSO DEL SISTEMA
    # Esto engaña al Supervisor haciéndole creer que el sistema ya procesó el pago.
    mensaje_aprobacion = f"ADMINISTRADOR: La acción fue {data.decision}."
    
    # Reanudamos la ejecución pasando None como input (para seguir donde quedó)
    # pero actualizamos el estado con el mensaje del admin.
    result = await app.ainvoke(
        Command(resume=mensaje_aprobacion) if hasattr(app, "Command") else {"messages": [SystemMessage(content=mensaje_aprobacion)]},
        config=config
    )
    
    return {
        "status": "RESUMED",
        "respuesta": result["messages"][-1].content,
        "thread_id": data.thread_id
    }
