import os
from typing import TypedDict, Annotated
from langchain_core.messages import BaseMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages

# Configuración
LLM_API_KEY = os.environ.get("OPENROUTER_API_KEY")
LLM_BASE_URL = "https://openrouter.ai/api/v1"

llm = ChatOpenAI(
    model="meta-llama/llama-3.3-70b-instruct",
    openai_api_key=LLM_API_KEY,
    openai_api_base=LLM_BASE_URL,
    temperature=0
)

# Estado
class AgentState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]

# Nodos
def nodo_principal(state: AgentState):
    response = llm.invoke(state['messages'])
    return {"messages": [response]}

# Grafo
workflow = StateGraph(AgentState)
workflow.add_node("principal", nodo_principal)
workflow.set_entry_point("principal")
workflow.add_edge("principal", END)

agent_workflow = workflow
