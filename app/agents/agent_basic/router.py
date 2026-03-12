from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.core import database  # Tu módulo de base de datos
from app.agents.agent_basic.graph import basic_workflow # Importamos el constructor

router = APIRouter()

class InputMath(BaseModel):
    numero_inicial: int
    thread_id: str # Fundamental para la memoria

@router.post("/run")
async def run_basic_agent(data: InputMath):
    # 1. Verificación de Seguridad
    if not database.checkpointer:
        raise HTTPException(status_code=500, detail="La memoria (DB) no está lista.")

    # 2. Compilar el Grafo con Memoria
    app_con_memoria = basic_workflow.compile(checkpointer=database.checkpointer)

    # 3. Configuración del Hilo + IDENTIDAD DEL AGENTE (LangSmith)
    config = {
        "configurable": {"thread_id": data.thread_id},
        # Tags: Etiquetas visuales para filtrar en la lista de LangSmith
        "tags": ["calculadora", "tutorial", "math"], 
        # Metadata: Datos técnicos extra para auditoría
        "metadata": {
            "agent_type": "matematico",
            "version": "1.0",
            "user_intent": "calculo_basico"
        }
    }

    # 4. Definir Estado Inicial
    initial_state = {"numero_actual": data.numero_inicial, "operaciones": []}

    try:
        # 5. Ejecutar el Agente
        # LangGraph enviará automáticamente los tags y metadata a la nube
        final_state = await app_con_memoria.ainvoke(initial_state, config=config)

        return {
            "status": "success",
            "resultado_final": final_state.get("numero_actual"),
            "historial": final_state.get("operaciones"),
            "thread_id": data.thread_id
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error en el agente: {str(e)}")
