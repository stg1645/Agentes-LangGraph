import os
from typing import Annotated, TypedDict
from langchain_openai import ChatOpenAI
from langchain_core.messages import BaseMessage
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
# Importamos ToolNode (ejecutor) y tools_condition (la lógica de decisión prefabricada)
from langgraph.prebuilt import ToolNode, tools_condition

# Tus herramientas
from app.agents.agent_tools.tools import multiplicar, obtener_clima

# Rich para logs
from rich.console import Console
from rich.panel import Panel
console = Console(force_terminal=True)

# --- 1. CONFIGURACIÓN DEL LLM ---
# Usamos nombres genéricos para la API
LLM_API_KEY = os.environ.get("OPENROUTER_API_KEY")
LLM_BASE_URL = "https://openrouter.ai/api/v1"
LLM_MODEL_NAME = "deepseek/deepseek-chat"

llm = ChatOpenAI(
    model=LLM_MODEL_NAME,
    openai_api_key=LLM_API_KEY,
    openai_api_base=LLM_BASE_URL,
    temperature=0
)

# --- 2. VINCULAR HERRAMIENTAS ---
mis_herramientas = [multiplicar, obtener_clima]
# bind_tools: Le enseña al modelo qué herramientas existen (crea el JSON oculto)
llm_con_herramientas = llm.bind_tools(mis_herramientas)

# --- 3. ESTADO DEL AGENTE ---
class AgentState(TypedDict):
    # add_messages: Mantiene el historial de chat + resultados de herramientas
    messages: Annotated[list[BaseMessage], add_messages]

# --- 4. NODO: CEREBRO (AGENTE) ---
def nodo_agente(state: AgentState):
    console.print(Panel("🤖 Agente pensando...", style="yellow"))
    
    # Invocamos al modelo que YA CONOCE las herramientas
    response = llm_con_herramientas.invoke(state['messages'])
    
    # Logs para ver qué decidió
    if response.tool_calls:
        console.print(Panel(f"🔧 DECISIÓN TOMADA: Usar Herramienta\n{response.tool_calls}", style="magenta"))
    else:
        console.print(Panel(f"💬 DECISIÓN TOMADA: Responder Texto\n{response.content}", style="green"))
        
    return {"messages": [response]}

# --- 5. ARMADO DEL GRAFO ---
workflow = StateGraph(AgentState)

# A. Agregamos el Nodo Pensante
workflow.add_node("agente", nodo_agente)

# B. Agregamos el Nodo Ejecutor (Manos)
# ToolNode es una clase de LangGraph que recibe la lista de funciones reales.
# Cuando le llega un mensaje con 'tool_calls', busca la función y la ejecuta.
workflow.add_node("mis_herramientas_reales", ToolNode(mis_herramientas))

# C. Punto de Partida
workflow.set_entry_point("agente")

# D. LA DECISIÓN (ARISTA CONDICIONAL EXPLÍCITA)
workflow.add_conditional_edges(
    # 1. ¿Desde dónde salimos?
    "agente",
    
    # 2. ¿Quién decide? (La función importada)
    # tools_condition mira el último mensaje.
    # - Si tiene tool_calls -> devuelve "tools"
    # - Si no -> devuelve END
    tools_condition,
    
    # 3. EL MAPA DE RUTAS (Aquí tienes el control)
    {
        "tools": "mis_herramientas_reales", # Si dice "tools", ve a mi nodo ejecutor
        END: END                            # Si dice END, termina el flujo
    }
)

# E. EL RETORNO (Ciclo de Retroalimentación)
# Después de que la herramienta se ejecute, OBLIGATORIAMENTE volvemos al agente
# para que lea el resultado y le conteste al humano.
workflow.add_edge("mis_herramientas_reales", "agente")

# Exportar
tools_workflow = workflow
