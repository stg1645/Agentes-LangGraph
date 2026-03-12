from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from langchain_core.messages import HumanMessage, SystemMessage
from app.core import database
from .graph import agent_workflow

router = APIRouter()

class InputData(BaseModel):
    query: str
    thread_id: str
    system_prompt: str | None = None

@router.post("/run")
async def run_agent(data: InputData):
    if not database.checkpointer:
        raise HTTPException(status_code=500, detail="Database not initialized")

    app = agent_workflow.compile(checkpointer=database.checkpointer)
    config = {"configurable": {"thread_id": data.thread_id}}

    input_messages = [HumanMessage(content=data.query)]
    if data.system_prompt:
        input_messages.insert(0, SystemMessage(content=data.system_prompt))

    try:
        result = await app.ainvoke(
            {"messages": input_messages},
            config=config
        )
        return {
            "response": result['messages'][-1].content,
            "thread_id": data.thread_id
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
