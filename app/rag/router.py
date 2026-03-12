from fastapi import APIRouter, HTTPException, UploadFile, File, Form
import json
import os

# Importamos la lógica de ingesta y el nuevo cargador con Polars
from app.rag.ingestion import ingest_text_doc
from app.rag.loaders import extract_text_from_file

# Importamos LangChain para hacer el resumen automático
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

router = APIRouter()

# --- 1. CONFIGURACIÓN DEL LLM (Para Resumir) ---
# Usamos Llama 3.3 vía OpenRouter para leer el documento y darnos los puntos clave
llm = ChatOpenAI(
    model="meta-llama/llama-3.3-70b-instruct",
    openai_api_key=os.environ.get("OPENROUTER_API_KEY"),
    openai_api_base="https://openrouter.ai/api/v1",
    temperature=0.5
)

# --- 2. ENDPOINT DE TEXTO (Mantenemos el viejo por si acaso) ---
from pydantic import BaseModel, Field
from typing import Dict, Any

class IngestRequest(BaseModel):
    text: str
    collection_name: str
    metadata: Dict[str, Any] = Field(..., description="Etiquetas para filtrar")

@router.post("/ingest")
async def ingest_endpoint(data: IngestRequest):
    """Endpoint legacy para enviar texto plano."""
    try:
        chunks = ingest_text_doc(data.text, data.collection_name, data.metadata)
        return {"status": "success", "chunks": chunks, "meta": data.metadata}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- 3. NUEVO ENDPOINT DE ARCHIVOS (PDF, Excel/Polars, Word) ---
@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),      # Recibe el binario
    collection_name: str = Form(...),  # Recibe string simple
    metadata_json: str = Form(...)     # Recibe string JSON (lo convertiremos a Dict)
):
    try:
        # A. Lectura del archivo
        content = await file.read()
        filename = file.filename
        print(f"🐻‍❄️ Polars RAG: Procesando archivo '{filename}'...")
        
        # B. Extracción de Texto (Usando app/rag/loaders.py)
        raw_text = extract_text_from_file(content, filename)
        
        if len(raw_text) < 10:
             raise HTTPException(status_code=400, detail="El archivo parece vacío o no se pudo extraer texto.")

        # C. Preparar Metadatos (Convertir string JSON a Diccionario)
        try:
            meta_dict = json.loads(metadata_json)
        except json.JSONDecodeError:
            raise HTTPException(status_code=400, detail="El campo metadata_json no es un JSON válido.")
            
        # Agregamos el nombre del archivo a los metadatos
        meta_dict["filename"] = filename
        
        # D. Ingesta (Guardar vectores en Postgres)
        chunks = ingest_text_doc(
            text=raw_text,
            collection_name=collection_name,
            metadata=meta_dict
        )

        # E. Generar Resumen con IA (Bonus)
        # Tomamos solo los primeros 4000 caracteres para el resumen
        summary_prompt = f"""
        Actúa como un analista experto. Analiza el siguiente texto extraído del documento '{filename}'.
        Genera un resumen ejecutivo breve con los puntos más importantes.
        
        TEXTO: 
        {raw_text[:4000]}...
        """
        
        summary_response = llm.invoke([
            SystemMessage(content="Eres un analista de datos preciso."), 
            HumanMessage(content=summary_prompt)
        ])

        return {
            "status": "success",
            "filename": filename,
            "chunks_created": chunks,
            "collection": collection_name,
            "summary": summary_response.content  # Esto es lo que mostrarás en n8n
        }

    except Exception as e:
        print(f"❌ Error en upload: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
