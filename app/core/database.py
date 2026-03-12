import os
from psycopg_pool import AsyncConnectionPool
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

# Variables globales para que sean accesibles desde los routers
pool = None
checkpointer = None

async def init_db():
    """Inicializa la conexión a la BD y el Checkpointer de LangGraph"""
    global pool, checkpointer
    
    db_uri = os.environ.get("DATABASE_URL")
    if not db_uri:
        raise ValueError("❌ DATABASE_URL no está configurada en las variables de entorno")

    print("🔌 Core: Conectando a Postgres...")
    
    # Creamos el pool de conexiones
    pool = AsyncConnectionPool(conninfo=db_uri, max_size=20, kwargs={"autocommit": True})
    
    # Inicializamos el Checkpointer usando el pool
    checkpointer = AsyncPostgresSaver(pool)
    
    # Crea las tablas de checkpoint si no existen
    await checkpointer.setup()
    print("✅ Core: Memoria Postgres lista.")

async def close_db():
    """Cierra las conexiones limpiamente"""
    global pool
    if pool:
        print("🔌 Core: Cerrando conexión DB...")
        await pool.close()
