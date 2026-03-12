from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.core import database
from app.agents.agent_human.graph import payment_workflow

router = APIRouter()

# --- MODELOS DE ENTRADA ---
class StartPayment(BaseModel):
    monto: int
    destinatario: str
    thread_id: str

class ReviewPayment(BaseModel):
    thread_id: str
    decision: bool # True (Aprobar) / False (Rechazar)

# --- ENDPOINT 1: INICIAR EL PROCESO ---
@router.post("/iniciar")
async def start_payment(data: StartPayment):
    if not database.checkpointer:
        raise HTTPException(status_code=500, detail="DB no lista")

    # AQUI CONFIGURAMOS LA INTERRUPCIÓN
    # interrupt_before=["ejecutar"]: "Para antes de entrar al nodo 'ejecutar'"
    app_runnable = payment_workflow.compile(
        checkpointer=database.checkpointer,
        interrupt_before=["ejecutar"] 
    )

    config = {
        "configurable": {"thread_id": data.thread_id},
        "tags": ["human-in-the-loop", "pagos"]
    }

    initial_state = {
        "monto": data.monto,
        "destinatario": data.destinatario,
        "aprobado": None,
        "status": "iniciando"
    }

    # Ejecutamos. El grafo correrá 'solicitud' y SE DETENDRÁ antes de 'ejecutar'.
    await app_runnable.ainvoke(initial_state, config=config)
    
    # Consultamos el estado actual para confirmar que está pausado
    state_snapshot = await app_runnable.aget_state(config)
    
    return {
        "status": "pausado",
        "mensaje": "Esperando aprobación humana",
        "next_step": state_snapshot.next, # Debería decir ('ejecutar',)
        "thread_id": data.thread_id
    }

# --- ENDPOINT 2: EL HUMANO RESPONDE (REANUDAR) ---
@router.post("/aprobar")
async def approve_payment(data: ReviewPayment):
    if not database.checkpointer:
        raise HTTPException(status_code=500, detail="DB no lista")

    # Compilamos igual (debe coincidir la estructura)
    app_runnable = payment_workflow.compile(
        checkpointer=database.checkpointer,
        interrupt_before=["ejecutar"]
    )

    config = {"configurable": {"thread_id": data.thread_id}}

    # 1. ACTUALIZAMOS EL ESTADO (Inyectamos la decisión del humano)
    # Esto es como editar la memoria del agente "quirúrgicamente"
    await app_runnable.aupdate_state(
        config,
        {"aprobado": data.decision} # Le pasamos True o False
    )

    # 2. REANUDAMOS (Le damos un empujoncito con None)
    # Al invocar con None, el grafo ve que ya pasó la pausa y continúa.
    final_state = await app_runnable.ainvoke(None, config=config)

    return {
        "status": "finalizado",
        "resultado_final": final_state.get("status"),
        "decision_tomada": final_state.get("aprobado"),
        "thread_id": data.thread_id
    }
