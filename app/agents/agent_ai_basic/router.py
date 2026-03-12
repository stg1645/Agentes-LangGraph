from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from langchain_core.messages import HumanMessage
from app.core import database
from app.agents.agent_ai_basic.graph import chat_workflow

router = APIRouter()

class InputChat(BaseModel):
    mensaje: str
    thread_id: str
    # system_prompt: str = "" # Lo ignoramos intencionalmente para usar el del graph.py

@router.post("/run")
async def run_chat_agent(data: InputChat):
    if not database.checkpointer:
        raise HTTPException(status_code=500, detail="DB no lista")

    app_runnable = chat_workflow.compile(checkpointer=database.checkpointer)

    config = {
        "configurable": {"thread_id": data.thread_id},
        "tags": ["chatbot", "gemini", "memory-50", "system-prompt-active"],
        "metadata": {"model": "gemini-2.0-flash"}
    }

    input_messages = [HumanMessage(content=data.mensaje)]

    try:
        final_state = await app_runnable.ainvoke(
            {"messages": input_messages}, 
            config=config
        )
        
        last_response = final_state["messages"][-1].content
        
        return {
            "status": "success",
            "respuesta": last_response,
            "thread_id": data.thread_id,
            "mensajes_en_memoria": len(final_state["messages"])
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
