from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from app.rag.connector import get_vector_store

def ingest_text_doc(text: str, collection_name: str, metadata: dict):
    """
    Corta texto y lo guarda con etiquetas (metadata).
    Args:
        metadata (dict): Ej: {"company_id": "123", "doc_type": "manual"}
    """
    # 1. El Cortador (Splitter)
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,    # Tamaño de cada pedazo (caracteres)
        chunk_overlap=50   # Solapamiento para no cortar frases a la mitad
    )
    
    # 2. Creación del Documento Base
    # Aquí unimos el texto crudo con sus etiquetas ANTES de cortar
    doc = Document(page_content=text, metadata=metadata)
    
    # 3. Troceado (Splitting)
    # Al cortar el documento, LangChain COPIA los metadatos a cada pedacito.
    # Si el doc original es de "Empresa A", los 10 pedacitos resultantes serán de "Empresa A".
    splits = text_splitter.split_documents([doc])
    
    # 4. Guardado
    vector_store = get_vector_store(collection_name)
    vector_store.add_documents(splits)
    
    return len(splits)
