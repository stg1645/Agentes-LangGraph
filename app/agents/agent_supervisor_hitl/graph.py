import os
from typing import Annotated, List, TypedDict, Literal
from langchain_openai import ChatOpenAI
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, AIMessage, ToolMessage
from langgraph.graph import StateGraph, END, START
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from pydantic import BaseModel, Field

# --- IMPORTACIÓN DE HERRAMIENTAS ---
from app.agents.agent_tools.tools import multiplicar, obtener_clima

# --- 1. CONFIGURACIÓN ---
LLM_API_KEY = os.environ.get("OPENROUTER_API_KEY")
LLM_BASE_URL = "https://openrouter.ai/api/v1"

# Usamos Llama 3.3 70B para todo (Supervisor y Workers) por su estabilidad y razonamiento.
llm_supervisor = ChatOpenAI(
    model="meta-llama/llama-3.3-70b-instruct",
    openai_api_key=LLM_API_KEY, 
    openai_api_base=LLM_BASE_URL,
    temperature=0
)

llm_worker = ChatOpenAI(
    model="meta-llama/llama-3.3-70b-instruct", 
    openai_api_key=LLM_API_KEY, 
    openai_api_base=LLM_BASE_URL
)

# --- 2. DEFINICIÓN DE ESTADOS Y SCHEMAS ---

class TeamState(TypedDict):
    """Memoria Global del Equipo."""
    messages: Annotated[List[BaseMessage], add_messages]
    next_step: str
    human_approval: str 

class TransactionData(BaseModel):
    """Molde para extraer datos financieros del chat."""
    amount: float = Field(description="Monto numérico. Si no es explícito, usa 0.0")
    currency: str = Field(description="Moneda (USD, COP, etc).")
    recipient: str = Field(description="Nombre del destinatario si existe.")

class RouterOutput(BaseModel):
    """Decisión estructurada del Supervisor."""
    destination: Literal["MATH_TOOLS", "CHAT_BOT", "FINANCIAL_RISK", "HUMAN_APPROVAL", "FINISH"]
    reason: str

# --- 3. PROMPTS MAESTROS ---

SUPERVISOR_PROMPT = """
Eres el Orquestador de 'Remesas Rápidas'. GESTIONA EL FLUJO:

CASO 1: EL ÚLTIMO MENSAJE ES DEL USUARIO (HumanMessage)
- Cálculos matemáticos o Clima -> 'MATH_TOOLS'.
- Envíos de dinero, transferencias o cotizaciones -> 'FINANCIAL_RISK'.
- Hablar con humano/admin -> 'HUMAN_APPROVAL'.
- Saludos, despedidas o dudas generales -> 'CHAT_BOT'.

CASO 2: EL ÚLTIMO MENSAJE ES DE UN ASISTENTE (AIMessage)
- SIEMPRE responde 'FINISH'. Devuelve el control al usuario.
"""

# --- 4. NODOS DEL SISTEMA ---

def supervisor_node(state: TeamState):
    # 🛡️ GUARDARRAÍL ANTI-BUCLE
    last_msg = state['messages'][-1]
    if isinstance(last_msg, (AIMessage, ToolMessage)):
        return {"next_step": "FINISH"}

    prompt = [SystemMessage(content=SUPERVISOR_PROMPT)] + state['messages']
    response = llm_supervisor.with_structured_output(RouterOutput).invoke(prompt)
    
    print(f"👔 Supervisor decide: {response.destination} ({response.reason})")
    return {"next_step": response.destination}

def chat_node(state: TeamState):
    print("🗣️ Chatbot (Bienvenida)...")
    prompt = """
    Eres el Concierge de 'Remesas Rápidas'.
    Si el usuario saluda, da la bienvenida y ofrece el menú:
    1. 🧮 Herramientas (Cálculo/Clima).
    2. 💸 Finanzas (Envíos).
    3. 👨‍💻 Soporte Humano.
    Sé breve y amable.
    """
    messages = [SystemMessage(content=prompt)] + state['messages']
    res = llm_worker.invoke(messages)
    return {"messages": [res]}

def math_node(state: TeamState):
    print("🧠 Math Worker pensando...")
    # Vinculamos herramientas. Si el LLM decide usarlas, generará un tool_call.
    tools_llm = llm_worker.bind_tools([multiplicar, obtener_clima])
    res = tools_llm.invoke(state['messages'])
    return {"messages": [res]}

def financial_node(state: TeamState):
    print("💰 Agente Financiero Analizando...")
    
    # --- TÉCNICA DE RECORTE DE HISTORIAL (CONTEXT CLEANING) ---
    # Solo miramos los últimos 6 mensajes para evitar leer transacciones viejas.
    recent_history = state['messages'][-6:]
    
    extraction_prompt = [
        SystemMessage(content="Eres un analista. Extrae los datos de la transacción ACTUAL. Ignora montos de transacciones pasadas ya completadas.")
    ] + recent_history
    
    # Extraemos datos usando el Schema
    extractor = llm_worker.with_structured_output(TransactionData)
    data = extractor.invoke(extraction_prompt)
    
    print(f"   --> Detectado: {data.amount} {data.currency}")

    # Reglas de Negocio
    if data.amount <= 0:
        return {"messages": [AIMessage(content="Entendido. Soy el Agente Financiero. ¿Cuánto dinero deseas enviar y en qué moneda?")]}
    
    if data.amount < 10:
        return {"messages": [AIMessage(content=f"❌ Error: El monto mínimo es de $10 USD. Tu solicitud de {data.amount} es muy baja.")]}
    
    if data.amount > 1000:
        msg = f"⚠️ ALERTA: La suma de {data.amount} {data.currency} excede el límite automático. Escribe 'Solicitar aprobación' para escalar a un humano."
        return {"messages": [AIMessage(content=msg)]}

    return {"messages": [AIMessage(content=f"✅ Transacción de {data.amount} {data.currency} procesada exitosamente.")]}

def human_node(state: TeamState):
    print("🛑 ESCALANDO A HUMANO...")
    return {"messages": [AIMessage(content="🛑 **SISTEMA PAUSADO**: Un agente humano revisará tu solicitud. Espera confirmación.")]}

# --- 5. FUNCIONES DE ENRUTAMIENTO INTERNO ---

def router_math_worker(state: TeamState):
    """Decide si el Math Worker necesita usar herramientas o ya terminó."""
    last_message = state["messages"][-1]
    if last_message.tool_calls:
        return "tools" # Ir al nodo de ejecución
    return "Supervisor" # Volver al jefe

# --- 6. CONSTRUCCIÓN DEL GRAFO ---
builder = StateGraph(TeamState)

# Agregar Nodos
builder.add_node("Supervisor", supervisor_node)
builder.add_node("MATH_TOOLS", math_node)
builder.add_node("CHAT_BOT", chat_node)
builder.add_node("FINANCIAL_RISK", financial_node)
builder.add_node("HUMAN_APPROVAL", human_node)
builder.add_node("tools", ToolNode([multiplicar, obtener_clima])) # Nodo ejecutor

# Configurar Entrada
builder.set_entry_point("Supervisor")

# Mapa del Supervisor
builder.add_conditional_edges(
    "Supervisor",
    lambda x: x["next_step"],
    {
        "MATH_TOOLS": "MATH_TOOLS",
        "CHAT_BOT": "CHAT_BOT",
        "FINANCIAL_RISK": "FINANCIAL_RISK",
        "HUMAN_APPROVAL": "HUMAN_APPROVAL",
        "FINISH": END
    }
)

# Mapa del Math Worker (Ciclo de Herramientas)
builder.add_conditional_edges(
    "MATH_TOOLS",
    router_math_worker,
    {
        "tools": "tools",
        "Supervisor": "Supervisor"
    }
)

# Retornos
builder.add_edge("tools", "MATH_TOOLS") # La herramienta devuelve el dato al trabajador
builder.add_edge("CHAT_BOT", "Supervisor")
builder.add_edge("FINANCIAL_RISK", "Supervisor")
builder.add_edge("HUMAN_APPROVAL", "Supervisor")

graph_def = builder
