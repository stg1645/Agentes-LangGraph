from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.core import database
from app.agents.agent_conditional.graph import conditional_workflow

router = APIRouter()

class InputNumber(BaseModel):
    numero: int
    thread_id: str

@router.post("/run")
async def run_conditional_agent(data: InputNumber):
    if not database.checkpointer:
        raise HTTPException(status_code=500, detail="DB no lista")

    # Compilamos con memoria
    app_runnable = conditional_workflow.compile(checkpointer=database.checkpointer)

    # Configuración para LangSmith (Nuevos Tags)
    config = {
        "configurable": {"thread_id": data.thread_id},
        "tags": ["decision-maker", "logic", "tutorial"],
        "metadata": {"agent_mode": "bifurcacion_basica"}
    }

    initial_state = {"numero": data.numero, "camino_tomado": "inicio"}

    try:
        final_state = await app_runnable.ainvoke(initial_state, config=config)
        
        return {
            "status": "success",
            "entrada": data.numero,
            "decision": final_state.get("camino_tomado"),
            "resultado": final_state.get("numero"),
            "thread_id": data.thread_id
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
