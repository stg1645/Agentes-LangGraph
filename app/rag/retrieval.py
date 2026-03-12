from app.rag.connector import get_vector_store

def query_knowledge_base(query: str, collection_name: str, filters: dict = None, k: int = 4):
    """
    Busca información aplicando filtros de metadatos.
    Args:
        filters: Diccionario de filtros. Ej: {"company_id": "google"}
    """
    vector_store = get_vector_store(collection_name)
    
    # 1. Búsqueda con Filtros (Similarity Search)
    # LangChain traduce el diccionario 'filters' a sintaxis SQL de Postgres automáticamente.
    results = vector_store.similarity_search(
        query, 
        k=k,               # Cuántos fragmentos traer (Top 4)
        filter=filters     # <--- AQUÍ ESTÁ EL FILTRO
    )
    
    # 2. Consolidación
    if not results:
        return None
        
    context = "\n\n".join([doc.page_content for doc in results])
    return context
