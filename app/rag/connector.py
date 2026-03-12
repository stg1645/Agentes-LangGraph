import os
from langchain_openai import OpenAIEmbeddings
from langchain_postgres import PGVector

# CONFIGURACIÓN
# 1. Connection String: Usar DATABASE_URL maestra y adaptar el esquema para psycopg
raw_db_url = os.getenv("DATABASE_URL")

if not raw_db_url:
    raise ValueError("❌ Error Crítico: DATABASE_URL no está definida en las variables de entorno.")

# Ajustar el esquema para SQLAlchemy + Psycopg 3
# Convierte 'postgresql://' -> 'postgresql+psycopg://'
if raw_db_url.startswith("postgresql://"):
    DB_CONNECTION = raw_db_url.replace("postgresql://", "postgresql+psycopg://", 1)
else:
    DB_CONNECTION = raw_db_url
EMBEDDING_MODEL = "text-embedding-3-small"

def get_vector_store(collection_name: str):
    """
    Crea la instancia del driver de base de datos vectorial.
    """
    # 2. El Traductor (Embeddings)
    embeddings = OpenAIEmbeddings(
        model=EMBEDDING_MODEL,
        openai_api_key=os.environ.get("OPENROUTER_API_KEY"),
        # 👇 ESTA ES LA LÍNEA MÁGICA QUE FALTAB
        openai_api_base="https://openrouter.ai/api/v1"
    )

    # 3. El Driver (PGVector)
    store = PGVector(
        embeddings=embeddings,          # Quién traduce texto a números
        collection_name=collection_name,# Nombre de la "tabla" o categoría lógica
        connection=DB_CONNECTION,       # Dónde está la DB
        use_jsonb=True,                 # <--- VITAL PARA METADATOS
    )
    return store
