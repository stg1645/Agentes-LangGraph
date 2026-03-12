import contextlib
from app.rag.router import router as rag_router
from fastapi import FastAPI
from app.core.database import init_db, close_db
from app.agents.remesas.router import router as remesas_router
from app.agents.remesas_extractor.router import router as remesas_extractor_router
from app.agents.agent_basic.router import router as basic_router
from app.agents.agent_conditional.router import router as conditional_router
from app.agents.agent_human.router import router as human_router
from app.agents.agent_ai_basic.router import router as chat_router
from app.agents.agent_tools.router import router as tools_router
from app.agents.agent_supervisor_hitl.router import router as hitl_router
from app.agents.simple_rag.router import router as simple_rag_router
from app.agents.accounting.router import router as accounting_router
from app.agents.customer_support.router import router as customer_support_router
from app.agents.linkedin_creator.router import router as linkedin_creator_router
from app.agents.audit_swarm.router import router as audit_swarm_router
from app.routers.storage import router as storage_router
from app.routers.serverless import router as serverless_router
from app.routers.events import router as events_router
from app.routers.qwen import router as qwen_router
from app.routers.google import router as google_router
from app.routers.tasas import router as tasas_router
from app.routers.monitor import router as monitor_router
from app.routers.argentina import router as argentina_router

@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    # INICIO: Conectar DB
    await init_db()
    yield
    # FIN: Desconectar DB
    await close_db()

app = FastAPI(title="Servidor Modular de Agentes IA", lifespan=lifespan)

# --- REGISTRO DE AGENTES ---
# Aquí agregaremos más líneas cuando crees más agentes (ventas, soporte, etc.)
app.include_router(remesas_router, prefix="/api/v1/remesas", tags=["Remesas"])
app.include_router(remesas_extractor_router, prefix="/api/v1/remesas-extractor", tags=["Remesas Extractor"])
app.include_router(basic_router,prefix="/api/v1/basic", tags=["agente_calcula "])
app.include_router(conditional_router, prefix="/api/v1/conditional", tags=["Agente Decisor"])
app.include_router(human_router, prefix="/api/v1/human", tags=["Agente Pagos (HIL)"])
app.include_router(chat_router, prefix="/api/v1/chat", tags=["AI Chatbot"])
app.include_router(tools_router, prefix="/api/v1/tools", tags=["Agente Herramientas"])
app.include_router(hitl_router, prefix="/api/v1/hitl", tags=["Agente Humano"])
app.include_router(simple_rag_router, prefix="/api/v1/simple-rag", tags=["Test RAG"])
app.include_router(rag_router, prefix="/api/v1/rag", tags=["RAG System"])
app.include_router(accounting_router, prefix="/api/v1/accounting", tags=["Accounting"])
app.include_router(customer_support_router, prefix="/api/v1/customer-support", tags=["Customer Support"])
app.include_router(linkedin_creator_router, prefix="/api/v1/linkedin-creator", tags=["LinkedIn Creator"])
app.include_router(audit_swarm_router, prefix="/api/v1/audit-swarm", tags=["Audit Swarm"])


# --- REGISTRO DE ROUTERS UTILITARIOS ---
app.include_router(storage_router, prefix="/api/v1/storage", tags=["Storage"])
app.include_router(serverless_router, prefix="/api/v1/serverless", tags=["Serverless"])
app.include_router(events_router, prefix="/api/v1/events", tags=["EventBridge"])
app.include_router(qwen_router, prefix="/api/v1/qwen", tags=["Alibaba Qwen"])
app.include_router(google_router, prefix="/api/v1/google", tags=["Google AI"])
app.include_router(tasas_router, prefix="/api/v1/tasas", tags=["Tasas"])
app.include_router(monitor_router, prefix="/api/v1/monitor", tags=["Monitor Vzla"])
app.include_router(argentina_router, prefix="/api/v1/argentina", tags=["Argentina"])

@app.get("/")
def home():
    return {"status": "online", "mode": "Modular Architecture"}
