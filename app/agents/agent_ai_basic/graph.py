import os
from typing import Annotated, TypedDict
from langchain_openai import ChatOpenAI
from langchain_core.messages import BaseMessage, SystemMessage # <--- IMPORTANTE
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages

# --- RICH ---
from rich.console import Console
from rich.panel import Panel
console = Console(force_terminal=True)

# --- CONFIGURACIÓN LLM ---
LLM_API_KEY = os.environ.get("OPENROUTER_API_KEY")
LLM_BASE_URL = "https://openrouter.ai/api/v1"
LLM_MODEL_NAME = "google/gemini-2.0-flash-exp:free"

llm = ChatOpenAI(
    model=LLM_MODEL_NAME,
    openai_api_key=LLM_API_KEY,
    openai_api_base=LLM_BASE_URL,
    temperature=0.7
)

# --- DEFINICIÓN DEL SYSTEM PROMPT (PERSONALIDAD) ---
# Puedes cambiar este texto por lo que quieras que sea tu agente
SYSTEM_PROMPT_CONTENT = """
Eres un asistente experto en finanzas y tecnología. 
Responde siempre de forma concisa, profesional y con un tono amable.
Si te preguntan algo fuera de tu tema, intenta relacionarlo con negocios.
"""

# --- STATE ---
class ChatState(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]

# --- NODO CHATBOT ---
def nodo_chatbot(state: ChatState):
    # 1. Obtener historial
    historial_total = state['messages']
    
    # 2. Filtro de Ventana (50 mensajes)
    LIMIT_MSGS = 50
    if len(historial_total) > LIMIT_MSGS:
        conversation_window = historial_total[-LIMIT_MSGS:]
        console.print(f"[yellow]🧹 Memoria recortada: últimos {LIMIT_MSGS} mensajes.[/yellow]")
    else:
        conversation_window = historial_total

    # 3. Visualización
    ultimo_mensaje_usuario = conversation_window[-1].content
    console.print(Panel(f"👤 Usuario: {ultimo_mensaje_usuario}", title="AI Chatbot", border_style="blue"))
    
    # 4. PREPARAR MENSAJES PARA LA IA (Inyección del System Prompt)
    # Creamos el mensaje del sistema
    sys_msg = SystemMessage(content=SYSTEM_PROMPT_CONTENT)
    
    # CONSTRUIMOS LA LISTA FINAL: [System Prompt] + [Historial Reciente]
    # Esto asegura que Gemini SIEMPRE reciba la instrucción, aunque recortemos la memoria.
    messages_for_llm = [sys_msg] + conversation_window
    
    # 5. INVOCAR (Usando la variable 'response' como pediste)
    # Le enviamos la lista combinada (System + User History)
    response = llm.invoke(messages_for_llm)
    
    console.print(Panel(f"🤖 Gemini: {response.content}", title="AI Chatbot", border_style="green"))
    
    # 6. RETORNAR
    # ¡OJO! Solo devolvemos 'response'. NO devolvemos el System Prompt.
    # Así no ensuciamos la base de datos guardando la personalidad mil veces.
    return {"messages": [response]}

# --- GRAFO ---
workflow = StateGraph(ChatState)
workflow.add_node("chatbot", nodo_chatbot)
workflow.set_entry_point("chatbot")
workflow.add_edge("chatbot", END)

chat_workflow = workflow
