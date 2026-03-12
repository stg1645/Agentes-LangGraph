import os
import json
from typing import TypedDict, Literal, Optional
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from langgraph.graph import StateGraph, END
from rich.console import Console
from rich.panel import Panel

# Importación de módulos del núcleo según Reglas Maestras
from app.rag.retrieval import query_knowledge_base

# --- CONFIGURACIÓN ---
console = Console(force_terminal=True)

LLM_API_KEY = os.environ.get("OPENROUTER_API_KEY")
LLM_BASE_URL = "https://openrouter.ai/api/v1"

# Modelo General Purpose según Reglas Maestras 7.2
llm = ChatOpenAI(
    model="meta-llama/llama-3.3-70b-instruct",
    openai_api_key=LLM_API_KEY,
    openai_api_base=LLM_BASE_URL,
    temperature=0
)

# --- ESTADO ---
class AgentState(TypedDict):
    email_content: str
    email_sender: str
    category: Optional[str]
    rag_context: Optional[str]
    final_response: Optional[str]

# --- NODOS ---

def classify_email_node(state: AgentState):
    console.print(Panel(f"Clasificando correo de: {state['email_sender']}", style="yellow", title="NODE: Classify"))
    
    email_text = state["email_content"]
    
    system_prompt = """Eres un clasificador experto para una empresa de remesas. 
    Analiza el correo y responde ÚNICAMENTE con un objeto JSON con la clave "category".
    Las categorías permitidas son:
    - product_inquiry: Consultas sobre tasas, tiempos, cómo enviar.
    - customer_complaint: Problemas con envíos, retrasos, quejas.
    - customer_feedback: Opiniones o sugerencias.
    - unrelated: Spam o irrelevante.
    
    Ejemplo de salida: {{"category": "product_inquiry"}}
    """
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("human", "{email}")
    ])
    
    chain = prompt | llm
    try:
        response = chain.invoke({"email": email_text})
        # Limpieza básica para asegurar JSON válido si el modelo añade texto extra
        content = response.content.strip()
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0]
        elif "```" in content:
            content = content.split("```")[1].split("```")[0]
            
        data = json.loads(content)
        category = data.get("category", "unrelated")
    except Exception as e:
        console.print(Panel(f"Error en clasificación: {e}", style="red"))
        category = "unrelated"
        
    console.print(Panel(f"Categoría detectada: {category}", style="blue"))
    return {"category": category}

def retrieve_knowledge_node(state: AgentState):
    console.print(Panel("Consultando Base de Conocimiento (RAG)", style="magenta", title="NODE: RAG Retrieval"))
    
    query = state["email_content"]
    
    # Implementación según Reglas Maestras 4.2
    # Usamos la colección 'ventas' por defecto para info general de remesas
    try:
        context = query_knowledge_base(
            query=query,
            collection_name="ventas", 
            k=3
        )
    except Exception as e:
        console.print(Panel(f"Error en RAG: {str(e)}", style="red"))
        context = "No se pudo recuperar información del sistema."

    return {"rag_context": context}

def draft_response_node(state: AgentState):
    console.print(Panel("Redactando respuesta final", style="green", title="NODE: Draft Response"))
    
    category = state["category"]
    context = state.get("rag_context", "")
    email_text = state["email_content"]

    system_prompt = f"""Eres un Asistente de IA experto en Soporte Técnico y Atención al Cliente.
    Categoría del correo: {category}.
    
    INFORMACIÓN INTERNA (RAG):
    {context}
    
    Instrucciones:
    1. Usa la información interna para responder dudas técnicas o de servicio.
    2. Mantén un tono profesional, empático y seguro.
    3. Si la categoría es 'unrelated', indica cortésmente que no puedes ayudar.
    4. Firma como "Equipo de Soporte".
    """
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("human", email_text)
    ])
    
    response = (prompt | llm).invoke({})
    return {"final_response": response.content}

# --- ARISTAS CONDICIONALES ---
def route_email(state: AgentState):
    if state["category"] in ["product_inquiry", "customer_complaint"]:
        return "retrieve"
    return "draft"

# --- DEFINICIÓN DEL GRAFO ---
workflow = StateGraph(AgentState)

workflow.add_node("classify", classify_email_node)
workflow.add_node("retrieve", retrieve_knowledge_node)
workflow.add_node("draft", draft_response_node)

workflow.set_entry_point("classify")

workflow.add_conditional_edges(
    "classify",
    route_email,
    {"retrieve": "retrieve", "draft": "draft"}
)

workflow.add_edge("retrieve", "draft")
workflow.add_edge("draft", END)

# Exportamos el workflow sin compilar (se compila en el router con checkpointer)
agent_workflow = workflow
