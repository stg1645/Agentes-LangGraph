from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from langchain_core.messages import HumanMessage
from app.core import database
from app.agents.agent_tools.graph import tools_workflow

router = APIRouter()

class InputQuery(BaseModel):
    consulta: str
    thread_id: str

@router.post("/run")
async def run_tool_agent(data: InputQuery):
    if not database.checkpointer:
        raise HTTPException(status_code=500, detail="DB no lista")

    app_runnable = tools_workflow.compile(checkpointer=database.checkpointer)

    config = {
        "configurable": {"thread_id": data.thread_id},
        "tags": ["tool-agent", "deepseek"], 
    }

    try:
        final_state = await app_runnable.ainvoke(
            {"messages": [HumanMessage(content=data.consulta)]}, 
            config=config
        )
        return {
            "respuesta": final_state["messages"][-1].content,
            "thread_id": data.thread_id
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
