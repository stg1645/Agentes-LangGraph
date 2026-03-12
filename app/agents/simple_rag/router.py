from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_openai import ChatOpenAI
import os

# Importamos tu módulo de búsqueda
from app.rag.retrieval import query_knowledge_base

router = APIRouter()

# ==========================================
# ⚙️ CONFIGURACIÓN FIJA DEL AGENTE
# ==========================================
# 1. ¿A quién pertenece la información? (Etiqueta metadata)
CONFIG_EMPRESA_OBJETIVO = "interno" 

# 2. ¿En qué carpeta buscar? (Colección)
# Opciones según lo que has subido: "recursos_humanos", "legal", "ventas", etc.
CONFIG_COLECCION_OBJETIVO = "legal" 
# ==========================================


# --- CONFIGURACIÓN LLM ---
LLM_API_KEY = os.environ.get("OPENROUTER_API_KEY")
LLM_BASE_URL = "https://openrouter.ai/api/v1"

llm = ChatOpenAI(
    model="meta-llama/llama-3.3-70b-instruct", 
    openai_api_key=LLM_API_KEY, 
    openai_api_base=LLM_BASE_URL,
    temperature=0
)

# --- DEFINICIÓN DEL INPUT (SÚPER SIMPLE) ---
# Ahora solo pedimos la pregunta. Todo lo demás es fijo.
class RagQueryRequest(BaseModel):
    question: str = Field(..., description="La pregunta del usuario")

# --- EL ENDPOINT ---
@router.post("/ask")
async def simple_rag_agent(data: RagQueryRequest):
    try:
        # Filtros internos fijos
        mis_filtros = {
            "empresa_id": CONFIG_EMPRESA_OBJETIVO
        }

        print(f"🤖 Agente Especialista: Pregunta: '{data.question}'")
        print(f"   --> Buscando en Colección: '{CONFIG_COLECCION_OBJETIVO}'")
        print(f"   --> Con Filtro: {mis_filtros}")

        # 1. BÚSQUEDA
        context_text = query_knowledge_base(
            query=data.question,
            collection_name=CONFIG_COLECCION_OBJETIVO, # <--- Usamos la variable fija
            filters=mis_filtros, 
            k=4 
        )

        # Validación
        if not context_text:
            return {
                "answer": f"No encontré información en la sección {CONFIG_COLECCION_OBJETIVO} ({CONFIG_EMPRESA_OBJETIVO}) para responder eso.",
                "source_context": ""
            }

        # 2. GENERACIÓN
        prompt = f"""
        Eres un asistente especializado en el área de {CONFIG_COLECCION_OBJETIVO}.
        Responde basándote SOLO en el siguiente contexto confidencial.
        
        CONTEXTO:
        {context_text}
        """

        messages = [
            SystemMessage(content=prompt),
            HumanMessage(content=data.question)
        ]

        response = llm.invoke(messages)

        return {
            "answer": response.content,
            "source_context": context_text
        }

    except Exception as e:
        print(f"❌ Error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
